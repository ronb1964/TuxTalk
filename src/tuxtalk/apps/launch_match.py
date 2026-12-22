"""Which menu entry starts the same program, the same way, as a command line:
the app an Xfce helper runs (xfce_helpers), for app_finder's default apps.

The same program, by its name or the file it leads to (google-chrome-stable
is google-chrome), with the same arguments, settings and options: never
another profile ("-P Work"), a private window, a web app (--app-id),
Thunar's Bulk Rename, another Flatpak branch, or a shell in the app's
sandbox. Launcher scripts are read to the program they hand over to; two
programs known that way are the same only at the same file, whatever
their names, and a script that can't be read through is only itself. A
Flatpak is known by its app id, also when it's run through Flatpak's
exports/bin. When two entries can't be told apart, or nothing is
sure, there's no answer: starting the wrong browser is worse than none.
"""
import configparser
import os
import re
import shlex
import shutil
from typing import NamedTuple

from tuxtalk.desktop_detect import data_home
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

# A word of an Exec line the desktop fills in (%u), or Flatpak's markers
# around the files it forwards (@@u %u @@).
_FILLED_IN = re.compile(r"%[a-zA-Z]|@@u?")
# Set in a Snap's entry for Ubuntu's old window matching: it runs the same.
_SNAP_HINT = "BAMF_DESKTOP_FILE_HINT"
_SYSTEM_FLATPAK = "/var/lib/flatpak"
# Where the system's other Flatpak installations are named (--installation=name).
_FLATPAK_INSTALLATIONS = "/etc/flatpak/installations.d"
# flatpak run's options that pick which installed copy runs.
_SELECTORS = ("--branch", "--arch", "--installation")
# Its options that take a value, as --branch=stable or --branch stable
# (flatpak run --help, 1.18): another one written with a space would have
# its value taken for the app id.
_VALUE_OPTIONS = {*_SELECTORS, "--command", "--env", "--cwd", "--runtime", "--runtime-version",
                  "--commit", "--runtime-commit", "--parent-pid", "--instance-id-fd",
                  "--app-path", "--app-fd", "--usr-path", "--usr-fd", "--bind-fd",
                  "--ro-bind-fd", "--env-fd", "--unset-env", "--share", "--unshare",
                  "--share-if", "--socket", "--nosocket", "--socket-if", "--device",
                  "--nodevice", "--device-if", "--allow", "--disallow", "--allow-if",
                  "--filesystem", "--nofilesystem", "--own-name", "--talk-name",
                  "--no-talk-name", "--system-own-name", "--system-talk-name",
                  "--system-no-talk-name", "--a11y-own-name", "--add-policy",
                  "--remove-policy", "--usb", "--nousb", "--usb-list", "--usb-list-file",
                  "--persist"}
# Where a distro's own programs are: a command there may be a wrapper of the
# file an entry runs (Arch's /usr/bin/firefox runs /usr/lib/firefox/firefox),
# so its name is enough. A path anywhere else ("/opt/work/firefox") is a
# pick of its own, and only that very file is the same program.
_SYSTEM_BIN_DIRS = frozenset({"/usr/bin", "/bin", "/usr/local/bin", "/usr/sbin", "/sbin",
                              "/usr/local/sbin", "/usr/games", "/usr/local/games"})
