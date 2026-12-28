"""The AI's two models (ai_download.MODELS). Qwen3.5-4B keeps a sentence's
meaning far better (Qwen2.5-1.5B changed what about 8 in 100 tone rewrites
meant), but its 3 GB pushed an 8 GB laptop into swap until dictation
stalled (#63). "Automatic" picks by memory, Fine-tuning picks by hand, and
someone with only the other model downloaded keeps a working AI until they
fetch the chosen one, is asked once at start-up, and loses the other's
download once the chosen one is here."""
import pytest

from tuxtalk.ai import download as ai_download
from tuxtalk import download_utils
from tuxtalk.engines import model_download

LARGE = (ai_download.MODELS["large"].repo, ai_download.MODELS["large"].file)
SMALL = (ai_download.MODELS["small"].repo, ai_download.MODELS["small"].file)


@pytest.fixture
def cache(monkeypatch):
    """The download cache, as the set of (repo, file) it holds; removed repos go."""
    held = set()
    monkeypatch.setattr(download_utils, "cached_hub_file",
                        lambda repo, name: f"/cache/{name}" if (repo, name) in held else None)
    monkeypatch.setattr(download_utils, "cached_repo_files",
                        lambda repo: sorted(name for r, name in held if r == repo))
    monkeypatch.setattr(download_utils, "remove_cached_repo",
                        lambda repo: held.difference_update({k for k in held if k[0] == repo})
                        or True)
    return held


@pytest.fixture
def memory(monkeypatch):
    """Set this computer's memory in GB, as the kernel reports it."""
    def set_to(gb):
        monkeypatch.setattr(ai_download, "total_memory_gb", lambda: gb)
    set_to(31.2)
    return set_to


@pytest.mark.parametrize("gb, model", [(7.6, "small"), (10.8, "small"), (11.4, "large"),
                                       (15.5, "large"), (62.0, "large")])
def test_automatic_picks_the_small_model_with_little_memory(memory, gb, model):
    """Less than 12 GB as computers are sold: an "8 GB" laptop reports about
    7.6, a "12 GB" one about 11.5 and a "16 GB" one about 15.5."""
    memory(gb)
    assert ai_download.chosen("auto") == model


@pytest.mark.parametrize("setting", ["large", "small"])
def test_a_model_picked_by_hand_is_used_whatever_the_memory(memory, setting):
    memory(7.6)
    assert ai_download.chosen(setting) == setting
    memory(62.0)
    assert ai_download.chosen(setting) == setting


def test_the_chosen_model_runs_when_it_is_downloaded(cache):
    cache.update({LARGE, SMALL})
    assert ai_download.model_path("small") == f"/cache/{SMALL[1]}"
    assert ai_download.model_path("large") == f"/cache/{LARGE[1]}"
    assert not ai_download.chosen_model_waiting("small")


@pytest.mark.parametrize("setting, have", [("large", SMALL), ("small", LARGE)])
def test_with_only_the_other_model_the_ai_keeps_working(cache, setting, have):
    """After an update from before 0.26 (only the small one), or after
    picking the small one with the large one downloaded."""
    cache.add(have)
    assert ai_download.model_path(setting) == f"/cache/{have[1]}"
    assert ai_download.chosen_model_waiting(setting)


def test_with_neither_the_ai_isnt_installed(cache):
    assert ai_download.model_path("large") is None
    assert not ai_download.chosen_model_waiting("large")


@pytest.mark.parametrize("setting, chosen, spare", [("large", LARGE, SMALL),
                                                    ("small", SMALL, LARGE)])
def test_the_other_model_is_deleted_only_once_the_chosen_one_is_here(cache, setting, chosen,
                                                                       spare):
    cache.add(spare)
    ai_download.remove_unchosen_model(setting)
    assert cache == {spare}
    cache.add(chosen)
    ai_download.remove_unchosen_model(setting)
    assert cache == {chosen}


