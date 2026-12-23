"""Lists and paragraphs: what is typed for what the AI says about a dictation."""
import itertools
import re

import pytest

from tuxtalk.ai import layout
from tuxtalk.ai.cleanup import CorrectionEngine
from tuxtalk.ai.layout import ITEM, NEW, SAME
from tuxtalk.text.normalize import LINE_BREAK


class FakeEngine:
    """Answers with fixed labels, and remembers the parts it was asked about."""

    def __init__(self, labels=None):
        self.labels = labels
        self.asked = None

    def layout_labels(self, pieces):
        self.asked = [p.strip() for p in pieces]
        return self.labels


def typed(text, labels):
    """What's typed for *text* when the AI labels its parts *labels*, with
    line breaks as newlines; *text* itself when nothing changes."""
    result = layout.laid_out(text, FakeEngine(labels))
    return text if result is None else result.replace(LINE_BREAK, "\n")


def test_counted_points_become_a_numbered_list_under_their_introduction():
    said = ("Things for tomorrow. First, call the inspector. Second, order the plywood. "
            "Third, pick up the van.")
    assert typed(said, [SAME, ITEM, ITEM, ITEM]) == (
        "Things for tomorrow:\n1. Call the inspector.\n2. Order the plywood.\n3. Pick up the van.")


def test_points_counted_inside_one_sentence_are_split_into_lines():
    engine = FakeEngine([ITEM, ITEM, ITEM])
    said = "First call the inspector, second order the plywood, and third pick up the van."
    assert layout.laid_out(said, engine).replace(LINE_BREAK, "\n") == (
        "1. Call the inspector.\n2. Order the plywood.\n3. Pick up the van.")
    assert engine.asked == ["First call the inspector,", "second order the plywood,",
                            "and third pick up the van."]


@pytest.mark.parametrize("said", [
    "Number one, sand the doors. Number two, prime them. Number three, paint them.",
    "One, sand the doors. Two, prime them. Three, paint them.",
    "Step one, sand the doors. Step two, prime them. Step three, paint them.",
    "First thing, sand the doors. Second thing, prime them. Last but not least, paint them.",
    "1st, sand the doors. 2nd, prime them. 3rd, paint them.",
])
def test_each_way_of_counting_is_dropped_from_its_point(said):
    assert typed(said, [ITEM, ITEM, ITEM]) == "1. Sand the doors.\n2. Prime them.\n3. Paint them."


def test_first_then_finally_after_an_introduction_is_a_numbered_list():
    said = ("To install it, first download the AppImage. Then make it executable. "
            "Finally, double click it.")
    assert typed(said, [SAME, ITEM, ITEM, ITEM]) == (
        "To install it:\n1. Download the AppImage.\n2. Make it executable.\n3. Double click it.")


def test_a_story_told_with_first_and_then_stays_as_said():
    """Not counted to two and nothing introducing it: a story, not steps."""
    said = "First we drove to Philly. Then we got lunch. Then we drove home."
    assert typed(said, [ITEM, ITEM, ITEM]) == said


def test_three_points_after_an_introduction_become_a_bulleted_list():
    said = "Before you leave, check three things. Lock the door. Turn off the heat. Feed the cat."
    assert typed(said, [SAME, ITEM, ITEM, ITEM]) == (
        "Before you leave, check three things:\n- Lock the door.\n- Turn off the heat.\n"
        "- Feed the cat.")


def test_three_short_sentences_with_nothing_introducing_them_stay_a_message():
    said = "The meeting moved to Thursday. Bring the drawings. Don't be late."
    assert typed(said, [ITEM, ITEM, ITEM]) == said


def test_two_points_said_without_counting_stay_sentences():
    said = "Here's what I need. Send the invoice. Confirm the date. Thanks."
    assert typed(said, [SAME, ITEM, ITEM, SAME]) == said


def test_points_counted_out_of_order_stay_as_said():
    said = "First, call him. Third, order the wood. Second, pick up the van."
    assert typed(said, [ITEM, ITEM, ITEM]) == said


def test_a_first_point_the_ai_missed_still_starts_its_list():
    said = "First of all, thanks. Second, the price works. Third, can you deliver Friday?"
    assert typed(said, [SAME, ITEM, ITEM]) == (
        "1. Thanks.\n2. The price works.\n3. Can you deliver Friday?")


def test_text_after_a_list_starts_a_new_paragraph():
    said = ("A few things need work. First, the tire is worn. Second, the brake lights are out. "
            "I can fix both by Friday.")
    assert typed(said, [SAME, ITEM, ITEM, SAME]) == (
        "A few things need work:\n1. The tire is worn.\n2. The brake lights are out.\n\n"
        "I can fix both by Friday.")


