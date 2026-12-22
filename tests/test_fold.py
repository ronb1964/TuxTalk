"""Folds: settings most people never need, closed behind a button that names
them, with a dim summary beside it (CLAUDE.md, "Every fold is a button").
GTK's expander arrow was too easy to miss."""
import pathlib
from types import SimpleNamespace

import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from tuxtalk.wake import words as wake_words  # noqa: E402
from tuxtalk.prefs_dictation import DictationTab  # noqa: E402
from tuxtalk.prefs_indicator import IndicatorSettings  # noqa: E402
from tuxtalk.ui_style import Fold  # noqa: E402

SRC = pathlib.Path(__file__).resolve().parent.parent / "src" / "tuxtalk"


def test_the_button_opens_the_settings_and_says_hide():
    opened = []
    fold = Fold("Show fine-tuning", "Hide fine-tuning", "Fine-tuning", on_toggle=opened.append)
    fold.button.clicked()
    assert fold.is_open() and fold.button.get_label() == "Hide fine-tuning"
    fold.button.clicked()
    assert not fold.is_open() and fold.button.get_label() == "Show fine-tuning"
    assert opened == [True, False]


def test_showing_the_window_leaves_it_closed():
    window = Gtk.Window()
    fold = Fold("Show more shortcuts", "Hide more shortcuts", "More shortcuts")
    fold.content.attach(Gtk.Label(label="Paste Last Dictation:"), 0, 0, 1, 1)
    window.add(fold)
    window.show_all()
    assert not fold.is_open()
    window.destroy()


def test_a_screen_reader_hears_the_summary_with_the_button():
    """The dim line beside the button ("⚠ something needs your attention")
    wasn't tied to it, so a screen reader never said it."""
    fold = Fold("Show system check", "Hide system check", "System check")
    fold.set_summary("<b>cheat sheet</b> Ctrl+Alt+V")
    assert fold.button.get_accessible().get_description() == "cheat sheet Ctrl+Alt+V"


def test_a_warning_beside_the_button_is_not_dimmed():
    fold = Fold("Show system check", "Hide system check", "System check")
    fold.set_summary("✓ everything is set up")
    assert fold.summary.get_opacity() < 1
    fold.set_summary("⚠ something needs your attention", dim=False)
    assert fold.summary.get_opacity() == 1


def test_no_window_uses_the_expander_arrow():
    users = [p.name for p in SRC.rglob("*.py") if "Gtk.Expander" in p.read_text()]
    assert users == []


def _prefs(config):
    w = SimpleNamespace(config=config)
    w.shortcuts_fold = Fold("Show more shortcuts", "Hide more shortcuts", "More shortcuts")
    w.position_fold = Fold("Show fine position", "Hide fine position", "Fine position")
    return w


@pytest.mark.parametrize("offered, wake", [(False, ""), (True, " · wake word Ctrl+Alt+W")])
def test_more_shortcuts_shows_the_keys_beside_its_button(monkeypatch, offered, wake):
    """The wake word's pause key only where the wake word is offered."""
    monkeypatch.setattr(wake_words, "OFFERED", offered)
    w = _prefs({})
    w.vc_hotkey_combo, w.pl_hotkey_combo, w.prefs_hotkey_combo, w.wake_mute_combo = (
        Gtk.ComboBoxText(), Gtk.ComboBoxText(), Gtk.ComboBoxText(), Gtk.ComboBoxText())
    for combo, key in ((w.vc_hotkey_combo, "Ctrl+Alt+V"), (w.pl_hotkey_combo, "Ctrl+Alt+P"),
                       (w.prefs_hotkey_combo, "Ctrl+Alt+O"), (w.wake_mute_combo, "Ctrl+Alt+W")):
        combo.append("", "None (disabled)")
        combo.append(key, key)
    w.vc_hotkey_combo.set_active_id("")
    w.pl_hotkey_combo.set_active_id("Ctrl+Alt+P")
    w.prefs_hotkey_combo.set_active_id("Ctrl+Alt+O")
    w.wake_mute_combo.set_active_id("Ctrl+Alt+W")
    DictationTab._update_shortcuts_summary(w)
    assert w.shortcuts_fold.summary.get_text() == (
        "cheat sheet off · paste last Ctrl+Alt+P · Preferences Ctrl+Alt+O" + wake)


def test_fine_position_says_how_far_the_indicator_moved():
    w = _prefs({"indicator_offset_x": 0, "indicator_offset_y": 0})
    IndicatorSettings._update_position_summary(w)
    assert w.position_fold.summary.get_text() == "not moved"
    # Saved in screen pixels: a negative y is up.
    w.config.update(indicator_offset_x=20, indicator_offset_y=-10)
    IndicatorSettings._update_position_summary(w)
    assert w.position_fold.summary.get_text() == "20 px right, 10 px up"
