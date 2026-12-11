"""prefs_style.css must actually reach the widgets it styles.

In GTK3 a provider attached to a *window's* style context does not reach that
window's children — measured with a real widget: a child button kept the theme
default (50,50,50) under a window-scoped provider that set it red, and took the
colour correctly from a screen-wide one. Window-scoped, every rule in the file
except `window` silently does nothing.

So two things are required, and BOTH matter:

  1. install the provider screen-wide, so it reaches child widgets at all
  2. scope every selector to .talktype-prefs, so it styles only the windows
     that carry the class (Preferences and Help, ui_style.use_tuxtalk_style)
     and no other GTK window in the process

Half of this is worse than none: screen-wide with unscoped selectors would
repaint unrelated windows.
"""

import pathlib

import pytest
from conftest import unscoped_selectors

ROOT = pathlib.Path(__file__).resolve().parent.parent
CSS = ROOT / "src/tuxtalk/prefs_style.css"

SCOPE_CLASS = "talktype-prefs"


def test_every_selector_is_scoped_to_the_prefs_window():
    """An unscoped selector would repaint unrelated windows in this process."""
    unscoped = unscoped_selectors(CSS.read_text(), SCOPE_CLASS)
    assert not unscoped, (
        f"These selectors are not scoped to .{SCOPE_CLASS}, so once the "
        f"provider is installed screen-wide they would restyle every GTK "
        f"window in the process: {unscoped}"
    )


@pytest.mark.parametrize("css, unscoped", [
    (".talktype-prefs label, button { color: red; }", ["button"]),
    ("* { color: red; }", ["*"]),
    (".talktype-prefs-old label { color: red; }", [".talktype-prefs-old label"]),
    ("window:not(.talktype-prefs) { color: red; }", ["window:not(.talktype-prefs)"]),
    ("window.talktype-prefs { color: red; }", []),
    ("window.talktype-prefs:not(.dialog) label { color: red; }", []),
])
def test_the_scope_check_catches_each_unscoped_selector(css, unscoped):
    assert unscoped_selectors(css, SCOPE_CLASS) == unscoped


def test_stylesheet_reaches_the_widgets_inside_the_window(prefs_window):
    """A window-scoped provider never reaches child widgets: a label would
    keep the theme's colour instead of the sheet's #d4d4d4."""
    from gi.repository import Gtk
    from gtk_text import find
    label = find(prefs_window().window, Gtk.Label, "Paste Last Dictation:")
    color = label.get_style_context().get_color(Gtk.StateFlags.NORMAL)
    assert [round(c * 255) for c in (color.red, color.green, color.blue)] == [0xd4] * 3


def test_prefs_window_carries_the_scope_class(prefs_window):
    """Without the class, every scoped selector matches nothing."""
    assert prefs_window().window.get_style_context().has_class(SCOPE_CLASS)


def test_stylesheet_parses():
    """A syntax error would silently drop the rest of the file."""
    from gi.repository import Gtk

    provider = Gtk.CssProvider()
    try:
        provider.load_from_path(str(CSS))
    except Exception as exc:  # GLib.Error
        pytest.fail(f"prefs_style.css does not parse: {exc}")


def test_every_tab_has_an_outline_not_only_the_open_one(prefs_window):
    """Unselected tabs drew no edge at all, so on Breeze dark the row read
    as words run together, not tabs. GTK 3's tabs are CSS nodes, not
    widgets, so the style is read for the node path notebook > header >
    tabs > tab."""
    from gi.repository import Gtk
    notebook = prefs_window().notebook
    path = notebook.get_path().copy()
    for node in ("header", "tabs", "tab"):
        path.iter_set_object_name(path.append_type(Gtk.Widget), node)
    tab = Gtk.StyleContext()
    tab.set_screen(notebook.get_screen())
    tab.set_path(path)
    edge = tab.get_border(Gtk.StateFlags.NORMAL)
    assert edge.left >= 1 and edge.right >= 1 and edge.top >= 1


def _contrast(rgb, background):
    """WCAG's contrast ratio of two (r, g, b) colours in 0..1."""
    def luminance(colour):
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in colour]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    light, dark = sorted((luminance(rgb), luminance(background)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _shown_on(widget):
    """The background *widget*'s text is drawn on: its own, or the nearest
    widget's around it that has one."""
    from gi.repository import Gtk
    while widget is not None:
        background = widget.get_style_context().get_property("background-color",
                                                             Gtk.StateFlags.NORMAL)
        if background.alpha > 0:
            return background
        widget = widget.get_parent()
    raise AssertionError("nothing under it has a background")


def _checked_tab(notebook):
    """The selected tab's style: a CSS node, not a widget."""
    from gi.repository import Gtk
    path = notebook.get_path().copy()
    for node in ("header", "tabs", "tab"):
        path.iter_set_object_name(path.append_type(Gtk.Widget), node)
    tab = Gtk.StyleContext()
    tab.set_screen(notebook.get_screen())
    tab.set_path(path)
    tab.set_state(Gtk.StateFlags.CHECKED)
    return tab


def _accent_texts(window):
    """(what, its colour, the background it's on) for text drawn in the
    accent: a section title, a subheading, a frame's label, the selected tab."""
    from gi.repository import Gtk
    widgets = list(_all_widgets(window))
    for what in ("section-title", "subheading"):
        label = next(w for w in widgets if isinstance(w, Gtk.Label)
                     and w.get_style_context().has_class(what))
        yield what, label.get_style_context().get_color(Gtk.StateFlags.NORMAL), _shown_on(label)
    frame = next(w for w in widgets if isinstance(w, Gtk.Frame) and w.get_label_widget())
    label = frame.get_label_widget()
    yield "frame label", label.get_style_context().get_color(Gtk.StateFlags.NORMAL), \
        _shown_on(label)
    tab = _checked_tab(next(w for w in widgets if isinstance(w, Gtk.Notebook)))
    yield ("selected tab", tab.get_color(Gtk.StateFlags.CHECKED),
           tab.get_property("background-color", Gtk.StateFlags.CHECKED))


@pytest.mark.parametrize("accent", ["#000000", "#000080", "#1c2b5a", "#613583", "#a51d2d",
                                    "#3daee9", "#f6d32d"])
def test_text_in_the_accent_colour_is_readable_wherever_it_sits(prefs_window, accent):
    """A navy or dark purple desktop accent, darkened as the headings had
    it, was 1.2:1 to 2.3:1 on Preferences' background: hard to read, and
    mixed half with white, navy was still 3.8:1 on a selected tab. WCAG asks
    4.5:1 for text."""
    from gi.repository import Gtk
    window = prefs_window().window
    theme = Gtk.CssProvider()
    theme.load_from_data(f"@define-color theme_selected_bg_color {accent};".encode())
    screen = window.get_screen()
    Gtk.StyleContext.add_provider_for_screen(screen, theme, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    try:
        for what, color, background in _accent_texts(window):
            ratio = _contrast((color.red, color.green, color.blue),
                              (background.red, background.green, background.blue))
            assert ratio >= 4.5, f"{accent}, {what}: {ratio:.1f}:1"
    finally:
        Gtk.StyleContext.remove_provider_for_screen(screen, theme)


def _all_widgets(widget):
    """*widget* and everything inside it, including notebook pages not shown."""
    yield widget
    if hasattr(widget, "get_children"):
        for child in widget.get_children():
            yield from _all_widgets(child)
