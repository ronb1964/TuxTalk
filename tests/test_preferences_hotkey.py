"""Open Preferences: a key combination (Ctrl+Alt+O by default) that opens
Preferences from any window, or brings an open one to the front, with the
keyboard in its search box. Not Ctrl+Alt+S: KDE Connect opens its SMS
window with that.

The service hears the combo below the desktop and asks the tray, as the
Voice Commands combo does; each desktop holds it back from the focused app
like the other shortcuts (each desktop's own test file pins its part).
"""
from types import SimpleNamespace

import pytest
from evdev import ecodes

from conftest import KeyEvent
from tuxtalk.hotkeys import combo_keys, hotkey_keys, hotkeys, keyboard_grab
from tuxtalk import config
from tuxtalk.shortcuts import gnome_hotkeys, kwin_hotkeys
from tuxtalk.service import recording_state as rs
from tuxtalk.service import tray_link
from tuxtalk.hotkeys.hotkey_helper_client import watch_specs

O = ecodes.KEY_O
CTRL, ALT = ecodes.KEY_LEFTCTRL, ecodes.KEY_LEFTALT
COMBO = ({"CTRL", "ALT"}, O)


@pytest.fixture
def tray(monkeypatch):
    """The tray calls and the keyboard grab, recorded."""
    seen = {"opened": 0, "cheat_sheet": 0, "hidden": []}
    monkeypatch.setattr(tray_link, "open_preferences",
                        lambda: seen.__setitem__("opened", seen["opened"] + 1))
    monkeypatch.setattr(tray_link, "show_voice_commands",
                        lambda: seen.__setitem__("cheat_sheet", seen["cheat_sheet"] + 1))
    monkeypatch.setattr(keyboard_grab, "grab_keyboards_hiding",
                        lambda devs, codes: seen["hidden"].append(set(codes)))
    monkeypatch.setattr(keyboard_grab, "release_all", lambda **_k: None)
    monkeypatch.setattr(rs.state, "is_recording", False)
    monkeypatch.setattr(rs.state, "paste_last", None, raising=False)
    return seen


def send(code, value, held, combo=COMBO, cheat_sheet=None):
    """Deliver one key event the way the main loop does: modifier state first."""
    if code in (CTRL, ALT):
        (held.add if value else held.discard)(code)
    hotkeys._handle_key_event(KeyEvent(code, value), ecodes.KEY_F8, None, cheat_sheet,
                              held, [], SimpleNamespace(), 0, prefs_combo=combo)


def press_combo(held, **kwargs):
    for code in (CTRL, ALT, O):
        send(code, 1, held, **kwargs)


# --- the key -------------------------------------------------------------------------

def test_the_combo_opens_preferences_and_hides_its_keys_from_the_app(tray):
    press_combo(set())
    assert tray["opened"] == 1
    assert tray["hidden"] == [{O, CTRL, ALT}]


def test_o_alone_or_with_one_modifier_is_left_to_the_app(tray):
    held = set()
    send(O, 1, held)
    send(CTRL, 1, held)
    send(O, 1, held)
    assert tray["opened"] == 0 and tray["hidden"] == []


def test_not_while_recording(tray, monkeypatch):
    """Its brief grab ends by letting go of every grab, a hold recording's too."""
    monkeypatch.setattr(rs.state, "is_recording", True)
    press_combo(set())
    assert tray["opened"] == 0 and tray["hidden"] == []


def test_turned_off_it_does_nothing(tray):
    press_combo(set(), combo=None)
    assert tray["opened"] == 0


def test_the_cheat_sheet_combo_still_opens_the_cheat_sheet(tray):
    held = set()
    for code in (CTRL, ALT, ecodes.KEY_V):
        send(code, 1, held, cheat_sheet=({"CTRL", "ALT"}, ecodes.KEY_V))
    assert tray["cheat_sheet"] == 1 and tray["opened"] == 0


