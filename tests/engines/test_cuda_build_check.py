"""CUDA is offered only where the speech library can use it.

A distro-packaged TuxTalk (install type "system", such as an AUR package) may
run a CTranslate2 compiled without CUDA. There, even with an NVIDIA card and
CUDA's libraries installed, Preferences must not offer CUDA, a saved "cuda"
shows as the processor, a backup with CUDA restores onto another device, and
System check doesn't send the user to pick CUDA. A source install's venv,
made with --system-site-packages, may use the distro's CTranslate2 the same
way. Every other install runs PyPI's CTranslate2, which has CUDA, and is never
checked.
"""
import os
import subprocess
from types import SimpleNamespace

try:
    import tomllib
except ImportError:
    import toml as tomllib

import pytest

from conftest import FakeCombo
from tuxtalk import config, kept_answers, settings_backup
from tuxtalk.service import engine
from tuxtalk.engines import cuda_helper
from tuxtalk.install import installation
from tuxtalk.prefs import speech as prefs_speech
from tuxtalk.prefs.prefs import PreferencesWindow
from tuxtalk.prefs.speech import SpeechSection
from tuxtalk.prefs.system_check import SystemCheck


@pytest.fixture(autouse=True)
def fresh_answers(monkeypatch):
    """Each test asks afresh: both answers are cached for the whole run."""
    monkeypatch.setattr(cuda_helper, "_cuda_build", None)
    monkeypatch.setattr(cuda_helper, "_unanswered", 0)
    installation.system_package.cache_clear()
    yield
    installation.system_package.cache_clear()


def _answer(text):
    return lambda argv, **kw: subprocess.CompletedProcess(argv, 0, stdout=text, stderr="")


# --- the check itself ----------------------------------------------------------

def test_a_ctranslate2_built_without_cuda_is_seen():
    assert cuda_helper.probe_ctranslate2_cuda(run=_answer("no-cuda\n")) is False


def test_a_cuda_build_counts_even_with_no_card_now():
    assert cuda_helper.probe_ctranslate2_cuda(run=_answer("cuda\n")) is True


def test_a_check_that_hangs_gives_no_answer():
    def hang(argv, **kw):
        raise subprocess.TimeoutExpired(argv, kw["timeout"])
    assert cuda_helper.probe_ctranslate2_cuda(run=hang) is None


def test_a_check_that_fails_gives_no_answer():
    def crashed(argv, **kw):
        return subprocess.CompletedProcess(argv, 1, stdout="",
                                           stderr="ModuleNotFoundError: ctranslate2")
    assert cuda_helper.probe_ctranslate2_cuda(run=crashed) is None


def test_a_check_that_never_answers_is_tried_twice_then_left(monkeypatch):
    """A CTranslate2 whose import hangs held Preferences up to 10 s at every
    question about CUDA; after a second try without an answer it's no CUDA
    for as long as TuxTalk runs."""
    probes = []
    monkeypatch.setattr(installation, "get_install_type", lambda: "system")
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda",
                        lambda **kw: probes.append(1))
    assert [cuda_helper.ctranslate2_has_cuda() for _ in range(4)] == [False] * 4
    assert len(probes) == 2


def test_a_check_without_an_answer_offers_no_cuda_now_and_asks_again_next_time(monkeypatch):
    """A check that timed out at a busy login doesn't hide a working CUDA
    for as long as TuxTalk runs; a clean answer is kept."""
    answers = [None, True]
    monkeypatch.setattr(installation, "get_install_type", lambda: "system")
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda", lambda **kw: answers.pop(0))
    assert cuda_helper.ctranslate2_has_cuda() is False
    assert cuda_helper.ctranslate2_has_cuda() is True
    assert cuda_helper.ctranslate2_has_cuda() is True and answers == []


def _next_run(monkeypatch):
    """What a new Preferences or service starts with: nothing in memory."""
    monkeypatch.setattr(cuda_helper, "_cuda_build", None)
    monkeypatch.setattr(cuda_helper, "_unanswered", 0)
    installation.system_package.cache_clear()


def test_a_new_preferences_doesnt_wait_for_the_check_again(monkeypatch):
    """The check holds GTK's thread for a second or two (up to 10 s) on a
    distro package with an NVIDIA card; its answer is kept on disk."""
    probes = []
    monkeypatch.setattr(installation, "get_install_type", lambda: "system")
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda",
                        lambda: probes.append(1) or False)
    assert cuda_helper.ctranslate2_has_cuda() is False
    _next_run(monkeypatch)
    assert cuda_helper.ctranslate2_has_cuda() is False
    assert len(probes) == 1


