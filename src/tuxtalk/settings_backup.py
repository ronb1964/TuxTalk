"""Back up and restore TuxTalk's settings.

Two uses:
- A backup file the user saves and loads from Preferences → System, to move
  to another computer or keep through a reinstall. It holds the settings, the
  snippets and voice commands, Your Words (with the fixes Fix a Word saves
  under them) and the usage stats.
- Automatic copies, so a change or an update that went wrong can be undone.
  The tray takes one at startup when the settings changed since the last one,
  and keeps the last KEEP. They hold the same but the stats: rolling back a
  setting mustn't take away today's word count.

Both are ordinary zip files with a small manifest, read by the same code. The
manifest lists the files there were none of, so restoring takes away the
snippets or words added since; a backup from before 0.19 lists none, and
leaves them be.
Models and the CUDA / Vulkan files are not included: they are large and
download again by themselves.
"""
import dataclasses
import datetime
import json
import os
import re
import tempfile
import zipfile
import zlib
from dataclasses import dataclass

from tuxtalk import config, custom_words, settings_schema
from tuxtalk.service import stats
from tuxtalk.i18n import ntr, tr
from tuxtalk.logger import setup_logger
from tuxtalk.plain_words import clock_said, date_said

logger = setup_logger(__name__)

# Kept from TalkType, so every backup ever saved still loads.
MANIFEST = "talktype-backup.json"
# The app names a backup may carry: TuxTalk, and TalkType for backups saved
# before the rename (they must keep loading).
_OUR_APP_NAMES = ("TuxTalk", "TalkType")
KEEP = 10                       # automatic copies kept
LIST_MAX = 15                   # restore points listed; more opens as a grid on Wayland
_SETTINGS = "config.toml"
_COMMANDS = "custom_commands.toml"
_WORDS = "custom_words.txt"          # Your Words (custom_words.py)
_STATS = "stats.json"
# The settings files a computer may not have yet, in words.
_OPTIONAL = (_COMMANDS, _WORDS)
_OPTIONAL_WORDS = {_COMMANDS: tr("snippets and voice commands"), _WORDS: tr("Your Words")}
_COPY_NAME = re.compile(r"^settings-(\d{8}-\d{6})\.zip$")
_BOOKKEEPING_LINE = re.compile(rb'^(?:last_update_check|auto_update_(?:tried|told))\s*=.*\n?',
                               re.MULTILINE)
_DEVICE_NAMES = {"cuda": "CUDA", "vulkan": "Vulkan"}
# Largest member read from a backup. Real ones are a few kilobytes; the cap
# keeps a damaged or crafted zip from filling memory while Preferences waits.
_MAX_MEMBER_BYTES = 4 * 1024 * 1024


def _parse_toml(text):
    """config's TOML reader: tomllib from Python 3.11, the toml package on
    3.10, which the AppImage runs, so importing tomllib directly here would
    crash the AppImage at startup."""
    return config.parse_toml_text(text)


class BackupError(Exception):
    """A file that isn't a TuxTalk backup, or is damaged. The message is
    written for the user."""


@dataclass
class Backup:
    """The contents of a backup file or automatic copy."""
    version: str                # the TuxTalk version that made it
    created: str                # ISO date and time
    files: dict                 # name in the zip -> bytes
    absent: tuple = ()          # _OPTIONAL files there were none of when it was made


@dataclass
class Snapshot:
    """A restore point Preferences lists: where it is and when it was made."""
    path: str
    when: datetime.datetime
    kind: str = "auto"          # "auto": a copy TuxTalk took; "file": the user's backup


def _now():
    return datetime.datetime.now()


def when_label(when, now=None, twenty_four=None):
    """'Today 8:43 AM', 'Yesterday 9:50 PM' or 'Oct 10, 2026, 9:50 PM', with
    21:50 instead of 9:50 PM where the region uses a 24-hour clock."""
    now = now or _now()
    clock = clock_said(when, twenty_four)
    if when.date() == now.date():
        return tr("Today {clock}").format(clock=clock)
    if when.date() == now.date() - datetime.timedelta(days=1):
        return tr("Yesterday {clock}").format(clock=clock)
    return tr("{date}, {clock}").format(date=date_said(when.date(), short=True), clock=clock)


