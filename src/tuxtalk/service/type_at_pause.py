"""Type at pause (TuxTalk Labs): while the user is still talking, each
phrase is typed when they pause. The audio callback cuts a phrase at a
pause and the dictation worker transcribes and types it; the mark between
two phrases is held back until the next one arrives, so the engine can
hear both together and judge it (a comma, a period, a question going on);
a phrase that corrects the one before ("no wait, four") is fixed with it
by the AI."""
import contextlib
import threading
from collections.abc import Callable

import numpy as np

from tuxtalk.audio import (
    beeps,
    chunking,
)
from tuxtalk.service import (
    delivery,
    dictation_text,
    dictation_worker,
    engine,
    last_dictation,
    notices,
    send_countdown,
)
from tuxtalk.desktop import focused_window
from tuxtalk.output import (
    keyboard_layout,
    keyboard_output,
)
from tuxtalk.text import (
    sentence_fit,
    word_cases,
)
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.audio.beeps import READY_BEEP
from tuxtalk.text.chunk_text import (
    boundary_mark,
    engine_mark,
    engine_period,
    small_first_word,
    word_count,
    words_in_context,
)
from tuxtalk.commands.key_commands import log_held_back, split_key_command
from tuxtalk.logger import error_without_words, setup_logger
from tuxtalk.desktop.window_classes import app_kind, why_no_automatic_enter

logger = setup_logger(__name__)


# Chunked dictation (audio/chunking.py). The audio callback adds blocks, has the
# pause detector hear them and cuts chunks, and the stop takes the rest; this
# lock keeps a block or a cut from landing in frames the stop has already
# taken, and the stop from reading the detector between a block and its count.
chunk_lock = threading.Lock()

# Transcribes and types a phrase: pipeline.transcribe_and_inject, handed over
# by the pipeline as it loads (use_transcriber). The pipeline calls this module
# for what goes between two phrases, so importing it here would make each need
# the other. hotkeys and service_tick, the only modules that start a
# recording, import the pipeline first, so it's set before a phrase is cut.
# A test patching pipeline.transcribe_and_inject doesn't reach the phrases.
transcribe_phrase: Callable[..., None] | None = None


def use_transcriber(step: Callable[..., None]) -> None:
    """Have *step* transcribe and type each phrase cut at a pause."""
    global transcribe_phrase
    transcribe_phrase = step


def cut_chunk(rec, chunker):
    """The speaker paused: hand the audio of recording *rec* so far to the
    dictation worker. *chunker* is its pause detector, which just heard it.

    Called with chunk_lock held, by the audio callback, which keeps it from
    adding the block and hearing it until the cut is queued. So it only
    splits the newest blocks and queues a job, nothing that can wait; the
    transcription happens on the worker. What the detector heard after the
    pause stays in rec.frames, the start of the next phrase."""
    frames, rec.frames = chunking.take_cut(rec.frames, chunker.cut_from_end())
    rec.chunks_submitted += 1
    number, rec_sr, message = rec.chunks_submitted, rec.samplerate, rec.message
    pause = chunker.last_pause
    # Hands-free's "stop when quiet" waits from now until the phrase is
    # typed: it can wait its turn behind the last dictation, and an AI
    # rewrite can take seconds, while the user reads rather than talks.
    detector = rec.silence
    if detector is not None:
        detector.hold()
    # Queued before the lock is let go: otherwise the stop could slip in
    # between counting this chunk and queuing it, and queue the last chunk
    # ahead of it. put() on the unbounded queue never blocks.
    dictation_worker.submit(lambda: _transcribe_chunk(
        frames, rec_sr, number, pause, message, detector))