def test_an_updated_speech_library_is_checked_again(monkeypatch):
    """A distro update can bring a CTranslate2 built with CUDA."""
    answers = [False, True]
    library = {"changed": 1}
    monkeypatch.setattr(installation, "get_install_type", lambda: "system")
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda", lambda: answers.pop(0))
    monkeypatch.setattr(cuda_helper, "_ctranslate2_key",
                        lambda: ["/usr/bin/python3", "/usr/lib/ctranslate2", library["changed"]])
    assert cuda_helper.ctranslate2_has_cuda() is False
    _next_run(monkeypatch)
    library["changed"] = 2
    assert cuda_helper.ctranslate2_has_cuda() is True


def test_a_check_without_an_answer_is_asked_again_next_run(monkeypatch):
    answers = [None, True]
    monkeypatch.setattr(installation, "get_install_type", lambda: "system")
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda", lambda: answers.pop(0))
    assert cuda_helper.ctranslate2_has_cuda() is False
    _next_run(monkeypatch)
    assert cuda_helper.ctranslate2_has_cuda() is True


def test_the_package_owning_tuxtalk_is_asked_of_pacman_once(monkeypatch):
    """pacman -Qqo (up to 5 s) named the package for Preferences' update line
    at every start."""
    asked = []
    monkeypatch.setattr(installation, "get_install_type", lambda: "system")
    monkeypatch.setattr(installation, "_owning_package",
                        lambda path: asked.append(path) or "tuxtalk")
    assert installation.system_package() == "tuxtalk"
    _next_run(monkeypatch)
    assert installation.system_package() == "tuxtalk"
    assert len(asked) == 1


def test_a_damaged_file_of_kept_answers_only_means_asking_again(monkeypatch):
    monkeypatch.setattr(installation, "get_install_type", lambda: "system")
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda", lambda: True)
    os.makedirs(config.get_data_dir(), exist_ok=True)
    with open(os.path.join(config.get_data_dir(), kept_answers.FILE_NAME), "w") as f:
        f.write("{not json")
    assert cuda_helper.ctranslate2_has_cuda() is True


def test_the_check_never_wakes_the_graphics_card():
    seen = {}

    def run(argv, **kw):
        seen.update(kw["env"])
        return _answer("cuda\n")(argv)
    cuda_helper.probe_ctranslate2_cuda(run=run)
    assert seen["CUDA_VISIBLE_DEVICES"] == ""


def test_the_check_asks_the_python_tuxtalk_runs_on():
    argvs = []
    cuda_helper.probe_ctranslate2_cuda(run=lambda argv, **kw: argvs.append(argv)
                                       or _answer("cuda\n")(argv), python="/usr/bin/python3")
    assert argvs[0][:2] == ["/usr/bin/python3", "-c"]


def test_the_check_finds_a_ctranslate2_from_pip_user_but_none_in_the_current_folder():
    """Not isolated, so it sees the user's site and PYTHONPATH as TuxTalk
    does; run in /, so a ctranslate2.py where TuxTalk was started can't
    answer for the real one."""
    calls = []
    cuda_helper.probe_ctranslate2_cuda(run=lambda argv, **kw: calls.append((argv, kw))
                                       or _answer("cuda\n")(argv))
    argv, kw = calls[0]
    assert "-I" not in argv and "-s" not in argv
    assert kw["cwd"] == "/"


def _no_probe(**kw):
    raise AssertionError("only a system install is checked")


@pytest.mark.parametrize("kind", ["appimage", "aur", "deb", "rpm", "package", "flatpak",
                                  "dev"])
def test_only_a_system_install_is_checked(monkeypatch, kind):
    monkeypatch.setattr(installation, "get_install_type", lambda: kind)
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda", _no_probe)
    assert cuda_helper.ctranslate2_has_cuda() is True


def _source_install_with_ctranslate2_tagged(monkeypatch, tag):
    """A source install whose Python finds a CTranslate2 installed from a
    wheel with *tag* (PyPI's say manylinux; a distro's build or pip's own
    compile say linux_x86_64)."""
    monkeypatch.setattr(installation, "get_install_type", lambda: "source")
    wheel = SimpleNamespace(read_text=lambda name: f"Wheel-Version: 1.0\nTag: {tag}\n")
    monkeypatch.setattr(cuda_helper.metadata, "distribution",
                        lambda name: wheel if name == "ctranslate2" else None)


