"""The tray process: the tray icon, watching the dictation service, the
windows the menu opens, the D-Bus calls the GNOME extension and Preferences
make, and the process's start (main). The menu itself is tray/menu.py's,
starting and stopping the service tray/service.py's."""
import os
import signal

import gi
gi.require_version("Gtk", "3.0")
# Ayatana is the maintained successor to libappindicator and is what the
# .deb, .rpm and Flatpak ship. The old "AppIndicator3" typelib needs
# libappindicator3.so.1, which Fedora does not provide at all. Imported under
# the old name so the call sites below read the same.
gi.require_version("AyatanaAppIndicator3", "0.1")
from gi.repository import Gtk, GLib
from gi.repository import AyatanaAppIndicator3 as AppIndicator3
import threading
import sys
import time
import warnings
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk import MIGRATION_LOG, config
from tuxtalk.ui import style as ui_style
from tuxtalk.install import (auto_update, installation, menu_cache, rename_migration,
                             update_offers, update_ui, upgrade_watch)
from tuxtalk.tray import startup_notices, instance as tray_instance
from tuxtalk.help import tours
from tuxtalk.help import whats_new
from tuxtalk.tray.menu import TrayMenu, copy_dictation
from tuxtalk.tray.presets import Presets
from tuxtalk.tray.self_update import SelfUpdate
from tuxtalk.tray.service import ServiceLifecycle

# The tray menu's icons need Gtk.ImageMenuItem: AppIndicator sends only its
# image to the desktop. It is deprecated but stays in GTK3, so its warnings
# are noise in every terminal launch and pasted bug report.
warnings.filterwarnings("ignore", message=r"Gtk\.ImageMenuItem\.", category=DeprecationWarning)
logger = setup_logger(__name__)

# Seconds between the status poll's looks through /proc for a service the
# tray didn't start (one it did is known by its PID).
SCAN_EVERY_S = 5

# The tray's D-Bus service: the dictation service reaches the tray through
# it, and so do the GNOME extension, KDE's focus reports, tuxtalk --toggle,
# TuxTalk opened again and Preferences. Without dbus-python the tray still
# starts and dictates, with none of those.
try:
    from tuxtalk.tray.dbus_service import TuxTalkDBusService
    DBUS_AVAILABLE = True
except ImportError:
    DBUS_AVAILABLE = False
    logger.warning("D-Bus service not available: no GNOME extension, focus reports "
                   "or command-line control")


