"""Preferences, Sound tab: the microphone, its volume and test, and what
TuxTalk does while you dictate (beeps, other sound, notifications, the
recording indicator)."""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk
import sounddevice as sd

from tuxtalk.sound import mic_volume
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.ui.message_box import show_message
from tuxtalk.sound.mic_test import MicTest
from tuxtalk.prefs.indicator import IndicatorSettings
from tuxtalk.prefs.tab import Page, Tab, dropdown, setting, tip_label

logger = setup_logger(__name__)

# Other sound while dictating: (label, pause_media, duck_audio). Both on
# pauses players and turns the rest down, which some people use for calls.
SOUND_CHOICES = {
    "pause": (tr("Pause music and videos"), True, False),
    "pause-duck": (tr("Pause music and videos, turn the rest down"), True, True),
    "duck": (tr("Turn everything down"), False, True),
    "leave": (tr("Leave it alone"), False, False),
}


def sound_choice(config):
    """The SOUND_CHOICES entry for pause_media and duck_audio."""
    wanted = (bool(config.get("pause_media", True)), bool(config.get("duck_audio", False)))
    return next(sid for sid, (_label, *flags) in SOUND_CHOICES.items() if tuple(flags) == wanted)


class AudioTab(Tab):
    """The Sound tab. Its microphone test holds the mic while it runs, so
    the window stops it (mic_test) when another tab or window is shown."""

    _volume_timer = None        # stop() can run before the slider is built

    def build(self):
        """The tab's page: the Microphone card and the While you dictate card."""
        page = Page()
        self._build_microphone(page.card(tr("Microphone"), "🎤"))
        self._build_feedback(page.card(tr("While you dictate"), "🔔"))
        return page

    def _build_microphone(self, grid):
        """The microphone dropdown, the input volume and the test."""
        mic_label = Gtk.Label(label=tr("Microphone"), xalign=0)
        row = setting(grid, 0, mic_label, tr("The one TuxTalk listens to. System Default "
                         "follows your desktop's sound settings."), self._mic_dropdown())

        test_label = Gtk.Label(label=tr("Microphone test"), xalign=0)
        row = setting(grid, row, test_label, tr("Start Recording, say a sentence, and see if "
                         "the level stays green. Replay plays back what TuxTalk heard."))
        # One grid, so the slider, the meter and the lines under them start
        # at one edge whatever their labels' length in the language shown.
        test = Gtk.Grid(column_spacing=8, row_spacing=6)
        self._build_volume(test)
        self.mic_test = MicTest(
            self.win.get_selected_device_idx,
            lambda title, text: show_message(self.window, Gtk.MessageType.ERROR, title, text))
        self.mic_test.build(test, 2)
        grid.attach(test, 0, row, 2, 1)

    def _mic_dropdown(self):
        """System Default and each microphone plugged in now, showing the
        saved one: one not plugged in is listed as such, since it's still
        the setting, and shown as System Default, picking System Default
        would change nothing."""
        combo = dropdown(Gtk.ComboBoxText())
        combo.append("", tr("System Default"))
        self._input_device_names = []
        try:
            devices = sd.query_devices()
        except Exception as e:
            logger.warning(f"Could not list audio devices: {e}")
            devices = []
        for i, device in enumerate(devices):
            if device.get("max_input_channels", 0) > 0:
                name = device.get("name", f"Device {i}")
                self._input_device_names.append(name)
                combo.append(name, name)    # the name is the setting
        saved = self.config["mic"]
        if not combo.set_active_id(saved):
            combo.append(saved, tr("{microphone} (not plugged in)").format(microphone=saved))
            combo.set_active_id(saved)
        combo.connect("changed", self._on_mic_changed)
        return combo

    def _build_volume(self, grid):
        """The Input Volume slider in the first row of *grid*, and under it
        the note shown when the microphone's volume can't be set from here."""
        volume_label = Gtk.Label(label=tr("Input Volume:"), xalign=0)
        self.volume_scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL)
        volume_label.set_mnemonic_widget(self.volume_scale)
        self.volume_scale.set_range(0, 100)
        self.volume_scale.set_increments(1, 10)     # GTK's are 0: the arrow keys moved nothing
        # The volume as a whole number beside the slider, not "65.0" above
        # it, which pushed the slider below its label's line.
        self.volume_scale.set_digits(0)
        self.volume_scale.set_value_pos(Gtk.PositionType.RIGHT)
        self.volume_scale.set_hexpand(True)
        self.volume_scale.set_tooltip_text(
            tr("Input volume of the microphone chosen above (PipeWire/PulseAudio)"))
        self.volume_scale.connect("value-changed", self.on_volume_changed)
        grid.attach(volume_label, 0, 0, 1, 1)
        grid.attach(self.volume_scale, 1, 0, 1, 1)
        self.volume_note = Gtk.Label(xalign=0)
        self.volume_note.set_markup(
            tr("<small>Set this microphone's volume in your desktop's sound settings.</small>"))
        self.volume_note.set_no_show_all(True)
        grid.attach(self.volume_note, 1, 1, 1, 1)
        self._refresh_volume_slider()

    def _on_mic_changed(self, combo):
        """Another microphone chosen: the slider follows it."""
        self._flush_volume()
        self.update_config("mic", combo.get_active_id())
        self._refresh_volume_slider()

    def _refresh_volume_slider(self):
        """Point the Input Volume slider at the mic TuxTalk records from.

        A mic whose source can't be found, or whose volume can't be read,
        disables the slider with a note, rather than letting it change the
        system default mic instead or show a volume that isn't the mic's.
        """
        mic = mic_volume.recorded_mic(self.config.get("mic") or "", self._input_device_names)
        if mic.lower() in mic_volume.DEFAULT_MIC_NAMES:
            source = mic_volume.DEFAULT_SOURCE
        else:
            source = mic_volume.source_for_mic(mic, mic_volume.list_sources())
        volume = None if source is None else mic_volume.get_volume(source)
        self._volume_source = source if volume is not None else None
        self.volume_scale.set_sensitive(volume is not None)
        self.volume_scale.set_draw_value(volume is not None)     # not the last mic's number
        self.volume_note.set_visible(volume is None)
        if volume is not None:
            # Showing the mic's current volume must not write it back.
            self.volume_scale.handler_block_by_func(self.on_volume_changed)
            try:
                self.volume_scale.set_value(volume)
            finally:
                self.volume_scale.handler_unblock_by_func(self.on_volume_changed)

    def on_volume_changed(self, scale):
        """The slider moved. A drag fires this dozens of times and each
        change runs wpctl or pactl, so the moves of 150 ms are set as one,
        or sooner if another mic is picked or Preferences closes."""
        # With its source: a mic switched before the timer runs keeps its own volume.
        self._pending_volume = (int(scale.get_value()), self._volume_source)
        if self._volume_timer is None:
            self._volume_timer = GLib.timeout_add(150, self._apply_pending_volume)

    def _apply_pending_volume(self):
        """Set the latest volume waiting, and clear its timer."""
        self._volume_timer = None
        volume, source = self._pending_volume
        if source is not None and not mic_volume.set_volume(volume, source):
            logger.warning("Could not set the microphone's volume")
        return False

    def _flush_volume(self):
        """A volume still waiting for its timer is set now: another mic's
        would replace it, and a closing window would drop it."""
        if self._volume_timer is not None:
            GLib.source_remove(self._volume_timer)
            self._apply_pending_volume()

    def stop(self, closing=False):
        """Stop the microphone test; closing, free the microphone too."""
        if closing:
            self._flush_volume()
            self.mic_test.close()
        else:
            self.mic_test.stop()

    def _build_feedback(self, grid):
        """Beeps, other sound, notifications and the recording indicator."""
        row = setting(grid, 0, self._setting_check(
            "beeps", tr("Play beeps for start/stop/ready"),
            tr("Play audio beeps to confirm when recording starts, stops, and when "
               "transcription is ready.\nHelps you know the system is responding.")),
            tr("A short beep when recording starts and stops, and when your text is ready."))
        row = self._other_sound_row(grid, row)
        row = setting(grid, row, self._setting_check(
            "notify", tr("Show desktop notifications"),
            tr("Show desktop notifications with transcribed text preview.\n"
               "Useful to confirm what was transcribed without switching windows.")),
            tr("A popup with what was typed, to check it without switching windows."))
        self._indicator_row(grid, row)

    def _setting_check(self, key, label, tooltip):
        """A checkbox showing setting *key*, saving each change to it."""
        check = Gtk.CheckButton(label=label)
        check.set_active(self.config[key])
        check.connect("toggled", lambda x: self.update_config(key, x.get_active()))
        check.set_tooltip_text(tooltip)
        return check

    def _other_sound_row(self, grid, row):
        """What happens to other sound while you talk: one question, one
        dropdown over the two settings (sound_choice), which keep their
        meaning. Returns the next row."""
        sound_label = tip_label(
            tr("Other sound while you dictate"),
            tr("Pause: YouTube, Spotify and other players pause while you talk, so the\n"
               "microphone hears only you. Only what TuxTalk paused starts again.\n\n"
               "Turn down: every other app's sound goes down while you talk (to half on\n"
               "its volume slider) and comes back after: Discord calls, games and anything\n"
               "pausing can't reach. A call still hears your microphone, so mute yourself there.\n"
               "A volume you change yourself in the meantime is left as you set it."))
        combo = dropdown(Gtk.ComboBoxText())
        for sid, (label, _pause, _duck) in SOUND_CHOICES.items():
            combo.append(sid, label)
        combo.set_active_id(sound_choice(self.config))
        combo.connect("changed", self._on_sound_changed)
        return setting(grid, row, sound_label, tr("Music and videos can pause while you talk, "
                          "so the microphone hears only you."), combo)

    def _on_sound_changed(self, combo):
        """Save the two settings behind the Other sound choice."""
        choice = combo.get_active_id()
        if choice is not None:
            _label, pause, duck = SOUND_CHOICES[choice]
            self.update_config("pause_media", pause)
            self.update_config("duck_audio", duck)

    def _indicator_row(self, grid, row):
        """Show recording indicator, and Customize… for how it looks, in a
        window of its own (IndicatorSettings, built now so its controls are
        part of Preferences)."""
        self.indicator = IndicatorSettings(self.win)
        self.indicator.build()
        check = Gtk.CheckButton(label=tr("Show recording indicator"))
        check.set_active(self.config.get("recording_indicator", True))
        check.set_tooltip_text(
            tr("Show an animated visual indicator while recording.\n"
               "Helps you see that dictation is active and responding to your voice."))
        customize = Gtk.Button(label=tr("Customize…"))
        customize.set_tooltip_text(tr("Its style, size, color and where it appears"))
        customize.get_accessible().set_name(tr("Customize the recording indicator"))
        customize.set_sensitive(check.get_active())
        customize.connect("clicked", lambda _b: self.indicator.show())
        check.connect("toggled", lambda x: (
            self.update_config("recording_indicator", x.get_active()),
            customize.set_sensitive(x.get_active())))
        setting(grid, row, check, tr("A small moving shape on the screen while TuxTalk "
                   "listens."), customize)
