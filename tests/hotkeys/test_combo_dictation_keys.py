"""Combo dictation keys like Alt+D and Ctrl+Shift+K (CODE_HEALTH 105).

The key counts only while its modifiers are held: plain D is typing,
wherever the keys are read. Letting go of either key ends a hold once, the
hold hides the modifiers with the key, Left Alt never opens an app's menu
bar, and the hotkey helper is asked for the combo, not the key alone.
"""
from types import SimpleNamespace

import pytest
from evdev import ecodes

from conftest import KeyEvent
from hotkey_loop_fakes import Cfg
from tuxtalk.hotkeys import combo_keys, hotkey_keys, hotkeys, keyboard_grab, modifier_hotkeys
from tuxtalk.service import notices, recording
from tuxtalk.output import keyboard_layout
from tuxtalk.hotkeys import compose_key, noted_keys
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.hotkeys.hotkey_helper_client import watch_specs
from tuxtalk.hotkeys.hotkey_keys import Hotkeys

D, K, F9 = ecodes.KEY_D, ecodes.KEY_K, ecodes.KEY_F9
LALT, RALT, LCTRL, LSHIFT = (ecodes.KEY_LEFTALT, ecodes.KEY_RIGHTALT, ecodes.KEY_LEFTCTRL,
                             ecodes.KEY_LEFTSHIFT)
ALT_D = hotkey_keys.ComboKey(D, (frozenset({LALT}),), "A")
CTRL_SHIFT_K = hotkey_keys.ComboKey(
    K, (frozenset({LCTRL, ecodes.KEY_RIGHTCTRL}), frozenset({LSHIFT, ecodes.KEY_RIGHTSHIFT})),
    "CS")


@pytest.fixture(autouse=True)
def _combos(monkeypatch):
    """Alt+D holds, Ctrl+Shift+K toggles, nothing down yet."""
    monkeypatch.setattr(hotkeys, "_combo_presses", combo_keys.Presses((ALT_D, CTRL_SHIFT_K)))


@pytest.fixture
def svc():
    return SimpleNamespace(last_activity=0.0, input_device_idx=0)


@pytest.fixture
def guarded(monkeypatch):
    """How often Alt was kept from opening a menu."""
    times = []
    monkeypatch.setattr(modifier_hotkeys, "guard_alt_tap", lambda: times.append(1))
    return times


def ev(code, value, held, svc, hold=D, toggle=K):
    keys = Hotkeys(hold, toggle, "", None, None, combos=(ALT_D, CTRL_SHIFT_K))
    hotkeys._on_key_event(KeyEvent(code, value), keys, held, [], Cfg(), svc, 1.0)


def test_the_names_become_the_combos():
    assert hotkey_keys.dictation_combo("Alt+D") == ALT_D
    assert hotkey_keys.dictation_combo("ctrl+shift+k") == CTRL_SHIFT_K
    assert hotkey_keys.dictation_combo("F8") is None


def test_holding_alt_d_dictates_and_letting_go_types(service, svc, guarded):
    held = set()
    ev(LALT, 1, held, svc)
    ev(D, 1, held, svc)
    assert service == ["grab", "start"] and guarded == [1]
    ev(D, 0, held, svc)
    assert service[-2:] == ["let go", "stop"]


def test_letting_go_of_alt_first_ends_the_dictation_once(service, svc, guarded):
    held = set()
    for code, value in ((LALT, 1), (D, 1), (LALT, 0)):
        ev(code, value, held, svc)
    assert service.count("stop") == 1
    ev(D, 0, held, svc)
    assert service.count("stop") == 1


def test_d_alone_and_altgr_d_are_typing(service, svc, guarded):
    """Right Alt is AltGr on most layouts: AltGr+D types a letter."""
    held = set()
    for code, value in ((D, 1), (D, 0), (RALT, 1), (D, 1), (D, 0), (RALT, 0)):
        ev(code, value, held, svc)
    assert service == [] and svc.last_activity == 0.0 and guarded == []


def test_ctrl_with_alt_d_is_someone_elses_shortcut(service, svc, guarded):
    held = set()
    for code, value in ((LCTRL, 1), (LALT, 1), (D, 1), (D, 0)):
        ev(code, value, held, svc)
    assert "start" not in service
    # The guard's Ctrl tap could have let go of the user's own Ctrl for the app.
    assert guarded == []


