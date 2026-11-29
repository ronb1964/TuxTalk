"""Continuing a sentence after "undo that" lowercases the first letter.

Whisper capitalizes the first word of every utterance, so when the user is
resuming mid-sentence that capital is wrong and gets undone. But some words
are capitalized for reasons that have nothing to do with sentence position,
and lowercasing those corrupts them: the pronoun "I" would become "i", and the
acronym "NASA" "nASA".

Names ("John", "Paris") are capitalized both as sentence starts and as
names, so in English only a common word that's never a name loses its
capital (word_cases). Elsewhere, German included, the first word carries on
small but for I, an acronym and Your Words, as it always did.
"""

import pytest

from tuxtalk import dictation_text, keyboard_output, pipeline, word_cases
from tuxtalk import live_settings as live
from tuxtalk import recording_state as rs


def _prep(text, continues=True):
    return dictation_text.prepare_text(text, False, True, False, settings=live,
                                       continues=lambda: continues,
                                       carry_on=word_cases.lowercased)


def _job(language=None):
    return pipeline._Job(beeps_on=False, smart_quotes=False, notify_on=False,
                         language=language, auto_space=False, auto_period=True,
                         injection_mode="type", chunk_role=None, message=rs.Message(),
                         capitals=pipeline._capitals(language))


def test_the_pronoun_i_is_not_lowercased():
    assert _prep("I think so") == "I think so."


def test_i_contractions_are_not_lowercased():
    assert _prep("I'm going now").startswith("I'm")


def test_an_acronym_is_not_mangled():
    assert _prep("NASA launched it") == "NASA launched it."


def test_an_ordinary_word_is_still_lowercased():
    """The actual purpose of the feature must still work."""
    assert _prep("The cat sat") == "the cat sat."


def test_a_name_keeps_its_capital():
    assert _prep("John called back") == "John called back."


@pytest.mark.parametrize("language, said, typed", [
    ("en", "The cat sat", "the cat sat."),
    ("en", "John called back", "John called back."),
    ("de", "Dann essen wir", "dann essen wir."),
])
def test_the_dictation_s_language_decides_what_carries_on_small(monkeypatch, language, said,
                                                                 typed):
    """Through the pipeline. German carries on small as before: most words
    after "und" aren't nouns (a noun still loses its capital there)."""
    monkeypatch.setattr(rs.state, "continue_mid_sentence", True)
    monkeypatch.setattr(pipeline, "_continues_sentence", lambda: True)
    monkeypatch.setattr(live, "ai_engine", None)
    assert pipeline._prepared(said, _job(language), True, "", ai=False) == typed


def test_normal_dictation_is_untouched():
    assert _prep("The cat sat", continues=False) == "The cat sat."


@pytest.mark.parametrize("elsewhere, carries_on", [(False, True), (True, False)])
def test_a_sentence_carries_on_only_in_the_window_it_was_left_in(
        monkeypatch, elsewhere, carries_on):
    """A message after "meet me at noon and" in KWrite mustn't begin with a
    small letter."""
    monkeypatch.setattr(rs.state, "continue_mid_sentence", True)
    monkeypatch.setattr(keyboard_output, "not_where_typed", lambda focused: elsewhere)
    monkeypatch.setattr(pipeline.focused_window, "window_class", lambda: "kwrite")
    assert pipeline._continues_sentence() is carries_on


@pytest.mark.parametrize("said, still_open", [("The cat sat", False), ("", True)])
def test_prepared_text_ends_the_sentence_left_unfinished(monkeypatch, said, still_open):
    """Carried on once: the dictation after it starts its own sentence.
    Nothing at all leaves it open for the next."""
    monkeypatch.setattr(rs.state, "continue_mid_sentence", True)
    pipeline._prepared(said, _job(), True, "", ai=False)
    assert rs.state.continue_mid_sentence is still_open


def test_the_window_is_asked_after_the_ai_not_before(monkeypatch):
    """The AI can take seconds: switched to another app meanwhile, the
    words start a new sentence there."""
    asked = []
    monkeypatch.setattr(live, "ai_corrections", True)
    monkeypatch.setattr(live, "ai_engine", object())
    from tuxtalk import ai_cleanup
    monkeypatch.setattr(ai_cleanup, "fix_self_corrections",
                        lambda text, engine: asked.append("ai") or text)
    dictation_text.prepare_text("The cat sat", False, True, False, settings=live,
                                continues=lambda: asked.append("window") or False)
    assert asked == ["ai", "window"]


def test_a_snippet_of_only_spaces_still_ends_the_sentence(monkeypatch):
    """Text of spaces was typed, so the next dictation starts afresh."""
    monkeypatch.setattr(rs.state, "continue_mid_sentence", True)
    monkeypatch.setattr(dictation_text, "prepare_text", lambda *a, **k: "   ")
    pipeline._prepared("space space", _job(), True, "", ai=False)
    assert rs.state.continue_mid_sentence is False


def test_with_german_among_auto_detect_s_languages_it_carries_on_as_before(monkeypatch):
    """The dictation may be German, whose nouns keep their capitals when
    fitted into a sentence; carried on, the first word goes small as it did."""
    monkeypatch.setattr(live, "auto_languages", ("en", "de"))
    capitals = pipeline._capitals(None)
    assert capitals.fitting is None and capitals.after_comma is None
    assert capitals.carrying_on("Dann") == "dann"
