"""Whisper on AMD / Intel graphics through whisper.cpp's Vulkan engine.

The parts that need a real graphics chip (the engine itself) were checked by
hand on an RTX 4070 Super and a Ryzen 7800X3D's built-in Radeon; these cover
everything around them.
"""
import io
import os
import pathlib
import time
import types
import wave

import numpy as np
import pytest

from tuxtalk.engines import whisper_vulkan as wv
from tuxtalk.service import engine
from places import DATA

# Exactly what the engine printed on the development machine (NVIDIA card plus
# the Ryzen's built-in AMD graphics).
REAL_DEVICE_LIST = """\
ggml_vulkan: Found 2 Vulkan devices:
ggml_vulkan: 0 = NVIDIA GeForce RTX 4070 SUPER (NVIDIA) | uma: 0 | fp16: 1 | bf16: 1 | fp4: 0 | warp size: 32 | shared memory: 49152 | int dot: 1 | matrix cores: NV_coopmat2
ggml_vulkan: 1 = AMD Ryzen 7 7800X3D 8-Core Processor (RADV RAPHAEL_MENDOCINO) (radv) | uma: 1 | fp16: dot2 | bf16: 0 | fp4: 0 | warp size: 32 | shared memory: 65536 | int dot: 1 | matrix cores: none
load_backend: loaded Vulkan backend from /x/libggml-vulkan.so
"""


@pytest.fixture(autouse=True)
def _engine_update_not_tried_yet(monkeypatch):
    """Each test is a process of its own as far as the engine update goes."""
    monkeypatch.setattr(wv, "_update_running", False)
    monkeypatch.setattr(wv, "_update_failed_at", None)


def test_parses_the_device_list_the_engine_prints():
    assert wv.parse_vulkan_devices(REAL_DEVICE_LIST) == [
        (0, "NVIDIA GeForce RTX 4070 SUPER (NVIDIA)", True, False),
        (1, "AMD Ryzen 7 7800X3D 8-Core Processor (RADV RAPHAEL_MENDOCINO) (radv)", False, True),
    ]


def test_picks_the_graphics_card_over_built_in_graphics_any_brand():
    """On the development machine: the RTX 4070 Super, not the Ryzen's tiny
    built-in Radeon (16x faster than the CPU vs no faster at all)."""
    assert wv.choose_device(wv.parse_vulkan_devices(REAL_DEVICE_LIST)) == 0


def test_prefers_a_graphics_card_over_built_in_graphics():
    devices = [(0, "AMD Radeon 780M (radv)", False, True),
               (1, "Intel Arc A770 (Intel open-source Mesa driver)", False, False)]
    assert wv.choose_device(devices) == 1


def test_an_nvidia_card_alone_is_used_and_no_chip_means_none():
    assert wv.choose_device([(0, "NVIDIA GeForce RTX 3060", True, False)]) == 0
    assert wv.choose_device([(0, "AMD Radeon 780M (radv)", False, True)]) == 0
    assert wv.choose_device([]) is None


def test_the_card_picked_in_preferences_is_used(monkeypatch):
    devices = [(0, "NVIDIA GeForce RTX 4070 SUPER (NVIDIA)", True, False),
               (1, "AMD Radeon RX 7900 XTX (RADV NAVI31) (radv)", False, False)]
    monkeypatch.setattr(wv, "list_devices", lambda: devices)
    assert wv.find_device("AMD Radeon RX 7900 XTX (RADV NAVI31)") == 1
    assert wv.find_device("") == 0


def test_a_picked_card_thats_gone_falls_back_to_the_automatic_choice(monkeypatch):
    """Taking a card out mustn't leave dictation with no graphics chip."""
    monkeypatch.setattr(wv, "list_devices",
                        lambda: [(0, "NVIDIA GeForce RTX 4070 SUPER (NVIDIA)", True, False)])
    assert wv.find_device("NVIDIA GeForce RTX 3090") == 0


def test_no_engine_means_no_devices_and_no_chip(monkeypatch, tmp_path):
    monkeypatch.setattr(wv, "engine_dir", lambda: str(tmp_path))    # no whisper-server here
    assert wv.list_devices() == []
    assert wv.find_device("NVIDIA GeForce RTX 4070 SUPER") is None


def test_finds_amd_and_intel_chips_from_the_kernel(tmp_path):
    for card, vendor in (("card0", "0x10de"), ("card1", "0x1002"), ("card1-DP-1", None)):
        (tmp_path / card / "device").mkdir(parents=True)
        if vendor:
            (tmp_path / card / "device" / "vendor").write_text(vendor + "\n")
    assert wv.graphics_vendors(str(tmp_path)) == {"0x10de", "0x1002"}


def test_offered_with_any_graphics_chip_and_vulkan(monkeypatch):
    monkeypatch.setattr(wv, "vulkan_available", lambda: True)
    for vendors in ({wv.NVIDIA_VENDOR}, {wv.AMD_VENDOR}, {wv.INTEL_VENDOR}):
        monkeypatch.setattr(wv, "graphics_vendors", lambda v=vendors: v)
        assert wv.is_offered() is True
    monkeypatch.setattr(wv, "graphics_vendors", lambda: set())       # e.g. a VM
    assert wv.is_offered() is False
    monkeypatch.setattr(wv, "graphics_vendors", lambda: {wv.NVIDIA_VENDOR})
    monkeypatch.setattr(wv, "vulkan_available", lambda: False)
    assert wv.is_offered() is False


def test_every_offered_model_has_a_file_in_whisper_cpp_format():
    """Parakeet included: whisper.cpp 1.9.4 runs it too (libparakeet)."""
    from tuxtalk.settings_schema import VALID_MODELS
    for model in VALID_MODELS:
        assert wv.supports_model(model), model


def test_parakeet_comes_from_its_own_repo_and_whisper_from_whisper_cpps():
    from tuxtalk.engines.parakeet_name import PARAKEET_MODEL
    assert wv.model_repo(PARAKEET_MODEL) == "ggml-org/parakeet-GGUF"
    assert wv.MODEL_FILES[PARAKEET_MODEL][0] == "ggml-parakeet-tdt-0.6b-v3-q8_0.bin"
    assert wv.model_repo("small") == "ggerganov/whisper.cpp"


