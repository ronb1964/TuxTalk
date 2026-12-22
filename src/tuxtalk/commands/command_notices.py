"""The notes for a voice command that wasn't done (everyday keys, window,
desktop, sound and music commands, addresses and searches, the mouse
grid): a short label floated over the window and a sentence in a
notification, each saying what happened and what to do; and for one that
was, the log line and the ready beep, with a short label where the result
isn't seen on the screen."""
from tuxtalk.apps import app_focus
from tuxtalk.audio import beeps
from tuxtalk.desktop import detect as desktop_detect
from tuxtalk.ui import screen_message
from tuxtalk.service import notices
from tuxtalk.i18n import ntr, tr
from tuxtalk.logger import setup_logger
from tuxtalk.hotkeys.modifier_hotkeys import HELD_LIMIT_S

logger = setup_logger(__name__)

# kind -> (label, sentence). Names in braces ({app}, {folder}) are filled
# from say()'s keyword names.
NOTES = {
    "terminal": (
        tr("Doesn't apply in a terminal"),
        tr("This key doesn't apply in a terminal. Use the terminal's own keys.")),
    "no_window": (
        tr("{app} has no open window"),
        tr("There's no {app} window open to do that to. Open one, then try again.")),
    "not_running": (
        tr("{app} isn't open"),
        tr("There is no {app} running to do that to. Say \"open {app}\" first.")),
    "cant_close_here": (
        tr("Can't close windows on this desktop"),
        tr("This desktop doesn't let TuxTalk close a window. Close it yourself.")),
    "cant_switch_here": (
        tr("Can't switch windows on this desktop"),
        tr("This desktop doesn't let TuxTalk bring another window forward. Click the "
           "window you want.")),
    "cant_minimize_here": (
        tr("Can't minimize here"),
        tr("This desktop doesn't let TuxTalk minimize a window. Use your desktop's own "
           "keys.")),
    "cant_size_here": (
        tr("Can't minimize or maximize here"),
        tr("This desktop doesn't let TuxTalk change a window's size. Use the window's "
           "own buttons or your desktop's keys.")),
    "no_focused_window": (
        tr("Couldn't tell which window"),
        tr("TuxTalk couldn't tell which window has the focus, so it did nothing. Click "
           "the window and try again.")),
    # GNOME tells which window has the focus only through TuxTalk's extension,
    # which is off.
    "no_focused_window_gnome": (
        tr("Couldn't tell which window"),
        tr("TuxTalk couldn't tell which window has the focus, so it did nothing. Turn on "
           "the TuxTalk GNOME extension, or click the window and try again.")),
    "gnome_relogin": (
        tr("Log out and back in for this"),
        tr("This needs the newer TuxTalk GNOME extension. Log out and back in once, "
           "then try again.")),
    "no_browser": (
        tr("No web browser is set up"),
        tr("TuxTalk found no web browser to search with. Set a default browser in your "
           "desktop's settings.")),
    "browser_copies_alike": (
        tr("Two copies of your browser"),
        tr("Two copies of your default browser are installed, and TuxTalk can't tell their "
           "windows apart, so nothing was searched. Bring the one you want to the front, "
           "then say it again.")),
    "browser_not_started": (
        tr("Your browser didn't start"),
        tr("Your browser didn't start, so nothing was searched. Try opening it yourself.")),
    "browser_not_forward": (
        tr("The browser didn't come forward"),
        tr("Nothing was searched. Bring your browser to the front, then say it again.")),
    "address_not_opened": (
        tr("Couldn't open that address"),
        tr("TuxTalk couldn't hand the address to your browser. Try typing it there.")),
    "cant_place_here": (
        tr("Can't move windows on this desktop"),
        tr("This desktop doesn't let TuxTalk snap or move a window. Drag it, or use the "
           "desktop's own keys.")),
    "cant_desktops_here": (
        tr("Can't switch desktops here"),
        tr("This desktop doesn't let TuxTalk show the desktop or switch desktops. Use the "
           "desktop's own keys.")),
    # Hyprland and Sway centre only a floating window: a tiled one fills its tile.
    "only_floating": (
        tr("Only a floating window can be centered"),
        tr("This window is tiled, so it has no place of its own to center in. Make it float "
           "with your desktop's own keys, then say it again.")),
    "no_overview_here": (
        tr("No window overview here"),
        tr("This desktop has no overview of all windows that TuxTalk can open. Try Alt+Tab.")),
    "no_such_desktop": (
        tr("There's no desktop {number}"),
        tr("This computer has fewer desktops than that. Say a smaller number, or add "
           "desktops in your desktop's settings.")),
    "one_desktop": (
        tr("There's only one desktop"),
        tr("This computer has one desktop, so there's nowhere to go. Add desktops in your "
           "desktop's settings.")),
    "no_desktop_that_way": (
        tr("No desktop that way"),
        tr("You're on the last desktop that way. Say \"next desktop\" or \"previous "
           "desktop\" for the other way.")),
    "one_screen": (
        tr("There's only one screen"),
        tr("TuxTalk sees one screen here, so the window stays where it is.")),
    # The desktop was asked and didn't answer in time, or its script failed:
    # it can do this, so "can't here" would be wrong, and so would any claim
    # about the screens.
    "desktop_no_answer": (
        tr("The desktop didn't answer"),
        tr("The desktop didn't answer in time. It may still have done it: look before you "
           "say it again.")),
    # Sway or Hyprland answered and said no, so nothing was done.
    "desktop_refused": (
        tr("The desktop said no"),
        tr("The desktop refused to do that, so nothing changed.")),
    "no_sound_control": (
        tr("Couldn't change the volume"),
        tr("TuxTalk couldn't reach the sound system (PipeWire or PulseAudio). Use your "
           "desktop's volume control.")),
    "no_player": (
        tr("No music player to control"),
        tr("TuxTalk found no music or video player it can control. Start one, then try "
           "again.")),
    "nothing_playing": (
        tr("No music is playing"),
        tr("Nothing is playing, so there was nothing to pause.")),
    "which_player": (
        tr("Several players paused: {players}"),
        tr("More than one player is paused, so TuxTalk didn't pick one. Start the one you "
           "want yourself.")),
    "which_playing": (
        tr("Several players playing: {players}"),
        tr("More than one player is playing, so TuxTalk didn't pick one. Pause the others, "
           "then try again.")),
    "player_no_answer": (
        tr("The music player didn't answer"),
        tr("TuxTalk asked the player, but it didn't answer in time. Try again in a moment.")),
    "no_commands_window": (
        tr("Couldn't show the voice commands"),
        tr("TuxTalk's tray didn't answer. Open Voice Commands from the TuxTalk menu, or see "
           "Help, Commands.")),
    "lock_failed": (
        tr("Couldn't lock the screen"),
        tr("The computer didn't take the request to lock. Lock it from your desktop's menu.")),
    "lock_unconfirmed": (
        tr("Lock not confirmed"),
        tr("TuxTalk asked the computer to lock but couldn't confirm it did. Check the screen "
           "before you walk away.")),
    "no_screenshot_tool": (
        tr("Couldn't take a screenshot"),
        tr("TuxTalk found no way to take a screenshot on this desktop. Use your desktop's "
           "screenshot tool, often the Print Screen key.")),
    "screenshot_unconfirmed": (
        tr("Screenshot not confirmed"),
        tr("TuxTalk asked for a screenshot, but didn't hear back. It may still be saved "
           "where your desktop keeps screenshots.")),
    "screenshot_cancelled": (
        tr("Screenshot cancelled"),
        tr("The screenshot was cancelled, so nothing was saved.")),
    "screenshot_picker_open": (
        tr("Screenshot tool already open"),
        tr("Choose the window in the screenshot tool that's open, or press Escape there.")),
    "cant_window_screenshot_here": (
        tr("Can't take just the window here"),
        tr("This desktop can't take a screenshot of one window. Say \"take a screenshot\" "
           "for the whole screen.")),
    "grid_needs_x": (
        tr("The mouse grid needs X (XWayland) here"),
        tr("This desktop has no X display for TuxTalk to draw the grid on. \"Left click\" and "
           "\"right click\" still click where the pointer is.")),
    "grid_needs_compositing": (
        tr("The mouse grid needs see-through windows here"),
        tr("This desktop isn't drawing windows see-through (compositing is off), so the grid "
           "would hide the screen. Turn compositing on in the desktop's settings. \"Left "
           "click\" and \"right click\" still click where the pointer is.")),
    "no_cell": (
        tr("No cell {number} here"),
        tr("The grid has no cell {number}. Say one of the numbers on the screen.")),
    "say_a_number": (
        tr("Say a number first"),
        tr("There's more than one screen, so say the number of a cell, or \"click\" and "
           "the number.")),
    "nudge_needs_a_number": (
        tr("Say a number first"),
        tr("Say the number of a part first, then \"left\", \"right\", \"up\" or \"down\" "
           "to move the dot.")),
    "smallest": (
        tr("That's as small as it goes"),
        tr("The cells can't get any smaller. Say \"click\" to click the middle, or "
           "\"click\" and a number.")),
    "cant_place": (
        tr("Can't place the pointer exactly on this screen setup"),
        tr("TuxTalk couldn't put the pointer exactly on that spot, so it didn't click. Use "
           "the mouse for this one.")),
    "zoom_not_back": (
        tr("Not clicked: the desktop is still zoomed in"),
        tr("TuxTalk couldn't put the desktop's zoom back, and a click would land where you "
           "can't see it. Zoom out with your desktop's own zoom keys, then say it again.")),
    "click_key_held": (
        tr("Not clicked: a dictation key stayed down"),
        ntr("Your dictation key read as held down for {seconds} second, and the click "
            "would have been a Ctrl or Alt click. Let go of the key and say it again.",
            "Your dictation key read as held down for {seconds} seconds, and the click "
            "would have been a Ctrl or Alt click. Let go of the key and say it again.",
            int(HELD_LIMIT_S)).format(seconds=f"{HELD_LIMIT_S:g}")),
    "pointer_failed": (
        tr("The mouse didn't work this time"),
        tr("TuxTalk's virtual pointer didn't move or click. Say it again; if it keeps "
           "happening, open Preferences, System, Show system check.")),
    # Clicking by name (click_by_name).
    "cant_see_buttons": (
        tr("Can't see this window's buttons"),
        tr("This window doesn't tell TuxTalk what's in it, so nothing was clicked. Say "
           "\"mouse grid\" to click with the grid instead.")),
    "nothing_to_number": (
        tr("Nothing to click here"),
        tr("TuxTalk found nothing it can click in this window. Say \"mouse grid\" to click "
           "with the grid instead.")),
    "numbers_need_x": (
        tr("Numbers need X (XWayland) here"),
        tr("This desktop has no X display for TuxTalk to draw the numbers on. \"Click\" and "
           "a name still work.")),
    "no_number": (
        tr("No number {number} here"),
        tr("There's no number {number} on the screen. Say one of the numbers shown, or "
           "\"hide numbers\".")),
    "not_clicked": (
        tr("Couldn't click \u201c{name}\u201d"),
        tr("The window didn't take the click. Say \"mouse grid\" to click with the grid "
           "instead.")),
}

