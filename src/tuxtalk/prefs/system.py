"""Preferences, System tab: the System check (prefs/system_check.py),
checking for a new version, a backup file of the settings, the automatic
copies (settings_backup.py), and Uninstall."""
import datetime
import os
import threading

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import GLib, Gtk, Pango

from tuxtalk.install import auto_update, dnf_updates, installation, source_install
from tuxtalk.desktop.detect import is_gnome
from tuxtalk.home_paths import tilde
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.ui.message_box import show_message
from tuxtalk.prefs.system_check import SystemCheck
from tuxtalk.prefs.tab import Page, Tab, dropdown, setting, subheading
from tuxtalk.ui.progress_window import run_with_progress
from tuxtalk.ui.style import WARNING_AMBER
from tuxtalk.ui.web_links import follow_links

logger = setup_logger(__name__)


def _card(page, title, icon):
    """A card on *page* under *title*; returns the box to fill, a row a line."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=True)
    page.card(title, icon).attach(box, 0, 0, 1, 1)
    return box


def _dim(text):
    """A dim line that says what a card or part of one is for."""
    label = Gtk.Label(label=text, xalign=0)
    label.set_line_wrap(True)
    label.get_style_context().add_class("setting-description")
    return label


# When an automatic update restarts TuxTalk (tray/self_update.py).
WAITS = tr("An automatic update waits until you haven't dictated for two minutes and no TuxTalk "
           "window is open.")


def how_it_updates_text(install_type, owner=installation.system_package):
    """One line on how an install of this type updates. *owner* names the
    package a system install belongs to (the AUR's, on Arch), if one does.
    Whether Check for Updates installs a package itself is
    update_ui.get_update_guidance's decision, so the two never disagree."""
    from tuxtalk.install import update_ui
    method = update_ui.get_update_guidance(install_type, "", owner=owner)["update_method"]
    if method == "pkexec_package":
        by_hand = tr("Check for Updates installs the new .deb or .rpm through your package "
                     "manager, with your password.")
        return by_hand + " " + (
            tr("Automatic updates come through dnf, from TuxTalk's signed repository: turning "
               "them on or off asks for your password, the updates don't. TuxTalk restarts "
               "into one when you pause dictating, or asks after ten minutes.")
            if dnf_updates.possible() else
            tr("That's why updates can't install automatically here."))
    if install_type == "appimage" and method == "manual":
        return tr("Installed with appimg: update TuxTalk with appimg update.")
    if install_type == "system":
        pkg = owner()
        if pkg:
            return tr("Installed from the AUR: update with your AUR helper "
                      "(yay -S {package}).").format(package=pkg)
        return tr("Installed by your system's package manager: update TuxTalk with it.")
    if install_type == "source" and not source_install.in_venv():
        return tr("Installed from source: update it the way you installed it.")
    return {
        "appimage": tr("Updates install and TuxTalk restarts by itself.") + " " + WAITS,
        "package": tr("Installed from a package: update TuxTalk with your system's package "
                      "manager, or from the release page."),
        "source": tr("Installed from source: Check for Updates shows the command that "
                     "installs the new version."),
        "aur": tr("Installed from the AUR: update with your AUR helper (yay -S tuxtalk-appimage)."),
        "flatpak": tr("Installed as a Flatpak: update with flatpak update or your software "
                      "center."),
    }.get(install_type, tr("Development version: update with git pull."))


def _how_it_updates(install_type):
    """One dim line on how this install updates (the way it was installed
    decides), with the changelog link at its end."""
    from tuxtalk.install import update_checker
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    row.pack_start(_dim(how_it_updates_text(install_type)), False, True, 0)
    changelog_link = Gtk.LinkButton.new_with_label(
        update_checker.get_releases_url(), tr("Full changelog"))
    follow_links(changelog_link)
    changelog_link.set_valign(Gtk.Align.CENTER)
    row.pack_start(changelog_link, False, False, 0)
    return row


def _choice_settings(choice):
    """The settings the New versions dropdown's entry *choice* stands for."""
    return {"auto_check_updates": choice != "off", "auto_install_updates": choice == "install"}


class SystemTab(Tab):
    """The System tab. Loading a backup or an earlier copy closes
    Preferences and restarts dictation with the settings it brings back."""

    def _build_backup(self, vbox):
        """Backup: a file of the settings to keep or take to another computer,
        and the folder Save Backup and Load Backup open in."""
        vbox.pack_start(_dim(tr("Your settings, snippets, Your Words and stats in one "
                                "file, to keep or to load on another computer.")), False, False, 0)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        for text, handler in ((tr("Save Backup…"), self._on_save_backup_clicked),
                              (tr("Load Backup…"), self._on_load_backup_clicked)):
            button = Gtk.Button(label=text)
            button.connect("clicked", handler)
            row.pack_start(button, False, False, 0)
        self.last_backup_label = Gtk.Label(xalign=0)
        row.pack_start(self.last_backup_label, False, False, 6)
        self._show_last_backup()
        vbox.pack_start(row, False, False, 0)

        # Picked here, or taken from wherever a backup was last saved.
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        row.pack_start(Gtk.Label(label=tr("Backup folder:"), xalign=0), False, False, 0)
        self.backup_folder_label = Gtk.Label(xalign=0)
        self.backup_folder_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        row.pack_start(self.backup_folder_label, True, True, 0)
        change_btn = Gtk.Button(label=tr("Change Folder…"))
        change_btn.connect("clicked", self._on_change_backup_folder_clicked)
        row.pack_end(change_btn, False, False, 0)
        self._show_backup_folder()
        vbox.pack_start(row, False, False, 0)

    def _build_earlier(self, vbox):
        """Earlier settings, part of Backup (no line between them): the
        backups in the backup folder and the copies the tray takes when it
        starts (settings_backup.py), to go back to."""
        from tuxtalk import settings_backup
        heading = subheading(tr("Earlier settings"))
        heading.set_margin_top(10)
        vbox.pack_start(heading, False, False, 0)
        vbox.pack_start(_dim(tr("Your backups in the backup folder, and the copies TuxTalk "
                                "saves by itself when it starts (the last {count}). Go back "
                                "to one if a change or an update went wrong.").format(
                                    count=settings_backup.KEEP)), False, False, 0)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.earlier_combo = dropdown(Gtk.ComboBoxText())
        # Named by the heading above it, for a screen reader and the search.
        heading.set_mnemonic_widget(self.earlier_combo)
        self.earlier_combo.get_accessible().set_name(tr("Earlier settings"))
        row.pack_start(self.earlier_combo, False, False, 0)
        self.restore_btn = Gtk.Button(label=tr("Restore"))
        self.restore_btn.get_accessible().set_name(tr("Restore earlier settings"))
        self.restore_btn.connect("clicked", self._on_restore_earlier_clicked)
        self.restore_btn.set_valign(Gtk.Align.CENTER)       # not the dropdown's height
        row.pack_start(self.restore_btn, False, False, 0)
        vbox.pack_start(row, False, False, 0)
        self._fill_restore_list()

    def _fill_restore_list(self):
        """The Earlier settings dropdown: backup files and automatic copies,
        newest first. Refilled after Save Backup or a new backup folder."""
        from tuxtalk import settings_backup
        self._restore_points = {p.path: p for p in settings_backup.restore_points()}
        self.earlier_combo.remove_all()
        for point in self._restore_points.values():
            what = tr("your backup") if point.kind == "file" else tr("automatic")
            self.earlier_combo.append(
                point.path, f"{settings_backup.when_label(point.when)} — {what}")
        if not self._restore_points:
            self.earlier_combo.append("", tr("None yet"))
        self.earlier_combo.set_active(0)
        self.earlier_combo.set_sensitive(bool(self._restore_points))
        self.restore_btn.set_sensitive(bool(self._restore_points))

    def _show_last_backup(self):
        """'Last saved: never' in amber as a nudge, or when it was."""
        from tuxtalk import settings_backup
        when = settings_backup.last_saved()
        if when:
            self.last_backup_label.set_markup(
                '<span color="#6db896">' + tr("Last saved: {when}").format(
                    when=settings_backup.when_label(when)) + '</span>')
        else:
            self.last_backup_label.set_markup(
                f'<span color="{WARNING_AMBER}">' + tr("Last saved: never") + '</span>')

    def _pick_file(self, title, save_name=None, folder_only=False):
        """The desktop's own file dialog (a portal in the Flatpak), starting
        in the backup folder. Saves when *save_name* is given, picks a folder
        with *folder_only*, opens a file otherwise. The chosen path, or None."""
        from tuxtalk.settings_backup import backup_folder
        if folder_only:
            action = Gtk.FileChooserAction.SELECT_FOLDER
        else:
            action = Gtk.FileChooserAction.SAVE if save_name else Gtk.FileChooserAction.OPEN
        chooser = Gtk.FileChooserNative.new(title, self.window, action, None, None)
        folder = backup_folder()
        if folder:
            chooser.set_current_folder(folder)
        if not folder_only:
            zips = Gtk.FileFilter()
            zips.set_name(tr("TuxTalk backups (*.zip)"))
            zips.add_pattern("*.zip")
            chooser.add_filter(zips)
        if save_name:
            chooser.set_current_name(save_name)
            chooser.set_do_overwrite_confirmation(True)
        path = chooser.get_filename() if chooser.run() == Gtk.ResponseType.ACCEPT else None
        chooser.destroy()
        return path

    def _show_backup_folder(self):
        """Show the backup folder (home shortened to ~), or what happens
        while there isn't one yet."""
        from tuxtalk.settings_backup import backup_folder
        folder = backup_folder()
        if folder:
            self.backup_folder_label.set_text(tilde(folder))
            self.backup_folder_label.set_tooltip_text(folder)
        else:
            self.backup_folder_label.set_markup(
                tr('<span color="#888888">the folder you save your first backup to</span>'))
            self.backup_folder_label.set_tooltip_text(
                tr("Pick one now with Change Folder…, or save a backup and its folder is used"))

    def _on_change_backup_folder_clicked(self, _button):
        """Browse to a folder; saved straight away, like Save Backup itself."""
        from tuxtalk.settings_backup import set_backup_folder
        folder = self._pick_file(tr("Choose the Folder for TuxTalk Backups"), folder_only=True)
        if not folder:
            return
        try:
            set_backup_folder(folder)
        except OSError as e:
            show_message(self.window, Gtk.MessageType.ERROR, tr("The folder wasn't saved"), str(e))
            return
        self._show_backup_folder()
        self._fill_restore_list()       # the backups already in that folder

    def _on_save_backup_clicked(self, _button):
        """Save Backup…: the settings, snippets, Your Words and stats in one
        .zip, whose folder becomes the backup folder."""
        from tuxtalk import settings_backup
        name = settings_backup.suggested_name()
        path = self._pick_file(tr("Save TuxTalk Backup"), save_name=name)
        if not path:
            return
        if not path.lower().endswith(".zip"):
            path += ".zip"
            # The file dialog only asked about the name as typed, not this one.
            if os.path.exists(path) and show_message(
                    self.window, Gtk.MessageType.QUESTION, tr("Replace the existing backup?"),
                    tr("{path} already exists. Saving replaces it.").format(path=path),
                    Gtk.ButtonsType.OK_CANCEL) != Gtk.ResponseType.OK:
                return
        try:
            settings_backup.write_backup(path)
        except (settings_backup.BackupError, OSError) as e:
            show_message(self.window, Gtk.MessageType.ERROR, tr("The backup wasn't saved"), str(e))
            return
        # Saving somewhere else makes that the backup folder too, so the next
        # Save Backup and Load Backup open where this one went.
        try:
            settings_backup.set_backup_folder(os.path.dirname(path))
        except OSError as e:
            logger.warning(f"Could not remember the backup folder: {e}")
        self._show_backup_folder()
        self._show_last_backup()
        self._fill_restore_list()       # saved into the backup folder: listed now
        show_message(self.window, Gtk.MessageType.INFO, tr("Backup saved"),
                     tr("Your settings, snippets, Your Words and stats are in:\n{path}").format(
                         path=path))

    def _on_load_backup_clicked(self, _button):
        """Load Backup…: after saying when and by which version it was made,
        and asking, the backup replaces the settings (_restore_backup)."""
        from tuxtalk import settings_backup
        path = self._pick_file(tr("Load TuxTalk Backup"))
        if not path:
            return
        try:
            backup = settings_backup.read_backup(path)
        except settings_backup.BackupError as e:
            show_message(self.window, Gtk.MessageType.ERROR, tr("That file can't be loaded"),
                         str(e))
            return
        made = backup.created
        try:
            made = settings_backup.when_label(datetime.datetime.fromisoformat(made))
        except ValueError:
            pass
        removing = settings_backup.removal_note(backup)
        if show_message(
                self.window, Gtk.MessageType.QUESTION, tr("Load these settings?"),
                tr("This backup was made {when} by TuxTalk {version}.\n\n"
                   "Its settings, and the snippets and voice commands and Your Words it has, "
                   "replace yours. Its stats are added to yours. Your current settings are "
                   "kept as a copy first, so Earlier settings, on this tab, can undo this.")
                .format(when=made, version=backup.version or tr("(unknown version)"))
                + (f"\n\n{removing}" if removing else ""),
                buttons=Gtk.ButtonsType.OK_CANCEL) == Gtk.ResponseType.OK:
            self._restore_backup(backup)

    def _on_restore_earlier_clicked(self, _button):
        """Restore: go back to the copy picked in Earlier settings, after asking."""
        from tuxtalk import settings_backup
        point = self._restore_points.get(self.earlier_combo.get_active_id() or "")
        if point is None:
            return
        try:
            backup = settings_backup.read_backup(point.path, own_copy=point.kind == "auto")
        except settings_backup.BackupError as e:
            show_message(self.window, Gtk.MessageType.ERROR, tr("That copy can't be restored"),
                         str(e))
            return
        # A backup file carries stats and adds them to these; an automatic
        # copy has none, so rolling back a setting keeps today's count.
        if point.kind == "file":
            text = tr("Your settings, snippets and voice commands, and Your Words go back to how "
                      "they were {when}. Its stats are added to yours, and your current "
                      "settings are kept as a copy first.")
        else:
            text = tr("Your settings, snippets and voice commands, and Your Words go back to how "
                      "they were {when}. Your stats stay as they are, and your current "
                      "settings are kept as a copy first.")
        removing = settings_backup.removal_note(backup)
        if show_message(
                self.window, Gtk.MessageType.QUESTION, tr("Go back to these settings?"),
                text.format(when=settings_backup.when_label(point.when))
                + (f"\n\n{removing}" if removing else ""),
                buttons=Gtk.ButtonsType.OK_CANCEL) == Gtk.ResponseType.OK:
            self._restore_backup(backup)

    def _restore_backup(self, backup):
        """Put *backup* in place, restart dictation on it, and close without
        saving: this window's own copy of the settings is now out of date and
        would overwrite what was just restored."""
        from tuxtalk import settings_backup
        try:
            notes = settings_backup.restore(backup)
        except (OSError, settings_backup.BackupError) as e:
            show_message(self.window, Gtk.MessageType.ERROR, tr("The settings weren't restored"),
                         str(e))
            return
        show_message(self.window, Gtk.MessageType.INFO, tr("Settings restored"),
                     "\n\n".join(notes + [tr("Dictation restarts with them now, and Preferences "
                                              "closes. Open it again to see them.")]))
        if not self.win.restart_service():
            show_message(self.window, Gtk.MessageType.WARNING, tr("Dictation didn't restart"),
                         tr("Use Restart Service in the tray menu to start it with the "
                            "restored settings."))
        self.win.on_cancel(None)

    def build(self):
        """The tab's page: a card each for the System check, Updates, Backup
        and Uninstall. The Update Status box appears once a check has run."""
        page = Page()
        self.system_check = SystemCheck(self.win)
        self.system_check.build(page.card(tr("System check"), "🩺"), 0)
        updates = _card(page, tr("Updates"), "🔄")
        self._build_version_row(updates)
        self._build_update_status(updates)
        self._build_update_choice(updates)
        install_type = installation.get_install_type()
        updates.pack_start(_how_it_updates(install_type), False, False, 0)
        backup = _card(page, tr("Backup"), "💾")
        self._build_backup(backup)
        self._build_earlier(backup)
        # A Flatpak is removed another way. The development version shows it
        # too, so the tab looks as users see it; there the button only says
        # it doesn't apply (uninstall.run).
        if install_type != "flatpak":
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.pack_start(_dim(tr("Remove TuxTalk and everything it set up on this computer.")),
                           True, True, 0)
            uninstall_btn = Gtk.Button(label=tr("Uninstall TuxTalk\u2026"))
            uninstall_btn.connect("clicked", self._on_uninstall_clicked)
            uninstall_btn.set_valign(Gtk.Align.CENTER)      # the line beside it may wrap
            row.pack_end(uninstall_btn, False, False, 0)
            _card(page, tr("Uninstall"), "🗑️").pack_start(row, False, False, 0)
        return page

    def _build_update_choice(self, vbox):
        """What happens to a new version: one dropdown over auto_check_updates
        and auto_install_updates. Installing it automatically is there only
        where this install can (auto_update.possible); _how_it_updates says why not."""
        self.updates_combo = dropdown(Gtk.ComboBoxText())
        if auto_update.possible():
            self.updates_combo.append("install", tr("Install updates automatically"))
        self.updates_combo.append("tell", tr("Tell me about updates"))
        self.updates_combo.append("off", tr("Don't check for updates"))
        self.updates_combo.set_active_id(self._update_choice())
        self.updates_combo.connect("changed", self._on_update_choice_changed)
        self.updates_combo.set_tooltip_text(
            tr("If you're told, a window says what's new and how to install it. Installed\n"
               "automatically, a notification says so afterwards. A GNOME extension update\n"
               "gets a notification either way."))
        grid = Gtk.Grid(column_spacing=16)
        setting(grid, 0, Gtk.Label(label=tr("New versions"), xalign=0),
                tr("TuxTalk looks for one once a day, when it starts."), self.updates_combo)
        vbox.pack_start(grid, False, False, 0)

    def _update_choice(self):
        """The dropdown's entry for the settings, or dnf's timer, as they are."""
        checks = self.config.get("auto_check_updates", True)
        if auto_update.chosen(checks, self.config.get("auto_install_updates", False)):
            return "install"
        return "tell" if checks else "off"

    def _on_update_choice_changed(self, combo):
        """A choice made: two settings, which Apply or OK saves. To or from
        automatic updates by dnf, the timer is switched first."""
        choice, now = combo.get_active_id(), self._update_choice()
        if choice == now:
            return
        if dnf_updates.possible() and "install" in (choice, now):
            self._held_while(lambda done: self._switch_timer(choice, done))
            return
        for key, value in _choice_settings(choice).items():
            self.update_config(key, value)

    def _switch_timer(self, choice, done):
        """Turn dnf's timer on or off for *choice*, with the password, and
        save the settings that go with it at once: Cancel can't undo it.
        *done()* once that's over. If it wasn't switched, the dropdown goes
        back to how things are."""
        def switched(ok, why):
            done()
            if ok:
                self.win.save_now(_choice_settings(choice))
                return
            self.updates_combo.set_active_id(self._update_choice())
            if why:
                show_message(self.window, Gtk.MessageType.ERROR,
                             tr("Automatic updates weren't changed"), why)

        def work():
            GLib.idle_add(switched, *dnf_updates.switch(choice == "install"))
        threading.Thread(target=work, daemon=True).start()

    def _build_version_row(self, vbox):
        """TuxTalk's version, and the extension's on GNOME, with Check for Updates."""
        from tuxtalk.install import update_checker
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        versions = f"TuxTalk {update_checker.get_current_version()}"
        if is_gnome():
            ext_version = update_checker.get_extension_version()
            versions += "  ·  " + (tr("GNOME extension {version}").format(version=ext_version)
                                   if ext_version is not None
                                   else tr("GNOME extension not installed"))
        row.pack_start(Gtk.Label(label=versions, xalign=0), True, True, 0)
        check_btn = Gtk.Button(label=tr("Check for Updates"))
        check_btn.connect("clicked", self._on_check_updates_clicked)
        row.pack_end(check_btn, False, False, 0)
        vbox.pack_start(row, False, False, 0)

    def _build_update_status(self, vbox):
        """The result of a check, with its Download & Install, View on GitHub
        and Update Extension buttons. Hidden until a check runs, so the page
        spends no space on an empty box."""
        self.update_status_frame = Gtk.Frame(label=tr("Update Status"))
        self.update_status_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        for side in ("start", "end", "top", "bottom"):
            getattr(self.update_status_box, f"set_margin_{side}")(10)
        self.update_status_label = Gtk.Label(xalign=0)
        self.update_status_label.set_line_wrap(True)
        # An update command can be 200 characters: the user copies it, not retypes it.
        self.update_status_label.set_selectable(True)
        self.update_status_box.pack_start(self.update_status_label, False, False, 0)
        self.update_actions_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.update_actions_box.set_margin_top(10)
        self.download_btn, self.view_release_btn, self.update_extension_btn = (
            self._action_button(label, handler, tip) for label, handler, tip in (
                (tr("Download & Install"), self._on_download_update_clicked,
                 tr("Download the update and automatically install & restart TuxTalk")),
                (tr("View on GitHub"), self._on_view_release_clicked, None),
                # Only for GNOME, with the extension installed.
                (tr("Update Extension"), self._on_update_extension_clicked, None)))
        self.update_status_box.pack_start(self.update_actions_box, False, False, 0)
        self.update_status_frame.add(self.update_status_box)
        self.update_status_frame.set_no_show_all(True)
        vbox.pack_start(self.update_status_frame, False, False, 4)
        self._current_release = None        # what Download & Install installs

    def _action_button(self, label, handler, tip):
        """One of Update Status's buttons, shown by a check's result when it applies."""
        button = Gtk.Button(label=label)
        button.connect("clicked", handler)
        button.set_no_show_all(True)
        if tip:
            button.set_tooltip_text(tip)
        self.update_actions_box.pack_start(button, False, False, 0)
        return button

    def _on_uninstall_clicked(self, _button):
        """The running TuxTalk asks and does the work (install/uninstall.py), so it
        can stop itself and close this window. With none running, this
        window does it. Changes not applied are settled first: the window
        closes once the uninstall goes ahead."""
        if not self._settle_unapplied_changes():
            return
        from tuxtalk.tray import control
        try:
            if control.open_in_running("uninstall"):
                return
        except Exception as e:
            logger.warning(f"Could not ask TuxTalk to uninstall: {e}")
        from tuxtalk.install import uninstall
        with self.win.busy():           # no edits made meanwhile, nothing to lose at the end
            done = uninstall.run()
        if done:
            self.win.on_cancel(None)

    def _settle_unapplied_changes(self):
        """Ask about changes not applied, as closing the window does: saved
        (without restarting dictation, which is about to go) or thrown away.
        False when the user keeps editing, or saving failed."""
        win = self.win
        if not win.has_unapplied_changes():
            return True
        answer = win.ask_apply_before_closing()
        if answer == "apply":
            return win.save_before_restart()
        return answer == "discard"

    def _on_check_updates_clicked(self, button):
        """Check GitHub for a newer TuxTalk, off the GTK thread."""
        from tuxtalk.install import update_checker

        # Update status and hide action buttons. The status box is hidden
        # until the first check; show_all skips a no_show_all widget, so
        # that flag goes first (its buttons keep their own and stay hidden).
        self.update_status_frame.set_no_show_all(False)
        self.update_status_frame.show_all()
        self.update_status_label.set_text(tr("Checking for updates..."))
        self.download_btn.hide()
        self.view_release_btn.hide()
        self.update_extension_btn.hide()
        button.set_sensitive(False)

        def do_check():
            result = update_checker.check_for_updates()
            GLib.idle_add(lambda: self._handle_update_result(result, button))

        thread = threading.Thread(target=do_check, daemon=True)
        thread.start()

    def _handle_update_result(self, result, button):
        """Show what the update check found (on the GTK thread)."""
        button.set_sensitive(True)

        if not result.get("success"):
            # The error carries exception text and paths, which can hold the
            # & or < that make Pango reject the whole label.
            error = GLib.markup_escape_text(str(result.get("error", tr("Unknown error"))))
            self.update_status_label.set_markup(
                "<span color='red'>" + tr("Check failed: {error}").format(error=error) + "</span>")
            return

        has_update = result.get("update_available", False)
        has_ext_update = result.get("extension_update", False)
        # Versions from GitHub go into markup: a tag with & or < in it would
        # blank the whole label.
        esc = GLib.markup_escape_text
        current = esc(str(result.get("current_version", tr("unknown"))))
        latest = result.get("latest_version", tr("unknown"))
        ext_current = result.get("extension_current")
        ext_latest = esc(str(result.get("extension_latest")))
        release = result.get("release", {})

        self._current_release = release

        if has_update:
            status_lines = [
                tr("<span color='#4CAF50'><b>Update available!</b></span>"),
                f"TuxTalk: {current} → <b>{esc(str(latest))}</b>",
            ]
        else:
            status_lines = [
                tr("<span color='#4CAF50'>You're up to date!</span>"),
                tr("TuxTalk {version} is the latest version.").format(version=current),
            ]

        if ext_current is not None:
            if has_ext_update:
                status_lines.append(
                    tr("Extension: {current} → <b>{latest}</b> (update available)").format(
                        current=esc(str(ext_current)), latest=ext_latest))
                status_lines.append(
                    tr("<span size='small'>Note: Extension updates require logout/login</span>"))
            elif result.get("extension_latest") is None:
                # GitHub's release answered and its extension file didn't.
                status_lines.append(tr("Extension: Version {version} (couldn't check for "
                                       "an update)").format(version=esc(str(ext_current))))
            else:
                status_lines.append(tr("Extension: Version {version} (up to date)").format(
                    version=esc(str(ext_current))))

        self.update_status_label.set_markup("\n".join(status_lines))

        # How TuxTalk was installed decides whether it can auto-update. A
        # self-managed AppImage is swapped in place and a .deb/.rpm installed
        # through the package manager; every other install gets instructions
        # (a source install the command to paste) and the release link, never
        # an AppImage download (which fails on package installs, e.g. missing
        # libfuse.so.2).
        from tuxtalk.install import update_install, update_ui
        install_type = installation.get_install_type()
        guidance = update_ui.get_update_guidance(install_type, latest)

        if has_update:
            method = guidance["update_method"]
            show_download = (
                (method == "appimage_swap" and release.get("appimage_url")) or
                (method == "pkexec_package" and
                 update_install.get_package_asset(release, install_type)[0]))
            if show_download:
                self.download_btn.show()
            else:
                self.download_btn.hide()
                if method == "manual":
                    extra = esc(guidance["message"])     # it holds the tag
                    if guidance.get("command"):
                        extra += f"\n<tt>{esc(guidance['command'])}</tt>"
                    self.update_status_label.set_markup(
                        "\n".join(status_lines) + "\n\n" + extra)
            if release.get("html_url"):
                self.view_release_btn.show()
        else:
            self.download_btn.hide()
            self.view_release_btn.hide()

        if has_ext_update:
            self.update_extension_btn.show()
        else:
            self.update_extension_btn.hide()

    def _restart_after_package_update(self):
        """The package is installed and Restart Now was clicked: what isn't
        saved yet is saved first, as before the AppImage's restart."""
        from tuxtalk.install import update_ui
        if self.win.save_before_restart():
            update_ui.restart_via_tray()

    def _on_download_update_clicked(self, _button):
        """Download & Install, by how TuxTalk was installed: a package update
        through the shared pkexec flow, the release page (AUR, Flatpak, the
        development version), or a self-managed AppImage installed here."""
        from tuxtalk.install import update_checker, update_ui
        if not self._current_release:
            return
        install_type = installation.get_install_type()
        method = update_ui.get_update_guidance(install_type, "")["update_method"]
        if method == "manual":
            update_checker.open_release_page(self._current_release.get("html_url", ""))
            return
        # Held busy until the update is over: an uninstall closing the window
        # meanwhile would leave a root install running to put TuxTalk back.
        if method == "pkexec_package":
            self._held_while(lambda done: update_ui.run_package_update(
                self._current_release, install_type, self._restart_after_package_update,
                done=done, holding=tr("Preferences")))
            return
        url = self._current_release.get("appimage_url")
        if not url:
            return
        response = show_message(self.window,
                                Gtk.MessageType.QUESTION,
                                tr("Download & Install Update?"),
                                tr("TuxTalk will:\n"
                                   "1. Download the new version\n"
                                   "2. Install it to ~/AppImages/TuxTalk.AppImage\n"
                                   "3. Restart automatically\n\n"
                                   "Any unsaved preferences changes will be saved first."),
                                buttons=Gtk.ButtonsType.YES_NO)
        if response != Gtk.ResponseType.YES:
            return
        # As the question promised: the restart would lose what isn't saved.
        if not self.win.save_before_restart():
            return
        self._held_while(lambda done: update_ui.run_appimage_update(
            self._current_release, update_ui.restart_via_tray, parent=self.window,
            failed=self._show_update_failed, done=done))

    def _held_while(self, start):
        """Hold Preferences busy and call *start(done)*, which starts work
        that calls done() once it's over. An error before it got going lets
        the window go again: it would stay greyed out for good."""
        self.win.set_busy(True)
        try:
            start(lambda: self.win.set_busy(False))
        except Exception:
            self.win.set_busy(False)
            raise

    def _show_update_failed(self, message):
        """Say in Update Status that the update didn't go in, and why."""
        self.update_status_label.set_markup(
            "<span color='red'>" + tr("Update failed: {error}").format(
                error=GLib.markup_escape_text(str(message))) + "</span>\n"
            + tr("Please try again or download manually from GitHub."))

    def _on_view_release_clicked(self, button):
        """Open the release page on GitHub."""
        from tuxtalk.install import update_checker

        if self._current_release and self._current_release.get("html_url"):
            update_checker.open_release_page(self._current_release["html_url"])

    def _on_update_extension_clicked(self, button):
        """Download and install the newest GNOME extension, with a progress
        window, Preferences held busy meanwhile (_held_while)."""
        self._held_while(self._update_extension)

    def _update_extension(self, done):
        """Start the extension's download and install; *done()* once it's over."""
        from tuxtalk.desktop import extension_helper

        def finish(success):
            done()
            if not success:
                show_message(self.window, Gtk.MessageType.ERROR, tr("Update Failed"),
                             tr("Failed to update the GNOME extension.\n"
                                "Check the log file for details."))
                return
            show_message(self.window, Gtk.MessageType.INFO, tr("Extension Updated!"),
                         tr("The GNOME extension has been updated.\n\n"
                            "You need to log out and log back in for the changes to take effect."))
            self.update_extension_btn.hide()
            self.update_status_label.set_markup(
                tr("<span color='#4CAF50'>Extension updated!</span>\n"
                   "Log out and log back in to activate the new version."))

        run_with_progress(self.window, tr("Updating Extension"), tr("Downloading extension..."),
                          extension_helper.download_and_install_extension, finish)
