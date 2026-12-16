"""The GNOME extension's Check for Updates: the app's own result window, and
the extension's Updates tab for an extension update, never both at once."""
import threading

import dbus.lowlevel
import pytest

from tuxtalk import dbus_service, update_checker
from tuxtalk.dbus_service import TuxTalkDBusService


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


def test_the_update_check_reads_the_extension_from_the_install_folder(tmp_path, monkeypatch):
    """The installed version is read from gnome_extensions' folder, the one
    the install and the uninstall use, not from a copy of its path."""
    from tuxtalk import extension_helper, gnome_extensions
    monkeypatch.setattr(gnome_extensions, "get_extension_dir", lambda: str(tmp_path))
    folder = tmp_path / extension_helper.EXTENSION_UUID
    folder.mkdir()
    (folder / "metadata.json").write_text('{"version": 7}')
    assert update_checker.get_extension_version() == 7