def _engine(tmp_path, monkeypatch, *names):
    """An engine folder holding executables *names*."""
    monkeypatch.setattr(wv, "_engine_dir", lambda: str(tmp_path))
    for name in names:
        f = tmp_path / name
        f.write_text("")
        f.chmod(0o755)


def test_parakeet_needs_an_engine_built_with_parakeet(tmp_path, monkeypatch):
    """whisper.cpp 1.9.4's engine build 1 (TalkType 0.12.0 to 0.13.1) has no
    Parakeet in it. It still counts as installed for Whisper, so nobody
    re-downloads it."""
    from tuxtalk.engines.parakeet_name import PARAKEET_MODEL
    _engine(tmp_path, monkeypatch, "whisper-server")
    assert wv.is_engine_installed() and wv.is_engine_installed("small")
    assert not wv.is_engine_installed(PARAKEET_MODEL)
    _engine(tmp_path, monkeypatch, "whisper-server", "parakeet-cli", "libparakeet.so")
    assert wv.is_engine_installed(PARAKEET_MODEL)


def test_engine_download_fetches_again_when_parakeet_is_missing(tmp_path, monkeypatch):
    from tuxtalk.engines.parakeet_name import PARAKEET_MODEL
    _engine(tmp_path, monkeypatch, "whisper-server")
    fetched = []
    monkeypatch.setattr("tuxtalk.download_utils.download_file",
                        lambda url, *a, **k: fetched.append(url) or False)
    assert wv.make_engine_download_func("small")(lambda *a: None, None) is True
    assert fetched == []
    wv.make_engine_download_func(PARAKEET_MODEL)(lambda *a: None, None)
    assert fetched == [wv.ENGINE_URL]


def test_a_failed_engine_download_says_why(tmp_path, monkeypatch):
    """Its window said only "Download failed"."""
    from tuxtalk import download_utils
    monkeypatch.setattr(wv, "_engine_dir", lambda: str(tmp_path / wv._build_folder() / wv.ENGINE_NAME))

    def offline(url, dest, **kwargs):
        raise download_utils.DownloadError("Name or service not known")
    monkeypatch.setattr(download_utils, "fetch_file", offline)
    reports = []
    assert wv.make_engine_download_func("small")(lambda *r: reports.append(r), None) is False
    assert download_utils.failure_reason(*reports[-1]) == (
        "Download failed: Name or service not known")


def test_a_download_that_fails_to_unpack_leaves_nothing_behind(tmp_path, monkeypatch):
    """Not the 22 MB archive, nor a half-unpacked folder."""
    engine = tmp_path / wv._build_folder() / wv.ENGINE_NAME
    monkeypatch.setattr(wv, "_engine_dir", lambda: str(engine))

    def download(url, dest, **kwargs):
        pathlib.Path(dest).write_bytes(b"not a tar file")
        return True
    monkeypatch.setattr("tuxtalk.download_utils.download_file", download)
    assert wv.make_engine_download_func("small")(lambda *a: None, None) is False
    assert list((tmp_path / wv._build_folder()).iterdir()) == []


def _packed_engine():
    """The bytes of an engine archive holding a whisper-server."""
    import tarfile
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:gz") as tar:
        info = tarfile.TarInfo(f"{wv.ENGINE_NAME}/whisper-server")
        info.size, info.mode = 2, 0o755
        tar.addfile(info, io.BytesIO(b"#!"))
    return packed.getvalue()


def _runtime_dir(tmp_path, monkeypatch):
    """A private runtime folder for the install lock."""
    runtime = tmp_path / "run"
    runtime.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))


def _installed_build(tmp_path, monkeypatch, build, version=None):
    """Engine *build* of *version* (default: this one) in the data folder,
    holding a whisper-server; its folder."""
    from tuxtalk import config
    monkeypatch.setattr(config, "get_data_dir", lambda: str(tmp_path / "data"))
    with monkeypatch.context() as m:
        m.setattr(wv, "ENGINE_BUILD", build)
        m.setattr(wv, "ENGINE_VERSION", version or wv.ENGINE_VERSION)
        m.setattr(wv, "ENGINE_NAME", f"talktype-whisper-vulkan-{version or wv.ENGINE_VERSION}")
        folder = pathlib.Path(wv._engine_dir())
    folder.mkdir(parents=True)
    (folder / "whisper-server").write_text("")
    (folder / "whisper-server").chmod(0o755)
    return folder


def _download_build(monkeypatch):
    """Engine downloads that succeed, each counted in the list returned."""
    fetched = []

    def download(url, dest, **kwargs):
        fetched.append(url)
        pathlib.Path(dest).write_bytes(_packed_engine())
        return True
    monkeypatch.setattr("tuxtalk.download_utils.download_file", download)
    return fetched


def test_an_earlier_engine_build_dictates_until_the_new_one_replaces_it(tmp_path, monkeypatch):
    """With build 1 installed, a TuxTalk that brings build 2 keeps dictating
    on the graphics card with build 1, and still downloads build 2, which
    then takes over. A failed download leaves build 1 as it was."""
    _runtime_dir(tmp_path, monkeypatch)
    monkeypatch.setattr(wv, "ENGINE_BUILD", 2)
    build_1 = _installed_build(tmp_path, monkeypatch, 1)
    assert wv.is_engine_installed("small") and wv.engine_dir() == str(build_1)

    monkeypatch.setattr("tuxtalk.download_utils.download_file", lambda *a, **k: False)
    assert wv.make_engine_download_func("small")(lambda *a: None, None) is False
    assert wv.engine_dir() == str(build_1)

    _download_build(monkeypatch)
    assert wv.make_engine_download_func("small")(lambda *a: None, None) is True
    assert wv.engine_dir() == wv._engine_dir() != str(build_1)
    assert wv.is_engine_installed("small")


def test_installing_a_build_keeps_the_one_in_use_until_the_next(tmp_path, monkeypatch):
    """Another TuxTalk process may have chosen the build in use and not
    started it yet (the device check, the Parakeet helper): removing it
    under that process put its dictation on the processor. The build before
    that goes."""
    _runtime_dir(tmp_path, monkeypatch)
    monkeypatch.setattr(wv, "ENGINE_BUILD", 3)
    build_1 = _installed_build(tmp_path, monkeypatch, 1)
    build_2 = _installed_build(tmp_path, monkeypatch, 2)
    assert wv.engine_dir() == str(build_2)
    _download_build(monkeypatch)
    assert wv.make_engine_download_func("small")(lambda *a: None, None) is True
    assert wv.engine_dir() == wv._engine_dir()
    assert (build_2 / "whisper-server").exists() and not build_1.parent.exists()


