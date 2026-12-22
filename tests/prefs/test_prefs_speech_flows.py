"""Preferences → Dictation → Speech Recognition: what picking a model or a
device does when it needs something set up first, and what the dropdowns
show afterwards. Every question and download is answered by a stand-in, so
no real dialog opens and nothing is downloaded."""
from contextlib import nullcontext

import pytest

from gi.repository import Gtk

from tuxtalk import config
from tuxtalk.engines import model_helper, recommend, vulkan_setup_dialogs
from tuxtalk.prefs import prefs, speech as prefs_speech


@pytest.fixture
def speech(prefs_window, monkeypatch):
    """The Speech section of a Preferences window on a computer with
    *card* ("nvidia", "amd" or None), CUDA's files missing, on the processor
    with Small. Returns (build, what the stand-ins were asked)."""
    asked = []

    def build(card, **settings):
        monkeypatch.setattr(prefs.PreferencesWindow, "nvidia_gpu",
                            lambda self: "NVIDIA RTX" if card == "nvidia" else False)
        monkeypatch.setattr(prefs.PreferencesWindow, "cuda_files_present", lambda self: False)
        monkeypatch.setattr(prefs.PreferencesWindow, "vulkan_offered",
                            lambda self: card is not None)
        # What the recommendation sees, rather than this computer's own card.
        names = {"nvidia": "NVIDIA RTX", "amd": "AMD graphics"}

        def hardware(cfg=None):
            slower = cfg is not None and getattr(cfg, "vulkan_slower", False)
            return recommend.Hardware(None if slower else names.get(card),
                                      card == "nvidia")
        monkeypatch.setattr(recommend, "detect_hardware", hardware)
        window = prefs_window(**{"model": "small", "device": "cpu", **settings})
        return window.dictation_tab.speech

    def answer(response):
        """show_message answers *response* and records each title."""
        monkeypatch.setattr(prefs_speech, "show_message",
                            lambda parent, kind, title, text="", buttons=None, keep_above=False:
                            asked.append(title) or response)

    build.answer = answer
    build.asked = asked
    return build


def _shown(section):
    return section.model_combo.get_active_id(), section.config["model"], section.config["device"]


def test_large_v3_on_nvidia_through_vulkan_picks_both(speech, monkeypatch):
    section = speech("nvidia")
    monkeypatch.setattr(vulkan_setup_dialogs, "choose_light_or_full",
                        lambda parent, model: vulkan_setup_dialogs.LIGHT)
    monkeypatch.setattr(vulkan_setup_dialogs, "set_up",
                        lambda parent, model, confirm, card=None: True)
    section.model_combo.set_active_id("large-v3")
    assert _shown(section) == ("large-v3", "large-v3", "vulkan")


@pytest.mark.parametrize("response, kept", [(Gtk.ResponseType.OK, True),
                                            (Gtk.ResponseType.CANCEL, False)])
def test_large_v3_on_amd_asks_about_vulkan(speech, monkeypatch, response, kept):
    section = speech("amd")
    speech.answer(response)
    setups = []
    monkeypatch.setattr(vulkan_setup_dialogs, "set_up",
                        lambda parent, model, confirm, card=None: setups.append(confirm) or True)
    section.model_combo.set_active_id("large-v3")
    assert speech.asked == ["Large-v3 needs your graphics card"]
    if kept:
        assert setups == [False]        # already asked: no second question
        assert _shown(section) == ("large-v3", "large-v3", "vulkan")
    else:
        assert setups == []
        assert _shown(section) == ("small", "small", "cpu")


def test_large_v3_without_a_graphics_card_says_why_and_changes_nothing(speech):
    section = speech(None)
    speech.answer(Gtk.ResponseType.OK)
    section.model_combo.set_active_id("large-v3")
    assert speech.asked == ["Graphics Card Required"]
    assert _shown(section) == ("small", "small", "cpu")


@pytest.mark.parametrize("response, kept", [(Gtk.ResponseType.OK, True),
                                            (Gtk.ResponseType.CANCEL, False),
                                            (Gtk.ResponseType.DELETE_EVENT, False)])
def test_large_v3_not_downloaded_yet_is_confirmed_first(speech, monkeypatch, response, kept):
    """With CUDA there, large-v3's 3 GB is announced; Escape or the title
    bar's close is a no, like Cancel."""
    section = speech("nvidia")
    monkeypatch.setattr(prefs.PreferencesWindow, "cuda_files_present", lambda self: True)
    monkeypatch.setattr(model_helper, "is_model_cached_fast", lambda model: False)
    speech.answer(response)
    section.model_combo.set_active_id("large-v3")
    assert speech.asked == ["Large Model Selected"]
    assert section.config["model"] == ("large-v3" if kept else "small")
    assert section.model_combo.get_active_id() == section.config["model"]


