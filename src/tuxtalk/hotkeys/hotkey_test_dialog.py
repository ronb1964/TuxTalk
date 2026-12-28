"""The first-run hotkey test: press each dictation key and see it work, or
pick another key, before setup goes on to the downloads.

The keys are read through evdev, as the dictation service reads them (or
through the hotkey helper when the keyboards can't be opened), and through
GTK as well, so a key the compositor grabs before GTK sees it still tests
as working. Preferences has its own test (prefs_hotkey_test), run through
the dictation service instead.
"""

import functools
import threading
import time

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk

from tuxtalk.hotkeys import (combo_keys, helper_keyboard_access, hotkey_keys, secure_input,
                             uinput_helper)
from tuxtalk import config, service_launcher
from tuxtalk.shortcuts import gnome_keybindings
from tuxtalk.hotkeys.dictation_keys import CTRL_SPACE, HOTKEY_CHOICES
from tuxtalk.hotkeys.hotkey_labels import layout_label
from tuxtalk.i18n import tr
from tuxtalk.hotkeys.hotkey_test_devices import flush_pending_events, hotkey_test_helper, read_ready
from tuxtalk.hotkeys.hotkey_test_keys import (captured_key_problem, evdev_key_action,
                                              evdev_key_name, gtk_key_name, hotkeys_to_save,
                                              loggable_key, service_hears)
from tuxtalk.hotkeys.keyboard_devices import (RESCAN_SECONDS, close_devices, devices_with_events,
                                              open_new_keyboards)
from tuxtalk.logger import setup_logger
from tuxtalk.ui.style import framed_dialog

logger = setup_logger(__name__)



def _title(which):
    """The name of the *which* key ("hold" or "toggle"), as its row shows it."""
    return tr("Push-to-talk") if which == "hold" else tr("Toggle mode")


def _capture_words():
    """What Change Key asks for, said to a screen reader."""
    return tr("Press F1 to F12, Right Ctrl, Right Alt, Scroll Lock or Left Ctrl+Space, "
              "or Esc to cancel.")


def _capture_prompt():
    """What Change Key asks for, shown while it waits."""
    return ('<span background="#FFA500" color="white"> '
            + tr("Press F1 to F12, Right Ctrl, Right Alt, Scroll Lock or Left Ctrl+Space "
                 "to set the hotkey... (ESC to cancel)") + ' </span>')

# A GTK key event with Alt (MOD1), Ctrl or Super held is not a dictation key:
# GNOME delivers Alt+F8 (begin-resize binding) to focused windows, and
# stripping the modifiers would make it look like a plain F8 press.
_NO_MODIFIER_MASK = (Gdk.ModifierType.MOD1_MASK |
                     Gdk.ModifierType.CONTROL_MASK |
                     Gdk.ModifierType.SUPER_MASK)
# The modifier Right Ctrl and Right Alt each set themselves, which their
# own release carries, and the Ctrl Left Ctrl+Space is held with, which its
# press carries too (_on_gtk_press).
_OWN_MODIFIER = {"Right Ctrl": Gdk.ModifierType.CONTROL_MASK,
                 "Right Alt": Gdk.ModifierType.MOD1_MASK,
                 CTRL_SPACE: Gdk.ModifierType.CONTROL_MASK}


def _gtk_key(event):
    """hotkey_test_keys.gtk_key_name for a GTK key *event*, Ctrl held or not."""
    return gtk_key_name(Gtk.accelerator_name(event.keyval, 0), event.hardware_keycode,
                        bool(event.state & Gdk.ModifierType.CONTROL_MASK))


def _hotkey_test_row(which, key):
    """(row, label, button, status) for one key in the hotkey test: "Push-to-
    talk: F8", a Change Key button a screen reader names by its key, and how
    the key tested."""
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    label = Gtk.Label(xalign=0)
    label.set_markup(f'<b>{_title(which)}:</b> {layout_label(key)}')
    label.set_size_request(200, -1)
    button = Gtk.Button(label=tr("Change Key"))
    button.set_size_request(120, -1)
    button.get_accessible().set_name(
        tr("Change the {name} key").format(name=_title(which).lower()))
    status = Gtk.Label(xalign=0)
    status.set_markup('<span color="#999999">' + tr('Not tested') + '</span>')
    row.pack_start(label, False, False, 0)
    row.pack_start(button, False, False, 0)
    row.pack_start(status, True, True, 0)
    return row, label, button, status