def test_another_whisper_cpp_versions_engine_is_never_run(tmp_path, monkeypatch):
    """TuxTalk calls libparakeet as its own whisper.cpp version declares it."""
    _installed_build(tmp_path, monkeypatch, 3, version="1.9.4")
    assert not wv.is_engine_installed("small")
    assert wv.update_in_background() is None


def test_an_earlier_build_in_use_is_updated_in_the_background(tmp_path, monkeypatch):
    """Nothing to ask: the user chose this engine, and the update changes
    nothing they see. Once it's there, nothing more is fetched."""
    _runtime_dir(tmp_path, monkeypatch)
    monkeypatch.setattr(wv, "ENGINE_BUILD", 2)
    _installed_build(tmp_path, monkeypatch, 1)
    fetched = _download_build(monkeypatch)
    update = wv.update_in_background()
    update.join(30)
    assert fetched == [wv.ENGINE_URL] and wv.engine_dir() == wv._engine_dir()
    assert wv.update_in_background() is None and fetched == [wv.ENGINE_URL]


def test_an_engine_update_that_fails_says_why_in_the_log(tmp_path, monkeypatch, caplog):
    from tuxtalk import download_utils
    _runtime_dir(tmp_path, monkeypatch)
    monkeypatch.setattr(wv, "ENGINE_BUILD", 2)
    build_1 = _installed_build(tmp_path, monkeypatch, 1)

    def offline(url, dest, **kwargs):
        raise download_utils.DownloadError("Name or service not known")
    monkeypatch.setattr(download_utils, "fetch_file", offline)
    wv.update_in_background().join(30)
    assert "Name or service not known" in caplog.text
    assert wv.engine_dir() == str(build_1)
    # Not at every Power Saving wake, offline too; at a start ten minutes on.
    assert wv.update_in_background() is None
    monkeypatch.setattr(wv, "_update_failed_at", wv._update_failed_at - wv.UPDATE_RETRY_S - 1)
    wv.update_in_background().join(30)
    assert caplog.text.count("update didn't finish (Download failed") == 2


def test_never_two_engine_updates_at_once(tmp_path, monkeypatch):
    import threading
    _runtime_dir(tmp_path, monkeypatch)
    monkeypatch.setattr(wv, "ENGINE_BUILD", 2)
    _installed_build(tmp_path, monkeypatch, 1)
    release = threading.Event()
    monkeypatch.setattr(wv, "make_engine_download_func",
                        lambda: lambda report, cancel: release.wait(30) and False)
    first = wv.update_in_background()
    try:
        assert first is not None and wv.update_in_background() is None
    finally:
        release.set()
        first.join(30)


def test_an_engine_update_that_hits_a_bug_says_so_in_the_log(tmp_path, monkeypatch, caplog):
    """Not only on the thread's stderr, where nobody sees it."""
    monkeypatch.setattr(wv, "ENGINE_BUILD", 2)
    _installed_build(tmp_path, monkeypatch, 1)

    def broken(report, cancel):
        raise ValueError("unexpected reply")
    monkeypatch.setattr(wv, "make_engine_download_func", lambda: broken)
    wv.update_in_background().join(30)
    assert "ValueError: unexpected reply" in caplog.text
    assert wv._update_failed_at is not None and not wv._update_running


def test_an_engine_update_that_cant_make_its_folder_says_so_in_the_log(tmp_path, monkeypatch,
                                                                       caplog):
    from tuxtalk import download_utils
    monkeypatch.setattr(wv, "ENGINE_BUILD", 2)
    _installed_build(tmp_path, monkeypatch, 1)

    def read_only(parent, name, old_names=()):
        raise PermissionError(f"Permission denied: '{parent}'")
    monkeypatch.setattr(download_utils, "download_area", read_only)
    wv.update_in_background().join(30)
    assert "update didn't finish (Permission denied" in caplog.text


def test_no_engine_update_when_checking_for_updates_at_start_is_off(tmp_path, monkeypatch):
    """Build 1 keeps working; nothing goes online."""
    from tuxtalk import config
    monkeypatch.setattr(wv, "ENGINE_BUILD", 2)
    _installed_build(tmp_path, monkeypatch, 1)
    config.save_changes(auto_check_updates=False)
    fetched = _download_build(monkeypatch)
    assert wv.update_in_background() is None and fetched == []
    assert wv.is_engine_installed("small")


def test_two_downloads_of_the_engine_at_once_both_end_installed(tmp_path, monkeypatch):
    """The tray and Preferences finishing the same download together: one
    removed the engine folder while the other moved its copy in, and that
    window said "Could not unpack the download"."""
    import threading
    from tuxtalk import download_utils
    _runtime_dir(tmp_path, monkeypatch)
    engine = tmp_path / wv._build_folder() / wv.ENGINE_NAME
    monkeypatch.setattr(wv, "_engine_dir", lambda: str(engine))
    packed = _packed_engine()
    both_downloaded = threading.Barrier(2)

    def download(url, dest, **kwargs):
        pathlib.Path(dest).write_bytes(packed)
        both_downloaded.wait(5)
        return True
    monkeypatch.setattr("tuxtalk.download_utils.download_file", download)
    # The bad timing, made likely: both inside the swap at once, unless the
    # second waits its turn and skips it.
    both_swapping = threading.Barrier(2)
    replace_folder = download_utils.replace_folder

    def swap(staging, target, old):
        try:
            both_swapping.wait(0.5)
        except threading.BrokenBarrierError:
            pass
        replace_folder(staging, target, old)
    monkeypatch.setattr(download_utils, "replace_folder", swap)
    results = []
    runs = [threading.Thread(target=lambda: results.append(
        wv.make_engine_download_func("small")(lambda *a: None, None))) for _ in range(2)]
    for run in runs:
        run.start()
    for run in runs:
        run.join(10)
    assert results == [True, True] and wv.is_engine_installed("small")


