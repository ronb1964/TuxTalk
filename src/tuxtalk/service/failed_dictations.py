"""Dictations the speech engine failed on, kept to be heard again, so what
was said isn't lost (pipeline._keep_failed, pipeline.hear_kept_dictation).

Each is the recording's float32 samples at the engine's rate, in a file named
for when it was kept, how often it has been tried and the language it was
dictated in. The service's tick has one heard at a time, when nothing else
needs the engine and it has worked since a try last failed (ready_to_retry).
A try is counted before the engine runs, so one that crashes TuxTalk can't
come back for good, and handed back when only saving its words failed.

Privacy: kept in a folder of its own in the private session folder Recent
Dictations uses (single_instance.private_session_dir: readable only by the
user, and normally in memory, so it doesn't outlast a restart); a session
without one, or whose folder isn't the user's own and private, keeps
nothing. A recording goes once its words are in Recent Dictations, once it
turns out to hold none, after MAX_TRIES tries, with Esc on its recording,
with Clear History (discard_all) and with the uninstall (files).
"""
import contextlib
import os
import re
import stat
import threading
import time
from typing import NamedTuple

from tuxtalk.config import ATOMIC_TEMP, write_text_atomic
from tuxtalk.i18n import tr
from tuxtalk.logger import FailureNotes, setup_logger
from tuxtalk.single_instance import private_session_dir

logger = setup_logger(__name__)

FOLDER_NAME = "tuxtalk-failed-dictations"
# The first few are kept, not the newest: after the engine fails, "testing,
# hello?" tries mustn't push out what was really said.
MAX_KEPT = 3
# Tries after the failure, each once the engine has worked since the last.
MAX_TRIES = 2
KEPT_NOTE = tr("What you said is kept: TuxTalk tries it again when it can, and its words go "
               "into Recent Dictations, in the TuxTalk menu.")
# A recording's name: when it was kept, its tries, its language ("auto" for
# auto-detect). Only these, and what a save of one killed part-way leaves
# (write_text_atomic), are deleted: nothing else in the folder is TuxTalk's.
_RECORDING = re.compile(r"(\d+)-(\d+)-([a-z]+)\.f32")
_LEFT_BEHIND = re.compile(_RECORDING.pattern + ATOMIC_TEMP)

# Set while a kept dictation may be tried: from the start, and again once
# the engine has heard something after a try failed (pipeline). Without it,
# a recording the engine keeps failing on would be tried on every tick.
ready_to_retry = threading.Event()
ready_to_retry.set()
# Set while the engine hears a kept dictation again: quitting meanwhile
# doesn't take it for a dictation left untyped (service/tick.py's _quit). It
# stays kept, for the next start.
hearing = threading.Event()

_failures = FailureNotes()      # the tick looks every few seconds: each failure logged once


class Kept(NamedTuple):
    """A kept dictation, taken for a try (next_try)."""
    path: str
    samples: bytes      # float32 at engine.SAMPLE_RATE
    kept_at: int        # time.time_ns() when it was kept
    language: str       # its language setting, "" for auto-detect
    tries: int          # this one included


def _failed(what: str, error) -> None:
    if _failures.failed(what, error):
        logger.warning(f"Recordings kept to hear again: couldn't {what}: {error}")


def _folder(base: str | None = None, make: bool = False, strict: bool = False) -> str | None:
    """The folder kept dictations go in, in *base* (the private session
    folder by default), made when missing with *make*; None when there's
    none, or it isn't a folder of the user's own no one else can read (a
    link to another folder, say): Clear History deletes what's in it. With
    *strict*, one that's there but can't be looked at, or a folder that
    isn't private, raises OSError."""
    base = private_session_dir() if base is None else base
    if base is None:
        return None
    folder = os.path.join(base, FOLDER_NAME)
    try:
        if make:
            with contextlib.suppress(FileExistsError):
                os.mkdir(folder, 0o700)
        found = os.lstat(folder)
    except FileNotFoundError:
        return None
    except OSError as e:
        _failed("open their folder", e)
        if strict:
            raise
        return None
    if (stat.S_ISDIR(found.st_mode) and found.st_uid == os.getuid()
            and not found.st_mode & 0o077):
        return folder
    _failed("use their folder", f"{folder} isn't a private folder of this user's")
    if strict and stat.S_ISDIR(found.st_mode):
        # A real folder that may hold recordings: not looked in, and not
        # taken for empty, as they'd be heard again once it's private again.
        # A file or a link in its place holds none of them.
        raise PermissionError(f"{folder} isn't a private folder of this user's")
    return None


def _names(folder: str, strict: bool = False) -> list[str]:
    """The names in *folder*; none when it can't be listed (logged), or
    with *strict* the OSError raised."""
    try:
        return os.listdir(folder)
    except FileNotFoundError:
        return []
    except OSError as e:
        _failed("list them", e)
        if strict:
            raise
        return []


