"""Preferences, System tab, System check: the graphics card, typing setup
and GNOME extension, each with what it needs fixed, closed while all is well."""
import os
import threading

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from tuxtalk.engines.cuda_download import DOWNLOAD_SIZE_TEXT as CUDA_SIZE_TEXT
from tuxtalk.desktop.detect import is_gnome, is_x11_session
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.ui.message_box import show_message
from tuxtalk.prefs.tab import Tab, fold, subheading
from tuxtalk.ui.progress_window import run_with_progress
from tuxtalk.hotkeys.uinput_helper import FIX_TYPING_LABEL
from tuxtalk.hotkeys.dictation_keys import shown_name
from tuxtalk.ui.style import WARNING_AMBER
from tuxtalk.engines.whisper_vulkan import ENGINE_SIZE_TEXT

logger = setup_logger(__name__)

SWITCH_TO_HELPER_LABEL = tr("Switch to Hotkey Helper")
UPDATE_HELPER_LABEL = tr("Update Hotkey Helper")
UPDATE_ENGINE_LABEL = tr("Update Graphics Engine")
LEAVE_GROUP_LABEL = tr("Leave the 'input' Group")

# What the GNOME extension adds, shared by the install and success dialogs so
# the two can't promise different things.
EXTENSION_FEATURES = (
    tr("  • A panel icon that shows when you're dictating\n"
       "  • Start or stop dictation, Recent Dictations and Fix a Word\n"
       "  • Performance presets and Preferences\n"
       "  • The recording indicator where you put it, on Wayland too")
)


def extension_reload_steps():
    """How to make GNOME Shell load (or drop) the extension in this session.

    Alt+F2 r restarts the shell only in an X11 session; GNOME on Wayland has
    no shell restart, and GNOME 50 has no X11 session at all.
    """
    steps = tr("Log out and log back in.")
    if is_x11_session(os.environ):
        steps += tr("\nOn X11 you can instead press Alt+F2, type r and press Enter.")
    return steps


def _hide_widgets(*widgets):
    """Hide widgets and keep them hidden through the window's show_all()."""
    for w in widgets:
        w.set_no_show_all(True)
        w.hide()


_READY = tr("✓ Ready")


def _newer_helper_offer(running, versions):
    """The sentence offering the helper this TuxTalk brings to one running
    *running*, which works: what the question at start says it fixes
    (secure_input.lock_lights_reason, stuck_shift_reason), else that it's
    up to them."""
    from tuxtalk.hotkeys import secure_input
    fixes = [GLib.markup_escape_text(reason) for reason in (
        secure_input.lock_lights_reason(running), secure_input.stuck_shift_reason(running))
        if reason]
    if not fixes:
        why = tr("; updating it is up to you")
    else:
        why = "".join(f". {fix}" for fix in fixes)
        why += tr("; updating it fixes that") if len(fixes) == 1 else tr("; updating it fixes both")
    return ". " + tr("A newer hotkey helper comes with this TuxTalk {versions}").format(
        versions=versions) + why


def _access(hello):
    """(typing and the hotkeys both have the access they need, the hotkeys
    alone do), with the helper's *hello*. Both halves, not just uinput: on
    Fedora a logind ACL can grant /dev/uinput while /dev/input, which the
    hotkeys need, stays unreadable."""
    from tuxtalk.hotkeys import uinput_helper
    hotkeys_ok, _ = uinput_helper.check_input_read_permission(hello)
    return hotkeys_ok and uinput_helper.check_uinput_permission()[0], hotkeys_ok


def _typing_state(refused_shortcuts, keys=()):
    """What System check says about typing and the hotkeys: (markup, the Fix
    Typing button's label (None: no button, nothing it could fix), whether
    it's offered, whether all is well).
    *refused_shortcuts* are the shortcuts the hotkey helper won't take, and
    *keys* the dictation keys set (secure_input.needs_update)."""
    from tuxtalk.hotkeys import secure_input, uinput_helper
    from tuxtalk.hotkeys.hotkey_helper import VERSION as HELPER_VERSION
    installed = secure_input.is_installed()
    # One ask of the helper for the whole check: each is a connection GTK's
    # thread waits on.
    hello = secure_input.helper_hello()
    answered, watched = hello or (None, None)
    # Before the access check, which fails then too: Fix Typing and a
    # restart wouldn't help. A helper before 1.12 doesn't say (None).
    if installed and watched == 0:
        return (f'<span color="{WARNING_AMBER}">⚠ '
                f'{GLib.markup_escape_text(uinput_helper.HELPER_SEES_NO_KEYBOARD)}</span>',
                None, False, False)
    has_access, hotkeys_ok = _access(hello)
    running = answered if has_access else None
    versions = f'({GLib.markup_escape_text(running or "")} → {HELPER_VERSION})'
    if secure_input.needs_update(running, keys) and installed:
        # A TuxTalk update brought a helper it needs: the old one keeps
        # running until it's installed again.
        return (f'<span color="{WARNING_AMBER}">⚠ '
                + tr("This TuxTalk needs a newer hotkey helper {versions}. Update it to get "
                     "the fixes your dictation keys need").format(versions=versions) + '</span>',
                UPDATE_HELPER_LABEL, True, False)
    if running is not None:
        state = _helper_state(refused_shortcuts)
        if state[3] and installed and secure_input.is_older(running):
            # New enough for this TuxTalk, which brings a newer one: offered,
            # but the keys work, so System check doesn't open itself.
            return (state[0] + _newer_helper_offer(running, versions),
                    UPDATE_HELPER_LABEL, True, True)
        return state
    if has_access:
        return _reading_keyboards_state()
    if installed and answered is None:
        # The service keeps trying an installed helper (connect_helper), so
        # a silent one means no hotkeys; installing it again starts it, and
        # the service connects within a second, with no restart.
        return (f'<span color="{WARNING_AMBER}">⚠ '
                f'{GLib.markup_escape_text(uinput_helper.HELPER_NOT_ANSWERING)}</span>',
                UPDATE_HELPER_LABEL, True, False)
    return _no_access_state(hotkeys_ok)


