"""Preferences, Labs tab: the wake word (wake/listener.py),
a tickbox, and in a fold under it the phrase, how strict the listening is
and whether it waits while other apps play sound."""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from tuxtalk.wake import models as wake_models, spotter as wake_spotter
from tuxtalk.ui.download_progress_dialog import DownloadTask, run_downloads
from tuxtalk.i18n import tr
from tuxtalk.ui.message_box import show_message
from tuxtalk.prefs.tab import (TICKBOX_INDENT, Tab, dropdown, fold, setting, show_all_of,
                               tip_label)
from tuxtalk.wake.words import DEFAULT_PHRASE, NORMAL, PHRASES, STRICT

# Under the phrase dropdown: what to expect of each.
PHRASE_NOTES = {
    "hey_tuxtalk": tr("Rarely starts by mistake: few everyday words sound like it."),
    "okay_tux": tr("Shorter to say, but it starts by mistake more often, since "
                   "“okay, tucks” sounds the same."),
}
SENSITIVITY_LABELS = {NORMAL: tr("Normal"), STRICT: tr("Strict")}
SENSITIVITY_NOTES = {
    NORMAL: tr("Works even with a TV or radio on in the room."),
    STRICT: tr("Starts by mistake even less often, but works best in a quiet room."),
}
# Where sherpa-onnx can be missing: a package that leaves it optional (the AUR's).
NOT_INSTALLED = tr("Needs sherpa-onnx, which isn't installed: on Arch, install "
                   "python-sherpa-onnx from the AUR, then restart TuxTalk.")
SOUND_NOTE = tr("So a voice in a video, a song or a call can't start a dictation.")
WHEN_IT_WAITS = tr("It also stops listening on battery, while the screen is locked and while "
                   "another app uses the microphone. To stop it yourself, use Pause Wake Word "
                   "in the tray menu, or the key under Dictation, More shortcuts.")


