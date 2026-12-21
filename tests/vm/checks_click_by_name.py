"""Clicking by name (TuxTalk Labs, the "Apps, windows, keys and the mouse by
voice" tickbox): "click apple" presses the button called Apple, "click
cherry" with two called Cherry numbers just those two and "number two"
presses the second, "show numbers" numbers everything in the window and
"hide numbers" takes them down, and in KDE's and GNOME's file manager
"click recipes" clicks the folder of that name. Only a real desktop's
accessibility bus can say what a window holds and whether a press reached
it.

The buttons are guest/sink.py's "named" window, which logs each press
however it came, through the accessibility bus or the pointer. Help names
KDE and GNOME apps, Firefox and Chrome; the test window is a GTK app, so
these run on every VM. GNOME without the TuxTalk extension, which can't
tell which window has the focus, is skipped until the extension is there
(checks_extension.AGAIN). What the VMs can't judge is Ron's: real apps,
web pages, and how it feels.
"""
import re
import time

from checks_mouse import _buttons, _mouse_on, _step
from checks_open_apps import apps_seen, window_of
from checks_voice_actions import _until
from harness import Outcome, check

SECTION = "Mouse by voice"
NAMED = "TT Named"
NAMED_FILE = "named"
# TuxTalk's log lines (click_by_name, click_numbers); a name pressed isn't logged.
CLICKED = "Clicked by name: a"
SHOWN = re.compile(r"Click numbers: (\d+) shown")
# The window holds four buttons; anything else the desktop draws in it may be
# numbered too.
BUTTONS = 4
# Each desktop's file manager: its program, its own way to quit, run in the
# session (Dolphin has none from the command line, so it's ended), and the
# names its windows' application may have on the accessibility bus. Another
# app's window opening meanwhile, a notification say, is never taken for it.
FILE_MANAGERS = {"kde": ("dolphin", None, ("dolphin", "org.kde.dolphin")),
                 "gnome": ("nautilus", ("nautilus", "-q"),
                           ("nautilus", "org.gnome.Nautilus", "Files"))}
# Made in the home folder for the check. No sidebar or Places entry has
# this name: two things called the same are numbered, not clicked.
FOLDER = "Recipes"


def _named_window(run):
    """The named buttons window open for the block, with no presses yet."""
    return _buttons(run, NAMED_FILE, NAMED, "named")


def _pressed(run):
    """The named window's presses, oldest first ("Cherry 2")."""
    time.sleep(0.5)
    return [line for line in run.sink_text(NAMED_FILE).splitlines() if line.strip()]


def numbers_shown(log):
    """How many click numbers the *log* says went up last, or None."""
    found = SHOWN.findall(log or "")
    return int(found[-1]) if found else None


@check(SECTION, "click_by_name", "“click apple” presses the button called Apple")
def click_by_name(run):
    if why := run.window_blind():
        return Outcome("skip", why)
    with _mouse_on(run), apps_seen(run), _named_window(run):
        _log, bad = _step(run, "click_apple", CLICKED)
        pressed = _pressed(run)
        shot = run.shot("click-apple")
    if bad:
        bad.screenshot = shot
        return bad
    if pressed != ["Apple 1"]:
        return Outcome("fail", f"the window's presses were {pressed}, not Apple's alone",
                       screenshot=shot)
    return Outcome("pass", "Apple was pressed, and nothing else", screenshot=shot)


@check(SECTION, "click_by_name_numbers",
       "“click cherry” numbers the two called Cherry, and “number two” presses the second")
def click_by_name_numbers(run):
    if why := run.window_blind():
        return Outcome("skip", why)
    with _mouse_on(run), apps_seen(run), _named_window(run):
        log, bad = _step(run, "click_cherry", "Click numbers: ")
        shot = run.shot("click-cherry-numbers")
        if not bad and numbers_shown(log) != 2:
            bad = Outcome("fail", f"“click cherry” put up {numbers_shown(log)} numbers, not 2")
        if not bad:
            log, bad = _step(run, "click_number_two", CLICKED)
        pressed = _pressed(run)
    if bad:
        bad.screenshot = bad.screenshot or shot
        return bad
    if pressed != ["Cherry 2"]:
        return Outcome("fail", f"the window's presses were {pressed}, not the second "
                       "Cherry's alone", screenshot=shot)
    if "Click numbers hidden: one was picked" not in log:
        return Outcome("fail", "the numbers didn't go once one was picked", screenshot=shot)
    return Outcome("pass", "The two Cherry buttons got numbers 1 and 2; “number two” pressed "
                   "the second and the numbers went", screenshot=shot)


