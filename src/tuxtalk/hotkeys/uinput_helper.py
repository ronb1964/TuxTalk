"""Whether TuxTalk may type and read the hotkeys, and the older way of
letting it: the "input" group.

TuxTalk's virtual keyboard (output/virtual_keyboard.py) types through /dev/uinput,
and the hotkeys are read from /dev/input. Both need permissions a user
doesn't have by default. These checks say whether each works, and why not,
for the welcome screen, System check and the "couldn't type" notice;
connect_helper says where the service reads the hotkeys from, and
fix_permissions grants them the way this system can.

The hotkey helper (hotkeys/secure_input.py) is the safer way to grant them. Where it
can't run, setup falls back to the input group, through pkexec, in two steps,
since the udev rule alone is not enough:
    1. a udev rule gives the 'input' group access to /dev/uinput;
    2. `usermod -a -G input` puts the user in that group.
The group change only takes effect in a new session, which is why setup
asks the user to restart the computer (logging out is often not enough).
"""

import os
import grp
import pwd
import shlex
import time

from tuxtalk.hotkeys import hotkey_helper_client, secure_input
from tuxtalk import pkexec_runner
from tuxtalk.i18n import tr
from tuxtalk.hotkeys.keyboard_devices import (close_devices, is_keyboard_and_mouse,
                                              open_new_keyboards)
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

# The udev rule content that grants access to /dev/uinput.
# It reuses the EXISTING 'input' group rather than creating a new one. That is
# deliberate: /dev/input/event* is already owned by 'input', so a single
# `usermod -a -G input` grants both keystroke injection and hotkey reading.
UDEV_RULE_CONTENT = '''# TuxTalk: Allow users in the 'input' group to access uinput
# This lets TuxTalk's virtual keyboard type dictated text
KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"
'''


def check_uinput_exists():
    """Whether /dev/uinput exists (the uinput module is loaded)."""
    exists = os.path.exists("/dev/uinput")
    logger.debug(f"/dev/uinput exists: {exists}")
    return exists


def check_uinput_readable():
    """Whether this user may read /dev/uinput."""
    readable = os.access("/dev/uinput", os.R_OK)
    logger.debug(f"/dev/uinput readable: {readable}")
    return readable


def check_uinput_writable():
    """Whether this user may write to /dev/uinput, which typing needs."""
    writable = os.access("/dev/uinput", os.W_OK)
    logger.debug(f"/dev/uinput writable: {writable}")
    return writable


def check_uinput_permission():
    """(has_access, reason): whether TuxTalk's virtual keyboard can type
    through /dev/uinput, and why not in words."""
    if not check_uinput_exists():
        return (False, tr("The /dev/uinput device does not exist. "
                          "The uinput kernel module may not be loaded."))
    if not check_uinput_readable():
        return (False, tr("Cannot read /dev/uinput. "
                          "You need permission to access this device for typing."))
    if not check_uinput_writable():
        return (False, tr("Cannot write to /dev/uinput. "
                          "You need write permission for keystroke injection."))
    return (True, tr("You have full access to /dev/uinput. Typing should work."))


def _readable_input_devices():
    """Input device nodes this user can actually open, asked evdev's way.

    evdev's list_devices() keeps only nodes passing os.access(R_OK | W_OK), so
    posing the question exactly as evdev poses it is the only answer that
    predicts whether hotkeys will work. Without evdev, or when a node goes
    while evdev lists them, the same question is asked of each node directly.

    Group membership is deliberately not used as a proxy here: a user can be in
    'input' while the nodes carry the wrong mode, and an ACL can grant access
    with no group at all. Ask about the capability, not about the mechanism.
    """
    try:
        from evdev import list_devices
        return list(list_devices())
    except ImportError:
        pass
    except OSError as e:    # it checks that a node exists, then stats it: an unplug between
        logger.info(f"A device went while listing the input devices: {e}")
    import glob
    return [p for p in glob.glob("/dev/input/event*")
            if os.access(p, os.R_OK | os.W_OK)]


