"""The transcripts Transcribe a File keeps for next time, so closing the
window or opening another file loses nothing: the window shows the newest
one on opening, and Earlier transcripts lists them all.

They are kept in one JSON list in TuxTalk's data folder, readable only by
this user, newest first and at most MAX_RECENT. The one transcript an older
TuxTalk kept (last-transcript.json) comes into the list once. A damaged list
is set aside, not written over, so the transcripts in it
aren't lost; Clear This List removes those copies too.
"""
import datetime
import json
import math
import os
import re
import time

from tuxtalk.engines.file_transcribe import Piece
from tuxtalk.engines.language_limit import Heard, offered_code
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

RECENT_FILE = "recent-transcripts.json"
MAX_RECENT = 10
OLD_LAST_FILE = "last-transcript.json"     # one kept transcript, before the list
# What a damaged list set aside is named after (_aside_name), for clearing and
# for uninstall: .corrupt-<date>-<time>, -2 for a second in the same second.
SET_ASIDE_PATTERN = r"\.corrupt-\d{8}-\d{6}(?:-\d+)?"


class Kept:
    """One transcript kept for next time. *languages*: those it may be in
    by the settings it was transcribed with (language_limit.possible_languages),
    for the cleanup of a piece without its own language heard; empty for one
    kept before they were."""
    def __init__(self, path, pieces, total, when, languages=frozenset()):
        self.path, self.pieces, self.total, self.when = path, pieces, total, when
        self.languages = languages

    @property
    def name(self):
        return os.path.basename(self.path or "") or "A file"


def recent_path():
    from tuxtalk import config
    return os.path.join(config.get_data_dir(), RECENT_FILE)


def _read_list(target):
    with open(target, encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else [data]


# The longest time into a file a kept transcript may reach: far past any
# recording, and small enough for the subtitle clock (file_transcribe.clock)
# to count it.
_LONGEST_S = 10_000_000


def _number(value):
    """*value* as a finite float; NaN and infinity raise ValueError."""
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"not a usable number: {value!r}")
    return number


def _seconds(value):
    """*value* as a time into the file, 0 to _LONGEST_S; else ValueError."""
    seconds = _number(value)
    if not 0 <= seconds <= _LONGEST_S:
        raise ValueError(f"not a time in a file: {value!r}")
    return seconds


def _entry(data):
    """The Kept in one saved entry, or None when it's damaged: no text, a
    path that isn't text, or a number that isn't one (NaN, infinite, a date
    too far off to show, a time no file reaches), each of which broke Earlier
    Transcripts or saving the subtitles."""
    try:
        saved = data["pieces"]
        texts = _heard([str(t) for _a, _b, t in saved], data.get("heard"))
        pieces = [Piece(_seconds(a), _seconds(b), text)
                  for (a, b, _t), text in zip(saved, texts, strict=True)]
        path, when = data.get("path"), _number(data.get("when", 0))
        datetime.datetime.fromtimestamp(when)   # a date Earlier Transcripts can show
        if not pieces or (path is not None and not isinstance(path, str)):
            return None
        return Kept(path, pieces, _seconds(data.get("total", 0)), when,
                    _languages(data.get("languages")))
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return None


def _heard(texts, heard):
    """The saved pieces' *texts*, each as the Heard it was transcribed as
    where *heard*, the entry's list of what Whisper heard each piece in, has
    a language the pickers offer (file_transcribe.cleaned cleans each piece
    in its own language); plain text for the others, and for all of them in
    one saved before that list, or a list that doesn't fit."""
    if not (isinstance(heard, list) and len(heard) == len(texts)):
        return texts
    codes = [offered_code(code) for code in heard]
    return [Heard(text, code) if code else text for text, code in zip(texts, codes, strict=True)]


def _languages(value):
    """The language codes saved with an entry; none when there aren't any,
    or not as a list of codes: the transcript itself is still fine."""
    if isinstance(value, list) and all(isinstance(code, str) for code in value):
        return frozenset(value)
    return frozenset()


# What reading the list found, beside the transcripts in it: nothing wrong, a
# list that's damaged (set aside before the next transcript is written), or
# one that can't be read just now (left alone, and the next one not added).
_FINE, _DAMAGED, _UNAVAILABLE = "fine", "damaged", "unavailable"
# The problems already logged: a list that stays damaged is read at every
# opening of the window, and each finished transcript.
_reported = set()


def _report(problem):
    """Log *problem* the first time it comes up in this process."""
    if problem not in _reported:
        _reported.add(problem)
        logger.warning(problem)


def recent():
    """The transcripts kept, newest first. Never raises."""
    return _read_kept()[0]


def _read_kept():
    """(the transcripts kept, newest first, and _FINE, _DAMAGED or _UNAVAILABLE).
    Only a transcript with text is ever kept (transcribe_window), so an entry
    that can't be read is damage too, and setting the list aside keeps it."""
    target = recent_path()
    try:
        entries = _read_list(target)
    except FileNotFoundError:
        return _kept_before_the_list(), _FINE
    except (ValueError, PermissionError) as e:
        _report(f"The list of kept transcripts can't be read: {e}")
        return [], _DAMAGED
    except OSError as e:        # a passing failure (too many files open, a disk error)
        _report(f"The list of kept transcripts can't be read just now: {e}")
        return [], _UNAVAILABLE
    parsed = [_entry(d) for d in entries]
    kept = [e for e in parsed if e]
    if len(kept) < len(parsed):
        _report(f"{len(parsed) - len(kept)} of the kept transcripts can't be read")
        return kept[:MAX_RECENT], _DAMAGED
    return kept[:MAX_RECENT], _FINE


