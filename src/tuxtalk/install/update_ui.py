"""Updating TuxTalk from its windows: the tray's Check for Updates and its
once-a-day check, the Update Available window, and the two ways an update
goes in, shared with Preferences → System so both behave the same.

A self-managed AppImage is downloaded and swapped in place; one appimg
installed is updated through appimg, which keeps it. A package
(.rpm/.deb) install gets the release's package, installed as root via pkexec
(the desktop's PolicyKit password prompt) so it goes through the system
package manager: dependencies resolved, package database kept correct.
"""
import threading

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib  # noqa: E402
from tuxtalk.dbus_names import DBUS_INTERFACE, DBUS_NAME, DBUS_PATH  # noqa: E402
from tuxtalk.i18n import tr  # noqa: E402
from tuxtalk.ui.message_box import message_dialog, show_message  # noqa: E402

from tuxtalk.install import (appimg, installation, source_install, update_checker,  # noqa: E402
                             update_install, upgrade_watch)
from tuxtalk.help import notes_text
from tuxtalk.logger import setup_logger  # noqa: E402
from tuxtalk.ui.progress_window import run_with_progress  # noqa: E402

logger = setup_logger(__name__)

DOWNLOAD_FAILED = tr("The download could not be completed")
UNEXPECTED = tr("Something TuxTalk didn't expect went wrong; the log has the details.")


def get_update_guidance(install_type: str, latest_version: str, *,
                        owner=installation.system_package) -> dict:
    """How to update a given install type. Returns a dict with:
      update_method: 'appimage_swap' (download+swap the AppImage in place),
                     'pkexec_package' (download the .rpm/.deb, install as root
                     via a PolicyKit password prompt), or 'manual' (show the
                     command; the app can't do it safely).
      can_auto_update: True for appimage_swap and pkexec_package.
      message: user-facing text. command: copy-paste command for manual.
    """
    v = latest_version
    # A package pacman owns: from the AUR, mostly, but a repository's or
    # the user's own PKGBUILD's are owned the same way.
    pacman_package = owner() if install_type == "system" else None
    appimg_entry = appimg.running_entry() if install_type == "appimage" else None
    if install_type == "appimage" and not appimg_entry:
        return {"update_method": "appimage_swap", "can_auto_update": True,
                "message": tr("TuxTalk {version} is available.").format(version=v),
                "command": None}
    if install_type in ("rpm", "deb"):
        return {"update_method": "pkexec_package", "can_auto_update": True,
                "message": tr("TuxTalk {version} is available. TuxTalk can download and install "
                              "it for you — your system will ask for your password to complete "
                              "the install.").format(version=v),
                "command": None}
    if appimg_entry:
        # Installed in TuxTalk's own place, the update would leave appimg's
        # copy behind, untracked.
        cmd = appimg.update_command(appimg_entry)
        msg = tr("TuxTalk {version} is available. You installed it with appimg, so update it with "
                 "appimg:").format(version=v)
    elif install_type == "aur":
        cmd = "yay -S tuxtalk-appimage   # or: paru -S tuxtalk-appimage"
        msg = tr("TuxTalk {version} is available. You installed from the AUR — update with your "
                 "AUR helper:").format(version=v)
    elif install_type == "flatpak":
        from tuxtalk.config import APP_ID
        cmd = f"flatpak update {APP_ID}"
        msg = tr("TuxTalk {version} is available. Update through Flatpak (your software center "
                 "may also update it automatically):").format(version=v)
    elif install_type == "source" and source_install.in_venv():
        cmd = source_install.update_command(v)
        msg = tr("TuxTalk {version} is available. You installed it from its source code. Quit "
                 "TuxTalk, run this in a terminal, then open TuxTalk again:").format(version=v)
    elif install_type == "source":
        # pip outside a venv: no pip of this prefix to name, and only the
        # user knows whether it was --user, sudo or something else.
        cmd = None
        msg = tr("TuxTalk {version} is available. Quit TuxTalk, update it the way you installed "
                 "it, then open TuxTalk again.").format(version=v)
    elif pacman_package:
        # Like a source install, the update replaces the files a running
        # TuxTalk still imports from.
        cmd = f"yay -S {pacman_package}   # or: paru -S {pacman_package}"
        msg = tr("TuxTalk {version} is available. Quit TuxTalk, update its {package} package, "
                 "then open TuxTalk again. Installed from the AUR, run this in a terminal:").format(
                     version=v, package=pacman_package)
    elif install_type == "dev":
        cmd = "git pull   # in your TuxTalk project folder"
        msg = tr("TuxTalk {version} is available. You're running the development version — update "
                 "with git:").format(version=v)
    elif install_type == "system":      # no package pacman knows owns it
        cmd = None
        msg = tr("TuxTalk {version} is available. Quit TuxTalk, update it with the package "
                 "manager you installed it with, then open TuxTalk again.").format(version=v)
    else:  # 'package' / unknown
        cmd = None
        msg = tr("TuxTalk {version} is available. Please update using your system's package "
                 "manager, or download it from the release page.").format(version=v)
    return {"update_method": "manual", "can_auto_update": False,
            "message": msg, "command": cmd}


