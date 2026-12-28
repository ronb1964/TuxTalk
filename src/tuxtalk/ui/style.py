"""What TuxTalk's windows share, in every process that opens one (the tray,
Preferences, the dictation service's floating labels):

- stylesheets on the screen (add_screen_css), the dropdowns' and Preferences'
  own look, the desktop's accent colour;
- the floating labels' painting and click-through windows;
- prepare_windows(): the dark theme, the emoji font and the window
  fitting (ui/window_fit.py);
- the Fold button.

One place, because no process inherits another's CSS or hooks, and a rule
written twice gets fixed in one copy and forgotten in the other.
"""

import ctypes
import math

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import GLib, Gtk, Gdk, GObject, Pango, PangoCairo

from tuxtalk.ui import window_fit
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.package_files import package_file

logger = setup_logger(__name__)

# GTK3 defaults ComboBox popups to "menu mode", which positions the list so the
# selected item sits on top of the button. On the Preferences window that means
# the Device popup opens over the Model row and hides it, which reads as a
# rendering glitch. List mode anchors the popup under the button instead.
#
# appears-as-list is a style property, deprecated since GTK 3.20 but still
# honoured in 3.24.52 (verified: the resolved value flips False -> True). If a
# future GTK drops it the popups revert to menu mode — cosmetic only, nothing
# stops working.
#
# X11 only. On Wayland GTK3 clamps the window-relative list position against
# the monitor's global work area, which pushes the popup off screen on a second
# monitor (GTK #6105, TuxTalk #9). Wayland gets _drop_down_below() instead.
_DROPDOWN_CSS = b"""
combobox {
    -GtkComboBox-appears-as-list: 1;
}
"""

# The color picker's preset swatches draw a checkmark on the SELECTED color.
# The theme draws that checkmark white, which is invisible on the white swatch.
# GTK already tags each swatch .light or .dark by its own luminance, so key off
# that: a near-black check on light swatches (white, amber…) and a near-white
# check on dark ones (black, purple…). The checkmark is a symbolic icon that
# follows the node's `color`, so setting `color` on the swatch and its overlay
# child recolors just the check.
_SWATCH_CSS = b"""
colorswatch.light,
colorswatch.light overlay {
    color: #141414;
}
colorswatch.dark,
colorswatch.dark overlay {
    color: #f5f5f5;
}
"""

# Set once apply_dropdown_list_style has run in this process: its realize
# hook must be added only once (add_screen_css already puts a sheet on once).
_installed = False


def is_x11(display):
    """Whether the Gdk *display* is X11 (XWayland included). By its GType
    name, so it needs no GdkX11 typelib: PyGObject calls the Python class
    X11Display, and checking that name for "GdkX11" kept list-style
    dropdowns off on X11 from 0.14.3 to 0.17."""
    gtype = getattr(type(display), "__gtype__", None)
    return gtype is not None and gtype.name == "GdkX11Display"


# The sheets add_screen_css has put on the screen in this process.
_sheets_on_screen = set()


def add_screen_css(css: bytes, priority=Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION) -> bool:
    """Put the stylesheet *css* on the default screen, once per process for
    each sheet. On the screen, as a provider on a window's own style context
    never reaches the widgets inside it. A sheet's rules reach every window
    of the process, so most scope theirs with a class of their own. The tray
    menu's and the dark theme's (_DARK_CSS) don't, on purpose. False
    when there is no screen (a headless run) or the sheet didn't load
    (logged): the window then opens in the theme's look rather than not at
    all."""
    if css in _sheets_on_screen:
        return True
    screen = Gdk.Screen.get_default()
    if screen is None:
        return False
    provider = Gtk.CssProvider()
    try:
        provider.load_from_data(css)
    except GLib.Error as e:
        logger.warning(f"A stylesheet didn't load: {e}")
        return False
    Gtk.StyleContext.add_provider_for_screen(screen, provider, priority)
    _sheets_on_screen.add(css)
    return True


