"""A window that takes the focus while a dictation is being typed gets none of it.

A long line takes a second or more to type key by key. A question, a
password prompt or a chat popup that opens meanwhile took the rest of the
line: checks before each line and each paste never saw it. The focused
window is looked at every few keys (keyboard_output._FocusWatch), and
typing stops once another window has the focus; the whole dictation is in
Recent Dictations.
"""
import threading
import time

import pytest
from evdev import ecodes

from tuxtalk.desktop import detect as desktop_detect, focused_window
from tuxtalk.output import backends as output_backends
from tuxtalk.output import keyboard_output
from tuxtalk.service import delivery
from tuxtalk.service import recording_state as rs

LINE = "We should change the settings so that people can see what they typed."
EDITOR = ("org.gnome.TextEditor", ("tray", "{11}"))
POPUP = ("org.gnome.TextEditor", ("tray", "{12}"))     # a dialog of the same app
OTHER_APP = ("org.gnome.Ptyxis", ("tray", "{13}"))
UNKNOWN = (None, None)


@pytest.fixture
def desktop(monkeypatch, keyboard):
    """Typing key by key into EDITOR; *focus*(keys) is the window with the
    focus once that many letters went down."""
    from tuxtalk.output.backends import VirtualKeyboardOutputBackend
    monkeypatch.setattr(output_backends, "output_backend", VirtualKeyboardOutputBackend)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("type", "test"))
    monkeypatch.setattr(focused_window, "is_password", lambda *a, **k: False)
    monkeypatch.setattr(keyboard_output, "is_wayland_session", lambda: True)
    rs.state.last_inserted_text = ""
    seen = {"focus": lambda keys: EDITOR, "looks": 0}

    def look(*_timeout):
        seen["looks"] += 1
        return seen["focus"](len(keyboard.typed_keys()))
    monkeypatch.setattr(focused_window, "look", look)
    yield seen
    rs.state.last_inserted_text = ""


def typed(keyboard) -> int:
    return len(keyboard.typed_keys())


def test_a_window_opening_partway_through_a_line_gets_none_of_the_rest(desktop, keyboard):
    desktop["focus"] = lambda keys: EDITOR if keys < 12 else POPUP
    assert delivery.inject_text(LINE, "type") == "partial"
    # Stopped at the next look: a few keys after the window opened, never the rest.
    assert 12 <= typed(keyboard) <= 12 + keyboard_output.WATCH_FOCUS_KEYS
    assert rs.state.last_inserted_text == ""      # undo deletes nothing it can't count


def test_another_app_taking_the_focus_stops_it_too(desktop, keyboard):
    desktop["focus"] = lambda keys: EDITOR if keys < 30 else OTHER_APP
    assert delivery.inject_text(LINE, "type") == "partial"
    assert typed(keyboard) <= 30 + keyboard_output.WATCH_FOCUS_KEYS


def test_a_line_typed_with_the_focus_kept_goes_in_whole(desktop, keyboard):
    assert delivery.inject_text(LINE, "type") == "ok"
    assert desktop["looks"] > len(LINE) // (keyboard_output.WATCH_FOCUS_KEYS + 2)


def test_where_the_desktop_can_not_say_which_window_it_types_on(desktop, keyboard):
    """GNOME without the extension names no window: stopping would stop
    every dictation for nothing."""
    desktop["focus"] = lambda keys: UNKNOWN
    assert delivery.inject_text(LINE, "type") == "ok"


def test_a_look_that_fails_partway_does_not_stop_it(desktop, keyboard):
    """A busy tray answers nothing for a moment: not another window."""
    desktop["focus"] = lambda keys: UNKNOWN if 20 <= keys < 40 else EDITOR
    assert delivery.inject_text(LINE, "type") == "ok"


def test_the_next_line_stops_when_a_window_opened_after_one(desktop, keyboard):
    """Opened as the first line's last letter went in: the line break and
    the next line went into it."""
    desktop["focus"] = lambda keys: EDITOR if keys < 5 else POPUP
    assert delivery.inject_text("hello\nwe should talk", "type") == "partial"
    assert typed(keyboard) == 5


def test_keys_outside_a_dictation_are_not_watched(desktop, keyboard):
    """A shortcut said by voice, or Paste Last Dictation, switches windows itself."""
    keyboard_output.send_keys([(30, 1), (30, 0)] * 20)
    assert desktop["looks"] == 0


def test_a_slow_look_is_asked_less_often(desktop, keyboard, monkeypatch):
    """A busy tray takes the whole wait for each answer: looking every few
    keys then made a line take many times as long."""
    class Clock:
        """The time module, with the keyboard's clock for monotonic."""
        def __getattr__(self, name):
            return getattr(time, name)

        monotonic = keyboard.clock.monotonic
    delivery.inject_text(LINE, "type")
    fast, desktop["looks"] = desktop["looks"], 0
    slow = desktop["focus"]

    def slow_look(keys):
        keyboard.clock.now += 0.15
        return slow(keys)
    desktop["focus"] = slow_look
    monkeypatch.setattr(keyboard_output, "time", Clock())
    assert delivery.inject_text(LINE, "type") == "ok"
    assert desktop["looks"] < fast / 2


END_PRESSED = [(ecodes.KEY_END, 1), (ecodes.KEY_END, 0)]


def _stopped_on(monkeypatch, desktop, keyboard, gnome, focus_after=POPUP):
    """The key events after a dictation that a window opened into stopped,
    and the timer that may press End has run; *focus_after* has the focus
    by then."""
    monkeypatch.setattr(desktop_detect, "is_gnome", lambda: gnome)
    monkeypatch.setattr(keyboard_output, "STRAY_REPEAT_END_S", 0.2)
    desktop["focus"] = lambda keys: EDITOR if keys < 12 else POPUP
    assert delivery.inject_text(LINE, "type") == "partial"
    typed_events = len(keyboard.events)
    desktop["focus"] = lambda keys: focus_after
    for timer in [t for t in threading.enumerate() if isinstance(t, threading.Timer)]:
        timer.join(2)
    return keyboard.events[typed_events:]


def test_on_gnome_the_window_that_took_the_focus_gets_end_to_stop_a_lost_repeat(
        desktop, keyboard, monkeypatch):
    """GNOME Shell gave a key's press to the new window after its release:
    the window repeated the letter for good, as typing had stopped."""
    assert _stopped_on(monkeypatch, desktop, keyboard, gnome=True) == END_PRESSED


def test_no_end_where_the_focus_went_back(desktop, keyboard, monkeypatch):
    """The window that opened closed again: End would move the cursor in
    the user's own text."""
    assert _stopped_on(monkeypatch, desktop, keyboard, gnome=True, focus_after=EDITOR) == []


def test_no_end_into_tuxtalks_own_window(desktop, keyboard, monkeypatch):
    """Preferences opened from its hotkey mid-line: End would turn it to its
    last tab."""
    own = (None, ("own", ("tray", "{14}")))
    assert _stopped_on(monkeypatch, desktop, keyboard, gnome=True, focus_after=own) == []


def test_no_end_off_gnome(desktop, keyboard, monkeypatch):
    assert _stopped_on(monkeypatch, desktop, keyboard, gnome=False) == []
