"""Ending a dictation with "press tab" presses the real Tab key (commands/key_commands.py),
except in Claude Desktop, where it types four spaces.

Forms are filled one box at a time ("John, press tab"). A tab character at
the end of the text would be stripped with the trailing space, and pasted
into a web form it stays in the box instead of moving to the next one.
Mid-sentence "press tab" still types a tab character (text/normalize.py).
"""
import numpy as np
import pytest

from tuxtalk.output import libei_ctypes
from tuxtalk.service import after_words, pipeline
from tuxtalk.service import engine
from tuxtalk.output import keyboard_output
from tuxtalk.output import backends as output_backends
from tuxtalk.service import recording_state as rs
from tuxtalk.commands.key_commands import split_key_command
from tuxtalk.service import live_settings as live
from tuxtalk.service import delivery


@pytest.mark.parametrize("raw, expected", [
    ("John press tab", ("John", "TAB")),
    ("John, press tab.", ("John", "TAB")),
    # The engine's period goes: a name in a form box doesn't end in one.
    ("John. Press tab.", ("John", "TAB")),
    ("Is it ready? Press tab", ("Is it ready?", "TAB")),
    ("Hit tab.", ("", "TAB")),
    # A short pause after "press" comes from Parakeet as a comma.
    ("John, press, tab.", ("John", "TAB")),
    ("See you at noon. Press, enter.", ("See you at noon.", "ENTER")),
    ("press tab", ("", "TAB")),
    ("Press the tab key.", ("", "TAB")),
    # Not at the end: text/normalize.py makes a tab character of it.
    ("name press tab address", ("name press tab address", "")),
    ("every tab shows", ("every tab shows", "")),
])
def test_split_press_tab(raw, expected):
    assert split_key_command(raw) == expected


@pytest.mark.parametrize("lang, said, typed", [
    ("en", "Type literal press tab", "Type press tab."),
    ("en", "Type literal press, tab", "Type press tab."),
    ("en", "Type the word press tab", "Type the word press tab."),
    # Each language's escape words, before its own command or the English one.
    ("fr", "littéral press tab", "Press tab."),
    ("fr", "le mot press tab", "Le mot press tab."),
    ("es", "las palabras press tab", "Las palabras press tab."),
    ("fr", "littéral appuie sur tabulation", "Appuie sur tabulation."),
    ("es", "literal pulsa tabulador", "Pulsa tabulador."),
])
def test_an_escaped_tab_command_types_its_words_and_presses_nothing(lang, said, typed):
    """In French or Spanish the words asked for were lost ("le mot press
    tab" typed "Le mot."), or the escape word itself was typed."""
    from tuxtalk.config import Settings
    from tuxtalk.service.dictation_text import prepare_text
    live.apply(Settings(command_language=lang))
    words, key = split_key_command(said, lang)
    assert key == ""
    assert prepare_text(words, True, True, False, ai=False, settings=live,
                        languages={lang}) == typed


def _dictate(monkeypatch, raw, window="brave-browser"):
    """One dictation through pipeline.transcribe_and_inject with the real text
    cleanup; what was typed and which keys were pressed, in order."""
    events = []
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: raw)
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: window)
    monkeypatch.setattr(delivery, "inject_text",
                        lambda text, mode, **kw: events.append(("typed", text)) or "ok")
    monkeypatch.setattr(delivery, "press_key_now",
                        lambda key, why, claim=None: events.append((key, why)) or True)
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                               smart_quotes=False, notify_on=False,
                               message=rs.state.current.message)
    return events


@pytest.fixture
def no_auto_send(monkeypatch):
    monkeypatch.setattr(live, "press_enter_after", False)


def test_a_form_box_gets_the_words_then_the_tab_key(monkeypatch, no_auto_send):
    """No auto-period and no auto-space: "John" in the box, then Tab."""
    assert _dictate(monkeypatch, "John press tab") == [
        ("typed", "John"), ("TAB", 'said "press tab"')]


