"""Spoken punctuation and commands turned into text (normalize_text), and
the same words left alone where they are ordinary English."""
import pytest

from tuxtalk import live_settings as live, word_cases
from tuxtalk.normalize import LINE_BREAK, normalize_text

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
    # \u00a7SHIFT_ENTER\u00a7 markers become key presses when typed (delivery.py)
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


def test_time_formatting_still_works():
    """Real times keep getting normalized alongside the rule above."""
    assert "11:30 PM" in normalize_text("meet me at 11. 30 p. m. sharp")
    assert "5 PM" in normalize_text("the store closes at 5 p. m. tonight")


def test_em_dash_command_works():
    """'em dash' is handled before the 'dash' rule, which would leave 'em-'."""
    assert normalize_text("please use an em dash here") == "Please use an — here."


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


def test_literal_press_tab_types_the_words():
    assert normalize_text("literal press tab to continue") == "Press tab to continue."
    assert normalize_text("literal press, tab to continue") == "Press tab to continue."


# --- append_auto_punct: auto-period/space placement around line-break markers ---

from tuxtalk.normalize import append_auto_punct

_M = "§SHIFT_ENTER§"


def test_auto_punct_plain_text():
    assert append_auto_punct("Hello world", True, True) == "Hello world. "
    assert append_auto_punct("Hello world.", True, True) == "Hello world. "
    assert append_auto_punct("Hello", False, False) == "Hello"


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


# The email rule turns "name at domain.tld" into name@domain.tld. Country
# endings like .no .it .in .my .us are also English words that start sentences,
# so "Look at this. My car broke." must not become "Look@this.My car broke."
# A space around the dot may only count for endings that can't be words.
@pytest.mark.parametrize("said", [
    "Meet me at three. No wait, four o'clock.",
    "Look at this. My car broke.",
    "We met at church. It was nice.",
    "I'll be at home. In the morning I leave.",
    "We arrived at noon. Us and the kids.",
    "Stop at the bank. Es is closed.",
])
def test_sentence_after_at_is_not_an_email(said):
    assert "@" not in normalize_text(said)


@pytest.mark.parametrize("said, expected", [
    ("email john at gmail.com", "Email john@gmail.com."),
    ("email john at gmail. com", "Email john@gmail.com."),
    ("ron at example . org please", "ron@example.org please."),
    ("send it to ron at example.de", "Send it to ron@example.de."),
    ("Write to sales at acme.co today", "Write to sales@acme.co today."),
])
def test_spoken_email_addresses_still_join(said, expected):
    assert normalize_text(said) == expected


# The space-after-the-dot fix for email endings must not run on all text, or a
# sentence starting with "Net", "Co" or "De" gets glued to the one before it.
@pytest.mark.parametrize("said", [
    "That's it. Net profit was up.",
    "I left early. Co-workers stayed.",
])
def test_tld_space_fix_only_touches_email_addresses(said):
    out = normalize_text(said)
    assert ". " in out and ".net" not in out.lower() and ".co" not in out.lower()


def test_tld_space_fix_still_joins_a_split_address():
    assert normalize_text("write to john@gmail. Com today") == "Write to john@gmail.com today."
    assert normalize_text("mail a@b. co. uk now") == "Mail a@b.co.uk now."
    assert normalize_text("mail a@b. Co. Uk now") == "Mail a@b.co.uk now."
    assert normalize_text("write to john@gmail. Net today") == "Write to john@gmail.net today."


# The space-fix must not take every country ending (it, in, my, no, us) across
# a spaced dot, or the sentence after an address is glued into it:
# "john@gmail.com. It was great" -> "john@gmail.com.it was great".
@pytest.mark.parametrize("said, expected", [
    ("send it to john@gmail.com. it was great",
     "Send it to john@gmail.com. It was great."),
    ("reach me at bob@work.com. my phone is off",
     "Reach me at bob@work.com. My phone is off."),
    ("email john@gmail.com period No thanks", "Email john@gmail.com. No thanks."),
    ("write to anna@example.de. it is ok", "Write to anna@example.de. It is ok."),
    ("email bob at work dot com. no rush", "Email bob@work.com. No rush."),
    ("my email is john at gmail dot com period in the morning",
     "My email is john@gmail.com. In the morning."),
    # "Net" and "Gov" are endings too, but a finished address doesn't take
    # a second capitalized one.
    ("email bob@work.com. Net profit was up",
     "Email bob@work.com. Net profit was up."),
    ("email bob at work dot com. gov contracts too",
     "Email bob@work.com. Gov contracts too."),
])
def test_sentence_after_an_email_address_stays_a_sentence(said, expected):
    assert normalize_text(said) == expected


