"""Installing an update and restarting into it.

Installing only installs, and one restart path in the tray stops the service,
quits and starts the new copy; Preferences asks the tray over D-Bus. Finishing
with os.execv on the new AppImage fails both ways:
- from Preferences (its own process), the new tray finds the old one still
  holding the single-instance lock and exits, so nothing restarts;
- from the tray, the tray restarts but keeps the old dictation service.

The first-run copy into ~/AppImages goes through a staging file: writing
straight onto the file the launcher and autostart point at would leave a
truncated AppImage there after a quit or reboot mid-copy.
"""
import io
import os
import pathlib
import shutil
import subprocess
import time
import types

import pytest

from stand_ins import progress_in_place
from tuxtalk import __version__
from tuxtalk.install import desktop_launcher
from tuxtalk.install import installation, update_install
from tuxtalk.tray import startup_notices

# What a checked AppImage download hands on, for tests that skip the download.
APPIMAGE_DOWNLOAD = update_install.Downloaded("/updates/TuxTalk.AppImage", "a" * 64, 7)


@pytest.fixture(autouse=True)
def _never_exec(monkeypatch):
    """Every install and restart here, from the tray, Preferences or D-Bus,
    fails the test if it ends in os.execv (the module docstring says why)."""
    monkeypatch.setattr(os, "execv", lambda *a: pytest.fail("must not exec"))


@pytest.fixture
def appimages(tmp_path, monkeypatch):
    """Point ~/AppImages, and the lock copies into it take turns on, at a temp folder."""
    monkeypatch.setattr("tuxtalk.single_instance.runtime_dir", lambda: str(tmp_path))
    folder = tmp_path / "AppImages"
    monkeypatch.setattr(installation, "APPIMAGE_DIR", str(folder))
    monkeypatch.setattr(installation, "APPIMAGE_PATH", str(folder / "TuxTalk.AppImage"))
    return folder


def _download(tmp_path, data=b"new version"):
    """An AppImage update as download_update hands it on, checked."""
    updates = tmp_path / "updates"
    updates.mkdir()
    path = updates / "TuxTalk-v9.9.9-x86_64.AppImage"
    path.write_bytes(data)
    return _checked(path)


# ---- installing ---------------------------------------------------------

def test_an_update_waits_for_the_first_run_copy_to_finish(tmp_path, appimages, monkeypatch):
    """The first-run copy (the version first run started from) finished after
    the update had gone in and replaced it: the restart started the old
    version again."""
    import shutil
    import threading
    copying, may_finish = threading.Event(), threading.Event()
    real_copy = shutil.copy2

    def slow_first_copy(src, dst, **kw):
        if "first-run" in str(src):
            copying.set()
            assert may_finish.wait(10)
        return real_copy(src, dst, **kw)
    monkeypatch.setattr(shutil, "copy2", slow_first_copy)
    first = tmp_path / "first-run.AppImage"
    first.write_bytes(b"old version")
    dest = str(appimages / "TuxTalk.AppImage")
    copy = threading.Thread(target=update_install._install_appimage_file, args=(str(first), dest))
    copy.start()
    assert copying.wait(10)
    update = threading.Thread(target=update_install._install_appimage_file,
                              args=(_download(tmp_path).path, dest))
    update.start()
    update.join(0.5)
    assert update.is_alive()                # waits its turn
    may_finish.set()
    for t in (copy, update):
        t.join(10)
    assert (appimages / "TuxTalk.AppImage").read_bytes() == b"new version"


def test_install_puts_the_update_in_place_without_restarting(tmp_path, appimages):
    dest = appimages / "TuxTalk.AppImage"
    appimages.mkdir()
    dest.write_bytes(b"old version")

    downloaded = _download(tmp_path)
    other = tmp_path / "updates" / "TuxTalk-v9.9.9-x86_64.AppImage.part"
    other.write_bytes(b"the other window's download, still going")

    ok, _ = update_install.install_appimage_update(downloaded)

    assert ok
    assert dest.read_bytes() == b"new version"
    assert os.access(dest, os.X_OK)
    assert (appimages / ".tuxtalk_just_updated").exists()
    assert sorted(p.name for p in appimages.iterdir()) == [
        ".TuxTalk.AppImage.previous", ".tuxtalk_just_updated", "TuxTalk.AppImage"]
    assert not os.path.exists(downloaded.path), "the download was left behind"
    assert other.exists(), "a download going on in the same folder was deleted"


def test_a_failed_copy_keeps_the_working_appimage(tmp_path, appimages, monkeypatch):
    dest = appimages / "TuxTalk.AppImage"
    appimages.mkdir()
    dest.write_bytes(b"old version")

    def half_copy(src, dst):
        pathlib.Path(dst).write_bytes(b"new ver")
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(shutil, "copy2", half_copy)

    ok, message = update_install.install_appimage_update(_download(tmp_path))

    assert not ok and "space" in message
    assert dest.read_bytes() == b"old version"
    assert [p.name for p in appimages.iterdir()] == ["TuxTalk.AppImage"], \
        "a partial copy was left in ~/AppImages"


def test_a_copy_cut_off_by_a_kill_is_swept_next_time(tmp_path, appimages):
    """A kill or reboot mid-copy skips the cleanup, and each staging name is
    random, so the next install removes old leftovers itself."""
    appimages.mkdir()
    stale = appimages / ".TuxTalk.AppImage.k1ll3d.part"
    stale.write_bytes(b"half a copy")
    hours_ago = os.path.getmtime(stale) - 3600
    os.utime(stale, (hours_ago, hours_ago))
    in_progress = appimages / ".TuxTalk.AppImage.busy01.part"
    in_progress.write_bytes(b"another copy still running")

    ok, _ = update_install.install_appimage_update(_download(tmp_path))

    assert ok
    assert not stale.exists()
    assert in_progress.exists(), "a copy still being written was deleted"


def test_an_appimage_swapped_after_its_check_never_goes_in(tmp_path, appimages):
    """The download is checked against the release's SHA256, then copied
    into ~/AppImages a moment later: a file put in its place meanwhile
    would have gone in unchecked."""
    dest = appimages / "TuxTalk.AppImage"
    appimages.mkdir()
    dest.write_bytes(b"old version")
    download = _download(tmp_path)
    pathlib.Path(download.path).write_bytes(b"something else")

    ok, message = update_install.install_appimage_update(download)

    assert not ok and "changed after TuxTalk checked it" in message
    assert dest.read_bytes() == b"old version"
    assert [p.name for p in appimages.iterdir()] == ["TuxTalk.AppImage"]


def test_install_refuses_when_the_disk_is_too_full(tmp_path, appimages, monkeypatch):
    monkeypatch.setattr("tuxtalk.download_utils.free_space_bytes", lambda p: 1024)
    ok, message = update_install.install_appimage_update(_download(tmp_path))
    assert not ok and "disk space" in message


# ---- first-run copy -----------------------------------------------------

