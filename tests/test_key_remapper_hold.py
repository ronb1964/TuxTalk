"""Hold-to-talk through a key remapper that repeats a held key as quick
presses and releases (issue #69).

xremap, for a key its keymap remaps, sends a press and a release together
when the key goes down, and again at each of the kernel's repeats (after
0.25 s, then every 33 ms) while it's held. Each release used to end the
dictation, which was then cancelled as a tap, so holding F8 did nothing.
These drive the service's real key handling with such a stream, on a clock
the test moves, and check what the user would see: one dictation typed, or
a tap cancelled.
"""
import types

import pytest
from evdev import ecodes

from conftest import KeyEvent
from tuxtalk.hotkeys import hotkeys, keyboard_grab
from tuxtalk.service import pipeline, recording
from tuxtalk.service import recording_state as rs

F8, F9 = ecodes.KEY_F8, ecodes.KEY_F9

# The real waits (conftest makes a release stop at once for other tests).
REPRESS_S = hotkeys.REPRESS_S
FIRST_REPEAT_S = hotkeys.FIRST_REPEAT_S


class Keyboard:
    """A keyboard the hold grabs; nothing on it is down for the grab to balance."""
    name = path = "Keyboard"

    def __init__(self):
        self.grabbed = False

    def capabilities(self, absinfo=True):
        return {ecodes.EV_KEY: [ecodes.KEY_A, ecodes.KEY_M, ecodes.KEY_Z, F8]}

    def active_keys(self):
        return []

    def grab(self):
        self.grabbed = True

    def ungrab(self):
        self.grabbed = False


class Cfg:
    beeps = notify = smart_quotes = auto_space = auto_period = False
    language = None
    injection_mode = "type"


@pytest.fixture
def hold(monkeypatch):
    """Press and let go of F8 at given times (seconds); what happened to
    each dictation is in .outcomes: "typed", or "cancelled" as a tap."""
    clock = types.SimpleNamespace(now=100.0)
    fake_time = types.SimpleNamespace(monotonic=lambda: clock.now,
                                      time=lambda: clock.now, sleep=lambda s: None)
    monkeypatch.setattr(hotkeys, "time", fake_time)
    monkeypatch.setattr(recording, "time", fake_time)
    monkeypatch.setattr(hotkeys, "REPRESS_S", REPRESS_S)
    monkeypatch.setattr(hotkeys, "FIRST_REPEAT_S", FIRST_REPEAT_S)
    monkeypatch.setattr(hotkeys, "_hotkey_test_active", lambda: False)
    monkeypatch.setattr(keyboard_grab, "grabbed_devices", [])
    monkeypatch.setattr(rs.state, "is_recording", False)
    outcomes = []

    def start(*_a, **_k):
        rec = rs.state.current = rs.Recording(rs.Message(serial=0), press_t0=clock.now)
        rs.state.is_recording = True
        return rec

    def stop(*_a, **_k):
        # What finish_capture decides first: too short a hold is a tap.
        tap = recording._dropped_as_a_tap(rs.state.current, False, False)
        outcomes.append("cancelled" if tap else "typed")
        rs.state.is_recording = False

    monkeypatch.setattr(recording, "start_recording", start)
    monkeypatch.setattr(recording, "cancel_recording",
                        lambda *a, **k: setattr(rs.state, "is_recording", False))
    monkeypatch.setattr(pipeline, "stop_recording", stop)
    kb = Keyboard()

    def at(t, *values, code=F8):
        """At *t* s, one pass of the hotkey loop that reads key *values*."""
        clock.now = 100.0 + t
        for value in values:
            hotkeys._handle_key_event(KeyEvent(code, value), F8, F9, None, set(), [kb], Cfg, 0)
        hotkeys._stop_after_let_go([kb], Cfg)

    yield types.SimpleNamespace(at=at, outcomes=outcomes, keyboard=kb)
    rs.state.is_recording = False


def remapper_holds_f8(hold, seconds):
    """xremap's stream for F8 held *seconds*: press and release together at
    once, then at each of the kernel's repeats, and the real release."""
    hold.at(0, 1, 0)
    t = 0.25
    while t < seconds:
        hold.at(t, 1, 0)
        t += 0.033
    hold.at(seconds, 0)


