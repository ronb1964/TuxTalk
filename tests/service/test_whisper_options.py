"""The decoding options a Whisper dictation is sent with (service/engine.py)."""
import types

import numpy as np

from tuxtalk.service import engine
from tuxtalk.service import live_settings as live


class Recorder:
    """faster-whisper's model, keeping the options it was asked with."""

    def transcribe(self, audio, language=None, **options):
        self.options = options
        segment = types.SimpleNamespace(text="Hello there.", no_speech_prob=0.0)
        return iter([segment]), types.SimpleNamespace(language="en", all_language_probs=None)


def test_a_whisper_dictation_is_not_cut_short_by_a_repetition_penalty(monkeypatch):
    """repetition_penalty 1.1 made Whisper end sentences early: the last
    words of 4 in 40 English test clips were never typed. Loops are still
    held back by blocking a repeated run of 5 tokens."""
    model = Recorder()
    monkeypatch.setattr(engine, "model", model, raising=False)
    monkeypatch.setattr(live, "words", [])
    monkeypatch.setattr(live, "auto_languages", ())
    assert engine.transcribe(np.zeros(16000, dtype=np.float32), "en") == "Hello there."
    assert model.options.get("repetition_penalty", 1) == 1
    assert model.options["no_repeat_ngram_size"] == 5
