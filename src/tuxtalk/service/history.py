"""
Recent dictations: the last few things the user dictated, so text that went
to the wrong window (focus stolen by a notification, a form that reloaded,
nothing focused at all) can be copied again instead of being spoken twice.

Privacy: the list lives in the user's private runtime directory
(single_instance.runtime_dir: XDG_RUNTIME_DIR, normally /run/user/<uid>).
That is RAM-backed tmpfs, readable only by the user, and wiped at logout,
so dictated text is never written to disk. A session without one keeps no
list at all, rather than use /tmp, which may be on disk. This matches
TuxTalk's promise that dictated text stays out of the log.

The dictation service writes the list; the tray and the GNOME extension (via
D-Bus) read it. A small file is the simplest way to share it between those
separate processes. Each change to it is made holding a lock they share
(_change).
"""
import contextlib
import hashlib
import json
import os
import re
import tempfile
import threading
import time

from tuxtalk.config import write_text_atomic
from tuxtalk.service import failed_dictations
from tuxtalk.hotkeys.dictation_keys import shown_name
from tuxtalk.i18n import tr
from tuxtalk.logger import FailureNotes, setup_logger
from tuxtalk.text.normalize import LINE_BREAK

logger = setup_logger(__name__)
# Each failure said once: the path is looked up on every dictation, and the
# list read each time the tray's menu opens.
_failures = FailureNotes()
# The entries add_older put in since the service started, and when each was
# kept, while they're listed and not said again: where the next one goes
# among them.
# Keyed by _key, a digest, so the words themselves are never kept here.
_came_back: dict[bytes, int] = {}

MAX_ENTRIES = 20
# What JSON can hold and a menu label, D-Bus and the keyboard can't carry:
# a lone surrogate ("\ud800" in the file) and NUL.
_UNUSABLE = re.compile("[\ud800-\udfff\0]")
PREVIEW_CHARS = 50
# Behind another change to the list, a dictation goes on without its entry
# after this.
LOCK_WAIT_S = 2.0
# A removal (a refused password, Clear History) waits longer: it never runs
# while words are being typed.
REMOVAL_WAIT_S = 10.0


def history_path():
    """The history file, in the user's (or the Flatpak's) private runtime
    folder, so a host install and the Flatpak keep separate lists. None when
    the session has no private runtime folder: the locks' /tmp fallback may
    be on disk, where dictated text would outlive the session, so then
    nothing is kept."""
    from tuxtalk.single_instance import private_session_dir
    base = private_session_dir()
    if base is None:
        if _failures.failed("history", "no private runtime folder"):
            logger.info("Recent Dictations keeps nothing: this session has no private "
                        "runtime folder")
        return None
    # The pre-rename name, kept: the list is for getting lost text back, and
    # an update's restart within the session mustn't empty it.
    return os.path.join(base, "talktype-history.json")


def _change(make, wait_s, removal=False):
    """Run *make*() holding the lock the processes sharing the list take
    for each change: a dictation finishing as Clear History ran wrote the
    cleared entries back. What it returns; None when it didn't run, as no
    list is kept (history_path).

    Without the lock within *wait_s*, a stuck holder (a frozen tray): an
    addition is left out, so history is best-effort then; a *removal* (a
    refused password, Clear History) is made anyway. Privacy wins over the
    rare case of the frozen holder waking and writing its old list back
    (CODE_HEALTH row 70).
    """
    if history_path() is None:
        return None
    lock = _take_lock(wait_s)
    if lock is not None:
        with lock:
            return make()
    if removal:
        logger.warning("Recent Dictations: removing without the lock, which is held elsewhere")
        return make()
    logger.warning("Recent Dictations: this dictation isn't kept; the list is held elsewhere")
    return None