def test_missed_space_before_a_capital_is_still_a_sentence_break():
    """Endings are lowercase; "it.It" is a transcriber's missed space."""
    assert normalize_text("I like it.It was good") == "I like it. It was good."
    assert normalize_text("meet me at three.No wait") == "Meet me at three. No wait."


@pytest.mark.parametrize("said", [
    "look at github.com/ron",
    "we arrived at example.com",
    "the docs are at example.org",
    "I'm at example.net all day",
])
def test_an_ordinary_word_before_at_is_not_an_email_name(said):
    """In a spoken address the word before "at" is a mailbox name, never
    "look", "arrived" or "are"."""
    assert "@" not in normalize_text(said)


def test_mailbox_names_that_are_words_still_work():
    assert normalize_text("write to sales at acme.com") == "Write to sales@acme.com."
    assert normalize_text("email contact at example.org") == "Email contact@example.org."


# Parakeet writes a spoken "dot" in an address as the word about one time in
# three ("john at gmail dot com"), the rest as "gmail.com". Said the same way,
# it should come out the same way.
@pytest.mark.parametrize("said, expected", [
    ("Email me at john at gmail dot com.", "Email me at john@gmail.com."),
    ("Email me at John at Gmail dot com.", "Email me at john@gmail.com."),
    ("look at github dot com", "Look at github.com."),
    ("go to www dot example dot org for the details", "Go to www.example.org for the details."),
    ("write to sales at acme dot net today", "Write to sales@acme.net today."),
    ("the docs are at docs dot python dot org", "The docs are at docs.python.org."),
    ("visit example dot com for more", "Visit example.com for more."),
    ("my email is ron at example dot com if you need it", "My email is ron@example.com if you need it."),
])
def test_a_spoken_dot_in_an_address_becomes_a_dot(said, expected):
    assert normalize_text(said) == expected


@pytest.mark.parametrize("said", [
    "the dot com bubble burst in 2000",
    "it was a dot com company",
    "put a dot on the map",
    "connect the dots",
    "click the red dot",
    "dot com",
    "I remember the dot com days",
    "dot dot dot",
    "it was a big dot com company",
    "the early dot com days were wild",
    "we survived the old dot com crash",
])
def test_an_ordinary_dot_stays_a_word(said):
    out = normalize_text(said)
    assert ".com" not in out and ".on" not in out
    assert "dot" in out.lower() or out == "…" or out.startswith("…")


# Every dot in an address is protected, not only the one before the ending, so
# an address with more parts isn't split like a sentence ("www. Example.org").
@pytest.mark.parametrize("said, expected", [
    ("go to www.example.org for the details", "Go to www.example.org for the details."),
    ("the docs are at docs.python.org", "The docs are at docs.python.org."),
    ("email me at bob at mail.example.com", "Email me at bob@mail.example.com."),
    ("see news.bbc.co.uk", "See news.bbc.co.uk."),
])
def test_an_address_with_more_parts_stays_whole(said, expected):
    assert normalize_text(said) == expected


def test_a_missed_space_is_still_a_sentence_break():
    assert normalize_text("I left early.then I came back") == "I left early. Then I came back."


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


# Parakeet capitalizes a name ("John at gmail.com"), but an address is written
# in lower case, not "John@gmail.com".
@pytest.mark.parametrize("said, expected", [
    ("Send the plans to John at gmail.com.", "Send the plans to john@gmail.com."),
    ("Email me at John at Gmail dot com.", "Email me at john@gmail.com."),
    ("write to Sales at Acme. com today", "Write to sales@acme.com today."),
])
def test_a_spoken_address_is_lower_case(said, expected):
    assert normalize_text(said) == expected


# An address said on its own goes into a To: box or an address bar (issue
# #44): it's the address alone, with no full stop after it. Its name is one
# word or words joined by spoken marks; "john doe at ..." could as well be
# "ssh john at ..." or "it's john at ...", which stay as they were.
def _whole(said, **kwargs):
    from tuxtalk.dictation_text import prepare_text
    return prepare_text(said, True, True, True, **kwargs, settings=live)


