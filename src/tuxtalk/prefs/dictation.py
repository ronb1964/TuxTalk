"""Preferences, Dictation tab: the dictation keys, the language and the
speech model (prefs/speech.py), start at login and Power Saving, and the
question after OK or Apply when a hotkey changed."""
import os
import threading
import time

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from tuxtalk import pkexec_runner
from tuxtalk.install import update_offers
from tuxtalk.help import tours
from tuxtalk.wake import words as wake_words
from tuxtalk.hotkeys.dictation_keys import (HOTKEY_CHOICES, picked_name, shown_name,
                                          switched_off)
from tuxtalk.hotkeys.hotkey_labels import dropdown_entries, hands_free_label
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.ui.message_box import message_dialog, show_message
from tuxtalk.plain_words import listed
from tuxtalk.prefs.hotkey_test import run_hotkey_test
from tuxtalk.prefs.key_capture import refusal_for
from tuxtalk.prefs.speech import SpeechSection
from tuxtalk.prefs.system_check import UPDATE_HELPER_LABEL
from tuxtalk.prefs.tab import (Page, Tab, dropdown, fold, follow_choice, scroll_into_view,
                               setting, tip_label, under_label)
from tuxtalk.ui.style import WARNING_AMBER, one_column

logger = setup_logger(__name__)

# The More shortcuts dropdowns: (key, what the entry says). These avoid the
# usual clashes: Ctrl+Shift combos are browsers', Super+H minimises on GNOME.
CHEAT_SHEET_KEYS = [
    ("", tr("None (disabled)")),
    ("Ctrl+Alt+V", tr("Ctrl+Alt+V (recommended)")),
    ("Ctrl+Alt+H", picked_name("Ctrl+Alt+H")),
    ("Ctrl+Super+V", picked_name("Ctrl+Super+V")),
    ("Ctrl+Super+H", picked_name("Ctrl+Super+H")),
]
PASTE_LAST_KEYS = [
    ("", tr("None (disabled)")),
    ("Ctrl+Alt+P", tr("Ctrl+Alt+P (recommended)")),
    ("Ctrl+Super+P", picked_name("Ctrl+Super+P")),
]
# Not Ctrl+Alt+S: KDE Connect opens its SMS window with it.
PREFERENCES_KEYS = [
    ("", tr("None (disabled)")),
    ("Ctrl+Alt+O", tr("Ctrl+Alt+O (recommended)")),
    ("Ctrl+Super+O", picked_name("Ctrl+Super+O")),
]
WAKE_MUTE_KEYS = [
    ("", tr("None (disabled)")),
    ("Ctrl+Alt+W", tr("Ctrl+Alt+W (recommended)")),
    ("Ctrl+Super+W", picked_name("Ctrl+Super+W")),
]

# What the hold and toggle dropdowns show while neither key is set up yet.
_KEY_SHOWN_WHEN_BLANK = {"hotkey": "F8", "toggle_hotkey": "F9"}
# The id of the dropdowns' last entry, "Other key or combination…" (_press_a_key).
_OTHER_KEY = "other"




def hotkey_change_message(cfg, changed, refused, apps=None, unheard=(), others=()):
    """(title, text, offer the test, a key clashes) for the question after OK or
    Apply, or None.

    *changed*: the settings keys changed; *refused*: keys KDE already uses
    (kwin_hotkeys.refused_since), None when unknown; *apps*: {key: app} for
    those that open an app (kwin_hotkeys.app_shortcuts_since); *unheard*: new
    keys the running hotkey helper is too old to report; *others*: who else
    uses a new key (ctrl_space_clashes.Clash for a Left Ctrl+Space just
    picked, desktop_shortcut_clashes.ShortcutClash on GNOME and COSMIC). A changed key is
    offered the same test first run gives it; a key the helper won't report
    is offered the update first (Update Helper), and the test after it.

    A key KDE also uses comes first, in the title as well: someone who reads
    only the top of the window must still learn that the key does two things.
    Whoever else uses a key follows KDE's paragraph and, as a title, comes
    after KDE's.
    """
    clashes = _kde_clashes(cfg, changed, refused, apps)
    lines = [_clash_line(name, app) for name, app in clashes]
    lines += [clash.paragraph() for clash in others]

    roles = (("hotkey", tr("Your hold-to-talk key is now {key}.")),
             ("toggle_hotkey", tr("Your tap-to-start key is now {key}.")))
    new_keys = [line.format(key=shown_name(cfg.get(key))) for key, line in roles
                if key in changed and cfg.get(key)]
    lines += new_keys
    if unheard:
        lines.append(_helper_update_line(unheard))
    offer_test = bool(new_keys) and not unheard
    if offer_test:
        lines += _test_offer_lines()
    if not lines:
        return None
    return (_question_title(clashes, unheard, others), "\n\n".join(lines), offer_test,
            bool(clashes or others))


