"""Punctuation said at the start of a dictation (dictation_text): typed,
where the marks an engine leaves at the start of what it heard are
dropped, and what it goes in place of at the end of the text before
(sentence_fit.taken_by_mark)."""
import pytest

from tuxtalk.service import live_settings as live
from tuxtalk.config import Settings
from tuxtalk.service.dictation_text import prepare_text
from tuxtalk.text.sentence_fit import fit, starts_with_said_mark, taken_by_mark


def typed(heard, lang="en"):
    live.apply(Settings(command_language=lang))
    return prepare_text(heard, True, True, False, ai=False, settings=live)


@pytest.mark.parametrize(("heard", "lang", "mark"), [
    ("Question mark.", "en", "?"), ("question mark", "en", "?"), ("Comma.", "en", ","),
    ("Colon.", "en", ":"), ("Semicolon.", "en", ";"), ("Period.", "en", "."),
    ("Exclamation point!", "en", "!"),
    ("Fragezeichen.", "de", "?"), ("Komma.", "de", ","), ("Doppelpunkt.", "de", ":"),
])
def test_a_mark_said_on_its_own_is_typed(heard, lang, mark, monkeypatch):
    """It was dropped as a stray mark at the start of the line, so nothing
    was typed; and a comma ending a dictation isn't a full stop here."""
    monkeypatch.setattr(live, "ai_engine", None)
    assert typed(heard, lang) == mark


def test_a_dictation_starting_with_a_said_comma_keeps_it(monkeypatch):
    monkeypatch.setattr(live, "ai_engine", None)
    assert typed("comma and then he left") == ", and then he left."


@pytest.mark.parametrize("heard", [". Hello there.", ", and then he left"])
def test_a_mark_the_engine_left_at_the_start_still_goes(heard, monkeypatch):
    monkeypatch.setattr(live, "ai_engine", None)
    assert typed(heard)[:1].isupper()


def test_a_comma_said_last_after_words_is_still_a_full_stop(monkeypatch):
    monkeypatch.setattr(live, "ai_engine", None)
    assert typed("Dear Anna comma.") == "Dear Anna."


@pytest.mark.parametrize(("before", "taken"), [
    ("Is it ready. ", ". "), ("Is it ready ", " "), ("Is it ready", ""),
    ("Is it ready? ", "? "), ("I'll be there at 5. ", ". "), ("In the U.S. ", " "),
    ("and so on etc. ", " "), ("Ask Dr. ", " "), ("John F. ", " "), ("Wait... ", " "),
    ("Neither do I. ", ". "), ('He said "Go". ', ". "),
    ("Hello.\n", ""), ("Hello.\n  ", ""), ("", ""),
])
def test_what_a_said_mark_goes_in_place_of(before, taken):
    """The space after the last word, and its full stop: not an
    abbreviation's, an initial's or an ellipsis's, and nothing at the start
    of a line."""
    assert taken_by_mark(before, ".") == taken


def test_comma_separated_values_stay_words(monkeypatch):
    """Said first, "comma" now goes on the end of the text before: the
    term must not be taken for the mark."""
    monkeypatch.setattr(live, "ai_engine", None)
    assert typed("comma separated values are easy") == "Comma separated values are easy."


def test_a_german_comma_said_first_is_kept(monkeypatch):
    monkeypatch.setattr(live, "ai_engine", None)
    assert typed("Komma und dann ging er", "de") == ", und dann ging er."


@pytest.mark.parametrize(("before", "mark", "taken"), [
    ("Is it ready? ", ".", "? "), ("Is it ready?! ", ".", "?! "), ("Wow!! ", ".", "!! "),
    ("Is it ready? ", "!", " "), ("Wow! ", "?", " "), ("Is it ready? ", ",", " "),
    ("Is it ready? ", "?", "? "), ("Wow! ", "!", "! "), ("Is it ready?! ", "!", "! "),
])
def test_a_said_sentence_end_replaces_or_adds_to_the_one_there(before, mark, taken):
    """"Is it ready?" then "full stop" was "Is it ready?.": a said full stop
    takes the place of the question and exclamation marks, all of them
    ("?!" left "Is it ready?!."). A said "!" goes after a "?", which is how
    "?!" is made, but in place of a "!": the engine's own "Is it ready?"
    then "question mark" made "Is it ready??". A comma doesn't end the
    sentence."""
    assert taken_by_mark(before, mark) == taken


@pytest.mark.parametrize(("said", "after", "typed"), [
    (". ", " more", "."), (".", " more", "."),          # a space after the cursor already
    (". ", "more", ". "), (".", "more", ". "),          # a word right after it
    (". ", ")", "."), (".", ")", "."),                  # a closing bracket
    (". ", "", ". "), (".", "", "."),                   # the end of the field
])
def test_a_full_stop_said_on_its_own_goes_in_before_more_text(said, after, typed):
    """The closing full stop is left off where the sentence goes on after
    the cursor; one said on its own was left off too, so nothing was typed.
    It's spaced as any dictation is, with Add trailing space on (". ") or
    off ("."): never "end.more", nor "end. )"."""
    assert fit(said, "the end", after, None) == typed


