"""Preferences, Dictation tab: the Speech model and Language cards.

One bold line says how dictation is set up, with the recommended setup a
click away; a fold holds the Model and Device dropdowns. The Language card
beside it holds the language rows (prefs/language.py), which the setup line
and the warnings follow. Picking a model or device that needs files first sets
them up: CUDA's download (which then switches to CUDA at once,
_cuda_downloaded), or Vulkan's download and speed check. The model itself
downloads on Apply or OK (download_selected_model), and a download that
never finishes is rolled back (rollback_download).
"""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from tuxtalk.engines import cuda_helper, recommend
from tuxtalk.ui import download_progress_dialog
from tuxtalk import languages
from tuxtalk.config import Settings
from tuxtalk.i18n import tr
from tuxtalk.settings_schema import VALID_MODELS
from tuxtalk.logger import setup_logger
from tuxtalk.ui.message_box import message_dialog, show_message
from tuxtalk.engines.parakeet_alphabets import PARAKEET_LANGUAGES
from tuxtalk.engines.parakeet_name import PARAKEET_MODEL, is_parakeet
from tuxtalk.prefs.graphics_card import GraphicsCardRow
from tuxtalk.prefs.language import CommandLanguageRow, LanguageRow, language_summary
from tuxtalk.prefs.tab import Tab, dropdown, fold, follow_choice, setting, tip_label
from tuxtalk.ui.style import WARNING_AMBER
from tuxtalk.engines.cuda_download import DOWNLOAD_SIZE_TEXT as CUDA_SIZE_TEXT
from tuxtalk.engines.model_download import MODEL_DISPLAY_SIZES
from tuxtalk.engines.whisper_vulkan import ENGINE_SIZE_TEXT

logger = setup_logger(__name__)

# What the Model dropdown says about each model; large-v3's depends on the
# computer (SpeechSection._large_v3_text).
MODEL_TEXT = {
    "tiny": tr("tiny — fastest, lowest accuracy"),
    "base": tr("base — fast, basic accuracy"),
    "small": tr("small — good balance, 99 languages"),
    "medium": tr("medium — better accuracy"),
    "large-v3": tr("large-v3 — best accuracy"),
    PARAKEET_MODEL: tr("Parakeet — recommended: most accurate, English + 24 European languages"),
}


def model_entry(full):
    """The Model dropdown's entry for *full*, a MODEL_TEXT or large-v3's words:
    shorter where *full* is too long for a list, and the line under the setting
    says the rest."""
    best = MODEL_TEXT["large-v3"]
    return {
        MODEL_TEXT[PARAKEET_MODEL]: tr("Parakeet — recommended"),
        tr("large-v3 — click to download required CUDA libraries"):
            tr("large-v3 — downloads CUDA"),
        tr("large-v3 — Whisper's best, on your graphics card (Vulkan)"): best,
        tr("large-v3 — needs CUDA, which the speech library installed here can't use"):
            tr("large-v3 — can't use CUDA"),
        tr("large-v3 — needs a graphics card (none found)"): tr("large-v3 — no graphics card"),
    }.get(full, full)


def model_setting_warning(model, device, language_mode, language, language_name="",
                          auto_languages=()):
    """What's wrong with this model/device/language combination, or "".

    Parakeet can't run on CUDA: with that device it quietly uses the processor
    while Preferences says "CUDA (GPU)". And it knows 25 languages, detects the
    one spoken and ignores the language setting, so choosing Japanese with it
    gets nothing useful; a list of languages only keeps it to their alphabets.
    """
    if not is_parakeet(model):
        return ""
    notes = []
    if device == "cuda":
        notes.append(tr("Parakeet can't use CUDA, so it runs on the processor. To use your "
                        "graphics card, set the Device to Vulkan (any GPU)."))
    if language_mode == "manual":
        beyond = language if language and language not in PARAKEET_LANGUAGES else None
    else:
        beyond = recommend.beyond_parakeet(auto_languages) if auto_languages else None
    if beyond:
        lang = (language_name or language) if beyond == language else \
            languages.language_name(beyond)
        notes.append(tr("Parakeet doesn't understand {language}. It knows English and 24 "
                        "European languages. For {language}, choose one of the Whisper models.")
                     .format(language=lang))
    elif language_mode == "auto" and auto_languages:
        notes.append(tr("Parakeet always picks the language by itself. With it, “Two or more "
                        "languages” only keeps it to these languages' alphabets: it holds back "
                        "Russian, Ukrainian and Bulgarian letters unless one of those is ticked, "
                        "and Greek unless Greek is. "
                        "The Whisper models keep to the languages themselves."))
    return "\n".join(notes)


def device_label(device, model, cuda_ready, entry=False):
    """What the Device dropdown calls *device* with *model* selected; *entry*,
    in the fewer words of its list.

    CUDA is listed on every NVIDIA computer, so until its files are
    downloaded the label says how big they are. Parakeet can't use CUDA and
    runs on the processor with it, and the label says that too instead of
    promising the graphics card.
    """
    if device == "vulkan":
        from tuxtalk.engines.whisper_vulkan import DEVICE_LABEL
        return DEVICE_LABEL
    if device != "cuda":
        return "CPU"
    if is_parakeet(model):
        if entry:
            return (tr("CUDA (Parakeet: processor)") if cuda_ready
                    else tr("CUDA ({size}, not Parakeet)").format(size=CUDA_SIZE_TEXT))
        return (tr("CUDA (Parakeet runs on the processor)") if cuda_ready
                else tr("CUDA ({size} download, Parakeet runs on the processor)").format(
                    size=CUDA_SIZE_TEXT))
    return (tr("CUDA (NVIDIA)") if cuda_ready
            else tr("CUDA (NVIDIA, {size} download)").format(size=CUDA_SIZE_TEXT))