def test_the_hold_hides_d_and_alt(service, svc, guarded, monkeypatch):
    asked = []
    grab = keyboard_grab.grab_keyboards_hiding
    monkeypatch.setattr(keyboard_grab, "grab_keyboards_hiding",
                        lambda devices, codes: asked.append(set(codes)) or grab(devices, codes))
    held = set()
    ev(LALT, 1, held, svc)
    ev(D, 1, held, svc)
    assert asked == [{D, LALT}]


def test_tapping_ctrl_shift_k_starts_and_stops(service, svc, guarded):
    held = set()
    for _ in range(2):
        for code, value in ((LCTRL, 1), (LSHIFT, 1), (K, 1), (K, 0), (LSHIFT, 0), (LCTRL, 0)):
            ev(code, value, held, svc)
    assert service.count("start") == 1 and "stop" in service


def test_the_helper_is_asked_for_the_combos():
    assert watch_specs(D, K, 1, (), {D: "A", K: "CS"}) == ["A:32", "CS:37", "1"]


@pytest.mark.parametrize("hold, toggle", [(K, D), (D, K)])
def test_with_voice_editing_on_a_key_with_shift_in_it_still_dictates(
        hold, toggle, service, svc, guarded, monkeypatch):
    """Ctrl+Shift+K picked, voice editing turned on after: its own Shift made
    every press a voice edit of the selection, and plain dictation was gone."""
    monkeypatch.setattr(live, "voice_editing", True)
    edits = []

    def start(*a, **k):
        edits.append(k.get("edit_mode", False))
        rs.state.is_recording = True
        return rs.state.current
    monkeypatch.setattr(recording, "start_recording", start)
    held = set()
    for code, value in ((LCTRL, 1), (LSHIFT, 1), (K, 1)):
        ev(code, value, held, svc, hold=hold, toggle=toggle)
    assert edits == [False]


def test_where_left_alt_types_alt_d_types_too_and_the_user_is_told_once(
        service, svc, guarded, monkeypatch):
    """A keyboard option (lv3:lalt_switch) makes Left Alt+D type a character:
    each one typed would have started a dictation."""
    monkeypatch.setattr(keyboard_layout, "level3_keys", lambda: frozenset({LALT}))
    told = []
    monkeypatch.setattr(notices, "warn_dictation_key_types", lambda key, why: told.append(key))
    monkeypatch.setattr(hotkeys, "_said_typing_keys", ())
    monkeypatch.setattr(hotkeys, "_claim_desktop_hotkeys", lambda cfg: None)
    monkeypatch.setattr(compose_key, "read_compose_keys", lambda: None)
    cfg = Cfg()
    cfg.hotkey = "Alt+D"
    keys = Hotkeys(D, K, "", None, None, combos=(ALT_D, CTRL_SHIFT_K))
    for _ in range(2):      # a settings change watches the keys again
        hotkeys._watch(cfg, [], keys)
    assert told == ["Alt+D"]
    held = set()
    for code, value in ((LALT, 1), (D, 1), (D, 0), (LALT, 0)):
        hotkeys._on_key_event(KeyEvent(code, value), keys, held, [], cfg, svc, 1.0)
    assert service == [] and guarded == []


def test_an_f13_key_pressed_in_preferences_is_one_the_loop_listens_for():
    assert hotkey_keys.dictation_keycode("F13") == ecodes.KEY_F13
    assert hotkey_keys.dictation_combo("Ctrl+F24").code == ecodes.KEY_F24


def test_paste_last_still_works_beside_a_dictation_combo_on_the_same_key(
        service, svc, guarded, monkeypatch):
    """Super+P dictating swallowed every P without Super, Ctrl+Alt+P (Paste
    Last Dictation) included: it never pasted again."""
    lmeta = ecodes.KEY_LEFTMETA
    super_p = hotkey_keys.ComboKey(ecodes.KEY_P, (frozenset({lmeta, ecodes.KEY_RIGHTMETA}),), "M")
    monkeypatch.setattr(hotkeys, "_combo_presses", combo_keys.Presses((super_p,)))
    monkeypatch.setattr(rs.state, "paste_last", None)
    pasted = []
    monkeypatch.setattr(hotkeys.dictation_worker, "submit", pasted.append)
    keys = Hotkeys(ecodes.KEY_P, None, "", None,
                   paste_last_combo=({"CTRL", "ALT"}, ecodes.KEY_P), combos=(super_p,))
    held = set()
    for code, value in ((LCTRL, 1), (LALT, 1), (ecodes.KEY_P, 1), (ecodes.KEY_P, 0),
                        (LALT, 0), (LCTRL, 0)):
        hotkeys._on_key_event(KeyEvent(code, value), keys, held, [], Cfg(), svc, 1.0)
    assert len(pasted) == 1 and "start" not in service


