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
"""
import glob
import os
import re
import shlex

from . import desktop_detect
from .compositor_ipc import I3_GET_CONFIG, I3_GET_VERSION, i3_request
from .logger import setup_logger

logger = setup_logger(__name__)

_SET = re.compile(r"^[ \t]*set[ \t]+(\$\S+)[ \t]+(.*?)[ \t]*$")
_INCLUDE = re.compile(r"^[ \t]*include[ \t]+(.+?)[ \t]*$")
_MOST_FILES = 50        # a config including itself, or a glob gone wide

# The config file each Sway started with, by its socket's path: read() runs
# before every typed chunk, and a running Sway never changes it.
_loaded_configs = {}


def read_optional(path) -> str:
    """The text of the file at *path*; "" when there is none, or when it
    can't be read, which is logged."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeDecodeError) as e:
        logger.info(f"Could not read {path}: {e}")
        return ""


def _with_variables(text, variables):
    """*text* with *variables* ({"$mod": "Mod4"}) filled in, the longest
    names first, so $mod doesn't eat into $modkey."""
    for name in sorted(variables, key=len, reverse=True):
        text = text.replace(name, variables[name])
    return text


def _expanded(text, folder, variables, included) -> list:
    """*text*'s lines, each with the $variables set before it filled in and
    each include replaced by the lines of the files it names, found from
    *folder*. *variables* gathers the $variables set so far; *included* the
    files read."""
    lines = []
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
        for path in _included_paths(include.group(1), folder):
            real = os.path.realpath(path)
            if real in included:
                continue
            if len(included) == _MOST_FILES:
                # Guessing past what can be read would take keys the user binds.
                raise ValueError(f"Sway's config includes more than {_MOST_FILES} files; "
                                 f"{path} and any after it weren't read")
            included.add(real)
            lines += _expanded(read_optional(path), os.path.dirname(real), variables, included)
    return lines


def _included_paths(paths, folder) -> list:
    """The files an include of *paths* ("keys/common 'my keys'") reads, in
    order: each path split off as a shell would, ~ and $VARIABLES of the
    environment filled in, and its glob expanded from *folder*. None when
    the quotes don't close, as Sway's wordexp refuses that."""
    try:
        words = shlex.split(paths)
    except ValueError:
        logger.info(f"Sway's config has an include it can't read: include {paths}")
        return []
    found = []
    for word in words:
        pattern = os.path.expanduser(os.path.expandvars(word))
        found += sorted(glob.glob(os.path.join(folder, pattern)))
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


def read(path) -> str:
    """The config of the Sway on the IPC socket at *path* as it loaded it,
    with the files it includes in place and the $variables filled in.
    Raises OSError when Sway can't be asked, ValueError when it includes
    more files than are read."""
    lines = _expanded(i3_request(path, I3_GET_CONFIG).get("config", ""), _top_folder(path),
                      {}, set())
    return "\n".join(lines)