def test_another_apps_files_in_the_other_models_folder_are_left_alone(tmp_path, monkeypatch):
    """The download cache is shared: a folder holding another file of the
    same repository (another app's) isn't deleted with TuxTalk's. With only
    TuxTalk's file in it, it goes."""
    from huggingface_hub import constants
    monkeypatch.setattr(constants, "HF_HUB_CACHE", str(tmp_path))
    monkeypatch.setattr(download_utils, "cached_hub_file", lambda repo, name: "/cache/" + name)
    folder = tmp_path / "models--Qwen--Qwen2.5-1.5B-Instruct-GGUF"
    snapshot = folder / "snapshots" / "abc"
    snapshot.mkdir(parents=True)
    (snapshot / SMALL[1]).write_text("ours")
    (snapshot / "qwen2.5-1.5b-instruct-q8_0.gguf").write_text("another app's")
    ai_download.remove_unchosen_model("large")
    assert folder.exists()
    (snapshot / "qwen2.5-1.5b-instruct-q8_0.gguf").unlink()
    other_revision = folder / "snapshots" / "def"
    other_revision.mkdir()
    (other_revision / SMALL[1]).write_text("another app's revision")
    ai_download.remove_unchosen_model("large")
    assert folder.exists()
    (other_revision / SMALL[1]).unlink()
    ai_download.remove_unchosen_model("large")
    assert not folder.exists()


@pytest.mark.parametrize("setting, chosen, spare", [("large", LARGE, SMALL),
                                                    ("small", SMALL, LARGE)])
def test_the_chosen_models_download_deletes_the_other(cache, monkeypatch, setting, chosen,
                                                      spare):
    fetched = []

    def fetch(name, repo_id=None, only_files=None):
        def download(progress, cancel):
            fetched.append((repo_id, only_files))
            cache.add(chosen)
            return True
        return download
    monkeypatch.setattr(model_download, "make_model_download_func", fetch)
    cache.add(spare)
    assert ai_download.make_model_download_func(setting)(lambda *a: None, None)
    assert fetched == [(chosen[0], (chosen[1],))]
    assert cache == {chosen}


@pytest.mark.parametrize("model", [LARGE, SMALL])
def test_both_models_are_pinned_and_checked_like_every_other(model):
    from tuxtalk.engines import hub_pins
    assert len(hub_pins.REVISIONS[model[0]]) == 40
    assert len(hub_pins.SHA256[model]) == 64


def test_a_bad_setting_falls_back_to_automatic():
    from tuxtalk import settings_schema
    s = settings_schema.Settings(ai_model="huge")
    with pytest.raises(settings_schema.ConfigError) as raised:
        settings_schema.validate_config(s)
    assert settings_schema._repair_invalid_fields(s, raised.value).ai_model == "auto"


# --- the question at start-up -------------------------------------------------------------

@pytest.fixture
def offer(cache, memory, monkeypatch, tmp_path):
    """The start-up offer with the AI on, only the small model, a fresh config
    folder and plenty of memory; returns (questions asked, downloads run,
    restarts, the setting)."""
    from types import SimpleNamespace

    from tuxtalk import config
    from tuxtalk.ui import download_progress_dialog
    from tuxtalk.tray import startup_notices
    from tuxtalk.tray.startup_notices import Gtk
    cache.add(SMALL)
    asked, downloads, restarts = [], [], []
    settings = SimpleNamespace(ai_corrections=True, voice_editing=False, ai_model="auto")
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.toml"))
    monkeypatch.setattr(config, "load_config", lambda: settings)
    answer = {"button": Gtk.ResponseType.OK}
    monkeypatch.setattr(startup_notices, "show_message",
                        lambda *a, **k: asked.append((a, k)) or answer["button"])

    def download(parent=None):
        downloads.append(parent)
        chosen = LARGE if ai_download.chosen(settings.ai_model) == "large" else SMALL
        cache.clear()
        cache.add(chosen)
        return True
    monkeypatch.setattr(download_progress_dialog, "download_chosen_ai_model", download)
    return SimpleNamespace(asked=asked, downloads=downloads, restarts=restarts, answer=answer,
                           settings=settings,
                           run=lambda: startup_notices._offer_chosen_ai_model_once(
                               lambda: restarts.append("restart")))


