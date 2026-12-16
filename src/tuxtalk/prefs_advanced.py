"""Preferences, Advanced tab: the Text options, Fine-tuning, the System check
(prefs_system_check.py) and TuxTalk Labs (Type at pause in
prefs_type_at_pause.py, the wake word in prefs_wake_words.py)."""
import os

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from . import a11y_switch, startup_notices, wake_words
from .message_box import show_message
from .prefs_system_check import SystemCheck
from .prefs_tab import (LABS_INDENT, Tab, dropdown, fold, section_header, section_title,
                        subheading, tip_label)
from .prefs_type_at_pause import TypeAtPause
from .prefs_wake_words import WakeWords
from .web_links import follow_links

# Period at the end: one question over two settings, so old configs keep
# their meaning (auto_period alone was the checkbox).
PERIOD_CHOICES = (("always", "Always"), ("as_heard", "As heard"), ("never", "Never"))


def period_choice(config) -> str:
    """The Period at the end choice *config*'s settings make."""
    if config.get("no_final_period", False):
        return "never"
    return "always" if config.get("auto_period", True) else "as_heard"


# The Numbers dropdown: (label, numbers_as_digits, numbers_small_as_words).
# "As written" leaves the one-to-nine choice as it was (None), for next time.
NUMBER_CHOICES = {
    "written": ("As the speech model writes them", False, None),
    "digits": ("As digits (3 cats, 25 chickens)", True, False),
    "from-ten": ("Digits from 10 up (three cats, 25 chickens)", True, True),
}


def number_choice(config):
    """The NUMBER_CHOICES entry for numbers_as_digits and numbers_small_as_words."""
    if not config.get("numbers_as_digits", False):
        return "written"
    return "from-ten" if config.get("numbers_small_as_words", False) else "digits"


def swiss_spelling_offered(config, env=None):
    """Whether Swiss German spelling belongs in Preferences: German is the
    computer's language or one the user dictates in, or it's already on."""
    from . import language_limit
    from .recommend import system_language
    if config.get("swiss_spelling", False):
        return True
    languages = {system_language(env), config.get("dictation_language", "")}
    if config.get("language_mode", "auto") == "manual":
        languages.add(config.get("language", ""))
    languages.update(language_limit.parse(config.get("auto_languages", "")))
    return "de" in languages


A11Y_SWITCH_LABEL = ("Turn on the desktop's accessibility, so dictation fits the text "
                     "around the cursor in more apps")
A11Y_DESKTOPS_NOTE = ("It's on in your desktop's own settings, or for a screen reader, "
                      "so it's turned off there, not here.")
A11Y_FAILED_TITLE = "The accessibility change couldn't be completed"
A11Y_SCREEN_READER_TITLE = "A screen reader is using it"


