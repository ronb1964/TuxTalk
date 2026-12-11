"""Where the active window is, in the coordinates TuxTalk's own windows use,
and the monitors those windows go on (main_monitor_rect, monitor_rect_at).

Wayland doesn't let an app ask where other apps' windows are, so this asks
whoever does know, first answer wins:
  1. the tray's cache, which KDE's KWin script (kwin_focus.py) and the GNOME
     extension push to, the way they already push the window's class;
  2. Sway / i3 and Hyprland directly (compositor_focus.focused_frame);
  3. in an X11 session, the window manager, through GDK.
Nothing answered: None, and the caller uses the middle of the screen.

The answer is in the compositor's logical coordinates. TuxTalk's windows (the
recording indicator, screen_message) are drawn through X11 / XWayland, which
on a scaled screen counts physical pixels, so to_screen_rect() maps the
window's rectangle into GDK's monitor of the same name.
"""
import functools
import os
from collections import namedtuple

from .logger import setup_logger

logger = setup_logger(__name__)

Rect = namedtuple("Rect", "x y w h")

_DBUS_TIMEOUT_S = 0.3     # the tray answers from a cache in a millisecond


def overlap(first, second):
    """The Rect two (x, y, width, height) rectangles share, or None."""
    left, top = max(first[0], second[0]), max(first[1], second[1])
    right = min(first[0] + first[2], second[0] + second[2])
    bottom = min(first[1] + first[3], second[1] + second[3])
    return Rect(left, top, right - left, bottom - top) if right > left and bottom > top else None


def _rect(text):
    """"x,y,w,h" -> Rect; raises ValueError for anything else."""
    parts = [int(round(float(p))) for p in text.split(",")]
    if len(parts) != 4:
        raise ValueError(text)
    return Rect(*parts)


def parse_reported(text):
    """("x,y,w,h|output|ox,oy,ow,oh") -> (window Rect, output name, output Rect),
    or None when there is no usable report."""
    try:
        window, output, output_rect = text.split("|")
        return _rect(window), output, _rect(output_rect)
    except (ValueError, AttributeError):
        return None


def _mapper(output, output_rect, monitors):
    """A function taking a compositor point to where GDK draws it.

    *monitors* is [(name, Rect)] as GDK sees them. A point keeps its offset
    within its monitor, scaled from the compositor's size of that monitor to
    GDK's. Without a matching name a single monitor is still used; with
    several, or no monitor size at all, coordinates are taken as they are."""
    one_to_one = lambda x, y: (round(x), round(y))
    if output_rect is None or output_rect.w <= 0 or output_rect.h <= 0:
        return one_to_one
    match = [m for name, m in monitors if output and name == output]
    if not match and len(monitors) == 1:
        match = [monitors[0][1]]
    if not match:
        return one_to_one
    mon = match[0]
    sx, sy = mon.w / output_rect.w, mon.h / output_rect.h
    return lambda x, y: (round(mon.x + (x - output_rect.x) * sx),
                         round(mon.y + (y - output_rect.y) * sy))


def to_screen_rect(rect, output, output_rect, monitors):
    """*rect* (compositor coordinates) where GDK draws it."""
    to_screen = _mapper(output, output_rect, monitors)
    x0, y0 = to_screen(rect.x, rect.y)
    x1, y1 = to_screen(rect.x + rect.w, rect.y + rect.h)
    return Rect(x0, y0, x1 - x0, y1 - y0)


def screen_monitors():
    """[(name, Rect)] for each monitor as GDK sees it. The name is the
    connector ("DP-6") where GDK knows it; none without a display."""
    display = _gdk_display()
    if display is None:
        return []
    out = []
    for i in range(display.get_n_monitors()):
        mon = display.get_monitor(i)
        g = mon.get_geometry()
        out.append((mon.get_model() or "", Rect(g.x, g.y, g.width, g.height)))
    return out


def _gdk_display():
    """GDK's default display (on GTK's thread)."""
    import gi
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk
    return Gdk.Display.get_default()


def main_monitor_rect():
    """The primary monitor (or the first one). The screen's own size spans
    every monitor, which would put "center" on the seam between two
    side-by-side screens."""
    display = _gdk_display()
    g = (display.get_primary_monitor() or display.get_monitor(0)).get_geometry()
    return Rect(g.x, g.y, g.width, g.height)


def monitor_rect_at(x, y):
    """The monitor holding (x, y), or the first one."""
    display = _gdk_display()
    g = (display.get_monitor_at_point(x, y) or display.get_monitor(0)).get_geometry()
    return Rect(g.x, g.y, g.width, g.height)


def _reported():
    """(frame, which window) the KWin script or GNOME extension last told
    the tray, from one answer: the frame as parse_reported reads it, the
    window ("tray", id) as focused_window.look() tags it, None when not
    told; None when no frame was told."""
    from .focused_window import reported
    _class, window_id, frame = reported(timeout=_DBUS_TIMEOUT_S) or ("", "", "")
    return (frame, ("tray", window_id) if window_id else None) if frame else None


