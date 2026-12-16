"""GNOME's Alt+F8 (resize) and Alt+F7 (move) bindings during the hotkey test.

The first-run hotkey test clears them while it is open, because GNOME answers
Alt+F8 by sending the focused window an F8 without the Alt modifier, which
looks exactly like a real F8 press. gsettings keeps whatever is written across
reboots, so the original values are first saved to a file. Restoring deletes
the file; if the process dies before that (killed, crashed, logged out), the
next start finds the file and puts the bindings back.
"""
import json
import os
import subprocess

from . import gsettings
from .logger import setup_logger

logger = setup_logger(__name__)

SCHEMA = "org.gnome.desktop.wm.keybindings"
KEYS = ("begin-resize", "begin-move")
BACKUP_NAME = "gnome-keybindings-backup.json"


def _backup_path():
    from .config import get_data_dir
    return os.path.join(get_data_dir(), BACKUP_NAME)


def _reads_gnome_wm_keys():
    """Whether this desktop's window manager reads GNOME's keybindings:
    GNOME's, and Budgie's and GNOME Flashback's too, which desktop_detect
    keeps out of "gnome" (they run no GNOME Shell) but which name GNOME
    all the same."""
    return any("gnome" in os.environ.get(name, "").lower()
               for name in ("XDG_CURRENT_DESKTOP", "DESKTOP_SESSION"))


def _usable(saved) -> dict:
    """The bindings in *saved* that can be put back: each of KEYS whose
    value is text gsettings can be given (no NUL)."""
    if not isinstance(saved, dict):
        return {}
    return {key: value for key in KEYS
            if isinstance(value := saved.get(key), str) and "\0" not in value}


def restore(saved):
    """Put the saved bindings back; never raises (it runs from finally blocks).
    True once they all are.

    One failed key never skips the other. The backup file is deleted only
    once every key is back, so a failure is retried at the next start; a
    backup without both, readable or not, is kept and the hotkey test
    clears nothing more until the user's real values are known.
    """
    if saved is None:
        return True
    usable = _usable(saved)
    all_back = len(usable) == len(KEYS)
    if not all_back:
        logger.warning("The GNOME keybinding backup is damaged; it's kept, and only "
                       f"{sorted(usable) or 'none'} of its bindings put back")
    for key, value in usable.items():
        if gsettings.set_value(SCHEMA, key, value, timeout=5):
            logger.info(f"Restored {key} to {value}")
        else:
            all_back = False
    if all_back:
        try:
            os.remove(_backup_path())
        except FileNotFoundError:
            pass
        except OSError as e:
            logger.info(f"Could not remove the keybinding backup: {e}")
    return all_back


def restore_left_over():
    """Restore bindings a previous run cleared and never put back. False
    when some are still cleared (the backup then stays, for another try)."""
    try:
        with open(_backup_path(), encoding="utf-8") as f:
            saved = json.load(f)
    except FileNotFoundError:
        return True
    except (OSError, ValueError) as e:
        logger.warning(f"Unreadable GNOME keybinding backup: {e}")
        return False
    logger.warning("Putting back GNOME's Alt+F8/Alt+F7 bindings left cleared by a "
                   "hotkey test that didn't finish")
    return restore(saved)


def disable_for_hotkey_test():
    """Clear the bindings on GNOME. Returns what to pass to restore(), or None."""
    if not _reads_gnome_wm_keys():
        return None
    # A backup left by a run that died holds the real values; reading the
    # bindings now would only find the cleared ones, and saving those over
    # the backup would lose the real ones for good.
    if not restore_left_over():
        logger.warning("Not clearing GNOME keybindings: earlier ones aren't back yet")
        return None
    try:
        saved = {key: subprocess.check_output(["gsettings", "get", SCHEMA, key],
                                              text=True, timeout=5).strip()
                 for key in KEYS}
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError) as e:
        # Undecodable is unreadable too: a value that can't be read back
        # exactly couldn't be restored, so nothing is cleared.
        logger.info(f"Could not read GNOME keybindings: {e}")
        return None
    try:
        from .config import write_text_atomic
        path = _backup_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        # Whole or not at all: a half-written backup can't be read back, and
        # until it is, no hotkey test clears the bindings.
        write_text_atomic(path, json.dumps(saved), keep_backup=False)
    except Exception as e:
        # Without the backup a crash would lose them for good; leave them alone.
        logger.warning(f"Not clearing GNOME keybindings: could not save them ({e})")
        return None
    cleared = [key for key in KEYS if gsettings.set_value(SCHEMA, key, "[]", timeout=5)]
    logger.info(f"Cleared GNOME's {' and '.join(cleared) or 'no'} keybindings for the "
                "hotkey test")
    return saved
