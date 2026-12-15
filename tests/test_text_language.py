"""Whether the text around the cursor is English or German
(text_language.of), which picks the first word's capital rules where a
dictation is fitted into it."""
import pytest

from tuxtalk import text_language


@pytest.mark.parametrize("before, after, language", [
    ("Okay, das hat ja schon ", " gut funktioniert. Hier also der", "de"),
    ("Thank you ", " much for your support.", "en"),
    ("I am ", " happy with TuxTalk!", "en"),
    ("Ich bin ", " froh, dass es jetzt geht.", "de"),
])
def test_plain_english_or_german_is_told(before, after, language):
    assert text_language.of(before, after) == language


@pytest.mark.parametrize("before, after", [
    ("Det er en god dag, men der er mange, og den ", " er god"),    # Danish
    ("Je pense que on a du ", " temps pour le faire"),              # French
    ("Es una casa y me gusta a ", " mucho"),                        # Spanish
    ("Dit is een ", " van het werk"),                               # Dutch
])
def test_a_neighbour_language_is_neither(before, after):
    assert text_language.of(before, after) is None


@pytest.mark.parametrize("before, after", [
    ("the ", ""),                                   # too little to go on
    ("Ich sage the ", " and und"),                  # both, as much
    ("", ""),
])
def test_too_little_or_both_says_nothing(before, after):
    assert text_language.of(before, after) is None
