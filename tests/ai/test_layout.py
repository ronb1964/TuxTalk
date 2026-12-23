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


def test_a_last_point_the_ai_missed_still_ends_its_list():
    """The smaller model labelled the first three and left out the fourth."""
    said = "Agenda. First, budget. Second, schedule. Third, staffing. Fourth, questions."
    assert typed(said, [SAME, ITEM, ITEM, ITEM, SAME]) == (
        "Agenda:\n1. Budget.\n2. Schedule.\n3. Staffing.\n4. Questions.")


AGENDA = "Agenda. First, budget. Second, schedule. "


@pytest.mark.parametrize("after, labels", [
    # A number may be how many, or a decimal.
    ("Three, not two, need new hinges.", [SAME]),
    # A step may be described.
    ("Third step, the one on the right, broke.", [SAME]),
    ("Third step, worn down, needs replacing.", [SAME]),
    ("Number 3.5 is the room next door.", [SAME]),
    ("Three. That's how many days we have.", [SAME, SAME]),
    # A new paragraph the AI started stays one.
    ("Third, I'll send the notes.", [NEW]),
])
def test_a_sentence_after_a_list_that_doesnt_count_on_stays_after_it(after, labels):
    assert typed(AGENDA + after, [SAME, ITEM, ITEM] + labels) == (
        f"Agenda:\n1. Budget.\n2. Schedule.\n\n{after}")


@pytest.mark.parametrize("said", [
    "Stairs. First step, against the wall, is loose. Second step, opposite the door, is bent.",
    "Stairs. First step, the top one, broke. Second step, the bottom one, cracked.",
])
def test_two_steps_described_between_commas_keep_every_word(said):
    assert _words(typed(said, [SAME, ITEM, ITEM])) == _words(said)


def test_a_number_set_against_another_keeps_it_though_the_ai_called_it_a_point():
    said = AGENDA + "Three, not two, need new hinges."
    assert _words(typed(said, [SAME, ITEM, ITEM, ITEM])) == _words(said)


@pytest.mark.parametrize("point", [
    "Three, maybe four, need new hinges.",
    "Three, including mine, need new hinges.",
    "Three, at least, need new hinges.",
    "Three, and possibly four, need new hinges.",
    "Number three, the one on the right, broke.",
])
def test_a_number_with_words_about_it_between_commas_keeps_it(point):
    """"Three, maybe four, need new hinges" came out "3. Maybe four, need
    new hinges": how many went with the counting words."""
    said = "Doors. First, sand the doors. Second, prime them. " + point
    assert _words(typed(said, [SAME, ITEM, ITEM, ITEM])) == _words(said)


def test_a_number_then_an_instruction_with_more_after_a_comma_still_counts():
    said = "Doors. One, take them off, and sand them. Two, prime them. Three, paint them."
    assert typed(said, [SAME, ITEM, ITEM, ITEM]) == (
        "Doors:\n1. Take them off, and sand them.\n2. Prime them.\n3. Paint them.")


def test_a_part_before_a_list_starting_at_two_joins_it_only_where_it_plainly_counts():
    """"One, not two" is how many, and the AI started a paragraph there:
    it isn't made the list's first point, nor loses its "One"."""
    said = "Jobs. One, not two, needs sanding. Second, prime them. Third, paint them."
    assert _words(typed(said, [SAME, NEW, ITEM, ITEM])) == _words(said)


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


@pytest.mark.parametrize("said", [
    "Thanks for the help. See you Monday.",
    # Three short parts with no counting: a list needs one introducing it too.
    "Thanks for the help. The van looks great. See you Monday.",
])
def test_a_short_dictation_without_counting_never_reaches_the_ai(said):
    engine = FakeEngine([SAME, SAME, SAME])
    assert layout.laid_out(said, engine) is None
    assert engine.asked is None


def test_three_long_parts_are_asked_about_for_a_paragraph():
    three = LONG.replace("paint. She", "paint, and she")
    assert len(layout.parts(three)) == 3
    assert layout.worth_asking(layout.parts(three))


