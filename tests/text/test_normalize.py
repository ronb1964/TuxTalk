"""Spoken punctuation and commands turned into text (normalize_text), and
the same words left alone where they are ordinary English."""
import pytest

from tuxtalk.config import Settings
from tuxtalk.service import live_settings as live
from tuxtalk.service.dictation_text import prepare_text
from tuxtalk.text import word_cases
from tuxtalk.text.normalize import LINE_BREAK, normalize_text

def test_basic_punct():
    s = "thank you comma this is great exclamation point"
    assert normalize_text(s) == "Thank you, this is great!"

def test_space_before_bang_removed():
    s = "thank you very much !"
    assert normalize_text(s) == "Thank you very much!"

def test_quotes_and_comma():
    # "open quote ... close quote" preserves inner text as literal
    # (punctuation commands are NOT processed inside quotes), in smart
    # quotes, capitalised and punctuated like any other quote.
    s = "open quote hello comma world close quote exclamation point"
    assert normalize_text(s) == "\u201cHello comma world!\u201d"


@pytest.mark.parametrize("said, written", [
    ("he said open quote hello close quote", "He said \u201chello.\u201d"),
    ("open quote hello close quote he said", "\u201cHello\u201d he said."),
    ("she called it open quote the beast close quote and laughed",
     "She called it \u201cthe beast\u201d and laughed."),
])
def test_quoted_words_get_smart_quotes_and_sentence_capitals(said, written):
    assert normalize_text(said) == written


@pytest.mark.parametrize("said, written", [
    ("he said quote hello quote", "He said \u201chello.\u201d"),
    ("he said quote hi quote and she said quote bye quote",
     "He said \u201chi\u201d and she said \u201cbye.\u201d"),
])
def test_a_bare_quote_opens_and_then_closes_with_no_spaces_inside(said, written):
    """Not 'He said " hello ".': each "quote" pairs with the next one."""
    assert normalize_text(said) == written

def test_ellipsis_and_caps():
    s = "this is fine dot dot dot next sentence"
    # auto-period adds a period at the end of the line
    assert normalize_text(s) == "This is fine\u2026 Next sentence."

def test_newlines_tabs():
    s = "first line newline press tab indented second line period"
    # \u00a7SHIFT_ENTER\u00a7 markers become key presses when typed (service/delivery.py)
    # Auto-period adds periods at line ends
    assert normalize_text(s) == "First line.\u00a7SHIFT_ENTER\u00a7\tIndented second line."

def test_return_commands():
    """"return" and "line break" each start a new line."""
    # Test "return" - returns \u00a7SHIFT_ENTER\u00a7 markers, auto-adds periods.
    # Like "new line", it takes the spaces around it, so the next line
    # doesn't start with one.
    s = "first line return second line"
    assert normalize_text(s) == "First line.\u00a7SHIFT_ENTER\u00a7Second line."

    # Test "line break"
    s = "first line line break second line"
    assert normalize_text(s) == "First line.\u00a7SHIFT_ENTER\u00a7Second line."

    # Test "new paragraph" for double line break
    # The regex for "new paragraph" eats surrounding whitespace/punctuation,
    # so no space appears after the second marker.
    s = "first paragraph new paragraph second paragraph"
    assert normalize_text(s) == "First paragraph.\u00a7SHIFT_ENTER\u00a7\u00a7SHIFT_ENTER\u00a7Second paragraph."

    # Test "paragraph break"
    s = "first paragraph paragraph break second paragraph"
    assert normalize_text(s) == "First paragraph.\u00a7SHIFT_ENTER\u00a7\u00a7SHIFT_ENTER\u00a7Second paragraph."


# =====================================================================
# Context-aware protection: command words used as English nouns must
# NOT be replaced with punctuation, or "period of time" becomes
# "period. Of time".
# =====================================================================

def test_period_of_time_preserved():
    """'period of [noun]' is a fixed noun phrase, not a sentence terminator."""
    s = "we waited a fairly long period of time"
    assert normalize_text(s) == "We waited a fairly long period of time."

def test_period_after_adjective_preserved():
    """'[adjective] period' is noun usage."""
    s = "during a brief period"
    assert normalize_text(s) == "During a brief period."

def test_period_after_article_preserved():
    """'the/this/that period' is noun usage."""
    s = "the period was difficult"
    assert normalize_text(s) == "The period was difficult."

def test_period_still_works_as_command():
    """End-of-clause 'period' still acts as sentence terminator."""
    s = "I am going home period new sentence here"
    assert normalize_text(s) == "I am going home. New sentence here."

def test_in_return_preserved():
    """'in return' is a fixed phrase, not a line break command."""
    s = "he gave me nothing in return"
    assert normalize_text(s) == "He gave me nothing in return."

def test_tax_return_preserved():
    """'tax return' should not become 'tax [line break]'."""
    s = "I filed my tax return yesterday"
    assert normalize_text(s) == "I filed my tax return yesterday."

def test_his_return_preserved():
    """Possessive + return is noun usage."""
    s = "we celebrated his return home"
    assert normalize_text(s) == "We celebrated his return home."

def test_dash_of_salt_preserved():
    """'dash of [word]' is recipe/measurement noun usage."""
    s = "add a dash of salt to the recipe"
    assert normalize_text(s) == "Add a dash of salt to the recipe."

def test_great_quote_preserved():
    """'[adjective] quote' is noun usage."""
    s = "she said a great quote about life"
    assert normalize_text(s) == "She said a great quote about life."


@pytest.mark.parametrize("said, written", [
    ("he told me quote we won't quote", "He told me \u201cwe won't.\u201d"),
    ("he told me quote we won\u2019t quote", "He told me \u201cwe won\u2019t.\u201d"),
    ("she said quote never quote", "She said \u201cnever.\u201d"),
    ("she said quote never again quote", "She said \u201cnever again.\u201d"),
    ("she said quote me too quote", "She said \u201cme too.\u201d"),
    ("she said quote of the people quote", "She said \u201cof the people.\u201d"),
    ("please quote hello quote", "Please \u201chello.\u201d"),
    ("he said quote it was fine quote", "He said \u201cit was fine.\u201d"),
    ("he said quote this quote", "He said \u201cthis.\u201d"),
    ("please quote we will quote", "Please \u201cwe will.\u201d"),
    ("quote me never quote", "\u201cMe never.\u201d"),
    ("she said quote me you should not quote", "She said \u201cme you should not.\u201d"),
    ("she said quote I don't want to quote", "She said \u201cI don't want to.\u201d"),
])
def test_a_quotation_pairs_whatever_words_are_next_to_quote(said, written):
    """Words that could make "quote" the verb or the noun ("please", "won't",
    "me", "this") are often inside a quotation too: two quotes are still a pair."""
    assert normalize_text(said) == written


@pytest.mark.parametrize("said", [
    "I want to quote him on that",
    "I want to quote him on that.",
    "quote of the day",
    "don't quote me on that",
    "I'd like to quote you on that",
    "can you send me a quote for the job",
    "the price quote and the insurance quote",
    "I like to quote him and quote her",
])
def test_quote_said_as_a_word_is_typed_as_the_word(said):
    typed = normalize_text(said)
    assert '"' not in typed and "\u201c" not in typed and "\u201d" not in typed
    assert typed.lower().count("quote") == said.lower().count("quote")


