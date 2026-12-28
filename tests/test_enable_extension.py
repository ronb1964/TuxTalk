"""Enabling the GNOME extension must persist even when the live shell can't.

On Wayland, `gnome-extensions enable` fails for a just-installed extension
because the running shell hasn't discovered it yet. Stopping there would leave
the extension disabled, and a fresh GNOME install would reboot to no tray icon,
so the UUID is also written straight into org.gnome.shell enabled-extensions,
which the shell reads on its next start.
"""

import os
import subprocess
import types

import pytest

from tuxtalk.desktop import gnome_extensions as ge
from tuxtalk.logger import FailureNotes

UUID = "talktype@ronb1964.github.io"


@pytest.fixture(autouse=True)
def no_failures_yet(monkeypatch):
    """Each test starts with no failed read noted, so its own is logged."""
    monkeypatch.setattr(ge, "_failures", FailureNotes())


def _like_run(fake):
    """*fake*, a subprocess.run stand-in, raising for a failed command as
    subprocess.run does when asked to check."""
    def run(argv, **kwargs):
        result = fake(argv, **kwargs)
        if kwargs.get("check") and result.returncode:
            raise subprocess.CalledProcessError(result.returncode, argv, result.stdout,
                                                result.stderr)
        return result
    return run


def _fake_run(*, enable_rc, get_out, set_rc=0, get_rc=0, disabled_set_rc=0):
    """Build a subprocess.run stand-in keyed on which gsettings/CLI call it is.
    *get_out* and the state are enabled-extensions; disabled-extensions is
    empty unless a test sets state["disabled"], and *disabled_set_rc* other
    than 0 refuses changing it (a key an administrator locked)."""
    state = {"written": None, "set_calls": 0, "disabled": "@as []"}

    def run(argv, **kwargs):
        if argv[0] == "gnome-extensions" and argv[1] == "enable":
            return types.SimpleNamespace(returncode=enable_rc, stdout="", stderr="not found")
        if argv[:2] == ["gsettings", "get"] and argv[3] == "disabled-extensions":
            return types.SimpleNamespace(returncode=0, stdout=state["disabled"], stderr="")
        if argv[:2] == ["gsettings", "set"] and argv[3] == "disabled-extensions":
            if disabled_set_rc:
                return types.SimpleNamespace(returncode=disabled_set_rc, stdout="",
                                             stderr="The key is not writable")
            state["disabled"] = argv[4]
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if argv[:3] == ["gsettings", "get", "org.gnome.shell"]:
            if get_rc != 0:
                return types.SimpleNamespace(returncode=get_rc, stdout="", stderr="fail")
            out = state["written"] if state["written"] is not None else get_out
            return types.SimpleNamespace(returncode=0, stdout=out, stderr="")
        if argv[:3] == ["gsettings", "set", "org.gnome.shell"]:
            state["set_calls"] += 1
            # A real gsettings set only changes the stored value on success.
            if set_rc == 0:
                state["written"] = argv[4]  # the repr'd list we wrote
            return types.SimpleNamespace(returncode=set_rc, stdout="", stderr="")
        return types.SimpleNamespace(returncode=1, stdout="", stderr="")

    return run, state


def test_reads_empty_typed_array(monkeypatch):
    def run(argv, **k):
        return types.SimpleNamespace(returncode=0, stdout="@as []\n", stderr="")
    monkeypatch.setattr(ge.subprocess, "run", _like_run(run))
    assert ge.read_enabled_extensions() == []


def test_reads_populated_array(monkeypatch):
    def run(argv, **k):
        return types.SimpleNamespace(returncode=0, stdout="['a@x', 'b@y']\n", stderr="")
    monkeypatch.setattr(ge.subprocess, "run", _like_run(run))
    assert ge.read_enabled_extensions() == ["a@x", "b@y"]


def test_enable_persists_via_gsettings_when_live_enable_fails(monkeypatch):
    # Wayland fresh install: CLI enable fails, list starts empty.
    run, state = _fake_run(enable_rc=1, get_out="@as []")
    monkeypatch.setattr(ge.subprocess, "run", _like_run(run))

    assert ge.enable_extension(UUID) is True
    assert UUID in state["written"], "UUID must be written into enabled-extensions"


