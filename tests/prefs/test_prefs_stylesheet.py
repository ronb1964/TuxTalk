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
        line = tab.get_property("border-bottom-color", state)
        assert line.alpha == 1 and _contrast(_rgb(line), _rgb(_shown_on(notebook))) >= 1.5
        assert tab.get_margin(state).left + tab.get_margin(state).right >= 2


def test_the_words_of_the_tabs_keep_their_place_when_another_is_opened(prefs_window):
    """The open tab's words were bolder, and so wider, than the closed ones':
    the row shifted with every click."""
    from gi.repository import Gtk

    def room(state):
        tab = _tab(notebook, state)
        sides = [getattr(tab, f"get_{part}")(state) for part in ("margin", "border", "padding")]
        return tab.get_property("font", state).to_string(), [
            (side.top, side.right, side.bottom, side.left) for side in sides]
    notebook = prefs_window().notebook
    assert room(Gtk.StateFlags.NORMAL) == room(Gtk.StateFlags.CHECKED)


def test_the_open_tabs_words_are_brighter_than_the_others(prefs_window):
    from gi.repository import Gtk
    notebook = prefs_window().notebook
    opened, closed = (
        notebook.get_tab_label(notebook.get_nth_page(number)).get_style_context()
        for number in (0, 1))
    assert opened.get_color(Gtk.StateFlags.NORMAL).red > closed.get_color(
        Gtk.StateFlags.NORMAL).red


def _contrast(rgb, background):
    """WCAG's contrast ratio of two (r, g, b) colours in 0..1."""
    def luminance(colour):
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in colour]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    light, dark = sorted((luminance(rgb), luminance(background)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _rgb(color):
    return color.red, color.green, color.blue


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


def _accent_texts(window):
    """(what, its colour, the background it's on) for text drawn in the
    accent: a section title, a subheading, a frame's label."""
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


# Desktop accents from black through dark ones to the light yellow.
ACCENTS = ["#000000", "#000080", "#1c2b5a", "#613583", "#a51d2d", "#3daee9", "#f6d32d"]


@pytest.mark.parametrize("accent", ACCENTS)
def test_text_in_the_accent_colour_is_readable_wherever_it_sits(prefs_window, accent):
    """A navy or dark purple desktop accent, darkened as the headings had
    it, was 1.2:1 to 2.3:1 on Preferences' background: hard to read. WCAG
    asks 4.5:1 for text."""
    window = prefs_window().window
    with _theme(window, f"@define-color theme_selected_bg_color {accent};"):
        for what, color, background in _accent_texts(window):
            ratio = _contrast((color.red, color.green, color.blue),
                              (background.red, background.green, background.blue))
            assert ratio >= 4.5, f"{accent}, {what}: {ratio:.1f}:1"


@pytest.mark.parametrize("accent", ACCENTS)
def test_the_line_under_the_open_tab_shows_whatever_the_accent(prefs_window, accent):
    """It says which tab is open: WCAG asks 3:1 of such a part."""
    from gi.repository import Gtk
    prefs = prefs_window()
    opened = Gtk.StateFlags.CHECKED
    with _theme(prefs.window, f"@define-color theme_selected_bg_color {accent};"):
        line = _tab(prefs.notebook, opened).get_property("border-bottom-color", opened)
        assert _contrast(_rgb(line), _rgb(_shown_on(prefs.notebook))) >= 3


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


def _pixel(widget, state, x):
    """The colour *x* pixels from *widget*'s left edge, halfway down, as GTK
    draws its background in *state*; outside it below 0."""
    import cairo
    from gi.repository import Gtk
    style = widget.get_style_context()
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 80, 40)
    style.save()
    style.set_state(state)
    Gtk.render_background(style, cairo.Context(surface), 10, 5, 60, 30)
    style.restore()
    surface.flush()
    blue, green, red = bytes(surface.get_data())[surface.get_stride() * 20 + 4 * (10 + x):][:3]
    return red, green, blue


def test_a_shadow_that_marks_the_keyboard_focus_or_a_found_setting_stays(prefs_window):
    """Fluent marks a focused button with nothing else, and the search's
    outline is one too, on a control that has lost the focus as well."""
    from gi.repository import Gtk
    window = prefs_window().window
    with _theme(window, "*:focus { box-shadow: inset 0 0 0 2px red; }"):
        for kind in (Gtk.Button, Gtk.Entry, Gtk.SpinButton):
            control = next(w for w in _all_widgets(window) if isinstance(w, kind))
            assert _pixel(control, Gtk.StateFlags.FOCUSED, 1) == (255, 0, 0), kind
            control.get_style_context().add_class("prefs-found")
            assert _pixel(control, Gtk.StateFlags.NORMAL, -1) == (0x8a, 0xb4, 0xf8), kind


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