@pytest.mark.parametrize("said, written", [
    ("to quote Einstein quote imagination is everything quote",
     "To quote Einstein \u201cimagination is everything.\u201d"),
    ("To quote Einstein, quote, imagination is everything, quote.",
     "To quote Einstein, \u201cimagination is everything.\u201d"),
    ("quote me too quote then to quote Einstein", "\u201cMe too\u201d then to quote Einstein."),
    ("I want to quote him he said quote hello quote", "I want to quote him he said \u201chello.\u201d"),
    ("he said quote don't quote me quote", "He said \u201cdon't quote me.\u201d"),
    ("that's a great quote he said quote thanks quote",
     "That's a great quote he said \u201cthanks.\u201d"),
])
def test_a_quotation_next_to_the_word_quote_gets_its_marks(said, written):
    """Of an odd number of quotes, one is the word: the one "to", "a great"
    or "don't ... me" beside it points to."""
    assert normalize_text(said) == written


@pytest.mark.parametrize("said, written", [
    ("he said quote hello unquote", "He said \u201chello.\u201d"),
    ("he said quote hello end quote and left", "He said \u201chello\u201d and left."),
    ("to quote Einstein quote imagination is everything unquote",
     "To quote Einstein \u201cimagination is everything.\u201d"),
    ("he said quote hello close quote", "He said \u201chello.\u201d"),
    ("begin quote hello end quote", "\u201cHello.\u201d"),
    ("open quote hello quote", "\u201cHello.\u201d"),
    ("He said, quote, hello, unquote.", "He said, \u201chello.\u201d"),
])
def test_unquote_and_end_quote_close_what_quote_opened(said, written):
    assert normalize_text(said) == written


@pytest.mark.parametrize("said, written", [
    ("his quote was helpful and her quote was accurate",
     "His quote was helpful and her quote was accurate."),
    ("that quote was great and this quote too", "That quote was great and this quote too."),
    ("I liked his quote and her quote", "I liked his quote and her quote."),
    ("I love this quote and that quote", "I love this quote and that quote."),
    ("I liked his quote and her quote he said quote hello quote",
     "I liked his quote and her quote he said \u201chello.\u201d"),
])
def test_two_quotes_after_this_or_his_stay_the_word(said, written):
    """"his quote ... her quote" are two nouns, not a quotation of the words
    between them; one after "quote" that only "this" follows still closes it
    ("he said quote this quote")."""
    assert normalize_text(said) == written


@pytest.mark.parametrize("said", [
    "open quote hello comma world close quote",
    "begin quote hello comma world end quote",
    "open quote hello comma world unquote",
    "begin quotes hello comma world close quotes",
])
def test_every_open_and_close_quote_phrase_keeps_the_words_inside_as_said(said):
    assert normalize_text(said) == "\u201cHello comma world.\u201d"


@pytest.mark.parametrize("said, written", [
    ("the end quote was long", "The end quote was long."),
    ("he said end quote", "He said end quote."),
    ("unquote", "Unquote."),
    # "close quote" may close what the dictation before opened.
    ("how are you close quote", "How are you.\u201d"),
])
def test_unquote_or_end_quote_with_nothing_open_is_typed_as_said(said, written):
    assert normalize_text(said) == written


def test_the_quote_that_quote_unquote_puts_in_marks_is_not_paired_again():
    assert normalize_text("quote unquote quote hello quote") == "\u201cQuote\u201d hello \"."


def test_quote_unquote_puts_the_next_word_in_quotes():
    assert normalize_text("it was a quote unquote small problem") == \
        "It was a \u201csmall\u201d problem."
    assert normalize_text("it was quote unquote") == "It was quote unquote."


@pytest.mark.parametrize("said, written", [
    ("He said, quote, hello, quote.", "He said, \u201chello.\u201d"),
    ("She said quote. Never. Quote.", "She said \u201cNever.\u201d"),
])
def test_the_engines_commas_and_stops_around_a_spoken_quote_go(said, written):
    """Not 'He said, \u201c hello.\u201d' or '\u201cNever..\u201d'."""
    assert normalize_text(said) == written


def test_comma_operator_preserved():
    """'comma operator' is a programming term, not a punctuation command."""
    s = "the comma operator in C is useful"
    assert normalize_text(s) == "The comma operator in C is useful."

def test_comma_still_works_between_clauses():
    """Bare 'comma' between phrases still produces a comma."""
    s = "first item comma second item comma third item"
    assert normalize_text(s) == "First item, second item, third item."


# =====================================================================
# Standalone-"i" capitalization. Whisper transcribes the pronoun "I"
# as lowercase when it appears mid-sentence; cap_first only handles
# the first letter of a line, so mid-sentence occurrences slip through.
# =====================================================================

def test_standalone_i_capitalized_midsentence():
    """Lowercase 'i' as a standalone pronoun mid-sentence becomes 'I'."""
    s = "today i went to the store"
    assert normalize_text(s) == "Today I went to the store."

def test_multiple_standalone_i_capitalized():
    """All standalone 'i' occurrences in one sentence get capitalized."""
    s = "i think i can do it"
    assert normalize_text(s) == "I think I can do it."

def test_i_contraction_capitalized_midsentence():
    """'i'll', 'i'm', 'i've', 'i'd' mid-sentence get capitalized."""
    s = "tomorrow i'll go and i'm sure i've earned it"
    assert normalize_text(s) == "Tomorrow I'll go and I'm sure I've earned it."

def test_words_containing_i_not_touched():
    """Words like 'in', 'it', 'iPad' must NOT be altered."""
    s = "the iPad is in it"
    # cap_first capitalizes the leading 'T' of "the"; "iPad", "in", "it" untouched
    assert normalize_text(s) == "The iPad is in it."

def test_existing_uppercase_I_unchanged():
    """An already-capitalized 'I' is left alone (no double processing)."""
    s = "I already said I would"
    assert normalize_text(s) == "I already said I would."


# =====================================================================
# Numbers, abbreviations, times, dashes and command words that
# normalization must not corrupt.
# =====================================================================

def test_decimals_and_prices_preserved():
    """Periods inside numbers must not get split: '3.5' must not become '3. 5'."""
    assert normalize_text("version 3.5 costs $19.99") == "Version 3.5 costs $19.99."


def test_single_letter_abbreviations_preserved():
    """'U.S.' / 'e.g.' must not be split into 'U. S.' / 'e. G.'"""
    assert normalize_text("the U.S. economy grew") == "The U.S. economy grew."
    assert normalize_text("this is useful e.g. when testing") == "This is useful e.g. when testing."


def test_am_prefixed_words_not_time_formatted():
    """Number + word starting with 'am'/'pm' must not be treated as a time."""
    assert normalize_text("there are 5 among us") == "There are 5 among us."
    assert normalize_text("I ate 3 amazing tacos") == "I ate 3 amazing tacos."


@pytest.mark.parametrize("said", ["Wir treffen uns um 12 am Montag", "Um 5 am Bahnhof"])
def test_german_am_after_a_time_word_stays_the_word(said):
    """In German "am" is a word ("on the"), not the English a.m."""
    assert normalize_text(said, lang="de") == said + "."


def test_time_formatting_still_works():
    """Real times keep getting normalized alongside the rule above."""
    assert "11:30 PM" in normalize_text("meet me at 11. 30 p. m. sharp")
    assert normalize_text("meet at 5 am Monday") == "Meet at 5 AM Monday."
    assert "5 PM" in normalize_text("the store closes at 5 p. m. tonight")


def test_em_dash_command_works():
    """'em dash' is handled before the 'dash' rule, which would leave 'em-'."""
    assert normalize_text("wait em dash then go") == "Wait — then go."


def test_dash_command_still_works():
    """Plain 'dash' still produces a tight hyphen."""
    assert normalize_text("five dash three") == "Five-three."


def test_return_verb_not_treated_as_command():
    """Common verb uses of 'return' must not insert a line break."""
    out = normalize_text("I want to return this item tomorrow")
    assert "§SHIFT_ENTER§" not in out
    assert "return this item" in out

    out = normalize_text("she will return next week")
    assert "§SHIFT_ENTER§" not in out
    assert "will return" in out

    out = normalize_text("please return it to the store")
    assert "§SHIFT_ENTER§" not in out


