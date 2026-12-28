"""A window that takes the focus while a dictation is typed gets a couple of words at most.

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
from tuxtalk.hotkeys import noted_keys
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
    """A busy tray answers nothing for a moment: not another window. As
    the dictation passes it (replacing, for words that replace a phrase)."""
    desktop["focus"] = lambda keys: UNKNOWN if 20 <= keys < 40 else EDITOR
    assert delivery.inject_text(LINE, "type", replacing=True) == "ok"


def test_the_next_line_stops_when_a_window_opened_after_one(desktop, keyboard):
    """Opened as the first line's last letter went in: the line break and
    the next line went into it."""
    desktop["focus"] = lambda keys: EDITOR if keys < 5 else POPUP
    assert delivery.inject_text("hello\nwe should talk", "type") == "partial"
    assert typed(keyboard) == 5


def test_keys_outside_a_dictation_are_not_watched(desktop, keyboard):
    """A shortcut said by voice switches windows itself."""
    keyboard_output.send_keys([(30, 1), (30, 0)] * 20)
    assert desktop["looks"] == 0


def _slow_looks(desktop, keyboard, monkeypatch):
    """Each look from here on takes the tray's whole wait, 0.15 s."""
    class Clock:
        """The time module, with the keyboard's clock for monotonic."""
        def __getattr__(self, name):
            return getattr(time, name)

        monotonic = keyboard.clock.monotonic
    focus = desktop["focus"]

    def slow_look(keys):
        keyboard.clock.now += 0.15
        return focus(keys)
    desktop["focus"] = slow_look
    monkeypatch.setattr(keyboard_output, "time", Clock())


def test_a_slow_look_is_asked_less_often(desktop, keyboard, monkeypatch):
    """A busy tray takes the whole wait for each answer: looking every few
    keys then made a line take many times as long."""
    delivery.inject_text(LINE, "type")
    fast, desktop["looks"] = desktop["looks"], 0
    _slow_looks(desktop, keyboard, monkeypatch)
    assert delivery.inject_text(LINE, "type") == "ok"
    assert desktop["looks"] < fast / 2


def test_however_slow_the_looks_a_popup_gets_a_couple_of_words_at_most(
        desktop, keyboard, monkeypatch):
    """A look a key a millisecond let 150 keys go unlooked at after a
    0.15 s one: a whole line into a password prompt."""
    desktop["focus"] = lambda keys: EDITOR if keys < 12 else POPUP
    _slow_looks(desktop, keyboard, monkeypatch)
    assert delivery.inject_text(LINE, "type") == "partial"
    assert typed(keyboard) <= 12 + keyboard_output.WATCH_MOST_KEYS


def test_a_first_look_that_names_nothing_gives_way_to_the_next(desktop, keyboard):
    """A busy tray named nothing at the first look: kept, no later window
    was ever known to be another, and the popup got the whole line."""
    desktop["focus"] = lambda keys: UNKNOWN if keys < 4 else EDITOR if keys < 12 else POPUP
    assert delivery.inject_text(LINE, "type") == "partial"
    assert typed(keyboard) <= 12 + keyboard_output.WATCH_FOCUS_KEYS


def test_one_window_named_by_kwin_and_by_x11_goes_on(desktop, keyboard):
    """Plasma's X11 session: the tray names the app with its domain and its
    own id, X11 without both, whichever answers the look."""
    by_kwin = ("org.kde.dolphin", ("tray", "{11}"))
    by_x11 = ("dolphin", ("compositor", 0x3200007))
    desktop["focus"] = lambda keys: by_kwin if keys % 8 < 4 else by_x11
    assert delivery.inject_text(LINE, "type") == "ok"


def test_a_second_window_of_the_app_numbered_by_x11_stops_it(desktop, keyboard):
    """Plasma's X11 session, the delivery's look from the tray: X11's own
    numbers for the window, once one answered, tell a switch to another
    Kate window, which the tray's number never could."""
    by_kwin = ("org.kde.kate", ("tray", "{11}"))
    desktop["focus"] = lambda keys: (by_kwin if keys < 4 else ("kate", ("compositor", 101))
                                     if keys < 30 else ("kate", ("compositor", 202)))
    assert delivery.inject_text(LINE, "type") == "partial"
    assert typed(keyboard) <= 30 + keyboard_output.WATCH_FOCUS_KEYS


