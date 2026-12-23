"""The dictation keys and shortcuts as the keyboard sends them.

The settings name keys the way Preferences shows them ("F8", "Right Ctrl",
"Ctrl+Alt+P"); the hotkey loop reads evdev key codes. This turns one into the
other, follows which modifiers are held, and asks the keyboards which keys
are down.
"""
from typing import NamedTuple

from evdev import ecodes

from tuxtalk.hotkeys.dictation_keys import CTRL_SPACE, HOTKEY_CHOICES, canonical
from tuxtalk.shortcuts.hotkey_claims import wake_mute_hotkey

# The dictation keys by upper-case name ("RIGHT CTRL"), as evdev codes: the
# dropdowns' and F13-F24, which Preferences takes pressed (dictation_keys).
_HOTKEY_CODES = {**{name.upper(): ecodes.ecodes[key] for name, key in HOTKEY_CHOICES.items()},
                 **{f"F{n}": ecodes.ecodes[f"KEY_F{n}"] for n in range(13, 25)}}


class KeyEvent(NamedTuple):
    """The three fields of evdev.InputEvent the hotkey loop reads, for the
    events the hotkey helper reports and a combo's release."""
    type: int
    code: int
    value: int


# Modifier key evdev codes for tracking combo hotkeys
MODIFIER_CODES = {
    ecodes.KEY_LEFTCTRL, ecodes.KEY_RIGHTCTRL,
    ecodes.KEY_LEFTSHIFT, ecodes.KEY_RIGHTSHIFT,
    ecodes.KEY_LEFTALT, ecodes.KEY_RIGHTALT,
    ecodes.KEY_LEFTMETA, ecodes.KEY_RIGHTMETA,
}

# Map modifier names to their evdev code pairs (left + right)
_MODIFIER_NAMES = {
    "CTRL":  (ecodes.KEY_LEFTCTRL,  ecodes.KEY_RIGHTCTRL),
    "SHIFT": (ecodes.KEY_LEFTSHIFT, ecodes.KEY_RIGHTSHIFT),
    "ALT":   (ecodes.KEY_LEFTALT,   ecodes.KEY_RIGHTALT),
    "SUPER": (ecodes.KEY_LEFTMETA,  ecodes.KEY_RIGHTMETA),
}
SHIFT_CODES = frozenset(_MODIFIER_NAMES["SHIFT"])


def keycode_from_name(name: str) -> int | None:
    """Convert key name to evdev keycode. Returns None if name is empty (no hotkey configured)."""
    if not name or not name.strip():
        return None  # No hotkey configured - don't activate any key
    n = name.strip().upper()
    if n in _HOTKEY_CODES:
        return _HOTKEY_CODES[n]
    if len(n) == 1 and "A" <= n <= "Z":
        # The key that types the letter, which is the one KDE, GNOME and COSMIC
        # hold back for us (they match shortcuts by letter): on a German
        # keyboard Ctrl+Alt+Y is the key US keyboards have Z on.
        from tuxtalk.output.keyboard_layout import shortcut_keycode
        return shortcut_keycode(n.lower())
    return None  # Unknown key name - don't activate


# The modifiers a combo names, as the keys that count for each.
_GROUPS = {
    "Ctrl": frozenset({ecodes.KEY_LEFTCTRL, ecodes.KEY_RIGHTCTRL}),
    "Alt": frozenset({ecodes.KEY_LEFTALT}),
    "Super": frozenset({ecodes.KEY_LEFTMETA, ecodes.KEY_RIGHTMETA}),
    "Shift": frozenset({ecodes.KEY_LEFTSHIFT, ecodes.KEY_RIGHTSHIFT}),
}
# The letter the hotkey helper's WATCH spec gives each (hotkey_helper).
_HELPER_LETTERS = {"Ctrl": "C", "Alt": "A", "Super": "M", "Shift": "S"}


class ComboKey(NamedTuple):
    """A combo dictation key: its last key's *code*, the modifiers that must
    be held with it (*mods*, each a set of which any one will do), and its
    modifiers as a hotkey helper WATCH spec spells them (*letters*)."""
    code: int
    mods: tuple
    letters: str


LEFT_CTRL_SPACE = ComboKey(ecodes.KEY_SPACE, (frozenset({ecodes.KEY_LEFTCTRL}),), "L")


def dictation_combo(name: str) -> ComboKey | None:
    """Dictation key *name* as a ComboKey, or None when it's a key on its
    own (F8) or not a combo TuxTalk knows."""
    name = canonical(name)
    if name == CTRL_SPACE:
        return LEFT_CTRL_SPACE
    *mods, key = name.split("+")
    if not mods or any(mod not in _GROUPS for mod in mods):
        return None
    code = keycode_from_name(key)
    if code is None:
        return None
    return ComboKey(code, tuple(_GROUPS[mod] for mod in mods),
                    "".join(sorted(_HELPER_LETTERS[mod] for mod in mods)))


