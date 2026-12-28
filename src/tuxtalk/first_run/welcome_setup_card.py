"""The first-run welcome screen's "Recommended for your computer" card.

The card shows exactly what will be set up: the model and where it runs,
picked by engines/recommend.py for this computer and every language the user
dictates in. Under it, "Speak another language too?" adds more languages
right on the card, and "Change language, model or graphics card" opens the
rest; a choice that can't work is greyed out with the reason
(recommend.option_states). Two or more languages are saved as the list
auto-detect picks from (language_limit), as Preferences' Two or more
languages does: people who dictate in two never found that setting.
"""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from tuxtalk.engines import language_limit
from tuxtalk.ui import style as ui_style
from tuxtalk.engines import recommend as rec
from tuxtalk.i18n import tr
from tuxtalk.languages import LANGUAGES, language_label, language_name
from tuxtalk.plain_words import listed

# Beside the language chosen, up to this many more.
_MORE_LANGUAGES = 4


class SetupCard(Gtk.Box):
    """The card and its fold, for *hardware* (recommend.Hardware) and
    *language*, the one the desktop is in. languages() and setup() say what
    it shows."""

    def __init__(self, hardware, language):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.hardware = hardware
        self.initial_language = language
        self.chosen_model = None    # set when the user picks a model in the fold
        self.gpu_check = None       # "Use my graphics card", in the fold
        self._syncing = False       # True while refresh() sets the model radios
        self.more = []              # the "and [language]" dropdowns added on the card
        self._build_card()
        self._build_fold()
        self.refresh()

    def _build_card(self):
        """The card: what will be set up, and for which languages."""
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        card.get_style_context().add_class("tt-rec-card")
        tag = Gtk.Label(xalign=0)
        tag.set_markup(tr("RECOMMENDED FOR YOUR COMPUTER"))
        tag.get_style_context().add_class("tt-rec-tag")
        self.title = Gtk.Label(xalign=0)
        self.explanation = Gtk.Label(xalign=0)
        self.explanation.set_line_wrap(True)
        self.download = Gtk.Label(xalign=0)
        self.download.set_opacity(0.85)
        for w in (tag, self.title, self.explanation):
            card.pack_start(w, False, False, 0)
        card.pack_start(self._build_languages(), False, False, 0)
        card.pack_start(self.download, False, False, 0)
        self.pack_start(card, False, False, 6)

    def _build_languages(self):
        """"For English." with "Speak another language too?" beside it, and
        the "and [language]" rows that button adds."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        line = Gtk.Box(spacing=8)
        self.for_languages = Gtk.Label(xalign=0)
        self.for_languages.set_line_wrap(True)
        line.pack_start(self.for_languages, False, False, 0)
        self.another = _button(tr("Speak another language too?"), self._add_language)
        line.pack_start(self.another, False, False, 0)
        box.pack_start(line, False, False, 0)
        self.more_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.pack_start(self.more_box, False, False, 0)
        self.add_more = _button(tr("Add another"), self._add_language)
        self.add_more.set_halign(Gtk.Align.START)
        self.add_more.set_no_show_all(True)
        box.pack_start(self.add_more, False, False, 0)
        return box

    def _add_language(self, _clicked):
        """One more "and [Pick one…]" row, with Remove."""
        row = Gtk.Box(spacing=8)
        row.pack_start(Gtk.Label(label=tr("and")), False, False, 0)
        combo = Gtk.ComboBoxText()
        combo.append("", tr("Pick one…"))
        for code, _name in LANGUAGES:
            combo.append(code, language_label(code))
        combo.set_active_id("")
        ui_style.even_rows(combo)
        # "and" alone tells a screen reader nothing.
        combo.get_accessible().set_name(tr("Another language you dictate in"))
        combo.connect("changed", lambda _c: self.refresh())
        ui_style.forward_combo_scroll(combo)
        row.pack_start(combo, False, False, 0)
        remove = _button(tr("Remove"), lambda _b: self._remove_language(row, combo))
        combo.connect("changed", _name_remove, remove)
        _name_remove(combo, remove)
        row.pack_start(remove, False, False, 0)
        self.more.append(combo)
        self.more_box.pack_start(row, False, False, 0)
        row.show_all()
        self._show_language_buttons()
        combo.grab_focus()

    def _remove_language(self, row, combo):
        self.more.remove(combo)
        row.destroy()
        self._show_language_buttons()
        self.refresh()
        (self.add_more if self.more else self.another).grab_focus()

    def _show_language_buttons(self):
        """"Speak another language too?" until a row is added, then "Add
        another", while there's room for one more."""
        self.another.set_visible(not self.more)
        self.add_more.set_visible(0 < len(self.more) < _MORE_LANGUAGES)

    def _build_fold(self):
        """"Change language, model or graphics card": the language dictated
        in, the model and where it runs."""
        # No summary beside the button: the card above says how it's set.
        fold = self.options_fold = ui_style.Fold(tr("Change language, model or graphics card"),
                                                 tr("Hide language, model and graphics card"),
                                                 tr("Language, model and graphics card"),
                                                 on_toggle=self._on_options_toggled)
        other = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        other.pack_start(self._build_language_row(), False, False, 0)

        model_header = Gtk.Label(xalign=0)
        model_header.set_markup("<b>" + tr("Speech model") + "</b>")
        other.pack_start(model_header, False, False, 4)
        self.model_radios, self.model_reasons, group = {}, {}, None
        for state in rec.option_states(self.languages(), self.hardware):
            radio = Gtk.RadioButton.new_from_widget(group)
            group = group or radio
            text = Gtk.Label(xalign=0)
            text.set_line_wrap(True)
            radio.add(text)
            radio.connect("toggled", self._on_model_radio, state.model)
            self.model_radios[state.model] = radio
            self.model_reasons[state.model] = text
            other.pack_start(radio, False, False, 0)
        more = Gtk.Label(xalign=0)
        more.set_markup('<span><i>' + tr('More models (Tiny, Base, Medium) are in Preferences.')
                        + '</i></span>')
        other.pack_start(more, False, False, 0)

        where = Gtk.Label(xalign=0)
        where.set_markup("<b>" + tr("Where it runs") + "</b>")
        other.pack_start(where, False, False, 4)
        if self.hardware.gpu:
            self.gpu_check = Gtk.CheckButton(
                label=tr("Use my graphics card ({gpu})").format(gpu=self.hardware.gpu_name))
            self.gpu_check.set_active(True)
            self.gpu_check.set_tooltip_text(tr("Several times faster. TuxTalk checks it really "
                                               "is faster than your processor before using it."))
            self.gpu_check.connect("toggled", lambda *_: self.refresh())
            other.pack_start(self.gpu_check, False, False, 0)
        else:
            other.pack_start(Gtk.Label(label=tr("On this computer's processor"), xalign=0),
                             False, False, 0)

        fold.content.attach(other, 0, 0, 1, 1)
        self.pack_start(fold, False, False, 0)

    def _build_language_row(self):
        """"I dictate in [English]": the main language, the desktop's to start with."""
        lang_row = Gtk.Box(spacing=8)
        # Tied to the dropdown: a screen reader names it by this, and Alt+D opens it.
        lang_label = Gtk.Label.new_with_mnemonic(tr("I _dictate in"))
        lang_label.set_xalign(0)
        lang_row.pack_start(lang_label, False, False, 0)
        # The first dropdown a new user ever touches. Without this its popup
        # opens in menu mode, on top of the button and the text above it.
        ui_style.apply_dropdown_list_style()
        self.lang_combo = Gtk.ComboBoxText()
        for code, _name in LANGUAGES:
            self.lang_combo.append(code, language_label(code))
        if self.initial_language not in dict(LANGUAGES):
            self.lang_combo.append(self.initial_language,
                                   language_label(self.initial_language))
        self.lang_combo.set_active_id(self.initial_language)
        ui_style.even_rows(self.lang_combo)
        lang_label.set_mnemonic_widget(self.lang_combo)
        self.lang_combo.connect("changed", lambda *_: self.refresh())
        # In a scrolled window: the wheel scrolls it, never changes the language.
        ui_style.forward_combo_scroll(self.lang_combo)
        lang_row.pack_start(self.lang_combo, False, False, 0)
        # Not the desktop's language: the one spoken into the microphone.
        speak_hint = Gtk.Label(xalign=0)
        speak_hint.set_markup('<span alpha="70%">' + tr('(the language you speak)') + '</span>')
        lang_row.pack_start(speak_hint, False, False, 0)
        return lang_row

    def languages(self):
        """The languages chosen, the one dictated in first, each once."""
        chosen = [self.lang_combo.get_active_id() or self.initial_language]
        for combo in self.more:
            code = combo.get_active_id()
            if code and code not in chosen:
                chosen.append(code)
        return tuple(chosen)

    def _use_gpu(self):
        return bool(self.gpu_check and self.gpu_check.get_active())

    def setup(self):
        """The setup the card shows for the languages, model and device chosen."""
        return rec.recommend(self.languages(), self.hardware,
                             model=self.chosen_model, use_gpu=self._use_gpu())

    def result(self):
        """What first run saves (first_run_setup._save_choice): 'model',
        'device', 'dictation_language' and 'auto_languages', the list
        auto-detect picks from, "" for one language. A desktop language the
        pickers don't offer can't go on the list, and a list without it would
        keep auto-detect from it: no list then, so it picks from them all."""
        setup, languages = self.setup(), self.languages()
        as_list = len(languages) > 1 and all(map(language_limit.offered_code, languages))
        return {'model': setup.model, 'device': setup.device,
                'dictation_language': languages[0],
                'auto_languages': language_limit.to_setting(languages) if as_list else ""}

    def _on_model_radio(self, radio, model):
        if radio.get_active() and not self._syncing:
            self.chosen_model = model
            self.refresh()

    def _on_options_toggled(self, opening):
        """Opening the options adds its choices below the bottom of the
        window. Scroll so they start near the top instead of leaving the user
        to find them."""
        fold = self.options_fold
        scrolled = fold.get_ancestor(Gtk.ScrolledWindow)
        if not opening or scrolled is None:
            return

        def scroll():
            # After the slide-down, so the choices have their size.
            target = fold.translate_coordinates(scrolled.get_child(), 0, 0)
            if target:
                adj = scrolled.get_vadjustment()
                adj.set_value(min(max(target[1] - 12, 0), adj.get_upper() - adj.get_page_size()))
            return False
        GLib.timeout_add(fold.revealer.get_transition_duration() + 60, scroll)

    def refresh(self):
        """Update the card and the greyed choices from engines/recommend.py."""
        setup, languages = self.setup(), self.languages()
        self.title.set_markup(f"<b>{GLib.markup_escape_text(setup.title)}</b>")
        self.explanation.set_text(setup.explanation)
        names = listed([language_name(code) for code in languages])
        self.for_languages.set_markup(
            tr("For {languages}.").format(languages=f"<b>{GLib.markup_escape_text(names)}</b>"))
        self.download.set_text(setup.download_text)
        self._syncing = True
        try:
            for state in rec.option_states(languages, self.hardware, use_gpu=self._use_gpu()):
                radio, text = self.model_radios[state.model], self.model_reasons[state.model]
                radio.set_sensitive(state.available)
                note = state.description if state.available else state.reason
                mark = " " + tr("(recommended)") if state.model == setup.model else ""
                text.set_markup(f"<b>{state.label}</b>{mark}, {state.size}\n"
                                f'<span>{GLib.markup_escape_text(note)}</span>')
                if state.model == setup.model:
                    radio.set_active(True)
        finally:
            self._syncing = False


def _name_remove(combo, remove):
    """A screen reader lists each row's Remove button: each names the
    language it takes away."""
    code = combo.get_active_id()
    remove.get_accessible().set_name(tr("Remove {language}").format(language=language_name(code))
                                     if code else tr("Remove this language"))


def _button(label, on_click):
    """A button that doesn't stretch to the card's width."""
    button = Gtk.Button(label=label)
    button.set_valign(Gtk.Align.CENTER)
    button.connect("clicked", on_click)
    return button
