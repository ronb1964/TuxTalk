"""Which window has the focus, and whether the cursor is in a password field there.

Paste picks its shortcut by the focused window's class (Ctrl+Shift+V in a
terminal), and typing goes nowhere near a password field. Typing that waited
for a Right Ctrl or Right Alt dictation key, and an automatic send, also need
to know whether the window is still the one the text went to, so a look
(look()) says which window it is too, asking each source once:

  1. the tray, which the KWin script (desktop/kwin_focus.py) and the GNOME extension
     tell on every focus change: the class, the window's own id and its frame;
  2. when they haven't told it all, Sway, i3, Hyprland, niri, COSMIC or X11
     directly (desktop/compositor_focus.py).

Which window it is, is the compositor's own id for it wherever one is known:
KWin's internalId, Mutter's window id, X11's window, Sway's and i3's con id,
Hyprland's address, niri's id. It stays the same when the window moves, and
tells two windows of one app apart. Each id is tagged with where it came
from, the tray or the compositor: on an X11 session of KDE or GNOME, a tray
that didn't answer in time leaves the look to X11, whose number for the same
window is another one. Without an id only the app is known, as on COSMIC,
which tells only the class: the GNOME extension from before it sent one
(still loaded until the user logs out and in after an update) tells the
window's frame too, but that changes when the window moves or is resized,
and two maximized windows of one app share it.

TuxTalk's own windows have no class here: the paste shortcut isn't picked
for them. Whether it is one of TuxTalk's still counts, wherever it was told
and with or without an id ("own"): an automatic Enter never goes into one,
where it would press its default button, and a key said after the words
only when they were dictated there. wl-copy's brief window, which the tray
leaves out of its reports, counts as unknown.

Which rules hold is acts_as's: the class itself, except in the terminal
panel inside Kate, KDevelop or Dolphin, which is a terminal.
"""
import os
import re
import threading
import time
from typing import NamedTuple

from tuxtalk.desktop import compositor_focus
from tuxtalk.dbus_names import DBUS_INTERFACE, DBUS_NAME, DBUS_PATH
from tuxtalk.logger import setup_logger
from tuxtalk.desktop.window_classes import (has_terminal_panel, is_desktop_shell, is_spreadsheet,
                                            is_terminal_class, may_run_a_line)

logger = setup_logger(__name__)

# How long any call to the tray may take: these questions, and the
# dictation service's notices to it (service/tray_link.py). The tray answers from a cache
# in a millisecond; this is for one whose loop is busy (Preferences opening,
# a Whisper model loading), which would otherwise leave the class unknown
# and pick the wrong paste shortcut. dbus-python's default is 25 seconds, and
# the calls come from the typing thread and the hotkey loop, which holds
# every keyboard grabbed while recording: a wedged tray or session bus would
# freeze the keyboard that long. The bus daemon gets the same limit.
TRAY_TIMEOUT_S = 1.5
# How long the tray may take for the look before each part of a delivery
# (quick_look) before it's asked once more: it answers from a cache in a
# millisecond, and a dictation of many lines has a look a line and a break.
QUICK_LOOK_S = 0.15
# A look after a password field question that took longer than the
# question itself may (atspi_helper.RECHECK_BUDGET_S) leaves its answer
# stale: a click into a password field meanwhile.
_STALE_AFTER_S = 0.05


class Destination(NamedTuple):
    """Where keys go: the focused window's class and which window it is
    (look()), each None when not known, and whether the cursor is in a
    password field."""
    wm_class: str | None
    window: tuple | None
    password: bool = False