def _transcribe_chunk(frames, rec_sr, number, pause, message, detector):
    """Transcribe and type chunk *number*, cut during the recording after a
    *pause* (seconds), with the settings as they are now, into *message*,
    as transcribe_phrase's *message*. *detector* is that recording's hands-free silence
    detector, held since the cut (cut_chunk), or None."""
    # Logged here, on the worker, to keep file writes off the audio thread.
    seconds = sum(len(f) for f in frames) / 2 / rec_sr
    logger.info(f"Chunk {number}: {seconds:.1f}s of audio, cut after a {pause:.2f}s pause")
    cfg = live.settings
    try:
        transcribe_phrase(frames, rec_sr, cfg.beeps, cfg.smart_quotes, cfg.notify, cfg.language,
                          cfg.auto_space, cfg.auto_period, cfg.injection_mode,
                          chunk_role="middle", message=message)
    finally:
        if detector is not None:
            detector.release()


def arm_chunker(rec):
    """Give recording *rec* a pause detector when chunked dictation is on.
    Never for a voice edit: its instruction needs the whole recording."""
    if live.chunk_pause_seconds > 0 and not rec.edit_mode:
        from tuxtalk.audio.chunking import PauseDetector
        from tuxtalk.audio.voice_detector import Unavailable
        # Without the voice detector (its failure is in the log), the
        # recording is typed whole when the key ends it.
        with contextlib.suppress(Unavailable):
            rec.chunker = PauseDetector(live.chunk_pause_seconds, rec.samplerate)
    # Started here, so the audio callback never has to start it.
    dictation_worker.worker()


# Silence put between two chunks when the engine hears them together, so the
# pause is still there to hear (the cut kept only 0.3 s of it).
JOINT_GAP_S = 0.5

# Seconds heard on each side of the pause for that: enough words for the
# engine to judge the seam, so a long phrase isn't transcribed a second time
# whole (a 45 s phrase took a second 45 s pass).
CONTEXT_S = 6.0

SENTENCE_ENDS = (".", "?", "!", "…")

# The most of a sentence heard whole for its final mark (heard_whole_mark), in
# seconds: on the processor Parakeet hears 30 s in about a second.
WHOLE_SENTENCE_S = 30.0


def context_samples() -> int:
    return int(CONTEXT_S * engine.SAMPLE_RATE)


def keep_heard_last(message, raw: str, audio_f32) -> None:
    """*message* ended on the words *raw*, heard in *audio_f32*: keep their
    end, a copy, for the next dictation (Message.heard_last), and the
    language their spoken marks were in, which may be another by then."""
    if engine.is_parakeet():
        message.heard_last = {"mark": engine_mark(raw), "raw": raw,
                              "command_language": live.command_language,
                              "audio": audio_f32[-context_samples():].copy()}


def heard_small(raw: str) -> str:
    """The word *raw* starts with where the engine heard the middle of a
    sentence (chunk_text.small_first_word); "" otherwise, and on Whisper,
    whose small letters weren't measured."""
    return small_first_word(raw) if engine.is_parakeet() else ""


def corrects_across_pause(raw: str, chunk_role, message) -> bool:
    """True when this phrase corrects the one typed before the pause ("no
    wait, four" after "meet at three"), so the AI should hear both together.
    Needs AI self-corrections on and a phrase of this recording typed:
    the dictation worker types the recordings in order, so the undo record
    it takes back is that phrase."""
    if chunk_role is None or not (message.has_words and message.complete):
        return False
    if not (live.ai_corrections and live.ai_engine is not None
            and rs.state.last_inserted_text.strip()):
        return False
    if message.held_cue:
        return True
    from tuxtalk.ai import cleanup as ai_cleanup
    return ai_cleanup.opens_with_correction(rs.state.last_inserted_text, raw)