def _kde_clashes(cfg, changed, refused, apps):
    """[(our name for the key, the app or None)] for the changed dictation keys
    and shortcuts KDE already uses."""
    # KDE reports keys in Qt's spelling (Super is "Meta"): map back to ours.
    from tuxtalk.shortcuts.hotkey_claims import qt_key_sequence
    from tuxtalk.settings_schema import HOTKEY_KEYS, SHORTCUT_KEYS
    all_keys = (*HOTKEY_KEYS, *SHORTCUT_KEYS)
    if not changed & set(all_keys):
        return []
    ours = {qt_key_sequence(cfg.get(k)): cfg.get(k) for k in all_keys if cfg.get(k)}
    return [(ours[key], (apps or {}).get(key)) for key in refused or [] if key in ours]


def _helper_update_line(unheard):
    """hotkey_change_message's paragraph on keys the hotkey helper is too old for."""
    if len(unheard) == 1:
        text = tr("The hotkey helper on this computer is older than this TuxTalk and doesn't "
                  "report {keys}, so it does nothing yet. Update Helper updates it now: one "
                  "password prompt, no restart. Then try the key in the test.")
    else:
        text = tr("The hotkey helper on this computer is older than this TuxTalk and doesn't "
                  "report {keys}, so they do nothing yet. Update Helper updates it now: one "
                  "password prompt, no restart. Then try the keys in the test.")
    return text.format(keys=listed([shown_name(key) for key in unheard]))


def _test_offer_lines():
    """hotkey_change_message's paragraphs offering the hotkey test."""
    return [tr("Try it once in the test to make sure it reaches TuxTalk. On some "
               "laptops the F-keys change the brightness or volume unless you hold Fn; "
               "Right Ctrl, Right Alt, Scroll Lock and Left Ctrl+Space never need it."),
            # So Not Now isn't a dead end: the Test Hotkeys button can be below the fold.
            tr("You can also test it later with Test Hotkeys, under the hotkeys on "
               "the Dictation tab.")]


def _clash_line(name, app):
    """hotkey_change_message's paragraph on key *name*, which KDE uses: to
    open *app*, or (None) for one of its own shortcuts."""
    if app:
        return tr("KDE opens {app} with {key}, so pressing {key} does that too. Pick another "
                  "key, or change that shortcut in System Settings, Keyboard, Shortcuts.").format(
                      app=app, key=shown_name(name))
    return tr("KDE already uses {key} for one of its own shortcuts, so pressing it does that "
              "too. Pick another key if that gets in the way.").format(key=shown_name(name))


def _question_title(clashes, unheard, others=()):
    """hotkey_change_message's title: a key KDE uses first, then who else
    uses a new key, then keys the hotkey helper is too old for, else the
    offer of the test."""
    if len(clashes) > 1:
        return tr("KDE already uses some of these keys")
    if clashes and clashes[0][1]:
        return tr("{key} also opens {app}").format(key=shown_name(clashes[0][0]), app=clashes[0][1])
    if clashes:
        return tr("KDE already uses {key}").format(key=shown_name(clashes[0][0]))
    if others:
        return others[0].title()
    if unheard:
        return (tr("{keys} needs a newer hotkey helper") if len(unheard) == 1
                else tr("{keys} need a newer hotkey helper")).format(
                    keys=listed([shown_name(key) for key in unheard]))
    return tr("Try your new hotkey?")