def test_a_source_install_running_pypis_ctranslate2_is_never_checked(monkeypatch):
    _source_install_with_ctranslate2_tagged(monkeypatch, "cp314-cp314-manylinux_2_27_x86_64")
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda", _no_probe)
    assert cuda_helper.ctranslate2_has_cuda() is True


def test_a_source_install_using_the_distros_ctranslate2_is_checked(monkeypatch):
    """pip keeps the system's CTranslate2 when its version meets the pin, in a
    venv made with --system-site-packages or installing into /usr/local, and
    the distro may have built it without CUDA."""
    _source_install_with_ctranslate2_tagged(monkeypatch, "cp314-cp314-linux_x86_64")
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda", lambda **kw: False)
    assert cuda_helper.ctranslate2_has_cuda() is False


def test_a_source_install_without_ctranslate2_is_checked(monkeypatch):
    def missing(name):
        raise cuda_helper.metadata.PackageNotFoundError(name)
    monkeypatch.setattr(installation, "get_install_type", lambda: "source")
    monkeypatch.setattr(cuda_helper.metadata, "distribution", missing)
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda", lambda **kw: None)
    assert cuda_helper.ctranslate2_has_cuda() is False


def test_the_real_check_finds_cuda_in_pypis_ctranslate2():
    """The probe script itself, run for real: a typo in it would read as "no
    CUDA" and hide CUDA from every install that is checked. A distro's
    CTranslate2, perhaps built without CUDA, must still get a clean answer."""
    pytest.importorskip("ctranslate2")
    answer = cuda_helper.probe_ctranslate2_cuda()
    if not cuda_helper.pypis_ctranslate2():
        assert answer in (True, False)
        pytest.skip("not PyPI's CTranslate2, which may be built without CUDA")
    assert answer is True


def test_a_system_install_is_checked_once(monkeypatch):
    probes = []
    monkeypatch.setattr(installation, "get_install_type", lambda: "system")
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda",
                        lambda **kw: probes.append(1) or False)
    assert cuda_helper.ctranslate2_has_cuda() is False
    assert cuda_helper.ctranslate2_has_cuda() is False
    assert probes == [1]


# --- Preferences ---------------------------------------------------------------

@pytest.fixture
def without_cuda_build(monkeypatch):
    """A system install whose CTranslate2 was built without CUDA."""
    monkeypatch.setattr(installation, "get_install_type", lambda: "system")
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda", lambda **kw: False)


@pytest.fixture
def prefs_on_nvidia_without_cuda_build(tmp_path, monkeypatch, without_cuda_build):
    """The Speech section of Preferences, saved on CUDA, on an NVIDIA computer
    with the system's CUDA libraries installed and Vulkan offered."""
    cfg = tmp_path / "config.toml"
    cfg.write_text('device = "cuda"\nbeeps = true\n')
    monkeypatch.setattr("tuxtalk.config.CONFIG_PATH", str(cfg))
    opened = {"device": "cuda", "beeps": True, "model": "small", "language_mode": "auto"}
    win = SimpleNamespace(config=dict(opened), _config_at_open=dict(opened),
                          cuda_files_present=lambda: True, has_nvidia=lambda: True,
                          vulkan_offered=lambda: True)
    win.cuda_ready = lambda: PreferencesWindow.cuda_ready(win)
    win.cuda_offered = lambda: PreferencesWindow.cuda_offered(win)
    win.show_without_saving = lambda key, value: PreferencesWindow.show_without_saving(
        win, key, value)
    section = SimpleNamespace(win=win, config=win.config, window=None,
                              device_combo=FakeCombo())
    SpeechSection._fill_device_options(section)
    return section


def test_device_lists_no_cuda_where_the_speech_library_cant_use_it(
        prefs_on_nvidia_without_cuda_build):
    assert prefs_on_nvidia_without_cuda_build.device_combo.ids == ["cpu", "vulkan"]


def test_a_saved_cuda_shows_as_cpu_there_and_stays_saved(prefs_on_nvidia_without_cuda_build):
    section = prefs_on_nvidia_without_cuda_build
    assert section.device_combo.active == "cpu"

    section.config["beeps"] = False                 # the user's only change
    assert PreferencesWindow.save_config(section.win) is True
    with open(config.CONFIG_PATH) as f:
        assert tomllib.loads(f.read())["device"] == "cuda"