def test_enable_returns_true_when_live_enable_succeeds(monkeypatch):
    run, _ = _fake_run(enable_rc=0, get_out="@as []")
    monkeypatch.setattr(ge.subprocess, "run", _like_run(run))
    assert ge.enable_extension(UUID) is True


def test_enable_does_not_duplicate_existing_entry(monkeypatch):
    run, state = _fake_run(enable_rc=1, get_out=f"['{UUID}']")
    monkeypatch.setattr(ge.subprocess, "run", _like_run(run))

    assert ge.enable_extension(UUID) is True
    # Never wrote, because it was already present (no set call recorded).
    assert state["written"] is None


def test_does_not_clobber_extensions_when_read_fails(monkeypatch):
    """A failed `gsettings get` must NOT trigger a write — that would overwrite
    the user's entire enabled-extensions list with only TuxTalk's."""
    run, state = _fake_run(enable_rc=1, get_out="", get_rc=1)
    monkeypatch.setattr(ge.subprocess, "run", _like_run(run))

    result = ge.enable_extension(UUID)
    assert state["set_calls"] == 0, "must not write enabled-extensions when the read failed"
    assert result is False, "neither CLI enable nor a safe gsettings write succeeded"


def test_enable_fails_when_neither_mechanism_works(monkeypatch):
    # CLI enable fails AND gsettings set fails -> genuinely could not enable.
    run, _ = _fake_run(enable_rc=1, get_out="@as []", set_rc=1)
    monkeypatch.setattr(ge.subprocess, "run", _like_run(run))
    assert ge.enable_extension(UUID) is False


def test_is_enabled_falls_back_to_dbus_when_cli_absent(monkeypatch):
    # Inside the Flatpak the gnome-extensions CLI and the org.gnome.shell schema
    # are both absent (subprocess raises FileNotFoundError). Detection must then
    # ask GNOME Shell directly over D-Bus rather than give up and return False —
    # otherwise the GTK tray shows alongside the extension (the double tray icon).
    def no_cli(argv, **k):
        raise FileNotFoundError("gnome-extensions")
    monkeypatch.setattr(ge.subprocess, "run", _like_run(no_cli))
    monkeypatch.setattr(ge, "is_enabled_in_shell", lambda uuid: True)
    assert ge.is_extension_enabled(UUID) is True


def test_is_enabled_uses_cli_result_without_dbus_on_host(monkeypatch):
    # On a normal host the CLI answers, so detection must NOT fall through to
    # D-Bus (host behavior unchanged).
    def cli_enabled(argv, **k):
        return types.SimpleNamespace(returncode=0, stdout="State: ENABLED\n", stderr="")
    monkeypatch.setattr(ge.subprocess, "run", _like_run(cli_enabled))
    monkeypatch.setattr(ge, "is_enabled_in_shell",
                        lambda uuid: (_ for _ in ()).throw(AssertionError("D-Bus must not be used when the CLI answers")))
    assert ge.is_extension_enabled(UUID) is True


@pytest.mark.parametrize("label", ["Status", "État", "Estado"])
def test_an_extension_running_on_a_german_french_or_spanish_desktop_is_seen_as_on(
        monkeypatch, label):
    """gnome-extensions translates its "State" label, as GNOME's own tool
    does with the desktop's language; read in German it said the extension
    was off, and the tray icon showed beside the extension's (two menus)."""
    def cli(argv, **k):
        assert argv == ["gnome-extensions", "info", UUID]
        english = (k.get("env") or {}).get("LC_ALL") == "C"
        return types.SimpleNamespace(
            returncode=0, stderr="",
            stdout=f"{UUID}\n  Name: TuxTalk\n"
                   f"  {'State' if english else label}: ACTIVE\n")
    monkeypatch.setattr(ge.subprocess, "run", _like_run(cli))
    assert ge.is_extension_enabled(UUID) is True


