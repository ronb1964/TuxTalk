"""Tests for exclusive input-device grabbing.

TuxTalk takes an exclusive grab on the keyboard while recording, so the hotkey
doesn't leak into whatever app has focus. If a grab is ever taken and not
released, the user's keyboard stops working *system-wide* until TuxTalk exits.

These tests pin down the invariant that makes that impossible:

    no matter how recording ends, every grab is released.
"""

import logging
import time
import pytest
from evdev import InputDevice, ecodes

from conftest import KeyEvent
from tuxtalk.hotkeys import compose_key, noted_keys
from tuxtalk.service import send_countdown
from tuxtalk.hotkeys import hotkeys
from tuxtalk.service import tray_link
from tuxtalk.hotkeys import keyboard_grab
from tuxtalk.service import recording_state as rs
from tuxtalk.hotkeys import keyboard_devices
from tuxtalk.service import recording
from tuxtalk.sound import microphones
from tuxtalk.audio import mic_stream
from tuxtalk.service import pipeline


class FakeDevice:
    """Stands in for an evdev InputDevice.

    Records grab/ungrab calls so tests can assert on the real end state
    rather than on a mock's call log.
    """

    def __init__(self, name="Fake Keyboard", caps=None, fail_grab=False, fail_ungrab=False):
        self.name = name
        self.is_grabbed = False
        self._caps = caps if caps is not None else {ecodes.EV_KEY: [ecodes.KEY_A, ecodes.KEY_Z]}
        self._fail_grab = fail_grab
        self._fail_ungrab = fail_ungrab

    def grab(self):
        if self._fail_grab:
            raise OSError("device busy")
        self.is_grabbed = True

    def ungrab(self):
        if self._fail_ungrab:
            raise OSError("device gone")
        self.is_grabbed = False

    def capabilities(self, absinfo=True):
        return self._caps

    def close(self):
        self.closed = True


def keyboard(name="Keyboard"):
    return FakeDevice(name, {ecodes.EV_KEY: [ecodes.KEY_A, ecodes.KEY_M, ecodes.KEY_Z]})


def mouse(name="Logitech MX Master"):
    return FakeDevice(name, {
        ecodes.EV_KEY: [ecodes.BTN_LEFT, ecodes.BTN_RIGHT],
        ecodes.EV_REL: [ecodes.REL_X, ecodes.REL_Y],
    })


def touchpad(name="Synaptics Touchpad"):
    return FakeDevice(name, {
        ecodes.EV_KEY: [ecodes.BTN_TOUCH],
        ecodes.EV_ABS: [ecodes.ABS_X, ecodes.ABS_Y],
    })


def power_button(name="Power Button"):
    return FakeDevice(name, {ecodes.EV_KEY: [ecodes.KEY_POWER]})


@pytest.fixture(autouse=True)
def clean_grab_registry():
    """Every test starts and ends with no devices grabbed."""
    keyboard_grab.release_all()
    yield
    keyboard_grab.release_all()


@pytest.fixture
def quiet_recording(monkeypatch):
    """Silence the parts of start_recording that touch real hardware."""
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a, **k: None)
    monkeypatch.setattr(tray_link, "notify_recording_state", lambda *a, **k: None)
    monkeypatch.setattr(mic_stream, "input_samplerate", lambda idx, rate: 16000)
    monkeypatch.setattr(recording, "indicator", None)
    monkeypatch.setattr(recording, "_restart_requested", False)
    rs.state.is_recording = False
    yield
    rs.state.is_recording = False
    rs.state.current.stream = None


# --- releasing grabs -------------------------------------------------------

def test_release_all_grabs_releases_every_grabbed_device():
    devices = [keyboard("kb1"), keyboard("kb2"), keyboard("kb3")]
    keyboard_grab.grab_all_devices(devices)
    assert all(d.is_grabbed for d in devices)

    keyboard_grab.release_all()

    assert not any(d.is_grabbed for d in devices)


def test_release_all_grabs_is_idempotent():
    devices = [keyboard()]
    keyboard_grab.grab_all_devices(devices)

    keyboard_grab.release_all()
    keyboard_grab.release_all()  # must not raise

    assert not devices[0].is_grabbed


def test_release_continues_when_one_device_fails_to_ungrab():
    """A dead device must not strand the grabs on every other keyboard."""
    good_before = keyboard("before")
    broken = FakeDevice("unplugged", fail_ungrab=True)
    good_after = keyboard("after")
    keyboard_grab.grab_all_devices([good_before, broken, good_after])

    keyboard_grab.release_all()

    assert not good_before.is_grabbed
    assert not good_after.is_grabbed


def test_devices_that_fail_to_grab_are_not_tracked():
    ok = keyboard("ok")
    denied = FakeDevice("no permission", fail_grab=True)

    keyboard_grab.grab_all_devices([ok, denied])

    assert ok.is_grabbed
    assert denied not in keyboard_grab.grabbed_devices


def test_a_keyboard_a_remapper_holds_is_said_once_not_at_every_press(monkeypatch, caplog):
    """xremap holds the keyboards it reads for good (#69): the log said so
    at each press, about 25 times a second for a remapped held key."""
    monkeypatch.setattr(keyboard_grab, "_refused", {})
    held = FakeDevice("Digital Media Keyboard", fail_grab=True)
    with caplog.at_level(logging.INFO, logger="tuxtalk"):
        for _ in range(5):
            keyboard_grab.grab_all_devices([held])
            keyboard_grab.release_all()
    assert caplog.text.count("Could not grab Digital Media Keyboard") == 1

    held._fail_grab = False                 # the remapper stopped
    keyboard_grab.grab_all_devices([held])
    keyboard_grab.release_all()
    held._fail_grab = True                  # and started again: worth saying
    keyboard_grab.grab_all_devices([held])
    assert caplog.text.count("Could not grab Digital Media Keyboard") == 2


# --- a failed start must not lock the keyboard -----------------------------

def test_failed_recording_start_releases_the_keyboard(monkeypatch, quiet_recording):
    """The system-wide keyboard lockup.

    If the microphone can't be opened after the keyboard is grabbed, the grab
    must still be released — otherwise the user's keyboard is dead everywhere
    with no way to recover.
    """
    def boom(*args, **kwargs):
        raise Exception("PortAudioError: Error querying device 99")

    monkeypatch.setattr(recording.sd, "InputStream", boom)

    devices = [keyboard("kb"), keyboard("laptop-internal")]
    keyboard_grab.grab_all_devices(devices)

    started = recording.start_recording(beeps_on=False, notify_on=False, input_device_idx=99)

    assert started is None
    assert not any(d.is_grabbed for d in devices), "keyboard left grabbed after mic failure"


