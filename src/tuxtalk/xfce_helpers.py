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

log = logging.getLogger(__name__)

# Xfce's stand-in entries and the Default Applications choice each starts.
LAUNCHERS = {
    "xfce4-web-browser.desktop": "WebBrowser",
    "xfce4-mail-reader.desktop": "MailReader",
    "xfce4-file-manager.desktop": "FileManager",
}


def chosen_command(launcher_id: str) -> str:
    """The command the Xfce entry *launcher_id* (one of LAUNCHERS) starts its
    app with ("librewolf"), or "" when it isn't one, nothing is picked, or
    the pick can't be read."""
    category = LAUNCHERS.get(launcher_id)
    helper = _picked_helper(category) if category else ""
    if not helper or "/" in helper:
        return ""
    path = _first_file(_data_dirs(), os.path.join("xfce4", "helpers", helper + ".desktop"))
    return _helper_command(path) if path else ""


def _picked_helper(category: str) -> str:
    """helpers.rc's *category* ("WebBrowser"): the user's, else the
    system's, as Xfce's own settings layer them."""
    for folder in _config_dirs():
        path = os.path.join(folder, "xfce4", "helpers.rc")
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    key, sep, value = line.partition("=")
                    if sep and key.strip() == category and value.strip():
                        return value.strip()
        except FileNotFoundError:
            continue
        except OSError as exc:
            log.info("Couldn't read %s: %s", path, exc)
    return ""


def _helper_command(path: str) -> str:
    """The first command of the helper file *path* that can run: %B is
    the first of its X-XFCE-Binaries found in PATH, as Xfce does."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str        # its keys have capitals: X-XFCE-Commands
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            parser.read_file(f)
    except (OSError, configparser.Error) as exc:
        log.info("Couldn't read Xfce's helper %s: %s", path, exc)
        return ""
    entry = parser["Desktop Entry"] if parser.has_section("Desktop Entry") else {}
    binaries = _list(entry.get("X-XFCE-Binaries", ""))
    for command in _list(entry.get("X-XFCE-Commands", "")):
        if "%B" not in command:
            return command
        binary = next((b for b in binaries if shutil.which(b)), None)
        if binary:
            return command.replace("%B", binary)
    return ""


def _list(value: str) -> list:
    """A desktop file's ";"-separated list."""
    return [item.strip() for item in value.split(";") if item.strip()]


def _first_file(folders, name):
    """The first of *folders* holding *name*, joined to it, or None."""
    return next((path for path in (os.path.join(folder, name) for folder in folders)
                 if os.path.isfile(path)), None)


def _config_dirs() -> list:
    """XDG's config folders, the user's first."""
    home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return [home, *(os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":")]


def _data_dirs() -> list:
    """XDG's data folders, the user's first."""
    home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return [home, *(os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")]