def _take_lock(wait_s):
    """The history lock file, held by this process, or None (logged) when
    it can't be had within *wait_s*. Every error is caught here, before the change runs: a
    full runtime folder makes writing the PID in the lock fail, and that
    must not stop the dictation being typed."""
    from tuxtalk import single_instance
    try:
        lock = single_instance.open_lock("history.lock")
    except OSError as e:
        logger.warning(f"Recent Dictations: no lock to be had ({e})")
        return None
    try:
        if single_instance.claim(lock, wait_s=wait_s):
            return lock
        logger.warning("Recent Dictations: another change to them doesn't end")
    except OSError as e:
        logger.warning(f"Recent Dictations: could not lock them ({e})")
    with contextlib.suppress(OSError):    # a PID that couldn't be written fails again here
        lock.close()
    return None


def get_entries():
    """Recent dictations, newest first. Never raises."""
    return _read_entries() or []


def position(text) -> int | None:
    """Where *text*, as saved, is in Recent Dictations now: 0 for the
    newest, the one Paste Last types; None where it isn't listed (cleared
    since), UNKNOWN where the list can't be read."""
    entries, text = _read_entries(), _clean(text)
    if entries is None:
        return UNKNOWN
    return entries.index(text) if text in entries else None


def _read_entries():
    """The list as saved, or None when the file is there but can't be read
    (logged): a change then mustn't write over it as if it were empty. A
    damaged one reads as empty, so the next dictation starts it afresh."""
    path = history_path()
    if path is None:
        return []
    try:
        with open(path, encoding="utf-8") as f:
            entries = json.load(f)
    except FileNotFoundError:
        return []
    # The tray reads it each time its menu opens: each failure is said once.
    except (ValueError, RecursionError):     # RecursionError: nested too deep to read
        if _failures.failed("read", "damaged"):
            logger.warning("Recent Dictations: the list was damaged; starting it afresh")
        return []
    except OSError as e:
        if _failures.failed("read", e.strerror):
            logger.error(f"Recent Dictations: the list couldn't be read ({e.strerror})")
        return None
    _failures.worked("read")
    # Valid JSON of another shape (null, a number) reads as none: a
    # TypeError here would fail every dictation, which saves before typing.
    if not isinstance(entries, list):
        return []
    return [e for e in entries if isinstance(e, str) and not _UNUSABLE.search(e)][:MAX_ENTRIES]


def _clean(text):
    """*text* as kept: a spoken "new line" as a real newline, so the copied
    text pastes the way it was meant to look, without what the list can't
    carry (_UNUSABLE: an AI's answer can hold an escaped lone surrogate)."""
    return _UNUSABLE.sub("", (text or "").replace(LINE_BREAK, "\n")).strip()


def add_entry(text, since=None) -> bool | None:
    """Remember *text* as the newest dictation: True once saved, False where
    it couldn't be. With *since* (cleared_at, read as its words were first
    kept), None where Recent Dictations was cleared after that, in any
    process, or that time can't be read now, so words from before a Clear
    History stay out. Never raises, and waits LOCK_WAIT_S at most: history
    is a convenience and must not get in the way of the dictation itself."""
    return _put_first(text, since=since)


def replace_entry(old, text, since=None) -> bool | None:
    """Put *text* in place of *old*, a saved entry it grew out of (Type at
    pause: the same recording, a phrase shorter) or is typed instead of,
    only while *old* is still listed and, with *since*, the list wasn't
    cleared since (add_entry), so a Clear History stays cleared though the
    same words were said again: True once saved, None where *old* isn't
    listed or it was cleared, False where the list couldn't be read or
    saved. As add_entry, it never raises."""
    return _put_first(text, old, since)


_GONE = "gone"


def _put_first(text, old=None, since=None):
    """add_entry's or replace_entry's change, under the lock: *text* first,
    and *old*, where given, gone, only while it's listed and the list
    wasn't cleared after *since*. True once saved, None where *old* isn't
    listed or the list was cleared, else False."""
    text = _clean(text)
    if not text:
        return False
    old = None if old is None else _clean(old)

    def make():
        if since is not None and cleared_at() != since:
            return _GONE
        listed = _read_entries()
        if listed is None:
            return False
        if old is not None and old not in listed:
            return _GONE
        entries = [text] + [e for e in listed if e != text and e != old]
        if not _save(entries):
            return False
        _came_back.pop(_key(text), None)    # said again: the newest, as said
        _keep_only_listed(entries)
        return True
    done = _change(make, LOCK_WAIT_S)
    return None if done == _GONE else bool(done)


