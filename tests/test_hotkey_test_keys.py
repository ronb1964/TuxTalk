"""Which keys the first-run hotkey test accepts, reports and saves.

- Change Key refuses keys the service can't use as a hotkey (Pause, space,
  a letter): they would leave the app with no hotkey, and a letter would
  start dictation while typing. It takes what Preferences offers: F1 to F12,
  Right Ctrl, Right Alt, Scroll Lock and Left Ctrl+Space (Space only with
  Left Ctrl held: a space typed alone is typing).
- Closing the test with the window's X on first run saves the keys shown,
  since the settings start with no hotkey and the service would watch no key.
- The evdev reader passes on releases too, since only a release marks a key
  as working; otherwise a key the compositor grabbed never tests as working.
"""
import os
import threading
import time
from types import SimpleNamespace

import pytest

from tuxtalk.hotkeys import hotkey_test_keys as htk


@pytest.mark.parametrize("key", ["Pause", "space", "a", "Shift_L", "Control_L", "KP_0", "F25"])
def test_keys_the_service_cannot_use_are_refused(key):
    assert htk.captured_key_problem(key, "F9")


@pytest.mark.parametrize("key", ["a", "Z", "space", "BackSpace", "1", "Return"])
def test_ordinary_keys_pressed_during_the_test_stay_out_of_the_log(key):
    """Without the hotkey helper the test reads every keyboard: a password
    typed in another window while it's open must not end up in the log."""
    assert htk.loggable_key(key) == "another key"


@pytest.mark.parametrize("key", ["F8", "F12", "Escape", "Pause", "Scroll Lock", "Right Ctrl"])
def test_the_keys_the_test_is_about_are_still_logged(key):
    assert htk.loggable_key(key) == key


def test_the_log_names_scroll_lock_as_the_settings_do():
    """Both readers turn GTK's "Scroll_Lock" into "Scroll Lock" first, so
    the raw name is never one the test has to let through."""
    assert htk.loggable_key(htk.gtk_key_name("Scroll_Lock")) == "Scroll Lock"
    assert htk.loggable_key("Scroll_Lock") == "another key"


@pytest.mark.parametrize("key", ["F10", "Right Ctrl", "Right Alt", "Scroll Lock", "F13", "F24"])
def test_the_keys_preferences_offers_are_accepted(key):
    assert htk.captured_key_problem(key, "F9") is None


def test_a_key_that_needs_no_fn_survives_the_test_closing():
    """Closing the test must not put a Right Ctrl picked in Preferences
    back to F8."""
    assert htk.hotkeys_to_save(_config("Right Ctrl", "Scroll Lock"), "Right Ctrl",
                               "Scroll Lock", confirmed=False) == ("Right Ctrl", "Scroll Lock")


def test_both_hotkeys_cannot_be_the_same_key():
    assert "other hotkey" in htk.captured_key_problem("F9", "F9")


def _config(hold="", toggle=""):
    return SimpleNamespace(hotkey=hold, toggle_hotkey=toggle)


def test_closing_with_the_x_on_first_run_saves_the_shown_keys():
    assert htk.hotkeys_to_save(_config(), "F8", "F9", confirmed=False) == ("F8", "F9")


def test_closing_with_the_x_keeps_keys_already_saved():
    assert htk.hotkeys_to_save(_config("F6", "F7"), "F10", "F11", confirmed=False) == ("F6", "F7")


def test_continue_saves_the_chosen_keys():
    assert htk.hotkeys_to_save(_config("F6", "F7"), "F10", "F11", confirmed=True) == ("F10", "F11")


def test_an_unusable_saved_key_falls_back_to_the_defaults():
    assert htk.hotkeys_to_save(_config("Pause", "Pause"), "Pause", "Pause",
                               confirmed=False) == ("F8", "F9")


MODS = {56, 100}          # left and right Alt, as evdev numbers them
NAMES = {66: "F8", 67: "F9"}


def _event(code, value):
    return SimpleNamespace(code=code, value=value)


def test_evdev_releases_are_passed_on():
    held = set()
    assert htk.evdev_key_action(_event(66, 1), held, MODS, NAMES.get) == ("F8", "press")
    assert htk.evdev_key_action(_event(66, 0), held, MODS, NAMES.get) == ("F8", "release")


