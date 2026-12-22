"""The dictation pipeline: from a recording's audio to text in the focused
window. Transcribe, drop what isn't speech, run what was said as a command
("undo that", "press enter", "edit that") or shape it into text, type it,
then press the key said after it or send it automatically. Type at pause
runs each phrase through here too (type_at_pause.py)."""
import functools
import re
import time
from collections.abc import Callable
from typing import NamedTuple

import numpy as np

from . import (
    beeps,
    delivery,
    delivery_notices,
    dictation_text,
    dictation_worker,
    engine,
    failed_dictations,
    focused_window,
    history,
    keyboard_output,
    language_offer,
    last_dictation,
    modifier_hotkeys,
    mouse_grid,
    notices,
    recording,
    resampling,
    send_countdown,
    sentence_fit,
    silence,
    spoken_quotes,
    text_language,
    type_at_pause,
    voice_actions,
    voice_commands,
    voice_edit,
    voice_edit_rules,
    word_cases,
)
from . import live_settings as live
from . import notify as notify_module
from . import recording_state as rs
from .beeps import CANCEL_BEEP, READY_BEEP
from .chunk_text import carry_question, engine_period, hold_back_boundary
from .i18n import tr
from .key_commands import auto_send, ends_unfinished, split_key_command
from .language_limit import chosen_languages, heard_in, possible_languages
from .logger import error_without_words, setup_logger
from .normalize import LINE_BREAK, plain_for_app, without_french_spaces
from .window_classes import app_kind, tab_may_send, why_no_automatic_enter

logger = setup_logger(__name__)


def _shortened(text, limit):
    """*text* cut to *limit* characters for a notification, with … if cut."""
    return f"{text[:limit]}{'…' if len(text) > limit else ''}"


def press_said(key: str, chunk_role, after_words: bool = False, message=None) -> None:
    """Press the key said at the end of a dictation ("press enter"). In Type
    at pause that ends the message, and what's said next starts afresh; not
    pressed (a key stuck down), the message is still in the box, to carry
    on in and for "edit that" to reach whole. In Claude Desktop "press tab"
    types four spaces, as a tab said mid-sentence does there: its Tab key
    jumps to the Send button, and the next space typed would press it; after
    words, they go where the Tab would. A password field there gets the
    real Tab: spaces would be refused.

    *after_words*: words of *message* (the recording's) were delivered
    first, or tried, and the key goes only where they went, and only if all
    of them did (send_countdown.press_where_sent), as an automatic Enter
    does. Said alone it goes wherever the focus is: people type a password
    by hand, then say "press enter" to log in; Esc a moment before stops it
    at its first key (keyboard_output.until_cancelled), and says so itself."""
    why = f'said "press {key.lower()}"'
    if (key == "TAB" and tab_may_send(focused_window.window_class())
            and not focused_window.is_password()):
        if after_words:
            outcome = send_countdown.type_where_sent("    ", key, message,
                                                     delivery.type_onto_dictation)
        else:
            # Not onto the last dictation's undo record: that may be in
            # another window, and "undo that" here would count its text.
            with keyboard_output.until_cancelled(message):
                outcome = delivery.inject_text("    ", "type")
        if outcome not in (None, "ok", "cancelled"):
            logger.warning(f"Tab not typed as four spaces ({outcome})")
            if outcome == "key_held":
                notify_module.notify(*delivery_notices.key_not_pressed(key))
        return
    if after_words:
        pressed = send_countdown.press_where_sent(key, why, message, delivery.press_key)
    else:
        with keyboard_output.until_cancelled(message):
            pressed = delivery.press_key(key, why)
    if pressed and chunk_role is not None:
        type_at_pause.start_afresh(message)


def _after_the_words(outcome: str, said: str, press: str, space: str, chunk_role,
                     beeps_on: bool, injection_mode: str, message) -> None:
    """What follows a dictation's words, by delivery.inject_text's *outcome*: a
    notice when they didn't all go in; else the key *said* after them, or
    the automatic send's Enter when *press*. *space* is the auto-space left
    off before the key."""
    if outcome == "cancelled" or (outcome == "partial" and message.cancelled):
        return              # Esc said so itself (recording.cancel_finishing)
    if outcome in delivery_notices.NOTICES:
        notices.report_undelivered(outcome, beeps_on)
    elif said:
        press_said(said, chunk_role, after_words=True, message=message)
    elif press:
        delivery.send_automatically(space, injection_mode, message)
        if chunk_role is not None:
            type_at_pause.start_afresh(message)


class _Capitals(NamedTuple):
    """The rules for a capital the engine gave a word of this dictation only
    for a sentence start (word_cases.lowercased set up for it, or None to
    keep every capital), by where the word is.

    after_comma: the word after a said comma; the English list answers in
    any language that doesn't give nouns capitals, so a name keeps its own.
    fitting: the first word fitted into the sentence at the cursor, or
    carried on across a pause (Type at pause): the list where the dictation
    may be English, else any word but I, an acronym and Your Words; where
    nouns have capitals, only a word seldom or never a noun ("und Dann" and
    "ganz Gut" go small, "und Hand" keeps its capital; with English, "you
    Very much" goes small too).
    carrying_on: the first word after an unfinished sentence, the last
    dictation's or a Type at pause phrase's: as fitting."""
    after_comma: Callable[..., str] | None
    fitting: Callable[..., str] | None
    carrying_on: Callable[..., str] | None


def _languages(language: str | None) -> frozenset[str]:
    """The languages a dictation in *language* (None: auto-detect's) may be
    in, by the settings the service runs on, the ones its engine was given
    (language_limit.possible_languages)."""
    return possible_languages(live.settings, language)


def _context_languages(language: str | None, languages: frozenset[str]) -> frozenset[str]:
    """English and German, those of them the text at the cursor may pick for
    the first word's rules (text_language): the ones the user dictates in
    (*language*, else the auto-detect list), or with neither set both, when
    the dictation may be in either (*languages*, from the settings), so a
    Danish user's "der" can't take their text for German."""
    chosen = chosen_languages(live.settings, language)
    if chosen is None:
        chosen = text_language.LANGUAGES if languages & text_language.LANGUAGES else frozenset()
    return chosen & text_language.LANGUAGES