def download_failure(last_said):
    """Why a download failed, from what download_update said last (a
    checksum that doesn't match, a lost connection): it says why only
    through its progress messages."""
    return f"{last_said.rstrip('.!') or DOWNLOAD_FAILED}."


def check_from_menu(show_result, quitting=lambda: False):
    """Check for Updates in the tray's menu: "Checking for Updates..." while
    GitHub is asked on a thread, then *show_result(result)* on GTK's thread,
    or "Update Check Failed". Nothing once *quitting()*: the check can
    outlast a Quit."""
    progress_dialog = message_dialog(closable=False, message_type=Gtk.MessageType.INFO,
                                     buttons=Gtk.ButtonsType.NONE,
                                     text=tr("Checking for Updates..."))
    progress_dialog.format_secondary_text(tr("Connecting to GitHub..."))
    progress_dialog.set_position(Gtk.WindowPosition.CENTER)
    progress_dialog.set_keep_above(True)
    progress_dialog.show_all()

    def answered(result):
        progress_dialog.destroy()
        if quitting():
            return False
        if result and result.get("success"):
            show_result(result)
        else:
            _error(result.get("error", tr("Unknown error")) if result else tr("Unknown error"),
                   title=tr("Update Check Failed"))
        return False

    def check():
        try:
            result = update_checker.check_for_updates()
        except Exception as e:
            logger.error(f"Update check raised: {e}", exc_info=True)
            result = {"success": False, "error": str(e)}
        r = result or {}
        logger.debug(f"Update check done: success={r.get('success')}, "
                     f"update_available={r.get('update_available')}, error={r.get('error')}")
        GLib.idle_add(answered, result)

    threading.Thread(target=check, daemon=True).start()


# A daily check that failed (Wi-Fi not up yet at login, GitHub limiting
# checks) tries again this much later, at most this many times.
RETRY_S = 60 * 60
RETRIES = 3


