"""TuxTalk needs TWO device permissions, granted by two different mechanisms.

Writing keystrokes needs /dev/uinput. Reading hotkeys needs /dev/input/event*.
They are not interchangeable and they are not granted the same way:

    /dev/uinput        crw-rw----+  root input   <- logind sets a per-user ACL
    /dev/input/event*  crw-rw----   root input   <- group membership only

Onboarding must check both. On Fedora the logind ACL already grants uinput, so
a uinput-only check passes, setup is skipped, and the `usermod -a -G input`
inside it never runs, leaving the user able to type but unable to read a single
hotkey. The dictation service then starts perfectly and ignores every keypress.

On Ubuntu there is no uinput ACL, so a uinput-only check fails and the group
membership gets fixed as a side effect, which hides the problem there.
"""

import os

import pytest

from tuxtalk.hotkeys import uinput_helper
from tuxtalk.hotkeys.uinput_helper import (
    check_input_read_permission,
    check_all_device_permissions,
)


def test_reports_failure_when_no_input_device_is_readable(monkeypatch):
    monkeypatch.setattr("tuxtalk.hotkeys.uinput_helper._readable_input_devices", lambda: [])
    ok, reason = check_input_read_permission()

    assert ok is False
    assert "input" in reason.lower()


def test_reports_success_when_a_keyboard_is_readable(monkeypatch):
    monkeypatch.setattr(
        "tuxtalk.hotkeys.uinput_helper._readable_keyboards",
        lambda: ["/dev/input/event3"],
    )
    ok, _ = check_input_read_permission()
    assert ok is True


class _FakeInputDevice:
    def __init__(self, keys, path=""):
        self._keys, self.path = keys, path
        self.closed = False

    def capabilities(self):
        return {1: self._keys}

    def close(self):
        self.closed = True


def test_a_readable_game_controller_alone_is_not_hotkey_access(monkeypatch):
    """logind grants every user a game controller, which reports key events;
    the service still hears no hotkey without a readable keyboard."""
    evdev = pytest.importorskip("evdev")
    gamepad_keys = [0x130, 0x131, 0x133, 0x134]          # BTN_SOUTH ... BTN_WEST
    keyboard_keys = [30, 48, 46, 32, 66]                  # KEY_A ... KEY_D, KEY_F8
    opened = []

    def device(path):
        dev = _FakeInputDevice(gamepad_keys if path.endswith("pad") else keyboard_keys, path)
        opened.append(dev)
        return dev
    monkeypatch.setattr(evdev, "InputDevice", device)
    monkeypatch.setattr("tuxtalk.hotkeys.uinput_helper._readable_input_devices",
                        lambda: ["/dev/input/pad"])
    ok, _ = check_input_read_permission()
    assert ok is False
    assert all(d.closed for d in opened)

    monkeypatch.setattr("tuxtalk.hotkeys.uinput_helper._readable_input_devices",
                        lambda: ["/dev/input/pad", "/dev/input/kbd"])
    ok, _ = check_input_read_permission()
    assert ok is True


class _ClosingMouse(_FakeInputDevice):
    """A Logitech receiver mouse: letter keys and F8, a mouse's motion and
    button too; like evdev's, it can't be asked anything once closed."""

    fd = -1

    def capabilities(self):
        if self.closed:
            raise OSError(9, "Bad file descriptor")
        return {1: [30, 48, 46, 32, 66, 0x110], 2: [0, 1]}


def test_a_readable_logitech_mouse_alone_is_not_hotkey_access(monkeypatch):
    """A udev rule (OpenRGB's, on Nobara and Bazzite) lets the user open a
    Logitech mouse without the input group: counted as the keyboard, the
    check said typing works while F8 on the real keyboard reached nothing,
    and Fix Typing wasn't offered."""
    evdev = pytest.importorskip("evdev")
    monkeypatch.setattr("tuxtalk.hotkeys.keyboard_devices.mask_to_keys", lambda fd: None)
    monkeypatch.setattr(evdev, "InputDevice", lambda path: _ClosingMouse([], path))
    monkeypatch.setattr("tuxtalk.hotkeys.uinput_helper._readable_input_devices",
                        lambda: ["/dev/input/mouse"])
    monkeypatch.setattr("tuxtalk.hotkeys.uinput_helper._through_input_group", lambda path: False)
    assert uinput_helper._readable_keyboards() == []
    ok, _ = check_input_read_permission()
    assert ok is False