def test_evdev_alt_f8_does_not_count_as_f8():
    held = set()
    htk.evdev_key_action(_event(56, 1), held, MODS, NAMES.get)       # Alt down
    assert htk.evdev_key_action(_event(66, 1), held, MODS, NAMES.get) is None
    assert htk.evdev_key_action(_event(66, 0), held, MODS, NAMES.get) is None
    htk.evdev_key_action(_event(56, 0), held, MODS, NAMES.get)       # Alt up
    assert htk.evdev_key_action(_event(66, 0), held, MODS, NAMES.get) == ("F8", "release")


def test_evdev_auto_repeat_and_unknown_keys_are_ignored():
    assert htk.evdev_key_action(_event(66, 2), set(), MODS, NAMES.get) is None
    assert htk.evdev_key_action(_event(30, 1), set(), MODS, NAMES.get) is None


def test_right_ctrl_alone_tests_as_a_key_but_not_as_part_of_a_shortcut():
    names = {97: "Right Ctrl", 66: "F8"}
    mods = {29, 97}         # left and right Ctrl
    held = set()
    assert htk.evdev_key_action(_event(97, 1), held, mods, names.get) == ("Right Ctrl", "press")
    assert htk.evdev_key_action(_event(97, 0), held, mods, names.get) == ("Right Ctrl", "release")
    htk.evdev_key_action(_event(29, 1), held, mods, names.get)       # Left Ctrl down
    assert htk.evdev_key_action(_event(97, 1), held, mods, names.get) is None
    assert htk.evdev_key_action(_event(66, 1), held, mods, names.get) is None


@pytest.mark.parametrize("gtk_name,keycode,key", [
    ("Control_R", 105, "Right Ctrl"), ("Alt_R", 108, "Right Alt"),
    ("ISO_Level3_Shift", 108, "Right Alt"), ("Scroll_Lock", 78, "Scroll Lock"), ("F8", 74, "F8")])
def test_gtk_names_the_keys_as_the_settings_do(gtk_name, keycode, key):
    """On a German layout GTK calls Right Alt ISO_Level3_Shift (AltGr): it
    must still test as Right Alt, or the test never says it works."""
    assert htk.gtk_key_name(gtk_name, keycode) == key


@pytest.mark.parametrize("keycode", [66, 135])        # Caps Lock, Menu
def test_altgr_moved_to_another_key_isnt_right_alt(keycode):
    """lv3:caps_switch or lv3:menu_switch: saved as Right Alt, the key
    pressed in the test wasn't the one that would dictate."""
    assert htk.gtk_key_name("ISO_Level3_Shift", keycode) != "Right Alt"


def test_evdev_names_the_keys_as_the_settings_do():
    ecodes = pytest.importorskip("evdev").ecodes
    assert htk.evdev_key_name(ecodes.KEY_RIGHTCTRL) == "Right Ctrl"
    assert htk.evdev_key_name(ecodes.KEY_SCROLLLOCK) == "Scroll Lock"
    assert htk.evdev_key_name(ecodes.KEY_F8) == "F8"
    assert htk.evdev_key_name(ecodes.KEY_A) == "a"
    assert htk.evdev_key_name(ecodes.KEY_PAUSE) is None


class _RawKeyboard:
    """A keyboard the test opened itself (the user is in the "input" group)."""


class _Helper:
    def __init__(self, version):
        self.helper_version = version


@pytest.mark.parametrize("running,works", [(None, True), ("1.4", False), ("1.5", True)])
def test_right_ctrl_works_only_if_the_helper_the_service_uses_reports_it(monkeypatch,
                                                                         running, works):
    """The service reads the keys through a running helper even where the
    test could read the keyboards itself, and helper 1.4 never reports Right
    Ctrl: "Working!" there would be wrong."""
    from tuxtalk.hotkeys import secure_input
    monkeypatch.setattr(secure_input, "running_version", lambda: running)
    assert htk.service_hears([_RawKeyboard()], "Right Ctrl") is works
    assert htk.service_hears([_RawKeyboard()], "F8") is True


def test_the_helper_the_test_reads_through_answers_for_itself(monkeypatch):
    from tuxtalk.hotkeys import secure_input
    monkeypatch.setattr(secure_input, "running_version", lambda: 1 / 0)
    assert htk.service_hears([_Helper("1.4")], "Right Alt") is False
    assert htk.service_hears([_Helper("1.5")], "Right Alt") is True
    assert htk.service_hears([], "F8") is False


