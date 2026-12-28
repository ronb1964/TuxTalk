"""How Preferences and the first-run hotkey test name the dictation keys:
the hotkey dropdowns' entries, each saying in a few words what else its key
does, the same in full for the line under the setting, and the hands-free
tickbox's words."""

import os

from tuxtalk.hotkeys import secure_input
from tuxtalk.hotkeys.dictation_keys import (CTRL_SPACE, HOTKEY_CHOICES, picked_name,
                                          shown_name)
from tuxtalk.i18n import tr
from tuxtalk.plain_words import listed

# What else a key does, named in the hotkey dropdowns so nobody picks one
# blind: dictating with F5 also reloads the page in a browser. Right Ctrl or
# Right Alt held down for a shortcut (Right Ctrl+C) starts or stops a
# dictation instead, so it can't be both.
HOTKEY_CLASHES = {
    "F1": tr("opens Help in many apps"),
    "F5": tr("reloads the page in browsers"),
    "F11": tr("full screen in browsers"),
    "F12": tr("developer tools in browsers"),
    "Right Ctrl": tr("stops working as Ctrl"),
    "Right Alt": tr("stops working as Alt"),
    CTRL_SPACE: tr("Ctrl+Space stops working in apps while dictation is on"),
}
# The same in fewer words, for the Preferences dropdowns, where the longest
# entry sets the width of every dropdown.
SHORT_CLASHES = {
    "F1": tr("opens Help"),
    "F5": tr("reloads pages"),
    "F11": tr("full screen"),
    "F12": tr("developer tools"),
    "Right Ctrl": tr("no longer Ctrl"),
    "Right Alt": tr("no longer Alt"),
    CTRL_SPACE: tr("apps lose it"),
}


def hands_free_label(toggle_key):
    """The hands-free tickbox's words, naming the toggle key: "Double-tap F9
    for hands-free"."""
    if not toggle_key:
        # The Flatpak's keys are the desktop's: a blank setting says nothing.
        return (tr("Double-tap the toggle key for hands-free") if os.environ.get("FLATPAK_ID")
                else tr("Hands-free needs the Tap-to-start key"))
    return tr("Double-tap {key} for hands-free").format(key=shown_name(toggle_key))


def hotkey_label(key, altgr_types=None, compose=False, password=False):
    """'F5 (reloads the page in browsers)', or just the key, with its
    English name too where the windows name it otherwise
    (dictation_keys.picked_name): "Strg rechts (Right Ctrl; ...)". *altgr_types*:
    when the keyboard layout's Right Alt is AltGr, the characters it types
    that picking it takes away ("@", "€"; keyboard_layout.altgr_characters).
    *compose*: the keyboard options make *key* the Compose key. *password*:
    the running hotkey helper is too old for *key*, so picking it asks for
    the password once, to update the helper."""
    clash = _clash(key, altgr_types, compose, password)
    shown = shown_name(key)
    notes = "; ".join(note for note in (key if shown != key else "", clash) if note)
    return f"{shown} ({notes})" if notes else shown


def _clash(key, altgr_types, compose, password):
    """What else *key* does, in full (hotkey_label's arguments), or None."""
    clash = HOTKEY_CLASHES.get(key)
    if key == "Right Alt" and altgr_types is not None:
        clash = (tr("your AltGr key: stops typing {characters}").format(
                     characters=listed(altgr_types))
                 if altgr_types else tr("your AltGr key"))
    elif compose:
        clash = tr("your Compose key: stops working as Compose")
    if clash and password:
        clash += tr("; asks for your password once")
    return clash


def _entry_and_cost(key, altgr_types, compose, password):
    """(*key*'s dropdown entry, the sentence for the line under it once it's
    picked, "" for a key that costs nothing)."""
    clash = _clash(key, altgr_types, compose, password)
    if not clash:
        return picked_name(key), ""
    if key == "Right Alt" and altgr_types is not None:
        short = tr("your AltGr key")
    elif compose:
        short = tr("your Compose key")
    else:
        short = SHORT_CLASHES[key]
    # The English name goes with the full sentence: with both, a translated
    # entry would be the widest in the window.
    return f"{shown_name(key)} ({short})", f"{picked_name(key)} — {clash}."


def _needs_password(key):
    """Whether picking *key* asks for the password: only Left Ctrl+Space, and
    only with a hotkey helper too old for it (one helper hello)."""
    return key == CTRL_SPACE and bool(secure_input.unheard_keys([CTRL_SPACE]))


def _compose_names():
    """The dictation keys the keyboard options make Compose, by name. Not
    one that is Compose only with Shift (Right Alt with
    lv3:ralt_switch_multikey): on its own it's AltGr, and says so."""
    from tuxtalk.output.keyboard_layout import compose_keys
    from evdev import ecodes
    codes = {code for code, shifted in compose_keys() if not shifted}
    return {name for name, code in HOTKEY_CHOICES.items() if ecodes.ecodes[code] in codes}


def layout_label(key):
    """hotkey_label for *key* on the active keyboard layout, for the
    first-run hotkey test: picking Right Alt there takes AltGr away too,
    and a Compose key stops composing."""
    from tuxtalk.output.keyboard_layout import altgr_characters
    return hotkey_label(key, altgr_characters() if key == "Right Alt" else None,
                        key in _compose_names(), _needs_password(key))


def dropdown_entries():
    """[(key, entry, cost in full)] for the hold and toggle dropdowns, in the
    order dictation_keys.HOTKEY_CHOICES gives, with Right Alt and Right Ctrl
    saying what the active keyboard layout loses with them."""
    from tuxtalk.output.keyboard_layout import altgr_characters
    altgr_types = altgr_characters()
    compose = _compose_names()
    password = _needs_password(CTRL_SPACE)
    return [(key, *_entry_and_cost(key, altgr_types, key in compose,
                                   password and key == CTRL_SPACE))
            for key in HOTKEY_CHOICES]