class DictationTray(ServiceLifecycle, Presets, SelfUpdate):
    """TuxTalk's tray: the icon and its menu, the dictation service it starts
    and polls every second, and what the menu, the GNOME extension, the
    command line and the menu window ask of it."""

    def __init__(self):
        """Make the icon and its menu, offer the D-Bus service and start the
        status poll; the dictation service is started by main()."""
        # Before any tray window is built, so About and the update results
        # match Preferences and onboarding.
        ui_style.prefer_dark_theme()

        # The pre-rename id, kept: KDE remembers by it where the user put the
        # icon (shown always, or hidden in the tray's arrow).
        self.indicator = AppIndicator3.Indicator.new(
            "talktype",
            "microphone-sensitivity-muted",  # start with muted icon
            AppIndicator3.IndicatorCategory.APPLICATION_STATUS
        )

        # Check if we should show the GTK tray
        # In production: hide GTK tray if GNOME extension is enabled
        # In dev mode (DEV_MODE=1): always show GTK tray for testing
        self._should_show_tray = self._check_tray_visibility()

        if self._should_show_tray:
            self.indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
            logger.info("GTK tray enabled")
        else:
            self.indicator.set_status(AppIndicator3.IndicatorStatus.PASSIVE)
            logger.info("GTK tray hidden (GNOME extension is active)")
        self._watch_extension()

        self.indicator.set_title("TuxTalk")  # Set the app name

        # Track subprocess windows
        self.preferences_process = None
        self._menu_window = None    # menu_window.MenuWindow while it's open
        self._uninstalling = False  # the uninstall's question is up, or it's running
        self._quitting = False      # Quit began: waiting for the service to go
        # The user's Dictation switch: off from Dictation off until it's
        # turned on or Restart Service is chosen. An automatic restart
        # (restart_if_on) doesn't go by a service still running: one turned
        # off types what it holds before it goes.
        self._dictation_on = True
        # Counts the user's decisions about the service (Stop, Quit, Restart,
        # uninstall); a launch scheduled under an older one is dropped.
        self._service_gen = 0
        self._install_thread = None     # an update going in (Download & Install)
        self._restarting = False    # Restart Service waits for the old service
        self._restart_pending = False   # another restart asked for meanwhile
        self._pending_starts_dictation = False  # and it may start dictation that's off

        # Cached PID of the dictation service (for fast /proc-based status checks)
        self._service_pid = None
        self._last_scan = float("-inf")     # the status poll's last look through /proc

        # Track onboarding state - service should not start during onboarding
        self.onboarding_in_progress = False

        # tuxtalk --toggle/--start/--stop (tray/control.py): the PID of the service
        # that said it's ready, and a recording asked for before then.
        from tuxtalk.tray.control import WaitingStart
        self._ready_pid = None
        self._waiting_start = WaitingStart()
        # Setup's first dictation (tours), shown once the service listens.
        self.practice_when_ready = False

        # The tray's D-Bus service (see DBUS_AVAILABLE above)
        self.dbus_service = None
        self._init_dbus_service()

        # The icon and the poll's change detection start from the same
        # answer: from two, a service that started in between would leave
        # the icon on "Stopped" until its next change.
        self._last_service_state = self.is_service_running()
        self._icon_shown = None     # (icon, words) last given the indicator
        self.update_icon_status(self._last_service_state)
        self._applying_preset = False   # a Performance preset's setup is running
        self.menu = TrayMenu(self)
        self.update_menu_display(self._last_service_state)
        self.indicator.set_menu(self.menu.widget)
        if not self._last_service_state:
            # A service that crashed in an earlier session can leave KWin or
            # COSMIC holding the hotkeys back from every app.
            self._release_desktop_hotkeys()

        # Check service status every second to keep the icon and menu current
        GLib.timeout_add_seconds(1, self.update_status_and_menu)

        # After updating: the recommended setup, and the hotkey helper or
        # Parakeet Ultra this TuxTalk brings.
        update_offers.start(self.restart_if_on)
        self._watch_for_upgrades()

    def _watch_for_upgrades(self):
        """Look for a package manager's upgrade under this TuxTalk, where
        one can come (upgrade_watch.WATCHED): not in a checkout."""
        if installation.get_install_type() in upgrade_watch.WATCHED:
            self._upgrade_watch = upgrade_watch.UpgradeWatch()
            GLib.timeout_add_seconds(upgrade_watch.CHECK_S, self._offer_restart_after_upgrade)

    def _offer_restart_after_upgrade(self):
        """Offer a restart once a package manager has put another version
        under this one (upgrade_watch), or with automatic updates on just
        restart in a pause: both use only what's loaded already. No more
        looks once Quit has begun."""
        if self._quitting:
            return False
        version = self._upgrade_watch.newly_installed()
        if version and auto_update.is_on():
            self._restart_into(version)
        elif version:
            update_ui.installed_restart_prompt(self.restart_app)
        return True

    def _watch_extension(self):
        """On GNOME, hide or show the tray icon as the extension turns on or
        off while TuxTalk runs: started at login before Shell had loaded the
        extension, the icon stayed beside the extension's, two menus (#66)."""
        from tuxtalk.desktop import detect as desktop_detect, extension_helper, gnome_extensions
        if os.environ.get('DEV_MODE') == '1' or not desktop_detect.is_gnome():
            return
        gnome_extensions.watch_state(extension_helper.EXTENSION_UUID, self._on_extension_state)

    def _on_extension_state(self, running: bool):
        """The extension now runs (*running*) or doesn't: one menu either way.
        Not shown while quitting or uninstalling, which turns the extension
        off: the icon would come back with a working menu mid-uninstall.
        _resume_after_uninstall shows it if the uninstall doesn't go ahead."""
        if running != self._should_show_tray:
            return
        self._should_show_tray = not running
        if self._quitting:
            return
        self.indicator.set_status(AppIndicator3.IndicatorStatus.PASSIVE if running
                                  else AppIndicator3.IndicatorStatus.ACTIVE)
        logger.info("GTK tray " + ("hidden: the GNOME extension is on now" if running
                                   else "shown: the GNOME extension is off now"))

    def _check_tray_visibility(self) -> bool:
        """Whether the tray icon shows: not when the GNOME extension is on,
        since its menu is in the top bar, except in the dev version."""
        # Check for dev mode first - always show in dev mode
        if os.environ.get('DEV_MODE') == '1':
            logger.info("DEV_MODE=1 detected - showing GTK tray for testing")
            return True

        # Check if GNOME extension is enabled
        try:
            from tuxtalk.desktop import extension_helper
            if extension_helper.is_extension_enabled():
                logger.info("GNOME extension is enabled - hiding GTK tray")
                return False
        except Exception as e:      # unknown: the tray icon shows, as without GNOME
            logger.info(f"Could not check extension status: {e}")

        # Default: show GTK tray (extension not enabled or not GNOME)
        return True

    def _init_dbus_service(self):
        """Offer the tray's D-Bus service (see DBUS_AVAILABLE), then KDE's
        focus reporter, which reports to it."""
        if not DBUS_AVAILABLE:
            return

        try:
            from tuxtalk.tray.dbus_app import TrayAppInstance
            app_instance = TrayAppInstance(self)
            self.dbus_service = TuxTalkDBusService(app_instance)
            logger.info("D-Bus service initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize D-Bus service: {e}")
            self.dbus_service = None

        # On KDE nothing else fills the focused-window cache the way the GNOME
        # extension does, and paste needs it to recognise a terminal. Load the
        # KWin reporter now that the D-Bus service exists to receive it.
        self._start_kwin_focus_provider()

    def _start_kwin_focus_provider(self):
        """Load the KWin focus reporter on KDE. Never fatal."""
        self._kwin_focus_started = False
        try:
            from tuxtalk.desktop import kwin_focus

            if not kwin_focus.should_provide():
                return
            self._kwin_focus_started = kwin_focus.start(kwin_focus.session_bus())
        except Exception as e:
            logger.warning(f"Could not start the KWin focus reporter: {e}")

    def _stop_kwin_focus_provider(self):
        """Unload the KWin focus reporter. Never fatal — runs on the quit path."""
        if not getattr(self, "_kwin_focus_started", False):
            return
        try:
            from tuxtalk.desktop import kwin_focus

            kwin_focus.stop(kwin_focus.session_bus())
        except Exception as e:      # the quit goes on; the next start unloads it first
            logger.info(f"Could not stop the KWin focus reporter: {e}")

    def is_service_running(self, scan=True):
        """Check if the dictation service is active via /proc (no subprocess spawn).

        Uses a cached PID for fast lookups. Falls back to scanning /proc if
        the PID is unknown (e.g., service was started before the tray), unless
        *scan* is False.
        """
        # Fast path: check cached PID directly via /proc
        pid = self._service_pid
        if pid:
            if self._check_pid_is_service(pid):
                return True
            # PID no longer valid — clear it
            self._service_pid = None

        if not scan:
            return False
        # Slow path: scan /proc to find an existing service process
        # (handles case where service started before tray, e.g., at boot)
        from tuxtalk.service_launcher import find_service_pids
        pids = find_service_pids()
        if pids:
            self._service_pid = pids[0]
            return True
        return False

    @staticmethod
    def _check_pid_is_service(pid):
        """Check if a given PID is a TuxTalk dictation service process.

        The PID cached here is the target of toggle_recording's SIGUSR1, so a
        false match isn't cosmetic: it signals an unrelated process. The rule
        lives in service_launcher so this, Quit and the hotkey test all agree.
        """
        from tuxtalk.service_launcher import is_service_pid
        return is_service_pid(pid)

    def update_icon_status(self, is_running, wake_state="off"):
        """The icon for the service's state: running or stopped, and with
        wake words on, a quieter microphone while they wait (paused, on
        battery, sound playing). Set only when it changes: the status poll
        calls this every second, and the desktop is sent every change."""
        if not is_running:
            icon = ("microphone-sensitivity-muted", tr("TuxTalk: Stopped"))
        elif wake_state not in ("off", "listening"):
            icon = ("microphone-sensitivity-low", tr("TuxTalk: Active, wake word waiting"))
        else:
            icon = ("microphone-sensitivity-high", tr("TuxTalk: Active"))
        if icon != self._icon_shown:
            self._icon_shown = icon
            self.indicator.set_icon_full(*icon)

    def _emit_service_state_after_check(self):
        """Send the service's real state to the GNOME extension.

        The extension's switch flips as soon as it is clicked. When nothing
        changed (a start that failed), update_status_and_menu stays silent,
        so this is what puts the switch back."""
        if not self.dbus_service:
            return False

        # Check actual service state
        actual_state = self.is_service_running()

        # Emit the actual state (not expected, in case it didn't start/stop)
        try:
            self.dbus_service.emit_service_state(actual_state)
            logger.debug(f"Emitted D-Bus service state: {actual_state}")
        except Exception as e:
            logger.error(f"Failed to emit D-Bus service state: {e}")

        return False  # Don't repeat

    # ----- Service management helpers -----

    def update_status_and_menu(self, repeat=True):
        """The status poll, every second: the icon and the menu follow the
        service, and a start or stop is announced over D-Bus. Only what
        changed is touched, since the desktop is sent every change.
        *repeat* False makes it a one-off, ending the timer."""
        old_state = self._last_service_state
        # With dictation off, every process's command line read each second
        # adds up on a busy desktop.
        now = time.monotonic()
        scan = now - self._last_scan >= SCAN_EVERY_S
        if scan:
            self._last_scan = now
        new_state = self.is_service_running(scan=scan)
        self.update_menu_display(is_running=new_state)
        self.update_icon_status(new_state, self.dbus_service.wake_state
                                if new_state and self.dbus_service else "off")
        if new_state != old_state:
            logger.info(f"Service state changed: {old_state} -> {new_state}")
            if not new_state:
                self._ready_pid = None
                # Normal stops release the hotkeys themselves; a crash or a
                # SIGKILL doesn't, and F8 would stay swallowed with dictation off.
                self._release_desktop_hotkeys()
                if self.dbus_service:
                    self.dbus_service.clear_claimed_hotkeys()
                    self.dbus_service.clear_running_engine()
                    self.dbus_service.clear_recording_state()
                    self.dbus_service.clear_wake_state()
            if self.dbus_service:
                try:
                    self.dbus_service.emit_service_state(new_state)
                    logger.debug(f"Emitted D-Bus service state: {new_state}")
                except Exception as e:
                    logger.error(f"Failed to emit D-Bus service state: {e}")

        self._last_service_state = new_state
        return repeat

    def update_menu_display(self, is_running=None):
        """Show in the menu whether dictation is on, what runs and which
        preset is in use; *is_running* when it's known already."""
        if is_running is None:
            is_running = self.is_service_running()
        running = self.dbus_service.running_engine if is_running and self.dbus_service else None
        wake = self.dbus_service.wake_state if is_running and self.dbus_service else "off"
        self.menu.show_state(is_running, running, wake)

    def refresh_menu(self):
        """Rebuild the tray menu (after onboarding has changed the setup)."""
        menu = self.menu.rebuild()
        self.update_menu_display()
        self.indicator.set_menu(menu)

    # ----- tuxtalk --toggle / --start / --stop (tray/control.py) -----

    def _ready_service_pid(self):
        """The service's PID once it has said it's ready, else None. Checked
        against /proc: a report from a service since stopped counts for nothing.
        A tray started after the service missed the report; the service's
        ready file covers that."""
        from tuxtalk.service_launcher import read_ready_pid
        for pid in (self._ready_pid, read_ready_pid()):
            if pid and self._check_pid_is_service(pid):
                return pid
        return None

    def control(self, action):
        """Toggle, start or stop recording for the command line; a status
        (control.MESSAGES) for it to print. Before the service is ready the
        request waits for it, and the service is started if it isn't running."""
        from tuxtalk.tray import control
        if self.onboarding_in_progress:
            return "setup"
        if self._quitting:
            return "quitting"
        pid = self._ready_service_pid()
        if pid is None:
            status = self._waiting_start.apply(action)
            logger.info(f"Command line --{action} while the service isn't ready: {status}")
            if status == "waiting" and not self.is_service_running():
                self.start_service(None)
            return status
        self._waiting_start.take()      # nothing waits once the service is ready
        app = getattr(self.dbus_service, "app", None)
        send, status = control.act_now(action, bool(getattr(app, "is_recording", False)))
        logger.info(f"Command line --{action}: {status}")
        if send:
            self._signal_toggle(pid)
        return status

    def service_ready(self, pid):
        """The service loaded its model and acts on toggles from now on.

        *pid* comes over D-Bus, and a waiting --start sends it SIGUSR1 at
        once, which ends a process with no handler for it. So a PID that
        isn't a running dictation service (a stale report, or 0, which would
        signal the tray's own process group) is turned away before it's kept
        or takes the waiting request. This guards against mistakes, not
        attacks: every client on the session bus runs as this user and can
        signal the service itself, so the sender isn't checked (under
        Flatpak's D-Bus proxy the bus would see the proxy's PID anyway).
        """
        if pid <= 0 or not self._check_pid_is_service(pid):
            logger.info(f"Ignored a ready report for PID {pid}: not a dictation service")
            return
        self._ready_pid = pid
        logger.info(f"Dictation service is ready (PID {pid})")
        if self._waiting_start.take():
            logger.info("Starting the recording the command line asked for")
            self._signal_toggle(pid)
        if self.practice_when_ready:
            # Not on a timer: on a slow computer the model took longer to
            # load, and the key held in the practice box did nothing.
            self.practice_when_ready = False
            tours.show("first_dictation")

    @staticmethod
    def _signal_toggle(pid, sig=signal.SIGUSR1):
        """One toggle for the service: SIGUSR1 starts or stops a recording
        (app._handle_sigusr1), SIGUSR2 pauses or resumes the wake word."""
        try:
            os.kill(pid, sig)
        except (ProcessLookupError, PermissionError) as e:
            logger.warning(f"Could not reach the dictation service: {e}")

    def toggle_wake_mute(self, _widget=None):
        """Pause the wake word or resume it, in a service that's ready."""
        pid = self._ready_service_pid()
        if pid is None:
            logger.info("Wake word pause ignored: the dictation service isn't ready")
            return
        self._signal_toggle(pid, signal.SIGUSR2)

    def _release_desktop_hotkeys(self):
        """Give the hotkeys back to the desktop if no service is holding them,
        on a thread of its own: KWin can take seconds to answer, and this
        runs on GTK's thread after every stop. The thread, or None.

        Rechecked here because a service started in the meantime has claimed
        them for itself, and releasing would undo that; and again on the
        thread, right before the release, since a service can start (a quick
        Dictation on, a restart's launch) while the thread waits to run.
        """
        if self.is_service_running():
            return None
        from tuxtalk.service_launcher import find_service_pids, release_desktop_hotkeys

        def release_unless_claimed():
            if not find_service_pids():
                release_desktop_hotkeys()
        thread = threading.Thread(target=release_unless_claimed, name="release-hotkeys",
                                  daemon=True)
        thread.start()
        return thread

    def toggle_service(self, widget):
        """The Dictation item was clicked: start or stop the service. The
        status poll's set_active() only redraws it, so this is a click."""
        if widget.get_active():
            self.start_service(None)
        else:
            self.stop_service(None)

    def _emit_model_changed(self, model_name: str):
        """Tell the GNOME extension that a model/device change has committed.

        This process owns the D-Bus name the extension listens on, so the signal
        has to originate here. Best-effort: the config is already saved by the
        time this runs, so a bus problem must not fail the change itself.
        """
        if not self.dbus_service:
            return
        try:
            self.dbus_service.emit_model_changed(model_name)
            logger.info(f"Announced model change to extension: {model_name}")
        except Exception as e:
            logger.error(f"Failed to emit model change: {e}")

    def open_preferences(self, _=None, tab=None):
        """Open Preferences, on *tab* if given ("stats", "system"); the widget
        that asked, if any, comes first. Already open, it's brought forward
        on *tab* instead: doing nothing looked like Preferences failed to
        open when it was behind other windows."""
        try:
            if self._preferences_open():
                from tuxtalk.prefs import ipc as prefs_ipc
                pid = prefs_ipc.running_pid()
                if pid and prefs_ipc.bring_to_front(pid, tab):
                    logger.info("Preferences already open; brought it to the front")
                    return
                # Still starting, or closing: a new one brings the starting
                # window forward on *tab*, or opens once the closing one has
                # gone (prefs._acquire_prefs_singleton). Doing nothing lost the click.
            from tuxtalk.service_launcher import launch_preferences
            self.preferences_process = launch_preferences(tab)
            logger.info("Opened preferences" + (f" ({tab} tab)" if tab else ""))
        except Exception as e:
            logger.error(f"Failed to open preferences: {e}")

    def open_transcribe_window(self, _=None):
        """Open Transcribe a File (transcribe_window.py), its own process."""
        try:
            from tuxtalk.service_launcher import launch_transcribe_window
            launch_transcribe_window()
        except Exception as e:
            logger.error(f"Failed to open Transcribe a File: {e}")
        return False

    def show_menu_window(self, _=None):
        """TuxTalk's menu as a window (tray/menu_window.py): what opening TuxTalk
        again from the app list shows. On plain GNOME without the extension
        there's no tray, so this is the only menu there is."""
        try:
            if self._menu_window is not None:
                self._menu_window.present()
                return False
            from tuxtalk.desktop import detect as desktop_detect, extension_helper
            from tuxtalk.tray.menu_window import MenuWindow
            extension_on = extension_helper.is_extension_enabled()
            no_tray = not extension_on and not desktop_detect.tray_host_available()
            self._menu_window = MenuWindow(
                self, no_tray=no_tray,
                extension_installed=extension_helper.is_extension_installed(),
                offer_extension=desktop_detect.is_gnome())
            logger.info("Opened the menu window" + (" (no system tray here)" if no_tray else ""))
        except Exception as e:
            logger.error(f"Failed to open the menu window: {e}", exc_info=True)
        return False  # one-shot when scheduled through GLib.idle_add

    def open_window(self, name):
        """Open a window by its command-line name (tuxtalk --open NAME, and
        the launcher's right-click shortcuts; see control.OPEN_METHODS)."""
        if self._quitting:
            return False
        actions = {
            "menu": self.show_menu_window,
            "preferences": lambda: self.open_preferences(None),
            "transcribe": self.open_transcribe_window,
            "fix-word": lambda: self.show_fix_word_dialog(0),
            "help": lambda: self.show_help(None),
        }
        action = actions.get(name)
        if action is None:
            logger.info(f"Ignoring unknown window {name!r}")
        else:
            logger.info(f"Opening {name} (asked from the command line or the launcher)")
            action()
        return False  # one-shot when scheduled through GLib

    def show_menu_window_if_no_tray(self):
        """After first-run setup: with no tray and no extension running, the
        user would see no menu at all, so show the menu window once."""
        if self._quitting:
            return False
        try:
            from tuxtalk.desktop import detect as desktop_detect, extension_helper
            if extension_helper.is_extension_enabled() or desktop_detect.tray_host_available():
                return False
            logger.info("No system tray and no extension running: showing the menu window")
            self.show_menu_window()
        except Exception as e:      # unknown: no menu window forced on a desktop with a tray
            logger.info(f"Could not check for a system tray: {e}")
        return False

    def show_help(self, _):
        """Show help dialog with TuxTalk features and instructions."""
        from tuxtalk.help.dialog import show_help_dialog
        show_help_dialog()

    def show_voice_commands(self, _):
        """Show voice commands quick reference popup."""
        from tuxtalk.help.voice_commands_dialog import show_voice_commands_dialog
        show_voice_commands_dialog()

    def show_about_dialog(self, _):
        """Open About TuxTalk (help/about_dialog.py)."""
        from tuxtalk.help.about_dialog import show_about_dialog
        show_about_dialog()

    def check_for_updates_clicked(self, _):
        """Check for Updates in the menu (update_ui.check_from_menu)."""
        update_ui.check_from_menu(self._show_update_result_dialog, lambda: self._quitting)

    def _show_update_result_dialog(self, result):
        """What an update check found, with Download & Install where this
        install can take the update itself (update_ui.show_update_result)."""
        update_ui.show_update_result(result, self._download_update,
                                     self._download_and_install_package)

    def _download_update(self, release):
        """Download & Install for a self-managed AppImage, then restart onto
        it. Nothing once Quit has begun, and nothing installed if Quit began
        during the download; an install under way finishes (_install_not_cut_off)."""
        if self._quitting:
            return
        update_ui.run_appimage_update(release, self.restart_app,
                                      quitting=lambda: self._quitting,
                                      run_install=self._install_not_cut_off)

    def _download_and_install_package(self, release, install_type):
        """Download the correct .rpm/.deb and install it as root via pkexec,
        then offer to restart. Delegates to the shared update_ui flow."""
        if self._quitting:
            return
        update_ui.run_package_update(release, install_type, self.restart_app,
                                     quitting=lambda: self._quitting)

    def auto_check_for_updates(self):
        """The once-a-day update check at start-up (update_ui)."""
        return update_ui.auto_check_for_updates(self._daily_check_found,
                                                lambda: self._quitting)

    def show_fix_word_dialog(self, index=0):
        """Open Fix a Word on recent dictation *index* (0 = newest).

        Also reached from the GNOME extension over D-Bus (FixWordInDictation).
        The fix is saved as a custom voice command; see vocabulary.py.
        """
        from tuxtalk.fix_word_dialog import show_fix_word_dialog
        show_fix_word_dialog(index, copy_text=copy_dictation)
        return False  # one-shot when scheduled through GLib.idle_add


