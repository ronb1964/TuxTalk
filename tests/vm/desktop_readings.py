"""What the desktop command checks read and say: the desktop's own answers
(xprop, wpctl, pactl, KWin's and GNOME Shell's), parsed, and a phrase said
with what came of it. Kept apart from the checks so each reading can be
pinned by a test (tests/test_vm_desktop_checks.py).
"""
import re
import time

from checks_voice_actions import _not_a_command
from harness import Outcome, heard_in

# TuxTalk's log line for either screenshot command and what came of it.
SCREENSHOT_LINE = r"Voice command: take a screenshot(?: of the window)? \("


def parse_numbers(text, pattern):
    """The first group of *pattern* in *text* as an int, None when it isn't there."""
    found = re.search(pattern, text or "")
    return int(found.group(1)) if found else None


def within(value, total, low, high):
    """Whether *value* is between *low* and *high* of *total*."""
    return low <= value / total <= high


def parse_x11_desktops(text):
    """{window name: desktop number from 1} of `xprop -id ... _NET_WM_NAME
    _NET_WM_DESKTOP` blocks run one after the other. A window on all
    desktops (0xFFFFFFFF) is left out."""
    found, name = {}, None
    for line in text.splitlines():
        if line.startswith("_NET_WM_NAME"):
            name = line.partition("=")[2].strip().strip('"')
        elif line.startswith("_NET_WM_DESKTOP") and name is not None:
            number = parse_numbers(line, r"=\s*(\d+)")
            if number is not None and number < 0xFFFF:
                found[name] = number + 1
            name = None
    return found


def parse_output_volume(volume, muted=None):
    """(percent, muted) from `wpctl get-volume` ("Volume: 0.50 [MUTED]"), or
    from `pactl get-sink-volume` and `pactl get-sink-mute` ("... / 50% / ...",
    "Mute: yes") when *muted* is given. None when it isn't readable."""
    if muted is None:
        found = re.search(r"Volume:\s*([\d.]+)", volume)
        return (round(float(found[1]) * 100), "[MUTED]" in volume) if found else None
    found = re.search(r"/\s*(\d+)%\s*/", volume)
    return (int(found[1]), "yes" in muted) if found else None


def extension_absent(answer):
    """Whether gdbus's *answer* says GNOME Shell has no TuxTalk extension
    serving DesktopCommand (not installed, or the old one before a logout),
    as opposed to one that failed or didn't answer."""
    return any(f"org.freedesktop.DBus.Error.{name}" in answer
               for name in ("UnknownMethod", "UnknownObject", "UnknownInterface"))


def placed_at(box, spec, place):
    """Whether *box*'s corner is where a snap *place* puts it: (low, high)
    of the screen's width for x and of its height for y. True where the
    desktop doesn't tell an app where its window is (x is None)."""
    if box.x is None:
        return True
    (x_low, x_high), (y_low, y_high) = place
    return within(box.x, spec.width, x_low, x_high) and within(box.y, spec.height, y_low, y_high)


def overview_open(answer, desktop):
    """Whether the overview is open, from gdbus's answer: KWin's
    activeEffects ("(<['blur', 'overview']>,)") on KDE, GNOME Shell's
    OverviewActive ("(<true>,)") on GNOME. None when it isn't readable."""
    if desktop == "kde":
        found = re.search(r"\[(.*)\]", answer or "")
        return None if found is None else "'overview'" in found[1]
    found = re.search(r"<(true|false)>", answer or "")
    return None if found is None else found[1] == "true"


def screenshot_problem(files, sizes, log):
    """What is wrong with what "take a screenshot" left: no picture, TuxTalk
    not saying it saved one, two pictures (a second shot after the first may
    have been taken), or an empty one. None when it is exactly one saved
    picture."""
    if not files or not re.search(SCREENSHOT_LINE + "saved", log):
        said = [line for line in log.splitlines() if "screenshot" in line.lower()]
        return f"no new picture was saved; log: {said}"
    if len(files) > 1:
        return f"{len(files)} pictures were saved: a second screenshot was taken"
    if not all(size and int(size) > 0 for size in sizes):
        return "the saved picture is empty"
    return None


def screenshot_settled(log):
    """Whether "take a screenshot" can't save anything more: TuxTalk said it
    saved one, or gave a note, or typed the words. Not "not confirmed": the
    portal's request is still open then, and a picture can come later."""
    if "screenshot_unconfirmed" in log or re.search(SCREENSHOT_LINE + "unconfirmed", log):
        return False
    return bool(re.search(SCREENSHOT_LINE, log)) or any(
        line in log for line in ("Voice command not done", "Text injected"))


def say_command(run, phrase_id, *done, timeout=30):
    """Say *phrase_id*, wait for the log to show one of *done*, a refusal or
    the words typed instead, and give (the log since, what Parakeet heard).
    The window in front is the caller's business."""
    _typed, _heard, mark = run.say(phrase_id, wait=False)
    run.wait_log(mark, *done, "Voice command not done", "Text injected", timeout=timeout)
    time.sleep(1.5)
    log = run.log_since(mark)
    return log, heard_in(log)


def refused_with(run, phrase_id, note):
    """The Outcome of *phrase_id* said where the desktop can't do it: the
    log must hold the note *note* and nothing may be typed."""
    run.sink_ready(fresh=True)
    log, heard = say_command(run, phrase_id, f"Voice command not done: {note}")
    if bad := _not_a_command(run, phrase_id, log, heard):
        return bad
    typed = run.sink_text().strip()
    shot = run.shot(f"{phrase_id}-note")
    if f"Voice command not done: {note}" not in log or typed:
        return Outcome("fail", f"expected the note “{note}” and nothing typed", typed=typed,
                       screenshot=shot)
    return Outcome("pass", f"This desktop can't do it, and TuxTalk said so (“{note}”); "
                   "nothing was typed", screenshot=shot)