def reported(timeout: float = TRAY_TIMEOUT_S):
    """(class, id, frame) the KWin script or GNOME extension last told the
    tray, each "" when not told; None when the tray couldn't be asked. The
    frame is "x,y,w,h|output|ox,oy,ow,oh" (window_geometry.parse_reported)."""
    import dbus
    from tuxtalk import dbus_calls
    from tuxtalk.tray import dbus_service
    try:
        bus = dbus_calls.session()
        owner = bus.call_blocking("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                  "org.freedesktop.DBus", "GetNameOwner", "s", (DBUS_NAME,),
                                  timeout=timeout)
        if owner == dbus_service.exporting_as():
            # With no tray running, the dictation service holds the name
            # itself; a call to its own name would wait on the GTK loop that
            # is making it, and time out.
            return tuple(dbus_service.cached_focus())
        # To the owner's unique name: dbus-python looks a well-known name up
        # again for each proxy, with no time limit.
        answer = bus.call_blocking(owner, DBUS_PATH, DBUS_INTERFACE, "GetFocusedWindow", "", (),
                                   timeout=timeout)
    except dbus.exceptions.DBusException as e:   # no tray, or a busy one
        logger.debug(f"Could not ask the tray which window has the focus: {e}")
        return None
    return tuple(str(part) for part in answer)


def look(timeout: float = TRAY_TIMEOUT_S):
    """(class, which window) of the focused window, each None when not
    known. Which window is ("tray", id) or ("compositor", id); one of
    TuxTalk's own is ("own", that or None when it has no id), with no
    class. *timeout* is how long each question to the tray may take. Safe
    from any thread."""
    from tuxtalk.desktop.identity import is_clipboard_tool_class, is_own_window_class
    wm_class, tray_id, _frame = reported(timeout) or ("", "", "")
    if is_own_window_class(wm_class):
        return None, ("own", ("tray", tray_id) if tray_id else None)
    if wm_class and tray_id:
        return wm_class, ("tray", tray_id)
    asked_class, asked_id = compositor_focus.focused_window()
    asked = None if asked_id is None else ("compositor", asked_id)
    if is_own_window_class(asked_class):
        return None, ("own", asked)
    if asked is not None and _riskier_named(asked_class, wm_class):
        return asked_class, asked
    wm_class = next((c for c in (wm_class, asked_class)
                     if c and not is_clipboard_tool_class(c)), None)
    return wm_class, asked


def _riskier_named(asked_class, wm_class) -> bool:
    """Whether the compositor's class for the window it names by its id,
    *asked_class*, goes before the tray's bare *wm_class*: a class alone
    from the tray (an older GNOME extension) may be a window behind, so
    another app a line break may do harm in, and no safer one than the
    tray's (a terminal over Kate or VS Code, those or a spreadsheet over a
    browser), has the say."""
    return (bool(wm_class and asked_class) and app_name(asked_class) != app_name(wm_class)
            and _break_risk(asked_class) >= max(_break_risk(wm_class), 1))


def quick_look():
    """(a look, whether it was slow): with QUICK_LOOK_S for the tray, and
    the full look where that named nothing, not even an id. Slow where it
    took the full one, or long enough to leave a password field answer
    asked before it stale."""
    started = time.monotonic()
    now = look(QUICK_LOOK_S)
    slow = now[0] is None and now[1] is None
    if slow:
        now = look()
    return now, slow or time.monotonic() - started > _STALE_AFTER_S


def _break_risk(wm_class) -> int:
    """The harm a line break may do in a window of *wm_class*: 2 in a
    terminal, which runs the line; 1 in an app with a terminal of its own
    (Kate, Dolphin, VS Code), or a spreadsheet, where it ends the cell and
    the next line goes over another; else 0."""
    if is_terminal_class(wm_class):
        return 2
    return 1 if may_run_a_line(wm_class) or is_spreadsheet(wm_class) else 0


def window_class():
    """The focused window's class (or Wayland app_id), None when not known."""
    return look()[0]


# The terminal panel inside Kate, KDevelop or Dolphin is Konsole's part.
_KONSOLE = "org.kde.konsole"


def acts_as(wm_class):
    """The class whose rules hold in the focused window of class *wm_class*
    (the paste keys, plain text, the automatic Enter, the keys a command
    sends): Konsole's when that's Kate, KDevelop or Dolphin with the focus in
    its terminal panel, which is Konsole's part with its app's class; else
    *wm_class*. Asked of the accessibility bus each time in those apps, since
    the focus moves between the panel and the rest of the window; with
    accessibility off, the app's own rules hold."""
    return _KONSOLE if in_terminal_panel((wm_class, None)) is True else wm_class


