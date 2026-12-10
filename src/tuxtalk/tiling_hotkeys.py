"""Stop the dictation hotkeys reaching the focused app on Hyprland and Sway.

Same leak as on KDE (see kwin_hotkeys): the hotkey helper reads the keyboard
below the desktop, so the compositor hands F8 to the focused window as well,
and a terminal types "^[[19~" before the words. Both keep a key from the app
when it is one of their own key bindings, its release included, and both
take bindings while they run, over the socket TuxTalk already asks them
things on (compositor_ipc):

  Hyprland  hl.bind(key, a function that does nothing, its description),
            through `eval`, which takes Lua: Hyprland 0.55 and newer with a
            Lua config. The binds are kept in a Lua table, so giving the keys
            back removes exactly those. A hyprland.conf takes no Lua, and from
            0.57 nothing else makes a bind while Hyprland runs: there the keys
            aren't held.
  Sway      bindsym <key> nop, and unbindsym to give it back. Sway can't list
            its bindings, so the keys held are noted in a file in the session's
            runtime folder, for whichever TuxTalk process gives them back.

A key the user already binds is left to them: taking it would turn their
binding off, and on Sway giving it back would remove theirs until the next
reload. Hyprland lists its binds (j/binds); Sway's config is read
(GET_CONFIG, with the files it includes), and every key combination written
in it counts, a word in a command too.

A config reload drops every binding made while the compositor ran, ours too,
and Hyprland reloads by itself whenever its config file is saved: a thread
follows the compositor's events and holds the keys again after each reload.

Like KWin's script, the binds outlive a service that crashes, so every stop
path gives them back (service_launcher.release_desktop_hotkeys, the tray);
they end with the session at the latest.

Nothing here may be fatal: failing to hold a key costs the stray
characters, never dictation.
"""
import glob
import json
import os
import re
import threading

from . import desktop_detect
from .compositor_ipc import (I3_GET_CONFIG, I3_RUN_COMMAND, hyprland_events,
                             hyprland_request, hyprland_text, i3_events, i3_request)
from .hotkey_claims import keys_to_claim, keysym
from .logger import setup_logger
from .single_instance import runtime_dir

logger = setup_logger(__name__)

# What `hyprctl binds` shows for each of TuxTalk's binds, and how they're
# told from the user's; also Sway's nop comment. No comma: Sway would read
# what follows one as a second command.
DESCRIPTION = "TuxTalk dictation key: kept out of apps while dictation is on"
_NAMES = {"hyprland": "Hyprland", "sway": "Sway"}

_HYPRLAND_MODIFIERS = {"Ctrl": "CTRL", "Shift": "SHIFT", "Alt": "ALT", "Meta": "SUPER"}
# Their bits in j/binds' "modmask", as in wlroots.
_HYPRLAND_MASKS = {"SHIFT": 1, "CTRL": 4, "ALT": 8, "SUPER": 64}
# The Lua global holding TuxTalk's binds, between one eval and the next.
_LUA_TABLE = "TuxTalkHeldKeys"

_SWAY_MODIFIERS = {"Ctrl": "Ctrl", "Shift": "Shift", "Alt": "Mod1", "Meta": "Mod4"}
# Every modifier name Sway reads, by the one it means.
_SWAY_MODIFIER_NAMES = {"shift": "Shift", "lock": "Lock", "ctrl": "Ctrl", "control": "Ctrl",
                        "mod1": "Mod1", "alt": "Mod1", "mod2": "Mod2", "mod3": "Mod3",
                        "mod4": "Mod4", "super": "Mod4", "mod5": "Mod5"}
_SWAY_SET = re.compile(r"^[ \t]*set[ \t]+(\$\S+)[ \t]+(.*?)[ \t]*$", re.MULTILINE)
_SWAY_INCLUDE = re.compile(r"^[ \t]*include[ \t]+(.+?)[ \t]*$", re.MULTILINE)
_SWAY_MOST_FILES = 50       # a config including itself, or a glob gone wide
_SWAY_HELD_FILE = "tuxtalk-sway-keys"

_lock = threading.Lock()    # one holder at a time: the hotkey loop, the reload thread
_wanted = None              # the settings whose keys are held, until release()
_follower = None            # the thread following config reloads


def _compositor():
    """"hyprland" or "sway" from the session's environment, else None; None
    in a Flatpak too, which gets its keys from the desktop's portal."""
    if os.environ.get("FLATPAK_ID"):
        return None
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    return "sway" if os.environ.get("SWAYSOCK") else None