LONG = ("I finished the wiring in the van today, and the battery bank tested fine under a full "
        "load for an hour. Tomorrow I will run the wires for the lights and the roof fan. "
        "Also, the customer called about the paint. She wants the dark green after all, so I "
        "need to order two more gallons before Monday, when the painter comes back to start.")


def test_a_long_dictation_gets_a_paragraph_where_its_subject_changes():
    assert typed(LONG, [SAME, SAME, NEW, SAME]) == LONG.replace(" Also,", "\n\nAlso,")


def test_a_short_dictation_is_never_split_into_paragraphs():
    said = "The van is done. The battery tested fine. Also, the customer called."
    assert typed(said, [SAME, SAME, NEW]) == said


def test_next_and_last_said_as_words_are_kept():
    said = ("Plans for the shop. Number one, clean it. Number two, next week we paint. "
            "Number three, last of all the floor.")
    assert typed(said, [SAME, ITEM, ITEM, ITEM]) == (
        "Plans for the shop:\n1. Clean it.\n2. Next week we paint.\n3. Last of all the floor.")


def test_other_languages_counting_words_go_only_with_a_comma_after_them():
    """Dropping "Erstens" from "Erstens rufe ich an" would leave a question."""
    said = "Für morgen. Erstens, den Inspektor anrufen. Zweitens, das Holz bestellen."
    assert typed(said, [SAME, ITEM, ITEM]) == (
        "Für morgen:\n1. Den Inspektor anrufen.\n2. Das Holz bestellen.")
    engine = FakeEngine([ITEM, ITEM])
    assert layout.laid_out("Erstens rufe ich an. Zweitens bestelle ich.", engine) is None
    assert engine.asked is None


def test_a_short_dictation_without_counting_never_reaches_the_ai():
    engine = FakeEngine([SAME, SAME])
    assert layout.laid_out("Thanks for the help. See you Monday.", engine) is None
    assert engine.asked is None


def test_a_dictation_with_a_line_break_said_in_it_is_left_as_laid_out():
    engine = FakeEngine([SAME, ITEM, ITEM, ITEM])
    said = f"Things for tomorrow.{LINE_BREAK}First, call. Second, order. Third, pick up."
    assert layout.laid_out(said, engine) is None
    assert engine.asked is None


def test_no_answer_from_the_ai_types_the_words_as_said():
    said = "Jobs. First, call him. Second, order wood. Third, sweep up."
    assert typed(said, None) == said


@pytest.mark.parametrize("answer", [
    '{"list_items": [2, 3], "new_paragraphs": []}',
    '{"list_items": [], "new_paragraphs": [3]}',
])
def test_the_ais_part_numbers_become_labels(answer):
    labels = layout.labels_from(answer, 3)
    assert labels in ([SAME, ITEM, ITEM], [SAME, SAME, NEW])


@pytest.mark.parametrize("answer", [
    None, "", "not json", '{"list_items": [4], "new_paragraphs": []}', '{"list_items": [1]}',
    '["list item"]', '{"list_items": ["2"], "new_paragraphs": []}',
])
def test_an_answer_of_another_shape_is_not_used(answer):
    assert layout.labels_from(answer, 3) is None


_COUNTING = {"first", "second", "third", "number", "one", "two", "three", "then", "finally",
             "and"}


def _words(text):
    """*text*'s words but the counting words, without list markers and marks."""
    lines = re.sub(r"(?m)^(?:\d+\. |- )", "", text.replace(LINE_BREAK, "\n"))
    words = (w.strip(".,:;").casefold() for w in lines.split())
    return [w for w in words if w not in _COUNTING]


@pytest.mark.parametrize("said", [
    "Things for tomorrow. First, call the inspector at 3. Second, don't order 2 boxes. "
    "Third, pick up the van.",
    "Number one, the roof leaks. Then the door sticks. And finally, it isn't insured.",
    "We met. I said no. Then he left. It rained.",
])
def test_whatever_the_ai_answers_no_word_but_a_counting_word_is_lost(said):
    """The AI only picks a layout: every word, number and "not" is typed."""
    count = len(layout.parts(said))
    for labels in itertools.product([ITEM, SAME, NEW], repeat=count):
        result = layout.laid_out(said, FakeEngine(list(labels))) or said
        assert _words(result) == _words(said), labels


def test_the_engine_holds_the_ai_to_part_numbers_and_reads_its_labels():
    class Server:
        def ask(self, messages, max_tokens, timeout, what, schema=None):
            self.schema = schema
            return '{"list_items": [2, 3], "new_paragraphs": []}'

    server = Server()
    assert CorrectionEngine(server).layout_labels(["Jobs.", "Call.", "Sweep."]) == [
        SAME, ITEM, ITEM]
    assert server.schema == layout.schema(3)