# cleared_at where the time can't be read: words kept while it could go
# nowhere, as a Clear History may have come since. Kept while it couldn't,
# they go in while it still can't, as a fresh dictation would: a clear
# writes the time whole, but can't be told from none while it's unreadable
# (last_dictation keeps a recording's older words out then).
UNKNOWN = -1


def cleared_at() -> int:
    """When Recent Dictations was last cleared, by this process or the
    tray's (time_ns); 0 before, and UNKNOWN where that can't be read
    (logged). Words not saved yet go in only while it's unchanged
    (add_entry). clear() writes it whole or not at all."""
    path = _cleared_path()
    if path is None:
        return 0
    try:
        with open(path, encoding="ascii") as f:
            cleared = int(f.read())
    except FileNotFoundError:
        return 0
    except (OSError, ValueError) as e:      # ValueError: damaged, not a time
        reason = e.strerror if isinstance(e, OSError) else "damaged"
        if _failures.failed("cleared", reason):
            logger.warning(f"Recent Dictations: when they were cleared can't be read ({reason})")
        return UNKNOWN
    _failures.worked("cleared")
    return cleared


def _cleared_path():
    """The file clear() writes its time in, beside the list; None as history_path."""
    path = history_path()
    return None if path is None else os.path.splitext(path)[0] + "-cleared"


def add_older(text, still_wanted, kept_at: int) -> bool:
    """Put *text*, words kept at *kept_at* (time_ns) that only came back
    now (failed_dictations), below the newest entry, so Paste Last
    Dictation still types it, and below the entries that came back the
    same way and were said after it: two heard again after a restart go
    in the order said. Only while *still_wanted*() holds, asked under the
    lock, so a Clear History meanwhile isn't undone. Whether it's in: the
    newest already, said again since, it stays where it is."""
    text = _clean(text)

    def make():
        """Under the lock: put it in its place; whether it's there."""
        entries = _read_entries() if still_wanted() else None
        if entries is None:
            return False
        if entries[:1] == [text]:
            return True
        entries = [e for e in entries if e != text]
        at = 1 if entries and _key(entries[0]) not in _came_back else 0
        while at < len(entries) and _came_back.get(_key(entries[at]), 0) > kept_at:
            at += 1
        entries[at:at] = [text]
        if not _save(entries):
            return False
        _came_back[_key(text)] = kept_at
        _keep_only_listed(entries)
        return True
    return bool(text) and bool(_change(make, LOCK_WAIT_S))


def _key(text) -> bytes:
    """What _came_back knows *text* by: not the words themselves."""
    return hashlib.blake2b(text.encode(), digest_size=16).digest()


def _keep_only_listed(entries):
    """Let go of what came back and is no longer among *entries*, the list
    as saved (cut to MAX_ENTRIES): cleared (from the tray's process too),
    taken out or pushed off the end."""
    for gone in set(_came_back).difference(_key(e) for e in entries[:MAX_ENTRIES]):
        del _came_back[gone]


def forget(text, put_back=""):
    """Take *text* back out: it went in first, then wasn't typed after all
    (a password field), so it may be the password itself. *put_back* is the
    entry it grew out of (Type at pause), which goes back in its place.
    A removal (_change): it waits REMOVAL_WAIT_S, then goes ahead. Never raises."""
    text, put_back = _clean(text), _clean(put_back)

    def make():
        entries = _read_entries()
        if entries is None:     # it may be there: none of the list is kept
            _drop_all()
            return
        if text not in entries:
            return
        entries = [e for e in entries if e != text]
        if put_back:
            entries = [put_back] + [e for e in entries if e != put_back]
        if not _save(entries):
            _drop_all()
        _keep_only_listed(entries)
    _change(make, REMOVAL_WAIT_S, removal=True)


