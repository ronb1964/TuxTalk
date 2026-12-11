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
from checks_open_apps import apps_seen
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
# Each desktop's file manager, and its own way to quit, run in the session;
# Dolphin has none from the command line, so it's ended.
FILE_MANAGERS = {"kde": ("dolphin", None), "gnome": ("nautilus", ("nautilus", "-q"))}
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
    """The windows the accessibility bus shows, each (app, index): title,
    or None when it didn't answer, which is not the same as no windows."""
    found = run.vm.ui("windows")
    return None if found is None else {(w["app"], w["index"]): w["title"] for w in found}


def _new_windows(run, before):
    """The windows that weren't in *before*, or None when the bus didn't answer."""
    now = _windows(run)
    return None if now is None else {key: t for key, t in now.items() if key not in before}


def _file_manager_windows(run, before, apps):
    """The new windows of *apps*, the file manager's, or None when unknown.
    By app and index, not title: another window called Home neither hides
    the file manager's nor, appearing meanwhile, counts as one."""
    new = _new_windows(run, before)
    return None if new is None else {key: t for key, t in new.items() if key[0] in apps}


def _folder_shown(run, before, apps):
    """Whether the file manager opened the folder (one of its windows titled
    with its name) or selected it in its list, where GNOME Files calls it
    "Recipes. Folder"."""
    titles = (_file_manager_windows(run, before, apps) or {}).values()
    if any(t.startswith(FOLDER) for t in titles):
        return "opened"
    item = run.vm.ui("find", "list item|table cell|icon|tree item", f"~{FOLDER}", timeout=2)
    return "selected" if item and "selected" in item["states"] else None


def _quit_file_manager(run, program, quit_it, before, apps):
    """Quit *program* in the session, with its own quit where it has one,
    killed when that isn't enough: a window left in front would take the
    next check's clicks. Whether its windows went, as the accessibility bus
    says: a bus that doesn't answer isn't taken for no windows."""
    def gone():
        return _file_manager_windows(run, before, apps) == {}
    if quit_it:
        run.vm.session(*quit_it, check=False)
        if _until(10, gone):
            return True
    run.vm.ssh(f"pkill -x {program}", check=False)
    return bool(_until(10, gone))


def _make_folder(run):
    """Makes ~/Recipes for the check: None, else why it can't. A folder or
    bookmark of that name already there would be two things called that,
    numbered, not clicked; and the check removes only a folder it made."""
    bookmarks = "~/.config/gtk-3.0/bookmarks ~/.local/share/user-places.xbel"
    made = run.vm.ssh(f"! grep -qsi '/{FOLDER}' {bookmarks} && mkdir ~/{FOLDER}", check=False)
    if made.returncode == 0:
        return None
    return (f"the VM already has a {FOLDER} folder in its home folder or its file "
            "manager's places, so the check left it alone")


@check(SECTION, "click_folder_by_name", "“click recipes” clicks the folder in the file manager",
       desktops=tuple(FILE_MANAGERS))
def click_folder_by_name(run):
    if why := run.window_blind():
        return Outcome("skip", why)
    program, quit_it = next(v for k, v in FILE_MANAGERS.items() if k in run.vm.spec.tags)
    if why := _make_folder(run):
        return Outcome("skip", why)
    try:
        with _mouse_on(run), apps_seen(run):
            return _click_in_file_manager(run, program, quit_it)
    finally:
        run.vm.ssh(f"rmdir ~/{FOLDER}", check=False)


def _click_in_file_manager(run, program, quit_it):
    """click_folder_by_name with its folder made: *program* opened at the
    home folder, "click recipes" said, and *program* quit again."""
    before = _windows(run)
    if before is None:
        return Outcome("fail", "the accessibility bus didn't say which windows were open")
    apps = set()
    run.vm.session_background("file-manager", program, run.vm.home)
    try:
        opened = _until(30, lambda: _new_windows(run, before))
        if not opened:
            return Outcome("fail", f"{program} didn't open", screenshot=run.shot("no-files"))
        apps = {app for app, _index in opened}
        time.sleep(2)
        _log, bad = _step(run, "click_recipes", CLICKED)
        done = None if bad else _until(5, lambda: _folder_shown(run, before, apps))
        shot = run.shot("click-recipes")
    finally:
        closed = _quit_file_manager(run, program, quit_it, before, apps)
    if bad:
        bad.screenshot = shot
        return bad
    if not done:
        return Outcome("fail", f"TuxTalk clicked, but {program} neither opened nor selected "
                       f"{FOLDER}", screenshot=shot)
    if not closed:
        return Outcome("fail", f"“click recipes” {done} the folder, but {program}'s window "
                       "stayed open after quitting it", screenshot=shot)
    return Outcome("pass", f"{program}: “click recipes” {done} the folder", screenshot=shot)