def auto_check_for_updates(show_result, quitting=lambda: False, retries=RETRIES):
    """The once-a-day check at start-up, when it's on, on a thread: an app
    update goes to *show_result(result)*, which opens the window Check for
    Updates does or installs it (tray/self_update.py), and an extension
    update is a notification, also when it comes with an app update. Only a
    check that got an answer counts as today's; one that didn't tries again
    in an hour, *retries* times. False, for its GLib timer."""
    from tuxtalk.config import load_config, record_update_check
    config = load_config()
    if not config.auto_check_updates:
        logger.debug("Auto-update check disabled in config")
        return False
    if not update_checker.should_check_today(config.last_update_check):
        logger.debug("Already checked for updates today")
        return False
    logger.info("Auto-checking for updates...")

    def show(result):
        if not quitting():
            show_result(result)
        return False

    def try_again():
        if not quitting():
            auto_check_for_updates(show_result, quitting, retries - 1)
        return False

    def check():
        """On its own thread: ask GitHub, note when, and hand on what's new."""
        try:
            result = update_checker.check_for_updates()
            if not (result and result.get("success")):
                error = (result or {}).get("error", "unknown")
                if retries > 0 and not quitting():
                    logger.info(f"Update check failed ({error}); trying again in an hour")
                    GLib.timeout_add_seconds(RETRY_S, try_again)
                else:
                    logger.info(f"Update check failed: {error}")
                return
            # Saved against a fresh read (`config` is from before the ~30 s
            # check) and on GTK's thread, where the tray saves its own
            # settings: neither undoes a change made meanwhile.
            GLib.idle_add(record_update_check, update_checker.get_current_timestamp())
            if result.get("update_available", False):
                GLib.idle_add(show, result)
            # Its own check: that window offers only the app, and an update
            # from an older release usually brings both.
            if result.get("extension_update", False):
                GLib.idle_add(extension_update_notice)
            if not (result.get("update_available") or result.get("extension_update")):
                logger.info("No updates available")
        except Exception as e:
            logger.error(f"Error in auto-update check: {e}")

    threading.Thread(target=check, daemon=True).start()
    return False


def extension_update_notice():
    """Tell the user a GNOME extension update is out. Check for Updates
    covers only the app, so point to the tab that installs it."""
    from tuxtalk.ui.notify import notify
    notify(tr("GNOME extension update available"),
           tr("Open Preferences → System and click Check for Updates, then Update "
              "Extension."))
    logger.info("Showed extension update notification")
    return False


def show_update_result(result, install_appimage, install_package):
    """What an update check found for the app itself: "You're Up to Date!",
    or Update Available with the release notes and how this install updates.
    Download & Install calls *install_appimage(release)* or
    *install_package(release, install_type)*. GNOME extension updates are
    installed from Preferences → System instead."""
    if not result.get("update_available", False):
        show_message(None, Gtk.MessageType.INFO, tr("You're Up to Date!"),
                     tr("<b>TuxTalk {version}</b> is the latest version.").format(
                         version=result.get('current_version', '?')),
                     keep_above=True, markup=True, wait=False)
        return
    release = result.get("release", {})
    # How TuxTalk was installed decides HOW to update: an AppImage is swapped
    # in place, a .deb or .rpm is downloaded and installed with the password,
    # and the AUR, Flatpak and source installs get the command to run, never
    # an AppImage (which fails there, e.g. missing libfuse.so.2).
    install_type = installation.get_install_type()
    guidance = get_update_guidance(install_type, result.get("latest_version", "unknown"))

    # NON-modal and NOT keep-above on purpose: the auto-check pops this on
    # launch, and a modal, always-on-top dialog grabs input and floats over
    # the About/Help/Voice windows so they open hidden behind it. The
    # Preferences window works precisely because it is neither.
    dialog = Gtk.Dialog(title=tr("Update Available"))
    dialog.set_default_size(450, 350)
    dialog.set_position(Gtk.WindowPosition.CENTER)
    content = dialog.get_content_area()
    content.set_spacing(10)
    content.set_margin_start(15)
    content.set_margin_end(15)
    content.set_margin_top(15)
    content.set_margin_bottom(10)
    _update_heading(content, result.get("current_version", "unknown"),
                    result.get("latest_version", "unknown"))
    if not guidance["can_auto_update"]:
        _how_to_update(content, guidance)
    if release.get("body"):
        notes_label = Gtk.Label(label=tr("Release Notes:"))
        notes_label.set_halign(Gtk.Align.START)
        notes_label.set_margin_top(10)
        content.pack_start(notes_label, False, False, 0)
        content.pack_start(notes_text.scrolled_notes(release["body"])[0], True, True, 0)
    _update_buttons(dialog, guidance["update_method"], release)

    # Non-blocking rather than run(), as in About: a nested loop from a tray
    # menu callback can fail to map the window on Wayland.
    def on_response(dlg, response):
        dlg.destroy()
        if response == Gtk.ResponseType.ACCEPT:
            update_checker.open_release_page(release.get("html_url", ""))
        elif response == Gtk.ResponseType.YES:
            install_appimage(release)
        elif response == Gtk.ResponseType.APPLY:
            install_package(release, install_type)
    dialog.connect("response", on_response)
    dialog.show_all()
    dialog.present()