def _helper_state(refused_shortcuts):
    """_typing_state with the hotkey helper running."""
    from tuxtalk.hotkeys import uinput_helper
    if uinput_helper.check_user_in_input_group():
        return (f'<span color="{WARNING_AMBER}">⚠ '
                + tr("TuxTalk uses its hotkey helper, but you're still in the 'input' group, "
                     "so other programs can still read your keyboard") + '</span>',
                LEAVE_GROUP_LABEL, True, False)
    if refused_shortcuts:
        bad = ", ".join(map(shown_name, refused_shortcuts))
        return (f'<span color="{WARNING_AMBER}">⚠ '
                + tr("{keys} won't work: with the hotkey helper a shortcut needs Ctrl, Alt or "
                     "the Windows key. Pick one from the list in Dictation → Show more "
                     "shortcuts")
                .format(keys=GLib.markup_escape_text(bad)) + '</span>', _READY, False, False)
    return (tr('<span color="#4CAF50">✓ Ready. Only TuxTalk\'s hotkey helper reads the '
               'keyboard, and it tells TuxTalk about its hotkeys, Right Ctrl or Right Alt '
               'going down, and Left Ctrl going down and up while Left Ctrl+Space is a '
               'dictation key, never what you type (except AltGr characters where a keyboard '
               'option puts AltGr on Left Alt, Super or Right Ctrl)</span>'), _READY, False, True)


def _reading_keyboards_state():
    """_typing_state with the service reading the keyboards itself. A
    keyboard it can't open is named (evdev skips it without a word), with
    the helper where it can go, since it reads every keyboard. Else it says
    what lets it read them: the 'input' group, which lets every program read
    the keyboard, so the helper is offered where it can go; or permissions
    given for each device, which the helper wouldn't take from anyone. The
    helper is offered for a closed keyboard only where it may read it."""
    from tuxtalk.hotkeys import helper_keyboard_access, secure_input, uinput_helper
    helper_fits = secure_input.can_install()[0]
    closed = helper_keyboard_access.keyboards_out_of_reach()
    out_of_reach = [f"“{name or node}”" for node, name, _st in closed]
    if out_of_reach:
        names = GLib.markup_escape_text(", ".join(out_of_reach))
        state = (tr("TuxTalk isn't allowed to open the keyboard {keyboard}, so its keys never "
                    "reach TuxTalk").format(keyboard=names) if len(out_of_reach) == 1 else
                 tr("TuxTalk isn't allowed to open the keyboards {keyboards}, so their keys "
                    "never reach TuxTalk").format(keyboards=names))
        if helper_fits and helper_keyboard_access.helper_may_read([node for node, *_ in closed]):
            return (f'<span color="{WARNING_AMBER}">⚠ {state}. '
                    + tr("The hotkey helper reads every keyboard") + '</span>',
                    SWITCH_TO_HELPER_LABEL, True, False)
        why = tr("{where} has what's needed to find out why").format(
            where=uinput_helper.REPORT_A_PROBLEM_PATH)
        return f'<span color="{WARNING_AMBER}">⚠ {state}. {why}</span>', None, False, False
    if not uinput_helper.session_in_input_group():
        return (tr('<span color="#4CAF50">✓ Working</span>, through permissions your system '
                   'gives you for each keyboard'), _READY, False, True)
    if helper_fits:
        return (tr('<span color="#4CAF50">✓ Working</span>, through the \'input\' group. '
                   'TuxTalk\'s hotkey helper is safer: with it, other programs '
                   'can\'t read what you type'), SWITCH_TO_HELPER_LABEL, True, True)
    return (tr('<span color="#4CAF50">✓ Typing permissions configured correctly</span>'),
            _READY, False, True)