@pytest.mark.parametrize(("text", "said"), [
    ("?", True), (", and then he left.", True), (". ", True), (".", True),
    (".NET is a good framework.", False), (".env holds the keys.", False),
    (".25 percent is the fee.", False), ("Hello.", False), ("", False),
])
def test_only_a_mark_on_its_own_counts_as_said(text, said):
    """".NET" or ".25" starting a dictation was taken for a said full
    stop: the ". " before it was erased ("We should switch.NET is ...")."""
    assert starts_with_said_mark(text) is said


def test_a_dictation_starting_with_a_dotted_word_gets_its_space():
    assert fit(".NET is good. ", "We use", "", None) == " .NET is good. "


@pytest.mark.parametrize(("heard", "meant"), [
    ("Is that right question, Mark?", "Is that right?"),
    ("Is that right. Question, Mark?", "Is that right?"),
    ("That was done exclamation, Mark!", "That was done!"),
    # Said on its own it's the mark too, as "Question mark." is.
    ("Question, Mark?", "?"),
    ("Did you finish the report right question, Mark?", "Did you finish the report right?"),
    ("Can you send it to me question, Mark?", "Can you send it to me?"),
    # A word that starts a noun phrase only begins what's asked mid-sentence.
    ("Are you up for lunch question, Mark?", "Are you up for lunch?"),
    ("Is the meeting on Friday question, Mark?", "Is the meeting on Friday?"),
    ("Do you have any plans question, Mark?", "Do you have any plans?"),
    ("Can you get more milk question, Mark?", "Can you get more milk?"),
    ("Any thoughts on pricing question, Mark?", "Any thoughts on pricing?"),
    ("By the way, any news question, Mark?", "By the way, any news?"),
    ("Okay, next steps question, Mark?", "Okay, next steps?"),
    # After a greeting too: said far more often than a question put to Mark.
    ("Hi, any updates question, Mark?", "Hi, any updates?"),
    ("Hey, great job exclamation, Mark!", "Hey, great job!"),
    # A describing word after "is" says what something is, so the mark is meant.
    ("That is great exclamation, Mark!", "That is great!"),
    ("Is that good question, Mark?", "Is that good?"),
    ("That looks good exclamation, Mark!", "That looks good!"),
    ("What is that noise question, Mark?", "What is that noise?"),
    ("How does that work question, Mark?", "How does that work?"),
    ("You\u2019re great exclamation, Mark!", "You\u2019re great!"),
])
def test_a_said_mark_heard_as_a_name_is_the_mark(heard, meant, monkeypatch):
    """Parakeet often writes a said "question mark" as a word and a name:
    every VM run typed "Is that right question, Mark?"."""
    monkeypatch.setattr(live, "ai_engine", None)
    assert typed(heard) == meant


@pytest.mark.parametrize("heard", [
    "Can I ask you a question, Mark?", "Quick question, Mark?", "One last question, Mark?",
    "Which question, Mark?", "Good question, Mark!", "Can I ask you 1 question, Mark?",
    "J'ai une question, Mark?", "The word question, Mark?",
    "That's an excellent question, Mark?", "Can I ask a quick work question, Mark?",
    "Quelle question, Mark?",
    "Did you see Sarah's question, Mark?", "Quick budget question, Mark?",
    "Hi. Quick budget question, Mark?",
    "So quick question, Mark?", "Really quick question, Mark?",
    "That's a great question, Mark?", "This is my question, Mark?",
    # Only a describing word says what something is: these point at a question.
    "That's trick question, Mark?", "Is that last question, Mark?", "It is 1 question, Mark?",
    "What was that last question, Mark?", "What was this technical question, Mark?",
    "What was that tricky question, Mark?", "Is there 1 question, Mark?",
    "Is there one question, Mark?",
])
def test_a_question_put_to_mark_keeps_its_words(heard, monkeypatch):
    monkeypatch.setattr(live, "ai_engine", None)
    assert typed(heard) == heard


def test_a_said_tab_before_question_mark_heard_as_a_name_stays(monkeypatch):
    monkeypatch.setattr(live, "ai_engine", None)
    assert typed("Start press tab question, Mark?") == "Start\t?"


@pytest.mark.parametrize("heard, written", [
    ("Start new line question, Mark?", "Start.§SHIFT_ENTER§?"),
    ("New line question, Mark?", "§SHIFT_ENTER§?"),
    ("New paragraph exclamation, Mark!", "§SHIFT_ENTER§§SHIFT_ENTER§!"),
])
def test_a_mark_heard_as_a_name_after_a_said_line_break_stays(monkeypatch, heard, written):
    """Said, so not the engine's "?" after "new line", which goes (#84)."""
    monkeypatch.setattr(live, "ai_engine", None)
    assert typed(heard) == written


def test_a_word_run_on_after_a_mark_heard_as_a_name_keeps_its_space(monkeypatch):
    monkeypatch.setattr(live, "ai_engine", None)
    assert typed("Is that right question, Mark?Next one.") == "Is that right? Next one."