def download_model(parent, model):
    """Download *model*'s files for the processor or CUDA, unless they're
    here already, and say so when they came: (here now, cancelled)."""
    from tuxtalk.engines.model_helper import download_model_files, is_model_cached_fast
    # A file check, no model loading: this runs on every Apply and OK. A
    # partial cache left by a cancelled download reports "not cached".
    if is_model_cached_fast(model):
        logger.info(f"Model {model} already cached")
        return True, False
    ok, cancelled = download_model_files(parent, model)
    if ok and not cancelled:
        show_message(parent, Gtk.MessageType.INFO, tr("Model Downloaded Successfully!"),
                     tr("The {model} model has been downloaded and is ready to use.").format(
                         model=recommend.model_title(model)))
    return ok, cancelled


def fetch_model(parent, model):
    """Download *model* (download_model); True once it's here. A failed
    download says so; a cancelled one stops quietly."""
    success, cancelled = download_model(parent, model)
    if not success and not cancelled:
        show_message(parent, Gtk.MessageType.ERROR, tr("Model download failed!"),
                     tr("Failed to download the speech model. "
                        "Please check your internet connection."))
    return success


def ask_whisper_model_for_cuda(parent):
    """Which Whisper model to use CUDA with, or None to keep Parakeet.

    Every Whisper model, named as the Model dropdown names it, with its
    download, so nobody downloads Small first only to want another one.
    Large-v3 is preselected: getting CUDA for an NVIDIA card is usually
    about the best accuracy.
    """
    box = message_dialog(transient_for=parent, modal=True,
                         message_type=Gtk.MessageType.QUESTION,
                         buttons=Gtk.ButtonsType.NONE, text=tr("CUDA is ready"))
    box.format_secondary_text(
        tr("CUDA speeds up the Whisper models. Parakeet can't use it, and it "
           "stays as fast as it is now.\n\nSwitch to a Whisper model on CUDA?"))
    radios, group = {}, None
    column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    column.set_margin_start(24)
    for model in (model for model in VALID_MODELS if not is_parakeet(model)):
        radio = Gtk.RadioButton.new_with_label_from_widget(
            group, f"{MODEL_TEXT[model]} ({MODEL_DISPLAY_SIZES[model]})")
        group = group or radio
        radios[model] = radio
        column.pack_start(radio, False, False, 0)
    radios["large-v3"].set_active(True)
    box.get_content_area().pack_start(column, False, False, 6)
    box.add_button(tr("Keep Parakeet"), Gtk.ResponseType.NO)
    box.add_button(tr("Switch"), Gtk.ResponseType.YES)
    box.set_default_response(Gtk.ResponseType.YES)
    box.show_all()
    answer = box.run()
    chosen = next(m for m, r in radios.items() if r.get_active())
    box.destroy()
    return chosen if answer == Gtk.ResponseType.YES else None