def _readable_keyboards():
    """Readable input nodes that are keyboards, the ones the service listens
    to. A readable game controller alone does not let a hotkey through, nor
    a keyboard that's a mouse too that the user reaches only through a rule
    for that one device: a Logitech mouse is such a keyboard, and OpenRGB's
    udev rule (on Nobara and Bazzite) lets the user open it without the
    input group. Counted, it said typing works while F8 on the keyboard
    reached nothing, and Fix Typing wasn't offered. One reached through
    the input group counts, an MX Keys or kanata's: that group is how the
    system gives out keyboards."""
    paths = _readable_input_devices()
    try:
        from evdev import InputDevice
    except ImportError:
        return paths
    keyboards = open_new_keyboards([], lambda: paths, InputDevice)
    found = [dev.path for dev in keyboards
             if not is_keyboard_and_mouse(dev) or _through_input_group(dev.path)]
    close_devices(keyboards)
    return found


def _through_input_group(path) -> bool:
    """Whether this session reaches the node at *path* through the input
    group: it's in the group, and the group's own entry for the node (the
    owning group's bits, or an ACL entry naming it) lets it read and
    write, as helper_may judges it. What everyone else may do doesn't
    count, nor does root's way in."""
    from tuxtalk.hotkeys.helper_keyboard_access import (ACL_OTHER, READ, WRITE, UnknownAccess,
                                                        acl_of, helper_may)
    if os.geteuid() == 0:
        return True
    if not session_in_input_group():
        return False
    try:
        gid = grp.getgrnam("input").gr_gid
        st = os.stat(path)
        acl = acl_of(path)
    except (KeyError, OSError, UnknownAccess):
        return False
    group_only = None if acl is None else [e for e in acl if e[0] != ACL_OTHER]
    return helper_may(st.st_mode & ~0o007, st.st_gid, group_only, gid, READ | WRITE)


SYSTEM_CHECK_PATH = " → ".join((tr("Preferences"), tr("System"), tr("System check")))
# System check's button (prefs_system_check), named by every notice that sends people there.
FIX_TYPING_LABEL = tr("Fix Typing Permissions")
FIX_TYPING_PATH = f"{SYSTEM_CHECK_PATH} → {FIX_TYPING_LABEL}"
REPORT_A_PROBLEM_PATH = " → ".join((tr("Help"), tr("Problems"), tr("Report a Problem")))

# Said by System check, the hotkey test, first run and the notice at start
# when the hotkey helper answers but reads no keyboard (issue #26). Its
# journal names each device it left out and why, and Report a Problem
# includes that.
HELPER_SEES_NO_KEYBOARD = tr("The hotkey helper can't see your keyboard, so the dictation keys "
                             "can't work. {where} has its log").format(where=REPORT_A_PROBLEM_PATH)
# Said by System check and the notice at start. The service keeps trying an
# installed helper (connect_helper) rather than reading the keyboards
# itself, and System check's Update starts it again.
HELPER_NOT_ANSWERING = tr("TuxTalk's hotkey helper is installed but isn't answering, so the "
                          "dictation key won't work. Updating it starts it again")


# The default of the checks below that can take an answer a caller has
# already: ask the hotkey helper, or scan /dev/input, itself.
_ASK = object()


def helper_expected(socket_file, readable=_ASK):
    """Whether the hotkeys come from the hotkey helper, answering or not: its
    socket (*socket_file*) is there, or it's installed and the user can't
    read a keyboard themselves. The service keeps trying an installed helper
    (connect_helper) rather than reading the keyboards itself, so a silent
    one means no hotkeys until it answers again. Someone still in the input
    group reads them as before while the socket isn't there. *readable*:
    _readable_keyboards()'s answer for a caller that scanned already."""
    if os.path.exists(socket_file):
        return True
    if not secure_input.is_installed():
        return False
    return not (_readable_keyboards() if readable is _ASK else readable)