def test_a_microphone_stuck_in_the_audio_system_restarts_the_service_instead_of_freezing(
        monkeypatch, quiet_recording):
    """A stream given up on, its start or its close, may hold the audio
    system up: no other is opened, nothing else is started for the press
    (the model with Power Saving, asking the desktop for its default
    microphone with the keyboard grabbed), and the tray is asked once to
    restart the service."""
    opened, asked, notices, meanwhile = [], [], [], []
    monkeypatch.setattr(mic_stream, "stuck", lambda: True)
    monkeypatch.setattr(recording.sd, "InputStream", lambda *a, **k: opened.append(k))
    monkeypatch.setattr(recording.engine, "model", None)
    monkeypatch.setattr(recording.engine, "wake", lambda **k: meanwhile.append("wake"))
    monkeypatch.setattr(microphones, "follow_system_default",
                        lambda idx: meanwhile.append("default") or idx)
    monkeypatch.setattr(tray_link, "restart_service", lambda: asked.append("restart") or False)
    monkeypatch.setattr("tuxtalk.ui.notify.notify",
                        lambda title, body: notices.append((title, body)))
    devices = [keyboard()]
    keyboard_grab.grab_all_devices(devices)

    started = recording.start_recording(beeps_on=False, notify_on=False, input_device_idx=0)

    assert started is None
    assert opened == [] and meanwhile == []
    assert asked == ["restart"]
    assert notices == [("Audio system stopped answering", "Quit TuxTalk and start it again.")]
    assert not devices[0].is_grabbed
    assert rs.state.is_recording is False

    recording.start_recording(False, False, 0)
    assert asked == ["restart"]
    assert notices == [("Audio system stopped answering", "Quit TuxTalk and start it again.")]


def test_a_microphone_sending_no_sound_says_so_instead_of_freezing(monkeypatch,
                                                                quiet_recording):
    """The stream left to its start is closed by it, if it ever returns:
    closed here too, it would be freed under the start."""
    opened, seen, closed = [], [], []

    class SilentStream:
        def __init__(self, **kwargs):
            opened.append(kwargs)

    def never_answers(stream):
        raise mic_stream.NotAnswering("no audio within 3s")

    monkeypatch.setattr(recording.sd, "InputStream", SilentStream)
    monkeypatch.setattr(mic_stream, "start", never_answers)
    monkeypatch.setattr(mic_stream, "close", lambda stream: closed.append(stream) or True)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, msg: seen.append(title))
    devices = [keyboard()]
    keyboard_grab.grab_all_devices(devices)

    started = recording.start_recording(beeps_on=False, notify_on=False, input_device_idx=0)

    assert started is None
    assert len(opened) == 1 and closed == []
    assert seen == ["Microphone isn't answering"]
    assert not devices[0].is_grabbed
    assert rs.state.is_recording is False


def test_a_silent_microphone_on_retry_reports_the_timeout(monkeypatch, quiet_recording):
    attempts, notices = [], []

    def start(_stream):
        attempts.append(None)
        if len(attempts) == 1:
            raise recording.sd.PortAudioError("busy")
        raise mic_stream.NotAnswering("no audio within 3s")

    monkeypatch.setattr(recording.sd, "InputStream", lambda **_: object())
    monkeypatch.setattr(mic_stream, "start", start)
    monkeypatch.setattr(mic_stream, "close", lambda _stream: True)
    monkeypatch.setattr(microphones, "pick_input_device", lambda _mic: 0)
    monkeypatch.setattr("tuxtalk.ui.notify.notify",
                        lambda title, body: notices.append((title, body)))

    assert recording.start_recording(False, True, 0) is None
    assert len(attempts) == 2
    assert notices == [("Microphone isn't answering",
                        "It sends no sound. If it's plugged in, unplug it and plug it "
                        "back in.")]
    assert rs.state.is_recording is False


def test_a_failed_start_does_not_retry_while_its_close_is_stuck(monkeypatch, quiet_recording):
    attempts, asked, notices = [], [], []
    stuck = [False]

    class Stream:
        def __init__(self, **kwargs):
            attempts.append(kwargs)

        def start(self):
            raise OSError("microphone unavailable")

    def close(_stream):
        stuck[0] = True
        return False

    monkeypatch.setattr(recording.sd, "InputStream", Stream)
    monkeypatch.setattr(mic_stream, "close", close)
    monkeypatch.setattr(mic_stream, "stuck", lambda: stuck[0])
    monkeypatch.setattr(microphones, "pick_input_device", lambda _mic: 0)
    monkeypatch.setattr(tray_link, "restart_service", lambda: asked.append("restart") or True)
    monkeypatch.setattr("tuxtalk.ui.notify.notify",
                        lambda title, body: notices.append((title, body)))

    assert recording.start_recording(False, False, 0) is None
    assert len(attempts) == 1
    assert asked == ["restart"]
    assert notices == [("Audio system stopped answering",
                        "Restarting the dictation service. Try again in a moment.")]
    assert rs.state.is_recording is False


def test_a_microphone_stuck_again_after_it_cleared_asks_for_a_restart_again(
        monkeypatch, quiet_recording):
    """Without a tray the first request fails; once the stuck stream closes
    by itself and the next one sticks, the user is told again."""
    asked, stuck = [], [True]
    monkeypatch.setattr(mic_stream, "stuck", lambda: stuck[0])
    monkeypatch.setattr(recording.sd, "InputStream",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("busy")))
    monkeypatch.setattr(microphones, "pick_input_device", lambda _mic: 0)
    monkeypatch.setattr(tray_link, "restart_service", lambda: asked.append("restart") or False)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, body: None)

    recording.start_recording(False, False, 0)
    stuck[0] = False
    recording.start_recording(False, False, 0)
    stuck[0] = True
    recording.start_recording(False, False, 0)

    assert asked == ["restart", "restart"]


def test_failed_recording_start_clears_the_recording_flag(monkeypatch, quiet_recording):
    """A stuck is_recording flag makes every later press take the wrong branch."""
    monkeypatch.setattr(recording.sd, "InputStream", lambda *a, **k: (_ for _ in ()).throw(Exception("no mic")))

    recording.start_recording(beeps_on=False, notify_on=False, input_device_idx=0)

    assert rs.state.is_recording is False


