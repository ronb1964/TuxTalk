"""What the hotkey loop tells typing about the keys: the keyboards it reads
and which of its dictation keys are modifiers (note), and which keys a grab
hides from the desktop now (note_hidden). The waits for a held modifier
(hotkeys/modifier_hotkeys.py) and the Compose key's handling (hotkeys/compose_key.py) read
them.
"""
from evdev import ecodes

from tuxtalk.hotkeys.dictation_keys import HOTKEY_CHOICES
from tuxtalk.hotkeys.hotkey_keys import MODIFIER_CODES
from tuxtalk.hotkeys.keyboard_devices import is_keyboard_device

# The keyboards the hotkey loop reads and its dictation keys that are
# modifiers; set by note().
_noted = ([], frozenset())
# The keys a grab hides from the desktop now, and the keyboards it grabbed
# for that; set by note_hidden().
_hidden = (frozenset(), ())
# Key codes to the names Preferences shows ("Right Ctrl"), for the log, and
# the modifiers a combo dictation key is held with.
_NAMES = {**{ecodes.ecodes[key]: name for name, key in HOTKEY_CHOICES.items()},
          ecodes.KEY_LEFTCTRL: "Left Ctrl", ecodes.KEY_LEFTALT: "Left Alt",
          ecodes.KEY_LEFTMETA: "Left Super", ecodes.KEY_RIGHTMETA: "Right Super",
          ecodes.KEY_LEFTSHIFT: "Left Shift", ecodes.KEY_RIGHTSHIFT: "Right Shift"}


def note(devices, *keys) -> None:
    """Remember the hotkey loop's *devices* and which of its dictation *keys*
    are modifiers, for modifier_hotkeys' waits and compose_key: Right Ctrl or
    Right Alt, and the modifiers a combo dictation key is held with, which
    the hotkey loop names among *keys* (combo_keys.Presses.held_with)."""
    global _noted
    _noted = (devices, frozenset(k for k in keys if k in MODIFIER_CODES))


def note_hidden(codes, keyboards=()) -> None:
    """Remember the keys a grab of *keyboards* has just hidden from the
    desktop (keyboard_grab.grab_keyboards_hiding), or none once it lets go. The
    desktop has been told they're up, so typing under them is safe: Type at
    pause types each phrase while the hold key is still held.

    The hotkey helper hides them in its own process and answers later, or
    refuses (another program holds the keyboard): until its keyboard says
    the helper did (hotkey_helper_client.HelperKeyboard.hidden), typing
    still waits. A keyboard TuxTalk grabs itself has hidden them once
    grab() returns."""
    global _hidden
    _hidden = (frozenset(codes), tuple(keyboards))


def modifiers():
    """The hotkey loop's dictation keys that are modifiers (note)."""
    return _noted[1]


def keyboards():
    """The keyboards among the hotkey loop's devices (note)."""
    devices, _ = _noted
    return [d for d in list(devices) if is_keyboard_device(d)]


def hidden_now():
    """The keys a grab hides from the desktop now: none until every keyboard
    that hides them says it did (note_hidden)."""
    codes, grabbed = _hidden
    return codes if all(getattr(k, "hidden", True) for k in grabbed) else frozenset()


def hidden(code) -> bool:
    """Whether a grab hides *code* from the desktop now (note_hidden)."""
    return code in hidden_now()


def hidden_by_own_grab(code) -> bool:
    """Whether a grab TuxTalk holds itself (the input group) hides *code*.
    The hotkey helper reports a Space under Left Ctrl only while the desktop
    can see that Ctrl; TuxTalk reading the keys itself sees every Space."""
    _codes, grabbed = _hidden
    return hidden(code) and not any(hasattr(k, "held_now") for k in grabbed)


def name(code) -> str:
    """The name Preferences shows for the key *code* ("Right Ctrl"), for the log."""
    return _NAMES.get(code, str(code))