def test_first_run_copy_is_atomic(tmp_path, appimages, monkeypatch):
    running = tmp_path / "Downloads" / "TuxTalk-v9.9.9-x86_64.AppImage"
    running.parent.mkdir()
    running.write_bytes(b"x" * 1000)
    monkeypatch.setenv("APPIMAGE", str(running))
    monkeypatch.setenv("APPDIR", os.path.dirname(installation.__file__))

    def half_copy(src, dst):
        pathlib.Path(dst).write_bytes(b"x" * 10)
        raise OSError("interrupted")
    monkeypatch.setattr(shutil, "copy2", half_copy)

    ok, _ = update_install.copy_appimage_to_standard_location()

    assert not ok
    assert list(appimages.iterdir()) == [], \
        "a truncated AppImage was left where the launcher points"


def test_first_run_copy_succeeds(tmp_path, appimages, monkeypatch):
    running = tmp_path / "TuxTalk-v9.9.9-x86_64.AppImage"
    running.write_bytes(b"x" * 1000)
    monkeypatch.setenv("APPIMAGE", str(running))
    monkeypatch.setenv("APPDIR", os.path.dirname(installation.__file__))

    ok, _ = update_install.copy_appimage_to_standard_location()

    dest = appimages / "TuxTalk.AppImage"
    assert ok and dest.read_bytes() == b"x" * 1000 and os.access(dest, os.X_OK)


def test_restart_now_waits_for_the_first_run_copy(monkeypatch):
    """Restart Now reboots only once the copy into ~/AppImages has finished,
    and waits through GLib timeouts instead of freezing the window."""
    import threading
    from tuxtalk.install import appimage_copy
    release = threading.Event()
    thread = threading.Thread(target=lambda: release.wait(5))
    thread.start()
    monkeypatch.setattr(appimage_copy, "_thread", thread)
    polls = []
    monkeypatch.setattr(appimage_copy.GLib, "timeout_add", lambda ms, fn: polls.append(fn))
    rebooted = []

    appimage_copy.after(lambda: rebooted.append(True), lambda: rebooted.append(False))
    assert rebooted == [] and len(polls) == 1
    assert polls[0]() is True              # still copying: keep waiting
    release.set()
    thread.join(5)
    assert polls[0]() is False
    assert rebooted == [True]


def test_restart_now_goes_straight_on_without_a_copy(monkeypatch):
    from tuxtalk.install import appimage_copy
    monkeypatch.setattr(appimage_copy, "_thread", None)
    rebooted = []
    appimage_copy.after(lambda: rebooted.append(True), lambda: rebooted.append(False))
    assert rebooted == [True]


def test_a_copy_still_going_after_the_wait_doesnt_reboot(monkeypatch):
    """A very slow disk: after two minutes it rebooted anyway, and the menu
    launcher pointed at a half-copied AppImage."""
    import threading
    from tuxtalk.install import appimage_copy
    release = threading.Event()
    thread = threading.Thread(target=lambda: release.wait(5))
    thread.start()
    monkeypatch.setattr(appimage_copy, "_thread", thread)
    polls, outcome = [], []
    monkeypatch.setattr(appimage_copy.GLib, "timeout_add", lambda ms, fn: polls.append(fn))
    appimage_copy.after(lambda: outcome.append("reboot"), lambda: outcome.append("told"),
                            timeout=0)
    assert polls[0]() is False and outcome == ["told"]
    release.set()
    thread.join(5)


def test_a_failed_copy_repoints_the_launchers_before_the_copy_counts_as_done(monkeypatch):
    """The repair went to GTK's queue and the copy's thread ended: Restart
    computer now saw it done and could reboot first, and the launchers
    pointed at an AppImage that wasn't there."""
    from tuxtalk.install import appimage_copy, update_install
    repaired = []
    monkeypatch.setattr(update_install, "copy_appimage_to_standard_location",
                        lambda: (False, "No space left on device"))
    monkeypatch.setattr(desktop_launcher, "point_at_running_appimage", repaired.append)
    monkeypatch.setattr(appimage_copy, "_thread", None)
    appimage_copy.start("/home/u/Downloads/TuxTalk.AppImage")
    appimage_copy._thread.join(5)
    assert not appimage_copy.copying()
    assert repaired == ["/home/u/Downloads/TuxTalk.AppImage"]

def test_first_run_copy_thread_is_not_a_daemon(first_run):
    """Quitting TuxTalk waits for the copy into ~/AppImages instead of
    cutting it off, and Restart computer now waits for it (below)."""
    from tuxtalk.install import appimage_copy
    copies = [step[1] for step in first_run() if step[0] == "copies the AppImage"]
    assert len(copies) == 1 and copies[0].daemon is False
    assert appimage_copy._thread is copies[0]


def test_first_run_writes_start_at_login_before_the_copy_begins(first_run):
    """A copy that failed at once (no room) pointed start-at-login back at
    the running AppImage, and first run, writing it afterwards, pointed it
    at the copy that never arrived."""
    steps = [step if isinstance(step, str) else step[0] for step in first_run()]
    assert steps.index("starts at login") < steps.index("copies the AppImage")

def test_the_restart_button_waits_for_the_first_run_copy(monkeypatch):
    """Setup Complete's Restart computer now goes through the wait above."""
    from gi.repository import Gtk
    from gtk_text import find
    from tuxtalk.install import appimage_copy
    from tuxtalk.first_run import marker as first_run_marker
    from tuxtalk.first_run import setup_complete_dialog
    copying = types.SimpleNamespace(alive=True)
    copying.is_alive = lambda: copying.alive
    monkeypatch.setattr(appimage_copy, "_thread", copying)
    monkeypatch.setattr(first_run_marker, "mark_first_run_complete", lambda: None)
    rebooted, polls = [], []
    monkeypatch.setattr(appimage_copy, "reboot_system", lambda: rebooted.append(True) or True)
    monkeypatch.setattr(appimage_copy.GLib, "timeout_add", lambda ms, fn, *a: polls.append(fn))

    def run(dialog):
        if not isinstance(dialog, Gtk.MessageDialog):       # Setup Complete itself
            find(dialog, Gtk.Button, "Restart computer now").clicked()
        return Gtk.ResponseType.OK                          # and "Restart now?"
    monkeypatch.setattr(Gtk.Dialog, "run", run)
    setup_complete_dialog.show_setup_complete_dialog(needs_restart=True)
    assert rebooted == []
    copying.alive = False
    while polls and polls[0]():
        pass
    assert rebooted == [True]


def test_a_failed_copy_points_login_and_the_menu_back_at_the_running_appimage(
        monkeypatch, tmp_path):
    """A full disk stopped the first-run copy into ~/AppImages: the menu's
    launcher still started that file, and opened nothing."""
    from types import SimpleNamespace
    from tuxtalk.install import autostart
    from tuxtalk import config
    calls = []
    # The setting says off (its save failed after the file was written):
    # the file is what starts TuxTalk at login.
    monkeypatch.setattr(config, "load_config", lambda: SimpleNamespace(launch_at_login=False))
    entry = tmp_path / "autostart" / "tuxtalk.desktop"
    entry.parent.mkdir()
    entry.write_text("[Desktop Entry]\nType=Application\nExec=/gone/TuxTalk.AppImage\n")
    monkeypatch.setattr(autostart, "_autostart_desktop_path", lambda: str(entry))
    monkeypatch.setattr(autostart, "set_autostart",
                        lambda enable, prefer_installed_appimage=False, command=None:
                        calls.append(command) or True)
    monkeypatch.setattr(desktop_launcher, "DESKTOP_FILE_PATH",
                        str(tmp_path / "apps" / "tuxtalk.desktop"))
    monkeypatch.setattr(desktop_launcher, "install_app_icon", lambda: "tuxtalk")
    monkeypatch.setattr(desktop_launcher.menu_cache, "refresh_menu_cache", lambda: None)
    running = str(tmp_path / "Downloads" / "TuxTalk-v0.19.0-x86_64.AppImage")
    desktop_launcher.point_at_running_appimage(running)
    assert calls == [running]           # by name: the installed copy may be an older one
    assert f"Exec={running}\n" in (tmp_path / "apps" / "tuxtalk.desktop").read_text()


