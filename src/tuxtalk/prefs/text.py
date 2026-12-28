"""Preferences, Text tab: how your words are typed (sending, numbers,
fillers, self-corrections), and Fine-tuning, the settings that already do
the sensible thing by themselves (formatting, inserting text,
accessibility, privacy, the AI's model)."""
import os

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from tuxtalk.desktop import a11y_switch
from tuxtalk.help.text import holding_off
from tuxtalk.hotkeys.dictation_keys import shown_name
from tuxtalk import languages
from tuxtalk.tray import startup_notices
from tuxtalk.i18n import ntr, tr
from tuxtalk.ui.message_box import show_message
from tuxtalk.prefs.ai import ai_model
from tuxtalk.prefs.tab import (Page, Tab, dropdown, fold, follow_choice, setting, subheading,
                               tip_label)

# Period at the end: one question over two settings, so old configs keep
# their meaning (auto_period alone was the checkbox).
PERIOD_CHOICES = (("always", tr("Always")), ("as_heard", tr("As heard")), ("never", tr("Never")))


def period_choice(config) -> str:
    """The Period at the end choice *config*'s settings make."""
    if config.get("no_final_period", False):
        return "never"
    return "always" if config.get("auto_period", True) else "as_heard"


# The Numbers dropdown: (label, numbers_as_digits, numbers_small_as_words).
# "As written" leaves the one-to-nine choice as it was (None), for next time.
NUMBER_CHOICES = {
    "written": (tr("As the speech model writes them"), False, None),
    "digits": (tr("As digits (3 cats, 25 chickens)"), True, False),
    "from-ten": (tr("Digits from 10 up (three cats, 25 chickens)"), True, True),
}


# The dropdown's entries where NUMBER_CHOICES' words, with their examples, are
# too long for one; the line under the setting has the examples.
NUMBER_ENTRIES = {"digits": tr("As digits"), "from-ten": tr("Digits from 10 up")}


def number_choice(config):
    """The NUMBER_CHOICES entry for numbers_as_digits and numbers_small_as_words."""
    if not config.get("numbers_as_digits", False):
        return "written"
    return "from-ten" if config.get("numbers_small_as_words", False) else "digits"


def swiss_spelling_offered(config, env=None):
    """Whether Swiss German spelling belongs in Preferences: German is the
    computer's language or one the user dictates in, or it's already on."""
    from tuxtalk.engines import language_limit
    if config.get("swiss_spelling", False):
        return True
    spoken = {languages.system_language(env), config.get("dictation_language", "")}
    if config.get("language_mode", "auto") == "manual":
        spoken.add(config.get("language", ""))
    spoken.update(language_limit.parse(config.get("auto_languages", "")))
    return "de" in spoken


A11Y_SWITCH_LABEL = tr("Turn on the desktop's accessibility, so dictation fits the text "
                       "around the cursor in more apps")
A11Y_DESKTOPS_NOTE = tr("It's on in your desktop's own settings, or for a screen reader, "
                        "so it's turned off there, not here.")
A11Y_FAILED_TITLE = tr("The accessibility change couldn't be completed")
A11Y_SCREEN_READER_TITLE = tr("A screen reader is using it")