def _key_seen(service_can_read):
    """A tested key's status, as (markup, words for a screen reader). Only
    this dialog saw the key when the dictation service can't read the
    keyboards, or reads them through a hotkey helper too old for the key
    (hotkey_test_keys.service_hears)."""
    if service_can_read:
        return '<span color="#4CAF50">✓ ' + tr('Working!') + '</span>', tr("Working")
    seen = tr("Seen, not active yet")
    return f'<span color="#FF9800">✓ {seen}</span>', seen


def _hotkey_test_notice(service_can_read):
    """What makes the hotkeys work when the service can't read the keyboard
    yet, or None when it can."""
    if service_can_read:
        return None
    if uinput_helper.input_group_pending_restart():
        return tr("TuxTalk can't read the keyboard yet. These keys will work "
                  "once you restart your computer to finish the typing setup.")
    if secure_input.fix_uses_helper():
        # The hotkey helper: its hotkeys work as soon as it's installed.
        return tr("TuxTalk can't read the keyboard yet. Open {where} and these keys "
                  "will work.").format(where=uinput_helper.FIX_TYPING_PATH)
    return tr("TuxTalk can't read the keyboard yet. Open {where}, then restart your "
              "computer, and these keys will work.").format(where=uinput_helper.FIX_TYPING_PATH)


def _reading_notice(keyboards, keys):
    """(notice, gone_once_heard) for what the test reads, *keyboards*, and
    its dictation *keys*: the notice is None when it needs none, else it
    says why keys show as seen, not active: nothing to read, only a hotkey
    helper that says it reads no keyboard (one before 1.12 doesn't say), or
    one too old for this TuxTalk or these keys (secure_input.needs_update).
    *gone_once_heard* when it only may apply (a Logitech mouse may be all
    it's about): a key heard through the reader shows the keyboard is read."""
    if not keyboards:
        return _hotkey_test_notice(False), False
    if all(getattr(k, "helper_keyboards", None) == 0 for k in keyboards):
        return f"{uinput_helper.HELPER_SEES_NO_KEYBOARD}.", False
    version = next((k.helper_version for k in keyboards if hasattr(k, "helper_version")), None)
    if not secure_input.needs_update(version, keys):
        return None, False
    reason = secure_input.outdated_reason(version)
    uncertain = reason == secure_input.ALSO_MICE_REASON
    if uncertain:
        notice = tr("{reason}, so these keys may not reach TuxTalk yet. Preferences, "
                    "System, Show system check, Update Hotkey Helper updates it.")
    elif secure_input.missed_keyboard_reason(version):
        notice = tr("{reason}, so keys from that keyboard don't reach TuxTalk yet. "
                    "Preferences, System, Show system check, Update Hotkey Helper updates it.")
    else:
        notice = tr("{reason}, so some of these keys may not reach TuxTalk yet. Preferences, "
                    "System, Show system check, Update Hotkey Helper updates it.")
    return notice.format(reason=reason), uncertain


def _evdev():
    """evdev's (InputDevice, ecodes, list_devices), or None without evdev:
    the test then hears the keys through GTK alone."""
    try:
        from evdev import InputDevice, ecodes, list_devices
    except ImportError:
        logger.warning("evdev not available - falling back to GTK key events")
        return None
    logger.info("evdev available for hotkey testing")
    return InputDevice, ecodes, list_devices


def _stop_dictation_service():
    """Stop a dictation service started since the tray ended the one that
    ran (gracefully, before setup): none should be. It would hear F8 and F9
    before the test can."""
    try:
        if not service_launcher.find_service_pids():
            return
        logger.warning("A dictation service started during setup; stopping it")
        service_launcher.stop_dictation_service(force=True)
    except Exception as e:
        logger.warning(f"Error killing service: {e}")


