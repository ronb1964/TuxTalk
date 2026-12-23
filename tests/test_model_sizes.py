"""The download sizes shown are the real ones.

A model's size in millions of parameters (tiny 39M, small 244M) looks like
megabytes but is about half the real download, so the sizes shown are the
measured downloads.

Real sizes, read from Hugging Face on 2026-10-06 (decimal MB, whole repo for
the processor models, since TuxTalk downloads all of it):
  Systran/faster-whisper-*: tiny 78, base 148, small 486, medium 1531, large-v3 3091
  Parakeet's int8 files on TuxTalk's own release (parakeet_ultra.CPU_FILES): 668
  ggerganov/whisper.cpp: tiny-q8 44, base-q8 82, small-q8 264, medium-q5 539, large-v3-q5 1081
  ggml-org/parakeet-GGUF q8: 669;  Vulkan engine: 24
"""
import pathlib
import re

import pytest

from tuxtalk import i18n
from tuxtalk.engines import recommend as r
from tuxtalk.engines.model_download import MODEL_DISPLAY_SIZES
from tuxtalk.engines.whisper_vulkan import MODEL_FILES
from gtk_text import tree_text
from places import ROOT


PROCESSOR = {"tiny": "78 MB", "base": "148 MB", "small": "486 MB",
             "medium": "1.5 GB", "large-v3": "3.1 GB", "parakeet-v3": "668 MB"}
GRAPHICS = {"tiny": "44 MB", "base": "82 MB", "small": "264 MB",
            "medium": "539 MB", "large-v3": "1.1 GB", "parakeet-v3": "669 MB"}

NVIDIA = r.Hardware("NVIDIA GeForce RTX 4070 SUPER", True)


def test_processor_sizes():
    assert MODEL_DISPLAY_SIZES == PROCESSOR


def test_graphics_sizes():
    assert {m: f[1] for m, f in MODEL_FILES.items()} == GRAPHICS


def test_first_run_card_download_lines():
    # Graphics card: the model plus the 24 MB engine.
    assert r.recommend(["en"], NVIDIA).download_text == "About 700 MB, downloaded once."
    assert r.recommend(["en"], r.Hardware(None)).download_text == "About 670 MB, downloaded once."
    assert r.recommend(["ja"], NVIDIA).download_text == "About 1.1 GB, downloaded once."
    assert r.recommend(["ja"], r.Hardware(None)).download_text == "About 490 MB, downloaded once."
    assert r.recommend(["ja"], NVIDIA, use_gpu=False).download_text == "About 490 MB, downloaded once."


def test_option_rows_follow_the_graphics_card_choice():
    on = {o.model: o.size for o in r.option_states(["ja"], NVIDIA, use_gpu=True)}
    off = {o.model: o.size for o in r.option_states(["ja"], NVIDIA, use_gpu=False)}
    assert on["small"] == "about 290 MB" and off["small"] == "about 490 MB"
    assert on["large-v3"] == "about 1.1 GB"
    # The same as the recommendation says: the graphics card's engine is extra.
    assert on["parakeet-v3"] == "about 700 MB" and off["parakeet-v3"] == "about 670 MB"


def _sizes(text, line):
    """{model: size} from each *line* match in *text* (model, number, unit),
    the number with a decimal point, so "1,5 GB" reads as "1.5 GB"."""
    return {("parakeet-v3" if name == "Parakeet" else name): f"{number.replace(',', '.')} {unit}"
            for name, number, unit in re.findall(line, text)}


def test_the_readme_lists_the_real_sizes():
    readme = (ROOT / "README.md").read_text()
    assert _sizes(readme, r"\| \*\*(\S+)\*\* \| ([\d.]+) ([MG]B) \|") == PROCESSOR


def _model_tip():
    """The Model tooltip's English, as the code and the translations have it."""
    return next(text for text in i18n.read_po(f"{i18n.FOLDER}/fr.po")
                if text.startswith("Speech model - choose"))


TIP_LINE = r"• (\S+) \((\d+(?:[.,]\d)?) ([MG]B)\)"


def test_the_model_tooltip_shows_the_real_sizes(prefs_window):
    shown = tree_text(prefs_window().window)
    assert any(_sizes(text, TIP_LINE) == PROCESSOR for text in shown)


@pytest.mark.parametrize("lang", sorted(p.stem for p in pathlib.Path(i18n.FOLDER).glob("*.po")))
def test_each_translation_of_the_model_tooltip_shows_the_real_sizes(lang):
    """Each writes the sizes its own way (670 Mo, 1,5 ГБ)."""
    units = {"Mo": "MB", "Go": "GB", "МБ": "MB", "ГБ": "GB"}
    translated = i18n.read_po(f"{i18n.FOLDER}/{lang}.po")[_model_tip()]
    for theirs, ours in units.items():
        translated = translated.replace(f" {theirs})", f" {ours})")
    assert _sizes(translated, TIP_LINE) == PROCESSOR