def _update_heading(content, current, latest):
    """"Update Available!" and the versions, from *current* to *latest*."""
    header = Gtk.Label()
    header.set_markup("<big><b>" + tr("Update Available!") + "</b></big>")
    header.set_halign(Gtk.Align.START)
    content.pack_start(header, False, False, 0)
    version_label = Gtk.Label()
    version_label.set_markup(f"<b>TuxTalk:</b> {current} → <b>{latest}</b>")
    version_label.set_halign(Gtk.Align.START)
    content.pack_start(version_label, False, False, 5)


def _how_to_update(content, guidance):
    """For every install TuxTalk doesn't update itself (a package, the AUR,
    Flatpak, a source install, a checkout): how, and the exact command when
    there is one, selectable to copy."""
    how_label = Gtk.Label()
    how_label.set_line_wrap(True)
    how_label.set_halign(Gtk.Align.START)
    how_label.set_markup(guidance["message"])
    content.pack_start(how_label, False, False, 5)
    if guidance.get("command"):
        cmd_entry = Gtk.Entry()
        cmd_entry.set_text(guidance["command"])
        cmd_entry.set_editable(False)
        cmd_entry.get_style_context().add_class("monospace")
        # A screen reader names it by this: no label sits beside it.
        cmd_entry.get_accessible().set_name(tr("Command to update TuxTalk"))
        content.pack_start(cmd_entry, False, False, 0)


def _update_buttons(dialog, method, release):
    """Close, View on GitHub, and Download & Install where this install can
    take the update itself, which is then the highlighted button: YES swaps
    in the AppImage (appimage_swap), APPLY installs the .rpm/.deb as root
    (pkexec_package). Otherwise (manual) View on GitHub is highlighted."""
    dialog.add_button(tr("Close"), Gtk.ResponseType.CLOSE)
    view_btn = (dialog.add_button(tr("View on GitHub"), Gtk.ResponseType.ACCEPT)
                if release.get("html_url") else None)
    if method == "appimage_swap" and release.get("appimage_url"):
        suggested = dialog.add_button(tr("Download & Install"), Gtk.ResponseType.YES)
    elif method == "pkexec_package":
        suggested = dialog.add_button(tr("Download & Install"), Gtk.ResponseType.APPLY)
    else:
        suggested = view_btn
    if suggested is not None:
        suggested.get_style_context().add_class("suggested-action")