def _capitals(languages: frozenset[str]) -> _Capitals:
    """_Capitals for a dictation that may be in *languages*, with Your Words
    as they are now: taken once, when its work starts, so a setting changed
    while the AI works can't give its steps different rules."""
    nouns = sentence_fit.capitalised_nouns(languages)
    rule = functools.partial(word_cases.lowercased, your_words=tuple(live.words))
    english = functools.partial(rule, english="en" in languages)
    if nouns:
        seldom_nouns = functools.partial(english, nouns=True)
        return _Capitals(after_comma=None, fitting=seldom_nouns, carrying_on=seldom_nouns)
    return _Capitals(after_comma=rule, fitting=english, carrying_on=english)


class _Job(NamedTuple):
    """One dictation's (or Type at pause phrase's) settings, as they were
    when its work was queued or, for *languages* and *capitals*, started,
    then heard (_in_the_language_heard). *context_languages*: those the
    text at the cursor may pick for the first word's capital (_fitting_rule).
    *heard*: the language Whisper said it heard, empty where it didn't say."""
    beeps_on: bool
    smart_quotes: bool
    notify_on: bool
    language: str | None
    auto_space: bool
    auto_period: bool
    injection_mode: str
    chunk_role: str | None
    message: rs.Message
    languages: frozenset[str]
    capitals: _Capitals
    context_languages: frozenset[str]
    heard: frozenset[str] = frozenset()


class _Words(NamedTuple):
    """A dictation's words shaped for typing, and what goes with them."""
    text: str
    raw: str                # as heard, with the key said after it taken off
    said: str               # the key said after the words ("ENTER", "TAB" or "")
    press: str              # the key pressed after them: *said*, or the automatic Enter
    space_left_off: str     # the auto-space left off before that key
    taken_back: str         # the phrase backspaced for a correction across a pause
    held_mark: str | None   # the mark held back for the next phrase to decide
    held_back: str          # the word ("and") the automatic Enter was held back on, or ""
    cut_off: str            # the word ("and") they were cut off on: what's said next carries on


def transcribe_and_inject(frames, rec_sr, beeps_on, smart_quotes, notify_on,
                          language=None, auto_space=True, auto_period=True,
                          injection_mode="type", chunk_role=None, *, message):
    """The slow half of stopping, on the dictation worker: transcribe the
    captured audio and type the text. It touches no GTK (the indicator was
    already hidden in recording.finish_capture), so it can run off the
    hotkey loop and the GTK loop both.

    *chunk_role* is set for chunked dictation (chunking.py): "middle" for a
    chunk cut at a pause while recording goes on (no beep, no notice, silence
    dropped quietly), "last" for the rest after the stop (the usual READY beep,
    even when it holds no speech, since earlier chunks were typed).

    *message* is the recording's (recording_state.Message), taken when its
    work was queued, so a recording started meanwhile can't change where
    this one's Enter may go."""
    languages = _languages(language)
    job = _Job(beeps_on, smart_quotes, notify_on, language, auto_space, auto_period,
               injection_mode, chunk_role, message, languages, _capitals(languages),
               _context_languages(language, languages))
    t0 = time.time()
    logger.info("Recording stopped, starting transcription")
    message.look_for_password()
    unheard = None      # the audio while the engine has it: kept if it fails there
    try:
        # Once before the engine hears it, once after: a phrase can be
        # queued or transcribed when Esc cancels its recording.
        audio_f32 = None if _cancelled(job) else _audio_to_hear(frames, rec_sr, job)
        unheard = audio_f32
        raw = heard = None if audio_f32 is None else _hear(audio_f32, job, t0)
        held = engine.letters_held_back()
        unheard = None
        if raw is None or _cancelled(job):
            return
        job = _in_the_language_heard(job, raw)
        raw, in_password = _before_the_words(raw, audio_f32, job)
        # Again after the context pass, which can take seconds: no command
        # runs and no key is pressed for a cancelled recording.
        if raw is None or _cancelled(job):
            return
        # "literal open Firefox" types "open Firefox". Read before a command
        # runs or the mouse grid closes: "literal five" types "five" while
        # the grid shows.
        as_words = voice_actions.typed_as_words(raw)
        if _ran_as_command(raw, job):
            # "undo that", "clear everything": the words kept for the
            # sentence's final mark may be gone from the screen.
            job.message.sentence_audio = []
            return
        if _type_the_words(as_words, in_password, audio_f32, job):
            language_offer.notice(heard, job.message, held)
    except Exception as e:
        # The error's text can quote the words: the notice shows it to the
        # user, and the log leaves it out.
        logger.error(f"Transcription error: {error_without_words(e)}")
        _failed(e, job, unheard)
    finally:
        if chunk_role != "middle":
            # After the words, never before them: keyboard options changed
            # since the start count from the next press of the key.
            modifier_hotkeys.read_compose_keys()


def _failed(error: Exception, job: _Job, unheard) -> None:
    """A dictation that failed with *error*: the cancel beep and a notice.
    *unheard* is the audio the engine failed on, kept to hear again where it
    may be (_keep_failed); None when it failed elsewhere, after the words were
    heard, which would come back a second time. A Type at pause phrase lost
    here leaves a hole in its message: no automatic Enter."""
    job.message.add("failed", None)
    # The cancel beep and a notice whatever the notifications setting,
    # like notices.report_undelivered: nothing was typed, and the "done"
    # beep would sound like it worked.
    beeps.beep(job.beeps_on, *CANCEL_BEEP)
    kept = unheard is not None and _keep_failed(unheard, job)
    notify_module.notify(tr("Transcription failed"), _shortened(str(error), 120)
                         + (f"\n{failed_dictations.KEPT_NOTE}" if kept else ""))
    if unheard is not None:
        failed_dictations.ready_to_retry.clear()


def _in_password(message: rs.Message) -> bool:
    """Whether the phrase was said into a password field: the one with the
    focus as the recording or the engine started (Message.look_for_password),
    one live text found, or the one now, which then counts for its later
    phrases too."""
    if not message.password_known() and focused_window.is_password():
        message.password_seen = True
    return message.password_seen