def test_a_refused_vulkan_setup_puts_the_device_back(speech, monkeypatch):
    section = speech("amd")
    monkeypatch.setattr(vulkan_setup_dialogs, "set_up",
                        lambda parent, model, confirm, card=None: False)
    # The setup runs once the dropdown has closed (an idle callback): run it
    # here, so it isn't left for a later test's main loop.
    queued = []
    monkeypatch.setattr(prefs_speech.GLib, "idle_add", lambda fn, *a: queued.append((fn, a)))
    section.device_combo.set_active_id("vulkan")
    fn, args = queued.pop()
    fn(*args)
    assert queued == []
    assert section.device_combo.get_active_id() == "cpu"
    assert section.config["device"] == "cpu"


def test_one_failed_look_at_the_hardware_hides_the_recommendation_only_that_time(speech,
                                                                                 monkeypatch):
    """It hid the row for the rest of the window's life, and left the bold
    setup line above it showing the old model as the dropdowns changed."""
    section = speech("nvidia")
    real = recommend.detect_hardware

    def broken(cfg=None):
        raise OSError("lspci timed out")
    monkeypatch.setattr(recommend, "detect_hardware", broken)
    section.model_combo.set_active_id("medium")
    row = section.recommended_label.get_parent()
    assert not row.get_visible()
    assert "Whisper Medium" in section.setup_summary.get_text()
    monkeypatch.setattr(recommend, "detect_hardware", real)
    section.model_combo.set_active_id("small")
    assert row.get_visible() and not row.get_no_show_all()
    assert "Whisper Small" in section.setup_summary.get_text()


def test_a_first_failed_look_still_shows_the_recommendation_once_one_works(speech,
                                                                           monkeypatch):
    """A look that failed while the window was being built kept the row's
    label hidden for good: the row came back empty."""
    real = recommend.recommend

    def broken(*args, **kwargs):
        raise OSError("lspci timed out")
    monkeypatch.setattr(recommend, "recommend", broken)
    section = speech("nvidia")
    section.win.window.show_all()               # as the window opens
    monkeypatch.setattr(recommend, "recommend", real)
    section.model_combo.set_active_id("medium")
    assert section.recommended_label.get_visible()
    assert "Recommended for this computer" in section.recommended_label.get_text()


def test_the_recommendation_fits_every_language_ticked(speech):
    """English and Japanese ticked, Preferences kept recommending Parakeet,
    which can't write Japanese."""
    section = speech("nvidia", language_mode="auto", auto_languages="en,ja")
    assert section._recommendation()[1].model == "large-v3"
    section.config["auto_languages"] = "en,bg"
    assert section._recommendation()[1].model == "parakeet-v3"


@pytest.mark.parametrize("button", ["_on_use_recommended_clicked", "_show_compatibility"])
def test_a_failed_look_at_the_hardware_says_so_when_clicked(speech, monkeypatch, button):
    section = speech("nvidia")
    speech.answer(Gtk.ResponseType.OK)

    def broken(cfg=None):
        raise OSError("lspci timed out")
    monkeypatch.setattr(recommend, "detect_hardware", broken)
    getattr(section, button)(None)
    assert speech.asked == ["Couldn't look at this computer's hardware"]
    assert _shown(section)[1:] == ("small", "cpu")


def test_use_recommended_falls_back_to_the_processor_when_it_is_faster(speech, monkeypatch):
    """The speed check found the graphics chip slower: the processor
    version of the recommended setup is picked, and the row stops offering
    the graphics card."""
    section = speech("amd")
    monkeypatch.setattr(vulkan_setup_dialogs, "ensure_files",
                        lambda parent, model, confirm: True)
    monkeypatch.setattr(vulkan_setup_dialogs, "run_speed_check",
                        lambda parent, model, card=None: False)
    section.use_recommended_btn.clicked()
    assert section.config["device"] == "cpu"
    assert section._shown_language().vulkan_slower is True
    assert section.model_combo.get_active_id() == section.config["model"]


def test_an_interrupted_speed_check_isnt_taken_for_a_slower_graphics_chip(speech, monkeypatch):
    """Stop, or an error: nothing was measured, so the processor is kept
    this time, and the row may still recommend the graphics card."""
    section = speech("amd")
    monkeypatch.setattr(vulkan_setup_dialogs, "ensure_files",
                        lambda parent, model, confirm: True)
    monkeypatch.setattr(vulkan_setup_dialogs, "run_speed_check",
                        lambda parent, model, card=None: None)
    section.use_recommended_btn.clicked()
    assert section.config["device"] == "cpu"
    assert section._shown_language().vulkan_slower is False


def test_a_download_on_apply_keeps_the_window_busy(speech, monkeypatch):
    """As CUDA's download does: an uninstall's close, or a second Apply,
    can't act on the window while the download window runs."""
    section = speech(None)
    busy = []
    monkeypatch.setattr(prefs_speech, "fetch_model",
                        lambda parent, model: busy.append(section.win._busy) or True)
    assert section.download_selected_model() is True
    assert busy == [True] and section.win._busy is False