def in_terminal_panel(where, held=None) -> bool | None:
    """Whether the focus is in the terminal panel of *where*, the focused
    window as a look (or destination) taken just before, as the accessibility
    bus says: False for any app but Kate, KDevelop or Dolphin; None where the
    bus can't tell, or *where* isn't known still to have the focus once it
    answers (_still): the answer is about the window that had it as it was
    asked, and a click into Konsole or another Dolphin meanwhile isn't it.
    With *held* (Held), the look after must be of that window where its ids
    tell: *where* may have lost its id for a moment."""
    if not has_terminal_panel(where[0]):
        return False
    from tuxtalk.desktop import atspi_helper    # GLib, as in the questions below
    answer = atspi_helper.focused_is_terminal(focused_app=focused_app)
    after = look()
    known = None if held is None else held.matches(after)
    return answer if known or known is None and _still(where, after) else None


def _still(where, now) -> bool:
    """Whether *now*, a look, is of the window of *where*: by its id where
    *where* has one, else by its app's own name ("kate", "org.kde.kate")."""
    if where[1] is None:
        return now[0] is not None and app_name(now[0]) == app_name(where[0])
    return same_window(where, now) is True


class Held:
    """The window a delivery's keys may go only into, from a look at it,
    held across the looks before each of them (delivery._KeptTo): by each
    source's id for it, as on Plasma's X11 session the tray and X11 number
    one window differently, and may spell its app differently too
    (_same_across), and a look can come from either; by its app until a
    look names it. Once its keys have begun (settle), no new source's id is
    taken: a look by another source then may be a window switched to, which
    the old source, behind, still calls the held one. A click on KDE's
    desktop reports plasmashell, and the keys land in the last real window
    (wl-copy hands the focus back): a first look naming the desktop holds
    nothing. One seen later is held: a window the focus goes to after it
    is refused, a terminal too, rather than guessed to be the one."""

    def __init__(self, where):
        self._looks = [(None, None) if is_desktop_shell(where[0]) else where]
        self._settled = False

    def settle(self) -> None:
        """The delivery's keys have begun: hold no source not held yet."""
        self._settled = True

    def matches(self, now, confirm: bool = True) -> bool | None:
        """Whether *now*, a look, is of the window held: False where a look
        held tells another window, or the window was held by its id and
        *now* names only an app; True where one tells this one, None where
        none can (the app's name alone). A look naming it by a source not
        held yet is held, before the keys begin, once a full look confirms
        it (*confirm*): one telling this window by a held source's id (a
        tray that answered late), or, while only the app is held, the same
        as *now*. Else, where an id is held, it's False: the words stop rather
        than go on in a window that may be another. The first id from each
        source counts."""
        same = self._same(now)
        ids_held = any(map(told_apart, self._looks))
        if same is None and not told_apart(now) and ids_held:
            return False
        if same is not None or not told_apart(now):
            return same
        if not confirm or self._settled and ids_held:
            return False if ids_held else None
        confirming = look()
        same = self._same(confirming)
        if _same_across(now, confirming) is False or same is False or same is None and ids_held:
            return False
        self.hold(confirming)
        self.hold(now)
        return same

    def unconfirmed(self, now) -> bool:
        """Whether *now*, a look, names a window by the id of a source not
        held yet, which only a full look can tell to be this one or another."""
        return told_apart(now) and not self._settled and self._same(now) is None

    def known_elsewhere(self, now) -> bool:
        """Whether *now*, a look, is known to be of another window than the
        one held, by any look held: watching a delivery's typing, which
        stops only then, as a look that can't tell (a busy tray, a
        desktop naming no window) isn't another window."""
        return self._same(now) is False

    def _same(self, now) -> bool | None:
        """same_window of *now* and the looks held, by those with an id where
        any has one: a look that named only the app gives way to them, as it
        may spell it another way ("org.kde.dolphin", "dolphin")."""
        held = [where for where in self._looks if told_apart(where)] or self._looks
        answers = {_same_across(where, now) for where in held}
        return False if False in answers else True if True in answers else None

    def hold(self, now) -> None:
        """Hold *now*, a look: by its window's id from a source not held yet,
        or in place of looks that named nothing. The watch while typing holds
        it unconfirmed, as a confirming look would stop the keys up to a
        second and a half: a switch only the new source has seen yet goes
        unseen until another look tells it."""
        if not any(where[0] or where[1] for where in self._looks):
            self._looks = [now]
        elif told_apart(now) and all(_source(held) != _source(now) for held in self._looks):
            self._looks.append(now)