class DictationTab(Tab):
    """The Dictation tab. Its language and speech model settings are .speech."""

    def build(self):
        """The tab's page: a card each for the keys, the language, the speech
        model, and start-up and Power Saving."""
        page = Page()
        # First on the first tab: the keys are the one thing most people change.
        keys = page.card(tr("Dictation keys"), "⌨️")
        row = self._build_keys(keys)
        if not os.environ.get("FLATPAK_ID"):
            # The portal binds the two dictation keys alone (input_backends).
            self._build_shortcuts(keys, row)
        language = page.card(tr("Language"), "🌐")
        self.speech = SpeechSection(self.win)
        self.speech.build(page.card(tr("Speech model"), "🧠"), language)
        power = page.card(tr("Start-up and power"), "⚡")
        self._build_startup(power)
        self._build_power_saving(power, 1)
        return page

    def _build_keys(self, grid):
        """The hold and toggle keys, hands-free and Test Hotkeys; returns the
        next free row."""
        self.hotkey_label = tip_label(
            tr("Hold-to-talk key"),
            tr("Hold this key while speaking — release to stop and transcribe.\n"
               "Both keys work at the same time. Pick None to switch one off.\n"
               "Recommended: F8 (default). Avoid: F1, F5, F11, F12.\n"
               "F-keys that need Fn held? Right Ctrl, Right Alt, Scroll Lock and\n"
               "Left Ctrl+Space don't. Other key or combination… takes another key\n"
               "that types nothing, or Ctrl, Alt or the Windows key with a letter or\n"
               "an F-key, such as Alt+D."))
        # Last in each list: any other key, or a combination (Alt+D), pressed.
        entries = dropdown_entries()
        costs = {key: cost for key, _entry, cost in entries}
        hotkeys = [("", tr("None (disabled)")), *((key, entry) for key, entry, _cost in entries),
                   (_OTHER_KEY, tr("Other key or combination…"))]
        self.hotkey_combo = self._hotkey_combo(self.hotkey_label, hotkeys)
        row = setting(grid, 0, self.hotkey_label, tr("Hold it, talk, let go: your words are "
                         "typed where the cursor is."), self.hotkey_combo)

        self.toggle_label = tip_label(
            tr("Tap-to-start key"),
            tr("Press once to start recording, press again to stop.\n"
               "Double-tap it for hands-free (the option under this row):\n"
               "the recording stops by itself when you stop talking.\n"
               "Both keys work at the same time. Pick None to switch one off.\n"
               "Recommended: F9 (default)."))
        self.toggle_combo = self._hotkey_combo(self.toggle_label, hotkeys)
        row = setting(grid, row, self.toggle_label, tr("Tap it once to start and again to stop: "
                         "for longer dictations."), self.toggle_combo)
        # Both combos exist now, so set their selections together.
        self._apply_hotkey_fallbacks(HOTKEY_CHOICES)
        self.hotkey_combo.connect("changed", self._on_key_picked, "hotkey", self.toggle_combo)
        self.toggle_combo.connect("changed", self._on_key_picked, "toggle_hotkey",
                                  self.hotkey_combo)
        follow_choice(self.hotkey_combo, self.hotkey_label, costs.get)
        follow_choice(self.toggle_combo, self.toggle_label, costs.get)

        row = self._hands_free_row(grid, row)

        test_btn = Gtk.Button(label=tr("Test Hotkeys"))
        test_btn.connect("clicked", lambda _b: run_hotkey_test(self.window, self.config))
        test_btn.get_child().set_xalign(0.5)
        test_btn.set_tooltip_text(tr("Test your configured hotkeys to make sure they work"))
        test_btn.set_halign(Gtk.Align.START)
        grid.attach(test_btn, 0, row, 2, 1)
        row += 1
        if os.environ.get("FLATPAK_ID"):
            row = self._build_flatpak_note(grid, row, test_btn)
        return row

    def _hands_free_row(self, grid, row):
        """Hands-free: double-tap the toggle key and the recording stops by
        itself when you go quiet (audio/silence.py). A single tap stays a plain
        toggle. Shown on the Flatpak too: its toggle shortcut double-taps the
        same way. Returns the next row."""
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        check = Gtk.CheckButton()

        # Names the key and follows the dropdown above; greyed without one,
        # except on the Flatpak, where the desktop holds the key.
        def follow_toggle_key(combo):
            key = combo.get_active_id()
            check.set_label(hands_free_label(key))
            check.set_sensitive(bool(key or os.environ.get("FLATPAK_ID")))
        follow_toggle_key(self.toggle_combo)
        self.toggle_combo.connect("changed", follow_toggle_key)
        check.set_active(bool(self.config.get("auto_stop_silence", False)))
        adj = Gtk.Adjustment(value=float(self.config.get("auto_stop_seconds", 2.0)),
                             lower=0.5, upper=10.0, step_increment=0.5)
        spin = Gtk.SpinButton(adjustment=adj, digits=1)
        spin.connect("scroll-event", lambda *a: True)  # no accidental scroll changes
        # Always editable: the wake word's dictations (Labs) stop after the
        # same silence, with double-tap off too.
        check.connect("toggled", lambda x: self.update_config("auto_stop_silence",
                                                              x.get_active()))
        spin.connect("value-changed",
                     lambda x: self.update_config("auto_stop_seconds", round(x.get_value(), 1)))
        seconds = Gtk.Label(label=tr("seconds of silence"))
        # What a screen reader, and the search, name the box by: the line
        # it sits in reads "Stop after 2.0 seconds of silence".
        seconds.get_accessible().set_name(tr("Seconds of silence before hands-free stops"))
        seconds.set_mnemonic_widget(spin)
        box.pack_start(Gtk.Label(label=tr("Stop after")), False, False, 0)
        box.pack_start(spin, False, False, 0)
        box.pack_start(seconds, False, False, 0)
        # At the card's right edge, where every other control ends.
        box.pack_end(tours.show_me("hands_free", tr("hands-free")), False, False, 0)
        tip = (
            tr("Double-tap your toggle key (two quick taps), talk, and when you stop\n"
               "talking the recording ends and your text is typed by itself. With beeps\n"
               "on, a short high beep confirms the double-tap.\n\n"
               "A single tap is still a plain on/off toggle that runs until you tap\n"
               "again, however long you pause. Hands-free waits until you have actually\n"
               "started talking, and a pause shorter than this setting does not stop it.\n"
               "Hold-to-talk is not affected."))
        check.set_tooltip_text(tip)
        box.set_tooltip_text(tip)
        row = setting(grid, row, check, tr("Double-tap the key and talk: the recording stops "
                         "by itself when you go quiet."))
        # Under the tickbox, as Power Saving's minutes are: beside it, it took
        # the room of every text in the card.
        under_label(check, box)
        grid.attach(box, 0, row, 2, 1)
        return row + 1

    def _build_flatpak_note(self, grid, row, test_btn):
        """On the Flatpak the dictation keys belong to the desktop's
        global-shortcuts portal, not this config, and Test Hotkeys uses evdev,
        which the sandbox blocks: the key controls are hidden and a note says
        where the keys live. The dropdowns still exist, hidden, so saving
        reads them as everywhere else. Returns the next free row."""
        from tuxtalk.desktop.detect import flatpak_hotkey_hint, get_desktop_environment
        # Each key's whole row: its label's box holds the line saying what
        # the key does, which would stand there alone.
        rows = []
        for widget in (self.hotkey_label, self.toggle_label):
            while widget.get_parent() is not grid:
                widget = widget.get_parent()
            rows.append(widget)
        for widget in (*rows, self.hotkey_combo, self.toggle_combo, test_btn):
            widget.set_no_show_all(True)
            widget.hide()
        note = Gtk.Label()
        note.set_markup(tr("🔒 <b>Dictation keys are set by your desktop, not here.</b>\n")
                        + flatpak_hotkey_hint())
        note.set_xalign(0)
        note.set_line_wrap(True)
        note.set_margin_top(4)
        grid.attach(note, 0, row, 2, 1)
        row += 1

        # On KDE, typing through the remote-control portal shows "Remote control
        # session started" after every dictation. This reopens the steps for
        # turning it off, the window shown once after first run.
        if get_desktop_environment() == "kde":
            from tuxtalk.first_run.notification_help import show_notification_help_window
            button = Gtk.Button(label=tr("🔔 Turn off the “remote control” notification…"))
            button.get_child().set_xalign(0.0)
            button.set_halign(Gtk.Align.START)
            button.set_margin_top(8)
            button.set_tooltip_text(
                tr("KDE shows a popup after every dictation. Opens step-by-step "
                   "instructions in a window that stays on top while you do it."))
            button.connect("clicked", lambda _b: show_notification_help_window())
            grid.attach(button, 0, row, 2, 1)
            row += 1
        return row

    def _build_shortcuts(self, grid, row):
        """The More shortcuts fold at *row*: the commands cheat sheet, Paste
        Last Dictation, Open Preferences and the wake word's pause key. They
        work out of the box, so they stay folded and the card shows only the
        keys people dictate with."""
        self.shortcuts_fold = fold(grid, row, tr("Show more shortcuts"),
                                             tr("Hide more shortcuts"), tr("More shortcuts"))
        shortcuts = self.shortcuts_fold.content

        label = Gtk.Label(label=tr("Commands cheat sheet"), xalign=0)
        label.set_tooltip_text(
            tr("Press this key combo to pop up a quick reference of all voice commands.\n"
               "Leave set to 'None' to disable the shortcut.\n"
               "The reference is also available from the tray menu."))
        self.vc_hotkey_combo = self._shortcut_combo(label, CHEAT_SHEET_KEYS,
                                                    "voice_commands_hotkey")
        setting(shortcuts, 0, label, "", self.vc_hotkey_combo)

        # Types the last dictation again, for when it went to the wrong window
        # (hotkeys._paste_last_dictation).
        label = Gtk.Label(label=tr("Paste Last Dictation"), xalign=0)
        label.set_tooltip_text(
            tr("Press this key combo to type your last dictation again where the cursor is,\n"
               "for when it went to the wrong window. It types once you let go of the keys.\n"
               "Leave set to 'None' to turn it off."))
        self.pl_hotkey_combo = self._shortcut_combo(label, PASTE_LAST_KEYS, "paste_last_hotkey")
        setting(shortcuts, 1, label, "", self.pl_hotkey_combo)

        label = Gtk.Label(label=tr("Open Preferences"), xalign=0)
        label.set_tooltip_text(
            tr("Press this key combo to open Preferences, ready to type in its search box.\n"
               "With Preferences open behind other windows, it brings it to the front.\n"
               "Leave set to 'None' to turn it off."))
        self.prefs_hotkey_combo = self._shortcut_combo(label, PREFERENCES_KEYS,
                                                       "preferences_hotkey")
        setting(shortcuts, 2, label, "", self.prefs_hotkey_combo)

        # Wake words (TuxTalk Labs): kept from apps only while they're on.
        label = Gtk.Label(label=tr("Pause wake word"), xalign=0)
        label.set_tooltip_text(
            tr("With the wake word on (TuxTalk Labs), press this key combo to stop\n"
               "listening for it, and again to listen again. The tray menu does the same.\n"
               "With the wake word off the combo does nothing and stays the apps'.\n"
               "Leave set to 'None' to turn it off."))
        self.wake_mute_combo = self._shortcut_combo(label, WAKE_MUTE_KEYS,
                                                    "wake_mute_hotkey")
        setting(shortcuts, 3, label, "", self.wake_mute_combo)
        if not wake_words.offered():
            for widget in (label.get_parent(), self.wake_mute_combo):
                widget.set_no_show_all(True)
        self._update_shortcuts_summary()

    def _build_startup(self, grid):
        """Start at login, the card's first row."""
        check = Gtk.CheckButton(label=tr("Launch TuxTalk at login"))
        check.set_active(self.config.get("launch_at_login", False))
        check.connect("toggled", lambda x: self.update_config("launch_at_login", x.get_active()))
        check.set_tooltip_text(tr("Automatically start TuxTalk when you log in to your desktop.\n"
                                  "Useful for having dictation always available."))
        setting(grid, 0, check, tr("TuxTalk starts with your desktop, so your keys always work."))

    def show_saved(self):
        """Show what was just saved: the tray may have changed the model and
        device, or Power Saving (Battery saver), while this window was open,
        and the save kept that."""
        # Without the tickbox's own reaction, which scrolls the tab to show
        # the minutes: nobody ticked it here.
        self.timeout_check.handler_block_by_func(self._on_auto_timeout_toggled)
        self.timeout_check.set_active(self.config.get("auto_timeout_enabled", False))
        self.timeout_check.handler_unblock_by_func(self._on_auto_timeout_toggled)
        self.update_timeout_ui_state()
        self.timeout_spin.set_value(self.config.get("auto_timeout_minutes", 5))
        self.speech.show_saved()

    def _build_power_saving(self, grid, row):
        """Power Saving at *row*: the tickbox, and under it the minutes and
        what happens then, hidden with it off (update_timeout_ui_state)."""
        check = self.timeout_check = Gtk.CheckButton(
            label=tr("Save power when dictation isn't used for a while"))
        check.set_active(self.config.get("auto_timeout_enabled", False))
        check.connect("toggled",
                      lambda x: self.update_config("auto_timeout_enabled", x.get_active()))
        check.connect("toggled", self._on_auto_timeout_toggled)
        check.set_tooltip_text(
            tr("Saves battery on a laptop: after the minutes below without dictating, the\n"
               "speech model lets go of the processor and the graphics card. Your keys keep\n"
               "working, and the next dictation loads it again.\n\n"
               "On by default on laptops, off on desktop computers."))
        row = setting(grid, row, check, tr("Lets the processor and graphics card rest after a "
                         "while without dictating. On by default on laptops."))

        self.timeout_label = Gtk.Label(label=tr("After"), xalign=0)
        self.timeout_spin = Gtk.SpinButton()
        self.timeout_spin.set_range(1, 60)
        self.timeout_spin.set_increments(1, 5)
        self.timeout_spin.set_value(self.config.get("auto_timeout_minutes", 5))
        self.timeout_spin.connect("value-changed", lambda x: self.update_config(
            "auto_timeout_minutes", int(x.get_value())))
        self.timeout_spin.connect("scroll-event", lambda *a: True)  # no accidental changes
        self.timeout_spin.set_tooltip_text(
            tr("Minutes without dictating before the speech model rests."))
        self.timeout_minutes_label = Gtk.Label(label=tr("minutes without dictating"), xalign=0)
        self.timeout_minutes_label.set_mnemonic_widget(self.timeout_spin)
        minutes = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        under_label(check, minutes)
        minutes.pack_start(self.timeout_label, False, False, 0)
        minutes.pack_start(self.timeout_spin, False, False, 0)
        minutes.pack_start(self.timeout_minutes_label, False, False, 0)
        grid.attach(minutes, 0, row, 2, 1)

        self.timeout_note = Gtk.Label(xalign=0)
        self.timeout_note.set_text(
            tr("Your keys keep working. The first dictation after a rest takes a few "
               "seconds longer while the speech model loads again."))
        self.timeout_note.set_line_wrap(True)
        self.timeout_note.set_max_width_chars(70)
        self.timeout_note.set_opacity(0.7)
        under_label(check, self.timeout_note)
        grid.attach(self.timeout_note, 0, row + 1, 2, 1)

    def _hotkey_combo(self, label, entries):
        """A key dropdown of *entries* [(key, its label)], which a screen
        reader names by *label*. The tooltip stays on the label: on the
        combo it gets in the way of the popup."""
        combo = dropdown(Gtk.ComboBoxText())
        for key, text in entries:
            combo.append(key, text)
        # 17 keys and more, with labels like "Right Ctrl (stops working as
        # Ctrl)": as a grid they were wider than the window.
        one_column(combo)
        label.set_mnemonic_widget(combo)
        return combo

    def _shortcut_combo(self, label, entries, setting):
        """A More shortcuts dropdown for *setting*. A saved key the list
        doesn't have (a hand edit) is added to it: it's the key in use, and
        shown as None, picking None would change nothing."""
        current = self.config.get(setting, "")
        if current not in dict(entries):
            entries = [*entries, (current, picked_name(current))]
        combo = self._hotkey_combo(label, entries)
        combo.set_active_id(current)
        combo.connect("changed", self._on_shortcut_picked, setting)
        return combo

    def _on_shortcut_picked(self, combo, setting):
        """A More shortcuts key picked: refused, and the dropdown put back,
        when a dictation key that worked would stop because the shortcut
        answers first (prefs_key_capture.refusal_for), as picking the
        dictation key after the shortcut is refused."""
        shortcut, before = combo.get_active_id() or "", self.config.get(setting, "")
        if shortcut == before:
            return      # put back after a refusal
        after = {**self.config, setting: shortcut}
        for key, other, mine in (("hotkey", "toggle_hotkey", tr("{key} is already your hold key")),
                                 ("toggle_hotkey", "hotkey",
                                  tr("{key} is already your toggle key"))):
            dictation_key, beside = self.config.get(key) or "", self.config.get(other) or ""
            why = shortcut and dictation_key and refusal_for(dictation_key, beside, after)
            if why and not refusal_for(dictation_key, beside, self.config):
                combo.popdown()
                show_message(self.window, Gtk.MessageType.WARNING,
                             mine.format(key=shown_name(dictation_key)), why)
                combo.set_active_id(before)
                return
        self.update_config(setting, shortcut)
        self._update_shortcuts_summary()

    def _apply_hotkey_fallbacks(self, hotkeys):
        """Select the saved hotkeys. One blank key is switched off and shows
        None. Both blank (first run closed early) show F8 and F9, recorded in
        the settings, so what the dropdowns show is what OK saves: blank keys
        don't dictate, and picking the key already shown emits no 'changed'
        to correct them. A saved key the list doesn't have (a combination
        pressed, or a hand edit) is added to it, as _shortcut_combo does: it's
        the key in use, never replaced unasked. On the Flatpak the desktop
        holds the keys, so the fallback is shown only."""
        shown = {key: self._shown_key(key) for key in _KEY_SHOWN_WHEN_BLANK}
        for key, combo in (("hotkey", self.hotkey_combo), ("toggle_hotkey", self.toggle_combo)):
            saved = self.config.get(key) or ""
            if saved and saved not in hotkeys:
                # before "Other…"
                combo.insert(len(combo.get_model()) - 1, saved, picked_name(saved))
            combo.set_active_id(shown[key])
            if not saved and not os.environ.get("FLATPAK_ID"):
                self.config[key] = shown[key]

    def _shown_key(self, setting):
        """The key *setting*'s dropdown stands for: the saved one, none for a
        key switched off, F8 or F9 before either is set up."""
        key = self.config.get(setting) or ""
        other = "toggle_hotkey" if setting == "hotkey" else "hotkey"
        if key or switched_off(key, self.config.get(other)):
            return key
        return _KEY_SHOWN_WHEN_BLANK[setting]

    def _on_key_picked(self, combo, setting, other):
        """A hold or toggle key picked, or None to switch it off. One that
        _key_refused refuses is said, and the dropdown goes back. A blank key
        (kept blank on the Flatpak) goes back to the key shown for it, which
        isn't recorded as picked."""
        key = combo.get_active_id()
        shown = self._shown_key(setting)
        if key == shown:
            return      # put back after a refusal: nothing new picked
        if key == _OTHER_KEY:
            self._press_a_key(combo, setting, other, shown)
            return
        refused = self._key_refused(key, other.get_active_id() or "", setting)
        if refused:
            combo.popdown()     # not left drawn over the message
            show_message(self.window, Gtk.MessageType.WARNING, *refused)
            combo.set_active_id(shown)
            return
        self.update_config(setting, key)

    def _key_refused(self, key, other, setting):
        """(title, why) when dictation key *key* can't be the *setting* key
        beside *other*, or None: none while the other is none too, the same
        key as the other one (one key can't both hold and toggle), or anything
        the capture window refuses (prefs_key_capture.refusal_for), since a
        saved key that ends in the other's key is cleared on the next load."""
        if not key:
            if other:
                return None
            return (tr("One dictation key has to stay on"),
                    tr("Turn the other one on first, then you can switch this one off."))
        hold = setting == "hotkey"
        if key == other:
            if hold:
                return (tr("{key} is already your toggle key").format(key=shown_name(key)),
                        tr("Pick another key, or give the toggle key another one first."))
            return (tr("{key} is already your hold key").format(key=shown_name(key)),
                    tr("Pick another key, or give the hold key another one first."))
        why = refusal_for(key, other, self.config)
        if not why:
            return None
        return (tr("{key} can't be your hold key") if hold
                else tr("{key} can't be your toggle key")).format(key=shown_name(key)), why

    def _press_a_key(self, combo, setting, other, shown):
        """"Other key or combination…": ask for the key by pressing it
        (prefs_key_capture), and pick it in *combo*, added to its list when
        it isn't there; else *combo* goes back to *shown*."""
        from tuxtalk.prefs.key_capture import ask
        combo.popdown()
        role = "hold" if setting == "hotkey" else "toggle"
        picked = ask(self.window, role, other.get_active_id() or "", self.config)
        if picked and not any(row[1] == picked for row in combo.get_model()):
            combo.insert(len(combo.get_model()) - 1, picked, picked_name(picked))  # before "Other…"
        combo.set_active_id(picked or shown)

    def _update_shortcuts_summary(self):
        """The keys beside the More shortcuts button, as they are now."""
        def key(combo):
            return shown_name(combo.get_active_id()) or tr("off")
        parts = [tr("cheat sheet {key}").format(key=key(self.vc_hotkey_combo)),
                 tr("paste last {key}").format(key=key(self.pl_hotkey_combo)),
                 tr("Preferences {key}").format(key=key(self.prefs_hotkey_combo))]
        if wake_words.offered():
            parts.append(tr("wake word {key}").format(key=key(self.wake_mute_combo)))
        self.shortcuts_fold.set_summary(GLib.markup_escape_text(" · ".join(parts)))

    def _on_auto_timeout_toggled(self, checkbox):
        """Show or hide the minutes with the Power Saving tickbox."""
        self.update_timeout_ui_state()
        if checkbox.get_active():
            # The last thing on the Dictation tab: what it just showed (the
            # minutes and what happens then) would sit below the window's edge.
            scroll_into_view(self.timeout_note)

    def update_timeout_ui_state(self):
        """The Power Saving minutes show only with its tickbox ticked."""
        shown = self.config.get("auto_timeout_enabled", False)
        for widget in (self.timeout_label, self.timeout_spin, self.timeout_minutes_label,
                       self.timeout_note):
            widget.set_visible(shown)

    # --- After OK or Apply ------------------------------------------------------

    def after_hotkey_change(self, changed, since):
        """After OK or Apply with a changed hotkey: offer the hotkey test,
        and say so if KDE already uses the key. True when it asked, so Apply
        doesn't also say "Settings applied"."""
        from tuxtalk.settings_schema import HOTKEY_KEYS, SHORTCUT_KEYS
        if not set(changed) & {*HOTKEY_KEYS, *SHORTCUT_KEYS}:
            return False
        from tuxtalk.shortcuts.kwin_hotkeys import app_shortcuts_since
        from tuxtalk.hotkeys.secure_input import unheard_keys
        refused = self._kde_refused(since)
        keys = [self.config.get(k) for k in HOTKEY_KEYS if k in changed and self.config.get(k)]
        unheard = unheard_keys(keys)
        message = hotkey_change_message(self.config, set(changed), refused,
                                        app_shortcuts_since(since) if refused else None,
                                        unheard, self._other_clashes(keys))
        if message is None:
            return False
        if self._ask_hotkey_question(*message, update=bool(unheard)) != Gtk.ResponseType.OK:
            return True
        if not unheard or self._update_helper(unheard):
            run_hotkey_test(self.window, self.config)
        return True

    def _other_clashes(self, keys):
        """Who else uses the new dictation *keys*: whoever takes Ctrl+Space
        when Left Ctrl+Space was just picked, and GNOME's or COSMIC's own
        shortcuts. The lookups run gsettings, so they run off the main loop
        with the window drawn and locked; no answer within their longest
        possible time (each LOOKUP_BUDGET_S) counts as no clash."""
        from tuxtalk.shortcuts import ctrl_space_clashes, desktop_shortcut_clashes
        from tuxtalk.hotkeys.dictation_keys import CTRL_SPACE
        found = []

        def look():
            clashes = []
            try:
                if CTRL_SPACE in keys:
                    clashes += ctrl_space_clashes.clashes()
                clashes += desktop_shortcut_clashes.clashes(keys)
            except Exception as e:      # an answer either way, so the wait ends now
                logger.warning(f"Couldn't look for who else uses the new keys: {e}")
            found.append(clashes)
        threading.Thread(target=look, daemon=True).start()
        self._while_drawn(lambda: bool(found), ctrl_space_clashes.LOOKUP_BUDGET_S
                          + desktop_shortcut_clashes.LOOKUP_BUDGET_S + 1)
        return found[0] if found else []

    def _update_helper(self, unheard) -> bool:
        """Update Helper in the hotkey question (update_offers.update_helper),
        waiting for it with the window drawn: pkexec waits for the password,
        and after OK the window closes as soon as this returns. True when it
        was updated; otherwise it's said why, and where to update it later."""
        answer, gave_up = {}, []

        def done(ok, message):
            answer.update(ok=ok, message=message)
            if gave_up:             # the window stopped waiting: a notification says it
                update_offers.say_helper_updated(ok, message, "from the hotkey question")
        update_offers.update_helper(done)
        finished = self._while_drawn(lambda: answer, pkexec_runner.SCRIPT_TIMEOUT_S + 10)
        if answer.get("ok"):
            logger.info("Updated the hotkey helper from the hotkey question")
            return True
        later = (tr("{keys} needs it. You can update it later: System tab, Show system "
                    "check, {button}.") if len(unheard) == 1
                 else tr("{keys} need it. You can update it later: System tab, Show system "
                         "check, {button}.")).format(
            keys=listed([shown_name(key) for key in unheard]), button=UPDATE_HELPER_LABEL)
        if not finished:
            # Past pkexec's own time-out the script can still be running as root.
            gave_up.append(True)
            show_message(self.window, Gtk.MessageType.WARNING, tr("The update is taking a while"),
                         tr("It may still finish by itself. If it doesn't, update it later: "
                            "System tab, Show system check, {button}.").format(
                                button=UPDATE_HELPER_LABEL))
            return False
        message = answer["message"]
        show_message(self.window, Gtk.MessageType.WARNING, tr("The hotkey helper wasn't updated"),
                     later if "cancelled" in message.lower() else f"{message}\n\n{later}")
        return False

    def _while_drawn(self, finished, seconds) -> bool:
        """Run the main loop until *finished*() or *seconds* have passed, so
        the window stays drawn while it waits (and can't be used: a second
        Apply, OK or Cancel would run inside the first). True when finished."""
        deadline = time.monotonic() + seconds
        with self.win.busy():
            while time.monotonic() < deadline:
                if finished():
                    return True
                while Gtk.events_pending():
                    Gtk.main_iteration()
                time.sleep(0.1)
        return False

    def _ask_hotkey_question(self, title, text, offer_test, clash, update=False):
        """The question hotkey_change_message words; returns the answer.
        With *update*, its main button is Update Helper."""
        dialog = message_dialog(transient_for=self.window, modal=True,
                                message_type=Gtk.MessageType.QUESTION
                                if offer_test and not clash else Gtk.MessageType.WARNING,
                                buttons=Gtk.ButtonsType.NONE, text=title)
        if clash:
            # A key that does two things must not read like an ordinary
            # heading: the title and the clash paragraph are amber, the
            # colour of TuxTalk's other warnings.
            esc = GLib.markup_escape_text
            dialog.set_markup(f'<span color="{WARNING_AMBER}" weight="bold" size="large">'
                              f'⚠️ {esc(title)}</span>')
            first, _, rest = text.partition("\n\n")
            dialog.format_secondary_markup(
                f'<span color="{WARNING_AMBER}" weight="bold">{esc(first)}</span>'
                + (f"\n\n{esc(rest)}" if rest else ""))
        else:
            dialog.format_secondary_text(text)
        if update or offer_test:
            dialog.add_button(tr("Not Now"), Gtk.ResponseType.CANCEL)
            dialog.add_button(tr("Update Helper") if update else tr("Test Now"),
                              Gtk.ResponseType.OK)
        else:
            dialog.add_button(tr("OK"), Gtk.ResponseType.CANCEL)
        dialog.set_default_response(Gtk.ResponseType.OK if update or offer_test
                                    else Gtk.ResponseType.CANCEL)
        answer = dialog.run()
        dialog.destroy()
        return answer

    def _kde_refused(self, since):
        """Keys KDE already uses, once the service has registered the new
        ones (kwin_hotkeys saves its verdict), or None: not KDE, dictation
        off, or no answer within a few seconds."""
        from tuxtalk.shortcuts import kwin_hotkeys
        try:
            from tuxtalk.service_launcher import find_service_pids
            if not kwin_hotkeys.should_claim() or not find_service_pids():
                return None
        except Exception as e:
            logger.warning(f"Could not tell whether KDE holds the new keys: {e}")
            return None
        found = []

        def answered():
            found[:] = [kwin_hotkeys.refused_since(since)]
            return found[0] is not None
        return found[0] if self._while_drawn(answered, 6) else None
