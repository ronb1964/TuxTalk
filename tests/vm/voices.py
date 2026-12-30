"""The WAV the pretend microphone plays for each phrase in phrases.toml.

A person's recording wins (record_phrases.py writes them). Without one, a
computer voice reads the text: in a language piper has no voice for here,
the voice model's take if voice_model.py made one, then piper if its venv
is set up (README), else espeak-ng. Generated files are cached and remade
when the text changes.
"""
import hashlib
import re
import shutil
import subprocess
import tomllib
import unicodedata
from pathlib import Path

from vmlib import TOOLS

PHRASES_FILE = Path(__file__).parent / "phrases.toml"
PHRASE_DIR = TOOLS / "phrases"
RECORDED_DIR = PHRASE_DIR / "recorded"
VOICED_DIR = PHRASE_DIR / "voice-model"
GENERATED_DIR = PHRASE_DIR / "generated"
PIPER = TOOLS / "tts/bin/piper"
PIPER_VOICES = {"en": TOOLS / "tts/voices/en_US-lessac-medium.onnx",
                "de": TOOLS / "tts/voices/de_DE-thorsten-medium.onnx"}
ESPEAK_VOICES = {"en": "en-us", "de": "de", "ru": "ru"}
NUMBER_WORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
                "six": "6", "seven": "7", "eight": "8", "nine": "9"}


def load_phrases():
    with open(PHRASES_FILE, "rb") as f:
        return tomllib.load(f)


def squash(text):
    """Letters and digits only, lower case: for telling "the voice was
    misheard" apart from "TuxTalk typed it wrong"."""
    text = unicodedata.normalize("NFKC", text or "").lower()
    return re.sub(r"[\W_]+", "", text)


def same_words(heard, said):
    """Whether Parakeet heard the words played, a number below ten as a
    word or digits."""
    def plain(text):
        words = re.sub(r"[^\w\s]", "", (text or "").lower()).split()
        return squash("".join(NUMBER_WORDS.get(word, word) for word in words))
    return plain(heard) == plain(said)


def heard_as_played(phrase_id, heard):
    """Whether *heard* is the words *phrase_id* plays: its "say", or one of
    its "heard" forms, Parakeet's own way of writing the same words (25
    for "twenty five"). Anything else is the voice misheard, not TuxTalk."""
    phrase = load_phrases()[phrase_id]
    return any(same_words(heard, form) for form in [phrase["say"], *phrase.get("heard", [])])


def spoken(phrase):
    """(language, the text the computer voice reads, its stamp) of *phrase*."""
    lang = phrase.get("lang", "en")
    text = phrase.get("tts", phrase["say"])
    return lang, text, hashlib.sha1(f"{lang}:{text}".encode()).hexdigest()[:10]


def _speak(text, lang, raw_path):
    voice = PIPER_VOICES.get(lang)
    if PIPER.exists() and voice and voice.exists():
        subprocess.run([str(PIPER), "-m", str(voice), "-f", str(raw_path)], input=text,
                       text=True, check=True, capture_output=True)
        return "piper"
    subprocess.run(["espeak-ng", "-v", ESPEAK_VOICES.get(lang, lang), "-s", "155", "-w",
                    str(raw_path), text], check=True, capture_output=True)
    return "espeak-ng"


def wav_for(phrase_id):
    """(path, voice) for *phrase_id*: 16 kHz mono with a short silence either
    side, so the first word isn't clipped when the key goes down."""
    recorded = RECORDED_DIR / f"{phrase_id}.wav"
    if recorded.exists():
        return recorded, "recorded"
    lang, text, stamp = spoken(load_phrases()[phrase_id])
    voiced = VOICED_DIR / f"{phrase_id}-{stamp}.wav"
    if voiced.exists():
        return voiced, "voice model"
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    for voice in ("piper", "espeak-ng"):
        cached = GENERATED_DIR / f"{phrase_id}-{voice}-{stamp}.wav"
        if cached.exists():
            return cached, voice
    raw = GENERATED_DIR / f"{phrase_id}.raw.wav"
    voice = _speak(text, lang, raw)
    final = GENERATED_DIR / f"{phrase_id}-{voice}-{stamp}.wav"
    subprocess.run(["sox", str(raw), "-r", "16000", "-c", "1", str(final), "pad", "0.3", "0.4"],
                   check=True, capture_output=True)
    raw.unlink()
    return final, voice


def duration(path):
    out = subprocess.run(["soxi", "-D", str(path)], check=True, capture_output=True, text=True)
    return float(out.stdout)


if __name__ == "__main__":
    # Make (or show) every phrase's audio: python3 voices.py
    if not shutil.which("sox"):
        raise SystemExit("sox is needed: sudo dnf install sox")
    for pid in load_phrases():
        path, voice = wav_for(pid)
        print(f"{pid:20} {voice:10} {duration(path):5.1f}s  {path}")
