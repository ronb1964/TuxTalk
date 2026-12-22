"""A quick re-press keeps the indicator in recording mode.

start_recording runs on the recording thread, while show and hide wait for the
GTK loop, so a hide still queued from the previous dictation must not clear
is_recording afterwards. That would leave no red border, and the orb would
pulse instead of following the voice.
"""
import threading

from tuxtalk.indicator import recording_indicator as ri


class FakeGLib:
    def __init__(self):
        self.queue = []

    def idle_add(self, fn, *args):
        self.queue.append(lambda: fn(*args))

    def source_remove(self, _id):
        pass

    def run(self):
        while self.queue:
            self.queue.pop(0)()


class _Ind:
    hide_indicator = ri.RecordingIndicator.hide_indicator
    start_recording = ri.RecordingIndicator.start_recording
    stop_recording = ri.RecordingIndicator.stop_recording
    elapsed_s = ri.RecordingIndicator.elapsed_s
    _hide_window = ri.RecordingIndicator._hide_window

    def __init__(self):
        self.is_recording = False
        self._recording_shown = False
        self.working = False
        self.animation_timeout_id = None
        self.style = "orb"
        self._sound_lock = threading.Lock()
        self._ended = False
        self._generation = 0

    def hide(self):
        pass


def test_a_pending_hide_does_not_clear_the_next_recording(monkeypatch):
    loop = FakeGLib()
    monkeypatch.setattr(ri, "GLib", loop)
    ind = _Ind()
    ind.hide_indicator()        # end of the previous dictation, not yet run
    ind.start_recording()       # the next one starts before the loop catches up
    loop.run()
    assert ind.is_recording is True


def test_the_timer_counts_on_when_the_computers_clock_is_set(monkeypatch):
    """An internet time update moving the clock back an hour mid-recording
    made the indicator's timer jump with it."""
    import types
    loop = FakeGLib()
    monkeypatch.setattr(ri, "GLib", loop)
    clock = {"wall": 1_000_000.0, "steady": 500.0}
    monkeypatch.setattr(ri, "time", types.SimpleNamespace(
        time=lambda: clock["wall"], monotonic=lambda: clock["steady"]))
    ind = _Ind()
    ind.start_recording()
    loop.run()
    clock["wall"] += 5 - 3600
    clock["steady"] += 5
    assert ind.elapsed_s() == 5