def _x11_active_frame():
    """(the active window's frame, its X11 window) in an X11 session, from
    the window manager, or None. Not under Wayland: XWayland knows only the
    X11 apps."""
    from .desktop_detect import is_x11_session
    if not is_x11_session(os.environ):
        return None
    import gi
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk
    screen = Gdk.Screen.get_default()
    window = screen.get_active_window() if screen is not None else None
    if window is None:
        return None
    g = window.get_frame_extents()
    return Rect(g.x, g.y, g.width, g.height), _xid(window)


def _xid(window):
    """*window*'s X11 id, or None where GdkX11's typelib isn't there: the
    frame still places things, but a click by name then selects instead of
    clicking, as it can't tell whose frame it is."""
    try:
        import gi
        gi.require_version("GdkX11", "3.0")
        from gi.repository import GdkX11  # noqa: F401  (gives Gdk windows get_xid)
    except (ImportError, ValueError) as e:
        _no_gdkx11(str(e))
        return None
    return window.get_xid()


@functools.lru_cache(maxsize=1)
def _no_gdkx11(reason) -> None:
    """Say once that the X11 id is unknown: asked at every recording on X11."""
    logger.info(f"No GdkX11, so the active window's X11 id is unknown: {reason}")


_ASK = object()          # active_window_rect(): look the window up now


def active_window_report():
    """(window Rect, output name, output Rect) in the compositor's coordinates,
    from the sources that need no GDK (the tray's cache, Sway / Hyprland), or
    None. Safe from any thread."""
    found = _report_and_window()
    return None if found is None else found[0]


def _report_and_window():
    """(active_window_report's answer, which window it is as
    focused_window.look() tags it, or None), both from one answer of the
    first source that knows, or None."""
    from . import compositor_focus
    reported = _reported()
    parsed = parse_reported(reported[0]) if reported else None
    if parsed:
        return parsed, reported[1]
    framed = compositor_focus.focused_frame()
    if framed is None:
        return None
    rect, window_id = framed
    return (rect, "", None), (None if window_id is None else ("compositor", window_id))


def active_window_rect(report=_ASK):
    """The active window's frame where TuxTalk's own windows are drawn, cut
    to its part on its monitor (_shown_part), or None when nothing could
    say. *report* is an active_window_report() taken earlier. GTK thread
    only: GDK lists the monitors, and finds the window in an X11 session."""
    found = _frame_on(report)
    return None if found is None else _shown_part(*found)


def active_window_frame(report=_ASK):
    """The active window's whole frame where TuxTalk's own windows are
    drawn, also the part off its monitor (click_numbers puts a number
    beside a button by it), or None, as active_window_rect. GTK thread only."""
    found = _frame_on(report)
    return None if found is None else found[0]


def frame_of(where):
    """The whole frame of the window *where* (a focused_window.look()), as
    active_window_frame, or None when the answer that tells the active
    window's frame doesn't also say it is *where*: a frame read on its own
    may be another window's, as after an Alt+Tab and back meanwhile, and a
    click aimed by it lands at that one's place. GTK thread only."""
    from .focused_window import is_window
    found = _report_and_window()
    if found is None:
        x11 = _x11_active_frame()
        found = None if x11 is None else ((x11[0], "", None), ("compositor", x11[1]))
    if found is None or not is_window(where, found[1]):
        return None
    return to_screen_rect(*found[0], screen_monitors())


def _frame_on(report):
    """(the active window's frame where TuxTalk's windows are drawn, the
    monitors), or None; *report* as active_window_rect takes it."""
    if report is _ASK:
        report = active_window_report()
    if report is None:
        x11 = _x11_active_frame()
        report = (x11[0], "", None) if x11 else None
    if not report:
        return None
    monitors = screen_monitors()
    return to_screen_rect(*report, monitors), monitors


def _shown_part(rect, monitors):
    """The part of *rect* on the monitor it overlaps most, as Mutter picks a
    window's monitor, so a window partly off the screen, or bigger than it,
    gets the indicator and messages over what can be seen. Ubuntu's desktop
    icons layer is one: it keeps the screen's unscaled size under fractional
    scaling. *rect* as it is when it is on no monitor of *monitors*
    ([(name, Rect)])."""
    parts = [part for _name, mon in monitors if (part := overlap(rect, mon))]
    return max(parts, key=lambda part: part.w * part.h, default=rect)


def active_window_center(report=_ASK):
    """The middle of the active window's part on its monitor, where TuxTalk's
    own windows are drawn, or None when nothing could say. GTK thread only,
    as active_window_rect."""
    rect = active_window_rect(report)
    return (round(rect.x + rect.w / 2), round(rect.y + rect.h / 2)) if rect else None