def main():
    """The tray process: what comes before the tray (the command line, the
    single-instance lock, an old install adopted), the tray, then first-run
    setup or the dictation service, and GTK's main loop."""
    from tuxtalk.desktop import identity as desktop_identity
    desktop_identity.apply()        # TuxTalk's icon on its windows, not KDE's generic one
    ui_style.prepare_windows()   # emoji that show, buttons clear of panels and docks
    command, open_window = _handle_command_line()

    # Before anything opens the shared D-Bus connection: one opened without
    # the GLib main loop can't export the tray's D-Bus service later.
    try:
        import dbus.mainloop.glib
        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    except ImportError:
        pass
    tray_instance.acquire()

    # An old TalkType Flatpak can't see the lock above and would type every
    # dictation twice. Checked on a thread so a slow flatpak never delays the tray.
    threading.Thread(target=startup_notices.handle_old_talktype_flatpak, daemon=True).start()
    _adopt_old_install()
    from tuxtalk import USING_BUNDLED_OPENSSL
    if USING_BUNDLED_OPENSSL:
        logger.info("The system has no OpenSSL 3; downloads use TuxTalk's own copy")

    # A copy of the settings to roll back to (Preferences → System →
    # Earlier settings), taken before this version touches them.
    from tuxtalk.settings_backup import recover_cut_off_restore, snapshot_if_changed
    recover_cut_off_restore()   # a restore killed between its files
    snapshot_if_changed()

    from tuxtalk.hotkeys.ydotoold_leftovers import retire_ydotoold
    retire_ydotoold()       # what TuxTalk typed through until 0.18
    from tuxtalk.engines.cuda_download import recover_cut_off_install
    recover_cut_off_install()   # before the service loads CUDA
    from tuxtalk.desktop import extension_helper
    extension_helper.recover_cut_off_install()     # GNOME's menu, cut off mid-update
    from tuxtalk.engines.cuda_helper import remove_pytorch_link, remove_unused_cudnn
    remove_unused_cudnn()   # downloaded with CUDA until 0.19
    remove_pytorch_link()   # made with the CUDA preload until 0.19

    tray = DictationTray()
    tray.quit_on_sigterm()

    # "Update Complete!", the rename notice, the better AI model and the
    # accessibility question, once the tray is up.
    GLib.timeout_add(500, startup_notices.show_after_start, tray.restart_if_on)

    # A first-run hotkey test that was killed mid-way leaves GNOME's Alt+F8 and
    # Alt+F7 cleared; put them back.
    try:
        from tuxtalk.shortcuts.gnome_keybindings import restore_left_over
        restore_left_over()
    except Exception as e:
        logger.info(f"Could not check GNOME keybindings: {e}")

    try:
        from tuxtalk.first_run import marker as first_run_marker
        if first_run_marker.is_first_run():
            _start_first_run(tray, command)
        else:
            _start_normally(tray, command, open_window)
    except Exception:
        # A bug, never an expected failure: its traceback goes to the log.
        # Dictation still starts, unless the welcome screen is up.
        logger.exception("Starting the first run or the service failed")
        if not tray.onboarding_in_progress:
            tray._auto_start_service(1000)

    Gtk.main()