def test_it_works_beside_a_dictation_key_on_the_same_letter(tray, monkeypatch):
    """With Super+O dictating, Ctrl+Alt+O still opens Preferences, and
    counts as using TuxTalk under Power Saving; a plain O doesn't."""
    cfg = config.Settings(hotkey="Super+O", toggle_hotkey="F9")
    keys = hotkey_keys.Hotkeys.from_settings(cfg)
    monkeypatch.setattr(hotkeys, "_combo_presses", combo_keys.Presses(keys.combos))
    svc, held = SimpleNamespace(last_activity=0.0, input_device_idx=0), set()
    for code, value in ((O, 1), (O, 0)):
        hotkeys._on_key_event(KeyEvent(code, value), keys, held, [], cfg, svc, 5.0)
    assert svc.last_activity == 0.0
    for code, value in ((CTRL, 1), (ALT, 1), (O, 1)):
        hotkeys._on_key_event(KeyEvent(code, value), keys, held, [], cfg, svc, 5.0)
    assert tray["opened"] == 1 and svc.last_activity == 5.0


def test_the_tray_is_asked_through_its_open_preferences(monkeypatch):
    """The same D-Bus call as tuxtalk --open preferences: the tray opens
    Preferences, or brings an open one to the front (tray.open_preferences)."""
    calls = []
    monkeypatch.setattr(tray_link, "call", lambda method, *a, **k: calls.append(method))
    tray_link.open_preferences()
    assert calls == ["OpenPreferences"]


# --- the setting --------------------------------------------------------------------

def test_on_by_default():
    assert config.Settings().preferences_hotkey == "Ctrl+Alt+O"


def test_the_service_reads_the_setting():
    keys = hotkey_keys.Hotkeys.from_settings(config.Settings(
        hotkey="F8", toggle_hotkey="F9", preferences_hotkey="Ctrl+Super+O"))
    assert keys.prefs_combo == ({"CTRL", "SUPER"}, O)
    off = hotkey_keys.Hotkeys.from_settings(config.Settings(
        hotkey="F8", toggle_hotkey="F9", preferences_hotkey=""))
    assert off.prefs_combo is None


def _activity_after(presses, recording=False):
    """When Power Saving last saw TuxTalk used, after *presses* ((code,
    value) pairs) read from the keyboard at time 5.0; 0.0 for never."""
    cfg = config.Settings(hotkey="F8", toggle_hotkey="F9")
    keys = hotkey_keys.Hotkeys.from_settings(cfg)
    svc, held = SimpleNamespace(last_activity=0.0, input_device_idx=0), set()
    rs.state.is_recording = recording
    for code, value in presses:
        hotkeys._on_key_event(KeyEvent(code, value), keys, held, [], cfg, svc, 5.0)
    return svc.last_activity


def test_typing_the_letter_o_in_an_app_lets_power_saving_rest_the_model(tray):
    """Read from the keyboards themselves, every key typed anywhere comes by:
    a plain O, pressed, held or let go, isn't someone using TuxTalk."""
    assert _activity_after([(O, 1), (O, 2), (O, 0)]) == 0.0
    assert _activity_after([(ALT, 1), (O, 1), (O, 0), (ALT, 0)]) == 0.0    # Alt+O: a menu


def test_the_open_preferences_combo_counts_as_using_tuxtalk(tray):
    assert _activity_after([(CTRL, 1), (ALT, 1), (O, 1)]) == 5.0


def test_esc_counts_only_with_a_recording_to_cancel(tray, monkeypatch):
    monkeypatch.setattr(hotkeys.recording, "cancel_recording", lambda *a, **k: None)
    assert _activity_after([(ecodes.KEY_ESC, 1)]) == 0.0           # an app's dialog
    assert _activity_after([(ecodes.KEY_ESC, 1)], recording=True) == 5.0


def test_a_dictation_key_counts_as_using_tuxtalk(tray, monkeypatch):
    monkeypatch.setattr(hotkeys, "_on_hold_key", lambda *a: None)
    assert _activity_after([(ecodes.KEY_F8, 0)]) == 5.0     # idle counts from key-up


def test_the_hotkey_helper_is_asked_to_report_it():
    asked = []
    hotkeys._helper_watch([SimpleNamespace(watch=asked.extend)], ecodes.KEY_F8, None,
                          None, None, COMBO)
    assert watch_specs(None, None, None, [COMBO])[0] in asked


def test_kde_holds_it_back_from_the_focused_app():
    cfg = config.Settings(hotkey="F8", toggle_hotkey="F9")
    assert any("preferences" in name and key == "Ctrl+Alt+O"
               for name, _what, key in kwin_hotkeys.wanted_shortcuts(cfg))


def test_the_gnome_extension_is_sent_it():
    cfg = config.Settings(hotkey="F8", toggle_hotkey="F9")
    assert "<Control><Alt>o" in gnome_hotkeys.accelerators(cfg)


