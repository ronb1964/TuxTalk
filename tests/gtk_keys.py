"""Key presses, clicks and searches as a person makes them, for tests of
what Tab, the arrows, Page Down or a click do in a window on the hidden test
display: GTK hands each key to the widget with the focus and each click or
wheel turn to the widget under it, through every widget above it, which a
signal emitted on one widget skips. The pointer itself never moves."""
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402


def settle():
    """Let GTK finish what the last event started (a focus move, a scroll)."""
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)


def press(window, keyval, state=0):
    """Press and release *keyval* (with the modifiers in *state*) in *window*."""
    seat = Gdk.Display.get_default().get_default_seat()
    keymap = Gdk.Keymap.get_for_display(Gdk.Display.get_default())
    code = keymap.get_entries_for_keyval(keyval)[1][0].keycode
    for kind in (Gdk.EventType.KEY_PRESS, Gdk.EventType.KEY_RELEASE):
        event = Gdk.Event.new(kind)
        event.window, event.send_event = window.get_window(), True
        event.keyval, event.state, event.hardware_keycode = keyval, state, code
        event.set_device(seat.get_keyboard())
        Gtk.main_do_event(event)
        settle()


def click(widget):
    """Press and release the left button in the middle of *widget*."""
    target, x, y = _under_middle_of(widget)
    for kind in (Gdk.EventType.ENTER_NOTIFY, Gdk.EventType.BUTTON_PRESS,
                 Gdk.EventType.BUTTON_RELEASE):
        event = _pointer_event(kind, target, x, y)
        if kind == Gdk.EventType.ENTER_NOTIFY:     # a button clicks only with the pointer in it
            event.mode, event.detail = Gdk.CrossingMode.NORMAL, Gdk.NotifyType.NONLINEAR
        else:
            event.button = 1
        Gtk.main_do_event(event)
        settle()


def wheel_down(widget):
    """Turn the mouse wheel one step down over the middle of *widget*."""
    event = _pointer_event(Gdk.EventType.SCROLL, *_under_middle_of(widget))
    event.direction = Gdk.ScrollDirection.DOWN
    Gtk.main_do_event(event)
    settle()


def _under_middle_of(widget):
    """The innermost shown GDK window under the middle of *widget*, and that
    point in it: where the X server would send a click there."""
    toplevel = widget.get_toplevel()
    alloc = widget.get_allocation()
    x, y = widget.translate_coordinates(toplevel, alloc.width // 2, alloc.height // 2)
    window = toplevel.get_window()
    while True:
        inside = next((child for child in window.get_children() if child.is_visible()
                       and 0 <= x - child.get_position()[0] < child.get_width()
                       and 0 <= y - child.get_position()[1] < child.get_height()), None)
        if inside is None:
            return window, x, y
        x, y = x - inside.get_position()[0], y - inside.get_position()[1]
        window = inside


def _pointer_event(kind, window, x, y):
    event = Gdk.Event.new(kind)
    event.window, event.send_event = window, True
    event.x, event.y = x, y
    event.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
    return event


def search_for(box, text):
    """Type *text* in the search entry *box* and wait for its search-changed,
    which GTK sends a moment after typing stops. One sent by hand leaves
    GTK's own still to come: it rebuilt the results under a later key press,
    and nothing had the focus."""
    assert box.get_text() != text, "the same text sends no search-changed"
    sent = []
    handler = box.connect("search-changed", lambda _box: sent.append(True))
    box.set_text(text)
    while not sent:
        Gtk.main_iteration_do(True)
    box.disconnect(handler)