@pytest.mark.parametrize("said, typed", [
    ("every tab shows", "Every tab shows."),
    ("the tabs in Claude Desktop", "The tabs in Claude Desktop."),
    ("open a new tab in the browser", "Open a new tab in the browser."),
    ("tab hello world", "Tab hello world."),
    ("first tab second tab third", "First tab second tab third."),
    # Talking about the key, not pressing it.
    ("press the tab key to indent", "Press the tab key to indent."),
    ("press tab key to indent", "Press tab key to indent."),
])
def test_tab_on_its_own_is_typed_as_the_word(said, typed):
    assert normalize_text(said) == typed


def test_press_tab_at_the_start_indents_the_line():
    assert normalize_text("press tab hello world") == "\tHello world."
    assert normalize_text("press tab press tab hello") == "\t\tHello."


def test_a_dot_said_right_after_press_tab_is_kept():
    """"tab dot net" read as an address became "tab.net", and the Tab took
    the dot as the engine's own: "Name\tnet."."""
    assert normalize_text("name press tab dot net") == "Name\t.net."
    assert normalize_text("hello. press tab. world") == "Hello.\tWorld."


@pytest.mark.parametrize("heard, typed", [
    ("I don't like the word literal, comma.", "I don't like the word comma."),
    ("Literal, comma.", "Comma."),
    ("I don't like the word comma.", "I don't like the word comma."),
])
def test_a_pause_after_literal_still_types_the_word(heard, typed):
    """The engine writes a pause after "literal" as a comma: the word went,
    taken for a comma said at the end ("the word literal.")."""
    assert normalize_text(heard) == typed


@pytest.mark.parametrize("said, lang, typed", [
    ("done period literal new line is a command", "en", "Done. New line is a command."),
    ("is it done question mark literal comma", "en", "Is it done? Comma."),
    ("listo punto literal coma es una palabra", "es", "Listo. Coma es una palabra."),
])
def test_a_literal_word_starting_a_sentence_gets_its_capital(said, lang, typed):
    assert normalize_text(said, lang=lang) == typed


def test_literal_press_tab_types_the_words():
    assert normalize_text("literal press tab to continue") == "Press tab to continue."
    assert normalize_text("literal press, tab to continue") == "Press tab to continue."


@pytest.mark.parametrize("said, typed", [
    ("type literal open parenthesis", "Type open parenthesis."),
    ("the word em dash", "The word em dash."),
    ("literal soft break please", "Soft break please."),
    ("literal close quote", "Close quote."),
    ("he said literal open quote now", "He said open quote now."),
    ("literal open quote hello literal close quote", "Open quote hello close quote."),
    ("literal begin quotes", "Begin quotes."),
    ("say literal end quotes here", "Say end quotes here."),
    ("he said open quote stop literal close quote now close quote",
     "He said “stop close quote now.”"),
])
def test_literal_types_the_words_of_every_mark(said, typed):
    """Brackets, the em dash, the soft break and the quote commands were
    left out of "literal": it typed the mark."""
    assert normalize_text(said) == typed


# --- append_auto_punct: auto-period/space placement around line-break markers ---

from tuxtalk.text.normalize import append_auto_punct

_M = "§SHIFT_ENTER§"


def test_auto_punct_plain_text():
    assert append_auto_punct("Hello world", True, True) == "Hello world. "
    assert append_auto_punct("Hello world.", True, True) == "Hello world. "
    assert append_auto_punct("Hello", False, False) == "Hello"


@pytest.mark.parametrize("auto_space", [False, True])
def test_the_full_stop_at_the_end_goes_before_a_said_tab(auto_space):
    """No space after the Tab either: the next field starts clean."""
    assert append_auto_punct("Name\t", True, auto_space) == "Name.\t"
    assert append_auto_punct("Name\t\t", True, auto_space) == "Name.\t\t"
    assert append_auto_punct(f"Name\t{LINE_BREAK}", True, auto_space) == f"Name.\t{LINE_BREAK}"


@pytest.mark.parametrize("lang", ["en", "bg", "ru"])
def test_a_private_use_glyph_in_the_text_stays(lang):
    """A font's icon, from a snippet: the marks normalize keeps for itself
    while it works are its own characters, taken out only where it made
    them."""
    glyphs = "\ue001\ue002"
    assert glyphs in normalize_text(f"Branch {glyphs} main", lang=lang)


def test_a_comma_at_the_end_gets_no_full_stop_after_it():
    assert append_auto_punct("Name,", True, False) == "Name,"
    assert append_auto_punct("Name,\t", True, False) == "Name,\t"


def test_auto_punct_no_orphan_period_after_trailing_break():
    """'hello new line' must not leave an orphan '. ' after the line break."""
    assert append_auto_punct(f"Hello.{_M}", True, True) == f"Hello.{_M}"


def test_auto_punct_period_goes_before_trailing_break():
    assert append_auto_punct(f"Hello{_M}", True, True) == f"Hello.{_M}"
    assert append_auto_punct(f"Hello{_M}{_M}", True, True) == f"Hello.{_M}{_M}"


def test_auto_punct_only_markers_untouched():
    assert append_auto_punct(_M, True, True) == _M


# --- protection lists must not swallow the command ---

def test_return_command_after_pronoun_still_works():
    """'thank you return' is a very common dictation ending — must break line."""
    assert normalize_text("thank you return") == f"Thank you.{_M}"


def test_return_command_before_sentence_starter_still_works():
    """Utterance-initial 'return' followed by a normal sentence must break + capitalize."""
    out = normalize_text("return this is a test")
    assert _M in out
    assert "This is a test." in out


@pytest.mark.parametrize("said, typed", [
    ("name press tab address", "Name\taddress."),
    # The engine's commas and periods around the command go with it, and the
    # next field doesn't start with a space.
    ("Name, press tab, address.", "Name\taddress."),
    ("Name. Press Tab. Address.", "Name.\tAddress."),
    ("first press tab second press tab third", "First\tsecond\tthird."),
    # A short pause after "press" comes from Parakeet as a comma.
    ("Name, press, tab, address.", "Name\taddress."),
])
def test_press_tab_between_fields_types_a_tab(said, typed):
    assert normalize_text(said) == typed


def test_line_starting_with_protected_word_is_capitalized():
    """A protected word at line start must still get sentence capitalization."""
    assert normalize_text("return to sender was my favorite song") == "Return to sender was my favorite song."


# --- cap_first: don't capitalize past the start of the line -----------------
# The capitalization pass must not scan forward to the first letter it can
# find, or a line opening with a number or symbol gets its *second* word
# capitalized.

def test_line_starting_with_a_year_does_not_capitalize_the_next_word():
    assert normalize_text("2024 was a good year") == "2024 was a good year."


def test_line_starting_with_a_price_does_not_capitalize_the_next_word():
    assert normalize_text("$50 is too much") == "$50 is too much."


def test_line_starting_with_a_count_does_not_capitalize_the_next_word():
    assert normalize_text("15 minutes later he left") == "15 minutes later he left."


def test_email_address_at_line_start_is_not_capitalized():
    assert normalize_text("rbrand@example.com is my email") == "rbrand@example.com is my email."


def test_url_at_line_start_is_not_capitalized():
    assert normalize_text("github.com/ronb1964 has the code") == "github.com/ronb1964 has the code."


def test_opening_quote_is_still_skipped_when_capitalizing():
    assert normalize_text('"hello there" she said') == '"Hello there" she said.'