@pytest.mark.parametrize("gnome", [False, True])
def test_a_window_open_by_the_first_look_gets_no_key(desktop, keyboard, monkeypatch, gnome):
    """Opened between the delivery's look and its first key: the watch's
    first look, a popup, isn't the window the delivery looked at. No End
    either on GNOME: no key went out to repeat there."""
    monkeypatch.setattr(desktop_detect, "is_gnome", lambda: gnome)
    monkeypatch.setattr(keyboard_output, "STRAY_REPEAT_END_S", 0.05)
    _looks_in_turn(monkeypatch, EDITOR, POPUP)
    delivery.inject_text(LINE, "type")
    for timer in [t for t in threading.enumerate() if isinstance(t, threading.Timer)]:
        timer.join(2)
    assert keyboard.events == []


def _looks_in_turn(monkeypatch, first, then):
    """The delivery's own look says *first*, every look after it *then*."""
    looks = []

    def look(*_timeout):
        looks.append(1)
        return first if len(looks) == 1 else then
    monkeypatch.setattr(focused_window, "look", look)


def test_after_a_click_on_kdes_desktop_the_words_go_into_the_window_given_back(
        desktop, keyboard, monkeypatch):
    """The delivery looked at plasmashell; the keys land in the last real
    window, which wl-copy's clipboard window hands the focus back to."""
    _looks_in_turn(monkeypatch, ("org.kde.plasmashell", ("tray", "{9}")),
                   ("org.kde.kate", ("tray", "{11}")))
    assert delivery.inject_text(LINE, "type") == "ok"


def test_after_a_click_on_kdes_desktop_a_window_taking_the_focus_once_it_was_seen_is_refused(
        desktop, keyboard):
    """The desktop seen again by a look after the delivery's own is held:
    a terminal the line breaks weren't planned for, or a popup, that the
    focus goes to next gets a few letters at most, not taken for the
    window given back."""
    shell, konsole = ("org.kde.plasmashell", ("tray", "{9}")), ("org.kde.konsole", ("tray", "{13}"))
    desktop["focus"] = lambda keys: shell if keys < 1 else konsole
    assert delivery.inject_text(LINE, "type") == "partial"
    assert typed(keyboard) <= keyboard_output.WATCH_FOCUS_KEYS


def test_a_window_opening_during_the_password_question_gets_nothing(
        desktop, keyboard, monkeypatch):
    """The focus can move while the question before the keys waits for the
    accessibility bus: a paste then went whole into a window that opened
    meanwhile."""
    asked = []

    def popup_opens(*_a, **_k):
        asked.append(1)
        if len(asked) == 2:     # the delivery's own question, then the one before the keys
            desktop["focus"] = lambda keys: POPUP
        return False
    monkeypatch.setattr(focused_window, "is_password", popup_opens)
    assert delivery.inject_text(LINE, "type") == "moved"
    assert typed(keyboard) == 0


def test_a_slow_look_after_the_password_question_asks_it_again(desktop, keyboard, monkeypatch):
    """A click into a password field of the same window while that look was
    answered: the answer before it is stale by then."""
    field = []

    def slow_look():
        field.append(1)     # clicked into while the look was answered
        return EDITOR, True
    monkeypatch.setattr(focused_window, "quick_look", slow_look)
    monkeypatch.setattr(focused_window, "is_password", lambda *a, **k: bool(field))
    assert delivery.inject_text(LINE, "type") == "password_field"
    assert typed(keyboard) == 0


def test_tuxtalks_own_window_is_kept_through_a_blank_look():
    """Words for TuxTalk's own text box: a moment the desktop names nothing
    doesn't make the next window that has the focus the box's."""
    own = focused_window.Held((None, ("own", None)))
    own.hold(UNKNOWN)
    assert own.known_elsewhere(("com.system76.CosmicTerm", None))