def test_a_stopped_hotkey_helper_doesnt_let_the_test_say_working(tmp_path):
    """Installed but stopped: the test reads through it (it keeps trying),
    and GTK still sees F8, but the service hears nothing until it answers."""
    from tuxtalk.hotkeys.hotkey_helper_client import HelperKeyboard
    stopped = HelperKeyboard(str(tmp_path / "not-there.sock"))
    try:
        assert not stopped.connected
        assert htk.service_hears([stopped], "F8") is False
    finally:
        stopped.close()


# --- Left Ctrl+Space -------------------------------------------------------------

LCTRL, RCTRL, LALT, SPACE = 29, 97, 56, 57
MODS_CTRL = {29, 97, 56, 100, 125, 126}     # the dialog's modifier_codes


def _pair_keys():
    """evdev_key_action as the dialog's reader calls it, with one Presses."""
    from tuxtalk.hotkeys import combo_keys
    pair, held = combo_keys.Presses(), set()

    def act(code, value):
        return htk.evdev_key_action(_event(code, value), held, MODS_CTRL,
                                    htk.evdev_key_name, pair)
    return act


def test_left_ctrl_space_tests_as_a_key():
    act = _pair_keys()
    assert act(LCTRL, 1) is None
    assert act(SPACE, 1) == ("Left Ctrl+Space", "press")
    assert act(SPACE, 0) == ("Left Ctrl+Space", "release")
    assert act(LCTRL, 0) is None


def test_letting_go_of_left_ctrl_first_is_the_pairs_release():
    act = _pair_keys()
    assert act(LCTRL, 1) is None
    assert act(SPACE, 1) == ("Left Ctrl+Space", "press")
    assert act(LCTRL, 0) == ("Left Ctrl+Space", "release")
    assert act(SPACE, 0) is None


def test_space_alone_and_right_ctrl_space_are_not_the_key():
    """A space typed in any window while the test is open, or Right
    Ctrl+Space, must not show Left Ctrl+Space as working."""
    act = _pair_keys()
    assert act(SPACE, 1) is None
    assert act(SPACE, 0) is None
    act(RCTRL, 1)
    assert act(SPACE, 1) is None
    assert act(SPACE, 0) is None


def test_ctrl_alt_space_is_not_the_key_even_once_alt_is_up():
    act = _pair_keys()
    act(LCTRL, 1)
    act(LALT, 1)
    assert act(SPACE, 1) is None
    act(LALT, 0)
    assert act(SPACE, 0) is None


def test_a_bare_space_reads_as_space_never_as_the_pair():
    ecodes = pytest.importorskip("evdev").ecodes
    assert htk.evdev_key_name(ecodes.KEY_SPACE) == "space"


def test_gtk_names_ctrl_space_as_the_pair():
    assert htk.gtk_key_name("space", ctrl=True) == "Left Ctrl+Space"
    assert htk.gtk_key_name("space") == "space"
    assert htk.gtk_key_name("F8", ctrl=True) == "F8"


def test_the_capture_takes_left_ctrl_space():
    assert htk.captured_key_problem("Left Ctrl+Space", "F9") is None
    assert "Left Ctrl+Space" in htk.captured_key_problem("a", "F9")


@pytest.mark.parametrize("version,works", [("1.13", False), ("1.14", True)])
def test_left_ctrl_space_works_only_through_a_helper_that_reports_it(version, works):
    assert htk.service_hears([_Helper(version)], "Left Ctrl+Space") is works


class _WatchedHelper:
    def __init__(self, version):
        self.helper_version = version
        self.specs = None

    def watch(self, specs):
        self.specs = list(specs)


@pytest.mark.parametrize("version", [None, "1.13", "1.14"])
def test_the_helper_is_asked_for_the_pair_whatever_its_version(version):
    """A helper that's stopped now may come back updated, and is then sent
    the same list again; an older one refuses only "L:57" and reports the
    rest, F8 included. Working still needs 1.14 (service_hears)."""
    ecodes = pytest.importorskip("evdev").ecodes
    from tuxtalk.hotkeys.hotkey_test_devices import hotkey_test_helper
    helper = _WatchedHelper(version)
    assert hotkey_test_helper(ecodes, connect=lambda: helper) is helper
    assert str(ecodes.KEY_F8) in helper.specs and "L:57" in helper.specs