def test_an_engine_update_that_cant_move_in_keeps_the_old_engine(tmp_path, monkeypatch):
    """The old engine was deleted before the new one moved in: a move that
    failed (or a kill between the two) left no engine at all."""
    import io
    import tarfile
    from tuxtalk.engines.parakeet_name import PARAKEET_MODEL
    engine = tmp_path / wv._build_folder() / wv.ENGINE_NAME
    engine.mkdir(parents=True)
    (engine / "whisper-server").write_text("old")
    (engine / "whisper-server").chmod(0o755)
    monkeypatch.setattr(wv, "_engine_dir", lambda: str(engine))
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:gz") as tar:
        for name in ("whisper-server", "parakeet-cli", "libparakeet.so"):
            info = tarfile.TarInfo(f"{wv.ENGINE_NAME}/{name}")
            info.size, info.mode = 3, 0o755
            tar.addfile(info, io.BytesIO(b"new"))
    monkeypatch.setattr("tuxtalk.download_utils.download_file",
                        lambda url, dest, **k: pathlib.Path(dest).write_bytes(packed.getvalue()))
    real_rename, real_replace = os.rename, os.replace

    def fails_from_the_download(move):
        def moved(src, dst):
            if ".d" + os.sep in str(src):
                raise OSError(5, "Input/output error")
            move(src, dst)
        return moved
    monkeypatch.setattr(os, "rename", fails_from_the_download(real_rename))
    monkeypatch.setattr(os, "replace", fails_from_the_download(real_replace))
    assert wv.make_engine_download_func(PARAKEET_MODEL)(lambda *a: None, None) is False
    assert (engine / "whisper-server").read_text() == "old"


def test_an_engine_update_cut_off_part_way_is_put_back_though_the_download_fails(
        tmp_path, monkeypatch):
    """Killed between its renames, an update left the old engine only as
    .<name>.old; the next download swept it away before failing offline,
    and there was no engine left at all."""
    from tuxtalk.download_utils import STALE_PARTIAL_S
    from tuxtalk.engines.parakeet_name import PARAKEET_MODEL
    engine = tmp_path / wv._build_folder() / wv.ENGINE_NAME
    kept = tmp_path / wv._build_folder() / f".{wv.ENGINE_NAME}.old"
    kept.mkdir(parents=True)
    (kept / "whisper-server").write_text("old")
    (kept / "whisper-server").chmod(0o755)
    aged = time.time() - STALE_PARTIAL_S - 60
    os.utime(kept, (aged, aged))
    monkeypatch.setattr(wv, "_engine_dir", lambda: str(engine))
    monkeypatch.setattr("tuxtalk.download_utils.download_file", lambda *a, **k: False)
    assert wv.make_engine_download_func(PARAKEET_MODEL)(lambda *a: None, None) is False
    assert (engine / "whisper-server").read_text() == "old"
    assert wv.is_engine_installed("small")


def test_only_the_engines_own_kept_copy_is_put_back(tmp_path, monkeypatch):
    """Every hidden .old in the folder was renamed, a user's .notes.old to notes."""
    engine = tmp_path / wv._build_folder() / wv.ENGINE_NAME
    engine.parent.mkdir()
    (engine.parent / ".notes.old").mkdir()
    monkeypatch.setattr(wv, "_engine_dir", lambda: str(engine))
    monkeypatch.setattr("tuxtalk.download_utils.download_file", lambda *a, **k: False)
    wv.make_engine_download_func("small")(lambda *a: None, None)
    assert [p.name for p in engine.parent.iterdir()] == [".notes.old"]


def test_each_engine_build_has_its_own_asset():
    """Released versions check their build's SHA256, so a new build never
    reuses a published name: the version and build are in the file's name
    and the release tag. The names keep the talktype- prefix they were
    published under."""
    build = f"{wv.ENGINE_VERSION}-b{wv.ENGINE_BUILD}"
    assert wv.ENGINE_ASSET == f"talktype-whisper-vulkan-{build}-x64.tar.gz"
    assert wv.ENGINE_TAG == f"whisper-vulkan-{build}"
    assert wv.ENGINE_URL.endswith(f"/{wv.ENGINE_TAG}/{wv.ENGINE_ASSET}")


def test_wav_is_16_bit_mono_and_keeps_the_samples():
    audio = np.array([0.0, 0.5, -0.5, 1.5], dtype=np.float32)   # 1.5 must clip
    with wave.open(io.BytesIO(wv.wav_bytes(audio))) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000)
        samples = np.frombuffer(w.readframes(4), dtype="<i2")
    assert list(samples) == [0, 16383, -16383, 32767]


def test_multipart_carries_fields_and_the_file():
    body, content_type = wv.multipart({"language": "en"}, b"RIFFdata")
    boundary = content_type.split("boundary=")[1]
    assert body.startswith(f"--{boundary}\r\n".encode())
    assert b'name="language"\r\n\r\nen\r\n' in body
    assert b'filename="audio.wav"' in body and b"RIFFdata" in body
    assert body.endswith(f"--{boundary}--\r\n".encode())


def test_reads_the_text_from_the_reply():
    reply = {"text": " Hello there. Bye.", "segments": [
        {"text": " Hello there.", "no_speech_prob": 0.02},
        {"text": " Bye.", "no_speech_prob": 0.4}]}
    assert wv.parse_result(reply) == "Hello there. Bye."
    assert wv.parse_result({"text": " Just text "}) == "Just text"


@pytest.mark.parametrize("gpu, cpu, worth_it", [
    (0.38, 6.2, True),      # RTX 4070 Super vs Ryzen 7800X3D, large model
    (6.27, 6.18, False),    # the Ryzen's tiny built-in graphics: a tie at best
    (0.9, 1.0, False),      # 10% isn't worth an extra engine
    (0.8, 1.0, True),
])
def test_graphics_is_used_only_when_clearly_faster(gpu, cpu, worth_it):
    assert wv.graphics_is_worth_it(gpu, cpu) is worth_it


def test_speed_check_reads_whisper_cli_timings(monkeypatch):
    runs = []

    def fake_run(cmd, cancel=None, folder=None):
        runs.append(cmd)
        seconds = 6.2 if "-ng" in cmd else 0.4
        return 0, f"whisper_print_timings:    total time =  {seconds * 1000:.2f} ms\n"

    monkeypatch.setattr(wv, "_run_timed", fake_run)
    monkeypatch.setattr(wv, "model_path", lambda m: "/models/x.bin")
    assert wv.speed_check("large-v3", 1, threads=8) == (0.4, 6.2)
    assert [("-dev" in r, "-ng" in r) for r in runs] == [(True, False), (True, False), (False, True)]


