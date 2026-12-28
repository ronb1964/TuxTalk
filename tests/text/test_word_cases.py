"""A spoken comma put back over the speech engine's period at a pause
("See you tomorrow comma. Bring snacks"): the capital the engine gave the
next word goes, but in English not a name outside the list of everyday
words (word_cases, normalize, dictation_text)."""
import functools
import gzip

import pytest

from dictation_jobs import job
from tuxtalk.service import live_settings as live
from tuxtalk.service import pipeline
from tuxtalk.text import word_cases
from tuxtalk.config import Settings
from tuxtalk.service.dictation_text import prepare_text


@pytest.fixture(autouse=True)
def _no_ai_and_no_words(monkeypatch):
    monkeypatch.setattr(live, "ai_engine", None)
    monkeypatch.setattr(live, "words", [])


def typed(heard, lang="en"):
    """*heard* dictated in English as typed, with *lang* the command language."""
    live.apply(Settings(command_language=lang))
    rule = functools.partial(word_cases.lowercased, your_words=live.words)
    return prepare_text(heard, True, True, False, ai=False, settings=live,
                        after_comma=rule).replace("§SHIFT_ENTER§", "\n")


@pytest.mark.parametrize(("heard", "expected"), [
    ("See you tomorrow comma. Bring snacks.", "See you tomorrow, bring snacks."),
    ("Meet at noon semicolon. Bring the plans.", "Meet at noon; bring the plans."),
    ("Okay comma. So we go.", "Okay, so we go."),
    ("Okay comma. Don’t worry.", "Okay, don’t worry."),
    ("Wait comma. Comma and then carry on.", "Wait, and then carry on."),
    ("Thanks comma. Well-known faces.", "Thanks, well-known faces."),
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
    ("Thanks comma. Telegram works.", "Thanks, Telegram works."),
    ("Thanks comma. Mint is installed.", "Thanks, Mint is installed."),
    ("Okay comma. B is next.", "Okay, B is next."),             # a letter
    ("Call me comma. Monday works.", "Call me, Monday works."),
    ("Okay comma. I think so.", "Okay, I think so."),
    ("See you comma. NASA called.", "See you, NASA called."),
    ("Hi comma. Anika says hello.", "Hi, Anika says hello."),      # a name it doesn't know
    ("Dear Anna comma. New line. How are you?", "Dear Anna,\nHow are you?"),
])
def test_in_english_a_name_not_an_everyday_word_keeps_its_capital(heard, expected):
    """A first name, a family word, an app, a day, "I", an acronym, a word
    the list doesn't hold, and a new line where a sentence does begin. A
    name that is also an everyday word ("Rain") goes small: Your Words
    keeps it."""
    assert typed(heard) == expected


@pytest.mark.parametrize("before, word, written", [
    ("so I ", "Will", "will"),
    ("I think we ", "Hope", "hope"),
    ("which they ", "Love", "love"),
    ("and he ", "May", "may"),
    ("so I ", "Wonder", "wonder"),
    ("we ", "Miss", "miss"),
    ("can she ", "Tell", "tell"),
    ("so I ", "Drew", "drew"),
    ("we ", "Mark", "mark"),
    ("we, ", "Will", "Will"),                 # a comma between: the name
    ("I asked ", "Will", "Will"),
    ("Tim and ", "Hope", "Hope"),
    ("Thank you ", "Will", "Will"),           # "you" and "it" can come before a name
    ("see you ", "May", "May"),
    ("I called it ", "Hope", "Hope"),
    ("Is he ", "Mark", "Mark"),                # "be" first: who he is
    ("Am I ", "Will", "Will"),
    ("Wasn't she ", "Sue", "Sue"),
    ("Well, is he ", "Mark", "Mark"),
    ("  Is he ", "Mark", "Mark"),
    ("(Is he ", "Mark", "Mark"),
    ("So is he ", "Mark", "Mark"),
    ("Wait — so is he ", "Mark", "Mark"),
    ("The reason I say so is I ", "Will", "will"),
    ("The trouble with either/or is we ", "Miss", "miss"),
    ("Now and then is I ", "Will", "will"),
    ("So why is she ", "Hope", "Hope"),
    ("The fact is I ", "Will", "will"),        # "be" first in no question
])
def test_a_verb_that_is_also_a_name_goes_small_after_a_subject_pronoun(before, word, written):
    """"so I Will be able" (#84): the list leaves Will, Hope and May off as
    names, but right after "I", "we" or "she" it's nearly always the verb,
    unless a question asks who: "Is he Mark Twain?"."""
    assert word_cases.lowercased(word, before=before) == written