# The floating labels' dark see-through box (screen_message, live text), the
# blue edge of one that brings news rather than a warning, and their text.
LABEL_FILL = (0.12, 0.12, 0.13, 0.94)
NEWS_EDGE = (0.45, 0.62, 0.90, 1.0)
LABEL_TEXT = (0.98, 0.93, 0.85, 1.0)
LABEL_TEXT_HEX = "#" + "".join(f"{round(c * 255):02x}" for c in LABEL_TEXT[:3])


def paint_label(cr, size, radius, edge, layout, text_at):
    """Paint a floating label on its see-through window: a dark box *size*
    (width, height) with corners of *radius*, an *edge* of that colour, and
    *layout*'s text at *text_at* (x, y), kept inside the box."""
    import cairo
    width, height = size
    cr.set_operator(cairo.OPERATOR_SOURCE)
    cr.set_source_rgba(0, 0, 0, 0)
    cr.paint()
    cr.set_operator(cairo.OPERATOR_OVER)
    rounded_box(cr, width, height, radius)
    cr.set_source_rgba(*LABEL_FILL)
    cr.fill_preserve()
    cr.set_source_rgba(*edge)
    cr.set_line_width(1.5)
    cr.stroke()
    cr.save()
    rounded_box(cr, width, height, radius)
    cr.clip()
    cr.move_to(*text_at)
    cr.set_source_rgba(*LABEL_TEXT)
    PangoCairo.show_layout(cr, layout)
    cr.restore()


def rounded_box(cr, width, height, radius):
    """Add a *width* x *height* box with corners of *radius* to *cr*'s path;
    half the height makes a pill."""
    cr.new_sub_path()
    cr.arc(width - radius, radius, radius, -math.pi / 2, 0)
    cr.arc(width - radius, height - radius, radius, 0, math.pi / 2)
    cr.arc(radius, height - radius, radius, math.pi / 2, math.pi)
    cr.arc(radius, radius, radius, math.pi, 3 * math.pi / 2)
    cr.close_path()


def never_focused(win):
    """Keep the popup *win*, floating over the app being dictated into,
    from taking the keyboard when it appears.

    Not taking the focus is enough for an X window manager, but Sway, and
    Hyprland after it, focus a popup the moment it appears unless its window
    type is one that never wants the keyboard (a tooltip, a menu, a
    notification...): the "Sending in 2 s" label took the keys, so the
    automatic Enter was refused and a held send's space went into the label.
    Tooltip is the type the recording indicator has always had on every
    desktop."""
    win.set_accept_focus(False)
    win.set_type_hint(Gdk.WindowTypeHint.TOOLTIP)


def click_through(win):
    """Make the popup *win* see-through where it isn't painted, never take
    the focus (never_focused), and let every click fall through to the
    window underneath: the recording indicator, the floating labels and the
    live text box sit over the app being dictated into, which must keep the
    keyboard."""
    import cairo
    _see_through(win)
    # An empty input region takes no clicks. None would remove the shape
    # instead, and then the whole transparent rectangle takes them.
    win.connect("realize", lambda w: w.input_shape_combine_region(cairo.Region()))


def _see_through(win):
    """Make the popup *win* see-through where it isn't painted, and never
    take the focus (never_focused)."""
    win.set_app_paintable(True)
    visual = win.get_screen().get_rgba_visual()
    if visual is not None:
        win.set_visual(visual)
    never_focused(win)


def boxed_popup(radius: int, takes_clicks: bool):
    """A floating popup drawn as a dark box with corners of *radius* and
    the blue edge of news, for widgets put in it: the click numbers, which
    every click goes through (click_through), and the Remember note, whose
    buttons *takes_clicks*. It never takes the keyboard and stays above the
    other windows."""
    win = Gtk.Window(type=Gtk.WindowType.POPUP)
    if takes_clicks:
        _see_through(win)
    else:
        click_through(win)
    win.set_keep_above(True)

    def draw(widget, cr):
        rounded_box(cr, widget.get_allocated_width(), widget.get_allocated_height(), radius)
        cr.set_source_rgba(*LABEL_FILL)
        cr.fill_preserve()
        cr.set_source_rgba(*NEWS_EDGE)
        cr.set_line_width(1.5)
        cr.stroke()
        return False
    win.connect("draw", draw)
    return win


