"""The data a dictation carries through the pipeline (service/pipeline.py): its
settings and rules as its work started (Job), and its words shaped for
typing with what follows them (Words)."""
from collections.abc import Callable
from typing import NamedTuple

from tuxtalk.service import recording_state as rs


class Capitals(NamedTuple):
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


class Job(NamedTuple):
    """One dictation's (or Type at pause phrase's) settings, as they were
    when its work was queued or, for *languages* and *capitals*, started,
    then heard (pipeline._in_the_language_heard). *context_languages*: those the
    text at the cursor may pick for the first word's capital (pipeline._fitting_rule).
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
    capitals: Capitals
    context_languages: frozenset[str]
    heard: frozenset[str] = frozenset()


class AsSaid(NamedTuple):
    """A dictation's words before they were fitted to the cursor
    (pipeline._fit_to_cursor), typed instead when the window that has the
    keys by then may not be the one the cursor was read in (*made_for*, a
    look), or its terminal panel has the focus for a line break in them
    (pipeline._deliver): there the text read around the cursor isn't the
    dictation's."""
    text: str
    made_for: tuple


class StopTakenBack(NamedTuple):
    """The last dictation's full stop and the space after it (*text*),
    backspaced for words that carry its sentence on (sentence_join) in the
    window *where* (a look), the only one they may go into; *typed*, that
    dictation as undo knew it, with them; and *around*, the text on either
    side of the cursor before they went."""
    text: str
    where: tuple
    typed: str
    around: tuple[str, str]


class Words(NamedTuple):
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
    as_said: AsSaid | None = None   # the words before fitting changed them
    erased_in: tuple | None = None  # the window text made way in: the only one they may go into
    onto: StopTakenBack | None = None   # where they carry the last dictation's sentence on
