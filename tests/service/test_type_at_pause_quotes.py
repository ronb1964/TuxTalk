"""Spoken quotes with Type at pause: each phrase is read alone, so a
quotation opened in one phrase is closed by an "end quote" or "unquote" in a
later one only because the recording remembers it is open."""

import pytest

from tuxtalk.service import engine
from tuxtalk.text import spoken_quotes
from type_at_pause_rig import fake_pipeline, frames_of, speech, type_chunk


@pytest.fixture
def pipeline(monkeypatch):
    """The fake engine and typing (type_at_pause_rig.fake_pipeline): texts,
    what the engine 'hears' in call order. Returns (texts, typed)."""
    texts, typed, _ = fake_pipeline(monkeypatch)
    monkeypatch.setattr(engine, "is_parakeet", lambda: True)
    return texts, typed


def test_end_quote_after_a_pause_closes_the_quote_an_earlier_phrase_opened(pipeline):
    """It used to type the words "End quote." (only "close quote" closed
    across a pause)."""
    texts, typed = pipeline
    texts.extend(["He said begin quote hello there", "end quote", "", ""])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    assert typed[0] == "He said “hello there"
    assert typed[-1].strip() == ".”"


@pytest.mark.parametrize("said, open_before, left", [
    ("he said begin quote hello", False, True),
    ("end quote and then he left", True, False),
    ("the end quote was long", False, False),       # nothing open: the words
    ("unquote", True, False),
    ("and more words", True, True),
])
def test_a_phrase_says_whether_it_leaves_a_quotation_open(said, open_before, left):
    assert spoken_quotes.left_open(said, open_before) is left


def test_with_nothing_open_end_quote_stays_the_words():
    assert spoken_quotes.mark_spoken_quotes("the end quote was long") == "the end quote was long"
    assert spoken_quotes.mark_spoken_quotes("end quote", open_before=True) == "”"