def connect_helper(path=None):
    """A HelperKeyboard when the helper is running, or installed and this
    user can't open a keyboard; else None (TuxTalk then reads the keyboards
    itself, as before).

    A helper that doesn't answer at once (restarting, stopped, or this
    session isn't the one at the screen yet) is still used: the
    HelperKeyboard keeps trying every second, so Update in System check
    brings the hotkeys back without a restart. With the helper installed
    the user is normally out of the input group, and reading the keyboards
    here would leave the hotkeys dead until TuxTalk restarts. Someone still
    in it (they kept the group when switching, or couldn't leave it) reads
    them as before while the helper's socket isn't there."""
    path = path or hotkey_helper_client.socket_path()
    if not helper_expected(path):
        return None
    keyboard = hotkey_helper_client.HelperKeyboard(path)
    if not keyboard.connect():
        logger.info("The hotkey helper didn't answer yet; trying again every second")
        keyboard.reconnect_at = time.monotonic() + hotkey_helper_client.RECONNECT_S
    return keyboard


def check_input_read_permission(hello=_ASK):
    """(has_access, reason): whether the dictation service will hear the
    hotkeys, through the hotkey helper or from /dev/input itself.
    *hello* is secure_input.helper_hello()'s answer for a caller that asked
    already (None: nothing answered); each ask is a connection that waits
    for the helper, so a screen checking several things asks once."""
    if hello is _ASK:
        hello = secure_input.helper_hello()
    if hello is not None:
        if hello[1] == 0:           # None: before 1.12 the helper doesn't say
            return (False, f"{HELPER_SEES_NO_KEYBOARD}.")
        return (True, tr("TuxTalk's hotkey helper reads the hotkeys. Hotkeys should work."))
    # Scanned once: each scan opens every input node, on GTK's thread.
    readable = _readable_keyboards()
    if helper_expected(hotkey_helper_client.socket_path(), readable):
        return (False, f"{HELPER_NOT_ANSWERING}.")
    if readable:
        return (True, tr("You can read input devices. Hotkeys should work."))
    return (False, tr("Cannot read any keyboard under /dev/input, so hotkeys cannot work. "
                      "{button} sets that up.").format(button=FIX_TYPING_LABEL))


def check_all_device_permissions(hello=_ASK):
    """(has_access, reason) for both permissions TuxTalk needs: typing
    through /dev/uinput, and the hotkeys (the helper, or /dev/input).
    *hello*: the same as for check_input_read_permission.

    They are granted by different mechanisms (logind can hand out an ACL on
    /dev/uinput while /dev/input needs the helper or the 'input' group), so
    on some distributions (Fedora) one works while the other does not.
    Checking uinput alone would skip setup there: typing would work, but no
    hotkey could ever be read.
    """
    ok_uinput, uinput_reason = check_uinput_permission()
    ok_input, input_reason = check_input_read_permission(hello)

    if ok_uinput and ok_input:
        return (True, tr("Typing and hotkeys both have the access they need."))
    if not ok_uinput and not ok_input:
        return (False, tr("{first} Also: {second}").format(first=uinput_reason,
                                                            second=input_reason))
    return (False, uinput_reason if not ok_uinput else input_reason)


def check_user_in_input_group():
    """Whether this user is a member of the 'input' group in the group
    database (not yet in this session's groups, maybe: see
    input_group_pending_restart). The user is the passwd entry the fix
    script adds, so System check answers for the same one; a login name
    from the terminal (os.getlogin) is another user's under su."""
    username = _username()
    if not username:
        return False
    try:
        in_group = username in grp.getgrnam('input').gr_mem
    except KeyError:        # no 'input' group on this system
        return False
    logger.debug(f"User '{username}' in 'input' group: {in_group}")
    return in_group