class HotkeyTestDialog:
    """The test's window and what it has seen: the hold and toggle keys (as
    picked so far), which one Change Key waits for, and the keyboards read.

    Key events come from two readers, evdev on its own thread and GTK on
    the main one; both end in _on_key on GTK's thread."""

    def __init__(self, config):
        """The window for the keys on in *config*, F8 and F9 when it has none;
        what gets saved is decided when it closes (hotkeys_to_save)."""
        self.config = config
        self._evdev = _evdev()
        hold, toggle = config.hotkey, config.toggle_hotkey
        if not hold and not toggle:
            hold, toggle = "F8", "F9"
        # Without the row of a key that is switched off.
        self.keys = {which: key for which, key in (("hold", hold), ("toggle", toggle)) if key}
        self.capturing = None       # "hold" or "toggle" while Change Key waits for a key
        # Presses never mark a key as working, only releases do: the phantom
        # events a released keyboard grab produces are presses only. Events
        # before the dialog is up are ignored.
        self.ready = False
        # What the test reads, opened just before the dialog shows: evdev
        # devices or the hotkey helper. The reader thread owns them once it runs.
        self.keyboards = []
        # Whether evdev reads them, so a keyboard plugged in mid-test is
        # opened too; not when the hotkey helper reads them.
        self._rescan = False
        # What the reader reads now, as GTK's thread last heard it: whether
        # the dictation service would hear a key follows it (service_hears).
        self._reading_now = []
        self._stop = threading.Event()
        # Hardware key codes held down, to ignore GTK's auto-repeat: it sends
        # repeated presses while a key is held, with no "is_repeat" flag.
        self._held_keycodes = set()
        # Keys the reader heard: only these show as working. A key only this
        # window saw doesn't reach the dictation service, whatever reads the
        # keyboards for it (a hotkey helper that can't see the keyboard).
        self._heard_by_reader = set()
        self._notice_gone_once_heard = False     # see _reading_notice
        self.rows = {}              # "hold"/"toggle": (label, Change Key button, status)
        self.status_words = {"hold": tr("Not tested"), "toggle": tr("Not tested")}
        self.dialog = self._build()

    def _build(self):
        """The window: a row for each key, the status lines and Continue."""
        dialog, content = framed_dialog(
            tr("Test Your Hotkeys"), (550, 420), tr("Configure Your Hotkeys"),
            tr("Test both hotkeys to ensure they work on your system:") if len(self.keys) > 1
            else tr("Test your hotkey to make sure it works on your system:"))

        rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        rows_box.set_margin_top(10)
        for which in self.keys:
            row, label, button, status = _hotkey_test_row(which, self.keys[which])
            button.connect("clicked", self._on_change, which)
            self.rows[which] = (label, button, status)
            rows_box.pack_start(row, False, False, 0)
        content.pack_start(rows_box, False, False, 0)

        ready_label = Gtk.Label()
        ready_label.set_markup(
            '<span>' + (tr('Hold each hotkey, then release to confirm it works')
                        if len(self.keys) > 1
                        else tr('Press your hotkey, then release to confirm it works'))
            + '</span>')
        ready_label.set_xalign(0)
        ready_label.set_halign(Gtk.Align.CENTER)
        ready_label.set_margin_top(2)
        content.pack_start(ready_label, False, False, 0)

        # Shown when the service can't read the keyboard yet (set before show_all).
        self.keyboard_notice = Gtk.Label()
        self.keyboard_notice.set_line_wrap(True)
        self.keyboard_notice.set_xalign(0)
        self.keyboard_notice.set_no_show_all(True)
        content.pack_start(self.keyboard_notice, False, False, 0)

        self.capture_instruction = Gtk.Label()
        self.capture_instruction.set_markup(_capture_prompt())
        self.capture_instruction.set_margin_top(10)
        self.capture_instruction.set_no_show_all(True)
        content.pack_start(self.capture_instruction, False, False, 0)

        # Always connected: they return straight away until self.ready is set.
        dialog.connect("key-press-event", self._on_gtk_press)
        dialog.connect("key-release-event", self._on_gtk_release)

        info_label = Gtk.Label()
        info_label.set_markup(
            '<span><i>💡 ' + (tr('Both keys work: hold one to talk, or tap the other to start '
                                'and stop. You can change them anytime in Preferences.')
                             if len(self.keys) > 1 else
                             tr('You can change your key, or add the other one, anytime in '
                                'Preferences.'))
            + '</i></span>')
        info_label.set_line_wrap(True)
        info_label.set_xalign(0)
        info_label.set_margin_top(15)
        content.pack_start(info_label, False, False, 0)

        conflict_label = Gtk.Label()
        conflict_label.set_markup(
            '<span><i>⚠️ ' + tr('If a key doesn\'t respond, it may be used by another '
                               'application.') + '</i></span>')
        conflict_label.set_line_wrap(True)
        conflict_label.set_xalign(0)
        conflict_label.set_opacity(0.85)
        content.pack_start(conflict_label, False, False, 0)

        continue_button = Gtk.Button(label=tr("Continue"))
        continue_button.get_style_context().add_class("suggested-action")
        dialog.add_action_widget(continue_button, Gtk.ResponseType.OK)  # keys saved after run()
        return dialog

    def _on_change(self, _button, which):
        """Change Key: the next key pressed becomes the *which* key."""
        self.capturing = which
        self.capture_instruction.show()
        self._announce(which, _capture_words())
        for _label, button, _status in self.rows.values():
            button.set_sensitive(False)

    def _end_capture(self):
        """Change Key is no longer waiting for a key."""
        which, self.capturing = self.capturing, None
        self.capture_instruction.hide()
        self.capture_instruction.set_markup(_capture_prompt())
        for _label, button, _status in self.rows.values():
            button.set_sensitive(True)
        if which is not None:
            self._announce_status(which)

    def _announce(self, which, words):
        """Tell a screen reader what *which*'s row says now: the status and
        the Change Key prompt are plain labels, which it isn't told about,
        so they go in the row's button description, which it reads out."""
        self.rows[which][1].get_accessible().set_description(words)

    def _announce_status(self, which):
        """_announce *which*'s status, and after it the notice when the
        helper reading the keys is too old for them, which says why: shown
        as a label, it's read out only from here."""
        words = self.status_words[which]
        notice = (_reading_notice(self._reading_now, list(self.keys.values()))[0]
                  if self._reading_now else None)
        self._announce(which, f"{words}. {notice}" if notice else words)

    def _show_status(self, which, keyname):
        """Show how *keyname*, *which*'s key, tested: working only once the
        reader heard it, as the dictation service would."""
        heard = keyname in self._heard_by_reader and service_hears(self._reading_now, keyname)
        markup, words = _key_seen(heard)
        self.rows[which][2].set_markup(markup)
        self.status_words[which] = words
        self._announce_status(which)

    def _on_key(self, keyname, action="press", from_reader=False):
        """A key pressed or released, on GTK's thread, where Change Key's
        state is kept too; *from_reader* when the reader heard it, not only
        this window. While Change Key waits, a press picks the key;
        otherwise a release marks it as tested, since phantom events from a
        released keyboard grab are presses only."""
        if not self.ready:
            return False
        is_capture = self.capturing is not None
        if from_reader:
            self._heard_by_reader.add(keyname)
            if self._notice_gone_once_heard:
                self.keyboard_notice.hide()
        if loggable_key(keyname) == keyname:
            # Only test keys: without the hotkey helper this hears keys
            # typed in any window, and a line per letter would give away a
            # password's length and timing to the log.
            source = "reader" if from_reader else "window"
            logger.info(f"Hotkey test: {action} {keyname}, capture={is_capture}, "
                        f"heard by the {source}")
        if is_capture:
            if action == "press":
                self._capture(keyname)
        elif action == "release":
            self._mark_working(keyname)
        return False    # also run from GLib.idle_add: once

    def _capture(self, keyname):
        """Make *keyname* the key Change Key waits for, unless it can't be one."""
        if keyname == "Escape":
            self._end_capture()
            return
        if keyname == "Control_L":
            return      # it may begin Left Ctrl+Space: the key pressed with it decides
        other = self.keys.get("toggle" if self.capturing == "hold" else "hold", "")
        problem = captured_key_problem(keyname, other)
        if problem:
            # Stay in capture mode so the user can press another key.
            self.capture_instruction.set_markup(
                f'<span background="#E57373" color="white"> '
                f'{GLib.markup_escape_text(problem)} {tr("(ESC to cancel)")} </span>')
            self._announce(self.capturing,
                           f'{problem} {tr("Press another key, or Esc to cancel.")}')
            return
        self.keys[self.capturing] = keyname
        label = self.rows[self.capturing][0]
        label.set_markup(f'<b>{_title(self.capturing)}:</b> {layout_label(keyname)}')
        self._show_status(self.capturing, keyname)
        if self._reading_now:
            # A key the helper reading them is too old for brings the notice.
            self._show_reading(self._reading_now)
        self._end_capture()

    def _mark_working(self, keyname):
        """Show *keyname*'s row as tested, if it is one of the two keys."""
        for which, key in self.keys.items():
            if keyname == key:
                self._show_status(which, keyname)
                return

    def _on_gtk_press(self, _widget, event):
        """A dictation key for the test, or any key while Change Key waits
        for one. Other keys are the dialog's own, for using it without a
        mouse: Tab moves the focus, Space and Enter press the button; Space
        with Ctrl held is Left Ctrl+Space, which presses nothing."""
        if not self.ready or event.type != Gdk.EventType.KEY_PRESS:
            return True
        keyname = _gtk_key(event)
        is_capture = self.capturing is not None
        if not is_capture and keyname not in (*HOTKEY_CHOICES, *self.keys.values()):
            return False
        # A press carries no modifier of its own key: Right Ctrl's mask here
        # would let Left Ctrl+Right Ctrl through as Right Ctrl.
        held_with = _OWN_MODIFIER[CTRL_SPACE] if keyname == CTRL_SPACE else 0
        if event.state & _NO_MODIFIER_MASK & ~held_with:
            return True
        if event.hardware_keycode in self._held_keycodes:
            return True
        self._held_keycodes.add(event.hardware_keycode)
        self._on_key(keyname, action="press")
        return True

    def _on_gtk_release(self, _widget, event):
        """A key let go: the physical action that marks a key as working."""
        self._held_keycodes.discard(event.hardware_keycode)   # the next press is a fresh one
        if not self.ready:
            return False
        keyname = _gtk_key(event)
        if event.state & _NO_MODIFIER_MASK & ~_OWN_MODIFIER.get(keyname, 0):
            return False
        self._on_key(keyname, action="release")
        return False

    def _open_keyboards(self):
        """Open the keyboards as the dictation service does, or the hotkey
        helper in their place; without either, say what makes the keys work.
        Opened here rather than in the reader thread, so the very first key
        already shows whether the service will hear it."""
        if self._evdev is not None:
            input_device, ecodes, list_devices = self._evdev
            for dev in open_new_keyboards(self.keyboards, list_devices, input_device):
                logger.info(f"Hotkey test: reading keyboard {dev.name!r}")
            # With the hotkey helper the user isn't in the "input" group, so
            # the keyboards can't be opened here: hear the keys through the
            # helper, as the dictation service does. Without this the test
            # said the keys wouldn't work until a restart.
            helper = None if self.keyboards else hotkey_test_helper(
                ecodes, combos=self._saved_combos().values())
            if helper is not None:
                self.keyboards.append(helper)
            # Without the helper evdev reads them, from none yet if none is
            # plugged in: one plugged in mid-test still counts.
            self._rescan = helper is None
        if not self.keyboards:
            logger.warning("No keyboards found via evdev")
        self._show_reading(list(self.keyboards))

    def _show_reading(self, keyboards):
        """What the reader reads now, on GTK's thread: whether a key counts
        as working follows it, and without a keyboard the notice says what
        makes the keys work."""
        if self._stop.is_set():
            return False    # the window has closed
        self._reading_now = keyboards
        notice, self._notice_gone_once_heard = _reading_notice(keyboards,
                                                               list(self.keys.values()))
        if notice is None or (self._notice_gone_once_heard and self._heard_by_reader):
            self.keyboard_notice.hide()
        else:
            self.keyboard_notice.set_markup(
                f'<span color="#FF9800">{GLib.markup_escape_text(notice)}</span>')
            self.keyboard_notice.show()
        return False        # also run from GLib.idle_add: once

    def _open_plugged_in(self, reading):
        """Open, into *reading*, keyboards plugged in since the last look,
        and tell GTK's thread."""
        input_device, _ecodes, list_devices = self._evdev
        added = open_new_keyboards(reading, list_devices, input_device)
        for dev in added:
            logger.info(f"Hotkey test: reading keyboard {dev.name!r}, plugged in meanwhile")
        helper_keyboard_access.log_keyboards_out_of_reach()
        if added:
            GLib.idle_add(self._show_reading, list(reading))

    def _recount_helper(self, reading):
        """Ask the hotkey helper again how many keyboards it reads, on a
        connection of its own (the one in *reading* carries its key
        reports), and tell GTK's thread when that changed: a keyboard
        plugged in, or the last one gone. Its hello said it only once."""
        count = secure_input.keyboards_watched()
        if count is None:
            return              # gone a moment, or too old to say: as it was
        changed = [k for k in reading
                   if hasattr(k, "helper_keyboards") and k.helper_keyboards != count]
        for helper in changed:
            helper.helper_keyboards = count
        if changed:
            GLib.idle_add(self._show_reading, list(reading))

    def _keyboard_gone(self, reading, held_modifiers, pair):
        """A keyboard went mid-test: the keys it held will never come up, and
        GTK's thread hears what's left."""
        held_modifiers.clear()
        pair.forget()
        GLib.idle_add(self._show_reading, list(reading))

    def _saved_combos(self):
        """{name: hotkey_keys.ComboKey} for Left Ctrl+Space and the saved
        dictation keys that are combos (Alt+D): Change Key takes only the
        listed keys, so no other combo comes up during the test."""
        names = (CTRL_SPACE, self.config.hotkey, self.config.toggle_hotkey)
        combos = {name: hotkey_keys.dictation_combo(name) for name in names if name}
        return {name: combo for name, combo in combos.items() if combo}

    def _reader_loop(self):
        """Read the keyboards through evdev until the test ends, passing each
        key to _on_key on GTK's thread; this hears keys the desktop grabs
        before GTK sees them. A keyboard plugged in meanwhile is read too,
        as the service would. Closes the keyboards when done."""
        ecodes = self._evdev[1]
        reading = list(self.keyboards)  # its own; GTK's thread hears of it (_show_reading)
        logger.info(f"Hotkey test: reading {len(reading)} keyboard(s)")
        # Without this, a prior F8 press (e.g. from using TuxTalk just before
        # onboarding) still in the kernel's queue would show as "Working!".
        flush_pending_events(reading)
        modifier_codes = {ecodes.KEY_LEFTALT, ecodes.KEY_RIGHTALT,
                          ecodes.KEY_LEFTCTRL, ecodes.KEY_RIGHTCTRL,
                          ecodes.KEY_LEFTMETA, ecodes.KEY_RIGHTMETA,
                          ecodes.KEY_LEFTSHIFT, ecodes.KEY_RIGHTSHIFT}
        held_modifiers = set()
        # Which combo dictation key is down, across events: Left Ctrl+Space,
        # and the saved keys Preferences took pressed (Alt+D).
        combos = self._saved_combos()
        pair = combo_keys.Presses(combos.values())
        names = {combo.code: name for name, combo in combos.items()}
        on_gone = functools.partial(self._keyboard_gone, reading, held_modifiers, pair)
        last_error = None
        next_scan = time.monotonic() + RESCAN_SECONDS
        while not self._stop.is_set():
            try:
                if time.monotonic() >= next_scan:
                    next_scan = time.monotonic() + RESCAN_SECONDS
                    if self._rescan:
                        self._open_plugged_in(reading)
                    else:
                        self._recount_helper(reading)
                ready = devices_with_events(reading, 0.1)
                # A keyboard unplugged with Ctrl held must not leave Ctrl held.
                for event in read_ready(reading, ready, on_gone=on_gone):
                    if event.type != ecodes.EV_KEY:
                        continue
                    # Releases count too: they are what marks a key as
                    # working, and GTK never sees a grabbed key.
                    found = evdev_key_action(event, held_modifiers,
                                             modifier_codes, evdev_key_name, pair, names)
                    if found:
                        keyname, action = found
                        GLib.idle_add(self._on_key, keyname, action, True)
            except Exception as e:
                # Logged once: the loop tries again every 0.1 s.
                if not self._stop.is_set() and str(e) != last_error:
                    logger.info(f"Hotkey test: reading the keyboards failed: {e}")
                    last_error = str(e)
                time.sleep(0.1)
        close_devices(reading)      # read_ready closed the ones that went

    def _save_keys(self, confirmed):
        """Save the keys the test ended with. Whatever closed the dialog, the
        settings never end up without a hotkey: the service then watches no
        key at all."""
        hold, toggle = hotkeys_to_save(self.config, self.keys.get("hold", ""),
                                       self.keys.get("toggle", ""), confirmed)
        if (hold, toggle) == (self.config.hotkey, self.config.toggle_hotkey):
            return
        self.config.hotkey, self.config.toggle_hotkey = hold, toggle
        try:
            config.save_changes(hotkey=hold, toggle_hotkey=toggle)
        except Exception as e:
            # save_changes refuses to write when the settings file could
            # not be read; onboarding still moves on.
            logger.error(f"Could not save hotkey choice: {e}")

    def run(self):
        """Show the test until Continue or close, then save the keys. True
        after Continue."""
        # Clear GNOME's Alt+F8/Alt+F7 bindings before show_all(): GNOME may send a
        # synthetic F8 to whichever window has focus while it applies the change,
        # and that must not be this dialog. gnome_keybindings saves the originals
        # to a file first, so a crash can't lose them.
        gnome_saved = gnome_keybindings.disable_for_hotkey_test()
        if gnome_saved:
            time.sleep(0.3)  # let GNOME process the change before we take focus

        # Bound before the try so the finally can always clean it up, however
        # early an exception lands.
        reader = None
        response = Gtk.ResponseType.NONE
        try:
            # Stop the dictation service BEFORE showing the dialog so its evdev
            # keyboard grab is released cleanly. If it went AFTER the dialog got
            # focus, the kernel would release a stuck F8 key state and flood the
            # dialog with phantom key-repeat events via GTK, making F8 appear
            # "Working!" before being pressed.
            _stop_dictation_service()
            time.sleep(0.3)  # Allow kernel/X server to settle keyboard state
            self._open_keyboards()
            self.dialog.show_all()
            if self.keyboards or self._rescan:
                reader = threading.Thread(target=self._reader_loop, daemon=True)
                reader.start()
            self.ready = True
            response = self.dialog.run()
            self.dialog.destroy()
        finally:
            self.ready = False      # keys the reader still has queued change nothing
            # Always: gsettings persists across reboots, so a skipped restore
            # would leave Alt+F8/Alt+F7 dead.
            gnome_keybindings.restore(gnome_saved)
            self._stop.set()
            if reader is not None:
                reader.join(timeout=1.0)
            else:
                close_devices(self.keyboards)    # the reader thread closes them otherwise
            self._save_keys(response == Gtk.ResponseType.OK)
        logger.info("Hotkey test complete")
        return response == Gtk.ResponseType.OK


def show_hotkey_test_dialog():
    """Run the first-run hotkey test for the saved keys; True after Continue."""
    return HotkeyTestDialog(config.load_config()).run()
