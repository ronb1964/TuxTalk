"""The tray and GNOME menu say what really runs, not just what's configured.

After a fallback the settings no longer match what runs, so the Device line
could say "GPU (Vulkan)" while the processor does the work. The dictation
service reports the model and device it actually loaded (NotifyRunningEngine).
"""
import types

import pytest

from tuxtalk.tray.dbus_service import TuxTalkDBusService
from tuxtalk.engines.recommend import engine_status
from tuxtalk.tray.presets import preset_notice
from tuxtalk.service import engine


@pytest.mark.parametrize("cfg_model,cfg_device,running,expected", [
    ("parakeet-v3", "vulkan", ("parakeet-v3", "vulkan"), ("parakeet-v3", "GPU (Vulkan)")),
    ("parakeet-v3", "vulkan", ("parakeet-v3", "cpu"), ("parakeet-v3", "CPU (Vulkan isn't in use)")),
    ("large-v3", "cuda", ("large-v3", "cpu"), ("large-v3", "CPU (CUDA didn't start)")),
    ("parakeet-v3", "cuda", None, ("parakeet-v3", "CPU (Parakeet can't use CUDA)")),
    ("parakeet-v3", "cuda", ("parakeet-v3", "cpu"), ("parakeet-v3", "CPU (Parakeet can't use CUDA)")),
    ("small", "cpu", None, ("small", "CPU")),
    ("large-v3", "vulkan", None, ("large-v3", "GPU (Vulkan)")),   # not reported yet: the setting
    ("medium", "cuda", ("small", "cuda"), ("small", "GPU (CUDA)")),  # model fallback shows
])
def test_status_lines(cfg_model, cfg_device, running, expected):
    assert engine_status(cfg_model, cfg_device, running) == expected


def test_parakeet_preset_on_a_gpu_machine_says_how_to_use_it():
    text = preset_notice("parakeet-v3", "cpu", gpu_offered=True)
    assert "on the processor" in text and "Vulkan" in text


def test_no_gpu_hint_without_a_usable_graphics_chip():
    assert "Vulkan" not in preset_notice("small", "cpu", gpu_offered=False)


def test_gpu_preset_says_which_engine():
    assert "graphics card (CUDA)" in preset_notice("large-v3", "cuda", True)


@pytest.fixture
def svc(monkeypatch):
    # Parakeet's Vulkan files "downloaded", so the setting alone says vulkan.
    monkeypatch.setattr("tuxtalk.engines.whisper_vulkan.is_installed", lambda m: True)
    s = TuxTalkDBusService.__new__(TuxTalkDBusService)    # no real bus
    s.app = types.SimpleNamespace(config=types.SimpleNamespace(model="parakeet-v3", device="vulkan"))
    s.running_engine = None
    s.wake_state = "off"
    s.claimed_hotkeys = []
    s.changed = []
    s.ModelChanged = lambda m: s.changed.append(m)
    return s


def test_the_service_report_wins_over_the_settings(svc):
    assert svc.GetStatus()["device"] == "vulkan"
    svc.NotifyRunningEngine("parakeet-v3", "cpu")
    status = svc.GetStatus()
    assert status["device"] == "cpu" and status["model"] == "parakeet-v3"
    assert svc.changed == ["parakeet-v3"], "the GNOME extension refreshes on ModelChanged"


def test_a_stopped_service_falls_back_to_the_settings(svc):
    svc.NotifyRunningEngine("small", "cpu")
    svc.clear_running_engine()
    status = svc.GetStatus()
    assert status["model"] == "parakeet-v3" and status["device"] == "vulkan"


@pytest.fixture
def loads(monkeypatch):
    """The service's model loading with every engine faked; returns the
    engine the service then says is running."""
    from tuxtalk import config
    from tuxtalk.engines import cuda_helper, model_helper, parakeet_gpu, whisper_vulkan
    monkeypatch.setattr(engine, "_running_engine", None)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: None)
    monkeypatch.setattr(whisper_vulkan, "is_installed", lambda m: True)
    monkeypatch.setattr(whisper_vulkan, "find_device", lambda wanted: 0)
    monkeypatch.setattr(whisper_vulkan, "VulkanWhisperModel", lambda m, d: "whisper on vulkan")
    monkeypatch.setattr(parakeet_gpu, "ParakeetGpuModel",
                        lambda d, **callbacks: types.SimpleNamespace(on_processor=False))
    monkeypatch.setattr(cuda_helper, "has_cuda_libraries", lambda: True)
    monkeypatch.setattr(config, "load_config", config.Settings)

    def load(model, device, cuda_fails=False):
        def download(name, device, **k):
            if device == "cuda" and cuda_fails:
                raise RuntimeError("CUDA driver missing")
            return f"{name} on {device}"
        monkeypatch.setattr(model_helper, "download_model_with_progress", download)
        assert engine.build(config.Settings(model=model, device=device))
        return engine._running_engine
    return load