def test_a_speed_check_run_takes_program_and_libraries_from_one_build(monkeypatch):
    """A new engine build unpacked mid-run gave the old program the new
    libraries, and the check failed as if the card couldn't be used."""
    builds = iter(["/engines/build-1", "/engines/build-2", "/engines/build-3"])
    monkeypatch.setattr(wv, "engine_dir", lambda: next(builds))
    runs = []

    def fake_run(cmd, cancel=None, folder=None):
        runs.append((cmd, folder))
        return 0, "whisper_print_timings:    total time =  400.00 ms\n"
    monkeypatch.setattr(wv, "_run_timed", fake_run)
    wv._time_one("/models/x.bin", [], 4)
    (cmd, folder), = runs
    assert cmd[0] == folder + "/whisper-cli" and cmd[4] == folder + "/speed-check.wav"


def test_parakeet_speed_check_uses_parakeet_cli_without_its_load_time(monkeypatch):
    """Loading onto a graphics card takes longer than onto the processor, and
    Parakeet transcribes the sample so fast that counting the load would hide
    most of the difference."""
    from tuxtalk.engines.parakeet_name import PARAKEET_MODEL
    runs = []

    def timings(load, total):
        return 0, (f"parakeet_print_timings:     load time =   {load * 1000:.2f} ms\n"
                   f"parakeet_print_timings:    total time =   {total * 1000:.2f} ms\n")

    def fake_run(cmd, cancel=None, folder=None):
        runs.append(cmd)
        return timings(0.08, 0.84) if "-ng" in cmd else timings(0.20, 0.26)

    monkeypatch.setattr(wv, "_run_timed", fake_run)
    monkeypatch.setattr(wv, "model_path", lambda m: "/models/p.bin")
    gpu, cpu = wv.speed_check(PARAKEET_MODEL, 0, threads=4)
    assert (round(gpu, 2), round(cpu, 2)) == (0.06, 0.76)
    assert all(r[0].endswith("parakeet-cli") for r in runs)


def test_stop_ends_a_speed_check_run_at_once(monkeypatch):
    """Stop on a hung graphics driver: the run is killed, not left to keep
    the chip and a core busy for minutes in the background."""
    import threading
    monkeypatch.setattr(wv, "_engine_env", lambda folder: None)
    cancel = threading.Event()
    threading.Timer(0.2, cancel.set).start()
    started = time.monotonic()
    with pytest.raises(RuntimeError, match="stopped"):
        wv._run_timed(["/bin/sleep", "30"], cancel)
    assert time.monotonic() - started < 5


def test_a_speed_check_run_goes_through_the_engine_launcher(monkeypatch):
    """So a service killed mid-check takes the run with it."""
    started = []
    real_popen = wv.subprocess.Popen

    def recording_popen(command, **k):
        started.append(command)
        return real_popen(command, **k)
    monkeypatch.setattr(wv, "_engine_env", lambda folder: None)
    monkeypatch.setattr(wv.subprocess, "Popen", recording_popen)
    wv._run_timed(["/bin/true"])
    assert started[0][1] == wv.engine_process.engine_launcher.__file__


def test_no_run_starts_after_stop(monkeypatch):
    import threading
    started = []
    monkeypatch.setattr(wv.subprocess, "Popen", lambda *a, **k: started.append(a))
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(RuntimeError, match="stopped"):
        wv._run_timed(["whisper-cli"], cancel)
    assert started == []


def test_a_finished_run_gives_its_exit_code_and_stderr(monkeypatch):
    monkeypatch.setattr(wv, "_engine_env", lambda folder: None)
    assert wv._run_timed(["/bin/sh", "-c", "echo timings >&2; exit 3"]) == (3, "timings\n")


@pytest.mark.parametrize("text, cleaned", [
    (" [BLANK_AUDIO]", ""),                                   # silence, measured
    (" [MUSIC] Okay let's go [NOISE]", "Okay let's go"),
    (" I wrote [sic] in the note", "I wrote [sic] in the note"),   # real brackets stay
])
def test_non_speech_markers_are_never_typed(text, cleaned):
    reply = {"text": text, "segments": [{"text": text, "no_speech_prob": 0.0}]}
    assert wv.parse_result(reply) == cleaned


# --- the dictation service ----------------------------------------------------

class FakeEngine(wv.VulkanWhisperModel):
    def __init__(self, model_name, device_index):
        self.model_name, self.device_index = model_name, device_index

    def transcribe(self, audio, language=None, prompt=None, limit_to=()):
        return "Thank you."


class SignOffEngine(wv.VulkanWhisperModel):
    """whisper.cpp's best-known invention from silence, with its 0.00 score."""
    def __init__(self):
        pass

    def transcribe(self, audio, language=None, prompt=None, limit_to=()):
        return "Thanks for watching!"


def _audio(voiced):
    """3 s of a quiet room, with a second of a person reading in the middle
    when *voiced* (tests/data/README.md)."""
    rng = np.random.default_rng(1)
    audio = rng.normal(0, 60, 3 * 16000)
    if voiced:
        with wave.open(str(DATA
                           / "librispeech-7902-96591-0018.wav")) as w:
            reading = np.frombuffer(w.readframes(w.getnframes()), np.int16)
        audio[16000:32000] += reading[8000:24000]
    return (audio / 32768.0).astype(np.float32)


def test_vulkan_drops_a_sign_off_invented_from_silence(monkeypatch):
    """whisper.cpp's no-speech score is 0.00 on silence, so without a stand-in
    a held key with nothing said would type "Thanks for watching!"."""
    monkeypatch.setattr(engine, "model", SignOffEngine(), raising=False)
    assert engine.transcribe(_audio(voiced=False), "en") is None


def test_vulkan_keeps_a_sign_off_said_aloud(monkeypatch):
    monkeypatch.setattr(engine, "model", SignOffEngine(), raising=False)
    assert engine.transcribe(_audio(voiced=True), "en") == "Thanks for watching!"


def _settings(**kw):
    from tuxtalk.config import Settings
    return Settings(**{"model": "small", "device": "vulkan", **kw})