def test_ordinary_sentences_are_still_capitalized():
    assert normalize_text("the meeting went well") == "The meeting went well."


# --- a.m./p.m. must not swallow the sentence period -------------------------
# "a.m." ends in a period that can also be the full stop. Rewriting it to "AM"
# must keep that period, or two sentences merge into one.

def test_am_at_end_of_text_keeps_its_period():
    assert normalize_text("It starts at 5 p.m.") == "It starts at 5 PM."


def test_am_mid_text_does_not_gain_a_period_even_before_a_capital():
    """Deliberate limitation, documented rather than guessed at.

    "9 a.m. We should be early" and "8 a.m. Tuesday" are grammatically
    identical, and a following capital cannot tell them apart because Whisper
    capitalizes proper nouns as well as sentence starts. Adding a period here
    would split ordinary sentences in two, which is worse than leaving one out: a
    wrong split corrupts text the user must notice and repair, while a missing
    full stop merely reads a little short.
    """
    assert normalize_text("The meeting is at 9 a.m. We should be early.") == \
        "The meeting is at 9 AM We should be early."


def test_am_with_minutes_mid_text_does_not_gain_a_period():
    assert normalize_text("Dinner is at 7:30 p.m. Bring a dish.") == \
        "Dinner is at 7:30 PM Bring a dish."


def test_am_mid_sentence_does_not_gain_a_period():
    assert normalize_text("Call me at 9 a.m. tomorrow if you can.") == \
        "Call me at 9 AM tomorrow if you can."


def test_am_followed_by_a_lowercase_word_does_not_gain_a_period():
    assert normalize_text("I woke at 6 a.m. and went running.") == \
        "I woke at 6 AM and went running."


# --- a.m./p.m. must not split a sentence at a proper noun -------------------
# Whisper capitalizes proper nouns as well as sentence starts, so "uppercase
# word follows" is not evidence that the abbreviation's period was also a full
# stop. "8 a.m. Tuesday" is an ordinary thing to dictate.

def test_am_before_a_weekday_does_not_gain_a_period():
    assert normalize_text("we start at 8 a.m. Tuesday") == "We start at 8 AM Tuesday."


def test_pm_before_a_weekday_does_not_gain_a_period():
    assert normalize_text("the deadline is 5 p.m. Friday") == "The deadline is 5 PM Friday."


def test_am_before_a_month_does_not_gain_a_period():
    assert normalize_text("the 8 a.m. January review") == "The 8 AM January review."


def test_pm_before_a_timezone_does_not_gain_a_period():
    assert normalize_text("call me at 5 p.m. EST") == "Call me at 5 PM EST."


def test_am_mid_sentence_before_a_capitalized_word_does_not_gain_a_period():
    assert normalize_text("the 9 a.m. Monday meeting is cancelled") == \
        "The 9 AM Monday meeting is cancelled."


# --- filenames must not be split into two sentences -------------------------

def test_a_filename_is_not_split_into_two_sentences():
    """The pass that puts a space after a sentence period protects decimals
    ("19.99") and single-letter abbreviations ("e.g."), and a separate guard
    protects domains ("example.com"). Filenames need the same, or "report.pdf"
    becomes "report. Pdf" — the extension capitalized as a new sentence."""
    assert normalize_text("the file is report.pdf") == "The file is report.pdf."


def test_common_file_extensions_survive():
    for name in ("notes.txt", "photo.jpeg", "archive.tar", "script.py",
                 "sheet.xlsx", "song.mp3", "readme.md"):
        out = normalize_text(f"open {name} now")
        assert name in out, f"{name} was mangled into {out!r}"


def test_a_domain_still_survives():
    """Domains stay whole alongside the filename rule."""
    assert "example.com" in normalize_text("go to example.com for info")


def test_a_real_sentence_boundary_is_still_spaced():
    """The guard must not stop genuine missing-space repairs."""
    assert normalize_text("this is one.this is two") == "This is one. This is two."


# --- i.e. is not the pronoun "I" --------------------------------------------

def test_ie_is_not_capitalized_as_the_pronoun():
    """The standalone-"i" rule uses \\bi\\b, and the dot in "i.e." is a word
    boundary — so "i.e." must be kept from becoming "I.e." mid-sentence."""
    assert normalize_text("use it, i.e. the new one") == "Use it, i.e. the new one."


def test_the_pronoun_i_is_still_capitalized():
    assert normalize_text("then i went home") == "Then I went home."


def test_i_at_the_end_of_a_sentence_is_still_capitalized():
    assert normalize_text("that was me and i") == "That was me and I."


# --- a line already ending in punctuation gets no extra period --------------

def test_a_line_ending_in_a_colon_gets_no_period():
    """A dictated colon or semicolon counts as "already punctuated" too, so
    it doesn't collect a period: "the plan:." """
    assert normalize_text("here is the plan colon") == "Here is the plan:"


def test_a_line_ending_in_a_semicolon_gets_no_period():
    assert normalize_text("first do this semicolon") == "First do this;"


# --- times must not capitalize the word that follows -------------------------

def test_a_spaced_am_does_not_capitalize_the_next_word():
    """Whisper writes "9 a. m.", which time formatting collapses to "9 AM".
    The capitalization pass must not treat the "m." as a sentence ending and
    upper-case the following word."""
    assert normalize_text("meet at 9 a. m. tomorrow") == "Meet at 9 AM tomorrow."


def test_a_spaced_pm_does_not_capitalize_the_next_word():
    assert normalize_text("it was 5 p. m. and dark") == "It was 5 PM and dark."


def test_a_time_ending_the_sentence_keeps_its_period():
    """Pinned behaviour: the abbreviation's dot doubles as the full stop."""
    assert normalize_text("we start at 8 a. m.") == "We start at 8 AM."


# --- append_auto_punct edge cases ------------------------------------------


def test_auto_punct_leaves_a_trailing_colon_alone():
    assert append_auto_punct("here is the plan:", True, False) == "here is the plan:"


def test_auto_punct_leaves_a_trailing_semicolon_alone():
    assert append_auto_punct("first do this;", True, False) == "first do this;"


def test_auto_punct_does_not_invent_a_period_from_silence():
    """A whitespace-only utterance must not become a lone "." injected into
    the document — a stray full stop from a recording of nothing."""
    assert append_auto_punct("   ", True, False).strip() == ""


def test_auto_punct_still_adds_a_period_to_a_normal_sentence():
    assert append_auto_punct("this is a sentence", True, False) == "this is a sentence."


# --- the auto-period preference must actually be honoured -------------------

def test_normalize_can_be_told_not_to_add_a_period():
    """_prepare_text calls normalize_text BEFORE append_auto_punct, so
    normalize_text must honour Period at the end's As heard itself, or the
    period is already there by the time the preference is consulted."""
    assert normalize_text("this is a sentence", auto_period=False) == "This is a sentence"


def test_normalize_adds_a_period_by_default():
    assert normalize_text("this is a sentence") == "This is a sentence."


def test_auto_period_off_still_normalizes_everything_else():
    """Turning the period off must not turn off capitalization or spacing."""
    out = normalize_text("hello comma world", auto_period=False)
    assert out == "Hello, world"


# Parakeet sometimes ends "New line" with a colon, not a period; the colon goes
# with the command rather than starting the new line (": Go to ...").
@pytest.mark.parametrize("said", [
    "New line: Go to the shop.",
    "New line; go to the shop.",
    "New paragraph: Go to the shop.",
])
def test_punctuation_after_a_line_break_command_goes_with_it(said):
    out = normalize_text(said)
    assert out.replace("§SHIFT_ENTER§", "") == "Go to the shop."