def _handle_command_line():
    """tuxtalk --toggle/--start/--stop and --open NAME/--quit (tray/control.py;
    the last two are the launcher's right-click shortcuts). With TuxTalk
    running these ask it and exit; otherwise this process starts TuxTalk and
    they wait for it. (The recording asked for, the window to open), either
    None."""
    from tuxtalk.tray import control
    command = control.parse_action(sys.argv[1:])
    if command:
        tray_instance.run_command_line(command)
    open_window = control.parse_open(sys.argv[1:])
    if open_window:
        tray_instance.open_from_command_line(open_window)
    return command, open_window


def _adopt_old_install():
    """What the TalkType -> TuxTalk rename did and still has to do: its log
    lines, the old launchers moved and repinned, then the menu entries this
    version needs. Outside a Flatpak, whose launchers its package owns."""
    # The folder move ran at package import, before any logger existed;
    # record what it did now (see install/rename_migration.py).
    def log(lines):
        for line in lines:
            failed = rename_migration.FAILED in line
            (logger.warning if failed else logger.info)(f"Rename to TuxTalk: {line}")
    log(MIGRATION_LOG)
    if os.environ.get("FLATPAK_ID"):
        return
    try:
        log(rename_migration.adopt_old_install(dev=config.DEV_MODE))
        # A dock or favourites list that pinned the old menu entry would
        # show a blank icon; rename those once (a marker file records it).
        marker = os.path.join(os.path.dirname(config.CONFIG_PATH), ".launchers-renamed")
        log(rename_migration.repin_launchers(marker))
    except Exception as e:      # never stop the tray from starting
        logger.warning(f"Rename to TuxTalk: could not move the launchers: {e}")
    # After the rename, which treats an existing tuxtalk.desktop as done.
    from tuxtalk.install.desktop_launcher import add_launcher_actions, create_hidden_desktop_entry
    create_hidden_desktop_entry()   # TuxTalk's icon on first-run windows
    add_launcher_actions()          # right-click shortcuts for older launchers