def test_a_logitech_keyboard_read_through_the_input_group_is_hotkey_access(monkeypatch):
    """In the input group, an MX Keys alone (a keyboard and a mouse to
    Linux) is read like any keyboard: left out, the check said no keyboard
    could be read while F8 worked."""
    evdev = pytest.importorskip("evdev")
    monkeypatch.setattr("tuxtalk.hotkeys.keyboard_devices.mask_to_keys", lambda fd: None)
    monkeypatch.setattr(evdev, "InputDevice", lambda path: _ClosingMouse([], path))
    monkeypatch.setattr("tuxtalk.hotkeys.uinput_helper._readable_input_devices",
                        lambda: ["/dev/input/mx-keys"])
    monkeypatch.setattr("tuxtalk.hotkeys.uinput_helper._through_input_group", lambda path: True)
    assert uinput_helper._readable_keyboards() == ["/dev/input/mx-keys"]


_ACL_GROUP_NONE_USER_RW = [(0x01, 6, 0), (0x02, 6, 1000), (0x04, 0, 0), (0x10, 6, 0),
                           (0x20, 0, 0)]
_ACL_GROUP_RW = [(0x01, 6, 0), (0x04, 6, 0), (0x10, 6, 0), (0x20, 0, 0)]
_ACL_OTHER_RW = [(0x01, 6, 0), (0x04, 0, 0), (0x10, 6, 0), (0x20, 6, 0)]


@pytest.mark.parametrize("groups, egid, file_gid, mode, acl, reached", [
    ([77], 1000, 77, 0o660, None, True),                  # in the input group
    ([1000], 77, 77, 0o660, None, True),                  # its effective group
    ([1000, 55], 1000, 77, 0o660, None, False),           # not in the input group
    ([77], 1000, 77, 0o600, None, False),                 # the group may not
    ([77, 55], 1000, 55, 0o660, None, False),             # OpenRGB's own group
    ([77], 1000, 55, 0o606, None, False),                 # open to everyone
    ([77], 1000, 77, 0o660, _ACL_GROUP_NONE_USER_RW, False),  # only a user entry
    ([77], 1000, 77, 0o660, _ACL_GROUP_RW, True),
    ([77], 1000, 55, 0o660, _ACL_OTHER_RW, False)])       # everyone, through the ACL
def test_a_node_counts_only_when_reached_through_the_input_group(
        monkeypatch, tmp_path, groups, egid, file_gid, mode, acl, reached):
    """A Logitech mouse given to the user through a one-device rule (an
    ACL, a group of its own, or rights for everyone) isn't the keyboard;
    the input group is how the system gives keyboards out."""
    import grp
    from types import SimpleNamespace
    node = tmp_path / "event5"
    node.write_text("")
    monkeypatch.setattr(grp, "getgrnam", lambda name: SimpleNamespace(gr_gid=77))
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(os, "getgroups", lambda: groups)
    monkeypatch.setattr(os, "getegid", lambda: egid)
    monkeypatch.setattr(os, "stat", lambda path: SimpleNamespace(st_mode=mode, st_gid=file_gid))
    monkeypatch.setattr("tuxtalk.hotkeys.helper_keyboard_access.acl_of", lambda path: acl)
    assert uinput_helper._through_input_group(str(node)) is reached