def correct_across_pause(text: str, message, uncapitalise=None, keep_um=False):
    """(text to type, text taken back, the window it was taken back in) for
    a phrase of *message*'s recording that corrects the one before the pause.

    The AI hears both phrases as one ("Meet at three. No wait, four."). When
    it fixes the correction, the earlier phrase is backspaced and the fixed
    whole is typed in its place ("Meet at four."), in that window only;
    otherwise, or where the backspaces stopped partway (only into that
    window), it's typed as said, with a cue held back from the phrase before.
    *uncapitalise*: whether a sentence start's capital may go
    (word_cases.lowercased; where nouns have capitals, only the capital of a
    word that is seldom or never a noun; None keeps every capital).
    *keep_um*: a plain "um" is a word (cleanup.um_is_a_word)."""
    from tuxtalk.ai import cleanup as ai_cleanup
    prev = rs.state.last_inserted_text
    cue, message.held_cue = message.held_cue, ""
    if cue and cue[-1] not in ".?!,;:":
        cue += ","
    if cue.endswith(","):
        text = word_cases.first_lowercased(text, uncapitalise)  # "No wait, four", not "Four"
    said = f"{cue} {text}" if cue else text
    joined = prev + ("" if prev[-1:].isspace() else " ") + said
    fixed = ai_cleanup.fix_self_corrections(joined, live.ai_engine, keep_um)
    if fixed == joined or not fixed.strip():
        return said, "", None
    if message.cancelled:
        # Esc while the AI worked: the phrase before stays as it is.
        logger.info("Correction across a pause skipped: the recording was cancelled")
        return said, "", None
    erased = delivery.erase_typed(prev)
    if erased is None:
        return said, "", None
    if not erased.whole:
        return said, "", erased.where
    logger.info("AI cleanup fixed a self-correction across a pause")
    return _started_like(prev, fixed, uncapitalise), prev, erased.where


def _started_like(prev: str, fixed: str, uncapitalise) -> str:
    """*fixed*, typed in place of *prev*, starting the way *prev* did: its
    leading space (one fitted in front, sentence_fit) and its small first
    letter where it carried a sentence on and *uncapitalise* allows."""
    body = fixed.lstrip()
    if prev.lstrip()[:1].islower():
        body = word_cases.first_lowercased(body, uncapitalise)
    return prev[:len(prev) - len(prev.lstrip())] + body


def _type_boundary(message, pending: dict, tail: str, injection_mode: str) -> None:
    """Type what goes between a held-back chunk and what follows it, as part
    of *message*, the one the chunk is in."""
    if not tail:
        return
    last_dictation.remember_boundary(tail, message)
    # Only into the phrase's window: the context pass before this can take a while.
    # A failure here costs only the mark or space: the phrase that follows,
    # not yet in Recent Dictations, must still be typed and kept, unless it
    # was refused for a password field (pipeline).
    # Auto mode types it: a key or two take milliseconds where a paste can
    # take a third of a second (wl-copy's window on GNOME), and the phrase
    # that follows waits for them. Not through an input method, which could
    # turn a "." into "。": pasted, it goes past one.
    typed = injection_mode.lower() == "auto" and not keyboard_layout.input_method_in_use()
    mode = "type" if typed else injection_mode
    if typed:
        # Else delivery's configured='type' reads as Keystroke Typing chosen.
        logger.info("Chunk boundary: typed with keys, as Auto types a mark or space")
    try:
        outcome = delivery.inject_text(tail, mode, into=pending["where"], message=message)
    except Exception as e:      # a bug in delivery: the next phrase goes on
        logger.error(f"Typing the mark between two phrases failed: {error_without_words(e)}")
        outcome = "failed"
        # The message is missing its mark now: it isn't sent, by itself or
        # by a "press enter" said after it.
        message.add(outcome, None)
    ok = outcome == "ok"
    if not ok:
        logger.warning(f"The mark or space between two phrases wasn't typed ({outcome})")
    last_dictation.remember_shown(tail, True, ok, message)
    if ok and rs.state.last_inserted_text:
        # Undo and "delete last sentence" then see the whole chunk, unless
        # the focus moved as the mark went in (delivery forgot it then).
        rs.state.last_inserted_text = pending["typed"] + tail