def test_an_extension_whose_description_says_active_is_off_when_its_state_says_so(monkeypatch):
    """Only the State line counts: the description is the author's text."""
    monkeypatch.setattr(ge.subprocess, "run", _like_run(lambda argv, **k: types.SimpleNamespace(
        returncode=0, stderr="",
        stdout=f"{UUID}\n  Description: State: ACTIVE in two clicks\n  State: INACTIVE\n")))
    monkeypatch.setattr(ge, "is_enabled_in_shell", lambda uuid: True)
    assert ge.is_extension_enabled(UUID) is False


def test_an_answer_with_no_state_line_asks_the_shell(monkeypatch):
    """A gnome-extensions that words its answer some other way isn't read as off."""
    monkeypatch.setattr(ge.subprocess, "run", _like_run(lambda argv, **k: types.SimpleNamespace(
        returncode=0, stderr="", stdout=f"{UUID}\n  Enabled: Yes\n")))
    monkeypatch.setattr(ge, "is_enabled_in_shell", lambda uuid: True)
    assert ge.is_extension_enabled(UUID) is True


def test_enable_takes_it_off_the_disabled_list(monkeypatch):
    """An uninstall's `gnome-extensions disable` put it there, and GNOME
    wouldn't start a reinstall listed on it."""
    run, state = _fake_run(enable_rc=1, get_out="@as []\n")
    state["disabled"] = f"['other@x', '{UUID}']"
    monkeypatch.setattr(ge.subprocess, "run", _like_run(run))
    assert ge.enable_extension(UUID) is True
    assert state["disabled"] == "['other@x']"


def test_enable_fails_when_the_disabled_list_cant_be_cleared(monkeypatch, caplog):
    """A reinstall listed on disabled-extensions doesn't start, even when
    it is on enabled-extensions too: setup mustn't say it worked."""
    run, state = _fake_run(enable_rc=1, get_out=f"['{UUID}']", disabled_set_rc=1)
    state["disabled"] = f"['{UUID}']"
    monkeypatch.setattr(ge.subprocess, "run", _like_run(run))
    assert ge.enable_extension(UUID) is False
    assert "The key is not writable" in caplog.text


def test_forget_leaves_other_extensions_and_an_unreadable_list_alone(monkeypatch):
    run, state = _fake_run(enable_rc=0, get_out="@as []\n")
    state["disabled"] = "['a@x', 'b@y']"
    monkeypatch.setattr(ge.subprocess, "run", _like_run(run))
    ge.forget_extension(UUID)
    assert state["disabled"] == "['a@x', 'b@y']"        # nothing of ours: untouched

    def failing(argv, **k):
        if argv[:2] == ["gsettings", "set"]:
            raise AssertionError("must not write a list it couldn't read")
        return types.SimpleNamespace(returncode=1, stdout="", stderr="")
    monkeypatch.setattr(ge.subprocess, "run", _like_run(failing))
    ge.forget_extension(UUID)


def test_a_gsettings_that_cant_be_run_is_logged_not_raised(monkeypatch, caplog):
    """A gsettings without permission to run raised out of enable_extension."""
    def run(argv, **kwargs):
        raise PermissionError(13, "Permission denied", argv[0])
    monkeypatch.setattr(ge.subprocess, "run", _like_run(run))
    assert ge.enable_extension(UUID) is False
    assert "Could not read GNOME's enabled-extensions" in caplog.text


def test_a_gsettings_that_can_read_but_not_write_is_logged_not_raised(monkeypatch, caplog):
    def run(argv, **kwargs):
        if argv[:2] == ["gsettings", "set"]:
            raise PermissionError(13, "Permission denied", argv[0])
        return types.SimpleNamespace(returncode=0 if argv[0] == "gsettings" else 1,
                                     stdout="@as []", stderr="")
    monkeypatch.setattr(ge.subprocess, "run", _like_run(run))
    assert ge.enable_extension(UUID) is False
    assert "Could not change GNOME's enabled-extensions" in caplog.text


