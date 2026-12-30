"""Reads the phrases in a language piper has no voice for here (Spanish,
Russian) with Qwen3-TTS VoiceDesign, a voice model this computer keeps in
~/Applications/qwen-tts: in those languages Parakeet mishears espeak-ng
nearly always, so a check would test nothing. Run with the model's own
Python after adding or changing such a phrase, then preflight.py:

  ~/Applications/qwen-tts/.venv/bin/python tests/vm/voice_model.py

Each take goes to voices.VOICED_DIR, named for its text, where
voices.wav_for finds it; a phrase already made is left alone.
"""
import subprocess
from pathlib import Path

import soundfile
import torch
from qwen_tts import Qwen3TTSModel

import voices

# The model's names for the languages, and a voice for each: a plain,
# everyday speaker, as the phrases are said by a person at a desk.
LANGUAGES = {"es": "Spanish", "ru": "Russian", "fr": "French", "it": "Italian",
             "pt": "Portuguese"}
VOICE = "A {age} {who}, natural conversational pace, clear everyday speech."
# Without it a question often comes out flat, and Parakeet writes no "?".
ASKING = " Asking a real question, the pitch clearly rising at the end."
SPEAKERS = {"es": ("woman in her thirties", "from Madrid"),
            "ru": ("woman in her forties", "from Moscow"),
            "fr": ("man in his forties", "from Paris"),
            "it": ("woman in her twenties", "from Milan"),
            "pt": ("man in his thirties", "from São Paulo, speaking Brazilian Portuguese")}
MODEL = "models--Qwen--Qwen3-TTS-12Hz-1.7B-VoiceDesign"


def _model():
    """The model from the Hugging Face cache, by folder: by name it asks
    the hub first, which fails offline."""
    snapshots = Path.home() / ".cache/huggingface/hub" / MODEL / "snapshots"
    folder = next(snapshots.iterdir())
    return Qwen3TTSModel.from_pretrained(str(folder), device_map="cuda:0", dtype=torch.bfloat16)


def main():
    model = None
    voices.VOICED_DIR.mkdir(parents=True, exist_ok=True)
    for phrase_id, phrase in voices.load_phrases().items():
        lang, text, stamp = voices.spoken(phrase)
        final = voices.VOICED_DIR / f"{phrase_id}-{stamp}.wav"
        if lang not in LANGUAGES or lang in voices.PIPER_VOICES or final.exists():
            continue
        model = model or _model()
        age, who = SPEAKERS[lang]
        wavs, rate = model.generate_voice_design(text=text, language=LANGUAGES[lang],
                                                 instruct=VOICE.format(age=age, who=who)
                                                 + (ASKING if text.endswith("?") else ""))
        raw = final.with_suffix(".raw.wav")
        soundfile.write(str(raw), wavs[0], rate)
        subprocess.run(["sox", str(raw), "-r", "16000", "-c", "1", "-b", "16", str(final),
                        "pad", "0.3", "0.4"], check=True, capture_output=True)
        raw.unlink()
        print(f"{phrase_id:20} {final}")


if __name__ == "__main__":
    main()