# A launcher script's hand-over to the real program (exec, the program, any
# arguments of its own, "$@"), how long one can be, and how many are
# followed (a personal ~/.local/bin/firefox running Arch's /usr/bin/firefox,
# which runs /usr/lib/firefox/firefox).
_EXEC_LINE = re.compile(r'exec\s+"?([\w./+-]+)"?(.*?)\s*"\$@"')
_WRAPPER_MAX_BYTES = 4096
_WRAPPER_HOPS = 4
# What starts and ends a part of a script that may not run: an exec inside
# one isn't sure to be the one that runs.
_OPENS = frozenset({"if", "case", "while", "until", "for"})
_CLOSES = frozenset({"fi", "esac", "done", "}"})
# Debian's /usr/bin/firefox first runs a copy diverted to firefox.real, if
# there is one ("$FIREFOX.real", FIREFOX the script itself, set just before).
_DIVERTED = re.compile(r'\[ -x "\$(\w+)\.real" \] && exec "\$\1\.real" "\$@"')
# What a script may do before its exec and still run the program as it's
# named: a test, a message, an exit, an if's words. Anything else (export,
# cd, source, a variable set) may change how the program runs.
_HARMLESS = frozenset({"[", "test", "echo", "printf", "exit", ":", "true", "false", "fi"})
_IF_WORDS = frozenset({"if", "elif", "then", "else", "!"})
# Where one statement ends and the next starts: ";", "&&", "||", a pipe,
# and a lone "&" (": & export HOME=..." runs the export), but not the "&"
# of a redirection (">&2", "&>file").
_STATEMENTS = re.compile(r";|&&|\|\||\||(?<![<>])&(?!>)")
# printf, harmless otherwise, sets a variable with -v.
_SETS_IN_PASSING = re.compile(r"^printf\s+-v")
_ASSIGNED = re.compile(r"(\w+)=")
# Debian's sensible-browser runs $BROWSER, else on a display x-www-browser
# (the browser picked with update-alternatives); read, never run.
_SENSIBLE_BROWSER = "sensible-browser"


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
    # *path* is the program itself, not a launcher script that runs another
    # program in a way that can't be read: two such paths that differ are
    # two programs, whatever their names.
    sure: bool = False
    # *path* is a launcher script whose hand-over can't be read ("$FIREFOX"
    # -P Work, an exec inside an if): it may run any program, any way, so
    # only that very file is it.
    unread: bool = False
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
    if not _may_be_one_file(entry, wanted) or (wanted.install == "flatpak"
                                               and not wanted.command):
        return False
    return bool(entry.names & wanted.names) and entry.args == wanted.args \
        and entry.env == wanted.env and entry.command == wanted.command \
        and entry.options == wanted.options and _same_copy(entry, wanted)


def _may_be_one_file(entry: Launch, wanted: Launch) -> bool:
    """Whether the files *entry* and *wanted* run may be one program: a
    pinned path, two programs each known by its file (/usr/bin/firefox
    leading to Arch's, not /opt/personal/firefox) and a script that can't
    be read through are only that very file."""
    if wanted.pinned and not (wanted.path and entry.path == wanted.path):
        return False
    if (wanted.sure and entry.sure) or wanted.unread or entry.unread:
        return entry.path == wanted.path
    return True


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
    """*commandline*'s Launch, or None when it starts nothing, or what it
    starts can't be told apart (a launcher script that adds arguments of its
    own: "exec firefox -P Work" is another profile)."""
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
        words = _snap_run(words)
    if not words:
        return None
    if install == "flatpak":
        return _flatpak_start(words, env)
    return _program_start(words, install, env)


def _program_start(words, install, env):
    """The Launch of a program that isn't run by "flatpak run"; one in
    Flatpak's exports/bin is the Flatpak of that app id."""
    if not (words := _sensible_browser(words)):
        return None
    found = shutil.which(words[0])
    if found and f"{os.sep}exports{os.sep}bin{os.sep}" in found:
        return _exported_flatpak(found, words[1:], env)
    names, path, pinned, known = {os.path.basename(words[0])}, "", False, "name"
    if not install:
        followed = _followed(os.path.realpath(found)) if found else ("", "name")
        if followed is None:
            logger.info("%s runs its program with arguments of its own: not matched", words[0])
            return None
        path, known = followed
        if known == "snap":
            # The Snap it hands over to, by that Snap's name: a script
            # called firefox running /snap/bin/chromium isn't Firefox's Snap.
            # Never pinned to the script's path: what runs is that Snap,
            # the same from any entry that starts it.
            return Launch("snap", frozenset({os.path.basename(path)}), _args(words[1:]),
                          frozenset(env.items()))
        if path:
            names.add(os.path.basename(path))
        pinned = os.sep in words[0] and (
            not path or os.path.dirname(os.path.abspath(words[0])) not in _SYSTEM_BIN_DIRS)
    return Launch(install, frozenset(names), _args(words[1:]), frozenset(env.items()),
                  path, pinned, sure=known == "file", unread=not known)


