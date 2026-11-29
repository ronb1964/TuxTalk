"""A spoken comma put back over the speech engine's period at a pause
("See you tomorrow comma. Bring snacks"): the capital the engine gave the
next word goes, unless that word is a name's (word_cases, normalize)."""
import pytest

from tuxtalk import live_settings as live
from tuxtalk import word_cases
from tuxtalk.config import Settings
from tuxtalk.dictation_text import prepare_text


def typed(heard, lang="en"):
    live.apply(Settings(command_language=lang))
    return prepare_text(heard, True, True, False, ai=False, settings=live)


@pytest.mark.parametrize(("heard", "expected"), [
    ("See you tomorrow comma. Bring snacks.", "See you tomorrow, bring snacks."),
    ("Meet at noon semicolon. Bring the plans.", "Meet at noon; bring the plans."),
    ("Thanks comma. John will call.", "Thanks, John will call."),
    ("Call me comma. Monday works.", "Call me, Monday works."),
    ("Okay comma. I think so.", "Okay, I think so."),
    ("See you comma. NASA called.", "See you, NASA called."),
    ("Wait comma. Will you come?", "Wait, Will you come?"),          # a name too
    ("Hi comma. Anika says hello.", "Hi, Anika says hello."),       # a name it doesn't know
    ("Dear Anna comma. New line. How are you?", "Dear Anna,\nHow are you?"),
])
def test_the_engines_capital_after_a_said_comma_goes_but_never_a_names(heard, expected,
                                                                      monkeypatch):
    """Before, "See you tomorrow, Bring snacks." A word the dictionary also
    knows with a capital, or doesn't know at all, keeps it; so does one
    after a spoken new line, where a sentence does begin."""
    monkeypatch.setattr(live, "ai_engine", None)
    assert typed(heard).replace("§SHIFT_ENTER§", "\n") == expected


def test_german_nouns_keep_their_capital_after_a_said_komma(monkeypatch):
    monkeypatch.setattr(live, "ai_engine", None)
    assert typed("Bis morgen Komma. Bring Kuchen mit.", "de") == "Bis morgen, Bring Kuchen mit."


def test_the_word_list_ships_and_reads(monkeypatch):
    """The list comes with TuxTalk (words/en-lowercase.txt.gz) and holds
    ordinary words, never a name: without it nothing would be lowercased."""
    word_cases._lowercase_words.cache_clear()
    words = word_cases._lowercase_words()
    assert len(words) > 50_000
    assert {"bring", "snacks", "tomorrow", "let's"} <= words
    assert not {"john", "monday", "paris", "will", "mark", "i"} & words
