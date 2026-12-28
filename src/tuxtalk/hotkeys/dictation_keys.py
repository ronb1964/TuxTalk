"""Which keys may be a dictation key, as Preferences and config.toml name them.

A dictation key must never be one that types: held for a dictation, it would
start one with every press, and its press would be lost from what the user
types. So a key on its own is one of the keys that type nothing (F1-F24,
Right Ctrl, Right Alt, Scroll Lock), and any other key needs Ctrl, Alt or
Super with it ("Alt+D", "Ctrl+Shift+K"); Shift alone types capitals, so it
never counts. Left Ctrl+Space is the one combo with a key that types, kept
for those who asked for it (combo_keys).

Names are checked as text, so the settings can be checked anywhere; the
hotkey loop turns them into keyboard codes (hotkey_keys).
"""
from tuxtalk.i18n import tr

CTRL_SPACE = "Left Ctrl+Space"

# The keys that may be a dictation key on their own: they type nothing.
SINGLE_KEYS = frozenset({*(f"F{n}" for n in range(1, 25)), "Right Ctrl", "Right Alt",
                         "Scroll Lock"})
# The dictation keys (hotkey, toggle_hotkey), by the name the settings save and
# Preferences and Help show, with the key's evdev name. Many laptops and
# compact keyboards send F1-F12 only with Fn held (Discussion #18), so three
# keys that never need Fn come after them. Pause isn't one: most keyboards
# send its release the moment it's pressed, so it can't be held. Nor are
# Insert (a press that reached an editor would turn on overwrite) or Menu
# (the Compose key on many setups).
#
# Left Ctrl+Space is Ctrl+Space as Handy and other dictation apps use it
# (Discussion #28). The service listens for Space, the key named here, and
# only counts it while Left Ctrl is held (see combo_keys).
HOTKEY_CHOICES = {
    **{f"F{i}": f"KEY_F{i}" for i in range(1, 13)},
    "Right Ctrl": "KEY_RIGHTCTRL",
    "Right Alt": "KEY_RIGHTALT",
    "Scroll Lock": "KEY_SCROLLLOCK",
    CTRL_SPACE: "KEY_SPACE",
}
# The modifiers a combo may name. Shift only with one of the others.
MODIFIERS = ("Ctrl", "Alt", "Super", "Shift")
_UNLOCKING = frozenset({"Ctrl", "Alt", "Super"})
# The keys a combo may end in: a letter (the key that types it on the
# user's layout, hotkey_keys.keycode_from_name) or an F-key.
_COMBO_KEYS = frozenset({*(chr(c) for c in range(ord("A"), ord("Z") + 1)),
                         *(f"F{n}" for n in range(1, 25))})
# The keys of a combo's modifier that keyboard options can make third-level
# keys (AltGr), typing characters (hotkey_keys.typing_modifiers). Right Alt
# is AltGr on most layouts already, so Alt is only Left Alt.
TYPING_MODIFIER_KEYS = {"Alt": "Left Alt", "Super": tr("the Windows key"), "Ctrl": "Ctrl"}


def shown_name(name: str) -> str:
    """Key *name* from the settings as the windows show it, each part in
    their language: "Left Ctrl+Space" is "Strg links+Leertaste" in German,
    F8 is F8 everywhere. The settings keep the English names."""
    if not name:
        return name
    parts = {"Right Ctrl": tr("Right Ctrl"), "Left Ctrl": tr("Left Ctrl"),
             "Right Alt": tr("Right Alt"), "Left Alt": tr("Left Alt"),
             "Scroll Lock": tr("Scroll Lock"), "Space": tr("Space"), "Ctrl": tr("Ctrl"),
             "Shift": tr("Shift")}
    return "+".join(parts.get(part, part) for part in name.split("+"))


def picked_name(name: str) -> str:
    """shown_name of *name*, with the English name after it where the
    windows' language names the key otherwise: "Strg links (Left Ctrl)".
    For where a key is picked, as a German window on a keyboard labelled
    in English (a US or Swiss one) would leave it unclear which key is
    meant."""
    shown = shown_name(name)
    return shown if shown == name else f"{shown} ({name})"


def canonical(name: str) -> str:
    """*name* spelled as Preferences shows it ("alt+d" -> "Alt+D"), or
    unchanged when it isn't a key TuxTalk knows."""
    if not name:
        return ""
    by_upper = {key.upper(): key for key in (*SINGLE_KEYS, CTRL_SPACE)}
    if name.strip().upper() in by_upper:
        return by_upper[name.strip().upper()]
    *mods, key = [part.strip() for part in name.split("+")]
    mods_by_upper = {mod.upper(): mod for mod in MODIFIERS}
    if not mods or any(mod.upper() not in mods_by_upper for mod in mods):
        return name
    ordered = sorted({mods_by_upper[mod.upper()] for mod in mods}, key=MODIFIERS.index)
    return "+".join([*ordered, key.upper()])