def test_large_v3_there_is_offered_through_vulkan(prefs_on_nvidia_without_cuda_build,
                                                  monkeypatch):
    section = prefs_on_nvidia_without_cuda_build
    asked, switched = [], []
    monkeypatch.setattr(prefs_speech, "show_message",
                        lambda parent, kind, title, text="", buttons=None, keep_above=False:
                        asked.append(text) or prefs_speech.Gtk.ResponseType.OK)
    from tuxtalk.engines import vulkan_setup_dialogs
    monkeypatch.setattr(vulkan_setup_dialogs, "choose_light_or_full",
                        lambda parent, model: pytest.fail("CUDA offered as Full"))
    section._switch_to_vulkan_for_model = (
        lambda model, confirm=True: switched.append((model, confirm)))

    SpeechSection._set_up_large_v3(section)

    assert asked and asked[0].startswith("Large-v3 can run on your graphics card through Vulkan.")
    assert switched == [("large-v3", False)]


def test_large_v3_there_reads_as_running_through_vulkan(prefs_on_nvidia_without_cuda_build):
    assert (SpeechSection._large_v3_text(prefs_on_nvidia_without_cuda_build)
            == "large-v3 — Whisper's best, on your graphics card (Vulkan)")


def test_picking_large_v3_there_sets_it_up_rather_than_confirming_3_gb(
        prefs_on_nvidia_without_cuda_build):
    section = prefs_on_nvidia_without_cuda_build
    section.config["device"] = "cpu"
    done = []
    section._updating_model = False
    section._last_selected_model = "small"
    section.set_choice = lambda key, value: done.append(("back to", value))
    section._set_up_large_v3 = lambda: done.append("set up")
    section._confirm_large_v3_download = lambda: done.append("3 GB?") or True
    section._choose_model = lambda model: done.append(("chosen", model))
    combo = SimpleNamespace(popdown=lambda: None, get_active_id=lambda: "large-v3")

    SpeechSection._on_model_changed(section, combo)

    assert done == [("back to", "small"), "set up"]


def test_large_v3_there_without_vulkan_says_the_speech_library_cant_use_cuda(
        monkeypatch, without_cuda_build):
    win = SimpleNamespace(cuda_files_present=lambda: True, has_nvidia=lambda: True,
                          vulkan_offered=lambda: False)
    win.cuda_ready = lambda: PreferencesWindow.cuda_ready(win)
    win.cuda_offered = lambda: PreferencesWindow.cuda_offered(win)
    assert (SpeechSection._large_v3_text(SimpleNamespace(win=win))
            == "large-v3 — needs CUDA, which the speech library installed here can't use")


def test_a_cuda_build_still_lists_cuda_on_nvidia(monkeypatch):
    """Every other install type: as before, CUDA is listed on NVIDIA."""
    monkeypatch.setattr(installation, "get_install_type", lambda: "appimage")
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda", _no_probe)
    win = SimpleNamespace(config={"device": "cuda", "model": "small"},
                          cuda_files_present=lambda: True, has_nvidia=lambda: True,
                          vulkan_offered=lambda: True)
    win.cuda_ready = lambda: PreferencesWindow.cuda_ready(win)
    win.cuda_offered = lambda: PreferencesWindow.cuda_offered(win)
    section = SimpleNamespace(win=win, config=win.config, device_combo=FakeCombo())
    SpeechSection._fill_device_options(section)
    assert section.device_combo.ids == ["cpu", "cuda", "vulkan"]
    assert section.device_combo.active == "cuda"


# --- backups and System check --------------------------------------------------

def test_a_backup_with_cuda_restores_onto_another_device_there(monkeypatch, without_cuda_build):
    monkeypatch.setattr(cuda_helper, "detect_nvidia_gpu", lambda: "NVIDIA GeForce RTX 4070")
    assert settings_backup._lacks("cuda") is not None


def test_the_restore_note_there_blames_the_speech_library_not_the_card(
        tmp_path, monkeypatch, without_cuda_build):
    """nvidia-smi is asked once for it, not again for the note's words."""
    asked = []
    monkeypatch.setattr(cuda_helper, "detect_nvidia_gpu",
                        lambda: asked.append(1) or "NVIDIA GeForce RTX 4070")
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.toml"))
    notes = []
    text = settings_backup._fit_here('device = "cuda"\n', notes)
    assert 'device = "cpu"' in text
    assert notes == ["The backup uses CUDA, which the speech library installed here "
                     "can't use, so the Device stays on CPU."]
    assert len(asked) == 1