# A phrase this short that the context pass hears as "press enter" is taken
# as "press enter": alone it's barely a second of audio, and Parakeet heard
# "Press center." where both together read "... to say. Press enter."
ENTER_IN_CONTEXT_MAX_WORDS = 3

# A phrase this short (seconds) is typed as the context pass heard it when
# that pass heard fewer words: alone, the engine can make a sentence up
# around a word or two (chunk_text.words_in_context).
SHORT_CHUNK_S = 2.0


def resolve_boundary(message, audio_f32, language, injection_mode, raw="",
                     auto_period=True) -> str:
    """The next chunk of *message*'s recording has arrived: decide the mark
    held back after the last one, from the engine hearing both chunks
    together, and type it. Returns
    the chunk's text: "press enter" when only the context pass heard that,
    and for a very short chunk the words the context pass heard."""
    pending, message.held_mark = message.held_mark, None
    if focused_window.changed(pending["where"], focused_window.look()):
        # The user switched windows during the pause: that phrase's mark
        # belongs at its end, in the other window, not at the start of this
        # one ("? What's next?"). This window starts afresh.
        logger.info("Chunk boundary: another window has the focus now; "
                    "its mark stays with its phrase")
        rs.state.continue_mid_sentence = False
        message.sentence_audio = []     # its sentence ended there
        return raw
    found, joint = heard_in_context(pending, audio_f32, language)
    mark = _mark_not_heard(pending["mark"], raw) if found is None else found
    enter = (raw and len(raw.split()) <= ENTER_IN_CONTEXT_MAX_WORDS
             and not _key_said(raw) and _key_said(joint) == "ENTER")
    if enter:
        # The sentence ends here, as it would after "press enter" said
        # clearly (flush_boundary): its mark, and no space to send.
        mark = _mark_at_the_end(mark, auto_period)
    # A period put here for "press enter", where the engine heard no mark, is ours.
    may_change = pending.get("may_change", False) or not pending["mark"]
    mark = heard_whole_mark(message, mark, None, language, may_change)
    if message.cancelled:
        # Esc while the engine heard both phrases, or the whole sentence
        # (passes that can take seconds): nothing more goes in, the mark included.
        logger.info("Chunk boundary not typed: the recording was cancelled")
        return raw
    if enter:
        logger.info(f"Heard \"press enter\" in context ({live.loggable(raw)} alone)")
        _type_boundary(message, pending, _last_mark(mark, pending["typed"]), injection_mode)
        rs.state.continue_mid_sentence = False
        return "press enter"
    if joint and len(audio_f32) <= SHORT_CHUNK_S * engine.SAMPLE_RATE:
        raw = _short_phrase_in_context(raw, pending["raw"], joint)
    _type_boundary(message, pending, (mark + " ") if mark else " ", injection_mode)
    # Lowercase on after a comma or no mark; a sentence end starts afresh.
    rs.state.continue_mid_sentence = mark not in SENTENCE_ENDS
    # "do you think ... feature" (pause) "to make it work better": the engine
    # heard a question before the pause and a sentence going on across it,
    # so the question ends where this phrase does.
    message.question_open = pending["mark"] == "?" and mark not in SENTENCE_ENDS
    return raw


def whole_sentence_samples() -> int:
    return int(WHOLE_SENTENCE_S * engine.SAMPLE_RATE)


def keep_sentence_audio(message, audio_f32) -> None:
    """A phrase of *message* went in (rs.state.last_inserted_where says
    where) without ending its sentence: keep its audio for the sentence's
    final mark (heard_whole_mark). One that went into another window than
    the phrases kept before it begins a sentence there."""
    where = rs.state.last_inserted_where
    if message.sentence_audio and focused_window.changed(message.sentence_where, where):
        message.sentence_audio = []
    if not message.sentence_audio:
        message.sentence_where = where
    message.sentence_audio = _newest(message.sentence_audio + [audio_f32])