def suggested_name():
    """Save Backup's file name. With the time, so a second backup the same
    day doesn't ask to replace the first."""
    return f"TuxTalk-settings-{_now():%Y-%m-%d-%H%M}.zip"


def _setting_files():
    """The settings files by their name inside a backup. Read at call time,
    so the paths follow DEV_MODE and Flatpak like the rest of config."""
    return {_SETTINGS: config.CONFIG_PATH, **_optional_paths()}


def snapshots_dir():
    """Where the automatic copies live, next to the settings."""
    return os.path.join(os.path.dirname(config.CONFIG_PATH), "backups")


_LAST_SAVED = "last-saved-backup"
_FOLDER = "backup-folder"
# Names the copy taken just before a restore, while the restore writes.
_PENDING = "restore-pending"
# A zip being written (_write_zip); one stays if TuxTalk is killed meanwhile.
_TEMP_PREFIX = ".talktype-backup-"
# What a kill leaves of those, and of the record of a restore being written.
_TEMP_NAME = re.compile(re.escape(_TEMP_PREFIX) + r"[a-z0-9_]{8}\.tmp"
                        + "|" + re.escape(_PENDING) + config.ATOMIC_TEMP)


def is_ours(name):
    """Whether the file *name* in snapshots_dir() is one this module writes:
    the uninstall deletes only these, since someone may keep files of their
    own in a folder named backups."""
    return (name in (_LAST_SAVED, _FOLDER, _PENDING) or _COPY_NAME.match(name) is not None
            or _TEMP_NAME.fullmatch(name) is not None)


def _read_bytes(path):
    """*path*'s bytes, or None when there's no such file."""
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None


def _current_files(with_stats):
    """This computer's settings files (and stats, if *with_stats*) by their name in a backup."""
    paths = _setting_files()
    if with_stats:
        paths[_STATS] = stats.stats_path()
    files = {}
    for name, path in paths.items():
        data = _read_bytes(path)
        if data is not None and len(data) > _MAX_MEMBER_BYTES:
            # Saved, it would be refused when read back: every copy then
            # unusable, and a copy taken at each start for none matching.
            raise BackupError(tr("{file} is too large to back up: over 4 MB. Make it "
                                 "smaller first.").format(file=os.path.basename(path)))
        if data is not None:
            files[name] = data
    return files


def _write_zip(path, files):
    """Write the zip beside *path* and rename it into place, so a full disk
    never leaves half a backup. Readable by the user only: commands can hold
    an email address or a signature."""
    from tuxtalk import __version__
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    manifest = {"app": "TuxTalk", "version": __version__,
                "created": _now().isoformat(timespec="seconds"),
                "absent": [name for name in _OPTIONAL if name not in files]}
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=_TEMP_PREFIX, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f, zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(MANIFEST, json.dumps(manifest, indent=1))
            for name, data in files.items():
                z.writestr(name, data)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _last_saved_path():
    """When a backup file was last saved, for "Last saved:" in Preferences.
    Kept out of config.toml: Preferences writing a setting outside Apply/OK
    moves the baseline Apply compares against."""
    return os.path.join(snapshots_dir(), _LAST_SAVED)


def last_saved():
    """When a backup file was last saved here, or None."""
    data = _read_bytes(_last_saved_path())
    try:
        return datetime.datetime.fromisoformat(data.decode().strip()) if data else None
    except (UnicodeDecodeError, ValueError):
        return None


def _folder_path():
    """The folder the user picked for backup files, kept beside the copies
    for the same reason as _last_saved_path."""
    return os.path.join(snapshots_dir(), _FOLDER)


def backup_folder():
    """The folder the user picked for backup files, or None when none was
    picked or it no longer exists (deleted, renamed, an unplugged drive)."""
    data = _read_bytes(_folder_path())
    try:
        folder = data.decode().strip() if data else ""
    except UnicodeDecodeError:
        return None
    return folder if folder and os.path.isdir(folder) else None