def _kept(folder: str) -> list[tuple[int, int, str, str]]:
    """The kept dictations as (tries, kept at, language, path): the least
    tried first, so one the engine keeps failing on doesn't hold up the
    others, then the oldest, so each goes in above the one said before it
    (history.add_older) and Recent Dictations has them in the order said."""
    found = []
    for name in _names(folder):
        if recording := _RECORDING.fullmatch(name):
            kept_at, tries, language = recording.groups()
            found.append((int(tries), int(kept_at), "" if language == "auto" else language,
                          os.path.join(folder, name)))
    return sorted(found)


def _name(kept_at: int, tries: int, language: str) -> str:
    """The file name _RECORDING reads back. A hand-edited language ("en-US",
    "pt_BR", or a path) keeps only its leading letters, or is "auto": a name
    _RECORDING can't read would never be tried, counted or cleared."""
    code = re.match(r"[a-z]*", (language or "").lower()).group()
    return f"{kept_at}-{tries}-{code or 'auto'}.f32"


def waiting() -> bool:
    """Whether a kept dictation waits to be heard."""
    folder = _folder()
    return folder is not None and bool(_kept(folder))


def keep(samples: bytes, language: str) -> str | None:
    """Keep *samples* (float32), a dictation in *language* ("" for
    auto-detect) the engine failed on; where, or None when it wasn't. A
    temporary file first, so a full folder leaves no half recording."""
    folder = _folder(make=True)
    if folder is None:
        return None
    if len(_kept(folder)) >= MAX_KEPT:
        logger.info(f"Not kept: {MAX_KEPT} recordings the engine failed on wait already")
        return None
    path = os.path.join(folder, _name(time.time_ns(), 0, language))
    try:
        write_text_atomic(path, samples, keep_backup=False)
    except OSError as e:
        logger.warning(f"The recording the engine failed on couldn't be kept: {e}")
        return None
    logger.info("Kept the recording the engine failed on, to hear it again")
    return path


def worn_out() -> int:
    """Delete the kept dictations tried MAX_TRIES times already; how many."""
    folder = _folder()
    gone = 0
    for tries, _, _, path in [] if folder is None else _kept(folder):
        if tries >= MAX_TRIES and discard(path):
            gone += 1
    if gone:
        logger.info(f"Deleted {gone} kept recording(s) the engine failed on each time")
    return gone


def next_try() -> Kept | None:
    """The next kept dictation to hear, its try counted; None when none
    waits. A damaged one (a length no samples make) is dropped on the way,
    and one that can't be read or counted (logged) waits."""
    folder = _folder()
    for tries, kept_at, language, path in [] if folder is None else _kept(folder):
        try:
            with open(path, "rb") as f:
                samples = f.read()
            if not samples or len(samples) % 4:
                logger.warning(f"A kept recording is damaged ({len(samples)} bytes): dropped")
                discard(path)
                continue
            tried = os.path.join(folder, _name(kept_at, tries + 1, language))
            os.rename(path, tried)
        except OSError as e:
            _failed("take one for a try", e)
            continue
        return Kept(tried, samples, kept_at, language, tries + 1)
    return None


def untry(kept: Kept) -> None:
    """Hand back *kept*'s try: the engine heard it, and only saving its words
    failed, which isn't a reason for it to be deleted sooner."""
    untried = _name(kept.kept_at, kept.tries - 1, kept.language)
    try:
        os.rename(kept.path, os.path.join(os.path.dirname(kept.path), untried))
    except OSError as e:
        logger.warning(f"A kept recording's try couldn't be handed back: {e}")


def still_kept(path: str) -> bool:
    """Whether the kept dictation at *path* is still there: Clear History,
    in the tray's process, may have deleted it."""
    return os.path.exists(path)


def discard(path: str) -> bool:
    """Delete the kept dictation at *path*; whether it's gone."""
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError as e:
        logger.warning(f"A kept recording couldn't be deleted: {e}")
        return False
    return True


def files(base: str | None = None, strict: bool = False) -> list[str]:
    """The kept dictations, and what a save of one killed part-way left, in
    the folder in *base* (the private session folder by default): what
    Clear History and the uninstall delete. With *strict*, a folder that's
    there but can't be looked in raises OSError rather than seeming empty."""
    folder = _folder(base, strict=strict)
    return [] if folder is None else [
        os.path.join(folder, name) for name in _names(folder, strict)
        if _RECORDING.fullmatch(name) or _LEFT_BEHIND.fullmatch(name)]


def discard_all() -> bool:
    """Delete every kept dictation (files); whether none is left, False
    too when their folder can't be looked in: one there would be heard
    again once it can. Listed again after deleting: a try taken meanwhile
    renames the one it takes (next_try), which a deletion by its old name
    misses."""
    try:
        left = files(strict=True)
        for _ in range(3):
            if not left:
                break
            for path in left:
                discard(path)
            left = files(strict=True)
    except OSError:
        return False
    if not left:
        return True
    logger.warning(f"{len(left)} recording(s) kept to hear again couldn't be deleted")
    return False