def _newest(parts: list) -> list:
    """*parts* (audio) cut to their newest WHOLE_SENTENCE_S, a copy of the
    part it cuts into, so the rest of a long phrase isn't kept with it. A
    sentence longer than that loses its start, often where a question says
    so: the period then stays."""
    kept, room = [], whole_sentence_samples()
    for part in reversed(parts):
        if len(part) >= room:
            if room:
                kept.append(part[len(part) - room:].copy())
            break
        kept.append(part)
        room -= len(part)
    return kept[::-1]


def heard_whole_mark(message, mark: str, last_audio, language, may_change=True) -> str:
    """The final mark of a sentence of *message* that ends now: *mark*, or
    "?" for a period ending a sentence said over pauses that, heard whole,
    is a question. Each phrase was heard alone, so in "don't you think it
    would be smart" (pause) "to pick more than one" the last, a statement
    on its own, got a period. Only a period is ever changed, and only to a
    question mark, and only on Parakeet, whose marks over joined phrases
    were measured. *last_audio* is its last phrase, when that isn't kept
    (keep_sentence_audio); *may_change* is False for a period that isn't
    the engine's (chunk_text.engine_period). The sentence's kept audio goes
    once it ends, and isn't heard when the focus is known to be in another
    window now. Where the desktop can't say which window has the focus
    (GNOME without the extension, two windows of one app on COSMIC), a
    sentence carried on in another window is heard with the one before.
    """
    if mark not in SENTENCE_ENDS:
        return mark
    kept, message.sentence_audio = message.sentence_audio, []
    if (mark != "." or not may_change or not kept or message.cancelled
            or not engine.is_parakeet()
            or focused_window.changed(message.sentence_where, focused_window.look())):
        return mark
    parts = _newest(kept + ([] if last_audio is None else [last_audio]))
    if len(parts) < 2:
        return mark
    try:
        # Joined as cut, with no silence put between: each phrase keeps a
        # little of its pause, and with half a second more Parakeet heard
        # each pause as a sentence end ("... holiday items? Depending on ...
        # buying for.").
        heard = engine.transcribe(np.concatenate(parts), language) or ""
    except Exception as e:
        logger.warning("Couldn't hear the sentence whole for its final mark: "
                       f"{type(e).__name__}")
        return mark
    # "..., press enter" said at its end isn't part of the sentence.
    if not _without_key(heard).rstrip().endswith("?"):
        return mark
    logger.info("Heard whole, the sentence said over pauses is a question: it ends with ?")
    return "?"


def end_sentence(text: str, raw: str, message, last_audio, language) -> str:
    """*text*, the last phrase of *message* typed so far (*raw* as heard),
    with its final period a question mark when the sentence it ends, heard
    whole, is a question (heard_whole_mark). Only a period the engine put
    after the last word heard: not one the speaker dictated, nor "..." or
    "p.m."."""
    core = text.rstrip()
    if not core.endswith(SENTENCE_ENDS):
        return text
    if not engine_period(core, raw):
        message.sentence_audio = []
        return text
    mark = heard_whole_mark(message, ".", last_audio, language)
    return core[:-1] + mark + text[len(core):]


def heard_in_context(pending: dict, audio_f32, language):
    """(the mark between the held-back phrase and this one, "" for none,
    what the engine heard of both together). The mark is None where that
    doesn't tell: the engine can't be asked, or heard other words."""
    found, joint = None, ""
    try:
        gap = np.zeros(int(JOINT_GAP_S * engine.SAMPLE_RATE), dtype=np.float32)
        joint = engine.transcribe(np.concatenate(
            [pending["audio"], gap, audio_f32[:context_samples()]]), language) or ""
        found = boundary_mark(pending["raw"], joint)
        logger.info(f"Chunk boundary: {pending['mark']!r} alone, {found!r} in context")
    except Exception as e:
        logger.warning(f"Couldn't hear the chunk boundary in context: {type(e).__name__}")
    return found, joint


