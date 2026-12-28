"""Preferences' headings and cards stand out from the settings in them.

Plain bold headings ran together with the settings, so a page read as a
blur of words. Every card's title is drawn by prefs_tab.Page.card, every
small heading by prefs_tab.subheading, and each setting's name and the line
saying what it does by prefs_tab.setting, all with style classes that
prefs_style.css colours and sizes.
"""

from gi.repository import Gtk
from gtk_text import widgets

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


def _first(window, style):
    return next(w for w in widgets(window) if w.get_style_context().has_class(style))


def _font(widget):
    """The size and weight *widget*'s words are drawn in."""
    font = widget.get_style_context().get_property("font", Gtk.StateFlags.NORMAL)
    return font.get_size(), font.get_weight()


def _color(widget, name="color"):
    return widget.get_style_context().get_property(name, Gtk.StateFlags.NORMAL)


def test_a_title_is_larger_and_bolder_than_the_settings_under_it(prefs_window):
    window = prefs_window().window
    title, name, line = (_first(window, style) for style in (
        "section-title", "setting-name", "setting-description"))
    size, weight = _font(title)
    assert size > _font(name)[0] and weight > _font(name)[1]
    assert _font(name)[0] > _font(line)[0] and _font(name)[1] > _font(line)[1]
    assert _color(name).red > _color(line).red


def test_a_small_heading_is_bolder_than_the_settings_and_has_a_line_under_it(prefs_window):
    """Bold alone ran together with the settings around it."""
    heading = _first(prefs_window().window, "subheading")
    beside = Gtk.Label(label="Period at the end")
    heading.get_parent().add(beside)
    assert _font(heading)[1] > _font(beside)[1]
    assert _color(heading).red > _color(beside).red
    assert heading.get_style_context().get_border(Gtk.StateFlags.NORMAL).bottom >= 1


def test_a_card_is_set_apart_by_its_background_alone(prefs_window):
    window = prefs_window().window
    card = _first(window, "prefs-card")
    assert _color(card, "background-color").red > _color(window, "background-color").red
    edge = card.get_style_context().get_border(Gtk.StateFlags.NORMAL)
    assert (edge.top, edge.right, edge.bottom, edge.left) == (0, 0, 0, 0)


def test_every_setting_in_a_card_says_what_it_does(prefs_window, monkeypatch):
    """The line under each setting is what makes a tab readable at a glance."""
    from tuxtalk.desktop import a11y_switch
    monkeypatch.setattr(a11y_switch, "is_on", lambda: False)
    window = prefs_window().window
    names = [w for w in widgets(window) if w.get_style_context().has_class("setting-name")]
    lines = _labels_with(window, "setting-description")
    assert len(names) >= 15 and len(lines) >= len(names)
