"""Recordings the speech engine failed on, kept so what was said isn't lost.

When transcribing fails (the graphics engine stopped, the card ran out of
memory), the recording is kept instead of dropped. Once the engine hears
again, at the dictation service's next start (Restart Service) or after the
next dictation it hears, each kept recording is transcribed and its words go
into Recent Dictations, with a notice (pipeline.recover_kept_later). They're
never typed: the window they were said for may be gone, and a voice command
in them is never run.

Privacy: kept where Recent Dictations is (single_instance.private_session_dir:
RAM, readable by the user alone, emptied at logout); a session without one
keeps nothing. A recording is deleted once its words are in Recent
Dictations, or once it turns out to hold no speech.
"""
import contextlib
import os
import time

import numpy as np

from . import history
from . import notify as notify_module
from .logger import setup_logger
from .single_instance import private_session_dir

logger = setup_logger(__name__)

# Only the newest are kept: an engine that fails on every dictation mustn't
# pile them up, and a few cover one that stopped mid-sentence.
MAX_KEPT = 3
KEPT_NOTE = ("What you said is kept: it goes into Recent Dictations, in the TuxTalk menu, "
             "once TuxTalk hears again.")


def _folder() -> str | None:
    """Where kept recordings go; None when the session has no private folder."""
    base = private_session_dir()
    return None if base is None else os.path.join(base, "tuxtalk-failed-dictations")


def _kept(folder: str) -> list[str]:
    """The kept recordings' paths, oldest first."""
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(".npy"))
    except OSError:
        return []
    return [os.path.join(folder, n) for n in names]


def keep(audio_f32) -> bool:
    """Keep *audio_f32*, the recording as the engine was to hear it; whether
    it was kept."""
    folder = _folder()
    if folder is None:
        return False
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        path = os.path.join(folder, f"{time.time_ns()}.npy")
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            np.save(f, audio_f32)
        for old in _kept(folder)[:-MAX_KEPT]:
            os.remove(old)
    except OSError as e:
        logger.warning(f"The recording the engine failed on couldn't be kept: {e}")
        return False
    logger.info("Kept the recording the engine failed on, for Recent Dictations")
    return True


def waiting() -> bool:
    """Whether a recording the engine failed on waits to be heard."""
    folder = _folder()
    return folder is not None and bool(_kept(folder))


def _load(path: str):
    """The recording kept at *path*; None, and it's gone, when it can't be
    read back (cut short as the computer went down)."""
    try:
        return np.load(path)
    except (OSError, ValueError, EOFError) as e:
        logger.warning(f"A kept recording can't be read, so it's dropped: {e}")
        with contextlib.suppress(FileNotFoundError):
            os.remove(path)
        return None


def recover(words_of) -> None:
    """Put the words of each kept recording into Recent Dictations, oldest
    first so the newest ends on top, and say so. *words_of*(audio) gives
    them, or nothing for no speech. While the engine still fails it raises,
    and the recordings not yet heard wait for the next try."""
    folder = _folder()
    paths = [] if folder is None else _kept(folder)
    logger.info(f"Hearing {len(paths)} kept recording(s) the engine failed on before")
    found = 0
    try:
        for path in paths:
            audio = _load(path)
            if audio is None:
                continue
            words = words_of(audio)
            if words:
                history.add_entry(words)
                found += 1
            os.remove(path)
    finally:
        if found:
            notify_module.notify("What you said is in Recent Dictations",
                                 "It couldn't be transcribed before; now it was. Click it in "
                                 "the TuxTalk menu's Recent Dictations to copy it.")