@pytest.mark.parametrize("model,device,cuda_fails,running", [
    ("small", "vulkan", False, ("small", "vulkan")),
    ("parakeet-v3", "vulkan", False, ("parakeet-v3", "vulkan")),
    ("small", "cpu", False, ("small", "cpu")),
    ("parakeet-v3", "cuda", False, ("parakeet-v3", "cpu")),
    ("large-v3", "cuda", False, ("large-v3", "cuda")),
    ("large-v3", "cuda", True, ("large-v3", "cpu")),
])
def test_the_service_records_every_load_path(loads, model, device, cuda_fails, running):
    """Each way a model loads records what really runs."""
    assert loads(model, device, cuda_fails) == running


def test_parakeet_with_cuda_saved_is_loaded_as_on_the_processor(monkeypatch):
    """Parakeet runs on the processor whatever the saved device: a load that
    fails after its download is the model fallback's to answer. Asked for
    "cuda", the loader raised it as CUDA's, which stopped the service."""
    from tuxtalk import config
    from tuxtalk.engines import model_helper
    asked = []
    monkeypatch.setattr(model_helper, "download_model_with_progress",
                        lambda name, device, **k: asked.append(device) or "model")
    engine.build(config.Settings(model="parakeet-v3", device="cuda"))
    assert asked == ["cpu"]


def test_whisper_on_cuda_loads_on_the_card_picked_in_preferences(monkeypatch):
    from tuxtalk import config
    from tuxtalk.engines import cuda_helper, cuda_preload, model_helper
    monkeypatch.setattr(engine, "_running_engine", None)
    monkeypatch.setattr(cuda_helper, "has_cuda_libraries", lambda: True)
    monkeypatch.setattr(cuda_helper, "ctranslate2_has_cuda", lambda: True)
    monkeypatch.setattr(cuda_preload, "cuda_index",
                        lambda key: {"NVIDIA GeForce RTX 5070 Ti": 3}.get(key, 0))
    used = {}

    def download(name, device, device_index=0, **k):
        used.update(device=device, card=device_index)
        return "large-v3 on cuda"
    monkeypatch.setattr(model_helper, "download_model_with_progress", download)
    engine.build(config.Settings(model="large-v3", device="cuda",
                                 graphics_card="NVIDIA GeForce RTX 5070 Ti"))
    assert used == {"device": "cuda", "card": 3}


@pytest.mark.parametrize("picked,found_at_start,title,advice", [
    ("NVIDIA GeForce RTX 5070 Ti #2", True, "Couldn't use NVIDIA GeForce RTX 5070 Ti #2",
     "another graphics card or Automatic"),
    ("NVIDIA GeForce RTX 5070 Ti #2", False, "Couldn't use the NVIDIA graphics card",
     "try the graphics card"),
    ("", False, "Couldn't use the NVIDIA graphics card", "try the graphics card"),
], ids=["the picked card", "a saved card that wasn't there", "automatic"])
def test_a_cuda_load_that_fails_says_which_card_was_picked(monkeypatch, picked, found_at_start,
                                                           title, advice):
    """A picked card that fails to load is named, with the advice that
    another card or Automatic can be chosen. A saved card CUDA wasn't
    pointed at isn't the one that failed."""
    from tuxtalk import config
    from tuxtalk.engines import cuda_helper, cuda_preload, model_helper
    monkeypatch.setattr(cuda_preload, "picked_card", (picked, 1) if found_at_start else None)
    monkeypatch.setattr(engine, "_running_engine", None)
    monkeypatch.setattr(cuda_helper, "has_cuda_libraries", lambda: True)
    monkeypatch.setattr(cuda_helper, "ctranslate2_has_cuda", lambda: True)
    monkeypatch.setattr(cuda_preload, "cuda_index", lambda key: 1 if key else 0)
    monkeypatch.setattr(config, "load_config", config.Settings)
    notices = []
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: notices.append(a))

    def download(name, device, **k):
        if device == "cuda":
            raise RuntimeError("CUDA driver version is insufficient for CUDA runtime version")
        return f"{name} on {device}"
    monkeypatch.setattr(model_helper, "download_model_with_progress", download)
    engine.build(config.Settings(model="large-v3", device="cuda", graphics_card=picked))
    assert notices[0][0] == title
    assert advice in notices[0][1]


