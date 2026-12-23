"""Open apps by voice (TuxTalk Labs): a dictation that is only "open Firefox"
opens Firefox, or brings its window forward, instead of typing the words.

The steps are other modules': app_commands reads the command, app_finder
picks the app, app_focus brings a running one forward and app_launcher
starts it. This decides between them and tells the user when nothing opened.

Run on the dictation worker, never GTK's thread: bringing a window forward
and starting an app can each wait seconds for the desktop. Works in terminals
too: unlike select and move, it sends no keys to the focused window.
"""
from tuxtalk.apps import app_focus, app_launcher, app_match
from tuxtalk.audio import beeps
from tuxtalk.output import keyboard_output
from tuxtalk.service import notices
from tuxtalk.apps.app_commands import OpenRequest
from tuxtalk.audio.beeps import READY_BEEP
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

NOTHING_OPENED = tr("Nothing was opened.")


def open_request(request: OpenRequest, beeps_on: bool, ongoing=None) -> bool | None:
    """Open the app *request* asks for. None: it names no app ("Start
    over."), so it's typed; True: opened or brought forward; False: nothing
    opened, said with a notice, or stopped by Esc.

    *ongoing*: the recording_state.Message of the Type at pause recording
    the request is a phrase of, cut at a pause, else None. Opening the app
    ends that recording."""
    found = app_match.find(request)
    if found.kind == "none":
        # A sentence lost is worse than a typed "Open fierfox.", which is
        # easy to undo. The log keeps the user's words out.
        logger.info("Open command: no app matched; typed as words")
        return None
    if found.kind == "tie":
        app_match.say_tie(found, "open", NOTHING_OPENED, beeps_on)
        return False
    return _open(found.entry, request.new, beeps_on, ongoing, found.exact)


def _open(entry, new: bool, beeps_on: bool, ongoing, exact: bool) -> bool:
    """Bring forward *entry*'s app, or start it (always, with *new*).
    *exact*: other copies are installed, so a window counts only by its
    menu entry (app_focus.window_names)."""
    logger.info(f"Voice command: open {entry.app_id}")
    if keyboard_output.esc_stopped("opened"):
        return False
    if ongoing is not None:
        # Before the app starts, which takes a moment: nothing more of the
        # recording is typed, as after Esc but without its beep, so words
        # said meanwhile can't land in whichever window has the focus. Its
        # phrases still queued and the rest at the stop are dropped (the
        # key may be up already), and the service tick stops the microphone
        # (service_tick._end_recording_a_command_cancelled).
        ongoing.cancelled = True
    if not new and app_focus.focus_running(entry, exact=exact):
        beeps.beep(beeps_on, *READY_BEEP)
        return True
    # Esc while it looked for a window still stops it. Mid-recording the
    # message was just cancelled here, which looks the same as Esc.
    if ongoing is None and keyboard_output.esc_stopped("opened"):
        return False
    if not app_launcher.launch(entry):
        # The recording it was said in has already ended (above).
        sentence = tr("{name} didn't start. Try opening it from the menu.").format(
            name=entry.name)
        if ongoing is not None:
            sentence += " " + tr("The recording ended with the command.")
        notices.command_refused(tr("Couldn't open {name}").format(name=entry.name), sentence,
                                beeps_on)
        return False
    beeps.beep(beeps_on, *READY_BEEP)
    return True

