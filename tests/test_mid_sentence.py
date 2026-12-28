"""Continuing a sentence after "undo that" lowercases the first letter.

Whisper capitalizes the first word of every utterance, so when the user is
resuming mid-sentence that capital is wrong and gets undone. But some words
are capitalized for reasons that have nothing to do with sentence position,
and lowercasing those corrupts them: the pronoun "I" would become "i", and the
acronym "NASA" "nASA".

Names ("John", "Paris") are capitalized both as sentence starts and as
names, so in English only a common word that's never a name loses its
capital (word_cases). In German, whose nouns have capitals, only a word
that is seldom or never a noun goes small ("und dann", but "und Hand").
Elsewhere the first word carries on small but for I, an acronym and Your Words.
"""

import pytest

from dictation_jobs import job
from tuxtalk.service import after_words, dictation_text, pipeline
from tuxtalk.output import keyboard_output
from tuxtalk.text import word_cases
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs


def _prep(text, continues=True):
    return dictation_text.prepare_text(text, False, True, False, settings=live,
                                       continues=lambda: continues,
                                       carry_on=word_cases.lowercased)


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
    """Through the pipeline. German carries on small where the first word is
    seldom or never a noun ("Dann"); a noun keeps its capital
    (test_a_german_noun_keeps_its_capital_carrying_on)."""
    monkeypatch.setattr(rs.state, "continue_mid_sentence", True)
    monkeypatch.setattr(after_words, "continues_sentence", lambda: True)
    monkeypatch.setattr(live, "ai_engine", None)
    assert pipeline._prepared(said, job(language), True, "", ai=False) == typed


def test_normal_dictation_is_untouched():
    assert _prep("The cat sat", continues=False) == "The cat sat."


@pytest.mark.parametrize("elsewhere, carries_on", [(False, True), (True, False)])
def test_a_sentence_carries_on_only_in_the_window_it_was_left_in(
        monkeypatch, elsewhere, carries_on):
    """A message after "meet me at noon and" in KWrite mustn't begin with a
    small letter."""
    monkeypatch.setattr(rs.state, "continue_mid_sentence", True)
    monkeypatch.setattr(keyboard_output, "not_where_typed", lambda focused: elsewhere)
    monkeypatch.setattr(after_words.focused_window, "window_class", lambda: "kwrite")
    assert after_words.continues_sentence() is carries_on


@pytest.mark.parametrize("said, still_open", [("The cat sat", False), ("", True)])
def test_prepared_text_ends_the_sentence_left_unfinished(monkeypatch, said, still_open):
    """Carried on once: the dictation after it starts its own sentence.
    Nothing at all leaves it open for the next."""
    monkeypatch.setattr(rs.state, "continue_mid_sentence", True)
    pipeline._prepared(said, job(), True, "", ai=False)
    assert rs.state.continue_mid_sentence is still_open


def test_the_window_is_asked_after_the_ai_not_before(monkeypatch):
    """The AI can take seconds: switched to another app meanwhile, the
    words start a new sentence there."""
    asked = []
    monkeypatch.setattr(live, "ai_corrections", True)
    monkeypatch.setattr(live, "ai_engine", object())
    from tuxtalk.ai import cleanup as ai_cleanup
    monkeypatch.setattr(ai_cleanup, "fix_self_corrections",
                        lambda text, engine, keep_um: asked.append("ai") or text)
    dictation_text.prepare_text("The cat sat", False, True, False, settings=live,
                                continues=lambda: asked.append("window") or False)
    assert asked == ["ai", "window"]


def test_a_snippet_of_only_spaces_still_ends_the_sentence(monkeypatch):
    """Text of spaces was typed, so the next dictation starts afresh."""
    monkeypatch.setattr(rs.state, "continue_mid_sentence", True)
    monkeypatch.setattr(dictation_text, "prepare_text", lambda *a, **k: "   ")
    pipeline._prepared("space space", job(), True, "", ai=False)
    assert rs.state.continue_mid_sentence is False


def _carried_on(text, languages):
    """*text* typed carrying on an unfinished sentence, in a dictation that
    may be in *languages*."""
    capitals = pipeline._capitals(frozenset(languages))
    return dictation_text.prepare_text(text, False, False, False, settings=live,
                                       continues=lambda: True,
                                       carry_on=capitals.carrying_on)


@pytest.mark.parametrize("languages", [{"de"}, {"en", "de"}])
def test_a_german_noun_keeps_its_capital_carrying_on(languages):
    """The capital of a German noun is no sentence start's: "und Hand aufs
    Herz" was typed "und hand aufs Herz"."""
    assert _carried_on("Hand aufs Herz", languages) == "Hand aufs Herz"


@pytest.mark.parametrize("languages", [{"de"}, {"en", "de"}])
def test_a_german_word_that_is_never_a_noun_goes_small_carrying_on(languages):
    assert _carried_on("Dann essen wir", languages) == "dann essen wir"


def test_an_english_word_that_is_never_a_noun_goes_small_with_german_possible():
    """English and German both possible: "Then" is no German noun, so it goes
    small; "Hand", English or German, keeps its capital."""
    assert _carried_on("Then we eat", {"en", "de"}) == "then we eat"
    assert _carried_on("Then we eat", {"de"}) == "Then we eat"


def test_formal_sie_keeps_its_capital_carrying_on():
    assert _carried_on("Sie kommen morgen", {"de"}) == "Sie kommen morgen"


def test_in_german_a_said_comma_lowers_only_a_word_seldom_a_noun():
    """After a said comma or dash that took the engine's period, a German noun
    keeps its capital and a word seldom a noun goes small, as carrying on a
    sentence does: "Bis morgen Komma. Dann gehen wir" kept "Dann"."""
    after = pipeline._capitals(frozenset({"de"})).after_comma
    assert after("Dann", text="Dann gehen wir.") == "dann"
    assert after("Hand", text="Hand aufs Herz.") == "Hand"


def test_with_english_and_german_a_said_comma_lowers_nothing():
    """Nothing before the word tells "Will" the name from German's verb."""
    assert pipeline._capitals(frozenset({"en", "de"})).after_comma is None


@pytest.mark.parametrize("said, before, after, typed", [
    ("Very ", "Thank you ", "much for your support.", "very "),        # issue #66
    ("So ", "Thank you ", "much for your support.", "so "),
    ("Hand ", "und ", "aufs Herz.", "Hand "),                            # a German noun
])
def test_with_german_among_its_languages_only_a_word_never_a_noun_is_fitted(
        said, before, after, typed):
    """Fitted into a sentence with German possible, every word kept its
    capital: "Thank you Very much" (Thomas, #66)."""
    from tuxtalk.text.sentence_fit import fit
    capitals = pipeline._capitals(frozenset({"en", "de"}))
    assert fit(said, before, after, capitals.fitting) == typed