class TextTab(Tab):
    """The Text tab."""

    def build(self):
        """The tab's page: the Typing your words card, then Fine-tuning."""
        page = Page()
        self._build_text(page.card(tr("Typing your words"), "✍️"))
        # Each of these already does the sensible thing; they're here for the
        # day something looks off.
        fine_fold = fold(page.card(tr("Fine-tuning"), "🎛️"), 0, tr("Show fine-tuning"),
                         tr("Hide fine-tuning"), tr("Fine-tuning"))
        fine_fold.set_summary(tr("formatting, inserting text, accessibility, privacy, AI"))
        fine = fine_fold.content
        frow = self._fine_formatting(fine, 0)
        frow = self._fine_inserting(fine, frow)
        frow = self._fine_accessibility(fine, frow)
        frow = self._fine_privacy(fine, frow)
        self._fine_ai_model(fine, frow)
        return page

    def _build_text(self, grid):
        """The text options people turn on. The ones that already do the
        right thing by themselves are in Fine-tuning."""
        row = self._send_automatically_option(grid, 0)
        row = self._numbers_option(grid, row)

        fillers_check = Gtk.CheckButton(label=tr("Remove \u201cum\u201d, \u201cuh\u201d and "
                                                 "repeated words"))
        fillers_check.set_active(bool(self.config.get("remove_fillers", False)))
        fillers_check.connect("toggled", lambda x: self.update_config(
            "remove_fillers", x.get_active()))
        fillers_check.set_tooltip_text(tr(
            "\u201cUm, so the the van is ready\u201d becomes \u201cSo the van is ready\u201d.\n\n"
            "Instant, and nothing to download. It only ever removes um/uh and words\n"
            "repeated right next to each other; doubles people mean, like\n"
            "\u201cthat that\u201d or \u201chad had\u201d, are left alone. Where a plain\n"
            "\u201cum\u201d is a word, in German (\u201cum 14 Uhr\u201d) or Portuguese, it\n"
            "stays: with Whisper when it hears you speak one of those, with\n"
            "Parakeet when one is among your dictation languages, even in English."))
        row = setting(grid, row, fillers_check, tr("\u201cSo the the van is um ready\u201d "
                         "becomes \u201cSo the van is ready\u201d."))

        check = self.win.ai.add("ai_corrections", tr("Fix self-corrections with AI"),
                                tr("Download the AI for self-corrections?"))
        model = ai_model(self.config)
        check.set_tooltip_text(tr(
            "When you correct yourself mid-sentence (\u201cno wait\u201d, \u201cI mean\u201d, "
            "\u201cscratch that\u201d),\n"
            "the AI keeps only what you meant.\n\n"
            "Runs entirely on this computer, using your graphics card if you have one.\n"
            "Only sentences with a correction phrase are sent to it, and its answer is\n"
            "checked: if it changed anything besides the correction, your words are\n"
            "typed exactly as spoken instead.\n\n"
            "Needs a one-time download of about {size} and roughly {memory} of memory while on.")
            .format(size=model.download_size_text, memory=model.memory_text))
        row = setting(grid, row, check, tr(
            "\u201cat 3, no wait, 4\u201d becomes \u201cat 4\u201d. Runs on your computer, "
            "nothing is sent online. One-time download of about {size}.").format(
                size=model.download_size_text))
        # Only for someone using the AI: turned off, it'd be a download for nothing.
        from tuxtalk.ai import download as ai_download
        ai_on = any(self.config.get(feature) for feature in ai_download.FEATURES)
        if ai_on and ai_download.chosen_model_waiting(self.config.get("ai_model", "auto")):
            self._build_chosen_model_offer(grid, row)

    def _build_chosen_model_offer(self, grid, row):
        """The line offering the chosen AI model to someone running on the
        other one, shown only then."""
        from tuxtalk.ai import download as ai_download
        model = ai_model(self.config)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        label = Gtk.Label(xalign=0, wrap=True)
        if model is ai_download.MODELS[ai_download.LARGE]:
            text = tr("A better AI model is ready: it keeps your meaning far better when it "
                      "rewrites. One-time download of {size}; the old one is deleted after. It "
                      "needs about {memory} of memory while on.")
        else:
            text = tr("A lighter AI model for this computer: about {memory} of memory while on, "
                      "though it makes more mistakes when it rewrites. One-time download of "
                      "{size}; the larger one is deleted after.")
        label.set_text(text.format(size=model.size_text, memory=model.memory_text))
        button = Gtk.Button(label=tr("Download {model}").format(model=model.name))
        button.connect("clicked", self._on_chosen_model_clicked, box)
        box.pack_start(label, True, True, 0)
        box.pack_start(button, False, False, 0)
        grid.attach(box, 0, row, 2, 1)

    def _on_chosen_model_clicked(self, _button, box):
        """Download the chosen model, then restart the service onto it."""
        from tuxtalk.ui.download_progress_dialog import download_chosen_ai_model
        with self.win.busy():           # as the speech models' downloads
            done = download_chosen_ai_model(self.win.window, self.config["ai_model"])
        if done:
            box.hide()
            self.win.restart_service()

    def _fine_formatting(self, fine, frow):
        """Fine-tuning's Formatting rows; returns the next row."""
        fine.attach(subheading(tr("Formatting")), 0, frow, 2, 1)
        frow += 1
        quotes_check = Gtk.CheckButton(label=tr("Use smart quotes (\u201c \u201d)"))
        quotes_check.set_active(self.config["smart_quotes"])
        quotes_check.connect("toggled", lambda x: self.update_config(
            "smart_quotes", x.get_active()))
        quotes_check.set_tooltip_text(
            tr("Convert spoken quotes to curved 'smart quotes' instead of straight \"quotes\".\n"
               "Say 'open quote' and 'close quote' when dictating."))
        fine.attach(quotes_check, 0, frow, 2, 1)
        frow += 1

        if swiss_spelling_offered(self.config):
            fine.attach(self._swiss_spelling_check(), 0, frow, 2, 1)
            frow += 1

        space_check = Gtk.CheckButton(label=tr("Auto-space between utterances"))
        space_check.set_active(self.config["auto_space"])
        space_check.connect("toggled", lambda x: self.update_config("auto_space", x.get_active()))
        space_check.set_tooltip_text(
            tr("Add a space after each dictation, so the next one doesn't run into it.\n"
               "Where an app tells TuxTalk the text around the cursor, a space goes in\n"
               "front of a dictation too when one is missing; elsewhere, text you type\n"
               "yourself before dictating needs its own space.\n"
               "Turn off if you want to control the space after each dictation yourself."))
        fine.attach(space_check, 0, frow, 2, 1)
        frow += 1

        fine.attach(self._period_row(), 0, frow, 2, 1)
        frow += 1

        # No closing period in terminals and code editors, no starting capital
        # in terminals (window_classes.app_kind, normalize.plain_for_app).
        plain_check = Gtk.CheckButton(label=tr("Plain text in terminals and code editors"))
        plain_check.set_active(bool(self.config.get("adapt_to_app", True)))
        plain_check.connect("toggled", lambda x: self.update_config("adapt_to_app", x.get_active()))
        plain_check.set_tooltip_text(tr(
            "In a terminal, a dictation starts without a capital and ends without a period,\n"
            "so \u201cgit status\u201d is typed as git status, not Git status.\n"
            "In code editors (VS Code, Zed, JetBrains IDEs...) no period is added at the end.\n\n"
            "Everywhere else, including chat apps, punctuation is as usual."))
        fine.attach(plain_check, 0, frow, 2, 1)
        frow += 1
        return frow

    def _fine_inserting(self, fine, frow):
        """How text is put in (not on the Flatpak, which always types); returns the next row."""
        inject_label = tip_label(
            tr("Text Injection"),
            tr("How to insert transcribed text:\n"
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
               "Use Keystroke Typing if paste doesn't work in specialized applications."))
        inject_combo = dropdown(Gtk.ComboBoxText())
        inject_label.set_mnemonic_widget(inject_combo)

        inject_combo.append("auto", tr("Auto (Smart Detection)"))
        inject_combo.append("type", tr("Keystroke Typing"))
        inject_combo.append("type_only", tr("Keystroke Typing (No Clipboard)"))
        inject_combo.append("paste", tr("Clipboard Paste"))
        inject_combo.set_active_id(self.config["injection_mode"])
        inject_combo.connect("changed", lambda x: self.update_config(
            "injection_mode", x.get_active_id()))
        # The tooltip is on the label: on the combo it gets in the way of the popup
        # Host only: the Flatpak always types through the libei portal, so
        # Auto/Type/Paste don't apply — don't show the selector there.
        if not os.environ.get("FLATPAK_ID"):
            fine.attach(subheading(tr("Inserting text")), 0, frow, 2, 1)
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
                label=tr("Put back what I'd copied after pasting a dictation"))
            restore_check.set_active(bool(self.config.get("restore_clipboard", False)))
            restore_check.connect("toggled", lambda x: self.update_config(
                "restore_clipboard", x.get_active()))
            restore_check.set_tooltip_text(tr(
                "Pasting a dictation puts it on the clipboard, replacing whatever you'd copied.\n"
                "With this on, TuxTalk puts your copied item back half a second after pasting.\n"
                "Keystroke Typing (No Clipboard) leaves the clipboard alone.\n\n"
                "Leave it off if you like to re-paste a dictation that went into the wrong "
                "window.\n"
                "Recent Dictations in the tray menu keeps your last 20 either way.\n\n"
                "Dictations are marked to stay out of clipboard history, which Klipper, GPaste,\n"
                "CopyQ and most GNOME clipboard extensions honour (on Wayland that needs\n"
                "wl-clipboard 2.3 or newer). On GNOME, with this on, a window flashes at\n"
                "each paste."))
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
        fine.attach(subheading(tr("Accessibility")), 0, frow, 2, 1)
        check = Gtk.CheckButton(label=A11Y_SWITCH_LABEL)
        check.set_active(on)
        check.set_tooltip_text(
            tr("With it on, more apps, like KDE's, Firefox and Chrome, tell TuxTalk the text "
               "around the cursor,\nso a dictation into the middle of a sentence doesn't start "
               "with a capital, and what's in\ntheir windows, so \u201cclick Save\u201d can "
               "press a button by its name. On GNOME it needs TuxTalk's GNOME extension "
               "on too.\nApps use a little more memory."))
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
                         tr("So the desktop's accessibility stays on. Turn it off in your "
                            "desktop's own settings if you need to."))
            return
        if outcome:
            return
        # Not as asked: the box shows the switch as it is now.
        now = a11y_switch.is_on()
        self._put_back(check, not turning_on if now is None else now)
        show_message(self.win.window, Gtk.MessageType.WARNING, A11Y_FAILED_TITLE,
                     tr("TuxTalk's log says why. You can change it in your desktop's own "
                        "accessibility settings."))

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
        from tuxtalk.ai import download as ai_download
        fine.attach(subheading(tr("AI")), 0, frow, 2, 1)
        frow += 1
        large, small = ai_download.MODELS[ai_download.LARGE], ai_download.MODELS[ai_download.SMALL]
        label = tip_label(
            tr("AI model"),
            tr("The model behind self-corrections and voice editing.\n"
               "• {large}: keeps your meaning far better when it rewrites. About "
               "{large_memory} of memory\n"
               "  while the AI is on (most of it on a graphics card if you have one).\n"
               "• {small}: about {small_memory} of memory, for a computer with little of it,\n"
               "  but it makes more mistakes when it rewrites.\n"
               "Automatic picks {small} with less than {gb} GB of memory, else {large}.\n\n"
               "With the AI on, a model you pick is downloaded once, and the other one is\n"
               "deleted after. Until then the one you have keeps working.").format(
                   large=large.name, large_memory=large.memory_text, small=small.name,
                   small_memory=small.memory_text, gb=ai_download.SMALL_BELOW_GB))
        combo = dropdown(Gtk.ComboBoxText())
        label.set_mnemonic_widget(combo)
        automatic = ai_download.chosen_model("auto").name
        combo.append("auto", tr("Automatic ({model})").format(model=automatic))
        combo.append(ai_download.LARGE, tr("{model}, better").format(model=large.name))
        combo.append(ai_download.SMALL, tr("{model}, lighter").format(model=small.name))
        combo.set_active_id(self.config.get("ai_model", "auto"))
        combo.connect("changed", self._on_ai_model_changed)
        setting(fine, frow, label, "", combo)
        follow_choice(combo, label, lambda choice: tr(
            "Automatic ({model} for this computer)").format(model=automatic)
            if choice == "auto" else "")
        return frow + 1

    def _on_ai_model_changed(self, combo):
        """Take the choice, saved with Apply or OK; with the AI on and the
        model not downloaded yet, offer it now. Once that's downloaded the
        choice is saved at once: the download deleted the other model, which
        Cancel would have left the setting pointing at. Saving it starts the
        AI again on it (live_settings._apply_ai)."""
        from tuxtalk.ai import download as ai_download
        self.update_config("ai_model", combo.get_active_id())
        ai_on = any(self.config.get(feature) for feature in ai_download.FEATURES)
        if not ai_on or not ai_download.chosen_model_waiting(self.config["ai_model"]):
            return
        model = ai_model(self.config)
        answer = show_message(
            self.window, Gtk.MessageType.QUESTION,
            tr("Download {model}?").format(model=model.name),
            tr("It's a one-time download of {size}, and the other model is deleted after. "
               "Until it's here, the AI keeps using the one you have.").format(
                   size=model.size_text),
            [(tr("Not Now"), Gtk.ResponseType.CANCEL), (tr("Download"), Gtk.ResponseType.OK)],
            default=Gtk.ResponseType.OK)
        from tuxtalk.ui.download_progress_dialog import download_chosen_ai_model
        if answer != Gtk.ResponseType.OK:
            return
        with self.win.busy():           # as the speech models' downloads
            done = download_chosen_ai_model(self.window, self.config["ai_model"])
        if done:
            self.win.save_now({"ai_model": self.config["ai_model"]})

    def _fine_privacy(self, fine, frow):
        """Logging what's dictated, and clearing the log; returns the next row."""
        fine.attach(subheading(tr("Privacy")), 0, frow, 2, 1)
        frow += 1
        # Transcript logging is OFF by default so nothing you dictate is written
        # to disk. Enabling it is gated by a warning (see _on_log_transcripts_toggled).
        self.log_transcripts_check = Gtk.CheckButton(
            label=tr("Log transcribed text (for troubleshooting)"))
        self.log_transcripts_check.set_active(bool(self.config.get("log_transcripts", False)))
        self.log_transcripts_check.set_tooltip_text(
            tr("Off by default for your privacy — TuxTalk does not write what you dictate to its "
               "log.\n"
               "Turn this on only when troubleshooting a dictation problem: it saves the full text "
               "of\n"
               "everything you dictate to TuxTalk's log file on disk, in plain text. Turning it "
               "off\nstops that; what's logged stays until you click Clear log now.")
        )
        self.log_transcripts_check.connect("toggled", self._on_log_transcripts_toggled)
        fine.attach(self.log_transcripts_check, 0, frow, 2, 1)
        frow += 1

        # Clear whatever is already on disk — the log holds past transcriptions
        # until it rolls over, so give the user a one-click wipe.
        clear_log_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        clear_log_btn = Gtk.Button(label=tr("Clear log now"))
        clear_log_btn.set_halign(Gtk.Align.START)
        clear_log_btn.set_tooltip_text(
            tr("Erase the current TuxTalk log file (and its backup) from disk."))
        clear_log_btn.connect("clicked", self._on_clear_log_clicked)
        clear_log_box.pack_start(clear_log_btn, False, False, 0)
        fine.attach(clear_log_box, 0, frow, 2, 1)
        frow += 1
        return frow

    def _period_row(self):
        """Period at the end: one dropdown over auto_period and
        no_final_period, beside its label."""
        label = tip_label(
            tr("Period at the end"),
            tr("How a dictation ends.\n"
               "Always: a period is added when the speech model leaves one out.\n"
               "As heard: only the punctuation the speech model writes, and what you say.\n"
               "Never: no period at the end, for short entries, names and commands.\n"
               "A period you say (\u201cperiod\u201d) is still typed, and so are question\n"
               "marks, exclamation points and the periods between sentences."))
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
        check = Gtk.CheckButton(label=tr("Swiss German spelling (ß → ss)"))
        check.set_active(bool(self.config.get("swiss_spelling", False)))
        check.connect("toggled", lambda x: self.update_config("swiss_spelling", x.get_active()))
        check.set_tooltip_text(
            tr("Write ss wherever the speech model writes ß, as Swiss Standard German does\n"
               "(Strasse, gross). On by default when the system is set to Swiss German."))
        return check

    def _numbers_option(self, grid, row):
        """The Numbers dropdown at *row*: as the speech model writes them, as
        digits, or digits from 10 up. Three entries over the two settings
        numbers_as_digits and numbers_small_as_words (NUMBER_CHOICES).
        Returns the next row."""
        combo = dropdown(Gtk.ComboBoxText())
        for nid, (nlabel, _digits, _small) in NUMBER_CHOICES.items():
            combo.append(nid, NUMBER_ENTRIES.get(nid, nlabel))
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
            tr("Numbers"), tr(
            "Digits: \"twenty-five chickens\" becomes \"25 chickens\", \"october fifteenth\"\n"
            "becomes \"october 15th\" and \"seven thirty\" after at becomes \"7:30\".\n"
            "\"One\" and \"two\" become digits where they number or count something\n"
            "(\"test 1\", \"2 cats\") and stay words elsewhere (\"this one\", \"one of them\"),\n"
            "and so do fractions.\n"
            "Many writing styles spell out one to nine and use digits from 10 up.\n"
            "Works in English, German, Spanish, French, Italian, Portuguese, Dutch and Danish."))
        row = setting(grid, row, label, tr("\u201ctwenty-five\u201d as 25, or as the speech "
                         "model writes it."), combo)
        follow_choice(combo, label, lambda choice: NUMBER_CHOICES[choice][0]
                      if choice in NUMBER_ENTRIES else "")
        return row

    def show_keys(self):
        """Word the tooltip of "Send each dictation automatically" for the
        dictation keys picked: a tap key can't be held to keep talking."""
        hold, toggle = self.config.get("hotkey"), self.config.get("toggle_hotkey")
        off = holding_off(hold, toggle)
        key = shown_name(toggle if off else hold) or tr("the hotkey")
        during = tr(
            "During the wait, tap {key} to hold the send: the text stays in the box, so you\n"
            "can fix it or add a screenshot, then press Enter yourself. To go on dictating,\n"
            "tap {key} again, talk, and tap once more; that message is sent when you're done.\n"
            "A sent dictation can't be changed with \u201cedit that\u201d, so tap {key} first "
            "if you want to.") if off else tr(
            "During the wait, tap {key} to hold the send: the text stays in the box, so you\n"
            "can fix it or add a screenshot, then press Enter yourself. Hold {key} instead\n"
            "to keep talking; that message is sent when you're done. A sent dictation\n"
            "can't be changed with \u201cedit that\u201d, so tap {key} first if you want to.")
        self._send_check.set_tooltip_text("\n\n".join((
            tr("After each dictation TuxTalk presses Enter for you, so a chat message is sent.\n"
               "Not in the terminals TuxTalk knows (all the common ones), where it would run the\n"
               "words as a command (say “press enter” to run one), nor in text editors and word\n"
               "processors, where Enter would only start a new line."),
            during.format(key=key),
            tr("If what you said ends on a word like \u201cand\u201d or \u201cthe\u201d, it "
               "was probably\n"
               "cut off, so it isn't sent. Where TuxTalk can't tell which window has the focus\n"
               "(COSMIC, GNOME on Wayland without TuxTalk's extension), nothing is sent\n"
               "by itself."),
            tr("With this off, end any dictation with \u201cpress enter\u201d to send just that "
               "one."))))

    def _send_automatically_option(self, grid, row):
        """The "Send each dictation automatically" tickbox at *row*, with its
        wait beside it, greyed while the tickbox is off (send_countdown).
        Saying "press enter" at the end sends one dictation at once. Returns
        the next row."""
        check = Gtk.CheckButton(label=tr("Send each dictation automatically (press Enter)"))
        check.set_active(bool(self.config.get("press_enter_after", False)))
        self._send_check = check
        self.show_keys()

        waits = dropdown(Gtk.ComboBoxText())
        for seconds in range(5):
            label = (ntr("After {count} second", "After {count} seconds", seconds).format(
                count=seconds) if seconds else tr("Right away"))
            waits.append(str(seconds), label)
        current = int(round(float(self.config.get("press_enter_delay", 2.0))))
        waits.set_active_id(str(min(4, max(0, current))))
        waits.connect("changed", lambda c: self.update_config(
            "press_enter_delay", float(c.get_active_id())) if c.get_active_id() else None)

        choice = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        send_label = Gtk.Label(label=tr("Send:"), xalign=0)
        send_label.set_mnemonic_widget(waits)     # a screen reader names the list by it
        send_label.get_accessible().set_name(tr("When to send"))
        choice.pack_start(send_label, False, False, 0)
        choice.pack_start(waits, False, False, 0)
        choice.set_sensitive(check.get_active())

        def toggled(button):
            self.update_config("press_enter_after", button.get_active())
            choice.set_sensitive(button.get_active())

        check.connect("toggled", toggled)
        return setting(grid, row, check, tr("Presses Enter after you talk, so a chat message is "
                          "sent. Never in common terminals or text editors."), choice)

    def _on_log_transcripts_toggled(self, check):
        """Toggle transcript logging. Turning it OFF is safe and silent; turning
        it ON writes every dictation to disk, so it must be confirmed via a
        warning dialog before the config is written. Cancelling reverts the box.
        """
        if not check.get_active():
            self.update_config("log_transcripts", False)
            return

        response = show_message(
            self.window, Gtk.MessageType.WARNING, tr("Log all transcribed text?"),
            tr("This saves the full text of EVERYTHING you dictate to TuxTalk's log "
               "file on disk, in plain text. Turning this off stops future logging; "
               "what's already logged stays until you click Clear log now, below it.\n\n"
               "Only enable it if you are troubleshooting a dictation problem."),
            [(tr("Cancel"), Gtk.ResponseType.CANCEL),
             (tr("Yes, log everything I dictate"), Gtk.ResponseType.OK)],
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
            self.window, Gtk.MessageType.WARNING, tr("Clear the TuxTalk log?"),
            tr("This permanently deletes the current log file and its backup from "
               "disk, including any past transcriptions recorded there. This cannot "
               "be undone."),
            [(tr("Cancel"), Gtk.ResponseType.CANCEL), (tr("Clear log"), Gtk.ResponseType.OK)],
            default=Gtk.ResponseType.CANCEL, destructive=Gtk.ResponseType.OK)

        if response == Gtk.ResponseType.OK:
            from tuxtalk.logger import clear_log
            cleared = clear_log()
            show_message(self.window,
                         Gtk.MessageType.INFO if cleared else Gtk.MessageType.ERROR, tr(
                         "Log cleared.") if cleared else tr("Some of the log couldn't be erased."))