def _same_across(before, after) -> bool | None:
    """same_window, but where the tray and X11 name one KDE app with and
    without its domain ("org.kde.dolphin", "dolphin"), its classes don't
    tell another window, nor can its ids: Plasma's X11 session does. Only
    for holding a delivery's window (Held), which a look by its held id
    then confirms, and the space a phrase owes the next (known_elsewhere):
    an undo or a mark's backspaces still take those for two."""
    short, long = sorted((before[0] or "", after[0] or ""), key=len)
    if (told_apart(before) and told_apart(after) and _source(before) != _source(after)
            and short and "." not in short and long.casefold().startswith("org.kde.")
            and short.casefold() == app_name(long)):
        return None
    return same_window(before, after)


def known_elsewhere(before, after) -> bool:
    """Whether the look *after* is known to be of another window than the
    look *before*: as changed(), but a KDE app named by the tray and by X11
    isn't two windows (_same_across), as a look on Plasma's X11 session can
    come from either."""
    return _same_across(before, after) is False


def focused_app():
    """(class, process) of the focused window, for the password check
    (atspi_helper); the process None where the compositor doesn't tell it
    (compositor_focus.window_pid), and None in all when the class isn't
    known."""
    return app_of(look())


def app_of(where):
    """(class, process) of the window of the look *where*, as focused_app();
    None when its class isn't known."""
    wm_class, window = where[:2]
    if wm_class is None:
        return None
    pid = compositor_focus.window_pid(window[1]) if window and window[0] == "compositor" else None
    return wm_class, pid


def same_window(before, after) -> bool | None:
    """Whether two looks at the focused window (look() or destination())
    are of one window: True when the desktop's id says so, False when they
    are known to differ (another app, another id, one TuxTalk's own and the
    other not), None when it can't be told: a part one look didn't get, or
    ids from two sources."""
    (class_a, window_a), (class_b, window_b) = before[:2], after[:2]
    id_a, id_b = _id(window_a), _id(window_b)
    # KWin lowercases the class ("google-chrome"); X11 has it as the app
    # set it ("Google-chrome"), and on Plasma's X11 session a look can come
    # from either. One window, by its id from one source, may also be named
    # with and without its app's domain ("org.kde.kate", "kate"); another
    # app under the same id is a report torn between two windows.
    if (class_a is not None and class_b is not None and class_a.casefold() != class_b.casefold()
            and not (id_a is not None and id_a == id_b
                     and app_name(class_a) == app_name(class_b))):
        return False
    if is_own(before) != is_own(after) and None not in (window_a or class_a, window_b or class_b):
        return False
    if id_a is None or id_b is None or id_a[0] != id_b[0]:
        return None
    return id_a == id_b


def app_name(wm_class: str) -> str:
    """The app's own name in a class: "kate" in "org.kde.kate", without case."""
    return wm_class.casefold().rsplit(".", 1)[-1]


def _id(window):
    """A look's (source, id), or None; TuxTalk's own windows have the same
    ids as every other window from that source."""
    return window[1] if window is not None and window[0] == "own" else window


def _source(where) -> str | None:
    """Where the look *where*'s id came from, "tray" or "compositor"; None without one."""
    window = _id(where[1])
    return window[0] if window is not None else None


