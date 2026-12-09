"""Preferences' headings stand out from the settings under them.

Plain bold headings ran together with the settings, most of all in the
long Fine-tuning fold. Every section title and every small heading is drawn
by prefs_tab.section_title or prefs_tab.subheading, which give it a style
class that prefs_style.css colours and sizes.
"""
import pathlib

from gi.repository import Gtk

CSS = (pathlib.Path(__file__).resolve().parent.parent / "src/tuxtalk/prefs_style.css").read_text()

SECTION_TITLES = ("Dictation Keys", "Startup Options", "Power Saving", "Speech Recognition",
                  "Microphone Setup", "Audio & Visual Feedback", "Text", "🧪 TuxTalk Labs",
                  "Your Words", "Snippets", "Your Dictation Stats", "💾 Backup", "🔄 Updates")
SUBHEADINGS = ("Formatting", "Inserting text", "Accessibility", "Privacy", "AI",
               "Editing by voice", "Apps, windows, keys and the mouse", "While you talk",
               "Graphics card", "Typing setup", "GNOME extension", "Earlier settings",
               "Words per day, last 2 weeks")


def _labels_with(widget, style):
    """The text of every label under *widget* with the style class *style*."""
    found = []
    if isinstance(widget, Gtk.Label) and widget.get_style_context().has_class(style):
        found.append(widget.get_text())
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            found += _labels_with(child, style)
    return found


def test_every_section_title_and_small_heading_has_its_style(prefs_window, monkeypatch):
    # Accessibility shows only where the desktop has the switch.
    from tuxtalk import a11y_switch
    monkeypatch.setattr(a11y_switch, "is_on", lambda: False)
    window = prefs_window().window
    titles = _labels_with(window, "section-title")
    assert [t for t in SECTION_TITLES if t not in titles] == []
    subheadings = _labels_with(window, "subheading")
    assert [h for h in SUBHEADINGS if h not in subheadings] == []


def _rule(style):
    return CSS.split(f".talktype-prefs label.{style} {{")[1].split("}")[0]


def test_both_heading_styles_are_coloured_and_set_apart():
    for style in ("section-title", "subheading"):
        rule = _rule(style)
        assert "@theme_selected_bg_color" in rule and "font-weight: 700" in rule
    assert "font-size: 120%" in _rule("section-title")
    assert "border-bottom: 1px solid" in _rule("subheading")
