"""Answers to slow checks about this install, kept on disk between runs.

Preferences asked them on GTK's thread at every start: whether the speech
library has CUDA (a new Python importing it, 1-2 s, up to 10) and which
pacman package owns TuxTalk (up to 5 s). Each answer is kept with a key
naming what it depends on (the files' paths and change times), so it's
worked out again only when those change. The file is rebuilt by itself
when lost or damaged."""
import json
import os
from typing import Callable, Optional

from tuxtalk import config
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

FILE_NAME = "install-checks.json"


def _path() -> str:
    return os.path.join(config.get_data_dir(), FILE_NAME)


def _load() -> dict:
    try:
        with open(_path(), encoding="utf-8") as f:
            kept = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        logger.info(f"Could not read the kept install checks, asking again: {e}")
        return {}
    return kept if isinstance(kept, dict) else {}


def file_key(path: str) -> list:
    """A key for an answer that depends on the file at *path*: where it
    really is and when it last changed (an update rewrites it)."""
    real = os.path.realpath(path)
    try:
        return [real, os.stat(real).st_mtime_ns]
    except OSError:
        return [real, None]


def remembered(name: str, key: list, work: Callable[[], Optional[object]]):
    """*work*'s answer for the check *name*: the one kept from an earlier
    run when it was worked out for the same *key*, else a new one, kept
    for next time. None (no clean answer) is never kept."""
    kept = _load()
    entry = kept.get(name)
    if isinstance(entry, dict) and entry.get("key") == key and "answer" in entry:
        return entry["answer"]
    answer = work()
    if answer is not None:
        kept[name] = {"key": key, "answer": answer}
        try:
            config.write_text_atomic(_path(), json.dumps(kept), keep_backup=False)
        except OSError as e:
            logger.info(f"Could not keep the {name} check's answer: {e}")
    return answer