def _start_first_run(tray, command):
    """First run: the welcome screens once no dictation service runs, and
    the service only after them."""
    logger.info("First run detected - starting onboarding")
    if command:
        from tuxtalk.tray import control
        control.report("setup")     # the welcome screens come first
    # Set flag BEFORE scheduling to prevent any auto-start during onboarding
    tray.onboarding_in_progress = True
    tray.onboard_once_service_gone(lambda: _show_first_run_setup(tray))


def _show_first_run_setup(tray):
    """The welcome screens with all setup options, then what their answer
    asks for. An error in onboarding still starts the service, and the
    welcome comes back next launch. False, for its GLib timer."""
    try:
        from tuxtalk.first_run.setup import show_welcome_and_install
        result = show_welcome_and_install()
    except Exception:
        logger.error("Onboarding failed", exc_info=True)
        result = None
    _finish_first_run(tray, result)
    return False


def _finish_first_run(tray, result):
    """After the welcome screens (*result*, None when they failed): setup
    marked done if it was finished, the menu rebuilt and the service
    started; or quit, when the welcome was closed or the desktop can't
    give TuxTalk a hotkey."""
    # Unsupported desktop (no GlobalShortcuts portal): the user can only
    # quit — the app cannot function here, so exit instead of starting a
    # dead service. First run is left unmarked so a later install on a
    # supported desktop still onboards.
    if result and result.get('quit'):
        logger.info("Onboarding: dictation hotkey unsupported on this desktop - quitting")
        tray.quit_app(None)
        return
    # Closed (the X, Escape) before "Set it up": no hotkey is listened for
    # until setup is done, so a TuxTalk left running would only look broken,
    # and opening it again would show its menu, not the welcome.
    if result is not None and not result.get('continue'):
        logger.info("Welcome closed before setup - quitting; it shows again next launch")
        from tuxtalk.ui.notify import notify
        notify(tr("TuxTalk setup isn't finished"),
               tr("Open TuxTalk again to finish setting it up."))
        tray.quit_app(None)
        return

    # Only mark first run complete if user completed the wizard
    if result and result.get('continue'):
        from tuxtalk.first_run import marker as first_run_marker
        try:
            first_run_marker.mark_first_run_complete()
        except Exception as e:
            logger.error(f"Failed to mark first run complete: {e}")
        whats_new.mark_seen()       # a new user's first day: hold the key, talk, let go
        # No tray and no extension running yet: without this
        # the user would see no menu at all.
        GLib.timeout_add(2500, tray.show_menu_window_if_no_tray)
        tray.practice_when_ready = bool(result.get("practice"))
        # Once the service below is starting, so nothing waits on its answer,
        # and after KDE's notification help (first_run_setup, at 3 s).
        GLib.timeout_add(6000, startup_notices.offer_a11y_switch_after_setup)
    else:
        logger.info("Onboarding failed - starting anyway; it shows again next launch")

    # Refresh menu after installations
    tray.refresh_menu()

    # Onboarding complete - NOW allow service to start
    tray.onboarding_in_progress = False
    logger.info("Onboarding complete - starting service")

    # Refresh KDE menu cache so TuxTalk shows in start menu immediately
    # This must run AFTER the .desktop file is created by the welcome dialog.
    # On a thread: the rebuild can take seconds and would freeze the menu.
    threading.Thread(target=menu_cache.refresh_menu_cache, daemon=True).start()

    tray._auto_start_service(500)