def told_apart(where) -> bool:
    """Whether the look *where* has its window's id, so a later look can be
    known to be of that very window (same_window): COSMIC names only the app."""
    return _id(where[1]) is not None


def is_window(where, window) -> bool:
    """Whether the look *where* is of *window*, a (source, id) tagged as
    look() tags one: the same id from the same source."""
    return window is not None and _id(where[1]) == window


def is_own(where) -> bool:
    """Whether *where* (a look or a destination) is one of TuxTalk's own windows."""
    return where[1] is not None and where[1][0] == "own"


def changed(before, after) -> bool:
    """Whether two looks are known to be of different windows, or two
    destinations differ in whether the cursor is in a password field. A
    D-Bus question that timed out isn't another window, nor is one where
    only the class is known: stopping typing for those would stop a
    dictation for nothing."""
    return same_window(before, after) is False or any(
        # A look has no password part; a destination does.
        a != b for a, b in zip(before[2:], after[2:], strict=False))


def confirmed(window, now) -> bool:
    """Whether *now*, a look, may be taken for the window of the look
    *window*, for keys that replace text or go only there: where *window*
    has its id, only a look naming it by that id from the same source, as
    one that doesn't (an unknown window, another source's number) may be
    another; where it has none, as the desktop never gave one, unless
    another is known to have the focus (changed)."""
    if told_apart(window):
        return same_window(window, now) is True
    return not changed(window, now)


def claim_into(window, now=None, replacing: bool = False):
    """virtual_keyboard.send's claim for keys that may only go into
    *window*, a look taken earlier: GaveUp("moved") when another window is
    known to have the focus *now* (a look, else one taken here), right
    before they go out; *replacing* text taken back there, unless it's
    confirmed to be that window."""
    from tuxtalk.output import virtual_keyboard
    now = look() if now is None else now
    if not confirmed(window, now) if replacing else changed(window, now):
        logger.info("Not typed: another window has the focus now")
        raise virtual_keyboard.GaveUp("moved")
    return lambda: None


def destination() -> Destination:
    """Where keys go now. The password check goes first: it can take a
    while (the accessibility bus has a quarter of a second to answer), and
    a window looked at before it could have lost the focus by the time the
    keys go out. A caller for whom that matters looks once more before
    (send_countdown._claim): a focus that moved during the check may have
    been asked about the other window."""
    password = is_password()
    return Destination(*look(), password)


def is_password(budget: float | None = None) -> bool:
    """Whether the cursor is in a password field: one the accessibility bus
    knows (atspi_helper), in the app that has the focus where that can be
    told, or the desktop's own password prompt. *budget* is how long the bus
    may take, atspi_helper.BUDGET_S unless given."""
    from tuxtalk.desktop import atspi_helper
    return (atspi_helper.focused_is_password(budget or atspi_helper.BUDGET_S, focused_app)
            or _password_prompt_has_focus())


def wake_text_reading() -> None:
    """Start atspi_helper.wake for the app with the focus, on a thread of
    its own: called when a recording starts, so a Chromium or Electron app
    has its text box ready for the reads before typing."""
    from tuxtalk.desktop import atspi_helper
    threading.Thread(target=atspi_helper.wake, args=(focused_app,), daemon=True,
                     name="a11y-wake").start()


def has_selection(for_dictation: bool = False) -> bool | None:
    """Whether text is selected in the app with the focus
    (atspi_helper.has_selection), or None when it can't be told; given as
    long as a dictation's read of the text there *for_dictation*."""
    from tuxtalk.desktop import atspi_helper
    budget = atspi_helper.FIT_BUDGET_S if for_dictation else atspi_helper.CONTEXT_BUDGET_S
    return atspi_helper.has_selection(budget, focused_app=focused_app)


def unknown_is_terminal() -> bool | None:
    """Where the desktop can't say which window has the focus (window_class
    is None), whether it's a terminal (atspi_helper.lone_active_is_terminal):
    True is sure, False may be another app's stale answer; None when that
    can't be told either."""
    from tuxtalk.desktop import atspi_helper
    return atspi_helper.lone_active_is_terminal()