def session_in_input_group():
    """Whether this login session has the 'input' group, which lets it read
    every keyboard. The other way in, permissions the system gives the user
    for each device (an ACL, as on a Steam Deck), names no group and can
    leave a keyboard out."""
    try:
        gid = grp.getgrnam("input").gr_gid
    except KeyError:
        return False
    return gid in os.getgroups() or gid == os.getegid()


def check_udev_rule_exists():
    """Whether the input group's udev rule for /dev/uinput is installed."""
    exists = os.path.exists(secure_input.GROUP_RULE_PATH)
    logger.debug(f"Udev rule exists at {secure_input.GROUP_RULE_PATH}: {exists}")
    return exists


# Why a dictation couldn't be typed, for the "didn't reach the window" notice.
# A restart is only owed where the fix is the input group: the hotkey
# helper's typing rule applies at once.
TYPING_RESTART_PENDING = tr("TuxTalk can't type yet: restart your computer to finish "
                            "the typing setup.")
TYPING_NO_PERMISSION = tr("TuxTalk doesn't have permission to type. Open {where}.").format(
    where=FIX_TYPING_PATH)
TYPING_NO_PERMISSION_RESTART = tr("TuxTalk doesn't have permission to type. Open {where}, then "
                                  "restart your computer.").format(where=FIX_TYPING_PATH)


def _username():
    """This user's login name, from the passwd database."""
    try:
        return pwd.getpwuid(os.getuid()).pw_name
    except KeyError:    # no passwd entry for this uid (a container, say)
        return os.environ.get("USER", "")


def input_group_pending_restart():
    """True when setup has added this user to 'input' but the login session
    predates it. os.getgroups() is fixed at login; the group's member list
    changes the moment usermod runs."""
    try:
        group = grp.getgrnam("input")
    except KeyError:
        return False
    return _username() in group.gr_mem and group.gr_gid not in os.getgroups()


def typing_blocked_reason():
    """Why TuxTalk can't type right now, as advice for the user, or None
    (also when there's nothing to check: the Flatpak, or no /dev/uinput)."""
    if os.environ.get("FLATPAK_ID") or not os.path.exists("/dev/uinput"):
        return None
    # Read too: python-evdev opens /dev/uinput read-write, so a node only
    # writable (mode 0620) can't make the keyboard either.
    if not (check_uinput_readable() and check_uinput_writable()):
        if input_group_pending_restart():
            return TYPING_RESTART_PENDING
        return (TYPING_NO_PERMISSION if secure_input.fix_uses_helper()
                else TYPING_NO_PERMISSION_RESTART)
    return None


def input_access_advice() -> str:
    """What to do when a keyboard is plugged in and none is readable, for
    the user: the service's log, the terminal it was started from and the
    notice at start. evdev's list_devices() skips the nodes this user can't
    open, rather than raising, so without this the service looks healthy
    while ignoring every key."""
    if secure_input.fix_uses_helper():
        return tr("Open {where}: it installs TuxTalk's hotkey helper, with no restart.").format(
            where=FIX_TYPING_PATH)
    try:
        group = grp.getgrnam("input")
    except KeyError:
        return tr("Fix Typing can't help on this system, which has no 'input' group. "
                  "{where} has what's needed to find out why.").format(
            where=REPORT_A_PROBLEM_PATH)
    if group.gr_gid in os.getgroups():
        return tr("You're in the 'input' group, yet the keyboard can't be read, so Fix "
                  "Typing can't help. {where} has what's needed to find out why.").format(
            where=REPORT_A_PROBLEM_PATH)
    if input_group_pending_restart():
        # A new login isn't always enough: a lingering user session keeps
        # the old group list.
        return tr("Setup already put you in the 'input' group: restart the computer "
                  "to finish it.")
    return tr("Open {where}, then restart the computer.").format(where=FIX_TYPING_PATH)


