"""What the dictation service tells the user when something went wrong:
nothing heard from the microphone, a microphone that wouldn't open or
start, an audio system stuck on one, no keyboard reaching it at start, a
dictation that didn't reach the window, a refused password field, a voice
edit that didn't happen, an app not opened by voice. Most of the wording
lives in service/delivery_notices.py and commands/edit_notices.py (the keyboard's in
hotkeys/uinput_helper.py and hotkeys/hotkeys.py, an app's in apps/open_app.py, the
microphone's here); this decides how it's said (a notification, a label
over the window, the cancel beep)."""
import os

import sounddevice as sd

from tuxtalk.audio import beeps
from tuxtalk.service import (
    delivery_notices,
    gtk_loop,
    history,
)
from tuxtalk.desktop import focused_window
from tuxtalk.hotkeys import uinput_helper
from tuxtalk.hotkeys.dictation_keys import shown_name
from tuxtalk.commands import edit_notices
from tuxtalk.service import live_settings as live
from tuxtalk.ui import notify as notify_module
from tuxtalk.audio.beeps import CANCEL_BEEP
from tuxtalk.i18n import ntr, tr
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)


SILENT_MIC_TITLE = tr("No sound from the microphone")

SILENT_MIC_NOTICE = tr("TuxTalk heard only silence. If you spoke, check that the microphone "
                       "isn't muted or unplugged, and that the right one is picked in "
                       "Preferences \u2192 Sound.")


NO_KEYBOARD_TITLE = tr("TuxTalk can't read your keyboard")

MIC_NOT_ANSWERING_TITLE = tr("Microphone isn't answering")

MIC_RESTART_TITLE = tr("Audio system stopped answering")


def warn_silent_mic():
    """The microphone sent nothing at all (silence.is_dead_mic). Always
    said, like a dictation that didn't arrive: a dead wireless mic otherwise
    looks like TuxTalk ignoring you."""
    logger.warning("The microphone sent only silence (muted, unplugged or the wrong one?)")
    notify_module.notify(SILENT_MIC_TITLE, SILENT_MIC_NOTICE)


def warn_mic_not_answering():
    """The microphone's stream didn't start in time (mic_stream.start): it
    sends no sound. Always said: otherwise the press seems ignored."""
    notify_module.notify(MIC_NOT_ANSWERING_TITLE,
                         tr("It sends no sound. If it's plugged in, unplug it and plug "
                            "it back in."))


def warn_mic_restart(requested: bool):
    """A microphone stream is stuck in the audio system and no other will
    open until the service restarts: the tray was asked to (*requested*), or
    couldn't be, and the user must. Always said, once per stuck stream."""
    body = (tr("Restarting the dictation service. Try again in a moment.") if requested
            else tr("Quit TuxTalk and start it again."))
    notify_module.notify(MIC_RESTART_TITLE, body)


def warn_no_keyboard(why: str):
    """The service started after setup and no keyboard reaches it, so the
    hold key will do nothing; *why* says so and where to fix it. Always
    said, once per start: the log alone left people pressing a key that
    did nothing, with no word why."""
    notify_module.notify(NO_KEYBOARD_TITLE, why)


def warn_dictation_key_types(key: str, why: str):
    """Dictation key *key* (Alt+D) won't start dictation: a keyboard option
    makes its modifier type characters (*why*, dictation_keys.types_here)."""
    notify_module.notify(tr("{key} won't start dictation").format(key=shown_name(key)),
                         why + " " + tr("Preferences, Dictation."))


def warn_shortcut_left_out(most: int):
    """A More shortcuts combination didn't fit in the *most* the hotkey
    helper watches (hotkeys._specs_within_limit): it does nothing, and only
    the log named it."""
    notify_module.notify(tr("A TuxTalk shortcut is off"),
                         ntr("The hotkey helper watches {count} key combination at most, your "
                             "dictation keys included. Give dictation a single key, or turn "
                             "a shortcut off, in Preferences → Dictation.",
                             "The hotkey helper watches {count} key combinations at most, your "
                             "dictation keys included. Give dictation a single key, or turn "
                             "a shortcut off, in Preferences → Dictation.", most).format(
                                 count=most))


def device_name(idx) -> str:
    """The microphone's name for a notice, or "" when it can't be read."""
    try:
        return sd.query_devices(idx)["name"] if idx is not None else ""
    except Exception as e:
        logger.info(f"Could not read the name of sound device {idx}: {e}")
        return ""


def warn_mic_switched(old_idx, new_idx):
    """The microphone wouldn't open and TuxTalk is recording from another one.
    Always said: otherwise you talk into a jack with nothing plugged in and
    get silence or room noise with no idea why (a USB headset that stopped
    answering had TuxTalk record from the motherboard's input, unsaid)."""
    old, new = device_name(old_idx), device_name(new_idx)
    notice = tr("{old} didn't respond, so TuxTalk is recording from {new} instead. "
                "Unplugging the microphone and plugging it back in usually fixes this.").format(
        old=old or tr("Your microphone"), new=new or tr("another input"))
    logger.warning(f"Recording from {new or new_idx!r}: {old or old_idx!r} didn't open")
    notify_module.notify(tr("Recording from another microphone"), notice)