def _kept_before_the_list():
    """The one transcript kept before there was a list, which comes along once."""
    old = _old_last_path()
    try:
        entries = _read_list(old)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        _report(f"The transcript an older TuxTalk kept can't be read: {e}")
        return []
    parsed = [_entry(d) for d in entries]
    kept = [e for e in parsed if e]
    if len(kept) < len(parsed):     # kept as it is: moving it would lose that one
        _report(f"The transcript an older TuxTalk kept is damaged; {old} is left as it is")
        return kept
    if _write(kept):
        try:
            os.remove(old)
        except OSError as e:
            logger.warning(f"Couldn't remove {old} now its transcript is in the list: {e}")
    return kept


def _aside_name(target):
    """*target*.corrupt-<date>-<time>, as a damaged config.toml is kept
    (config.py; SET_ASIDE_PATTERN is its pattern), with -2, -3 and so on when
    a copy from that second is there already. The window runs once at a time,
    so nothing takes the name between the look and the move."""
    base = f"{target}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}"
    name, number = base, 1
    while os.path.lexists(name):
        number += 1
        name = f"{base}-{number}"
    return name


def _set_aside(target):
    """Move a damaged list out of the way, so the next transcript doesn't
    write over the ones in it (it may be mended, or read by hand). True when
    the way is clear."""
    aside = _aside_name(target)
    try:
        os.rename(target, aside)
    except OSError as e:
        logger.warning(f"The damaged list of kept transcripts can't be moved, so it's left "
                       f"as it is and this transcript isn't added: {e}")
        return False
    logger.warning(f"The damaged list of kept transcripts is set aside as {aside}")
    return True


def _write(entries):
    """Write the list whole or not at all, readable only by this user, and
    on the disk before it replaces the last one (config.write_text_atomic):
    a power cut mustn't leave the transcripts kept an empty file."""
    from tuxtalk import config
    data = [{"path": e.path, "total": e.total, "when": e.when,
             "languages": sorted(e.languages),
             "pieces": [[p.start, p.end, str(p.text)] for p in e.pieces],
             # Beside the pieces, not in them: an older TuxTalk reads each
             # piece as three values, and skips a key it doesn't know.
             "heard": [offered_code(getattr(p.text, "language", None)) for p in e.pieces]}
            for e in entries]
    try:
        config.write_text_atomic(recent_path(), json.dumps(data, ensure_ascii=False),
                                 keep_backup=False)
        return True
    except OSError as e:
        logger.warning(f"Couldn't keep the transcripts for next time: {e}")
        return False


def remember(path, pieces, total, languages=frozenset()):
    """Put this transcript first in the list (a file done again replaces its
    older copy) and keep MAX_RECENT. *languages*: those it may be in by the
    settings it was transcribed with (Kept). Returns the Kept, or None when
    it couldn't be written."""
    entry = Kept(path, list(pieces), total, time.time(), languages)
    kept, state = _read_kept()
    if state == _UNAVAILABLE or (state == _DAMAGED and not _set_aside(recent_path())):
        return None
    others = [e for e in kept if not (path and e.path == path)]
    entries = [entry] + others[:MAX_RECENT - 1]
    return entry if _write(entries) else None


def further_kept(path, pieces):
    """The kept copy of *path* that reaches further into the file than
    *pieces*, or None."""
    def reach(some):
        return some[-1].end if some else 0.0
    return next((e for e in recent() if e.path == path and reach(e.pieces) > reach(pieces)),
                None)


def _copies_beside():
    """The copies of kept transcripts beside the list: the damaged ones set
    aside, and a half-written list a write killed midway left behind, which
    holds them in full (config.write_text_atomic's temp file, or the .tmp an
    older TuxTalk wrote through). Raises OSError when they can't be looked
    for."""
    from tuxtalk.config import ATOMIC_TEMP
    copy = re.compile(re.escape(RECENT_FILE) + f"(?:{SET_ASIDE_PATTERN}|{ATOMIC_TEMP}|\\.tmp)")
    try:
        with os.scandir(os.path.dirname(recent_path())) as found:
            return [entry.path for entry in found if copy.fullmatch(entry.name)]
    except FileNotFoundError:
        return []


def _old_last_path():
    return os.path.join(os.path.dirname(recent_path()), OLD_LAST_FILE)


def anything_kept():
    """Whether any transcript is kept, readable or not: the list, a copy
    beside it, or an older TuxTalk's one transcript. True when that can't be
    told, so Clear This List is still offered for a list that can't be read
    (its text is private, and the user may want it gone)."""
    try:
        if _copies_beside():
            return True
    except OSError as e:
        _report(f"Couldn't look for the earlier transcripts set aside: {e}")
        return True
    return any(os.path.lexists(name) for name in (recent_path(), _old_last_path()))


def forget_all():
    """Clear the list, the copies beside it (_copies_beside) and an older
    TuxTalk's one transcript (the user asked for the transcripts gone; left,
    that one would come back as the list). True when nothing is kept any
    more. The list goes last, so when something else can't go, what the
    window shows is still kept."""
    target = recent_path()
    try:
        copies = _copies_beside()
    except OSError as e:
        logger.warning(f"Couldn't look for the earlier transcripts set aside: {e}")
        return False
    for name in (*copies, _old_last_path(), target):
        try:
            os.remove(name)
        except FileNotFoundError:
            pass
        except OSError as e:
            logger.warning(f"Couldn't clear the earlier transcripts: {e}")
            return False
    return True
