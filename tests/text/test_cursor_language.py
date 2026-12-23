"""Whether the text around the cursor is English or German
(cursor_language.of), which picks the first word's capital rules where a
dictation is fitted into it."""
import pytest

from tuxtalk.text import cursor_language


@pytest.mark.parametrize("before, after, language", [
    ("Okay, das hat ja schon ", " gut funktioniert. Hier also der", "de"),
    ("Thank you ", " much for your support.", "en"),
    ("I am ", " happy with TuxTalk!", "en"),
    ("Ich bin ", " froh, dass es jetzt geht.", "de"),
])
def test_plain_english_or_german_is_told(before, after, language):
    assert cursor_language.of(before, after) == language


@pytest.mark.parametrize("before, after", [
    ("Det er en god dag, men der er mange, og den ", " er god"),    # Danish
    ("Je pense que on a du ", " temps pour le faire"),              # French
    ("Es una casa y me gusta a ", " mucho"),                        # Spanish
    ("Dit is een ", " van het werk"),                               # Dutch
])
def test_a_neighbour_language_is_neither(before, after):
    assert cursor_language.of(before, after) is None


@pytest.mark.parametrize("before, after", [
    ("the ", ""),                                   # too little to go on
    ("Ich sage the ", " and und"),                  # both, as much
    ("", ""),
])
def test_too_little_or_both_says_nothing(before, after):
    assert cursor_language.of(before, after) is None



ENGLISH = "I have tested it and it is very good"


@pytest.mark.parametrize("before, after, language", [
    # Issue #71: an English paragraph above, the cursor in the German one.
    (ENGLISH + ".\n\nOkay, das hat ja schon ", " gut funktioniert.", "de"),
    ("Okay, das hat ja schon ganz gut funktioniert.\n\nSo I ", " it by copying.", "en"),
    # Two languages in one paragraph: the sentence the cursor is in.
    (ENGLISH + ". Das ist ", " gut, und es geht jetzt.", "de"),
])
def test_the_sentence_at_the_cursor_decides_where_the_text_mixes_both(before, after,
                                                                       language):
    assert cursor_language.of(before, after) == language


@pytest.mark.parametrize("before, after", [
    (ENGLISH + ". Das ist gut. Hier ", " Text."),
    ("Hier ", " Text. Das ist gut. " + ENGLISH + "."),
    (ENGLISH + ".\n\nHier ", " Text. Das ist gut."),
    (ENGLISH + ". Das ist gut.\nHier ", " Text."),
    # Both paragraphs beside the cursor's together, not the one before first.
    ("We can do it.\nBitte die ", " heben. Okay.\nIch habe das schon oft gemacht und das ist gut."),
    # A space left at a line's end is no sentence.
    ("Ich habe das schon sehr oft gemacht. \nBitte die ", " heben.\nWe can do it."),
    ("Ich habe das schon sehr oft gemacht.\u00a0\nBitte die ", " heben.\nWe can do it."),
    # The cursor's paragraph still counts once the one before is read: its
    # "Hier" keeps "We can" from winning alone.
    ("Ich habe das schon sehr oft gemacht.\nWe can.\nHier ", " Text."),
])
def test_a_sentence_too_short_to_tell_goes_by_the_nearest_one_that_can(before, after):
    """"Hier ... Text." alone has one German word: the German sentence
    beside it tells, not the English one further off, and the rest of the
    paragraph comes before the paragraph above."""
    assert cursor_language.of(before, after) == "de"


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\u2029", "\u2028"])
def test_a_line_break_ends_the_sentence_without_a_period(line_break):
    """Qt's text boxes (KDE apps) give U+2029 for a paragraph's end."""
    assert cursor_language.of(ENGLISH + line_break + "Ich habe mir die ", " verletzt.") == "de"


@pytest.mark.parametrize("before, after", [
    (ENGLISH + '." Ich habe mir die ', " verletzt."),                         # closing quote
    ("I told them that they should just say „Los!“ Ich habe mir die ", " verletzt."),
    ("Wir haben das schon oft probiert, z. B. beim Test die ", " heben. " + ENGLISH + "."),
])
def test_a_sentence_ends_where_fitting_says_it_does(before, after):
    """A closing quote after the period still ends the sentence; an
    abbreviation's period doesn't."""
    assert cursor_language.of(before, after) == "de"


@pytest.mark.parametrize("before, after, language", [
    ("Ich habe das schon oft gemacht. Bitte die ", " beim Song „Yes we can“ heben.", "de"),
    ("Ich habe das schon oft gemacht. Bitte die ", " beim Song „Yes we can. Yes!“ heben.",
     "de"),
    ("Ich habe das schon oft gemacht. Bitte die ", " beim Song ‚Yes we can‘ heben.", "de"),
    (ENGLISH + ". Please sing ‘Das ist nicht gut’ in a ", " voice.", "en"),
    (ENGLISH + ". It’s ‘Das ist’ that ", " me.", "en"),             # an apostrophe in it
    (ENGLISH + ". Please sing “Das ist nicht gut” in a ", " voice.", "en"),
    # The quotation the word goes into counts.
    ("Er sagte: „We can do it and ", " it will work“", "en"),
])
def test_a_quotation_doesnt_count_for_the_sentence_around_it(before, after, language):
    assert cursor_language.of(before, after) == language


@pytest.mark.parametrize("before, after, language", [
    ("Ich habe das schon oft gemacht und ich kann das gut. We can do it. "
     "Beim Song We Can habe ich die ", " gehoben.", "de"),
    (ENGLISH + ". Das ist gut. I feel ", " listening to Ich und Du.", "en"),
    ("Ich habe das schon sehr oft gemacht. We can do it. Beim Song You ist die ", " oben.",
     "de"),
])
def test_a_sentence_that_mixes_both_goes_by_all_the_text(before, after, language):
    """An English title in a German sentence, or the reverse: its neighbour
    alone, in the other language, doesn't decide."""
    assert cursor_language.of(before, after) == language


@pytest.mark.parametrize("text, language", [
    ("We are here for the meeting. Please speak", "en"),
    ("We are here for the meeting. Meine", None),
    ("We are here for the meeting. Mit der", None),
])
def test_a_sentence_carried_on_goes_by_its_own_words_where_it_has_any(text, language):
    """"Mit der" after an English sentence went by the English: both words
    are written in nearby languages too, but English seldom writes them."""
    assert cursor_language.carried_on(text) == language