def set_backup_folder(folder):
    """Remember *folder* for Save Backup and Load Backup to open in."""
    os.makedirs(snapshots_dir(), mode=0o700, exist_ok=True)
    with open(_folder_path(), "w", encoding="utf-8") as f:   # backup_folder decodes UTF-8
        f.write(folder)


def write_backup(path):
    """Save the settings, commands and stats to the backup file *path*."""
    files = _current_files(with_stats=True)
    if _SETTINGS not in files:
        raise BackupError(tr("There are no settings to back up yet."))
    # One Load Backup would refuse isn't saved.
    damaged = next((name for name in files if name != _STATS and _damaged(name, files[name])),
                   None)
    if damaged:
        raise BackupError(tr("Your {file} can't be read, so no backup was saved. Fix it or "
                             "move it out of TuxTalk's folder first.").format(file=damaged))
    _write_zip(path, files)
    try:
        os.makedirs(snapshots_dir(), mode=0o700, exist_ok=True)
        with open(_last_saved_path(), "w", encoding="utf-8") as f:
            f.write(_now().isoformat(timespec="seconds"))
    except OSError as e:
        logger.warning(f"Could not note when the backup was saved: {e}")


def read_backup(path, own_copy=False):
    """Open a backup file, or with *own_copy* one of the automatic copies
    (_checked). Raises BackupError when it isn't one, or its settings are
    damaged, before anything is changed."""
    return _checked(*_read_zip(path), own_copy=own_copy)


def _read_zip(path):
    """A backup file's manifest and files as they are, their settings
    unchecked. Raises BackupError when it isn't one, or can't be read."""
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if MANIFEST not in names:
                raise BackupError(tr("This file isn't a TuxTalk settings backup."))
            wanted = [n for n in (MANIFEST, _SETTINGS, _COMMANDS, _WORDS, _STATS) if n in names]
            if any(z.getinfo(n).file_size > _MAX_MEMBER_BYTES for n in wanted):
                raise BackupError(
                    tr("This file is far too big to be a TuxTalk settings backup."))
            manifest = json.loads(z.read(MANIFEST))
            files = {n: z.read(n) for n in wanted if n != MANIFEST}
    except BackupError:
        raise
    except Exception as e:
        # Only zip reading and JSON parsing happen above, and damaged data
        # surfaces as many types (zlib.error, EOFError, RuntimeError for an
        # encrypted member, NotImplementedError for an unknown compression).
        raise BackupError(
            tr("This file isn't a TuxTalk settings backup, or it's damaged ({error}).").format(
                error=e)) from e
    if not isinstance(manifest, dict) or manifest.get("app") not in _OUR_APP_NAMES:
        raise BackupError(tr("This file isn't a TuxTalk settings backup."))
    return manifest, files


def _checked(manifest, files, own_copy=False):
    """The Backup read_backup read, as *manifest* and *files*. Raises
    BackupError when it isn't one of ours, or its settings are damaged.
    An automatic copy's (*own_copy*) snippets and Your Words go back as
    they were, damaged or not: this computer had them so, and turning the
    copy away would leave a restore taken over them, or one cut off
    part-way, with no way back."""
    if _SETTINGS not in files:
        raise BackupError(tr("This backup has no settings in it."))
    for name in (_SETTINGS,) if own_copy else (_SETTINGS, _COMMANDS, _WORDS):
        if name in files and _damaged(name, files[name], strict=not own_copy):
            raise BackupError(
                tr("The settings in this backup are damaged ({file}).").format(file=name))
    absent = manifest.get("absent")
    absent = tuple(name for name in _OPTIONAL if name not in files
                   and isinstance(absent, list) and name in absent)
    return Backup(version=str(manifest.get("version", "")),
                  created=str(manifest.get("created", "")), files=files, absent=absent)