def test_download_fetches_it_and_restarts_the_service_onto_it(offer):
    offer.run()
    assert len(offer.asked) == 1 and len(offer.downloads) == 1
    assert offer.restarts == ["restart"]


def test_it_is_asked_once_whatever_the_answer(offer):
    from tuxtalk.tray.startup_notices import Gtk
    offer.answer["button"] = Gtk.ResponseType.CANCEL
    offer.run()
    offer.run()
    assert len(offer.asked) == 1
    assert offer.downloads == [] and offer.restarts == []


def test_the_question_leaves_the_keyboard_where_it_is(offer):
    """It can come up mid-dictation: Enter or a typed space must not answer it."""
    from tuxtalk.tray.startup_notices import Gtk
    offer.run()
    assert offer.asked[0][1]["take_focus"] is False
    assert offer.asked[0][1]["default"] == Gtk.ResponseType.CANCEL


def test_not_asked_with_the_ai_off(offer):
    offer.settings.ai_corrections = False
    offer.run()
    assert offer.asked == []


def test_not_asked_once_the_chosen_model_is_here(offer, cache):
    cache.add(LARGE)
    offer.run()
    assert offer.asked == []


def test_a_laptop_short_of_memory_is_offered_the_lighter_model(offer, cache, memory):
    """#63: the large model downloaded and the AI on, on an 8 GB laptop.
    Asked about the larger model before, it's still asked about this one."""
    cache.clear()
    cache.add(LARGE)
    memory(7.6)
    offer.run()
    title = offer.asked[0][0][2]
    assert title == "A lighter AI for this computer"
    assert cache == {SMALL} and offer.restarts == ["restart"]


# --- Preferences ----------------------------------------------------------------------------

def _ai_model_dropdown(window):
    """Fine-tuning's AI model dropdown, found by its label's mnemonic link."""
    from gi.repository import Gtk
    from gtk_text import widgets
    return next(w.get_mnemonic_widget() for w in widgets(window.window)
                if isinstance(w, Gtk.Label) and w.get_text().startswith("AI model")
                and w.get_mnemonic_widget() is not None)


def test_fine_tuning_offers_automatic_and_both_models(prefs_window, memory):
    from gtk_text import combo_ids
    memory(7.6)
    combo = _ai_model_dropdown(prefs_window())
    assert combo_ids(combo) == ["auto", "large", "small"]
    assert combo.get_active_id() == "auto"
    # Automatic says what it picks here: someone deciding needn't guess.
    assert combo.get_model()[0][0] == "Automatic (Qwen2.5-1.5B)"
    assert "Qwen2.5-1.5B for this computer" in combo.get_accessible().get_description()


def test_picking_a_model_with_the_ai_off_just_saves_it(prefs_window, monkeypatch):
    from tuxtalk.prefs.text import show_message
    asked = []
    monkeypatch.setattr("tuxtalk.prefs.text.show_message",
                        lambda *a, **k: asked.append(a) or show_message)
    window = prefs_window()
    _ai_model_dropdown(window).set_active_id("small")
    assert window.config["ai_model"] == "small" and asked == []


def test_picking_a_model_with_the_ai_on_offers_its_download(prefs_window, monkeypatch, cache):
    """With only the large model here, picking the small one asks to fetch it."""
    from tuxtalk.ui import download_progress_dialog
    from tuxtalk.prefs.text import Gtk
    cache.add(LARGE)
    asked, fetched = [], []
    monkeypatch.setattr("tuxtalk.prefs.text.show_message",
                        lambda *a, **k: asked.append(a[2]) or Gtk.ResponseType.OK)
    monkeypatch.setattr(download_progress_dialog, "download_chosen_ai_model",
                        lambda parent=None, setting=None: fetched.append(setting) or False)
    window = prefs_window(ai_corrections=True)
    _ai_model_dropdown(window).set_active_id("small")
    assert asked == ["Download Qwen2.5-1.5B?"] and fetched == ["small"]