def test_failed_recording_start_tells_the_user(monkeypatch, quiet_recording):
    """A silent failure leaves the user no way to recover, so they must be told."""
    monkeypatch.setattr(recording.sd, "InputStream", lambda *a, **k: (_ for _ in ()).throw(Exception("no mic")))
    seen = []
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, msg: seen.append((title, msg)))

    recording.start_recording(beeps_on=False, notify_on=True, input_device_idx=0)

    assert seen, "no notification shown when recording failed to start"
    assert "microphone" in " ".join(seen[0]).lower()


def test_the_dictation_stream_leaves_other_streams_their_own_settings(monkeypatch,
                                                                      quiet_recording):
    """The microphone's rate and one channel go to its own stream, not into
    sounddevice's defaults for every stream the process opens after it."""
    opened = []

    class FakeStream:
        def __init__(self, **kwargs):
            opened.append(kwargs)

        def start(self):
            pass

    monkeypatch.setattr(mic_stream, "input_samplerate", lambda idx, rate: 44100)
    monkeypatch.setattr(recording.sd, "InputStream", FakeStream)
    defaults = (recording.sd.default.channels, recording.sd.default.samplerate)
    assert recording.start_recording(beeps_on=False, notify_on=False, input_device_idx=0)
    assert opened[0]["samplerate"] == 44100 and opened[0]["channels"] == 1
    assert (recording.sd.default.channels, recording.sd.default.samplerate) == defaults


def test_successful_recording_start_reports_success(monkeypatch, quiet_recording):
    class FakeStream:
        def start(self):
            pass

    monkeypatch.setattr(recording.sd, "InputStream", lambda *a, **k: FakeStream())

    started = recording.start_recording(beeps_on=False, notify_on=False, input_device_idx=0)

    assert started is rs.state.current
    assert rs.state.is_recording is True


# --- device filtering ------------------------------------------------------

def test_pointer_devices_are_not_treated_as_keyboards():
    """Grabbing mice freezes the pointer for the whole recording."""
    assert keyboard_devices.is_keyboard_device(mouse()) is False
    assert keyboard_devices.is_keyboard_device(touchpad()) is False


def test_real_keyboards_are_recognised():
    assert keyboard_devices.is_keyboard_device(keyboard()) is True


def test_power_button_is_not_treated_as_a_keyboard():
    """It reports EV_KEY but has no letter keys — grabbing it kills the power button."""
    assert keyboard_devices.is_keyboard_device(power_button()) is False


def test_grab_filtering_leaves_the_mouse_alone():
    kb = keyboard()
    mx = mouse()

    keyboard_grab.grab_all_devices([d for d in (kb, mx) if keyboard_devices.is_keyboard_device(d)])

    assert kb.is_grabbed
    assert not mx.is_grabbed, "mouse was grabbed — pointer would freeze while recording"


# --- key-event handling: every path must end with the keyboard released ------

class FakeConfig:
    mic = None
    beeps = False
    notify = False
    smart_quotes = False
    language = None
    auto_space = True
    auto_period = True
    injection_mode = "type"
    mode = "hold"


HOLD = ecodes.KEY_F8
TOGGLE = ecodes.KEY_F9


@pytest.fixture
def key_env(monkeypatch):
    """Drive _handle_key_event without touching audio hardware."""
    started, stopped = [], []

    def fake_start(beeps_on, notify_on, input_device_idx, from_toggle=False, edit_mode=False,
                   held_send=False):
        rs.state.is_recording = True
        started.append(True)
        return rs.state.current

    def fake_stop(*args, **kwargs):
        rs.state.is_recording = False
        stopped.append(True)

    monkeypatch.setattr(recording, "start_recording", fake_start)
    monkeypatch.setattr(pipeline, "stop_recording", fake_stop)
    monkeypatch.setattr(recording, "cancel_recording", lambda *a, **k: setattr(rs.state, "is_recording", False))
    rs.state.is_recording = False
    yield started, stopped
    rs.state.is_recording = False


def press_hold(devices):
    hotkeys._handle_key_event(KeyEvent(HOLD, 1), HOLD, TOGGLE,
                          None, set(), devices, FakeConfig(), 0)


def test_holding_the_hotkey_grabs_only_keyboards(key_env):
    kb, mx = keyboard(), mouse()
    press_hold([kb, mx])

    assert kb.is_grabbed
    assert not mx.is_grabbed, "pointer would freeze for the whole recording"


def test_releasing_the_hotkey_releases_the_keyboard(key_env):
    kb = keyboard()
    press_hold([kb])
    assert kb.is_grabbed

    hotkeys._handle_key_event(KeyEvent(HOLD, 0), HOLD, TOGGLE,
                          None, set(), [kb], FakeConfig(), 0)

    assert not kb.is_grabbed


def test_toggle_key_pressed_while_holding_releases_the_keyboard(key_env):
    """The fat-finger lockup: brushing F9 mid-dictation must not strand the grab."""
    kb = keyboard()
    press_hold([kb])
    assert kb.is_grabbed

    hotkeys._handle_key_event(KeyEvent(TOGGLE, 1), HOLD, TOGGLE,
                          None, set(), [kb], FakeConfig(), 0)

    assert not rs.state.is_recording
    assert not kb.is_grabbed, "keyboard left grabbed after toggle stopped recording"


def test_escape_releases_the_keyboard(key_env):
    kb = keyboard()
    press_hold([kb])

    hotkeys._handle_key_event(KeyEvent(ecodes.KEY_ESC, 1), HOLD, TOGGLE,
                          None, set(), [kb], FakeConfig(), 0)

    assert not kb.is_grabbed


def test_escape_gives_the_keyboard_back_before_the_microphone_stops(key_env, monkeypatch):
    """Stopping the stream can take seconds with a slow sound server; the
    keyboard mustn't stay grabbed through that wait."""
    kb = keyboard()
    press_hold([kb])
    grabbed_while_cancelling = []
    real_cancel = recording.cancel_recording

    def slow_cancel(*a, **k):
        grabbed_while_cancelling.append(kb.is_grabbed)
        return real_cancel(*a, **k)
    monkeypatch.setattr(recording, "cancel_recording", slow_cancel)
    hotkeys._handle_key_event(KeyEvent(ecodes.KEY_ESC, 1), HOLD, TOGGLE,
                          None, set(), [kb], FakeConfig(), 0)
    assert grabbed_while_cancelling == [False]


