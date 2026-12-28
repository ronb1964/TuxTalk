"""The dictation pipeline: from a recording's audio to text in the focused
window. Transcribe, drop what isn't speech, run what was said as a command
("undo that", "press enter", "edit that") or shape it into text, type it,
then press the key said after it or send it automatically (service/after_words.py).
Type at pause runs each phrase through here too (service/type_at_pause.py)."""
import functools
import re
import time

import numpy as np

from tuxtalk.service import (
    after_words,
    delivery,
    dictation_text,
    dictation_worker,
    engine,
    failed_dictations,
    history,
    language_offer,
    last_dictation,
    notices,
    recording,
    send_countdown,
    sentence_join,
    type_at_pause,
)
from tuxtalk.hotkeys import compose_key
from tuxtalk.desktop import focused_window
from tuxtalk.output import keyboard_output
from tuxtalk.commands import (
    voice_actions,
    voice_commands,
    voice_edit,
    voice_edit_rules,
)
from tuxtalk.audio import (
    beeps,
    resampling,
    silence,
)
from tuxtalk.text import (
    cursor_language,
    sentence_fit,
    spoken_quotes,
    word_cases,
)
from tuxtalk.pointer import mouse_grid
from tuxtalk.service import live_settings as live
from tuxtalk.ui import notify as notify_module
from tuxtalk.service import recording_state as rs
from tuxtalk.audio.beeps import CANCEL_BEEP, READY_BEEP
from tuxtalk.text.chunk_text import carry_question, hold_back_boundary
from tuxtalk.service.dictation_job import AsSaid, Capitals, Job, Words
from tuxtalk.i18n import tr
from tuxtalk.commands.key_commands import ends_unfinished, split_key_command
from tuxtalk.engines.language_limit import chosen_languages, heard_in, possible_languages
from tuxtalk.logger import error_without_words, setup_logger, words_hidden_if
from tuxtalk.text.normalize import LINE_BREAK, plain_for_app, without_french_spaces
from tuxtalk.desktop.window_classes import app_kind

logger = setup_logger(__name__)


def _shortened(text, limit):
    """*text* cut to *limit* characters for a notification, with … if cut."""
    return f"{text[:limit]}{'…' if len(text) > limit else ''}"


def _languages(language: str | None) -> frozenset[str]:
    """The languages a dictation in *language* (None: auto-detect's) may be
    in, by the settings the service runs on, the ones its engine was given
    (language_limit.possible_languages)."""
    return possible_languages(live.settings, language)


def _context_languages(language: str | None, languages: frozenset[str]) -> frozenset[str]:
    """English and German, those of them the text at the cursor may pick for
    the first word's rules (cursor_language): the ones the user dictates in
    (*language*, else the auto-detect list), or with neither set both, when
    the dictation may be in either (*languages*, from the settings), so a
    Danish user's "der" can't take their text for German."""
    chosen = chosen_languages(live.settings, language)
    if chosen is None:
        chosen = cursor_language.LANGUAGES if languages & cursor_language.LANGUAGES else frozenset()
    return chosen & cursor_language.LANGUAGES


def _capitals(languages: frozenset[str]) -> Capitals:
    """Capitals for a dictation that may be in *languages*, with Your Words
    as they are now: taken once, when its work starts, so a setting changed
    while the AI works can't give its steps different rules."""
    nouns = sentence_fit.capitalised_nouns(languages)
    rule = functools.partial(word_cases.lowercased, your_words=tuple(live.words))
    english = functools.partial(rule, english="en" in languages)
    if nouns:
        seldom_nouns = functools.partial(english, nouns=True)
        return Capitals(after_comma=None, fitting=seldom_nouns, carrying_on=seldom_nouns)
    return Capitals(after_comma=rule, fitting=english, carrying_on=english)


def _small_as_heard():
    """The rule for the capital of a first word the engine wrote small: it
    goes in any language, but for "I" and Your Words."""
    return functools.partial(word_cases.lowercased, your_words=tuple(live.words), english=False)


