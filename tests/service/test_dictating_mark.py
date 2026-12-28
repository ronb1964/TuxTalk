"""The mark that a dictation is under way, by which the tray knows when an
automatic update may restart TuxTalk (service/dictating_mark.py)."""
import math
import os
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from tuxtalk import single_instance
from tuxtalk.service import dictating_mark, tick


def _file():
    return os.path.join(single_instance.runtime_dir(), dictating_mark.NAME)


def test_it_is_quiet_before_the_first_dictation():
    assert dictating_mark.quiet_for() == math.inf


def test_a_dictation_is_never_quiet_and_the_quiet_starts_when_it_ends():
    mark = dictating_mark.DictatingMark()
    mark.show(True)
    os.utime(_file(), (0, 0))               # it began long ago
    assert dictating_mark.quiet_for() == 0
    mark.show(False)
    assert 0 <= dictating_mark.quiet_for() < 60
    os.utime(_file(), (time.time() - 300,) * 2)
    mark.show(False)                        # the next passes with nothing to do
    assert dictating_mark.quiet_for() >= 300


def test_a_service_that_was_killed_mid_dictation_leaves_no_mark():
    """The tray would have waited for it for good."""
    subprocess.run([sys.executable, "-c",
                    "import os\nfrom tuxtalk.service.dictating_mark import DictatingMark\n"
                    "mark = DictatingMark()\nmark.show(True)\nos.kill(os.getpid(), 9)"],
                   timeout=30)
    assert os.path.exists(_file())
    assert dictating_mark.quiet_for() > 0


def test_the_trays_look_at_the_wrong_moment_doesnt_lose_it():
    """The look takes the lock for an instant: a dictation begun right then
    went unmarked to its end, and TuxTalk could restart in the middle of it."""
    look = single_instance.open_lock(dictating_mark.NAME)
    assert single_instance.claim(look)
    mark = dictating_mark.DictatingMark()
    mark.show(True)
    look.close()
    mark.show(True)                         # the next pass of the service's loop
    assert dictating_mark.quiet_for() == 0


def test_without_a_place_for_it_dictation_goes_on(monkeypatch):
    def nowhere(name):
        raise OSError("no private folder")
    monkeypatch.setattr(single_instance, "open_lock", nowhere)
    mark = dictating_mark.DictatingMark()
    mark.show(True)
    mark.show(False)


@pytest.mark.parametrize("recording, typed, marked", [
    (True, True, True), (False, False, True), (False, True, False)])
def test_the_service_marks_a_recording_and_what_is_left_to_type(
        monkeypatch, recording, typed, marked):
    """A long dictation is still being transcribed minutes after the key
    came up: a restart then would lose it."""
    monkeypatch.setattr(tick.rs, "state", SimpleNamespace(is_recording=recording, current=None))
    monkeypatch.setattr(tick.dictation_worker, "idle", lambda: typed)
    for step in ("_take_toggle", "_take_start_request", "_take_wake", "_take_stop_request",
                 "_end_recording_a_command_cancelled", "_queue_kept_dictation",
                 "_reload_if_changed"):
        monkeypatch.setattr(tick, step, lambda *args: None)
    monkeypatch.setattr(tick.live_text, "tick", lambda now: None)
    svc = tick.ServiceState(SimpleNamespace())
    tick.tick(SimpleNamespace(), svc)
    assert (dictating_mark.quiet_for() == 0) is marked
