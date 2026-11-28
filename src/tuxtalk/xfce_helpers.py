"""The apps picked in Xfce's Default Applications, for the menu entries that
stand in for them.

Picking a browser there makes Xfce's own "Web Browser" entry
(xfce4-web-browser.desktop) the desktop's default for web links, not the
browser's; likewise "Mail Reader" and "File Manager". Those entries run
xfce-open --launch WebBrowser (exo-open on older Xfce), which starts the app
picked, so their windows are that app's and never the entry's own: TuxTalk
could neither bring the browser forward nor tell when it had the focus, and
a web search started a second window and gave up on it.

The pick is read as xfce-open reads it: helpers.rc names a helper
("custom-WebBrowser"), and the helper's file (xfce4/helpers/<name>.desktop)
the command, or the programs to look for in PATH where it says %B.
"""
import configparser
import logging
import os
import shutil

from .desktop_detect import config_home

log = logging.getLogger(__name__)

# Xfce's stand-in entries and the Default Applications choice each starts.
LAUNCHER_CATEGORIES = {
    "xfce4-web-browser.desktop": "WebBrowser",
    "xfce4-mail-reader.desktop": "MailReader",
    "xfce4-file-manager.desktop": "FileManager",
}
# Where Xfce's own helpers are, which it looks in whatever XDG_DATA_DIRS says.
_XFCE_DATA_DIR = "/usr/share"


def chosen_command(launcher_id: str) -> str:
    """The command the Xfce entry *launcher_id* (one of LAUNCHER_CATEGORIES)
    starts its app with ("librewolf"), or "" when it isn't one, nothing is
    picked, or the pick can't be read."""
    category = LAUNCHER_CATEGORIES.get(launcher_id)
    helper = _picked_helper(category) if category else ""
    if not helper:
        return ""
    path = _first_file(_data_dirs(), os.path.join("xfce4", "helpers", helper + ".desktop"))
    return _helper_command(path, category) if path else ""


def _picked_helper(category: str) -> str:
    """helpers.rc's *category* ("WebBrowser"): the user's, else the
    system's, as Xfce's own settings layer them. One set empty is no pick."""
    for folder in _config_dirs():
        path = os.path.join(folder, "xfce4", "helpers.rc")
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    key, sep, value = line.partition("=")
                    if sep and key.strip() == category:
                        return value.strip()
        except FileNotFoundError:
            continue
        except OSError as exc:
            log.info("Couldn't read %s: %s", path, exc)
    return ""


def _helper_command(path: str, category: str) -> str:
    """The command Xfce runs for the helper file *path*, its first, as Xfce
    reads it: %B is the first of X-XFCE-Binaries found in PATH, as a full
    path, and "" when there's none, or when the file isn't a helper for
    *category*. For a custom command with %s in it ("env MOZ_X11=1
    librewolf %s") Xfce writes only "env" there, and takes the command from
    X-XFCE-CommandsWithParameter instead."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str        # its keys have capitals: X-XFCE-Commands
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            parser.read_file(f)
    except (OSError, configparser.Error) as exc:
        log.info("Couldn't read Xfce's helper %s: %s", path, exc)
        return ""
    entry = parser["Desktop Entry"] if parser.has_section("Desktop Entry") else {}
    if entry.get("X-XFCE-Category") != category:
        return ""
    commands = _list(entry.get("X-XFCE-Commands", ""))
    if commands[:1] == ["env"]:
        with_parameter = entry.get("X-XFCE-CommandsWithParameter", "")
        commands = _list(with_parameter.replace("%s", "").replace('""', "")) or commands
    if not commands:
        return ""
    if "%B" not in commands[0]:
        return commands[0]
    binary = next(filter(None, map(shutil.which, _list(entry.get("X-XFCE-Binaries", "")))), "")
    return commands[0].replace("%B", binary) if binary else ""


def _list(value: str) -> list:
    """A desktop file's ";"-separated list."""
    return [item.strip() for item in value.split(";") if item.strip()]


def _first_file(folders, name):
    """The first of *folders* holding *name*, joined to it, or None."""
    return next((path for path in (os.path.join(folder, name) for folder in folders)
                 if os.path.isfile(path)), None)


def _config_dirs() -> list:
    """XDG's config folders, the user's first."""
    return [config_home(), *_folders("XDG_CONFIG_DIRS", "/etc/xdg")]


def _data_dirs() -> list:
    """XDG's data folders, the user's first, then Xfce's own."""
    home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return [home, *_folders("XDG_DATA_DIRS", "/usr/local/share:/usr/share"), _XFCE_DATA_DIR]


def _folders(variable: str, default: str) -> list:
    """The folders the ":"-separated *variable* lists, else *default*'s; an
    empty part is no folder (not the one TuxTalk runs in)."""
    return [d for d in (os.environ.get(variable) or default).split(":") if d]
