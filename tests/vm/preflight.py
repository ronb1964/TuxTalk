"""Plays every test phrase through Parakeet Ultra on this computer, before a
VM round, and names each one it hears as other words: a phrase the
computer voice can't say right makes a "misheard" line in every VM's
report and tests nothing there.

  .venv/bin/python tests/vm/preflight.py            check every phrase
  .venv/bin/python tests/vm/preflight.py --retake   make each misheard
                                                    computer-voice phrase
                                                    again until a take is
                                                    heard right

Piper reads a little differently each time, so a new take often fixes a
mishearing; one still misheard after RETAKES needs its "tts" spelled
another way (phrases.toml). A person's recording, and the voice model's
take (voice_model.py), are never remade here. Parakeet
Ultra's processor files come from TuxTalk's own download, or the folder
TOOLS/parakeet. The VMs hear through a pretend microphone, so a phrase can
still be misheard there now and then; this catches the ones misheard every
time. Exits 1 while any phrase is misheard.
"""
import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np
import voices
from vmlib import TOOLS

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
# From the repo's src, put on the path above.
from tuxtalk.engines import parakeet_engine  # noqa: E402

RETAKES = 5


def load_model():
    folder = parakeet_engine.cached_model_dir() or TOOLS / "parakeet"
    if not Path(folder, "encoder-model.int8.onnx").exists():
        sys.exit(f"No Parakeet Ultra for the processor here: download it in TuxTalk, "
                 f"or put its files in {TOOLS / 'parakeet'}")
    return parakeet_engine.ParakeetModel(str(folder))


def hear(model, path):
    """What Parakeet writes for the WAV at *path*."""
    audio = subprocess.run(["sox", str(path), "-t", "f32", "-c", "1", "-r", "16000", "-"],
                           capture_output=True, check=True).stdout
    return model.recognize(np.frombuffer(audio, dtype=np.float32))


def check_phrase(model, phrase_id, retake):
    """None when *phrase_id* is heard as played, else what was heard."""
    takes = RETAKES if retake else 1
    for take in range(1, takes + 1):
        path, voice = voices.wav_for(phrase_id)
        heard = hear(model, path)
        if voices.heard_as_played(phrase_id, heard):
            return None
        if voice in ("recorded", "voice model") or take == takes:
            break
        path.unlink()       # wav_for makes a new take next time
    return heard


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--retake", action="store_true",
                        help="make misheard computer-voice phrases again")
    args = parser.parse_args()
    model = load_model()
    misheard = {}
    for phrase_id, phrase in voices.load_phrases().items():
        heard = check_phrase(model, phrase_id, args.retake)
        if heard is not None:
            misheard[phrase_id] = heard
            print(f"{phrase_id}: played “{phrase['say']}”, heard “{heard}”")
    print(f"{len(misheard)} phrase(s) misheard" if misheard else "Every phrase is heard right.")
    sys.exit(1 if misheard else 0)


if __name__ == "__main__":
    main()