@pytest.mark.parametrize("said, lang, expected", [
    ("New line?", "en", _M),
    ("New line!", "en", _M),
    ("New paragraph?", "en", _M * 2),
    ("Is it ready new line?", "en", f"Is it ready.{_M}"),
    ("Hello new line? What is next", "en", f"Hello.{_M}What is next."),
    ("Neue Zeile?", "de", _M),
    ("Neuer Absatz!", "de", _M * 2),
    ("¿Nueva línea?", "es", _M),
    ("Nouvelle ligne ?", "fr", _M),
    ("New line question mark", "en", f"{_M}?"),     # said after it: the user's own
    ("New line? .5 kg", "en", f"{_M}.5 kg."),          # the next word's own dot
    ("New line .NET is fine", "en", f"{_M}.NET is fine."),
    ("New line.Next one", "en", f"{_M}Next one."),      # the engine's, run on
    ("New line..Next", "en", f"{_M}Next."),
    ("New line.5 kg", "en", f"{_M}.5 kg."),
    ("New line..5 kg", "en", f"{_M}.5 kg."),
    ("Neue Zeile.Über", "de", f"{_M}Über."),
    ("New line .Xauthority file", "en", f"{_M}.Xauthority file."),
    ("New line ...and then", "en", f"{_M}And then."),
    ("Name press tab? Address", "en", "Name\tAddress."),
    ("¿Press tab? Dirección", "es", "\tDirección."),
])
def test_a_line_break_said_in_a_questioning_tone_starts_a_clean_line(said, lang, expected):
    """"New line" said like a question left the engine's "?" at the start of
    the new line (#84), as its period never was. A question mark said
    after the break is still typed."""
    assert normalize_text(said, lang=lang) == expected


@pytest.mark.parametrize("whole", [True, False], ids=["a dictation", "a phrase after a pause"])
def test_a_line_break_said_like_a_question_types_only_the_break(monkeypatch, whole):
    monkeypatch.setattr(live, "ai_engine", None)
    live.apply(Settings())
    assert prepare_text("New line?", True, True, True, ai=False, whole=whole,
                        settings=live) == _M


@pytest.mark.parametrize("said", ["New line? John at gmail dot com.",
                                  "New line?! John at gmail dot com."])
def test_an_address_said_after_a_questioning_line_break_gets_no_period(monkeypatch, said):
    """An address on its own line is typed as it is, however "new line"
    before it was said."""
    monkeypatch.setattr(live, "ai_engine", None)
    live.apply(Settings())
    assert prepare_text(said, True, True, True, ai=False, settings=live) \
        == f"{_M}john@gmail.com "


# --- hour and minutes run together ("641 p.m.") --------------------------------
# Parakeet writes the same spoken time different ways: "6.41 p.m." one time,
# "641 p.m." the next. Both must become 6:41 PM.

@pytest.mark.parametrize("heard, typed", [
    ("So your 641 p.m. draft is what we sent.", "So your 6:41 PM draft is what we sent."),
    ("meet at 1130 a.m. sharp", "Meet at 11:30 AM sharp."),
    ("lunch at 115 p.m. today", "Lunch at 1:15 PM today."),
    ("it starts at 1015 am", "It starts at 10:15 AM."),
])
def test_run_together_times_get_their_colon(heard, typed):
    assert normalize_text(heard).rstrip() == typed


@pytest.mark.parametrize("heard, number", [
    ("we sold 2000 pm units", "2000"),         # not an hour and minutes
    ("the 1365 a.m. broadcast", "1365"),
    ("about 675 p.m. readings", "675"),       # 75 minutes is no time
])
def test_numbers_that_cannot_be_times_are_left_alone(heard, number):
    out = normalize_text(heard)
    assert number in out and ":" not in out


# A comma the user says before a line break is kept, so a letter greeting said
# as "dear john comma new line" keeps its comma, and no period appears with the
# auto-period preference off.
@pytest.mark.parametrize("said, expected", [
    ("dear john comma new line thanks for the update",
     f"Dear john,{_M}Thanks for the update."),
    ("hi sarah comma new paragraph how are you",
     f"Hi sarah,{_M}{_M}How are you."),
])
def test_comma_before_a_line_break_is_kept(said, expected):
    assert normalize_text(said) == expected


# A comma the engine writes before a spoken "new line" is a pause, not the
# user's comma, so it goes and the line gets its full stop, as with paragraphs.
# A greeting's stays (test_a_greeting_keeps_its_comma_before_a_new_line).
@pytest.mark.parametrize("said, expected", [
    ("Call John, new line thanks", f"Call John.{_M}Thanks."),
    ("I finished the van, new line, next I'll do the bed.",
     f"I finished the van.{_M}Next I'll do the bed."),
    ("Buy milk, newline, eggs, newline, bread.",
     f"Buy milk.{_M}Eggs.{_M}Bread."),
    ("first line, line break, second", f"First line.{_M}Second."),
    ("Okay, new line.", f"Okay.{_M}"),
])
def test_engine_comma_before_a_line_break_goes(said, expected):
    assert normalize_text(said) == expected


def test_engine_comma_before_a_final_line_break_with_auto_period_off():
    assert normalize_text("Okay, new line.", auto_period=False) == f"Okay{_M}"


def test_comma_before_a_final_line_break_gets_no_period():
    out = normalize_text("dear john comma new line")
    assert out == f"Dear john,{_M}"
    assert append_auto_punct(out, True, True) == f"Dear john,{_M}"


def test_trailing_comma_is_kept_with_auto_period_off():
    assert normalize_text("it was hot comma", auto_period=False) == "It was hot,"


def test_trailing_comma_at_the_end_still_becomes_a_period():
    assert normalize_text("it was hot comma") == "It was hot."


# A full stop or question mark followed by a closing quote or bracket already
# ends the line, so it gets no second one: "hello close quote" must not end as
# 'Hello.”. '.
@pytest.mark.parametrize("said, expected", [
    ("hello close quote", "Hello.” "),
    ("why question mark close quote", "Why?” "),
    ("hi exclamation mark close quote", "Hi!” "),
    ("the end period close quote", "The end.” "),
    ("see note period close parenthesis", "See note.) "),
])
def test_no_second_period_after_a_closing_quote_or_bracket(said, expected):
    assert append_auto_punct(normalize_text(said), True, True) == expected


def test_a_closing_bracket_without_punctuation_still_gets_a_period():
    assert normalize_text("see the note close parenthesis") == "See the note)."


# Only a spoken dash joins words: a dash the engine writes as a pause keeps its
# spaces (not "going-you know-to"), and a tab next to a spoken dash is kept.
def test_an_engine_dash_between_words_keeps_its_spaces():
    assert (normalize_text("I was going - you know - to the store")
            == "I was going - you know - to the store.")


def test_a_tab_before_a_spoken_dash_is_kept():
    assert normalize_text("first press tab dash second") == "First\t-second."


@pytest.mark.parametrize("said, expected", [
    ("well dash known author", "Well-known author."),
    ("e hyphen mail", "E-mail."),
    ("the plan colon dash next", "The plan: next."),
])
def test_a_spoken_dash_still_joins_the_words(said, expected):
    assert normalize_text(said) == expected


# The engine often ends the sentence itself before a spoken mark: the spoken
# mark replaces its period instead of landing after it as ". ?".
@pytest.mark.parametrize("said,typed", [
    ("If I like 'em, I'll send 'em. Question mark.", "If I like 'em, I'll send 'em?"),
    ("Off of GitHub for TuxTalk. Question mark.", "Off of GitHub for TuxTalk?"),
    ("Is it done. Exclamation point.", "Is it done!"),
    ("Is it done. Exclamation mark. Then more.", "Is it done! Then more."),
    ("Is it done? Question mark.", "Is it done?"),
    ("is it done question mark", "Is it done?"),
])
def test_a_spoken_mark_replaces_the_engines_period(said, typed):
    assert normalize_text(said) == typed