def _damaged(name, data, strict=True):
    """Whether *data*, the file *name* of a backup, can't be read: settings
    that aren't TOML, snippets that aren't TOML or not a table of them, or
    anything that isn't UTF-8. *strict*: settings the app can't use either
    (_unusable); an automatic copy's go back as this computer had them."""
    try:
        text = data.decode("utf-8")
        if name in (_SETTINGS, _COMMANDS):
            parsed = _parse_toml(text)
            if name == _COMMANDS:
                config.snippets_in(parsed)
            elif strict:
                return _unusable(parsed)
    except (UnicodeDecodeError, ValueError):
        return True
    return False


def _unusable(values):
    """Whether settings *values* would break the app once in: empty, which
    the loader puts back to the defaults; nested past what writing them out
    can follow (RecursionError at every Preferences save); a number past
    Python's digit limit; or written out past what a copy may hold, so the
    copy before the next restore is refused and there's no way back."""
    try:
        text = settings_schema.settings_text(values)
    except (RecursionError, ValueError):
        return True
    return not values or len(text.encode("utf-8")) > _MAX_MEMBER_BYTES


def _defaults_text():
    """This computer's default settings, as config.toml's bytes."""
    return settings_schema.settings_text(dataclasses.asdict(config.defaults())).encode("utf-8")


def _lacks(device):
    """None when this computer can use *device* (CPU always can), else the
    note saying why not, with the {device} wanted and the one {kept} to fill
    in: with an NVIDIA card, a speech library built without CUDA; else the
    missing card, whatever the library. Each is asked once: nvidia-smi and
    the library's check take a moment."""
    no_card = tr("The backup uses {device}, which this computer doesn't have, so the Device "
                 "stays on {kept}.")
    if device == "cuda":
        from tuxtalk.engines.cuda_helper import ctranslate2_has_cuda, detect_nvidia_gpu
        if not detect_nvidia_gpu():
            return no_card
        return None if ctranslate2_has_cuda() else tr(
            "The backup uses {device}, which the speech library installed here can't use, so "
            "the Device stays on {kept}.")
    if device == "vulkan":
        from tuxtalk.engines import whisper_vulkan
        return None if whisper_vulkan.is_offered() else no_card
    return None


def _fit_here(text, notes):
    """The restored settings *text*, fitted to this computer, with a note
    for each change: saving what you dictate to the log left off when it's
    off here (a backup made while troubleshooting turned it on with none of
    the warning Preferences gives first), and the device swapped for this
    computer's own when it can't use the backup's (one from an NVIDIA
    computer, loaded on one without). Fitted, the rest comes across as
    Preferences writes it: comments go, dates become text. An automatic
    copy's settings that can't be written out (_unusable) go back as
    they were, unfitted: this computer had them so."""
    values, here, earlier = _parse_toml(text), _current_settings(), len(notes)
    if not _logging_kept_off(values, here, notes) | _device_fitted(values, here, notes):
        return text
    if _unusable(values):
        del notes[earlier:]
        return text
    return settings_schema.settings_text(values)


def _logging_kept_off(values, here, notes):
    """Turn log_transcripts off in *values* if it's on there and not *here*.
    Whether a change was made."""
    if not settings_schema.is_on(values.get("log_transcripts")) \
            or settings_schema.is_on(here.get("log_transcripts")):
        return False
    values["log_transcripts"] = False
    notes.append(tr("These settings log what you dictate, which stays off here: turn on Log "
                    "transcribed text in Preferences, Text, Fine-tuning, if you need it."))
    return True


def _device_fitted(values, here, notes):
    """Swap the device in *values* for this computer's (*here*) or the CPU
    when this computer can't use it. Whether a change was made."""
    wanted = values.get("device")
    lacks = _lacks(wanted) if wanted else None
    if lacks is None:
        return False
    keep = here.get("device") or "cpu"
    if keep == wanted or _lacks(keep) is not None:
        keep = "cpu"
    values["device"] = keep
    notes.append(lacks.format(device=_DEVICE_NAMES.get(wanted, wanted),
                              kept=_DEVICE_NAMES.get(keep, "CPU")))
    return True


