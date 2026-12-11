"""The note offering to remember the words the user corrected by hand
(correction_watch): Remember "Kubernetes" when you say "cooper netties"?,
with No and Remember, and how to answer by voice ("remember that",
voice_commands.handle_remember). Remember saves each as Fix a Word does
(vocabulary.save_fix); No, and those pairs are never offered again. It shows
as the next dictation starts and stays while that one is said, however
long; with no answer SHOWN_S seconds after the last dictation ends, or a
newer note, it goes, to be offered again the next time it's corrected:
someone who can't reach the buttons declines nothing.

It floats low over the active window like screen_message's labels, drawn by
the dictation service on X11 (XWayland) as a popup: it never takes the
keyboard, so typing goes on into the app while it shows. Unlike those labels
it takes clicks. Without an X display it isn't shown at all: GTK 3 would make
it an ordinary window that takes the focus.
"""
from .logger import setup_logger
from .plain_words import listed

logger = setup_logger(__name__)

SHOWN_S = 10
# How long "remember that" waits for GTK's thread to start answering the
# note: a call it hasn't started by then is called off (gtk_loop.call's
# timeout); one it has started runs to its end.
ANSWER_WAIT_S = 2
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


def question(corrections) -> str:
    """What the note asks."""
    if len(corrections) == 1:
        return f"Remember “{corrections[0].meant}” when you say “{corrections[0].heard}”?"
    return "Remember " + listed([f"“{fix.meant}” for “{fix.heard}”"
                                    for fix in corrections]) + "?"


def voice_answer() -> str:
    """The note's line on answering by voice, in the command language."""
    from . import live_settings as live
    return "or say „merk dir das“" if live.command_language == "de" else "or say “remember that”"


def answer(corrections, remember: bool | None) -> bool:
    """Act on the user's answer: save the fixes, or never offer them again;
    None, no answer (the note timed out, or a newer one took its place):
    nothing, so they're offered again the next time they're corrected.
    False when the fixes couldn't be saved (a full disk), which the screen
    says."""
    from . import correction_watch
    if remember is None:
        return True
    if not remember:
        for fix in corrections:
            correction_watch.decline(fix)
        return True
    from . import screen_message, vocabulary
    try:
        for fix in corrections:
            vocabulary.save_fix(fix.heard, fix.meant)
    except Exception as e:
        logger.warning(f"Couldn't save the fix: {e}")
        screen_message.show_over_active_window("Couldn't remember that word", low=True)
        return False
    logger.info(f"Remembered {len(corrections)} fixes the user made by hand")
    screen_message.show_over_active_window(
        "Remembered: " + listed([fix.meant for fix in corrections]), warning=False, low=True)
    return True


def answer_shown() -> bool | None:
    """Answer Remember to the note on screen, as its button would: whether
    its fixes were saved (answer), or None when no note was answered by
    this. Safe from any thread. Looked at and answered on GTK's thread at
    once, so a note that times out meanwhile isn't taken as answered (the
    ready beep with nothing saved)."""
    from . import gtk_loop
    try:
        return gtk_loop.call(_answer_remember, timeout=ANSWER_WAIT_S)
    except TimeoutError:
        logger.info("The remember note didn't answer in time; looking for the fix again")
        return None


def _answer_remember() -> bool | None:
    return None if _current is None else _current(True)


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
    from .ui_style import LABEL_TEXT_HEX, boxed_popup
    win = boxed_popup(12, takes_clicks=True)
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    for side in ("start", "end", "top", "bottom"):
        getattr(box, f"set_margin_{side}")(_PAD)
    words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    for text, alpha in ((question(corrections), "100%"), (voice_answer(), "65%")):
        label = Gtk.Label(xalign=0)
        label.set_markup(f'<span foreground="{LABEL_TEXT_HEX}" alpha="{alpha}">'
                         f'{_escape(text)}</span>')
        words.pack_start(label, False, False, 0)
    box.pack_start(words, False, False, 0)
    no, remember = Gtk.Button(label="No"), Gtk.Button(label="Remember")
    for button in (no, remember):
        button.set_can_focus(False)
        box.pack_start(button, False, False, 0)
    win.add(box)

    answered = []

    def finish(remember_it) -> bool | None:
        """Close the note with the answer *remember_it*: whether that went
        through (answer), or None when it was answered already."""
        global _current
        if answered:
            return None
        answered.append(remember_it)
        if _current is finish:
            _current = None
        win.destroy()
        return answer(corrections, remember_it)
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
    natural = win.get_preferred_size()[1]
    width, height = natural.width, natural.height
    if center is None:
        main = main_monitor_rect()
        center = (main.x + main.w // 2, main.y + main.h // 2)
    win.move(*screen_message.place(width, height, center, monitor_rect_at(*center)))
