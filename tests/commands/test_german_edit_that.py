""""bearbeite das, ..." with voice commands in German: voice editing
without its key, as "edit that, ..." is in English."""
import pytest

from tuxtalk.commands.voice_edit_rules import spoken_edit


@pytest.mark.parametrize("said, instruction", [
    ("Bearbeite das, mach es kürzer.", "mach es kürzer."),
    ("Das bearbeiten. Übersetze es ins Englische", "Übersetze es ins Englische"),
    ("Bearbeite das", ""),
    ("bearbeite das mach es formeller", "mach es formeller"),
    ("Bearbeite das, kannst du es kürzer machen?", "kannst du es kürzer machen?"),
    ("Bearbeite das, können Sie es kürzen?", "können Sie es kürzen?"),
    # English stays understood.
    ("Edit that, make it shorter", "make it shorter"),
])
def test_a_german_edit_instruction_is_found(said, instruction):
    assert spoken_edit(said, "de") == instruction


@pytest.mark.parametrize("said", [
    "Bearbeite das Dokument bis morgen.",
    "Ändere das.",
    "Ändere das Passwort regelmäßig.",
    "Bearbeite das Lösch-Protokoll.", "Bearbeite das Schreib-Tool.",
    "Bearbeite das, können wir gehen?", "Bearbeite das? Lösche es.", "Bearbeite das, lösche es?",
])
def test_a_german_sentence_starting_the_same_way_stays_text(said):
    assert spoken_edit(said, "de") is None


def test_german_waits_for_german_commands():
    assert spoken_edit("Bearbeite das, mach es kürzer.") is None


@pytest.mark.parametrize("instruction", ["mach es kürzer", "als Liste", "fasse es zusammen"])
def test_a_german_instruction_that_lays_the_text_out_anew_is_known(instruction):
    from tuxtalk.commands.voice_edit_rules import keeps_lines
    assert not keeps_lines(instruction)


def test_an_english_instruction_with_in_still_keeps_its_lines():
    from tuxtalk.commands.voice_edit_rules import keeps_lines
    assert keeps_lines("fix the spelling in this")