@pytest.mark.parametrize("said", [
    # An ordinal said without a comma before these nouns describes, not counts.
    "Things to pack for the trip. First aid kit. Sleeping bags. Bug spray.",
    "What we need from the yard. Lumber. Second hand doors. Paint.",
    "Apps to remove. The game. The toolbar. Third party plugins.",
    "Rooms to clean. 3rd floor bedroom. The kitchen. The garage.",
    # And before any other word, in a list that isn't counted.
    "Gifts to buy. Gloves. Socks. Third generation iPad.",
    "Who helped. First responders. The neighbors. The church.",
    # A plural after it is a noun, so two in a list don't count it either.
    "Guests. First responders. Second cousins. The neighbors.",
    "What matters. First impressions. Second chances. Good friends.",
    "Devices. First generation iPad. Second generation iPad. The charger.",
    "Seats left. First row. Second row. The balcony.",
    "Tickets. First row center. Second row left. The balcony.",
    "Books. First printing signed. Second printing unsigned. A bookmark.",
    # Without commas, two that start on the same word may describe it.
    "Awards. First prize a trophy. Second prize a medal. A certificate.",
    # One describes, so the next one's "Second" may too: none is dropped.
    "Agenda. First sales figures. Second hiring plans. Third budget review.",
    "Crew. First officer Smith. Second engineer Jones. Third mate Brown.",
    "Itinerary. First Avenue. Second Street. Third floor lobby.",
    "Family. First born son. Second oldest daughter. Third child.",
    "Jobs. First call him. Second order wood. Third party insurance.",
    # A name after it: a street, not a step.
    "Stops. First Pine. Second Maple. The park.",
    # Any other word: it may describe as well as count.
    "Medical. First trimester screening. Second opinion appointment. Third molar extraction.",
    # A step, point or thing that is something or does something: a stair's steps.
    "Stairs. First step is broken. Second step was fixed. Third step is missing.",
    "Inspection. First point of contact Alice. Second point of contact Bob. The van.",
    "Assembly. First step height ten inches. Second step height eight inches. The rail.",
    "Inspection. First step cracked. Second step loose. Third step missing.",
    "Stairs. First step needs repair. Second step needs paint. Third step looks fine.",
    "Stairs. First step needs a railing. Second step needs a repair. "
    "Third step needs a coat of paint.",
    "Stairs. First step broke my ankle. Second step tore my shoe. Third step ripped my jeans.",
    "Inspection. First step, cracked. Second step, loose. Third step, missing.",
    "Inspection. First step, badly cracked. Second step, slightly loose. "
    "Third step, completely missing.",
    "Stairs. First step: cracked. Second step: loose. Third step: missing.",
    "Inspection. First point: roof. Second point: doors. Third point: floor.",
    "Damage report. First point, bent. Second point, blunt. Third point, missing.",
    "Inspection. First thing, broken. Second thing, missing. Third thing, damaged.",
    "Pins. First point, on the left, is bent. Second point, on the right, is fine. "
    "Third point, below, is gone.",
    "Stairs. Step one is cracked. Step two is loose. Step three is missing.",
    "Stairs. First step, worn down. Second step, worn out. Third step, torn up.",
    # Words between commas, then what the step is.
    "Stairs. First step, the one by the door, is cracked. Second step, the one above it, is "
    "loose. Third step, the top one, is fine.",
    "Stairs. Step one, the lowest, is broken. Step two, the next one, is sound. Step three, "
    "the top, is new.",
    "Stairs. First step, against the wall, is loose. Second step, opposite the door, is bent. "
    "Third step, by the rail, is fine.",
    "Stairs. First step, the top one, broke. Second step, the middle one, will hold. "
    "Third step, the bottom one, cracked.",
    "Lineup. Number one is Pat. Number two is Sue. Number three is Lee.",
    "Symptoms. First thing I noticed was pain. Second thing I noticed was swelling. "
    "Third thing she mentioned was nausea.",
    # And a step to take may be either, without a comma or with a word alone.
    "Setup. First step install Python. Second step install pip. Third step test.",
    "Setup. First step open the terminal. Second step install the app. Third step test it.",
    "Setup. First step, download. Second step, install. Third step, restart.",
    # One describes ("runner up"), and another's ordinal does ("Third place").
    "Awards. First runner up Alice. Second prize a watch. Third place Bob.",
    # A decimal or a thousand isn't a counted point.
    "Sizes we sell. 1.5 liters. 2.5 liters. 5 liters.",
    "Order. 1,500 bolts. 2,000 nuts. 300 washers.",
])
def test_a_point_that_only_starts_like_a_counting_word_keeps_every_word(said):
    result = typed(said, [SAME, ITEM, ITEM, ITEM])
    assert result.count("- ") == 3
    assert _words(result) == _words(said)


@pytest.mark.parametrize("said, expected", [
    ("Damage report. First point, bent. Second point, blunt. Third point, missing.",
     "Damage report:\n- First point, bent.\n- Second point, blunt.\n- Third point, missing."),
    ("Stairs. First step, worn down. Second step, worn out. Third step, torn up.",
     "Stairs:\n- First step, worn down.\n- Second step, worn out.\n- Third step, torn up."),
    ("Stairs. Step one, the lowest, is broken. Step two, the next one, is sound. Step three, "
     "the top, is new.", "Stairs:\n- Step one, the lowest, is broken.\n- Step two, the next "
     "one, is sound.\n- Step three, the top, is new."),
])
def test_a_point_described_after_its_counting_words_keeps_them_on_its_line(said, expected):
    assert typed(said, [SAME, ITEM, ITEM, ITEM]) == expected