def test_a_verb_that_is_also_a_name_goes_small_after_a_pronoun_with_german_ticked():
    """Where the dictation may be German, an English verb German doesn't
    write small went by the rule for a noun."""
    assert word_cases.lowercased("Hope", nouns=True, before="so I ") == "hope"


@pytest.mark.parametrize("word", ["Bring", "Rain", "Check-in", "New York"])
def test_one_of_your_words_keeps_its_capital(monkeypatch, word):
    """A name that's also an everyday word, as one of Your Words, stays as
    the user wrote it ("Bring" stands for any word the list holds), a
    hyphenated one and one of two words whole."""
    monkeypatch.setattr(live, "words", [word])
    assert typed(f"Thanks comma. {word} will call.") == f"Thanks, {word} will call."


def test_a_name_of_your_words_before_a_said_new_line_keeps_its_capital(monkeypatch):
    """The held line break's letters mustn't join the name ("New York" was
    "new York" before a new line)."""
    from tuxtalk.text.normalize import LINE_BREAK
    assert LINE_BREAK.startswith("\xa7")       # where word_cases ends a name
    monkeypatch.setattr(live, "words", ["New York"])
    assert typed("Thanks comma. New York new line next.") == "Thanks, New York.\nNext."


@pytest.mark.parametrize("word, small", [("Well-known", "well-known"),
                                         ("Jean-Luc", "Jean-Luc")])
def test_a_hyphenated_word_is_looked_up_whole_then_by_its_first_part(word, small):
    assert word_cases.lowercased(word) == small


def test_the_german_komma_takes_the_capital_from_english_dictation():
    """German commands with English dictation: "Komma" is "comma"."""
    assert typed("See you tomorrow Komma. Bring snacks.", lang="de") == \
        "See you tomorrow, bring snacks."


@pytest.mark.parametrize("language, lang", [("de", "en"), ("de", "de")])
def test_nouns_keep_their_capital_in_german_dictation(monkeypatch, language, lang):
    """German dictated with "comma" or "Komma", through the pipeline: "Hand",
    a German noun, keeps its capital."""
    live.apply(Settings(command_language=lang))
    monkeypatch.setattr(live, "ai_engine", None)
    mark = "Komma" if lang == "de" else "comma"
    assert pipeline._prepared(f"Bis morgen {mark}. Hand aufs Herz.", job(language), True, "",
                              ai=False) \
        == "Bis morgen, Hand aufs Herz."


@pytest.mark.parametrize("heard, typed", [
    # Parakeet's text of the #98 example.
    ("Das ist ein Test, Gedankenstrich. Er läuft, Klammer auf hoffentlich Klammer zu.",
     "Das ist ein Test – er läuft (hoffentlich)."),
    ("Das war knapp, Gedankenstrich. Hand aufs Herz.", "Das war knapp – Hand aufs Herz."),
    ("Bis morgen Komma. Dann gehen wir.", "Bis morgen, dann gehen wir."),
    # A name German writes small goes too (Help says to add it to Your Words).
    ("Danke Komma. Anders kommt.", "Danke, anders kommt."),
])
def test_after_a_said_mark_in_german_a_word_seldom_a_noun_goes_small(monkeypatch, heard, typed):
    """Through the pipeline: "Er", never a noun, carries the sentence on in
    small letters; "Hand" keeps its capital."""
    live.apply(Settings(command_language="de"))
    monkeypatch.setattr(live, "ai_engine", None)
    german = job("de")
    assert german.languages == {"de"}
    assert pipeline._prepared(heard, german, True, "", ai=False) == typed


@pytest.mark.parametrize("command_language, heard, typed", [
    ("en", "Thanks comma. Will Smith is here.", "Thanks, Will Smith is here."),
    ("en", "Thanks em dash. Will Smith.", "Thanks — Will Smith."),
    ("en", "Thanks open parenthesis. Will Smith close parenthesis.", "Thanks (Will Smith)."),
    ("en", "It works. Em dash. Then it stops.", "It works — Then it stops."),
    ("de", "Bis morgen Komma. Dann gehen wir.", "Bis morgen, Dann gehen wir."),
])
def test_with_english_and_german_every_capital_after_a_said_mark_stays(
        monkeypatch, command_language, heard, typed):
    """With nothing before the word to tell "Will" the name from German's
    verb, the capital stays as the engine wrote it, in either language."""
    live.apply(Settings(auto_languages="en,de", command_language=command_language))
    monkeypatch.setattr(live, "ai_engine", None)
    either = job()
    assert either.languages == {"en", "de"}
    assert pipeline._prepared(heard, either, True, "", ai=False) == typed