def test_a_saved_cuda_there_loads_on_the_processor_without_a_cuda_notice(
        monkeypatch, without_cuda_build):
    """Not loaded on CUDA first: that fails, then says "choose the device
    again to try the graphics card", where Preferences lists no CUDA."""
    from tuxtalk.engines import model_helper
    monkeypatch.setattr(cuda_helper, "has_cuda_libraries", lambda: True)
    loaded, notes = [], []
    monkeypatch.setattr(model_helper, "download_model_with_progress",
                        lambda *a, **k: loaded.append(k.get("device")) or object())
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: notes.append(a))
    engine.build(SimpleNamespace(model="small", device="cuda"))
    assert loaded == ["cpu"] and notes == []


def test_large_v3_there_runs_as_medium_rather_than_on_the_processor(
        monkeypatch, without_cuda_build):
    monkeypatch.setattr(cuda_helper, "has_cuda_libraries", lambda: True)
    notes = []
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, body: notes.append(body))
    cfg = SimpleNamespace(model="large-v3", device="cuda")
    engine.guard_large_v3_without_cuda(cfg)
    assert cfg.model == "medium"
    assert notes and "speech library installed here can't use" in notes[0]


class FakeLabel:
    def __init__(self):
        self.text = ""

    def set_markup(self, markup):
        self.text = markup

    def set_text(self, text):
        self.text = text


def _system_check(vulkan, device="cpu"):
    """System check's graphics card lines on an NVIDIA computer, *vulkan*
    offered there or not, dictating on *device*."""
    check = SimpleNamespace(win=SimpleNamespace(nvidia_gpu=lambda: "NVIDIA GeForce RTX 4070",
                                                vulkan_offered=lambda: vulkan),
                            config={"device": device}, vulkan_hint=None,
                            gpu_status_label=FakeLabel(), cuda_status_label=FakeLabel())
    SystemCheck.check_gpu_status(check)
    return check


def test_dictating_on_vulkan_cuda_is_an_option_not_a_warning(monkeypatch):
    """It said in amber that CUDA wasn't installed, and suggested Vulkan,
    to someone already on it."""
    monkeypatch.setattr(cuda_helper, "ctranslate2_has_cuda", lambda: True)
    monkeypatch.setattr(cuda_helper, "has_own_cuda_download", lambda: False)
    label = _system_check(vulkan=True, device="vulkan").cuda_status_label.text
    assert "another way" in label and "#FF9800" not in label
    assert "#FF9800" in _system_check(vulkan=True).cuda_status_label.text


def test_system_check_doesnt_send_the_user_to_pick_cuda_there(monkeypatch, without_cuda_build):
    monkeypatch.setattr(cuda_helper, "has_own_cuda_download", lambda: False)
    check = _system_check(vulkan=True)
    assert "NVIDIA GeForce RTX 4070" in check.gpu_status_label.text
    assert ("CUDA isn't available: the speech library installed here was built without it. "
            "Vulkan runs the models on your graphics card instead.") in check.cuda_status_label.text
    assert "choose CUDA" not in check.cuda_status_label.text


def test_system_check_there_promises_no_vulkan_where_it_isnt_offered(
        monkeypatch, without_cuda_build):
    monkeypatch.setattr(cuda_helper, "has_own_cuda_download", lambda: False)
    assert _system_check(vulkan=False).cuda_status_label.text == (
        "CUDA isn't available: the speech library installed here was built without it.")


# --- "What works with what?" ----------------------------------------------------

def test_what_works_with_what_doesnt_say_cuda_works_there(without_cuda_build):
    from tuxtalk.engines import recommend
    line = recommend.this_computer(recommend.Hardware("NVIDIA GeForce RTX 4070", True))
    assert line == ("Your computer: NVIDIA GeForce RTX 4070, so the processor and Vulkan "
                    "columns work here. The speech library installed here can't use CUDA.")
    for slower in (False, True):
        assert "CUDA column" not in recommend.this_computer(recommend.Hardware(None, True),
                                                            slower)


def test_the_restore_note_on_a_computer_without_nvidia_blames_the_missing_card(
        tmp_path, monkeypatch, without_cuda_build):
    """Without a card, CUDA wouldn't work with any speech library; and the
    library isn't checked for it."""
    monkeypatch.setattr(cuda_helper, "detect_nvidia_gpu", lambda: False)
    monkeypatch.setattr(cuda_helper, "probe_ctranslate2_cuda", _no_probe)
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.toml"))
    notes = []
    assert 'device = "cpu"' in settings_backup._fit_here('device = "cuda"\n', notes)
    assert notes == ["The backup uses CUDA, which this computer doesn't have, so the Device "
                     "stays on CPU."]