def test_a_correction_stops_its_backspaces_where_the_window_is_not_confirmed(
        desktop, keyboard, monkeypatch):
    """Plasma's X11 session: the first backspaces went into the phrase's
    Firefox window; the user switched to another one, which only X11 had
    numbered while the tray was busy. The rest would take its text."""
    by_kwin = ("firefox", ("tray", "{11}"))
    monkeypatch.setattr(rs.state, "last_inserted_where", by_kwin)
    monkeypatch.setattr(keyboard_output, "not_where_typed", lambda *a: False)
    erased = lambda: [c for c, down in keyboard.events if c == ecodes.KEY_BACKSPACE and down]
    notices = []
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: notices.append(a))
    desktop["focus"] = lambda keys: by_kwin if len(erased()) < 8 else ("firefox", ("compositor", 7))
    assert delivery.erase_typed("We should change the settings. ") == (by_kwin, False)
    assert 8 <= len(erased()) <= 8 + keyboard_output.WATCH_FOCUS_KEYS
    assert notices         # stopped partway: says so


def test_a_correction_stops_where_a_slow_look_named_nothing_and_the_full_one_another(
        desktop, keyboard, monkeypatch):
    """The quick look ran out with no answer as the user switched; a slow
    look let two dozen more keys go, into the other document."""
    by_kwin = ("firefox", ("tray", "{11}"))
    monkeypatch.setattr(rs.state, "last_inserted_where", by_kwin)
    monkeypatch.setattr(keyboard_output, "not_where_typed", lambda *a: False)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: None)
    erased = lambda: [c for c, down in keyboard.events if c == ecodes.KEY_BACKSPACE and down]

    def look(timeout=None):
        if len(erased()) < 11:
            return by_kwin
        return UNKNOWN if timeout else ("firefox", ("tray", "{12}"))
    monkeypatch.setattr(focused_window, "look", look)
    assert delivery.erase_typed("We should change the settings. ") == (by_kwin, False)
    assert len(erased()) <= 11 + keyboard_output.WATCH_FOCUS_KEYS


def test_a_correction_goes_on_where_the_tray_and_x11_take_turns_naming_its_window(
        desktop, keyboard, monkeypatch):
    """Plasma's X11 session: a quick look X11 answers, the full one the
    tray, for the one Dolphin window."""
    by_kwin, text = ("org.kde.dolphin", ("tray", "{11}")), "We should change the settings. "
    monkeypatch.setattr(rs.state, "last_inserted_where", by_kwin)
    monkeypatch.setattr(keyboard_output, "not_where_typed", lambda *a: False)
    erased = lambda: [c for c, down in keyboard.events if c == ecodes.KEY_BACKSPACE and down]
    monkeypatch.setattr(focused_window, "look", lambda timeout=None: (
        ("dolphin", ("compositor", 0x3200007)) if timeout and len(erased()) % 8 >= 4 else by_kwin))
    assert delivery.erase_typed(text) == (by_kwin, True)
    assert len(erased()) == len(text)


def test_a_correction_goes_on_through_a_look_that_names_no_window(desktop, keyboard, monkeypatch):
    """A busy tray answering nothing for a moment mid-correction left part of
    the phrase erased."""
    by_kwin = ("firefox", ("tray", "{11}"))
    monkeypatch.setattr(rs.state, "last_inserted_where", by_kwin)
    monkeypatch.setattr(keyboard_output, "not_where_typed", lambda *a: False)
    text = "We should change the settings. "
    erased = lambda: [c for c, down in keyboard.events if c == ecodes.KEY_BACKSPACE and down]
    desktop["focus"] = lambda keys: UNKNOWN if 8 <= len(erased()) < 12 else by_kwin
    assert delivery.erase_typed(text) == (by_kwin, True)
    assert len(erased()) == len(text)


def test_where_only_apps_are_named_another_app_stops_it_after_a_blank_first_look(
        desktop, keyboard):
    """COSMIC names the app alone: a delivery whose own look named nothing
    holds the app the watch first sees, and a switch to another stops it."""
    desktop["focus"] = lambda keys: (UNKNOWN if keys < 1 else ("com.system76.CosmicEdit", None)
                                     if keys < 30 else ("com.system76.CosmicTerm", None))
    assert delivery.inject_text(LINE, "type") == "partial"
    assert typed(keyboard) <= 30 + keyboard_output.WATCH_FOCUS_KEYS