def _snap_run(words):
    """*words* of "snap run firefox %u" as Snap's own entry writes them
    ("/snap/bin/firefox %u"); [] for "snap run" with options (--shell is a
    shell in the snap, not the app); any other words as they are."""
    if os.path.basename(words[0]) != "snap" or words[1:2] != ["run"]:
        return words
    if len(words) < 3 or words[2].startswith("-"):
        return []
    return words[2:]


def _sensible_browser(words):
    """*words* of a sensible-browser command as the browser it picks: on a
    display, x-www-browser (Debian's alternative for it). [] when $BROWSER
    picks, which any command can be, or there's no display (a terminal
    browser); any other command's words as they are."""
    if os.path.basename(words[0]) != _SENSIBLE_BROWSER:
        return words
    if os.environ.get("BROWSER") or not os.environ.get("DISPLAY") \
            or os.environ.get("GNOME_DESKTOP_SESSION_ID"):
        return []
    return ["x-www-browser", *words[1:]]


def _followed(path):
    """(the file *path* runs, how it's known): launcher scripts followed
    through their hand-over to the real program (_wrapper_target), a few
    deep. "file" where that's the program itself; "snap" where a script
    hands over to a Snap, the file then its command as it's named
    (/snap/bin/chromium), since every Snap's file is snap itself; "" where
    one hands over in a way that can't be read, so it may run anything.
    None where one hands over with arguments of its own."""
    for _hop in range(_WRAPPER_HOPS):
        script, target = _wrapper_target(path)
        if target is None:
            return None
        if not script:
            return path, "file"
        if not target:
            return path, ""
        if install_kind(target) == "snap":
            return target, "snap"
        path = target
    return path, ""


def _wrapper_target(path):
    """(whether the file at *path* is a script, the file it hands over to
    (a Snap's command as it's named), "" when that can't be told, or None
    when it hands over with arguments of its own), read, never run: a short
    script's one "exec <program> "$@"" that always runs (Debian's
    /usr/bin/firefox ends "exec firefox-esr "$@"", Arch's is "exec
    /usr/lib/firefox/firefox "$@""). A file that can't be read counts as a
    script that can't be followed."""
    try:
        with open(path, "rb") as f:
            head = f.read(_WRAPPER_MAX_BYTES)
    except OSError as exc:
        logger.info("Couldn't read %s: %s", path, exc)
        return True, ""
    if not head.startswith(b"#!"):
        return False, ""
    if len(head) >= _WRAPPER_MAX_BYTES:
        return True, ""
    hand_over = _hand_over(head.decode("utf-8", "replace").splitlines(), path)
    if hand_over is None:
        return True, ""
    program, own_arguments = hand_over
    if own_arguments:
        return True, None
    found = shutil.which(program)
    if not found:
        return True, ""
    # A Snap's command leads to snap itself: kept as it's named.
    return True, found if install_kind(found) == "snap" else os.path.realpath(found)


def _hand_over(lines, path):
    """(the program, its arguments of its own) of the script *lines*' one
    exec, when that's a plain "exec <program> ... "$@"" that always runs:
    None for an exec inside an if, a case, a loop or a function, after
    "&&", or beside another exec, as an earlier one may run instead; and
    for a line before it that may change how the program runs
    (_leaves_the_program_alone: a HOME exported, a cd, even behind ": &").
    Debian's run of a copy diverted to the script's *path*.real counts
    only when there is one."""
    depth, execs = 0, []
    diverted = {m.group(1) for line in lines if (m := _DIVERTED.fullmatch(line.strip()))}
    for code, words in _code_lines(lines, path):
        opened = words[0] in _OPENS or code.endswith("{")
        if "exec" in words:
            execs.append(None if depth or opened else _EXEC_LINE.fullmatch(code))
        elif not execs and not _leaves_the_program_alone(code, diverted):
            return None
        depth = max(0, depth + opened - (words[0] in _CLOSES or words[-1] in _CLOSES))
    if len(execs) != 1 or execs[0] is None:
        return None
    return execs[0].group(1), execs[0].group(2).strip()