def test_in_german_a_name_in_your_words_keeps_its_capital_after_a_said_mark(monkeypatch):
    live.apply(Settings(command_language="de"))
    monkeypatch.setattr(live, "words", ["Anders"])
    assert pipeline._prepared("Danke Komma. Anders kommt.", job("de"), True, "", ai=False) \
        == "Danke, Anders kommt."


@pytest.mark.parametrize("before", ["Ich", "Ich weiß, dass ich", "so I"])
def test_with_english_and_german_a_fitted_will_after_a_subject_is_the_verb(before):
    assert word_cases.lowercased("Will", english=True, nouns=True, text="Will gehen.",
                                 before=before) == "will"


def test_an_english_dictation_through_the_pipeline_drops_the_capital(monkeypatch):
    live.apply(Settings())
    monkeypatch.setattr(live, "ai_engine", None)
    assert pipeline._prepared("See you tomorrow comma. Bring snacks.", job("en"), True, "",
                              ai=False) \
        == "See you tomorrow, bring snacks."


@pytest.mark.parametrize("english", [True, False])
@pytest.mark.parametrize("first", ["I\u2019m", "I'll", "I\u2019d", "I", "NASA"])
def test_i_and_an_acronym_keep_their_capital(first, english):
    """After a mid-sentence fit, "I’m" with the curly apostrophe some engines
    write became "i’m"; in any language."""
    assert word_cases.lowercased(first, english=english) == first


@pytest.mark.parametrize("attr, words, word, nouns", [
    ("_LIST", "_lowercase_words", "Bring", False),
    ("_GERMAN_LIST", "_german_lowercase_words", "Gut", True),
])
def test_a_damaged_list_keeps_every_capital(tmp_path, monkeypatch, attr, words, word, nouns):
    """A broken file must not stop dictation: the capitals stay, as before."""
    damaged = tmp_path / "list.txt.gz"
    damaged.write_bytes(gzip.compress(word.lower().encode() + b"\n")[:12] + b"\xff" * 20)
    monkeypatch.setattr(word_cases, attr, damaged)
    getattr(word_cases, words).cache_clear()
    try:
        assert word_cases.lowercased(word, nouns=nouns) == word
    finally:
        getattr(word_cases, words).cache_clear()


def test_the_german_list_ships_with_words_seldom_a_noun():
    """The German list comes with TuxTalk (words/de-lowercase.txt.gz): words
    German puts small inside a sentence ("gut"), never a noun as often as not
    ("Morgen") nor the formal "Sie"."""
    word_cases._german_lowercase_words.cache_clear()
    words = word_cases._german_lowercase_words()
    assert len(words) > 10_000
    assert {"gut", "nächste", "einfach", "schön", "weiter", "ganz"} <= words
    assert not {"haus", "morgen", "leben", "essen", "mal", "recht", "sie", "ihnen", "ihr",
                "u"} & words


def test_the_list_ships_with_everyday_words_and_no_names():
    """The list comes with TuxTalk (words/en-lowercase.txt.gz)."""
    word_cases._lowercase_words.cache_clear()
    words = word_cases._lowercase_words()
    assert len(words) > 50_000
    assert {"bring", "snacks", "so", "now", "could", "it", "let's"} <= words
    assert not {"i", "john", "will", "sage", "river", "hope", "mom", "fedora",
                "zoom", "monday", "telegram", "mint", "b", "x"} & words


def test_a_name_keeps_its_capital_after_a_said_comma_in_another_language(monkeypatch):
    """The English list answers after a comma in any language: a name it
    doesn't hold keeps its capital."""
    live.apply(Settings())
    monkeypatch.setattr(live, "ai_engine", None)
    assert pipeline._prepared("Merci comma. Pierre viendra.", job("fr"), True, "", ai=False) \
        == "Merci, Pierre viendra."


@pytest.mark.parametrize("before, word, written", [
    ("Wieder sehr ", "Unförmlich", "unförmlich"),     # too rare for the list (#71)
    ("Das war ", "Unhöflich", "unhöflich"),
    ("Wir treffen Frau ", "Fröhlich", "Fröhlich"),    # a surname
    ("Ich wohne in ", "Jülich", "Jülich"),            # a town
    ("Viele ", "Jugendliche", "Jugendliche"),
])
def test_a_rare_un_adjective_goes_small_and_a_name_in_lich_keeps_its_capital(
        before, word, written):
    """Said again into a German sentence ("Wieder sehr Unförmlich"), a rare
    adjective kept the engine's capital."""
    assert word_cases.lowercased(word, english=False, nouns=True, before=before) == written