def _start_normally(tray, command, open_window):
    """Not the first run: the service starts at once, then the recording
    (*command*) or window (*open_window*) the command line asked for, and
    the daily update check after a delay."""
    logger.info("Not first run - auto-starting service")
    # A login entry from setups before 0.10.1 may still launch an old
    # AppImage from Downloads; point it at the installed copy.
    # Older entries also still carry a stale description.
    try:
        from tuxtalk.install.autostart import (move_entry_to_config_home,
                                               refresh_autostart_comment, repair_source_autostart,
                                               repair_stale_appimage_autostart)
        from tuxtalk.install.desktop_launcher import repair_source_launcher, repair_stale_launcher
        move_entry_to_config_home()     # older versions ignored XDG_CONFIG_HOME
        repair_stale_appimage_autostart()
        repair_stale_launcher()     # first run's copy failed, an update put it there
        # A source install's entries may start a deleted AppImage or a moved venv.
        repair_source_autostart()
        repair_source_launcher()
        refresh_autostart_comment()
    except Exception as e:
        logger.info(f"Could not check the login entry: {e}")
    if command:
        # The auto-start below starts the service; the recording
        # waits until its model is loaded.
        from tuxtalk.tray import control
        status = tray._waiting_start.apply(command)
        logger.info(f"Started with --{command}: {status}")
        control.report(status)
    tray._auto_start_service(1000)
    if open_window:
        # Started by --open (a launcher shortcut) with nothing running.
        GLib.timeout_add(1500, tray.open_window, open_window)
    # Check for updates after a delay (don't interfere with startup)
    GLib.timeout_add(5000, tray.auto_check_for_updates)