@pytest.mark.parametrize("said, expected", [
    ("Setup. First step, open the terminal. Second step, install the app. Third step, test "
     "it.", "Setup:\n1. Open the terminal.\n2. Install the app.\n3. Test it."),
    ("Repairs. First point, the hinge is loose. Second point, the latch sticks. Third point, "
     "the seal leaks.", "Repairs:\n1. The hinge is loose.\n2. The latch sticks.\n"
     "3. The seal leaks."),
    ("Plan. First thing, pick up the van. Second thing, drop off the keys. Third thing, sign "
     "the form.", "Plan:\n1. Pick up the van.\n2. Drop off the keys.\n3. Sign the form."),
])
def test_a_step_or_point_with_a_comma_counts_before_an_instruction(said, expected):
    """Or before who or what the point is about: then it can't describe."""
    assert typed(said, [SAME, ITEM, ITEM, ITEM]) == expected


def test_a_counted_list_keeps_a_point_that_only_starts_like_a_counting_word():
    said = "First, call him. Second, order wood. Third party insurance."
    assert typed(said, [ITEM, ITEM, ITEM]) == (
        "1. Call him.\n2. Order wood.\n3. Third party insurance.")


@pytest.mark.parametrize("said, expected", [
    ("Workout. First, jump. Second, rest. Third, jump.",
     "Workout:\n1. Jump.\n2. Rest.\n3. Jump."),
    ("Workshop. First, install C++. Second, install C#. Third, test.",
     "Workshop:\n1. Install C++.\n2. Install C#.\n3. Test."),
    ("Plan. Firstly call Pat. Secondly call Sue. Thirdly email Lee.",
     "Plan:\n1. Call Pat.\n2. Call Sue.\n3. Email Lee."),
    ("Jobs. First I call Pat. Second I order wood. Third I sweep.",
     "Jobs:\n1. I call Pat.\n2. I order wood.\n3. I sweep."),
])
def test_counting_words_that_say_they_count_go_even_where_points_are_alike(said, expected):
    """A comma after them or "-ly" says they count: a point said twice is
    two points."""
    assert typed(said, [SAME, ITEM, ITEM, ITEM]) == expected


@pytest.mark.parametrize("said, expected", [
    ("Things for tomorrow. First call the inspector. Second order the plywood. Third pick "
     "up the van.", "Things for tomorrow:\n1. Call the inspector.\n2. Order the plywood.\n"
     "3. Pick up the van."),
    ("Cleaning. First the kitchen. Second the bathroom. Third the garage.",
     "Cleaning:\n1. The kitchen.\n2. The bathroom.\n3. The garage."),
    ("Jobs. First call him. Second email her. Third text them.",
     "Jobs:\n1. Call him.\n2. Email her.\n3. Text them."),
])
def test_an_ordinal_without_a_comma_counts_before_a_verb_and_what_it_acts_on(said, expected):
    """Or before who or what the point is about: then it can't describe."""
    assert typed(said, [SAME, ITEM, ITEM, ITEM]) == expected


@pytest.mark.parametrize("said, labels", [
    ("One, two, three, four.", [ITEM, ITEM, ITEM, ITEM]),
    ("Ready? One, two, three, go.", [SAME, ITEM, ITEM, ITEM]),
])
def test_counting_said_for_itself_stays_as_said(said, labels):
    """A point that's nothing but its number would leave "1. ." on the line."""
    assert typed(said, labels) == said


def test_a_list_counted_only_from_two_stays_as_said():
    said = "Then we left the yard. Second, the van broke down."
    assert typed(said, [ITEM, ITEM]) == said


def test_a_line_break_said_at_the_start_leaves_it_as_laid_out_and_the_spaces_stay():
    engine = FakeEngine([SAME, ITEM, ITEM, ITEM])
    said = f"{LINE_BREAK}Things for tomorrow. First, call. Second, order. Third, pick up."
    assert layout.laid_out(said, engine) is None
    assert layout.laid_out(" Jobs. First, call. Second, order. Third, sweep. ", engine) == (
        f" Jobs:{LINE_BREAK}1. Call.{LINE_BREAK}2. Order.{LINE_BREAK}3. Sweep. ")


def test_a_dictation_with_a_line_break_said_in_it_is_left_as_laid_out():
    engine = FakeEngine([SAME, ITEM, ITEM, ITEM])
    said = f"Things for tomorrow.{LINE_BREAK}First, call. Second, order. Third, pick up."
    assert layout.laid_out(said, engine) is None
    assert engine.asked is None