def test_an_abbreviation_keeps_its_period_before_a_spoken_mark():
    assert normalize_text("Is it the U.S. question mark").startswith("Is it the U.S.")


# "ended with a question mark": with an article the mark is talked about,
# not dictated (it typed "ended with a?").
@pytest.mark.parametrize("said, typed", [
    ("should it have ended with a question mark", "Should it have ended with a question mark."),
    ("end it with an exclamation point", "End it with an exclamation point."),
    ("add a comma after hello", "Add a comma after hello."),
    ("the car came to a full stop", "The car came to a full stop."),
    ("the colon is part of the gut", "The colon is part of the gut."),
    ("add a semicolon here", "Add a semicolon here."),
    ("use an apostrophe", "Use an apostrophe."),
    ("put a hyphen between them", "Put a hyphen between them."),
    ("it trails off with an ellipsis", "It trails off with an ellipsis."),
    ("we need a new line of products", "We need a new line of products."),
    ("their new line of shoes is out", "Their new line of shoes is out."),
    ("start a new paragraph there", "Start a new paragraph there."),
    ("I have colon cancer", "I have colon cancer."),
    ("write it in quote marks", "Write it in quote marks."),
    ("there is no question mark at the end", "There is no question mark at the end."),
    ("she wrote quote Mark is here end quote", "She wrote \u201cMark is here.\u201d"),
    ("no comma is needed", "No comma is needed."),
    ("that comma is wrong", "That comma is wrong."),
    ("No colon here", "No colon here."),
    ("A comma goes here", "A comma goes here."),
    ("this comma is misplaced", "This comma is misplaced."),
    ("that question mark is wrong", "That question mark is wrong."),
    ("no comma here", "No comma here."),
    ("hello new line The comma is missing", f"Hello.{LINE_BREAK}The comma is missing."),
    ("he said open quote The comma is missing close quote",
     "He said \u201cThe comma is missing.\u201d"),
    ("Subject colon The colon is missing", "Subject: The colon is missing."),
    ("remove this comma from the sentence", "Remove this comma from the sentence."),
    ("move that comma to the left", "Move that comma to the left."),
    ("no question mark needed", "No question mark needed."),
    ("one comma two commas", "One comma two commas."),
    ("That comma is there for a reason", "That comma is there for a reason."),
    ("This full stop was there yesterday", "This full stop was there yesterday."),
    ("use an em dash there", "Use an em dash there."),
    ("close the open bracket first", "Close the open bracket first."),
])
def test_a_mark_talked_about_stays_words(said, typed):
    assert normalize_text(said) == typed


@pytest.mark.parametrize("said, typed", [
    ("the open parenthesis new close parenthesis design", "The (new) design."),
    ("a open bracket draft close bracket plan", "A [draft] plan."),
    ("that open parenthesis or this close parenthesis works", "That (or this) works."),
    ("add a close parenthesis after it", "Add a close parenthesis after it."),
])
def test_a_bracket_after_the_or_this_is_typed_when_its_partner_is_said_too(said, typed):
    """"The (new) design" is said with "the" before the opening bracket; a
    bracket alone after one is talked about."""
    assert normalize_text(said) == typed


@pytest.mark.parametrize("said, typed", [
    ("is that right question mark", "Is that right?"),
    ("that was great exclamation point", "That was great!"),
    ("hello comma world", "Hello, world."),
    ("dear sir colon thanks", "Dear sir: thanks."),
    ("it is done full stop", "It is done."),
    ("first line new line second line", f"First line.{LINE_BREAK}Second line."),
    ("I love that new line next", f"I love that.{LINE_BREAK}Next."),
    ("first do this semicolon", "First do this;"),
    ("first do this comma then that", "First do this, then that."),
    ("I'll take that one comma thanks", "I'll take that one, thanks."),
    ("one comma two comma three", "One, two, three."),
    ("one comma 20 comma 30", "One, 20, 30."),
    ("is it this question mark", "Is it this?"),
    ("the answer is no full stop", "The answer is no."),
    ("I want that one full stop is that okay", "I want that one. Is that okay."),
    ("Part A colon introduction", "Part A: introduction."),
    ("I got an A full stop", "I got an A."),
])
def test_a_dictated_mark_is_still_typed(said, typed):
    assert normalize_text(said) == typed


# A capital letter and a number name one thing (a key, a grid square, a seat),
# so the number is a digit whatever the numbers setting does.
@pytest.mark.parametrize("said, typed", [
    ("when I let go of F eight", "When I let go of F8."),
    ("press F twelve", "Press F12."),
    ("tap f one", "Tap F1."),                      # Whisper writes "f"
    ("go to B five A seven", "Go to B5 A7."),      # A beside another pair
    ("go to B5, a 7, a 5-minute walk", "Go to B5 A7, a 5-minute walk."),  # Parakeet's way
    ("go to B5, a seven", "Go to B5 A7."),
    ("seat B5, a seven seater", "Seat B5, a seven seater."),   # a quantity after a pair
    ("it is in room C4, a two bedroom flat", "It is in room C4, a two bedroom flat."),
    ("the B5, a 2.5 litre engine", "The B5, a 2.5 litre engine."),   # a number, not a pair
    ("go to B5, a 7 new line then left", f"Go to B5 A7.{LINE_BREAK}Then left."),
    ("(go to B5, a 7)", "(Go to B5 A7)."),
    ('He said "go to B5, a 7"', 'He said "go to B5 A7".'),   # a quote not made curly
    ('model B5, a 7" tablet', 'Model B5, a 7" tablet.'),     # inches
    ('He said "go to B5, a 7" and left', 'He said "go to B5 A7" and left.'),
    ('model B5, a 7", the small one', 'Model B5, a 7", the small one.'),
    ('compare the 9" tablet with model B5, a 7" tablet',
     'Compare the 9" tablet with model B5, a 7" tablet.'),
    ('on the 9" tablet he said "go to B5, a 7"', 'On the 9" tablet he said "go to B5 A7".'),
    ("seat B5, a 7 press tab next", "Seat B5 A7\tnext."),
    ("A seven B five", "A7 B5."),
    ("vitamin B twelve", "Vitamin B12."),
    ("I sat in row E nine", "I sat in row E9."),
    ("I have F8 already", "I have F8 already."),
])
def test_a_letter_and_number_are_written_together(said, typed):
    assert normalize_text(said) == typed


@pytest.mark.parametrize("lang", ["en", "es"])
def test_a_spanish_at_after_a_room_stays_as_said(lang):
    """"a" is "at" in Spanish, Italian and Portuguese: the room isn't a pair
    of grid squares, whatever the command language."""
    said = "Está en la sala B2, a 5 minutos de aquí."
    assert normalize_text(said, lang=lang) == said


@pytest.mark.parametrize("said, typed", [
    ("A five minute walk", "A five minute walk."),    # A and I are words
    ("I two think so", "I two think so."),
    ("out of eight people", "Out of eight people."),  # "of" ends in f
    ("if eight people come", "If eight people come."),
    ("the grade was an F. Eight of us passed", "The grade was an F. Eight of us passed."),
    ("we went with plan B two weeks later", "We went with plan B two weeks later."),
    ("option C three times a day", "Option C three times a day."),
    ("send team B one hundred dollars", "Send team B one hundred dollars."),
    ("we chose plan B two more days later", "We chose plan B two more days later."),
])
def test_words_next_to_a_number_are_left_alone(said, typed):
    assert normalize_text(said) == typed


