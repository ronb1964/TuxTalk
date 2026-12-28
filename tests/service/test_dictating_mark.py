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
from tuxtalk.service import dictating_mark, signals, tick

DAY = 24 * 60 * 60


def _file():
    return os.path.join(single_instance.runtime_dir(), dictating_mark.NAME)


def _refused(name):
    raise OSError(28, "No space left on device")


def test_it_is_quiet_where_nobody_has_dictated():
    """Without a service, and with one that has just started: an update at
    login needn't wait."""
    assert dictating_mark.quiet_for(service_runs=False) == math.inf
    dictating_mark.DictatingMark().show(False)
    assert dictating_mark.quiet_for(service_runs=True) > DAY


def test_a_dictation_is_never_quiet_and_the_quiet_starts_when_it_ends():
    mark = dictating_mark.DictatingMark()
    mark.show(True)
    os.utime(_file(), (0, 0))               # it began long ago
    assert dictating_mark.quiet_for(True) == 0
    mark.show(False)
    assert 0 <= dictating_mark.quiet_for(True) < 60
    os.utime(_file(), (time.time() - 300,) * 2)
    mark.show(False)                        # the next passes with nothing to do
    assert dictating_mark.quiet_for(True) >= 300
    mark.show(True)                         # and the next dictation
    assert dictating_mark.quiet_for(True) == 0


def test_a_service_started_again_keeps_when_the_last_dictation_ended():
    mark = dictating_mark.DictatingMark()
    mark.show(True)
    mark.show(False)
    dictating_mark.DictatingMark().show(False)
    assert dictating_mark.quiet_for(True) < 60


def test_a_service_that_was_killed_mid_dictation_leaves_no_mark():
    """The tray would have waited for it for good."""
    subprocess.run([sys.executable, "-c",
                    "import os\nfrom tuxtalk.service.dictating_mark import DictatingMark\n"
                    "mark = DictatingMark()\nmark.show(True)\nos.kill(os.getpid(), 9)"],
                   timeout=30)
    assert os.path.exists(_file())
    assert dictating_mark.quiet_for(False) > 0


def test_the_trays_look_at_the_wrong_moment_doesnt_lose_it():
    """The look takes the lock for an instant: a dictation begun right then
    went unmarked to its end, and TuxTalk could restart in the middle of it."""
    mark = dictating_mark.DictatingMark()
    mark.show(False)
    look = single_instance.open_lock(dictating_mark.NAME)
    assert single_instance.claim(look)
    mark.show(True)
    look.close()
    mark.show(True)                         # the next pass of the service's loop
    assert dictating_mark.quiet_for(True) == 0


def test_a_mark_that_couldnt_be_made_is_made_on_a_later_pass(monkeypatch, caplog):
    """An error as a recording started was logged and forgotten: nothing was
    locked, and an update could restart TuxTalk during that dictation."""
    mark = dictating_mark.DictatingMark()
    with monkeypatch.context() as full:
        full.setattr(single_instance, "open_lock", _refused)
        for _pass in range(3):
            mark.show(True)
        assert dictating_mark.quiet_for(service_runs=True) == 0     # can't be told: busy
        assert dictating_mark.quiet_for(service_runs=False) == math.inf
    assert caplog.text.count("Couldn't mark") == 1
    mark.show(True)
    assert os.path.exists(_file()) and dictating_mark.quiet_for(True) == 0
    mark.show(False)
    assert 0 <= dictating_mark.quiet_for(True) < 60


def test_a_lock_that_fails_is_tried_again(monkeypatch):
    mark = dictating_mark.DictatingMark()
    mark.show(False)
    with monkeypatch.context() as broken:
        broken.setattr(dictating_mark.fcntl, "flock", lambda *args: _refused(None))
        mark.show(True)
        assert dictating_mark.quiet_for(True) == 0                  # unreadable: busy
    mark.show(True)
    assert dictating_mark.quiet_for(True) == 0


def test_without_a_private_folder_dictation_goes_on_and_nothing_counts_as_quiet(monkeypatch):
    def nowhere():
        raise OSError("no private folder")
    assert dictating_mark.has_a_place()
    monkeypatch.setattr(single_instance, "runtime_dir", nowhere)
    mark = dictating_mark.DictatingMark()
    mark.show(True)
    mark.show(False)
    assert dictating_mark.quiet_for(True) == 0 and not dictating_mark.has_a_place()


@pytest.fixture
def loop(monkeypatch):
    """The service's tick with nothing to do but the mark: loop(recording,
    typed) sets what's under way."""
    for step in ("_take_toggle", "_take_start_request", "_take_wake", "_take_stop_request",
                 "_end_recording_a_command_cancelled", "_queue_kept_dictation",
                 "_reload_if_changed", "_leave_the_clipboard"):
        monkeypatch.setattr(tick, step, lambda *args: None)
    monkeypatch.setattr(tick.live_text, "tick", lambda now: None)
    monkeypatch.setattr(tick.mouse_grid, "close", lambda why: None)
    monkeypatch.setattr(tick.virtual_pointer, "close", lambda: None)

    def under_way(recording, typed):
        monkeypatch.setattr(tick.rs, "state",
                            SimpleNamespace(is_recording=recording, current=None))
        monkeypatch.setattr(tick.dictation_worker, "idle", lambda: typed)
    return under_way


@pytest.mark.parametrize("recording, typed, marked", [
    (True, True, True), (False, False, True), (False, True, False)])
def test_the_service_marks_a_recording_and_what_is_left_to_type(loop, recording, typed, marked):
    """A long dictation is still being transcribed minutes after the key
    came up: a restart then would lose it."""
    loop(recording, typed)
    svc = tick.ServiceState(SimpleNamespace())          # kept: the lock goes with it
    tick.tick(SimpleNamespace(), svc)
    assert (dictating_mark.quiet_for(True) == 0) is marked


def test_a_dictation_finished_while_quitting_counts_from_its_end(loop, monkeypatch):
    """Restart Service during a long one: its file still had the time it
    began, so a waiting update took the two quiet minutes for over and
    restarted TuxTalk right after its last word."""
    svc = tick.ServiceState(SimpleNamespace())
    loop(recording=True, typed=False)
    tick.tick(SimpleNamespace(), svc)
    os.utime(_file(), (time.time() - 300,) * 2)         # it began five minutes ago
    quiet_at_the_end = []

    def drain(timeout):
        quiet_at_the_end.append(dictating_mark.quiet_for(True))
        return True
    monkeypatch.setattr(tick.dictation_worker, "drain", drain)
    monkeypatch.setattr(signals, "quit_asked", True)
    with pytest.raises(SystemExit):
        tick.tick(SimpleNamespace(), svc)
    svc.mark._file.close()                              # the process has gone
    assert quiet_at_the_end == [0]                      # marked while it was typed
    assert 0 <= dictating_mark.quiet_for(False) < 60
