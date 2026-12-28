"""Preferences, Dictation tab: the Language dropdown, and the language voice
commands are said in.

The Language dropdown stands for three settings (language_mode, language,
auto_languages), which keep their meaning, so older configs and backups read
the same. Its second entry, Two or more languages, holds auto-detect to a
list ticked in a window of its own: the Whisper models pick only from it,
and Parakeet keeps to its languages' alphabets. Once picked, the entry
names them: "English and Bulgarian".
"""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from tuxtalk import languages
from tuxtalk.i18n import tr
from tuxtalk.engines.parakeet_name import is_parakeet
from tuxtalk.prefs.tab import Tab, dropdown, setting, shorten_long_names, tip_label
from tuxtalk.settings_schema import COMMAND_LANGUAGES
from tuxtalk.ui.style import WARNING_AMBER, even_rows, plain_line

# The Language dropdown's entry for auto-detect held to a list of languages.
SEVERAL_LANGUAGES = "several"
LANGUAGE_TIP = tr("The language you speak.\n"
                  "Detect automatically works for most people. Picking your language\n"
                  "makes it a little faster, and it never takes you for another one.\n"
                  "Two or more languages: Whisper picks only from the ones you\n"
                  "tick, Parakeet keeps to their alphabets.\n"
                  "Parakeet always works out the language itself, so with it this\n"
                  "mostly tells TuxTalk which languages' rules to use for capitals\n"
                  "and numbers.")


def language_choice(config):
    """The Language dropdown's entry for these settings: "auto", a language
    code, or SEVERAL_LANGUAGES."""
    if config.get("language_mode", "auto") == "manual":
        return config.get("language") or "en"
    return SEVERAL_LANGUAGES if config.get("auto_languages") else "auto"


def apply_language_choice(config, choice):
    """Write a Language dropdown entry (not SEVERAL_LANGUAGES, which needs the
    list) into *config*."""
    if choice == "auto":
        config["language_mode"] = "auto"
        config["auto_languages"] = ""
    else:
        config["language_mode"] = "manual"
        config["language"] = choice


def several_languages_label(setting):
    """"English and Spanish", or "Two or more languages…" before two are
    picked (one is kept after picking it alone, for the window to tick next
    time: named, it would read as a second entry for that language). Once
    picked, the Change… button beside it opens the list."""
    from tuxtalk.engines import language_limit
    codes = language_limit.parse(setting)
    if len(codes) < 2:
        return tr("Two or more languages…")
    return language_limit.describe(codes)


def language_summary(config):
    """The language part of the setup line: "English", "English and
    Spanish", or "detects the language"."""
    from tuxtalk.engines import language_limit
    choice = language_choice(config)
    if choice == "auto":
        return tr("detects the language")
    if choice == SEVERAL_LANGUAGES:
        return language_limit.describe(language_limit.parse(config.get("auto_languages", "")))
    return languages.language_name(choice)