@pytest.mark.parametrize("said, expected", [
    ("Doe at gmail dot com.", "doe@gmail.com"),
    ("John no space doe at gmail dot com.", "johndoe@gmail.com"),
    ("John dot doe at gmail dot com.", "john.doe@gmail.com"),
    ("John.doe at gmail dot com.", "john.doe@gmail.com"),
    ("Jane underscore smith at example dot org", "jane_smith@example.org"),
    ("Doe at gmail. com.", "doe@gmail.com"),
    ("github dot com.", "github.com"),
    ("Www dot example dot org.", "www.example.org"),
    ("https://github.com/RonB1964/TuxTalk", "https://github.com/RonB1964/TuxTalk"),
    ("John@gmail.com.", "john@gmail.com"),
    ("https://example.com/Reset/AbC!", "https://example.com/Reset/AbC!"),
], ids=["one word", "no space", "dot", "written dot", "underscore", "spaced ending",
        "web address", "www", "a path keeps its capitals", "written with its @",
        "a path keeps its last mark"])
def test_an_address_said_alone_is_the_address_and_nothing_else(said, expected):
    assert _whole(said) == expected + " "


# Parakeet half-joins a spoken "www" address (issue #61): the name and
# ending written as one ("youtube.com"), the "dot" after "www" a word,
# sometimes glued on, and "www" now and then with a fourth w.
@pytest.mark.parametrize("said", ["www dot youtube.com", "Www dot youtube.com.",
                                  "www dotyoutube.com", "wwww dot youtube.com",
                                  "wwwwdyoutube.com",
                                  "www dot youtube dot com", "www dot you tube dot com",
                                  "Www dot you tube.com."])
def test_a_half_written_www_address_alone_is_the_address(said):
    assert _whole(said) == "www.youtube.com "


def test_www_before_an_ordinary_word_and_an_address_stays_words():
    assert normalize_text("type www dot and example.com") == "Type www dot and example.com."


def test_a_half_written_www_address_joins_inside_a_sentence():
    assert (normalize_text("go to www dot youtube.com for the video")
            == "Go to www.youtube.com for the video.")
    assert normalize_text("wwwwdotgoogle dot com.") == "www.google.com."


@pytest.mark.parametrize("said", ["wwwdropbox.com", "wwwdocs.python.org"])
def test_an_address_glued_to_three_ws_keeps_its_own_d(said):
    """A bare "d" is a cut "dot" only after a fourth w: "www.ropbox.com"."""
    assert normalize_text(said).rstrip(".").lower() == said


@pytest.mark.parametrize("said", ["I am done period, it is time to go",
                                  "I am done full stop, it is time to go"])
def test_the_engines_comma_after_a_spoken_period_goes(said):
    """It typed "I am done. , it is time to go."."""
    assert normalize_text(said) == "I am done. It is time to go."


@pytest.mark.parametrize("said", ["the dot youtube.com sent", "put a dot github.com"])
def test_a_dot_before_an_address_after_an_ordinary_word_stays_a_word(said):
    assert "dot" in normalize_text(said)


@pytest.mark.parametrize("said", ["John Nospace doe at gmail dot com.",
                                  "john nospace doe at gmail dot com",
                                  "John no-space doe at gmail dot com.",
                                  "John No Space doe at gmail dot com."])
def test_no_space_joins_the_name_however_the_engine_wrote_it(said):
    """Issue #48: Parakeet often writes "no space" as one word, and the name
    came out "John Nospace doe@gmail.com"."""
    assert _whole(said) == "johndoe@gmail.com "


@pytest.mark.parametrize("said, typed", [
    ("New line John Nospace Doe at gmail.com.", LINE_BREAK + "johndoe@gmail.com"),
    ("New line, doe at gmail dot com.", LINE_BREAK + "doe@gmail.com"),
    ("New paragraph. Doe at gmail dot com.", LINE_BREAK * 2 + "doe@gmail.com"),
    ("New line new line github dot com.", LINE_BREAK * 2 + "github.com"),
])
def test_an_address_after_a_spoken_line_break_still_stands_alone(said, typed):
    """Starting a new line, then saying the address, gave it a full stop: the
    dictation as a whole wasn't the address alone."""
    assert _whole(said) == typed + " "


@pytest.mark.parametrize("said, typed", [
    ("return@example.com", "return@example.com "),
    ("Return at example dot com.", "return@example.com "),
    ("newline.com", "newline.com "),
    ("return.example.com", "return.example.com "),
    ("Return to.com.", "Return to.com. "),
    ("New line of.com.", "New line of.com. "),
], ids=["named return", "said return at", "newline domain", "return subdomain",
        "return to", "a new line of"])
def test_an_address_starting_with_a_command_word_is_still_the_address(said, typed):
    assert _whole(said) == typed