def test_a_carriage_return_talked_about_stays_words():
    """"it inserted a carriage return" typed "Inserted a carriage" and a
    line break."""
    assert normalize_text("it inserted a carriage return") == "It inserted a carriage return."
    assert normalize_text("thank you return") != "Thank you return."   # the command still works


@pytest.mark.parametrize("said, typed", [
    ("name soft break address", "Name   address."),
    ("one, soft line, two", "One   two."),
    ("name soft break", "Name."),           # nothing after it: no spaces to keep
])
def test_soft_break_is_three_spaces(said, typed):
    """Help and Voice Commands promise three spaces; the space tidy made
    them one."""
    assert normalize_text(said) == typed


@pytest.mark.parametrize("said, typed", [
    ("I use .NET daily", "I use .NET daily."),
    (".NET is great", ".NET is great."),
    ("Open the .env file", "Open the .env file."),
    ("It is .5 mm thick", "It is .5 mm thick."),
    ("hello period world", "Hello. World."),
    (",hello", "Hello."), (":hello", "Hello."), (";hello", "Hello."),
    ("cd ~/.config", "Cd ~/.config."), ("open the (.env) file", "Open the (.env) file."),
])
def test_a_word_that_starts_with_a_dot_keeps_it(said, typed):
    """".NET" was read as a sentence end: "I use. NET daily"."""
    assert normalize_text(said) == typed


def test_a_quoted_address_keeps_the_period_outside():
    """The full stop went inside the quotes, onto the address: "ron@example.com."."""
    assert (normalize_text("he said open quote email ron at example dot com close quote")
            == "He said \u201cemail ron@example.com\u201d.")
    assert (normalize_text("he said open quote visit www dot example dot com close quote")
            == "He said \u201cvisit www.example.com\u201d.")
    assert (normalize_text("he said open quote ron at example. com close quote")
            == "He said \u201cron@example.com\u201d.")
    assert normalize_text("he said open quote hello close quote") == "He said \u201chello.\u201d"


# --- the engine's own period after a spoken mark (CODE_HEALTH 138) ----------------------

@pytest.mark.parametrize("said, typed", [
    # A pause after "comma" is written as a period: the said comma wins.
    ("Dear Anna comma. New line. How are you", f"Dear Anna,{LINE_BREAK}How are you."),
    # The engine's capital for the sentence it began stays here: only the
    # caller knows whether it may go (test_word_cases).
    ("Dear Anna comma. How are you", "Dear Anna, How are you."),
    ("Bring these semicolon. Snacks and drinks", "Bring these; Snacks and drinks."),
    ("Note colon. Bring snacks", "Note: Bring snacks."),
    # Nothing after it: the period the engine ended on stays.
    ("Dear Anna comma.", "Dear Anna."),
    # Talking about a comma is still words.
    ("It's a comma. Then a period", "It's a comma. Then a period."),
])
def test_a_spoken_mark_isnt_lost_to_the_engine_s_period_after_it(said, typed):
    assert normalize_text(said) == typed


@pytest.mark.parametrize("said, typed", [
    # Parakeet writing a spoken "comma" as "," itself.
    ("Dear Anna, new line, thanks for the quote.", f"Dear Anna,{LINE_BREAK}Thanks for the quote."),
    ("New paragraph Dear Anna, New line. Thanks for the quote.",
     f"{LINE_BREAK}{LINE_BREAK}Dear Anna,{LINE_BREAK}Thanks for the quote."),
    ("Hi Sam, new line, see you Monday.", f"Hi Sam,{LINE_BREAK}See you Monday."),
    ("Hello everyone, new paragraph, here is the plan.",
     f"Hello everyone,{LINE_BREAK}{LINE_BREAK}Here is the plan."),
    # Not a greeting starting its line: the engine's pause comma goes, as before.
    ("Bring snacks, new line, drinks too.", f"Bring snacks.{LINE_BREAK}Drinks too."),
    ("I said hello, new line, then left.", f"I said hello.{LINE_BREAK}Then left."),
])
def test_a_greeting_keeps_its_comma_before_a_new_line(said, typed):
    """A letter's greeting line ends in a comma, said or paused for; the
    line-break rule took it for a pause comma and typed "Dear Anna."."""
    assert normalize_text(said) == typed


@pytest.mark.parametrize("said, kept", [
    ("Note colon. (Bring snacks)", "Note: (Bring snacks)"),
    ("Dear Anna comma. “How are you?”", "Dear Anna, “How are you?”"),
    ("Note colon. «Bring snacks»", "Note: «Bring snacks»"),
])
def test_a_spoken_mark_before_a_quote_or_bracket_isnt_lost(said, kept):
    """More follows a quote or bracket too."""
    assert normalize_text(said).startswith(kept)


def test_a_closing_french_quote_isnt_taken_for_more_to_come():
    """» after a space closes a French quotation, it doesn't open one."""
    assert ": \u00bb" not in normalize_text("He said \u00abNote colon. \u00bb Then left.")


@pytest.mark.parametrize("said, lang, written", [
    ("Hi Bob full stop, new line, see you", "en", f"Hi Bob.{LINE_BREAK}See you."),
    ("Hallo Bob Strichpunkt, neue Zeile, bis bald", "de", f"Hallo Bob;{LINE_BREAK}Bis bald."),
])
def test_a_greeting_ending_in_any_spoken_mark_gets_no_comma_after_it(said, lang, written):
    """Every mark word, not a few of them."""
    assert normalize_text(said, lang=lang) == written


def test_a_greeting_with_its_mark_said_gets_no_second_one():
    """"Hi Bob semicolon, new line" typed "Hi Bob;,"."""
    assert normalize_text("Hi Bob semicolon, new line, see you") == f"Hi Bob;{LINE_BREAK}See you."


@pytest.mark.parametrize("said", ["Hello, em dash, world.", "Hello em dash, world.",
                                  "Hello, em dash world."])
def test_a_spoken_em_dash_loses_the_engines_pause_commas(said):
    """"Hello, — , world." kept the commas the engine wrote for the pauses
    around it (CODE_HEALTH 140 c)."""
    assert normalize_text(said) == "Hello — world."


@pytest.mark.parametrize("said, typed", [
    ("This is a test, em dash. It runs, open parenthesis, hopefully, close parenthesis.",
     "This is a test — it runs (hopefully)."),
    ("It works. Em dash. Mostly.", "It works — mostly."),
    ("A well, hyphen, known problem", "A well-known problem."),
    ("A well. Hyphen. Known problem", "A well-known problem."),
    ("Wait, dot dot dot. Okay.", "Wait… Okay."),
    # The end of a sentence stays where only the words after it carry on.
    ("See you soon. Em dash Ann", "See you soon. — Ann."),
    ("Run the tests. Dash dash verbose", "Run the tests. --verbose."),
    ("Done period em dash. Next one", "Done. — next one."),
    # A list's own commas stay.
    ("Open parenthesis a close parenthesis milk, open parenthesis b close parenthesis eggs",
     "(A) milk, (b) eggs."),
    ("Open bracket one close bracket, open bracket two close bracket", "[One], [two]."),
])
def test_the_engines_pause_marks_beside_a_said_dash_or_bracket(said, typed):
    assert normalize_text(said, uncapitalise=word_cases.lowercased) == typed