def _match_menu_width(combo, allocation):
    """size-allocate handler: make a wrap-mode popup as wide as its button
    (GTK sizes it to the longest item). The menu hangs from the button's text,
    not its edge, so the inset comes off or it overhangs on the right."""
    acc = combo.get_popup_accessible()
    menu = acc.get_widget() if acc is not None else None
    if menu is None:
        return
    width = allocation.width
    child = combo.get_child()
    if child is not None:
        inset = child.get_allocation().x - allocation.x
        if 0 < inset < width:
            width -= inset
    if menu.get_size_request()[0] != width:
        menu.set_size_request(width, -1)


# On Wayland, lists longer than this open as a grid; see _drop_down_below.
_GRID_AFTER = 15
_GRID_COLUMNS = 3


def _drop_down_below(combo):
    """Give a combo a wrap width, so on Wayland its popup hangs below the button.

    Plain menu mode lines the selected item up over the button and fixes its
    scroll position after the compositor has placed it, which on KDE opens it
    squashed, with scroll arrows, until the mouse moves. In wrap mode GTK
    anchors the menu below the button and the compositor places it, right on
    any monitor. A long list (the 33 languages) gets columns: GTK doesn't
    scroll a wrap-mode menu to the current choice, and as a grid it all fits.
    A combo that already has a wrap width is left alone.
    """
    if combo.get_wrap_width() == 0:
        model = combo.get_model()
        rows = len(model) if model is not None else 0
        combo.set_wrap_width(_GRID_COLUMNS if rows > _GRID_AFTER else 1)
        combo.connect("size-allocate", _match_menu_width)


def one_column(combo):
    """Keep *combo*'s list in one column however long it is, still hanging
    below the button as _drop_down_below makes it: for lists whose labels
    are too long to stand three side by side (the dictation keys say what
    each one costs), which still fit on the screen as one column."""
    combo.set_wrap_width(1)
    combo.connect("size-allocate", _match_menu_width)


def _on_widget_realize(widget, *_args):
    """Emission hook for every widget's "realize": each ComboBox gets the
    Wayland drop-down before it can be clicked. True keeps the hook installed."""
    if isinstance(widget, Gtk.ComboBox):
        _drop_down_below(widget)
    return True


# The style class of the windows drawn in TuxTalk's own look (Preferences and
# Help). prefs_style.css must be installed for the whole screen to reach a
# window's children at all, so every selector in it is scoped to this class:
# it styles these windows and no other. Keep the two in step.
STYLE_CLASS = "talktype-prefs"


def use_tuxtalk_style(window):
    """Give *window* TuxTalk's own look (prefs_style.css), as Preferences and
    Help have: the stylesheet goes on the screen once per process, and
    *window* carries the class its selectors match. A sheet that can't be
    read leaves the theme's look, logged."""
    try:
        with open(package_file("prefs_style.css"), "rb") as sheet:
            css = sheet.read()
    except OSError as e:
        logger.warning(f"Couldn't read TuxTalk's stylesheet: {e}")
        return
    if add_screen_css(css):
        window.get_style_context().add_class(STYLE_CLASS)


# The keys that scroll a page while something on it has the focus. A
# selectable label would move its cursor on most of them, or move the focus
# away.
_SCROLL_KEYS = {
    Gdk.KEY_Page_Down: Gtk.ScrollType.PAGE_FORWARD,
    Gdk.KEY_Page_Up: Gtk.ScrollType.PAGE_BACKWARD,
    Gdk.KEY_Down: Gtk.ScrollType.STEP_FORWARD,
    Gdk.KEY_Up: Gtk.ScrollType.STEP_BACKWARD,
    Gdk.KEY_End: Gtk.ScrollType.END,
    Gdk.KEY_Home: Gtk.ScrollType.START,
}


def scroll_with_keys(_widget, event, scrolled):
    """A key-press handler: a scrolling key scrolls *scrolled* (a page of
    Help or of the Voice Commands window, whose text has the focus). With
    Ctrl or Shift it's the text's own: Shift+Down extends a selection."""
    scroll = _SCROLL_KEYS.get(event.keyval)
    if scroll is None or event.state & (Gdk.ModifierType.CONTROL_MASK
                                        | Gdk.ModifierType.SHIFT_MASK):
        return False
    scrolled.emit("scroll-child", scroll, False)
    return True