def test_enable_fails_when_the_disabled_list_cant_be_read(monkeypatch, caplog):
    """It may be on disabled-extensions, where GNOME won't start it: setup
    mustn't say it worked because enabled-extensions already holds it."""
    run, state = _fake_run(enable_rc=1, get_out=f"['{UUID}']")

    def unreadable_disabled_list(argv, **kwargs):
        if argv[:2] == ["gsettings", "get"] and argv[3] == "disabled-extensions":
            return types.SimpleNamespace(returncode=1, stdout="", stderr="dconf is busy")
        return run(argv, **kwargs)
    monkeypatch.setattr(ge.subprocess, "run", _like_run(unreadable_disabled_list))
    with caplog.at_level("INFO", logger="tuxtalk"):
        assert ge.enable_extension(UUID) is False
    assert "Could not read GNOME's disabled-extensions: dconf is busy" in caplog.text


def test_a_live_enable_that_worked_isnt_failed_by_an_unreadable_disabled_list(monkeypatch):
    """GNOME Shell's own enable takes it off disabled-extensions: a busy
    dconf then made the install say it failed with the extension running."""
    run, _ = _fake_run(enable_rc=0, get_out=f"['{UUID}']")

    def unreadable_disabled_list(argv, **kwargs):
        if argv[:2] == ["gsettings", "get"] and argv[3] == "disabled-extensions":
            return types.SimpleNamespace(returncode=1, stdout="", stderr="dconf is busy")
        return run(argv, **kwargs)
    monkeypatch.setattr(ge.subprocess, "run", _like_run(unreadable_disabled_list))
    assert ge.enable_extension(UUID) is True


def test_a_list_read_at_every_paste_is_logged_once_while_it_fails(monkeypatch, caplog):
    """On GNOME the list of extensions is read at every paste: a dconf that
    stays busy wrote the same line each time."""
    answer = types.SimpleNamespace(returncode=1, stdout="", stderr="dconf is busy")
    monkeypatch.setattr(ge.subprocess, "run", _like_run(lambda argv, **k: answer))
    with caplog.at_level("INFO", logger="tuxtalk"):
        for _ in range(3):
            assert ge.read_enabled_extensions(timeout=1) is None
        answer.returncode, answer.stdout = 0, "@as []"
        assert ge.read_enabled_extensions(timeout=1) == []
        answer.returncode = 1
        assert ge.read_enabled_extensions(timeout=1) is None
    assert caplog.text.count("Could not read GNOME's enabled-extensions: dconf is busy") == 2
    assert "GNOME's enabled-extensions can be read again" in caplog.text


def test_a_list_gsettings_prints_oddly_is_left_alone_and_logged(monkeypatch, caplog):
    def run(argv, **k):
        return types.SimpleNamespace(returncode=0, stdout="'not a list'\n", stderr="")
    monkeypatch.setattr(ge.subprocess, "run", _like_run(run))
    with caplog.at_level("INFO", logger="tuxtalk"):
        assert ge.read_enabled_extensions() is None
    assert "Could not make out GNOME's enabled-extensions" in caplog.text


def test_the_switch_for_all_extensions_reads_through_odd_bytes(monkeypatch, tmp_path):
    """A gsettings that also prints bytes that aren't UTF-8 (a warning in
    another encoding): they raised out of the look at the extension."""
    gsettings = tmp_path / "gsettings"
    gsettings.write_text("#!/bin/sh\nprintf 'true\\n'\nprintf 'Warnung: \\377' >&2\n")
    gsettings.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    assert ge.user_extensions_disabled() is True


def test_on_gnome_a_shell_that_wont_answer_is_logged_once(monkeypatch, caplog):
    """It reads as "the extension isn't there", the tray icon shows beside
    the extension's menu, and the log said nothing of why."""
    from gi.repository import Gio, GLib

    def no_bus(*a):
        raise GLib.Error("Timeout was reached")
    monkeypatch.setattr(Gio, "bus_get_sync", no_bus)
    monkeypatch.setattr(ge, "is_gnome", lambda: True)
    with caplog.at_level("INFO", logger=ge.logger.name):
        assert ge.extension_info(UUID) is None
        assert ge.extension_info(UUID) is None
    assert caplog.text.count("GNOME Shell didn't say how its extensions are") == 1