def test_service_runs_whisper_on_the_amd_or_intel_chip(monkeypatch):
    """And brings an earlier engine build up to date once it runs."""
    updates = []
    monkeypatch.setattr(wv, "is_installed", lambda m: True)
    monkeypatch.setattr(wv, "find_device", lambda wanted: 1)
    monkeypatch.setattr(wv, "VulkanWhisperModel", FakeEngine)
    monkeypatch.setattr(wv, "update_in_background", lambda: updates.append(1))
    model = engine.build(_settings())
    assert isinstance(model, FakeEngine) and (model.model_name, model.device_index) == ("small", 1)
    assert updates == [1]


def test_service_falls_back_to_the_processor_when_the_engine_is_missing(monkeypatch):
    loaded, told = [], []
    monkeypatch.setattr(wv, "is_installed", lambda m: False)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: told.append(a))
    monkeypatch.setattr("tuxtalk.engines.model_helper.download_model_with_progress",
                        lambda model, device, compute_type, **k: loaded.append(device) or "cpu-model")
    settings = _settings()
    assert engine.build(settings) == "cpu-model"
    assert loaded == ["cpu"] and told
    assert settings.device == "vulkan"        # the user's choice is not overwritten


def test_parakeet_never_uses_the_whisper_engine(monkeypatch):
    from tuxtalk.engines.parakeet_name import PARAKEET_MODEL
    monkeypatch.setattr(wv, "VulkanWhisperModel", lambda *a: pytest.fail("used the Whisper engine"))
    monkeypatch.setattr(wv, "is_installed", lambda m: False)
    monkeypatch.setattr("tuxtalk.engines.model_helper.download_model_with_progress",
                        lambda model, device, compute_type, **k: "parakeet-model")
    assert engine.build(_settings(model=PARAKEET_MODEL)) == "parakeet-model"


class FakeParakeetGpu:
    on_processor = False

    def __init__(self, device_index, on_fallback=None, on_return=None):
        self.device_index = device_index
        self.on_fallback = on_fallback
        self.on_return = on_return

    def recognize(self, audio):
        return "Hello there."


def test_service_runs_parakeet_on_the_graphics_chip(monkeypatch):
    """And brings an earlier engine build up to date once it runs."""
    from tuxtalk.engines import parakeet_gpu
    from tuxtalk.engines.parakeet_name import PARAKEET_MODEL
    updates = []
    monkeypatch.setattr(wv, "is_installed", lambda m: True)
    monkeypatch.setattr(wv, "find_device", lambda wanted: 0)
    monkeypatch.setattr(parakeet_gpu, "ParakeetGpuModel", FakeParakeetGpu)
    monkeypatch.setattr(wv, "update_in_background", lambda: updates.append(1))
    model = engine.build(_settings(model=PARAKEET_MODEL))
    assert isinstance(model, FakeParakeetGpu) and model.device_index == 0
    assert model.on_fallback is engine.processor_took_over      # the menus follow a move
    assert model.on_return is engine.card_took_back
    assert updates == [1]


def test_parakeet_on_vulkan_without_its_files_quietly_uses_the_processor(monkeypatch):
    """Someone on 0.13.1 with Vulkan as the device and Parakeet as the model
    has never downloaded Parakeet's graphics files. They keep the processor,
    as before, without a warning at every start."""
    from tuxtalk.engines import parakeet_gpu
    from tuxtalk.engines.parakeet_name import PARAKEET_MODEL
    told = []
    monkeypatch.setattr(wv, "is_installed", lambda m: False)
    monkeypatch.setattr(parakeet_gpu, "ParakeetGpuModel",
                        lambda *a, **k: pytest.fail("started the helper"))
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: told.append(a))
    monkeypatch.setattr("tuxtalk.engines.model_helper.download_model_with_progress",
                        lambda model, device, compute_type, **k: f"parakeet-on-{device}")
    assert engine.build(_settings(model=PARAKEET_MODEL)) == "parakeet-on-cpu"
    assert told == []


def test_parakeet_falls_back_to_the_processor_when_the_helper_fails(monkeypatch):
    from tuxtalk.engines import parakeet_gpu
    from tuxtalk.engines.parakeet_name import PARAKEET_MODEL
    told = []

    def broken(device_index, on_fallback=None, on_return=None):
        raise RuntimeError("driver said no")

    monkeypatch.setattr(wv, "is_installed", lambda m: True)
    monkeypatch.setattr(wv, "find_device", lambda wanted: 0)
    monkeypatch.setattr(parakeet_gpu, "ParakeetGpuModel", broken)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: told.append(a))
    monkeypatch.setattr("tuxtalk.engines.model_helper.download_model_with_progress",
                        lambda model, device, compute_type, **k: f"parakeet-on-{device}")
    settings = _settings(model=PARAKEET_MODEL)
    assert engine.build(settings) == "parakeet-on-cpu"
    assert told and settings.device == "vulkan"


def test_parakeet_on_the_graphics_chip_transcribes(monkeypatch):
    from tuxtalk.engines import parakeet_gpu
    gpu = parakeet_gpu.ParakeetGpuModel.__new__(parakeet_gpu.ParakeetGpuModel)
    gpu.on_processor = False
    monkeypatch.setattr(parakeet_gpu.ParakeetGpuModel, "recognize", lambda self, a: "Hello there.")
    monkeypatch.setattr(engine, "model", gpu, raising=False)
    assert engine.transcribe(np.zeros(16000, dtype=np.float32), None) == "Hello there."


def test_a_thank_you_said_aloud_is_kept(monkeypatch):
    """whisper.cpp's no-speech score read 0.95 for a real "Thank you.", so
    it's never used: the recording has speech in it, and the words stay.
    Silence has its own test."""
    monkeypatch.setattr(engine, "model", FakeEngine("small", 1), raising=False)
    assert engine.transcribe(_audio(voiced=True), "en") == "Thank you."


# --- first-run setup: the light choice for NVIDIA ---------------------------------

def test_first_run_model_download_is_skipped_when_already_there(monkeypatch):
    from tuxtalk.first_run import setup as fr
    monkeypatch.setattr(wv, "is_engine_installed", lambda *a: True)
    monkeypatch.setattr(wv, "model_path", lambda m: "/models/x.bin")
    assert fr._download_vulkan_model_first_run("small") == (True, False)