def selectable_text(label):
    """Make *label* selectable, so Tab and a screen reader reach its text,
    without all of it highlighted each time it takes the focus."""
    label.set_selectable(True)
    label.connect_after("grab-focus", lambda lbl: lbl.select_region(0, 0))


# For a theme that names no accent: a plain green, the same in the recording
# indicator and in Preferences' preview of it.
FALLBACK_ACCENT = (0x4c / 255, 0xaf / 255, 0x50 / 255)


def desktop_accent_rgb():
    """The desktop theme's accent color as (r, g, b) in 0..1: what the
    recording indicator paints in "System accent" mode, and what
    Preferences' swatch shows for it."""
    accent = _accent_rgb()
    if accent is None:
        return FALLBACK_ACCENT
    of_dark_theme, desktops = _dark.accent or (None, None)
    # A theme that names no accent of its own has none to go back to.
    return (desktops or FALLBACK_ACCENT) if accent == of_dark_theme else accent


def apply_dropdown_list_style():
    """Install shared screen-wide GTK styling: ComboBox popups drop down below
    the button (not over it), through list mode on X11 and the wrap path on
    Wayland; and color-picker swatch checkmarks contrast with the swatch color
    so the selection is visible on white and black alike.

    Safe to call more than once; only the first call installs anything. Never
    raises — a styling failure must not stop a window from opening.
    """
    global _installed
    if _installed:
        return

    screen = Gdk.Screen.get_default()
    if screen is None:
        # No display (headless run). Nothing to style.
        return

    try:
        # X11 is the one backend where GTK3 places list popups right.
        list_mode = is_x11(screen.get_display())
        if not add_screen_css(_DROPDOWN_CSS + _SWATCH_CSS if list_mode else _SWATCH_CSS):
            return
        if not list_mode:
            # One hook for the whole process catches every combo, including
            # ones built later, so no window has to remember to opt in.
            GObject.add_emission_hook(Gtk.Widget, "realize", _on_widget_realize)
        _installed = True
    except Exception as e:
        logger.warning(f"Could not apply dropdown list style: {e}")


def forward_combo_scroll(combo):
    """Make scrolling over a ComboBox scroll the *page*, not change the combo.

    GTK ComboBoxes eat scroll events to cycle their selection. Swallowing the
    event alone would also stop the page scrolling while the pointer is over
    a dropdown, so the scroll is forwarded to the nearest ScrolledWindow
    ancestor, and True is still returned so the combo's value never changes.
    """
    def _on_scroll(widget, event):
        """Scroll the page the combo sits in, never the combo's own value."""
        sw = widget.get_ancestor(Gtk.ScrolledWindow)
        adj = sw.get_vadjustment() if sw is not None else None
        if adj is not None:
            step = adj.get_step_increment()
            if not step or step <= 0:
                step = 40.0
            direction = event.direction
            if direction == Gdk.ScrollDirection.UP:
                adj.set_value(adj.get_value() - step)
            elif direction == Gdk.ScrollDirection.DOWN:
                adj.set_value(adj.get_value() + step)
            elif direction == Gdk.ScrollDirection.SMOOTH:
                ok, _dx, dy = event.get_scroll_deltas()
                if ok:
                    adj.set_value(adj.get_value() + dy * step)
        return True  # never let the combo change its value on scroll

    combo.connect("scroll-event", _on_scroll)


def plain_line(widget):
    """Pango attributes that hold text in *widget* to the height of a line
    of plain text in its font, and that height in pixels. The fonts for
    Arabic, Thai and Hindi leave far more room above and below their
    letters, which made a row naming those languages taller than the rest;
    their letters still fit, centred."""
    line = widget.create_pango_layout("Ag").get_pixel_size()[1]
    attributes = Pango.AttrList()
    attributes.insert(Pango.attr_line_height_new_absolute(line * Pango.SCALE))
    return attributes, line


