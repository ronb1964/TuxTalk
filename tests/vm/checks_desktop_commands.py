"""Desktop voice commands (TuxTalk Labs, the "Apps, windows, keys and the
mouse by voice" tickbox): "snap left", "centre window", "show desktop", "go
to desktop two", "move window to desktop two", "show all windows", "lock
screen", "take a screenshot", "what can I say" and "minimize the text
editor"; the sound and music ones are in checks_sound_commands. Only a real
desktop can say whether a window landed where it was told, a desktop was
reached, a lock screen came up or a screenshot was saved.

Each check judges an effect it can see (the window's size and place, KWin's
or the X server's own answer, the sound server's volume, the pretend
player's calls, logind's LockedHint or Cinnamon's screensaver, a new file)
and never the absence of one. A desktop that can't do a command says so
with a note in the log: COSMIC can't place windows or switch desktops,
Hyprland and Sway can't snap a window, show the desktop or open an overview
and centre only a floating window, X11 desktops have no overview, a
one-screen VM has no other screen. Those are checked as the note, and
GNOME without the TuxTalk extension (which can't tell which window has the
focus) is skipped until the extension is there (checks_extension.AGAIN).
What the VM can't judge is Ron's part: how the commands feel on his own
desktop and screens.
"""
import contextlib
import re
import shlex
import time
from collections import namedtuple

import tiling

from checks_open_apps import opened_by_voice
from desktop_readings import (
    SCREENSHOT_LINE, extension_absent, overview_open, parse_numbers, parse_x11_desktops, placed_at, refused_with, say_command, screenshot_problem,
    screenshot_settled, within)
from checks_voice_actions import (
    _action_blocker, _kwin_windows, _no_editor, _not_a_command, _open_apps_on, _sink,
    _sink_state, _until, _wayland)
from harness import Abort, Outcome, SCREENSAVERS, check, heard_in, screensaver_call, session_output
from tiling import TILING
from vmlib import REMOTE

SECTION = "Desktop commands by voice"
SINK = "TT Sink"
# Where snapping, show desktop and the overview can't be done at all, which
# TuxTalk answers with its note.
NOTE_ONLY = ("cosmic", *TILING)
# The desktops whose lockers are known to tell logind they locked. There,
# and on Cinnamon and MATE, the check needs the lock up and TuxTalk to have
# confirmed it; elsewhere TuxTalk's "not confirmed" note is the right answer
# to a lock logind isn't told of. Cinnamon's and MATE's screensavers never
# set LockedHint (neither has a SetLockedHint call), so there TuxTalk and
# the check ask the screensaver itself whether the lock screen is up.
LOCK_ANSWERS = ("kde", "gnome")
# GNOME Shell's own way to put its lock screen down.
GNOME_UNLOCK = ("gdbus", "call", "--session", "--dest", "org.gnome.ScreenSaver",
                "--object-path", "/org/gnome/ScreenSaver", "--method",
                "org.gnome.ScreenSaver.SetActive", "false")
UNLOCK_TRIES = 3
# TuxTalk waits up to 30 s for the portal (90 s for its picker, which the
# window check closes itself) and 10 s for its call; then the files are
# looked for one last time.
SCREENSHOT_WAIT_S = 50
SCREENSHOTS = "~/Pictures"

# A window's place: x and y are None where the desktop doesn't tell an app.
Box = namedtuple("Box", "x y width height")
# What "take a screenshot" left: the new pictures, their sizes in bytes and
# (width, height), the log since, the report's screenshot, those kept in the VM.
Pictures = namedtuple("Pictures", "files sizes dimensions log shot kept")


# --- where windows are -------------------------------------------------------


def _sink_box(run):
    """The test window's Box: KWin's own on KDE (Wayland tells an app nothing
    of where its window is), Mutter's on GNOME while the test window has the
    focus (_reported_frame), else AT-SPI's, whose place is only known on X11.
    None when no size can be read."""
    if found := _kwin_windows(run, SINK):
        x, y, width, height = found[0]["geometry"]
        return Box(x, y, width, height)
    if frame := _reported_frame(run):
        return frame
    window = _sink(run)
    if not window or not window.get("size") or not all(window["size"]):
        return None
    x, y = window["position"] if "x11" in run.vm.spec.tags and window.get("position") \
        else (None, None)
    return Box(x, y, *window["size"])


# GetFocusedWindow's answer, as gdbus prints it: the class, the id and the
# frame, "x,y,w,h|output|..." (desktop/window_geometry.py).
_FOCUS_ANSWER = re.compile(r"\('([^']*)', '[^']*', '(-?\d+),(-?\d+),(\d+),(\d+)")


def _reported_frame(run):
    """The test window's frame as the TuxTalk extension reports it to the
    tray, Mutter's own, while the test window has the focus; None on other
    desktops, without the extension, or with another window focused. AT-SPI
    tells a window's size only, and on Zorin, under its client-side shadow,
    not even that rightly: a snap that worked failed the check."""
    if "gnome" not in run.vm.spec.tags or run.window_blind():
        return None
    found = _FOCUS_ANSWER.match(run.dbus("GetFocusedWindow").stdout.strip())
    if not found or found.group(1) != "tt-sink":       # sink.py's app id
        return None
    return Box(*map(int, found.groups()[1:]))


