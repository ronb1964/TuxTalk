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

from contextlib import contextmanager

import pytest
from conftest import unscoped_selectors
from gtk_colors import background, contrast, drawn, font, shown_on
from places import SRC

CSS = SRC / "prefs_style.css"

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


def _node(widget, names, state):
    """The style in *state* of the parts *names* of *widget*, each in the one
    before: a tab and a scrollbar's slider are CSS nodes, not widgets."""
    from gi.repository import Gtk
    path = widget.get_path().copy()
    for name in names:
        path.iter_set_object_name(path.append_type(Gtk.Widget), name)
    style = Gtk.StyleContext()
    style.set_screen(widget.get_screen())
    style.set_path(path)
    style.set_state(state)
    return style


def _tab(notebook, state):
    return _node(notebook, ("header", "tabs", "tab"), state)


def test_every_tab_has_a_line_of_its_own_not_only_the_open_one(prefs_window):
    """Closed tabs drew no edge at all, so on Breeze dark the row read as
    words run together, not tabs."""
    from gi.repository import Gtk
    notebook = prefs_window().notebook
    for state in (Gtk.StateFlags.NORMAL, Gtk.StateFlags.CHECKED):
        tab = _tab(notebook, state)
        assert tab.get_border(state).bottom >= 1
        line = drawn(tab, state, 30, 29)
        assert line.alpha == 1 and contrast(line, shown_on(notebook)) >= 1.5
        assert tab.get_margin(state).left + tab.get_margin(state).right >= 2


def test_the_words_of_the_tabs_keep_their_place_when_another_is_opened(prefs_window):
    """The open tab's words were bolder, and so wider, than the closed ones':
    the row shifted with every click."""
    from gi.repository import Gtk

    def room(state):
        tab = _tab(notebook, state)
        sides = [getattr(tab, f"get_{part}")(state) for part in ("margin", "border", "padding")]
        return [(side.top, side.right, side.bottom, side.left) for side in sides]
    notebook = prefs_window().notebook
    assert room(Gtk.StateFlags.NORMAL) == room(Gtk.StateFlags.CHECKED)
    opened, closed = (notebook.get_tab_label(notebook.get_nth_page(number)) for number in (0, 1))
    assert font(opened) == font(closed)


def test_the_open_tabs_words_are_brighter_than_the_others(prefs_window):
    from gi.repository import Gtk
    notebook = prefs_window().notebook
    opened, closed = (
        notebook.get_tab_label(notebook.get_nth_page(number)).get_style_context()
        for number in (0, 1))
    assert opened.get_color(Gtk.StateFlags.NORMAL).red > closed.get_color(
        Gtk.StateFlags.NORMAL).red


# Desktop accents from black through dark ones to the light yellow.
ACCENTS = ["#000000", "#000080", "#1c2b5a", "#613583", "#a51d2d", "#3daee9", "#f6d32d"]


@pytest.mark.parametrize("accent", ACCENTS)
def test_links_are_readable_whatever_the_accent(prefs_window, accent):
    """A navy or dark purple desktop accent was 1.2:1 to 2.3:1 on
    Preferences' background: hard to read. WCAG asks 4.5:1 for text."""
    from gi.repository import Gtk
    window = prefs_window().window
    link = next(w for w in _all_widgets(window) if isinstance(w, Gtk.LinkButton)).get_child()
    with _theme(window, f"@define-color theme_selected_bg_color {accent};"):
        text = link.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        assert contrast(text, shown_on(link)) >= 4.5


@pytest.mark.parametrize("accent", ACCENTS)
def test_the_line_under_the_open_tab_shows_whatever_the_accent(prefs_window, accent):
    """It says which tab is open: WCAG asks 3:1 of such a part."""
    from gi.repository import Gtk
    prefs = prefs_window()
    opened = Gtk.StateFlags.CHECKED
    with _theme(prefs.window, f"@define-color theme_selected_bg_color {accent};"):
        line = drawn(_tab(prefs.notebook, opened), opened, 30, 29)
        assert contrast(line, shown_on(prefs.notebook)) >= 3


@pytest.mark.parametrize("state", ["NORMAL", "PRELIGHT"])
def test_the_scrollbars_slider_shows_on_the_dark_page_and_on_a_white_list(prefs_window, state):
    """A light theme draws the lists of Words white."""
    from gi.repository import Gdk, Gtk
    window = prefs_window().window
    state = getattr(Gtk.StateFlags, state)
    slider = background(_node(window, ("scrollbar", "trough", "slider"), state), state)
    for page in (shown_on(window), Gdk.RGBA(1, 1, 1, 1)):
        assert slider.alpha == 1 and contrast(slider, page) >= 3


def test_a_light_themes_shadows_leave_no_white_edges(prefs_window):
    """Breeze under KDE's light colours draws light edges, most of them as
    shadows, which stayed on this dark window: a white line on every button
    and dropdown, under the tabs and beside the scrollbar."""
    prefs = prefs_window()
    for tab in ("dictation", "sound"):
        prefs.select_tab(tab)
        plain = _picture(prefs.window)
        with _theme(prefs.window, "notebook, header, tab, button, entry, spinbutton, check, "
                                  "trough, slider { box-shadow: inset 0 0 0 1px white; } "
                                  "scrollbar { border-left: 1px solid white; }"):
            assert _picture(prefs.window) == plain, tab


def test_a_shadow_that_marks_the_keyboard_focus_or_a_found_setting_stays(prefs_window):
    """Fluent marks a focused button with nothing else, and the search's
    outline is one too, on a control that has lost the focus as well."""
    from gi.repository import Gdk, Gtk
    window = prefs_window().window
    focused, red = Gtk.StateFlags.FOCUSED, Gdk.RGBA(1, 0, 0, 1)

    def first(kind):
        return next(w for w in _all_widgets(window) if isinstance(w, kind))
    with _theme(window, "*:focus { box-shadow: inset 0 0 0 9px red; }"):
        tick = _node(first(Gtk.CheckButton), ("check",), focused)
        assert drawn(tick, focused, 5, 15).equal(red)
        for kind in (Gtk.Button, Gtk.Entry, Gtk.SpinButton):
            style = first(kind).get_style_context()
            assert drawn(style, focused, 5, 15).equal(red), kind
            style.add_class("prefs-found")
            outline = drawn(style, Gtk.StateFlags.NORMAL, -1, 15)
            assert outline.equal(Gdk.RGBA(0x8a / 255, 0xb4 / 255, 0xf8 / 255, 1)), kind


@contextmanager
def _theme(window, css):
    """The desktop's theme with *css* added, for as long as this is open."""
    from gi.repository import Gtk
    provider = Gtk.CssProvider()
    provider.load_from_data(css.encode())
    screen = window.get_screen()
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_SETTINGS)
    try:
        yield
    finally:
        Gtk.StyleContext.remove_provider_for_screen(screen, provider)


def _picture(window):
    """The bytes of *window* as it's drawn now."""
    import cairo
    from gi.repository import Gtk
    while Gtk.events_pending():
        Gtk.main_iteration()
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, window.get_allocated_width(),
                                 window.get_allocated_height())
    window.draw(cairo.Context(surface))
    return bytes(surface.get_data())


def _all_widgets(widget):
    """*widget* and everything inside it, including notebook pages not shown."""
    yield widget
    if hasattr(widget, "get_children"):
        for child in widget.get_children():
            yield from _all_widgets(child)
