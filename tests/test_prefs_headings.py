"""Preferences' headings stand out from the settings under them.

Plain bold headings ran together with the settings, most of all in the
long Fine-tuning fold. Every section title and every small heading is drawn
by prefs_tab.section_title or prefs_tab.subheading, which give it a style
class that prefs_style.css colours and sizes.
"""
from dataclasses import asdict
import pathlib

from gi.repository import Gtk

from tuxtalk import prefs, prefs_words
from tuxtalk.config import Settings

CSS = (pathlib.Path(__file__).resolve().parent.parent / "src/tuxtalk/prefs_style.css").read_text()


def _labels_with(widget, style):
    """The text of every label under *widget* with the style class *style*."""
    found = []
    if isinstance(widget, Gtk.Label) and widget.get_style_context().has_class(style):
        found.append(widget.get_text())
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            found += _labels_with(child, style)
    return found


def _window(monkeypatch):
    monkeypatch.setattr(prefs.PreferencesWindow, "load_config",
                        lambda self: asdict(Settings()))
    monkeypatch.setattr(prefs_words, "load_custom_commands", lambda: {})
    monkeypatch.setattr(prefs_words.WordsTab, "_watch_custom_commands_file",
                        lambda self: None)
    monkeypatch.setattr(prefs.PreferencesWindow, "_show_window", lambda self: None)
    return prefs.PreferencesWindow()


def test_every_section_title_and_small_heading_has_its_style(monkeypatch):
    w = _window(monkeypatch)
    titles = _labels_with(w.window, "section-title")
    for title in ("Dictation Keys", "Speech Recognition", "Microphone Setup", "Text",
                  "🧪 TuxTalk Labs", "💾 Backup", "🔄 Updates"):
        assert title in titles
    subheadings = _labels_with(w.window, "subheading")
    # Accessibility shows only where the desktop has the switch, not in a test.
    for heading in ("Formatting", "Inserting text", "AI", "Privacy"):
        assert heading in subheadings
    w.window.destroy()


def test_the_stylesheet_colours_both_heading_styles():
    for style in ("section-title", "subheading"):
        assert f".talktype-prefs label.{style} {{" in CSS
    rule = CSS.split(".talktype-prefs label.subheading {")[1].split("}")[0]
    assert "@theme_selected_bg_color" in rule and "border-bottom" in rule