def problem(name: str) -> str | None:
    """Why *name* can't be a dictation key, in words for the user, or None
    when it can ("" means none chosen, which is allowed)."""
    if not name or not name.strip():
        return None
    name = canonical(name)
    if name in SINGLE_KEYS or name == CTRL_SPACE:
        return None
    parts = name.split("+")
    if len(parts) == 1:
        return tr("{key} types, so it can't be a dictation key on its own. Hold Ctrl, Alt "
                  "or the Windows key with it (Alt+D), or pick a key that doesn't type.").format(
            key=shown_name(name))
    *mods, key = parts
    if any(mod not in MODIFIERS for mod in mods) or len(set(mods)) != len(mods):
        return tr("{key} isn't a key combination TuxTalk knows.").format(key=shown_name(name))
    if key not in _COMBO_KEYS:
        return tr("{key}: a combination ends in a letter or an F-key.").format(
            key=shown_name(name))
    if not set(mods) & _UNLOCKING and key in SINGLE_KEYS:
        return tr("Shift alone doesn't make a combination. Hold Ctrl, Alt or the Windows key "
                  "with {key}, or use {key} on its own.").format(key=shown_name(key))
    if not set(mods) & _UNLOCKING:
        return tr("{key} types, so it can't be a dictation key. Hold Ctrl, Alt or the "
                  "Windows key with it.").format(key=shown_name(name))
    return None


def switched_off(key, other) -> bool:
    """Whether dictation key *key* is switched off, beside the *other* one:
    blank while the other is set. Both blank is a setup not finished yet."""
    return bool(other) and not key


def named_dictation_key(hold, toggle) -> tuple[str, bool]:
    """(key, whether it's tapped) for a text that names one way to dictate:
    the hold key, the tap key when holding is switched off, F8 before setup."""
    if switched_off(hold, toggle):
        return toggle, True
    return hold or "F8", False


def same_last_key(first: str, second: str) -> bool:
    """Whether dictation keys *first* and *second* end in the same key (F8
    and Ctrl+F8, Alt+D and Ctrl+D), which the hotkey loop can't tell apart."""
    def last(name):
        return canonical(name).rpartition("+")[2].upper() if name else ""
    return bool(first and second) and last(first) == last(second)


def types_here(name: str, typing_mods) -> str | None:
    """Why combo *name* can't be a dictation key on this keyboard layout,
    where the modifiers in *typing_mods* (hotkey_keys.typing_modifiers) type
    characters with a letter, or None."""
    mods = canonical(name).split("+")[:-1]
    typing = [mod for mod in mods if mod in typing_mods]
    if not typing:
        return None
    key = TYPING_MODIFIER_KEYS[typing[0]]
    return tr("On your keyboard layout {key} types characters, so {combo} would start a "
              "dictation with each one typed. Pick a combination without {modifier}, or a key "
              "on its own.").format(key=shown_name(key), combo=shown_name(canonical(name)),
                                    modifier=shown_name(typing[0]))


def refusal(name: str, other: str, voice_editing: bool, typing_mods=frozenset(),
            shortcuts=()) -> str | None:
    """Why *name* can't be picked as a dictation key in Preferences, beside
    *other* (the other dictation key): problem's reasons, the other key's
    own last key, Right Ctrl beside a Ctrl combo (its Ctrl would be the
    combo's), Shift while voice editing (Shift with the dictation key is the
    edit), a modifier that types on this layout (*typing_mods*, types_here),
    or one of TuxTalk's *shortcuts* ((what, name): the cheat sheet, Paste
    Last), which would answer to the press first."""
    why = problem(name)
    if why:
        return why
    name = canonical(name)
    mods = name.split("+")[:-1]
    if same_last_key(name, other):
        return tr("Your other dictation key, {key}, ends in the same key.").format(
            key=shown_name(other))
    other_mods = canonical(other).split("+")[:-1] if other else []
    if "Right Ctrl" in (name, canonical(other)) and "Ctrl" in mods + other_mods:
        return tr("Right Ctrl and a combination with Ctrl can't be your two dictation keys.")
    if voice_editing and "Shift" in mods:
        return tr("Voice editing uses Shift with your dictation key, so the key can't have "
                  "Shift in it.")
    for what, shortcut in shortcuts:
        their_mods = canonical(shortcut).split("+")[:-1] if shortcut else []
        if same_last_key(name, shortcut) and set(their_mods) <= set(mods):
            return tr("{key} is your {what} shortcut, and it would answer first.").format(
                key=shown_name(canonical(shortcut)), what=what)
    return types_here(name, typing_mods)


def warning(name: str, held_back: bool = True) -> str | None:
    """What to know before using combo *name*, which works but may take a
    shortcut over; None for a key on its own. *held_back*: whether the
    desktop keeps the key from the app (hotkey_claims); where it can't, the
    app gets every press too."""
    mods = canonical(name).split("+")[:-1]
    if not mods or name == CTRL_SPACE:
        return None
    if not held_back:
        return tr("On this desktop TuxTalk can't keep {key} from your apps, so the app you're "
                  "in gets it as well each time (Alt+D jumps to a browser's address bar). F8 "
                  "or Scroll Lock does much less there, at most a ~ in a terminal.").format(
            key=shown_name(canonical(name)))
    if mods == ["Alt"]:
        return tr("Many apps open a menu with Alt and a letter (Alt+F is often File). TuxTalk "
                  "takes this one over, and can't check which apps use it.")
    return tr("Apps may use this shortcut for something of their own. TuxTalk takes it over, "
              "and can't check which apps use it.")