def _keep_failed(audio_f32, job: _Job) -> bool:
    """Keep the audio the engine failed on to hear again (failed_dictations);
    whether it was. Not a cancelled recording's, nor one said into a password
    field the accessibility bus recognises: Recent Dictations keeps no words
    said there, then or now (_in_password). Esc later on the recording
    deletes it (Message.kept)."""
    in_password = not job.message.cancelled and _in_password(job.message)
    # Esc may come while the password check waits on the accessibility bus.
    if in_password or job.message.cancelled:
        return False
    path = failed_dictations.keep(audio_f32.astype(np.float32).tobytes(), job.language or "")
    if path is None:
        return False
    job.message.kept.append(path)
    # Esc while it was written: recording.cancel_recording may have looked
    # at Message.kept before it was there.
    if job.message.cancelled:
        failed_dictations.discard(path)
        return False
    return True


def hear_kept_dictation(cfg) -> None:
    """Hear a dictation the engine failed on again (failed_dictations), on
    the dictation worker: its words go into Recent Dictations below the
    newest entry, so Paste Last Dictation still types that one, with a
    notice. They're never typed, and no command in them runs: the window
    they were said for may be gone. If the engine fails again, the worker
    logs it and the next try waits until a dictation is heard."""
    if rs.state.is_recording:       # started since the tick looked: it goes first
        return
    if failed_dictations.worn_out():
        notify_module.notify(tr("A dictation TuxTalk kept is deleted"),
                             tr("It still couldn't be turned into text when it was tried "
                                "again. Please say it again."))
    kept = failed_dictations.next_try()
    if kept is None:
        return
    # Set again once its words are shaped: a try that fails on the way, in
    # the engine or after it, waits for a dictation to be heard first.
    failed_dictations.ready_to_retry.clear()
    failed_dictations.hearing.set()
    try:
        raw = engine.transcribe(np.frombuffer(kept.samples, dtype=np.float32), kept.language)
    finally:
        failed_dictations.hearing.clear()
    words = _words_heard_again(raw, kept.language, cfg)
    failed_dictations.ready_to_retry.set()
    if not words:
        failed_dictations.discard(kept.path)
        notify_module.notify(tr("Nothing to keep from a dictation TuxTalk kept"),
                             tr("It was heard again and left no words for Recent Dictations, "
                                "so it's deleted."))
    elif history.add_older(words, lambda: failed_dictations.still_kept(kept.path),
                           kept.kept_at):
        failed_dictations.discard(kept.path)
        notify_module.notify(tr("What you said is in Recent Dictations"),
                             tr("It couldn't be transcribed before; now it was. Click it in "
                                "the TuxTalk menu's Recent Dictations to copy it."))
    elif failed_dictations.still_kept(kept.path):
        # Not saved, the list held elsewhere: it waits for the next try, this
        # one handed back, and for a dictation heard first, or the engine
        # would hear it again for nothing while the list stays held. (Gone,
        # a Clear History took it meanwhile: nothing's left to do.)
        failed_dictations.untry(kept)
        failed_dictations.ready_to_retry.clear()


def _words_heard_again(raw, language: str, cfg) -> str:
    """A kept dictation's words, *raw* as the engine heard them again, shaped
    as they'd have been typed: the text rules of the language Whisper heard
    (else those of *language*, its setting), no full stop before a "press
    tab" said after them (_shape_text), and no AI. "" when none were said."""
    words, said = split_key_command(raw or "", live.command_language)
    if not words.strip():
        return ""
    heard = heard_in([raw])
    languages = heard or _languages(language)
    return dictation_text.prepare_text(
        words, cfg.smart_quotes, cfg.auto_period and said != "TAB", cfg.auto_space, ai=False,
        settings=live, after_comma=_capitals(languages).after_comma, languages=languages,
        heard=heard)


def _type_the_words(as_words: str, in_password: bool, audio_f32, job: _Job) -> bool:
    """A dictation that wasn't a command: its words shaped and typed, then
    the key said after them; whether words were typed. A tone said at their
    end ("..., make that formal") rewrites a whole dictation before it's
    typed; in Type at pause, whose earlier phrases are on screen already, it
    changes the recording there once this last phrase is in, as "edit that"
    does, and only a key said after the tone sends it then, once it's changed."""
    raw, said = split_key_command(as_words, live.command_language)
    raw, tone = _tone_said(raw, job)
    on_screen = bool(tone) and job.chunk_role is not None
    # On screen, a key said after the tone waits for the change to be made.
    said_after_edit, said = (said, "") if on_screen else ("", said)
    # The AI can change what a sentence means ("under a van" made formal
    # came out "under the influence"), so a rewrite is never sent before the
    # user has read it: no automatic Enter. A key said with the tone is theirs.
    key = ("", "", "") if tone and not said else _key_to_press(raw, said, job)
    if _nothing_to_type(raw, said, in_password, job):
        return False
    carried = rs.state.continue_mid_sentence
    around = _read_cursor(job)
    typed = False
    try:
        if not job.message.has_words:
            job.message.edges = _edges(around)
        words = _shape_text(raw, said, key, job)
        if words is None:
            return False
        as_said = ""
        if tone and not on_screen:
            words, as_said = _restyled(words, tone, job)
        # Before _still_wanted: hearing the whole sentence takes a moment too.
        words = _end_of_sentence(words, audio_f32, job)
        # Last, once a question carried across a pause or a rewrite has the end.
        words = words._replace(text=_final_period_as_set(words, job))
        if not _still_wanted(words, job):
            return False
        words = _fit_to_cursor(words, around, job)
        _tell_done(words.text, job)
        typed = _typed(words, as_said, audio_f32, job)
        if on_screen:
            _tone_on_screen(tone, said_after_edit, job)
        return typed
    finally:
        # Nothing typed (Esc, a held "no wait"): the next dictation carries
        # on from the last one as if this hadn't been read for.
        if not typed and not rs.state.continue_mid_sentence:
            rs.state.continue_mid_sentence = carried


