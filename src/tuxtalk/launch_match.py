"""Which menu entry starts the same program, the same way, as a command line:
the app an Xfce helper runs (xfce_helpers), for app_finder's default apps.

The same program, by its name or the file it leads to (google-chrome-stable
is google-chrome), with the same arguments and the same settings: never
another profile ("-P Work"), a private window, a web app (--app-id),
Thunar's Bulk Rename, another Flatpak branch, or a shell in the app's
sandbox. A Flatpak is known by its app id, also when it's run through
Flatpak's exports/bin. When two entries can't be told apart, or nothing is
sure, there's no answer: starting the wrong browser is worse than none.
"""
import configparser
import logging
import os
import re
import shlex
import shutil
from typing import NamedTuple

log = logging.getLogger(__name__)

# A word of an Exec line the desktop fills in (%u), or Flatpak's markers
# around the files it forwards (@@u %u @@).
_FILLED_IN = re.compile(r"%[a-zA-Z]|@@u?")
# Set in a Snap's entry for Ubuntu's old window matching: it runs the same.
_SNAP_HINT = "BAMF_DESKTOP_FILE_HINT"
_SYSTEM_FLATPAK = "/var/lib/flatpak"
# flatpak run's options that pick which installed copy runs.
_SELECTORS = ("--branch=", "--arch=", "--installation=")


def install_kind(commandline):
    """"flatpak", "snap" or "appimage" for how a menu entry's app is installed, else ""."""
    low = (commandline or "").lower()
    if "flatpak run" in low:
        return "flatpak"
    if "/snap/bin/" in low or "snap run" in low:
        return "snap"
    if ".appimage" in low:
        return "appimage"
    return ""


class Launch(NamedTuple):
    """What a command line starts."""
    install: str            # install_kind's
    # The program's names: as written and, installed the usual way, the
    # file it leads to (every Snap's leads to snap itself); a Flatpak's app id.
    names: frozenset
    args: tuple             # without what the desktop fills in
    env: frozenset          # (name, value) of its own settings, the last given of each
    path: str = ""          # the file it runs, installed the usual way and found
    # Its path is its own pick, not what PATH finds by that name
    # ("/opt/work/firefox"): only that very file is the same program.
    pinned: bool = False
    command: str = ""       # a Flatpak's: --command, else its app's own
    selectors: frozenset = frozenset()  # a Flatpak's --branch and the like


def entry_starting(command, apps):
    """The id of the menu entry among *apps* (Gio.AppInfo-like: get_id,
    get_commandline) that starts what *command* does, or None: the one at
    the very file it runs, else the one copy installed the same way, else
    the one copy there is (Xubuntu's helper runs /usr/bin/firefox, its
    entry the Snap's /snap/bin/firefox)."""
    wanted = what_starts(command)
    if wanted is None:
        return None
    found = [(app.get_id(), launch) for app in apps
             if (launch := what_starts(app.get_commandline())) and same_start(launch, wanted)]
    same_file = [found_id for found_id, launch in found
                 if launch.path and launch.path == wanted.path]
    if same_file:
        return same_file[0]     # the very program, run the same way: any of them
    alike = [found_id for found_id, launch in found if launch.install == wanted.install]
    pool = alike or [found_id for found_id, _ in found]
    return pool[0] if len(pool) == 1 else None


def same_start(entry: Launch, wanted: Launch) -> bool:
    """Whether a menu *entry*'s Launch starts what *wanted* does."""
    if wanted.pinned and not (wanted.path and entry.path == wanted.path):
        return False
    shared = {key for key, _ in entry.selectors} & {key for key, _ in wanted.selectors}
    return bool(entry.names & wanted.names) and entry.args == wanted.args \
        and entry.env == wanted.env and entry.command == wanted.command \
        and {s for s in entry.selectors if s[0] in shared} == \
        {s for s in wanted.selectors if s[0] in shared}


def what_starts(commandline):
    """*commandline*'s Launch, or None when it starts nothing."""
    try:
        words = shlex.split(commandline or "")
    except ValueError:
        return None
    install = install_kind(commandline)
    env = {}
    while words and (words[0] == "env" or "=" in words[0]):
        if words[0] != "env":
            name, _, value = words[0].partition("=")
            env[name] = value
        words = words[1:]
    if install == "snap":
        env.pop(_SNAP_HINT, None)
    if not words:
        return None
    if install == "flatpak":
        return _flatpak_start(words, env)
    return _program_start(words, install, env)


def _program_start(words, install, env):
    """The Launch of a program that isn't run by "flatpak run"; one in
    Flatpak's exports/bin is the Flatpak of that app id."""
    found = shutil.which(words[0])
    if found and f"{os.sep}exports{os.sep}bin{os.sep}" in found:
        app = os.path.basename(found)
        return Launch("flatpak", frozenset({app}), _args(words[1:]), frozenset(env.items()),
                      command=_flatpak_default_command(app))
    names, path, pinned = {os.path.basename(words[0])}, "", False
    if not install:
        path = os.path.realpath(found) if found else ""
        if path:
            names.add(os.path.basename(path))
        on_path = shutil.which(os.path.basename(words[0]))
        pinned = os.sep in words[0] and (
            not path or not on_path or os.path.realpath(on_path) != path)
    return Launch(install, frozenset(names), _args(words[1:]), frozenset(env.items()),
                  path, pinned)


def _flatpak_start(words, env):
    """The Launch of a "flatpak run" command's *words*, or None."""
    after_run = words[words.index("run") + 1:] if "run" in words else []
    at = next((i for i, w in enumerate(after_run) if not w.startswith("-")), None)
    if at is None:
        return None
    app, options = after_run[at], after_run[:at]
    command = next((o.split("=", 1)[1] for o in options if o.startswith("--command=")), "")
    selectors = {("--installation", o[2:]) for o in options if o in ("--user", "--system")}
    selectors |= {tuple(o.split("=", 1)) for o in options if o.startswith(_SELECTORS)}
    env.update(o.split("=", 2)[1:] for o in options
               if o.startswith("--env=") and o.count("=") >= 2)
    return Launch("flatpak", frozenset({app}), _args(after_run[at + 1:]),
                  frozenset(env.items()), command=command or _flatpak_default_command(app),
                  selectors=frozenset(selectors))


def _flatpak_default_command(app: str) -> str:
    """The command Flatpak runs for *app* when none is named: its
    metadata's, the user's copy first as Flatpak looks; "" unknown."""
    home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    for root in (os.path.join(home, "flatpak"), _SYSTEM_FLATPAK):
        path = os.path.join(root, "app", app, "current", "active", "metadata")
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                parser.read_file(f)
        except FileNotFoundError:
            continue
        except (OSError, configparser.Error) as exc:
            log.info("Couldn't read %s: %s", path, exc)
            continue
        return parser.get("Application", "command", fallback="")
    return ""


def _args(words) -> tuple:
    """A command's arguments, without what the desktop fills in."""
    return tuple(w for w in words if not _FILLED_IN.fullmatch(w))