def _current_settings():
    """This computer's settings as a dict, empty when there are none or
    they aren't valid TOML. Raises OSError when the file can't be read."""
    current = _read_bytes(config.CONFIG_PATH)
    try:
        return _parse_toml(current.decode("utf-8")) if current is not None else {}
    except (UnicodeDecodeError, ValueError):
        return {}


def _merge_stats(data, notes):
    """Add the backup's days to this computer's, keeping the higher count for
    a day both have, so loading a backup never loses any dictation."""
    try:
        theirs = json.loads(data).get("days", {})
    except (ValueError, AttributeError):
        return
    try:
        merged = stats.merge_days(theirs)
    except OSError as e:
        # The settings are already in place; a failed stats write must not
        # turn the whole restore into an error. The stats file itself is
        # untouched, so this note must not suggest resetting it.
        logger.warning(f"Could not add the backup's stats: {e}")
        notes.append(tr("The backup's usage stats couldn't be saved, so your current "
                        "stats were left as they are."))
        return
    if not merged:
        notes.append(tr("Your usage stats couldn't be read, so the backup's stats weren't "
                        "added to them. Reset Stats on the Stats tab starts them fresh."))


class _HalfRestored(BackupError):
    """A restore that failed part-way and couldn't put every file back."""


def _write_all_or_none(writes):
    """Write each (path, text) of *writes*, a text of None removing the
    file; if one fails (a full disk), put back the ones already written, so
    the settings are never half the backup's and half the old ones, and
    raise BackupError (_HalfRestored when a file couldn't be put back
    either). Every original is read first, as it is, so one that can't be
    read changes nothing."""
    # Under config.toml's lock, as every other save of it: a save by
    # another process meanwhile would be half under the backup's.
    with config.locked():
        _write_each(writes)


def _write_each(writes):
    """_write_all_or_none's work, under the settings' lock."""
    try:
        before = {path: _read_bytes(path) for path, _ in writes}
    except OSError as e:
        raise BackupError(tr("Your current settings couldn't be read, so nothing was "
                             "changed ({error}).").format(error=e)) from e
    written = []
    try:
        for path, text in writes:
            if text is not None:
                config.write_text_atomic(path, text)
            elif before[path] is not None:
                os.remove(path)
            written.append(path)
    except OSError as e:
        stuck = [path for path in reversed(written) if not _put_back(path, before[path])]
        if stuck:
            raise _HalfRestored(
                ntr("The backup couldn't be loaded ({error}), and {count} of your settings "
                    "files couldn't be put back either. The copy saved just before is under "
                    "Earlier settings: restore it once there's room.",
                    "The backup couldn't be loaded ({error}), and {count} of your settings "
                    "files couldn't be put back either. The copy saved just before is under "
                    "Earlier settings: restore it once there's room.", len(stuck)).format(
                        error=e, count=len(stuck))) from e
        raise BackupError(tr("The backup couldn't be loaded, so your settings are as they "
                             "were ({error}).").format(error=e)) from e


def _put_back(path, old) -> bool:
    """Undo one write of _write_all_or_none: *old* bytes, or no file. True
    when it was put back."""
    try:
        if old is None:
            os.remove(path)
        else:
            config.write_text_atomic(path, old)
        return True
    except OSError as e:
        logger.error(f"Couldn't put {path} back after a failed restore: {e}")
        return False


def _optional_paths():
    """Where each of _OPTIONAL is on this computer."""
    return {_COMMANDS: config.CUSTOM_COMMANDS_PATH, _WORDS: custom_words.path()}


def _holds_entries(name, data, if_unreadable):
    """Whether *data*, the bytes of the _OPTIONAL file *name* (None: no
    file), holds a snippet or a word: *if_unreadable* for one that can't
    be read. This computer's counts as holding some, so the note never misses
    a loss; an automatic copy's (_checked) as none, as it types none."""
    if data is None:
        return False
    try:
        text = data.decode("utf-8")
        if name == _WORDS:
            return bool(custom_words.parse(text))
        return bool(config.snippets_in(_parse_toml(text)))
    except (UnicodeDecodeError, ValueError):
        return if_unreadable