def _as_heard(raw: str, rule):
    """*rule* for the capital of the first word typed for *raw*, but that the
    word Parakeet started small goes small (_small_as_heard). Only that word:
    after "uh, Mozart" the first one typed is another, and so may a
    snippet's be."""
    heard = type_at_pause.heard_small(raw)

    def uncapitalise(word: str, **where) -> str:
        return (_small_as_heard() if word.lower() == heard else rule)(word, **where)
    return uncapitalise if heard else rule


def transcribe_and_inject(frames, rec_sr, beeps_on, smart_quotes, notify_on,
                          language=None, auto_space=True, auto_period=True,
                          injection_mode="type", chunk_role=None, *, message):
    """The slow half of stopping, on the dictation worker: transcribe the
    captured audio and type the text. It touches no GTK (the indicator was
    already hidden in recording.finish_capture), so it can run off the
    hotkey loop and the GTK loop both. *chunk_role* is set for chunked
    dictation (audio/chunking.py): "middle" for a chunk cut at a pause while
    recording goes on (no beep, no notice, silence dropped quietly), "last"
    for the rest after the stop (the usual READY beep, even when it holds no
    speech, since earlier chunks were typed). *message* is the recording's
    (recording_state.Message), taken when its work was queued, so a
    recording started meanwhile can't change where this one's Enter may go."""
    languages = _languages(language)
    job = Job(beeps_on, smart_quotes, notify_on, language, auto_space, auto_period,
              injection_mode, chunk_role, message, languages, _capitals(languages),
              _context_languages(language, languages))
    t0 = time.monotonic()
    logger.info("Recording stopped, starting transcription")
    message.look_for_password()
    unheard = None      # the audio while the engine has it: kept if it fails there
    # Words said into a password field stay out of the log, transcripts
    # logged or not: the engine's raw text is logged before that is known.
    with words_hidden_if(message.password_known):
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
                compose_key.read_compose_keys()


def _failed(error: Exception, job: Job, unheard) -> None:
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


def _keep_failed(audio_f32, job: Job) -> bool:
    """Keep the audio the engine failed on to hear again (failed_dictations);
    whether it was. Not a cancelled recording's, nor one said into a password
    field the accessibility bus recognises: Recent Dictations keeps no words
    said there, then or now (Message.in_password_field). Esc later on the recording
    deletes it (Message.kept)."""
    in_password = not job.message.cancelled and job.message.in_password_field()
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


def _type_the_words(as_words: str, in_password: bool, audio_f32, job: Job) -> bool:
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
    key = ("", "", "") if tone and not said else after_words.key_to_press(raw, said, job)
    if _nothing_to_type(raw, said, in_password, job):
        return False
    carried = rs.state.continue_mid_sentence
    around, read_in = _read_cursor(job)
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
        # Before _still_wanted: hearing the whole sentence takes a moment too,
        # and so does hearing the last dictation's end with this one.
        words = _end_of_sentence(words, audio_f32, job)
        # Last, once a question carried across a pause or a rewrite has the end.
        words = words._replace(text=_final_period_as_set(words, job))
        mark = sentence_join.mark_between(words, audio_f32, around, read_in, job)
        if not _still_wanted(words, job):
            return False
        words = (_fit_to_cursor(words, around, read_in, job) if mark is None
                 else _carry_on_last(words, mark, around, read_in, job))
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


def _tone_on_screen(tone: str, said: str, job: Job) -> None:
    """A Type at pause recording on screen changed in *tone* (edit that),
    then the key *said* after it pressed, once it's changed; nothing after Esc."""
    if (not job.message.cancelled
            and voice_edit.edit_last_dictation(tone, job.beeps_on, job.injection_mode,
                                               job.message)
            and said and not job.message.cancelled):
        after_words.press_said(said, job.chunk_role, after_words=True, message=job.message)


def _nothing_to_type(raw: str, said: str, in_password: bool, job: Job) -> bool:
    """Whether the dictation ends here with nothing typed: "press enter" or
    "press tab" said alone just presses the key, and in a password field
    nothing else gets past this, as when a mouse command was let through
    but its grid closed before it ran, or a "click" and a name named
    nothing (the words aren't seen by the AI either)."""
    if said and not raw.strip():
        after_words.press_alone(said, in_password, job)
        return True
    if in_password:
        notices.password_field_refused(job.beeps_on)
        return True
    return False


