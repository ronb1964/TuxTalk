"""Every dropdown, number box and text box in Preferences and Help is one
height, and every button another, whatever sits beside it. The language
list stood a third taller than the other dropdowns (Arabic's font), the
number boxes taller still, and a button beside one of them stretched to
its height. A tickbox is the theme's own size."""
import pytest
from gi.repository import Gtk

from gtk_text import find, is_shown, widgets
from tuxtalk.ui.style import Fold


def _settle():
    while Gtk.events_pending():
        Gtk.main_iteration()


def _inside(widget, kinds):
    parent = widget.get_parent()
    while parent is not None:
        if isinstance(parent, kinds):
            return True
        parent = parent.get_parent()
    return False


def _kind(widget):
    """"box" for a dropdown, number box or text box, "button" for a button
    (not a tickbox, a link, a dropdown's or number box's own parts, or one
    of Help's search results, which are cards)."""
    if isinstance(widget, (Gtk.ComboBox, Gtk.SpinButton)):
        return "box"
    if isinstance(widget, Gtk.Entry):
        return None if _inside(widget, (Gtk.ComboBox, Gtk.SpinButton)) else "box"
    if not isinstance(widget, Gtk.Button) or isinstance(widget, (Gtk.CheckButton, Gtk.LinkButton)):
        return None
    if _inside(widget, (Gtk.ComboBox, Gtk.SpinButton)):
        return None
    look = widget.get_style_context()
    return None if look.has_class("link") or look.has_class("tt-result") else "button"


def _heights(window, found):
    """Add the height of every box and button *window* shows, on each of its
    notebook's tabs with every fold open, to *found*: {kind: {height: names}}."""
    for widget in widgets(window):
        if isinstance(widget, Fold):
            widget.revealer.set_transition_duration(0)
            widget.set_open(True)
    notebook = find(window, Gtk.Notebook)
    for number in range(notebook.get_n_pages()):
        notebook.set_current_page(number)
        _settle()
        for widget in widgets(notebook.get_nth_page(number)):
            kind = _kind(widget)
            if kind is None or not is_shown(widget) or not widget.get_mapped():
                continue
            height = widget.get_allocated_height()
            name = f"{type(widget).__name__} {widget.get_label() if kind == 'button' else ''}"
            found[kind].setdefault(height, []).append(name.strip())
            if kind == "button":
                assert height == widget.get_preferred_height()[1], \
                    f"{name} stretched to {height} px by what's beside it"


@pytest.mark.parametrize("settings", [{}, {"auto_languages": "en,ar"}],
                         ids=["detect", "two languages"])
def test_boxes_share_one_height_and_buttons_another(prefs_window, monkeypatch, settings):
    from tuxtalk import config
    from tuxtalk.help import dialog as help_dialog
    window = prefs_window(**settings).window
    window.show_all()
    found = {"box": {}, "button": {}}
    _heights(window, found)
    monkeypatch.setattr(config, "load_config", config.Settings)
    help_window = help_dialog.show_help_dialog()
    try:
        _settle()
        _heights(help_window, found)
    finally:
        help_window.destroy()
    assert len(found["box"]) == 1, found["box"]
    assert len(found["button"]) == 1, found["button"]
    (box,), (button,) = found["box"], found["button"]
    assert box > button


def _words_at(tickbox):
    """How far into *tickbox* its words start: past its box and the gaps."""
    return tickbox.get_child().get_allocation().x - tickbox.get_allocation().x


def test_tickboxes_are_the_themes_size_with_their_lines_under_their_words(prefs_window):
    """A tickbox in Preferences stood half again as big as the theme's own
    (24 px against 16) once everything around it got smaller, and the line
    saying what the setting does started left of its words."""
    plain = Gtk.Window()
    theirs = Gtk.CheckButton(label="Theirs")
    plain.add(theirs)
    window = prefs_window().window
    try:
        plain.show_all()
        window.show_all()
        _settle()
        expected = _words_at(theirs)
        described = [w for w in widgets(window) if isinstance(w, Gtk.CheckButton)
                     and hasattr(w.get_parent(), "description") and w.get_mapped()]
        assert described
        for tickbox in described:
            assert _words_at(tickbox) == expected, tickbox.get_label()
            assert tickbox.get_parent().description.get_margin_start() == expected, \
                tickbox.get_label()
    finally:
        plain.destroy()