def test_microphone_failure_during_hold_leaves_nothing_grabbed(monkeypatch, quiet_recording):
    """End to end: real start_recording, failing mic, keyboard must come back."""
    monkeypatch.setattr(recording.sd, "InputStream",
                        lambda *a, **k: (_ for _ in ()).throw(Exception("no mic")))
    kb = keyboard()

    press_hold([kb])

    assert not kb.is_grabbed, "SYSTEM-WIDE KEYBOARD LOCKUP"
    assert rs.state.is_recording is False


# --- stale microphone index -------------------------------------------------

def test_stale_microphone_index_is_re_resolved_and_retried(monkeypatch, quiet_recording):
    """The mic is stored as a device *number*, resolved once at startup. Unplug a
    USB device and the numbers shift, so the stored one points at nothing.
    Rather than failing, re-resolve it by name and try once more.
    """
    class FakeStream:
        def start(self):
            pass

    tried = []

    def fake_input_stream(*args, **kwargs):
        device = kwargs.get("device")
        tried.append(device)
        if device == 99:
            raise Exception("PortAudioError: Error querying device 99")
        return FakeStream()

    monkeypatch.setattr(recording.sd, "InputStream", fake_input_stream)
    monkeypatch.setattr(microphones, "pick_input_device", lambda mic: 3)
    monkeypatch.setattr(recording, "load_config", lambda: FakeConfig())

    kb = keyboard()
    keyboard_grab.grab_all_devices([kb])

    started = recording.start_recording(beeps_on=False, notify_on=False, input_device_idx=99)

    assert started is rs.state.current
    assert tried == [99, 3], "stale index was not re-resolved"
    assert rs.state.is_recording is True


def test_keyboard_is_released_when_even_the_re_resolved_mic_fails(monkeypatch, quiet_recording):
    monkeypatch.setattr(recording.sd, "InputStream",
                        lambda *a, **k: (_ for _ in ()).throw(Exception("no mic anywhere")))
    monkeypatch.setattr(microphones, "pick_input_device", lambda mic: 3)
    monkeypatch.setattr(recording, "load_config", lambda: FakeConfig())

    kb = keyboard()
    keyboard_grab.grab_all_devices([kb])

    started = recording.start_recording(beeps_on=False, notify_on=False, input_device_idx=99)

    assert started is None
    assert not kb.is_grabbed


# --- safety net -------------------------------------------------------------

def test_grabs_held_while_not_recording_are_released():
    """Backstop for any future path that forgets to release.

    Holding an exclusive grab while not recording has no legitimate meaning, so
    the event loop treats it as a bug and recovers instead of leaving the user
    with a dead keyboard.
    """
    kb = keyboard()
    keyboard_grab.grab_all_devices([kb])
    rs.state.is_recording = False

    recovered = keyboard_grab.release_if_not_recording()

    assert recovered is True
    assert not kb.is_grabbed


def test_grabs_held_while_recording_are_left_alone():
    kb = keyboard()
    keyboard_grab.grab_all_devices([kb])
    rs.state.is_recording = True
    try:
        recovered = keyboard_grab.release_if_not_recording()
    finally:
        rs.state.is_recording = False

    assert recovered is False
    assert kb.is_grabbed, "released the keyboard mid-recording"


def test_keyboard_declaring_the_pointer_event_type_is_still_a_keyboard():
    """A Logitech K800, modelled from its real capabilities.

    Unifying receivers advertise a superset HID descriptor, so this keyboard
    declares the EV_REL *type* while exposing no actual REL_X axis. Rejecting
    on the event type alone would throw out a real keyboard and let the
    hotkey leak into whatever app has focus.
    """
    k800 = FakeDevice("Logitech K800", {
        ecodes.EV_KEY: sorted(keyboard_devices.LETTER_KEYS) + [ecodes.KEY_F8],
        ecodes.EV_REL: [],
        ecodes.EV_ABS: [],
    })

    assert keyboard_devices.is_keyboard_device(k800) is True
    assert keyboard_devices.is_keyboard_and_mouse(k800) is False


def _mx_keys():
    """A Logitech MX Keys on a Unifying receiver, from a user's
    /proc/bus/input/devices (issue #26): the receiver gives the keyboard a
    mouse's motion, wheels and buttons."""
    return FakeDevice("Logitech MX Keys", {
        ecodes.EV_KEY: sorted(keyboard_devices.LETTER_KEYS)
        + [ecodes.KEY_F8, ecodes.KEY_F9, ecodes.BTN_LEFT, ecodes.BTN_RIGHT],
        ecodes.EV_REL: [ecodes.REL_X, ecodes.REL_Y, ecodes.REL_HWHEEL, ecodes.REL_WHEEL]})


def test_a_keyboard_a_logitech_receiver_makes_a_mouse_too_is_read():
    """Left out as a mouse, an MX Keys's F8 never started a dictation
    (issue #26)."""
    assert keyboard_devices.is_keyboard_device(_mx_keys()) is True
    assert keyboard_devices.is_keyboard_and_mouse(_mx_keys()) is True


def test_a_logitech_mouse_claiming_letter_keys_is_read_but_never_grabbed():
    """MX Master, MX Ergo and MX Vertical claim all the letter and F-keys,
    just as an MX Keys claims a mouse's motion: no test tells them apart.
    Grabbed for a recording, a mouse would freeze that long."""
    mx = _HeldKeyboard("Logitech MX Master", {
        ecodes.EV_KEY: sorted(keyboard_devices.LETTER_KEYS) + [ecodes.KEY_F8, ecodes.BTN_LEFT, ecodes.BTN_RIGHT],
        ecodes.EV_REL: [ecodes.REL_X, ecodes.REL_Y],
    }, "/dev/input/event7", held=[])
    real = _HeldKeyboard("USB Keyboard", keyboard()._caps, "/dev/input/event3")
    assert keyboard_devices.is_keyboard_device(mx) is True
    try:
        keyboard_grab.grab_keyboards_hiding([real, mx], {ecodes.KEY_F8})
        assert real.is_grabbed and not mx.is_grabbed and mx.written == []
    finally:
        keyboard_grab.release_all()
        keyboard_grab._injected_pending.clear()