def even_rows(combo):
    """Make each row of *combo*, a ComboBoxText, as tall as a line of plain
    text (plain_line). GTK sizes a dropdown to its tallest row: the language
    list stood a third taller than every other dropdown."""
    attributes, line = plain_line(combo)
    cell = combo.get_cells()[0]
    cell.props.attributes = attributes
    # The mix of fonts in one row still passes the line by a few pixels.
    cell.set_fixed_size(-1, line + 2 * cell.props.ypad)


# The amber of TuxTalk's warnings (an unsafe setting, a backup never saved,
# dictations in a report's log).
WARNING_AMBER = "#e6aa3c"
# The red of an error's text: the usual ones are under 4.5:1 on dark grey.
ERROR_RED = "#ff7b7b"


EMOJI_FONT = package_file("fonts", "tuxtalk-emoji.ttf")


def load_emoji_font():
    """Give this process TuxTalk's own emoji (packaging/build-emoji-font.py),
    so they show on a computer without an emoji font too: there they were
    boxes with the character's code in them (issue #19, Mint). Only this
    process sees the font; nothing is installed. Before the first window,
    so GTK's font list has it."""
    try:
        fontconfig = ctypes.CDLL("libfontconfig.so.1")
    except OSError as e:
        logger.warning(f"No fontconfig to give TuxTalk's emoji font to: {e}")
        return
    fontconfig.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    if not fontconfig.FcConfigAppFontAddFile(None, EMOJI_FONT.encode()):
        logger.warning(f"Couldn't load TuxTalk's emoji font from {EMOJI_FONT}")


def framed_dialog(title, size, heading, intro, parent=None):
    """A modal dialog, centred and kept above, its content area padded and
    opening with *heading* in large bold over *intro*: (dialog, content
    area). Both hotkey tests' windows start this way."""
    dialog = Gtk.Dialog(title=title, transient_for=parent)
    dialog.set_default_size(*size)
    dialog.set_modal(True)
    dialog.set_position(Gtk.WindowPosition.CENTER)
    dialog.set_keep_above(True)
    content = dialog.get_content_area()
    content.set_margin_top(20)
    content.set_margin_bottom(20)
    content.set_margin_start(25)
    content.set_margin_end(25)
    content.set_spacing(15)
    instructions = Gtk.Label(xalign=0)
    instructions.set_markup(f'<span size="large"><b>{heading}</b></span>\n\n{intro}')
    content.pack_start(instructions, False, False, 0)
    return dialog, content


def animations_on() -> bool:
    """Whether the desktop allows animations (GNOME's and KDE's reduced
    motion turn them off): a fade or a pulse is shown in its final state
    when not."""
    settings = Gtk.Settings.get_default()
    return settings is None or bool(settings.get_property("gtk-enable-animations"))


# What GTK's dark themes leave under 4.5:1 on their own window grey: the link
# blue (3.3:1) and the text over a progress bar.
_DARK_CSS = b"""
*:link,
*:visited,
button.link > label {
    color: #78aeed;
}
progressbar > text {
    color: @theme_fg_color;
}
"""


class _Darkening:
    """What this process has done to stay dark."""

    swapped = False     # the theme was replaced: once is all there is to try
    accent = None       # (what asking for dark made of it, the desktop's own)
    hook = None         # the emission hook watching for new windows


_dark = _Darkening()


def _theme_color(name):
    """The theme's named color *name* as a Gdk.RGBA, or None."""
    found, rgba = Gtk.Label().get_style_context().lookup_color(name)
    return rgba if found else None


def _accent_rgb():
    """The theme's accent color as (r, g, b), or None."""
    color = _theme_color("theme_selected_bg_color")
    return None if color is None else (color.red, color.green, color.blue)


def _theme_is_light():
    """Whether the windows of this process would be drawn light. A theme
    that doesn't say counts as light: GTK's own dark one is safe to use."""
    bg = _theme_color("theme_bg_color")
    return bg is None or 0.299 * bg.red + 0.587 * bg.green + 0.114 * bg.blue > 0.5


