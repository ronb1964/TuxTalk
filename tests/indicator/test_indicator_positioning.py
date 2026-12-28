"""The indicator position control must reflect what actually works.

The indicator's own window positions itself with gtk_window_move(). XWayland
honours it and native Wayland ignores it, and the tray launches the
dictation service with GDK_BACKEND=x11,wayland, so the window gets XWayland
whenever an X display exists, on any desktop. On a KDE Plasma Wayland session
without the extension, top-left lands at (20, 20). On GNOME the TuxTalk
extension (32 and newer) places the indicator itself, X display or not.

So Preferences must not grey out the position dropdown on Wayland just because
the GNOME extension is absent, or tell the user positioning "requires the
GNOME extension".
"""
import pytest


def test_positioning_available_follows_the_x_display(monkeypatch):
    from tuxtalk.indicator.recording_indicator import positioning_available

    monkeypatch.setenv("DISPLAY", ":0")
    assert positioning_available() is True, (
        "An X display is present, so the service gets XWayland and "
        "gtk_window_move() is honoured."
    )

    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setattr("tuxtalk.desktop.detect.is_gnome", lambda: False)
    assert positioning_available() is False, (
        "With no X display the service falls back to native Wayland, which "
        "ignores gtk_window_move() and centres the indicator."
    )


@pytest.mark.parametrize("info, placed", [
    ({"state": 1.0, "version": 34.0}, True),
    ({"state": 1.0, "version": 31.0}, False),     # older: the X11 window, centred
    ({"state": 2.0, "version": 34.0}, False),     # turned off
    ({}, False),                                  # not installed
    (None, False),                                # Shell not answering
])
def test_on_gnome_without_an_x_display_only_the_extension_places_it(monkeypatch, info,
                                                                    placed):
    """Extension 32 draws the indicator in the Shell, where Preferences said
    "XWayland is not available, so the indicator always appears centred";
    without it, the position offered there was never honoured."""
    from tuxtalk.desktop import gnome_extensions
    from tuxtalk.indicator.recording_indicator import positioning_available
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setattr("tuxtalk.desktop.detect.is_gnome", lambda: True)
    monkeypatch.setattr(gnome_extensions, "extension_info", lambda uuid: info)
    assert positioning_available() is placed


def test_positioning_does_not_depend_on_the_gnome_extension(monkeypatch):
    """The indicator's own window is placed through XWayland, extension or
    not."""
    from tuxtalk.indicator.recording_indicator import positioning_available

    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert positioning_available() is True, (
        "A Wayland session with XWayland available must still allow "
        "positioning — this is exactly Ron's KDE setup, where it was greyed out."
    )


@pytest.mark.parametrize("available", [True, False])
def test_prefs_uses_the_helper_rather_than_guessing_from_the_session(
        prefs_window, monkeypatch, available):
    """Not an `is_wayland and not has_extension` guess: the Position dropdown
    works exactly when positioning_available() says it does."""
    from gi.repository import Gtk
    from gtk_text import beside, find, shown_text
    from tuxtalk.indicator import recording_indicator
    monkeypatch.setattr(recording_indicator, "positioning_available", lambda: available)
    window = prefs_window()
    find(window.window, Gtk.Button, "Customize…").clicked()
    position = beside(find(window.audio_tab.indicator.grid, Gtk.Label, "Position:"))
    assert position.get_sensitive() is available
    warned = [t for t in shown_text(window.audio_tab.indicator.grid) if "XWayland is not available" in t]
    assert bool(warned) is not available


def test_on_gnome_the_greyed_position_says_to_turn_the_extension_on(prefs_window, monkeypatch):
    """There the extension places it; "XWayland is not available" gave a
    GNOME user nothing to do."""
    from gi.repository import Gtk
    from gtk_text import find, shown_text
    from tuxtalk.indicator import recording_indicator
    monkeypatch.setattr(recording_indicator, "positioning_available", lambda: False)
    monkeypatch.setattr("tuxtalk.desktop.detect.is_gnome", lambda: True)
    window = prefs_window()
    find(window.window, Gtk.Button, "Customize…").clicked()
    assert ("⚠️ The indicator appears centred until the TuxTalk GNOME extension is on"
            in shown_text(window.audio_tab.indicator.grid))