def should_claim() -> bool:
    """Hyprland or Sway, outside a Flatpak."""
    return _compositor() is not None


def _keys(cfg):
    """[(Qt modifier names, keysym)] for *cfg*'s hotkeys a desktop may hold."""
    keys = []
    for _role, _what, qt_key in keys_to_claim(cfg):
        *mods, key = qt_key.split("+")
        keys.append((mods, keysym(key)))
    return keys


def _left_alone(compositor, key):
    logger.warning(f"{_NAMES[compositor]} already has {key} in its key bindings, so it "
                   "will still reach the app as well as starting dictation")


# --- Hyprland ------------------------------------------------------------------------

def _signature() -> str:
    return os.environ["HYPRLAND_INSTANCE_SIGNATURE"]


def _hyprland_ours():
    """Hyprland's binds as j/binds lists them: (TuxTalk's, everyone else's)."""
    binds = hyprland_request(_signature(), b"j/binds")
    ours = [b for b in binds if b.get("description") == DESCRIPTION]
    return ours, [b for b in binds if b.get("description") != DESCRIPTION]


def _hyprland_hold(keys):
    """Hold *keys* (_keys) with Hyprland binds in place of the ones TuxTalk
    held before; the keys held now, as Hyprland spells them. Raises
    RuntimeError when Hyprland refuses (a hyprland.conf: no Lua), OSError
    when it can't be reached."""
    _ours, theirs = _hyprland_ours() if keys else ([], [])
    taken = {(b.get("modmask", 0), (b.get("key") or "").casefold()) for b in theirs}
    held, lua = [], [f"{_LUA_TABLE} = {_LUA_TABLE} or {{}}",
                     f"for _, b in ipairs({_LUA_TABLE}) do b:remove() end",
                     f"{_LUA_TABLE} = {{}}"]
    for mods, sym in keys:
        names = [_HYPRLAND_MODIFIERS[m] for m in mods]
        spelled = " + ".join(names + [sym])
        if (sum(_HYPRLAND_MASKS[n] for n in names), sym.casefold()) in taken:
            _left_alone("hyprland", spelled)
            continue
        held.append(spelled)
        lua.append(f"table.insert({_LUA_TABLE}, hl.bind({json.dumps(spelled)}, "
                   f"function() end, {{ description = {json.dumps(DESCRIPTION)} }}))")
    reply = hyprland_text(_signature(), f"eval {'; '.join(lua)}".encode())
    if reply != "ok":
        raise RuntimeError(f"Hyprland refused the binds: {reply}")
    made = len(_hyprland_ours()[0]) if held else 0
    if made != len(held):
        raise RuntimeError(f"Hyprland made {made} of the {len(held)} binds asked for")
    return held


# --- Sway ----------------------------------------------------------------------------

def _sway_ask(kind, payload=b""):
    return i3_request(os.environ["SWAYSOCK"], kind, payload)


def _read(path) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ""


def _with_variables(text, defined_in):
    """*text* with the $variables set in *defined_in* filled in, the longest
    names first, so $mod doesn't eat into $modkey."""
    variables = dict(_SWAY_SET.findall(defined_in))
    for name in sorted(variables, key=len, reverse=True):
        text = text.replace(name, variables[name])
    return text


def _sway_config() -> str:
    """Sway's config as it loaded it, with the files it includes, and the
    $variables filled in. An include's relative path is taken from Sway's
    folder in the user's config, where Sway finds a user's own config."""
    texts = [_sway_ask(I3_GET_CONFIG).get("config", "")]
    folder = os.path.join(desktop_detect.config_home(), "sway")
    seen = set()
    for text in texts:              # grows as included files are read
        for pattern in _SWAY_INCLUDE.findall(_with_variables(text, "\n".join(texts))):
            pattern = os.path.expanduser(os.path.expandvars(pattern.strip("'\"")))
            for path in sorted(glob.glob(os.path.join(folder, pattern))):
                if path not in seen and len(texts) < _SWAY_MOST_FILES:
                    seen.add(path)
                    texts.append(_read(path))
    whole = "\n".join(texts)
    return _with_variables(whole, whole)


def _sway_combo(word):
    """(frozenset of modifiers, key) for a key combination as Sway writes
    it ("$mod+Shift+F8" filled in: "Mod4+Shift+F8"), else None."""
    *mods, key = word.split("+")
    names = [_SWAY_MODIFIER_NAMES.get(m.casefold()) for m in mods]
    return None if not key or None in names else (frozenset(names), key.casefold())