def test_the_helper_isnt_asked_for_a_combo_that_types_on_this_layout(monkeypatch):
    """Asked for "A:32" where Left Alt is AltGr, the helper would tell
    TuxTalk of every such character typed."""
    presses = combo_keys.Presses()
    presses.use((ALT_D,), {LALT})
    monkeypatch.setattr(hotkeys, "_combo_presses", presses)
    asked = []
    hotkeys._helper_watch([SimpleNamespace(watch=asked.extend)], D, None, None, None, None)
    assert f"A:{D}" not in asked and str(D) not in asked


def test_a_keyboard_option_set_while_tuxtalk_runs_is_read_again(monkeypatch):
    """Only a settings change read the layout again: an option making Left
    Alt AltGr, set meanwhile, left Alt+D starting dictations."""
    class NowThread:
        def __init__(self, target, daemon):
            self.target = target

        def start(self):
            self.target()
    monkeypatch.setattr(hotkeys.threading, "Thread", NowThread)
    monkeypatch.setattr(keyboard_layout, "level3_keys", lambda: frozenset({LALT}))
    monkeypatch.setattr(keyboard_layout, "active_layout", lambda: ("us", "", ""))
    watch = hotkeys._Level3Watch()
    assert watch.poll(watch.due - 1) is None            # not due yet
    assert watch.poll(watch.due) is None                # said once
    assert watch.poll(watch.due) == (frozenset({LALT}), ("us", "", ""))   # and again


def test_a_layout_change_read_while_running_tells_the_helper_again(monkeypatch):
    """The 20 s re-read changed what counted, but the helper went on being
    asked for Alt+D where Left Alt had become AltGr, and not asked again
    once it wasn't."""
    monkeypatch.setattr(hotkeys, "_combo_presses", combo_keys.Presses())
    monkeypatch.setattr(hotkeys, "_said_typing_keys", ())
    monkeypatch.setattr(hotkeys, "_claim_desktop_hotkeys",
                        lambda cfg: pytest.fail("the desktop's claims made again"))
    monkeypatch.setattr(noted_keys, "_noted", ([], frozenset()))
    monkeypatch.setattr(notices, "warn_dictation_key_types", lambda key, why: None)
    cfg = Cfg()
    cfg.hotkey = "Alt+D"
    keys = Hotkeys(D, None, "", None, None, combos=(ALT_D,))
    asked = []
    helper = SimpleNamespace(watch=lambda specs: asked.append(list(specs)))
    us = ("us", "", "")
    monkeypatch.setattr(hotkey_keys.Hotkeys, "from_settings", classmethod(lambda cls, cfg: keys))
    answers = iter([(frozenset({LALT}), us), (frozenset({LALT}), us), (frozenset(), us),
                    (frozenset(), us)])
    watch = SimpleNamespace(poll=lambda now: next(answers), built_for=None)
    for _ in range(4):
        hotkeys._recheck_layout(watch, cfg, [helper], keys, 0.0)
    assert len(asked) == 2      # once per change, not once per read
    assert f"A:{D}" not in asked[0] and f"A:{D}" in asked[1]


def test_the_layout_is_believed_after_two_reads_alike(monkeypatch):
    """One slow answer gives the system's layout instead of the desktop's,
    which switched Alt+D on and off with a notice each time."""
    class NowThread:
        def __init__(self, target, daemon):
            self.target = target

        def start(self):
            self.target()
    monkeypatch.setattr(hotkeys.threading, "Thread", NowThread)
    reads = iter([frozenset({LALT}), frozenset(), frozenset()])
    monkeypatch.setattr(keyboard_layout, "level3_keys", lambda: next(reads))
    monkeypatch.setattr(keyboard_layout, "active_layout", lambda: ("us", "", ""))
    watch = hotkeys._Level3Watch()
    watch.last = (frozenset({LALT}), ("us", "", ""))
    assert watch.poll(watch.due) == (frozenset({LALT}), ("us", "", ""))
    assert watch.poll(watch.due) is None                # a different answer, once
    assert watch.poll(watch.due) == (frozenset(), ("us", "", ""))