def _tone_on_screen(tone: str, said: str, job: _Job) -> None:
    """A Type at pause recording on screen changed in *tone* (edit that),
    then the key *said* after it pressed, once it's changed; nothing after Esc."""
    if (not job.message.cancelled
            and voice_edit.edit_last_dictation(tone, job.beeps_on, job.injection_mode,
                                               job.message)
            and said and not job.message.cancelled):
        press_said(said, job.chunk_role, after_words=True, message=job.message)


def _nothing_to_type(raw: str, said: str, in_password: bool, job: _Job) -> bool:
    """Whether the dictation ends here with nothing typed: "press enter" or
    "press tab" said alone just presses the key, and in a password field
    nothing else gets past this, as when a mouse command was let through
    but its grid closed before it ran, or a "click" and a name named
    nothing (the words aren't seen by the AI either)."""
    if said and not raw.strip():
        _press_alone(said, in_password, job)
        return True
    if in_password:
        notices.password_field_refused(job.beeps_on)
        return True
    return False


def _cancelled(job: _Job) -> bool:
    """Whether the recording *job* is part of was cancelled."""
    if job.message.cancelled:
        logger.info("Not typed: the recording was cancelled")
    return job.message.cancelled


def _read_cursor(job: _Job) -> tuple[str, str] | None:
    """The text on either side of the cursor, for _fit_to_cursor; None in a
    terminal (its "text" is the prompt and what scrolled by), for a Type at
    pause phrase after one this recording typed, but for its last
    (_after_a_phrase: only that one's end is fitted), or in an app that
    doesn't say. A password field was refused before
    this. Read before the words are shaped: when the app says, the screen
    decides whether a sentence carries on, not the last dictation
    (continue_mid_sentence), which the user may have typed after since. So
    a dictation key still held after the stop holds the shaping back too,
    not only the typing."""
    if (_after_a_phrase(job) and job.chunk_role != "last") \
            or app_kind(focused_window.acts_as(focused_window.window_class())) == "terminal":
        return None
    around = keyboard_output.text_around_cursor(lambda: job.message.cancelled,
                                                for_dictation=True)
    if around is None:
        logger.info("The app didn't say what's around the cursor: typed as heard")
    elif not _after_a_phrase(job):
        rs.state.continue_mid_sentence = False
    return around


def _after_a_phrase(job: _Job) -> bool:
    """Whether this is a Type at pause phrase after one its recording typed:
    its start carries on from that one (continue_mid_sentence), and only
    the text after the cursor is sure to be the app's yet."""
    return job.chunk_role is not None and job.message.has_words


def _fit_to_cursor(words: _Words, around: tuple[str, str] | None, job: _Job) -> _Words:
    """*words* fitted into the sentence at the cursor (sentence_fit), *around*
    it; as they are when the app didn't say. Where the dictation may be in a
    language that capitalises its nouns, only a first word that is seldom or
    never a noun loses its capital (_fitting_rule)."""
    if around is None:
        return words
    if _after_a_phrase(job):
        return words._replace(text=sentence_fit.fit_end(words.text, around[1]))
    return words._replace(text=sentence_fit.fit(words.text, *around, _fitting_rule(around, job)))


def _fitting_rule(around: tuple[str, str], job: _Job):
    """The rule for the first word's capital of a dictation going between
    *around*: that of the language the text is plainly in, English or
    German (text_language), where it may be (_context_languages); else the
    dictation's own (_capitals). A word or two said on their own can't tell
    the engine their language ("ganz" heard as English, "very" as German),
    and Parakeet never says, but the sentence they go into can."""
    context = text_language.of(*around)
    if context in job.context_languages:
        logger.info(f"Capitals: {context}, the language of the text at the cursor")
        # English words said into German text ("Really cool") still go by
        # English's never-nouns when the dictation may be English.
        return _capitals(frozenset({context}) | (job.languages & {"en"})).fitting
    return job.capitals.fitting


def _edges(around: tuple[str, str] | None) -> tuple[str, str] | None:
    """*around*, the text read on either side of the cursor, cut to the few
    characters correction_watch finds a dictation's ends by
    (sentence_fit.WINDOW); None when unknown."""
    if around is None:
        return None
    return around[0][-sentence_fit.WINDOW:], around[1][:sentence_fit.WINDOW]


def _final_period_as_set(words: _Words, job: _Job) -> str:
    """*words*' text without its last full stop where Period at the end is
    Never: a whole dictation's (prepare_text did it before a tone rewrite,
    which can add one), a Type at pause recording's last phrase's, and a
    middle phrase's that "press enter" sends ("press tab" leaves the box
    without one whatever the setting). Any other middle phrase's mark is
    the sentence's end between two phrases."""
    if live.no_final_period and (job.chunk_role != "middle" or words.said == "ENTER"):
        return dictation_text.without_final_period(words.text, words.raw,
                                                   live.command_language, live.commands,
                                                   live.words)
    return words.text


def _join_said_mark(text: str, job: _Job) -> None:
    """A whole dictation that starts with a mark said on its own ("question
    mark", "comma and then he left") goes in place of the space and full
    stop that end the text before it: "Is it ready?", not "Is it ready. ?";
    a full stop said, of a question or exclamation mark there too.
    Only that text as the app reports it now, read again right before the
    keys, so what was typed or clicked since counts; where the app doesn't
    say (a terminal, an app without accessibility) or text is selected,
    nothing is taken back. Inside the recording's Esc (_deliver): nothing
    is erased once it's cancelled."""
    if job.chunk_role is not None or not sentence_fit.starts_with_said_mark(text) \
            or job.message.cancelled:
        return
    where = focused_window.look()
    if app_kind(focused_window.acts_as(where[0])) == "terminal":
        return      # its "text" is the prompt and what scrolled by
    around = keyboard_output.text_around_cursor(lambda: job.message.cancelled)
    if around is None or job.message.cancelled:
        return
    tail = sentence_fit.taken_by_mark(around[0], text[0])
    # With text selected, the first Backspace would delete the selection
    # instead: the mark replaces it as typing does.
    if tail and focused_window.has_selection() is False:
        delivery.erase_typed(tail, "Fitting the mark", read_in=where)