def _cancelled(job: Job) -> bool:
    """Whether the recording *job* is part of was cancelled."""
    if job.message.cancelled:
        logger.info("Not typed: the recording was cancelled")
    return job.message.cancelled


def _read_cursor(job: Job):
    """(the text on either side of the cursor, for _fit_to_cursor; the look
    at the window it's read in). The text is None in a terminal (its "text"
    is the prompt and what scrolled by), for a Type at pause phrase after
    one this recording typed, but for its last (_after_a_phrase: only that
    one's end is fitted), or in an app that doesn't say. Read before the
    words are shaped: when the app says, the screen decides whether a
    sentence carries on, not the last dictation (continue_mid_sentence),
    which the user may have typed after since. So a dictation key still
    held after the stop holds the shaping back too, not only the typing."""
    if _after_a_phrase(job) and job.chunk_role != "last":
        return None, None
    where = focused_window.look()
    if app_kind(focused_window.acts_as(where[0])) == "terminal":
        return None, where
    around = keyboard_output.text_around_cursor(lambda: job.message.cancelled,
                                                for_dictation=True)
    if around is None:
        logger.info("The app didn't say what's around the cursor: typed as heard")
    elif not _after_a_phrase(job):
        rs.state.continue_mid_sentence = False
    return around, where


def _after_a_phrase(job: Job) -> bool:
    """Whether this is a Type at pause phrase after one its recording typed:
    its start carries on from that one (continue_mid_sentence), and only
    the text after the cursor is sure to be the app's yet."""
    return job.chunk_role is not None and job.message.has_words


def _fit_to_cursor(words: Words, around: tuple[str, str] | None, read_in, job: Job) -> Words:
    """*words* fitted into the sentence at the cursor (sentence_fit), *around*
    it; as they are when the app didn't say, or another window is known to
    have the focus than *read_in*, the look the cursor was read in (a click
    as the AI worked, or as the terminal panel was asked about): that
    sentence isn't where they go. Where the dictation may be in a language
    that capitalises its nouns, only a first word that is seldom or never a
    noun loses its capital (_fitting_rule). A Type at pause phrase after
    one has only its end fitted, and its start the space back that one's
    fitting took (Message.space_fitted_off), but for a correction: its
    backspaces took that phrase, and the space wasn't typed; nor in another
    window than that phrase went to (_owed_here)."""
    if _after_a_phrase(job) and job.message.space_fitted_off and words.text:
        job.message.space_fitted_off = False
        if (not words.taken_back and not words.text[0].isspace()
                and words.text[0] not in ",.;:!?" and _owed_here(read_in, job)):
            words = words._replace(text=" " + words.text)
    if around is None:
        return words
    if focused_window.same_window(read_in, focused_window.look()) is False:
        logger.info("Another window has the focus than the cursor was read in: typed as heard")
        job.message.edges = None
        return words
    if _after_a_phrase(job):
        def fit(text):
            return sentence_fit.fit_end(text, around[1])
    else:
        rule = _fitting_rule(around, job)

        def fit(text):
            return sentence_fit.fit(text, *around, rule)
    fitted = fit(words.text)
    if job.chunk_role == "middle":
        job.message.space_fitted_off = words.text[-1:].isspace() and not fitted[-1:].isspace()
    if fitted == words.text:
        return words
    # As heard, for another window by the first key.
    return words._replace(text=fitted, as_said=AsSaid(words.text, read_in))


def _carry_on_last(words: Words, mark: str, around: tuple[str, str], read_in, job: Job) -> Words:
    """*words* fitted to go on with the last dictation's sentence: *mark*
    ("" or ",") in place of the full stop it ended with, which is taken back
    here, and their first letter small, as the engine heard it. Where that
    isn't taken back, or only part of it, they're fitted as a sentence of
    their own, to the text at the cursor now: it may be another."""
    stop = sentence_join.take_stop_back(around, read_in, job)
    if stop is None or not stop.text:
        around, read_in = _read_cursor(job)
        job.message.edges = _edges(around)
        words = words._replace(erased_in=stop and stop.where)
        return _fit_to_cursor(words, around, read_in, job)
    # Its screen copy starts with the last dictation (sentence_join.settle).
    job.message.edges = None
    words = words._replace(text=word_cases.first_lowercased(words.text, _small_as_heard()),
                           erased_in=stop.where, onto=stop)
    words = _fit_to_cursor(words, (around[0].removesuffix(stop.text), around[1]), read_in, job)
    # Never as heard: they go nowhere but after the word before them.
    return words._replace(text=mark + words.text, as_said=None)