def test_root_reaches_a_keyboard_it_opened(monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    assert uinput_helper._through_input_group("/dev/input/event5") is True


def test_a_keyboard_unplugged_after_it_was_listed_is_skipped(monkeypatch):
    """A node gone (or refused) between the listing and the open is no
    keyboard, and the check carries on with the next one."""
    evdev = pytest.importorskip("evdev")

    def device(path):
        if path.endswith("gone"):
            raise FileNotFoundError(path)
        return _FakeInputDevice([30, 48, 46, 32, 66], path)
    monkeypatch.setattr(evdev, "InputDevice", device)
    monkeypatch.setattr("tuxtalk.hotkeys.uinput_helper._readable_input_devices",
                        lambda: ["/dev/input/gone", "/dev/input/kbd"])
    assert uinput_helper._readable_keyboards() == ["/dev/input/kbd"]


def test_a_keyboard_unplugged_while_the_nodes_are_listed_does_not_stop_the_check(
        monkeypatch):
    """evdev's list_devices() checks that a node exists, then stats it: a
    keyboard unplugged in between raises there. The setup screen still gets
    an answer instead of the check failing."""
    evdev = pytest.importorskip("evdev")

    def unplugged_mid_listing():
        raise FileNotFoundError("/dev/input/event7")
    monkeypatch.setattr(evdev, "list_devices", unplugged_mid_listing)
    monkeypatch.setattr("glob.glob", lambda pattern: [])     # no readable node either
    ok, reason = check_input_read_permission()
    assert ok is False and "input" in reason


def test_setup_is_required_when_only_hotkey_reading_is_broken(monkeypatch):
    """The Fedora case: uinput fine, /dev/input unreadable → MUST still fix."""
    monkeypatch.setattr(
        "tuxtalk.hotkeys.uinput_helper.check_uinput_permission",
        lambda: (True, "uinput is fine"),
    )
    monkeypatch.setattr("tuxtalk.hotkeys.uinput_helper._readable_input_devices", lambda: [])

    ok, reason = check_all_device_permissions()

    assert ok is False, "setup must run when hotkeys cannot be read"
    assert "input" in reason.lower()


def test_setup_is_required_when_only_typing_is_broken(monkeypatch):
    monkeypatch.setattr(
        "tuxtalk.hotkeys.uinput_helper.check_uinput_permission",
        lambda: (False, "Cannot write to /dev/uinput."),
    )
    monkeypatch.setattr(
        "tuxtalk.hotkeys.uinput_helper._readable_keyboards",
        lambda: ["/dev/input/event3"],
    )

    ok, reason = check_all_device_permissions()

    assert ok is False
    assert "uinput" in reason.lower()


def test_no_setup_needed_when_both_halves_work(monkeypatch):
    monkeypatch.setattr(
        "tuxtalk.hotkeys.uinput_helper.check_uinput_permission",
        lambda: (True, "uinput is fine"),
    )
    monkeypatch.setattr(
        "tuxtalk.hotkeys.uinput_helper._readable_keyboards",
        lambda: ["/dev/input/event3"],
    )

    ok, _ = check_all_device_permissions()
    assert ok is True


def test_a_hotkey_helper_that_does_not_answer_is_not_called_working(monkeypatch, tmp_path):
    """Installed (its socket is there) but not answering: System check said
    "Hotkeys should work" while the dictation key did nothing."""
    socket_file = tmp_path / "helper.sock"
    socket_file.touch()                     # the file is there; nothing listens on it
    monkeypatch.setenv("TUXTALK_HOTKEYS_SOCKET", str(socket_file))
    monkeypatch.setattr("tuxtalk.hotkeys.uinput_helper._readable_keyboards", lambda: [])
    ok, reason = check_input_read_permission()
    assert ok is False and "answering" in reason


def test_a_uinput_this_user_may_only_write_to_cannot_type(monkeypatch):
    """python-evdev opens /dev/uinput read-write, so where the user may only
    write to it (mode 0620) TuxTalk's keyboard can't be made: the setup
    check and the couldn't-type notice both say so (discussion #52)."""
    from tuxtalk.hotkeys import uinput_helper
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(uinput_helper.os.path, "exists", lambda path: True)
    monkeypatch.setattr(uinput_helper.os, "access", lambda path, mode: mode == os.W_OK)
    monkeypatch.setattr(uinput_helper, "input_group_pending_restart", lambda: False)
    monkeypatch.setattr("tuxtalk.hotkeys.secure_input.can_install", lambda: (True, ""))
    assert uinput_helper.check_uinput_permission()[0] is False
    assert uinput_helper.typing_blocked_reason() is not None