def test_the_mouse_motion_of_a_keyboard_and_mouse_is_kept_from_the_reader(monkeypatch):
    """A Logitech mouse is read now: every movement would wake the
    dictation service. Only a keyboard that's also a mouse is masked."""
    masked = []
    monkeypatch.setattr(keyboard_devices, "mask_to_keys", masked.append)
    devices = {"/dev/input/event5": _mx_keys(), "/dev/input/event3": keyboard()}
    for path, dev in devices.items():
        dev.path, dev.fd = path, int(path[-1])
    keyboard_devices.open_new_keyboards([], lambda: list(devices), devices.__getitem__)
    assert masked == [5]


def test_a_scan_asks_each_device_what_it_reports_once(monkeypatch):
    """Every few seconds a scan opens every node under /dev/input: asking a
    keyboard twice whether it's a mouse too doubled that work."""
    monkeypatch.setattr(keyboard_devices, "mask_to_keys", lambda fd: None)
    asked = []
    devices = {"/dev/input/event5": _mx_keys(), "/dev/input/event3": keyboard(),
               "/dev/input/event4": mouse()}
    for path, dev in devices.items():
        dev.path, dev.fd = path, int(path[-1])
        answer = dev.capabilities
        dev.capabilities = lambda absinfo=True, path=path, answer=answer: (
            asked.append(path) or answer())
    keyboard_devices.open_new_keyboards([], lambda: list(devices), devices.__getitem__)
    assert sorted(asked) == sorted(devices)


def test_the_apps_own_virtual_keyboard_is_not_grabbed():
    """TuxTalk types on it: grabbed while recording (Type at pause), what it
    types would never reach the app."""
    from tuxtalk.output import virtual_keyboard
    ours = FakeDevice(virtual_keyboard.NAME, virtual_keyboard._capabilities())

    assert keyboard_devices.is_keyboard_device(ours) is False


def _kanata():
    """kanata's virtual keyboard, from its source (src/oskbd/linux.rs): every
    key code below 560 and mouse motion, so mouse keys pass through too."""
    return FakeDevice("kanata", {ecodes.EV_KEY: list(range(560)),
                                 ecodes.EV_REL: [ecodes.REL_X, ecodes.REL_Y, ecodes.REL_WHEEL]})


def test_a_key_remappers_virtual_keyboard_is_read():
    """kanata takes the real keyboards and passes every key on through its
    own, shaped like a mouse too: skipped, TuxTalk heard no key at all with
    it running (issue #23)."""
    assert keyboard_devices.is_keyboard_device(_kanata()) is True
    assert keyboard_devices.is_keyboard_and_mouse(_kanata()) is True


def test_a_plain_keyboard_is_no_keyboard_and_mouse():
    assert keyboard_devices.is_keyboard_and_mouse(keyboard("keyd virtual keyboard")) is False


class _HeldKeyboard(FakeDevice):
    """A keyboard holding *held* (F8), recording what's written into it."""

    def __init__(self, name, caps, path, held=(ecodes.KEY_F8,)):
        super().__init__(name, caps)
        self.path, self.written, self.held = path, [], list(held)

    def active_keys(self):
        return self.held

    def write(self, etype, code, value):
        self.written.append((code, value))

    def syn(self):
        pass


def test_a_dictation_asks_each_keyboard_what_it_reports_once():
    """Each dictation's grab asked every keyboard twice: once whether it's
    a keyboard, again whether it's a mouse too."""
    asked = []
    real = _HeldKeyboard("USB Keyboard", keyboard()._caps, "/dev/input/event3")
    mx = _HeldKeyboard("MX Keys", _mx_keys()._caps, "/dev/input/event5", held=[])
    for dev in (real, mx):
        answer = dev.capabilities
        dev.capabilities = lambda absinfo=True, dev=dev, answer=answer: (
            asked.append(dev.path) or answer())
    try:
        keyboard_grab.grab_keyboards_hiding([real, mx], {ecodes.KEY_F8})
    finally:
        keyboard_grab.release_all()
        keyboard_grab._injected_pending.clear()
    assert sorted(asked) == ["/dev/input/event3", "/dev/input/event5"]


def test_a_key_remappers_keyboard_is_never_grabbed_or_written_to():
    """Held during a recording, kanata's keyboard would freeze the mouse
    and swallow what TuxTalk types meanwhile (Type at pause, typing while
    the key is held): kanata passes TuxTalk's own typing through it too."""
    real = _HeldKeyboard("USB Keyboard", keyboard()._caps, "/dev/input/event3")
    kanata = _HeldKeyboard("kanata", _kanata()._caps, "/dev/input/event18")
    try:
        keyboard_grab.grab_keyboards_hiding([real, kanata], {ecodes.KEY_F8})
        assert real.is_grabbed and real.written
        assert not kanata.is_grabbed and kanata.written == []
    finally:
        keyboard_grab.release_all()
        keyboard_grab._injected_pending.clear()


@pytest.mark.parametrize("real_keyboard", [False, True])
def test_a_right_ctrl_held_through_a_remapper_is_never_called_hidden(real_keyboard):
    """kanata's keyboard isn't grabbed, so the desktop sees its Right Ctrl
    down: typing must wait for it, or the dictation turns into Ctrl
    shortcuts (Ctrl+W closes the tab). Also with another keyboard grabbed."""
    kanata = _HeldKeyboard("kanata", _kanata()._caps, "/dev/input/event18",
                           held=[ecodes.KEY_RIGHTCTRL])
    real = _HeldKeyboard("USB Keyboard", keyboard()._caps, "/dev/input/event3", held=[])
    devices = [real, kanata] if real_keyboard else [kanata]
    try:
        keyboard_grab.grab_keyboards_hiding(devices, {ecodes.KEY_RIGHTCTRL})
        assert real.is_grabbed is real_keyboard
        assert ecodes.KEY_RIGHTCTRL not in noted_keys.hidden_now()
    finally:
        keyboard_grab.release_all()
        keyboard_grab._injected_pending.clear()


# --- the Voice Commands hotkey is a grab path too ---------------------------

def _press_voice_combo(devices, monkeypatch, dbus=None):
    """Press the Ctrl+Alt+V style combo (no modifiers required, for brevity)."""
    monkeypatch.setattr(tray_link, "show_voice_commands", dbus or (lambda: None))
    hotkeys._handle_key_event(KeyEvent(ecodes.KEY_V, 1), HOLD, TOGGLE,
                          (set(), ecodes.KEY_V), set(), devices, FakeConfig(), 0)


