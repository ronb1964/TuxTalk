"""The GNOME extension's Check for Updates: the app's own result window, and
the extension's Updates tab for an extension update, never both at once."""
import threading
import time

import dbus.lowlevel
import pytest

from tuxtalk.tray import dbus_service
from tuxtalk.install import update_checker
from tuxtalk.tray.dbus_service import TuxTalkDBusService


@pytest.mark.parametrize("app, extension, window", [
    (True, False, True),        # an app update: the window offers it
    (False, False, True),       # nothing new: the window says so
    (False, True, False),       # only the extension: its Updates tab, not "up to date"
    (True, True, True),
])
def test_the_result_window_comes_only_when_it_has_something_to_say(monkeypatch, app,
                                                                   extension, window):
    shown, signalled, done = [], [], threading.Event()
    s = TuxTalkDBusService.__new__(TuxTalkDBusService)          # no real bus
    s.app = type("App", (), {"show_update_result": lambda self, r: shown.append(r)})()
    monkeypatch.setattr(dbus_service.GLib, "idle_add",
                        lambda fn, *a: signalled.append(a) or done.set())
    monkeypatch.setattr(update_checker, "check_for_updates", lambda: {
        "success": True, "update_available": app, "extension_update": extension,
        "extension_current": 0, "extension_latest": 3})
    s.CheckForUpdates()                         # checks on a thread of its own
    assert done.wait(5)
    assert bool(shown) is window
    # Version 0 is a version: it reached the extension as 0, not as "unknown" (-1).
    assert signalled[0][4:6] == (0, 3)


def test_an_update_check_that_failed_offline_still_reaches_the_extension(monkeypatch):
    """No internet: the result has no latest version (None), which the
    signal's text field refused, so the extension was never told the check
    had ended."""
    signalled, done = [], threading.Event()
    s = TuxTalkDBusService.__new__(TuxTalkDBusService)          # no real bus
    s.app = None
    monkeypatch.setattr(dbus_service.GLib, "idle_add",
                        lambda fn, *a: signalled.append(a) or done.set())
    monkeypatch.setattr(update_checker, "fetch_latest_release", lambda: None)
    monkeypatch.setattr(update_checker, "_fetch_failure_message", lambda: "No internet")
    s.CheckForUpdates()
    assert done.wait(5)
    message = dbus.lowlevel.SignalMessage("/test", "test.Updates", "UpdateCheckComplete")
    message.append(*signalled[0], signature="bssbiibss")
    assert signalled[0][2] == "unknown" and signalled[0][-1] == "No internet"


def test_a_second_check_while_one_runs_starts_no_other(monkeypatch):
    """Each click fetched from GitHub again and opened its own result window."""
    checks, release = [], threading.Event()
    s = TuxTalkDBusService.__new__(TuxTalkDBusService)          # no real bus
    s.app = None

    def slow_check():
        checks.append(1)
        release.wait(5)
        return {"success": True}
    monkeypatch.setattr(update_checker, "check_for_updates", slow_check)
    finished = []
    monkeypatch.setattr(dbus_service.GLib, "idle_add", lambda fn, *a: finished.append(1))
    s.CheckForUpdates()
    s.CheckForUpdates()
    release.set()
    _wait_for(lambda: finished)
    assert checks == [1]
    _wait_for(lambda: not s._checking_updates.locked())
    s.CheckForUpdates()                         # the first one ended: a new check
    _wait_for(lambda: len(finished) == 2)
    assert checks == [1, 1]


def _wait_for(condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.01)


def test_the_update_check_reads_the_extension_from_the_install_folder(tmp_path, monkeypatch):
    """The installed version is read from gnome_extensions' folder, the one
    the install and the uninstall use, not from a copy of its path."""
    from tuxtalk.desktop import extension_helper, gnome_extensions
    monkeypatch.setattr(gnome_extensions, "get_extension_dir", lambda: str(tmp_path))
    folder = tmp_path / extension_helper.EXTENSION_UUID
    folder.mkdir()
    (folder / "metadata.json").write_text('{"version": 7}')
    assert update_checker.get_extension_version() == 7


@pytest.mark.parametrize("version", ['"7"', "7.5", "true", "4294967296", "-1", "null"])
def test_an_extension_version_that_isnt_a_whole_number_counts_as_unknown(
        tmp_path, monkeypatch, version):
    """A string in one metadata.json and a number in the other stopped the
    whole check when compared; too big a number, the D-Bus signal."""
    from tuxtalk.desktop import extension_helper, gnome_extensions
    monkeypatch.setattr(gnome_extensions, "get_extension_dir", lambda: str(tmp_path))
    folder = tmp_path / extension_helper.EXTENSION_UUID
    folder.mkdir()
    (folder / "metadata.json").write_text(f'{{"version": {version}}}')
    assert update_checker.get_extension_version() is None


def test_the_check_goes_on_when_the_releases_extension_version_is_a_string(monkeypatch):
    monkeypatch.setattr(update_checker, "get_extension_version", lambda: 7)
    monkeypatch.setattr(update_checker, "fetch_latest_release",
                        lambda: {"tag_name": "v9.9.9", "html_url": "https://example.invalid"})
    monkeypatch.setattr(update_checker.urllib.request, "urlopen",
                        lambda request, timeout: _Answer(b'{"version": "8"}'))
    result = update_checker.check_for_updates()
    assert result["success"] and result["update_available"]
    assert result["extension_latest"] is None and result["extension_update"] is False


class _Answer:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self.body