def _mark_not_heard(held: str, raw: str) -> str:
    """The mark between two phrases that hearing them together didn't tell:
    the one the engine ended the first with (*held*), but no period before a
    phrase (*raw*) it heard as the middle of a sentence (heard_small)."""
    return "" if held == "." and heard_small(raw) else held


def _mark_at_the_end(mark: str, auto_period: bool) -> str:
    """The mark ending a sentence nothing follows: *mark*, with the
    auto-period for none, or for a comma Parakeet put at the pause, as at
    the end of a whole dictation."""
    unfinished = not mark or mark == "," and engine.is_parakeet()
    return "." if auto_period and unfinished else mark


def _short_phrase_in_context(raw: str, before: str, joint: str) -> str:
    """A very short phrase as the context pass heard it, when that heard
    fewer words of it than the engine did alone; else *raw*. Whether to
    press a key stays resolve_boundary's "press enter" rule's call."""
    heard = words_in_context(before, joint) or ""
    if (0 < word_count(heard) < word_count(raw)
            and _key_said(heard) == _key_said(raw)):
        logger.info(f"Short phrase: {live.loggable(raw)} alone, {live.loggable(heard)} "
                    "in context; typing what the context heard")
        return heard
    return raw


def _last_mark(mark: str, typed: str) -> str:
    """The mark that ends a recording or a message after *typed*, the phrase
    before it: none for a full stop where Period at the end is Never, as
    dictation_text.without_final_period decides (an abbreviation's stays).
    A said full stop is never held back to be typed here."""
    if not live.no_final_period or mark != ".":
        return mark
    kept = dictation_text.without_final_period(typed + mark, "", live.command_language)
    return mark if kept.endswith(".") else ""


def flush_boundary(message, auto_period: bool, auto_space: bool, injection_mode: str,
                   language) -> None:
    """*message*'s dictation ended in a pause: type the mark held back after
    its last chunk, or the auto-period when the engine wrote none, in its
    window only."""
    pending, message.held_mark = message.held_mark, None
    if pending is None:
        return
    now = focused_window.look()
    if focused_window.changed(pending["where"], now):
        message.sentence_audio = []
        return  # the end of this sentence isn't in the window that has focus
    acting = focused_window.acts_as(now[0])
    kind = app_kind(acting) if live.adapt_to_app else ""
    mark = heard_whole_mark(message, _mark_at_the_end(pending["mark"], auto_period and not kind),
                            None, language, pending.get("may_change", False))
    if message.cancelled:
        return  # Esc while the engine heard the whole sentence
    tail = _last_mark(mark, pending["typed"]) + (" " if auto_space and not kind else "")
    # Mid-line the end goes before the next word: no period or second space
    # there. A terminal's text is its prompt, whatever the settings.
    if tail and app_kind(acting) != "terminal":
        around = keyboard_output.text_around_cursor(lambda: message.cancelled)
        if message.cancelled:
            return  # Esc during the read
        if around is not None:
            tail = sentence_fit.fit_end(tail, around[1])
    _type_boundary(message, pending, tail, injection_mode)
    keep_heard_last(message, pending["raw"], pending["audio"])


def start_afresh(message, ended=True) -> None:
    """Type at pause pressed Enter or Tab mid-recording, or "edit that"
    rewrote what was typed: what's said next in *message*'s recording reaches
    back across nothing (no held-back mark, correction, lowercase start or
    screen copy). After Enter or Tab (*ended*) the message starts over,
    and its screen copy starts in whichever window it's typed into next; a
    rewrite stays in the unsent one."""
    if ended:
        message.start_over()
        message.shown_window = None
    message.held_mark, message.question_open, message.held_cue = None, False, ""
    message.sentence_audio, message.space_fitted_off = [], False
    rs.state.continue_mid_sentence = False
    if message.shown is not None:
        message.shown = ""


