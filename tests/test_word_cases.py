"""A spoken comma put back over the speech engine's period at a pause
("See you tomorrow comma. Bring snacks"): the capital the engine gave the
next word goes, but never a name's (word_cases, normalize, dictation_text)."""
import gzip

import pytest

from tuxtalk import live_settings as live
from tuxtalk import word_cases
from tuxtalk.config import Settings
from tuxtalk.dictation_text import prepare_text


@pytest.fixture(autouse=True)
def _no_ai_and_no_words(monkeypatch):
    monkeypatch.setattr(live, "ai_engine", None)
    monkeypatch.setattr(live, "words", [])


def typed(heard, lowercase_ok=True, lang="en"):
    """*heard* as typed, the dictation's language one that doesn't capitalise
    nouns unless *lowercase_ok* is False."""
    live.apply(Settings(command_language=lang))
    return prepare_text(heard, True, True, False, ai=False, settings=live,
                        lowercase_ok=lowercase_ok).replace("§SHIFT_ENTER§", "\n")


@pytest.mark.parametrize(("heard", "expected"), [
    ("See you tomorrow comma. Bring snacks.", "See you tomorrow, bring snacks."),
    ("Meet at noon semicolon. Bring the plans.", "Meet at noon; bring the plans."),
    ("Okay comma. So we go.", "Okay, so we go."),
    ("Okay comma. Don’t worry.", "Okay, don’t worry."),
    ("Wait comma. Comma and then carry on.", "Wait, and then carry on."),
])
def test_the_engines_capital_after_a_said_comma_goes(heard, expected):
    """Before, "See you tomorrow, Bring snacks.": the engine had ended a
    sentence at the pause. "comma" said twice is still read twice."""
    assert typed(heard) == expected


@pytest.mark.parametrize(("heard", "expected"), [
    ("Thanks comma. John will call.", "Thanks, John will call."),
    ("Hi comma. Sage will call.", "Hi, Sage will call."),          # a first name, and a herb
    ("Hi comma. River says hello.", "Hi, River says hello."),
    ("Wait comma. Will you come?", "Wait, Will you come?"),
    ("Hi comma. Mom says hi.", "Hi, Mom says hi."),
    ("Thanks comma. Fedora works.", "Thanks, Fedora works."),
    ("Thanks comma. Zoom is open.", "Thanks, Zoom is open."),
    ("Call me comma. Monday works.", "Call me, Monday works."),
    ("Okay comma. I think so.", "Okay, I think so."),
    ("See you comma. NASA called.", "See you, NASA called."),
    ("Hi comma. Anika says hello.", "Hi, Anika says hello."),      # a name it doesn't know
    ("Dear Anna comma. New line. How are you?", "Dear Anna,\nHow are you?"),
])
def test_a_name_never_loses_its_capital(heard, expected):
    """A first name, a family word, an app, a day, "I", an acronym, a word
    the list doesn't hold, and a new line where a sentence does begin."""
    assert typed(heard) == expected


def test_one_of_your_words_keeps_its_capital(monkeypatch):
    """A name that's also an everyday word, as one of Your Words, stays as
    the user wrote it ("Bring" stands for any word the list holds)."""
    monkeypatch.setattr(live, "words", ["Bring"])
    assert typed("Thanks comma. Bring will call.") == "Thanks, Bring will call."


def test_nouns_keep_their_capital_in_german_dictation():
    """German dictated with the English "comma" (the default commands):
    German gives every noun a capital, so none goes."""
    assert typed("Bis morgen comma. Hand aufs Herz.", lowercase_ok=False) == \
        "Bis morgen, Hand aufs Herz."
    assert typed("Bis morgen Komma. Bring Kuchen mit.", lowercase_ok=False, lang="de") == \
        "Bis morgen, Bring Kuchen mit."


def test_a_damaged_list_keeps_every_capital(tmp_path, monkeypatch):
    """A broken file must not stop dictation: the capitals stay, as before."""
    damaged = tmp_path / "en-lowercase.txt.gz"
    damaged.write_bytes(gzip.compress(b"bring\n")[:12] + b"\xff" * 20)
    monkeypatch.setattr(word_cases, "_LIST", damaged)
    word_cases._lowercase_words.cache_clear()
    try:
        assert word_cases.lowercased("Bring") == "Bring"
    finally:
        word_cases._lowercase_words.cache_clear()


def test_the_list_ships_with_everyday_words_and_no_names():
    """The list comes with TuxTalk (words/en-lowercase.txt.gz)."""
    word_cases._lowercase_words.cache_clear()
    words = word_cases._lowercase_words()
    assert len(words) > 50_000
    assert {"bring", "snacks", "so", "now", "could", "it", "let's"} <= words
    assert not {"i", "john", "will", "sage", "river", "hope", "mom", "fedora",
                "zoom", "monday"} & words
