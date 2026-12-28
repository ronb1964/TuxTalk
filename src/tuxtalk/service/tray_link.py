"""The dictation service's side of its D-Bus link to the tray: telling it
when recording starts and stops and when a hotkey is pressed, and asking it
to show the voice commands or Preferences, or to restart the service (a
microphone stuck in the audio system). The tray re-sends these to the GNOME
extension.
Every call has a short time limit: a busy or missing tray must never hold
up a dictation."""
from tuxtalk.desktop import focused_window
from tuxtalk.dbus_names import DBUS_INTERFACE, DBUS_NAME, DBUS_PATH
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)


def call(method: str, *args, what: str, signature: str | None = None) -> bool:
    """Call the tray's D-Bus *method* with *args*: whether it answered. A
    failure, dbus itself missing included, is logged as "Could not {what}"
    and never raised.

    Every call has the short time limit focused_window.TRAY_TIMEOUT_S: some
    are made with every keyboard exclusively grabbed. Arguments that aren't
    plain strings or booleans need their D-Bus *signature* ("u" for a
    process id, "as" for a list of strings); without one dbus-python
    guesses from the Python values.

    Each call goes to the well-known name, so the bus delivers it to
    whichever tray holds it now: a service that outlived a crashed tray
    reaches the one opened again. It goes on dbus_calls' connection, as it
    is made from the hotkey loop and the dictation worker.
    """
    try:
        from tuxtalk import dbus_calls
        dbus_calls.session().call_blocking(DBUS_NAME, DBUS_PATH, DBUS_INTERFACE, method,
                                           signature, args, timeout=focused_window.TRAY_TIMEOUT_S)
        return True
    except Exception as e:
        logger.info(f"Could not {what}: {e}")
        return False


def notify_recording_state(is_recording: bool):
    """Tell the tray recording started or stopped. The tray owns the D-Bus
    name the GNOME extension listens to, and emits the signal for us."""
    call("NotifyRecordingState", is_recording, what="notify tray of recording state")


def notify_hotkey_pressed(key_name: str):
    """Tell the tray which dictation key was pressed during the hotkey test;
    its D-Bus service emits the HotkeyPressed signal Preferences listens for."""
    call("NotifyHotkeyPressed", key_name, what="notify tray of hotkey press")


def restart_service():
    """Ask the tray to restart the dictation service: whether it took the
    request (a service running without a tray has none to ask)."""
    return call("RestartService", what="ask the tray to restart the service")


def show_voice_commands():
    """Tell the tray to show the voice commands quick reference: whether it
    answered."""
    return call("ShowVoiceCommands", what="show voice commands via D-Bus")


def open_preferences():
    """Tell the tray to open Preferences, or bring an open one to the front."""
    call("OpenPreferences", what="open Preferences via D-Bus")
