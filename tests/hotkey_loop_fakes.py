"""What the hotkey loop's tests share (hotkeys/test_more_hotkey_choices.py,
hotkeys/test_left_ctrl_space.py, hotkeys/test_combo_dictation_keys.py): the key handler
with recording, grabs and typing recorded rather than done, and keyboards
that say which keys are down."""
import time
from types import SimpleNamespace

import pytest
from evdev import ecodes

from tuxtalk.hotkeys import hotkeys, keyboard_grab, modifier_hotkeys
from tuxtalk.service import pipeline, recording, send_countdown
from tuxtalk.output import keyboard_output
from tuxtalk.hotkeys import compose_key, noted_keys
from tuxtalk.service import recording_state as rs


class Cfg:
    beeps = notify = smart_quotes = False
    language = None
    auto_space = auto_period = True
    injection_mode = "type"
    hotkey, toggle_hotkey = "F8", ""


@pytest.fixture
def service(monkeypatch):
    """The key handler with recording, grabs and typing recorded, not done."""
    done = []
    monkeypatch.setattr(hotkeys, "_hotkey_test_active", lambda: False)
    def grab(devices, codes):
        done.append("grab")
        noted_keys.note_hidden(codes)
        compose_key.note_compose_hidden(codes, compose_key.compose_press())

    def let_go(give_ctrl_back=True):
        done.append("let go")
        noted_keys.note_hidden(())

    monkeypatch.setattr(keyboard_grab, "grab_keyboards_hiding", grab)
    monkeypatch.setattr(keyboard_grab, "release_all", let_go)
    monkeypatch.setattr(noted_keys, "_hidden", (frozenset(), ()))
    monkeypatch.setattr(keyboard_output, "send_keys",
                        lambda events, **k: done.append(("keys", events)) or True)
    monkeypatch.setattr(modifier_hotkeys, "guard_alt_tap", lambda: done.append("Ctrl guard"))
    monkeypatch.setattr(compose_key, "_compose_keys", frozenset())
    # A thread of its own could outlive the test's other replacements.
    monkeypatch.setattr(compose_key, "_look_later", compose_key._look)
    monkeypatch.setattr(compose_key.virtual_keyboard, "send",
                        lambda events, *a, **k: done.append(("pressed", events)) or True)

    def start(*a, **k):
        done.append("start")
        rs.state.is_recording = True
        return rs.state.current

    def stop(*a, **k):
        done.append("stop")
        rs.state.is_recording = False

    monkeypatch.setattr(recording, "start_recording", start)
    monkeypatch.setattr(pipeline, "stop_recording", stop)
    rs.state.is_recording = False
    send_countdown._pending = send_countdown._owed = None
    rs.state.hidden_key = None
    yield done
    rs.state.is_recording = False
    rs.state.hidden_key = None


class Keyboard:
    """A real keyboard as the hotkey loop sees it, with Right Ctrl down while
    *pressed(look)* says so; *looks* counts how often TuxTalk checked."""

    def __init__(self, pressed, code=ecodes.KEY_RIGHTCTRL):
        self.pressed, self.code, self.looks = pressed, code, 0

    def capabilities(self, verbose=False):
        return {ecodes.EV_KEY: [ecodes.KEY_A, ecodes.KEY_M, ecodes.KEY_Z]}

    def active_keys(self):
        self.looks += 1
        return [self.code] if self.pressed(self.looks) else []


def quick_time(sleep=lambda seconds: None):
    """modifier_hotkeys' or compose_key's clock with its waits passing at
    once (or recorded by *sleep*). Replacing their time.sleep instead would
    replace the real time.sleep for every thread of the test run."""
    return SimpleNamespace(monotonic=time.monotonic, sleep=sleep)


@pytest.fixture
def no_hotkeys_noted(monkeypatch):
    monkeypatch.setattr(noted_keys, "_noted", ([], frozenset()))
    monkeypatch.setattr(modifier_hotkeys, "time", quick_time())
    monkeypatch.setattr(compose_key, "time", quick_time())


class Grabbable(Keyboard):
    """A keyboard the hotkey loop can grab, as a hold recording does; with
    *grabs* False the grab fails (another program holds it)."""
    name = path = "keyboard"

    def __init__(self, pressed, code=ecodes.KEY_RIGHTCTRL, grabs=True):
        super().__init__(pressed, code)
        self.grabs = grabs

    def write(self, *event):
        pass

    def grab(self):
        if not self.grabs:
            raise OSError(16, "Device or resource busy")

    def ungrab(self):
        pass
