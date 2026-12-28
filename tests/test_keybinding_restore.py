"""GNOME's Alt+F8 / Alt+F7 must always come back.

The hotkey-test dialog clears org.gnome.desktop.wm.keybindings begin-resize
and begin-move while it is open. gsettings keeps whatever is written across
reboots, so an exception, a crash, a kill or a logout before the restore would
leave the user's window keybindings disabled for good, with nothing pointing at
TuxTalk. The originals go to a backup file first, and the next start puts them
back if the restore never happened.
"""

import json

import pytest

from tuxtalk.shortcuts import gnome_keybindings as G


class FakeGsettings:
    """Stands in for the gsettings command line."""

    def __init__(self, values, fail_keys=()):
        self.values = dict(values)
        self.fail_keys = set(fail_keys)
        self.sets = []
        self.timeouts = []

    def run(self, cmd, **kwargs):
        if cmd[1] == "get":
            return self.get(cmd, **kwargs)
        _, action, schema, key, value = cmd
        assert action == "set" and schema == G.SCHEMA
        self.sets.append((key, value))
        self.timeouts.append(kwargs.get("timeout"))
        if key in self.fail_keys:
            raise OSError("transient")
        self.values[key] = value
        return type("R", (), {"returncode": 0})()

    def get(self, cmd, **kwargs):
        _, action, schema, key = cmd
        assert action == "get" and kwargs["errors"] == "strict"
        return type("R", (), {"returncode": 0, "stdout": self.values[key] + "\n"})()


@pytest.fixture
def wm_keys(monkeypatch, tmp_path):
    fake = FakeGsettings({"begin-resize": "['<Alt>F8']", "begin-move": "['<Alt>F7']"})
    monkeypatch.setattr(G.subprocess, "run", fake.run)
    monkeypatch.setattr(G, "_backup_path", lambda: str(tmp_path / G.BACKUP_NAME))
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    fake.backup = tmp_path / G.BACKUP_NAME
    return fake


def test_the_originals_are_saved_before_they_are_cleared(wm_keys):
    saved = G.disable_for_hotkey_test()
    assert saved == {"begin-resize": "['<Alt>F8']", "begin-move": "['<Alt>F7']"}
    assert json.loads(wm_keys.backup.read_text()) == saved
    assert wm_keys.values == {"begin-resize": "[]", "begin-move": "[]"}


def test_restore_puts_both_back_and_removes_the_backup(wm_keys):
    saved = G.disable_for_hotkey_test()
    G.restore(saved)
    assert wm_keys.values == {"begin-resize": "['<Alt>F8']", "begin-move": "['<Alt>F7']"}
    assert not wm_keys.backup.exists()


def test_clearing_and_restoring_waits_at_most_five_seconds_a_key(wm_keys):
    """The hotkey test window waits on these: a gsettings that hangs holds
    it five seconds a key, not the ten an extension list may take."""
    G.restore(G.disable_for_hotkey_test())
    assert wm_keys.timeouts == [5] * 4


def test_a_killed_test_is_repaired_at_the_next_start(wm_keys):
    G.disable_for_hotkey_test()          # ...and the process dies here
    G.restore_left_over()
    assert wm_keys.values == {"begin-resize": "['<Alt>F8']", "begin-move": "['<Alt>F7']"}
    assert not wm_keys.backup.exists()


def test_a_second_test_after_a_crash_keeps_the_real_values(wm_keys):
    """Reading the bindings again would only find the cleared ones."""
    G.disable_for_hotkey_test()          # crash, then onboarding runs again
    saved = G.disable_for_hotkey_test()
    assert saved["begin-resize"] == "['<Alt>F8']"


