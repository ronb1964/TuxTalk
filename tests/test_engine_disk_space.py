"""The AI's and the graphics card's engines check the disk before they
download (CODE_HEALTH 150): a full disk gets a plain answer instead of a
download that fails partway, as the models, CUDA and updates already do."""
import pytest

from tuxtalk.ai import download as ai_download
from tuxtalk import download_utils
from tuxtalk.engines import whisper_vulkan


@pytest.mark.parametrize("make, what", [
    (ai_download.make_engine_download_func, "the AI engine"),
    (whisper_vulkan.make_engine_download_func, "the graphics engine"),
])
def test_an_engine_too_big_for_the_disk_isnt_downloaded(make, what, monkeypatch, tmp_path):
    from tuxtalk import config
    monkeypatch.setattr(config, "get_data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(download_utils, "free_space_bytes", lambda path: 20 * 1024 ** 2)
    fetched, said = [], []
    monkeypatch.setattr(download_utils, "download_file", lambda *a, **k: fetched.append(a))
    assert make()(lambda text, percent: said.append(text), None) is False
    assert fetched == []
    assert said[-1].startswith(f"Not enough disk space: {what} needs about")
    assert "only 20 MB available" in said[-1]


def test_unknown_free_space_doesnt_stop_a_download():
    """free_space_bytes says 0 when it can't tell: not a full disk."""
    assert download_utils.space_problem("/nowhere", 100, "it") is None


def test_room_enough_is_no_problem(monkeypatch):
    monkeypatch.setattr(download_utils, "free_space_bytes", lambda path: 10 * 1024 ** 3)
    assert download_utils.space_problem("/x", 120, "the AI engine") is None
