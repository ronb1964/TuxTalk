"""The tray's automatic updates (a mixin of tray.DictationTray): an AppImage
fetched, put in place and restarted into once TuxTalk is left alone.
install/auto_update.py says which installs have them."""
import gc
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from tuxtalk.apps.running_programs import own_pids  # noqa: E402
from tuxtalk.config import load_config  # noqa: E402
from tuxtalk.install import auto_update, update_install, update_offers  # noqa: E402
from tuxtalk.logger import setup_logger  # noqa: E402
from tuxtalk.service import dictating_mark  # noqa: E402
from tuxtalk.service_launcher import interpreter_target, read_argv  # noqa: E402

logger = setup_logger(__name__)

# TuxTalk is left alone once nothing has been dictated for this long: a pause
# between two dictations isn't the moment for a restart, which takes the
# dictation keys away for the seconds the speech model loads.
QUIET_S = 120
LOOK_S = 5          # between looks at whether it is
# TuxTalk's programs that show no window of their own to close.
WINDOWLESS = ("tuxtalk.tray", "tuxtalk.app", "tuxtalk.parakeet_gpu_worker")
# GTK's window around the tray icon, always shown, where the desktop has only
# the old kind of tray (Xfce's or MATE's without an indicator applet).
TRAY_ICON = "GtkTrayIcon"


def _own_windows():
    """The tray's windows, open or not, with the garbage collector paused
    while PyGObject wraps the list: GTK's list doesn't hold them, and one
    freed meanwhile crashes TuxTalk (pygobject#544)."""
    collects = gc.isenabled()
    gc.disable()
    try:
        return Gtk.Window.list_toplevels()
    finally:
        if collects:
            gc.enable()


def window_open() -> bool:
    """Whether a TuxTalk window is open: the tray's own, or one that is a
    process of its own (Preferences, Transcribe a File)."""
    if any(window.get_visible() and window.__gtype__.name != TRAY_ICON
           for window in _own_windows()):
        return True
    for pid in own_pids():
        target = interpreter_target(read_argv(pid) or [])
        if target and target[1].startswith("tuxtalk.") and target[1] not in WINDOWLESS:
            return True
    return False


class SelfUpdate:
    """DictationTray's methods for updates that install themselves. They use
    its state: _quitting, _uninstalling, _restarting, _applying_preset,
    _dictation_on and onboarding_in_progress."""

    def _daily_check_found(self, result):
        """The daily check's *result* has an update: with automatic updates
        on it goes in by itself, unless this version was tried already and
        isn't what runs. Then, or without them, the Update Available window."""
        version = result["latest_version"]
        if not auto_update.is_on():
            self._show_update_result_dialog(result)
        elif (load_config().auto_update_tried == version
              or not result["release"].get("appimage_url") or not dictating_mark.has_a_place()):
            self._ask_about_update(result)
        else:
            logger.info(f"TuxTalk {version} is out; fetching it to install by itself")
            threading.Thread(target=self._fetch_update, args=(result,), daemon=True,
                             name="auto-update").start()

    def _fetch_update(self, result):
        """On its own thread: download the AppImage, checked as Download &
        Install checks it."""
        release = result["release"]
        downloaded = update_install.download_update(
            release["appimage_url"], release.get("appimage_name", "TuxTalk-update.AppImage"),
            checksums_url=release.get("checksums_url"))
        if downloaded:
            GLib.idle_add(self._once_left_alone, self._install_fetched, downloaded, result)
        else:
            GLib.idle_add(self._ask_about_update, result)

    def _install_fetched(self, downloaded, result):
        """Put the fetched AppImage in place, on a thread: the copy takes
        seconds. Only now, not once it was fetched: a restart is what
        notices a version that doesn't start and goes back, and automatic
        updates may have been turned off meanwhile."""
        if not auto_update.is_on():
            logger.info("Automatic updates were turned off; the fetched one stays out")
            update_install.remove_download(downloaded.path)
            return
        if not auto_update.note_tried(result["latest_version"]):
            update_install.remove_download(downloaded.path)
            self._ask_about_update(result)
            return

        def install():
            installed, why = self._install_not_cut_off(
                lambda: update_install.install_appimage_update(downloaded)) or (False, "see above")
            if installed:
                GLib.idle_add(self._once_left_alone, self.restart_app)
            else:
                logger.error(f"The automatic update didn't go in: {why}")
                GLib.idle_add(self._ask_about_update, result)
        threading.Thread(target=install, daemon=True, name="auto-update").start()

    def _ask_about_update(self, result):
        """An automatic update that didn't work out: the Update Available
        window instead, and no "it updated by itself" if that installs it."""
        if not self._quitting:
            auto_update.note_told()
            self._show_update_result_dialog(result)
        return False

    def _once_left_alone(self, then, *args):
        """Call *then*(*args) as soon as TuxTalk is left alone, unless it
        quits first. False, for GLib.idle_add."""
        def look():
            if self._quitting:
                return False
            if not self._left_alone():
                return True
            then(*args)
            return False
        GLib.timeout_add_seconds(LOOK_S, look)
        return False

    def _left_alone(self) -> bool:
        """Whether a restart now gets in nobody's way: nothing dictated for
        QUIET_S, no window open, and no first-run setup, preset, hotkey
        helper's update, uninstall or restart under way in the tray. Not with
        Dictation off, which a new tray would turn on again, nor while the
        service loads or downloads its speech model."""
        if (not self._dictation_on or self.onboarding_in_progress or self._applying_preset
                or self._uninstalling or self._restarting or update_offers.updating_helper()):
            return False
        service_runs = self.is_service_running()
        if service_runs and self._ready_service_pid() is None:
            return False
        return dictating_mark.quiet_for(service_runs) >= QUIET_S and not window_open()
