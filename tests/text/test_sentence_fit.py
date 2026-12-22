"""A dictation fitted into the text on either side of the cursor: the
capital, the spaces and the closing period (sentence_fit)."""
import pytest

import functools

from tuxtalk.text.sentence_fit import WINDOW, capitalised_nouns, dictation_languages, fit, fit_end
from tuxtalk.text.word_cases import lowercased

# The rule an English dictation gets (pipeline._capitals).
ENGLISH = lowercased


@pytest.mark.parametrize("before, after, typed", [
    ("the big ", " dog", "very"),       # between two spaces
    ("the big", " dog", " very"),       # right after the word
    ("the big ", "dog", "very "),       # right before the next word
    ("the big", ", dog", " very"),      # before a comma
], ids=["between spaces", "after a word", "before a word", "before a comma"])
def test_a_word_said_into_the_middle_of_a_sentence_joins_it(before, after, typed):
    assert fit("Very. ", before, after, ENGLISH) == typed


def test_at_the_end_of_a_sentence_still_being_written_it_carries_it_on():
    assert fit("Very. ", "the big", "", ENGLISH) == " very. "


def test_after_a_full_stop_with_no_space_a_new_sentence_gets_its_space():
    assert fit("Next one. ", "done.", "", ENGLISH) == " Next one. "


@pytest.mark.parametrize("before", ["", "end.\n", "end. "])
def test_at_the_start_of_a_line_or_sentence_nothing_changes(before):
    assert fit("Hello there. ", before, "", ENGLISH) == "Hello there. "


def test_i_keeps_its_capital_mid_sentence():
    assert fit("I think. ", "and ", "", ENGLISH) == "I think. "


def test_a_name_keeps_its_capital_mid_sentence():
    assert fit("John will call. ", "Thanks, ", "", ENGLISH) == "John will call. "


def test_another_language_s_first_word_carries_the_sentence_on():
    """The English list can't tell a French word, so there only I, NASA and
    Your Words keep their capital."""
    french = functools.partial(lowercased, english=False)
    assert fit("Demain matin. ", "on se voit ", "", french) == "demain matin. "


def test_one_of_your_words_keeps_its_capitals():
    assert fit("TuxTalk works. ", "so ", "", functools.partial(lowercased, your_words=["TuxTalk"])) == "TuxTalk works. "


def test_a_language_that_capitalises_nouns_keeps_the_capital():
    assert fit("Hund. ", "der große", "", None) == " Hund. "


@pytest.mark.parametrize("before, said, typed", [
    ("ganz ", "Gut", "gut"),                        # a word said again (#71)
    ("die ", "Nächste Woche", "nächste Woche"),     # an adjective before its noun
    ("Wir sehen uns die ", "Nächste", "nächste"),   # said again before " Woche"
    ("Ich weiß nicht, ", "Warum", "warum"),         # a clause after a comma
    ("dass das ", "Funktioniert", "funktioniert"),  # "das" a pronoun before a verb
    ("alles ", "Klar", "klar"),
    ("viel ", "Besser", "besser"),
    ("das ", "Haus", "Haus"),                       # a noun keeps its capital
    ("der ", "Morgen", "Morgen"),                   # both, and often the noun: kept
    ("alles ", "Gute zum Geburtstag", "Gute zum Geburtstag"),   # made a noun
    ("etwas ", "Schönes", "Schönes"),
    ("alles ", "Andere", "andere"),                 # small all the same
    ("ich mache alles ", "Leise", "leise"),
    ("Meine Frau ", "Sagt immer", "sagt immer"),
    ("das ", "Gut gehört mir", "gut gehört mir"),   # a noun seldom: goes small (the cost)
    ("Herr ", "Lange kommt", "lange kommt"),        # a surname that's a word: Your Words
    ("ich habe alles ", "Lange geplant", "lange geplant"),
    ("Thanks, ", "John will call", "John will call"),
])
def test_in_german_only_a_word_seldom_a_noun_loses_the_capital(before, said, typed):
    """Words said into a German sentence: the capital the engine gave the
    first goes when German writes it small nine times in ten and the word
    before doesn't make it a noun (pipeline._capitals' rule where German and
    English may be dictated), given only what the app gives before the
    cursor."""
    german = functools.partial(lowercased, nouns=True)
    assert fit(said, before[-WINDOW:], " jetzt", german) == typed


def test_no_space_goes_after_an_opening_bracket():
    assert fit("Very. ", "the (", "", ENGLISH) == "very. "


def test_a_line_break_after_the_cursor_ends_nothing_early():
    """Text on the next line doesn't follow on the same line: the period stays."""
    assert fit("Very. ", "the big", "\nNext", ENGLISH) == " very. "