class WakeWords(Tab):
    """The Labs entry: the tickbox, and the fold of its settings, shown only
    while it's ticked."""

    def build(self, grid, row):
        """The tickbox and the fold under it at *row* of *grid*; returns
        the next row."""
        self.check = Gtk.CheckButton(label=tr("Start dictating by saying “Hey TuxTalk”"))
        self.check.get_child().set_line_wrap(True)
        self.check.set_active(bool(self.config.get("wake_words", False)))
        self.check.set_tooltip_text(
            tr("Say the wake word, hear the beep, then say what you want typed. Stop talking\n"
               "and it's typed, as with hands-free. Nothing said after the beep: nothing typed.\n"
               "Everything is heard on this computer. While it waits it uses about 2% of one\n"
               "processor core."))
        row = setting(grid, row, self.check, tr("Hands-free, without touching a key: say it, "
                         "hear the beep, then say what you want typed."))
        if not wake_spotter.installed():
            self.check.set_sensitive(self.check.get_active())   # ticked: let it be unticked
            self.check.get_accessible().set_description(NOT_INSTALLED)
            missing = Gtk.Label(label=NOT_INSTALLED, xalign=0)
            missing.set_line_wrap(True)
            missing.set_opacity(0.7)
            missing.set_margin_start(TICKBOX_INDENT)
            grid.attach(missing, 0, row, 2, 1)
            row += 1

        self.wake_fold = fold(grid, row, tr("Adjust wake word"), tr("Hide wake word settings"),
                              tr("Wake word settings"))
        self.wake_fold.set_no_show_all(True)     # shown only while ticked
        row += 1
        self._build_settings(self.wake_fold.content)
        self.check.connect("toggled", self._on_toggled)
        self._show_settings()
        return row

    def _build_settings(self, fine):
        """The phrase and sensitivity dropdowns, each with its note, the
        sound tickbox and when it waits by itself, in *fine*."""
        self.phrase = dropdown(Gtk.ComboBoxText())
        for key, phrase in PHRASES.items():
            self.phrase.append(key, phrase.name)
        self.phrase_note = self._choice_row(
            fine, 0, tr("Wake word"), self.phrase,
            self.config.get("wake_phrase", DEFAULT_PHRASE), "wake_phrase", PHRASE_NOTES,
            tr("What you say to start dictating."))

        self.sensitivity = dropdown(Gtk.ComboBoxText())
        for key, label in SENSITIVITY_LABELS.items():
            self.sensitivity.append(key, label)
        self.sensitivity_note = self._choice_row(
            fine, 2, tr("How strict"), self.sensitivity,
            self.config.get("wake_sensitivity", NORMAL), "wake_sensitivity",
            SENSITIVITY_NOTES,
            tr("Normal starts when either of its two listeners hears the wake word,\n"
               "Strict only when both do."))

        self.sound_check = Gtk.CheckButton(label=tr("Stop listening while music or videos play"))
        self.sound_check.set_active(bool(self.config.get("wake_pause_for_sound", True)))
        self.sound_check.set_tooltip_text(
            tr("Untick it to keep listening over music, if your speakers aren't loud."))
        self.sound_check.get_accessible().set_description(SOUND_NOTE)
        self.sound_check.connect("toggled", lambda c: (
            self.update_config("wake_pause_for_sound", c.get_active()),
            self._update_summary()))
        fine.attach(self.sound_check, 0, 4, 2, 1)

        for r, text, indent in ((5, SOUND_NOTE, TICKBOX_INDENT), (6, WHEN_IT_WAITS, 0)):
            note = Gtk.Label(label=text, xalign=0)
            note.set_line_wrap(True)
            note.set_opacity(0.7)
            # SOUND_NOTE is the tickbox's own; WHEN_IT_WAITS is the wake word's.
            note.set_margin_start(indent)
            fine.attach(note, 0, r, 2, 1)
        self._update_summary()

    def _choice_row(self, fine, r, name, combo, current, setting, notes, tooltip):
        """A dropdown for *setting* with its name at row *r* of *fine*, and
        the line under it saying what the choice does (*notes*), also to a
        screen reader on the dropdown itself; returns that line."""
        label = tip_label(name, tooltip)
        label.set_mnemonic_widget(combo)
        fine.attach(label, 0, r, 1, 1)
        fine.attach(combo, 1, r, 1, 1)
        note = Gtk.Label(xalign=0)
        note.set_line_wrap(True)
        note.set_opacity(0.7)
        fine.attach(note, 0, r + 1, 2, 1)

        def show(_combo=None):
            choice = combo.get_active_id()
            if choice is None:
                return
            note.set_text(notes[choice])
            combo.get_accessible().set_description(notes[choice])
            if _combo is not None:
                self.update_config(setting, choice)
                self._update_summary()
        combo.set_active_id(current if current in notes else next(iter(notes)))
        show()
        combo.connect("changed", show)
        return note

    def _update_summary(self):
        """The settings beside the Adjust wake word button, as they are now."""
        name = PHRASES[self.phrase.get_active_id() or DEFAULT_PHRASE].name
        how = SENSITIVITY_LABELS[self.sensitivity.get_active_id() or NORMAL]
        sound = (tr("stops while sound plays") if self.sound_check.get_active()
                 else tr("listens over sound"))
        self.wake_fold.set_summary(GLib.markup_escape_text(
            f"“{name}” · {how} · {sound}"))
        self.check.get_child().set_text(
            tr("Start dictating hands-free by saying “{phrase}”").format(phrase=name))

    def _on_toggled(self, check):
        if check.get_active() and wake_models.missing() and not self._download():
            check.set_active(False)     # toggles again, off
            return
        self.update_config("wake_words", check.get_active())
        self._show_settings()

    def _download(self) -> bool:
        """Fetch the wake word's models in the download window; whether
        they arrived. A failure says so: a cancel needs no message."""
        with self.win.busy():
            result = run_downloads(
                self.window, tr("Downloading the wake word"),
                tr("One-time download of the two small models it listens with. "
                   "Everything runs on this computer."),
                [DownloadTask(tr("Wake word"), f"~{wake_models.DOWNLOAD_MB} MB",
                              wake_models.make_download_func())],
                arrived=lambda: not wake_models.missing())
        if result is None:
            show_message(self.window, Gtk.MessageType.ERROR,
                         tr("The wake word download did not finish"),
                         tr("Check your internet connection and try ticking it again."))
        return bool(result)

    def _show_settings(self):
        """The fold shows only while the tickbox is ticked."""
        on = self.check.get_active()
        self.wake_fold.set_visible(on)
        if on:
            show_all_of(self.wake_fold)
        else:
            self.wake_fold.set_open(False)