def _still_wanted(words, job: _Job) -> bool:
    """Whether *words*, shaped for typing, may still be announced and typed.
    The AI can take seconds over them: Esc meanwhile cancels them too, and
    the focus may have moved into a password field (asked again before the
    beep and the "Transcribed" notification, which shows the words).

    A correction across a pause that has already taken the phrase before
    back (words.taken_back) goes in whatever Esc says: the phrase would
    vanish with nothing in its place. A password field still stops it, and
    then says the phrase before is gone."""
    if not words.taken_back and _cancelled(job):
        return False
    if words.text and notices.refuse_password_field(job.beeps_on):
        job.message.password_seen = True
        if words.taken_back:
            notify_module.notify(tr("A correction wasn't typed"),
                                 tr("The phrase before it was taken back. Check the text."))
        return False
    return True


def _nothing_in_chunk(what: str, job: _Job) -> bool:
    """For a chunk, handle an empty or silent one; False for a whole dictation."""
    if job.chunk_role is None:
        return False
    logger.info(f"Chunk ({job.chunk_role}) {what}; nothing typed for it")
    if job.chunk_role == "last":
        type_at_pause.end_in_a_pause(job.message, job.beeps_on, job.auto_space, job.auto_period,
                                     job.injection_mode, job.language)
    return True


def _audio_to_hear(frames, rec_sr, job: _Job):
    """The recording as float audio at the engine's rate; None, the user
    told why, when there is nothing in it to transcribe."""
    audio_f32 = resampling.frames_f32(frames)
    if audio_f32.size == 0:
        if not _nothing_in_chunk("had no audio", job):
            logger.info("No audio captured, so nothing was typed")
        return None
    if rec_sr != engine.SAMPLE_RATE:
        audio_f32 = resampling.resample(audio_f32, rec_sr, engine.SAMPLE_RATE)

    # A second or more of pure digital silence: the microphone is muted,
    # unplugged or dead, not a quiet room. Say so instead of typing nothing.
    if silence.is_dead_mic(audio_f32, engine.SAMPLE_RATE):
        beeps.beep(job.beeps_on, *CANCEL_BEEP)
        notices.warn_silent_mic()
        return None

    # A quick tap of the key with nothing said: speech engines can invent
    # a word ("Thank you.") in a fraction of a second of room noise.
    # Both stop with the cancel beep, as a too-short F8 tap and the
    # hands-free "nothing said" stop do: silence there read as broken.
    if silence.is_speechless_tap(audio_f32, engine.SAMPLE_RATE):
        if not _nothing_in_chunk("had no speech", job):
            logger.info(f"Skipped {len(audio_f32) / engine.SAMPLE_RATE:.2f}s with no speech in it")
            beeps.beep(job.beeps_on, *CANCEL_BEEP)
        return None
    return audio_f32


def _hear(audio_f32, job: _Job, t0: float):
    """What the engine heard; None, with the cancel beep for a whole
    dictation, when it heard nothing. It worked: a dictation it failed on
    before may be heard again (failed_dictations)."""
    raw = engine.transcribe(audio_f32, job.language)
    failed_dictations.ready_to_retry.set()
    logger.info(f"TIMING: Transcription pipeline took {time.time() - t0:.2f}s")
    if job.chunk_role is not None:
        logger.info(f"Chunk ({job.chunk_role}): {len(audio_f32) / engine.SAMPLE_RATE:.1f}s, "
                    f"raw: {live.loggable(raw)}")
    if raw:
        return raw
    if not _nothing_in_chunk("was not recognised", job):
        logger.info("Nothing recognized, so nothing was typed")
        beeps.beep(job.beeps_on, *CANCEL_BEEP)
    return None


def _in_the_language_heard(job: _Job, raw: str) -> _Job:
    """*job* with the text rules (capitals, "um") of the language Whisper
    heard *raw* in, where it says: the settings' guess can't tell an English
    dictation from a German one when both are on the auto-detect list, or
    when nothing limits it. Parakeet doesn't say: the guess stays."""
    heard = heard_in([raw])
    if not heard or heard == job.languages:
        return job._replace(heard=heard)
    logger.info(f"Text rules: {', '.join(sorted(heard))}, the language Whisper heard")
    return job._replace(languages=heard, capitals=_capitals(heard), heard=heard)


def _before_the_words(raw: str, audio_f32, job: _Job):
    """(raw, in a password field) once what goes before the words is dealt
    with; raw is None when a password field refuses them."""
    key_only = _key_alone(raw)
    # A password field gets nothing: not the words, nor what Type at
    # pause would type first (the mark held back from the last phrase, a
    # held "No wait.", backspaces for a correction), and the local AI
    # never sees them. Only "press enter" or "press tab" on its own still
    # presses the key, there and not where the phrases before went:
    # people type the password by hand, then say it to log in, or move
    # between the boxes. A command that types nothing (a click, "open
    # Firefox") goes ahead: it may be how a voice user leaves the box.
    in_password = _in_password(job.message)
    if in_password and _refused_for_password(raw, key_only, job):
        return None, True

    # Chunked dictation: the chunk before this one held back its final
    # mark; decide it now, before a command acts on what was typed.
    # Only "press tab" after the pause leaves the box without one.
    if job.chunk_role is not None and job.message.held_mark is not None:
        if key_only == "ENTER":
            # Only "press enter" after the pause: the sentence before it
            # ends here (its held-back mark, or the auto-period), with no
            # space to go out in the sent message.
            type_at_pause.flush_boundary(job.message, job.auto_period, False, job.injection_mode,
                                         job.language)
        elif not key_only:
            raw = type_at_pause.resolve_boundary(job.message, audio_f32, job.language,
                                                 job.injection_mode, raw, job.auto_period)
            # Its mark refused for a password field the focus moved to
            # meanwhile (Message.add): this phrase is said there too, as
            # the context pass left it (it can make a short one a key).
            if job.message.password_known():
                if _refused_for_password(raw, _key_alone(raw), job):
                    return None, True
                in_password = True
    return raw, in_password