def test_voice_commands_hotkey_does_not_grab_the_mouse(key_env, monkeypatch):
    """Like the recording path, this branch grabs keyboards only. The grab is
    held across the call to the tray, so that is when a grabbed pointer would
    freeze — check the state *during* the call, not after it."""
    kb, mx = keyboard(), mouse()
    during = {}

    _press_voice_combo([kb, mx], monkeypatch,
                       dbus=lambda: during.update(mouse=mx.is_grabbed,
                                                  keyboard=kb.is_grabbed))

    assert during["mouse"] is False, "pointer was frozen while the tray was called"


def test_voice_commands_grabs_are_visible_to_the_recovery_backstop(key_env,
                                                                   monkeypatch):
    """The grabs go in the shared registry, so keyboard_grab.release_all() and the
    stranded-grab backstop can see and recover them."""
    kb = keyboard()
    during = {}

    _press_voice_combo([kb], monkeypatch,
                       dbus=lambda: during.update(tracked=list(keyboard_grab.grabbed_devices)))

    assert kb in during["tracked"], "grab was invisible to the recovery paths"


def test_voice_commands_hotkey_leaves_nothing_grabbed(key_env, monkeypatch):
    kb, mx = keyboard(), mouse()
    _press_voice_combo([kb, mx], monkeypatch)

    assert not kb.is_grabbed
    assert not mx.is_grabbed
    assert keyboard_grab.grabbed_devices == []


def test_voice_commands_grabs_are_released_even_if_the_tray_call_fails(key_env,
                                                                       monkeypatch):
    """An exception between grab and ungrab must not strand the grabs.

    The exception itself is allowed to propagate — the event loop logs it
    with a traceback (app.py) rather than swallowing it silently. What must
    never happen is the keyboard staying grabbed on the way out.
    """
    kb = keyboard()

    def boom():
        raise RuntimeError("tray is not responding")

    with pytest.raises(RuntimeError):
        _press_voice_combo([kb], monkeypatch, dbus=boom)

    assert not kb.is_grabbed, "keyboard left grabbed after the tray call failed"
    assert keyboard_grab.grabbed_devices == []


# --- no unbounded blocking while the keyboard is grabbed --------------------

class RecordingBus:
    """Stands in for the session bus, recording each call to the tray."""

    def __init__(self):
        self.calls = []

    def call_blocking(self, name, path, interface, method, signature, args, **kwargs):
        self.calls.append((method, kwargs))


@pytest.fixture
def tray_proxy(monkeypatch):
    from tuxtalk import dbus_calls
    bus = RecordingBus()
    monkeypatch.setattr(dbus_calls, "session", lambda: bus)
    return bus


def test_recording_state_notification_is_time_bounded(tray_proxy):
    """tray_link.notify_recording_state runs inside start_recording — after every
    keyboard has been exclusively grabbed. dbus-python's default reply
    timeout is 25s, and building the proxy adds a 25s introspect on top, so
    an unresponsive tray could freeze every keyboard system-wide for ~50
    seconds. Nothing on that path may block without a bound.
    """
    tray_link.notify_recording_state(True)

    assert tray_proxy.calls, "no D-Bus call was made"
    _, kwargs = tray_proxy.calls[0]
    assert "timeout" in kwargs, "unbounded call while the keyboard is grabbed"
    assert kwargs["timeout"] <= 5


def test_voice_commands_notification_is_time_bounded(tray_proxy):
    """Same path, but this one also holds the grab across the call."""
    tray_link.show_voice_commands()

    assert tray_proxy.calls
    _, kwargs = tray_proxy.calls[0]
    assert "timeout" in kwargs
    assert kwargs["timeout"] <= 5


def test_hotkey_press_notification_is_time_bounded(tray_proxy):
    tray_link.notify_hotkey_pressed("hold")

    assert tray_proxy.calls
    _, kwargs = tray_proxy.calls[0]
    assert "timeout" in kwargs
    assert kwargs["timeout"] <= 5


# --- a device dying mid-hold must not strand the grab -----------------------

def test_dropping_a_device_mid_hold_ends_the_recording(key_env):
    """The hold hotkey's key-up can only arrive from the device it was
    pressed on. If that device dies — a Unifying receiver blip, a USB reset,
    a resume from suspend — the release event is unreachable and
    state.is_recording stays True forever.

    That is not a cosmetic leak: keyboard_grab.release_if_not_recording() is gated
    on `not is_recording`, so the backstop is disabled and every OTHER
    keyboard stays exclusively grabbed indefinitely. The auto-timeout is
    gated the same way, so the process never exits either.
    """
    started, stopped = key_env
    kb1, kb2 = keyboard("dies"), keyboard("survives")
    devices = [kb1, kb2]
    press_hold(devices)
    assert rs.state.is_recording

    hotkeys._drop_dead_devices([kb1], devices, FakeConfig())

    assert rs.state.is_recording is False, "recording could never be ended"
    assert stopped, "stop_recording was not called"
    assert kb1 not in devices
    assert kb2 in devices


def test_dropping_a_device_releases_every_other_keyboard(key_env):
    kb1, kb2 = keyboard("dies"), keyboard("survives")
    devices = [kb1, kb2]
    press_hold(devices)
    assert kb2.is_grabbed

    hotkeys._drop_dead_devices([kb1], devices, FakeConfig())

    assert not kb2.is_grabbed, "other keyboards left grabbed — user cannot type"
    assert keyboard_grab.grabbed_devices == []


def test_dropping_a_device_while_idle_just_removes_it(key_env):
    """No recording in progress: drop the handle and carry on quietly."""
    started, stopped = key_env
    kb1, kb2 = keyboard("dies"), keyboard("survives")
    devices = [kb1, kb2]

    hotkeys._drop_dead_devices([kb1], devices, FakeConfig())

    assert devices == [kb2]
    assert not stopped, "stopped a recording that was never running"


class ToggleModeConfig(FakeConfig):
    mode = "toggle"


def test_dropping_a_device_mid_hold_ends_the_recording_in_toggle_mode(key_env):
    """The hold key records whatever the mode setting says (old configs still
    carry mode = "toggle"), so the recovery must not depend on it saying
    "hold", or the other keyboards stay grabbed."""
    started, stopped = key_env
    kb1, kb2 = keyboard("dies"), keyboard("survives")
    devices = [kb1, kb2]
    hotkeys._handle_key_event(KeyEvent(HOLD, 1), HOLD, TOGGLE,
                          None, set(), devices, ToggleModeConfig(), 0)
    assert rs.state.is_recording and kb2.is_grabbed

    hotkeys._drop_dead_devices([kb1], devices, ToggleModeConfig())

    assert rs.state.is_recording is False
    assert stopped
    assert not kb2.is_grabbed, "other keyboards left grabbed — user cannot type"


