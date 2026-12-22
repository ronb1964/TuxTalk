"""GNOME's keyboard shortcuts, its own and those made in GNOME Settings, as
(modifiers, key) pairs, for the checks that say a dictation key is already
taken (ctrl_space_clashes, desktop_shortcut_clashes)."""
import ast
import re

from tuxtalk.desktop import gsettings
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

# GNOME's shortcut schemas.
SCHEMAS = (
    "org.gnome.desktop.wm.keybindings",
    "org.gnome.shell.keybindings",
    "org.gnome.settings-daemon.plugins.media-keys",
    "org.gnome.mutter.keybindings",
)
# The shortcuts made in GNOME Settings: a list of paths, each one a
# relocatable schema that list-recursively on the parent doesn't show.
_CUSTOM_LIST = "org.gnome.settings-daemon.plugins.media-keys"
_CUSTOM = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"
# How many of them are read, so the lookup's time has a bound.
MAX_CUSTOM = 10
# The longest taken() can take: a gsettings call per schema, one for the
# list of custom shortcuts and one per custom shortcut read.
LOOKUP_BUDGET_S = gsettings.READ_TIMEOUT_S * (len(SCHEMAS) + 1 + MAX_CUSTOM)

# One quoted accelerator in a gsettings value: '<Primary><Alt>t'.
_ACCELERATOR = re.compile(r"'((?:<[^<>']+>)*)([^<>']+)'")
# GTK's modifier names, as cosmic_hotkeys.binding names them.
_GTK_MODIFIERS = {"primary": "Ctrl", "control": "Ctrl", "ctrl": "Ctrl", "alt": "Alt",
                  "mod1": "Alt", "super": "Super", "mod4": "Super", "meta": "Super",
                  "shift": "Shift"}


def bindings(listing: str) -> dict:
    """{(frozenset of modifiers, key in lower case): setting} for the
    accelerators in a `gsettings list-recursively` *listing*."""
    found = {}
    for line in listing.splitlines():
        _schema, _, rest = line.partition(" ")
        setting, _, value = rest.partition(" ")
        for mods, key in _ACCELERATOR.findall(value):
            names = frozenset(_GTK_MODIFIERS.get(mod.lower(), mod)
                              for mod in re.findall(r"<([^<>]+)>", mods))
            found.setdefault((names, key.lower()), setting)
    return found


def custom_bindings() -> dict:
    """bindings for the shortcuts made in GNOME Settings, each named by the
    name given it there."""
    try:
        paths = ast.literal_eval(gsettings.read("get", _CUSTOM_LIST, "custom-keybindings")
                                 .removeprefix("@as").strip() or "[]")
    except (ValueError, SyntaxError):
        paths = None
    if not isinstance(paths, list) or not all(isinstance(path, str) for path in paths):
        logger.warning("GNOME's list of custom shortcuts couldn't be read; only its own "
                       "shortcuts are checked")
        return {}
    if len(paths) > MAX_CUSTOM:
        logger.info(f"Only the first {MAX_CUSTOM} of {len(paths)} GNOME custom shortcuts "
                    "were checked")
    found = {}
    for path in paths[:MAX_CUSTOM]:
        listing = gsettings.read("list-recursively", f"{_CUSTOM}:{path}")
        name = re.search(r" name '([^']*)'", listing)
        bound = "\n".join(line for line in listing.splitlines() if " binding " in line)
        for binding in bindings(bound):
            found.setdefault(binding, name.group(1) if name else "")
    return found


def taken() -> dict:
    """Every shortcut GNOME has, its own and the custom ones, as bindings."""
    return {**custom_bindings(),
            **bindings("\n".join(gsettings.read("list-recursively", schema)
                                 for schema in SCHEMAS))}
