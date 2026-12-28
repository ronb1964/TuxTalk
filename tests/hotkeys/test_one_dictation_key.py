"""One of the two dictation keys switched off (blank beside the other): the
other one dictates alone, and nothing asks for, or offers, the key that's off."""
from types import SimpleNamespace

import pytest
from evdev import ecodes

from hotkey_loop_fakes import Cfg, service  # noqa: F401  (fixture)
from tuxtalk.hotkeys import hotkeys
from tuxtalk.first_run import marker as first_run_marker
from tuxtalk.hotkeys.hotkey_keys import Hotkeys
from tuxtalk.service import recording_state as rs
from tuxtalk.settings_schema import Settings, repaired


@pytest.mark.parametrize("hold,toggle", [("F8", ""), ("", "F9")])
def test_the_service_listens_with_one_key(monkeypatch, hold, toggle):
    """With only the tap key set the service watched no key at all."""
    monkeypatch.setattr(first_run_marker, "is_first_run", lambda: False)
    monkeypatch.setattr(hotkeys, "_why_no_hotkey_reaches_us", lambda *a: None)
    keys = hotkeys._keys_to_watch(Settings(hotkey=hold, toggle_hotkey=toggle), [])
    assert (keys.hold_key, keys.toggle_key) == (ecodes.KEY_F8 if hold else None,
                                                ecodes.KEY_F9 if toggle else None)


def test_neither_key_set_up_listens_for_nothing(monkeypatch):
    monkeypatch.setattr(first_run_marker, "is_first_run", lambda: False)
    assert hotkeys._keys_to_watch(Settings(), []) is None


def _press(value, keys, held=()):
    hotkeys._handle_key_event(SimpleNamespace(code=ecodes.KEY_F9, value=value, type=1),
                              keys.hold_key, keys.toggle_key, None, set(held), [], Cfg(), 0)


def test_the_tap_key_alone_starts_and_stops_a_dictation(service):  # noqa: F811
    keys = Hotkeys.from_settings(Settings(hotkey="", toggle_hotkey="F9"))
    _press(1, keys)
    _press(0, keys)
    assert rs.state.is_recording
    _press(1, keys)
    assert not rs.state.is_recording


def test_an_unusable_only_key_is_replaced_not_left_with_none():
    fixed = repaired(Settings(hotkey="", toggle_hotkey="d"))
    assert (fixed.hotkey, fixed.toggle_hotkey) == ("", "F9")
    fixed = repaired(Settings(hotkey="F8", toggle_hotkey="d"))
    assert (fixed.hotkey, fixed.toggle_hotkey) == ("F8", "")