def _sway_run(command):
    """Have Sway run *command*; RuntimeError, with its reason, when it can't."""
    for result in _sway_ask(I3_RUN_COMMAND, command.encode()):
        if not result.get("success"):
            raise RuntimeError(f"Sway refused {command!r}: {result.get('error', '')}")


def _sway_held_path():
    return os.path.join(runtime_dir(), _SWAY_HELD_FILE)


def _sway_note_held(held):
    """Note the key combinations *held*, for whichever process gives them back."""
    path = _sway_held_path()
    if held:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(held) + "\n")
    elif os.path.exists(path):
        os.unlink(path)


def _sway_hold(keys):
    """Hold *keys* (_keys) with Sway bindings in place of the ones TuxTalk
    held before; the keys held now, as Sway spells them. Raises
    RuntimeError when Sway refuses one, OSError when it can't be reached."""
    taken = {_sway_combo(word) for word in _sway_config().split()}
    for before in _read(_sway_held_path()).split():
        if _sway_combo(before) in taken:
            continue        # the user's own now: a reload replaced ours with it
        try:
            _sway_run(f"unbindsym {before}")
        except RuntimeError:
            pass            # a reload took it already
    held = []
    try:
        for mods, sym in keys:
            spelled = "+".join([_SWAY_MODIFIERS[m] for m in mods] + [sym])
            if _sway_combo(spelled) in taken:
                _left_alone("sway", spelled)
                continue
            _sway_run(f"bindsym --no-warn {spelled} nop {DESCRIPTION}")
            held.append(spelled)
    finally:
        _sway_note_held(held)
    return held


# --- Holding and giving back ---------------------------------------------------------

def _hold(compositor, keys) -> list:
    return (_hyprland_hold if compositor == "hyprland" else _sway_hold)(keys)


def _hold_wanted(compositor) -> bool:
    """Hold the keys of _wanted; with _lock held. True if any are held."""
    try:
        held = _hold(compositor, _keys(_wanted))
    except (OSError, RuntimeError, ValueError) as e:
        logger.warning(f"Could not hold the hotkeys back from the focused app on "
                       f"{_NAMES[compositor]}: {e}")
        return False
    if held:
        logger.info(f"{_NAMES[compositor]} now holds the hotkeys back from the focused app: "
                    + ", ".join(held))
    return bool(held)


def claim(cfg) -> bool:
    """Hold *cfg*'s hotkeys back from the focused app on Hyprland or Sway,
    and again after each config reload. True if any are held. Safe to call
    again after a hotkey change: the keys held before are given back first."""
    global _wanted
    compositor = _compositor()
    if compositor is None:
        return False
    with _lock:
        _wanted = cfg
        held = _hold_wanted(compositor)
    _follow_reloads(compositor)
    return held


def release() -> bool:
    """Give the hotkeys back. Never raises: quit path. False when one may
    still be held."""
    global _wanted
    compositor = _compositor()
    with _lock:
        _wanted = None
        if compositor is None:
            return True
        try:
            _hold(compositor, [])
        except (OSError, RuntimeError, ValueError) as e:
            logger.info(f"Could not give the hotkeys back to {_NAMES[compositor]}: {e}")
            return False
    return True


# --- Config reloads ------------------------------------------------------------------

def _follow_reloads(compositor) -> None:
    """Start the thread holding the keys again after each config reload,
    unless it runs already."""
    global _follower
    with _lock:
        if _follower is not None and _follower.is_alive():
            return
        _follower = threading.Thread(target=_hold_after_reloads, args=(compositor,),
                                     name="tiling-hotkeys-reloads", daemon=True)
        _follower.start()


def _reloads(compositor):
    """One item per config reload of *compositor*, as it happens, until it
    closes its event socket."""
    if compositor == "hyprland":
        return (line for line in hyprland_events(_signature())
                if line.startswith("configreloaded>>"))
    return (event for event in i3_events(os.environ["SWAYSOCK"], ["workspace"])
            if event.get("change") == "reload")


def _hold_after_reloads(compositor) -> None:
    try:
        for _reload in _reloads(compositor):
            with _lock:
                if _wanted is not None:
                    logger.info(f"{_NAMES[compositor]} reloaded its config, which drops "
                                "TuxTalk's key bindings: holding the hotkeys again")
                    _hold_wanted(compositor)
    except (OSError, ValueError) as e:
        logger.info(f"Stopped following {_NAMES[compositor]}'s config reloads: {e}")
