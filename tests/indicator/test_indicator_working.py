"""The indicator window's AI working look (recording_indicator): shown on
its own while the AI answers, kept behind a recording that is showing, and
the window left up for it once that recording ends."""
import threading
import time

import cairo
import numpy as np
import pytest

from tuxtalk.indicator import recording_indicator as ri


class FakeGLib:
    def __init__(self):
        self.queue = []

    def idle_add(self, fn, *args):
        self.queue.append(lambda: fn(*args))

    def timeout_add(self, _ms, _fn):
        return 1

    def source_remove(self, _id):
        pass

    def run(self):
        while self.queue:
            self.queue.pop(0)()


class _Ind:
    """The window's state and its show and hide, without the window."""
    show_at_position = ri.RecordingIndicator.show_at_position
    hide_indicator = ri.RecordingIndicator.hide_indicator
    start_recording = ri.RecordingIndicator.start_recording
    stop_recording = ri.RecordingIndicator.stop_recording
    show_working = ri.RecordingIndicator.show_working
    _do_show_working = ri.RecordingIndicator._do_show_working
    hide_working = ri.RecordingIndicator.hide_working
    _do_hide_working = ri.RecordingIndicator._do_hide_working
    _hide_window = ri.RecordingIndicator._hide_window

    def __init__(self):
        self.visible = False
        self.is_recording = False
        self._recording_shown = False
        self.working = False
        self._working_since = 0.0
        self.animation_timeout_id = None
        self.style = "radial"
        self._radial_gain = ri.LevelGain()
        self._sound_lock = threading.Lock()
        self._ended = False
        self._generation = 0

    def _place_and_show(self):
        self.visible = True
        return True

    def hide(self):
        self.visible = False


def _indicator(monkeypatch):
    loop = FakeGLib()
    monkeypatch.setattr(ri, "GLib", loop)
    monkeypatch.setattr(ri.x11_desktop, "popup_ends_show_desktop", lambda: False)
    return _Ind(), loop


def test_the_ai_working_shows_on_its_own_and_goes_when_it_answers(monkeypatch):
    ind, loop = _indicator(monkeypatch)
    ind.show_working()
    loop.run()
    assert ind.visible and ind.working
    ind.hide_working()
    loop.run()
    assert not ind.visible


def test_a_recording_keeps_the_window_and_the_ai_working_follows_it(monkeypatch):
    """Type at pause asks the AI about a phrase while the recording goes on:
    the recording keeps its look, and the window stays for the AI after it."""
    ind, loop = _indicator(monkeypatch)
    ind.show_at_position()
    ind.start_recording()
    ind.show_working()
    loop.run()
    assert ind._recording_shown and ind.working
    ind.hide_indicator()
    loop.run()
    assert ind.visible and not ind._recording_shown
    ind.hide_working()
    loop.run()
    assert not ind.visible


def test_the_ai_answering_mid_recording_leaves_the_recording_up(monkeypatch):
    ind, loop = _indicator(monkeypatch)
    ind.show_at_position()
    ind.start_recording()
    ind.show_working()
    ind.hide_working()
    loop.run()
    assert ind.visible and ind.is_recording
    ind.hide_indicator()
    loop.run()
    assert not ind.visible


def test_no_ai_working_where_a_popup_would_end_show_desktop(monkeypatch):
    ind, loop = _indicator(monkeypatch)
    monkeypatch.setattr(ri.x11_desktop, "popup_ends_show_desktop", lambda: True)
    ind.show_working()
    loop.run()
    assert not ind.visible


class _Area:
    def get_allocated_width(self):
        return 200

    def get_allocated_height(self):
        return 180


def _working_frame(ind):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 180)
    ri.RecordingIndicator.on_draw(ind, _Area(), cairo.Context(surface))
    return np.ndarray((180, 200, 4), np.uint8, surface.get_data()).copy()


@pytest.mark.parametrize("animations", [True, False])
def test_with_animations_off_the_ai_working_is_shown_still(monkeypatch, animations):
    """GNOME's and KDE's reduced motion: the dots, the arc and the fade held
    at rest, fully shown, for people whom moving things bother."""
    monkeypatch.setattr(ri.ui_style, "animations_on", lambda: animations)
    ind = _Ind()
    ind.working, ind.scale = True, 1.0
    ind._resolved_color = lambda: (0.3, 0.7, 1.0)
    ind._working_since = time.monotonic() - 0.6
    first = _working_frame(ind)
    ind._working_since -= 0.4
    assert bool((first == _working_frame(ind)).all()) is not animations
    assert first[..., 3].max() == 255       # faded in, not half there