def _drop_all():
    """The whole list goes, when a refused dictation, which may be a
    password, couldn't be taken out of it alone (a full disk)."""
    _came_back.clear()
    try:
        os.remove(history_path())
        logger.warning("Recent Dictations cleared: a refused dictation couldn't be taken "
                       "out of them alone")
    except OSError as e:
        logger.error(f"Recent Dictations: a refused dictation is still in them ({e})")


def _save(entries) -> bool:
    """Write *entries* (newest first, cut to MAX_ENTRIES) as the list, whole
    or not at all; nothing without a private runtime folder. Whether it was
    written. Never raises."""
    path = history_path()
    if path is None:
        return False
    try:
        # Write to a temp file and rename, so a reader never sees half a file.
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".talktype-history-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:  # mkstemp makes it 0600
                json.dump(entries[:MAX_ENTRIES], f)
            os.replace(tmp, path)
        except BaseException:
            os.unlink(tmp)
            raise
    except Exception as e:
        logger.warning(f"Could not save dictation history: {e}")
        return False
    return True


def clear():
    """Forget every recent dictation, and the recordings kept to be heard
    again, whose words would come back here (failed_dictations); False when
    either couldn't be deleted, or its time written down (cleared_at), which
    keeps out the words of a recording that couldn't be saved before it. A
    removal (_change): it waits REMOVAL_WAIT_S, so never on GTK's thread
    (clear_in_background)."""
    gone = [True]

    def make():
        """Under the lock: the list gone, the clear's time written, and the
        recordings kept to be heard again dropped."""
        _came_back.clear()      # in this process; the tray's clear is let go of later
        try:
            os.remove(history_path())
        except FileNotFoundError:
            pass
        except OSError as e:
            logger.warning(f"Could not clear dictation history: {e}")
            gone[0] = False
        try:
            write_text_atomic(_cleared_path(), str(time.time_ns()), keep_backup=False)
        except OSError as e:
            logger.warning(f"Recent Dictations: the clear couldn't be marked ({e.strerror})")
            gone[0] = False
        gone[0] = failed_dictations.discard_all() and gone[0]
    _change(make, REMOVAL_WAIT_S, removal=True)
    return gone[0]


def clear_in_background(then=None):
    """Clear History from a menu (the tray's, the GNOME extension's): clear()
    on a thread of its own, then *then*() on that thread. A clear that
    failed is said in a notification, since the list still shows what was
    asked to go."""
    def run():
        if not clear():
            from tuxtalk.ui.notify import notify
            notify(tr("Recent Dictations not cleared"),
                   tr("TuxTalk couldn't delete the list. Try Clear History again."))
        if then is not None:
            then()
    # Not a daemon: quitting the tray meanwhile must not drop the clear.
    threading.Thread(target=run, name="clear-history").start()


def paste_last_hint(hotkey):
    """The Recent Dictations menu's line about the Paste Last Dictation
    hotkey (config paste_last_hotkey), or None when it is turned off."""
    if not hotkey:
        return None
    return tr("{hotkey} types the newest one again").format(hotkey=shown_name(hotkey))


def full_text_lines(text, width=60, max_lines=10):
    """*text* wrapped into menu-sized lines, for the hover view in the tray.

    Keeps the dictation's own line breaks, drops blank lines (an empty menu
    item renders as a stray gap), and stops at *max_lines* with an ellipsis.
    Only the display is trimmed; Copy always copies the whole dictation.
    """
    import textwrap
    lines = []
    for paragraph in text.splitlines():
        lines.extend(textwrap.wrap(paragraph, width=width))
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip() + " \u2026"
    return lines


def preview(text, limit=PREVIEW_CHARS):
    """One-line menu label for *text*: line breaks flattened, long text cut."""
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[:limit - 1].rstrip() + "…"