class SpeechSection(Tab):
    """The Speech model and Language cards of the Dictation tab: the setup
    line, the recommended setup, the Parakeet Ultra offer, and the model,
    device and language settings, with the downloads they need."""

    def __init__(self, win):
        super().__init__(win)
        # What the Model dropdown goes back to when a model's setup is refused.
        self._last_selected_model = self.config.get("model")
        # Set while the Model dropdown is changed by code, not by a pick.
        self._updating_model = False
        self._cuda_ready = False
        # The speed check just found the graphics chip slower (not saved yet).
        self._vulkan_slower_now = False

    def build(self, grid, language):
        """Fill the Speech model card *grid* and the *language* card."""
        row = self._build_status(grid, 0)
        # No summary: the bold line above already says how it's set.
        setup = fold(grid, row, tr("Change model or device"), tr("Hide model and device"),
                     tr("Model and device")).content
        # Which models run on which device: too many combinations to remember.
        compat_btn = Gtk.Button(label=tr("What works with what?"))
        compat_btn.set_halign(Gtk.Align.START)
        compat_btn.connect("clicked", self._show_compatibility)
        setup.attach(compat_btn, 0, 0, 2, 1)
        self._build_model_row(setup, 1)
        self._build_device_row(setup, 2)
        self.graphics_card = GraphicsCardRow(self.win)
        self.graphics_card.build(setup, 3, self._card_device())
        self.language = LanguageRow(self.win, self.selected_model, self.update_hint)
        row = self.language.build(language, 0)
        self.command_language = CommandLanguageRow(self.win)
        self.command_language.build(language, row)
        for combo in (self.model_combo, self.device_combo, self.language.combo):
            combo.connect("changed", lambda *_: self.update_hint())
        self.update_hint()

    def _build_status(self, grid, row):
        """The setup line, the recommended row, the Parakeet Ultra offer and
        the warning; returns the next free row."""
        # One line for the setup first run picked; the dropdowns behind it are
        # for the few who want something else.
        self.setup_summary = Gtk.Label(xalign=0)
        self.setup_summary.set_line_wrap(True)
        grid.attach(self.setup_summary, 0, row, 2, 1)

        # The setup first run recommends, one click away (Tray → Performance →
        # Recommended does the same), so trying other settings has an easy way back.
        rec_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.recommended_label = Gtk.Label(xalign=0)
        self.recommended_label.set_line_wrap(True)
        rec_row.pack_start(self.recommended_label, True, True, 0)
        self.use_recommended_btn = Gtk.Button(label=tr("Use Recommended"))
        self.use_recommended_btn.connect("clicked", self._on_use_recommended_clicked)
        # Shown or hidden by _update_recommended_row; the window's show_all()
        # would otherwise bring it back next to the tick.
        self.use_recommended_btn.set_no_show_all(True)
        self.use_recommended_btn.set_valign(Gtk.Align.CENTER)   # beside two lines, as beside one
        rec_row.pack_end(self.use_recommended_btn, False, False, 0)
        grid.attach(rec_row, 0, row + 1, 2, 1)

        # Parakeet Ultra for someone still on the original Parakeet: who said
        # Not Now to the tray's one-time offer, or came back to Parakeet later.
        # Hidden otherwise (_update_parakeet_row).
        update_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        update_label = Gtk.Label(label=tr("A more accurate Parakeet is available."), xalign=0)
        update_label.show()
        update_row.pack_start(update_label, True, True, 0)
        self.parakeet_update_btn = Gtk.Button()
        self.parakeet_update_btn.connect("clicked", self._on_update_parakeet_clicked)
        self.parakeet_update_btn.show()
        update_row.pack_end(self.parakeet_update_btn, False, False, 0)
        update_row.set_no_show_all(True)
        self.parakeet_update_row = update_row
        grid.attach(update_row, 0, row + 2, 2, 1)

        # A warning for model/device/language combinations that don't do what
        # they say: Parakeet with CUDA runs on the processor, and Parakeet
        # ignores a language it doesn't know. Outside the fold, so a closed
        # fold can't hide it. Hidden while there's nothing to say.
        self.warning = Gtk.Label(xalign=0)
        self.warning.set_line_wrap(True)
        self.warning.set_max_width_chars(60)
        self.warning.set_no_show_all(True)
        grid.attach(self.warning, 0, row + 3, 2, 1)
        return row + 4

    def _build_model_row(self, setup, row):
        """The Model label and dropdown at *row* of the fold."""
        label = tip_label(
            tr("Model"),
            tr("Speech model - choose based on your needs:\n\n"
               "• Parakeet (668 MB): recommended. The most accurate for English\n"
               "  and 24 European languages, and fast even on the processor.\n"
               "  On a graphics card, set Device to Vulkan.\n\n"
               "Whisper models, for the other 75 or so languages:\n"
               "• tiny (78 MB): Fastest, basic accuracy - quick notes\n"
               "• base (148 MB): Fast, good accuracy - casual use\n"
               "• small (486 MB): Balanced - a good start on the processor\n"
               "• medium (1.5 GB): Slower, very accurate - professional use\n"
               "• large-v3 (3.1 GB): Whisper's best - needs a graphics card\n"
               "  (Sizes are for the processor; the Vulkan copies are about half.)\n"
               "  ⚠️ Takes 30-60 seconds to load initially\n\n"
               "Larger Whisper models provide:\n"
               "• Better word recognition (technical terms, proper nouns)\n"
               "• Improved punctuation and context awareness\n"
               "• Better handling of accents and background noise")
        )
        # Rows: [model id, what the dropdown says].
        self.model_store = Gtk.ListStore(str, str)
        for model in VALID_MODELS:
            self.model_store.append([model, model_entry(self._model_full(model))])
        combo = self.model_combo = Gtk.ComboBox.new_with_model(self.model_store)
        # Column 0 holds the model id: without this, set_active_id() is a
        # silent no-op (plain ComboBox has no id column by default).
        combo.set_id_column(0)
        dropdown(combo)
        renderer = Gtk.CellRendererText()
        combo.pack_start(renderer, True)
        combo.add_attribute(renderer, "text", 1)
        label.set_mnemonic_widget(combo)
        if not combo.set_active_id(self.config.get("model", Settings.model)):
            combo.set_active_id(Settings.model)
        combo.connect("changed", self._on_model_changed)
        setting(setup, row, label, "", combo)
        follow_choice(combo, label, self._model_line)

    def _large_v3_text(self):
        """What large-v3 takes to run on this computer, in full."""
        if self.win.cuda_ready():
            return MODEL_TEXT["large-v3"]
        if self.win.cuda_offered():
            # Selectable: picking it offers CUDA's download.
            return tr("large-v3 — click to download required CUDA libraries")
        if self.win.vulkan_offered():
            return tr("large-v3 — Whisper's best, on your graphics card (Vulkan)")
        if self.win.has_nvidia():
            # NVIDIA without CUDA offered: the speech library lacks it.
            return tr("large-v3 — needs CUDA, which the speech library installed here can't use")
        return tr("large-v3 — needs a graphics card (none found)")

    def _model_full(self, model):
        """What *model* is and takes, in full."""
        return self._large_v3_text() if model == "large-v3" else MODEL_TEXT.get(model, "")

    def _model_line(self, model):
        """What the line under Model says about *model*: nothing its entry
        already says."""
        full = self._model_full(model)
        return "" if full == model_entry(full) else full

    def _relabel_large_v3(self):
        """CUDA is here now: large-v3 no longer needs its download note."""
        for row in self.model_store:
            if row[0] == "large-v3":
                row[1] = MODEL_TEXT["large-v3"]

    def _build_device_row(self, setup, row):
        """The Device label and dropdown at *row* of the fold."""
        label = Gtk.Label(label=tr("Device:"), xalign=0)
        self.device_combo = dropdown(Gtk.ComboBoxText())
        label.set_mnemonic_widget(self.device_combo)
        self._fill_device_options()
        # What _on_device_changed falls back to when a setup is refused.
        self._device_before = self.config.get("device", "cpu")
        self.device_combo.connect("changed", self._on_device_changed)
        setting(setup, row, label, "", self.device_combo)
        follow_choice(self.device_combo, label, self._device_line)

    def _device_line(self, device):
        """The CUDA entry in full, where the list's says less."""
        if device != "cuda":
            return ""
        model = self.selected_model()
        full = device_label("cuda", model, self._cuda_ready)
        return "" if full == device_label("cuda", model, self._cuda_ready, entry=True) else full

    def _card_device(self):
        """The device the Graphics card row lists cards for: the one the
        Device dropdown shows, but none for Parakeet on CUDA, which runs on
        the processor."""
        device = self.device_combo.get_active_id()
        if device == "cuda" and is_parakeet(self.selected_model()):
            return "cpu"
        return device

    def _picked_card(self):
        """The Graphics card setting as this window has it."""
        from tuxtalk.engines.graphics_cards import AUTOMATIC
        return self.config.get("graphics_card", AUTOMATIC)

    def selected_model(self):
        """The model the Model dropdown shows."""
        return self.model_combo.get_active_id() or ""

    def update_hint(self):
        """The setup line, the recommended row and the warning, for what the
        dropdowns show now."""
        # Rebuilding the Language entries fires its "changed", which lands
        # here again before the rebuild is done: the call that started it
        # finishes the job. Without this, a rebuild looped until Preferences
        # crashed.
        if self.language.filling:
            return
        model = self.selected_model()
        self._relabel_cuda_option(model)
        self.graphics_card.follow_device(self._card_device())
        self.language.show_list_button()
        self._update_recommended_row(model)
        from tuxtalk.engines import language_limit
        code = self.config.get("language", "")
        message = model_setting_warning(
            model, self.device_combo.get_active_id() or "",
            self.config.get("language_mode", "auto"), code, languages.language_name(code),
            language_limit.parse(self.config.get("auto_languages", "")))
        if message:
            # Amber and bold, so it can't be missed.
            self.warning.set_markup(f'<span color="{WARNING_AMBER}" weight="bold">⚠️ '
                                    f'{GLib.markup_escape_text(message)}</span>')
            self.warning.show()
        else:
            self.warning.hide()

    # --- Recommended setup and "What works with what?" (engines/recommend.py) ---------

    def _recommendation(self):
        """(hardware, the setup engines/recommend.py picks) for the languages chosen
        in this window right now, not only the saved ones."""
        from tuxtalk.engines import language_limit
        shown = self._shown_language()
        hw = recommend.detect_hardware(shown)
        return hw, recommend.recommend(language_limit.dictated(shown), hw)

    def _recommendation_or_say(self):
        """_recommendation(), or None once it's said that the look at the
        hardware failed (an lspci that timed out): a click that did nothing
        left its reason in stderr only."""
        try:
            return self._recommendation()
        except Exception as e:
            logger.warning(f"Could not work out the recommended setup: {e}")
            show_message(self.window, Gtk.MessageType.ERROR,
                         tr("Couldn't look at this computer's hardware"),
                         tr("TuxTalk couldn't check the graphics card just now. Try again in a "
                            "moment."))
            return None

    def _shown_language(self):
        """The language settings as this window shows them, for engines/recommend.py."""
        from types import SimpleNamespace
        return SimpleNamespace(language_mode=self.config.get("language_mode", "auto"),
                               language=self.config.get("language", ""),
                               auto_languages=self.config.get("auto_languages", ""),
                               dictation_language=self.config.get("dictation_language", ""),
                               vulkan_slower=(self.config.get("vulkan_slower", False)
                                              or self._vulkan_slower_now))

    def _update_recommended_row(self, model):
        """The setup line, and 'Recommended for this computer: …  [Use
        Recommended]', or a tick once the dropdowns already show it. A
        recommendation that can't be worked out hides that row this time
        only; the setup line follows the dropdowns either way."""
        label = self.recommended_label
        try:
            hw, rec = self._recommendation()
        except Exception as e:
            logger.warning(f"Could not work out the recommended setup: {e}")
            hw = rec = None
        device = self.device_combo.get_active_id()
        self.setup_summary.set_markup("<b>{}</b> · {}".format(
            GLib.markup_escape_text(recommend.setup_title(model, device or "cpu", hw)),
            GLib.markup_escape_text(language_summary(self.config))))
        self._update_parakeet_row(model)
        row = label.get_parent()
        row.set_no_show_all(rec is None)
        if rec is None:
            row.hide()
            return
        # show_all: after a first look that failed before the window's own
        # show_all(), the label inside was never shown either.
        row.show_all()
        if model == rec.model and device == rec.device:
            label.set_markup('<span color="#6db896">✓ ' + tr(
                "You're on the recommended setup ({setup})").format(
                    setup=GLib.markup_escape_text(rec.title)) + '</span>')
            self.use_recommended_btn.hide()
        else:
            label.set_markup('<span color="#888888">' + tr("Recommended for this computer:")
                             + '</span> ' + GLib.markup_escape_text(rec.title))
            self.use_recommended_btn.show()

    def _parakeet_update_device(self, model):
        """Where the setup shown here would still run the original Parakeet
        (model_helper.parakeet_update_needed), or None."""
        from types import SimpleNamespace
        from tuxtalk.engines.model_helper import parakeet_update_needed
        return parakeet_update_needed(SimpleNamespace(
            model=model, device=self.device_combo.get_active_id() or "cpu"))

    def _update_parakeet_row(self, model):
        """Offer Parakeet Ultra while the setup shown would run the original."""
        device = self._parakeet_update_device(model)
        if device is None:
            self.parakeet_update_row.hide()
            return
        from tuxtalk.engines.model_helper import parakeet_update_size
        self.parakeet_update_btn.set_label(tr("Update Parakeet ({size})").format(
            size=parakeet_update_size(device)))
        self.parakeet_update_row.show()

    def _on_update_parakeet_clicked(self, _button):
        """Download Parakeet Ultra, then restart dictation onto it."""
        from tuxtalk.engines.model_helper import download_parakeet_update
        model = self.model_combo.get_active_id()
        device = self._parakeet_update_device(model)
        if device is None:
            return
        with self.win.busy():       # as CUDA's download (_download_cuda_and_large_v3)
            updated = download_parakeet_update(device, self.window)
        if updated is None:
            show_message(self.window, Gtk.MessageType.ERROR, tr("The download did not finish"),
                         tr("Check your internet connection and try again."))
        self._update_parakeet_row(model)
        if updated:
            self.win.restart_service()

    def _on_use_recommended_clicked(self, _button):
        """Set the dropdowns to the recommended setup, as Tray → Performance →
        Recommended does: on Vulkan, its download and speed check first, and
        the processor version if the graphics chip turns out slower. OK or
        Apply puts it in effect, like any other choice."""
        from tuxtalk.engines import language_limit
        from tuxtalk.engines.vulkan_setup_dialogs import ensure_files, run_speed_check
        looked = self._recommendation_or_say()
        if looked is None:
            return
        _hw, recommended = looked
        model, device = recommended.model, recommended.device
        if device == "vulkan":
            with self.win.busy():           # as CUDA's download
                if not ensure_files(self.window, model, confirm=True):
                    return                  # cancelled: nothing changes
                self._vulkan_files_ready()
                faster = run_speed_check(self.window, model, self._picked_card())
            if not faster:
                # A processor that won was saved by the speed check itself;
                # the row's recommendation needs it too, or it keeps offering
                # the graphics card. A check stopped or failed measured nothing.
                self._vulkan_slower_now = faster is False
                device = "cpu"
                model = recommend.recommend(language_limit.dictated(self._shown_language()),
                                            recommend.Hardware(None), model=model).model
        self.set_choice("model", model)
        self.set_choice("device", device)
        self.update_hint()

    def _show_compatibility(self, _button):
        """Which models run on the processor, Vulkan and CUDA, and which of
        those apply to this computer. Explains only; changes nothing."""
        looked = self._recommendation_or_say()
        if looked is None:
            return
        hw, _recommended = looked
        slower = self._shown_language().vulkan_slower
        dialog = Gtk.Dialog(title=tr("What works with what"), transient_for=self.window, modal=True)
        dialog.add_button(tr("Close"), Gtk.ResponseType.CLOSE)
        box = dialog.get_content_area()
        for side in ("start", "end", "top", "bottom"):
            getattr(box, f"set_margin_{side}")(16)
        box.set_spacing(10)

        grid = Gtk.Grid(column_spacing=24, row_spacing=8)
        heads = ("", tr("Processor (CPU)"), tr("Vulkan (any GPU)"), tr("CUDA (NVIDIA)"))
        for col, head in enumerate(heads):
            label = Gtk.Label(xalign=0)
            label.set_markup(f"<b>{head}</b>")
            grid.attach(label, col, 0, 1, 1)
        for row, (name, _models, *cells) in enumerate(recommend.COMPATIBILITY, start=1):
            grid.attach(Gtk.Label(label=name, xalign=0), 0, row, 1, 1)
            for col, (works, note) in enumerate(cells, start=1):
                mark, colour = ("✓", "#6db896") if works else ("✗", WARNING_AMBER)
                text = f"{mark} {note}".strip()
                cell = Gtk.Label(xalign=0)
                cell.set_markup(f'<span color="{colour}">{GLib.markup_escape_text(text)}</span>')
                grid.attach(cell, col, row, 1, 1)
        box.pack_start(grid, False, False, 0)

        for text in (*recommend.COMPATIBILITY_NOTES, recommend.this_computer(hw, slower)):
            note = Gtk.Label(label=text, xalign=0)
            note.set_line_wrap(True)
            note.set_max_width_chars(70)
            box.pack_start(note, False, False, 0)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    # --- The Model dropdown -----------------------------------------------------

    def _on_model_changed(self, combo):
        """A model picked. On Vulkan, any model it runs is simply chosen.
        Elsewhere large-v3 needs CUDA's files (_set_up_large_v3) and a word
        about its 3 GB download first."""
        if self._updating_model:
            return
        # Several choices below open dialogs; close the list first so it isn't
        # left drawn on top of them.
        combo.popdown()
        model = combo.get_active_id()
        if model is None:
            return
        # On Vulkan, whisper.cpp runs every Whisper model, large-v3 included,
        # without NVIDIA's CUDA files, and its own model file is fetched on
        # Apply (download_selected_model).
        if self.config.get("device") == "vulkan":
            from tuxtalk.engines import whisper_vulkan
            if whisper_vulkan.supports_model(model):
                self._choose_model(model)
                return
        if model == "large-v3":
            if not self.win.cuda_ready():
                self.set_choice("model", self._last_selected_model)
                self._set_up_large_v3()
                return
            if not self._confirm_large_v3_download():
                self.set_choice("model", self._last_selected_model)
                return
        self._choose_model(model)

    def _choose_model(self, model):
        """*model* picked and kept: OK or Apply puts it in effect."""
        self._last_selected_model = model
        self.update_config("model", model)

    def _confirm_large_v3_download(self):
        """Whether to go on with large-v3, which isn't downloaded yet and is
        slow to load; True at once when it's already here (a file check, no
        model loading on the main thread)."""
        from tuxtalk.engines.model_helper import is_model_cached_fast
        if is_model_cached_fast("large-v3"):
            return True
        return show_message(
            self.window, Gtk.MessageType.WARNING, tr("Large Model Selected"),
            tr("The large-v3 model is approximately 3 GB in size.\n\n"
               "⏱️  First-time load: 30-60 seconds\n"
               "⏱️  Subsequent loads: 10-20 seconds\n\n"
               "The application will not respond to your dictation hotkey "
               "until the model has fully loaded.\n\n"
               "Click OK here to confirm, then click Apply or OK in Preferences "
               "to start the download.\n\n"
               "Do you want to proceed with this model?"),
            buttons=Gtk.ButtonsType.OK_CANCEL) == Gtk.ResponseType.OK

    def _set_up_large_v3(self):
        """large-v3 picked without CUDA ready: on NVIDIA, Vulkan or CUDA;
        on other graphics, or NVIDIA with a speech library built without
        CUDA, Vulkan; with no graphics card, why not. The Model dropdown
        already shows the model before, and only a finished setup selects
        large-v3."""
        if self.win.cuda_offered():
            self._large_v3_on_nvidia()
        elif self.win.vulkan_offered():
            if show_message(
                    self.window, Gtk.MessageType.QUESTION,
                    tr("Large-v3 needs your graphics card"),
                    tr("Large-v3 can run on your graphics card through Vulkan. That's a "
                       "one-time download of a {size} graphics engine and Large-v3 in its "
                       "format (1 GB), then a quick check that your graphics chip is really "
                       "faster than your processor.").format(size=ENGINE_SIZE_TEXT),
                    buttons=Gtk.ButtonsType.OK_CANCEL) == Gtk.ResponseType.OK:
                self._switch_to_vulkan_for_model("large-v3", confirm=False)
        else:
            show_message(
                self.window, Gtk.MessageType.WARNING, tr("Graphics Card Required"),
                tr("The 'large-v3' model needs a graphics card to run at a usable speed.\n\n"
                   "TuxTalk didn't find one it can use on this computer."),
                keep_above=True)

    def _large_v3_on_nvidia(self):
        """Two ways to run large-v3 on an NVIDIA card: Vulkan (light, about
        the same speed measured on an RTX 4070 Super) or CUDA (TuxTalk's
        long-standing NVIDIA setup). Without Vulkan, CUDA is asked about
        before its download."""
        from tuxtalk.engines.vulkan_setup_dialogs import FULL, LIGHT, choose_light_or_full
        if self.win.vulkan_offered():
            choice = choose_light_or_full(self.window, "large-v3")
        else:
            choice = FULL if show_message(
                self.window, Gtk.MessageType.QUESTION, tr("Downloads Required"),
                tr("The 'large-v3' model needs two downloads:\n\n"
                   "  • CUDA GPU Libraries   (~{size})\n"
                   "  • Large-v3 AI Model    (~3GB)\n\n"
                   "Both are one-time downloads.\n\n"
                   "Would you like to download both now?").format(size=CUDA_SIZE_TEXT),
                buttons=Gtk.ButtonsType.YES_NO) == Gtk.ResponseType.YES else None
        if choice == LIGHT:
            self._switch_to_vulkan_for_model("large-v3")
        elif choice == FULL:
            self._download_cuda_and_large_v3()

    def _download_cuda_and_large_v3(self):
        """CUDA's files and large-v3 in one window. With both there, TuxTalk
        switches to them; with only CUDA's, nothing switches."""
        from tuxtalk.ui.download_progress_dialog import (CUDA_TASK, model_task,
                                                         show_unified_download_dialog, succeeded)
        # Busy, so an uninstall's close can't close the window under the
        # download, and its end doesn't save and restart after that.
        with self.win.busy():
            results = show_unified_download_dialog(cuda=True, model="large-v3",
                                                   parent=self.window)
            if succeeded(results, CUDA_TASK):
                self._cuda_downloaded(
                    "large-v3" if succeeded(results, model_task("large-v3")) else None)

    # --- The Device dropdown ----------------------------------------------------

    def _fill_device_options(self):
        """Fill the Device dropdown, its "changed" reactions live: for the
        build, before they're connected; afterwards _refill_device_options.

        CUDA is listed on every NVIDIA computer, like Vulkan, not only once
        its files are downloaded: people looking for their graphics card look
        here. Picking it before the download offers the download
        (_on_device_changed). Not where the speech library was built without
        CUDA (a distro's own build), which no download fixes.
        """
        combo = self.device_combo
        combo.remove_all()
        combo.append("cpu", "CPU")
        tooltip = tr("Processing device for AI transcription:\n"
                     "• CPU: works on all computers, slower")

        self._cuda_ready = self.win.cuda_ready()
        if self.win.cuda_offered():
            combo.append("cuda", device_label("cuda", self.config.get("model"), self._cuda_ready,
                                              entry=True))
            tooltip += "\n" + tr("• CUDA (NVIDIA): much faster for the Whisper models, a "
                                 "one-time {size} download. Parakeet can't use it").format(
                                     size=CUDA_SIZE_TEXT)
        # Set to CUDA without its files, or with a speech library built
        # without it, the service runs on the processor, so the dropdown
        # shows CPU rather than claim CUDA. Only the display changes: a saved
        # "cuda" stays on disk unless the user picks another device, so an
        # unrelated OK can't drop the choice while CUDA's files are missing
        # for a while.
        if self.config["device"] == "cuda" and not self._cuda_ready:
            self.win.show_without_saving("device", "cpu")

        # Any graphics card through Vulkan (engines/whisper_vulkan.py): the only GPU
        # option on AMD / Intel, and the light one on NVIDIA. Offered when a
        # graphics chip is present, and kept if it is already the setting.
        if self.win.vulkan_offered() or self.config["device"] == "vulkan":
            from tuxtalk.engines.whisper_vulkan import DEVICE_LABEL
            combo.append("vulkan", DEVICE_LABEL)
            tooltip += "\n" + tr("• Vulkan (any GPU): AMD, Intel or NVIDIA. On NVIDIA about "
                                 "as fast as CUDA for a {size} download (one-time, with a "
                                 "speed check). Also runs Parakeet on the graphics chip").format(
                                     size=ENGINE_SIZE_TEXT)

        combo.set_active_id(self.config["device"])
        combo.set_tooltip_text(tooltip)

    def _refill_device_options(self):
        """Rebuild the Device dropdown on the device chosen, without its own
        reactions (a rebuild is no pick)."""
        self.device_combo.handler_block_by_func(self._on_device_changed)
        try:
            self._fill_device_options()
        finally:
            self.device_combo.handler_unblock_by_func(self._on_device_changed)
        self._device_before = self.config["device"]

    def _relabel_cuda_option(self, model):
        """Retell the CUDA entry for *model*: with Parakeet it runs on the
        processor. A new label on the selected entry fires "changed", which
        brings this back here: writing only a label that differs ends that
        (it looped until Preferences crashed)."""
        combo = self.device_combo
        label = device_label("cuda", model, self._cuda_ready, entry=True)
        # Nor may the new label read as picking CUDA: with Parakeet that asks
        # which Whisper model to use on CUDA, unasked.
        combo.handler_block_by_func(self._on_device_changed)
        try:
            for row in combo.get_model():
                if row[1] == "cuda" and row[0] != label:   # ComboBoxText rows are (text, id)
                    row[0] = label
        finally:
            combo.handler_unblock_by_func(self._on_device_changed)

    def _on_device_changed(self, combo):
        """Switching to Vulkan downloads what it needs and checks it is
        actually faster than the processor before keeping it. CUDA without
        its files offers the download, and CUDA with Parakeet asks for a
        Whisper model. Any other device is simply chosen."""
        device = combo.get_active_id()
        if device is None:
            return
        if device == "cuda" and not self._cuda_ready:
            then = self._finish_switch_to_cuda
        elif device == "cuda" and is_parakeet(self.config.get("model")):
            then = self._finish_cuda_for_parakeet
        elif device == "vulkan" and self._device_before != "vulkan":
            then = self._finish_switch_to_vulkan
        else:
            self.update_config("device", device)
            self._device_before = device
            return
        # These show dialogs: run them once the dropdown has closed, or its
        # list stays drawn on top of them.
        combo.popdown()
        GLib.idle_add(then)

    def _finish_switch_to_vulkan(self):
        """Keep Vulkan if its setup succeeds, otherwise put the dropdown back."""
        if self._setup_vulkan(self.config.get("model")):
            self.update_config("device", "vulkan")
            self._device_before = "vulkan"
        else:
            self.set_choice("device", self._device_before)
        return False        # run once

    def _finish_switch_to_cuda(self):
        """CUDA picked before its files are downloaded. The dropdown goes back
        to the device in use first: if the download is refused or fails, or
        Parakeet is kept, nothing changed. Once downloaded,
        _cuda_downloaded() selects CUDA itself."""
        self.set_choice("device", self._device_before)
        self._download_cuda()
        return False        # run once

    def _finish_cuda_for_parakeet(self):
        """CUDA picked, already downloaded, with Parakeet selected. Choosing
        a Whisper model selects it and CUDA. Unlike after CUDA's download
        (_cuda_downloaded), nothing was done yet, so it's a choice like any
        other: OK or Apply puts it in effect and downloads the model, Cancel
        drops it. Keep Parakeet puts the dropdown back: under "CUDA" it
        would only run on the processor."""
        self.set_choice("device", self._device_before)
        model = ask_whisper_model_for_cuda(self.window)
        if model is not None:
            self._select_on_cuda(model)
        return False        # run once

    def _setup_vulkan(self, model, confirm=True):
        """Download and speed-check Vulkan for *model* (vulkan_setup_dialogs).
        True if TuxTalk should use the graphics chip."""
        from tuxtalk.engines.vulkan_setup_dialogs import set_up
        with self.win.busy():           # as CUDA's download
            ready = set_up(self.window, model, confirm=confirm, card=self._picked_card())
        if ready:
            self._vulkan_files_ready()
        return ready

    def _vulkan_files_ready(self):
        """Vulkan's engine was just set up: it may be new, and it's what lists
        Vulkan's cards, so the Graphics card row asks again."""
        self.graphics_card.forget("vulkan")
        self.graphics_card.follow_device(self._card_device())

    def _switch_to_vulkan_for_model(self, model, confirm=True):
        """Set up Vulkan for *model* (download plus speed check). If it's kept,
        select both the model and the Vulkan device; otherwise change nothing."""
        if not self._setup_vulkan(model, confirm=confirm):
            return
        self.set_choice("model", model)
        self.set_choice("device", "vulkan")

    def _download_cuda(self):
        """Ask, then download CUDA's files with a progress bar; once they're
        here, _cuda_downloaded() switches the selected model to CUDA."""
        cuda_path = cuda_helper.get_appdir_cuda_path()
        if show_message(
                self.window, Gtk.MessageType.QUESTION, tr("Download CUDA Libraries?"),
                tr("CUDA runs the Whisper models on your NVIDIA graphics card. It needs "
                   "about {size} of NVIDIA's files, a one-time download.\n\n"
                   "The files will be stored in {path} and may take several minutes "
                   "to download.\n\nContinue with download?").format(
                       size=CUDA_SIZE_TEXT, path=cuda_path),
                buttons=Gtk.ButtonsType.YES_NO) != Gtk.ResponseType.YES:
            return

        with self.win.busy():           # as in _download_cuda_and_large_v3
            download_progress_dialog.show_cuda_download_dialog(
                parent=self.window,
                on_success_callback=lambda: self._cuda_downloaded(self.config.get("model")))

    def _cuda_downloaded(self, model):
        """CUDA's files are here: the dropdowns stop naming their download,
        and TuxTalk switches to *model* on CUDA. *model* None: nothing to
        switch to (large-v3's own download didn't finish).

        Both ways to CUDA's download, the Device dropdown and large-v3 in the
        Model dropdown, end here, and the switch is saved and put in force
        at once: the download, minutes long, was the user's yes, and Cancel
        can't take it back. Only the model and device are saved
        (PreferencesWindow.save_now), and dictation restarts for them; the
        window's other changes stay the user's to Apply or Cancel. Parakeet
        can't use CUDA, and switching its device would move it from the
        graphics card to the processor, so its user picks a Whisper model
        first (Keep Parakeet switches nothing), downloaded here if it isn't
        yet: dictation can't restart onto a model that isn't there.
        """
        self.win.refresh_gpu_status()
        self._relabel_large_v3()
        self._refill_device_options()
        if model is not None and is_parakeet(model):
            model = ask_whisper_model_for_cuda(self.window)
        if model is None or not fetch_model(self.window, model):
            return
        self._select_on_cuda(model)
        if self.win.save_now({"model": model, "device": "cuda"}):
            self.win.put_in_force({"model", "device"})
        else:
            show_message(self.window, Gtk.MessageType.ERROR, tr("Couldn't switch to CUDA"),
                         tr("CUDA is downloaded, but the setting couldn't be saved. "
                            "Click Apply to try again."))

    def _select_on_cuda(self, model):
        """Show *model* on CUDA in the dropdowns, chosen."""
        self.set_choice("model", model)
        self.set_choice("device", "cuda")

    def set_choice(self, key, value):
        """Set the model or device and its dropdown without the dropdown's
        own reactions (model-picked dialogs, Vulkan's setup download)."""
        self.config[key] = value
        if key == "model":
            self._updating_model = True
            try:
                self.model_combo.set_active_id(value)
            finally:
                self._updating_model = False
            self._last_selected_model = value
        elif key == "device":
            # What _on_device_changed falls back to when a setup is refused.
            self._device_before = value
            self.device_combo.handler_block_by_func(self._on_device_changed)
            try:
                self.device_combo.set_active_id(value)
            finally:
                self.device_combo.handler_unblock_by_func(self._on_device_changed)

    def show_saved(self):
        """Select what was just saved where the dropdowns show something else:
        the tray may have switched the model or device while this window was
        open, and the save kept its choice."""
        if self.selected_model() != self.config.get("model"):
            self.set_choice("model", self.config.get("model"))
        if self.device_combo.get_active_id() != self.config.get("device"):
            # Rebuilt rather than selected: the entry may not be listed yet,
            # and CUDA without its files is shown as CPU.
            self._refill_device_options()
        self.language.show_saved()
        self.command_language.show_saved()
        self.update_hint()

    # --- Apply and OK -----------------------------------------------------------

    def download_selected_model(self):
        """Download the model chosen, for the device chosen, if it isn't here
        yet. True once it is (or nothing was needed). A failed download says
        so; a cancelled one stops quietly."""
        # The model that was saved (the merged config): if the tray switched
        # models while this window was open, the dropdown may be stale.
        model = self.config.get("model")
        if not model:
            return True
        with self.win.busy():           # as CUDA's download
            if self.config.get("device") == "vulkan":
                from tuxtalk.engines import whisper_vulkan
                if whisper_vulkan.supports_model(model):
                    # Here already: the card list stays, as asking for it again
                    # starts the engine (and wakes every graphics card).
                    if whisper_vulkan.is_installed(model):
                        return True
                    from tuxtalk.engines.vulkan_setup_dialogs import ensure_files
                    ready = ensure_files(self.window, model, False)
                    if ready:
                        self._vulkan_files_ready()
                    return ready
            return fetch_model(self.window, model)

    def rollback_download(self, previous):
        """Undo a model or device change whose download never completed.

        The config is saved *before* the download because the downloader reads
        the model and device out of the merged config. Left alone, a cancelled
        or failed download leaves config.toml naming a setup the service was
        never given, and these keys are excluded from the live-settings
        reload, so nothing corrects it.

        The second write also repairs the baseline. save_config() resets
        _config_at_open to whatever it just wrote, so without this a retry
        finds no change and skips the restart that would load the new setup.

        Only these keys are undone; the user's other edits saved fine and
        stay. The dropdowns go back too, quietly: no model-picked dialogs, and
        no device setup (Vulkan's starts a download). Returns the keys now
        saved as *previous* has them: none when that write failed.
        """
        undo = {k: v for k, v in previous.items()
                if v is not None and self.config.get(k) != v}
        for key, value in undo.items():
            self.set_choice(key, value)
        if undo and not self.win.save_config():
            return set()
        return {k for k, v in previous.items() if v is not None}