def _focus_sink(run):
    """Give the test window the focus again after a command moved it, with a
    click inside the window itself: the middle of the screen can lie outside
    a snapped window. Where the window's place isn't known nothing is done."""
    window = _sink(run)
    if window is None or "active" in window["states"]:
        return
    box = _sink_box(run)
    if box and box.x is not None:
        run.vm.click(box.x + box.width // 2, box.y + box.height // 2)
        time.sleep(0.5)


def _grown_to(run, fits):
    """The test window's Box once *fits*(box) holds, within 8 seconds."""
    return _until(8, lambda: (box := _sink_box(run)) and fits(box) and box)


def _snap_step(run, phrase_id, line, wide, tall, place):
    """Say a snap and wait for the test window to reach the width and height
    ratios *wide* and *tall* (low, high) of the screen, at *place*
    (placed_at) where the desktop tells it. (Outcome that stops the check or
    None, what it saw)."""
    spec = run.vm.spec
    log, heard = say_command(run, phrase_id, f"Voice command: {line}")
    if bad := _not_a_command(run, phrase_id, log, heard):
        return bad, None
    box = _grown_to(run, lambda b: within(b.width, spec.width, *wide)
                    and within(b.height, spec.height, *tall) and placed_at(b, spec, place))
    typed = run.sink_text().strip()
    now = _sink_box(run)
    shot = run.shot(phrase_id.replace("_", "-"))
    done = f"Voice command: {line}" in log
    if not done or typed or not box:
        size = f"{now.width} x {now.height} at {now.x}, {now.y}" if now else "unknown"
        return Outcome("fail", f"“{line}”: the window is {size} px on a {spec.width} x "
                       f"{spec.height} screen; typed {typed[:40]!r}; log: "
                       f"{'done' if done else 'not done'}", typed=typed,
                       screenshot=shot), None
    where = f" at {box.x}, {box.y}" if box.x is not None else " (its place can't be read)"
    return None, f"{line}: {box.width} x {box.height}{where}"


def _centred(box, spec):
    """Whether *box* sits in the middle of the screen, panels allowed for."""
    middle_x, middle_y = box.x + box.width / 2, box.y + box.height / 2
    return abs(middle_x - spec.width / 2) <= 0.08 * spec.width \
        and abs(middle_y - spec.height / 2) <= 0.12 * spec.height


def _centre_step(run, kept):
    """Say "centre window" and judge the result: the size is the *kept* Box's
    and, where the desktop tells the window's place, it is in the middle.
    (Outcome that stops the check or None, what it saw)."""
    spec = run.vm.spec
    log, heard = say_command(run, "centre_window", "Voice command: center")
    if bad := _not_a_command(run, "centre_window", log, heard):
        return bad, None
    placed = kept.x is not None

    def fits(box):
        same = abs(box.width - kept.width) <= 0.05 * kept.width \
            and abs(box.height - kept.height) <= 0.05 * kept.height
        return same and (not placed or _centred(box, spec))
    box = _grown_to(run, fits)
    now = _sink_box(run)
    shot = run.shot("centre-window")
    if "Voice command: center" not in log or not box:
        return Outcome("fail", f"“centre window”: the window was {kept} and is now {now}",
                       screenshot=shot), None
    return None, ("center: size kept, in the middle" if placed else
                  "center: size kept (its place can't be read on this desktop)")


@check(SECTION, "snap_and_centre",
       "“snap left”, “snap top right” and “centre window” place the window")
def snap_and_centre(run):
    if why := run.window_blind():
        return Outcome("skip", why)
    with _open_apps_on(run):
        if set(NOTE_ONLY) & set(run.vm.spec.tags):
            snapped = refused_with(run, "snap_left", "cant_place_here")
            if snapped.status != "pass" or not tiling.kind(run):
                return snapped
            bad, saw = _tiling_centre(run)
            return bad or Outcome("pass", f"{snapped.detail}; {saw}",
                                  screenshot=snapped.screenshot)
        run.sink_ready(fresh=True)
        if _sink_box(run) is None:
            return Outcome("skip", "this desktop reports no window sizes through AT-SPI")
        seen = []
        top = (-0.02, 0.12)         # a panel at the top is allowed for
        for phrase_id, line, wide, tall, place in (
                ("snap_left", "snap left", (0.4, 0.6), (0.8, 1.02), ((-0.02, 0.1), top)),
                ("snap_top_right", "snap top right", (0.4, 0.6), (0.35, 0.6),
                 ((0.4, 0.6), top))):
            _focus_sink(run)
            bad, saw = _snap_step(run, phrase_id, line, wide, tall, place)
            if bad:
                return bad
            seen.append(saw)
        _focus_sink(run)
        bad, saw = _centre_step(run, _sink_box(run))
        if bad:
            return bad
        return Outcome("pass", "; ".join([*seen, saw]) + "; nothing typed")


def _tiling_box(run):
    """The test window's Box as Hyprland or Sway places it, or None."""
    place = tiling.window_place(run, SINK)
    return Box(*place) if place else None


def _tiling_centre(run):
    """Hyprland and Sway centre only a floating window: "centre window" on
    the tiled test window must say so, and on it floating, in a corner, put
    it in the middle at the same size. The window is tiled again afterwards,
    as the later checks click the middle of the screen to reach it: when it
    can't be, the run stops. (Outcome that stops the check or None, what it
    saw)."""
    tiled = refused_with(run, "centre_window", "only_floating")
    if tiled.status != "pass":
        return tiled, None
    # Not a finally: an Abort raised there would replace a Ctrl+C. An
    # error of the harness's still tiles the window again, and stays the
    # Abort's cause.
    try:
        bad, saw = _centre_floating(run)
    except Exception as error:
        tiling.tile_again(run, SINK, f"; the check had stopped on: {error}", error)
        raise
    tiling.tile_again(run, SINK, f"; the check had found: {bad.detail}" if bad else "")
    return bad, saw


def _centre_floating(run):
    """"centre window" on the test window made to float in a corner: in the
    middle at the same size. (Outcome that stops the check or None, what it
    saw)."""
    spec = run.vm.spec
    refused = tiling.float_window(run, SINK, True)
    kept = _tiling_box(run)
    if kept is None or _centred(kept, spec):
        return Outcome("fail", f"the test window couldn't be made to float in a corner "
                       f"for the check: {kept}; {refused or 'every command was taken'}"), None
    log, heard = say_command(run, "centre_window", "Voice command: center")
    if bad := _not_a_command(run, "centre_window", log, heard):
        return bad, None
    box = _until(8, lambda: (b := _tiling_box(run)) and _centred(b, spec) and b)
    typed = run.sink_text().strip()
    shot = run.shot("centre-floating")
    same = box and abs(box.width - kept.width) <= 0.05 * kept.width \
        and abs(box.height - kept.height) <= 0.05 * kept.height
    if "Voice command: center" not in log or not same or typed:
        return Outcome("fail", f"“centre window” on the floating window: it was {kept} "
                       f"and is now {_tiling_box(run)}; typed {typed[:40]!r}",
                       typed=typed, screenshot=shot), None
    return None, (f"center: tiled, it said only a floating window can be; floating, it "
                  f"went from {kept.x}, {kept.y} to {box.x}, {box.y} at the same size")


# --- the desktop itself: show it, switch desktops --------------------------------

GDBUS_KWIN = ("gdbus", "call", "--session", "--dest", "org.kde.KWin", "--object-path")
KWIN_MANAGER = "org.kde.KWin.VirtualDesktopManager"
# KWin hands out ids as the property gives them, braces included on some versions.
UUID = r"\{?[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\}?"


def _kwin_call(run, path, method, *args):
    """KWin's answer to *method* of *path*, as gdbus prints it."""
    return session_output(run, *GDBUS_KWIN, path, "--method", method, *args)


def _x11_root(run, atom):
    """The number xprop reads from the X root window's *atom*, None when not."""
    return parse_numbers(session_output(run, "xprop", "-root", atom), r"=\s*(\d+)")


def _windows_hidden(run):
    """Whether the desktop is shown instead of the windows: KDE's
    showingDesktop, X11's _NET_SHOWING_DESKTOP, else the test window not
    showing with the focus (the most GNOME's Wayland tells an app)."""
    tags = run.vm.spec.tags
    if "kde" in tags:
        answer = _kwin_call(run, "/KWin", "org.freedesktop.DBus.Properties.Get",
                            "org.kde.KWin", "showingDesktop")
        return "true" in answer
    if "x11" in tags:
        return bool(_x11_root(run, "_NET_SHOWING_DESKTOP"))
    return bool(_sink_state(_sink(run)))


def _show_desktop_again(run):
    """Put the windows back: KDE directly, elsewhere with the same voice
    command."""
    if "kde" in run.vm.spec.tags:
        _kwin_call(run, "/KWin", "org.kde.KWin.showDesktop", "false")
    else:
        say_command(run, "show_desktop", "Voice command: show desktop")


@check(SECTION, "show_desktop_toggles",
       "“show desktop” hides the windows, said again brings them back")
def show_desktop_toggles(run):
    if why := run.window_blind():
        return Outcome("skip", why)
    with _open_apps_on(run):
        if set(NOTE_ONLY) & set(run.vm.spec.tags):
            return refused_with(run, "show_desktop", "cant_desktops_here")
        run.sink_ready(fresh=True)
        if _windows_hidden(run):
            return Outcome("skip", "the desktop was already shown before the check began")
        try:
            log, heard = say_command(run, "show_desktop", "Voice command: show desktop")
            if bad := _not_a_command(run, "show_desktop", log, heard):
                return bad
            hidden = _until(8, lambda: _windows_hidden(run))
            shot = run.shot("show-desktop")
            log_again, _heard = say_command(run, "show_desktop", "Voice command: show desktop")
            back = _until(8, lambda: not _windows_hidden(run))
        finally:
            if _windows_hidden(run):
                _show_desktop_again(run)
        problems = []
        if "Voice command: show desktop" not in log:
            problems.append("no “Voice command: show desktop” in the log")
        if not hidden:
            problems.append("the windows were still showing after “show desktop”")
        if "Voice command: show desktop" not in log_again:
            problems.append("said again, no “Voice command: show desktop” in the log")
        elif not back:
            problems.append("the windows didn't come back when it was said again")
        if problems:
            return Outcome("fail", "; ".join(problems), screenshot=shot)
        return Outcome("pass", "The windows were hidden, then back after saying it again",
                       screenshot=shot)


def _current_desktop(run):
    """The number from 1 of the desktop in use on KDE, X11, Hyprland and
    Sway; None on GNOME, where an app can't ask."""
    tags = run.vm.spec.tags
    if tiling.kind(run):
        return tiling.current(run)
    if "kde" in tags:
        return parse_numbers(_kwin_call(run, "/KWin", "org.kde.KWin.currentDesktop"),
                             r"\((\d+),")
    if "x11" in tags:
        index = _x11_root(run, "_NET_CURRENT_DESKTOP")
        return None if index is None else index + 1
    return None


def _desktop_count(run):
    """How many desktops there are (KDE, X11); None on GNOME, which always
    keeps an empty one beyond the last in use."""
    if "kde" in run.vm.spec.tags:
        return parse_numbers(_kwin_call(run, "/VirtualDesktopManager",
                                        "org.freedesktop.DBus.Properties.Get", KWIN_MANAGER,
                                        "count"), r"uint32 (\d+)")
    if "x11" in run.vm.spec.tags:
        return _x11_root(run, "_NET_NUMBER_OF_DESKTOPS")
    return None


def _kwin_desktop_ids(run):
    """The ids of KDE's virtual desktops."""
    return set(re.findall(UUID, _kwin_call(run, "/VirtualDesktopManager",
                                           "org.freedesktop.DBus.Properties.Get",
                                           KWIN_MANAGER, "desktops")))


@contextlib.contextmanager
def _two_desktops(run):
    """Yields None once there are two desktops and the first is in use, else
    the reason why not (a str). KDE gets a second desktop made for the
    block, which is removed afterwards (the count must then be the one it
    began with); X11 desktops can't be added from here. Afterwards the first
    desktop is in use again."""
    _back_to_first_desktop(run)
    if tiling.kind(run):            # a workspace is made by going to it
        try:
            yield None
        finally:
            _back_to_first_desktop(run)
        return
    made, original = None, None
    try:
        original = count = _desktop_count(run)
        if count == 1 and "kde" in run.vm.spec.tags:
            before = _kwin_desktop_ids(run)
            _kwin_call(run, "/VirtualDesktopManager", f"{KWIN_MANAGER}.createDesktop", "1",
                       "'TT Two'")
            time.sleep(1)
            made = next(iter(_kwin_desktop_ids(run) - before), None)
            count = _desktop_count(run)
        if count is None and "gnome" not in run.vm.spec.tags:
            yield "the number of desktops couldn't be read"
        elif count is not None and count < 2:
            yield "this desktop has one desktop and none can be added from here"
        else:
            yield None
    finally:
        _back_to_first_desktop(run)
        if made:
            _kwin_call(run, "/VirtualDesktopManager", f"{KWIN_MANAGER}.removeDesktop",
                       f"'{made}'")
            time.sleep(1)
            if _desktop_count(run) != original:
                raise Abort(f"the desktop made for the check could not be removed: "
                            f"{_desktop_count(run)} desktops, there were {original}")


def _back_to_first_desktop(run):
    """The first desktop in use again: KDE directly; GNOME through the
    TuxTalk extension, as TuxTalk asks it; X11 by the voice command, and by
    wmctrl or xdotool when that was misheard."""
    if "gnome" in run.vm.spec.tags:
        _gnome_first_workspace(run)
        return
    if tiling.kind(run):
        tiling.first_workspace(run)
        return
    if _current_desktop(run) in (None, 1):
        return
    if "kde" in run.vm.spec.tags:
        _kwin_call(run, "/KWin", "org.kde.KWin.setCurrentDesktop", "1")
        return
    say_command(run, "go_to_desktop_one", "Voice command: desktop 1")
    if _current_desktop(run) not in (None, 1):
        session_output(run, "sh", "-c", "wmctrl -s 0 || xdotool set_desktop 0")
        time.sleep(1)
        if _current_desktop(run) not in (None, 1):
            raise Abort("the first desktop could not be brought back (no wmctrl or xdotool "
                        "on this VM, and the voice command wasn't heard)")


def _gnome_desktop_command(run, action, number):
    """The TuxTalk extension's answer to DesktopCommand(*action*, *number*),
    asked directly, as TuxTalk asks it."""
    return session_output(run, "gdbus", "call", "--session", "--dest", "org.gnome.Shell",
                          "--object-path", "/io/github/ronb1964/TuxTalk/Extension",
                          "--method", "io.github.ronb1964.TuxTalk.Extension.DesktopCommand",
                          action, str(number))


def _gnome_first_workspace(run):
    """GNOME: the first workspace in use, asked of the TuxTalk extension
    directly (GNOME tells an app no workspace number), with the test window
    on it showing with the focus. A check that stopped after moving the
    window to the second one left it there: it is fetched back. Abort when
    it doesn't show, as every later check would run on the wrong workspace."""
    answer = _gnome_desktop_command(run, "desktop", 1)
    if extension_absent(answer):
        return      # no extension, so no command can have switched the workspace
    if _sink(run) is None:
        if "done" in answer:
            return  # switched, with no test window to look at
        raise Abort(f"the first GNOME workspace couldn't be asked for: {answer.strip()[:120]}")
    run.vm.click_centre()
    if _until(8, lambda: _sink_state(_sink(run)) is None):
        return
    _gnome_desktop_command(run, "desktop", 2)
    run.vm.click_centre()
    if _until(5, lambda: _sink_state(_sink(run)) is None):
        _gnome_desktop_command(run, "to desktop", 1)
        _gnome_desktop_command(run, "desktop", 1)
        run.vm.click_centre()
    if not _until(8, lambda: _sink_state(_sink(run)) is None):
        raise Abort("the first GNOME workspace could not be brought back: the test window "
                    "doesn't show with the focus")


def _sink_desktop(run):
    """The number from 1 of the desktop the test window is on: KWin's answer
    on KDE, the window manager's on X11; None on GNOME."""
    tags = run.vm.spec.tags
    if tiling.kind(run):
        return tiling.window_desktop(run, SINK)
    if "kde" in tags:
        found = _kwin_windows(run, SINK)
        return found[0]["desktop"] if found else None
    if "x11" in tags:
        script = ('for id in $(xprop -root _NET_CLIENT_LIST | grep -o "0x[0-9a-fA-F]*"); do '
                  'xprop -id "$id" _NET_WM_NAME _NET_WM_DESKTOP; done')
        return parse_x11_desktops(session_output(run, "sh", "-c", script)).get(SINK)
    return None


def _arranged(run, current, on):
    """Whether the desktop in use is *current* and the test window is on
    desktop *on*. On GNOME, which tells an app neither, the window being the
    active one stands for "it is on the desktop in use"."""
    now = _current_desktop(run)
    if now is None:
        active = "active" in ((_sink(run) or {}).get("states") or [])
        return active == (current == on)
    return now == current and _sink_desktop(run) == on


def _desktop_step(run, phrase_id, line, current, on):
    """Say *phrase_id* and wait for desktop *current* in use with the test
    window on *on*. (Outcome that stops the check or None, what it saw)."""
    log, heard = say_command(run, phrase_id, f"Voice command: {line}")
    if bad := _not_a_command(run, phrase_id, log, heard):
        return bad, None
    reached = _until(8, lambda: _arranged(run, current, on))
    typed = run.sink_text().strip()
    shot = run.shot(phrase_id.replace("_", "-"))
    done = f"Voice command: {line}" in log
    if not done or typed or not reached:
        return Outcome("fail", f"“{line}”: desktop {_current_desktop(run)} in use, the window "
                       f"on {_sink_desktop(run)}, expected {current} and {on}; typed "
                       f"{typed[:40]!r}; log: {'done' if done else 'not done'}",
                       typed=typed, screenshot=shot), None
    if _current_desktop(run) is None:
        return None, (f"{line}: the test window {'has' if current == on else 'lost'} the "
                      "focus (GNOME tells an app no desktop number, so which one is in use "
                      "isn't verified)")
    return None, f"{line}: desktop {current} in use, window on {on}"


@check(SECTION, "switch_desktops", "“go to desktop two” and “one” change the desktop")
def switch_desktops(run):
    if why := run.window_blind():
        return Outcome("skip", why)
    with _open_apps_on(run):
        if "cosmic" in run.vm.spec.tags:
            return refused_with(run, "go_to_desktop_two", "cant_desktops_here")
        with _two_desktops(run) as why:
            if why:
                return Outcome("skip", why)
            run.sink_ready(fresh=True)
            seen = []
            for phrase_id, line, current in (("go_to_desktop_two", "desktop 2", 2),
                                             ("go_to_desktop_one", "desktop 1", 1)):
                bad, saw = _desktop_step(run, phrase_id, line, current, 1)
                if bad:
                    return bad
                seen.append(saw)
            return Outcome("pass", "; ".join(seen) + "; nothing typed")


@check(SECTION, "move_window_to_desktop",
       "“move window to desktop two” sends the window there and back")
def move_window_to_desktop(run):
    if why := run.window_blind():
        return Outcome("skip", why)
    with _open_apps_on(run):
        if "cosmic" in run.vm.spec.tags:
            return refused_with(run, "move_to_desktop_two", "cant_place_here")
        with _two_desktops(run) as why:
            if why:
                return Outcome("skip", why)
            run.sink_ready(fresh=True)
            seen = []
            # GNOME removes a workspace left empty and shows the one before:
            # moving the test window, alone on the second, back to the first
            # brings the person there with it.
            back_to = 1 if "gnome" in run.vm.spec.tags else 2
            for phrase_id, line, current, on in (
                    ("move_to_desktop_two", "to desktop 2", 1, 2),
                    ("go_to_desktop_two", "desktop 2", 2, 2),
                    ("move_to_desktop_one", "to desktop 1", back_to, 1),
                    ("go_to_desktop_one", "desktop 1", 1, 1)):
                if phrase_id == "move_to_desktop_one":
                    run.vm.click_centre()       # the window must have the focus to move
                    time.sleep(0.5)
                bad, saw = _desktop_step(run, phrase_id, line, current, on)
                if bad:
                    return bad
                seen.append(saw)
            return Outcome("pass", "; ".join(seen) + "; nothing typed")


@check(SECTION, "one_screen_note", "“move window to the other screen” on one screen says so")
def one_screen_note(run):
    if why := run.window_blind():
        return Outcome("skip", why)
    with _open_apps_on(run):
        if "cosmic" in run.vm.spec.tags:
            return refused_with(run, "other_screen", "cant_place_here")
        run.sink_ready(fresh=True)
        log, heard = say_command(run, "other_screen", "Voice command: to next screen",
                           "Voice command not done: one_screen")
        if bad := _not_a_command(run, "other_screen", log, heard):
            return bad
        typed = run.sink_text().strip()
        shot = run.shot("one-screen")
        if "Voice command: to next screen" in log:
            return Outcome("skip", "this VM has more than one screen; the window was moved",
                           screenshot=shot)
        if "Voice command not done: one_screen" not in log or typed:
            return Outcome("fail", "expected the note “one_screen” and nothing typed",
                           typed=typed, screenshot=shot)
        return Outcome("pass", "TuxTalk said there is only one screen; nothing was typed",
                       screenshot=shot)


@check(SECTION, "overview",
       "“show all windows” opens the overview (not on X11 but KDE's, COSMIC, Hyprland "
       "or Sway)")
def overview(run):
    if why := run.window_blind():
        return Outcome("skip", why)
    with _open_apps_on(run):
        # KDE's X11 session has KWin's overview, as its Wayland one does.
        x11_only = "x11" in run.vm.spec.tags and "kde" not in run.vm.spec.tags
        if set(NOTE_ONLY) & set(run.vm.spec.tags) or x11_only:
            return refused_with(run, "show_all_windows", "no_overview_here")
        run.sink_ready(fresh=True)
        log, heard = say_command(run, "show_all_windows", "Voice command: overview")
        if bad := _not_a_command(run, "show_all_windows", log, heard):
            return bad
        # Waited for as open: a desktop that can't be asked (None) is no
        # answer, and is said so rather than passed.
        opened = _until(5, lambda: _overview_state(run) is True) or _overview_state(run)
        shot = run.shot("overview")
        run.vm.tap("esc")
        time.sleep(1)
        typed = run.sink_text().strip()
        done = "Voice command: overview" in log
        if not done or typed or opened is False:
            return Outcome("fail", f"expected the overview open and nothing typed; open: "
                           f"{opened}; log: {'done' if done else 'not done'}", typed=typed,
                           screenshot=shot)
        if opened is None:
            return Outcome("manual", "TuxTalk asked for the overview and nothing was typed, "
                           "but the desktop didn't say whether it opened: the screenshot "
                           "shows it", screenshot=shot)
        return Outcome("pass", "TuxTalk asked for the overview; the desktop says it was open; "
                       "Esc closed it", screenshot=shot)


def _overview_state(run):
    """Whether the desktop says its overview is open: KWin's active effects
    on KDE, GNOME Shell's OverviewActive on GNOME; None when it can't be read."""
    desktop = "kde" if "kde" in run.vm.spec.tags else "gnome"
    if desktop == "kde":
        answer = _kwin_call(run, "/Effects", "org.freedesktop.DBus.Properties.Get",
                            "org.kde.kwin.Effects", "activeEffects")
    else:
        answer = session_output(run, "gdbus", "call", "--session", "--dest", "org.gnome.Shell",
                                "--object-path", "/org/gnome/Shell", "--method",
                                "org.freedesktop.DBus.Properties.Get", "org.gnome.Shell",
                                "OverviewActive")
    return overview_open(answer, desktop)


# --- the system: lock, screenshot, the list of commands ---------------------


def _session_id(run):
    """This login session's id: the one the desktop's own programs run in.
    GNOME 46's shell runs as a systemd service without XDG_SESSION_ID, so
    logind's graphical session of the user is asked for. Never the first
    row of list-sessions: it sorts the ids as text, so the ssh session the
    command runs in ("17") can come before the desktop's ("4"), and its
    LockedHint is never "yes"."""
    sid = session_output(run, "printenv", "XDG_SESSION_ID").strip()
    return sid or run.vm.ssh("loginctl show-user $(id -un) -p Display --value",
                             check=False).stdout.strip()


def _locked(run, session):
    """What logind says of the session's LockedHint: "yes", "no" or ""."""
    return run.vm.ssh(f"loginctl show-session {session} -p LockedHint --value",
                      check=False).stdout.strip()


def _screen_locked(run, session):
    """Whether the lock screen is up: logind's LockedHint, or on Cinnamon and
    MATE, whose lockers never set it, the screensaver's own answer."""
    answer = screensaver_call(run, "GetActive")
    if answer is not None:
        return "(true,)" in answer
    return _locked(run, session) == "yes"


def _screenshots(run, newer=None):
    """The screenshot files in the home folder (Spectacle and GNOME both
    name theirs Screenshot...), only those changed since the file *newer*
    was touched when it's given."""
    since = f"-newer {newer} " if newer else ""
    out = run.vm.ssh(f"find ~ -maxdepth 4 -type f {since}-iname 'screenshot*' "
                     "\\( -iname '*.png' -o -iname '*.jpg' \\) -not -path '*/.*' "
                     "2>/dev/null", check=False)
    return {line for line in out.stdout.splitlines() if line}


def _new_screenshots(run, marker, before):
    """The screenshot files changed since *marker* was touched and not among
    *before*, those there when the check started: never a picture of the
    VM's own that something touches meanwhile (a run with --as-is)."""
    return sorted(_screenshots(run, marker) - before)


def _remove_ours(run, files, log):
    """Remove the new pictures *files* when surely the check's own: just one,
    and TuxTalk said it saved one (its log never names the file). Else
    another app's may be among them, and none is removed. Gives those kept."""
    if len(files) == 1 and re.search(SCREENSHOT_LINE + "saved", log):
        run.vm.ssh(f"rm -f {shlex.quote(files[0])}", check=False)
        return []
    return list(files)


def _with_kept(outcome, kept):
    """*outcome*, its detail naming the pictures *kept* in the VM, if any."""
    if kept:
        outcome.detail += f"; left in the VM, not known to be TuxTalk's: {', '.join(kept)}"
    return outcome


# The portal's permission for unsandboxed apps whose app id it can't tell,
# TuxTalk included ("Allow Apps to Take Screenshots?"): table, id, app.
SCREENSHOT_PERMISSION = ("screenshot", "screenshot", "")
PERMISSION_STORE = ("gdbus", "call", "--session", "--dest", "org.freedesktop.impl.portal."
                    "PermissionStore", "--object-path", "/org/freedesktop/impl/portal/"
                    "PermissionStore", "--method")


def _allow_screenshots(run):
    """Answer the screenshot portal's one-time question ahead, as Allow
    would: GNOME's and COSMIC's dialog held the keyboard for every check
    after it (the dictation service didn't start again under GNOME's; COSMIC's
    took "Pause." and kept the test window from the front), and nothing
    in the VM can click it. Whether the question shows is Ron's check."""
    table, permission_id, app = SCREENSHOT_PERMISSION
    session_output(run, *PERMISSION_STORE, "org.freedesktop.impl.portal.PermissionStore."
                   "SetPermission", table, "true", permission_id, repr(app), "['yes']")


def _png_size(run, path):
    """(width, height) of the PNG at *path* in the VM, None when unreadable."""
    reader = ("import struct, sys; head = open(sys.argv[1], 'rb').read(24); "
              "print(*struct.unpack('>II', head[16:24]))")
    out = run.vm.ssh(f"python3 -c {shlex.quote(reader)} {shlex.quote(path)}",
                     check=False).stdout.split()
    return (int(out[0]), int(out[1])) if len(out) == 2 else None


def _pictures_from(run, phrase_id, shot_name):
    """Say *phrase_id* and wait until TuxTalk can save nothing more (Escape
    at the deadline, for a question still showing): its Pictures, the
    check's own removed again."""
    marker = f"~/{REMOTE}/shot.marker"
    folder_existed = not run.vm.ssh(f"test -d {SCREENSHOTS}/Screenshots", check=False).returncode
    before, log = _screenshots(run), ""
    try:
        run.vm.ssh(f"touch {marker}")
        _typed, _heard, mark = run.say(phrase_id, wait=False)
        # One deadline, never moved: TuxTalk's own waits end within it.
        deadline = time.monotonic() + SCREENSHOT_WAIT_S
        while time.monotonic() < deadline and not screenshot_settled(run.log_since(mark)):
            time.sleep(1)
        if not screenshot_settled(run.log_since(mark)):
            # A question the portal still shows would hold the keyboard
            # for the checks after this one; Escape closes it.
            run.vm.tap("esc")
        time.sleep(2)       # a file still being written
        files = _new_screenshots(run, marker, before)
        log, shot = run.log_since(mark), run.shot(shot_name)
        sizes = [run.vm.ssh(f"stat -c %s {shlex.quote(f)}", check=False).stdout.strip()
                 for f in files]
        dimensions = [_png_size(run, f) for f in files]
    finally:
        # One last look, so a picture saved late is counted too.
        kept = _remove_ours(run, _new_screenshots(run, marker, before), log)
        if not folder_existed:
            run.vm.ssh(f"rmdir {SCREENSHOTS}/Screenshots", check=False)
        run.vm.ssh(f"rm -f {marker}", check=False)
    return Pictures(files, sizes, dimensions, log, shot, kept)


@check(SECTION, "screenshot_saved", "“take a screenshot” saves exactly one picture")
def screenshot_saved(run):
    with _open_apps_on(run):
        _allow_screenshots(run)
        run.sink_ready(fresh=True)
        found = _pictures_from(run, "take_screenshot", "screenshot")
    outcome = _not_a_command(run, "take_screenshot", found.log, heard_in(found.log))
    if outcome is None:
        problem = screenshot_problem(found.files, found.sizes, found.log)
        outcome = Outcome("fail" if problem else "pass",
                          problem or "One picture saved and removed again", screenshot=found.shot)
    return _with_kept(outcome, found.kept)


# A window's picture may carry its frame and shadow beyond the size KWin or
# AT-SPI gives for it: KDE's Breeze shadow adds about 65 px a side.
WINDOW_FRAME_PX = 160


@check(SECTION, "window_screenshot",
       "“take a screenshot of this window” saves the window, or opens the desktop's picker")
def window_screenshot(run):
    if {"gnome", "cosmic"} & set(run.vm.spec.tags):
        return _window_picker(run)
    if tiling.kind(run):
        return Outcome("skip", "windows fill the screen on this VM (opened maximized or "
                       "tabbed), so a picture of one can't be told from the whole screen's")
    with _open_apps_on(run):
        _allow_screenshots(run)
        run.sink_ready(fresh=True)
        box = _sink_box(run)
        if box is None:
            return Outcome("skip", "the test window's size can't be read here, so a picture "
                           "of it can't be told from another")
        found = _pictures_from(run, "take_window_screenshot", "window-screenshot")
    if bad := _not_a_command(run, "take_window_screenshot", found.log, heard_in(found.log)):
        return _with_kept(bad, found.kept)
    if problem := screenshot_problem(found.files, found.sizes, found.log):
        return _with_kept(Outcome("fail", problem, screenshot=found.shot), found.kept)
    size, screen = found.dimensions[0], (run.vm.spec.width, run.vm.spec.height)
    if size is None or size == screen:
        detail = f"the picture is {size}, the whole screen is {screen}"
    elif abs(size[0] - box.width) > WINDOW_FRAME_PX or abs(size[1] - box.height) > WINDOW_FRAME_PX:
        detail = f"the picture is {size}, the test window {(box.width, box.height)}"
    else:
        return _with_kept(Outcome("pass", f"One picture of the window ({size[0]}x{size[1]}, the "
                                  f"screen is {screen[0]}x{screen[1]}), removed again",
                                  screenshot=found.shot), found.kept)
    return _with_kept(Outcome("fail", detail, screenshot=found.shot), found.kept)


def _window_picker(run):
    """GNOME's and COSMIC's portals can't take one window by themselves:
    TuxTalk opens the desktop's screenshot picker. Escape there must end in
    TuxTalk's "cancelled" note with nothing saved. Whether the picker showed
    is seen in the report's screenshot; choosing a window in it is Ron's
    check."""
    with _open_apps_on(run):
        _allow_screenshots(run)
        run.sink_ready(fresh=True)
        marker, before = f"~/{REMOTE}/shot.marker", _screenshots(run)
        run.vm.ssh(f"touch {marker}")
        cancelled, shot, log = None, None, ""
        try:
            _typed, _heard, mark = run.say("take_window_screenshot", wait=False)
            run.wait_log(mark, "asked the desktop's picker", "Voice command not done",
                         "Text injected", timeout=30)
            time.sleep(4)       # the picker opening
            shot = run.shot("window-picker")
            run.vm.tap("esc")
            cancelled = _until(15, lambda: "of the window (cancelled" in run.log_since(mark))
            files, log = _new_screenshots(run, marker, before), run.log_since(mark)
        finally:
            if not cancelled:
                run.vm.tap("esc")       # a picker still open would hold the keyboard
            kept = _remove_ours(run, _new_screenshots(run, marker, before), log)
            run.vm.ssh(f"rm -f {marker}", check=False)
    if bad := _not_a_command(run, "take_window_screenshot", log, heard_in(log)):
        return _with_kept(bad, kept)
    noted = "Voice command not done: screenshot_cancelled" in log
    # The Escape is for the picker: the dictation was over by then.
    dictation_cancelled = "Recording cancelled" in log
    if not cancelled or not noted or files or dictation_cancelled:
        said = [line for line in log.splitlines()
                if "screenshot" in line.lower() or "Recording cancelled" in line]
        return _with_kept(Outcome(
            "fail", f"Escape in the picker: cancelled {bool(cancelled)}, the note {noted}, "
            f"{len(files)} picture(s) saved, the dictation cancelled {dictation_cancelled}; "
            f"log: {said}", screenshot=shot), kept)
    return _with_kept(Outcome("pass", "TuxTalk asked the desktop's picker; Escape ended it as "
                              "cancelled, with the note and nothing saved", screenshot=shot), kept)


@check(SECTION, "what_can_i_say", "“what can I say” opens the Voice Commands window")
def what_can_i_say(run):
    def window():
        return next((w for w in run.vm.ui("windows") or [] if "Voice Commands" in w["title"]),
                    None)
    with _open_apps_on(run):
        run.sink_ready(fresh=True)
        log, heard = say_command(run, "what_can_i_say", "Voice command: what can I say")
        if bad := _not_a_command(run, "what_can_i_say", log, heard):
            return bad
        shown = _until(15, window)
        shot = run.shot("what-can-i-say")
        if shown:
            run.vm.ui("click", "button", "Close", "~Voice Commands", timeout=5)
        closed = shown and _until(8, lambda: not window())
        if shown and not closed:
            run.vm.tap("esc")
            closed = _until(5, lambda: not window())
    if "Voice command: what can I say" not in log or not shown:
        return Outcome("fail", "the “Voice Commands” window never appeared", screenshot=shot)
    if not closed:
        return Outcome("fail", "the “Voice Commands” window could not be closed",
                       screenshot=shot)
    return Outcome("pass", "The Voice Commands window opened and was closed again",
                   screenshot=shot)


# --- windows by name ----------------------------------------------------------


def _editor_state(run, app, program):
    """How the editor's window looks from outside: "minimized (KWin)" or
    "shown (KWin)" (with the focus) or "unfocused (KWin)" where KWin says,
    else the window's own AT-SPI state as checks_voice_actions._sink_state
    reads it ("iconified", "gone", "unfocused", or None while it shows with
    the focus)."""
    found = _kwin_windows(run, f"~{program}")
    if found:
        if all(w["minimized"] for w in found):
            return "minimized (KWin)"
        return "shown (KWin)" if any(w["active"] for w in found) else "unfocused (KWin)"
    window = next((w for w in run.vm.ui("windows") or [] if w["app"] == app), None)
    return _sink_state(window)


# _editor_state answers that mean the window is not minimized.
SHOWING = (None, "shown (KWin)", "unfocused (KWin)")


@check(SECTION, "restore_by_name",
       "“minimize the text editor” and “restore the text editor” by name")
def restore_by_name(run):
    if why := _action_blocker(run):
        return Outcome("skip", why)
    with _open_apps_on(run), opened_by_voice(run, "open_text_editor") as opened:
        if why := _no_editor(opened):
            return Outcome("skip", why)
        app, program = opened.app, opened.program
        log, heard = say_command(run, "minimize_text_editor", "Voice command: minimize")
        if bad := _not_a_command(run, "minimize_text_editor", log, heard):
            return bad
        if tiling.kind(run):
            # No minimizing there: it must say so. Then the editor goes behind
            # the test window, or the restore below would find it in front.
            if "cant_minimize_here" not in log:
                return Outcome("fail", "“minimize the text editor” didn't say this desktop "
                               "can't do it", screenshot=run.shot("minimize-editor"))
            if (refused := tiling.focus(run, SINK)) or \
                    (state := _editor_state(run, app, program)) != "unfocused":
                return Outcome("error", "the editor couldn't be put behind the test window "
                               f"for the restore: {refused or state}")
            state = "not minimized: this desktop can't, and TuxTalk said so"
        else:
            gone = _until(8, lambda: _editor_state(run, app, program) not in SHOWING)
            state = _editor_state(run, app, program)
            if "Voice command: minimize" not in log or not gone:
                return Outcome("fail", f"“minimize the text editor”: the editor is "
                               f"{state or 'shown'}", screenshot=run.shot("minimize-editor"))
        shot = run.shot("minimize-editor")
        if state == "unfocused" and not _wayland(run):
            return Outcome("fail", "the editor lost the focus but doesn't say it is minimized, "
                           "which only a Wayland session can't tell it", screenshot=shot)
        log, heard = say_command(run, "restore_text_editor", "Voice command: restore")
        if bad := _not_a_command(run, "restore_text_editor", log, heard):
            return bad
        back = _until(10, lambda: _editor_state(run, app, program) in (None, "shown (KWin)"))
        shot = run.shot("restore-editor")
        if "Voice command: restore" not in log or "not done" in log or not back:
            return Outcome("fail", f"“restore the text editor”: the editor is "
                           f"{_editor_state(run, app, program)}", screenshot=shot)
        return Outcome("pass", f"Minimize: {state}; then shown with the focus again",
                       screenshot=shot)


def _unlock(run, session):
    """Unlock the session whatever logind says (COSMIC's locker never tells
    it), through loginctl and through sudo, and on Cinnamon, MATE and GNOME
    through their screensaver, and look again: True only when logind says
    "no", the lock screen is down (_screen_locked) and the test window shows
    with the focus, which a lock screen in front of it would take. Unknown
    is not unlocked. Asked UNLOCK_TRIES times before giving up: GNOME once
    left its lock screen up after logind's Unlock and took the next one, and
    the Abort that follows a failure skips every check after it."""
    for _attempt in range(UNLOCK_TRIES):
        for command in ("loginctl unlock-session", "sudo -n loginctl unlock-session"):
            run.vm.ssh(f"{command} {session}", check=False)
        # SetActive(false) unlocks Cinnamon's and MATE's (the manager's
        # unlock()): a lock asked of the screensaver may not be one logind's
        # unlock reaches.
        if screensaver_call(run, "SetActive", "false") is None and "gnome" in run.vm.spec.tags:
            session_output(run, *GNOME_UNLOCK)
        time.sleep(5)      # a lock that landed late is undone by this
        run.vm.click_centre()
        if _until(10, lambda: _locked(run, session) == "no"
                  and not _screen_locked(run, session)
                  and _sink_state(_sink(run)) is None):
            return True
    return False


# Last in the section, after the sound commands registered with it too: a
# lock that goes wrong ends in an Abort, which skips every check after it.
@check(SECTION, "lock_screen", "“lock screen” locks the session", last=True)
def lock_screen(run):
    session = _session_id(run)
    if not session:
        return Outcome("skip", "the desktop session's id couldn't be found")
    if _screen_locked(run, session):
        return Outcome("skip", "the VM's session was already locked")
    # Where the lock screen can be seen (logind is told, or Cinnamon's
    # screensaver is asked), it must come up; elsewhere TuxTalk's "not
    # confirmed" note is the answer.
    seen = bool({*LOCK_ANSWERS, *SCREENSAVERS} & set(run.vm.spec.tags))
    with _open_apps_on(run):
        run.sink_ready(fresh=True)
        try:
            log, heard = say_command(run, "lock_screen", "Voice command: lock screen", timeout=40)
            locked = bool(_until(5, lambda: _screen_locked(run, session)))
            if locked and set(SCREENSAVERS) & set(run.vm.spec.tags):
                # Its GetActive says only that it is on, and so does
                # TuxTalk's check: a lock stays on at a key press (the
                # password box comes up), a screen only blanked goes away.
                run.vm.tap("shift")
                time.sleep(2)
                locked = _screen_locked(run, session)
            shot = run.shot("lock-screen")
        finally:
            unlocked = _unlock(run, session)
        if not unlocked:
            raise Abort("after “lock screen” the VM's session couldn't be shown to be unlocked "
                        "(logind not saying \"no\", or the test window not in front)")
    if bad := _not_a_command(run, "lock_screen", log, heard):
        return bad
    unconfirmed = "Voice command not done: lock_unconfirmed" in log
    said = f"locked: {'yes' if locked else 'no'}; the note lock_unconfirmed: " \
           f"{'yes' if unconfirmed else 'no'}"
    if seen and locked and unconfirmed:
        return Outcome("fail", f"the screen locked, but TuxTalk said it couldn't confirm it "
                       f"({said})", screenshot=shot)
    if locked or (not seen and unconfirmed):
        unverified = "" if locked else ("; whether it really locked can't be verified on this "
                                        "desktop (the lock isn't reported to logind)")
        return Outcome("pass", f"{said}{unverified}; the VM's session was unlocked again",
                       screenshot=shot)
    return Outcome("fail", f"the session didn't lock within 5 seconds ({said})", screenshot=shot)