def test_a_key_held_through_a_remapper_makes_one_dictation_that_is_typed(hold):
    remapper_holds_f8(hold, 1.0)
    hold.at(1.0 + REPRESS_S)
    assert hold.outcomes == ["typed"]
    assert not rs.state.is_recording


def test_a_key_held_through_a_remapper_writes_a_few_log_lines_not_one_per_repeat(hold, caplog):
    # Each repeat lets go of the keyboards and grabs them again: logged,
    # three seconds held wrote some 180 lines into a problem report.
    import logging

    from tuxtalk import logger
    caplog.handler.addFilter(logger._not_quiet)     # what the log file lets through
    with caplog.at_level(logging.INFO, logger="tuxtalk"):
        remapper_holds_f8(hold, 3.0)
        hold.at(3.0 + REPRESS_S)
    assert hold.outcomes == ["typed"]
    grab_lines = [r for r in caplog.records if "rabbed device" in r.getMessage()]
    assert 0 < len(grab_lines) <= 4, [r.getMessage() for r in grab_lines]
    assert len(caplog.records) <= 10


def test_the_remappers_quick_releases_dont_stop_the_dictation_meanwhile(hold):
    hold.at(0, 1, 0)
    hold.at(0.2)                # before the kernel's first repeat
    hold.at(0.25, 1, 0)
    hold.at(0.27)
    assert rs.state.is_recording and hold.outcomes == []


def test_the_remappers_held_key_stays_hidden_from_the_desktop_while_held(hold):
    hold.at(0, 1, 0)
    assert not hold.keyboard.grabbed           # let go of at once, for the user's keys
    hold.at(0.25, 1)
    assert hold.keyboard.grabbed


def test_a_normal_release_stops_after_the_short_wait(hold):
    hold.at(0, 1)
    hold.at(1.0, 0)
    assert not hold.keyboard.grabbed, "the keyboard is given back at the release"
    hold.at(1.0 + REPRESS_S / 2)
    assert rs.state.is_recording
    hold.at(1.0 + REPRESS_S)
    assert hold.outcomes == ["typed"]


def test_a_key_auto_repeating_normally_is_still_held(hold):
    hold.at(0, 1)
    for i in range(20):
        hold.at(0.25 + i * 0.033, 2)
    assert rs.state.is_recording
    hold.at(1.0, 0)
    hold.at(1.0 + REPRESS_S)
    assert hold.outcomes == ["typed"]


def test_a_quick_tap_is_still_a_tap_timed_to_its_release(hold):
    hold.at(0, 1)
    hold.at(0.05, 0)
    hold.at(FIRST_REPEAT_S)
    assert hold.outcomes == ["cancelled"]


def test_the_hold_is_timed_from_the_first_press_not_the_last(hold):
    # Each remapper press alone is a few milliseconds: counted from the
    # last one, every dictation would be cancelled as a tap.
    remapper_holds_f8(hold, 0.4)
    hold.at(0.4 + FIRST_REPEAT_S)
    assert hold.outcomes == ["typed"]


def test_esc_while_the_stop_waits_cancels_and_nothing_is_typed_after(hold):
    hold.at(0, 1)
    hold.at(1.0, 0)
    hold.at(1.01, 1, code=ecodes.KEY_ESC)
    hold.at(1.0 + REPRESS_S)
    assert hold.outcomes == [] and not rs.state.is_recording


def test_a_new_press_after_the_wait_is_a_new_dictation(hold):
    hold.at(0, 1)
    hold.at(1.0, 0)
    hold.at(1.0 + REPRESS_S)
    hold.at(1.5, 1)
    hold.at(2.5, 0)
    hold.at(2.5 + REPRESS_S)
    assert hold.outcomes == ["typed", "typed"]


def test_the_hotkey_loop_wakes_when_the_stop_is_due_not_a_full_wait_later(hold):
    hold.at(0, 1)
    hold.at(1.0, 0)
    hold.at(1.0 + REPRESS_S - 0.02)
    assert hotkeys._input_wait() == pytest.approx(0.02)