def _held_here(name):
    """Whether this computer's _OPTIONAL file *name* holds a snippet or a word."""
    try:
        return _holds_entries(name, _read_bytes(_optional_paths()[name]), if_unreadable=True)
    except OSError:
        return True             # can't be read: it may


def _removed_here(backup):
    """What restoring *backup* takes away from this computer, in words: the
    snippets or Your Words this computer has and the backup has none of.
    Preferences writes both files with only their header when there are
    none, so a file in the backup can be as empty as one it lacks."""
    return [_OPTIONAL_WORDS[name] for name in _OPTIONAL
            if (name in backup.files or name in backup.absent)
            and not _holds_entries(name, backup.files.get(name), if_unreadable=False)
            and _held_here(name)]


def removal_note(backup, done=False):
    """The sentence saying what restoring *backup* removes here (or, once
    *done*, removed), or ""."""
    removed = _removed_here(backup)
    if not removed:
        return ""
    items = tr("{first} or {last}").format(first=removed[0], last=removed[-1]) \
        if len(removed) == 2 else removed[0]
    note = tr("This backup has no {items}, so the ones on this computer were removed. Earlier "
              "settings, on the System tab, can bring them back.") if done else tr(
        "This backup has no {items}, so the ones on this computer are removed. Earlier "
        "settings, on the System tab, can bring them back.")
    return note.format(items=items)


def _writes(backup, settings_text):
    """What restoring *backup* writes, as (path, text or bytes, or None to
    remove), with *settings_text* for its settings. The others as bytes:
    an automatic copy's may not be UTF-8 (_checked)."""
    paths = _optional_paths()
    return [(config.CONFIG_PATH, settings_text)] + [
        (paths[name], backup.files.get(name))
        for name in _OPTIONAL if name in backup.files or name in backup.absent]


def _pending_path():
    """The record of a restore under way (_PENDING)."""
    return os.path.join(snapshots_dir(), _PENDING)


def _pending_name():
    """The copy the record of a restore under way names, or None. Raises
    OSError when the record is there but can't be read."""
    data = _read_bytes(_pending_path())
    return None if data is None else data.decode("utf-8", "replace").strip()


def restore(backup):
    """Replace the settings and commands with *backup*'s, after saving the
    current ones as an automatic copy (so this can be undone). Stats, when
    the backup has them, are merged rather than replaced. While the files
    are written, a record names that copy: a restore cut off between them
    (killed, a power cut) is undone at the next start
    (recover_cut_off_restore).

    Returns notes for the user, such as a device kept for this computer.
    """
    notes = []
    # Under the settings' lock from reading this computer's settings to the
    # last write: a save by another process in between would be in neither,
    # and lost (logging turned off there, back on here), or the note would
    # tell of files the copy doesn't hold.
    try:
        with config.locked():
            settings = _fit_here(backup.files[_SETTINGS].decode("utf-8"), notes)
            removing = removal_note(backup, done=True)
            _replace_files(_writes(backup, settings))
    except OSError as e:        # the lock itself: nothing was done
        raise _nothing_changed(e) from e
    if removing:
        notes.append(removing)
    if _STATS in backup.files:
        _merge_stats(backup.files[_STATS], notes)
    logger.info(f"Settings restored from a backup made {backup.created} "
                f"by TuxTalk {backup.version}")
    return notes


def _nothing_changed(error):
    """The BackupError for a restore stopped before it changed anything."""
    return BackupError(tr("Your current settings couldn't be saved as a copy first, "
                          "so nothing was changed ({error}).").format(error=error))