def end_in_a_pause(message, beeps_on, auto_space, auto_period, injection_mode,
                   language) -> None:
    """Type at pause's recording ended in a pause, with nothing said after
    it: a held "no wait" is typed as said, the last phrase gets its mark,
    and "Send each dictation automatically" sends *message* if all of it
    went in. Nothing of it after Esc (recording.cancel_finishing)."""
    if message.cancelled:
        logger.info("Not finished: the recording was cancelled")
        return
    unfinished_edit = _drop_unfinished_edit(message, beeps_on)
    _type_held_cue(message, auto_period, auto_space, injection_mode)
    # Asked once: two asks could disagree if the focus moved between them.
    enter_sends = live.press_enter_after and not why_no_automatic_enter(
        focused_window.acts_as(focused_window.window_class()))
    cut_off = _cut_off(message, enter_sends)
    # A phrase refused for a password field isn't in, though nothing of it
    # was delivered to say so (pipeline._before_the_words, _still_wanted).
    sends = enter_sends and message.has_words and message.complete and not message.password_seen
    if sends and not cut_off:
        flush_boundary(message, auto_period, False, injection_mode, language)
        if message.cancelled:
            return      # Esc while the engine heard the whole sentence: nothing is sent
        delivery.send_automatically(" " if auto_space else "", injection_mode, message)
        start_afresh(message)
    else:
        flush_boundary(message, auto_period and not cut_off, auto_space, injection_mode,
                       language)
        if sends:
            send_countdown.say_held_back(cut_off, message)
    if not live.chunk_context_marks:
        rs.state.continue_mid_sentence = False   # it belongs to this recording
    if cut_off:
        rs.state.continue_mid_sentence = True    # what's said next carries it on
    if not unfinished_edit:                   # that one beeped its cancel
        beeps.beep(beeps_on, *READY_BEEP)


def _type_held_cue(message, auto_period, auto_space, injection_mode) -> None:
    """A "no wait" held back at the end of *message*, nothing said after it:
    typed as said, where the phrase before it went, as its mark
    (flush_boundary), and kept in Recent Dictations and the screen copy
    voice editing reads, as every phrase is (pipeline._deliver)."""
    if not message.held_cue:
        return
    cue, message.held_cue = message.held_cue, ""
    if auto_period and cue[-1] not in ".?!":
        cue += "."
    said_before = last_dictation.remember_said(cue, True, message)
    outcome = delivery.inject_text(cue + (" " if auto_space else ""), injection_mode,
                                   into=rs.state.last_inserted_where, message=message)
    if outcome == "password_field":
        last_dictation.unsay(message, said_before)
    last_dictation.remember_shown(rs.state.last_inserted_text, True, outcome == "ok", message)


def _drop_unfinished_edit(message, beeps_on) -> bool:
    """"edit that", a pause, and nothing more: what to change never came,
    and *message* isn't sent as it was. True when that's what happened."""
    if message.edit_waiting is None:
        return False
    message.edit_waiting = None
    notices.edit_problem("edit_that_what", beeps_on)
    message.add("failed", None)
    return True


def _cut_off(message, enter_sends: bool) -> str:
    """The word *message* was cut off on as the key came up ("and"), with
    "Send each dictation automatically" on, or "". Then it gets no period,
    as a whole dictation does (key_commands.auto_send), and the log says the
    Enter was held back only where one would have gone (*enter_sends*: the
    setting on, in a window where Enter sends; why_no_automatic_enter)."""
    cut_off = message.ends_on if live.press_enter_after else ""
    if cut_off:
        if enter_sends:
            log_held_back(cut_off)
        if message.held_mark is not None:
            message.held_mark["mark"] = ""
    return cut_off


def _key_said(text: str) -> str:
    """The key a closing "press enter" or "press tab" in *text* asks for, in
    the command language too ("Enter drücken"); "" for none."""
    return split_key_command(text, live.command_language)[1]


def _without_key(text: str) -> str:
    """*text* without a closing "press enter" or "press tab"."""
    return split_key_command(text, live.command_language)[0]