@pytest.mark.parametrize("said, typed", [
    ("My email.", "Ron@Example.com "),
    ("New line my email.", LINE_BREAK + "Ron@Example.com "),
])
def test_a_quoted_snippet_for_your_address_loses_the_engines_full_stop(monkeypatch, said, typed):
    """A real quoted snippet: the engine's full stop sits outside it."""
    monkeypatch.setattr(live, "commands", {"my email": '"Ron@Example.com"'})
    assert _whole(said) == typed


def test_a_snippet_holding_the_words_new_line_is_typed_as_written(monkeypatch):
    from tuxtalk import dictation_text
    monkeypatch.setattr(dictation_text, "apply_custom_commands",
                        lambda raw, settings: ("§CMDLIT_0§", {"§CMDLIT_0§": "New line Ron@Example.com"}))
    assert _whole("My email.").startswith("New line Ron@Example.com")


def test_german_line_breaks_before_an_address_with_german_commands(monkeypatch):
    monkeypatch.setattr(live, "command_language", "de")
    assert _whole("Neue Zeile john no space doe at gmail dot com") == LINE_BREAK + "johndoe@gmail.com "


def test_a_sentence_after_a_spoken_line_break_keeps_its_full_stop():
    assert _whole("New line please contact john at gmail dot com.") == (
        LINE_BREAK + "Please contact john@gmail.com. ")


def test_nospace_outside_an_address_stays_a_word():
    assert normalize_text("there is nospace left") == "There is nospace left."


@pytest.mark.parametrize("said, expected", [
    ("John doe at gmail dot com.", "John doe@gmail.com. "),
    ("It's john at gmail dot com.", "It's john@gmail.com. "),
    ("Please contact john at gmail dot com.", "Please contact john@gmail.com. "),
    ("We arrived at example dot com.", "We arrived at example.com. "),
    ("Wait.No.", "Wait. No. "),
    ("Dinner at eight.No.", "Dinner at eight. No. "),
    ("Put a dot here at example.com.", "Put a dot here at example.com. "),
    ("Send it to john dot doe at gmail dot com.", "Send it to john.doe@gmail.com. "),
], ids=["two words", "it's", "an instruction", "ordinary words", "a missed space",
        "a missed space after at", "a dot that's a word", "dot in a sentence"])
def test_anything_more_than_an_address_stays_a_sentence(said, expected):
    assert _whole(said) == expected


def test_a_snippet_for_your_own_address_gets_no_period(monkeypatch):
    """Help suggests a snippet ("my email") for your own address."""
    from tuxtalk import dictation_text
    monkeypatch.setattr(dictation_text, "apply_custom_commands",
                        lambda raw, settings: ("ron@example.com", {}))
    assert _whole("My email.") == "ron@example.com "


def test_a_quoted_snippet_for_your_address_is_typed_as_written_with_no_period(monkeypatch):
    from tuxtalk import dictation_text
    monkeypatch.setattr(dictation_text, "apply_custom_commands",
                        lambda raw, settings: ("§CMDLIT_0§", {"§CMDLIT_0§": "Ron@Example.com"}))
    assert _whole("My email.") == "Ron@Example.com "


def test_ssh_in_a_terminal_keeps_its_command():
    assert _whole("ssh john at example dot com", app_kind="terminal") == "ssh john@example.com "


def test_a_type_at_pause_phrase_may_be_part_of_a_sentence():
    """"Send it to" (pause) "john at gmail dot com.": the sentence's period stays."""
    assert _whole("John at gmail dot com.", whole=False) == "john@gmail.com. "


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
])
def test_a_mark_talked_about_stays_words(said, typed):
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
    ("A seven B five", "A7 B5."),
    ("vitamin B twelve", "Vitamin B12."),
    ("I sat in row E nine", "I sat in row E9."),
    ("I have F8 already", "I have F8 already."),
])
def test_a_letter_and_number_are_written_together(said, typed):
    assert normalize_text(said) == typed


@pytest.mark.parametrize("said, typed", [
    ("A five minute walk", "A five minute walk."),    # A and I are words
    ("I two think so", "I two think so."),
    ("out of eight people", "Out of eight people."),  # "of" ends in f
    ("if eight people come", "If eight people come."),
    ("the grade was an F. Eight of us passed", "The grade was an F. Eight of us passed."),
    ("we went with plan B two weeks later", "We went with plan B two weeks later."),
    ("option C three times a day", "Option C three times a day."),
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