def prefer_dark_theme():
    """Draw this process's windows dark: TuxTalk is a dark-themed app, and its
    own backgrounds and text colors are picked for that.

    Asking the theme for its dark variant isn't enough everywhere: a theme may
    have none, and KDE's light color scheme recolors Breeze's dark one light.
    Dark backgrounds then got the theme's dark text. GTK's own theme is used
    instead. TuxTalk's stylesheets keep the desktop's accent color; GTK's
    widgets then show their own blue. A GTK_THEME set by the user still wins
    over both.
    """
    settings = Gtk.Settings.get_default()
    if settings is None:
        return
    accent = _accent_rgb()
    settings.set_property("gtk-application-prefer-dark-theme", True)
    if not _dark.swapped and _theme_is_light():
        _use_gtk_dark_theme(settings)
        _dark.swapped = True
    if not _theme_is_light():
        add_screen_css(_DARK_CSS)
    # The recording indicator paints the accent the desktop shows, which the
    # dark variant may darken until it's hard to see.
    if _dark.accent is None and accent != _accent_rgb():
        _dark.accent = (_accent_rgb(), accent)


def _stay_dark():
    """Look again: KDE can switch to light colors while TuxTalk runs, and
    loads them over the theme. The other way round needs nothing, as GTK's
    dark theme stays until TuxTalk restarts."""
    if not _dark.swapped and _theme_is_light():
        prefer_dark_theme()


def _on_window_realize(widget, *_args):
    """Emission hook for every widget's "realize": a new window is checked
    before it shows, and again whenever its style changes while it's open
    (later, since a theme can't be swapped from inside that signal). True
    keeps the hook installed."""
    if isinstance(widget, Gtk.Window) and widget.get_window_type() == Gtk.WindowType.TOPLEVEL:
        _stay_dark()
        widget.connect("style-updated", lambda _window: GLib.idle_add(_stay_dark))
    return True


def keep_windows_dark():
    """prefer_dark_theme() now, and again for a desktop that turns light
    later. Safe to call again."""
    prefer_dark_theme()
    if _dark.hook is None:
        _dark.hook = GObject.add_emission_hook(Gtk.Widget, "realize", _on_window_realize)


def _use_gtk_dark_theme(settings):
    """Swap the theme for GTK's own dark one, or its dark high-contrast one."""
    if settings.get_property("gtk-theme-name").startswith("HighContrast"):
        settings.set_property("gtk-theme-name", "HighContrastInverse")
        return
    accent = {name: _theme_color(name)
              for name in ("theme_selected_bg_color", "theme_selected_fg_color")}
    settings.set_property("gtk-theme-name", "Adwaita")
    add_screen_css("".join(f"@define-color {name} {color.to_string()};\n"
                           for name, color in accent.items() if color).encode())


def prepare_windows():
    """What every TuxTalk process does before its first window: the dark
    theme, emoji that show everywhere, and windows that fit the screen."""
    keep_windows_dark()
    load_emoji_font()
    window_fit.fit_windows_to_screen()


# Onboarding screens that scroll. While there's more below, the bottom edge of
# the text fades into a shadow (GTK draws the "undershoot" only then) and a
# "More below" bar sits above the buttons.
_MORE_BELOW_CSS = b"""
scrolledwindow.tt-more-scroll undershoot.bottom {
    background-image: linear-gradient(to top, @theme_bg_color, alpha(@theme_bg_color, 0));
    background-size: 100% 40px;
    background-position: bottom;
    background-repeat: no-repeat;
}
/* The theme's own text colour: accent-blue text on the accent tint was
   unreadable on GNOME's dark theme. */
button.tt-more-below,
button.tt-more-below label {
    color: @theme_fg_color;
}
button.tt-more-below {
    background-image: none;
    background-color: alpha(@theme_selected_bg_color, 0.25);
    border: 1px solid @theme_selected_bg_color;
    border-radius: 6px;
    padding: 2px 12px;
    font-weight: bold;
}
button.tt-more-below:hover {
    background-color: alpha(@theme_selected_bg_color, 0.4);
}
"""


