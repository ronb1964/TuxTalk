"""Hotkey test mode must never be able to leave dictation switched off.

A blind SIGUSR2 toggle (one signal in from Preferences, one out) can't promise
that: if Preferences crashes with the Test Hotkeys dialog open, the service
stays in test mode for good, and if the service restarts meanwhile, the "off"
signal puts the NEW one into test mode. Either way every hotkey is silently
ignored.

So Preferences keeps a flag file fresh while the dialog is open, and the
service ignores one that has gone stale.
"""

import os
import signal
import time

import pytest
from evdev import ecodes

from conftest import KeyEvent
from tuxtalk import app, service_launcher
from tuxtalk.hotkeys import hotkeys
from tuxtalk.service import recording_state as rs
from tuxtalk.hotkeys import keyboard_grab
from tuxtalk.service import tray_link
from tuxtalk.service import recording


class FakeConfig:
    beeps = notify = smart_quotes = False
    language = None
    auto_space = auto_period = True
    injection_mode = "type"


HOLD = ecodes.KEY_F8
TOGGLE = ecodes.KEY_F9


@pytest.fixture
def keys(monkeypatch):
    reported, started = [], []
    monkeypatch.setattr(tray_link, "notify_hotkey_pressed", reported.append)
    monkeypatch.setattr(keyboard_grab, "grab_keyboards_hiding", lambda *a, **k: None)
    monkeypatch.setattr(recording, "start_recording", lambda *a,
                        **k: started.append(True) or rs.state.current)
    rs.state.is_recording = False
    yield reported, started
    rs.state.is_recording = False


def press(code):
    hotkeys._handle_key_event(KeyEvent(code, 1), HOLD, TOGGLE,
                          None, set(), [], FakeConfig(), 0)


def flag_path():
    return service_launcher.hotkey_test_flag_path()


def test_a_fresh_flag_reports_presses_instead_of_recording(keys):
    reported, started = keys
    open(flag_path(), "w").close()

    press(HOLD)
    press(TOGGLE)

    assert reported == ["hold", "toggle"]
    assert started == []


def test_without_the_flag_the_hotkeys_record(keys):
    reported, started = keys

    press(HOLD)

    assert reported == []
    assert started == [True]


def test_a_stale_flag_left_by_a_crashed_preferences_is_ignored(keys):
    reported, started = keys
    open(flag_path(), "w").close()
    old = time.time() - service_launcher.HOTKEY_TEST_LEASE_S - 1
    os.utime(flag_path(), (old, old))

    press(HOLD)

    assert reported == []
    assert started == [True], "a dead Preferences left dictation switched off"


def test_a_flag_left_before_the_clock_was_set_back_is_ignored(keys):
    """A crashed Preferences' flag, then the clock set right an hour back
    (just after login, on a computer that also runs Windows): the hour
    looked fresh, and F8 did nothing."""
    reported, started = keys
    open(flag_path(), "w").close()
    ahead = time.time() + 3600
    os.utime(flag_path(), (ahead, ahead))

    press(HOLD)

    assert started == [True]


def test_preferences_refreshes_well_within_the_lease():
    assert service_launcher.HOTKEY_TEST_REFRESH_S * 2 < service_launcher.HOTKEY_TEST_LEASE_S


def test_signal_handlers_are_installed_before_anything_slow(monkeypatch):
    """SIGUSR1 and SIGUSR2 end a process that doesn't handle them. Loading the
    model takes seconds (minutes with a download), so handlers installed after
    it would leave a window in which a signal kills the service."""
    # main() takes over Ctrl+C and the quit's alarm as well: pytest's own
    # handlers and signal mask go back afterwards.
    saved = {s: signal.getsignal(s) for s in (signal.SIGUSR1, signal.SIGUSR2, signal.SIGTERM,
                                              signal.SIGINT, signal.SIGHUP, signal.SIGALRM)}
    mask = signal.pthread_sigmask(signal.SIG_BLOCK, ())

    class Stop(Exception):
        pass

    def first_slow_step():
        assert signal.getsignal(signal.SIGUSR1) == app._handle_sigusr1
        assert signal.getsignal(signal.SIGUSR2) == app._handle_sigusr2
        raise Stop

    from tuxtalk.desktop import identity as desktop_identity
    monkeypatch.setattr(desktop_identity, "apply", lambda: None)
    monkeypatch.setattr(app, "_acquire_single_instance", lambda: None)
    monkeypatch.setattr(app, "load_config", first_slow_step)
    try:
        with pytest.raises(Stop):
            app.main()
    finally:
        for s, handler in saved.items():
            signal.signal(s, handler)
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)


def test_left_ctrl_space_in_the_test_lights_the_hold_row(keys, monkeypatch):
    """Test Hotkeys hears a Left Ctrl+Space hold key as hold, and a space
    typed alone as nothing."""
    from types import SimpleNamespace
    from tuxtalk.hotkeys import combo_keys
    from tuxtalk.shortcuts import ctrl_space_clashes
    from tuxtalk.hotkeys.hotkey_keys import Hotkeys
    monkeypatch.setattr(hotkeys, "_combo_presses", combo_keys.Presses())
    monkeypatch.setattr(ctrl_space_clashes, "clashes", lambda: [])
    reported, started = keys
    open(flag_path(), "w").close()
    held, svc = set(), SimpleNamespace(last_activity=0.0, input_device_idx=0)
    pair_as_hold = Hotkeys(ecodes.KEY_SPACE, TOGGLE, "", None, None)

    def key(code, value):
        hotkeys._on_key_event(KeyEvent(code, value), pair_as_hold, held, [], FakeConfig(),
                              svc, 1.0)

    key(ecodes.KEY_SPACE, 1)
    key(ecodes.KEY_SPACE, 0)
    assert reported == []
    key(ecodes.KEY_LEFTCTRL, 1)
    key(ecodes.KEY_SPACE, 1)
    key(ecodes.KEY_SPACE, 0)
    key(ecodes.KEY_LEFTCTRL, 0)
    assert reported == ["hold"]
    assert started == []