class AdvancedTab(Tab):
    """The Advanced tab. The AI options download the AI the first time one is
    ticked (_toggle_ai_feature); unticked, nothing is downloaded."""

    def __init__(self, win):
        super().__init__(win)
        # Labs' Type at pause and voice editing: built outside the Flatpak only.
        self.type_at_pause = None
        self.voice_editing_check = None

    def stop(self, closing=False):
        """Stop Type at pause's live test, where its Labs entry is built;
        closing, wait until the microphone is free."""
        if self.type_at_pause is not None:
            self.type_at_pause.stop_test(closing)

    def refresh(self):
        """Bring the While you talk note up to the Device chosen since it was shown."""
        if self.type_at_pause is not None:
            self.type_at_pause.show_choice()

    def build(self):
        """The tab's page: Text, Fine-tuning, System check and TuxTalk Labs."""
        grid = Gtk.Grid()
        grid.set_column_spacing(10)
        grid.set_row_spacing(10)
        grid.set_margin_start(20)
        grid.set_margin_end(20)
        grid.set_margin_top(20)
        grid.set_margin_bottom(20)

        row = self._build_text(grid, 0)
        row = self._build_fine_tuning(grid, row)
        self.system_check = SystemCheck(self.win)
        row = self.system_check.build(grid, row)
        self._build_labs(grid, row)
        return grid

    def _build_text(self, grid, row):
        """The Text section; returns the next row."""
        # The text options people turn on. The ones that already do the right
        # thing by themselves are folded into Fine-tuning below.
        grid.attach(section_title("Text"), 0, row, 2, 1)
        row += 1

        grid.attach(self._send_automatically_option(), 0, row, 2, 1)
        row += 1

        grid.attach(self._numbers_option(), 0, row, 2, 1)
        row += 1

        fillers_check = Gtk.CheckButton(
            label="Remove \u201cum\u201d, \u201cuh\u201d and accidentally repeated words")
        fillers_check.set_active(bool(self.config.get("remove_fillers", False)))
        fillers_check.connect("toggled", lambda x: self.update_config(
            "remove_fillers", x.get_active()))
        fillers_check.set_tooltip_text(
            "\u201cUm, so the the van is ready\u201d becomes \u201cSo the van is ready\u201d.\n\n"
            "Instant, and nothing to download. It only ever removes um/uh and words\n"
            "repeated right next to each other; doubles people mean, like\n"
            "\u201cthat that\u201d or \u201chad had\u201d, are left alone. Where a plain\n"
            "\u201cum\u201d is a word, in German (\u201cum 14 Uhr\u201d) or Portuguese, it\n"
            "stays: with Whisper when it hears you speak one of those, with\n"
            "Parakeet when one is among your dictation languages, even in English.")
        grid.attach(fillers_check, 0, row, 2, 1)
        row += 1

        self.ai_corrections_check = Gtk.CheckButton(
            label="Fix self-corrections with AI "
                  "(\u201cat 3, no wait, 4\u201d \u2192 \u201cat 4\u201d)")
        # Shown ticked only if its download is actually present. If the files
        # went missing, an unticked box is the truth, and ticking it downloads
        # them again (see _on_ai_corrections_toggled).
        from . import ai_download
        self.ai_corrections_check.set_active(
            bool(self.config.get("ai_corrections", False)) and ai_download.is_installed())
        self.ai_corrections_check.set_tooltip_text(
            "When you correct yourself mid-sentence (\u201cno wait\u201d, \u201cI mean\u201d, "
            "\u201cscratch that\u201d),\n"
            "the AI keeps only what you meant.\n\n"
            "Runs entirely on this computer, using your graphics card if you have one.\n"
            "Only sentences with a correction phrase are sent to it, and its answer is\n"
            "checked: if it changed anything besides the correction, your words are\n"
            "typed exactly as spoken instead.\n\n"
            f"Needs a one-time download of about {self._ai_model().download_size_text} and "
            f"roughly {self._ai_model().memory_text} of memory while on.")
        self.ai_corrections_check.connect("toggled", self._on_ai_corrections_toggled)
        grid.attach(self.ai_corrections_check, 0, row, 2, 1)
        row += 1

        ai_note = Gtk.Label(xalign=0)
        ai_note.set_markup('<span>    Runs on your computer, nothing is sent online. '
                           f'One-time download of about '
                           f'{self._ai_model().download_size_text}.</span>')
        ai_note.set_opacity(0.7)
        grid.attach(ai_note, 0, row, 2, 1)
        row += 1
        # Only for someone using the AI: turned off, it'd be a download for nothing.
        ai_on = self.config.get("ai_corrections") or self.config.get("voice_editing")
        if ai_on and ai_download.chosen_model_waiting(self.config.get("ai_model", "auto")):
            row = self._build_chosen_model_offer(grid, row)
        return row

    def _ai_model(self):
        """The AI model the ai_model setting picks (ai_download.AiModel)."""
        from . import ai_download
        return ai_download.chosen_model(self.config.get("ai_model", "auto"))

    def _build_chosen_model_offer(self, grid, row):
        """The line offering the chosen AI model to someone running on the
        other one (shown only then); returns the next row."""
        from . import ai_download
        model = self._ai_model()
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        label = Gtk.Label(xalign=0, wrap=True)
        if model is ai_download.MODELS[ai_download.LARGE]:
            label.set_text("A better AI model is ready: it keeps your meaning far better when "
                           f"it rewrites. One-time download of {model.size_text}; the old one "
                           f"is deleted after. It needs about {model.memory_text} of memory "
                           "while on.")
        else:
            label.set_text(f"A lighter AI model for this computer: about {model.memory_text} "
                           "of memory while on, though it makes more mistakes when it "
                           f"rewrites. One-time download of {model.size_text}; the larger one "
                           "is deleted after.")
        button = Gtk.Button(label=f"Download {model.name}")
        button.connect("clicked", self._on_chosen_model_clicked, box)
        box.pack_start(label, True, True, 0)
        box.pack_start(button, False, False, 0)
        grid.attach(box, 0, row, 2, 1)
        self._chosen_model_offer = box
        return row + 1

    def _on_chosen_model_clicked(self, _button, box):
        """Download the chosen model, then restart the service onto it."""
        from .download_progress_dialog import download_chosen_ai_model
        with self.win.busy():           # as the speech models' downloads
            done = download_chosen_ai_model(self.win.window, self.config["ai_model"])
        if done:
            box.hide()
            self.win.restart_service()

    def _build_fine_tuning(self, grid, row):
        """Fine-tuning, closed: formatting, inserting text, accessibility and privacy;
        returns the next row."""
        # Each of these already does the sensible thing; they're here for the
        # day something looks off.
        fine_fold = fold(grid, row, "Show fine-tuning", "Hide fine-tuning")
        fine_fold.set_summary("formatting, inserting text, accessibility, privacy, AI")
        fine = fine_fold.content
        row += 1
        frow = self._fine_formatting(fine, 0)
        frow = self._fine_inserting(fine, frow)
        frow = self._fine_accessibility(fine, frow)
        frow = self._fine_privacy(fine, frow)
        self._fine_ai_model(fine, frow)
        return row

    def _fine_formatting(self, fine, frow):
        """Fine-tuning's Formatting rows; returns the next row."""
        fine.attach(subheading("Formatting"), 0, frow, 2, 1)
        frow += 1
        quotes_check = Gtk.CheckButton(label="Use smart quotes (\u201c \u201d)")
        quotes_check.set_active(self.config["smart_quotes"])
        quotes_check.connect("toggled", lambda x: self.update_config(
            "smart_quotes", x.get_active()))
        quotes_check.set_tooltip_text(
            "Convert spoken quotes to curved 'smart quotes' instead of straight \"quotes\".\n"
            "Say 'open quote' and 'close quote' when dictating.")
        fine.attach(quotes_check, 0, frow, 2, 1)
        frow += 1

        if swiss_spelling_offered(self.config):
            fine.attach(self._swiss_spelling_check(), 0, frow, 2, 1)
            frow += 1

        space_check = Gtk.CheckButton(label="Auto-space between utterances")
        space_check.set_active(self.config["auto_space"])
        space_check.connect("toggled", lambda x: self.update_config("auto_space", x.get_active()))
        space_check.set_tooltip_text(
            "Add a space after each dictation, so the next one doesn't run into it.\n"
            "Where an app tells TuxTalk the text around the cursor, a space goes in\n"
            "front of a dictation too when one is missing; elsewhere, text you type\n"
            "yourself before dictating needs its own space.\n"
            "Turn off if you want to control the space after each dictation yourself.")
        fine.attach(space_check, 0, frow, 2, 1)
        frow += 1

        fine.attach(self._period_row(), 0, frow, 2, 1)
        frow += 1

        # No closing period in terminals and code editors, no starting capital
        # in terminals (window_classes.app_kind, normalize.plain_for_app).
        plain_check = Gtk.CheckButton(label="Plain text in terminals and code editors")
        plain_check.set_active(bool(self.config.get("adapt_to_app", True)))
        plain_check.connect("toggled", lambda x: self.update_config("adapt_to_app", x.get_active()))
        plain_check.set_tooltip_text(
            "In a terminal, a dictation starts without a capital and ends without a period,\n"
            "so \u201cgit status\u201d is typed as git status, not Git status.\n"
            "In code editors (VS Code, Zed, JetBrains IDEs...) no period is added at the end.\n\n"
            "Everywhere else, including chat apps, punctuation is as usual.")
        fine.attach(plain_check, 0, frow, 2, 1)
        frow += 1
        return frow

    def _fine_inserting(self, fine, frow):
        """How text is put in (not on the Flatpak, which always types); returns the next row."""
        inject_label = tip_label(
            "Text Injection",
            "How to insert transcribed text:\n"
            "• Auto (Smart Detection): pastes on Wayland (Ctrl+Shift+V in a terminal),\n"
            "  types on X11\n"
            "• Keystroke Typing: simulates typing character-by-character (most reliable)\n"
            "• Keystroke Typing (No Clipboard): types without ever using the clipboard,\n"
            "  line breaks included. A character your keyboard layout can't type (an emoji)\n"
            "  stops that line; Recent Dictations in the tray menu has the whole dictation.\n"
            "  Voice editing still copies the text you select to read it, then puts your\n"
            "  clipboard back.\n"
            "• Clipboard Paste: uses clipboard + Ctrl+V / Shift+Ctrl+V (much faster for long "
            "text)\n"
            "\n"
            "If a paste fails, Auto types the text instead.\n"
            "\n"
            "TuxTalk doesn't type into password fields it can recognise: most GTK apps,\n"
            "KDE apps, Firefox, Chrome and apps built on it with accessibility on, and the\n"
            "desktop's own password prompt.\n"
            "\n"
            "Clipboard Paste works in most applications:\n"
            "✓ Text editors, word processors, terminals\n"
            "✓ Web browsers, email clients\n"
            "✓ Most standard text input fields\n"
            "\n"
            "Use Keystroke Typing if paste doesn't work in specialized applications.")
        inject_combo = dropdown(Gtk.ComboBoxText())
        inject_label.set_mnemonic_widget(inject_combo)

        inject_combo.append("auto", "Auto (Smart Detection)")
        inject_combo.append("type", "Keystroke Typing")
        inject_combo.append("type_only", "Keystroke Typing (No Clipboard)")
        inject_combo.append("paste", "Clipboard Paste")
        inject_combo.set_active_id(self.config["injection_mode"])
        inject_combo.connect("changed", lambda x: self.update_config(
            "injection_mode", x.get_active_id()))
        # The tooltip is on the label: on the combo it gets in the way of the popup
        # Host only: the Flatpak always types through the libei portal, so
        # Auto/Type/Paste don't apply — don't show the selector there.
        if not os.environ.get("FLATPAK_ID"):
            fine.attach(subheading("Inserting text"), 0, frow, 2, 1)
            frow += 1
            # The dropdown sits right beside its label at its own width, so
            # the two read as one setting.
            inject_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            inject_row.pack_start(inject_label, False, False, 0)
            inject_row.pack_start(inject_combo, False, False, 0)
            fine.attach(inject_row, 0, frow, 2, 1)
            frow += 1

            # Paste puts the dictation on the clipboard, replacing whatever was
            # copied (issue #7). Off by default: a dictation left there can be
            # re-pasted if it went into the wrong window.
            restore_check = Gtk.CheckButton(
                label="Put back what I'd copied after pasting a dictation")
            restore_check.set_active(bool(self.config.get("restore_clipboard", False)))
            restore_check.connect("toggled", lambda x: self.update_config(
                "restore_clipboard", x.get_active()))
            restore_check.set_tooltip_text(
                "Pasting a dictation puts it on the clipboard, replacing whatever you'd copied.\n"
                "With this on, TuxTalk puts your copied item back half a second after pasting.\n"
                "Keystroke Typing (No Clipboard) leaves the clipboard alone.\n\n"
                "Leave it off if you like to re-paste a dictation that went into the wrong "
                "window.\n"
                "Recent Dictations in the tray menu keeps your last 20 either way.\n\n"
                "Dictations are marked to stay out of clipboard history, which Klipper, GPaste,\n"
                "CopyQ and most GNOME clipboard extensions honour (on Wayland that needs\n"
                "wl-clipboard 2.3 or newer). On GNOME, with this on, a window flashes at\n"
                "each paste.")
            fine.attach(restore_check, 0, frow, 2, 1)
            frow += 1
        return frow

    def _fine_accessibility(self, fine, frow):
        """The desktop's accessibility switch (a11y_switch), changed at once,
        outside Apply; returns the next row. Not shown without an
        accessibility bus. When the desktop or a screen reader turned it on,
        it isn't TuxTalk's to turn off, and a label says so: a box that
        can't be changed can't take the focus, so its tooltip can't be read."""
        on = a11y_switch.is_on()
        if on is None:
            return frow
        fine.attach(subheading("Accessibility"), 0, frow, 2, 1)
        check = Gtk.CheckButton(label=A11Y_SWITCH_LABEL)
        check.set_active(on)
        check.set_tooltip_text(
            "With it on, more apps, like KDE's, Firefox and Chrome, tell TuxTalk the text "
            "around the cursor,\nso a dictation into the middle of a sentence doesn't start "
            "with a capital, and what's in\ntheir windows, so \u201cclick Save\u201d can "
            "press a button by its name. On GNOME it needs TuxTalk's GNOME extension "
            "on too.\nApps use a little more memory.")
        fine.attach(check, 0, frow + 1, 2, 1)
        self._a11y_note = Gtk.Label(label=A11Y_DESKTOPS_NOTE, xalign=0, wrap=True)
        self._a11y_note.get_style_context().add_class("dim-label")
        self._a11y_note.set_no_show_all(True)
        fine.attach(self._a11y_note, 0, frow + 2, 2, 1)
        check.connect("toggled", self._on_a11y_switch_toggled)
        if on and not a11y_switch.turned_on_by_tuxtalk():
            self._show_switch_held(check)
        return frow + 3

    def _on_a11y_switch_toggled(self, check):
        """Turn the switch on, saying an app already open may need a restart, or off; when
        that doesn't go as asked, the box shows the switch as it is now, and
        that's said."""
        turning_on = check.get_active()
        if turning_on and a11y_switch.allow():
            startup_notices.show_a11y_on(self.win.window)
            return
        outcome = None if turning_on else a11y_switch.decline()
        if outcome == "handed over":
            self._show_switch_held(check)
            show_message(self.win.window, Gtk.MessageType.INFO, A11Y_SCREEN_READER_TITLE,
                         "So the desktop's accessibility stays on. Turn it off in your "
                         "desktop's own settings if you need to.")
            return
        if outcome:
            return
        # Not as asked: the box shows the switch as it is now.
        now = a11y_switch.is_on()
        self._put_back(check, not turning_on if now is None else now)
        show_message(self.win.window, Gtk.MessageType.WARNING, A11Y_FAILED_TITLE,
                     "TuxTalk's log says why. You can change it in your desktop's own "
                     "accessibility settings.")

    def _put_back(self, check, active):
        """*check* ticked or not as *active*, without turning the switch."""
        check.handler_block_by_func(self._on_a11y_switch_toggled)
        check.set_active(active)
        check.handler_unblock_by_func(self._on_a11y_switch_toggled)

    def _show_switch_held(self, check):
        """*check* shown on and not TuxTalk's to change, and why."""
        self._put_back(check, True)
        check.set_sensitive(False)
        self._a11y_note.show()

    def _fine_ai_model(self, fine, frow):
        """The AI's model: Automatic, or one of the two by hand."""
        from . import ai_download
        fine.attach(subheading("AI"), 0, frow, 2, 1)
        frow += 1
        large, small = ai_download.MODELS[ai_download.LARGE], ai_download.MODELS[ai_download.SMALL]
        label = tip_label(
            "AI model",
            "The model behind self-corrections and voice editing.\n"
            f"• {large.name}: keeps your meaning far better when it rewrites. About "
            f"{large.memory_text} of memory\n"
            "  while the AI is on (most of it on a graphics card if you have one).\n"
            f"• {small.name}: about {small.memory_text} of memory, for a computer with little "
            "of it,\n"
            "  but it makes more mistakes when it rewrites.\n"
            f"Automatic picks {small.name} with less than {ai_download.SMALL_BELOW_GB} GB of "
            f"memory, else {large.name}.\n\n"
            "With the AI on, a model you pick is downloaded once, and the other one is\n"
            "deleted after. Until then the one you have keeps working.")
        combo = dropdown(Gtk.ComboBoxText())
        label.set_mnemonic_widget(combo)
        automatic = ai_download.chosen_model("auto").name
        combo.append("auto", f"Automatic ({automatic} for this computer)")
        combo.append(ai_download.LARGE, f"{large.name}, better")
        combo.append(ai_download.SMALL, f"{small.name}, lighter")
        combo.set_active_id(self.config.get("ai_model", "auto"))
        combo.connect("changed", self._on_ai_model_changed)
        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        line.pack_start(label, False, False, 0)
        line.pack_start(combo, False, False, 0)
        fine.attach(line, 0, frow, 2, 1)
        return frow + 1

    def _on_ai_model_changed(self, combo):
        """Take the choice, saved with Apply or OK; with the AI on and the
        model not downloaded yet, offer it now. Once that's downloaded the
        choice is saved at once: the download deleted the other model, which
        Cancel would have left the setting pointing at. Saving it starts the
        AI again on it (live_settings._apply_ai)."""
        from . import ai_download
        self.update_config("ai_model", combo.get_active_id())
        ai_on = self.config.get("ai_corrections") or self.config.get("voice_editing")
        if not ai_on or not ai_download.chosen_model_waiting(self.config["ai_model"]):
            return
        model = self._ai_model()
        answer = show_message(
            self.window, Gtk.MessageType.QUESTION, f"Download {model.name}?",
            f"It's a one-time download of {model.size_text}, and the other model is deleted "
            "after. Until it's here, the AI keeps using the one you have.",
            [("Not Now", Gtk.ResponseType.CANCEL), ("Download", Gtk.ResponseType.OK)],
            default=Gtk.ResponseType.OK)
        from .download_progress_dialog import download_chosen_ai_model
        if answer != Gtk.ResponseType.OK:
            return
        with self.win.busy():           # as the speech models' downloads
            done = download_chosen_ai_model(self.window, self.config["ai_model"])
        if done:
            self.win.save_now({"ai_model": self.config["ai_model"]})

    def _fine_privacy(self, fine, frow):
        """Logging what's dictated, and clearing the log; returns the next row."""
        fine.attach(subheading("Privacy"), 0, frow, 2, 1)
        frow += 1
        # Transcript logging is OFF by default so nothing you dictate is written
        # to disk. Enabling it is gated by a warning (see _on_log_transcripts_toggled).
        self.log_transcripts_check = Gtk.CheckButton(
            label="Log transcribed text (for troubleshooting)")
        self.log_transcripts_check.set_active(bool(self.config.get("log_transcripts", False)))
        self.log_transcripts_check.set_tooltip_text(
            "Off by default for your privacy — TuxTalk does not write what you dictate to its "
            "log.\n"
            "Turn this on only when troubleshooting a dictation problem: it saves the full text "
            "of\n"
            "everything you dictate to TuxTalk's log file on disk, in plain text. Turning it "
            "off\nstops that; what's logged stays until you click Clear log now."
        )
        self.log_transcripts_check.connect("toggled", self._on_log_transcripts_toggled)
        fine.attach(self.log_transcripts_check, 0, frow, 2, 1)
        frow += 1

        # Clear whatever is already on disk — the log holds past transcriptions
        # until it rolls over, so give the user a one-click wipe.
        clear_log_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        clear_log_btn = Gtk.Button(label="Clear log now")
        clear_log_btn.set_halign(Gtk.Align.START)
        clear_log_btn.set_tooltip_text(
            "Erase the current TuxTalk log file (and its backup) from disk.")
        clear_log_btn.connect("clicked", self._on_clear_log_clicked)
        clear_log_box.pack_start(clear_log_btn, False, False, 0)
        fine.attach(clear_log_box, 0, frow, 2, 1)
        frow += 1
        return frow

    def _build_labs(self, grid, row):
        """TuxTalk Labs, at *row* of *grid*."""
        # Experimental features: they work but are still being
        # refined, so they live here with a note saying so, the Help page about
        # them, and a feedback link. Hidden in the Flatpak: its portal input
        # can't see Shift or send Ctrl+C, so none of them work there yet.
        if os.environ.get("FLATPAK_ID"):
            return
        row = section_header(grid, row, "🧪 TuxTalk Labs")

        labs_note = Gtk.Label(xalign=0)
        labs_note.set_markup(
            '<span>Experimental features we’re still shaping, so they may change '
            'and won’t always get it right. If you try one, we’d love to hear how it '
            'went or what you’d change: use Send feedback below. Your ideas help make '
            'TuxTalk better.</span>')
        labs_note.set_line_wrap(True)
        labs_note.set_opacity(0.7)
        labs_note.set_margin_bottom(8)
        grid.attach(labs_note, 0, row, 2, 1)
        row += 1

        row = self._labs_editing(grid, row)
        row = self._labs_open_apps(grid, row)
        self.type_at_pause = TypeAtPause(self.win)
        row = self.type_at_pause.build(grid, row)
        if wake_words.offered():
            row = WakeWords(self.win).build(grid, row)

        self._labs_links(grid, row)

    def _labs_editing(self, grid, row):
        """Editing by voice: voice editing, select and move, Show tips again;
        returns the next row."""
        from . import ai_download, explain
        grid.attach(subheading("Editing by voice"), 0, row, 2, 1)
        row += 1

        # Voice editing (voice_edit.transcribe_and_edit): the AI that fixes
        # self-corrections rewrites the selected text the way the user says.
        self.voice_editing_check = Gtk.CheckButton(
            label="Voice editing: select text, hold Shift, then your dictation key, "
                  "say how to change it")
        self.voice_editing_check.set_active(
            bool(self.config.get("voice_editing", False)) and ai_download.is_installed())
        hold = self.config.get("hotkey") or "F8"      # the key Help names too
        self.voice_editing_check.set_tooltip_text(
            f"Select some text in any app, hold Shift+{hold} (Shift first, then your hold key;\n"
            "or hold Shift and tap your toggle key), and say what you want:\n"
            "“make this more formal”, “shorten this”, “fix the grammar”,\n"
            "“turn this into a bullet list”.\n"
            "The selection is replaced with the rewrite. Ctrl+Z puts it back.\n"
            "Or, right after dictating, say “edit that, make it shorter”: no keys needed,\n"
            "handy with hands-free and Type at pause, and the way to go when your\n"
            "dictation key already has Shift in it (Ctrl+Shift+K).\n"
            "Or end a dictation with a tone, “..., make that formal”, and it's typed\n"
            "already rewritten (also professional, friendlier, casual, polite).\n\n"
            "Uses the same AI as self-corrections (one shared "
            f"{self._ai_model().download_size_text} download),\n"
            "on this computer. Simple, clear changes work best.")
        self.voice_editing_check.connect("toggled", self._on_voice_editing_toggled)
        self.voice_editing_check.set_margin_start(LABS_INDENT)
        grid.attach(self.voice_editing_check, 0, row, 2, 1)
        row += 1

        # Select and move by voice (voice_navigation.py): a dictation that
        # is only "select the last sentence" or "go to the end" is done as
        # a command. Works with or without voice editing.
        nav_check = Gtk.CheckButton(
            label="Select and move: say \u201cselect the last sentence\u201d, "
                  "\u201cgo to the end\u201d")
        nav_check.set_active(bool(self.config.get("voice_navigation", False)))
        nav_check.set_tooltip_text(
            "When a dictation is only one of these commands, TuxTalk does it instead of\n"
            "typing it. Inside a longer sentence the words are typed as usual.\n\n"
            "• Right after you dictate, on what you just said: “select that”,\n"
            "  “select the last sentence”, “select the last 3 words”\n"
            "• Around the cursor: “select all”, “select the line”,\n"
            "  “select the next word”, “select to the end of the line”\n"
            "• Moving: “go to the end”, “go to the start of the line”,\n"
            "  “go back 3 words”, “go up 2 lines”\n"
            "• “unselect”\n\n"
            f"With voice editing on, the Shift key understands them too: Shift+{hold}\n"
            f"“select the last sentence”, then Shift+{hold} “make it more formal”.\n"
            "Not in terminals. The full list is in Help, on the Writing page.")
        nav_check.connect("toggled", lambda c: self.update_config(
            "voice_navigation", c.get_active()))
        nav_check.set_margin_start(LABS_INDENT)
        grid.attach(nav_check, 0, row, 2, 1)
        row += 1

        # Brings back the "how it works" windows of these two features that
        # were ticked "Don't explain this again" (explain.py).
        tips_again = Gtk.Button(label="Show tips again")
        tips_again.set_tooltip_text(
            "Bring back the small windows that explain how voice editing and select\n"
            "and move work, for any you ticked \u201cDon't explain this again\u201d.")

        def _tips_again(button):
            explain.reset()
            button.set_label("\u2713 Tips will show again")
            button.set_sensitive(False)
        tips_again.connect("clicked", _tips_again)
        tips_again.set_halign(Gtk.Align.START)
        tips_again.set_margin_start(LABS_INDENT + 4)
        grid.attach(tips_again, 0, row, 2, 1)
        row += 1
        return row

    def _labs_open_apps(self, grid, row):
        """Voice commands for apps, windows and keys (voice_actions.py); returns the next row.

        The setting keeps its old name, `open_apps`, so saved configs and
        backups keep their meaning.
        """
        grid.attach(subheading("Apps, windows, keys and the mouse"), 0, row, 2, 1)
        row += 1
        hold = self.config.get("hotkey") or "F8"      # the key Help names too
        check = Gtk.CheckButton(
            label="Apps, windows, keys and the mouse by voice: \u201copen Firefox\u201d, "
                  "\u201cnew tab\u201d, \u201cclick Save\u201d, \u201cmouse grid\u201d")
        check.set_active(bool(self.config.get("open_apps", False)))
        check.set_tooltip_text(
            f"Hold {hold}, say a command, let go: it happens and nothing is typed.\n\n"
            "\u2022 \u201copen\u201d, \u201claunch\u201d or \u201cstart\u201d: "
            "\u201copen Firefox\u201d, \u201copen new Firefox\u201d,\n"
            "  \u201copen the browser\u201d, \u201copen email\u201d\n"
            "\u2022 \u201cclose Firefox\u201d, \u201cclose all Firefox\u201d, "
            "\u201cclose window\u201d,\n"
            "  \u201cswitch to Firefox\u201d, \u201cminimize window\u201d, "
            "\u201cmaximize window\u201d,\n"
            "  \u201crestore window\u201d\n"
            "\u2022 \u201cnew tab\u201d, \u201cclose tab\u201d, \u201cnext tab\u201d, "
            "\u201cprevious tab\u201d,\n"
            "  \u201creopen tab\u201d, \u201cgo back a page\u201d, \u201cgo forward a page\u201d, "
            "\u201creload the page\u201d,\n"
            "  \u201cscroll up\u201d, \u201cscroll down\u201d (add a number for more),\n"
            "  \u201cpage up\u201d, \u201cpage down\u201d, \u201cgo to the top\u201d, "
            "\u201cgo to the bottom\u201d,\n"
            "  \u201cfind on page\u201d, \u201csave the file\u201d, \u201cselect all\u201d, "
            "\u201ccopy the selection\u201d,\n"
            "  \u201cpaste it\u201d, \u201cpress escape\u201d\n"
            "\u2022 \u201csnap left\u201d, \u201csnap top right\u201d, "
            "\u201ccenter window\u201d,\n"
            "  \u201cmove window to desktop two\u201d,\n"
            "  \u201cmove window to the other screen\u201d, "
            "\u201cminimize Firefox\u201d,\n"
            "  \u201crestore Firefox\u201d\n"
            "\u2022 \u201cshow desktop\u201d, \u201cshow all windows\u201d, "
            "\u201cnext desktop\u201d,\n"
            "  \u201cswitch to desktop two\u201d\n"
            "\u2022 \u201cvolume up\u201d, \u201cvolume down\u201d, "
            "\u201cmute sound\u201d,\n"
            "  \u201cpause music\u201d, \u201cplay music\u201d, \u201cnext track\u201d\n"
            "\u2022 \u201clock screen\u201d, \u201ctake a screenshot\u201d, "
            "\u201cwhat can I say\u201d\n"
            "\u2022 \u201ctake a screenshot of this window\u201d\n"
            "\u2022 \u201cclick Save\u201d: presses what\u2019s called that in the window;\n"
            "  \u201cshow numbers\u201d numbers everything that can be clicked\n"
            "\u2022 \u201cmouse grid\u201d, then a number and \u201cclick\u201d: "
            "click with your voice;\n"
            "  \u201cleft 3\u201d, \u201cup\u201d\u2026 move the dot\n"
            "\u2022 \u201cgo to youtube.com\u201d: opens the address\n"
            "  (in a browser, replaces the page)\n"
            "\u2022 \u201cweb search cheap tires\u201d: your browser\u2019s own search,\n"
            "  in a new tab\n"
            "\u2022 \u201cliteral open Firefox\u201d: \u201cliteral\u201d before\n"
            "  any of these types the words instead\n\n"
            "Inside a longer sentence the words are typed as usual.\n"
            "One word alone (copy, pause, next) is typed as a word.\n"
            "Said in a hands-free or Type at pause recording, it ends the recording.\n"
            "On GNOME the window commands and clicking need TuxTalk\u2019s extension;\n"
            "Hyprland and Sway have no minimize, snapping or show desktop.\n"
            "More in Help, on the Writing page.")
        check.connect("toggled", lambda c: self.update_config("open_apps", c.get_active()))
        check.set_margin_start(LABS_INDENT)
        grid.attach(check, 0, row, 2, 1)
        return row + 1

    def _labs_links(self, grid, row):
        """How these work and Send feedback, at the end of Labs."""
        from .help_dialog import FEEDBACK_URL, show_help_dialog
        labs_links = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        labs_links.set_margin_top(12)
        labs_help = Gtk.Button(label="How these work")
        labs_help.set_tooltip_text("Open Help at Writing, where Labs starts")
        labs_help.connect("clicked", lambda _b: show_help_dialog(tab="writing"))
        labs_links.pack_start(labs_help, False, False, 0)
        labs_feedback = Gtk.LinkButton.new_with_label(FEEDBACK_URL, "Send feedback")
        follow_links(labs_feedback)
        labs_feedback.set_tooltip_text("Tell us how the Labs features work for you "
                                       "(TuxTalk Discussions on GitHub)")
        labs_links.pack_start(labs_feedback, False, False, 0)
        grid.attach(labs_links, 0, row, 2, 1)

    def _period_row(self):
        """Period at the end: one dropdown over auto_period and
        no_final_period, beside its label."""
        label = tip_label(
            "Period at the end",
            "How a dictation ends.\n"
            "Always: a period is added when the speech model leaves one out.\n"
            "As heard: only the punctuation the speech model writes, and what you say.\n"
            "Never: no period at the end, for short entries, names and commands.\n"
            "A period you say (\u201cperiod\u201d) is still typed, and so are question\n"
            "marks, exclamation points and the periods between sentences.")
        combo = dropdown(Gtk.ComboBoxText())
        for choice, text in PERIOD_CHOICES:
            combo.append(choice, text)
        combo.set_active_id(period_choice(self.config))
        combo.connect("changed", self._period_changed)
        label.set_mnemonic_widget(combo)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        row.pack_start(label, False, False, 0)
        row.pack_start(combo, False, False, 0)
        return row

    def _period_changed(self, combo):
        choice = combo.get_active_id()
        if choice is None:
            return      # the combo being built, not a choice made
        self.update_config("auto_period", choice == "always")
        self.update_config("no_final_period", choice == "never")

    def _swiss_spelling_check(self):
        """The "Swiss German spelling" checkbox, bound to swiss_spelling."""
        check = Gtk.CheckButton(label="Swiss German spelling (ß → ss)")
        check.set_active(bool(self.config.get("swiss_spelling", False)))
        check.connect("toggled", lambda x: self.update_config("swiss_spelling", x.get_active()))
        check.set_tooltip_text(
            "Write ss wherever the speech model writes ß, as Swiss Standard German does\n"
            "(Strasse, gross). On by default when the system is set to Swiss German.")
        return check

    def _numbers_option(self):
        """The Numbers dropdown: as the speech model writes them, as digits,
        or digits from 10 up. Three entries over the two settings
        numbers_as_digits and numbers_small_as_words (NUMBER_CHOICES)."""
        combo = dropdown(Gtk.ComboBoxText())
        for nid, (nlabel, _digits, _small) in NUMBER_CHOICES.items():
            combo.append(nid, nlabel)
        combo.set_active_id(number_choice(self.config))

        def changed(c):
            choice = c.get_active_id()
            if choice is None:
                return
            _label, digits, small = NUMBER_CHOICES[choice]
            self.update_config("numbers_as_digits", digits)
            if small is not None:
                self.update_config("numbers_small_as_words", small)
        combo.connect("changed", changed)

        label = tip_label(
            "Numbers",
            "Digits: \"twenty-five chickens\" becomes \"25 chickens\", \"october fifteenth\"\n"
            "becomes \"october 15th\" and \"seven thirty\" after at becomes \"7:30\".\n"
            "\"One\" and \"two\" become digits where they number or count something\n"
            "(\"test 1\", \"2 cats\") and stay words elsewhere (\"this one\", \"one of them\"),\n"
            "and so do fractions.\n"
            "Many writing styles spell out one to nine and use digits from 10 up.\n"
            "Works in English, German, Spanish, French, Italian, Portuguese, Dutch and Danish.")
        label.set_mnemonic_widget(combo)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.pack_start(label, False, False, 0)
        box.pack_start(combo, False, False, 0)
        return box

    def _send_automatically_option(self):
        """The "Send each dictation automatically" tickbox with its wait
        beneath it, greyed while the tickbox is off (send_countdown).
        Saying "press enter" at the end sends one dictation at once."""
        check = Gtk.CheckButton(label="Send each dictation automatically (press Enter)")
        check.set_active(bool(self.config.get("press_enter_after", False)))
        key = self.config.get("hotkey") or "the hotkey"
        check.set_tooltip_text(
            "After each dictation TuxTalk presses Enter for you, so a chat message is sent.\n"
            "Not in terminals, where it would run the words as a command (say “press\n"
            "enter” to run one), nor in text editors and word processors, where Enter\n"
            "would only start a new line.\n\n"
            f"During the wait, tap {key} to hold the send: the text stays in the box, so you\n"
            f"can fix it or add a screenshot, then press Enter yourself. Hold {key} instead\n"
            "to keep talking; that message is sent when you're done. A sent dictation\n"
            f"can't be changed with \u201cedit that\u201d, so tap {key} first if you want to.\n\n"
            "If what you said ends on a word like \u201cand\u201d or \u201cthe\u201d, it was "
            "probably\n"
            "cut off, so it isn't sent. Where TuxTalk can't tell which window has the focus\n"
            "(COSMIC, GNOME without TuxTalk's extension, Plasma 5.27 on Wayland), nothing\n"
            "is sent by itself.\n\n"
            "With this off, end any dictation with \u201cpress enter\u201d to send just that one.")

        waits = dropdown(Gtk.ComboBoxText())
        for seconds in range(5):
            label = f"After {seconds} second{'s' * (seconds > 1)}" if seconds else "Right away"
            waits.append(str(seconds), label)
        current = int(round(float(self.config.get("press_enter_delay", 2.0))))
        waits.set_active_id(str(min(4, max(0, current))))
        waits.connect("changed", lambda c: self.update_config(
            "press_enter_delay", float(c.get_active_id())) if c.get_active_id() else None)

        choice = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        choice.set_margin_start(28)   # under the tickbox's label, not its box
        send_label = Gtk.Label(label="Send:", xalign=0)
        send_label.set_mnemonic_widget(waits)     # a screen reader names the list by it
        choice.pack_start(send_label, False, False, 0)
        choice.pack_start(waits, False, False, 0)
        choice.set_sensitive(check.get_active())

        def toggled(button):
            self.update_config("press_enter_after", button.get_active())
            choice.set_sensitive(button.get_active())

        check.connect("toggled", toggled)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(check, False, False, 0)
        box.pack_start(choice, False, False, 0)
        return box

    def _on_ai_corrections_toggled(self, check):
        """Turn AI self-corrections on or off (see _toggle_ai_feature)."""
        self._toggle_ai_feature(check, "ai_corrections", self._on_ai_corrections_toggled,
                                "Download the AI for self-corrections?")

    def _on_voice_editing_toggled(self, check):
        """Turn voice editing on or off. It uses the same AI as self-corrections."""
        self._toggle_ai_feature(check, "voice_editing", self._on_voice_editing_toggled,
                                "Download the AI for voice editing?")

    def _toggle_ai_feature(self, check, key, handler, question):
        """Turn an option that needs the local AI on or off.

        Turning it on the first time downloads the engine and model, after the
        user agrees to the size. If they decline, or the download fails or is
        cancelled, the box goes back to unticked so the setting never claims to
        be on while it cannot work. Self-corrections and voice editing share
        the one download.
        """
        if not check.get_active():
            self.update_config(key, False)
            return

        from . import ai_download
        setting = self.config.get("ai_model", "auto")
        # With only the model not chosen here (the larger one, on a computer
        # that's now short of memory for it), the chosen one comes first.
        if ai_download.is_installed() and not ai_download.chosen_model_waiting(setting):
            self.update_config(key, True)
            return

        model = self._ai_model()
        engine = ("" if ai_download.engine_installed() else
                  f" and the llama.cpp engine that runs it ({ai_download.LLAMA_SIZE_TEXT})")
        response = show_message(
            self.window, Gtk.MessageType.QUESTION, question,
            f"This downloads an AI model ({model.name}, {model.size_text}){engine}. It is a "
            f"one-time download, and the AI needs about {model.memory_text} of memory while "
            "it's on.\n\n"
            "Everything runs on this computer. Your dictation is never sent anywhere.",
            [("Cancel", Gtk.ResponseType.CANCEL), ("Download", Gtk.ResponseType.OK)],
            default=Gtk.ResponseType.OK)
        if response != Gtk.ResponseType.OK:
            self._untick_ai_feature(check, key, handler)
            return

        from .download_progress_dialog import DownloadTask, run_downloads
        with self.win.busy():           # as the speech models' downloads
            result = run_downloads(
                self.window, "Downloading the AI",
                "One-time download. Everything runs on this computer.",
                [DownloadTask("AI engine", ai_download.LLAMA_SIZE_TEXT,
                              ai_download.make_engine_download_func()),
                 DownloadTask("AI model", model.size_text,
                              ai_download.make_model_download_func(setting))],
                arrived=lambda: (ai_download.is_installed()
                                 and not ai_download.chosen_model_waiting(setting)))

        if result:
            self.update_config(key, True)
            # The other option's box showed unticked while the files were
            # missing; the download mustn't turn it on behind that box, even
            # after Cancel (the download stays).
            for other_key, other in (("ai_corrections", self.ai_corrections_check),
                                     ("voice_editing", self.voice_editing_check)):
                if other_key != key and other is not None and not other.get_active():
                    self.win.save_now({other_key: False})
            return

        self._untick_ai_feature(check, key, handler)
        if result is None:
            show_message(self.window,
                         Gtk.MessageType.ERROR,
                         "The AI download did not finish",
                         "Check your internet connection and try turning the option on again.")

    def _untick_ai_feature(self, check, key, handler):
        """Put an AI box back to unticked without re-running its handler."""
        check.handler_block_by_func(handler)
        check.set_active(False)
        check.handler_unblock_by_func(handler)
        self.update_config(key, False)

    def _on_log_transcripts_toggled(self, check):
        """Toggle transcript logging. Turning it OFF is safe and silent; turning
        it ON writes every dictation to disk, so it must be confirmed via a
        warning dialog before the config is written. Cancelling reverts the box.
        """
        if not check.get_active():
            self.update_config("log_transcripts", False)
            return

        response = show_message(
            self.window, Gtk.MessageType.WARNING, "Log all transcribed text?",
            "This saves the full text of EVERYTHING you dictate to TuxTalk's log "
            "file on disk, in plain text. Turning this off stops future logging; "
            "what's already logged stays until you click Clear log now, below it.\n\n"
            "Only enable it if you are troubleshooting a dictation problem.",
            [("Cancel", Gtk.ResponseType.CANCEL),
             ("Yes, log everything I dictate", Gtk.ResponseType.OK)],
            default=Gtk.ResponseType.CANCEL, destructive=Gtk.ResponseType.OK)

        if response == Gtk.ResponseType.OK:
            self.update_config("log_transcripts", True)
        else:
            # Revert without re-entering this handler.
            check.handler_block_by_func(self._on_log_transcripts_toggled)
            check.set_active(False)
            check.handler_unblock_by_func(self._on_log_transcripts_toggled)

    def _on_clear_log_clicked(self, _button):
        """Erase the on-disk log after confirming — it can hold past dictation."""
        response = show_message(
            self.window, Gtk.MessageType.WARNING, "Clear the TuxTalk log?",
            "This permanently deletes the current log file and its backup from "
            "disk, including any past transcriptions recorded there. This cannot "
            "be undone.",
            [("Cancel", Gtk.ResponseType.CANCEL), ("Clear log", Gtk.ResponseType.OK)],
            default=Gtk.ResponseType.CANCEL, destructive=Gtk.ResponseType.OK)

        if response == Gtk.ResponseType.OK:
            from .logger import clear_log
            cleared = clear_log()
            show_message(self.window,
                         Gtk.MessageType.INFO if cleared else Gtk.MessageType.ERROR,
                         "Log cleared." if cleared else "Some of the log couldn't be erased.")
