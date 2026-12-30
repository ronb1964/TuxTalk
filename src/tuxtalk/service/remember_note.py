"""The note offering to remember the words the user corrected by hand
(correction_watch): Remember "Kubernetes" when you say "cooper netties"?,
with No and Remember, and how to answer by voice ("remember that",
voice_commands.handle_remember). Remember saves each as Fix a Word does
(vocabulary.save_fix); No, and those pairs are never offered again. It shows
as the next dictation starts and stays while that one is said, however
long; with no answer SHOWN_S seconds after the last dictation ends, or a
newer note, it goes, to be offered again the next time it's corrected:
someone who can't reach the buttons declines nothing. It floats low over
the active window without taking the keyboard (floating_note).
"""
from tuxtalk.command_languages.languages import SAID_COMMANDS
from tuxtalk.service import correction_watch
from tuxtalk.ui import screen_message
from tuxtalk import vocabulary
from tuxtalk.ui.floating_note import FloatingNote, gtk_if_it_floats
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.plain_words import listed

logger = setup_logger(__name__)

SHOWN_S = 10
# How long "remember that" waits for GTK's thread to start answering the
# note: a call it hasn't started by then is called off (gtk_loop.call's
# timeout); one it has started runs to its end.
ANSWER_WAIT_S = 2
_note = FloatingNote(SHOWN_S)


def offer(corrections) -> None:
    """Show the note for *corrections* (correction_watch.Correction, one or
    more). Safe from any thread: the window lookup runs here, the GTK part
    on GTK's thread."""
    try:
        from gi.repository import GLib
        from tuxtalk.desktop import window_geometry
        GLib.idle_add(_show_now, corrections, window_geometry.active_window_report())
    except Exception as e:      # an offer mustn't break the recording that made it
        logger.info(f"Couldn't offer to remember the fix: {e}")


def question(corrections) -> str:
    """What the note asks."""
    if len(corrections) == 1:
        return tr("Remember “{meant}” when you say “{heard}”?").format(
            meant=corrections[0].meant, heard=corrections[0].heard)
    return tr("Remember {fixes}?").format(fixes=listed(
        [tr("“{meant}” for “{heard}”").format(meant=fix.meant, heard=fix.heard)
         for fix in corrections]))


def voice_answer() -> str:
    """The note's line on answering by voice, in the command language."""
    from tuxtalk.service import live_settings as live
    if live.command_language == "de":
        return tr("or say „merk dir das“")
    if language := SAID_COMMANDS.get(live.command_language):
        return tr("or say “{phrase}”").format(phrase=language.listed["remember that"][0])
    return tr("or say “remember that”")


def answer(corrections, remember: bool | None) -> bool:
    """Act on the user's answer: save the fixes, or never offer them again;
    None, no answer (the note timed out, or a newer one took its place):
    nothing, so they're offered again the next time they're corrected.
    False when the fixes couldn't be saved (a full disk), which the screen
    says."""
    if remember is None:
        return True
    if not remember:
        for fix in corrections:
            correction_watch.decline(fix)
        return True
    try:
        for fix in corrections:
            vocabulary.save_fix(fix.heard, fix.meant)
    except Exception as e:
        logger.warning(f"Couldn't save the fix: {e}")
        screen_message.show_over_active_window(tr("Couldn't remember that word"), low=True)
        return False
    logger.info(f"Remembered {len(corrections)} fixes the user made by hand")
    screen_message.show_over_active_window(
        tr("Remembered: {words}").format(words=listed([fix.meant for fix in corrections])),
        warning=False, low=True)
    return True


def answer_shown() -> bool | None:
    """Answer Remember to the note on screen, as its button would: whether
    its fixes were saved (answer), or None when no note was answered by
    this. Safe from any thread. Looked at and answered on GTK's thread at
    once, so a note that times out meanwhile isn't taken as answered (the
    ready beep with nothing saved)."""
    from tuxtalk.service import gtk_loop
    try:
        return gtk_loop.call(_answer_remember, timeout=ANSWER_WAIT_S)
    except TimeoutError:
        logger.info("The remember note didn't answer in time; looking for the fix again")
        return None


def _answer_remember() -> bool | None:
    return _note.answer_shown(True)


def _show_now(corrections, report):
    """GTK-thread half of offer(). Words remembered meanwhile ("remember
    that" said as the note was on its way) aren't asked about."""
    Gtk = gtk_if_it_floats()
    if Gtk is None:
        logger.info("Not offering to remember the fix: no X display, so the note would take "
                    "the keyboard")
        return False
    corrections = [fix for fix in corrections if correction_watch.worth_offering(fix)]
    if corrections:
        _note.show(*_build(corrections, Gtk), report)
    return False


def _build(corrections, Gtk):
    """(the note's window, finish): finish(remember) answers once and takes
    the note down, whichever of its buttons (True, False), the timeout or a
    newer note (None, no answer) calls it first: whether that went through
    (answer), or None when it was answered already."""
    return _note.build(((question(corrections), "100%"), (voice_answer(), "65%")),
                       ((tr("No"), False), (tr("Remember"), True)),
                       lambda remember_it: answer(corrections, remember_it), Gtk)