class LanguageRow(Tab):
    """The I speak dropdown and its "Change…" button, on the Language
    card. *selected_model* tells it the model the Model dropdown shows;
    *on_picked* runs once a new list of languages is chosen, for the
    warnings that depend on it."""

    def __init__(self, win, selected_model, on_picked):
        super().__init__(win)
        self._selected_model = selected_model
        self._on_picked = on_picked
        self.choice = language_choice(self.config)
        # Set while the entries are rebuilt or relabelled: the "changed" that
        # fires then is no pick.
        self.filling = False

    def build(self, grid, row):
        """The label and the dropdown at *row* of *grid*; returns the next row."""
        label = tip_label(tr("I speak"), LANGUAGE_TIP)
        self.combo = dropdown(Gtk.ComboBoxText())
        even_rows(self.combo)
        # A dropdown's entries can't each have a tooltip: the dropdown and its
        # Change… button explain Two or more languages as the label does.
        self.combo.set_tooltip_text(LANGUAGE_TIP)
        label.set_mnemonic_widget(self.combo)
        self.fill()
        self.combo.connect("changed", self._on_changed)
        # Picking the entry already selected does nothing, so the list of
        # languages gets its own button, shown only with that entry.
        self.several_button = Gtk.Button(label=tr("Change…"))
        # "Change…" alone says what to a screen reader only beside the list.
        self.several_button.get_accessible().set_name(tr("Change the languages"))
        self.several_button.set_tooltip_text(
            tr("Tick the languages you dictate in: Whisper picks only from them,\n"
               "Parakeet keeps to their alphabets."))
        self.several_button.set_no_show_all(True)
        self.several_button.set_halign(Gtk.Align.END)
        self.several_button.connect("clicked", lambda _b: self.pick_several())
        # Under the list, not beside it: the list lines up with the others.
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.pack_start(self.combo, False, False, 0)
        box.pack_start(self.several_button, False, False, 0)
        row = setting(grid, row, label, tr("Dictate in more than one? Pick \u201cTwo or more "
                         "languages\u201d and tick yours."), box)
        shorten_long_names(self.combo, label)
        return row

    def show_list_button(self):
        """Show Change… with Two or more languages."""
        self.several_button.set_visible(self.choice == SEVERAL_LANGUAGES)

    def fill(self):
        """(Re)build the entries and select the current choice.
        Two or more languages is there with Parakeet too: it picks the language
        itself, but keeps to the ticked languages' alphabets, so someone who
        speaks English and Russian ticks both to keep Russian letters."""
        self.filling = True
        try:
            self.combo.remove_all()
            self.combo.append("auto", tr("Detect automatically"))
            # Under auto-detect, not below 35 languages, where people who
            # speak two never saw it (issue #71).
            self.combo.append(SEVERAL_LANGUAGES,
                              several_languages_label(self.config.get("auto_languages", "")))
            for code, _name in languages.LANGUAGES:
                self.combo.append(code, languages.language_label(code))
            if not self.combo.set_active_id(self.choice):
                # A hand-edited code the list doesn't have: show it rather than
                # pretend it's another language.
                self.combo.append(self.choice, languages.language_label(self.choice))
                self.combo.set_active_id(self.choice)
        finally:
            self.filling = False

    def show_saved(self):
        """Select the saved settings' entry, when they changed outside this
        window."""
        choice = language_choice(self.config)
        if choice != self.choice:
            self.choice = choice
            self.fill()

    def _select(self, choice):
        """Show *choice* in the dropdown without acting on it."""
        self.filling = True
        try:
            self.combo.set_active_id(choice)
        finally:
            self.filling = False
        self.choice = choice

    def _on_changed(self, combo):
        """A language picked: written into the settings; Two or more
        languages opens its list first."""
        if self.filling:
            return
        choice = combo.get_active_id()
        if choice is None:
            return
        if choice == SEVERAL_LANGUAGES:
            if not self.pick_several():
                self._select(self.choice)   # cancelled
            return
        apply_language_choice(self.config, choice)
        self.choice = choice
        # Detect automatically empties the list: the entry stops naming it.
        self._relabel_several()

    def pick_several(self):
        """Pick the languages auto-detect may choose from. True once the
        choice is made (OK), False when cancelled. One language ticked is the
        same as choosing it, and none is Detect automatically, so the dropdown
        then shows that instead."""
        from tuxtalk.engines import language_limit
        codes = self._ask_languages(
            set(language_limit.parse(self.config.get("auto_languages", ""))))
        if codes is None:
            return False
        if len(codes) < 2:
            choice = codes[0] if codes else "auto"
            apply_language_choice(self.config, choice)
            if codes:
                # Opened again, the window ticks this one, not the list before.
                self.config["auto_languages"] = language_limit.to_setting(codes)
        else:
            choice = SEVERAL_LANGUAGES
            self.update_config("language_mode", "auto")
            self.update_config("auto_languages", language_limit.to_setting(codes))
        self._relabel_several()
        self._select(choice)
        self._on_picked()
        return True

    def _relabel_several(self):
        """Name the languages now ticked in the Two or more languages entry."""
        label = several_languages_label(self.config.get("auto_languages", ""))
        # While the row changes, a handler must see a refill, not a pick: one
        # taken for a pick would open the picker again (as the CUDA label looped).
        self.filling = True
        try:
            for entry in self.combo.get_model():   # ComboBoxText rows are (text, id)
                if entry[1] == SEVERAL_LANGUAGES and entry[0] != label:
                    entry[0] = label
        finally:
            self.filling = False

    def _ask_languages(self, chosen):
        """The Two or More Languages window, with *chosen* ticked: the codes
        ticked at OK, or None when cancelled."""
        from tuxtalk.engines import language_limit
        dialog = Gtk.Dialog(title=tr("Two or More Languages"), transient_for=self.window,
                            modal=True)
        dialog.add_button(tr("Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(tr("OK"), Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        box = dialog.get_content_area()
        for side in ("start", "end", "top", "bottom"):
            getattr(box, f"set_margin_{side}")(16)
        box.set_spacing(10)
        checks = self._fill_language_window(box, chosen)
        dialog.show_all()
        try:
            if dialog.run() != Gtk.ResponseType.OK:
                return None
            return language_limit.parse(language_limit.to_setting(
                c for c, chk in checks.items() if chk.get_active()))
        finally:
            dialog.destroy()

    def _fill_language_window(self, box, chosen):
        """The Two or More Languages window's text and ticks, in *box*: {code: tick}."""

        def wrapped(markup):
            label = Gtk.Label(xalign=0)
            label.set_line_wrap(True)
            label.set_max_width_chars(60)
            label.set_markup(markup)
            box.pack_start(label, False, False, 0)

        # First thing in the window, in the warning amber: with Parakeet the
        # ticks do much less, and a note at the bottom was easy to miss.
        if is_parakeet(self._selected_model()):
            wrapped(f'<span color="{WARNING_AMBER}" weight="bold">⚠️ '
                    + tr("You’re using Parakeet, which always picks the language by itself. "
                         "With Parakeet these ticks only keep it to their alphabets: it holds "
                         "back Russian, Ukrainian and Bulgarian letters unless one of those is "
                         "ticked, and Greek unless Greek is.") + "</span>")
        wrapped(tr("Tick the languages you dictate in. Auto-detect then picks only from these.\n"
                   "To let it pick any language, leave them all unticked (<b>Untick all</b>); "
                   "Parakeet then keeps to the alphabet of the language you set TuxTalk up in."))

        # Three columns, in the pickers' order, each with its own name for itself.
        checks = {}
        table = Gtk.Grid(column_spacing=18, row_spacing=2)
        per_column = -(-len(languages.LANGUAGES) // 3)
        even = None
        for i, (code, _name) in enumerate(languages.LANGUAGES):
            check = Gtk.CheckButton(label=languages.language_label(code))
            even = even or plain_line(check)[0]
            check.get_child().set_attributes(even)       # Arabic's row no taller than the rest
            check.set_active(code in chosen)
            checks[code] = check
            table.attach(check, i // per_column, i % per_column, 1, 1)
        box.pack_start(table, False, False, 0)

        clear = Gtk.Button(label=tr("Untick all"))
        clear.set_halign(Gtk.Align.START)
        clear.connect("clicked", lambda _b: [c.set_active(False) for c in checks.values()])
        box.pack_start(clear, False, False, 0)

        wrapped(tr("<small>With the Whisper models: when Whisper thinks it hears a "
                   "language that isn’t ticked, it listens again in the likeliest one that "
                   "is. Tick just one and it’s the same as choosing that language by hand."
                   "</small>"))
        return checks


class CommandLanguageRow(Tab):
    """The Voice commands in dropdown: the language "press enter", "new
    line" and the other commands are said in, apart from the language
    dictated (some give commands in their own language while dictating in
    another). English is understood in every one."""

    def build(self, grid, row):
        """The label and the dropdown at *row* of *grid*."""
        label = tip_label(
            tr("Voice commands in"),
            tr("The language you say voice commands in, like \"press enter\" or\n"
               "\"new line\" (\"Enter drücken\", \"neue Zeile\" in German).\n"
               "English commands always work too. Spanish and French are first tries,\n"
               "with punctuation, line breaks, Enter and Tab only (\"coma\", \"virgule\",\n"
               "\"pulsa intro\", \"appuie sur entrée\")."))
        self.combo = dropdown(Gtk.ComboBoxText())
        for code, name in COMMAND_LANGUAGES.items():
            self.combo.append(code, name)
        self.show_saved()
        self.combo.connect("changed", self._on_changed)
        setting(grid, row, label, tr("The language you say \u201cnew line\u201d and "
                   "\u201cperiod\u201d in. English ones always work too."), self.combo)

    def show_saved(self):
        """Select the saved setting's entry."""
        self.combo.set_active_id(self.config.get("command_language", "en"))

    def _on_changed(self, combo):
        code = combo.get_active_id()
        if code and code != self.config.get("command_language", "en"):
            self.update_config("command_language", code)
