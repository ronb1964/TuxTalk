"""The hotkey test window as its tests run it (test_hotkey_test_unreadable_keyboard,
test_more_hotkey_choices): evdev keyboards, gamepads and mice on pipes, and the
real dialog shown with the dictation service and GNOME's keybindings stubbed."""
import os
import time
from types import SimpleNamespace

import evdev
from gi.repository import Gdk, Gtk

from tuxtalk import config, service_launcher
from tuxtalk.hotkeys import uinput_helper
from tuxtalk.shortcuts import gnome_keybindings
from tuxtalk.hotkeys import hotkey_test_dialog as hkd

EV_KEY = 1
KEYBOARD_KEYS = [30, 48, 46, 32, 66]        # KEY_A, KEY_B, KEY_C, KEY_D, KEY_F8
GAMEPAD_KEYS = [0x130, 0x131, 0x133, 0x134]  # BTN_SOUTH, BTN_EAST, BTN_NORTH, BTN_WEST


class FakeDevice:
    """An evdev device on a pipe: select() fires only while it holds *events*."""

    def __init__(self, path, kind="keyboard", events=()):
        self.path, self.name = path, path
        self._caps = {"keyboard": {EV_KEY: KEYBOARD_KEYS},
                      "gamepad": {EV_KEY: GAMEPAD_KEYS, 3: [0, 1]},
                      "mouse": {2: [0]}}[kind]
        self._r, self._w = os.pipe()
        self._events = list(events)
        self._gone = False
        if self._events:
            os.write(self._w, b"x")

    def unplug(self):
        """Gone: select() fires and the read fails, as evdev's does."""
        self._gone = True
        os.write(self._w, b"x")

    def capabilities(self):
        return self._caps

    def fileno(self):
        return self._r

    def read(self):
        if self._gone:
            raise OSError(19, "No such device")
        if not self._events:
            raise BlockingIOError
        os.read(self._r, 1)
        events, self._events = self._events, []
        yield from events

    def close(self):
        for fd in (self._r, self._w):
            try:
                os.close(fd)
            except OSError:
                pass


def input_device(denied=(), queued=None):
    """evdev's InputDevice for the fake nodes: *denied* paths can't be
    opened, and *queued* maps a path to the events its keyboard holds."""
    def make(path):
        if path in denied:
            raise PermissionError(path)
        return FakeDevice(path, kind=path.rpartition("/")[2] if path.endswith(
            ("gamepad", "mouse")) else "keyboard", events=(queued or {}).get(path, ()))
    return make


def run_dialog(monkeypatch, evdev_paths, during, denied=(), hotkeys=("F8", "F9"),
               queued=None):
    """Run the real dialog, with the dictation service and GNOME's
    keybindings stubbed, and call *during(dialog)* while it is up. *hotkeys*
    are the (hold, toggle) keys it starts with, in place of the saved ones;
    *queued* as for input_device."""
    monkeypatch.setattr(config, "load_config",
                        lambda: SimpleNamespace(hotkey=hotkeys[0], toggle_hotkey=hotkeys[1]))
    monkeypatch.setattr(gnome_keybindings, "disable_for_hotkey_test", lambda: None)
    monkeypatch.setattr(gnome_keybindings, "restore", lambda saved: None)
    monkeypatch.setattr(service_launcher, "stop_dictation_service", lambda force=False: None)
    monkeypatch.setattr(service_launcher, "find_service_pids", lambda: [])
    # The dialog's own time only: time.sleep itself is every thread's.
    monkeypatch.setattr(hkd, "time", SimpleNamespace(monotonic=time.monotonic, sleep=lambda s: None))
    monkeypatch.setattr(evdev, "list_devices", lambda: evdev_paths)
    monkeypatch.setattr(evdev, "InputDevice", input_device(denied=denied, queued=queued))
    monkeypatch.setattr(uinput_helper, "input_group_pending_restart", lambda: True)

    monkeypatch.setattr(Gtk.Dialog, "run", lambda dialog: during(dialog) or Gtk.ResponseType.OK)
    hkd.show_hotkey_test_dialog()


def emit_key(dialog, keyval, signal="key-press-event", state=0):
    """A key press (or release) as GTK delivers it to the dialog, with the
    modifiers in *state* held."""
    event = Gdk.Event.new(Gdk.EventType.KEY_PRESS if signal == "key-press-event"
                          else Gdk.EventType.KEY_RELEASE)
    event.key.keyval = keyval
    event.key.state = Gdk.ModifierType(state)
    # GTK finds key bindings (Tab, Space) by the key's code, not its name.
    found, keys = Gdk.Keymap.get_for_display(dialog.get_display()).get_entries_for_keyval(keyval)
    if found:
        event.key.hardware_keycode = keys[0].keycode
    event.key.window = dialog.get_window()
    dialog.emit(signal, event)