def test_kde_already_using_it_is_said_after_a_change():
    """KDE Connect's Ctrl+Alt+S is why the default isn't S: an app's launch
    shortcut on the key picked is named, as for the other shortcuts."""
    from tuxtalk.prefs.dictation import hotkey_change_message
    cfg = {"hotkey": "F8", "toggle_hotkey": "F9", "preferences_hotkey": "Ctrl+Alt+S"}
    title, text, offer_test, clash = hotkey_change_message(
        cfg, {"preferences_hotkey"}, ["Ctrl+Alt+S"], {"Ctrl+Alt+S": "KDE Connect SMS"})
    assert title == "Ctrl+Alt+S also opens KDE Connect SMS"
    assert "KDE opens KDE Connect SMS with Ctrl+Alt+S" in text
    assert clash and not offer_test


def test_a_dictation_key_on_it_is_refused():
    """The shortcut answers first, so the dictation key would never dictate."""
    from tuxtalk.prefs.key_capture import refusal_for
    why = refusal_for("Ctrl+Alt+O", "F9", {"preferences_hotkey": "Ctrl+Alt+O"},
                      typing_mods=frozenset())
    assert why == "Ctrl+Alt+O is your Preferences shortcut, and it would answer first."


def test_preferences_offers_it(prefs_window):
    from gi.repository import Gtk
    from gtk_text import beside, find
    window = prefs_window()
    keys = beside(find(window.window, Gtk.Label, "Open Preferences:"))
    assert keys.get_active_id() == "Ctrl+Alt+O"
    keys.set_active_id("Ctrl+Super+O")
    assert window.config["preferences_hotkey"] == "Ctrl+Super+O"
    keys.set_active_id("")
    assert window.config["preferences_hotkey"] == ""


def test_a_hand_edited_key_shows_and_none_turns_it_off(prefs_window):
    from gi.repository import Gtk
    from gtk_text import beside, find
    window = prefs_window(preferences_hotkey="Ctrl+Shift+O")
    keys = beside(find(window.window, Gtk.Label, "Open Preferences:"))
    assert keys.get_active_id() == "Ctrl+Shift+O"
    keys.set_active_id("")
    assert window.config["preferences_hotkey"] == ""


# --- Preferences already open -----------------------------------------------------

def test_brought_to_the_front_the_keyboard_is_in_the_search_box(prefs_window, monkeypatch):
    """Pressed while Preferences is open behind other windows (or after
    tabbing away from the box): it's there to find a setting."""
    from tuxtalk.ui import raise_window
    raised = []
    monkeypatch.setattr(raise_window, "raise_window", raised.append)
    window = prefs_window()
    window.dictation_tab.prefs_hotkey_combo.grab_focus()
    assert window.window.get_focus() != window.search.box
    window.bring_to_front()
    assert raised == [window.window]
    assert window.window.get_focus() == window.search.box


# --- Help ----------------------------------------------------------------------------

def _start_here(monkeypatch, flatpak=False, **settings):
    from tuxtalk.help import text as help_text
    monkeypatch.setattr(config, "load_config", lambda: config.Settings(**settings))
    if flatpak:
        monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")
    else:
        monkeypatch.delenv("FLATPAK_ID", raising=False)
    return next(text for title, text in help_text.tabs() if "Start" in title)


def test_help_names_the_key_from_the_settings(monkeypatch):
    assert "<b>Ctrl+Alt+O</b> opens Preferences" in _start_here(monkeypatch)
    text = _start_here(monkeypatch, preferences_hotkey="Ctrl+Super+O")
    assert "<b>Ctrl+Super+O</b> opens Preferences" in text and "Ctrl+Alt+O" not in text


def test_help_says_where_apps_still_get_it(monkeypatch):
    """Nothing holds it back on GNOME without TuxTalk's extension, or on
    Hyprland with a hyprland.conf: there the app gets it too."""
    text = " ".join(_start_here(monkeypatch).split())
    assert ("While dictation is on, apps don't get it (on GNOME that needs TuxTalk's "
            "extension, on Hyprland its Lua config)") in text


def test_help_leaves_it_out_when_off_or_on_the_flatpak(monkeypatch):
    assert "opens Preferences\n" not in _start_here(monkeypatch, preferences_hotkey="")
    assert "opens Preferences\n" not in _start_here(monkeypatch, flatpak=True)
