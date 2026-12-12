"""Select and move by voice in German (command_language "de"): the verb
last as most say it ("den letzten Satz markieren") or first ("markiere den
letzten Satz"), and the same keys as the English command."""
import pytest

from tuxtalk import delivery, focused_window, keyboard_output, voice_commands
from tuxtalk import live_settings as live
from tuxtalk import recording_state as rs
from tuxtalk import voice_navigation as nav
from tests.test_voice_navigation import dictation  # noqa: F401  (the fixture)


@pytest.mark.parametrize("german, english", [
    ("Das markieren.", "select that"),
    ("Markiere das", "select that"),
    ("Den letzten Satz markieren.", "select the last sentence"),
    ("markiere den letzten Satz", "select the last sentence"),
    ("Markiere letzten Absatz.", "select the last paragraph"),
    ("Den letzten Absatz markieren", "select the last paragraph"),
    ("Die letzten drei Wörter markieren", "select the last three words"),
    ("die letzten 3 Wörter markieren", "select the last 3 words"),
    ("Alles markieren", "select all"),
    ("Die Zeile markieren", "select the line"),
    ("die nächsten zwei Wörter markieren", "select the next two words"),
    ("Bis zum Zeilenende markieren", "select to the end of the line"),
    ("Geh zum Zeilenende.", "go to the end of the line"),
    ("zum Ende der Zeile", "go to the end of the line"),
    ("Zum Zeilenanfang", "go to the start of the line"),
    ("Geh zum Ende", "go to the end"),
    ("Nach ganz oben", "go to the top"),
    ("Drei Wörter zurück", "go back three words"),
    ("Geh zwei Wörter vor", "go forward two words"),
    ("Nächstes Wort", "next word"),
    ("Fünf Zeichen zurück", "go back five characters"),
    ("Zwei Zeilen nach oben", "go up two lines"),
    ("eine Zeile runter", "go down one line"),
    ("Markierung aufheben", "unselect"),
    ("Markierung löschen bitte", "unselect"),
])
def test_a_german_command_presses_what_the_english_one_does(german, english):
    said, meant = nav.parse(german, "de"), nav.parse(english)
    assert said is not None and meant is not None
    assert (said.said_unit, said.count, said.keys, said.first, said.step) == (
        meant.said_unit, meant.count, meant.keys, meant.first, meant.step)


@pytest.mark.parametrize("said", [
    "Ich habe den letzten Satz markiert.",
    "Das ist das Ende der Zeile.",
    "Wir gehen zum Ende.",
    "11 Wörter zurück",            # more than ten moves is never a command
])
def test_german_sentences_stay_text(said):
    assert nav.parse(said, "de") is None


def test_english_still_works_with_german_commands_on():
    assert nav.parse("select the last sentence", "de").said_unit == "sentence"


def test_german_waits_for_german_commands():
    assert nav.parse("den letzten Satz markieren") is None


def test_the_last_paragraph_after_a_voice_edit_is_the_rewrite(dictation, monkeypatch):
    """#68: "Markiere letzten Absatz" right after a voice edit selects the
    AI's rewrite, pasted over a selection a select command had made (which
    forgot the dictation before it)."""
    monkeypatch.setattr(live, "command_language", "de")
    monkeypatch.setattr(focused_window, "is_password", lambda budget=None: False)
    monkeypatch.setattr(keyboard_output, "paste_text", lambda text: True)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("paste", "test"))
    monkeypatch.setattr(rs.state, "last_inserted_text", "")
    monkeypatch.setattr(rs.state, "nav_context", None)
    rewrite = "Linux ist ein freies Betriebssystem. Es ist bekannt."
    assert delivery.inject_text(rewrite, "auto", one_block=True) == "ok"
    assert voice_commands.handle_navigation("Markiere letzten Absatz.", False) is True
    assert dictation["pressed"] == [[(("SHIFT",), "LEFT")] * len(rewrite)]
    assert dictation["problems"] == []
