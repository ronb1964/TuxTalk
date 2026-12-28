"""Setting up the hotkey helper (hotkeys/secure_input.py) instead of the input group."""
import subprocess
import types
from types import SimpleNamespace

import pytest

from stand_ins import ShownWidget
from shell_stubs import recorders, stub
from tuxtalk.hotkeys import secure_input as si
from tuxtalk.hotkeys import hotkey_helper, uinput_helper
from tuxtalk.hotkeys.dictation_keys import CTRL_SPACE
from places import ROOT

# The real check, before conftest stands in for it (no test may reach pkexec;
# this one runs nothing as root).
CAN_INSTALL = si.can_install


@pytest.fixture(autouse=True)
def python_not_yet_asked():
    """Each test asks about Python afresh: a yes is kept for the process."""
    si._python_new_enough.cache_clear()


def test_the_install_script_is_valid_bash_and_installs_root_owned():
    script = si.install_script()
    assert subprocess.run(["bash", "-n"], input=script, text=True).returncode == 0
    assert f"mv -fT \"$tmp\" {si.HELPER_PATH}" in script
    assert script.startswith("set -euo pipefail\numask 022\n")
    assert 'chown root:root "$tmp"' in script
    assert "systemctl restart tuxtalk-hotkeys.service" in script
    # The helper is copied exactly, so the service runs this TuxTalk's helper.
    assert si.helper_source() in script


