"""The note offering to remember the words the user corrected by hand
(correction_watch): Remember "Kubernetes" when you say "cooper netties"?,
with No and Remember, and how to answer by voice ("remember that",
voice_commands.handle_remember). Remember saves each as Fix a Word does
(vocabulary.save_fix); No, and those pairs are never offered again. It shows
as the next dictation starts and stays while that one is said, however
long; no answer SHOWN_S seconds after the last dictation ends, or a newer
note, and it goes,
to be offered again the next time it's corrected: someone who can't reach
the buttons declines nothing.

It floats low over the active window like screen_message's labels, drawn by
the dictation service on X11 (XWayland) as a popup: it never takes the
keyboard, so typing goes on into the app while it shows. Unlike those labels
it takes clicks. Without an X display it isn't shown at all: GTK 3 would make
it an ordinary window that takes the focus.
"""
from .logger import setup_logger

logger = setup_logger(__name__)

SHOWN_S = 10
_PAD = 14
_current = None          # finish() of the note on screen; a new one closes it unanswered


def offer(corrections) -> None:
    """Show the note for *corrections* (correction_watch.Correction, one or
    more). Safe from any thread: the window lookup runs here, the GTK part
    on GTK's thread."""
    try:
        from gi.repository import GLib
        from . import window_geometry
        GLib.idle_add(_show_now, corrections, window_geometry.active_window_report())
    except Exception as e:      # an offer mustn't break the recording that made it
        logger.info(f"Couldn't offer to remember the fix: {e}")


def _in_words(items) -> str:
    """"a", "a and b", "a, b and c"."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def question(corrections) -> str:
    """What the note asks."""
    if len(corrections) == 1:
        return f"Remember “{corrections[0].meant}” when you say “{corrections[0].heard}”?"
    return "Remember " + _in_words([f"“{fix.meant}” for “{fix.heard}”"
                                    for fix in corrections]) + "?"


def voice_answer() -> str:
    """The note's line on answering by voice, in the command language."""
    from . import live_settings as live
    return "or say „merk dir das“" if live.command_language == "de" else "or say “remember that”"


def answer(corrections, remember: bool | None) -> None:
    """Act on the user's answer: save the fixes, or never offer them again;
    None, no answer (the note timed out, or a newer one took its place):
    nothing, so they're offered again the next time they're corrected."""
    from . import correction_watch
    if remember is None:
        return
    if not remember:
        for fix in corrections:
            correction_watch.decline(fix)
        return
    from . import screen_message, vocabulary
    try:
        for fix in corrections:
            vocabulary.save_fix(fix.heard, fix.meant)
    except Exception as e:
        logger.warning(f"Couldn't save the fix: {e}")
        screen_message.show_over_active_window("Couldn't remember that word", low=True)
        return
    logger.info(f"Remembered {len(corrections)} fixes the user made by hand")
    screen_message.show_over_active_window(
        "Remembered: " + _in_words([fix.meant for fix in corrections]), warning=False, low=True)


def answer_shown() -> bool:
    """Answer Remember to the note on screen, as its button would: True when
    there was one. Safe from any thread."""
    finish = _current
    if finish is None:
        return False
    from gi.repository import GLib
    GLib.idle_add(finish, True)        # returns None: runs once
    return True


def _center(report):
    """Where the note goes: low over the active window, as screen_message's
    low labels; None for the middle of the screen."""
    from . import screen_message, window_geometry
    try:
        rect = window_geometry.active_window_rect(report)
    except Exception as e:
        logger.info(f"Could not find the active window: {e}")
        return None
    return screen_message.low_center(rect) if rect else None


def _show_now(corrections, report):
    """GTK-thread half of offer(). Words remembered meanwhile ("remember
    that" said as the note was on its way) aren't asked about."""
    global _current
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk
    from .ui_style import is_x11
    if not is_x11(Gdk.Display.get_default()):
        logger.info("Not offering to remember the fix: no X display, so the note would take "
                    "the keyboard")
        return False
    from .correction_watch import worth_offering
    corrections = [fix for fix in corrections if worth_offering(fix)]
    if not corrections:
        return False
    if _current is not None:
        _current(None)
    win, finish = _build(corrections, Gtk)
    _current = finish
    _place(win, _center(report))
    win.show_all()
    GLib.timeout_add_seconds(1, _count_down, finish, [SHOWN_S])
    return False


def _count_down(finish, left):
    """Once a second on GTK's thread: one second less of *left* (a one-item
    list), back to SHOWN_S whenever a recording is on, so the note goes
    SHOWN_S seconds after the last dictation ends, unanswered. Stops once
    *finish* is no longer the note on screen (answered, replaced)."""
    from . import recording_state as rs
    if _current is not finish:
        return False
    left[0] = SHOWN_S if rs.state.is_recording else left[0] - 1
    if left[0] > 0:
        return True
    finish(None)
    return False


def _build(corrections, Gtk):
    """(the note's window, finish): finish(remember) answers once and takes
    the note down, whichever of its buttons (True, False), the timeout or a
    newer note (None, no answer) calls it first."""
    from .ui_style import LABEL_FILL, LABEL_TEXT, NEWS_EDGE, never_focused, rounded_box
    win = Gtk.Window(type=Gtk.WindowType.POPUP)
    win.set_app_paintable(True)
    visual = win.get_screen().get_rgba_visual()
    if visual is not None:
        win.set_visual(visual)
    never_focused(win)
    win.set_keep_above(True)

    def draw(widget, cr):
        width, height = widget.get_allocated_width(), widget.get_allocated_height()
        rounded_box(cr, width, height, 12)
        cr.set_source_rgba(*LABEL_FILL)
        cr.fill_preserve()
        cr.set_source_rgba(*NEWS_EDGE)
        cr.set_line_width(1.5)
        cr.stroke()
        return False
    win.connect("draw", draw)

    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    for side in ("start", "end", "top", "bottom"):
        getattr(box, f"set_margin_{side}")(_PAD)
    colour = "#" + "".join(f"{round(c * 255):02x}" for c in LABEL_TEXT[:3])
    words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    for text, alpha in ((question(corrections), "100%"), (voice_answer(), "65%")):
        label = Gtk.Label(xalign=0)
        label.set_markup(f'<span foreground="{colour}" alpha="{alpha}">{_escape(text)}</span>')
        words.pack_start(label, False, False, 0)
    box.pack_start(words, False, False, 0)
    no, remember = Gtk.Button(label="No"), Gtk.Button(label="Remember")
    for button in (no, remember):
        button.set_can_focus(False)
        box.pack_start(button, False, False, 0)
    win.add(box)

    answered = []

    def finish(remember_it):
        global _current
        if answered:
            return
        answered.append(remember_it)
        if _current is finish:
            _current = None
        win.destroy()
        answer(corrections, remember_it)
    no.connect("clicked", lambda _b: finish(False))
    remember.connect("clicked", lambda _b: finish(True))
    return win, finish


def _escape(text):
    from gi.repository import GLib
    return GLib.markup_escape_text(text)


def _place(win, center):
    """Move *win* so it's centred on *center*, kept on its monitor."""
    from . import screen_message
    from .window_geometry import main_monitor_rect, monitor_rect_at
    width, height = win.get_preferred_size()[1].width, win.get_preferred_size()[1].height
    if center is None:
        main = main_monitor_rect()
        center = (main.x + main.w // 2, main.y + main.h // 2)
    win.move(*screen_message.place(width, height, center, monitor_rect_at(*center)))