def test_no_answer_from_the_ai_types_the_words_as_said():
    said = "Jobs. First, call him. Second, order wood. Third, sweep up."
    assert typed(said, None) == said


@pytest.mark.parametrize("answer, labels", [
    ('{"list_items": [2, 3], "new_paragraphs": []}', [SAME, ITEM, ITEM]),
    ('{"list_items": [], "new_paragraphs": [3]}', [SAME, SAME, NEW]),
])
def test_the_ais_part_numbers_become_labels(answer, labels):
    assert layout.labels_from(answer, 3) == labels


@pytest.mark.parametrize("answer", [
    None, "", "not json", '{"list_items": [4], "new_paragraphs": []}', '{"list_items": [1]}',
    '["list item"]', '{"list_items": ["2"], "new_paragraphs": []}',
    # Not lists, and JSON's true, which Python would count as part 1.
    '{"list_items": null, "new_paragraphs": []}', '{"list_items": 3, "new_paragraphs": []}',
    '{"list_items": [true], "new_paragraphs": []}',
])
def test_an_answer_of_another_shape_is_not_used(answer):
    assert layout.labels_from(answer, 3) is None


def _words(text):
    """*text*'s words, without list markers and marks."""
    lines = re.sub(r"(?m)^(?:\d+\. |- )", "", text.replace(LINE_BREAK, "\n"))
    return [w.strip(".,:;").casefold() for w in lines.split()]


def _lost(said, result):
    """The words of *said* missing from *result*, which adds none; only a
    part's opening counting words may be among them, where the rest of that
    part starts a line of a numbered list."""
    out = []    # each word of *result*, and the number of the line it starts
    for line in result.replace(LINE_BREAK, "\n").splitlines():
        numbered = re.match(r"(\d+)\. ", line)
        out += [(word, int(numbered.group(1)) if k == 0 and numbered else None)
                for k, word in enumerate(_words(line))]
    j, lost = 0, []
    for part in layout.parts(said):
        opener = layout._opener(part)
        counting = len(_words(opener.group(0))) if opener else 0
        missing = 0
        for k, word in enumerate(_words(part)):
            if j < len(out) and out[j][0] == word:
                # The rest of a part that lost its counting words starts a
                # numbered line, and its number is theirs.
                assert not missing or k > missing or (
                    out[j][1] is not None and layout._value(opener) in (None, out[j][1])), (
                    part, result)
                j += 1
            else:
                assert k == missing < counting, (word, result)
                missing += 1
                lost.append(word)
        assert missing < len(_words(part)), (part, result)
    assert j == len(out), result
    return lost


def test_a_word_lost_beside_another_points_number_is_caught():
    """"Third" dropped from a bulleted point is caught though "Call" starts
    a numbered line elsewhere."""
    said = "Jobs. First, call. Second, order. Gifts. Gloves. Socks. Third call home."
    wrong = LINE_BREAK.join(["Jobs:", "1. Call.", "2. Order.", "Gifts:", "- Gloves.", "- Socks.",
                             "- Call home."])
    with pytest.raises(AssertionError):
        _lost(said, wrong)


def test_a_counting_word_lost_before_another_number_is_caught():
    said = "Jobs. First, call. Second, order."
    with pytest.raises(AssertionError):
        _lost(said, LINE_BREAK.join(["Jobs:", "9. Call.", "2. Order."]))


@pytest.mark.parametrize("said", [
    "Things for tomorrow. First, call the inspector at 3. Second, don't order 2 boxes. "
    "Third, pick up the van.",
    "Number one, the roof leaks. Then the door sticks. And finally, it isn't insured.",
    "We met. I said no. Then he left. It rained.",
    "Jobs. First, call. Second, order. Gifts. Gloves. Socks. Third generation iPad.",
])
def test_whatever_the_ai_answers_no_word_but_a_counting_word_is_lost(said):
    """The AI only picks a layout: every word, number and "not" is typed."""
    count = len(layout.parts(said))
    for labels in itertools.product([ITEM, SAME, NEW], repeat=count):
        result = layout.laid_out(said, FakeEngine(list(labels))) or said
        _lost(said, result)


def test_the_engine_holds_the_ai_to_part_numbers_and_reads_its_labels():
    class Server:
        def ask(self, messages, max_tokens, timeout, what, schema=None):
            self.schema = schema
            return '{"list_items": [2, 3], "new_paragraphs": []}'

    server = Server()
    assert CorrectionEngine(server).layout_labels(["Jobs.", "Call.", "Sweep."]) == [
        SAME, ITEM, ITEM]
    assert server.schema == layout.schema(3)