def _key_alone(raw: str):
    """The key *raw* says to press when that's all it says ("press enter"),
    else a false value."""
    rest, said = split_key_command(raw, live.command_language)
    return not rest.strip() and said


def _refused_for_password(raw: str, key_only, job: _Job) -> bool:
    """Said into a password field: drop what Type at pause holds for the
    sentence, and whether the words are refused, saying so. A spoken key
    alone, or a command that types nothing, goes ahead."""
    job.message.held_mark, job.message.held_cue = None, ""
    job.message.sentence_audio = []
    if key_only or voice_actions.types_nothing(raw):
        return False
    notices.password_field_refused(job.beeps_on)
    return True


def _ran_as_command(raw: str, job: _Job) -> bool:
    """Whether the whole dictation was a command, and was run instead of
    typed. Esc a moment before stops the keys of undo and of select and
    move at the first ("clear everything" emptied the box after it)."""
    # The mouse grid and the click numbers close for anything but their own
    # words, before a command acts or the words are typed under them.
    voice_actions.close_pickers_unless_for_them(raw)
    with keyboard_output.until_cancelled(job.message):
        if (voice_commands.handle_undo(raw, job.beeps_on, job.notify_on)
                # Select and move by voice ("select the last sentence"), TuxTalk Labs.
                or voice_commands.handle_navigation(raw, job.beeps_on)
                # "fix that word": Fix a Word on the dictation before this one.
                or voice_commands.handle_fix_word(raw, job.beeps_on)
                # "remember that": the words fixed by hand in the last dictation.
                or voice_commands.handle_remember(raw, job.beeps_on)
                # "open Firefox", "new tab" (TuxTalk Labs). A phrase cut at a
                # pause ends its recording when the command acted: what was
                # said after it is dropped, even once the key is up.
                or voice_commands.handle_voice_action(
                    raw, job.beeps_on, job.message if job.chunk_role == "middle" else None)):
            return True
    # "edit that, make it shorter": voice editing without its key, on what
    # was just typed (TuxTalk Labs, with voice editing on). It checks Esc
    # itself, and must undo its own selection after one.
    return voice_edit.handle_spoken_edit(raw, job.chunk_role, job.beeps_on,
                                         job.injection_mode, job.message)


def _tone_said(raw: str, job: _Job) -> tuple[str, str]:
    """(the words, the change a tone said at their end asks for, "" for
    none): "Thanks for the help, make that friendlier" (TuxTalk Labs, with
    voice editing on). Not in a phrase typed at a pause mid-recording: the
    message isn't over."""
    if not live.voice_editing or job.chunk_role == "middle":
        return raw, ""
    found = voice_edit_rules.tone_at_end(raw)
    if found is None:
        return raw, ""
    logger.info("A tone was said at the end of the dictation")
    return found


def _typed(words: _Words, as_said: str, audio_f32, job: _Job) -> bool:
    """Deliver *words*; whether they were typed. A rewrite's words *as_said*
    go in Recent Dictations first, so the rewrite is the newest: never
    typed, they'd be nowhere if the AI changed what they meant. Out again
    when a password field refused them."""
    if as_said:
        history.add_entry(as_said)
    outcome = _deliver(words, audio_f32, job) if words.text else None
    if outcome == "password_field":
        if as_said:
            history.forget(as_said)
        # Once the words are out of Recent Dictations: the look the refusal
        # started is over before the next phrase's own, as two at once
        # leave one with no answer (atspi_helper).
        job.message.password_known()
    return outcome == "ok"


def _restyled(words: _Words, instruction: str, job: _Job) -> tuple[_Words, str]:
    """A whole dictation that ended in a tone, rewritten in it before it's
    typed, and the words as said ("" when they're typed as spoken: the AI
    couldn't, and voice_edit.restyle tells the user). The spaces
    _shape_text put around the words stay where they were, and the rewrite
    is shaped for the app as they were (plain text in a terminal)."""
    # Line breaks said at either end ("new paragraph ..., make that formal")
    # stay outside what the AI rewrites: its answer came back without them.
    ends = _RE_END_BREAKS.fullmatch(words.text)
    core = ends.group(2)
    if not core:
        return words, ""
    result = voice_edit.restyle(core, instruction, job.beeps_on)
    if result is None:
        return words, ""
    # Shaped as the words were: "Git status." in a terminal fails as a command.
    kind = _plain_kind()
    result = plain_for_app(without_french_spaces(result, kind), kind)
    return (words._replace(text=words.text[:ends.start(2)] + result + words.text[ends.end(2):]),
            core.replace(LINE_BREAK, "\n"))


def _plain_kind() -> str:
    """The focused app's kind (window_classes.app_kind) where "Plain text in
    terminals and code editors" is on, else "": the text is shaped for it."""
    if not live.adapt_to_app:
        return ""
    return app_kind(focused_window.acts_as(focused_window.window_class()))


_BREAK_OR_SPACE = f"(?:{re.escape(LINE_BREAK)}| )*"
_RE_END_BREAKS = re.compile(f"({_BREAK_OR_SPACE})(.*?)({_BREAK_OR_SPACE})", re.DOTALL)


def _ending_language(job: _Job) -> str:
    """The language whose words a cut-off dictation ends on: the one Whisper
    heard, else the voice commands'. English said with German commands set
    ends on English's "an" ("Please send me an"), which German's list leaves
    out for its separable verbs."""
    heard = next(iter(job.heard), "") if len(job.heard) == 1 else ""
    return heard or live.command_language


def _key_to_press(raw: str, said: str, job: _Job):
    """(key to press after the words, the "and" they were cut off on, the
    "and" the automatic send was held back by: only where it would have
    sent). "... press enter" types the words, then a real Enter that sends
    the message or runs the command; "... press tab" moves on to the next
    box (key_commands.py). Or Enter every time, when "Send each dictation
    automatically" is on, but only at the end of the recording, not each
    phrase of Type at pause."""
    if said or not live.press_enter_after or job.chunk_role == "middle":
        return said, "", ""
    why_not = why_no_automatic_enter(focused_window.acts_as(focused_window.window_class()))
    sending, cut_off = auto_send(raw, why_not, _ending_language(job))
    # Only where it would have sent does a cut-off say why it wasn't.
    return ("ENTER" if sending else ""), cut_off, ("" if why_not else cut_off)