# Slips while picking a spot in the mouse grid or a click number, which
# stay up: the beep and the label over the window say it, and a
# notification each time would cover the zoomed view and fill the history.
_GRID_SLIPS = frozenset({"no_cell", "say_a_number", "nudge_needs_a_number", "smallest",
                        "no_number"})

# kind -> label, for a command that was done but whose result the user may
# not see (the volume level, the player paused), filled as say()'s are.
DONE: dict[str, str] = {
    "volume": tr("Volume {percent}%"),
    "muted": tr("Sound muted"),
    "unmuted": tr("Sound on"),
    "screenshot_saved": tr("Screenshot saved in {folder}"),
    "screenshot_saved_unseen": tr("Screenshot saved"),
}


def say(kind: str, beeps_on: bool, **names) -> None:
    """Tell the user the command of *kind* (a NOTES key) wasn't done: the
    cancel beep, the label over the window and the sentence in a
    notification, but for a slip in the mouse grid (_GRID_SLIPS). *names*
    fill the names in braces in the texts."""
    label, sentence = NOTES[kind]
    logger.info(f"Voice command not done: {kind}")
    notices.command_refused(label.format(**names), sentence.format(**names), beeps_on,
                            notify=kind not in _GRID_SLIPS)


def tell(kind: str, beeps_on: bool, **names) -> None:
    """Tell the user the command of *kind* (a DONE key) was done: the ready
    beep and the label over the window, as news rather than a warning. No
    notification: there is nothing to do about it."""
    logger.info(f"Voice command done: {kind}")
    beeps.beep(beeps_on, *beeps.READY_BEEP)
    screen_message.show_over_active_window(DONE[kind].format(**names), warning=False)


def say_focus_unknown(beeps_on: bool) -> None:
    """The desktop didn't say which app has the focus, so a key or a search
    wasn't done. On GNOME that is usually the TuxTalk extension being off;
    with it on (the tray slow to answer), clicking the window is the advice."""
    off = (desktop_detect.get_desktop_environment() == "gnome"
           and not app_focus.extension_enabled())
    say("no_focused_window_gnome" if off else "no_focused_window", beeps_on)


def outcome(sent, what: str, beeps_on: bool) -> bool:
    """After the voice command *what* sent its keys (keyboard_output.
    send_only_into's *sent*): "Voice command: *what*" and the ready beep
    when they went in, else the note for why not, where Esc ("cancelled")
    has said so already. True when they went in."""
    if sent is True:
        logger.info(f"Voice command: {what}")
        beeps.beep(beeps_on, *beeps.READY_BEEP)
    elif sent != "cancelled":
        notices.edit_problem("focus_moved" if sent == "moved" else "shortcut_failed", beeps_on)
    return sent is True