def test_a_restore_that_failed_again_keeps_the_real_values(wm_keys):
    """A left-over backup that can't be put back yet: reading the bindings
    then finds them cleared, and saving that over the backup lost Alt+F8 and
    Alt+F7 for good. The test leaves them alone instead."""
    G.disable_for_hotkey_test()          # a test that never gave them back
    wm_keys.fail_keys = {"begin-move"}   # and the next restore fails
    assert G.disable_for_hotkey_test() is None
    assert json.loads(wm_keys.backup.read_text()) == {
        "begin-resize": "['<Alt>F8']", "begin-move": "['<Alt>F7']"}
    wm_keys.fail_keys = set()
    assert G.restore_left_over()
    assert wm_keys.values == {"begin-resize": "['<Alt>F8']", "begin-move": "['<Alt>F7']"}


def test_restore_still_tries_the_second_binding_if_the_first_fails(wm_keys):
    saved = G.disable_for_hotkey_test()
    wm_keys.fail_keys = {"begin-resize"}
    G.restore(saved)                 # must not raise
    assert wm_keys.values["begin-move"] == "['<Alt>F7']"
    assert wm_keys.backup.exists()   # retried at the next start


def test_restore_skips_values_that_were_never_captured(wm_keys):
    G.restore(None)
    assert wm_keys.sets == []


def test_other_desktops_are_left_alone(wm_keys, monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    monkeypatch.setenv("DESKTOP_SESSION", "plasma")
    assert G.disable_for_hotkey_test() is None
    assert wm_keys.sets == [] and not wm_keys.backup.exists()


@pytest.mark.parametrize("damaged", ['["oops"]', '{"begin-resize": 5}', "{}",
                                     '{"begin-resize": "a\\u0000b", "begin-move": "[]"}'])
def test_a_damaged_backup_is_kept_and_nothing_more_is_cleared(wm_keys, damaged):
    """A backup that can't give both real bindings back counted as restored
    and was deleted, so the next test saved the cleared values over them."""
    wm_keys.backup.write_text(damaged)
    assert G.restore_left_over() is False
    assert wm_keys.backup.read_text() == damaged
    assert G.disable_for_hotkey_test() is None
    assert ("begin-resize", "[]") not in wm_keys.sets


def test_a_damaged_backup_still_puts_back_the_binding_it_has(wm_keys):
    wm_keys.backup.write_text('{"begin-resize": "[\'<Alt>F8\']", "begin-move": 7}')
    wm_keys.values["begin-resize"] = "[]"
    assert G.restore_left_over() is False
    assert wm_keys.values["begin-resize"] == "['<Alt>F8']" and wm_keys.backup.exists()


@pytest.mark.parametrize("desktop, session", [("Budgie:GNOME", "budgie-desktop"),
                                              ("GNOME-Flashback:GNOME", "gnome-flashback"),
                                              ("", "gnome")])
def test_desktops_whose_window_manager_reads_gnomes_keys_are_cleared_too(
        wm_keys, monkeypatch, desktop, session):
    """Budgie's and Flashback's window managers act on Alt+F8 as GNOME's
    does; a GNOME session named only by DESKTOP_SESSION is GNOME too."""
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)
    monkeypatch.setenv("DESKTOP_SESSION", session)
    assert G.disable_for_hotkey_test() is not None
    assert wm_keys.values == {"begin-resize": "[]", "begin-move": "[]"}


def test_a_binding_gnome_wouldnt_clear_is_logged_as_still_set(wm_keys, monkeypatch):
    said = []
    monkeypatch.setattr(G.logger, "info", said.append)
    wm_keys.fail_keys = {"begin-move"}
    G.disable_for_hotkey_test()
    assert said[-1] == "Cleared GNOME's begin-resize keybindings for the hotkey test"


