"""The hotkey loop waits on the input devices instead of polling them.

Reading every /dev/input node 200 times a second, each idle read raising and
catching BlockingIOError, would mean thousands of wakeups a second, all day,
on an idle laptop.
"""

import os
import time
from types import SimpleNamespace

import pytest

from tuxtalk.hotkeys import hotkeys, keyboard_devices
from tuxtalk.service import live_settings as live, tick as service_tick


class PipeDevice:
    """Anything with a fileno() can be waited on, like an evdev InputDevice."""

    def __init__(self):
        self.r, self.w = os.pipe()

    def fileno(self):
        return self.r

    def close(self):
        for fd in (self.r, self.w):
            try:
                os.close(fd)
            except OSError:
                pass


def test_an_idle_device_list_sleeps_for_the_wait():
    dev = PipeDevice()
    try:
        start = time.monotonic()
        assert keyboard_devices.devices_with_events([dev], 0.05) == []
        assert time.monotonic() - start >= 0.04
    finally:
        dev.close()


def test_only_devices_with_events_are_returned():
    quiet, busy = PipeDevice(), PipeDevice()
    try:
        os.write(busy.w, b"x")
        assert keyboard_devices.devices_with_events([quiet, busy], 1.0) == [busy]
    finally:
        quiet.close()
        busy.close()


def test_a_closed_device_is_handed_back_to_be_dropped():
    """The reads then raise for it, and the loop drops the dead device."""
    good, gone = PipeDevice(), PipeDevice()
    gone.close()
    try:
        assert keyboard_devices.devices_with_events([good, gone], 0.01) == [good, gone]
    finally:
        good.close()


def test_no_devices_still_waits_instead_of_spinning():
    start = time.monotonic()
    assert keyboard_devices.devices_with_events([], 0.03) == []
    assert time.monotonic() - start >= 0.02


def test_a_clock_set_back_never_stops_the_hotkeys(monkeypatch):
    """A computer that also runs Windows can start with its clock hours
    ahead. Set right while the loop waited for a key, it made the pass look
    hours short, and the loop slept those hours with every hotkey dead."""
    class Over(Exception):
        """Three passes are enough."""
    passes, slept = [], []
    hour_earlier_each_time = iter(range(10**9, 0, -3600))

    def tick(cfg, svc):
        passes.append(True)
        if len(passes) > 3:
            raise Over
    monkeypatch.setattr(hotkeys, "time", SimpleNamespace(
        monotonic=time.monotonic, time=lambda: next(hour_earlier_each_time),
        sleep=slept.append))
    monkeypatch.setattr(service_tick, "tick", tick)
    monkeypatch.setattr(service_tick, "ServiceState", lambda cfg, mic: SimpleNamespace(
        timeout_enabled=False, timeout_minutes=5))
    for changed in ("config_file_changed", "commands_file_changed", "words_file_changed"):
        monkeypatch.setattr(live, changed, lambda: False)
    monkeypatch.setattr(hotkeys, "_open_keyboards", lambda keyboards: [])
    monkeypatch.setattr(hotkeys, "_keys_to_watch", lambda cfg, devices: "the keys")
    monkeypatch.setattr(hotkeys, "_watch", lambda *a: None)
    monkeypatch.setattr(hotkeys, "_recheck_layout", lambda watch, cfg, devices, keys, *a: keys)
    monkeypatch.setattr(hotkeys.atexit, "register", lambda *a: None)
    with pytest.raises(Over):
        hotkeys.run(SimpleNamespace(hotkey="F8", toggle_hotkey="F9"), None, keyboards=[])
    assert len(passes) == 4 and all(s <= hotkeys.INPUT_MIN_PASS_S for s in slept)