def _replace_files(writes):
    """restore()'s work under the lock: the copy to undo it, the record
    naming that copy, *writes*, and the record forgotten unless a file
    couldn't be put back (the next start puts the copy back then)."""
    try:
        # The copy just taken, or when none was needed the newest, which
        # holds these very files (but for an older update-check time, which
        # only makes the next check come sooner). Not simply the newest by
        # name: names are local times, and in the hour repeated when the
        # clocks go back an older copy can sort newer.
        undo = _snapshot(for_restore=True)
        copies = list_snapshots()
        if undo is None and copies:
            undo = copies[0].path
        if undo is not None:
            config.write_text_atomic(_pending_path(), os.path.basename(undo),
                                     keep_backup=False)
    except Exception as e:
        raise _nothing_changed(e) from e
    try:
        _write_all_or_none(writes)
    except _HalfRestored:
        raise           # the record stays: the next start puts the copy back
    except BackupError:
        _forget_pending()       # every file was put back
        raise
    _forget_pending()


def _forget_pending():
    """Remove the record of a restore under way, now it's over."""
    try:
        os.remove(_pending_path())
    except FileNotFoundError:
        pass
    except OSError as e:
        logger.warning(f"Couldn't remove the note of a finished restore: {e}")


def recover_cut_off_restore():
    """At start, before anything reads the settings: a restore cut off
    between its file writes left some files the backup's and the rest the
    old ones. The copy taken just before it is put back whole; one that
    can't be written now is tried again at the next start. Never raises: it
    runs before the tray exists, and an unreadable note must not stop
    TuxTalk starting."""
    try:
        _recover_cut_off_restore()
    except Exception as e:
        logger.warning(f"Could not check for a restore of the settings cut off part-way: {e}")


def _recover_cut_off_restore():
    """recover_cut_off_restore's work, which may raise."""
    name = _pending_name()
    if name is None:
        return
    try:
        if not _COPY_NAME.match(name):
            raise BackupError(f"the note names no copy ({name!r})")
        copy = read_backup(os.path.join(snapshots_dir(), name), own_copy=True)
        # Taken from these very files just before: what it lacks wasn't
        # there, whatever an older manifest says.
        copy.absent = tuple(n for n in _OPTIONAL if n not in copy.files)
    except BackupError as e:
        logger.warning(f"A restore of the settings was cut off part-way, and the copy "
                       f"from before it can't be read: {e}")
        _forget_pending()
        return
    try:
        _write_all_or_none(_writes(copy, copy.files[_SETTINGS].decode("utf-8")))
    except BackupError as e:
        logger.warning(f"A restore of the settings was cut off part-way; the settings "
                       f"from before it couldn't be put back yet: {e}")
        return
    logger.info(f"Put back the settings from before a restore that was cut off part-way "
                f"({name})")
    _forget_pending()


def list_snapshots():
    """The automatic copies, newest first."""
    try:
        names = os.listdir(snapshots_dir())
    except FileNotFoundError:
        return []
    copies = []
    for name in names:
        match = _COPY_NAME.match(name)
        if not match:
            continue
        try:
            when = datetime.datetime.strptime(match.group(1), "%Y%m%d-%H%M%S")
        except ValueError:
            logger.info(f"Skipped {name}: its name holds no real date")
            continue
        copies.append(Snapshot(os.path.join(snapshots_dir(), name), when))
    return sorted(copies, key=lambda c: c.when, reverse=True)


def _made_at(path):
    """When the backup file *path* was made, from its manifest, or None when
    it isn't a TuxTalk backup. Reads only the manifest, so a folder of
    backups lists quickly."""
    try:
        with zipfile.ZipFile(path) as z:
            if z.getinfo(MANIFEST).file_size > _MAX_MEMBER_BYTES:
                return None     # read_backup turns it away too
            manifest = json.loads(z.read(MANIFEST))
        if manifest.get("app") not in _OUR_APP_NAMES:
            return None
        when = datetime.datetime.fromisoformat(manifest["created"])
    except (zipfile.BadZipFile, OSError, KeyError, ValueError, AttributeError, TypeError,
            zlib.error, EOFError, RuntimeError, NotImplementedError):
        # Damaged data surfaces as zlib.error or EOFError, an encrypted
        # member as RuntimeError, an unknown compression as NotImplementedError.
        return None
    # The copies' times are plain local ones; a zone (a hand-edited
    # manifest) can't be sorted beside them.
    return when.astimezone().replace(tzinfo=None) if when.tzinfo else when