def test_a_toggle_recording_survives_an_unrelated_keyboard_dropping_out(key_env):
    """A tap-to-toggle recording holds no grab, and any keyboard can stop it,
    so a keyboard blip must not end someone's hands-free dictation."""
    started, stopped = key_env
    kb1, kb2 = keyboard("dies"), keyboard("survives")
    devices = [kb1, kb2]
    hotkeys._handle_key_event(KeyEvent(TOGGLE, 1), HOLD, TOGGLE,
                          None, set(), devices, FakeConfig(), 0)
    assert rs.state.is_recording

    hotkeys._drop_dead_devices([kb1], devices, FakeConfig())

    assert rs.state.is_recording is True
    assert not stopped
    assert devices == [kb2]


# --- devices that come back must be picked up again -------------------------

def test_a_device_that_returns_is_monitored_again(monkeypatch):
    """A wireless receiver blip or a USB reset drops the keyboard from the
    poll list, so devices are enumerated again; otherwise the hotkey silently
    stops working until TuxTalk is restarted."""
    kb = keyboard("reconnected")
    monkeypatch.setattr(hotkeys, "list_devices", lambda: ["/dev/input/event3"])
    monkeypatch.setattr(hotkeys, "InputDevice", lambda p: kb)

    devices = []
    added = hotkeys._rediscover_devices(devices)

    assert added == 1
    assert kb in devices


def test_rediscovery_does_not_duplicate_devices_already_watched(monkeypatch):
    existing = keyboard("already here")
    existing.path = "/dev/input/event3"
    monkeypatch.setattr(hotkeys, "list_devices", lambda: ["/dev/input/event3"])
    monkeypatch.setattr(hotkeys, "InputDevice", lambda p: keyboard("duplicate"))

    devices = [existing]
    added = hotkeys._rediscover_devices(devices)

    assert added == 0
    assert devices == [existing]


def test_rediscovery_ignores_non_keyboards(monkeypatch):
    mx = mouse()
    mx.path = "/dev/input/event9"
    monkeypatch.setattr(hotkeys, "list_devices", lambda: ["/dev/input/event9"])
    monkeypatch.setattr(hotkeys, "InputDevice", lambda p: mx)

    devices = []

    assert hotkeys._rediscover_devices(devices) == 0
    assert devices == []
    assert getattr(mx, "closed", False), "a rejected device was left open"


def test_a_keyboard_unplugged_while_the_nodes_are_listed_keeps_the_hotkeys_going(monkeypatch):
    """evdev's list_devices() checks a node exists, then stats it: an unplug
    in between raises there, inside the hotkey loop. That scan finds nothing;
    the next one tries again."""
    def unplugged_mid_listing():
        raise FileNotFoundError("/dev/input/event7")
    monkeypatch.setattr(hotkeys, "list_devices", unplugged_mid_listing)
    devices = []
    assert hotkeys._rediscover_devices(devices) == 0
    assert devices == []


def test_rediscovery_survives_an_unreadable_device(monkeypatch):
    """Permission denied on one node must not stop the others being found."""
    good = keyboard("good")
    good.path = "/dev/input/event4"

    def make(path):
        if path == "/dev/input/event3":
            raise OSError("permission denied")
        return good

    monkeypatch.setattr(hotkeys, "list_devices", lambda: ["/dev/input/event3", "/dev/input/event4"])
    monkeypatch.setattr(hotkeys, "InputDevice", make)

    devices = []

    assert hotkeys._rediscover_devices(devices) == 1
    assert good in devices


def test_a_device_whose_name_isnt_utf8_doesnt_end_the_hotkey_loop(monkeypatch):
    """evdev decodes a device's name strictly: a Bluetooth device with a
    Latin-1 name raised out of the rescan, which ended the hotkeys."""
    good = keyboard("good")
    good.path = "/dev/input/event4"

    def make(path):
        if path == "/dev/input/event3":
            raise UnicodeDecodeError("utf-8", b"Clavier \xe9", 8, 9, "invalid byte")
        return good

    monkeypatch.setattr(hotkeys, "list_devices", lambda: ["/dev/input/event3", "/dev/input/event4"])
    monkeypatch.setattr(hotkeys, "InputDevice", make)
    devices = []
    assert hotkeys._rediscover_devices(devices) == 1
    assert devices == [good]


def test_the_voice_commands_combo_mid_hold_keeps_the_recordings_grab(key_env, monkeypatch):
    """The combo's brief grab must not end by releasing the hold recording's
    grab too, or the rest of that dictation's keys reach the app."""
    monkeypatch.setattr(tray_link, "show_voice_commands", lambda: None)
    kb = keyboard()
    press_hold([kb])
    assert kb.is_grabbed

    combo = (set(), ecodes.KEY_H)
    hotkeys._handle_key_event(KeyEvent(ecodes.KEY_H, 1), HOLD, TOGGLE,
                          combo, set(), [kb], FakeConfig(), 0)

    assert rs.state.is_recording
    assert kb.is_grabbed, "the hold recording lost its keyboard grab"


def test_a_toggle_tap_during_a_send_countdown_only_holds_it(key_env, monkeypatch):
    """Tap F9 while "Send each dictation automatically" counts down: the send
    is held and no recording starts (Ron, 2026-10-18)."""
    started, _ = key_env
    held = []
    monkeypatch.setattr(send_countdown, "hold", lambda announce: held.append(announce) or True)
    hotkeys._handle_key_event(KeyEvent(TOGGLE, 1), HOLD, TOGGLE,
                          None, set(), [keyboard()], FakeConfig(), 0)
    assert held == [True]
    assert started == []


def test_a_toggle_tap_with_nothing_counting_down_starts_recording(key_env, monkeypatch):
    started, _ = key_env
    monkeypatch.setattr(send_countdown, "hold", lambda announce: False)
    hotkeys._handle_key_event(KeyEvent(TOGGLE, 1), HOLD, TOGGLE,
                          None, set(), [keyboard()], FakeConfig(), 0)
    assert len(started) == 1


