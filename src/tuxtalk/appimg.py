"""TuxTalk installed by appimg (github.com/MrGilfy/appimg), a manager that
keeps AppImages in ~/.local/share/appimages with a menu entry of its own.
That entry, marked X-AppImg-Managed=true, is appimg's only record of the
install: rewritten, the app drops out of `appimg list` and its copy is left
behind untracked (issue #76). So an AppImage appimg installed is left to
appimg: no copy into ~/AppImages, no menu entry of TuxTalk's own, the
entry never rewritten, and updates through appimg."""

import glob
import os
import re
from typing import Dict, Optional

from . import installation
from .exec_line import exec_program

# The line that marks an entry as appimg's.
MANAGED_LINE = "X-AppImg-Managed=true"
_SLUG = "X-AppImg-Slug"
_SLUG_SHAPE = re.compile(r"[a-z0-9][a-z0-9._-]*", re.IGNORECASE)
# Where appimg reads an update from: the AppImage's own update information,
# else a source set by hand ("manual" when it has none).
_UPDATE_INFO = "X-AppImg-UpdateInfo"
_UPDATE_SOURCE = "X-AppImg-UpdateSource"
REPO_SOURCE = "github:ronb1964/TuxTalk"


def _entries_dir() -> str:
    """The folder appimg writes its menu entries to."""
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(data, "applications")


def _main_group(text: str) -> Dict[str, str]:
    """The keys of a desktop entry's [Desktop Entry] group."""
    keys, in_main = {}, False
    for line in text.splitlines():
        if line.startswith("["):
            in_main = line.strip() == "[Desktop Entry]"
        elif in_main and "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            keys.setdefault(key.strip(), value.strip())
    return keys


def is_managed_entry(path: str) -> bool:
    """Whether the desktop entry at *path* is one appimg wrote."""
    try:
        with open(path, encoding="utf-8") as f:
            return _main_group(f.read()).get("X-AppImg-Managed") == "true"
    except (OSError, UnicodeDecodeError):
        return False


def running_entry() -> Optional[Dict[str, str]]:
    """The keys of appimg's menu entry for the AppImage this TuxTalk runs
    from, or None when appimg didn't install it. Its entry is usually
    tuxtalk.desktop, but the name follows the file appimg was given."""
    running = installation.get_running_appimage_path()
    if not running:
        return None
    running = os.path.realpath(running)
    for path in sorted(glob.glob(os.path.join(_entries_dir(), "*.desktop"))):
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError):
            continue            # not ours to read; another entry may be
        if MANAGED_LINE not in text:
            continue
        keys = _main_group(text)
        program, _ = exec_program(keys.get("Exec", ""))
        if program and os.path.realpath(program) == running:
            return keys
    return None


def update_command(entry: Dict[str, str]) -> str:
    """The command that updates TuxTalk through appimg. An install with no
    update source (one from a file whose update information appimg didn't
    keep) is given TuxTalk's GitHub releases first, or appimg has nothing
    to check. A slug of any other shape than appimg's (a hand-edited
    entry) gives way to TuxTalk's usual one: the command is pasted into a
    terminal, where spaces, a ";" or a leading "-" would change it."""
    slug = entry.get(_SLUG) or ""
    if not _SLUG_SHAPE.fullmatch(slug):
        slug = "tuxtalk"
    update = f"appimg update {slug}"
    if entry.get(_UPDATE_INFO) or entry.get(_UPDATE_SOURCE, "manual") != "manual":
        return update
    return f"appimg update-source {slug} {REPO_SOURCE} && {update}"


def installed_appimage_path() -> str:
    """The AppImage that launch at login and the menu start: the copy in
    ~/AppImages, or the running AppImage when appimg installed it (appimg
    keeps its own copy, and the menu entry is appimg's)."""
    if running_entry():
        return installation.get_running_appimage_path()
    return installation.APPIMAGE_PATH
