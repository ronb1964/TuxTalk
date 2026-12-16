"""Dictations the speech engine failed on, kept to be heard again, so what
was said isn't lost (pipeline._keep_failed, pipeline.hear_kept_dictation).

Each is the recording's float32 samples at the engine's rate, in a file named
for when it was kept, how often it has been tried and the language it was
dictated in. The service's tick has one heard at a time, when nothing else
needs the engine and it has worked since a try last failed (ready_to_retry).
A try is counted before it runs, so one that crashes TuxTalk can't come back
for good.

Privacy: kept in the private session folder Recent Dictations uses
(single_instance.private_session_dir: readable only by the user, and normally
RAM that logging out empties); a session without one keeps nothing. A
recording goes once its words are in Recent Dictations, once it turns out to
hold none, after MAX_TRIES more tries, with Clear History (forget_all) and
with the uninstall.
"""
import contextlib
import os
import tempfile
import threading
import time
from typing import NamedTuple

from .logger import setup_logger
from .single_instance import private_session_dir

logger = setup_logger(__name__)

FOLDER_NAME = "tuxtalk-failed-dictations"
# The first few are kept, not the newest: after the engine fails, "testing,
# hello?" tries mustn't push out what was really said.
MAX_KEPT = 3
# Tries after the failure, each once the engine has worked since the last.
MAX_TRIES = 2
KEPT_NOTE = ("What you said is kept: it goes into Recent Dictations, in the TuxTalk menu, "
             "once TuxTalk can hear it.")
_SUFFIX = ".f32"

# Set while a kept dictation may be tried: the engine has worked since a try
# last failed (a dictation heard, or the model loaded at start). Without it,
# a recording the engine keeps failing on would be tried on every tick.
ready_to_retry = threading.Event()
ready_to_retry.set()


class Kept(NamedTuple):
    """A kept dictation, taken for a try (next_try)."""
    path: str
    samples: bytes      # float32 at engine.SAMPLE_RATE
    language: str       # its language setting, "" for auto-detect
    tries: int          # this one included


def _folder() -> str | None:
    """Where kept dictations go; None when the session has no private folder."""
    base = private_session_dir()
    return None if base is None else os.path.join(base, FOLDER_NAME)


def _kept(folder: str) -> list[tuple[int, int, str, str]]:
    """The kept dictations as (tries, kept at, language, path): the least
    tried first, then the oldest, so one the engine keeps failing on doesn't
    hold up the others."""
    try:
        names = [n for n in os.listdir(folder) if n.endswith(_SUFFIX)]
    except FileNotFoundError:
        return []
    found = []
    for name in names:
        kept_at, tries, language = name[:-len(_SUFFIX)].split("-", 2)
        found.append((int(tries), int(kept_at), "" if language == "auto" else language,
                      os.path.join(folder, name)))
    return sorted(found)


def _name(kept_at: int, tries: int, language: str) -> str:
    return f"{kept_at}-{tries}-{language or 'auto'}{_SUFFIX}"


def waiting() -> bool:
    """Whether a kept dictation waits to be heard."""
    folder = _folder()
    return folder is not None and bool(_kept(folder))


def keep(samples: bytes, language: str) -> bool:
    """Keep *samples* (float32), a dictation in *language* ("" for
    auto-detect) the engine failed on; whether it was. Written to a temporary
    file first, so a full folder leaves no half recording behind."""
    folder = _folder()
    if folder is None:
        return False
    tmp = None
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        if len(_kept(folder)) >= MAX_KEPT:
            logger.info(f"Not kept: {MAX_KEPT} recordings the engine failed on wait already")
            return False
        fd, tmp = tempfile.mkstemp(dir=folder, prefix=".kept-")     # mkstemp makes it 0600
        with os.fdopen(fd, "wb") as f:
            f.write(samples)
        os.replace(tmp, os.path.join(folder, _name(time.time_ns(), 0, language)))
    except OSError as e:
        logger.warning(f"The recording the engine failed on couldn't be kept: {e}")
        if tmp is not None:
            with contextlib.suppress(OSError):
                os.remove(tmp)
        return False
    logger.info("Kept the recording the engine failed on, to hear it again")
    return True


def next_try() -> Kept | None:
    """The next kept dictation to hear, its try counted first; None when none
    waits. A damaged one (a length no samples make) is dropped on the way.
    An OSError reading it leaves it, its try counted."""
    folder = _folder()
    for tries, kept_at, language, path in [] if folder is None else _kept(folder):
        tried = os.path.join(folder, _name(kept_at, tries + 1, language))
        os.rename(path, tried)
        with open(tried, "rb") as f:
            samples = f.read()
        if samples and len(samples) % 4 == 0:
            return Kept(tried, samples, language, tries + 1)
        logger.warning(f"A kept recording is damaged ({len(samples)} bytes), so it's dropped")
        forget(tried)
    return None


def still_kept(path: str) -> bool:
    """Whether the kept dictation at *path* is still there: Clear History,
    in the tray's process, may have deleted it."""
    return os.path.exists(path)


def forget(path: str) -> None:
    """Delete the kept dictation at *path*."""
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError as e:
        logger.warning(f"A kept recording couldn't be deleted: {e}")


def forget_all() -> None:
    """Delete every kept dictation, and a temporary file a crash left."""
    folder = _folder()
    try:
        names = [] if folder is None else os.listdir(folder)
    except FileNotFoundError:
        return
    for name in names:
        forget(os.path.join(folder, name))
    if names:
        logger.info(f"Deleted {len(names)} recording(s) kept to hear again")