def _prepared(raw, job: _Job, auto_period: bool, kind: str, ai: bool) -> str:
    """dictation_text.prepare_text for *raw*, with the live settings and
    whether it carries on the last sentence. Text prepared ends that
    sentence, whether or not it's typed then (Esc, a failed delivery), as
    before; only no text at all leaves it open."""
    text = dictation_text.prepare_text(raw, job.smart_quotes, auto_period, job.auto_space,
                                       app_kind=kind, ai=ai, whole=job.chunk_role is None,
                                       settings=live, continues=_continues_sentence,
                                       after_comma=job.capitals.after_comma,
                                       carry_on=job.capitals.carrying_on,
                                       languages=job.languages, heard=job.heard,
                                       quote_open=job.message.quote_open)
    if job.chunk_role is not None:
        job.message.quote_open = spoken_quotes.left_open(raw, job.message.quote_open)
    if text:
        rs.state.continue_mid_sentence = False
    return text


def _continues_sentence() -> bool:
    """Whether this dictation carries on the sentence the last one left
    unfinished (it ended on "and", or undo took back its end): not when it
    goes to another window, where it's a new sentence (a message after
    "meet me at noon and" in KWrite mustn't begin with a small letter)."""
    return (rs.state.continue_mid_sentence
            and not keyboard_output.not_where_typed(focused_window.window_class()))


def _shape_text(raw: str, said: str, key, job: _Job):
    """The words as they'll be typed (_Words); None when a phrase is only a
    correction cue, held for the next one. *key* is _key_to_press's answer."""
    press, cut_off, held_back = key
    # Normalize text (voice commands, punctuation, spacing), plainer for a
    # terminal or code editor.
    kind = _plain_kind()
    # A pause is not a sentence end, so a middle chunk gets no auto-period
    # of its own; the last chunk (or type_at_pause.flush_boundary) ends the sentence.
    # "press enter" at the end of one does end it: the message is sent.
    # Cut off on "and": the sentence isn't over either, so no period, and
    # what's said next carries it on in lowercase. A form box left with
    # "press tab" gets none: "John", not "John.".
    chunk_period = (job.auto_period and (job.chunk_role != "middle" or said == "ENTER")
                    and not cut_off and said != "TAB")
    # A correction said after a pause ("meet at three" ... "no wait,
    # four") goes to the AI together with the phrase it corrects.
    across = type_at_pause.corrects_across_pause(raw, job.chunk_role, job.message)
    text = _prepared(raw, job, chunk_period, kind, ai=not across)
    if cut_off:
        # The engine may have put its own period after the "and".
        text = re.sub(r"\.(\s*)$", r"\1", text)
    taken_back = ""
    if across:
        corrected = _correction_or_held_cue(text, job)
        if corrected is None:
            return None
        text, taken_back = corrected
    if job.message.question_open and job.chunk_role is not None:
        job.message.question_open = False
        text = carry_question(text)
    held_mark = None
    if job.chunk_role == "middle" and live.chunk_context_marks and not said:
        text, held_mark = hold_back_boundary(text, raw)
    space_left_off = ""
    if press:
        # No auto-space before Enter or Tab: it would end up in the sent
        # message, or at the end of the box.
        # Kept for a send that's held, which types it after all.
        core = text.rstrip(" ")
        space_left_off, text = text[len(core):], core
    return _Words(text, raw, said, press, space_left_off, taken_back, held_mark, held_back,
                  cut_off)


def _end_of_sentence(words: _Words, audio_f32, job: _Job) -> _Words:
    """Type at pause: a phrase that ends its sentence gets that sentence's
    final mark from the engine hearing all of it (type_at_pause.end_sentence)."""
    if job.chunk_role is None or not words.text or words.held_mark is not None:
        return words
    return words._replace(text=type_at_pause.end_sentence(words.text, words.raw, job.message,
                                                          audio_f32, job.language))


def _press_alone(said: str, in_password: bool, job: _Job) -> None:
    """Only "press enter" or "press tab" was said: press it. Where the words
    went, and only if all of them did, a phrase refused for a password field
    too (even the first: an earlier draft in the box isn't the message);
    unless it's into the password field there now (a login): a field the
    recording found earlier says nothing about this window."""
    if job.chunk_role != "middle":
        beeps.beep(job.beeps_on, *READY_BEEP)
    logging_in = in_password and focused_window.is_password()
    said_before = job.message.has_words or job.message.password_seen
    press_said(said, job.chunk_role, after_words=said_before and not logging_in,
               message=job.message)


def _tell_done(text: str, job: _Job) -> None:
    """The ready beep and the "Transcribed" notification, at the end of a
    dictation (not after each Type at pause phrase)."""
    if job.chunk_role == "middle":
        return
    beeps.beep(job.beeps_on, *READY_BEEP)
    if job.notify_on:
        notify_module.notify(tr("Transcribed"), _shortened(text, 80))


def _correction_or_held_cue(text: str, job: _Job):
    """(text, the phrase taken back) for a phrase that corrects the one
    before the pause; None when it's only the cue ("No wait."), held for
    the next phrase, which has the corrected value."""
    from . import ai_cleanup
    if job.chunk_role == "middle" and ai_cleanup.is_bare_cue(text):
        job.message.held_cue = text.strip()
        logger.info("Chunk is only a correction cue; waiting for the next phrase")
        return None
    from .cleanup import um_is_a_word
    return type_at_pause.correct_across_pause(text, job.message, job.capitals.fitting,
                                              um_is_a_word(job.languages))