def test_a_cancelled_download_on_apply_says_nothing(monkeypatch):
    """Cancel in the download window: Apply stops quietly, with no
    "Model download failed!" box."""
    shown = []
    monkeypatch.setattr(prefs_speech, "download_model", lambda parent, model: (False, True))
    monkeypatch.setattr(prefs_speech, "show_message",
                        lambda *a, **k: shown.append(a[2]))
    from types import SimpleNamespace
    stub = SimpleNamespace(config={"model": "small", "device": "cpu"}, window=None,
                           win=SimpleNamespace(busy=nullcontext))
    assert prefs_speech.SpeechSection.download_selected_model(stub) is False
    assert shown == []


def test_a_failed_download_on_apply_says_so(monkeypatch):
    shown = []
    monkeypatch.setattr(prefs_speech, "download_model", lambda parent, model: (False, False))
    monkeypatch.setattr(prefs_speech, "show_message",
                        lambda *a, **k: shown.append(a[2]))
    from types import SimpleNamespace
    stub = SimpleNamespace(config={"model": "small", "device": "cpu"}, window=None,
                           win=SimpleNamespace(busy=nullcontext))
    assert prefs_speech.SpeechSection.download_selected_model(stub) is False
    assert shown == ["Model download failed!"]


def test_apply_shows_the_setup_the_tray_switched_to(speech, monkeypatch, tmp_path):
    """The tray switched to Parakeet on the graphics chip (and Battery saver)
    while Preferences was open. Apply keeps that, and the window says so,
    Device included though this window never listed Vulkan."""
    section = speech(None)
    saved = tmp_path / "config.toml"
    saved.write_text('model = "parakeet-v3"\ndevice = "vulkan"\n'
                     'language_mode = "manual"\nlanguage = "de"\n'
                     'auto_timeout_enabled = true\nauto_timeout_minutes = 2\n')
    monkeypatch.setattr(config, "CONFIG_PATH", str(saved))
    monkeypatch.setattr(section, "download_selected_model", lambda: True)

    assert section.win._save_and_download() is not None

    assert section.model_combo.get_active_id() == "parakeet-v3"
    assert section.device_combo.get_active_id() == "vulkan"
    assert section.language.combo.get_active_id() == "de"
    general = section.win.dictation_tab
    assert general.timeout_check.get_active() and general.timeout_spin.get_value() == 2


@pytest.mark.parametrize("way", ["use recommended", "apply"])
def test_the_graphics_card_row_asks_again_once_vulkans_engine_is_set_up(speech, monkeypatch,
                                                                       way):
    """The engine lists Vulkan's cards: before its download it lists none,
    and the row stayed hidden until Preferences was reopened."""
    from tuxtalk.engines.graphics_cards import from_vulkan
    two = from_vulkan([(0, "NVIDIA GeForce RTX 4070 SUPER (NVIDIA)", True, False),
                       (1, "AMD Radeon RX 7900 XTX (RADV NAVI31) (radv)", False, False)])
    engine = []                 # the Vulkan engine, once "downloaded"
    section = speech("amd")
    row = section.graphics_card
    monkeypatch.setattr(row, "_list_cards", lambda device: two if engine else [])
    combo = section.device_combo
    combo.handler_block_by_func(section._on_device_changed)
    combo.set_active_id("vulkan")       # shown with no engine yet: no cards
    combo.handler_unblock_by_func(section._on_device_changed)
    assert not row.combo.get_visible()
    monkeypatch.setattr(vulkan_setup_dialogs, "ensure_files",
                        lambda parent, model, confirm: engine.append(model) or True)
    monkeypatch.setattr(vulkan_setup_dialogs, "run_speed_check",
                        lambda parent, model, card=None: True)
    if way == "use recommended":
        section.use_recommended_btn.clicked()
    else:
        section.config.update(device="vulkan", model="small")
        section.download_selected_model()
    assert row.combo.get_visible()


def test_apply_with_vulkans_files_here_doesnt_list_the_cards_again(speech, monkeypatch):
    """Listing Vulkan's cards starts the graphics engine, which wakes every
    card: each Apply and OK on Vulkan did it, with nothing downloaded."""
    from tuxtalk.engines import whisper_vulkan
    section = speech("amd")
    row = section.graphics_card
    listed = []
    monkeypatch.setattr(row, "_list_cards", lambda device: listed.append(device) or [])
    monkeypatch.setattr(whisper_vulkan, "is_installed", lambda model: True)
    monkeypatch.setattr(vulkan_setup_dialogs, "ensure_files",
                        lambda parent, model, confirm: pytest.fail("nothing to download"))
    section.config.update(device="vulkan", model="small")
    assert section.download_selected_model() is True
    assert listed == []
