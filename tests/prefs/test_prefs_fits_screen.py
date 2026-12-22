"""Preferences must fit a 1280x800 or 1366x768 screen with its buttons showing.

The window can never be smaller than its minimum height, so one tab whose
content does not scroll forces that height on every tab, and maximizing
cannot pull the Help/Cancel/Apply/OK row back onto the screen. Every tab
scrolls instead, and the window opens at its usual height capped to the
monitor.
"""
from types import SimpleNamespace

import pytest

from gi.repository import Gtk

from tuxtalk.prefs import prefs, words as prefs_words
from tuxtalk.ui import window_fit
from tuxtalk.config import Settings
from dataclasses import asdict


def _fake_display(height, workarea_height=None):
    """A display whose primary monitor is *height* tall, its work area
    *workarea_height* (the whole screen, as Wayland reports it, if None)."""
    geometry = SimpleNamespace(height=height, width=1280)
    workarea = SimpleNamespace(height=workarea_height or height, width=1280)
    monitor = SimpleNamespace(get_workarea=lambda: workarea, get_geometry=lambda: geometry)
    return SimpleNamespace(get_primary_monitor=lambda: monitor,
                           get_n_monitors=lambda: 1,
                           get_monitor=lambda i: monitor)


def _build(monkeypatch, screen_height):
    display = _fake_display(screen_height)
    monkeypatch.setattr(window_fit.Gdk.Display, "get_default", lambda: display)
    monkeypatch.setattr(prefs.PreferencesWindow, "load_config",
                        lambda self: asdict(Settings()))
    monkeypatch.setattr(prefs_words, "load_custom_commands", lambda: {})
    monkeypatch.setattr(prefs_words.WordsTab, "_watch_custom_commands_file",
                        lambda self: None)
    monkeypatch.setattr(prefs.PreferencesWindow, "_show_window", lambda self: None)
    w = prefs.PreferencesWindow()
    # Hidden widgets measure as zero; show the contents without mapping the window.
    w.window.get_child().show_all()
    return w


def _min_height(w):
    return w.window.get_child().get_preferred_height()[0]


def test_every_tab_scrolls_so_the_window_can_shrink(monkeypatch):
    w = _build(monkeypatch, 2000)
    try:
        for i in range(w.notebook.get_n_pages()):
            page = w.notebook.get_nth_page(i)
            assert isinstance(page, Gtk.ScrolledWindow), w.notebook.get_menu_label_text(page)
        # Small enough for a 768 px screen less its panel, title bar and the
        # window's own frame.
        assert _min_height(w) < 520
    finally:
        w.window.destroy()


def test_short_screen_caps_the_opening_height(monkeypatch):
    w = _build(monkeypatch, 768)
    try:
        window_fit.fit_window_to_screen(w.window)     # as when the window is created
        _width, height = w.window.get_size()
        assert 0 < height <= window_fit.workarea_height() - window_fit._TITLE_BAR
        assert _min_height(w) <= height
    finally:
        w.window.destroy()


def test_tall_screen_opens_with_words_shown_whole(monkeypatch):
    """At full size the Words tab (Your Words and the snippets) needs no scrolling."""
    w = _build(monkeypatch, 2000)
    try:
        _width, height = w.window.get_default_size()
        snippets = w.notebook.get_nth_page(3)
        assert w.notebook.get_menu_label_text(snippets) == "Words"
        content = snippets.get_child()
        if isinstance(content, Gtk.Viewport):
            content = content.get_child()
        assert height >= content.get_preferred_height()[1] + 150
    finally:
        w.window.destroy()


@pytest.mark.parametrize("screen, panels, usable", [
    (800, 0, 600),          # Wayland: the work area is the whole screen
    (800, 32, 600),         # a top panel alone still leaves room for a dock
    (1080, 500, 580),       # a work area smaller than that is kept
])
def test_windows_never_count_on_the_whole_screen(monkeypatch, screen, panels, usable):
    """Pop!_OS, 1280x800: Setup Complete was as tall as the screen and its
    buttons sat behind COSMIC's floating dock, which Wayland doesn't report."""
    display = _fake_display(screen, screen - panels)
    monkeypatch.setattr(window_fit.Gdk.Display, "get_default", lambda: display)
    assert window_fit.workarea_height() == usable
