"""A dictation that carries on the sentence of the one before it: the key let
go to think after "I went to the", then "store and bought milk". The first
went in as a whole sentence, "I went to the. ", so its full stop and the
space after it are taken back for what belongs there.

Only the second dictation can tell. Parakeet starts it with a small letter
where it hears the middle of a sentence (type_at_pause.heard_small). Then it
hears the end of the last dictation and the start of this one together, as
for a phrase after a pause, and that says whether a comma, nothing or the
full stop goes between them. Without the small letter nothing is asked, so
no other dictation waits.

The full stop is in the user's text by now, and they may have clicked, typed
or sent it since: it's taken back only where the app says the last dictation
still ends right at the cursor, and never one the user said."""
from tuxtalk.desktop import focused_window
from tuxtalk.logger import setup_logger
from tuxtalk.output import keyboard_output
from tuxtalk.service import (
    delivery,
    dictation_text,
    last_dictation,
    live_settings as live,
    recording_state as rs,
    type_at_pause,
)
from tuxtalk.service.dictation_job import Job, StopTakenBack, Words
from tuxtalk.text import cursor_language, sentence_fit
from tuxtalk.text.chunk_text import small_first_word

logger = setup_logger(__name__)


def mark_between(words: Words, audio_f32, around, read_in, job: Job) -> str | None:
    """What goes between the last dictation and *words*, heard in
    *audio_f32*, which carry its sentence on: "" or ",". None where they
    start a sentence of their own, by the engine or by the text *around* the
    cursor (None: the app didn't say) in the window *read_in*."""
    last = rs.state.last_message
    if (last is job.message or last.heard_last is None or around is None
            or not _starts_as_heard(words)
            or not _ends_as_typed(around[0], last.heard_last, read_in)):
        return None
    mark, _ = type_at_pause.heard_in_context(last.heard_last, audio_f32, job.language)
    return mark if mark in ("", ",") else None


def take_stop_back(around, read_in, job: Job) -> StopTakenBack | None:
    """Backspace over the last dictation's full stop and the space after it,
    where the text on either side of the cursor is still *around*, as read in
    the window *read_in* (a look). None, with nothing erased, where it isn't,
    the app won't say or Esc came; one without text where the backspaces
    stopped partway."""
    tail, typed = sentence_fit.taken_by_mark(around[0], ","), rs.state.last_inserted_text

    def as_read() -> bool:
        return around == keyboard_output.text_around_cursor(lambda: job.message.cancelled,
                                                            for_dictation=True)
    with keyboard_output.until_cancelled(job.message):
        erased = delivery.erase_before_mark(tail, read_in, as_read)
    if erased is None:
        return None
    if not erased.whole:
        return StopTakenBack("", erased.where, typed, around)
    logger.info("The last dictation's sentence goes on: its full stop made way")
    return StopTakenBack(tail, erased.where, typed, around)


def still_there(stop: StopTakenBack, cancelled=lambda: False):
    """A check for what goes in where *stop* was taken back (delivery.
    inject_text's *still_there*): is the cursor still there, by the text on
    either side of it? It may have been moved while the clipboard was made
    ready. An app that reports its text late (pipeline.CATCH_UP_S) can show
    some of the stop yet. One busy with the backspaces is asked twice; where
    it doesn't say, the place isn't known. After Esc (*cancelled*) the keys
    are stopped anyway, by keyboard_output.refuse_cancelled."""
    before, after = stop.around
    left = before.removesuffix(stop.text)

    def read():
        return keyboard_output.text_around_cursor(cancelled, for_dictation=True)

    def check() -> bool:
        now = read() or read()
        return cancelled() or now is not None and now[1] == after and any(
            now[0].endswith(left + stop.text[:shown]) for shown in range(len(stop.text) + 1))
    return check


def settle(stop: StopTakenBack, outcome: str, job: Job) -> None:
    """The words *stop* made way for went in, or not (*outcome*,
    delivery.inject_text's). In, undo and "edit that" take them with what the
    app showed of the last dictation (_shown), as they are one sentence on
    screen: the user may have changed what's before that, and backspaces
    counted over it would go into their own text. Where none of them went in
    (Esc), the full stop is typed again, while the cursor is still there."""
    if outcome == "ok" and rs.state.last_inserted_text:
        rs.state.last_inserted_text = (_shown(stop.typed).removesuffix(stop.text)
                                       + rs.state.last_inserted_text)
    elif outcome in delivery.GAVE_UP_UNTYPED:
        back = delivery.inject_text(stop.text, job.injection_mode, into=stop.where,
                                    replacing=True, still_there=still_there(stop)) == "ok"
        last_dictation.remember_shown(stop.text, True, back, rs.state.last_message)
        if back:
            rs.state.last_inserted_text = stop.typed


def _starts_as_heard(words: Words) -> bool:
    """Whether the engine heard *words* start in the middle of a sentence,
    with the word they're typed with: not one of a said mark, a command or
    a snippet ("comma and then", "new line")."""
    first = type_at_pause.heard_small(words.raw)
    return bool(first) and small_first_word(words.text.lower()) == first


def _ends_as_typed(before: str, heard_last: dict, read_in) -> bool:
    """Whether *before*, the text before the cursor in the window *read_in*,
    ends as the last dictation (*heard_last*, Message's) went in, its last
    line, with a full stop that may go: the engine's or TuxTalk's own, not
    one said, a snippet's or an abbreviation's
    (dictation_text.without_final_period)."""
    typed = _shown(last_dictation.on_screen())
    return (before.endswith(typed) and sentence_fit.taken_by_mark(typed, ",").startswith(".")
            and typed != dictation_text.without_final_period(
                typed, heard_last["raw"], heard_last["command_language"], live.commands,
                live.words)
            and focused_window.same_window(last_dictation.where_typed(), read_in) is not False)


def _shown(typed: str) -> str:
    """The end of the dictation *typed* that the text read before the cursor
    is compared with: its last line, as much as is read of it, from a whole
    word on."""
    line = typed.rsplit("\n", 1)[-1]
    end = line[-cursor_language.CHARS:]
    return end if end == line else end.partition(" ")[2]