def _no_access_state(hotkeys_ok):
    """_typing_state without access (*hotkeys_ok*: whether the hotkeys can be
    read, check_input_read_permission). "Configured, just needs a restart"
    is only true when BOTH halves of setup were done: the udev rule (uinput,
    typing) AND 'input' group membership in the system database (hotkey
    reading). With only the rule, Fix Typing stays offered: it runs usermod."""
    from tuxtalk.hotkeys import secure_input, uinput_helper
    if uinput_helper.check_udev_rule_exists() and uinput_helper.check_user_in_input_group():
        return (tr('<span color="#FF9800">⚠ Permissions configured - '
                   'please restart your computer</span>'), tr("✓ Configured"), False, False)
    # Without /dev/input the hotkey is never seen, so no mode of output can
    # help; say so rather than offer a fallback.
    # The same choice Fix Typing makes (uinput_helper.fix_permissions): the
    # hotkey helper works at once, only the 'input' group needs a restart.
    if secure_input.fix_uses_helper():
        state = (tr("TuxTalk can't type until you run Fix Typing") if hotkeys_ok
                 else tr("The dictation key won't work until you run Fix Typing"))
    else:
        state = (tr("TuxTalk can't type until you run Fix Typing and restart") if hotkeys_ok
                 else tr("The dictation key won't work until you run Fix Typing and restart"))
    return f'<span color="#FF9800">⚠ {state}</span>', FIX_TYPING_LABEL, True, False