def typing_modifiers(level3_keys) -> frozenset:
    """The modifiers a combo may name ("Alt", "Super") whose every key is
    among *level3_keys* (keyboard_layout.level3_keys): with it a letter
    types a character on this layout, so it can't make a dictation key.
    A modifier with another key left (Left Ctrl when Right Ctrl is AltGr)
    still works with that one, as combo_keys.Presses.use counts it."""
    return frozenset(mod for mod, group in _GROUPS.items() if group <= set(level3_keys))


def dictation_keycode(name: str) -> int | None:
    """The code the hotkey loop listens for, for dictation key *name*: the
    key itself (F8), or a combo's last key (D for Alt+D, dictation_combo)."""
    combo = dictation_combo(name) if name else None
    return combo.code if combo else keycode_from_name(name)


def parse_hotkey_combo(combo_str: str) -> tuple[set[str], int | None] | None:
    """Parse a hotkey combo string like 'Ctrl+Shift+H' into (modifier_names, keycode).

    Returns None if the string is empty or invalid.
    modifier_names is a set of uppercase modifier names (e.g. {'CTRL', 'SHIFT'}).
    keycode is the evdev keycode for the non-modifier key.
    """
    if not combo_str or not combo_str.strip():
        return None

    parts = [p.strip().upper() for p in combo_str.split("+")]
    if len(parts) < 2:
        return None  # Need at least one modifier + one key

    # Last part is the main key, everything before is a modifier
    modifiers = set()
    for part in parts[:-1]:
        if part in _MODIFIER_NAMES:
            modifiers.add(part)
        else:
            return None  # Unknown modifier

    main_key = keycode_from_name(parts[-1])
    if main_key is None:
        return None  # Unknown key

    return (modifiers, main_key)


def check_modifiers_held(required_mods: set[str], held_keys: set[int]) -> bool:
    """Check if all required modifiers are currently held down."""
    for mod_name in required_mods:
        left, right = _MODIFIER_NAMES[mod_name]
        if left not in held_keys and right not in held_keys:
            return False
    return True


def track_modifier(held_modifiers: set, event) -> None:
    """Keep *held_modifiers* up to date with one key *event*: a modifier's
    press or auto-repeat adds it, its release takes it out."""
    if event.code in MODIFIER_CODES:
        if event.value in (1, 2):
            held_modifiers.add(event.code)
        elif event.value == 0:
            held_modifiers.discard(event.code)


def keys_down(keyboards) -> set:
    """The keys down on *keyboards*; one that's gone has none."""
    down = set()
    for dev in keyboards:
        try:
            down |= set(dev.active_keys())
        except OSError:
            pass
    return down


class Hotkeys(NamedTuple):
    """The hotkeys as keycodes, which the input loop keeps in locals and
    rebinds after a live settings change."""
    hold_key: int | None
    toggle_key: int | None
    vc_hotkey_str: str
    voice_cmds_combo: tuple | None
    paste_last_combo: tuple | None = None
    # The combo that opens Preferences (config preferences_hotkey).
    prefs_combo: tuple | None = None
    # The combo that pauses the wake word or resumes it (config
    # wake_mute_hotkey), only while wake words are on: off, it's left to apps.
    wake_mute_combo: tuple | None = None
    # The dictation keys that are combos (Alt+D), as ComboKeys.
    combos: tuple = ()

    @classmethod
    def from_settings(cls, cfg) -> "Hotkeys":
        """The hotkeys *cfg* names."""
        vc_hotkey_str = getattr(cfg, "voice_commands_hotkey", "")
        voice_cmds_combo = parse_hotkey_combo(vc_hotkey_str)
        names = (cfg.hotkey, cfg.toggle_hotkey)
        return cls(
            hold_key=dictation_keycode(cfg.hotkey),
            toggle_key=dictation_keycode(cfg.toggle_hotkey) if cfg.toggle_hotkey else None,
            vc_hotkey_str=vc_hotkey_str,
            voice_cmds_combo=voice_cmds_combo,
            paste_last_combo=parse_hotkey_combo(getattr(cfg, "paste_last_hotkey", "")),
            prefs_combo=parse_hotkey_combo(getattr(cfg, "preferences_hotkey", "")),
            wake_mute_combo=parse_hotkey_combo(wake_mute_hotkey(cfg)),
            combos=tuple(combo for combo in map(dictation_combo, filter(None, names)) if combo),
        )

    def used(self, event, held_modifiers: set, cancellable: bool) -> bool:
        """Whether key *event* is someone using TuxTalk, which keeps the model
        loaded under Power Saving: a dictation key going down, repeating or
        coming up; a shortcut's key pressed with its modifiers held (*held_modifiers*);
        Esc pressed while there is a recording to cancel (*cancellable*).
        Read from the keyboards themselves, every key typed in any app comes
        by: an "o" typed in an editor, or an Esc closing an app's dialog,
        isn't a use."""
        if event.code in (self.hold_key, self.toggle_key):
            return True
        if event.value != 1:
            return False
        if event.code == ecodes.KEY_ESC:
            return cancellable
        return any(combo and event.code == combo[1]
                   and check_modifiers_held(combo[0], held_modifiers)
                   for combo in (self.voice_cmds_combo, self.paste_last_combo, self.prefs_combo,
                                 self.wake_mute_combo))
