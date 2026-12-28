"""Sway's config as Sway read it: the text it gives over its IPC socket
(GET_CONFIG), each file it includes put in at its include line, and the
$variables filled in. keyboard_layout reads the keyboard options from it,
tiling_hotkeys the keys the user binds.

Sway runs an include where it stands, so a line after the include overrides
what the included file set, and it finds a relative path from the folder of
the file that includes it (it changes to that folder first). It fills in a
$variable as it reads each line, with the value set by then: a later "set"
changes the lines after it, never the ones before. An include may name
several paths, each a glob, quoted where it holds a space; Sway splits and
expands them as a shell would (wordexp in sway/config.c) and reads the files
in that order. Which config Sway started with (sway -c, ~/.sway/config, the
user's Sway folder...) comes from its GET_VERSION answer; the user's Sway
folder stands in when that has none.

A hotkey claim reads it strictly: a key bound in an included file, or a
folder of them, that couldn't be read, or past the most files read, would be
taken from the user and then unbound. The keyboard's options, and the check
that a key TuxTalk gives back isn't the user's again, read whatever could be.
"""
import fnmatch
import functools
import glob
import os
import re
import shlex

from tuxtalk.desktop import detect as desktop_detect
from tuxtalk.desktop.compositor_ipc import I3_GET_CONFIG, I3_GET_VERSION, i3_request
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

_SET = re.compile(r"^[ \t]*set[ \t]+(\$\S+)[ \t]+(.*?)[ \t]*$")
_INCLUDE = re.compile(r"^[ \t]*include[ \t]+(.+?)[ \t]*$")
_MOST_FILES = 50        # a config including itself, or a glob gone wide
_GLOB_MAGIC = re.compile(r"[*?[]")

# The config file each Sway started with, by its socket's path: read() runs
# before every typed chunk, and a running Sway never changes it.
_loaded_configs = {}


class TooManyFiles(ValueError):
    """Sway's config includes more files than are read."""


def read_optional(path, strict=False) -> str:
    """The text of the file at *path*; "" when there is none. One that
    can't be read, or isn't UTF-8, is logged once and read as "". With
    *strict* both raise OSError: a file found by an include's glob that is
    gone by the time it's opened may have held a binding."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError as e:
        # A dangling link (dotfiles, a package's left-over) is one Sway skips
        # too (its realpath fails); a file gone since the glob may have held
        # a binding.
        if strict and not os.path.islink(path):
            raise OSError(f"Could not read {path}: {e}") from e
        return ""
    except (OSError, UnicodeDecodeError) as e:
        if strict:
            raise OSError(f"Could not read {path}: {e}") from e
        _note_once(f"Could not read {path}: {e}")
        return ""


@functools.lru_cache(maxsize=None)
def _note_once(problem) -> None:
    """Log *problem* once: the keyboard's options are read before every typed chunk."""
    logger.info(problem)


def _with_variables(text, variables):
    """*text* with *variables* ({"$mod": "Mod4"}) filled in, the longest
    names first, so $mod doesn't eat into $modkey."""
    for name in sorted(variables, key=len, reverse=True):
        text = text.replace(name, variables[name])
    return text


def _expand(text, folder, variables, included, lines, strict) -> None:
    """Add *text*'s lines to *lines*, each with the $variables set before it
    filled in and each include replaced by the lines of the files it names,
    found from *folder*. *variables* gathers the $variables set so far;
    *included* the files read. An included file that can't be read raises
    OSError with *strict* (read_optional); more files than are read raise
    TooManyFiles, with the lines before it added."""
    for line in text.splitlines():
        setting = _SET.match(line)
        if setting:
            variables[setting.group(1)] = _with_variables(setting.group(2), variables)
            lines.append(line)
            continue
        line = _with_variables(line, variables)
        include = _INCLUDE.match(line)
        if not include:
            lines.append(line)
            continue
        for path in _included_paths(include.group(1), folder, strict):
            real = os.path.realpath(path)
            if real in included:
                continue
            if len(included) == _MOST_FILES:
                raise TooManyFiles(f"Sway's config includes more than {_MOST_FILES} files; "
                                   f"{path} and any after it weren't read")
            included.add(real)
            _expand(read_optional(path, strict), os.path.dirname(real), variables, included,
                    lines, strict)


def _check_folder(pattern) -> None:
    """Raise OSError when the folder *pattern* (a path, a glob in its last
    parts) looks in can't be listed: glob() then finds nothing, as for a
    folder that isn't there, and a key bound in a file inside would be
    taken from the user. No folder at all is fine: Sway reads nothing
    from it either."""
    folder = os.path.dirname(pattern)
    base, parts = folder, []
    while _GLOB_MAGIC.search(base):
        base, part = os.path.split(base)
        parts.insert(0, part)
    # Each level a glob goes down is listed, so an unreadable folder deep in
    # "profiles/*/keys/*" raises too, not only the first one.
    folders = [base or "."]
    for part in parts + [None]:
        found = []
        for each in folders:
            try:
                names = os.listdir(each)
            except (FileNotFoundError, NotADirectoryError):
                continue
            except OSError as e:
                raise OSError(f"Could not read the folder {each}: {e}") from e
            if part is not None:
                # As glob(): a * doesn't match a hidden folder.
                hidden_too = part.startswith(".")
                found += [os.path.join(each, name) for name in fnmatch.filter(names, part)
                          if (hidden_too or not name.startswith("."))
                          and os.path.isdir(os.path.join(each, name))]
        folders = found


def _included_paths(paths, folder, strict=False) -> list:
    """The files an include of *paths* ("keys/common 'my keys'") reads, in
    order: each path split off as a shell would, ~ and $VARIABLES of the
    environment filled in, and its glob expanded from *folder*. None of
    them when the quotes don't close, as Sway's wordexp refuses that.
    With *strict*, a folder looked in that can't be listed raises OSError
    (_check_folder)."""
    try:
        words = shlex.split(paths)
    except ValueError:
        logger.info(f"Sway's config has an include it can't read: include {paths}")
        return []
    found = []
    for word in words:
        pattern = os.path.join(folder, os.path.expanduser(os.path.expandvars(word)))
        if strict:
            _check_folder(pattern)
        found += sorted(glob.glob(pattern))
    return found


def _top_folder(path) -> str:
    """The folder of the config the Sway on the socket at *path* started
    with, where its relative includes are found from."""
    if path not in _loaded_configs:
        _loaded_configs[path] = (i3_request(path, I3_GET_VERSION)
                                 .get("loaded_config_file_name") or "")
    loaded = _loaded_configs[path]
    if os.path.isabs(loaded):
        return os.path.dirname(loaded)
    return os.path.join(desktop_detect.config_home(), "sway")


def read(path, strict=False) -> str:
    """The config of the Sway on the IPC socket at *path* as it loaded it,
    with the files it includes in place and the $variables filled in.
    Raises OSError when Sway can't be asked. With *strict*, for a hotkey
    claim, an included file that can't be read raises OSError, and more
    included files than are read TooManyFiles (a ValueError); without, the
    first is read as empty and past the second the rest is left out, each
    logged."""
    lines = []
    try:
        _expand(i3_request(path, I3_GET_CONFIG).get("config", ""), _top_folder(path), {}, set(),
                lines, strict)
    except TooManyFiles as e:
        if strict:
            raise
        _note_once(str(e))
    return "\n".join(lines)
