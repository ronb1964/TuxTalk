"""Preferences' headings and cards stand out from the settings in them.

Plain bold headings ran together with the settings, so a page read as a
blur of words. Every card's title is drawn by prefs_tab.Page.card, every
small heading by prefs_tab.subheading, and each setting's name and the line
saying what it does by prefs_tab.setting, all with style classes that
prefs_style.css colours and sizes.
"""

from gi.repository import Gtk
from places import SRC
from tuxtalk.ui.style import Fold

CSS = (SRC / "prefs_style.css").read_text()

SECTION_TITLES = ("Dictation keys", "Language", "Speech model", "Start-up and power",
                  "Microphone", "While you dictate", "Typing your words", "Fine-tuning",
                  "Your Words", "Snippets", "Editing by voice", "Controlling your computer",
                  "Seeing your words as you talk", "Your Dictation Stats", "System check",
                  "Updates", "Backup")
SUBHEADINGS = ("Formatting", "Inserting text", "Accessibility", "Privacy", "AI",
               "Graphics card", "Typing setup", "GNOME extension", "Earlier settings",
               "Words per day, last 2 weeks")


def _labels_with(widget, style):
    """The name of every label under *widget* with the style class *style*:
    the words a screen reader says, without a card title's icon."""
    found = []
    if isinstance(widget, Gtk.Label) and widget.get_style_context().has_class(style):
        found.append(widget.get_accessible().get_name())
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            found += _labels_with(child, style)
    return found


def test_every_section_title_and_small_heading_has_its_style(prefs_window, monkeypatch):
    # Accessibility shows only where the desktop has the switch.
    from tuxtalk.desktop import a11y_switch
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
    assert "font-size: 130%" in _rule("section-title")
    assert "border-bottom: 1px solid" in _rule("subheading")


def test_each_card_is_a_framed_box_and_each_description_dimmer_than_its_name():
    card = CSS.split("frame.prefs-card {")[1].split("}")[0]
    assert "border-radius" in card and "background:" in card
    assert "font-weight: 600" in CSS.split("checkbutton.setting-name > label {")[1].split("}")[0]
    assert "#a0a0a0" in _rule("setting-description")


def test_every_setting_in_a_card_says_what_it_does(prefs_window, monkeypatch):
    """The line under each setting is what makes a tab readable at a glance."""
    from tuxtalk.desktop import a11y_switch
    monkeypatch.setattr(a11y_switch, "is_on", lambda: False)
    from gtk_text import widgets
    window = prefs_window().window
    # Outside the folds: in one, a name is often all a setting needs.
    names = [w for w in widgets(window) if w.get_style_context().has_class("setting-name")
             and w.get_ancestor(Fold) is None]
    assert len(names) >= 15
    for name in names:
        line = name.get_parent().description
        assert line.get_text(), name