def test_first_run_parakeet_on_vulkan_fetches_an_engine_that_can_run_it(monkeypatch):
    """An engine without Parakeet (whisper.cpp 1.9.4's build 1) is fetched
    again with the model."""
    from tuxtalk.first_run import setup as fr
    import tuxtalk.ui.download_progress_dialog as dpd
    added = []

    class Dialog:
        def __init__(self, **kw): pass
        def add_task(self, task): added.append(task.name)
        def run(self): return {}

    monkeypatch.setattr(wv, "is_engine_installed", lambda *a: not a or a[0] != "parakeet-v3")
    monkeypatch.setattr(wv, "model_path", lambda m: None)
    monkeypatch.setattr(dpd, "UnifiedDownloadDialog", Dialog)
    assert fr._download_vulkan_model_first_run("parakeet-v3") == (False, False)  # not cancelled
    assert added == ["Graphics engine", "Speech model"]


def test_first_run_vulkan_download_reports_a_cancel(monkeypatch):
    from tuxtalk.first_run import setup as fr
    import tuxtalk.ui.download_progress_dialog as dpd

    class Dialog:
        def __init__(self, **kw): pass
        def add_task(self, task): pass
        def run(self):
            return {"Speech model": {"success": False, "cancelled": True, "completed": False}}

    monkeypatch.setattr(wv, "is_engine_installed", lambda *a: True)
    monkeypatch.setattr(wv, "model_path", lambda m: None)
    monkeypatch.setattr(dpd, "UnifiedDownloadDialog", Dialog)
    assert fr._download_vulkan_model_first_run("small") == (False, True)


def test_first_run_vulkan_uses_the_preferences_speed_check(monkeypatch):
    """First run times Vulkan before switching to it, so weak built-in
    graphics can't end up slower than the processor."""
    from tuxtalk.first_run import setup as fr
    seen = []
    monkeypatch.setattr("tuxtalk.engines.vulkan_setup_dialogs.run_speed_check",
                        lambda parent, model: seen.append(model) or False)
    assert fr._vulkan_speed_check_first_run("parakeet-v3") is False
    assert seen == ["parakeet-v3"]


def test_first_run_speed_check_error_keeps_the_processor(monkeypatch):
    from tuxtalk.first_run import setup as fr

    def boom(parent, model):
        raise RuntimeError("no Vulkan device")

    monkeypatch.setattr("tuxtalk.engines.vulkan_setup_dialogs.run_speed_check", boom)
    assert fr._vulkan_speed_check_first_run("small") is False