def test_a_microphone_that_never_stops_cannot_freeze_the_service(monkeypatch):
    """Ron, 2026-10-18: the stream vanished from PipeWire and stop() waited
    forever, leaving the indicator up and every hotkey dead."""
    import threading as _t
    release = _t.Event()

    class StuckStream:
        def stop(self, ignore_errors=True):
            release.wait(5)

        def close(self, ignore_errors=True):
            pass

    monkeypatch.setattr(mic_stream, "STOP_TIMEOUT_S", 0.1)
    monkeypatch.setattr(mic_stream, "_closing", set())
    stream = StuckStream()
    rs.state.current.stream = stream
    started = time.monotonic()
    recording.stop_stream_safely(rs.state.current)
    assert time.monotonic() - started < 1.0
    assert rs.state.current.stream is None
    assert mic_stream._closing == {stream}
    release.set()


def test_a_normal_stop_closes_the_stream(monkeypatch):
    calls = []

    class Stream:
        def stop(self, ignore_errors=True):
            calls.append("stop")

        def close(self, ignore_errors=True):
            calls.append("close")

    monkeypatch.setattr(mic_stream, "_closing", set())
    rs.state.current.stream = Stream()
    recording.stop_stream_safely(rs.state.current)
    assert calls == ["stop", "close"] and mic_stream._closing == set()


def test_falling_back_to_another_mic_says_so(monkeypatch, quiet_recording):
    """Ron, 2026-10-18: the USB headset stopped answering and TuxTalk quietly
    recorded from the motherboard input instead."""
    class FakeStream:
        def start(self):
            pass

    def fake_input_stream(*args, **kwargs):
        if kwargs.get("device") == 14:
            raise Exception("Unanticipated host error")
        return FakeStream()

    names = {14: "Sennheiser Profile Mono", 8: "HD-Audio Generic: ALC897 Analog"}
    notices = []
    monkeypatch.setattr(recording.sd, "InputStream", fake_input_stream)
    monkeypatch.setattr(recording.sd, "query_devices", lambda idx: {"name": names[idx]})
    monkeypatch.setattr(microphones, "pick_input_device", lambda mic: 8)
    monkeypatch.setattr(recording, "load_config", lambda: FakeConfig())
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, text: notices.append(text))

    assert recording.start_recording(beeps_on=False, notify_on=False,
                                     input_device_idx=14) is not None
    assert len(notices) == 1
    assert notices[0].startswith("Sennheiser Profile Mono didn't respond, so TuxTalk is recording "
                                 "from HD-Audio Generic: ALC897 Analog instead.")
    keyboard_grab.release_all()


def test_reopening_the_same_mic_says_nothing(monkeypatch, quiet_recording):
    class FakeStream:
        def start(self):
            pass

    tries = []

    def fake_input_stream(*args, **kwargs):
        tries.append(kwargs.get("device"))
        if len(tries) == 1:
            raise Exception("busy for a moment")
        return FakeStream()

    notices = []
    monkeypatch.setattr(recording.sd, "InputStream", fake_input_stream)
    monkeypatch.setattr(microphones, "pick_input_device", lambda mic: 14)
    monkeypatch.setattr(recording, "load_config", lambda: FakeConfig())
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, text: notices.append(text))

    assert recording.start_recording(beeps_on=False, notify_on=False,
                                     input_device_idx=14) is not None
    assert notices == []
    keyboard_grab.release_all()


@pytest.mark.parametrize("through_kanata", [False, True])
def test_only_a_compose_key_caught_down_on_a_real_keyboard_is_ours_to_end(monkeypatch,
                                                                          through_kanata):
    """Pop!_OS makes Right Ctrl Compose. Held on a real keyboard, the grab
    hides it and TuxTalk ends the compose its press began; through kanata it
    can't, since kanata would hand Compose pressed again back as the key."""
    press = compose_key._ComposePress(1, ecodes.KEY_RIGHTCTRL, False)
    monkeypatch.setattr(compose_key, "_compose", press)
    if through_kanata:
        board = _HeldKeyboard("kanata", _kanata()._caps, "/dev/input/event18",
                              held=[ecodes.KEY_RIGHTCTRL])
    else:
        board = _HeldKeyboard("USB Keyboard", keyboard()._caps, "/dev/input/event3",
                              held=[ecodes.KEY_RIGHTCTRL])
    try:
        keyboard_grab.grab_keyboards_hiding([board], {ecodes.KEY_RIGHTCTRL})
        assert press.hidden is not through_kanata
    finally:
        keyboard_grab.release_all()
        keyboard_grab._injected_pending.clear()


def test_waiting_for_keys_up_isnt_stretched_by_the_clock_set_back(monkeypatch):
    """The wait for released keys used the wall clock: a time sync setting
    it back an hour mid-wait kept voice editing waiting an hour."""
    from types import SimpleNamespace
    now = {"monotonic": 0.0, "wall": 1000.0}

    def sleep(seconds):
        now["monotonic"] += seconds
        now["wall"] -= 3600         # set back at every look
        # Failing, not hanging, when the wait goes by the wall clock again.
        assert now["monotonic"] < 10, "still waiting after the clock was set back"
    monkeypatch.setattr(keyboard_grab, "time", SimpleNamespace(
        monotonic=lambda: now["monotonic"], time=lambda: now["wall"], sleep=sleep))
    monkeypatch.setattr(keyboard_devices, "is_keyboard_device", lambda d: True)
    monkeypatch.setattr(keyboard_grab, "keys_down", lambda keyboards: {ecodes.KEY_F8})
    assert keyboard_grab.wait_for_keys_up([object()], [ecodes.KEY_F8], 0.1) is False
    assert now["monotonic"] < 0.2


class _EvdevKeyboard(InputDevice):
    """An evdev keyboard whose ungrab turns Num Lock's light off, as the
    text console's keyboard code does when a grab ends."""

    def __init__(self, lit):
        self.name, self.lit, self.written = "Keyboard", set(lit), []

    def ungrab(self):
        self.lit.discard(ecodes.LED_NUML)

    def leds(self, verbose=False):
        return sorted(self.lit)

    def set_led(self, code, value):
        self.written.append((code, value))
        (self.lit.add if value else self.lit.discard)(code)

    def __del__(self):
        pass


def test_letting_go_of_a_keyboard_keeps_its_lock_lights(monkeypatch):
    """Without the hotkey helper, every hold turned Num Lock off (issue #34)."""
    keyboard = _EvdevKeyboard({ecodes.LED_NUML, ecodes.LED_CAPSL})
    monkeypatch.setattr(keyboard_grab, "grabbed_devices", [keyboard])
    keyboard_grab.release_all()
    assert keyboard.lit == {ecodes.LED_NUML, ecodes.LED_CAPSL}
    assert keyboard.written == [(ecodes.LED_NUML, 1)]