def _owed_here(read_in, job: Job) -> bool:
    """Whether the window the cursor was read in (*read_in*; where it
    wasn't, as for a phrase between two, the focused one now) may be the
    one the recording's words went to: the space owed after its phrase
    there doesn't go in front of the next in another."""
    to = job.message.to
    return to is None or not focused_window.known_elsewhere(to, read_in or focused_window.look())


def _fitting_rule(around: tuple[str, str], job: Job):
    """The rule for the first word's capital of a dictation going between
    *around*, the text at the cursor (_by_text)."""
    return _by_text(*around, job).fitting


def _carried_capitals(job: Job) -> Capitals:
    """The capital rules for words carrying on a sentence where the cursor
    wasn't read, by the text it ends (_carried_text, _carried_by)."""
    return _carried_by(_carried_text(job), job)


def _carried_by(before: str, job: Job) -> Capitals:
    """The capital rules for words carrying on *before*: those of the
    language its last sentence is in (cursor_language.carried_on), as a
    recording can change language ("We are here. Meine Hand tut weh.")."""
    return _by_language(cursor_language.carried_on(before), job)


def _carried_text(job: Job) -> str:
    """The text words carry on where the cursor wasn't read: what a Type at
    pause phrase's recording typed so far (_read_cursor), by its screen copy
    of the window it's typed into, else its Recent Dictations entry, which
    starts afresh after a Clear History; else what the last dictation typed."""
    message = job.message
    after_one = _after_a_phrase(job)
    return (after_one and (message.shown or message.said)) or rs.state.last_inserted_text


def _by_text(before: str, after: str, job: Job) -> Capitals:
    """The capital rules of the language the text *before* and *after* the
    words is plainly in, English or German (cursor_language), where the
    dictation may be in it (_by_language). A word or two said on their own
    can't tell the engine their language ("ganz" heard as English, "very"
    as German), and Parakeet never says, but the sentence they go into can."""
    return _by_language(cursor_language.of(before, after), job)


def _by_language(context: str | None, job: Job) -> Capitals:
    """The capital rules of *context*, "en" or "de", where the dictation may
    be in it (_context_languages); else the dictation's own (_capitals)."""
    if context not in job.context_languages:
        return job.capitals
    logger.info(f"Capitals: {context}, the language of the text the words go with")
    # English words said into German text ("Really cool") still go by
    # English's never-nouns when the dictation may be English.
    return _capitals(frozenset({context}) | (job.languages & {"en"}))


def _edges(around: tuple[str, str] | None) -> tuple[str, str] | None:
    """*around*, the text read on either side of the cursor, cut to the few
    characters correction_watch finds a dictation's ends by
    (sentence_fit.WINDOW); None when unknown."""
    if around is None:
        return None
    return around[0][-sentence_fit.WINDOW:], around[1][:sentence_fit.WINDOW]


def _final_period_as_set(words: Words, job: Job) -> str:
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


# Chromium and Electron report their text a moment after it lands, so a
# mark said right after a dictation read the text from before it and took
# nothing back ("Is it ready.?"). The join reads again, this long at most.
CATCH_UP_S = 0.6
_CATCH_UP_STEP_S = 0.1


def _shows_last_dictation(around, where, cancelled):
    """*around*, or the text read again until the app shows the end of the
    last dictation before the cursor, where it went to this window (*where*,
    a look). After CATCH_UP_S, the last read: the user may have moved the
    cursor or typed since. None when the app stops saying or *cancelled*."""
    typed = last_dictation.on_screen().replace(LINE_BREAK, "\n").rstrip()
    if not typed or focused_window.same_window(last_dictation.where_typed(), where) is False:
        return around
    deadline = time.monotonic() + CATCH_UP_S
    while around is not None and not cancelled() and time.monotonic() < deadline:
        shown = around[0].rstrip()
        if shown and (typed.endswith(shown) or shown.endswith(typed)):
            break
        time.sleep(_CATCH_UP_STEP_S)
        around = keyboard_output.text_around_cursor(cancelled)
    return around


