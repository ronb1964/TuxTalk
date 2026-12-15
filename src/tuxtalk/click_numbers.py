"""The numbers beside what can be clicked: everything in the window for "show
numbers", the several things "click Close" found. Saying a number presses
that one (click_by_name).

Each number is a small label floating over the window, drawn by the
dictation service through X11 (XWayland) as a popup, like remember_note: it
never takes the keyboard, so the app keeps it, nor a click. Without an X display there are
no numbers: GTK 3 would make each label an ordinary window that takes the
focus. A label goes at its target's top-left corner, from where the app says
the target is in its window and where the desktop says the window is; where
the desktop can't say, the labels go in a row with each target's name.

GTK thread only, but showing() and number(), which only read. GTK is
loaded when numbers are first shown: the dictation service's command code
imports this, and parts of TuxTalk that never draw a window import that.
"""
from gi.repository import GLib

from . import window_geometry
from .logger import setup_logger

logger = setup_logger(__name__)

# The numbers go after this long, unless one is said, or another dictation,
# Esc or another window taking the focus closes them first.
TIMEOUT_S = 30
_PAD = 3

_labels = []        # the labels on screen
# What the numbers on screen are for, None with none up, set as one so
# number() never reads half of an old set: (click_targets.Target by
# number - 1, focused_window.look() of the window they're for, that
# window's box as the app counts it (click_targets.window_box), and that
# window on the accessibility bus).
_up = None
_timer = None
_shown = 0          # how many times numbers were put up, so a watch knows its own


def showing() -> bool:
    return _up is not None


def shown_count() -> int:
    """How many times numbers were put up since TuxTalk started."""
    return _shown


def number(n: int):
    """(the target numbered *n*, the window it's in, that window's box, the
    app's window it was found in), or None."""
    up = _up
    if up is None or not 1 <= n <= len(up[0]):
        return None
    targets, where, box, window = up
    return targets[n - 1], where, box, window


def show(targets, window_box, where, window) -> bool:
    """Put a number beside each of *targets*, in the window the app says is
    *window_box* (x, y, width, height) and focused_window.look() says is
    *where*; *window* is the app's own, on the accessibility bus, they were
    found in. False when there's no X display to draw them on."""
    global _up, _timer, _shown
    from gi.repository import Gdk
    from .ui_style import is_x11
    hide()
    if not is_x11(Gdk.Display.get_default()):
        logger.info("Click numbers not shown: no X display, so the labels would take "
                    "the keyboard")
        return False
    spots = _spots(targets, window_box, where)
    for n, (target, spot) in enumerate(zip(targets, spots, strict=True), 1):
        text = str(n) if spot is not None else f"{n}  {target.name or target.kind}"
        _labels.append(_label(text))
    _place(spots)
    _up = list(targets), where, window_box, window
    _shown += 1
    _timer = GLib.timeout_add_seconds(TIMEOUT_S, _timed_out)
    logger.info(f"Click numbers: {len(targets)} shown")
    return True


def hide() -> None:
    """Take the numbers down."""
    global _up, _timer
    for label in _labels:
        label.destroy()
    _labels.clear()
    _up = None
    if _timer is not None:
        GLib.source_remove(_timer)
        _timer = None


def hide_if_current(shown: int) -> bool:
    """Take the numbers down if they're still the ones put up when
    shown_count() was *shown*: a watch on an older set, slow to decide,
    leaves new ones alone. True when it took them down."""
    if _up is None or _shown != shown:
        return False
    hide()
    return True


def _timed_out() -> bool:
    global _timer
    _timer = None
    hide()
    return False


def _spots(targets, window_box, where):
    """Where each target's label goes on the screen, its top-left corner, or
    None for each where that isn't known (_to_screen). Only by *where*'s own
    frame (window_geometry.frame_of): a quick switch to another window as
    it's read put the labels by the wrong controls."""
    place = _to_screen(window_geometry.frame_of(where), window_box)
    return [None if place is None or t.box is None else place(t.box[0], t.box[1])
            for t in targets]


def entry_spot(target, window_box, where):
    """Where on the screen to click the entry *target*, where TuxTalk's own
    windows are drawn: its middle, but on a row of a list (twice as wide as
    tall, or wider) three quarters of the way down, as a row's box can hold
    a heading drawn above it: Dolphin's Places counts "Places" as part of
    Home, so Home's middle is the line between them and a click there
    missed. A tile of a grid keeps its middle, on its icon. None when the
    spot isn't known, or isn't inside its window (an entry partly scrolled
    off, or read before a resize): a click there would land on something
    else. The window's frame must be told as that of *where*, the look the
    target was found in (window_geometry.frame_of): with the focus away and
    back while it was read, the other window's frame put the click at its
    place."""
    place = _to_screen(window_geometry.frame_of(where), window_box)
    if place is None or target.box is None:
        return None
    x, y, width, height = target.box
    spot_x = x + width / 2
    spot_y = y + height * 3 / 4 if width >= 2 * height else y + height / 2
    left, top, window_width, window_height = window_box
    if not (left <= spot_x < left + window_width and top <= spot_y < top + window_height):
        return None
    return place(spot_x, spot_y)


def _to_screen(frame, window_box):
    """A function from a point in the active window, as its app counts it,
    to the screen, or None when the window's place or size isn't known. The
    desktop tells the window's *frame*, title bar included, and the app its
    window without it, which is taken to be at the frame's bottom: the
    frame's width over the app's sets the scale. The app's window may not
    start at 0, 0 (window_box): its widgets are counted from where it does."""
    if frame is None or window_box is None:
        return None
    left, top, width, height = window_box
    scale = frame.w / width
    title_bar = max(0, frame.h - height * scale)
    return lambda x, y: (round(frame.x + (x - left) * scale),
                         round(frame.y + title_bar + (y - top) * scale))


def _label(text):
    """A small floating label showing *text*, not yet placed. Clicks go
    through it: it sits on its target's corner, which a real click may aim at."""
    from gi.repository import Gtk
    from .ui_style import LABEL_TEXT_HEX, boxed_popup
    win = boxed_popup(5, takes_clicks=False)
    label = Gtk.Label()
    label.set_markup(f'<span foreground="{LABEL_TEXT_HEX}" weight="bold">'
                     f'{GLib.markup_escape_text(text)}</span>')
    for side in ("start", "end", "top", "bottom"):
        getattr(label, f"set_margin_{side}")(_PAD)
    win.add(label)
    return win


def _place(spots):
    """Move each label to its spot, or, with none known, in rows over the
    middle of the main monitor; then show them."""
    monitor = window_geometry.main_monitor_rect()
    x, y = monitor.x + monitor.w // 4, monitor.y + monitor.h // 3
    for win, spot in zip(_labels, spots, strict=True):
        width = win.get_preferred_size()[1].width
        if spot is None:
            spot = (x, y)
            x += width + 8
            if x > monitor.x + monitor.w * 3 // 4:
                x, y = monitor.x + monitor.w // 4, y + 40
        win.move(*spot)
        win.show_all()
