"""What Preferences' other tabs say when one dictation key is switched off."""
from gi.repository import Gtk

import gtk_text


def _checks(window, words):
    return [c for c in gtk_text.widgets(window) if isinstance(c, Gtk.CheckButton)
            and words in (c.get_label() or "")]


def _said(window):
    tips = [w.get_tooltip_text() or "" for w in gtk_text.widgets(window)]
    return "\n".join([*gtk_text.tree_text(window), *tips])


def test_switching_the_hold_key_off_reaches_the_other_tabs_at_once(prefs_window):
    window = prefs_window(hotkey="F8", toggle_hotkey="F9").window
    combo = next(c for c in gtk_text.widgets(window) if isinstance(c, Gtk.ComboBoxText)
                 and c.get_active_id() == "F8")
    assert "Hold F8 instead" in _said(window)

    combo.set_active_id("")

    said = _said(window)
    assert "Hold-to-talk key is off" in said
    assert "tap F9 again, talk" in said and "Hold F9 instead" not in said
    combo.set_active_id("F10")
    assert "Hold-to-talk key is off" not in _said(window) and "Hold F10 instead" in _said(window)


def test_on_the_flatpak_a_blank_key_from_a_backup_switches_nothing_off(prefs_window,
                                                                      monkeypatch):
    """The desktop holds the keys there, and the dropdowns are hidden: a
    greyed hands-free box could never be enabled again."""
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")
    window = prefs_window(hotkey="F8", toggle_hotkey="").window
    [hands_free] = _checks(window, "ands-free")
    assert hands_free.get_sensitive() and "the toggle key" in hands_free.get_label()
    window = prefs_window(hotkey="", toggle_hotkey="F9").window
    assert "Hold-to-talk key is off" not in _said(window)