@pytest.mark.parametrize("language, spoken, system, nouns", [
    ("de", (), "en_US", True),
    ("lb", (), "en_US", True),
    ("de-CH", (), "en_US", True),
    (None, ("lb-LU",), "en_US", True),
    (None, ("en", "de"), "en_US", True),
    (None, (), "de_CH", True),
    ("en", ("de",), "de_DE", False),
    (None, (), "en_US", False),
    (None, (), "", False),
])
def test_which_languages_capitalise_their_nouns(language, spoken, system, nouns):
    assert capitalised_nouns(dictation_languages(language, spoken, system)) is nouns


def test_said_punctuation_joins_the_word_before_it():
    assert fit(", ", "Hello", "", ENGLISH) == ", "


@pytest.mark.parametrize("before", ["(see the note.)", 'He said "Stop."', "end.”",
                                    "He said \"'Stop!'\"", "Er rief „Los!“", "Er sagte »Halt.«"])
def test_a_closing_bracket_or_quote_after_a_full_stop_still_ends_the_sentence(before):
    assert fit("Next one. ", before, "", ENGLISH) == " Next one. "


@pytest.mark.parametrize("before", ['he said "', "he said “", "he said “‘", "er sagte „", "Hi.\n“"])
def test_no_space_goes_after_an_opening_quote(before):
    assert fit("Very. ", before, "", ENGLISH) == "very. "


def test_qt_s_paragraph_separator_counts_as_a_line_break():
    assert fit("Thanks a lot. ", "Hi John, ", "", ENGLISH) == "Thanks a lot. "


def test_a_sentence_put_in_front_of_another_keeps_its_period():
    assert fit("I am back. ", "Hi. ", "How are", ENGLISH) == "I am back. "


def test_a_dictation_ending_in_a_line_break_starts_the_next_line_clean():
    assert fit("Very.\n", "the big", "dog", ENGLISH) == " very.\n"


def test_a_dictation_starting_with_a_line_break_gets_no_space_before_it():
    assert fit("\nHello. ", "the end", "", ENGLISH) == "\nHello. "


@pytest.mark.parametrize("before, said, following, typed", [
    ("Yesterday ", "After lunch. ", "I went", "after lunch "),
    ("Yesterday ", "After lunch. ", "NASA said", "after lunch "),
    ("I live in ", "Beautiful. ", "New York", "beautiful "),
], ids=["before I", "before an acronym", "before a name"])
def test_a_word_put_inside_a_sentence_keeps_no_period_before_a_capital(before, said, following,
                                                                       typed):
    assert fit(said, before, following, ENGLISH) == typed


def test_a_sentence_put_before_one_starting_with_i_keeps_its_period():
    assert fit("I am back. ", "Hi. ", "I went home", ENGLISH) == "I am back. "


def test_two_sentences_put_inside_one_keep_the_period_before_the_next():
    assert fit("After lunch. We left. ", "Yesterday ", "Today we", ENGLISH) == \
        "after lunch. We left. "


@pytest.mark.parametrize("said, typed", [
    ("The U.S. near. ", "the U.S. near "),
    ("Near Dr. Hill. ", "near Dr. Hill "),
    ("Near J. Smith. ", "near J. Smith "),
], ids=["U.S.", "Dr.", "an initial"])
def test_an_abbreviation_s_period_is_no_sentence_break(said, typed):
    assert fit(said, "I live in ", "New York", ENGLISH) == typed


@pytest.mark.parametrize("said", ["It cost 3.14. We left. ", "See github.com. We left. "])
def test_a_number_or_an_address_before_a_sentence_end_is_still_a_break(said):
    assert fit(said, "Yesterday ", "Today we", ENGLISH).endswith("We left. ")


@pytest.mark.parametrize("text, after, fitted", [
    ("after lunch. ", " dog", "after lunch"),       # mid-line: no period, no second space
    ("after lunch. ", "dog", "after lunch "),       # right before the next word: its space
    (". ", " dog", ""),                             # a held-back end alone
    ("after lunch. ", "", "after lunch. "),         # the end of the field: as it was
    ("after lunch. ", "\nNext", "after lunch. "),   # the end of the line
    ("after lunch. ", " I went", "after lunch."),   # before a capital the period stays
    ("I go. Go. ", " Now", "I go. Go."),            # two sentences: so does theirs
], ids=["mid-line", "before a word", "held end", "end of field", "end of line",
        "before a capital", "two sentences"])
def test_the_end_of_a_type_at_pause_phrase_fits_the_text_after_the_cursor(text, after, fitted):
    assert fit_end(text, after) == fitted