def _join_said_mark(text: str, job: Job):
    """A whole dictation that starts with a mark said on its own ("question
    mark", "comma and then he left") goes in place of the space and full
    stop that end the text before it: "Is it ready?", not "Is it ready. ?";
    a full stop said, of a question or exclamation mark there too. The
    window they were taken back in (a look), the only one the mark may go
    into, all of them or part; None where nothing was. Only that text as the app reports it
    now, read again right before the keys, so what was typed or clicked
    since counts; where the app doesn't say (a terminal, an app without
    accessibility) or text is selected, nothing is taken back. Inside the
    recording's Esc (_deliver): nothing is erased once it's cancelled."""
    if job.chunk_role is not None or not sentence_fit.starts_with_said_mark(text) \
            or job.message.cancelled:
        return None
    where = focused_window.look()
    if app_kind(focused_window.acts_as(where[0])) == "terminal":
        return None     # its "text" is the prompt and what scrolled by
    def read():
        return keyboard_output.text_around_cursor(lambda: job.message.cancelled)
    around = _shows_last_dictation(read(), where, lambda: job.message.cancelled)
    if around is None or job.message.cancelled:
        return None
    erased = delivery.erase_before_mark(sentence_fit.taken_by_mark(around[0], text[0]), where,
                                        as_read=lambda: read() == around)
    return erased and erased.where


def _still_wanted(words, job: Job) -> bool:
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


def _nothing_in_chunk(what: str, job: Job) -> bool:
    """For a chunk, handle an empty or silent one; False for a whole dictation."""
    if job.chunk_role is None:
        return False
    logger.info(f"Chunk ({job.chunk_role}) {what}; nothing typed for it")
    if job.chunk_role == "last":
        type_at_pause.end_in_a_pause(job.message, job.beeps_on, job.auto_space, job.auto_period,
                                     job.injection_mode, job.language)
    return True


def _audio_to_hear(frames, rec_sr, job: Job):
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


def _hear(audio_f32, job: Job, t0: float):
    """What the engine heard; None, with the cancel beep for a whole
    dictation, when it heard nothing. It worked: a dictation it failed on
    before may be heard again (failed_dictations)."""
    raw = engine.transcribe(audio_f32, job.language)
    failed_dictations.ready_to_retry.set()
    logger.info(f"TIMING: Transcription pipeline took {time.monotonic() - t0:.2f}s")
    if job.chunk_role is not None:
        logger.info(f"Chunk ({job.chunk_role}): {len(audio_f32) / engine.SAMPLE_RATE:.1f}s, "
                    f"raw: {live.loggable(raw)}")
    if raw:
        return raw
    if not _nothing_in_chunk("was not recognised", job):
        logger.info("Nothing recognized, so nothing was typed")
        beeps.beep(job.beeps_on, *CANCEL_BEEP)
    return None


def _in_the_language_heard(job: Job, raw: str) -> Job:
    """*job* with the text rules (capitals, "um") of the language Whisper
    heard *raw* in, where it says: the settings' guess can't tell an English
    dictation from a German one when both are on the auto-detect list, or
    when nothing limits it. Parakeet doesn't say: the guess stays."""
    heard = heard_in([raw])
    if not heard or heard == job.languages:
        return job._replace(heard=heard)
    logger.info(f"Text rules: {', '.join(sorted(heard))}, the language Whisper heard")
    return job._replace(languages=heard, capitals=_capitals(heard), heard=heard)


def _before_the_words(raw: str, audio_f32, job: Job):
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
    in_password = job.message.in_password_field()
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


def _refused_for_password(raw: str, key_only, job: Job) -> bool:
    """Said into a password field: drop what Type at pause holds for the
    sentence, and whether the words are refused, saying so. A spoken key
    alone, or a command that types nothing, goes ahead."""
    job.message.held_mark, job.message.held_cue = None, ""
    job.message.sentence_audio = []
    if key_only or voice_actions.types_nothing(raw):
        return False
    notices.password_field_refused(job.beeps_on)
    return True


def _ran_as_command(raw: str, job: Job) -> bool:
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