def test_the_ai_download_keeps_the_window_busy(prefs_window, monkeypatch, cache):
    """As the speech models' downloads do: an uninstall's close, or Apply,
    can't act on the window while the download window runs."""
    from tuxtalk.ui import download_progress_dialog
    from tuxtalk.prefs.text import Gtk
    cache.add(LARGE)
    monkeypatch.setattr("tuxtalk.prefs.text.show_message",
                        lambda *a, **k: Gtk.ResponseType.OK)
    window = prefs_window(ai_corrections=True)
    busy = []
    monkeypatch.setattr(download_progress_dialog, "download_chosen_ai_model",
                        lambda parent=None, setting=None: busy.append(window._busy) or False)
    _ai_model_dropdown(window).set_active_id("small")
    assert busy == [True] and window._busy is False


@pytest.mark.parametrize("arrived", [True, False])
def test_a_model_downloaded_from_the_dropdown_is_saved_at_once(prefs_window, monkeypatch,
                                                               cache, arrived):
    """The download deletes the other model: Cancel then left the saved
    setting on a model no longer there, a 2.7 GB download again."""
    from tuxtalk.ui import download_progress_dialog
    from tuxtalk.prefs.text import Gtk
    cache.add(LARGE)
    monkeypatch.setattr("tuxtalk.prefs.text.show_message",
                        lambda *a, **k: Gtk.ResponseType.OK)
    monkeypatch.setattr(download_progress_dialog, "download_chosen_ai_model",
                        lambda parent=None, setting=None: arrived)
    window = prefs_window(ai_corrections=True)
    saved = []
    monkeypatch.setattr(window, "save_now", saved.append)
    _ai_model_dropdown(window).set_active_id("small")
    assert saved == ([{"ai_model": "small"}] if arrived else [])


def test_the_download_fetches_the_model_picked_not_the_one_saved(monkeypatch, cache, memory):
    """Picked in Preferences but not saved yet, the small model was offered,
    and the download window then fetched the saved large one instead."""
    from tuxtalk.ui import download_progress_dialog
    from tuxtalk.config import Settings
    cache.add(LARGE)
    monkeypatch.setattr("tuxtalk.config.load_config", lambda: Settings(ai_model="auto"))
    built = []

    def run_downloads(parent, title, text, tasks, arrived):
        built.append(title)
        cache.add(SMALL)            # the download went as asked
        return arrived()
    monkeypatch.setattr(download_progress_dialog, "run_downloads", run_downloads)
    assert download_progress_dialog.download_chosen_ai_model(None, "small") is True
    assert built == ["Downloading Qwen2.5-1.5B"]


# --- the running AI engine ------------------------------------------------------------------

def test_a_new_model_restarts_only_the_ai_engine(monkeypatch):
    """Picking the other model starts the AI again on it, without reloading
    the speech model; the same model, or a reload for anything else, leaves
    it running."""
    import threading
    from types import SimpleNamespace

    from tuxtalk.ai import cleanup as ai_cleanup, server as ai_server
    from tuxtalk.service import live_settings as live
    events = []

    class Engine:
        def __init__(self, server):
            self.n = len([e for e in events if e[0] == "start"]) + 1

        def start(self):
            events.append(("start", self.n))

        def stop(self):
            events.append(("stop", self.n))
    files = {"large": "/m/large.gguf", "small": "/m/small.gguf"}
    monkeypatch.setattr(ai_download, "model_path", lambda setting=None: files[setting])
    monkeypatch.setattr(ai_download, "is_installed", lambda setting=None: True)
    monkeypatch.setattr(ai_cleanup, "CorrectionEngine", Engine)
    monkeypatch.setattr(ai_cleanup, "warm_up_messages", lambda: [])
    monkeypatch.setattr(ai_server, "AIServer", lambda warm_up, model_setting=None, on_busy=None: None)
    monkeypatch.setattr(threading, "Thread",
                        lambda target, **k: SimpleNamespace(start=target))
    monkeypatch.setattr(live, "ai_engine", None)
    live._apply_ai("large", True)
    live._apply_ai("large", True)
    live._apply_ai("small", True)
    live._apply_ai("small", False)
    assert events == [("start", 1), ("stop", 1), ("start", 2), ("stop", 2)]
