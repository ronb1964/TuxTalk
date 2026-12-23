"""Which keys may be a dictation key (hotkeys/dictation_keys.py, CODE_HEALTH 105): a
key that types never, a combo with Ctrl, Alt or the Windows key always."""
import pytest

from tuxtalk.hotkeys import dictation_keys
from tuxtalk import i18n
from tuxtalk.config import Settings, repaired
from tuxtalk.hotkeys.hotkey_labels import hands_free_label, hotkey_label


@pytest.mark.parametrize("name", [
    "", "F8", "F13", "F24", "Right Ctrl", "Right Alt", "Scroll Lock", "Left Ctrl+Space",
    "Alt+D", "Ctrl+D", "Super+K", "Ctrl+Shift+K", "Ctrl+Alt+D", "Alt+F7", "alt+d",
])
def test_keys_that_dont_type_may_be_dictation_keys(name):
    assert dictation_keys.problem(name) is None


@pytest.mark.parametrize("name", [
    "D", "d", "Space", "Tab", "Enter", "Shift", "Shift+D", "Shift+F8",
    "Hyper+D", "Alt+1", "Alt+Space",
])
def test_keys_that_type_are_refused_with_a_reason(name):
    assert dictation_keys.problem(name)


def test_names_are_spelled_as_preferences_shows_them():
    assert dictation_keys.canonical("shift+ctrl+k") == "Ctrl+Shift+K"
    assert dictation_keys.canonical("right ctrl") == "Right Ctrl"
    assert dictation_keys.canonical("left ctrl+space") == "Left Ctrl+Space"


@pytest.mark.parametrize("toggle, hold", [("F9", "F8"), ("Ctrl+F8", "F9")])
def test_a_letter_written_into_the_settings_by_hand_is_refused(toggle, hold):
    """hotkey = "d" started a dictation with every d typed, where TuxTalk
    reads the keyboards itself. It becomes F8, as Help says, or F9 when
    the toggle key ends in F8."""
    s = Settings(hotkey="d", toggle_hotkey=toggle)
    assert repaired(s).hotkey == hold and s.toggle_hotkey == toggle


@pytest.mark.parametrize("hold, toggle", [("Alt+D", "Ctrl+D"), ("F8", "Ctrl+F8")])
def test_the_toggle_key_cant_end_in_the_hold_keys_key(hold, toggle):
    s = Settings(hotkey=hold, toggle_hotkey=toggle)
    assert repaired(s).toggle_hotkey == "" and s.hotkey == hold


def test_different_keys_stay():
    s = Settings(hotkey="Alt+D", toggle_hotkey="Alt+F")
    assert repaired(s).toggle_hotkey == "Alt+F"


SHORTCUTS = (("cheat sheet", "Ctrl+Alt+V"), ("paste last dictation", "Ctrl+Alt+P"))


@pytest.mark.parametrize("name, other, voice_editing, typing, refused", [
    ("Alt+D", "F9", False, set(), False),
    ("Alt+D", "Ctrl+D", False, set(), True),        # the same last key
    ("Ctrl+Shift+K", "F9", True, set(), True),      # Shift is voice editing's
    ("Ctrl+Shift+K", "F9", False, set(), False),
    ("Alt+D", "F9", False, {"Alt"}, True),          # Left Alt types on this layout
    ("Super+D", "F9", False, {"Super"}, True),      # so does the Windows key
    ("Ctrl+D", "F9", False, {"Ctrl"}, True),        # and Right Ctrl
    ("Ctrl+D", "F9", False, {"Alt"}, False),
    ("Ctrl+D", "Right Ctrl", False, set(), True),   # Right Ctrl would be the combo's Ctrl
    ("Right Ctrl", "Ctrl+Alt+K", False, set(), True),
    ("Ctrl+Alt+P", "F9", False, set(), True),       # Paste Last's own shortcut
    ("Ctrl+Alt+Shift+P", "F9", False, set(), True),  # which it answers to first
    ("Alt+P", "F9", False, set(), False),
    ("D", "F9", False, set(), True),
])
def test_what_preferences_refuses(name, other, voice_editing, typing, refused):
    why = dictation_keys.refusal(name, other, voice_editing, frozenset(typing), SHORTCUTS)
    assert bool(why) is refused


def test_shift_with_an_f_key_says_shift_is_the_problem():
    assert dictation_keys.problem("Shift+F8").startswith("Shift alone")


def test_where_the_desktop_cant_hold_a_combo_back_the_warning_says_the_app_gets_it():
    assert "gets it as well" in dictation_keys.warning("Alt+D", held_back=False)
    assert dictation_keys.warning("F8", held_back=False) is None


def test_a_combo_warns_that_apps_shortcuts_cant_be_checked():
    assert "menu" in dictation_keys.warning("Alt+D")
    assert "can't check" in dictation_keys.warning("Ctrl+D")
    assert dictation_keys.warning("F8") is None
    assert dictation_keys.warning("Left Ctrl+Space") is None


def test_german_windows_name_the_keys_as_german_keyboards_do():
    """Discussion #68: German keyboards say Strg, Umschalt and Leertaste.
    The setting keeps the English name, which config.toml and backups use."""
    i18n.use("de")
    try:
        assert dictation_keys.shown_name("Left Ctrl+Space") == "Strg links+Leertaste"
        assert dictation_keys.shown_name("Ctrl+Shift+K") == "Strg+Umschalt+K"
        assert dictation_keys.shown_name("Scroll Lock") == "Rollen"
        assert dictation_keys.shown_name("F8") == "F8"
        assert "Alt rechts" in hands_free_label("Right Alt")
    finally:
        i18n.use("en")
    assert dictation_keys.shown_name("Left Ctrl+Space") == "Left Ctrl+Space"


def test_where_a_key_is_picked_german_windows_give_its_english_name_too():
    """A German window on a keyboard labelled Ctrl (a US or Swiss one): the
    dropdowns and the press-a-key window say which key "Strg links" is."""
    i18n.use("de")
    try:
        assert dictation_keys.picked_name("Left Ctrl+Space") == (
            "Strg links+Leertaste (Left Ctrl+Space)")
        assert dictation_keys.picked_name("F8") == "F8"
        assert hotkey_label("Scroll Lock") == "Rollen (Scroll Lock)"
        assert hotkey_label("Right Ctrl").startswith("Strg rechts (Right Ctrl; ")
        assert hotkey_label("F8") == "F8"
    finally:
        i18n.use("en")
    assert dictation_keys.picked_name("Left Ctrl") == "Left Ctrl"
    assert hotkey_label("Scroll Lock") == "Scroll Lock"
    assert hotkey_label("Right Ctrl") == "Right Ctrl (stops working as Ctrl)"


def test_a_german_window_s_reasons_and_warnings_name_the_keys_in_german():
    """Preferences said "Strg links" in its list and "Ctrl" in the reason a
    key was refused, the warning for a combination and the key just pressed."""
    i18n.use("de")
    try:
        assert "Strg+D" in dictation_keys.warning("Ctrl+D", held_back=False)
        assert "Umschalt+F" in dictation_keys.problem("Shift+F")
    finally:
        i18n.use("en")