def test_the_engines_period_before_press_tab_stays_out_of_the_box(monkeypatch, no_auto_send):
    assert _dictate(monkeypatch, "John. Press tab.") == [
        ("typed", "John"), ("TAB", 'said "press tab"')]


def test_press_tab_alone_only_presses_tab(monkeypatch, no_auto_send):
    assert _dictate(monkeypatch, "Press tab.") == [("TAB", 'said "press tab"')]


def test_press_tab_mid_sentence_still_types_a_tab_character(monkeypatch, no_auto_send):
    assert _dictate(monkeypatch, "name press tab address") == [("typed", "Name\taddress. ")]


def test_literal_press_tab_at_the_end_types_the_words(monkeypatch, no_auto_send):
    assert _dictate(monkeypatch, "Type literal press tab") == [("typed", "Type press tab. ")]


@pytest.mark.parametrize("raw, typed", [
    ("John press tab", [("typed", "John"), ("typed", "    ")]),
    ("Press tab.", [("typed", "    ")]),
])
def test_press_tab_types_four_spaces_in_claude_desktop(monkeypatch, no_auto_send, raw, typed):
    """Its Tab key jumps from the message box to the Send button, and the next
    space typed would send the message: four spaces, as a tab said
    mid-sentence there gets."""
    assert _dictate(monkeypatch, raw, window="com.anthropic.Claude") == typed


def test_press_tab_still_presses_the_key_elsewhere(monkeypatch, no_auto_send):
    assert _dictate(monkeypatch, "John press tab", window="org.kde.kwrite") == [
        ("typed", "John"), ("TAB", 'said "press tab"')]


def test_sending_automatically_doesnt_send_a_box_left_with_press_tab(monkeypatch):
    """The user is moving on to the next box, not submitting the form."""
    monkeypatch.setattr(live, "press_enter_after", True)
    assert _dictate(monkeypatch, "John press tab") == [
        ("typed", "John"), ("TAB", 'said "press tab"')]


def test_a_box_ending_on_and_is_not_a_cut_off_dictation(monkeypatch):
    """ "Salt and press tab" was said in full: the next box doesn't carry on
    in lowercase, as it would after a dictation cut off on "and"."""
    monkeypatch.setattr(live, "press_enter_after", True)
    monkeypatch.setattr(rs.state, "continue_mid_sentence", False)
    assert _dictate(monkeypatch, "Salt and press tab") == [
        ("typed", "Salt and"), ("TAB", 'said "press tab"')]
    assert rs.state.continue_mid_sentence is False


def test_pressing_tab_goes_through_the_output_backend_and_forgets_undo(monkeypatch):
    """Undo would backspace in the next box, and "edit that" there says
    nothing about a sent message."""
    pressed = []

    class Backend:
        def press_keys(self, chords, claim=None):
            pressed.append(chords)
            return True
    monkeypatch.setattr(output_backends, "output_backend", lambda: Backend())
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(rs.state, "last_inserted_text", "John")
    monkeypatch.setattr(rs.state, "sent", None)
    assert delivery.press_key("TAB", 'said "press tab"') is True
    assert pressed == [[((), "TAB")]]
    assert rs.state.last_inserted_text == "" and rs.state.sent is None


@pytest.mark.parametrize("key", ["TAB", "ENTER"])
def test_a_key_that_couldnt_be_pressed_leaves_undo_and_no_send(monkeypatch, key):
    """The focus never moved and nothing was sent: undo still reaches the
    text, and "edit that" mustn't say it's already sent."""
    class Backend:
        def press_keys(self, chords, claim=None):
            return False
    monkeypatch.setattr(output_backends, "output_backend", lambda: Backend())
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(rs.state, "last_inserted_text", "John")
    monkeypatch.setattr(rs.state, "sent", None)
    assert delivery.press_key(key, "test") is False
    assert rs.state.last_inserted_text == "John" and rs.state.sent is None


