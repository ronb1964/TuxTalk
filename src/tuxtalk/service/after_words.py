"""What follows a dictation's words (service/pipeline.py): the key said after them
("press enter", "press tab"), the automatic send's Enter, and how the next
phrase or dictation carries on from them: a sentence cut off on "and", or
a Type at pause phrase whose sentence goes on or whose mark waits for the
next one."""
from tuxtalk.audio import beeps
from tuxtalk.service import (
    delivery,
    delivery_notices,
    engine,
    notices,
    send_countdown,
    type_at_pause,
)
from tuxtalk.desktop import focused_window
from tuxtalk.output import keyboard_output
from tuxtalk.service import live_settings as live
from tuxtalk.ui import notify as notify_module
from tuxtalk.service import recording_state as rs
from tuxtalk.audio.beeps import READY_BEEP
from tuxtalk.text.chunk_text import engine_period
from tuxtalk.service.dictation_job import Job, Words
from tuxtalk.commands.key_commands import auto_send
from tuxtalk.logger import setup_logger
from tuxtalk.desktop.window_classes import tab_may_send, why_no_automatic_enter

logger = setup_logger(__name__)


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


def after_delivery(outcome: str, said: str, press: str, space: str, chunk_role,
                   beeps_on: bool, injection_mode: str, message) -> None:
    """What follows a dictation's words, by delivery.inject_text's *outcome*: a
    notice when they didn't all go in; else the key *said* after them, or
    the automatic send's Enter when *press*. *space* is the auto-space left
    off before the key."""
    if outcome == "cancelled" or (outcome == "partial" and message.cancelled):
        return              # Esc said so itself (recording.cancel_finishing)
    if outcome in delivery_notices.NOTICES:
        # The whole of it, as the list keeps it, whether this save of it
        # went in or the same words were listed already; not a phrase shorter.
        notices.report_undelivered(outcome, beeps_on, message.said or None)
    elif said:
        press_said(said, chunk_role, after_words=True, message=message)
    elif press:
        delivery.send_automatically(space, injection_mode, message)
        if chunk_role is not None:
            type_at_pause.start_afresh(message)


def ending_language(job: Job) -> str:
    """The language whose words a cut-off dictation ends on: the one Whisper
    heard, else the voice commands'. English said with German commands set
    ends on English's "an" ("Please send me an"), which German's list leaves
    out for its separable verbs."""
    heard = next(iter(job.heard), "") if len(job.heard) == 1 else ""
    return heard or live.command_language


def key_to_press(raw: str, said: str, job: Job):
    """(key to press after the words, the "and" they were cut off on, the
    "and" the automatic send was held back by: only where it would have
    sent). "... press enter" types the words, then a real Enter that sends
    the message or runs the command; "... press tab" moves on to the next
    box (commands/key_commands.py). Or Enter every time, when "Send each dictation
    automatically" is on, but only at the end of the recording, not each
    phrase of Type at pause."""
    if said or not live.press_enter_after or job.chunk_role == "middle":
        return said, "", ""
    why_not = why_no_automatic_enter(focused_window.acts_as(focused_window.window_class()))
    sending, cut_off = auto_send(raw, why_not, ending_language(job))
    # Only where it would have sent does a cut-off say why it wasn't.
    return ("ENTER" if sending else ""), cut_off, ("" if why_not else cut_off)


def continues_sentence() -> bool:
    """Whether this dictation carries on the sentence the last one left
    unfinished (it ended on "and", or undo took back its end): not when it
    goes to another window, where it's a new sentence (a message after
    "meet me at noon and" in KWrite mustn't begin with a small letter)."""
    return (rs.state.continue_mid_sentence
            and not keyboard_output.not_where_typed(focused_window.window_class()))


def press_alone(said: str, in_password: bool, job: Job) -> None:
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


def keep_for_the_sentence(words: Words, text: str, audio_f32, job: Job) -> None:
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


def carry_on_after(words: Words, text: str, audio_f32, job: Job) -> None:
    """The words went in: how the next phrase or dictation carries on from
    them. Not before: one cut off on "and" that Esc kept out would make the
    next begin in lowercase."""
    if words.cut_off:
        rs.state.continue_mid_sentence = True
    said_comma = engine.is_parakeet() and text.rstrip().endswith(",")
    if job.chunk_role == "middle" and not words.press and (
            not live.chunk_context_marks or said_comma):
        # Without the context pass the engine's own mark decides: after
        # a comma or none, the next chunk carries on lowercase. With it,
        # Parakeet's own comma is held back: one typed here was said.
        rs.state.continue_mid_sentence = not text.rstrip().endswith(type_at_pause.SENTENCE_ENDS)
    if job.chunk_role != "middle":
        type_at_pause.keep_heard_last(job.message, words.raw, audio_f32)
    if words.held_mark is not None:
        # Only the end of the phrase is kept, a copy, so the rest of it
        # can go: the engine hears it with the start of the next one to
        # decide the mark between them.
        job.message.held_mark = {"mark": words.held_mark,
                                 "audio": audio_f32[-type_at_pause.context_samples():].copy(),
                                 "raw": words.raw, "typed": rs.state.last_inserted_text,
                                 "where": rs.state.last_inserted_where,
                                 # No period held: one typed for it is the auto-period
                                 # or the engine's, from hearing both.
                                 "may_change": (words.held_mark in ("", ",") or engine_period(
                                     words.text + words.held_mark, words.raw))}