@pytest.fixture
def cuda_fails_with(monkeypatch):
    """Loads large-v3 on CUDA from a saved config that asks for CUDA, the
    load failing with the error given; returns the notice shown and the
    device saved afterwards."""
    from tuxtalk import config
    from tuxtalk.engines import cuda_helper, cuda_preload, model_helper
    monkeypatch.setattr(cuda_preload, "picked_card", None)
    monkeypatch.setattr(engine, "_running_engine", None)
    monkeypatch.setattr(cuda_helper, "has_cuda_libraries", lambda: True)
    monkeypatch.setattr(cuda_helper, "ctranslate2_has_cuda", lambda: True)
    notices = []
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: notices.append(a))
    config.save_changes(model="large-v3", device="cuda")

    def load(error):
        def download(name, device, **k):
            if device == "cuda":
                raise error
            return f"{name} on {device}"
        monkeypatch.setattr(model_helper, "download_model_with_progress", download)
        engine.build(config.load_config())
        assert engine._running_engine == ("large-v3", "cpu")
        return notices[0], config.load_config().device
    return load


def test_a_card_out_of_memory_is_tried_again_at_the_next_start(cuda_fails_with):
    """A game or another model filling the card is a passing problem: the
    processor is used for this run only, and the notice says how to get the
    card back, instead of the slower processor being saved for good."""
    (title, text), saved = cuda_fails_with(RuntimeError("CUDA failed with error out of memory"))
    assert saved == "cuda"
    assert title == "The NVIDIA graphics card is out of memory"
    assert "Restart Service" in text
    assert "smaller model" in text      # a model too big for the card fails the same way


def test_a_card_still_full_after_power_saving_rests_isnt_said_again(cuda_fails_with,
                                                                     monkeypatch):
    """Power Saving loads the model again after each rest: the same notice
    each time would say nothing new."""
    from tuxtalk import config
    cuda_fails_with(RuntimeError("CUDA failed with error out of memory"))
    again = []
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: again.append(a))
    engine.build(config.load_config())
    assert engine._running_engine == ("large-v3", "cpu") and again == []


@pytest.mark.parametrize("error,card_full", [
    (RuntimeError("CUDA failed with error out of memory"), True),
    (RuntimeError("CUDA_ERROR_OUT_OF_MEMORY"), True),
    (RuntimeError("cuBLAS failed with status CUBLAS_STATUS_ALLOC_FAILED"), True),
    (RuntimeError("CUDA failed to allocate memory"), True),
    (MemoryError(), False),
    (MemoryError("out of memory"), False),
    (RuntimeError("CPU out of memory"), False),
    (RuntimeError("CUDA failed to allocate host memory"), False),
    (RuntimeError("std::bad_alloc"), False),
    (OSError("libcudart.so.12: cannot allocate memory in static TLS block"), False),
], ids=["out of memory", "CUDA's code", "cuBLAS", "failed to allocate", "MemoryError",
        "MemoryError saying out of memory", "the processor's", "CUDA's host memory",
        "bad_alloc", "static TLS"])
def test_only_the_cards_memory_running_out_keeps_cuda(cuda_fails_with, error, card_full):
    """The computer's own memory, or a library that won't load, isn't fixed
    by freeing the card: those switch to the processor as any CUDA failure."""
    (title, text), saved = cuda_fails_with(error)
    assert (saved == "cuda") is card_full
    assert ("out of memory" in title) is card_full


def test_out_of_memory_on_the_processor_too_tries_a_smaller_model(monkeypatch):
    """The card full, and the processor fallback out of memory as well:
    build_or_exit's fallback to a smaller downloaded model, not a stopped
    service, and never to Large-v3, nearer in quality but bigger still."""
    from tuxtalk import config
    from tuxtalk.engines import cuda_helper, cuda_preload, model_helper
    monkeypatch.setattr(cuda_preload, "picked_card", None)
    monkeypatch.setattr(cuda_helper, "has_cuda_libraries", lambda: True)
    monkeypatch.setattr(cuda_helper, "ctranslate2_has_cuda", lambda: True)
    monkeypatch.setattr(model_helper, "is_model_cached_fast",
                        lambda m: m in ("large-v3", "medium", "tiny"))
    notices = []
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: notices.append(a))

    def download(name, device, **k):
        if name == "medium":
            raise RuntimeError("CUDA failed with error out of memory") if device == "cuda" \
                else MemoryError()
        return f"{name} on {device}"
    monkeypatch.setattr(model_helper, "download_model_with_progress", download)
    assert engine.build_or_exit(config.Settings(model="medium", device="cuda")) == "tiny on cuda"
    assert notices[-1][0] == "Using Whisper Tiny for now"


