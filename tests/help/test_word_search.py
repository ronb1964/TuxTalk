"""The matching Help's search and Preferences' search share: words in any
order, case and accents not counting, the match shown in bold."""
from tuxtalk.help import word_search


def _rank(heading, rest, query):
    return word_search.rank(heading, rest, word_search.parse(query))


def test_the_match_is_marked_and_the_text_stays_safe_markup():
    assert word_search.highlight("Ctrl & <Alt>", "&") == "Ctrl <b>&amp;</b> &lt;Alt&gt;"
    assert word_search.highlight("Live Text", "live") == "<b>Live</b> Text"
    assert word_search.highlight("No match", "zzz") == "No match"


def test_the_match_is_found_where_a_word_starts_with_other_names_too():
    assert word_search.first_match("Not again: the processor", "cpu") == (15, 24)
    assert word_search.first_match("explain the AI", "ai") == (12, 14)
    assert word_search.first_match("nothing here", "cpu") is None


def test_accents_dont_count_either_way():
    assert word_search.highlight("Löschen Sie das", "loschen") == "<b>Löschen</b> Sie das"
    assert word_search.highlight("cafe au lait", "Café") == "<b>cafe</b> au lait"


def test_words_in_any_order_find_the_heading_they_are_in():
    assert _rank("Use smart quotes", "", "quotes smart") == 1
    assert _rank("Use smart quotes", "", "smart quotes") == 0


def test_a_word_found_only_in_the_rest_ranks_below_the_heading():
    assert _rank("Numbers", "As digits (3 cats)", "digits") == 2
    assert _rank("Numbers", "As digits", "digits zebra") == 4
    assert _rank("Numbers", "As digits", "zebra") is None