def _deliver(words: _Words, audio_f32, job: _Job) -> str:
    """Type the words into the active application, then what follows them;
    how it went, delivery.inject_text's outcome ("ok"). They go into the
    Recent Dictations list first, so they can be recovered even if typing
    lands in the wrong window or fails outright."""
    send_countdown.type_owed_space(before=words.text)
    text = words.text
    chunked = job.chunk_role is not None
    said_before = last_dictation.remember_said(text, chunked, job.message, words.taken_back)
    try:
        # Up to its first key: Esc can come while the delivery looks at the
        # window. Not a correction that took the phrase before back
        # (_still_wanted).
        with keyboard_output.until_cancelled(None if words.taken_back else job.message):
            _join_said_mark(text, job)
            outcome = delivery.inject_text(text, job.injection_mode, message=job.message)
    except Exception as e:
        # The transcription worked; only getting it into the window
        # didn't, so this is reported as undelivered, not as a
        # "Transcription error".
        logger.error(f"Injection error: {error_without_words(e)}")
        outcome = "failed"
        job.message.add(outcome, None)
    if outcome == "password_field":
        last_dictation.unsay(job.message, said_before)
    last_dictation.remember_shown(rs.state.last_inserted_text, chunked, outcome == "ok",
                                  job.message)
    job.message.ends_on = ends_unfinished(words.raw, _ending_language(job))
    if outcome == "ok":
        _keep_for_the_sentence(words, text, audio_f32, job)
    _after_the_words(outcome, words.said, words.press, words.space_left_off, job.chunk_role,
                     job.beeps_on, job.injection_mode, job.message)
    if outcome == "ok" and words.held_back:
        send_countdown.say_held_back(words.held_back, job.message)
    if outcome == "ok":
        _carry_on_after(words, text, audio_f32, job)
    if live.usage_stats and not job.message.cancelled:
        # After typing, so saving the counts never delays the text.
        # Counts only (words, seconds dictating); see stats.py. A correction
        # across a pause retypes the phrase before, counted when it went in.
        from .stats import count_words, record
        record(count_words(text), len(audio_f32) / engine.SAMPLE_RATE,
               taken_back=count_words(words.taken_back))
    return outcome


def _keep_for_the_sentence(words: _Words, text: str, audio_f32, job: _Job) -> None:
    """A Type at pause phrase went in, and its sentence goes on: the engine
    hears all of it for its final mark (type_at_pause.keep_sentence_audio).
    Kept before the key said after it is pressed: an Enter or Tab that goes
    begins the next message (type_at_pause.start_afresh), and one that
    doesn't (Claude Desktop's four spaces for Tab, a key that failed)
    leaves this phrase in the sentence."""
    if job.chunk_role == "middle" and (
            words.held_mark is not None
            or not text.rstrip().endswith(type_at_pause.SENTENCE_ENDS)):
        type_at_pause.keep_sentence_audio(job.message, audio_f32)


def _carry_on_after(words: _Words, text: str, audio_f32, job: _Job) -> None:
    """The words went in: how the next phrase or dictation carries on from
    them. Not before: one cut off on "and" that Esc kept out would make the
    next begin in lowercase."""
    if words.cut_off:
        rs.state.continue_mid_sentence = True
    if job.chunk_role == "middle" and not live.chunk_context_marks and not words.press:
        # Without the context pass the engine's own mark decides: after
        # a comma or none, the next chunk carries on lowercase.
        rs.state.continue_mid_sentence = not text.rstrip().endswith(type_at_pause.SENTENCE_ENDS)
    if words.held_mark is not None:
        # Only the end of the phrase is kept, a copy, so the rest of it
        # can go: the engine hears it with the start of the next one to
        # decide the mark between them.
        job.message.held_mark = {"mark": words.held_mark,
                                 "audio": audio_f32[-type_at_pause.context_samples():].copy(),
                                 "raw": words.raw, "typed": rs.state.last_inserted_text,
                                 "where": rs.state.last_inserted_where,
                                 # No mark held: the period, if any, is the auto-period.
                                 "may_change": (not words.held_mark or engine_period(
                                     words.text + words.held_mark, words.raw))}


def stop_recording(
    beeps_on: bool,
    smart_quotes: bool,
    notify_on: bool,
    language: str | None = None,
    auto_space: bool = True,
    auto_period: bool = True,
    injection_mode: str = "type",
):
    """Stop recording, and transcribe and type it on the dictation worker,
    after whatever an earlier recording is still typing. Only the stop
    itself (finish_capture) runs here, so the hotkey loop goes back to
    reading keys at once: a dictation key pressed while text is still being
    typed starts the next recording."""
    rec = rs.state.current
    cap = recording.finish_capture(rec, beeps_on, notify_on)
    if cap is None:
        return
    frames, rec_sr = cap
    message = rec.message
    if rec.edit_mode:
        where = focused_window.look()       # the window the edit is for

        def edit():
            # A voice edit is never one of the mouse grid's words, so it
            # closes the grid as every other dictation does (_ran_as_command).
            mouse_grid.close("a voice edit")
            voice_edit.transcribe_and_edit(frames, rec_sr, beeps_on, language,
                                           injection_mode, message, where)
        _finish(message, edit)
        return
    # Type at pause: the rest is the recording's last phrase, typed after
    # those already queued.
    chunk_role = "last" if rec.chunks_submitted else None
    if chunk_role:
        frames = recording.drop_speechless_rest(rec, frames)
    _finish(message, lambda: transcribe_and_inject(
        frames, rec_sr, beeps_on, smart_quotes, notify_on, language, auto_space,
        auto_period, injection_mode, chunk_role=chunk_role, message=message))


def _finish(message, work) -> None:
    """Queue *work*, the last part of *message*'s recording, on the dictation
    worker. Until it's done, Esc cancels what of it is left
    (recording.cancel_finishing): the key is up, but the words may not be
    in yet, nor a key said after them ("... press enter"). It's done once
    an automatic send's countdown starts: from then on a tap of the
    dictation key holds the send, and Esc is the app's again."""
    message.finishing = True

    def run():
        try:
            work()
        finally:
            message.finishing = False
    dictation_worker.submit(run)


# Type at pause's phrases, cut while the recording goes on, are transcribed and
# typed here too. Handed over, so type_at_pause never imports this module back.
type_at_pause.use_transcriber(transcribe_and_inject)