@check(SECTION, "click_show_numbers",
       "“show numbers” numbers everything in the window, “hide numbers” takes them down")
def click_show_numbers(run):
    """No number is said here: they go in the order the app lists its
    widgets, and what the desktop draws in the window (GNOME's title bar,
    with its Close) can come before the four buttons, so no number is sure
    to be a known button. A number pressing what it names is checked by
    click_by_name_numbers, through the same numbers."""
    if why := run.window_blind():
        return Outcome("skip", why)
    with _mouse_on(run), apps_seen(run), _named_window(run):
        log, bad = _step(run, "show_numbers", "Click numbers: ")
        shot = run.shot("show-numbers")
        shown = numbers_shown(log)
        if not bad and (shown or 0) < BUTTONS:
            bad = Outcome("fail", f"{shown} numbers went up for a window of {BUTTONS} buttons")
        if not bad:
            _log, bad = _step(run, "hide_numbers", "Click numbers hidden: asked")
        pressed = _pressed(run)
    if bad:
        bad.screenshot = bad.screenshot or shot
        return bad
    if pressed:
        return Outcome("fail", f"showing and hiding the numbers pressed {pressed}",
                       screenshot=shot)
    return Outcome("pass", f"{shown} numbers went up and came down when asked; nothing was "
                   "pressed", screenshot=shot)


def _windows(run):
    """The windows the accessibility bus shows, each (process id, index):
    its ui.py entry, or None when the bus didn't answer, which is not the
    same as no windows. Not by app name: each process of an app has its
    own window 0."""
    found = run.vm.ui("windows")
    return None if found is None else {(w["pid"], w["index"]): w for w in found}


def _file_manager_windows(run, before, names):
    """The windows that weren't in *before* of the app called one of
    *names*, the file manager's, or None when the bus didn't answer. Not by
    title: another window called Home neither hides the file manager's nor,
    appearing meanwhile, counts as one."""
    now = _windows(run)
    return None if now is None else {key: w for key, w in now.items()
                                     if key not in before and window_of(w["app"], names)}


def _folder_shown(run, before, names):
    """Whether the file manager opened the folder (one of its windows titled
    with its name) or selected it in its list, where GNOME Files calls it
    "Recipes. Folder". Only its own windows are looked in: a Recipes
    selected in another app is not the click's."""
    windows = _file_manager_windows(run, before, names) or {}
    if any(w["title"].startswith(FOLDER) for w in windows.values()):
        return "opened"
    for pid, index in windows:
        # The app too: without a process id, ui.py would look in every app's window.
        item = run.vm.ui("find", "list item|table cell|icon|tree item", f"~{FOLDER}",
                         timeout=2, app=windows[pid, index]["app"], pid=pid, index=index)
        if item and "selected" in item["states"]:
            return "selected"
    return None


def _quit_file_manager(run, program, quit_it, before, names):
    """Quit *program* in the session, with its own quit where it has one,
    killed when that isn't enough: a window left in front would take the
    next check's clicks. Its windows left as the accessibility bus says
    afterwards: {} when they went, None when the bus didn't answer."""
    def gone():
        return _file_manager_windows(run, before, names) == {}
    if quit_it:
        run.vm.session(*quit_it, check=False)
        if _until(10, gone):
            return {}
    run.vm.ssh(f"pkill -x {program}", check=False)
    return {} if _until(10, gone) else _file_manager_windows(run, before, names)


# The file managers' places: GTK's bookmarks (a link, then the name shown
# if it has one) and KDE's (each with a title).
BOOKMARKS = "~/.config/gtk-3.0/bookmarks ~/.local/share/user-places.xbel"
# _make_folder's exit statuses for a place and for a folder already there.
PLACE_THERE, FOLDER_THERE = 3, 4