def test_setup_loads_uinput_before_giving_it_to_the_user(tmp_path):
    """Without the module, /dev/uinput is a bare static node the udev
    trigger can't reach: no access for the user until a reboot (Fedora
    LXQt, 2026-10-22). Run with stand-ins: a modprobe that fails mustn't
    stop the rest of the setup under set -e."""
    script = si.install_script()
    part = script[script.index("modprobe uinput"):script.index("for i in $(seq 50)")]
    calls = tmp_path / "calls"
    recorders(tmp_path, ("modprobe", "udevadm"), calls, {"modprobe": 1})
    run = subprocess.run(["/bin/bash", "-c", "set -euo pipefail\n" + part],
                         env={"PATH": str(tmp_path)}, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert calls.read_text().splitlines() == [
        "modprobe uinput",
        "udevadm control --reload-rules",
        "udevadm trigger --action=change --sysname-match=uinput",
    ]


def test_the_uninstall_lines_take_everything_away(tmp_path):
    """The helper, its service and both typing rules are what rm is given:
    each path also appears in the checks after it, so finding the names in
    the script proved nothing."""
    calls = tmp_path / "calls.txt"
    recorders(tmp_path, ("systemctl", "rm", "rmdir", "udevadm"), calls, status=1)
    run = subprocess.run(["/bin/bash", "-c", si.uninstall_lines()],
                         env={"PATH": str(tmp_path)}, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert (f"rm -f {si.UNIT_PATH} {si.HELPER_PATH} {si.UINPUT_RULE_PATH} {si.GROUP_RULE_PATH}"
            in calls.read_text().splitlines())


@pytest.mark.parametrize("line", [
    "DynamicUser=yes", "SupplementaryGroups=input", "DevicePolicy=closed",
    "DeviceAllow=char-input rw", "PrivateNetwork=yes", "ProtectHome=yes",
    "ProtectSystem=strict", "NoNewPrivileges=yes", "CapabilityBoundingSet=",
    "RestrictAddressFamilies=AF_UNIX", "SystemCallFilter=@system-service",
])
def test_the_service_is_locked_down(line):
    assert line in si.UNIT.splitlines()


def test_the_service_runs_the_root_owned_copy_in_isolated_mode():
    assert f"ExecStart={si.PYTHON} -I -S {si.HELPER_PATH}" in si.UNIT
    assert si.HELPER_PATH.startswith("/usr/local/libexec/")


def test_the_uinput_rule_uses_uaccess_before_logind_applies_it():
    assert 'TAG+="uaccess"' in si.UINPUT_RULE and 'KERNEL=="uinput"' in si.UINPUT_RULE
    number = int(si.UINPUT_RULE_PATH.rsplit("/", 1)[1].split("-")[0])
    assert number < 73            # 73-seat-late.rules turns the tag into access


def test_the_script_goes_to_pkexec_on_stdin_not_through_a_file(monkeypatch):
    seen = {}

    def fake_run(cmd, **kwargs):
        seen.update(cmd=cmd, **kwargs)
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(si.subprocess, "run", fake_run)
    assert si._pkexec("echo hi", "tested") == (True, "")
    assert seen["cmd"] == ["pkexec", "/bin/bash", "-s"]
    assert seen["input"] == "echo hi"


def test_fix_uses_the_helper_where_it_can_and_needs_no_restart(monkeypatch):
    monkeypatch.setattr(si, "can_install", lambda: (True, ""))
    monkeypatch.setattr(si, "install_with_pkexec", lambda: (True, ""))
    assert uinput_helper.fix_permissions() == (True, "", False)
    lines, restarts = si.fix_description()
    assert not restarts and "hotkey helper" in lines[0]


LEFT_CTRL_TOLD = ("Left Ctrl going down and up while Left Ctrl+Space is a dictation key, "
                  "never what you type")


def test_every_place_that_says_what_the_helper_reports_names_left_ctrl(monkeypatch):
    """Helper 1.14 reports Left Ctrl's own press and release to TuxTalk while
    Left Ctrl+Space is a dictation key: the screens, the README and the
    service's description say so, not only Right Ctrl and Right Alt."""
    from tuxtalk.prefs import system_check as prefs_system_check
    from tuxtalk.hotkeys import uinput_helper
    monkeypatch.setattr(si, "can_install", lambda: (True, ""))
    monkeypatch.setattr(uinput_helper, "check_user_in_input_group", lambda: False)
    readme = " ".join((ROOT / "README.md").read_text().split())
    for text in (si.fix_description()[0][0], prefs_system_check._helper_state([])[0], readme):
        assert LEFT_CTRL_TOLD in text
    [description] = [line for line in si.UNIT.splitlines() if line.startswith("Description=")]
    assert "Left Ctrl" in description and len(description) < 120


def test_fix_falls_back_to_the_input_group(monkeypatch):
    from tuxtalk.hotkeys import uinput_helper
    monkeypatch.setattr(uinput_helper, "install_udev_rule_with_pkexec", lambda: (True, "ok"))
    assert uinput_helper.fix_permissions() == (True, "ok", True)
    lines, restarts = si.fix_description()
    assert restarts and "'input' group" in lines[1]


def test_the_input_group_path_says_why_and_what_it_means(monkeypatch):
    """Without the helper, setup says why, and that programs can then read
    the keyboard: calmly, in one line."""
    monkeypatch.setattr(si, "can_install", lambda: (False, "this system doesn't run systemd"))
    note = si.fallback_note()
    assert "(this system doesn't run systemd)" in note
    assert "'input' group" in note and "read the keyboard" in note


def test_the_helper_path_needs_no_note(monkeypatch):
    monkeypatch.setattr(si, "can_install", lambda: (True, ""))
    assert si.fallback_note() is None


def test_the_flatpak_needs_no_note(monkeypatch):
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")
    assert si.fallback_note() is None


def test_a_running_helper_counts_as_hotkeys_working(monkeypatch):
    from tuxtalk.hotkeys import uinput_helper
    monkeypatch.setattr(uinput_helper, "_readable_keyboards", lambda: [])
    # A helper before 1.12 doesn't say how many keyboards it reads (None).
    monkeypatch.setattr(si, "helper_hello", lambda: ("1.11", None))
    ok, reason = uinput_helper.check_input_read_permission()
    assert ok and "hotkey helper" in reason
    monkeypatch.setattr(si, "helper_hello", lambda: ("1.13", 2))
    assert uinput_helper.check_input_read_permission()[0]


def test_a_helper_that_reads_no_keyboard_doesnt_count_as_hotkeys_working(monkeypatch):
    """Issue #26: it answered, so first run and the typing checks said the
    hotkeys should work while it read no keyboard at all."""
    from tuxtalk.hotkeys import uinput_helper
    monkeypatch.setattr(si, "helper_hello", lambda: ("1.13", 0))
    ok, reason = uinput_helper.check_input_read_permission()
    assert not ok and "can't see your keyboard" in reason


def test_first_run_fix_with_the_helper_asks_for_no_restart(monkeypatch):
    from tuxtalk.first_run import welcome_dialog as wd
    monkeypatch.setattr(si, "can_install", lambda: (True, ""))
    monkeypatch.setattr(si, "install_with_pkexec", lambda: (True, ""))
    result = wd._fix_typing_steps()
    assert result["typing_set_up"] and result["needs_restart"] is False


def test_preferences_offers_the_helper_to_input_group_users(monkeypatch):
    from tuxtalk.prefs import system_check as P
    from tuxtalk.hotkeys import uinput_helper

    monkeypatch.setattr(uinput_helper, "check_input_read_permission", lambda hello: (True, ""))
    monkeypatch.setattr(uinput_helper, "check_uinput_permission", lambda: (True, ""))
    monkeypatch.setattr(uinput_helper, "check_user_in_input_group", lambda: False)
    monkeypatch.setattr(uinput_helper, "session_in_input_group", lambda: True)
    monkeypatch.setattr(si, "can_install", lambda: (True, ""))
    prefs = P.SystemCheck(SimpleNamespace(config={}))
    prefs.typing_status_label, prefs.fix_typing_button = ShownWidget(), ShownWidget()
    prefs._show_typing_status()
    assert prefs.fix_typing_button.label == P.SWITCH_TO_HELPER_LABEL
    assert prefs.fix_typing_button.sensitive
    assert "'input' group" in prefs.typing_status_label.markup

    monkeypatch.setattr(si, "helper_hello", lambda: (hotkey_helper.VERSION, None))
    prefs._show_typing_status()
    assert prefs.fix_typing_button.label == "✓ Ready" and not prefs.fix_typing_button.sensitive


def _reading_keyboards(monkeypatch, *, in_group, out_of_reach=(), helper_fits=True,
                       helper_reads=True):
    """System check while the service reads the keyboards itself, the session
    *in_group* or not, the keyboards named in *out_of_reach* closed to it:
    (prefs_system_check, the check, whether all is well)."""
    from tuxtalk.prefs import system_check as P
    from tuxtalk.hotkeys import uinput_helper

    monkeypatch.setattr(uinput_helper, "check_input_read_permission", lambda hello: (True, ""))
    monkeypatch.setattr(uinput_helper, "check_uinput_permission", lambda: (True, ""))
    monkeypatch.setattr(uinput_helper, "session_in_input_group", lambda: in_group)
    monkeypatch.setattr("tuxtalk.hotkeys.helper_keyboard_access.keyboards_out_of_reach",
                        lambda: [(f"/dev/input/event{n}", name, None)
                                 for n, name in enumerate(out_of_reach)])
    monkeypatch.setattr("tuxtalk.hotkeys.helper_keyboard_access.helper_may_read",
                        lambda nodes: helper_reads)
    monkeypatch.setattr(si, "can_install", lambda: (helper_fits, ""))
    prefs = P.SystemCheck(SimpleNamespace(config={}))
    prefs.typing_status_label, prefs.fix_typing_button = ShownWidget(), ShownWidget()
    return P, prefs, prefs._show_typing_status()


def test_keyboards_reached_one_by_one_arent_called_the_input_group(monkeypatch):
    """On a Steam Deck the user reads the keyboards through permissions given
    for each device, in no input group, and System check said they were in
    it (Discussion #80). The helper would take that access from no other
    program, so it isn't offered as safer."""
    _P, prefs, ok = _reading_keyboards(monkeypatch, in_group=False)
    markup = prefs.typing_status_label.markup
    assert ok and "for each keyboard" in markup and "'input' group" not in markup
    assert not prefs.fix_typing_button.sensitive


@pytest.mark.parametrize("in_group", [True, False])
def test_a_keyboard_tuxtalk_cant_open_is_named_and_the_helper_offered(monkeypatch, in_group):
    """Steam's extest keyboard on a Steam Deck was skipped without a word, so
    a back button set to F9 did nothing until the hotkey helper read it
    (Discussion #80). System check names it and opens itself."""
    P, prefs, ok = _reading_keyboards(monkeypatch, in_group=in_group,
                                      out_of_reach=["extest fake device"])
    markup = prefs.typing_status_label.markup
    assert not ok and "“extest fake device”, so its keys never reach TuxTalk" in markup
    assert prefs.fix_typing_button.label == P.SWITCH_TO_HELPER_LABEL
    assert prefs.fix_typing_button.sensitive


def test_every_keyboard_out_of_reach_is_named_whatever_its_name_holds(monkeypatch):
    _P, prefs, ok = _reading_keyboards(monkeypatch, in_group=False,
                                       out_of_reach=["extest fake device", "Pad <2> & co"])
    assert not ok and ("“extest fake device”, “Pad &lt;2&gt; &amp; co”, so their keys"
                       in prefs.typing_status_label.markup)


@pytest.mark.parametrize("helper_fits, helper_reads", [(False, True), (True, False)])
def test_where_the_helper_cant_go_a_keyboard_out_of_reach_points_to_report_a_problem(
        monkeypatch, helper_fits, helper_reads):
    """Nor where the keyboard is closed to the helper too (only root may
    open it): installing the helper would change nothing for it."""
    from tuxtalk.hotkeys.uinput_helper import REPORT_A_PROBLEM_PATH
    _P, prefs, ok = _reading_keyboards(monkeypatch, in_group=True, helper_fits=helper_fits,
                                       helper_reads=helper_reads,
                                       out_of_reach=["extest fake device"])
    assert not ok and REPORT_A_PROBLEM_PATH in prefs.typing_status_label.markup
    assert prefs.fix_typing_button.visible is False


def _typing_prefs(monkeypatch, *, running, installed=True, in_group=False, read_only=(),
                  also_mice=(), watched=None, config=None):
    from tuxtalk.prefs import system_check as P
    from tuxtalk.hotkeys import uinput_helper

    monkeypatch.setattr(uinput_helper, "check_input_read_permission", lambda hello: (True, ""))
    monkeypatch.setattr(uinput_helper, "check_uinput_permission", lambda: (True, ""))
    monkeypatch.setattr(uinput_helper, "check_user_in_input_group", lambda: in_group)
    monkeypatch.setattr("tuxtalk.hotkeys.helper_keyboard_access.read_only_keyboards",
                        lambda: read_only)
    monkeypatch.setattr("tuxtalk.hotkeys.helper_keyboard_access.keyboards_also_mice",
                        lambda: also_mice)
    monkeypatch.setattr(si, "helper_hello", lambda: (running, watched))
    monkeypatch.setattr(si, "is_installed", lambda: installed)
    prefs = P.SystemCheck(SimpleNamespace(config=config or {}))
    prefs.typing_status_label, prefs.fix_typing_button = ShownWidget(), ShownWidget()
    prefs._show_typing_status()
    return P, prefs


def test_only_an_older_helper_needs_an_update():
    """1.9, installed by test builds, and 1.10 are older than 1.11: the
    numbers after the dot are compared as numbers, not as text."""
    assert hotkey_helper.VERSION == "1.18" and si.NEEDED_HELPER_VERSION == "1.11"
    for running, older, needed in (("1.0", True, True), ("1.3", True, True),
                                   ("garbled", True, True), ("1.9", True, True),
                                   ("1.10", True, True), ("1.11", True, False),
                                   ("1.12", True, False), ("1.13", True, False),
                                   ("1.15", True, False), ("1.16", True, False),
                                   ("1.17", True, False),
                                   (hotkey_helper.VERSION, False, False),
                                   ("9.0", False, False), (None, False, False)):
        assert si.is_older(running) is older, running
        assert si.needs_update(running) is needed, running


def test_a_helper_only_older_than_the_one_shipped_is_offered_without_a_warning(monkeypatch):
    """With no keyboard here that only a newer helper reads, the update
    mostly adds what System check and Report a Problem can say: it's there
    for the asking, and System check doesn't open itself to call that a
    problem."""
    P, prefs = _typing_prefs(monkeypatch, running="1.11")
    assert prefs.fix_typing_button.label == P.UPDATE_HELPER_LABEL and prefs.fix_typing_button.sensitive
    assert "✓ Ready" in prefs.typing_status_label.markup
    assert f"(1.11 → {hotkey_helper.VERSION})" in prefs.typing_status_label.markup
    assert P._typing_state([])[3] is True


@pytest.mark.parametrize("running", ["1.13", "1.14", "1.15"])
def test_a_helper_before_1_16_is_offered_the_update_quietly(monkeypatch, running):
    """1.14 came only with test builds; 1.15 turns the lock lights off at
    each dictation (issue #34), which only some KDE versions follow."""
    _P, prefs = _typing_prefs(monkeypatch, running=running)
    assert f"({running} → {hotkey_helper.VERSION})" in prefs.typing_status_label.markup
    assert "✓ Ready" in prefs.typing_status_label.markup
    assert "Num Lock" not in prefs.typing_status_label.markup


def test_on_kde_system_check_says_why_the_start_asks_for_the_update(monkeypatch):
    """The question at start says Num Lock goes off; System check mustn't
    call the same update a matter of taste."""
    monkeypatch.setattr("tuxtalk.desktop.detect.get_desktop_environment", lambda: "kde")
    P, prefs = _typing_prefs(monkeypatch, running="1.15")
    markup = prefs.typing_status_label.markup
    assert "Num Lock" in markup and "up to you" not in markup
    assert P._typing_state([])[3] is True        # the keys work: it doesn't open itself


def test_system_check_says_the_update_keeps_a_shift_from_sticking(monkeypatch):
    """#68: the question at start asks for 1.18 because 1.17 lets a Shift
    stick; System check called that update "up to you"."""
    monkeypatch.setattr("tuxtalk.desktop.detect.get_desktop_environment", lambda: "xfce")
    P, prefs = _typing_prefs(monkeypatch, running="1.17")
    markup = prefs.typing_status_label.markup
    assert "Shift" in markup and "capitals" in markup and "up to you" not in markup
    assert prefs.fix_typing_button.label == P.UPDATE_HELPER_LABEL
    assert P._typing_state([])[3] is True        # the keys work: it doesn't open itself


def test_a_helper_too_old_for_a_dictation_key_set_is_a_warning(monkeypatch):
    """Left Ctrl+Space with helper 1.13, which doesn't report it: System
    check said "✓ Ready" and stayed closed while the key did nothing."""
    from tuxtalk.hotkeys.dictation_keys import CTRL_SPACE
    P, prefs = _typing_prefs(monkeypatch, running="1.13", config={"hotkey": CTRL_SPACE})
    assert "needs a newer hotkey helper" in prefs.typing_status_label.markup
    assert prefs.fix_typing_button.label == P.UPDATE_HELPER_LABEL
    assert P._typing_state([], [CTRL_SPACE, "F9"])[3] is False
    assert P._typing_state([], ["F8", "F9"])[3] is True


@pytest.mark.parametrize("running, kind", [("1.11", "read_only"), ("1.12", "also_mice")])
def test_a_helper_too_old_for_a_keyboard_here_is_a_warning(monkeypatch, running, kind):
    P, prefs = _typing_prefs(monkeypatch, running=running, **{kind: ["/dev/input/event3"]})
    assert prefs.fix_typing_button.label == P.UPDATE_HELPER_LABEL
    assert "needs a newer hotkey helper" in prefs.typing_status_label.markup
    assert P._typing_state([])[3] is False


@pytest.mark.parametrize("access", [True, False])
def test_a_helper_that_sees_no_keyboard_is_said_plainly(monkeypatch, access):
    """Not "Fix Typing and restart" either: with no keyboard read, the
    access check fails too, and neither would help."""
    from tuxtalk.hotkeys import uinput_helper
    P, prefs = _typing_prefs(monkeypatch, running=hotkey_helper.VERSION, watched=0)
    monkeypatch.setattr(uinput_helper, "check_input_read_permission", lambda hello: (access, ""))
    prefs._show_typing_status()
    assert "see your keyboard, so the dictation keys can" in \
        prefs.typing_status_label.markup
    assert "Report a Problem" in prefs.typing_status_label.markup
    assert prefs.fix_typing_button.visible is False and P._typing_state([])[3] is False


@pytest.mark.parametrize("watched", [None, 1])          # None: a 1.11 helper, which doesn't say
def test_a_helper_that_doesn_t_say_or_sees_a_keyboard_is_ready(monkeypatch, watched):
    _P, prefs = _typing_prefs(monkeypatch, running=hotkey_helper.VERSION, watched=watched)
    assert "✓ Ready" in prefs.typing_status_label.markup
    assert "keyboard, so" not in prefs.typing_status_label.markup


def test_a_newer_helper_than_this_tuxtalk_is_left_alone(monkeypatch):
    P, prefs = _typing_prefs(monkeypatch, running="9.0")
    assert prefs.fix_typing_button.label != P.UPDATE_HELPER_LABEL


def test_the_service_cant_take_the_machine():
    lines = si.UNIT.splitlines()
    assert {"CPUQuota=25%", "MemoryMax=64M", "TasksMax=4"} <= set(lines)


@pytest.mark.parametrize("running", ["1.0", "1.5"])
def test_an_older_helper_is_offered_an_update(monkeypatch, running):
    """1.5 too: test builds installed a 1.5 whose hide could leave Right Ctrl
    held for the desktop, and only a newer number gets it replaced."""
    P, prefs = _typing_prefs(monkeypatch, running=running)
    assert prefs.fix_typing_button.label == P.UPDATE_HELPER_LABEL and prefs.fix_typing_button.sensitive
    assert "newer hotkey helper" in prefs.typing_status_label.markup


def test_still_in_the_input_group_is_said_plainly(monkeypatch):
    P, prefs = _typing_prefs(monkeypatch, running=hotkey_helper.VERSION, in_group=True)
    assert prefs.fix_typing_button.label == P.LEAVE_GROUP_LABEL and prefs.fix_typing_button.sensitive
    assert "other programs can still read" in prefs.typing_status_label.markup


def test_leaving_the_group_uses_pkexecs_own_uid_and_drops_the_old_rule():
    script = si.leave_input_group_script()
    assert subprocess.run(["bash", "-n"], input=script, text=True).returncode == 0
    assert 'id -nu "${PKEXEC_UID:?}"' in script and 'gpasswd -d "$user" input' in script
    assert f"rm -f {si.GROUP_RULE_PATH}" in script


def test_the_service_keeps_select_safe():
    assert "LimitNOFILE=512" in si.UNIT.splitlines()


def test_switching_leaves_the_input_group_in_the_same_password_prompt():
    script = si.install_script(leave_group=True)
    assert subprocess.run(["bash", "-n"], input=script, text=True).returncode == 0
    assert 'id -nu "${PKEXEC_UID:?}"' in script and 'gpasswd -d "$user" input' in script
    assert script.index("gpasswd") < script.index("systemctl restart")
    assert "gpasswd" not in si.install_script()      # a new user is never in it


@pytest.mark.parametrize("shortcut, refused", [
    ("Ctrl+Alt+P", False), ("Ctrl+Super+V", False), ("Ctrl+Shift+H", False),
    ("Alt+P", False), ("Super+V", False), ("Shift+H", True), ("Shift+F8", False), ("", False),
    # The helper reports these keys on their own, whatever is held with them.
    ("Ctrl+Scroll Lock", False), ("Ctrl+Right Ctrl", False),
])
def test_which_shortcuts_the_helper_refuses(shortcut, refused):
    from tuxtalk.hotkeys.hotkey_helper_client import refused_shortcut
    assert refused_shortcut(shortcut) is refused


def test_a_hand_edited_shortcut_that_cant_work_is_warned_about(monkeypatch):
    from tuxtalk.prefs import system_check as P
    from tuxtalk.hotkeys import uinput_helper

    monkeypatch.setattr(uinput_helper, "check_input_read_permission", lambda hello: (True, ""))
    monkeypatch.setattr(uinput_helper, "check_uinput_permission", lambda: (True, ""))
    monkeypatch.setattr(uinput_helper, "check_user_in_input_group", lambda: False)
    monkeypatch.setattr(si, "helper_hello", lambda: (hotkey_helper.VERSION, None))
    prefs = P.SystemCheck(SimpleNamespace(config={}))
    prefs.typing_status_label, prefs.fix_typing_button = ShownWidget(), ShownWidget()
    prefs.win.config = {"voice_commands_hotkey": "Shift+H", "paste_last_hotkey": "Ctrl+Alt+P"}
    prefs._show_typing_status()
    assert "Shift+H won't work" in prefs.typing_status_label.markup
    assert "Ctrl+Alt+P" not in prefs.typing_status_label.markup


def test_still_being_in_the_group_is_reported_not_hidden(monkeypatch):
    """gpasswd can fail (the group in /usr/lib/group on an immutable system):
    the script says so, and Preferences then doesn't claim the user left."""
    for script in (si.install_script(leave_group=True), si.leave_input_group_script()):
        assert f"echo {si.STILL_IN_GROUP}" in script
        assert subprocess.run(["bash", "-n"], input=script, text=True).returncode == 0

    class Done:
        returncode, stdout, stderr = 0, si.STILL_IN_GROUP + "\n", ""

    monkeypatch.setattr(si.subprocess, "run", lambda *a, **k: Done())
    assert si._pkexec("true", "tested") == (True, si.STILL_IN_GROUP)


@pytest.mark.parametrize("groups, still_in", [
    ("ron wheel input", True),
    ("input ron", True),
    ("ron input-foo wheel", False),
    ("ron uinput wheel", False),
    ("ron wheel", False),
])
def test_the_still_in_the_group_check_reads_whole_group_names(tmp_path, groups, still_in):
    """Against the real `id` neither this computer nor CI is in "input", so
    a broken pattern would have passed: here `id` answers for the user."""
    stub(tmp_path, "id", f'echo "{groups}"')
    ran = subprocess.run(["/bin/bash", "-c", "user=ron\n" + si._still_in_group_check()],
                         env={"PATH": str(tmp_path)}, capture_output=True, text=True)
    assert (si.STILL_IN_GROUP in ran.stdout) == still_in


@pytest.mark.parametrize("running, result", [
    ("1.10", (False, si.NOT_CONFIRMED)),      # cut short: the old helper still runs
    (None, (False, si.NOT_CONFIRMED)),
    (hotkey_helper.VERSION, (True, "")),
])
def test_an_install_that_ran_too_long_is_judged_by_the_helper_running(monkeypatch, running,
                                                                      result):
    """The time ran out after the password: the root script was waited for,
    but with its pipes closed it can die part way. "Hotkey helper updated"
    is said only if this TuxTalk's helper is the one running."""
    monkeypatch.setattr(si, "run_as_root", lambda script, what: (True, si.RAN_TOO_LONG))
    monkeypatch.setattr(si, "is_installed", lambda: True)
    monkeypatch.setattr(si, "running_version", lambda: running)
    assert si.install_with_pkexec() == result


@pytest.mark.parametrize("running, read_only, also_mice, says", [
    ("1.11", ["/dev/input/event3"], [], "can only be read"),
    ("1.11", [], ["/dev/input/event5"], "both at once"),
    ("1.12", [], ["/dev/input/event5"], "both at once"),
    ("1.12", ["/dev/input/event3"], [], None),           # 1.12 reads that one
    ("1.13", [], ["/dev/input/event5"], None),
    (None, [], ["/dev/input/event5"], None)])
def test_an_update_is_asked_for_only_where_a_keyboard_here_is_left_out(
        monkeypatch, running, read_only, also_mice, says):
    """A Logitech keyboard is a mouse too to Linux, and a helper before 1.13
    left it out, so its F8 never reached TuxTalk (issue #26): there, and
    where only 1.12 can read a keyboard, the update is asked for at start."""
    monkeypatch.setattr("tuxtalk.hotkeys.helper_keyboard_access.read_only_keyboards",
                        lambda: read_only)
    monkeypatch.setattr("tuxtalk.hotkeys.helper_keyboard_access.keyboards_also_mice",
                        lambda: also_mice)
    reason = si.missed_keyboard_reason(running)
    assert (reason is None) is (says is None) and (says or "") in (reason or "")
    assert si.needs_update(running) is (says is not None)


def test_a_helper_too_old_for_any_keyboard_says_what_is_certain(monkeypatch):
    """Helper 1.4 doesn't report Right Ctrl or Right Alt at all: beside a
    Logitech mouse, the offer said only that a keyboard "may" be left out."""
    from tuxtalk.install import update_offers
    monkeypatch.setattr("tuxtalk.hotkeys.helper_keyboard_access.keyboards_also_mice",
                        lambda: ["/dev/input/event5"])
    assert si.missed_keyboard_reason("1.4") is None and si.needs_update("1.4")
    assert "too old" in si.outdated_reason("1.4")
    monkeypatch.setattr(si, "saved_keys", lambda: ["Right Ctrl", "F9"])
    assert "Right Ctrl" in update_offers.helper_update_text("1.4", "keys")


@pytest.mark.parametrize("running, desktop, keys, reason", [
    ("1.10", "gnome", ["F8", "F9"], "keys"),        # too old for this TuxTalk
    ("1.13", "gnome", [CTRL_SPACE, "F9"], "keys"),  # a saved key it can't report
    ("1.13", "kde", [CTRL_SPACE, "F9"], "keys"),    # the keys come first
    ("1.15", "kde", ["F8", "F9"], "lights"),        # Num Lock on KDE, issue #34
    ("1.15", "gnome", ["F8", "F9"], "shift"),       # no Num Lock there; a stuck Shift, #68
    ("1.17", "kde", ["F8", "F9"], "shift"),         # anywhere before 1.18
    (hotkey_helper.VERSION, "kde", [CTRL_SPACE], None),
    (None, "kde", ["F8"], None)])                   # no helper answering
def test_why_the_helper_is_asked_about_at_start(monkeypatch, running, desktop, keys, reason):
    """One answer for the question at start and first run's screen: the
    keys before Num Lock before a stuck Shift, so the offer says what stops
    dictation first."""
    monkeypatch.setattr("tuxtalk.desktop.detect.get_desktop_environment", lambda: desktop)
    monkeypatch.setattr(si, "saved_keys", lambda: keys)
    assert si.update_reason(running) == reason


@pytest.mark.parametrize("helper_possible, wording", [
    (True, "until you run Fix Typing</span>"),
    (False, "until you run Fix Typing and restart</span>"),
])
def test_system_check_asks_for_a_restart_only_where_fix_typing_needs_one(
        monkeypatch, helper_possible, wording):
    """The hotkey helper takes effect at once; only the input group needs a
    restart, so "and restart" would send helper users to reboot for nothing."""
    from tuxtalk.prefs import system_check as P
    from tuxtalk.hotkeys import uinput_helper

    monkeypatch.setattr(uinput_helper, "check_uinput_permission", lambda: (False, ""))
    monkeypatch.setattr(uinput_helper, "check_udev_rule_exists", lambda: False)
    monkeypatch.setattr(uinput_helper, "check_user_in_input_group", lambda: False)
    monkeypatch.setattr(uinput_helper, "check_input_read_permission", lambda hello: (True, ""))
    monkeypatch.setattr(si, "helper_hello", lambda: None)
    monkeypatch.setattr(si, "is_installed", lambda: False)
    monkeypatch.setattr(si, "can_install", lambda: (helper_possible, ""))
    markup, label, offered, ok = P._typing_state([])
    assert wording in markup and label == P.FIX_TYPING_LABEL and offered and not ok


def test_a_python_that_doesnt_answer_isnt_called_missing(monkeypatch):
    """Timed out, it's there: saying it isn't installed sends people the wrong way."""
    import subprocess
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(si.os.path, "isdir", lambda path: True)

    def hangs(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 10)
    monkeypatch.setattr(si.subprocess, "run", hangs)
    ok, why = CAN_INSTALL()
    assert not ok and "didn't answer" in why and "isn't installed" not in why


def test_a_python_that_isnt_there_is_called_missing(monkeypatch):
    """A minimal system running the AppImage may have none: installing it is the fix."""
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(si.os.path, "isdir", lambda path: True)

    def missing(*args, **kwargs):
        raise FileNotFoundError(args[0][0])
    monkeypatch.setattr(si.subprocess, "run", missing)
    ok, why = CAN_INSTALL()
    assert not ok and "isn't installed" in why


def test_python_is_asked_its_version_once_when_it_answers_yes(monkeypatch):
    """The welcome screen and System check asked two or three times a
    screen, each a program started on GTK's thread."""
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(si.os.path, "isdir", lambda path: True)
    monkeypatch.setattr(si.os, "access", lambda path, mode: True)
    runs = []
    monkeypatch.setattr(si.subprocess, "run",
                        lambda *a, **k: runs.append(1) or types.SimpleNamespace(returncode=0))
    assert CAN_INSTALL() == (True, "") and CAN_INSTALL() == (True, "")
    assert len(runs) == 1


def test_an_installed_helper_is_updated_even_when_its_check_fails(monkeypatch):
    """Swapped for the input group, the old helper would stay, bugs and all,
    and the update would still say it worked."""
    ran = []
    monkeypatch.setattr(si, "can_install", lambda: (False, "Python didn't answer"))
    monkeypatch.setattr(si, "is_installed", lambda: True)
    real_isdir = si.os.path.isdir       # on systemd, whatever the machine running the tests
    monkeypatch.setattr(si.os.path, "isdir", lambda p: p == "/run/systemd/system" or real_isdir(p))
    monkeypatch.setattr(si, "install_with_pkexec", lambda: ran.append("helper") or (True, ""))
    monkeypatch.setattr("tuxtalk.hotkeys.uinput_helper.install_udev_rule_with_pkexec",
                        lambda: ran.append("group") or (True, ""))
    assert uinput_helper.fix_permissions() == (True, "", False) and ran == ["helper"]


@pytest.mark.parametrize("systemd, helper", [(True, True), (False, False)])
def test_every_screen_promises_what_fix_typing_does(monkeypatch, systemd, helper):
    """An installed helper whose check failed is updated, and the screens say
    so (no restart, no input group); stale helper files on a system without
    systemd get the input group, and the screens say that."""
    ran = []
    monkeypatch.setattr(si, "can_install", lambda: (False, "Python didn't answer"))
    monkeypatch.setattr(si, "is_installed", lambda: True)
    real_isdir = si.os.path.isdir
    monkeypatch.setattr(si.os.path, "isdir", lambda p: systemd if p == "/run/systemd/system"
                        else real_isdir(p))
    monkeypatch.setattr(si, "install_with_pkexec", lambda: ran.append("helper") or (True, ""))
    monkeypatch.setattr("tuxtalk.hotkeys.uinput_helper.install_udev_rule_with_pkexec",
                        lambda: ran.append("group") or (True, ""))
    _ok, _message, restart = uinput_helper.fix_permissions()
    assert ran == ["helper" if helper else "group"] and restart is not helper
    assert si.fix_description()[1] is not helper
    assert (si.fallback_note() is None) is helper


@pytest.mark.parametrize("key, heard", [
    ("Alt+D", False), ("alt+d", False),     # 1.16 refuses a letter under one modifier
    ("Alt+F8", True), ("Ctrl+F13", True),   # every helper reports F-keys whatever is held
    ("Ctrl+Alt+D", True), ("F8", True),
])
def test_an_older_helper_is_updated_only_for_a_key_it_cant_report(key, heard):
    """A hand-written "alt+d" did nothing with helper 1.16 and nobody offered
    the update; Alt+F8 asked for a password for nothing."""
    assert si.hears_key("1.16", key) is heard


def test_the_screens_name_the_altgr_exception(monkeypatch):
    """Where a keyboard option makes Left Alt, Super or Right Ctrl AltGr, a
    program could learn which such characters were typed: the screens that
    offer the helper say so, not a plain "never what you type"."""
    from tuxtalk.prefs import system_check as prefs_system_check
    from tuxtalk.hotkeys import uinput_helper
    monkeypatch.setattr(si, "can_install", lambda: (True, ""))
    monkeypatch.setattr(uinput_helper, "check_user_in_input_group", lambda: False)
    for text in (si.fix_description()[0][0], prefs_system_check._helper_state([])[0]):
        assert "AltGr" in text