def report_undelivered(outcome: str, beeps_on: bool, saved_as: str | None):
    """Tell the user a dictation didn't (fully) reach the window, and how to
    get it back from Recent Dictations while its words, *saved_as*, are
    listed there (history.position), with Paste Last while they're the
    newest; else, saved or not (a Clear History since), that there's no
    copy and it's to be said again: Paste Last would type an older one,
    or that the list couldn't be read to tell.

    Always shown, whatever the notifications setting, like a missing microphone:
    otherwise words that are transcribed but never arrive look like a computer
    too slow to dictate. The low cancel beep follows the "done" beep, which has already played, so a
    desktop without notifications still hears that something went wrong.
    """
    if outcome == "password_field":
        password_field_refused(beeps_on)
        return
    at = None if saved_as is None else history.position(saved_as)
    saved = at not in (None, history.UNKNOWN)
    missing = (delivery_notices.NOT_CHECKED if at == history.UNKNOWN
               else delivery_notices.NOT_SAVED)
    message = delivery_notices.NOTICES[outcome] if saved else missing
    if outcome == "failed":
        # When the typing setup is the reason, say what fixes it.
        try:
            reason = uinput_helper.typing_blocked_reason()
            if reason:
                message = reason + " " + (tr(
                    "The dictation is saved in Recent Dictations in the TuxTalk menu: click "
                    "it to copy, then paste with Ctrl+V.") if saved else missing)
        except Exception as e:
            logger.info(f"Couldn't work out why typing failed: {e}")
    if at == 0 and live.paste_last_hotkey:
        message += " " + tr("Or press {key} to type it again where your cursor is.").format(
            key=shown_name(live.paste_last_hotkey))
    logger.warning(f"Dictation not delivered ({outcome}); told the user")
    beeps.beep(beeps_on, *CANCEL_BEEP)
    notify_module.notify(delivery_notices.TITLES[outcome], message)


def refuse_password_field(beeps_on: bool) -> bool:
    """True when the cursor is in a password field (focused_window.is_password), after
    saying so (password_field_refused)."""
    if not focused_window.is_password():
        return False
    password_field_refused(beeps_on)
    return True


def password_field_refused(beeps_on: bool) -> None:
    """Nothing is typed in a password field, and the text stays out of Recent
    Dictations too, since it may be the password itself. The cancel beep and
    a label over the window say so, whatever the notifications setting. The
    notification is only for when neither would be noticed: beeps off, or no
    X display or GTK loop for the label (the check below);
    otherwise it's a rule, not an error (like edit_problem's)."""
    logger.info("Not typed: the cursor is in a password field")
    beeps.beep(beeps_on, *CANCEL_BEEP)
    from tuxtalk.ui import screen_message
    screen_message.show_over_active_window(delivery_notices.PASSWORD_FIELD_LABEL)
    if not (beeps_on and gtk_loop.running() and os.environ.get("DISPLAY")):
        notify_module.notify(delivery_notices.PASSWORD_FIELD_TITLE,
                             delivery_notices.PASSWORD_FIELD_NOTICE)


def edit_problem(kind: str, beeps_on: bool) -> None:
    """Tell the user a voice edit didn't happen, and why. Always shown, like
    report_undelivered: otherwise nothing at all would seem to happen.

    A problem that is really a rule ("select works right after you dictate")
    opens a small window explaining it, every time, until "Don't explain
    this again" is ticked for it (explain.py); then the short floating label
    alone. The notification is for real errors only: a whole
    explanation in it is gone before it can be read."""
    message = edit_notices.NOTICES[kind]
    logger.info(f"Voice edit not done: {kind}")
    beeps.beep(beeps_on, *CANCEL_BEEP)
    from tuxtalk import explain
    # "Don't explain this again" ticked, or a window already open: the
    # label is enough. Not opened (no window could start): the notification
    # as before.
    explained = False
    if explain.should_explain(kind) and not explain.window_open():
        if explain.open_window(kind):
            return
    else:
        explained = kind in explain.EXPLANATIONS
    # Where the user is looking: over the active window (ui/screen_message.py).
    # The notification stays as a backup, in the notification history.
    try:
        from tuxtalk.ui import screen_message
        screen_message.show_over_active_window(edit_notices.LABELS[kind])
    except Exception as e:
        logger.info(f"Could not float the message over the window: {e}")
    if not explained:
        notify_module.notify(edit_notices.LABELS[kind], message)


def command_refused(label: str, sentence: str, beeps_on: bool, notify: bool = True) -> None:
    """A voice command was said and not done (apps/open_app.py, commands/command_notices.py):
    the cancel beep, *label* over the active window, where the user is
    looking, and with *notify* *sentence* in a notification, kept in the
    history as a backup. Always said: otherwise nothing at all would seem
    to happen."""
    beeps.beep(beeps_on, *CANCEL_BEEP)
    from tuxtalk.ui import screen_message
    screen_message.show_over_active_window(label)
    if notify:
        notify_module.notify(label, sentence)
