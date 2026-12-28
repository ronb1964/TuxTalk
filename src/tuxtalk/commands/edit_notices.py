"""What TuxTalk says when a voice edit, or select and move by voice, didn't
happen (notices.edit_problem), by kind: the whole sentence for the notification,
and a few words for the label floating over the window. explain.py has the
longer explanations for the kinds that are rules rather than errors.
"""
from tuxtalk.i18n import tr

NOTICES = {
    "not_installed": tr("Voice editing needs its AI. Turn it on in Preferences, Labs."),
    "not_ready": tr("Voice editing's AI is still starting. Try again in a few seconds."),
    "no_selection": tr("Select the text to change first. Then hold Shift, press your dictation "
                       "key with it, and say how to change it."),
    "too_long": tr("That's too much text to edit at once. Select a smaller part."),
    "no_instruction": tr("I didn't catch what to change. Hold Shift, press your dictation key "
                         "with it, and say it, like \u201cmake this more formal\u201d."),
    "no_answer": tr("No change: the text may already read that way. Try saying it another way."),
    "terminal": tr("Voice editing doesn't work in a terminal: there's no selection there to "
                   "replace."),
    "no_clipboard": tr("TuxTalk couldn't use the clipboard to read the selection, so nothing "
                       "was changed."),
    "clipboard_busy": tr("Your clipboard is still going back after the last edit, so nothing "
                         "was changed. Try again in a moment."),
    "window_changed": tr("You switched windows while TuxTalk was working on the edit, so "
                         "the rewrite wasn't typed. It's in Recent Dictations in the TuxTalk "
                         "menu."),
    "selection_changed": tr("The selection changed while TuxTalk was working on the edit, so "
                            "the rewrite wasn't typed. It's in Recent Dictations in the TuxTalk "
                            "menu."),
    "selection_changed_not_saved": tr("The selection changed while TuxTalk was working on "
                                      "the edit, so the rewrite wasn't typed."),
    "keys_selection_changed": tr("The selection changed before TuxTalk pressed the key, so "
                                 "nothing was changed."),
    "focus_moved": tr("You switched windows before the edit was done, so nothing was changed."),
    "cant_check_window": tr("TuxTalk couldn't tell which window has the focus, so it didn't "
                            "press Delete. Press it yourself to delete the selection."),
    "no_shortcuts": tr("Bold, italics and underline work in LibreOffice and other word "
                       "processors. This app has no formatting TuxTalk can use."),
    "cant_format": tr("Voice editing changes the words. It can't change the font, size or color."),
    "shortcut_failed": tr("TuxTalk couldn't press the keys for that. Try doing it from the "
                          "keyboard yourself."),
    "delete_partway": tr("TuxTalk's keyboard stopped while pressing Delete, so the "
                         "selection may or may not be deleted. Check before going on."),
    "nothing_said": tr("TuxTalk can only select what you just dictated, right after you "
                       "dictate it. For other text, say \u201cselect the previous 3 words\u201d "
                       "or \u201cselect the line\u201d, or use the mouse."),
    "nav_terminal": tr("Select and move by voice doesn't work in a terminal, where those "
                       "keys mean other things."),
    "undo_other_window": tr("TuxTalk can only delete what you just dictated, right after "
                            "you dictate it. Use Ctrl+Z in this app instead."),
    "edit_that_what": tr("Say what to change after \u201cedit that\u201d, for example "
                         "\u201cedit that, make it shorter\u201d."),
    "already_sent": tr("That dictation was already sent, so there's nothing to edit."),
    "not_the_dictation": tr("The text has changed since you dictated it, so \u201cedit "
                            "that\u201d left it alone. Select what to change, hold Shift and "
                            "press your dictation key with it instead."),
    "already_sent_auto": tr("That dictation was already sent, so there's nothing to edit. "
                            "With Send each dictation automatically on, tap the dictation "
                            "hotkey during the countdown to keep it, then say \u201cedit "
                            "that\u201d."),
    "tone_not_changed": tr("TuxTalk couldn't change the tone, so your words are typed as you "
                           "said them."),
    "tone_unsafe": tr("The tone wasn't changed: the rewrite changed a number or a \u201cnot\u201d, "
                      "or added too much, so your text stays as it was."),
}


# The same problems in a few words, for the label floating over the window
# (screen_message): glanced at, gone in seconds. The notification keeps the
# full sentence, in the notification history.
LABELS = {
    "not_installed": tr("Turn on voice editing's AI in Preferences"),
    "not_ready": tr("The AI is still starting"),
    "no_selection": tr("Select some text first"),
    "too_long": tr("Too much text, select less"),
    "no_instruction": tr("Didn't catch what to change"),
    "no_answer": tr("No change, try other words"),
    "terminal": tr("Can't edit in a terminal"),
    "no_clipboard": tr("Couldn't read the selection"),
    "clipboard_busy": tr("Clipboard busy, try again"),
    "window_changed": tr("Window changed, see Recent Dictations"),
    "selection_changed": tr("Selection changed, see Recent Dictations"),
    "selection_changed_not_saved": tr("Selection changed, nothing done"),
    "keys_selection_changed": tr("Selection changed, nothing done"),
    "focus_moved": tr("Window changed, nothing done"),
    "cant_check_window": tr("Couldn't check the window, nothing deleted"),
    "no_shortcuts": tr("No bold or italics in this app"),
    "cant_format": tr("Can't change font, size or color"),
    "shortcut_failed": tr("Couldn't press the keys"),
    "delete_partway": tr("Delete stopped partway, check the text"),
    "nothing_said": tr("Works only right after dictating"),
    "nav_terminal": tr("Can't select or move in a terminal"),
    "undo_other_window": tr("Works only right after dictating"),
    "edit_that_what": tr("Say what to change"),
    "already_sent": tr("Already sent, nothing to edit"),
    "not_the_dictation": tr("Text changed since, nothing done"),
    "already_sent_auto": tr("Already sent. Tap the hotkey sooner"),
    "tone_not_changed": tr("Tone not changed, typed as said"),
    "tone_unsafe": tr("Tone not changed, your text kept"),
}
