"""On the Flatpak the dictation keys are owned by the desktop's global-shortcuts
portal, not TuxTalk's config — so Preferences must point the user at the right
place to change them instead of showing an editable (and wrong) F8/F9 combo."""

from tuxtalk.desktop_detect import flatpak_hotkey_hint


def test_hint_kde_points_to_system_settings(monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    hint = flatpak_hotkey_hint()
    assert "System Settings" in hint
    assert "TuxTalk" in hint


def test_hint_gnome_points_to_keyboard_settings(monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    hint = flatpak_hotkey_hint()
    assert "Keyboard" in hint
    assert "TuxTalk" in hint


def test_hint_unknown_desktop_is_generic(monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "XFCE")
    hint = flatpak_hotkey_hint()
    assert "shortcut" in hint.lower()


def test_preferences_on_the_flatpak_shows_no_key_it_cant_set(monkeypatch, prefs_window):
    """The portal binds the two dictation keys alone: the More shortcuts
    looked usable and did nothing, and the hidden keys' lines saying what
    each does stood there without them."""
    from gi.repository import Gtk
    from gtk_text import widgets
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    window = prefs_window()
    window.window.show_all()
    shown = [w.get_text() for w in widgets(window.window)
             if isinstance(w, Gtk.Label) and w.is_drawable()]
    assert not any("Hold it, talk, let go" in text or "Tap it once to start" in text
                   for text in shown)
    assert not any(isinstance(w, Gtk.Button) and w.is_drawable()
                   and "more shortcuts" in (w.get_label() or "")
                   for w in widgets(window.window))
    assert any("set by your desktop" in text for text in shown)