def test_a_launcher_for_a_path_with_a_space_still_opens(monkeypatch, tmp_path):
    """A second download is "TuxTalk (1).AppImage": the menu entry and its
    right-click shortcuts were cut at the space and opened nothing."""
    monkeypatch.setattr(desktop_launcher, "DESKTOP_FILE_PATH",
                        str(tmp_path / "apps" / "tuxtalk.desktop"))
    monkeypatch.setattr(desktop_launcher, "install_app_icon", lambda: "tuxtalk")
    monkeypatch.setattr(desktop_launcher.menu_cache, "refresh_menu_cache", lambda: None)
    running = str(tmp_path / "Downloads" / "TuxTalk (1).AppImage")
    assert desktop_launcher.create_desktop_launcher(running)[0]
    lines = (tmp_path / "apps" / "tuxtalk.desktop").read_text().splitlines()
    execs = [line for line in lines if line.startswith("Exec=")]
    assert execs and all(line.startswith(f'Exec="{running}"') for line in execs)


def _repoint_fixture(monkeypatch, tmp_path, entry_text):
    """point_at_running_appimage with a real start-at-login file; its path."""
    from tuxtalk.install import autostart
    entry = tmp_path / "autostart" / "tuxtalk.desktop"
    entry.parent.mkdir()
    entry.write_text(entry_text)
    monkeypatch.setattr(autostart, "_autostart_desktop_path", lambda: str(entry))
    monkeypatch.setattr(desktop_launcher, "create_desktop_launcher", lambda running: (True, ""))
    return entry


def test_a_failed_copy_leaves_start_at_login_off_when_it_was_turned_off(monkeypatch, tmp_path):
    """Turned off in Preferences while the first-run copy ran, then the
    copy failed: the repair saw the file and turned it on again."""
    stub = "[Desktop Entry]\nType=Application\nName=TuxTalk\nHidden=true\n"
    entry = _repoint_fixture(monkeypatch, tmp_path, stub)
    desktop_launcher.point_at_running_appimage(str(tmp_path / "TuxTalk-v0.19.0-x86_64.AppImage"))
    assert entry.read_text() == stub


def test_a_repair_that_could_not_write_says_so(monkeypatch, tmp_path, caplog):
    from tuxtalk.install import autostart
    _repoint_fixture(monkeypatch, tmp_path, "[Desktop Entry]\nExec=/gone/TuxTalk.AppImage\n")
    monkeypatch.setattr(autostart, "set_autostart", lambda *a, **k: False)
    caplog.set_level("INFO")
    desktop_launcher.point_at_running_appimage(str(tmp_path / "TuxTalk-v0.19.0-x86_64.AppImage"))
    assert "Could not repoint launch at login" in caplog.text
    assert "Launch at login points at" not in caplog.text


# ---- restarting ---------------------------------------------------------