def test_nothing_is_cleared_when_the_backup_cannot_be_written(wm_keys, monkeypatch, tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("")
    monkeypatch.setattr(G, "_backup_path", lambda: str(blocker / G.BACKUP_NAME))
    assert G.disable_for_hotkey_test() is None
    assert wm_keys.sets == []


def test_the_hotkey_test_gives_the_keys_back_after_an_error(monkeypatch):
    """GNOME's Alt+F8 and Alt+F7 are cleared while the first-run hotkey test
    is open; an error in the test must still put them back, or they stay dead
    after a reboot (gsettings persists)."""
    import types
    from tuxtalk import config, service_launcher
    from tuxtalk.hotkeys import hotkey_test_dialog as hkd
    restored = []
    monkeypatch.setattr(config, "load_config", config.Settings)
    monkeypatch.setattr(G, "disable_for_hotkey_test", lambda: {"saved": "Alt+F8"})
    monkeypatch.setattr(G, "restore", restored.append)
    monkeypatch.setattr(service_launcher, "stop_dictation_service", lambda **k: None)
    monkeypatch.setattr(service_launcher, "find_service_pids", lambda: [])
    monkeypatch.setattr(hkd, "time", types.SimpleNamespace(sleep=lambda s: None))

    def broken(*a):
        raise OSError("keyboard went away")
    monkeypatch.setattr(hkd, "open_new_keyboards", broken)
    with pytest.raises(OSError):
        hkd.show_hotkey_test_dialog()
    assert restored == [{"saved": "Alt+F8"}]


def test_the_tray_repairs_left_over_bindings_at_start(tray_main):
    assert "restores GNOME keybindings" in tray_main()


def test_the_backup_is_written_whole_or_not_at_all(wm_keys, monkeypatch):
    """Cut off halfway (a full disk), a backup that can't be read back kept
    every later hotkey test from clearing the bindings."""
    def full_disk(*args, **kwargs):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr("tuxtalk.config.write_text_atomic", full_disk)
    assert G.disable_for_hotkey_test() is None
    assert not wm_keys.backup.exists()
    assert wm_keys.values == {"begin-resize": "['<Alt>F8']", "begin-move": "['<Alt>F7']"}


def test_a_key_gnome_refuses_is_logged_with_its_reason(monkeypatch):
    said = []
    monkeypatch.setattr(G.gsettings.logger, "warning", said.append)
    monkeypatch.setattr(G.subprocess, "run", lambda cmd, **k: type(
        "R", (), {"returncode": 1, "stderr": "No such key “begin-resize”\n"})())
    assert G.gsettings.set_value(G.SCHEMA, "begin-resize", "[]") is False
    assert said == ["GNOME didn't take begin-resize: No such key “begin-resize”"]


def test_bindings_that_cant_be_read_as_text_are_left_alone(monkeypatch, tmp_path):
    """gsettings' answer is read as text and written back later: one that
    can't be decoded isn't cleared, since it couldn't be put back."""
    from shell_stubs import stub
    log = tmp_path / "gsettings.log"
    stub(tmp_path, "gsettings", f'echo "$1" >> {log}\n'
                                r"""[ "$1" = get ] && printf "['<Alt>F\377']\n"; exit 0""")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    monkeypatch.setattr(G, "_backup_path", lambda: str(tmp_path / G.BACKUP_NAME))
    assert G.disable_for_hotkey_test() is None
    assert "set" not in log.read_text().split()


def test_a_refusal_in_another_encoding_still_puts_the_other_binding_back(monkeypatch, tmp_path):
    """restore() never raises and tries every key: gsettings complaining
    about one in bytes that aren't UTF-8 mustn't skip the other."""
    from shell_stubs import stub
    log = tmp_path / "gsettings.log"
    stub(tmp_path, "gsettings", f'echo "$3" >> {log}\n'
                                r"""[ "$3" = begin-resize ] && { printf 'refus\351\n' >&2; exit 1; }
exit 0""")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(G, "_backup_path", lambda: str(tmp_path / G.BACKUP_NAME))
    assert G.restore({"begin-resize": "['<Alt>F8']", "begin-move": "['<Alt>F7']"}) is False
    assert log.read_text().split() == ["begin-resize", "begin-move"]