def run_appimage_update(release, restart, *, parent=None, failed=None,
                        quitting=lambda: False, run_install=None, done=lambda: None):
    """Download *release*'s AppImage (checked against the release's
    SHA256SUMS.txt) and install it, behind a progress
    window over *parent* (None: from the tray) that can't be closed
    meanwhile; then *restart()* onto it, or say why it didn't go in, also to
    *failed(message)*. Nothing is installed once *quitting()*, and nothing
    said. *run_install(install)* runs the install: the tray's lets a Quit
    wait for an install under way. *done()* runs first when it's over,
    whatever the outcome. Only for a release with an AppImage."""
    def work(progress):
        """On its own thread: the download, then the install; (installed, why not)."""
        said = [""]

        def reporting(message, percent):
            # The download fills the bar to 90 %, the install the rest.
            said[0] = message
            progress(message, percent * 9 // 10)
        downloaded = update_install.download_update(
            release["appimage_url"], release.get("appimage_name", "TuxTalk-update.AppImage"),
            reporting, checksums_url=release.get("checksums_url"))
        if not downloaded:
            return False, download_failure(said[0])
        if quitting():
            return False, None

        def install():
            return update_install.install_appimage_update(downloaded, progress)
        return run_install(install) if run_install else install()

    def finish(result):
        done()
        success, message = result or (False, UNEXPECTED)
        logger.info(f"AppImage update: installed={success}, {message}")
        if success:
            restart()
        elif message and not quitting():
            if failed:
                failed(message)
            show_message(parent, Gtk.MessageType.ERROR, tr("Update Failed"),
                         message + "\n\n" + tr("You can try again or download the update "
                                                 "manually from GitHub."),
                         keep_above=parent is None)

    run_with_progress(parent, tr("Updating TuxTalk"), tr("Starting download..."), work, finish)


def _set_margins(widget, value):
    widget.set_margin_start(value)
    widget.set_margin_end(value)
    widget.set_margin_top(value)
    widget.set_margin_bottom(value)


def run_package_update(release, install_type, restart=None, *, quitting=lambda: False,
                       done=lambda: None, holding=""):
    """Download + pkexec-install the .rpm/.deb for `install_type`, then offer to
    restart. Shows its own progress and result dialogs. Call from the GTK thread.

    restart: called when the user clicks "Restart Now". The tray passes
    its restart_app (clean detached relaunch + quit_app); Preferences passes
    restart_via_tray, which asks the tray to do the same. If None, the dialog
    tells the user to reopen TuxTalk instead. *quitting* says when TuxTalk
    began quitting meanwhile: then nothing is installed after the download,
    and no result is shown (an install already started finishes). *done()*
    runs on the GTK thread once no installer it started still runs, whatever
    the outcome: after the result for one left to finish in the background,
    which then says that *holding* (the window done() lets go) stays locked
    until then."""
    url, filename = update_install.get_package_asset(release, install_type)
    if not url:
        done()
        _error(tr("This release has no package for your install type.\n"
                  "Please update from the GitHub release page."))
        return

    installing = []         # set once the installer starts: it calls done() itself
    exited = []             # set once that installer has exited

    def installer_exited():
        exited.append(True)
        GLib.idle_add(done)

    def work(progress):
        """On its own thread: the download, then the install as root;
        (installed, what to say)."""
        said = ["", 0]      # the download's last words, for download_failure

        def reporting(message, percent):
            said[:] = [message, percent]
            progress(message, percent)
        try:
            downloaded = update_install.download_update(
                url, filename, reporting, checksums_url=release.get("checksums_url"))
            if not downloaded:
                return False, (download_failure(said[0]) + "\n\n"
                               + tr("Please try again or update from GitHub."))
            if quitting():
                return False, tr("TuxTalk quit before the update was installed.")
            progress(tr("Waiting for your password to install…"), said[1])
            installing.append(True)
            upgrade_watch.updater_installs(release.get("tag_name", "").lstrip("v") or None)
            return update_install.install_package_update(downloaded, install_type,
                                                         installer_exited)
        except Exception as e:
            # Caught here to name the error in the box; run_with_progress
            # would hand finish only None.
            logger.exception("Package update failed")
            return False, (tr("The update failed: {error}").format(error=e) + "\n\n"
                           + tr("Please try again or update from GitHub."))

    def finish(result):
        """On GTK's thread: the result, unless TuxTalk is quitting; an
        install that didn't go in is no longer the updater's to offer."""
        success, message = result
        if not installing:
            done()
        elif not success:
            upgrade_watch.updater_installs(None)    # the tray offers one that went in after all
        if quitting():
            return
        if success:
            installed_restart_prompt(restart)
        elif holding and installing and not exited:
            _error(message + "\n\n"
                   + tr("{window} stays locked until it's done.").format(window=holding))
        else:
            _error(message)

    run_with_progress(None, tr("Updating TuxTalk"), tr("Starting download…"), work, finish)


def installed_restart_prompt(restart=None, take_focus=True):
    """Say the update is installed and offer Restart Now or Later: after
    Download & Install, and in the tray after a package manager's
    upgrade (upgrade_watch). *take_focus* False leaves the keyboard where it
    is, for one that comes up while the user dictates."""
    done = Gtk.Dialog(title=tr("Update Installed"))
    done.set_position(Gtk.WindowPosition.CENTER)
    dc = done.get_content_area()
    _set_margins(dc, 20)
    lbl = Gtk.Label()
    lbl.set_markup(tr("<b>Update installed!</b>\n"
                      "Restart TuxTalk to use the new version."))
    lbl.set_halign(Gtk.Align.START)
    lbl.set_line_wrap(True)
    dc.pack_start(lbl, False, False, 0)
    done.add_button(tr("Later"), Gtk.ResponseType.CLOSE)
    rb = done.add_button(tr("Restart Now"), Gtk.ResponseType.OK)
    rb.get_style_context().add_class("suggested-action")

    def _resp(d, r):
        d.destroy()
        if r == Gtk.ResponseType.OK:
            if restart is not None:
                restart()
            else:
                _reopen_to_finish()
    done.connect("response", _resp)
    done.set_focus_on_map(take_focus)
    done.set_keep_above(not take_focus)     # without the keyboard it could open behind
    done.show_all()
    if take_focus:
        done.present()
    else:
        # A desktop may hand it the keyboard all the same: then no space or
        # Enter meant for another window presses Later.
        done.set_focus(None)


# How long a window waits for the tray to take a request (pass it as the
# call's timeout=): the tray's handlers only queue the work on its main
# loop, so a slower answer is a tray busy with something else, and the
# window would otherwise freeze for D-Bus's default 25 s.
TRAY_ASK_S = 5
# The tray didn't answer within TRAY_ASK_S: the request is already in its
# queue and runs once its main loop is free.
_NO_REPLY = "org.freedesktop.DBus.Error.NoReply"


def ask_tray(method) -> None:
    """Call the running tray's *method* (RestartApp, RestartIfOn), waiting
    at most TRAY_ASK_S. A tray too busy to answer in time still does it, so
    that counts as asked (said "quit and open it again", then it restarted
    anyway). Raises when the tray can't be reached or lacks the method."""
    try:
        getattr(tray_interface(), method)(timeout=TRAY_ASK_S)
    except Exception as e:
        if getattr(e, "get_dbus_name", lambda: None)() != _NO_REPLY:
            raise
        logger.info(f"The tray is busy: its {method} runs once it's free")


def tray_interface():
    """The running tray's D-Bus interface. Raises when it can't be reached.
    Without introspection: that look at the object is a call of its own,
    with D-Bus's 25 s default and no way to shorten it."""
    import dbus
    from tuxtalk import dbus_calls
    bus = dbus_calls.session()
    return dbus.Interface(bus.get_object(DBUS_NAME, DBUS_PATH, introspect=False),
                          DBUS_INTERFACE)


def restart_via_tray() -> bool:
    """Ask the running tray to restart TuxTalk into a just-installed update.

    Preferences is a separate process started by the tray, so it can't
    restart the app itself: a new tray it started would find the old one
    still holding the single-instance lock and exit, and the old dictation
    service would keep running. The tray's restart_app stops the service,
    quits (closing Preferences too) and starts the new copy.
    Returns True when the tray took the request; otherwise the user is told
    to reopen TuxTalk."""
    try:
        ask_tray("RestartApp")
        return True
    except Exception as e:
        logger.warning(f"Could not ask the tray to restart: {e}")
        _reopen_to_finish()
        return False


def _reopen_to_finish():
    """Tell the user to quit and reopen TuxTalk, when it can't restart itself."""
    show_message(None, Gtk.MessageType.INFO, tr("Update installed"),
                 tr("Please quit TuxTalk from the tray icon and open it "
                    "again to finish updating."), wait=False)


def _error(message, title=None):
    """*title* (Update Failed unless given) and *message* in an error box over
    the other windows."""
    show_message(None, Gtk.MessageType.ERROR, title or tr("Update Failed"), message,
                 keep_above=True, wait=False)