def restore_points():
    """Everything Preferences offers to go back to, newest first, at most
    LIST_MAX: the automatic copies, and the user's own backup files in the
    backup folder they picked."""
    points = list_snapshots()
    folder = backup_folder()
    if folder:
        # The copies' own folder picked as the backup folder: they're listed
        # once, as copies, not again as files (refused over damaged snippets).
        copies_here = os.path.realpath(folder) == os.path.realpath(snapshots_dir())
        try:
            names = os.listdir(folder)
        except OSError:
            names = []
        for name in names:
            path = os.path.join(folder, name)
            if copies_here and _COPY_NAME.match(name):
                continue
            if name.lower().endswith(".zip") and os.path.isfile(path):
                when = _made_at(path)
                if when:
                    points.append(Snapshot(path, when, "file"))
    # On a tie (a backup saved the second TuxTalk started), the user's file first.
    return sorted(points, key=lambda p: (p.when, p.kind == "file"), reverse=True)[:LIST_MAX]


def _snapshot(for_restore=False):
    """Save the settings and commands as an automatic copy, unless they are
    the same as in the newest copy, the update check's time aside. Keeps
    the last KEEP, the new one and the one a restore under way names among
    them. Returns the new copy's path, or None when nothing needed saving.
    Raises when the copy could not be written. *for_restore*: the one a
    restore takes, of the defaults where there's no settings file."""
    files = _current_files(with_stats=False)
    if _SETTINGS not in files:
        if not for_restore:
            return None
        # No settings file here means the defaults: in the copy a restore
        # takes, so the snippets and words beside it go in it too, where
        # none was taken and the restore removed them for good.
        files[_SETTINGS] = _defaults_text()
    copies = list_snapshots()
    if copies:
        # As written, unchecked: a copy of a damaged file is damaged too,
        # and one more each start would push the good ones out.
        try:
            newest = _read_zip(copies[0].path)[1]
            if _without_bookkeeping(newest) == _without_bookkeeping(files):
                return None
        except BackupError as e:
            logger.warning(f"The newest settings copy can't be read, so a new one is "
                           f"taken: {os.path.basename(copies[0].path)}: {e}")
    # Named by the second, and a copy taken the same second as the last
    # one (a restore right after startup) must not overwrite it.
    when = _now()
    while True:
        path = os.path.join(snapshots_dir(), f"settings-{when:%Y%m%d-%H%M%S}.zip")
        if not os.path.exists(path):
            break
        when += datetime.timedelta(seconds=1)
    os.makedirs(snapshots_dir(), mode=0o700, exist_ok=True)
    _write_zip(path, files)
    logger.info(f"Saved a copy of the settings: {os.path.basename(path)}")
    # Once the new copy exists the undo point is there; failing to trim the
    # old ones is only untidy. Never the new copy, nor the one a restore
    # under way names, by sorting: with the clock behind the newest copies
    # (a flat CMOS battery before the network sets it) both sort oldest.
    try:
        pending = _pending_name()
    except OSError:
        pending = None      # recover_cut_off_restore says why at start
    keep = (os.path.basename(path), pending)
    copies = list_snapshots()
    others = [copy for copy in copies if os.path.basename(copy.path) not in keep]
    for old in others[KEEP - (len(copies) - len(others)):]:
        try:
            os.remove(old.path)
        except OSError as e:
            logger.warning(f"Could not remove an old settings copy: {e}")
    return path


def _without_bookkeeping(files):
    """*files* with the settings' notes on updates left out: the daily
    check's time alone took a copy each day, and ten days pushed out every
    real change."""
    settings = files.get(_SETTINGS)
    if settings is None:
        return files
    return {**files, _SETTINGS: _BOOKKEEPING_LINE.sub(b"", settings)}


def snapshot_if_changed():
    """_snapshot() for the tray's startup. Never raises: a missed copy
    mustn't stop TuxTalk starting."""
    try:
        return _snapshot()
    except Exception as e:
        logger.warning(f"Could not save a copy of the settings: {e}")
        return None