def test_both_typing_paths_know_the_tab_key():
    assert keyboard_output.nav_keycode("TAB") == 15
    assert libei_ctypes._CHORD_KEYS["TAB"] == 15


# --- what Help's "Filling in a form" says, held to what TuxTalk does -------------

@pytest.mark.parametrize("raw, done", [
    # One box: the words with no period, then Tab to the next box.
    ("John Smith, press tab", [("typed", "John Smith"), ("TAB", 'said "press tab"')]),
    # "press enter" ends it like a sentence: a period, then Enter.
    ("Smith press enter", [("typed", "Smith."), ("ENTER", 'said "press enter"')]),
    # "tab" on its own is the word.
    ("open a new tab", [("typed", "Open a new tab. ")]),
])
def test_help_on_forms_says_what_happens(monkeypatch, no_auto_send, raw, done):
    assert _dictate(monkeypatch, raw) == done


def test_help_explains_forms_with_your_own_key(monkeypatch):
    from tuxtalk import config
    from tuxtalk.help import outline as help_outline, text as help_text
    monkeypatch.setattr(config, "load_config", lambda: config.Settings(hotkey="F6"))
    writing = next(text for title, text in help_text.tabs() if "Writing" in title)
    form = next(s.body for part in help_outline.parse(writing).parts for s in part.sections
                if s.title == "Filling in a form")
    assert 'Hold <b>F6</b>, say "John Smith, press tab", let go' in form
    assert "F8" not in form
    assert "Claude Desktop" in form and "password box" in form
    assert 'hold <b>F6</b>, say only "press tab", let go' in form


def test_press_tab_alone_in_a_claude_desktop_password_box_presses_the_key(monkeypatch,
                                                                          no_auto_send):
    """Spaces would be refused there, so the Tab is the real key, as in any
    password field."""
    from tuxtalk.desktop import focused_window
    monkeypatch.setattr(focused_window, "is_password", lambda **k: True)
    assert _dictate(monkeypatch, "Press tab.", window="com.anthropic.Claude") == [
        ("TAB", 'said "press tab"')]


def test_four_spaces_kept_back_by_a_stuck_key_say_so(monkeypatch):
    """A real Tab kept back says so; the four spaces Claude Desktop gets
    instead must too, or the box looks as if nothing was heard."""
    from tuxtalk.service import delivery_notices
    notes = []
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class",
                        lambda: "com.anthropic.Claude")
    monkeypatch.setattr(delivery, "inject_text", lambda text, mode, **kw: "key_held")
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, body: notes.append((title, body)))
    after_words.press_said("TAB", None)
    assert notes == [delivery_notices.key_not_pressed("TAB")]


def test_four_spaces_said_alone_are_their_own_undo_record(monkeypatch):
    """Dictate into Firefox, switch to Claude Desktop and say only "press
    tab": the spaces joined the Firefox dictation's undo record, and "undo
    that" in Claude Desktop pressed Backspace 17 times for 4 spaces."""
    from tuxtalk.desktop import focused_window
    monkeypatch.setattr(rs.state, "last_inserted_text", "Hello world. ")
    monkeypatch.setattr(rs.state, "last_inserted_window", "firefox")
    monkeypatch.setattr(focused_window, "window_class", lambda: "com.anthropic.Claude")
    monkeypatch.setattr(focused_window, "is_password", lambda **k: False)

    def deliver(text, mode, one_block=False, *, where):
        rs.state.last_inserted_text = text      # as deliver_text keeps it
        return "ok"
    monkeypatch.setattr(delivery, "deliver_text", deliver)
    monkeypatch.setattr(focused_window, "destination",
                        lambda: focused_window.Destination("com.anthropic.Claude", None, False))
    monkeypatch.setattr(focused_window, "look", lambda: ("com.anthropic.Claude", None))
    after_words.press_said("TAB", None)
    assert rs.state.last_inserted_text == "    "
    assert rs.state.last_inserted_window == "com.anthropic.Claude"