def test_the_new_copy_starts_only_once_the_old_tray_has_gone(tmp_path):
    """The old tray waits for its service to finish typing (up to 40 s); the
    script started the new copy after 10 s regardless, which found the old
    lock, exited, and left nothing running. Run for real, against a stand-in
    old tray that stays until the test lets it go, with a sleep that only
    counts: 25 half-second waits are 12.5 s of the script's own time."""
    stubs = tmp_path / "bin"
    stubs.mkdir()
    waits = tmp_path / "waits"
    (stubs / "sleep").write_text(f"#!/bin/sh\necho >> {waits}\n")
    (stubs / "sleep").chmod(0o755)
    marker = tmp_path / "new-copy-started"
    old = subprocess.Popen(["/bin/sleep", "60"])
    script = subprocess.Popen(
        ["/bin/sh", "-c", update_install.handover_script(old.pid, f"touch {marker}")],
        env={**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}"})
    try:
        deadline = time.monotonic() + 10
        while (not waits.exists() or len(waits.read_text()) < 25) \
                and script.poll() is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert len(waits.read_text()) >= 25     # still waiting for the old tray
        assert script.poll() is None and not marker.exists()
        old.kill()
        old.wait()
        assert script.wait(timeout=5) == 0 and marker.exists()
    finally:
        for proc in (old, script):
            proc.kill()
            proc.wait()


def test_restart_starts_the_appimage_after_this_process_exits(tmp_path, monkeypatch):
    appimage = tmp_path / "TuxTalk.AppImage"
    appimage.write_bytes(b"")
    appimage.chmod(0o755)
    started = []
    monkeypatch.setattr(subprocess, "Popen", lambda args, **k: started.append((args, k)))

    ok, _ = update_install.restart_via_launcher(str(appimage))

    assert ok
    args, kwargs = started[0]
    script = args[-1]
    assert f"kill -0 {os.getpid()}" in script
    assert script.endswith(f"exec {appimage}")
    assert kwargs["start_new_session"] is True


def _updated(tmp_path, appimages, new):
    """~/AppImages after an update from a version that says "old started" to
    the shell script *new*, with the real restart run: what each said. *new*
    gets {said} to say it in and {kept}, the version before it."""
    said = tmp_path / "said"
    kept = f'"{appimages}/.TuxTalk.AppImage.previous"'
    appimages.mkdir()
    dest = appimages / "TuxTalk.AppImage"
    dest.write_text(f"#!/bin/sh\necho old started >> {said}\n")
    dest.chmod(0o755)
    download = _download(tmp_path, f"#!/bin/sh\n{new.format(said=said, kept=kept)}\n".encode())
    assert update_install.install_appimage_update(download)[0]
    gone = subprocess.Popen(["/bin/true"])
    gone.wait()                             # the old tray has quit
    subprocess.run(["/bin/sh", "-c", update_install.handover_script(
        gone.pid, str(dest), update_install.previous_appimage())], timeout=20)
    return said.read_text().splitlines()


def test_an_update_that_doesnt_start_goes_back_to_the_version_before(tmp_path, appimages):
    """An AppImage built against a newer system ended before its tray came
    up, and with the old file replaced no TuxTalk was left to start."""
    assert _updated(tmp_path, appimages, "echo new failed >> {said}; exit 127") == [
        "new failed", "old started"]
    assert "old started" in (appimages / "TuxTalk.AppImage").read_text()
    assert not os.path.exists(update_install.previous_appimage())
    assert update_install.check_just_updated() == __version__       # what the notice goes by


def test_an_update_that_came_up_stays_when_it_quits(tmp_path, appimages):
    """Quit a day later, or crashed: the version before was let go once the
    new tray was up, and nothing starts by itself."""
    assert _updated(tmp_path, appimages, "echo new started >> {said}; rm {kept}; exit 1") == [
        "new started"]
    assert "new started" in (appimages / "TuxTalk.AppImage").read_text()


def test_a_later_update_isnt_undone_when_the_version_running_crashes(tmp_path, appimages):
    """The shell waits as long as TuxTalk runs. The next update had gone in
    under it, keeping the version that ran, which then ended with an error:
    that one was put back over the newer."""
    newest = "echo '#!/bin/sh' > newest; mv newest"
    assert _updated(tmp_path, appimages, "echo ran >> {said}; rm {kept}; ln \"$0\" {kept}; "
                    + newest + " \"$0\"; exit 1") == ["ran"]
    assert (appimages / "TuxTalk.AppImage").read_text() == "#!/bin/sh\n"


def test_opened_by_hand_during_the_restart_the_update_stays(tmp_path, appimages):
    """The new version opened from the menu while the old one still quit was
    first. The restart's own start found it running and ended, before the
    other had let the version before it go."""
    assert _updated(tmp_path, appimages, "echo already running >> {said}; exit 0") == [
        "already running"]
    assert "already running" in (appimages / "TuxTalk.AppImage").read_text()


def test_the_version_that_last_came_up_is_the_one_kept(tmp_path, appimages):
    """Two updates with no start between them: the first was never seen to
    work, so it mustn't be what TuxTalk goes back to."""
    appimages.mkdir()
    (appimages / "TuxTalk.AppImage").write_bytes(b"worked")
    kept = pathlib.Path(update_install.previous_appimage())
    for data in (b"never started", b"the newest"):
        assert update_install.install_appimage_update(_download(tmp_path, data))[0]
        shutil.rmtree(tmp_path / "updates")
        assert kept.read_bytes() == b"worked"
    update_install.drop_previous_appimage()
    assert not kept.exists()
    update_install.drop_previous_appimage()     # most starts have none


def test_a_disk_without_second_names_still_takes_the_update(tmp_path, appimages, monkeypatch):
    def refused(src, dst):
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(os, "link", refused)
    appimages.mkdir()
    (appimages / "TuxTalk.AppImage").write_bytes(b"old version")
    assert update_install.install_appimage_update(_download(tmp_path))[0]
    assert (appimages / "TuxTalk.AppImage").read_bytes() == b"new version"


def test_going_back_is_said_and_leaves_the_keyboard_alone(monkeypatch, message_boxes, appimages):
    """It comes up right after a restart, maybe one nobody was waiting for."""
    monkeypatch.setattr(startup_notices.whats_new, "show_once",
                        lambda: pytest.fail("there's nothing new"))
    appimages.mkdir()
    (appimages / ".tuxtalk_just_updated").write_text(__version__)
    startup_notices._show_update_complete_once()
    (box,) = message_boxes.shown
    assert box.title == "The update didn't start" and __version__ in box.text
    assert not box.takes_focus


def test_restart_refuses_a_missing_appimage(tmp_path):
    ok, _ = update_install.restart_via_launcher(str(tmp_path / "gone.AppImage"))
    assert not ok


class FakeTray:
    """The tray's own restart_app on a tray with no menu or window, counting
    the quit_app calls it makes."""

    def __init__(self):
        self.quit = 0
        self._quitting = False

    def restart_app(self):
        from tuxtalk.tray import tray
        return tray.DictationTray.restart_app(self)

    def quit_app(self, _):
        self.quit += 1


def test_tray_restart_hands_off_to_the_new_appimage(monkeypatch):
    targets = []
    monkeypatch.setattr(installation, "get_install_type", lambda: "appimage")
    monkeypatch.setattr(update_install, "restart_via_launcher",
                        lambda target=None: targets.append(target) or (True, "restarting"))
    tray = FakeTray()

    assert tray.restart_app() is False  # safe to schedule with GLib.idle_add
    assert targets == [installation.APPIMAGE_PATH]
    assert tray.quit == 1, "quit_app is what stops the old dictation service"


def test_tray_restart_uses_the_package_launcher(monkeypatch):
    targets = []
    monkeypatch.setattr(installation, "get_install_type", lambda: "rpm")
    monkeypatch.setattr(update_install, "restart_via_launcher",
                        lambda target=None: targets.append(target) or (True, "restarting"))
    FakeTray().restart_app()
    assert targets == [None]


def test_tray_keeps_running_when_it_cannot_restart(monkeypatch, message_boxes):
    monkeypatch.setattr(installation, "get_install_type", lambda: "appimage")
    monkeypatch.setattr(update_install, "restart_via_launcher",
                        lambda target=None: (False, "nope"))
    tray = FakeTray()

    tray.restart_app()

    assert tray.quit == 0
    assert [box.title for box in message_boxes.shown] == ["Update installed"], \
        "the user was not told to reopen TuxTalk"


@pytest.fixture
def idle_queue(monkeypatch):
    """GLib.idle_add callbacks from an update's download thread, run on this
    thread by run_until(), as the main loop would."""
    import queue
    from gi.repository import GLib
    waiting = queue.Queue()
    monkeypatch.setattr(GLib, "idle_add", lambda fn, *args: waiting.put((fn, args)))

    def run_until(done):
        while not done():
            fn, args = waiting.get(timeout=5)
            fn(*args)
    return run_until


@pytest.mark.parametrize("installed", [True, False])
def test_tray_download_install_restarts_through_restart_app(monkeypatch, idle_queue, installed):
    """The install (a copy of the whole AppImage) runs off the GTK thread:
    on it, the update's window and the tray menu froze. Not a daemon thread:
    a Quit's fallback exit waits for it."""
    import threading
    from gi.repository import Gtk
    from tuxtalk.tray import tray
    steps = []
    monkeypatch.setattr(update_install, "download_update",
                        lambda *a, **k: APPIMAGE_DOWNLOAD)
    monkeypatch.setattr(update_install, "install_appimage_update",
                        lambda download, progress: steps.append(
        ("install", download, threading.current_thread() is threading.main_thread()))
        or (installed, "disk full"))
    monkeypatch.setattr(Gtk.Dialog, "run", lambda d: steps.append("error shown"))
    stub = types.SimpleNamespace(restart_app=lambda: steps.append("restart"), _quitting=False)
    stub._install_not_cut_off = (
        lambda install: tray.DictationTray._install_not_cut_off(stub, install))
    tray.DictationTray._download_update(stub, {"appimage_url": "https://x/TuxTalk.AppImage"})
    idle_queue(lambda: len(steps) >= 2)
    install = ("install", APPIMAGE_DOWNLOAD, False)
    assert steps == [install, "restart" if installed else "error shown"]


def test_the_tray_says_why_an_appimage_update_didnt_go_in(monkeypatch, idle_queue):
    """A download that fails says why (download_update tells only its progress
    line), and an install that raises says something went wrong, where the
    window used to close with no word."""
    from tuxtalk.tray import tray
    from tuxtalk.install import update_ui
    told = []
    monkeypatch.setattr(update_ui, "show_message",
                        lambda parent, kind, title, text, **k: told.append(text))
    stub = types.SimpleNamespace(restart_app=lambda: pytest.fail("restarted"), _quitting=False)
    stub._install_not_cut_off = (
        lambda install: tray.DictationTray._install_not_cut_off(stub, install))
    release = {"appimage_url": "https://x/TuxTalk.AppImage"}

    def checksum_mismatch(url, name, progress, **k):
        progress("Could not verify the update's integrity", 0)
    monkeypatch.setattr(update_install, "download_update", checksum_mismatch)
    tray.DictationTray._download_update(stub, release)
    idle_queue(lambda: told)
    assert told.pop().startswith("Could not verify the update's integrity.")

    def raises(download, progress):
        raise OSError("disk full")
    monkeypatch.setattr(update_install, "download_update",
                        lambda *a, **k: APPIMAGE_DOWNLOAD)
    monkeypatch.setattr(update_install, "install_appimage_update", raises)
    tray.DictationTray._download_update(stub, release)
    idle_queue(lambda: told)
    assert told.pop().startswith(update_ui.UNEXPECTED)


def test_the_update_bar_never_goes_backwards(monkeypatch, tmp_path):
    """It filled to 100 % with the download, then fell to 50 % to install."""
    from tuxtalk.install import update_ui
    monkeypatch.setattr(installation, "APPIMAGE_DIR", str(tmp_path / "AppImages"))
    monkeypatch.setattr(installation, "APPIMAGE_PATH", str(tmp_path / "AppImages/TuxTalk.AppImage"))
    download = tmp_path / "TuxTalk.AppImage"

    def downloads(url, name, progress, **k):
        for percent in (0, 40, 100):
            progress("Downloading...", percent)
        download.write_bytes(b"x" * 1000)
        return _checked(download)
    monkeypatch.setattr(update_install, "download_update", downloads)
    seen = []
    monkeypatch.setattr(update_ui, "run_with_progress",
                        lambda parent, title, text, work, finish:
                        finish(work(lambda message, percent: seen.append(percent))))
    update_ui.run_appimage_update({"appimage_url": "https://x/TuxTalk.AppImage"},
                                  restart=lambda: seen.append("restarted"))
    assert seen[-1] == "restarted"
    assert seen[:-1] == sorted(seen[:-1]) and seen[-2] == 100


# ---- Preferences asks the tray ------------------------------------------

def test_dbus_restart_app_reaches_the_tray():
    from tuxtalk.tray.dbus_service import TuxTalkDBusService
    calls = []
    fake = types.SimpleNamespace(_dispatch=lambda name, *a: calls.append(name))
    TuxTalkDBusService.RestartApp(fake)
    assert calls == ["restart_app"]


def test_the_tray_answers_restart_app(monkeypatch):
    from tuxtalk.tray import tray
    registered, restarted = [], []
    monkeypatch.setattr(tray, "DBUS_AVAILABLE", True)
    monkeypatch.setattr(tray, "TuxTalkDBusService", registered.append)
    monkeypatch.setattr(tray.GLib, "idle_add", lambda fn, *args: fn(*args))
    stub = types.SimpleNamespace(restart_app=restarted.append, _quitting=False,
                                 _start_kwin_focus_provider=lambda: None)
    tray.DictationTray._init_dbus_service(stub)
    registered[0].restart_app()
    assert restarted == [None]


def test_preferences_asks_the_tray_to_restart(monkeypatch):
    from tuxtalk.install import update_ui
    asked = []
    iface = types.SimpleNamespace(RestartApp=lambda timeout: asked.append(timeout))
    monkeypatch.setattr(update_ui, "tray_interface", lambda: iface)
    monkeypatch.setattr(update_ui, "show_message",
                        lambda *a, **k: pytest.fail("no fallback needed"))

    assert update_ui.restart_via_tray() is True
    assert asked == [update_ui.TRAY_ASK_S]


def test_a_busy_tray_holds_preferences_seconds_not_most_of_a_minute(monkeypatch):
    """The proxy's own introspection call has D-Bus's 25 s default and no
    way to shorten it, and the request had the same: a tray busy on its
    main loop froze Apply for up to 50 s."""
    dbus = pytest.importorskip("dbus")
    from tuxtalk import dbus_calls
    from tuxtalk.install import update_ui
    looked = []
    bus = types.SimpleNamespace(
        get_object=lambda name, path, **kw: looked.append(kw) or types.SimpleNamespace())
    monkeypatch.setattr(dbus_calls, "session", lambda: bus)
    monkeypatch.setattr(dbus, "Interface", lambda obj, interface: obj)
    update_ui.tray_interface()
    assert looked == [{"introspect": False}]


def _dbus_error(name):
    dbus = pytest.importorskip("dbus")
    return dbus.exceptions.DBusException("no answer", name=name)


def test_a_tray_too_busy_to_answer_in_time_isnt_called_unreachable(monkeypatch):
    """It restarts TuxTalk once it's free: "quit and open it again" was
    said, and then TuxTalk restarted anyway."""
    from tuxtalk.install import update_ui

    def busy(timeout):
        raise _dbus_error("org.freedesktop.DBus.Error.NoReply")
    monkeypatch.setattr(update_ui, "tray_interface",
                        lambda: types.SimpleNamespace(RestartApp=busy))
    monkeypatch.setattr(update_ui, "show_message",
                        lambda *a, **k: pytest.fail("told to reopen TuxTalk"))
    assert update_ui.restart_via_tray() is True


@pytest.mark.parametrize("name", ["org.freedesktop.DBus.Error.ServiceUnknown",
                                  "org.freedesktop.DBus.Error.UnknownMethod"])
def test_preferences_explains_when_the_tray_is_unreachable(monkeypatch, name):
    from tuxtalk.install import update_ui
    shown = []
    monkeypatch.setattr(update_ui, "show_message", lambda parent, kind, title, msg, **k:
                        shown.append(msg))

    def unreachable(timeout):
        raise _dbus_error(name)
    monkeypatch.setattr(update_ui, "tray_interface",
                        lambda: types.SimpleNamespace(RestartApp=unreachable))

    assert update_ui.restart_via_tray() is False
    assert shown and "open it" in shown[0]


@pytest.fixture
def prefs_update(prefs_window, monkeypatch):
    """Preferences with an update found, its dialogs answered Yes, and the
    tray's restart recorded."""
    from gi.repository import Gtk
    from tuxtalk.install import update_ui
    asked = []
    monkeypatch.setattr(Gtk.Dialog, "run", lambda d: Gtk.ResponseType.YES)
    monkeypatch.setattr(update_ui, "restart_via_tray", lambda: asked.append("restart"))
    tab = prefs_window().system_tab
    tab._current_release = {"appimage_url": "https://x/TuxTalk.AppImage",
                            "html_url": "https://x/release"}
    tab.asked = asked
    return tab


def test_preferences_restarts_an_installed_appimage_through_the_tray(
        prefs_update, monkeypatch, idle_queue):
    monkeypatch.setattr(installation, "get_install_type", lambda: "appimage")
    monkeypatch.setattr(update_install, "download_update",
                        lambda *a, **k: APPIMAGE_DOWNLOAD)
    monkeypatch.setattr(update_install, "install_appimage_update",
                        lambda path, progress: (True, ""))
    prefs_update._on_download_update_clicked(None)
    idle_queue(lambda: prefs_update.asked)
    assert prefs_update.asked == ["restart"]


def test_preferences_says_why_its_appimage_update_failed(prefs_update, monkeypatch, idle_queue):
    """Preferences' Download & Install is the tray's flow too: a download that
    fails says why in Update Status and in a message, and nothing restarts."""
    from tuxtalk.install import update_ui
    told = []
    monkeypatch.setattr(installation, "get_install_type", lambda: "appimage")

    def checksum_mismatch(url, name, progress, **k):
        progress("Could not verify the update's integrity", 0)
    monkeypatch.setattr(update_install, "download_update", checksum_mismatch)
    monkeypatch.setattr(update_ui, "show_message",
                        lambda parent, kind, title, text, **k: told.append((title, text)))
    prefs_update._on_download_update_clicked(None)
    idle_queue(lambda: told)
    (title, text), = told
    assert title == "Update Failed" and text.startswith("Could not verify the update's integrity.")
    assert "Could not verify" in prefs_update.update_status_label.get_label()
    assert prefs_update.asked == []


def test_preferences_package_update_restarts_through_the_tray(prefs_update, monkeypatch):
    from tuxtalk.install import update_ui
    ran = []
    monkeypatch.setattr(installation, "get_install_type", lambda: "deb")
    monkeypatch.setattr(update_ui, "run_package_update",
                        lambda release, kind, restart, done, holding: ran.append((kind, restart)))
    prefs_update._on_download_update_clicked(None)
    kind, restart = ran[0]
    assert kind == "deb"
    restart()
    assert prefs_update.asked == ["restart"]


@pytest.mark.parametrize("saved", [True, False])
def test_a_package_update_saves_what_isnt_saved_before_it_restarts(prefs_update, monkeypatch,
                                                                    saved):
    """The AppImage's Download & Install saves first; a .deb or .rpm install
    restarted with unsaved settings and snippets, and they were lost. A
    save that fails (it says why) keeps TuxTalk from restarting."""
    from tuxtalk.install import update_ui
    ran = []
    monkeypatch.setattr(installation, "get_install_type", lambda: "rpm")
    monkeypatch.setattr(update_ui, "run_package_update",
                        lambda release, kind, restart, done, holding: ran.append(restart))
    monkeypatch.setattr(prefs_update.win, "save_before_restart",
                        lambda: prefs_update.asked.append("save") or saved)
    prefs_update._on_download_update_clicked(None)
    assert prefs_update.asked == []                 # nothing saved before "Restart Now"
    ran[0]()
    assert prefs_update.asked == (["save", "restart"] if saved else ["save"])


def test_an_uninstall_cant_close_preferences_while_a_package_update_runs(prefs_update,
                                                                         monkeypatch):
    """The root install outlives a closed window: an uninstall that closed
    Preferences meanwhile could have TuxTalk installed again after it."""
    from tuxtalk.install import update_ui
    ran = []
    monkeypatch.setattr(installation, "get_install_type", lambda: "rpm")
    monkeypatch.setattr(update_ui, "run_package_update",
                        lambda release, kind, restart, done, holding: ran.append(done))
    win = prefs_update.win
    prefs_update._on_download_update_clicked(None)
    assert win.on_window_close(None, None) is True      # the uninstall's close waits
    assert not win.window.get_sensitive()
    ran[0]()                                            # the install is over
    assert win.window.get_sensitive() and not win._busy


def test_preferences_stays_held_while_a_slow_installer_runs_on(prefs_update, monkeypatch,
                                                              idle_queue, tmp_path):
    """After five minutes the update window gives up waiting and the installer
    runs on as root: an uninstall that closed Preferences then could have that
    installer put TuxTalk back after it was removed."""
    import subprocess
    import threading
    from tuxtalk.install import update_ui
    package = _package(tmp_path)
    finish = threading.Event()
    told = []

    class SlowProc:
        stdin = io.BytesIO()     # takes the root install script
        returncode = None

        def wait(self, timeout=None):
            if timeout is not None:
                raise subprocess.TimeoutExpired(cmd="pkexec", timeout=timeout)
            finish.wait(5)
            self.returncode = 0
            return 0

    monkeypatch.setattr(installation, "get_install_type", lambda: "deb")
    monkeypatch.setattr(update_install, "get_package_asset",
                        lambda release, kind: ("https://x/t.deb", "t.deb"))
    monkeypatch.setattr(update_install, "download_update", lambda *a, **k: _checked(package))
    monkeypatch.setattr(update_install, "package_install_argv", lambda t: ["dpkg", "-i"])
    monkeypatch.setattr(update_install.subprocess, "Popen", lambda *a, **k: SlowProc())
    monkeypatch.setattr(update_ui, "_error", told.append)
    win = prefs_update.win
    prefs_update._on_download_update_clicked(None)
    idle_queue(lambda: told)                            # "taking longer than expected"
    assert told[0].endswith("Preferences stays locked until it's done.")
    assert win.on_window_close(None, None) is True      # the uninstall's close waits
    assert win._busy
    finish.set()                                        # the installer is done
    idle_queue(lambda: not win._busy)
    assert win.window.get_sensitive()


@pytest.mark.parametrize("returncode", [0, 1])
def test_preferences_is_let_go_once_an_ordinary_package_install_ends(prefs_update, monkeypatch,
                                                                    idle_queue, tmp_path,
                                                                    returncode):
    """Installed or refused within the wait, the installer has exited by the
    time the result shows, and Preferences can be used again."""
    from tuxtalk.install import update_ui
    package = _package(tmp_path)
    results = []

    class FastProc:
        stdin = io.BytesIO()     # takes the root install script

        def wait(self, timeout=None):
            self.returncode = returncode
            return returncode

    monkeypatch.setattr(installation, "get_install_type", lambda: "deb")
    monkeypatch.setattr(update_install, "get_package_asset",
                        lambda release, kind: ("https://x/t.deb", "t.deb"))
    monkeypatch.setattr(update_install, "download_update", lambda *a, **k: _checked(package))
    monkeypatch.setattr(update_install, "package_install_argv", lambda t: ["dpkg", "-i"])
    monkeypatch.setattr(update_install.subprocess, "Popen", lambda *a, **k: FastProc())
    monkeypatch.setattr(update_ui, "_error", results.append)
    monkeypatch.setattr(update_ui, "installed_restart_prompt",
                        lambda restart: results.append("installed"))
    win = prefs_update.win
    prefs_update._on_download_update_clicked(None)
    idle_queue(lambda: results and not win._busy)
    assert win.window.get_sensitive()
    assert (results == ["installed"]) is (returncode == 0)
    assert "stays locked" not in str(results)


def test_an_update_that_fails_to_start_lets_preferences_go(prefs_update, monkeypatch):
    """Preferences greys out while an update runs: an error starting it left
    the window greyed out until it was closed some other way."""
    from tuxtalk.install import update_ui
    monkeypatch.setattr(installation, "get_install_type", lambda: "rpm")

    def broken(*a, **k):
        raise RuntimeError("no display")
    monkeypatch.setattr(update_ui, "run_package_update", broken)
    with pytest.raises(RuntimeError):
        prefs_update._on_download_update_clicked(None)
    assert prefs_update.win.window.get_sensitive() and not prefs_update.win._busy


@pytest.mark.parametrize("installed", [True, False])
def test_preferences_is_held_while_its_appimage_update_runs(prefs_update, monkeypatch,
                                                            idle_queue, installed):
    from tuxtalk.install import update_ui
    held = []
    monkeypatch.setattr(installation, "get_install_type", lambda: "appimage")
    monkeypatch.setattr(update_ui, "show_message", lambda *a, **k: None)
    monkeypatch.setattr(update_install, "download_update",
                        lambda *a, **k: held.append(prefs_update.win._busy) or APPIMAGE_DOWNLOAD)
    monkeypatch.setattr(update_install, "install_appimage_update",
                        lambda path, progress: (installed, "" if installed else "No room"))
    prefs_update._on_download_update_clicked(None)
    idle_queue(lambda: not prefs_update.win._busy)
    assert held == [True]
    assert prefs_update.win.window.get_sensitive()


@pytest.mark.parametrize("updated", [True, False])
def test_preferences_is_let_go_once_its_extension_update_is_over(prefs_update, monkeypatch,
                                                                 idle_queue, updated):
    """Held while the extension downloads, and let go after a failed update
    as after one that worked: left greyed out, Preferences took no clicks."""
    from tuxtalk.desktop import extension_helper
    from tuxtalk.prefs import system as prefs_system
    held, told = [], []
    monkeypatch.setattr(extension_helper, "download_and_install_extension",
                        lambda progress=None: held.append(prefs_update.win._busy) or updated)
    monkeypatch.setattr(prefs_system, "show_message",
                        lambda parent, kind, title, *a, **k: told.append(title))
    prefs_update._on_update_extension_clicked(None)
    idle_queue(lambda: told)
    assert held == [True] and not prefs_update.win._busy
    assert prefs_update.win.window.get_sensitive()
    assert told == ["Extension Updated!" if updated else "Update Failed"]


# ---- package updates ----------------------------------------------------

def _package(tmp_path):
    path = tmp_path / "tuxtalk_9.9.9_amd64.deb"
    path.write_bytes(b"package")
    return path


def _checked(path):
    """*path* as download_update hands it on, checked against its SHA256."""
    import hashlib
    return update_install.Downloaded(str(path), hashlib.sha256(path.read_bytes()).hexdigest(),
                                      path.stat().st_size)


def _without_pkexec(monkeypatch):
    """The root install script runs as this user: pkexec taken off the front.
    The script's folder in /var/tmp is then this user's, and goes the same way."""
    import subprocess
    real_popen = subprocess.Popen
    monkeypatch.setattr(update_install.subprocess, "Popen", lambda argv, **kw: real_popen(
        argv[1:] if argv[0] == "pkexec" else argv, **kw))


@pytest.mark.parametrize("returncode", [0, 1, 126])
def test_the_package_is_deleted_once_installed_or_refused(tmp_path, monkeypatch, returncode):
    package = _package(tmp_path)

    class Proc:
        stdin = io.BytesIO()     # takes the root install script
        def __init__(self):
            self.returncode = returncode

        def wait(self, timeout=None):
            return self.returncode

    monkeypatch.setattr(update_install, "package_install_argv",
                        lambda t: ["dpkg", "-i"])
    monkeypatch.setattr(update_install.subprocess, "Popen", lambda *a, **k: Proc())

    update_install.install_package_update(_checked(package), "deb")

    assert not package.exists(), "a package hundreds of MB big was left behind"


def test_the_package_is_deleted_when_pkexec_is_missing(tmp_path, monkeypatch):
    package = _package(tmp_path)

    def no_pkexec(*a, **k):
        raise FileNotFoundError("pkexec")
    monkeypatch.setattr(update_install, "package_install_argv",
                        lambda t: ["dpkg", "-i"])
    monkeypatch.setattr(update_install.subprocess, "Popen", no_pkexec)

    ok, message = update_install.install_package_update(_checked(package), "deb")

    assert not ok and "pkexec" in message
    assert not package.exists()


def test_a_slow_installer_keeps_its_package_until_it_finishes(tmp_path, monkeypatch):
    import subprocess
    import threading
    package = _package(tmp_path)
    finish = threading.Event()
    finished = threading.Event()

    class SlowProc:
        stdin = io.BytesIO()     # takes the root install script
        returncode = None

        def wait(self, timeout=None):
            if timeout is not None:
                raise subprocess.TimeoutExpired(cmd="pkexec", timeout=timeout)
            finish.wait(5)
            self.returncode = 0
            finished.set()
            return 0

        def kill(self):
            pytest.fail("a package manager must never be killed mid-transaction")

    monkeypatch.setattr(update_install, "package_install_argv",
                        lambda t: ["dpkg", "-i"])
    monkeypatch.setattr(update_install.subprocess, "Popen", lambda *a, **k: SlowProc())

    ok, _ = update_install.install_package_update(_checked(package), "deb")

    assert not ok
    assert package.exists(), "the installer may still be reading the package"
    finish.set()
    assert finished.wait(5), "nothing waited for the installer"
    for _ in range(100):
        if not package.exists():
            break
        threading.Event().wait(0.02)
    assert not package.exists()


def test_the_installer_output_does_not_go_through_a_pipe(tmp_path, monkeypatch):
    """A pipe closes when TuxTalk exits, and the installer's next write would
    kill it mid-transaction. Its output goes to a file instead."""
    import subprocess
    package = _package(tmp_path)
    seen = {}

    class Proc:
        stdin = io.BytesIO()     # takes the root install script
        returncode = 0

        def wait(self, timeout=None):
            return 0

    def popen(argv, **kwargs):
        seen.update(kwargs, argv=argv)
        return Proc()

    monkeypatch.setattr(update_install, "package_install_argv",
                        lambda t: ["dpkg", "-i"])
    monkeypatch.setattr(update_install.subprocess, "Popen", popen)

    download = _checked(package)
    update_install.install_package_update(download, "deb")

    assert seen["stdout"] not in (subprocess.PIPE, None)
    assert seen["stderr"] == subprocess.STDOUT
    # Root's script on stdin: the package, its checked SHA256 and size, no key
    # to add, then dpkg.
    assert seen["argv"] == ["pkexec", "/bin/bash", "-s", "--", str(package), download.sha256,
                            "7", "-", "dpkg", "-i"]


def test_a_failed_install_reports_the_installer_last_lines(tmp_path, monkeypatch):
    package = _package(tmp_path)
    monkeypatch.setattr(update_install, "package_install_argv", lambda t: [
        "sh", "-c", "for i in $(seq 1 30); do echo progress $i; done; "
                    "echo 'E: broken dependency' >&2; exit 100", "sh"])
    _without_pkexec(monkeypatch)

    ok, message = update_install.install_package_update(_checked(package), "deb")

    assert not ok
    assert "E: broken dependency" in message
    assert "progress 1\n" not in message, "pages of progress buried the error"
    assert not package.exists()


def test_the_package_installed_is_roots_checked_copy(tmp_path, monkeypatch):
    """The package waits in the user's own folder until the password is
    typed, so a program running as the user could swap it for its own and
    have that installed as root. The package manager gets a copy made and
    checked by root, elsewhere."""
    package = _package(tmp_path)
    seen = tmp_path / "seen"
    monkeypatch.setattr(update_install, "package_install_argv", lambda t: [
        "sh", "-c", f'{{ cat "$1"; echo; dirname "$1"; }} > {seen}', "sh"])
    _without_pkexec(monkeypatch)

    ok, _ = update_install.install_package_update(_checked(package), "deb")

    content, folder = seen.read_text().split("\n")[:2]
    assert ok and content == "package"
    assert folder.startswith("/var/tmp/tuxtalk-update.") and not os.path.exists(folder)


def test_a_package_swapped_after_its_check_is_not_installed(tmp_path, monkeypatch):
    package = _package(tmp_path)
    download = _checked(package)
    package.write_bytes(b"someone else's package")
    ran = tmp_path / "ran"
    monkeypatch.setattr(update_install, "package_install_argv",
                        lambda t: ["sh", "-c", f"touch {ran}", "sh"])
    _without_pkexec(monkeypatch)

    ok, message = update_install.install_package_update(download, "deb")

    assert not ok and "changed after TuxTalk checked it" in message
    assert not ran.exists()


def test_a_package_swapped_for_a_link_is_never_read(tmp_path, monkeypatch):
    """A link in its place could have root copy a file the user can't read,
    or read /dev/zero forever. The copy refuses a link, whatever it points to."""
    package = _package(tmp_path)
    download = _checked(package)
    elsewhere = tmp_path / "elsewhere.deb"
    package.rename(elsewhere)
    package.symlink_to(elsewhere)               # same bytes, same checksum
    ran = tmp_path / "ran"
    monkeypatch.setattr(update_install, "package_install_argv",
                        lambda t: ["sh", "-c", f"touch {ran}", "sh"])
    _without_pkexec(monkeypatch)

    ok, message = update_install.install_package_update(download, "deb")

    assert not ok and "changed after TuxTalk checked it" in message
    assert not ran.exists()


def test_the_copy_reads_no_more_than_the_checked_download(tmp_path, monkeypatch):
    """A swap for a huge sparse file once had root fill /var/tmp: the limit
    handed to root was the file's size at install time. It's the size it
    had when its SHA256 was checked."""
    package = _package(tmp_path)
    download = _checked(package)
    with open(package, "r+b") as grown:         # 64 MB that take no disk
        grown.truncate(64 << 20)
    seen = []

    class Proc:
        stdin = io.BytesIO()     # takes the root install script
        returncode = 0

        def wait(self, timeout=None):
            return 0
    monkeypatch.setattr(update_install.subprocess, "Popen", lambda argv, **kw: seen.append(argv) or Proc())
    monkeypatch.setattr(update_install, "package_install_argv", lambda t: ["dpkg", "-i"])

    update_install.install_package_update(download, "deb")

    assert seen[0][6] == "7" == str(download.size)


def test_a_pkexec_that_ends_before_the_script_is_sent_says_why(tmp_path, monkeypatch):
    """No password agent, refused at once: pkexec was gone before the root
    script reached it, and the user read "Broken pipe" with the package left."""
    package = _package(tmp_path)

    class GoneAtOnce:
        returncode = 127

        class stdin:
            @staticmethod
            def write(data):
                raise BrokenPipeError(32, "Broken pipe")

            @staticmethod
            def close():
                pass

        def wait(self, timeout=None):
            return self.returncode
    monkeypatch.setattr(update_install.subprocess, "Popen", lambda argv, **kw: GoneAtOnce())
    monkeypatch.setattr(update_install, "package_install_argv", lambda t: ["dpkg", "-i"])

    ok, message = update_install.install_package_update(_checked(package), "deb")

    assert not ok and "authorization failed" in message
    assert not package.exists()


def test_a_package_left_by_an_earlier_install_is_swept(tmp_path, monkeypatch):
    """An installer that outlives TuxTalk can't have its package deleted by
    it, so the next update download removes old leftovers."""
    updates = tmp_path / "updates"
    updates.mkdir()
    old = updates / "tuxtalk_9.9.8_amd64.deb"
    old.write_bytes(b"old package")
    hours_ago = os.path.getmtime(old) - 2 * 3600
    os.utime(old, (hours_ago, hours_ago))
    recent = updates / "tuxtalk_9.9.9_amd64.deb.abc.tmp"
    recent.write_bytes(b"another download in progress")
    monkeypatch.setattr(update_install, "UPDATE_DIR", str(updates))
    monkeypatch.setattr("tuxtalk.download_utils.download_file", lambda *a, **k: False)

    update_install.download_update("https://example.invalid/x.deb", "tuxtalk_9.9.9_amd64.deb")

    assert not old.exists()
    assert recent.exists()


def test_download_progress_is_passed_on_once_per_percent(tmp_path, monkeypatch):
    monkeypatch.setattr(update_install, "UPDATE_DIR", str(tmp_path))
    total = 1000 * 65536

    def fake_download(url, dest, progress_hook=None, **k):
        for done in range(0, total + 1, 65536):
            progress_hook(done, total)
        pathlib.Path(dest).write_bytes(b"")
        return True
    monkeypatch.setattr("tuxtalk.download_utils.download_file", fake_download)
    monkeypatch.setattr(update_install, "fetch_expected_sha256", lambda url, name: "a" * 64, 7)
    seen = []

    update_install.download_update("https://example.invalid/x", "x.deb",
                                   lambda msg, pct: seen.append(pct),
                                   checksums_url="https://example.invalid/SHA256SUMS.txt")

    downloading = [p for p in seen if 0 <= p <= 100]
    assert len(downloading) <= 103, f"{len(seen)} progress callbacks for one download"
    assert 100 in seen


@pytest.mark.parametrize("returncode,said,expected", [
    (126, "", "cancelled"),
    # Several polkit agents report a cancelled prompt as a refusal.
    (127, "Error executing command as another user: Not authorized\n\n"
          "This incident has been reported.", "cancelled"),
    (127, "pkexec: cannot run program", "Could not start the installer"),
])
def test_a_cancelled_password_prompt_says_cancelled(tmp_path, monkeypatch, returncode, said,
                                                    expected):
    package = _package(tmp_path)

    class Proc:
        stdin = io.BytesIO()     # takes the root install script
        def __init__(self, stdout):
            stdout.write(said.encode())
            self.returncode = returncode

        def wait(self, timeout=None):
            return self.returncode

    monkeypatch.setattr(update_install, "package_install_argv",
                        lambda t: ["dpkg", "-i"])
    monkeypatch.setattr(update_install.subprocess, "Popen", lambda argv, stdin, stdout, stderr: Proc(stdout))

    ok, message = update_install.install_package_update(_checked(package), "deb")
    assert not ok
    assert expected in message


def test_an_unexpected_install_error_closes_the_update_window_and_says_why(monkeypatch):
    """The "Updating TuxTalk" window refuses to close while it works; an
    exception in the install left it on screen until TuxTalk quit."""
    from tuxtalk.install import update_ui

    monkeypatch.setattr(update_ui.update_install, "get_package_asset",
                        lambda release, kind: ("https://example.invalid/t.deb", "t.deb"))
    monkeypatch.setattr(update_ui.update_install, "download_update",
                        lambda *a, **k: update_install.Downloaded("/tmp/t.deb", "a" * 64, 7))

    def broken_install(path, kind, exited):
        raise OSError("no space left")
    monkeypatch.setattr(update_ui.update_install, "install_package_update", broken_install)
    progress_in_place(monkeypatch)
    errors = []
    monkeypatch.setattr(update_ui, "_error", errors.append)

    update_ui.run_package_update({}, "deb")
    assert errors and "no space left" in errors[0]
