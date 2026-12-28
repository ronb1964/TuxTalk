"""A question that floats low over the active window with a row of buttons:
the Remember note (remember_note) and the languages note (language_offer).

It is drawn by the dictation service on X11 (XWayland) as a popup, like
screen_message's labels: it never takes the keyboard, so typing goes on into
the app while it shows, but unlike those labels it takes clicks. Without an
X display it isn't shown at all: GTK 3 would make it an ordinary window that
takes the focus. It stays while a dictation is said, however long, and goes
unanswered *shown_s* seconds after the last one ends, or when a newer note
takes its place: one is on screen at a time, so two never stack up with the
wrong button under the pointer.

GTK is loaded only once a note is to show, on GTK's thread: the dictation
worker imports this through what it offers.
"""
from gi.repository import GLib

from tuxtalk.service import recording_state as rs
from tuxtalk.ui import screen_message
from tuxtalk.desktop import window_geometry
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

_PAD = 14
_KINDS = []         # every FloatingNote made, to close the one on screen for another


class FloatingNote:
    """One kind of note: *current* is the finish() of the one on screen,
    None with none of this kind up."""

    def __init__(self, shown_s: int):
        self.shown_s = shown_s
        self.current = None
        _KINDS.append(self)

    def another_up(self) -> bool:
        """Whether a note of another kind is on screen."""
        return any(kind.current is not None for kind in _KINDS if kind is not self)

    def build(self, lines, answers, on_answer, Gtk):
        """(the note's window, finish) for a note of *lines*, (text, alpha)
        pairs from the question down, with a button for each of *answers*,
        (label, value) pairs. finish(value) answers once and takes the note
        down, whichever of its buttons, the timeout or a newer note (None, no
        answer) calls it first: what on_answer(value) returns, or None when
        it was answered already."""
        from tuxtalk.ui.style import LABEL_TEXT_HEX, boxed_popup  # GTK: see the module's docstring
        win = boxed_popup(12, takes_clicks=True)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        for side in ("start", "end", "top", "bottom"):
            getattr(box, f"set_margin_{side}")(_PAD)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for text, alpha in lines:
            label = Gtk.Label(xalign=0)
            label.set_markup(f'<span foreground="{LABEL_TEXT_HEX}" alpha="{alpha}">'
                             f'{GLib.markup_escape_text(text)}</span>')
            words.pack_start(label, False, False, 0)
        box.pack_start(words, False, False, 0)
        win.add(box)
        answered = []

        def finish(value):
            if answered:
                return None
            answered.append(value)
            if self.current is finish:
                self.current = None
            win.destroy()
            return on_answer(value)
        for label, value in answers:
            button = Gtk.Button(label=label)
            button.set_can_focus(False)
            button.connect("clicked", lambda _b, value=value: finish(value))
            box.pack_start(button, False, False, 0)
        return win, finish

    def show(self, win, finish, report) -> None:
        """Put *win* (build) up low over the active window in *report*
        (window_geometry.active_window_report), the note on screen closed
        unanswered, and start its count-down. On GTK's thread."""
        for kind in _KINDS:
            if kind.current is not None:
                kind.current(None)
        self.current = finish
        _place(win, _center(report))
        win.show_all()
        GLib.timeout_add_seconds(1, self.count_down, finish, [self.shown_s])

    def count_down(self, finish, left) -> bool:
        """Once a second on GTK's thread: one second less of *left* (a
        one-item list), back to shown_s whenever a recording is on, so the
        note goes shown_s seconds after the last dictation ends, unanswered.
        Stops once *finish* is no longer the note on screen (answered,
        replaced)."""
        if self.current is not finish:
            return False
        left[0] = self.shown_s if rs.state.is_recording else left[0] - 1
        if left[0] > 0:
            return True
        finish(None)
        return False

    def answer_shown(self, value):
        """finish(*value*) of the note on screen: None with none up."""
        return None if self.current is None else self.current(value)


def gtk_if_it_floats():
    """Gtk, to build a note with, where one can float (an X display); None
    without one."""
    import gi                                       # GTK: see the module's docstring
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, Gtk              # GTK: see the module's docstring
    from tuxtalk.ui.style import is_x11          # GTK: see the module's docstring
    return Gtk if is_x11(Gdk.Display.get_default()) else None


def _center(report):
    """Where a note goes: low over the active window, as screen_message's
    low labels; None for the middle of the screen."""
    try:
        rect = window_geometry.active_window_rect(report)
    except Exception as e:
        logger.info(f"Could not find the active window: {e}")
        return None
    return screen_message.low_center(rect) if rect else None


def _place(win, center):
    """Move *win* so it's centred on *center*, kept on its monitor."""
    natural = win.get_preferred_size()[1]
    if center is None:
        main = window_geometry.main_monitor_rect()
        center = (main.x + main.w // 2, main.y + main.h // 2)
    win.move(*screen_message.place(natural.width, natural.height, center,
                                   window_geometry.monitor_rect_at(*center)))
