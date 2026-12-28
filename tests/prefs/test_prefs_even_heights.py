"""Every dropdown, number box and text box in Preferences and Help is one
height, and every button another, whatever sits beside it. The language
list stood a third taller than the other dropdowns (Arabic's font), the
number boxes taller still, and a button beside one of them stretched to
its height."""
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


@pytest.fixture
def font(request):
    """The desktop's font for one test, put back after it. A small one
    leaves the words shorter than the theme's minimum heights, which only
    a box whose minimum TuxTalk doesn't reset then shows."""
    gtk = Gtk.Settings.get_default()
    before = gtk.props.gtk_font_name
    if request.param:
        gtk.props.gtk_font_name = request.param
    yield
    gtk.props.gtk_font_name = before


@pytest.mark.parametrize("settings, font", [({}, None), ({"auto_languages": "en,ar"}, None),
                                            ({}, "Sans 8")],
                         ids=["detect", "two languages", "small font"], indirect=["font"])
def test_boxes_share_one_height_and_buttons_another(prefs_window, monkeypatch, settings, font):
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
