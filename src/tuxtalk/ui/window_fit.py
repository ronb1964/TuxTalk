"""Every TuxTalk window fitted to the screen it opens on: no taller than
the screen's usable height, so its buttons stay clear of the edge and of
docks Wayland doesn't report, its content scrolled when it's taller. One
hook (fit_windows_to_screen) fits each window as it's created, so none has
to remember to; the rest measures the screen for windows that size
themselves (workarea_height, width_on_screen).
"""


import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GObject

from tuxtalk.desktop import detect as desktop_detect
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)


# The share of the screen's height a window may count on, whatever the work
# area says. Under Wayland GTK 3 isn't told about panels and docks, so the work
# area is the whole screen: on Pop!_OS at 1280x800, Setup Complete filled it
# and its buttons sat behind COSMIC's dock (in the VM). Three quarters is
# also as tall as COSMIC opens a window, title bar included; asked for more,
# it cut the bottom off.
USABLE_SHARE = 0.75


def _usable_height(monitor):
    return min(monitor.get_workarea().height, int(monitor.get_geometry().height * USABLE_SHARE))


def _monitor_for(near):
    """The monitor showing window *near* (it has to be on screen). Without
    one, the shortest monitor: a window with no parent may open on any of
    them, and Wayland says which only once it's shown, after it's sized (on
    Sway with two monitors, Setup Complete opened sized for the taller one,
    its buttons below the shorter one's edge). None when there's no
    monitor."""
    display = Gdk.Display.get_default()
    if display is None:
        return None
    shown = near.get_window() if near is not None else None
    if shown is not None:
        return display.get_monitor_at_window(shown)
    monitors = [display.get_monitor(i) for i in range(display.get_n_monitors())]
    return min(monitors, key=_usable_height, default=None)


def workarea_height(near=None):
    """A cautious usable height, in logical pixels, of the monitor for window
    *near* (_monitor_for); None when unknown."""
    try:
        monitor = _monitor_for(near)
        return _usable_height(monitor) if monitor is not None else None
    except Exception as e:
        logger.warning(f"Couldn't read the screen's usable height: {e}")
        return None


def workarea_width():
    """The usable width, in logical pixels, of the narrowest monitor (a
    window may open on any; _monitor_for picks the shortest, which beside a
    portrait screen is the wide one); None when unknown."""
    try:
        display = Gdk.Display.get_default()
        if display is None:
            return None
        monitors = [display.get_monitor(i) for i in range(display.get_n_monitors())]
        return min((m.get_workarea().width for m in monitors if m is not None), default=None)
    except Exception as e:
        logger.warning(f"Couldn't read the screen's usable width: {e}")
        return None


# What's left beside a window on a screen narrower than the window wants.
_SCREEN_MARGIN_PX = 40


def width_on_screen(wanted):
    """*wanted*, or the narrowest screen's usable width less a margin when
    that is less (large text, a small or portrait screen)."""
    screen = workarea_width()
    if screen and wanted > screen - _SCREEN_MARGIN_PX:
        return screen - _SCREEN_MARGIN_PX
    return wanted


def fit_dialog_to_screen(dialog, width, desired_height):
    """Open a dialog *width* wide and *desired_height* tall (below 0: as tall
    as its content), resizable. Onboarding dialogs are tall; on a short
    screen fit_window_to_screen takes the height down when the window is
    created, and content in a Gtk.ScrolledWindow then scrolls instead of
    running the buttons off the screen."""
    dialog.set_resizable(True)
    dialog.set_default_size(width, desired_height if desired_height > 0 else -1)


# What the desktop's title bar adds above a window when it draws one; GTK
# sizes the window without it. When GTK draws the title bar itself (its
# "csd" windows, as on COSMIC and GNOME), it's already in the size.
_TITLE_BAR = 40