def _tone_said(raw: str, job: Job) -> tuple[str, str]:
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


def _typed(words: Words, as_said: str, audio_f32, job: Job) -> bool:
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


def _restyled(words: Words, instruction: str, job: Job) -> tuple[Words, str]:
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


def _prepared(raw, job: Job, auto_period: bool, kind: str, ai: bool) -> str:
    """dictation_text.prepare_text for *raw*, with the live settings and
    whether it carries on the last sentence, and if so which (_carried_text)
    by its capitals. Text prepared ends that sentence, whether or not it's
    typed then (Esc, a failed delivery), as before; only no text at all
    leaves it open."""
    sentence, carried = "", job.capitals
    if rs.state.continue_mid_sentence:
        before = _carried_text(job)
        sentence, carried = cursor_language.last_sentence(before), _carried_by(before, job)
    text = dictation_text.prepare_text(raw, job.smart_quotes, auto_period, job.auto_space,
                                       app_kind=kind, ai=ai, whole=job.chunk_role is None,
                                       settings=live, continues=after_words.continues_sentence,
                                       after_comma=job.capitals.after_comma,
                                       carry_on=_as_heard(raw, carried.carrying_on),
                                       carried=sentence,
                                       languages=job.languages, heard=job.heard,
                                       quote_open=job.message.quote_open)
    if job.chunk_role is not None:
        job.message.quote_open = spoken_quotes.left_open(raw, job.message.quote_open)
    if text:
        rs.state.continue_mid_sentence = False
    return text


def _shape_text(raw: str, said: str, key, job: Job):
    """The words as they'll be typed (Words); None when a phrase is only a
    correction cue, held for the next one. *key* is after_words.key_to_press's answer."""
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
    taken_back, erased_in = "", None
    if across:
        corrected = _correction_or_held_cue(text, job)
        if corrected is None:
            return None
        text, taken_back, erased_in = corrected
    if job.message.question_open and job.chunk_role is not None:
        job.message.question_open = False
        text = carry_question(text)
    held_mark = None
    if job.chunk_role == "middle" and live.chunk_context_marks and not said:
        text, held_mark = hold_back_boundary(text, raw, comma=engine.is_parakeet())
    space_left_off = ""
    if press:
        # No auto-space before Enter or Tab: it would end up in the sent
        # message, or at the end of the box.
        # Kept for a send that's held, which types it after all.
        core = text.rstrip(" ")
        space_left_off, text = text[len(core):], core
    return Words(text, raw, said, press, space_left_off, taken_back, held_mark, held_back,
                 cut_off, erased_in=erased_in)


def _end_of_sentence(words: Words, audio_f32, job: Job) -> Words:
    """Type at pause: a phrase that ends its sentence gets that sentence's
    final mark from the engine hearing all of it (type_at_pause.end_sentence)."""
    if job.chunk_role is None or not words.text or words.held_mark is not None:
        return words
    return words._replace(text=type_at_pause.end_sentence(words.text, words.raw, job.message,
                                                          audio_f32, job.language))


def _tell_done(text: str, job: Job) -> None:
    """The ready beep and the "Transcribed" notification, at the end of a
    dictation (not after each Type at pause phrase)."""
    if job.chunk_role == "middle":
        return
    beeps.beep(job.beeps_on, *READY_BEEP)
    if job.notify_on:
        notify_module.notify(tr("Transcribed"), _shortened(text.replace(LINE_BREAK, "\n"), 80))


def _correction_or_held_cue(text: str, job: Job):
    """(text, the phrase taken back, the window it went from) for a phrase
    that corrects the one before the pause (correct_across_pause); None
    when it's only the cue ("No wait."), held for the next phrase, which
    has the corrected value."""
    from tuxtalk.ai import cleanup as ai_cleanup
    if job.chunk_role == "middle" and ai_cleanup.is_bare_cue(text):
        job.message.held_cue = text.strip()
        logger.info("Chunk is only a correction cue; waiting for the next phrase")
        return None
    from tuxtalk.text.cleanup import um_is_a_word
    return type_at_pause.correct_across_pause(text, job.message, _carried_capitals(job).fitting,
                                              um_is_a_word(job.languages))