def more_below_bar(scrolled, label=None, tooltip=None):
    """Make it obvious that `scrolled` has more to read, and return a
    "▼ More below ▼" bar to pack just above the window's buttons.

    GTK's scrollbar hides until the mouse moves over it, so an onboarding
    screen that ends neatly at the window's edge looks finished, and people
    clicked "Set it up" without seeing what was below. So:
    the scrollbar is always shown, the bottom edge fades while there's more,
    and the bar shows only while there's more. Clicking it scrolls down most
    of a page. It keeps its height when hidden, so nothing jumps around.
    *label* and *tooltip* replace the bar's own words.
    """
    label = label or tr("More below: scroll down to see everything")
    tooltip = tooltip or tr("There's more on this page")
    scrolled.set_overlay_scrolling(False)
    scrolled.get_style_context().add_class("tt-more-scroll")
    add_screen_css(_MORE_BELOW_CSS)

    button = Gtk.Button(label=f"▼  {label}  ▼")
    button.get_style_context().add_class("tt-more-below")
    button.set_relief(Gtk.ReliefStyle.NONE)
    button.set_halign(Gtk.Align.CENTER)
    button.set_margin_top(6)
    button.set_margin_bottom(2)
    button.set_tooltip_text(tooltip)
    adj = scrolled.get_vadjustment()

    def more_to_see():
        # A few pixels of slack: the last bit is the content's bottom margin.
        return adj.get_value() + adj.get_page_size() < adj.get_upper() - 8

    def update(*_args):
        # set_child_visible hides it but keeps its height in the layout.
        button.set_child_visible(more_to_see())

    def scroll_down(_button):
        adj.set_value(min(adj.get_value() + adj.get_page_size() * 0.8,
                          adj.get_upper() - adj.get_page_size()))

    button.connect("clicked", scroll_down)
    adj.connect("value-changed", update)
    adj.connect("changed", update)  # the content or the window was resized
    update()
    return button


class Fold(Gtk.Box):
    """Settings most people never need, closed behind a button that names
    them, with a short dim summary beside it. The button opens them right
    below and turns into *hide_label*.

    GTK's expander puts a small arrow by the title, which is easy to miss,
    so every fold in TuxTalk is one of these. Put the
    settings in .content (a Gtk.Grid). on_toggle(opening) runs after each
    open or close, for scrolling the settings into view.
    """

    def __init__(self, show_label, hide_label, title, on_toggle=None):
        """A closed fold: a button reading *show_label* (*hide_label* once
        open) with the summary beside it, and its settings in a grid that
        slides open below. *title* names what it holds ("Fine-tuning"), as
        Preferences' search shows it. *on_toggle* gets True or False each
        time it opens or closes."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._labels = (show_label, hide_label)
        self.title = title
        self._on_toggle = on_toggle
        self.header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.button = Gtk.Button(label=show_label)
        self.button.connect("clicked", lambda _b: self.set_open(not self.is_open()))
        self.summary = Gtk.Label(xalign=0)
        self.summary.set_line_wrap(True)
        self.header.pack_start(self.button, False, False, 0)
        self.header.pack_start(self.summary, False, False, 0)
        # A revealer, not a hidden widget: the window's show_all() leaves it closed.
        self.revealer = Gtk.Revealer()
        self.revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.revealer.set_transition_duration(150)
        self.content = Gtk.Grid(column_spacing=10, row_spacing=10)
        self.content.set_margin_top(10)
        self.content.set_margin_start(20)
        self.revealer.add(self.content)
        self.pack_start(self.header, False, False, 0)
        self.pack_start(self.revealer, False, False, 0)
        self.set_summary("")

    def is_open(self):
        return self.revealer.get_reveal_child()

    def set_open(self, opening):
        if opening == self.is_open():
            return
        self.revealer.set_reveal_child(opening)
        self.button.set_label(self._labels[opening])
        if self._on_toggle is not None:
            self._on_toggle(opening)

    def set_summary(self, markup, dim=True):
        """*dim* False for a warning, which must not fade into the background.
        A screen reader hears it with the button, as its description."""
        self.summary.set_markup(markup)
        self.summary.set_opacity(0.65 if dim else 1.0)
        self.button.get_accessible().set_description(self.summary.get_text())
