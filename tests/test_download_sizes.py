"""Download sizes come from one place: the AI's from ai_download (its model
and the engine that runs it: "1.1 GB" alone left the 30 MB engine out), and
CUDA's from cuda_download (typed out by hand in Preferences, Help and System
check, so one change of size meant finding them all)."""
from tuxtalk.ai import download as ai_download
from tuxtalk.engines import cuda_download
from tuxtalk.prefs import speech as prefs_speech
from tuxtalk.help import text as help_text
from places import ROOT


AI_SIZE, CUDA_SIZE = "7.7 GB", "9.9 GB"      # sizes no text would have typed out


def _model(size):
    """A stand-in AI model whose download is *size*."""
    from types import SimpleNamespace
    return SimpleNamespace(download_size_text=size, memory_text="9 GB", name="Test", size_text=size)


def test_help_gives_the_ai_and_cuda_sizes_from_their_modules(monkeypatch):
    """Changed in one place, every line of Help follows; a size typed out
    by hand would still read the old one."""
    real_cuda = cuda_download.DOWNLOAD_SIZE_TEXT
    monkeypatch.setattr(ai_download, "chosen_model", lambda setting=None: _model(AI_SIZE))
    monkeypatch.setattr(help_text, "CUDA_SIZE_TEXT", CUDA_SIZE)
    text = "".join(markup for _title, markup in help_text.tabs())
    assert f"one-time {AI_SIZE} download" in text
    assert f"~{CUDA_SIZE} download" in text
    assert real_cuda not in text and real_cuda.replace(" ", "") not in text


def test_voice_commands_give_the_ai_size(monkeypatch):
    from gtk_text import tree_text
    from tuxtalk.help import voice_commands_dialog
    monkeypatch.setattr(ai_download, "MODELS", {"large": _model(AI_SIZE),
                                                "small": _model(AI_SIZE)})
    dialog = voice_commands_dialog.show_voice_commands_dialog()
    try:
        shown = tree_text(dialog)
    finally:
        dialog.destroy()
    assert any(f"about {AI_SIZE})" in text for text in shown)


def test_the_device_list_gives_cudas_size_before_its_download(monkeypatch):
    monkeypatch.setattr(prefs_speech, "CUDA_SIZE_TEXT", CUDA_SIZE)
    label = prefs_speech.device_label("cuda", "small", cuda_ready=False)
    assert f"{CUDA_SIZE} download" in label


def test_the_large_v3_question_gives_cudas_size(monkeypatch):
    """Preferences' question before CUDA and large-v3 download together."""
    from types import SimpleNamespace
    asked = []
    monkeypatch.setattr(prefs_speech, "CUDA_SIZE_TEXT", CUDA_SIZE)
    monkeypatch.setattr(prefs_speech, "show_message",
                        lambda *args, **kwargs: asked.append(args[3]) or None)
    section = SimpleNamespace(window=None, win=SimpleNamespace(vulkan_offered=lambda: False))
    prefs_speech.SpeechSection._large_v3_on_nvidia(section)
    assert f"~{CUDA_SIZE}" in asked[0]
    assert cuda_download.DOWNLOAD_SIZE_TEXT.replace(" ", "") not in asked[0]


def test_reading_a_size_doesnt_load_gtk():
    """engines/recommend.py reads CUDA's size, and the dictation service loads
    recommend: GTK came along with cuda_helper for one string."""
    import subprocess
    import sys
    code = ("import sys, tuxtalk.engines.recommend, tuxtalk.engines.cuda_helper; "
            "sys.exit('gi.repository.Gtk' in sys.modules)")
    assert subprocess.run([sys.executable, "-c", code], timeout=60).returncode == 0


def test_the_website_gives_the_cuda_size_the_app_shows():
    """The website said "1.4 GB" while Preferences said 585 MB."""
    site = (ROOT / "docs/features.html").read_text()
    assert f"CUDA, a {cuda_download.DOWNLOAD_SIZE_TEXT} download" in site


def test_help_gives_both_ai_models_and_the_memory_line_from_ai_download(monkeypatch):
    """Help typed out "Qwen3.5-4B", "about 3 GB" and "less than 12 GB": a new
    model or memory line would have left it saying the old ones."""
    from types import SimpleNamespace
    monkeypatch.setattr(ai_download, "MODELS", {
        "large": SimpleNamespace(name="Big Test", memory_text="9 GB", download_size_text="1 GB"),
        "small": SimpleNamespace(name="Small Test", memory_text="4 GB",
                                 download_size_text="1 GB")})
    monkeypatch.setattr(ai_download, "SMALL_BELOW_GB", 20)
    text = "".join(markup for _title, markup in help_text.tabs())
    assert "Big Test keeps your meaning" in text and "Small Test needs" in text
    assert "about 9 GB of memory" in text and "less than 20 GB of memory" in text