def test_a_correction_never_backspaces_where_the_window_is_not_confirmed(
        desktop, keyboard, monkeypatch):
    """Plasma's X11 session: a correction found the phrase's Firefox window
    by the tray's number, then the user switched to another Firefox window
    while the tray stopped answering, and X11's number can't say it's
    another. Backspaces there would delete another page's text."""
    by_kwin = ("firefox", ("tray", "{11}"))
    monkeypatch.setattr(rs.state, "last_inserted_where", by_kwin)
    monkeypatch.setattr(keyboard_output, "not_where_typed", lambda *a: False)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: None)
    _looks_in_turn(monkeypatch, by_kwin, ("firefox", ("compositor", 202)))
    assert delivery.erase_typed("at noon. ") is None
    assert keyboard.events == []


END_PRESSED = [(ecodes.KEY_END, 1), (ecodes.KEY_END, 0)]


def _stopped_on(monkeypatch, desktop, keyboard, gnome, focus_after=POPUP, meanwhile=None):
    """The key events after a dictation that a window opened into stopped,
    and the timer that may press End has run; *focus_after* has the focus
    by then, and *meanwhile*() ran before it."""
    monkeypatch.setattr(desktop_detect, "is_gnome", lambda: gnome)
    monkeypatch.setattr(keyboard_output, "STRAY_REPEAT_END_S", 0.2)
    desktop["focus"] = lambda keys: EDITOR if keys < 12 else POPUP
    assert delivery.inject_text(LINE, "type") == "partial"
    typed_events = len(keyboard.events)
    desktop["focus"] = lambda keys: focus_after
    if meanwhile is not None:
        meanwhile()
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


def test_no_end_into_a_third_window(desktop, keyboard, monkeypatch):
    """The user clicked on into another app: End would move its cursor or
    scroll it to the bottom."""
    assert _stopped_on(monkeypatch, desktop, keyboard, gnome=True, focus_after=OTHER_APP) == []


def test_no_end_after_keys_went_out_since(desktop, keyboard, monkeypatch):
    """A dictation or a command typed since: End would land among its keys."""
    a = [(ecodes.KEY_A, 1), (ecodes.KEY_A, 0)]
    after = _stopped_on(monkeypatch, desktop, keyboard, gnome=True,
                        meanwhile=lambda: keyboard_output.send_keys(a))
    assert after == a


class UsersKeyboard:
    """The user's keyboard as evdev reads it, with the keys in *down* down."""
    def __init__(self):
        self.down = []

    def active_keys(self):
        return list(self.down)

    def capabilities(self, *_a, **_k):
        return {ecodes.EV_KEY: list(range(1, 120))}


@pytest.fixture
def right_ctrl_hotkey(monkeypatch):
    """Right Ctrl as the dictation key, on the user's keyboard, let go."""
    users = UsersKeyboard()
    monkeypatch.setattr(noted_keys, "_noted", ([users], frozenset({ecodes.KEY_RIGHTCTRL})))
    return users


def test_no_end_while_a_dictation_key_is_down(desktop, keyboard, monkeypatch, right_ctrl_hotkey):
    """Right Ctrl held for the next dictation: Ctrl+End would jump to the
    end of the document."""
    def held():
        right_ctrl_hotkey.down = [ecodes.KEY_RIGHTCTRL]
    assert _stopped_on(monkeypatch, desktop, keyboard, gnome=True, meanwhile=held) == []


def test_no_end_while_shift_is_down(desktop, keyboard, monkeypatch, right_ctrl_hotkey):
    """A Shift held for a capital: Shift+End would select the rest of the
    line, and the next letter would replace it."""
    def held():
        right_ctrl_hotkey.down = [ecodes.KEY_LEFTSHIFT]
    assert _stopped_on(monkeypatch, desktop, keyboard, gnome=True, meanwhile=held) == []


def test_a_modifier_dictation_key_let_go_still_gets_end(desktop, keyboard, monkeypatch,
                                                         right_ctrl_hotkey):
    """Right Ctrl set up as the dictation key, nothing down: the window that
    took the focus still needs its lost repeat ended."""
    assert _stopped_on(monkeypatch, desktop, keyboard, gnome=True) == END_PRESSED


def test_no_end_off_gnome(desktop, keyboard, monkeypatch):
    assert _stopped_on(monkeypatch, desktop, keyboard, gnome=False) == []