def fit_window_to_screen(window):
    """Keep *window* no taller than workarea_height() less its title bar, so
    its buttons stay clear of the screen's edge and of docks Wayland doesn't
    report (About and Setup Complete sat behind COSMIC's dock at 1280x800).

    A window whose content can't shrink that far gives up height from the
    scrolling areas it has (_shrink_scrollers), and if that isn't enough
    its content goes in one (_scroll_body); a dialog's own button row stays
    below it, always in view. Called for every window by
    fit_windows_to_screen(). Measured on the monitor of the window's parent,
    or for a window without one the shortest (_monitor_for). Never raises: a
    window that doesn't fit beats one that doesn't open."""
    try:
        avail = workarea_height(window.get_transient_for())
        if not avail or window.is_maximized():
            return
        drawn_by_gtk = window.get_style_context().has_class("csd")
        cap = avail if drawn_by_gtk else avail - _TITLE_BAR
        _shrink_scrollers(window, cap)
        # Measured before the content goes in a scrolling area, which asks for
        # a wrapping label's height as if it were one line.
        natural = window.get_preferred_height_for_width(window.get_size()[0])[1]
        scrolled = _scroll_body(window) if _min_height(window) > cap else None
        width, height = window.get_size()
        if scrolled is not None and desktop_detect.get_desktop_environment() == "cosmic":
            # COSMIC opens a window at a height of its own choosing (about
            # 420 px at 1280x800) unless its minimum asks for more, so there
            # the scrolling part asks for what fills the cap, not a sliver.
            # Elsewhere the opening size is honoured, and a smaller minimum
            # lets the window be made shorter afterwards.
            rest = _min_height(window) - _min_height(scrolled)
            content = scrolled.get_child().get_preferred_height_for_width(width)[1]
            scrolled.set_min_content_height(max(0, min(content, cap - rest)))
        # A window that now scrolls opens as tall as its content, up to the cap.
        wanted = max(height, window.get_allocated_height(), natural if scrolled else 0)
        if wanted > cap or scrolled:
            height = min(wanted, cap)
            # Wayland goes by the default size when the window first shows,
            # X11 by the resize.
            window.set_default_size(width, height)
            window.resize(width, height)
    except Exception as e:
        logger.warning(f"Could not fit {window.get_title()!r} to the screen: {e}")


def _min_height(widget):
    """The height GTK won't let *widget* go below: its minimum at its
    minimum width. Asked without a width, a wrapping label counts as one
    line, so a dialog with a long message looked as if it fitted and opened
    3837 px tall on a 1280x800 screen."""
    return widget.get_preferred_size()[0].height


def _shrink_scrollers(window, cap):
    """Take height off the minimums the scrolling areas in *window* ask for,
    the tallest first, until the window's minimum fits *cap*. Setup Complete
    keeps its buttons under its own scrolling text, and About its links
    under What's New; shrinking those keeps them in view, where scrolling
    the whole window would push them out of it. Measured again after each,
    since one beside a taller one, or on a hidden page, changes nothing."""
    scrollers = []

    def collect(w):
        if not w.get_visible():
            return                      # nor anything in it
        if isinstance(w, Gtk.ScrolledWindow):
            scrollers.append(w)
        elif isinstance(w, Gtk.Container):
            w.foreach(collect)
    window.foreach(collect)
    for scroller in sorted(scrollers, key=Gtk.ScrolledWindow.get_min_content_height,
                           reverse=True):
        too_tall = _min_height(window) - cap
        asked = scroller.get_min_content_height()
        if too_tall <= 0 or asked <= 0:
            return
        scroller.set_min_content_height(max(0, asked - too_tall))


def _scroll_body(window):
    """Move the window's content, but not a dialog's button row, into a
    vertical scrolling area, and return that (None if there's no content)."""
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scrolled.set_propagate_natural_height(True)
    scrolled.set_propagate_natural_width(True)
    if isinstance(window, Gtk.Dialog):
        body = window.get_content_area()
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=body.get_spacing())
        for part in body.get_children():
            if Gtk.Buildable.get_name(part) == "action_box":    # GtkDialog's own name
                continue
            expand, fill, padding, pack_type = (body.child_get_property(part, name) for name in
                                                ("expand", "fill", "padding", "pack-type"))
            body.remove(part)
            pack = inner.pack_start if pack_type == Gtk.PackType.START else inner.pack_end
            pack(part, expand, fill, padding)
        scrolled.add(inner)
        body.pack_start(scrolled, True, True, 0)
        body.reorder_child(scrolled, 0)
    else:
        inner = window.get_child()
        if inner is None:
            return None
        window.remove(inner)
        scrolled.add(inner)
        window.add(scrolled)
    inner.show()
    scrolled.get_child().show()     # the viewport GTK puts round a plain box
    scrolled.show()
    return scrolled


def _on_window_realize(widget, *_args):
    """Emission hook for every widget's "realize": a toplevel window is
    fitted then, sized but not yet on screen. True keeps the hook installed."""
    if isinstance(widget, Gtk.Window) and widget.get_window_type() == Gtk.WindowType.TOPLEVEL:
        fit_window_to_screen(widget)
    return True


# The hook's id once installed (for tests to take it out again).
_fitting_hook = None


def fit_windows_to_screen():
    """Fit every window this process opens to the screen
    (fit_window_to_screen), including ones built later, so no window has to
    remember to opt in. Called once at each process's start; safe again."""
    global _fitting_hook
    if _fitting_hook is None:
        _fitting_hook = GObject.add_emission_hook(Gtk.Widget, "realize", _on_window_realize)