def test_a_layout_read_just_as_the_last_is_taken_isnt_lost(monkeypatch):
    """The reading thread's answer, set between poll taking the one before
    and clearing it, was cleared unseen."""
    import threading
    answer = (frozenset({LALT}), ("us", "", ""))
    monkeypatch.setattr(keyboard_layout, "level3_keys", lambda: answer[0])
    monkeypatch.setattr(keyboard_layout, "active_layout", lambda: answer[1])

    class Racing(hotkeys._Level3Watch):
        """A read that finishes, if it can, right after poll looks."""
        reader = None

        @property
        def found(self):
            seen = self._found
            if self.reader is None:
                self.reader = threading.Thread(target=self._read)
                self.reader.start()
                self.reader.join(0.2)
            return seen

        @found.setter
        def found(self, value):
            self._found = value
    watch = Racing()
    watch.due, watch.last = float("inf"), answer        # poll starts no read of its own
    assert watch.poll(0) is None
    watch.reader.join(5)
    assert watch.poll(0) == answer


def test_a_switched_layout_moves_a_combo_to_its_letters_new_key(monkeypatch):
    """Alt+Y kept the US Y key after switching to German, where Y is
    another key: the intended key did nothing, and the old one dictated
    and reached the app too, until a restart."""
    monkeypatch.setattr(hotkeys, "_combo_presses", combo_keys.Presses())
    monkeypatch.setattr(hotkeys, "_said_typing_keys", ())
    monkeypatch.setattr(noted_keys, "_noted", ([], frozenset()))
    us_y, de_y = ecodes.KEY_Y, ecodes.KEY_Z     # German swaps Y and Z
    made_on = {"layout": ("us", "", "")}

    def from_settings(cls, cfg):
        code = us_y if made_on["layout"][0] == "us" else de_y
        return Hotkeys(code, None, "", None, None,
                       combos=(hotkey_keys.ComboKey(code, (frozenset({LALT}),), "A"),))
    monkeypatch.setattr(hotkey_keys.Hotkeys, "from_settings", classmethod(from_settings))
    claimed = []
    monkeypatch.setattr(hotkeys, "_claim_desktop_hotkeys", claimed.append)
    monkeypatch.setattr(hotkeys, "_log_ctrl_space_clashes", lambda keys: None)
    monkeypatch.setattr(compose_key, "read_compose_keys", lambda: None)
    cfg = Cfg()
    cfg.hotkey = "Alt+Y"
    keys = from_settings(Hotkeys, cfg)
    asked = []
    helper = SimpleNamespace(watch=lambda specs: asked.append(list(specs)))
    watch = SimpleNamespace(poll=lambda now: (frozenset(), made_on["layout"]),
                            built_for=("us", "", ""))
    assert hotkeys._recheck_layout(watch, cfg, [helper], keys, 0.0).hold_key == us_y
    made_on["layout"] = ("de", "", "")
    # Not while a modifier is held: a combo may be half pressed.
    assert hotkeys._recheck_layout(watch, cfg, [helper], keys, 0.0, {LALT}) is keys
    keys = hotkeys._recheck_layout(watch, cfg, [helper], keys, 0.0)
    assert keys.hold_key == de_y
    assert any(f"A:{de_y}" in specs for specs in asked)
    # X11 grabs keys, not letters: the desktop's claims are made again.
    assert claimed == [cfg]


def test_an_error_on_one_key_event_doesnt_lose_the_release_read_with_it(
        service, svc, guarded, monkeypatch, caplog):
    """A bug in handling one event dropped the rest of that read, a hold
    key's release included: the recording ran on, every keyboard grabbed."""
    from tuxtalk.hotkeys import keyboard_devices
    keyboard = SimpleNamespace(name="keyboard", read=lambda: iter(
        [KeyEvent(ecodes.KEY_F1, 1), KeyEvent(ecodes.KEY_F1, 0)]))
    monkeypatch.setattr(keyboard_devices, "devices_with_events", lambda devices, wait: devices)
    monkeypatch.setattr(keyboard_grab, "is_own_injected_event", lambda dev, event: False)
    seen = []

    def on_key_event(event, *args):
        seen.append(event.value)
        if event.value == 1:
            raise RuntimeError("a bug in starting")
    monkeypatch.setattr(hotkeys, "_on_key_event", on_key_event)
    keys = Hotkeys(ecodes.KEY_F1, None, "", None, None)
    assert hotkeys._read_key_events([keyboard], keys, set(), Cfg(), svc, 1.0) == []
    assert seen == [1, 0] and "a bug in starting" in caplog.text