def get_fix_script_content():
    """The script pkexec runs as root for the input group's fix: the udev
    rule for /dev/uinput, and this user in the 'input' group."""
    # This script runs as ROOT via pkexec. The name comes from the passwd
    # database (or $USER when this uid has no entry), so shlex.quote is what
    # keeps any name from turning into shell commands.
    quoted_user = shlex.quote(_username())

    return f'''#!/bin/bash
# TuxTalk uinput permission fix script
# This script is run with administrator privileges via pkexec

set -e

# Username resolved and shell-quoted by TuxTalk; used only via "$TUXTALK_USER"
TUXTALK_USER={quoted_user}

echo "Setting up uinput access for TuxTalk..."

# Create the udev rule
cat > {secure_input.GROUP_RULE_PATH} << 'RULE'
{UDEV_RULE_CONTENT}RULE

echo "Created udev rule at {secure_input.GROUP_RULE_PATH}"

# Add user to the input group. Members are skipped: usermod fails for users
# outside /etc/passwd (LDAP, SSSD, systemd-homed) even when nothing would change.
# The group list is split one name per line so "input-foo" never counts.
id -nG "$TUXTALK_USER" | tr ' ' '\\n' | grep -qx input || usermod -a -G input "$TUXTALK_USER"
echo "$TUXTALK_USER is in the input group"

# Reload udev rules and apply them to /dev/uinput only, not every device
udevadm control --reload-rules
udevadm trigger --sysname-match=uinput

echo ""
echo "Success! Uinput permissions configured."
echo ""
echo "IMPORTANT: Restart the computer to apply the group changes."
echo "(Logging out and back in is often not enough — a lingering user"
echo " session keeps the old group list alive.)"
'''


def install_udev_rule_with_pkexec():
    """Set up the "input" group and its udev rule through pkexec, for
    systems where the hotkey helper can't run. Returns (success, message).

    The script goes to root's bash on stdin, as secure_input does. Written to
    a file first, any program running as this user could have rewritten it
    while the password prompt was open, and it would then have run as root."""
    logger.info("Running the input group setup with pkexec")
    outcome = pkexec_runner.run(["/bin/bash", "-s"], pkexec_runner.SCRIPT_TIMEOUT_S,
                                script=get_fix_script_content())
    if outcome.status == pkexec_runner.DONE:
        logger.info("Udev rule installed successfully")
        return (True, tr("Permissions configured successfully!\n\nRestart your computer to "
                         "apply (logging out is often not enough)."))
    if outcome.status == pkexec_runner.DECLINED:
        logger.info("User cancelled pkexec authentication")
        # Never shown: callers find "cancelled" in it and say so their own way.
        return (False, "Authentication was cancelled.")
    if outcome.status == pkexec_runner.TIMED_OUT:
        logger.error("pkexec timed out")
        return (False, tr("The operation timed out. Please try again."))
    if outcome.status == pkexec_runner.UNKNOWN:
        logger.warning("The input group setup ran past the time-out as root; "
                       "its result is unknown")
        return (False, tr("That took too long to tell whether it worked. Restart your "
                          "computer; if typing still doesn't work, try again."))
    if outcome.status == pkexec_runner.MISSING:
        logger.error("pkexec not found")
        return (False, tr("pkexec not found. Please install polkit to use this feature."))
    error_msg = outcome.detail or tr("Unknown error")
    logger.error(f"Failed to install udev rule: {error_msg}")
    return (False, tr("Failed to configure permissions:\n{error}").format(error=error_msg))


def fix_permissions():
    """The permission fix behind first-run's Fix Typing and Preferences' Fix
    Typing Permissions: the hotkey helper where this system can run it, the
    "input" group where it can't. Returns (ok, message, needs_restart)."""
    if secure_input.fix_uses_helper():
        ok, message = secure_input.install_with_pkexec()
        return ok, message, False
    logger.info(f"Hotkey helper not used ({secure_input.can_install()[1]}); "
                "using the input group instead")
    ok, message = install_udev_rule_with_pkexec()
    return ok, message, ok
