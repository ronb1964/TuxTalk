"""Every dropdown, number box and text box in Preferences and Help is one
height, and every button another, whatever sits beside it. The language
list stood a third taller than the other dropdowns (Arabic's font), the
number boxes taller still, and a button beside one of them stretched to
its height."""
import pytest
from gi.repository import Gtk

from gtk_text import find, is_shown, widgets
from tuxtalk import config
from tuxtalk.help import dialog as help_dialog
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


def _measure(widget, found):
    """Add *widget*'s height to *found* if it is a box or a button shown."""
    kind = _kind(widget)
    if kind is None or not is_shown(widget) or not widget.get_mapped():
        return
    height = widget.get_allocated_height()
    name = f"{type(widget).__name__} {widget.get_label() if kind == 'button' else ''}".strip()
    found[kind].setdefault(height, []).append(name)
    if kind == "button":
        assert height == widget.get_preferred_height()[1], \
            f"{name} stretched to {height} px by what's beside it"
    else:   # the minimum counts the widget's margins, its allocation doesn't
        least = widget.get_preferred_height()[0] - widget.get_margin_top() - widget.get_margin_bottom()
        assert height >= least, f"{name} squeezed to {height} px"


def _heights(window, found):
    """Add the height of every box and button *window* shows, on each of its
    notebook's tabs with every fold open and above the tabs (the search
    box), to *found*: {kind: {height: names}}."""
    for widget in widgets(window):
        if isinstance(widget, Fold):
            widget.revealer.set_transition_duration(0)
            widget.set_open(True)
    notebook = find(window, Gtk.Notebook)
    for number in range(notebook.get_n_pages()):
        notebook.set_current_page(number)
        _settle()
        for widget in widgets(notebook.get_nth_page(number)):
            _measure(widget, found)
    for widget in widgets(window):
        if not _inside(widget, Gtk.Notebook):
            _measure(widget, found)


@pytest.fixture
def font(request):
    """The desktop's font for one test, or the one it has. A small one
    leaves the words shorter than the theme's minimum heights, which only
    a box whose minimum TuxTalk doesn't reset then shows. Reset after, so
    the desktop's own setting counts again."""
    if not request.param:
        yield
        return
    gtk = Gtk.Settings.get_default()
    gtk.props.gtk_font_name = request.param
    yield
    gtk.reset_property("gtk-font-name")


@pytest.mark.parametrize("settings, font", [({}, None), ({"auto_languages": "en,ar"}, None),
                                            ({"auto_languages": "en,ar"}, "DejaVu Sans 8")],
                         ids=["detect", "two languages", "two languages, small font"],
                         indirect=["font"])
def test_boxes_share_one_height_and_buttons_another(prefs_window, monkeypatch, settings, font):
    """Preferences and Help measured together: a box in one is as tall as a
    box in the other, as both windows share the stylesheet."""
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
    kinds = {name for names in found["box"].values() for name in names}
    assert {"ComboBoxText", "SpinButton", "SearchEntry"} <= kinds, kinds
    assert len(found["box"]) == 1, found["box"]
    assert len(found["button"]) == 1, found["button"]
    (box,), (button,) = found["box"], found["button"]
    assert box > button
