"""Which menu entry starts the same program, the same way, as a command line:
the app an Xfce helper runs (xfce_helpers), for app_finder's default apps.

The same program, by its name or the file it leads to (google-chrome-stable
is google-chrome), with the same arguments, settings and options: never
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

from .desktop_detect import data_home

log = logging.getLogger(__name__)

# A word of an Exec line the desktop fills in (%u), or Flatpak's markers
# around the files it forwards (@@u %u @@).
_FILLED_IN = re.compile(r"%[a-zA-Z]|@@u?")
# Set in a Snap's entry for Ubuntu's old window matching: it runs the same.
_SNAP_HINT = "BAMF_DESKTOP_FILE_HINT"
_SYSTEM_FLATPAK = "/var/lib/flatpak"
# flatpak run's options that pick which installed copy runs.
_SELECTORS = ("--branch", "--arch", "--installation")
# Its options that take a value, as --branch=stable or --branch stable.
_VALUE_OPTIONS = {*_SELECTORS, "--command", "--env"}
# Where a distro's own programs are: a command there may be a wrapper of the
# file an entry runs (Arch's /usr/bin/firefox runs /usr/lib/firefox/firefox),
# so its name is enough. A path anywhere else ("/opt/work/firefox") is a
# pick of its own, and only that very file is the same program.
_SYSTEM_BIN_DIRS = frozenset({"/usr/bin", "/bin", "/usr/local/bin"})
# A launcher script's hand-over to the real program, and how long one can be.
_EXEC_LINE = re.compile(r'exec\s+"?([\w./+-]+)"?\s+"\$@"')
_WRAPPER_MAX_BYTES = 4096


def program_name(commandline):
    """The program a menu entry's Exec line starts: "firefox" for "/usr/bin/firefox %u".

    Skips "env" and its VAR=value words (Snap's entries), and reads Flatpak's
    --command= since the line itself starts "flatpak run".
    """
    try:
        words = shlex.split(commandline or "")
    except ValueError:
        return ""
    for word in words:
        if word.startswith("--command="):
            return word.split("=", 1)[1]
    for word in words:
        if word != "env" and "=" not in word:
            return os.path.basename(word)
    return ""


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
    pinned: bool = False    # a path outside _SYSTEM_BIN_DIRS: only that file is it
    command: str = ""       # a Flatpak's: --command, else its app's own
    selectors: frozenset = frozenset()  # a Flatpak's --branch and the like
    options: tuple = ()     # its other options (--clear-env), in order: these must agree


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
    """Whether a menu *entry*'s Launch starts what *wanted* does. A Flatpak
    whose command can't be known is no one's: nothing is sure to be it."""
    if wanted.pinned and not (wanted.path and entry.path == wanted.path):
        return False
    if wanted.install == "flatpak" and not wanted.command:
        return False
    return bool(entry.names & wanted.names) and entry.args == wanted.args \
        and entry.env == wanted.env and entry.command == wanted.command \
        and entry.options == wanted.options and _same_copy(entry, wanted)


def _same_copy(entry: Launch, wanted: Launch) -> bool:
    """Whether a Flatpak *entry* runs the copy *wanted* picks: a --branch or
    --arch *wanted* names, the entry names too (Flatpak's default may be
    another); an installation counts where both name one, since the entries
    Flatpak makes never do."""
    picks, entry_picks = dict(wanted.selectors), dict(entry.selectors)
    if any(entry_picks.get(key) != value for key, value in picks.items()
           if key != "--installation"):
        return False
    return "--installation" not in picks or "--installation" not in entry_picks \
        or picks["--installation"] == entry_picks["--installation"]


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
        return _exported_flatpak(found, words[1:], env)
    names, path, pinned = {os.path.basename(words[0])}, "", False
    if not install:
        path = os.path.realpath(found) if found else ""
        if path and os.path.dirname(path) in _SYSTEM_BIN_DIRS:
            path = _wrapper_target(path) or path
        if path:
            names.add(os.path.basename(path))
        pinned = os.sep in words[0] and (
            not path or os.path.dirname(os.path.abspath(words[0])) not in _SYSTEM_BIN_DIRS)
    return Launch(install, frozenset(names), _args(words[1:]), frozenset(env.items()),
                  path, pinned)


def _wrapper_target(path):
    """The file a distro's launcher script at *path* hands over to, read,
    never run: its last line "exec <program> "$@"" (Debian's /usr/bin/firefox
    ends "exec firefox-esr "$@"", Arch's "exec /usr/lib/firefox/firefox
    "$@""). None for anything else, and for a Snap's, whose file is snap
    itself, as every Snap's is."""
    try:
        with open(path, "rb") as f:
            head = f.read(_WRAPPER_MAX_BYTES)
    except OSError as exc:
        log.info("Couldn't read %s: %s", path, exc)
        return None
    if not head.startswith(b"#!") or len(head) >= _WRAPPER_MAX_BYTES:
        return None
    lines = head.decode("utf-8", "replace").splitlines()
    targets = [m.group(1) for line in lines if (m := _EXEC_LINE.fullmatch(line.strip()))]
    found = shutil.which(targets[-1]) if targets else None
    if not found or install_kind(found) == "snap":
        return None
    return os.path.realpath(found)


def _exported_flatpak(found, args, env):
    """The Launch of *found*, a command in a Flatpak installation's
    exports/bin: the Flatpak of its app id. Flatpak's script there names
    no installation, so which copy runs is Flatpak's usual pick."""
    app = os.path.basename(found)
    return Launch("flatpak", frozenset({app}), _args(args), frozenset(env.items()),
                  command=_in_app(_flatpak_default_command(app, {})))


def _flatpak_start(words, env):
    """The Launch of a "flatpak run" command's *words*, or None."""
    after_run = words[words.index("run") + 1:] if "run" in words else []
    options, at = _flatpak_options(after_run)
    if at >= len(after_run):
        return None
    named = dict(options)
    env.update(v.split("=", 1) for n, v in options if n == "--env" and "=" in v)
    selectors = {(n, v) for n, v in options if n in _SELECTORS}
    # In order: "--share=network --unshare=network" ends with no network.
    others = tuple((n, v) for n, v in options
                   if n not in _VALUE_OPTIONS and n != "--file-forwarding")
    return Launch("flatpak", frozenset({after_run[at]}), _args(after_run[at + 1:]),
                  frozenset(env.items()),
                  command=_in_app(named.get("--command") or _flatpak_default_command(
                      after_run[at], dict(selectors))),
                  selectors=frozenset(selectors), options=others)


def _in_app(command: str) -> str:
    """A Flatpak's *command* as the file it runs: one named without a folder
    ("chrome") is the app's own (/app/bin/chrome, first in the sandbox's
    PATH), which is what Flathub's Chrome entry names in full."""
    return command if not command or command.startswith("/") else "/app/bin/" + command


def _flatpak_options(after_run):
    """The options before the app id in *after_run*, as (name, value) pairs
    (--user is ("--installation", "user"), --system and the default
    installation "system"), and where the app id is."""
    options, at = [], 0
    while at < len(after_run) and after_run[at].startswith("-"):
        name, eq, value = after_run[at].partition("=")
        if not eq and name in _VALUE_OPTIONS and at + 1 < len(after_run):
            at += 1
            value = after_run[at]
        if name in ("--user", "--system"):
            name, value = "--installation", name[2:]
        if name == "--installation" and value == "default":
            value = "system"
        options.append((name, value))
        at += 1
    return options, at


def _flatpak_default_command(app: str, selectors: dict) -> str:
    """The command Flatpak runs for *app* when none is named, from the
    metadata of the copy *selectors* pick (--installation, --branch,
    --arch); with none, the user's copy first, as Flatpak looks. "" when
    it can't be known: another installation, an --arch with no --branch,
    or a file that can't be read."""
    installation = selectors.get("--installation")
    roots = {"user": [os.path.join(data_home(), "flatpak")], "system": [_SYSTEM_FLATPAK],
             None: [os.path.join(data_home(), "flatpak"), _SYSTEM_FLATPAK]}.get(installation, [])
    if "--branch" in selectors:
        deployment = [selectors.get("--arch") or os.uname().machine, selectors["--branch"]]
    elif "--arch" in selectors:
        return ""
    else:
        deployment = ["current"]
    for root in roots:
        path = os.path.join(root, "app", app, *deployment, "active", "metadata")
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                parser.read_file(f)
        except FileNotFoundError:
            continue
        except (OSError, configparser.Error) as exc:
            log.info("Couldn't read %s: %s", path, exc)
            return ""
        return parser.get("Application", "command", fallback="")
    return ""


def _args(words) -> tuple:
    """A command's arguments, without what the desktop fills in."""
    return tuple(w for w in words if not _FILLED_IN.fullmatch(w))
