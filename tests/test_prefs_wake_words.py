"""Preferences → Labs → Wake word: the tickbox, and the
fold of its settings that shows only while it's ticked."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

import pytest  # noqa: E402

from tuxtalk.prefs import wake_words as prefs_wake_words  # noqa: E402
from tuxtalk.prefs.prefs import PreferencesWindow  # noqa: E402
from tuxtalk.prefs.wake_words import WakeWords  # noqa: E402


@pytest.fixture(autouse=True)
def downloaded(monkeypatch):
    """The models are there unless a test says otherwise."""
    monkeypatch.setattr(prefs_wake_words.wake_models, "missing", lambda: ())


def _labs(config):
    """The Labs entry, in a PreferencesWindow with only what it needs."""
    w = PreferencesWindow.__new__(PreferencesWindow)
    w.config = dict(config)
    w.updates = []

    def update_config(key, value):
        w.config[key] = value
        w.updates.append((key, value))

    w.update_config = update_config
    entry = WakeWords(w)
    # Kept: a grid let go of is destroyed, and its widgets' handlers with it.
    entry.grid = Gtk.Grid()
    entry.build(entry.grid, 0)
    return w, entry


def test_the_settings_show_only_once_the_wake_word_is_ticked():
    w, entry = _labs({})
    assert not entry.wake_fold.get_visible()
    entry.check.set_active(True)
    assert entry.wake_fold.get_visible() and entry.wake_fold.button.get_visible()
    assert w.updates == [("wake_words", True)]


def test_already_ticked_its_adjust_button_shows_in_the_window():
    """The window's show_all leaves a no-show-all fold alone: its button
    has to be shown with it, or the settings can't be reached."""
    _, entry = _labs({"wake_words": True})
    window = Gtk.Window()
    window.add(entry.grid)
    window.show_all()
    assert entry.wake_fold.button.get_visible()
    window.destroy()


def test_picking_okay_tux_says_it_starts_by_mistake_more_often_and_renames_the_tickbox():
    w, entry = _labs({"wake_words": True})
    assert "Hey TuxTalk" in entry.check.get_child().get_text()
    entry.phrase.set_active_id("okay_tux")
    assert ("wake_phrase", "okay_tux") in w.updates
    assert "by mistake" in entry.phrase_note.get_text()
    assert "Okay Tux" in entry.check.get_child().get_text()


def test_the_summary_beside_the_button_follows_the_settings():
    w, entry = _labs({"wake_words": True, "wake_sensitivity": "strict",
                      "wake_pause_for_sound": False})
    summary = entry.wake_fold.summary.get_text()
    assert "Strict" in summary and "listens over sound" in summary
    entry.sound_check.set_active(True)
    assert ("wake_pause_for_sound", True) in w.updates
    assert "stops while sound plays" in entry.wake_fold.summary.get_text()


def test_without_sherpa_onnx_it_says_what_to_install_and_cant_be_ticked(monkeypatch):
    """The AUR package leaves sherpa-onnx optional: a tickbox that did
    nothing would look broken."""
    monkeypatch.setattr("tuxtalk.wake.spotter.installed", lambda: False)
    _w, entry = _labs({})
    assert not entry.check.get_sensitive()
    texts = [c.get_text() for c in entry.grid.get_children() if isinstance(c, Gtk.Label)]
    assert any("python-sherpa-onnx" in t for t in texts)
    _w, ticked = _labs({"wake_words": True})
    assert ticked.check.get_sensitive()     # so it can be turned off again


@pytest.mark.parametrize("result", [False, None])
def test_ticking_it_downloads_its_models_and_a_download_that_didnt_finish_unticks_it(
        monkeypatch, result):
    import contextlib
    monkeypatch.setattr(prefs_wake_words.wake_models, "missing", lambda: ("sounds",))
    runs, said = [], []
    monkeypatch.setattr(prefs_wake_words, "run_downloads",
                        lambda *a, **kw: runs.append(a) or result)
    monkeypatch.setattr(prefs_wake_words, "show_message", lambda *a, **kw: said.append(a))
    w, entry = _labs({})
    w.busy, w.window = contextlib.nullcontext, None
    entry.check.set_active(True)
    assert len(runs) == 1
    assert not entry.check.get_active() and not entry.wake_fold.get_visible()
    assert ("wake_words", True) not in w.updates
    assert bool(said) == (result is None)    # a cancel needs no message


def test_once_the_download_arrives_it_stays_ticked(monkeypatch):
    import contextlib
    monkeypatch.setattr(prefs_wake_words.wake_models, "missing", lambda: ("sounds",))
    monkeypatch.setattr(prefs_wake_words, "run_downloads", lambda *a, **kw: True)
    w, entry = _labs({})
    w.busy, w.window = contextlib.nullcontext, None
    entry.check.set_active(True)
    assert entry.check.get_active() and w.updates == [("wake_words", True)]