@pytest.mark.parametrize("said, typed", [
    # A said Tab beside a dash stays: it moves to the next field.
    ("Name. Press tab em dash, Smith", "Name.\t— Smith."),
    ("First. Press tab press tab em dash, next", "First.\t\t— next."),
    ("Name colon press tab dash Smith", "Name:\t-Smith."),
    ("Name hyphen press tab colon Smith", "Name-\t: Smith."),
    ("Name em press tab dash Smith", "Name em\t-Smith."),
    ("Name. Press tab question mark next", "Name.\t? Next."),
    ("Name. Press tab press tab exclamation mark next", "Name.\t\t! Next."),
    ("Press tab colon Smith", "\t: Smith."),
    # Nor before a line break, with the full stop TuxTalk adds before it.
    ("Name press tab new line Smith", f"Name.\t{LINE_BREAK}Smith."),
    # Nor does the word after it lose the capital the engine's period gave it.
    ("Name em dash. Press tab Bring snacks", "Name —\tBring snacks."),
    ("Name comma. Press tab Bring snacks", "Name,\tBring snacks."),
    # A list's comma before a bracket stays, a pause mark after the bracket or not.
    ("Milk, open parenthesis, b close parenthesis eggs", "Milk, (b) eggs."),
    ("Open parenthesis 9 close parenthesis milk, open parenthesis 10 close parenthesis eggs",
     "(9) milk, (10) eggs."),
    ("Open bracket 1, open bracket 2, 3 close bracket close bracket", "[1, [2, 3]]."),
    ("1) Open bracket 1, open bracket 2, 3 close bracket close bracket", "1) [1, [2, 3]]."),
    ("Milk, open parenthesis ten close parenthesis eggs", "Milk, (ten) eggs."),
    ("Milk, open parenthesis twenty-one close parenthesis eggs", "Milk, (twenty-one) eggs."),
    ("Milk, open parenthesis twenty one close parenthesis eggs", "Milk, (twenty one) eggs."),
    ("Milk, open parenthesis twenty  one close parenthesis eggs", "Milk, (twenty one) eggs."),
    # Unsure, a number in another language ("due", Italian's two): it stays.
    ("The payment, open parenthesis due close parenthesis arrives", "The payment, (due) arrives."),
    # A signature, the pause after the dash or not.
    ("See you soon. Em dash, Ann", "See you soon. — Ann."),
    ("Hello. Em dash... Ann", "Hello. — … Ann."),
    # The verb.
    ("I must dash. See you tomorrow", "I must dash. See you tomorrow."),
    ("We have to dash, bye", "We have to dash, bye."),
    ("Let’s dash. See you", "Let’s dash. See you."),
    # The engine's own ellipsis after a said one, and a dot that starts a name.
    ("Wait dot dot dot... Next", "Wait… … Next."),
    ("Save dash. .env", "Save- .env."),
])
def test_what_looks_like_a_pause_beside_a_dash_or_bracket_but_isnt_stays(said, typed):
    assert normalize_text(said, uncapitalise=word_cases.lowercased) == typed


@pytest.mark.parametrize("said, typed", [
    ("Wait, em dash.", "Wait —"),
    ("I think dot dot dot.", "I think…"),
])
def test_with_period_at_the_end_as_heard_a_said_mark_ends_without_the_engines(said, typed):
    assert normalize_text(said, auto_period=False) == typed


@pytest.mark.parametrize("lang, said, typed", [
    ("es", "Es una prueba, guion, funciona, abre paréntesis, espero, cierra paréntesis",
     "Es una prueba-funciona (espero)."),
    ("fr", "C'est un test, tiret, il marche, ouvrez la parenthèse, bien, fermez la parenthèse",
     "C'est un test-il marche (bien)."),
    ("it", "È un test, trattino, funziona, apri parentesi, spero, chiudi parentesi",
     "È un test-funziona (spero)."),
    ("pt", "É um teste, hífen, funciona, abre parênteses, espero, fecha parênteses",
     "É um teste-funciona (espero)."),
    ("bg", "Това е тест, тире, работи, отвори скоба, надявам се, затвори скоба",
     "Това е тест — работи (надявам се)."),
    ("ru", "Это проверка, тире, она работает, открыть скобку, надеюсь, закрыть скобку",
     "Это проверка — она работает (надеюсь)."),
])
def test_pause_marks_beside_a_dash_or_bracket_go_in_every_command_language(lang, said, typed):
    assert normalize_text(said, lang=lang) == typed


def test_a_range_with_an_en_dash_keeps_its_numbers_together():
    assert normalize_text("pages 3–5, then the index") == "Pages 3–5, then the index."


@pytest.mark.parametrize("said, typed", [
    ('He said "How are you?"', 'He said "How are you?"'),
    ('He said, "Hi."', 'He said, "Hi."'),
    ("He said 'Wait!'", "He said 'Wait!'"),
])
def test_a_straight_quote_after_a_question_closes_it(said, typed):
    """'He said "How are you? ".' had a space before the closing quote and a
    full stop after it (CODE_HEALTH 143 g)."""
    assert normalize_text(said) == typed


def test_a_quotation_that_ends_a_question_gets_no_full_stop_too():
    assert normalize_text("He said, open quote, How are you? Close quote.") == (
        "He said, “How are you?”")


@pytest.mark.parametrize("said, typed", [
    # The capital the engine gave the word after its period goes with it.
    ("See open bracket. Five close bracket for an example.", "See [five] for an example."),
    ("See open parenthesis, five, close parenthesis for an example.",
     "See (five) for an example."),
    ("Ask open brace, name, close brace", "Ask {name}."),
    ("Bring it open parenthesis. John close parenthesis today", "Bring it (John) today."),
    # A period said before the closing bracket ends a sentence inside it.
    ("Bring it open parenthesis today full stop close parenthesis", "Bring it (today.)"),
    # A dot that starts something isn't a pause: a decimal, a name, an ellipsis.
    ("See open parenthesis.5 close parenthesis", "See (.5)."),
    ("See open parenthesis.NET close parenthesis", "See (.NET)."),
    ("See open parenthesis... close parenthesis", "See (…)"),
    ("open bracket... five close bracket", "[… Five]."),
    ("See open bracket.5 close bracket", "See [.5]."),
    ("See open brace.NET close brace", "See {.NET}."),
])
def test_the_engines_pause_mark_beside_a_said_bracket_goes(said, typed):
    """A pause after "open bracket" is written as a period or comma there,
    which stayed inside the bracket: "[. 5]"; quotes already lost it."""
    assert normalize_text(said, uncapitalise=word_cases.lowercased) == typed


@pytest.mark.parametrize("said, typed", [
    ("new line press tab close brace", LINE_BREAK + "\t}"),
    ("press tab close brace", "\t}"),
    ("open brace press tab name close brace", "{\tName}."),
])
def test_a_said_tab_beside_a_bracket_is_kept(said, typed):
    """#68: the tidying of spaces inside brackets took a said Tab too
    ("new line press tab close brace" typed a line break and "}")."""
    assert normalize_text(said, uncapitalise=word_cases.lowercased) == typed


@pytest.mark.parametrize("said, typed", [
    ("open brace new line press tab x new line close brace",
     "{" + LINE_BREAK + "\tX." + LINE_BREAK + "}"),
    ("if x open parenthesis", "If x ("),
    ("Ask open brace, name, close brace", "Ask {name}."),
    ("I went home open parenthesis finally close parenthesis", "I went home (finally)."),
])
def test_a_line_of_code_said_line_by_line_gets_no_period_after_its_bracket(said, typed):
    """"{." on the first line and "}." on the last, in an ordinary app with
    Period at the end on; a sentence that ends in a bracket keeps its period."""
    assert normalize_text(said, uncapitalise=word_cases.lowercased) == typed


@pytest.mark.parametrize("said", ["five, close bracket", "five,\nclose bracket",
                                  "five,\u00a0close bracket", "five,\u202fclose bracket"])
def test_any_space_but_a_tab_still_takes_the_pause_comma_before_a_closing_bracket(said):
    assert normalize_text(said, uncapitalise=word_cases.lowercased) == "Five]."
