"""The VM checks for clicking by name (tests/vm/checks_click_by_name.py) say
what TuxTalk takes as a click, and read its log as it writes it. A phrase
TuxTalk typed as words, or a misread count, would fail or pass a check for
the wrong reason.
"""
import pytest
from conftest import import_vm_tool

from tuxtalk import command_phrases
from tuxtalk.click_phrases import ClickRequest, NumbersRequest

pytest.importorskip("tomllib", reason="the VM harness needs Python 3.11 or newer")
clicks = import_vm_tool("checks_click_by_name")
voices = import_vm_tool("voices")


@pytest.mark.parametrize("phrase_id, numbers, expected", [
    ("click_apple", False, ClickRequest(name="apple")),
    ("click_cherry", False, ClickRequest(name="cherry")),
    ("click_documents", False, ClickRequest(name="documents")),
    ("click_number_two", True, ClickRequest(number=2)),
    ("show_numbers", False, NumbersRequest("show")),
    ("hide_numbers", True, NumbersRequest("hide")),
])
def test_each_phrase_the_checks_say_is_the_click_they_mean(phrase_id, numbers, expected):
    said = voices.load_phrases()[phrase_id]["say"]
    assert command_phrases.parse(said, navigation=False, actions=True,
                                 numbers=numbers) == expected


def test_the_count_of_numbers_shown_is_the_last_the_log_gives():
    log = ("INFO - Click numbers: 2 shown\nINFO - Click numbers hidden: asked\n"
           "INFO - Click numbers: 9 shown\n")
    assert clicks.numbers_shown(log) == 9
    assert clicks.numbers_shown("INFO - Click numbers not shown: no X display") is None