def test_a_helper_that_comes_back_updated_reports_the_pair_to_the_test(setup):
    """The test opened while the helper was stopped; it starts again, and
    Left Ctrl+Space held then reaches the test and counts as working."""
    ecodes = pytest.importorskip("evdev").ecodes
    from tuxtalk.hotkeys.hotkey_helper_client import HelperKeyboard
    from tuxtalk.hotkeys.hotkey_test_devices import hotkey_test_helper
    helper, kb, _connect, _say, _heard, _seat = setup
    helper.listener.close()
    os.unlink(helper.socket_path)                   # stopped
    client = HelperKeyboard(helper.socket_path, connect_timeout=0.2)

    def connect():
        assert not client.connect()
        return client
    try:
        assert hotkey_test_helper(ecodes, connect=connect) is client
        assert not htk.service_hears([client], "Left Ctrl+Space")
        helper.listen()                             # started again
        answered = threading.Event()

        def serve():
            while not answered.is_set():
                helper.run_once(timeout=0.01)
        server = threading.Thread(target=serve)
        server.start()
        try:
            client.reconnect_at = 0
            client._pump()
        finally:
            answered.set()
            server.join(5)
        # The helper reads the keyboards before its clients, so keys pressed
        # with the reconnected test's WATCH still unread were dropped: the
        # 22.04 CI runner's failure, and one run in five on a copy of it.
        # A person presses them long after the WATCH.
        deadline = time.monotonic() + 10
        def watching():
            return any(c.bare or c.combos for c in helper.clients.values())
        while not watching() and time.monotonic() < deadline:
            helper.run_once(timeout=0.01)
        kb.press(ecodes.KEY_LEFTCTRL)
        kb.press(ecodes.KEY_SPACE)
        space = (ecodes.EV_KEY, ecodes.KEY_SPACE, 1)
        deadline = time.monotonic() + 10
        while space not in [tuple(e) for e in client.queue] and time.monotonic() < deadline:
            helper.run_once(timeout=0.01)
            client._pump()
        assert space in [tuple(e) for e in client.queue]
        assert htk.service_hears([client], "Left Ctrl+Space")
    finally:
        client.close()


def test_closing_the_test_keeps_a_combination_preferences_took():
    """A config with Alt+D copied to a new computer: closing first run's
    test turned it into F8."""
    assert htk.hotkeys_to_save(_config("Alt+D", "Ctrl+Shift+K"), "F8", "F9",
                               confirmed=False) == ("Alt+D", "Ctrl+Shift+K")
    assert htk.hotkeys_to_save(_config("Alt+D", "Ctrl+D"), "Alt+D", "Ctrl+D",
                               confirmed=True) == ("Alt+D", "F9")


def test_alt_d_held_lights_the_test_and_d_alone_doesnt():
    """With Alt+D saved, first run's test (a config brought from another
    computer) could never say working: it read only the listed keys."""
    ecodes = pytest.importorskip("evdev").ecodes
    from tuxtalk.hotkeys import combo_keys, hotkey_keys
    alt_d = hotkey_keys.ComboKey(ecodes.KEY_D, (frozenset({ecodes.KEY_LEFTALT}),), "A")
    pair, held = combo_keys.Presses((alt_d,)), set()
    mods = {ecodes.KEY_LEFTALT, ecodes.KEY_LEFTCTRL}

    def action(code, value):
        return htk.evdev_key_action(SimpleNamespace(code=code, value=value), held, mods,
                                    htk.evdev_key_name, pair, {ecodes.KEY_D: "Alt+D"})
    assert action(ecodes.KEY_D, 1) is None and action(ecodes.KEY_D, 0) is None
    assert action(ecodes.KEY_LEFTALT, 1) is None
    assert action(ecodes.KEY_D, 1) == ("Alt+D", "press")
    assert action(ecodes.KEY_D, 0) == ("Alt+D", "release")


def test_the_helper_is_asked_for_a_saved_combination():
    ecodes = pytest.importorskip("evdev").ecodes
    from tuxtalk.hotkeys import hotkey_keys
    from tuxtalk.hotkeys.hotkey_test_devices import hotkey_test_helper
    helper = _WatchedHelper("1.17")
    hotkey_test_helper(ecodes, connect=lambda: helper,
                       combos=[hotkey_keys.dictation_combo("Alt+D")])
    assert f"A:{ecodes.KEY_D}" in helper.specs


def test_the_keyboard_reader_names_f13_to_f24():
    """A saved F13 could never show as working: the reader named F1-F12 only."""
    ecodes = pytest.importorskip("evdev").ecodes
    assert htk.evdev_key_name(ecodes.KEY_F13) == "F13"
    assert htk.evdev_key_name(ecodes.KEY_F24) == "F24"