def _make_folder(run):
    """Makes ~/Recipes for the check: None, else why it can't. A folder or
    place called that already there would be two things called that,
    numbered, not clicked; and the check removes only a folder it made. A
    place counts by its name shown as well as where it leads, so any
    mention of the name in the places is one."""
    made = run.vm.ssh(f"grep -qsi {FOLDER} {BOOKMARKS} && exit {PLACE_THERE}; "
                      f"[ -e ~/{FOLDER} ] && exit {FOLDER_THERE}; mkdir ~/{FOLDER}",
                      check=False)
    if made.returncode == 0:
        return None
    if made.returncode == PLACE_THERE:
        return (f"the file manager's places already name {FOLDER}, so the check didn't "
                "make a second thing called that")
    if made.returncode == FOLDER_THERE:
        return f"the VM already has a {FOLDER} in its home folder, so the check left it alone"
    return f"~/{FOLDER} couldn't be made: {made.stderr.strip() or made.returncode}"


@check(SECTION, "click_folder_by_name", "“click recipes” clicks the folder in the file manager",
       desktops=tuple(FILE_MANAGERS))
def click_folder_by_name(run):
    if why := run.window_blind():
        return Outcome("skip", why)
    if _plasma_5(run):
        return Outcome("skip", "Dolphin in Plasma 5 doesn't say its folders can be selected, as "
                       "Help says (CODE_HEALTH row 195)")
    manager = next(v for k, v in FILE_MANAGERS.items() if k in run.vm.spec.tags)
    # Its quit or pkill afterwards would end a file manager already running
    # too (the VM user's, with --as-is), and GNOME Files opens the check's
    # window inside it.
    if not run.vm.ssh(f"pgrep -x {manager[0]}", check=False).returncode:
        return Outcome("skip", f"{manager[0]} was already running, and quitting it after the "
                       "check would close its own windows too")
    if why := _make_folder(run):
        return Outcome("skip", why)
    try:
        with _mouse_on(run), apps_seen(run):
            return _click_in_file_manager(run, *manager)
    finally:
        run.vm.ssh(f"rmdir ~/{FOLDER}", check=False)


def _plasma_5(run):
    # Without a display Qt aborts before it prints the version.
    version = run.vm.ssh("QT_QPA_PLATFORM=offscreen plasmashell --version 2>/dev/null",
                         check=False).stdout.split()
    return "kde" in run.vm.spec.tags and bool(version) and version[-1].startswith("5.")


def _click_in_file_manager(run, program, quit_it, names):
    """click_folder_by_name with its folder made: *program* opened at the
    home folder, "click recipes" said, and *program* quit again."""
    before = _windows(run)
    if before is None:
        return Outcome("fail", "the accessibility bus didn't say which windows were open")
    run.vm.session_background("file-manager", program, run.vm.home)
    try:
        if not _until(30, lambda: _file_manager_windows(run, before, names)):
            return Outcome("fail", f"{program} didn't open", screenshot=run.shot("no-files"))
        time.sleep(2)
        _log, bad = _step(run, "click_recipes", CLICKED)
        done = None if bad else _until(5, lambda: _folder_shown(run, before, names))
        shot = run.shot("click-recipes")
    finally:
        left = _quit_file_manager(run, program, quit_it, before, names)
    if bad:
        bad.screenshot = shot
        return bad
    if not done:
        return Outcome("fail", f"TuxTalk clicked, but {program} neither opened nor selected "
                       f"{FOLDER}", screenshot=shot)
    if left is None:
        return Outcome("fail", f"“click recipes” {done} the folder, but whether {program}'s "
                       "window closed after quitting it couldn't be read: the accessibility "
                       "bus stopped answering", screenshot=shot)
    if left:
        return Outcome("fail", f"“click recipes” {done} the folder, but {program}'s window "
                       "stayed open after quitting it", screenshot=shot)
    return Outcome("pass", f"{program}: “click recipes” {done} the folder", screenshot=shot)