@pytest.mark.parametrize("times,slower", [((1.0, 5.0), False), ((5.0, 1.0), True)])
def test_speed_check_remembers_which_won(monkeypatch, times, slower):
    """engines/recommend.py must not keep proposing a slower chip."""
    from tuxtalk.engines import vulkan_setup_dialogs as vsd
    saved = {}
    cfg = types.SimpleNamespace(vulkan_slower=not slower, graphics_card="")
    monkeypatch.setattr(vsd.wv, "find_device", lambda wanted: 0)
    monkeypatch.setattr(vsd.wv, "speed_check", lambda model, dev, cancel: times)
    monkeypatch.setattr(vsd, "message", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.config.load_config", lambda: cfg)
    monkeypatch.setattr("tuxtalk.config.save_changes",
                        lambda **c: saved.update(slower=c["vulkan_slower"]))
    monkeypatch.setattr(vsd, "_wait_dialog", lambda parent, work: work())
    vsd.run_speed_check(None, "small")
    assert saved == {"slower": slower}


@pytest.mark.parametrize("card,saved,timed", [
    ("AMD Radeon RX 7900 XTX", "", "AMD Radeon RX 7900 XTX"),
    (None, "NVIDIA GeForce RTX 5090", "NVIDIA GeForce RTX 5090"),
])
def test_the_speed_check_times_the_picked_card(monkeypatch, card, saved, timed):
    """Preferences passes the card it shows; first run and the tray, the saved one."""
    from tuxtalk.engines import vulkan_setup_dialogs as vsd
    asked = []
    cfg = types.SimpleNamespace(vulkan_slower=False, graphics_card=saved)
    monkeypatch.setattr(vsd.wv, "find_device", lambda wanted: asked.append(wanted) or 0)
    monkeypatch.setattr(vsd.wv, "speed_check", lambda model, dev, cancel: (1.0, 5.0))
    monkeypatch.setattr(vsd, "message", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.config.load_config", lambda: cfg)
    monkeypatch.setattr(vsd, "_wait_dialog", lambda parent, work: work())
    vsd.run_speed_check(None, "small", card)
    assert asked == [timed]


# --- the server process ------------------------------------------------------

# A stand-in whisper-server: /health answers once it is up, /inference
# answers with fixed text, or with an error when started with FAKE_FAIL_INFERENCE
# in its environment (so the warm-up fails); FAKE_FAIL_START makes it print
# that and end at once. Like whisper-server, it serves its routes only under
# its --request-path, and like engine build 2, /inference only with the key
# in its WHISPER_API_KEY.
FAKE_SERVER = '''
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
port = int(sys.argv[sys.argv.index("--port") + 1])
prefix = sys.argv[sys.argv.index("--request-path") + 1]
key = os.environ.get("WHISPER_API_KEY")
fail = os.environ.get("FAKE_FAIL_INFERENCE") == "1"
if os.environ.get("FAKE_FAIL_START"):
    sys.exit(os.environ["FAKE_FAIL_START"])
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def do_GET(self):
        if self.path != prefix + "/health":
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        if self.path != prefix + "/inference":
            self.send_response(404); self.end_headers(); return
        if key and self.headers.get("Authorization") != "Bearer " + key:
            self.send_response(401); self.end_headers(); return
        if fail:
            self.send_response(500); self.end_headers(); return
        body = json.dumps({"text": "hello", "segments": []}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
HTTPServer(("127.0.0.1", port), H).serve_forever()
'''


@pytest.fixture
def fake_server(tmp_path, monkeypatch):
    import sys
    script = tmp_path / "whisper-server"
    script.write_text(f"#!{sys.executable}\n" + FAKE_SERVER)
    script.chmod(0o755)
    monkeypatch.setattr(wv, "engine_dir", lambda: str(tmp_path))
    monkeypatch.setattr(wv, "model_path", lambda name: "model.bin")
    monkeypatch.setattr(wv.engine_process, "kill_orphans", lambda *a, **k: 0)
    return monkeypatch


def test_a_restarted_server_outlives_the_short_lived_thread_that_restarted_it(fake_server):
    """The server dies with the thread that started it. A restart from a
    dictation thread that then ends must leave a server that keeps working."""
    import threading
    model = wv.VulkanWhisperModel("small", 0, threads=1)
    try:
        model._proc.kill()
        model._proc.wait()
        results = []
        t = threading.Thread(target=lambda: results.append(model.transcribe(np.zeros(16000, np.float32))))
        t.start()
        t.join(30)                                # restarted the server, then ended
        assert not t.is_alive()
        assert results == ["hello"]
        restarted = model._proc
        time.sleep(0.3)
        assert restarted.poll() is None            # still running
        assert model.transcribe(np.zeros(16000, np.float32)) == "hello"
        assert model._proc is restarted            # no second restart
    finally:
        model.close()


def test_the_graphics_engine_starts_through_the_engine_launcher(fake_server, monkeypatch):
    """So it dies with the service (test_engine_parent_death)."""
    started = []
    real_popen = wv.subprocess.Popen

    def recording_popen(command, **k):
        started.append((command, k))
        return real_popen(command, **k)
    monkeypatch.setattr(wv.subprocess, "Popen", recording_popen)
    model = wv.VulkanWhisperModel("small", 0, threads=1)
    try:
        command, kwargs = started[0]
        assert command[1] == wv.engine_process.engine_launcher.__file__
        assert "preexec_fn" not in kwargs
    finally:
        model.close()


def test_the_graphics_engines_routes_sit_behind_a_random_path(fake_server, monkeypatch):
    """For engine build 1, which runs until build 2 has downloaded: it takes
    no key, and its /load route loads any model file it's given the path
    of. A web page can post a form to 127.0.0.1, but can't guess a random
    path in front of every route."""
    started = []
    real_popen = wv.subprocess.Popen
    monkeypatch.setattr(wv.subprocess, "Popen",
                        lambda command, **k: started.append(command) or real_popen(command, **k))
    paths = []
    for _ in range(2):
        model = wv.VulkanWhisperModel("small", 0, threads=1)     # its warm-up dictated
        try:
            paths.append(started[-1][started[-1].index("--request-path") + 1])
        finally:
            model.close()
    assert all(len(path) > 30 for path in paths) and paths[0] != paths[1]


def test_other_users_and_web_pages_cant_send_the_graphics_engine_audio(fake_server,
                                                                      monkeypatch):
    """Another user's program could read the port and path on the command
    line and send it audio, and through engine build 1's /load route load
    any file as a model. The key is new at every start and never on the
    command line, which every user can read. What the real server does
    without it, scripts/vulkan-engine-check.sh checks at every engine build."""
    import urllib.error
    import urllib.request
    started = []
    real_popen = wv.subprocess.Popen
    monkeypatch.setattr(wv.subprocess, "Popen",
                        lambda command, **k: started.append((command, k["env"]))
                        or real_popen(command, **k))
    keys = []
    for _ in range(2):
        model = wv.VulkanWhisperModel("small", 0, threads=1)     # its warm-up dictated
        try:
            command, env = started[-1]
            keys.append(env["WHISPER_API_KEY"])
            assert len(keys[-1]) >= 32 and not any(keys[-1] in arg for arg in command)
            body, content_type = wv.multipart(wv.request_fields("en"), wv.wav_bytes(np.zeros(160)))
            request = urllib.request.Request(
                f"http://127.0.0.1:{model._port}{model._path}/inference", data=body,
                headers={"Content-Type": content_type})
            with pytest.raises(urllib.error.HTTPError, match="401"):
                wv.engine_process.open_local(request, timeout=10)
        finally:
            model.close()
    assert keys[0] != keys[1]


def test_the_device_check_runs_one_builds_program_with_its_own_libraries(tmp_path,
                                                                        monkeypatch):
    """An update landing between choosing the program and choosing its
    libraries mixed two builds, and dictation went to the processor."""
    import sys
    builds = [tmp_path / "build-1", tmp_path / "build-2"]
    for build in builds:
        build.mkdir()
        server = build / "whisper-server"
        server.write_text(f"#!{sys.executable}\nimport os, sys\n"
                          f"if os.environ.get('LD_LIBRARY_PATH') == {str(build)!r}:\n"
                          f"    sys.stderr.write({REAL_DEVICE_LIST!r})\n")
        server.chmod(0o755)
    chosen = iter([str(builds[0]), str(builds[1])])
    monkeypatch.setattr(wv, "engine_dir", lambda: next(chosen))     # updated after one look
    assert wv.find_device("") == 0


def test_orphaned_servers_of_every_build_are_looked_for(monkeypatch):
    """An earlier build's orphan keeps its path after an update removed
    its folder."""
    looked = []
    monkeypatch.setattr(wv, "ENGINE_BUILD", 2)
    monkeypatch.setattr(wv.engine_process, "processes_of", lambda path: looked.append(path) or [])
    wv._kill_orphaned_servers()
    builds = [os.path.basename(os.path.dirname(os.path.dirname(path))) for path in looked]
    assert builds == [wv.ENGINE_VERSION, f"{wv.ENGINE_VERSION}-b2"]


def test_a_server_that_ends_at_start_says_what_it_printed(fake_server, monkeypatch):
    """Its messages went nowhere: the log said only that it stopped."""
    monkeypatch.setenv("FAKE_FAIL_START", "no Vulkan device found")
    with pytest.raises(RuntimeError, match="exit code 1: no Vulkan device found"):
        wv.VulkanWhisperModel("small", 0, threads=1)


def test_a_failed_warm_up_stops_the_server(fake_server, monkeypatch):
    """A failed warm-up must not leave whisper-server holding the model in
    graphics memory for the whole session."""
    monkeypatch.setenv("FAKE_FAIL_INFERENCE", "1")
    started = []
    real_popen = wv.subprocess.Popen

    def recording_popen(*a, **k):
        started.append(real_popen(*a, **k))
        return started[-1]
    monkeypatch.setattr(wv.subprocess, "Popen", recording_popen)
    with pytest.raises(OSError):           # the server's error reply (HTTPError)
        wv.VulkanWhisperModel("small", 0, threads=1)
    assert started and started[0].poll() is not None
