"""The words the GNOME extension's menu and notices show, in the desktop's
language.

The extension runs inside GNOME Shell and can't read TuxTalk's .po files,
so the tray hands it these through GetStatus ('words'): each English text
with its translation. The extension shows the English for any text missing
(an older tray, or one not translated yet), and fills in {state} and {hotkey}
itself.
"""
from tuxtalk.i18n import tr


def words() -> dict:
    """{English: translation} for the texts the extension shows that the
    desktop's language changes; empty in English."""
    table = {
        "Dictation on/off": tr("Dictation on/off"),
        "Pause Wake Word": tr("Pause Wake Word"),
        "Resume Wake Word (paused)": tr("Resume Wake Word (paused)"),
        "Pause Wake Word (listening)": tr("Pause Wake Word (listening)"),
        "Pause Wake Word (waiting: {state})": tr("Pause Wake Word (waiting: {state})"),
        "Recent Dictations": tr("Recent Dictations"),
        "Fix a Word...": tr("Fix a Word..."),
        "Transcribe a File...": tr("Transcribe a File..."),
        "Loading the speech model...": tr("Loading the speech model..."),
        "Performance": tr("Performance"),
        "Preferences...": tr("Preferences..."),
        "Voice Commands...": tr("Voice Commands..."),
        "Your Stats...": tr("Your Stats..."),
        "Help...": tr("Help..."),
        "About TuxTalk...": tr("About TuxTalk..."),
        "Check for Updates...": tr("Check for Updates..."),
        "Checking...": tr("Checking..."),
        "Restart Service": tr("Restart Service"),
        "Quit TuxTalk": tr("Quit TuxTalk"),
        "TuxTalk Not Running": tr("TuxTalk Not Running"),
        "No dictations yet": tr("No dictations yet"),
        "Click one to copy it, then press Ctrl+V": tr("Click one to copy it, then press Ctrl+V"),
        "{hotkey} types the newest one again": tr("{hotkey} types the newest one again"),
        "Clear History": tr("Clear History"),
        "Custom (opens Preferences)": tr("Custom (opens Preferences)"),
        "Update TuxTalk to use presets": tr("Update TuxTalk to use presets"),
        "Checking for TuxTalk updates": tr("Checking for TuxTalk updates"),
        "The result shows in a moment.": tr("The result shows in a moment."),
        "TuxTalk update check failed": tr("TuxTalk update check failed"),
        "Unknown error": tr("Unknown error"),
        "TuxTalk extension update available": tr("TuxTalk extension update available"),
        "After updating TuxTalk, open Preferences → System, click Check for Updates, then "
        "Update Extension, and log out and back in.":
            tr("After updating TuxTalk, open Preferences → System, click Check for Updates, "
               "then Update Extension, and log out and back in."),
        "Opening Preferences → System: click Check for Updates, then Update Extension.":
            tr("Opening Preferences → System: click Check for Updates, then Update Extension."),
        "TuxTalk, recording": tr("TuxTalk, recording"),
        "TuxTalk, dictation on, wake word waiting": tr("TuxTalk, dictation on, wake word waiting"),
        "TuxTalk, dictation off": tr("TuxTalk, dictation off"),
        "TuxTalk, dictation on": tr("TuxTalk, dictation on"),
    }
    return {english: said for english, said in table.items() if said != english}