def _type_as_said(as_said: AsSaid, job: Job, into) -> tuple[str, str]:
    """Words refused where they were fitted to the cursor (_deliver), typed
    as heard, and how that went: anywhere else, the text read around the
    cursor isn't the dictation's. *into*: delivery.inject_text's."""
    job.message.edges = None
    return as_said.text, delivery.inject_text(as_said.text, job.injection_mode, into=into,
                                              message=job.message, replacing=True)


def _keep_what_landed(outcome: str, text: str, tried: str, instead, said_before, job: Job):
    """Recent Dictations after _deliver typed *text* (*outcome*): the entry
    back as it was (*said_before*) for a password field, else the words
    typed *instead* of those *tried*, if any, and the recording's screen
    copy; and the space a fitted phrase left off is owed no more where what
    landed has its own, or nothing did."""
    if outcome != "ok" or text[-1:].isspace():
        job.message.space_fitted_off = False
    if outcome == "password_field":
        last_dictation.unsay(job.message, said_before)
    elif instead is not None:
        last_dictation.say_instead(instead, tried, job.message)
    last_dictation.remember_shown(rs.state.last_inserted_text, job.chunk_role is not None,
                                  outcome == "ok", job.message)


def _deliver(words: Words, audio_f32, job: Job) -> str:
    """Type the words into the active application, then what follows them;
    how it went, delivery.inject_text's outcome ("ok"). They go into the
    Recent Dictations list first, so they can be recovered even if typing
    lands in the wrong window or fails outright."""
    send_countdown.type_owed_space(before=words.text)
    text = tried = words.text
    chunked = job.chunk_role is not None
    # A comma that joins them to the last dictation isn't theirs.
    said = text.removeprefix(",") if words.onto else text
    said_before = last_dictation.remember_said(said, chunked, job.message, words.taken_back)
    instead = None
    try:
        # Up to its first key: Esc can come while the delivery looks at the
        # window. Not a correction that took the phrase before back
        # (_still_wanted).
        with keyboard_output.until_cancelled(None if words.taken_back else job.message):
            # What was taken back for them went from one window: they go only
            # there, while it's known to be that one by its id (replacing).
            into = words.erased_in or _join_said_mark(text, job)
            as_said = words.as_said
            still_there = words.onto and sentence_join.still_there(
                words.onto, lambda: job.message.cancelled)
            outcome = delivery.inject_text(text, job.injection_mode, into=into,
                                           message=job.message,
                                           fitted_for=as_said and as_said.made_for,
                                           replacing=True, still_there=still_there)
            if outcome in ("terminal_panel", "elsewhere"):
                # The window that has the keys by now may not be the one the
                # words were fitted to, or its terminal panel has the focus
                # for their line break: they go in as heard, and Recent
                # Dictations has those once they're tried, or neither for a
                # password field.
                instead = as_said.text
                text, outcome = _type_as_said(as_said, job, into)
    except Exception as e:
        # The transcription worked; only getting it into the window
        # didn't, so this is reported as undelivered, not as a
        # "Transcription error".
        logger.error(f"Injection error: {error_without_words(e)}")
        outcome = "failed"
        job.message.add(outcome, None)
    if words.onto:
        sentence_join.settle(words.onto, outcome, job)
    _keep_what_landed(outcome, text, tried, instead, said_before, job)
    job.message.ends_on = ends_unfinished(words.raw, after_words.ending_language(job))
    if outcome == "ok":
        after_words.keep_for_the_sentence(words, text, audio_f32, job)
    after_words.after_delivery(outcome, words.said, words.press, words.space_left_off,
                               job.chunk_role, job.beeps_on, job.injection_mode, job.message)
    if outcome == "ok" and words.held_back:
        send_countdown.say_held_back(words.held_back, job.message)
    if outcome == "ok":
        after_words.carry_on_after(words, text, audio_f32, job)
    if live.usage_stats and not job.message.cancelled:
        # After typing, so saving the counts never delays the text.
        # Counts only (words, seconds dictating); see service/stats.py. A correction
        # across a pause retypes the phrase before, counted when it went in.
        from tuxtalk.service.stats import count_words, record
        record(count_words(text), len(audio_f32) / engine.SAMPLE_RATE,
               taken_back=count_words(words.taken_back))
    return outcome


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