def _code_lines(lines, path):
    """(the line, its words) of each of a script's *lines* that may run: no
    blank line or comment, nor Debian's run of a copy diverted to the
    script's *path*.real when there's none."""
    for line in lines:
        code = line.strip()
        words = code.replace(";", " ").split()
        if words and not words[0].startswith("#") and not (
                _DIVERTED.fullmatch(code) and not os.path.exists(path + ".real")):
            yield code, words


def _leaves_the_program_alone(code: str, diverted) -> bool:
    """Whether the script line *code*, run before its exec, can't change how
    the program runs: each statement in it a test, a message (to the
    screen, not a file), an exit, set's options or an if's words (Ubuntu's
    check for the Firefox Snap), or a variable of *diverted* set (Debian's
    FIREFOX, used only to look for firefox.real). Statements are split at
    ";", "&&", "||", pipes and a lone "&"; printf -v, which sets a
    variable, doesn't count. A HOME exported or a cd before "exec firefox"
    still made the script plain Firefox."""
    for statement in _STATEMENTS.split(code):
        words = statement.split()
        while words and words[0] in _IF_WORDS:
            words = words[1:]
        if _SETS_IN_PASSING.search(" ".join(words)):
            return False
        if not words or (words[0] in _HARMLESS and not any(
                ">" in word and word not in (">&2", "1>&2") for word in words)):
            continue
        if words[0] == "set" and _options_only(words[1:]):
            continue
        assigned = _ASSIGNED.match(words[0])
        if assigned is None or assigned.group(1) not in diverted:
            return False
    return True


def _options_only(words) -> bool:
    """Whether set's *words* only switch the shell's options ("-e", "-o
    errexit"), never the arguments "$@" hands on ("set -- -P Work")."""
    after_o = False
    for word in words:
        if not after_o and (word == "--" or not word.startswith(("-", "+"))):
            return False
        after_o = not after_o and word in ("-o", "+o")
    return True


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
                   if n not in (*_SELECTORS, "--command", "--env", "--file-forwarding"))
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
    (--user and -u are ("--installation", "user"), --system and the default
    installation "system"), and where the app id is."""
    options, at = [], 0
    while at < len(after_run) and after_run[at].startswith("-"):
        name, eq, value = after_run[at].partition("=")
        if not eq and name in _VALUE_OPTIONS and at + 1 < len(after_run):
            at += 1
            value = after_run[at]
        if name == "-u":
            name = "--user"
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
    it can't be known: an installation installations.d doesn't name, an
    --arch with no --branch, or a file that can't be read."""
    installation = selectors.get("--installation")
    roots = {"user": [os.path.join(data_home(), "flatpak")], "system": [_SYSTEM_FLATPAK],
             None: [os.path.join(data_home(), "flatpak"), _SYSTEM_FLATPAK]}.get(installation)
    if roots is None:
        roots = [path] if (path := _named_installation(installation)) else []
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
            logger.info("Couldn't read %s: %s", path, exc)
            return ""
        return parser.get("Application", "command", fallback="")
    return ""


def _named_installation(name: str) -> str:
    """The folder of the system's Flatpak installation *name*, from
    installations.d ([Installation "name"] Path=...), or "" if none says."""
    try:
        files = sorted(os.listdir(_FLATPAK_INSTALLATIONS))
    except FileNotFoundError:
        return ""           # most systems have no folder: only the default installation
    except OSError as exc:
        logger.info("Couldn't list %s: %s", _FLATPAK_INSTALLATIONS, exc)
        return ""
    for file in files:
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        path = os.path.join(_FLATPAK_INSTALLATIONS, file)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                parser.read_file(f)
        except (OSError, configparser.Error) as exc:
            logger.info("Couldn't read %s: %s", path, exc)
            continue
        if folder := parser.get(f'Installation "{name}"', "Path", fallback=""):
            return folder
    return ""


def _args(words) -> tuple:
    """A command's arguments, without what the desktop fills in."""
    return tuple(w for w in words if not _FILLED_IN.fullmatch(w))