def is_terminal(acting) -> bool:
    """Whether keys go into a terminal, in a window whose rules are
    *acting*'s (acts_as). Where the desktop can't name the window (None:
    GNOME on Wayland without TuxTalk's extension), only when the
    accessibility bus is sure it's one."""
    if acting is None:
        return unknown_is_terminal() is True
    return is_terminal_class(acting)


def _password_prompt_has_focus() -> bool:
    """The desktop's own password prompt has the focus. KDE's and LXQt's are
    polkit apps of their own, which only tell the accessibility bus with
    accessibility switched on; their window says what they are. Cinnamon
    and COSMIC draw theirs in the shell, over the app, which still counts as
    focused while the prompt takes every key: there a waiting prompt is
    enough (checked in the test VMs). With no prompt waiting nothing is
    asked: this runs before every typed line."""
    waiting = _polkit_prompt_waiting()
    if waiting is False:
        return False
    from tuxtalk.desktop.detect import get_desktop_environment
    if waiting and get_desktop_environment() in ("cinnamon", "cosmic"):
        # Said, so a refusal's log tells it from the accessibility bus's.
        logger.info("Password field check: a password prompt is waiting "
                    "(polkit-agent-helper-1 runs), drawn over the app")
        return True
    focused = window_class()
    if focused is None or not any(word in focused.lower() for word in ("polkit", "policykit")):
        return False
    logger.info("Password field check: the desktop's password prompt has the focus")
    return True


_PROC = "/proc"


def _polkit_prompt_waiting() -> bool | None:
    """Whether a polkit prompt waits for this user's password: while one
    does, polkit-agent-helper-1 runs, on every desktop. Another user's,
    logged in at the same time, doesn't count. None when /proc hides other
    users' processes (hidepid), so it can't be told."""
    if not os.path.exists(f"{_PROC}/1"):
        return None
    with os.scandir(_PROC) as entries:
        for entry in entries:
            if not entry.name.isdigit():
                continue
            try:
                # Bytes: comm keeps 15 of them, which can end inside a
                # character, and any process can name itself.
                with open(f"{_PROC}/{entry.name}/comm", "rb") as f:
                    if f.read().strip() != b"polkit-agent-he":
                        continue
            except OSError:
                continue    # a process that ended meanwhile
            uid = _real_user(entry.name)
            if uid is None:
                continue
            # Set-user-ID root, so the real user is whoever it asks for; one
            # started for each connection to polkit's socket (polkit 127 and
            # later) runs as root itself, for the user its service names.
            if uid == os.getuid() or (uid == 0
                                      and _socket_client(entry.name) in (os.getuid(), None)):
                return True
    return False


# systemd names the service it starts for each connection to a socket
# "<n>-<id>-<pid>[_<start>]-<uid>", the connecting process's: here the
# user's agent.
_SOCKET_CLIENT = re.compile(r"polkit-agent-helper@[^/@]*?-(\d+)(?:_\d+)?-(\d+)\.service$",
                            re.MULTILINE)


def _socket_client(pid) -> int | None:
    """The user whose polkit agent started the root-run helper *pid*, by its
    service's name; None when that can't be read, which counts as this
    user's: a prompt missed would have the dictation typed into it. With no
    desktop agent, pkexec's text fallback connects as root itself: then the
    user is pkexec's real one."""
    try:
        with open(f"{_PROC}/{pid}/cgroup", errors="replace") as f:
            match = _SOCKET_CLIENT.search(f.read())
    except OSError as e:
        logger.debug(f"Password field check: no service name for process {pid}: {e}")
        return None
    if not match:
        return None
    client, uid = match.group(1), int(match.group(2))
    return uid if uid else _real_user(client)


def _real_user(pid) -> int | None:
    """The real user of process *pid*, or None when it can't be read."""
    try:
        with open(f"{_PROC}/{pid}/status") as f:
            return next(int(line.split()[1]) for line in f if line.startswith("Uid:"))
    except (OSError, StopIteration, ValueError):
        return None