def test_a_card_cuda_cant_use_switches_to_the_processor_for_good(cuda_fails_with):
    """Any other failure would come back at every start, so the processor is
    saved, and Preferences is where to try the card again."""
    (title, text), saved = cuda_fails_with(RuntimeError("CUDA driver version is insufficient"))
    assert saved == "cpu"
    assert title == "Couldn't use the NVIDIA graphics card"
    assert "Preferences" in text


def test_the_service_tells_the_tray_once_the_model_is_loaded(service_main):
    started = service_main()
    assert started.index("loads the speech model") < started.index("tells the tray what runs")


def test_the_ai_starts_once_the_speech_model_holds_its_graphics_memory(service_main):
    """The AI's engine sizes itself to the graphics memory free when it
    starts: started first, it left a 4 GB card no room for Parakeet (#62)."""
    started = service_main()
    assert "applies the settings" not in started      # that would start the AI at once
    assert started.index("applies the settings, AI held") < started.index("loads the speech model")
    assert started.index("loads the speech model") < started.index("starts the AI")


def test_the_tray_is_told_what_was_loaded(monkeypatch):
    told = []
    monkeypatch.setattr(engine, "_running_engine", ("small", "cpu"))
    monkeypatch.setattr("tuxtalk.dbus_calls.session", lambda: types.SimpleNamespace(
        call_blocking=lambda name, path, iface, method, sig, args, **k: told.append(
            (method, *args))))
    engine.notify_tray()
    assert told == [("NotifyRunningEngine", "small", "cpu")]


@pytest.mark.parametrize("cfg_model,cfg_device,running,expected", [
    ("parakeet-v3", "vulkan", ("parakeet-v3", "vulkan"), "Parakeet on the graphics card (Vulkan)"),
    ("parakeet-v3", "vulkan", ("parakeet-v3", "cpu"), "Parakeet on the processor (Vulkan isn't in use)"),
    ("small", "cpu", None, "Whisper Small on the processor"),
    ("large-v3", "cuda", ("large-v3", "cuda"), "Whisper Large-v3 on the graphics card (CUDA)"),
])
def test_the_menus_say_what_runs_in_one_line(cfg_model, cfg_device, running, expected):
    """"Active Model" and "Device" were two lines; one sentence says both."""
    from tuxtalk.engines.recommend import engine_line
    assert engine_line(cfg_model, cfg_device, running) == expected


def test_the_gnome_menu_gets_the_trays_line(svc):
    svc.app.current_preset = lambda: "custom"
    svc.NotifyRunningEngine("parakeet-v3", "cpu")
    assert svc.GetStatus()["engine"] == "Parakeet on the processor (Vulkan isn't in use)"


def test_the_dictation_services_status_doesnt_load_the_tray():
    """The dictation service runs the D-Bus class too, when it stands in for
    a crashed tray: its status line must not import the whole tray (and its
    indicator library) into the service. Run apart, with a clean import list."""
    import subprocess
    import sys
    script = (
        "import sys, types\n"
        "from tuxtalk.tray.dbus_service import TuxTalkDBusService\n"
        "s = TuxTalkDBusService.__new__(TuxTalkDBusService)\n"
        "s.app = types.SimpleNamespace(config=types.SimpleNamespace(model='small', device='cpu'),\n"
        "                              current_preset=lambda: 'custom')\n"
        "s.running_engine, s.claimed_hotkeys, s.wake_state = None, [], 'off'\n"
        "assert s.GetStatus()['engine'] == 'Whisper Small on the processor'\n"
        "assert not [m for m in sys.modules.values()\n"
        "            if (getattr(m, '__file__', None) or '').endswith('/tray/tray.py')]\n")
    ran = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                         timeout=60)
    assert ran.returncode == 0, ran.stderr[-800:]


@pytest.mark.parametrize("settings, says", [
    ({"auto_stop_silence": True, "auto_stop_seconds": 2.5},
     "hands-free (double-tap): stops after 2.5 s"),
    ({"auto_stop_silence": False}, "hands-free (double-tap): off"),
])
def test_each_start_logs_the_version_and_the_hands_free_setting(service_main, monkeypatch,
                                                               settings, says):
    """A log sent with a bug report says which TuxTalk it came from and how
    hands-free was set, without asking the user."""
    from tuxtalk import __version__, app
    lines = []
    monkeypatch.setattr(app.logger, "info", lambda msg, *a, **k: lines.append(msg))
    service_main(**settings)
    start = next(line for line in lines if line.startswith("TuxTalk "))
    assert __version__ in start and says in start