class SystemCheck(Tab):
    """The System check fold. It opens by itself and says so beside its
    button when something needs fixing (report)."""

    def build(self, grid, row):
        """The fold at *row* of *grid*, the System tab's card; returns the
        next row. The three checks run once the window is up."""
        # The graphics card, typing and GNOME extension status. Closed while
        # all is well; it opens and says so when something needs fixing
        # (report).
        self.fold = fold(grid, row, tr("Show system check"), tr("Hide system check"),
                         tr("System check"))
        check = self.fold.content
        self._system_problems = set()
        self.report(None, True)
        row += 1
        crow = self._build_gpu(check, 0)
        crow = self._build_typing(check, crow)
        self._build_extension(check, crow)
        return row

    def _build_gpu(self, check, crow):
        """The graphics card: what TuxTalk found, and CUDA's state; returns the next row."""
        check.attach(subheading(tr("Graphics card")), 0, crow, 2, 1)
        crow += 1
        self.gpu_status_label = Gtk.Label(label=tr("Checking..."), xalign=0)
        self.gpu_status_label.set_margin_start(10)
        check.attach(self.gpu_status_label, 0, crow, 2, 1)
        crow += 1

        # CUDA Status Label. There is no download button here: CUDA is chosen
        # like Vulkan, in Dictation → Device, which offers the download.
        self.cuda_status_label = Gtk.Label(label="", xalign=0)
        self.cuda_status_label.set_line_wrap(True)
        self.cuda_status_label.set_margin_start(10)
        self.cuda_status_label.set_margin_bottom(10)
        check.attach(self.cuda_status_label, 0, crow, 2, 1)
        crow += 1

        # The light alternative to CUDA (and the only GPU route on AMD / Intel),
        # shown by check_gpu_status unless Vulkan is already the device.
        self.vulkan_hint = None
        if self.win.vulkan_offered():
            vulkan_hint = self.vulkan_hint = Gtk.Label(xalign=0)
            vulkan_hint.set_line_wrap(True)
            vulkan_hint.set_margin_start(10)
            vulkan_hint.set_margin_top(4)
            vulkan_hint.set_text(tr(
                "Lighter option: choose Vulkan (any GPU) as the Device in Dictation → Change "
                "model or device. It's a {vulkan_size} download instead of {cuda_size}, "
                "works on AMD, Intel and NVIDIA, and was about as fast as CUDA in our tests.")
                .format(vulkan_size=ENGINE_SIZE_TEXT, cuda_size=CUDA_SIZE_TEXT))
            vulkan_hint.get_style_context().add_class("dim-label")
            check.attach(vulkan_hint, 0, crow, 2, 1)
            _hide_widgets(vulkan_hint)
            crow += 1

        # A newer graphics engine waiting, with a security fix
        # (whisper_vulkan.update_waiting).
        self.engine_update_label = Gtk.Label(xalign=0)
        self.engine_update_label.set_line_wrap(True)
        self.engine_update_label.set_margin_start(10)
        check.attach(self.engine_update_label, 0, crow, 2, 1)
        crow += 1
        self.engine_update_button = Gtk.Button(label=UPDATE_ENGINE_LABEL)
        self.engine_update_button.set_halign(Gtk.Align.START)
        self.engine_update_button.set_margin_start(10)
        self.engine_update_button.set_margin_bottom(10)
        self.engine_update_button.connect("clicked", self._on_update_engine_clicked)
        check.attach(self.engine_update_button, 0, crow, 2, 1)
        crow += 1
        _hide_widgets(self.engine_update_label, self.engine_update_button)

        GLib.timeout_add(500, self._initial_gpu_check)
        return crow

    def _build_typing(self, check, crow):
        """Typing setup: its state and Fix Typing (on the Flatpak, a note); returns the next row."""
        check.attach(subheading(tr("Typing setup")), 0, crow, 2, 1)
        crow += 1
        # The Typing Setup body is host-only — it configures the /dev/uinput
        # permission TuxTalk's virtual keyboard needs. The Flatpak types through the
        # libei portal (nothing to configure), so show a one-line note instead of
        # a "Fix Typing Permissions" button that can't do anything.
        if os.environ.get("FLATPAK_ID"):
            typing_note = Gtk.Label()
            typing_note.set_markup(
                tr("<span size='small'>Typing works automatically through your "
                   "desktop's secure input portal — nothing to set up.</span>"))
            typing_note.set_xalign(0)
            typing_note.set_line_wrap(True)
            typing_note.set_margin_start(10)
            typing_note.set_margin_bottom(10)
            check.attach(typing_note, 0, crow, 2, 1)
            crow += 1
        else:
            self.typing_status_label = Gtk.Label(label=tr("Checking..."), xalign=0)
            # Wrapped: "Working, through the 'input' group…" would widen the window.
            self.typing_status_label.set_line_wrap(True)
            self.typing_status_label.set_max_width_chars(70)
            self.typing_status_label.set_margin_start(10)
            self.typing_status_label.set_margin_bottom(10)
            check.attach(self.typing_status_label, 0, crow, 2, 1)
            crow += 1

            typing_button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            typing_button_box.set_margin_start(10)

            self.fix_typing_button = Gtk.Button(label=FIX_TYPING_LABEL)
            self.fix_typing_button.connect("clicked", self._on_fix_typing_clicked)
            self.fix_typing_button.get_child().set_xalign(0.5)
            self.fix_typing_button.set_tooltip_text(
                tr("Configure system permissions for keystroke injection.\n"
                   "Required for typing mode to work. Uses /dev/uinput.\n"
                   "Will prompt for admin password.")
            )
            self.fix_typing_button.set_sensitive(False)
            typing_button_box.pack_start(self.fix_typing_button, False, False, 0)

            check.attach(typing_button_box, 0, crow, 2, 1)
            crow += 1

            GLib.timeout_add(600, self._initial_typing_check)
        return crow

    def _build_extension(self, check, crow):
        """The GNOME extension: its state and buttons, hidden off GNOME; returns the next row."""
        # Everything from here down is about the GNOME Shell extension. On KDE
        # and other desktops it can only say "not available" above three
        # greyed-out buttons, so it is hidden there (see end of method).
        # Hidden rather than skipped: install/uninstall code still updates
        # these widgets, and must not trip over missing attributes.
        extension_header = subheading(tr("GNOME extension"))
        check.attach(extension_header, 0, crow, 2, 1)
        crow += 1

        self.extension_status_label = Gtk.Label(label=tr("Checking..."), xalign=0)
        self.extension_status_label.set_margin_start(10)
        self.extension_status_label.set_margin_bottom(10)
        check.attach(self.extension_status_label, 0, crow, 2, 1)
        crow += 1

        ext_button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        ext_button_box.set_margin_start(10)

        self.install_extension_button = Gtk.Button(label=tr("Install Extension"))
        self.install_extension_button.connect("clicked", self._on_install_extension_clicked)
        self.install_extension_button.get_child().set_xalign(0.5)
        self.install_extension_button.set_tooltip_text(
            tr("Download and install the GNOME Shell extension\n"
               "Adds TuxTalk's menu to the top bar, and keeps the dictation keys from "
               "reaching other apps"))
        self.install_extension_button.set_sensitive(False)
        ext_button_box.pack_start(self.install_extension_button, False, False, 0)

        self.uninstall_extension_button = Gtk.Button(label=tr("Uninstall Extension"))
        self.uninstall_extension_button.connect("clicked", self._on_uninstall_extension_clicked)
        self.uninstall_extension_button.get_child().set_xalign(0.5)
        self.uninstall_extension_button.set_tooltip_text(tr("Remove GNOME Shell extension"))
        self.uninstall_extension_button.set_sensitive(False)
        ext_button_box.pack_start(self.uninstall_extension_button, False, False, 0)

        self.restart_info_button = Gtk.Button(label=tr("Restart Info"))
        self.restart_info_button.connect("clicked", self._on_restart_info_clicked)
        self.restart_info_button.get_child().set_xalign(0.5)
        self.restart_info_button.set_tooltip_text(
            tr("How to restart GNOME Shell to activate extension"))
        ext_button_box.pack_start(self.restart_info_button, False, False, 0)

        check.attach(ext_button_box, 0, crow, 2, 1)
        crow += 1

        if is_gnome():
            GLib.timeout_add(500, self._initial_extension_check)
        else:
            _hide_widgets(extension_header, self.extension_status_label, ext_button_box)
        return crow

    def report(self, part, ok):
        """Note whether *part* ("typing", "extension", "engine") is fine, and say beside
        the System check button whether anything needs fixing. The fold
        opens by itself when a problem first shows up."""
        if part is not None:
            if ok:
                self._system_problems.discard(part)
            elif part not in self._system_problems:
                self._system_problems.add(part)
                self.fold.set_open(True)
        if self._system_problems:
            self.fold.set_summary(
                f'<span color="{WARNING_AMBER}">⚠ ' + tr('something needs your attention')
                + '</span>',
                dim=False)
        else:
            self.fold.set_summary(
                tr('<span color="#4CAF50">✓ everything is set up</span>'))

    def _initial_gpu_check(self):
        """Perform initial GPU check when preferences window opens."""
        self.check_gpu_status()
        self._check_engine_update()
        return False  # Don't repeat

    def _check_engine_update(self):
        """Show the graphics engine update while build 1 is what runs
        whisper-server, the part with the security fix: Vulkan with a
        Whisper model (Parakeet talks to its engine over pipes). With
        update checks on the service downloads it too; the two downloads
        don't get in each other's way."""
        from tuxtalk.engines import whisper_vulkan
        model = self.config.get("model", "")
        waiting = (self.config.get("device") == "vulkan" and model != whisper_vulkan.PARAKEET_MODEL
                   and whisper_vulkan.supports_model(model)
                   and self.win.vulkan_offered() and whisper_vulkan.update_waiting())
        for widget in (self.engine_update_label, self.engine_update_button):
            widget.set_visible(waiting)
            widget.set_no_show_all(not waiting)
        if waiting:
            self.engine_update_label.set_markup(
                f'<span color="{WARNING_AMBER}">⚠ '
                + tr("A graphics engine update with a security fix is waiting. Without it, "
                     "another account on this computer could make the engine unload its model "
                     "or load a file. It's a {size} download.").format(size=ENGINE_SIZE_TEXT)
                + '</span>')
        self.report("engine", not waiting)

    def _on_update_engine_clicked(self, button):
        """Download the graphics engine's newer build, with a progress window."""
        from tuxtalk.engines import whisper_vulkan
        button.set_sensitive(False)

        reports = []

        def work(progress):
            def report(message, percent):
                reports.append((message, percent))
                progress(message, percent)
            return whisper_vulkan.make_engine_download_func()(report, None)

        def finish(done):
            from tuxtalk.download_utils import failure_reason
            button.set_sensitive(True)
            if done:
                show_message(self.window, Gtk.MessageType.INFO, tr("Graphics engine updated"),
                             tr("It's used once dictation restarts: Restart Service in the "
                                "TuxTalk menu does that now."))
            else:
                why = failure_reason(*reports[-1]) if reports else None
                show_message(self.window, Gtk.MessageType.WARNING,
                             tr("The graphics engine didn't update"),
                             (why or tr("The download stopped")) + ". " + tr("Try again later."))
            self._check_engine_update()
        run_with_progress(self.window, tr("Updating Graphics Engine"), tr("Starting download..."),
                          work, finish)

    def check_gpu_status(self):
        """Show the NVIDIA card and whether CUDA's files are installed, or
        that the speech library here can't use CUDA at all. Dictating on
        Vulkan already, CUDA is only another option, and Vulkan isn't
        suggested."""
        on_vulkan = self.config.get("device") == "vulkan"
        if self.vulkan_hint is not None:
            self.vulkan_hint.set_visible(not on_vulkan)
        try:
            from tuxtalk.engines import cuda_helper
            gpu_name = self.win.nvidia_gpu()
            # TuxTalk's own download only, not a system-wide CUDA install
            has_cuda = cuda_helper.has_own_cuda_download()

            if gpu_name:
                if isinstance(gpu_name, str) and len(gpu_name) > 5:
                    self.gpu_status_label.set_markup(
                        '<span color="#4CAF50">✓ ' + tr('NVIDIA GPU detected: {name}').format(
                            name=GLib.markup_escape_text(gpu_name)) + '</span>')
                else:
                    self.gpu_status_label.set_markup(
                        tr('<span color="#4CAF50">✓ NVIDIA GPU detected</span>'))

                if not cuda_helper.ctranslate2_has_cuda():
                    text = tr("CUDA isn't available: the speech library installed here was "
                              "built without it.")
                    if self.win.vulkan_offered():
                        text += tr(" Vulkan runs the models on your graphics card instead.")
                    self.cuda_status_label.set_text(text)
                elif has_cuda:
                    self.cuda_status_label.set_markup(
                        tr('<span color="#4CAF50">✓ CUDA libraries installed</span>'))
                elif on_vulkan:
                    self.cuda_status_label.set_text(tr(
                        "CUDA is another way to use this card ({size} download): choose it as "
                        "the Device in Dictation → Change model or device.").format(
                            size=CUDA_SIZE_TEXT))
                else:
                    self.cuda_status_label.set_markup(
                        '<span color="#FF9800">' + tr(
                            "CUDA libraries not installed. To download them ({size}), choose "
                            "CUDA as the Device in Dictation → Change model or device.")
                        .format(size=CUDA_SIZE_TEXT) + '</span>')
            else:
                self.gpu_status_label.set_markup(
                    tr('<span color="#9E9E9E">⊘ No NVIDIA GPU detected</span>'))
                self.cuda_status_label.set_text(tr("CUDA needs an NVIDIA graphics card."))

        except Exception as e:
            self.gpu_status_label.set_text(tr("Error checking GPU:") + f" {e}")
            self.cuda_status_label.set_text("")
            logger.warning(f"Could not check the graphics card: {e}")

    def _initial_typing_check(self):
        """Perform initial typing permission check when preferences window opens."""
        self._check_typing_status()
        return False  # Don't repeat

    def _check_typing_status(self):
        """Show the typing status, and in the System check line whether it needs fixing."""
        self.report("typing", self._show_typing_status())

    def _show_typing_status(self):
        """Show the typing permission status; True when nothing needs fixing."""
        try:
            markup, label, offered, ok = _typing_state(self._shortcuts_the_helper_refuses(),
                                                       self._dictation_keys())
        except Exception as e:
            self.typing_status_label.set_text(tr("Error checking typing:") + f" {e}")
            logger.warning(f"Could not check typing: {e}")
            return False
        self.typing_status_label.set_markup(markup)
        # Not a dimmed button named after the problem: a screen reader read
        # that as a broken button, and the line above says it already.
        self.fix_typing_button.set_visible(label is not None)
        if label is not None:
            self.fix_typing_button.set_label(label)
        self.fix_typing_button.set_sensitive(offered)
        return ok

    def _on_fix_typing_clicked(self, button):
        """Fix Typing (or Switch to / Update the hotkey helper): say what it
        does, then run it with the admin password, off the GTK thread."""
        if button.get_label() == LEAVE_GROUP_LABEL:
            self._leave_input_group(button)
            return
        try:
            from tuxtalk.hotkeys import secure_input, uinput_helper

            lines, restarts = secure_input.fix_description()
            note = secure_input.fallback_note()     # on the "input" group path
            switching = button.get_label() == SWITCH_TO_HELPER_LABEL
            # Access given for each device names no group to leave.
            leaving = switching and uinput_helper.check_user_in_input_group()
            updating = button.get_label() == UPDATE_HELPER_LABEL
            response = show_message(
                self.window, Gtk.MessageType.QUESTION,
                tr("Switch to the hotkey helper?") if switching
                else tr("Configure Typing Permissions?"),
                (tr("This sets TuxTalk up so the hotkeys and typing work without the "
                    "'input' group, and takes you out of that group, so other programs "
                    "can't read your keyboard. (If another program you use needs the "
                    "group, a key remapper for instance, add yourself back.)\n\n")
                 if leaving else
                 tr("This sets TuxTalk up so its hotkey helper reads the keyboards for it, "
                    "the ones you can't open yourself included.\n\n") if switching else
                 tr("This updates TuxTalk's hotkey helper.\n\n") if updating else
                 tr("This will configure system permissions to allow TuxTalk to type "
                    "directly into applications.\n\n"))
                + tr("What this does:\n")
                + "".join(f"• {line}\n" for line in lines)
                + (f"\n{note}\n" if note else "")
                + tr("\nYou will be prompted for your admin password.\n\n")
                + (tr("After setup, restart your computer for the changes to take "
                      "effect. Logging out and back in is often not enough — a "
                      "background session can keep the old permissions alive.\n\n")
                   if restarts else tr("No restart is needed.\n\n"))
                + tr("Continue?"),
                buttons=Gtk.ButtonsType.YES_NO)
            if response != Gtk.ResponseType.YES:
                return

            button.set_sensitive(False)
            button.set_label(tr("Setting up..."))
            if updating:
                from tuxtalk.install.update_offers import update_helper
                update_helper(lambda ok, message: self._finish_update(button, ok, message))
                return
        except Exception as e:
            logger.warning(f"Could not fix typing permissions: {e}")
            button.set_sensitive(True)
            button.set_label(FIX_TYPING_LABEL)
            return

        # pkexec waits for the password prompt, up to a minute: off the GTK
        # thread, or the window freezes and "Setting up..." is never drawn.
        def work():
            needs_restart = True
            try:
                if switching:
                    success, message = secure_input.install_with_pkexec(leave_group=leaving)
                    needs_restart = False
                else:
                    success, message, needs_restart = uinput_helper.fix_permissions()
            except Exception as e:
                logger.warning(f"Fix Typing failed: {e}")
                success, message = False, str(e)
            GLib.idle_add(self._finish_fix_typing, button, success, message, needs_restart,
                          leaving)

        threading.Thread(target=work, daemon=True).start()

    def _dictation_keys(self):
        """The hold and toggle keys set."""
        from tuxtalk.settings_schema import HOTKEY_KEYS
        return [self.config.get(key, "") or "" for key in HOTKEY_KEYS]

    def _shortcuts_the_helper_refuses(self):
        """The More shortcuts (only a hand-edited setting can be one) that
        the hotkey helper won't report."""
        from tuxtalk.hotkeys.hotkey_helper_client import refused_shortcut
        from tuxtalk.settings_schema import SHORTCUT_KEYS
        config = self.config
        return [value for value in (config.get(key, "") or "" for key in SHORTCUT_KEYS)
                if refused_shortcut(value)]

    def _leave_input_group(self, button):
        """Take the user out of the input group once the helper is doing its job."""
        from tuxtalk.hotkeys import secure_input
        answer = show_message(
            self.window,
            Gtk.MessageType.QUESTION,
            tr("Leave the 'input' group?"),
            tr("TuxTalk doesn't need it any more: its hotkey helper reads the hotkeys. "
               "Leaving it means other programs can't read your keyboard.\n\n"
               "If some other program you use needs the group (a key remapper, for "
               "instance), it will stop working until you add yourself back.\n\n"
               "It takes effect after you restart your computer. "
               "You will be prompted for your admin password."),
            buttons=Gtk.ButtonsType.YES_NO)
        if answer != Gtk.ResponseType.YES:
            return
        button.set_sensitive(False)

        def work():
            ok, message = secure_input.leave_input_group_with_pkexec()
            GLib.idle_add(self._finish_leave_group, button, ok, message)

        threading.Thread(target=work, daemon=True).start()

    def _finish_leave_group(self, button, ok, message):
        """Tell how leaving the 'input' group went, then check typing again."""
        from tuxtalk.hotkeys.secure_input import STILL_IN_GROUP
        if ok and message == STILL_IN_GROUP:
            show_message(self.window, Gtk.MessageType.WARNING,
                         tr("You're still in the 'input' group"),
                         tr("TuxTalk couldn't take you out of it. Your system may keep "
                            "that group somewhere TuxTalk can't change."))
        elif ok:
            show_message(self.window, Gtk.MessageType.INFO, tr("You've left the 'input' group"),
                         tr("Restart your computer to finish. Until then, programs that "
                            "started before keep the old access."))
        elif message != "cancelled":
            show_message(self.window, Gtk.MessageType.ERROR, tr("That didn't work"), message)
        self._check_typing_status()
        return False

    def _finish_update(self, button, ok, message):
        """Back on the GTK thread after Update Hotkey Helper. Dictation isn't
        restarted: the service's helper connection comes back by itself
        within a second (update_helper), so a restart would only cost time."""
        if not ok:
            self._finish_fix_typing(button, ok, message, needs_restart=False)
            return
        show_message(self.window, Gtk.MessageType.INFO, tr("Hotkey helper updated"),
                     tr("Your dictation keys use it straight away. No restart is needed."))
        self._check_typing_status()

    def _finish_fix_typing(self, button, success, message, needs_restart=True, left_group=False):
        """Back on the GTK thread: report how Fix Typing Permissions went."""
        from tuxtalk.hotkeys.secure_input import STILL_IN_GROUP
        still_in_group = success and message == STILL_IN_GROUP
        still_in_group_text = (
            tr("TuxTalk couldn't take you out of the 'input' group, so other programs "
               "can still read your keyboard. Your system may keep that group "
               "somewhere TuxTalk can't change. Your hotkeys work either way."))
        if success and not needs_restart:
            show_message(self.window,
                         Gtk.MessageType.INFO,
                         tr("Hotkeys and Typing Set Up!"),
                         tr("TuxTalk's hotkey helper is installed, and TuxTalk can type into "
                            "your applications. No restart is needed.\n\n")
                         + (still_in_group_text if still_in_group else
                            tr("You've also left the 'input' group. Restart your computer when "
                               "it suits you: until then, programs that were already running "
                               "keep the old access.") if left_group else
                            tr("Dictation restarts now to use it.")))
            # The service picks its hotkey source when it starts.
            self.win.restart_service()
            self._check_typing_status()
        elif success:
            show_message(self.window,
                         Gtk.MessageType.INFO,
                         tr("Typing Permissions Configured!"),
                         tr("The system has been configured for keystroke injection.\n\n"
                            "IMPORTANT: Restart your computer to apply the changes.\n"
                            "(Logging out and back in is often not enough.)\n"
                            "(Some systems may require a full reboot instead.)\n\n"
                            "After that, TuxTalk will be able to type "
                            "directly into your applications."))
            self._check_typing_status()
        else:
            # The state names the button again: after a cancelled Switch to
            # (or Update) Hotkey Helper, the plain fix would leave the user
            # in the input group.
            self._check_typing_status()
            if "cancelled" in message.lower():
                self.typing_status_label.set_markup(
                    '<span color="#FF9800">⚠ ' + tr("Setup cancelled. Click {button} to try "
                                                   "again").format(button=button.get_label())
                    + '</span>')
            else:
                show_message(self.window, Gtk.MessageType.ERROR, tr("Setup Failed"), message)
        return False

    def _initial_extension_check(self):
        """Perform initial extension check when preferences window opens."""
        self._check_extension_status()
        return False  # Don't repeat

    def _check_extension_status(self):
        """Show the extension status, and in the System check line whether it needs fixing."""
        self.report("extension", self._show_extension_status())

    def _show_extension_status(self):
        """Show the GNOME extension's status; True unless it needs fixing.
        Not installed is a choice where the tray icon works without it, and
        a problem where the desktop has no tray: there it's the only menu on
        screen, and System check opens on Install Extension (the no-tray menu
        window's "Add TuxTalk to the Top Bar" brings the user here)."""
        try:
            from tuxtalk.desktop import extension_helper
            status = extension_helper.get_extension_status()

            if not status['available']:
                self.extension_status_label.set_markup(
                    tr('<span color="#9E9E9E">⊘ Not available (requires GNOME desktop)</span>'))
                self.install_extension_button.set_sensitive(False)
                self.uninstall_extension_button.set_sensitive(False)
                # Its dialog explains how to reload GNOME Shell, which
                # is meaningless off GNOME — on KDE or any other desktop it is
                # advice for software that isn't running.
                self._set_restart_info_sensitive(False)
                return True
            if status['installed']:
                if status['enabled']:
                    self.extension_status_label.set_markup(
                        tr('<span color="#4CAF50">✓ Extension installed and enabled</span>'))
                else:
                    self.extension_status_label.set_markup(
                        tr('<span color="#FF9800">⚠ Extension installed but not enabled</span>'))
                self.install_extension_button.set_label(tr("✓ Installed"))
                self.install_extension_button.set_sensitive(False)
                self.uninstall_extension_button.set_sensitive(True)
                self._set_restart_info_sensitive(True)
                return status['enabled']

            self.extension_status_label.set_markup(
                tr('<span color="#FF9800">⊘ Extension not installed</span>'))
            # It said "✓ Installed" until an uninstall in this window.
            self.install_extension_button.set_label(tr("Install Extension"))
            self.install_extension_button.set_sensitive(True)
            self.uninstall_extension_button.set_sensitive(False)
            self._set_restart_info_sensitive(True)
            from tuxtalk.desktop.detect import tray_host_available
            return tray_host_available()

        except Exception as e:
            self.extension_status_label.set_text(tr("Error checking extension:") + f" {e}")
            logger.warning(f"Could not check the GNOME extension: {e}")
            return False

    def _set_restart_info_sensitive(self, sensitive):
        """Restart Info works only where there's a GNOME Shell to restart."""
        self.restart_info_button.set_sensitive(sensitive)
        self.restart_info_button.set_tooltip_text(
            tr("How to restart GNOME Shell to activate extension")
            if sensitive
            else tr("Only applies to GNOME Shell, which this desktop is not running")
        )

    def _on_install_extension_clicked(self, button):
        """Install Extension: what it adds, and install it if asked to."""
        response = show_message(
            self.window, Gtk.MessageType.QUESTION, tr("Install GNOME Extension?"),
            tr("<b>TuxTalk GNOME Shell Extension</b>\n\n✨ <b>Features:</b>\n{features}\n\n"
               "⚠️  <b>Note:</b> it starts working after you log out and back in.\n\n"
               "Install now?").format(features=EXTENSION_FEATURES),
            Gtk.ButtonsType.YES_NO, markup=True)
        if response == Gtk.ResponseType.YES:
            self._install_extension(button)

    def _install_extension(self, button):
        """Download and install the extension with a progress window, then
        say how to make GNOME load it."""
        from tuxtalk.desktop import extension_helper
        button.set_sensitive(False)

        def finish(success):
            """What to do next, or why it failed."""
            if success:
                self._check_extension_status()
                show_message(self.window, Gtk.MessageType.INFO,
                             tr("Extension Installed Successfully!"),
                             tr("<b>Next Steps:</b>\n\n1. To activate the extension: {steps}"
                                "\n\n2. The TuxTalk icon will appear in your top panel\n\n"
                                "3. The icon gives you:\n{features}").format(
                                 steps=GLib.markup_escape_text(extension_reload_steps()),
                                 features=EXTENSION_FEATURES), markup=True)
            else:
                button.set_sensitive(True)
                self._check_extension_status()      # it may be in place, but off
                show_message(self.window, Gtk.MessageType.ERROR, tr("Installation Failed"),
                             tr("TuxTalk couldn't install the GNOME extension, or GNOME "
                                "wouldn't turn it on; the log says which.\n\n"
                                "If it isn't installed, check your internet connection and "
                                "try again. If it is, open GNOME's Extensions app and switch "
                                "TuxTalk on there."))

        run_with_progress(self.window, tr("Installing Extension"), tr("Preparing installation..."),
                          extension_helper.download_and_install_extension, finish)

    def _on_uninstall_extension_clicked(self, button):
        """Remove the GNOME extension, once the user says yes."""
        from tuxtalk.desktop import extension_helper
        response = show_message(
            self.window, Gtk.MessageType.WARNING, tr("Uninstall GNOME Extension?"),
            tr("This will remove the TuxTalk GNOME Shell extension.\n\n"
               "The main TuxTalk application will continue to work normally.\n\n"
               "Uninstall?"),
            buttons=Gtk.ButtonsType.YES_NO)
        if response == Gtk.ResponseType.YES:
            success = extension_helper.uninstall_extension()

            if success:
                self._check_extension_status()

                show_message(self.window,
                             Gtk.MessageType.INFO,
                             tr("Extension Uninstalled"),
                             tr("The GNOME extension has been removed.\n\n"
                                "To finish: ") + extension_reload_steps())
            else:
                show_message(self.window,
                             Gtk.MessageType.ERROR,
                             tr("Uninstall Failed"),
                             tr("Failed to uninstall the extension."))

    def _on_restart_info_clicked(self, button):
        """Show information about restarting GNOME Shell."""
        show_message(self.window, Gtk.MessageType.INFO, tr("How to Restart GNOME Shell"),
                     tr("<b>To activate or update the extension:</b>\n\n")
                     + GLib.markup_escape_text(extension_reload_steps()), markup=True)
