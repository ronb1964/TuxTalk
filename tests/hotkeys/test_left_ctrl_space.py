"""Left Ctrl+Space as a dictation key (Discussion #28).

The service listens for Space, and counts it only while Left Ctrl is held:
plain Space is typing, wherever the keys are read. These pin what someone
holding or tapping the pair notices: it dictates, letting go of either key
ends a hold once, a double tap goes hands-free, and nothing TuxTalk types
turns into a Ctrl shortcut or gains a stray space.
"""
from types import SimpleNamespace

import pytest
from evdev import ecodes

from conftest import KeyEvent
from hotkey_helper_fakes import FakeKeyboard, ready_client
from hotkey_loop_fakes import Cfg, Grabbable, Keyboard, quick_time
from tuxtalk.desktop import atspi_helper
from tuxtalk.service import pipeline, recording
from tuxtalk.hotkeys import combo_keys, ctrl_kept, hotkeys, keyboard_grab, modifier_hotkeys
from tuxtalk.output import keyboard_layout, keyboard_output
from tuxtalk.shortcuts import (cosmic_hotkeys, ctrl_space_clashes, gnome_hotkeys, hotkey_claims,
                               x11_hotkeys)
from tuxtalk.hotkeys import compose_key, noted_keys
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.hotkeys.hotkey_helper_client import HelperKeyboard
from tuxtalk.hotkeys.hotkey_keys import Hotkeys, parse_hotkey_combo

SPACE, LCTRL, RCTRL = ecodes.KEY_SPACE, ecodes.KEY_LEFTCTRL, ecodes.KEY_RIGHTCTRL
LALT, LSHIFT = ecodes.KEY_LEFTALT, ecodes.KEY_LEFTSHIFT
F8, F9 = ecodes.KEY_F8, ecodes.KEY_F9
A_KEY = [(ecodes.KEY_A, 1), (ecodes.KEY_A, 0)]


@pytest.fixture(autouse=True)
def _no_pair_down(monkeypatch):
    """Each test starts with the pair up, as the service does."""
    monkeypatch.setattr(hotkeys, "_combo_presses", combo_keys.Presses())


@pytest.fixture(autouse=True)
def _nobody_else_uses_ctrl_space(monkeypatch):
    """Watching the pair asks who else uses Ctrl+Space: not the real desktop."""
    monkeypatch.setattr(ctrl_space_clashes, "clashes", lambda: [])


@pytest.fixture
def svc():
    return SimpleNamespace(last_activity=0.0, input_device_idx=0)


def feed(event, held, svc, hold=SPACE, toggle=F9, devices=()):
    """One key event through the hotkey loop, as _read_key_events hands it on."""
    hotkeys._on_key_event(event, Hotkeys(hold, toggle, "", None, None), held, list(devices),
                          Cfg(), svc, 1.0)


def ev(code, value, held, svc, hold=SPACE, toggle=F9):
    feed(KeyEvent(code, value), held, svc, hold, toggle)


@pytest.fixture
def hidden(service, monkeypatch):
    """The keys each grab is asked to hide from the desktop."""
    asked = []
    grab = keyboard_grab.grab_keyboards_hiding

    def grab_and_note(devices, codes):
        asked.append(set(codes))
        grab(devices, codes)
    monkeypatch.setattr(keyboard_grab, "grab_keyboards_hiding", grab_and_note)
    return asked


# --- holding and tapping the pair -------------------------------------------------

def test_holding_left_ctrl_then_space_dictates_and_letting_go_types(service, svc):
    held = set()
    ev(LCTRL, 1, held, svc)
    ev(SPACE, 1, held, svc)
    assert service == ["grab", "start"]
    ev(SPACE, 0, held, svc)
    assert service[-2:] == ["let go", "stop"]


def test_letting_go_of_left_ctrl_first_ends_the_dictation_once(service, svc):
    held = set()
    for code, value in ((LCTRL, 1), (SPACE, 1), (LCTRL, 0)):
        ev(code, value, held, svc)
    assert service.count("stop") == 1 and not rs.state.is_recording
    ev(SPACE, 0, held, svc)
    assert service.count("stop") == 1


@pytest.mark.parametrize("hold,toggle", [(SPACE, F9), (F8, SPACE)])
def test_space_alone_is_typing_and_not_activity(service, svc, hold, toggle):
    """Read below the desktop (no hotkey helper), every Space typed reaches
    the loop: it neither dictates nor keeps Power Saving awake."""
    held = set()
    for value in (1, 2, 0):
        ev(SPACE, value, held, svc, hold, toggle)
    assert service == [] and svc.last_activity == 0.0


def test_right_ctrl_space_and_space_then_ctrl_dictate_nothing(service, svc):
    held = set()
    for code, value in ((RCTRL, 1), (SPACE, 1), (SPACE, 0), (RCTRL, 0),
                        (SPACE, 1), (LCTRL, 1), (SPACE, 2), (SPACE, 0), (LCTRL, 0)):
        ev(code, value, held, svc)
    assert service == []


def test_alt_with_the_pair_is_someone_elses_shortcut(service, svc):
    held = set()
    for code, value in ((LALT, 1), (LCTRL, 1), (SPACE, 1), (SPACE, 0)):
        ev(code, value, held, svc)
    assert "start" not in service


def test_the_hold_hides_space_and_left_ctrl(service, svc, hidden):
    """Hidden, the desktop takes Ctrl to be up, so a phrase typed at a pause
    isn't a row of Ctrl shortcuts."""
    held = set()
    ev(LCTRL, 1, held, svc)
    ev(SPACE, 1, held, svc)
    assert hidden == [{SPACE, LCTRL}]


def test_shift_with_the_pair_is_a_voice_edit_when_voice_editing_is_on(service, svc, hidden,
                                                                     monkeypatch):
    monkeypatch.setattr(live, "voice_editing", True)
    held = set()
    for code in (LSHIFT, LCTRL, SPACE):
        ev(code, 1, held, svc)
    assert hidden == [{SPACE, LCTRL, LSHIFT}] and "start" in service


def test_after_a_hold_space_again_needs_left_ctrl_pressed_again(service, svc):
    """TuxTalk's own grab (the input group) told the desktop Left Ctrl went
    up, so a Space pressed again under it reaches the app as a space: it
    mustn't start a dictation as well. Left Ctrl pressed again is the pair
    again."""
    held = set()
    for code, value in ((LCTRL, 1), (SPACE, 1), (SPACE, 0), (SPACE, 1), (SPACE, 0)):
        ev(code, value, held, svc)
    assert service == ["grab", "start", "let go", "stop"]
    for code, value in ((LCTRL, 0), (LCTRL, 1), (SPACE, 1)):
        ev(code, value, held, svc)
    assert service[-2:] == ["grab", "start"]


def test_a_left_ctrl_the_grab_left_to_the_desktop_makes_the_pair_again(service, svc,
                                                                       monkeypatch):
    """Held on a keyboard that's a mouse too, which no grab takes, the
    desktop saw Left Ctrl down all along: Space again under it is the pair."""
    def grab_shows_ctrl(devices, codes):
        service.append("grab")
        noted_keys.note_hidden(set(codes) - {LCTRL})
    monkeypatch.setattr(keyboard_grab, "grab_keyboards_hiding", grab_shows_ctrl)
    held = set()
    for code, value in ((LCTRL, 1), (SPACE, 1), (SPACE, 0), (SPACE, 1)):
        ev(code, value, held, svc)
    assert service == ["grab", "start", "let go", "stop", "grab", "start"]


def test_the_toggle_starts_and_stops_and_hides_nothing(service, svc, monkeypatch):
    monkeypatch.setattr(recording, "toggle_pressed_while_recording", lambda beeps: False)
    held = set()
    for _ in range(2):
        for code, value in ((LCTRL, 1), (SPACE, 1), (SPACE, 0), (LCTRL, 0)):
            ev(code, value, held, svc, hold=F8, toggle=SPACE)
    assert "grab" not in service and service.count("start") == service.count("stop") == 1


def test_a_double_tap_with_left_ctrl_kept_down_goes_hands_free(service, svc, monkeypatch):
    asked = []
    monkeypatch.setattr(recording, "toggle_pressed_while_recording",
                        lambda beeps: asked.append(beeps) or True)
    held = set()
    for code, value in ((LCTRL, 1), (SPACE, 1), (SPACE, 0), (SPACE, 1), (SPACE, 0)):
        ev(code, value, held, svc, hold=F8, toggle=SPACE)
    assert len(asked) == 1 and "stop" not in service and rs.state.is_recording


# --- through the hotkey helper ------------------------------------------------------

def helper(tmp_path):
    """The hotkey helper's stand-in keyboard, not connected to any helper."""
    return HelperKeyboard(str(tmp_path / "none.sock"))


def said(kb, line, held, svc, **keys):
    """The helper says *line*; the loop reads what it turned into."""
    kb._handle(line.split())
    events = list(kb.queue)
    kb.queue.clear()
    for event in events:
        feed(event, held, svc, **keys)


def test_through_the_helper_left_ctrl_up_ends_the_hold(service, svc, tmp_path):
    kb, held = helper(tmp_path), set()
    said(kb, "DOWN 57 29", held, svc)
    said(kb, "UP 29", held, svc)
    assert service == ["grab", "start", "let go", "stop"]
    said(kb, "UP 57", held, svc)
    assert service == ["grab", "start", "let go", "stop"]


def test_a_space_the_helper_reports_under_the_held_left_ctrl_dictates(service, svc, tmp_path,
                                                                      monkeypatch):
    """The hotkey helper reports Space under Left Ctrl only while the
    desktop can see that Ctrl: it's the pair, whatever the hold before hid."""
    kb, held = helper(tmp_path), set()
    kb.hidden = True                            # the helper said OK to the HIDE

    def helper_hides(devices, codes):
        service.append("grab")
        noted_keys.note_hidden(codes, [kb])
    monkeypatch.setattr(keyboard_grab, "grab_keyboards_hiding", helper_hides)
    for line in ("DOWN 29 -", "DOWN 57 29", "UP 57", "DOWN 57 29"):
        said(kb, line, held, svc)
    assert service == ["grab", "start", "let go", "stop", "grab", "start"]


def test_through_the_helper_a_space_without_left_ctrl_dictates_nothing(service, svc,
                                                                       tmp_path):
    """Only a helper that knows the pair reports Space, and only under Left
    Ctrl; whatever a helper says, a Space without it is never the key."""
    kb, held = helper(tmp_path), set()
    said(kb, "DOWN 57 -", held, svc)
    said(kb, "UP 57", held, svc)
    assert service == []


def test_the_helper_is_asked_for_space_only_under_left_ctrl(tmp_path):
    """A helper older than 1.14 refuses "L:57" and reports nothing for it:
    the key waits for the update, never falling back to plain Space."""
    kb = helper(tmp_path)
    hotkeys._helper_watch([kb], SPACE, F9, None, None, None)
    assert "L:57" in kb.specs and "57" not in kb.specs


def test_too_many_shortcuts_for_the_helper_drop_the_last_not_every_key(tmp_path, monkeypatch):
    """The helper refuses a whole WATCH over its limit and then reports no
    key, F8 included: Left Ctrl+Space with the three shortcuts and the wake
    word's pause key is one too many, so the pause key is left out, and
    the user is told: only the log said so, and the key did nothing."""
    from tuxtalk.service import notices
    from tuxtalk.hotkeys.hotkey_helper import MAX_COMBOS
    told = []
    monkeypatch.setattr(notices, "warn_shortcut_left_out", lambda most: told.append(most))
    monkeypatch.setattr(hotkeys, "_left_out_told", hotkeys.FailureNotes())
    kb = helper(tmp_path)
    shortcut = ({"CTRL", "ALT"}, ecodes.KEY_H)
    hotkeys._helper_watch([kb], SPACE, F9, shortcut, ({"CTRL", "ALT"}, ecodes.KEY_V),
                          ({"CTRL", "ALT"}, ecodes.KEY_P), ({"CTRL", "ALT"}, ecodes.KEY_W))
    assert "L:57" in kb.specs and sum(":" in spec for spec in kb.specs) == MAX_COMBOS
    assert f"CA:{ecodes.KEY_W}" not in kb.specs and told == [MAX_COMBOS]
    hotkeys._helper_watch([kb], SPACE, F9, shortcut, ({"CTRL", "ALT"}, ecodes.KEY_V),
                          ({"CTRL", "ALT"}, ecodes.KEY_P), ({"CTRL", "ALT"}, ecodes.KEY_W))
    assert told == [MAX_COMBOS], "not said again on every settings reload"
    hotkeys._helper_watch([kb], SPACE, F9, shortcut, None, None)
    assert told == [MAX_COMBOS], "said only when one is left out"


# --- what typing waits for -----------------------------------------------------------

@pytest.fixture
def watched(monkeypatch):
    """hotkeys._watch for Left Ctrl+Space as the hold key, the desktop and
    the helper left out; the keyboard options are never read."""
    monkeypatch.setattr(noted_keys, "_noted", ([], frozenset()))
    monkeypatch.setattr(compose_key, "_compose_keys", frozenset())
    monkeypatch.setattr(modifier_hotkeys, "_stuck", set())
    monkeypatch.setattr(hotkeys, "_claim_desktop_hotkeys", lambda cfg: None)
    monkeypatch.setattr(hotkeys, "_helper_watch", lambda *a: None)

    def options_read():
        raise AssertionError("the keyboard options were read")
    monkeypatch.setattr(keyboard_layout, "compose_keys", options_read)

    def watch(devices, hold=SPACE, toggle=F9):
        hotkeys._watch(Cfg(), devices, Hotkeys(hold, toggle, "", None, None))
    return watch


@pytest.mark.parametrize("hold,toggle", [(SPACE, F9), (F8, SPACE)])
def test_the_watch_notes_left_ctrl_as_a_dictation_modifier(watched, hold, toggle):
    watched([Keyboard(lambda look: False, code=LCTRL)], hold, toggle)
    assert noted_keys._noted[1] == {LCTRL}


def test_typing_waits_for_a_left_ctrl_the_desktop_sees(keyboard, watched, monkeypatch):
    """After a toggle's stop tap, Left Ctrl is often still down: what's typed
    then would be Ctrl shortcuts (Ctrl+W closes the tab)."""
    monkeypatch.setattr(modifier_hotkeys, "time", quick_time())
    written_at_look = {}

    def pressed(look):
        written_at_look[look] = len(keyboard.events)
        return look <= 3

    watched([Keyboard(pressed, code=LCTRL)], hold=F8, toggle=SPACE)
    assert keyboard_output.send_keys(A_KEY, what="a")
    assert written_at_look[3] == 0 and keyboard.typed_keys() == [ecodes.KEY_A]


def test_a_left_ctrl_pressed_mid_text_holds_typing_until_it_is_let_go(keyboard, watched,
                                                                      monkeypatch):
    """Pressed to start the next dictation while the last is still typed."""
    monkeypatch.setattr(modifier_hotkeys, "time", quick_time())
    written_at_look = {}
    sent_while_down = []

    def pressed(look):
        written_at_look[look] = len(keyboard.events)
        down = 3 <= look <= 6
        if down:
            sent_while_down.append(len(keyboard.events))
        return down

    watched([Keyboard(pressed, code=LCTRL)])
    assert keyboard_output.send_keys(A_KEY * 4, what="aaaa")
    assert written_at_look[3] == written_at_look[6]
    assert len(set(sent_while_down)) == 1
    assert keyboard.typed_keys() == [ecodes.KEY_A] * 4


def test_through_the_helper_a_left_ctrl_pressed_mid_text_holds_typing(tmp_path, watched):
    kb = helper(tmp_path)
    watched([kb])
    kb._handle(["DOWN", "29", "-"])
    assert modifier_hotkeys.wait_while_held()() is not None
    kb._handle(["UP", "29"])
    assert modifier_hotkeys.wait_while_held()() is None


def test_typing_waits_while_a_second_keyboard_still_holds_left_ctrl(setup, tmp_path, watched):
    """Left Ctrl held on two keyboards and let go on one: the desktop still
    sees Ctrl, so what TuxTalk types would be Ctrl shortcuts until the other
    lets go too. The real helper's report, read by TuxTalk's client."""
    hotkey_helper, first, connect, say, heard, _seat = setup
    first.group = "real"
    second = FakeKeyboard("/dev/input/event-second")
    second.group = "real"
    hotkey_helper.keyboards[second.path] = second
    sock = ready_client(connect, say, heard, "L:57")
    kb = helper(tmp_path)
    watched([kb])
    for keyboard, value in ((first, 1), (second, 1), (first, 0)):
        keyboard.press(LCTRL, value)
        for line in heard(sock):
            kb._handle(line.split())
    assert modifier_hotkeys.wait_while_held()() is not None
    second.press(LCTRL, 0)
    for line in heard(sock):
        kb._handle(line.split())
    assert modifier_hotkeys.wait_while_held()() is None


def test_the_text_beside_the_cursor_is_read_once_left_ctrl_is_up(keyboard, watched,
                                                                  monkeypatch):
    """Left Ctrl kept down after the hold, and A tapped: Ctrl+A selects the
    old text, which the dictation replaces. Read before Ctrl came up, the
    text would be "old" before the cursor, and the dictation would be typed
    as its continuation, " this is a test", instead of "This is a test"."""
    monkeypatch.setattr(modifier_hotkeys, "time", keyboard.clock)
    screen = {"around": ("old", "")}

    def pressed(look):
        if look == 2:
            screen["around"] = ("", "")     # Ctrl+A selected "old"
        return look <= 3

    monkeypatch.setattr(atspi_helper, "text_around_cursor",
                        lambda chars, focused_app: screen["around"])
    watched([Keyboard(pressed, code=LCTRL)])
    assert keyboard_output.text_around_cursor() == ("", "")


def test_a_left_ctrl_stuck_down_costs_the_dictation_one_wait_not_two(keyboard, watched,
                                                                     monkeypatch):
    """A key that never reads as up (a KVM switch, a lost release): the read
    waits HELD_LIMIT_S, and typing, told the key is stuck, gives up at once
    rather than waiting as long again."""
    monkeypatch.setattr(modifier_hotkeys, "time", keyboard.clock)
    monkeypatch.setattr(atspi_helper, "text_around_cursor",
                        lambda chars, focused_app: ("old", ""))
    watched([Keyboard(lambda look: True, code=LCTRL)])
    assert keyboard_output.text_around_cursor() == ("old", "")
    assert keyboard_output.send_keys(A_KEY, what="a") is False
    assert keyboard.events == []
    assert modifier_hotkeys.HELD_LIMIT_S <= keyboard.clock.now < modifier_hotkeys.HELD_LIMIT_S + 1


def test_a_key_already_found_stuck_isnt_waited_for_again(keyboard, watched, monkeypatch):
    monkeypatch.setattr(modifier_hotkeys, "time", keyboard.clock)
    monkeypatch.setattr(atspi_helper, "text_around_cursor",
                        lambda chars, focused_app: ("old", ""))
    watched([Keyboard(lambda look: True, code=LCTRL)])
    modifier_hotkeys._stuck.add(LCTRL)
    assert keyboard_output.text_around_cursor() == ("old", "")
    assert keyboard.clock.now == 0


def test_esc_with_left_ctrl_still_down_ends_the_wait_at_once(keyboard, watched, monkeypatch):
    """The dictation is cancelled while Ctrl stays down: the next one isn't
    kept waiting behind it until Ctrl comes up, and nothing is read."""
    monkeypatch.setattr(modifier_hotkeys, "time", keyboard.clock)
    reads = []
    monkeypatch.setattr(atspi_helper, "text_around_cursor",
                        lambda chars, focused_app: reads.append(1) or ("old", ""))
    watched([Keyboard(lambda look: True, code=LCTRL)])
    assert keyboard_output.text_around_cursor(cancelled=lambda: keyboard.clock.now >= 0.5) is None
    assert reads == [] and keyboard.clock.now < 1


@pytest.fixture
def holding_the_pair(keyboard, watched, monkeypatch):
    """Left Ctrl+Space held through the real key handler and grab, on one
    keyboard that reads Left Ctrl as down; recording itself is left out."""
    monkeypatch.setattr(hotkeys, "_hotkey_test_active", lambda: False)
    monkeypatch.setattr(keyboard_grab, "grabbed_devices", [])
    monkeypatch.setattr(noted_keys, "_hidden", (frozenset(), ()))
    monkeypatch.setattr(modifier_hotkeys, "time", keyboard.clock)
    monkeypatch.setattr(recording, "start_recording",
                        lambda *a, **k: setattr(rs.state, "is_recording", True) or rs.state.current)
    monkeypatch.setattr(pipeline, "stop_recording",
                        lambda *a, **k: setattr(rs.state, "is_recording", False))
    board = Grabbable(lambda look: True, code=LCTRL)
    watched([board])
    svc, held = SimpleNamespace(last_activity=0.0, input_device_idx=0), set()
    for code in (LCTRL, SPACE):
        feed(KeyEvent(code, 1), held, svc, devices=[board])
    assert rs.state.is_recording
    yield lambda code, value: feed(KeyEvent(code, value), held, svc, devices=[board])
    keyboard_grab.release_all()
    rs.state.is_recording = False


def test_typing_goes_on_under_a_hidden_left_ctrl(keyboard, holding_the_pair):
    """Type at pause types each phrase while the pair is still held."""
    assert keyboard_output.send_keys(A_KEY, what="a")
    assert keyboard.typed_keys() == [ecodes.KEY_A] and keyboard.clock.now < 1


def test_after_the_hold_typing_waits_for_a_left_ctrl_still_held(keyboard, holding_the_pair):
    """Space let go first: the desktop is given its Ctrl back, and the
    dictation is typed once Left Ctrl is up too (here it never is, and
    typing gives up, letting go of the Ctrl it pressed)."""
    holding_the_pair(SPACE, 0)
    assert not rs.state.is_recording
    assert keyboard.events == [(LCTRL, 1)]
    assert keyboard_output.send_keys(A_KEY, what="a") is False
    assert keyboard.events == [(LCTRL, 1), (LCTRL, 0)]


def test_the_ctrl_pressed_again_is_let_go_with_the_real_one(keyboard, holding_the_pair):
    holding_the_pair(SPACE, 0)
    noted_keys._noted[0][0].pressed = lambda look: False
    holding_the_pair(LCTRL, 0)
    assert keyboard.events == [(LCTRL, 1), (LCTRL, 0)]
    assert keyboard_output.send_keys(A_KEY, what="a")
    assert keyboard.events[2:] == A_KEY


def test_a_left_ctrl_let_go_before_the_hold_ends_isnt_pressed_again(keyboard,
                                                                     holding_the_pair):
    noted_keys._noted[0][0].pressed = lambda look: False
    holding_the_pair(LCTRL, 0)          # ends the dictation, as Space's release would
    holding_the_pair(SPACE, 0)
    assert keyboard.events == []


def test_typing_lets_go_of_the_ctrl_once_the_real_one_is_up(keyboard, holding_the_pair):
    """The real Left Ctrl came up and the hotkey loop hasn't read it yet:
    typing finds it up and gives the desktop's back first, then types."""
    holding_the_pair(SPACE, 0)
    noted_keys._noted[0][0].pressed = lambda look: False
    assert keyboard_output.send_keys(A_KEY, what="a")
    assert keyboard.events == [(LCTRL, 1), (LCTRL, 0), *A_KEY]


def test_no_typed_key_follows_the_ctrl_pressed_again_until_it_is_let_go(keyboard,
                                                                        holding_the_pair,
                                                                        monkeypatch):
    """The hold ends while a phrase is still being typed under it: the Ctrl
    given back to the desktop goes between two keys, and the next key waits
    until it's let go, or a "w" there would be Ctrl+W."""
    import threading
    import time as real_time
    monkeypatch.setattr(modifier_hotkeys, "time", real_time)
    board = noted_keys._noted[0][0]
    board.pressed = lambda look: (LCTRL, 1) not in keyboard.events
    ending, write = [], keyboard.write

    def write_ending_the_hold(*event):
        write(*event)
        if len(keyboard.events) == 4 and not ending:
            ending.append(threading.Thread(target=holding_the_pair, args=(SPACE, 0)))
            ending[0].start()
            real_time.sleep(0.1)        # it's let go of the grab and waits for the keyboard
    monkeypatch.setattr(keyboard, "write", write_ending_the_hold)
    assert keyboard_output.send_keys(A_KEY * 5, what="a")
    ending[0].join(5)
    at = keyboard.events.index((LCTRL, 1))
    assert keyboard.events[at + 1] == (LCTRL, 0)
    assert [e for e in keyboard.events if e[0] != LCTRL] == A_KEY * 5


def test_typing_reads_the_ctrl_as_held_from_before_its_press_to_after_its_release(
        keyboard, holding_the_pair, monkeypatch):
    """A key typed by another thread in between would be a Ctrl shortcut."""
    read_as_held, write = [], keyboard.write

    def write_noting(_type, code, value):
        if code == LCTRL:
            read_as_held.append((value, ctrl_kept.pressed()))
        write(_type, code, value)
    monkeypatch.setattr(keyboard, "write", write_noting)
    holding_the_pair(SPACE, 0)
    noted_keys._noted[0][0].pressed = lambda look: False
    holding_the_pair(LCTRL, 0)
    assert read_as_held == [(1, True), (0, True)] and not ctrl_kept.pressed()


def test_a_left_ctrl_let_go_while_the_keyboard_was_busy_isnt_pressed_again(keyboard):
    """The real Ctrl came up while TuxTalk was typing: a lone Ctrl tap after
    the typing would do nothing anyone asked for."""
    class LetGoOnTheSecondLook:
        looks = 0

        def active_keys(self):
            self.looks += 1
            return [LCTRL] if self.looks == 1 else []
    ctrl_kept.press_if_held([LetGoOnTheSecondLook()])
    assert keyboard.events == [] and not ctrl_kept.pressed()


def test_a_ctrl_whose_release_was_lost_is_let_go_after_the_limit(keyboard, holding_the_pair,
                                                                 monkeypatch):
    """A release the kernel dropped never comes: every key the user types
    would be a Ctrl shortcut until then."""
    monkeypatch.setattr(ctrl_kept, "time", keyboard.clock)
    holding_the_pair(SPACE, 0)
    keyboard.clock.sleep(ctrl_kept.HOLD_LIMIT_S - 1)
    ctrl_kept.let_go_if_held_too_long()
    assert keyboard.events == [(LCTRL, 1)]
    keyboard.clock.sleep(1)
    ctrl_kept.let_go_if_held_too_long()
    assert keyboard.events == [(LCTRL, 1), (LCTRL, 0)] and not ctrl_kept.pressed()


def test_scroll_waits_for_the_ctrl_given_back(keyboard, holding_the_pair):
    """Under Ctrl a wheel turn zooms the page instead of scrolling it."""
    holding_the_pair(SPACE, 0)
    noted_keys._noted[0][0].pressed = lambda look: False
    assert keyboard_output.send_scroll(-3)
    assert keyboard.events == [(LCTRL, 1), (LCTRL, 0)] and keyboard.wheel == [-1, -1, -1]


def test_scroll_never_turns_under_a_ctrl_that_stays_down(keyboard, holding_the_pair):
    holding_the_pair(SPACE, 0)
    assert keyboard_output.send_scroll(-3) is False
    assert keyboard.wheel == []


def test_space_again_under_the_ctrl_pressed_again_is_the_pair(keyboard, holding_the_pair):
    """The desktop sees Ctrl+Space then, which it holds back for TuxTalk;
    the new hold hides that Ctrl again, and gives it back after."""
    holding_the_pair(SPACE, 0)
    holding_the_pair(SPACE, 1)
    assert rs.state.is_recording
    assert keyboard.events == [(LCTRL, 1), (LCTRL, 0)]
    holding_the_pair(SPACE, 0)
    assert keyboard.events[-1] == (LCTRL, 1) and not rs.state.is_recording


def test_the_ctrl_pressed_again_is_let_go_when_its_keyboard_goes_away(keyboard,
                                                                      holding_the_pair):
    holding_the_pair(SPACE, 0)
    hotkeys._forget_lost_presses([], Hotkeys(SPACE, F9, "", None, None))
    assert keyboard.events == [(LCTRL, 1), (LCTRL, 0)]


def test_a_stuck_left_ctrl_let_go_and_pressed_again_is_waited_for(keyboard, holding_the_pair):
    """Once the loop reads its release it isn't stuck: the next typing waits
    for it again rather than giving up at once."""
    holding_the_pair(SPACE, 0)
    keyboard_output.send_keys(A_KEY, what="a")          # gives up: Ctrl stuck down
    board = noted_keys._noted[0][0]
    holding_the_pair(LCTRL, 0)
    looked = board.looks
    board.pressed = lambda look: look <= looked + 3      # down again, for a moment
    assert keyboard_output.send_keys(A_KEY, what="a")
    assert keyboard.typed_keys() == [LCTRL, ecodes.KEY_A]       # LCTRL: given back


def test_a_space_after_the_pair_was_lost_is_typing(service, svc):
    """The keyboard holding the pair went away (or the keys changed): the
    loop forgets the press, and a Space typed after it isn't its release."""
    held = set()
    ev(LCTRL, 1, held, svc)
    ev(SPACE, 1, held, svc)
    held.clear()                        # as the loop does for a keyboard gone
    hotkeys._forget_lost_presses([], Hotkeys(SPACE, F9, "", None, None))
    svc.last_activity = 0.0
    for value in (2, 0):
        ev(SPACE, value, held, svc)
    assert svc.last_activity == 0.0


def test_left_ctrl_space_is_claimed_as_ctrl_space_on_every_desktop():
    assert hotkey_claims.qt_key_sequence("Left Ctrl+Space") == "Ctrl+Space"
    assert hotkey_claims.qt_key_sequence("Shift+Left Ctrl+Space") == "Shift+Ctrl+Space"
    assert hotkey_claims.qt_key_code("Ctrl+Space") == 0x04000000 | 0x20
    assert gnome_hotkeys.accelerator("Ctrl+Space") == "<Control>space"
    assert gnome_hotkeys.accelerator("Shift+Ctrl+Space") == "<Shift><Control>space"
    assert cosmic_hotkeys.binding("Ctrl+Space") == (("Ctrl",), "space")
    assert x11_hotkeys.x_grab("Ctrl+Space") == (ecodes.KEY_SPACE + 8, 4)


@pytest.mark.parametrize("name", ["Space", "Alt+Space", "Super+Space", "Right Ctrl+Space",
                                  "Left Ctrl+A", "Left Ctrl"])
def test_space_is_claimed_only_with_ctrl(name):
    assert hotkey_claims.qt_key_sequence(name) is None


def test_voice_editing_claims_shift_with_the_pair():
    cfg = SimpleNamespace(hotkey="Left Ctrl+Space", toggle_hotkey="F9",
                          voice_commands_hotkey="", paste_last_hotkey="", voice_editing=True)
    keys = [key for _role, _what, key in hotkey_claims.keys_to_claim(cfg)]
    assert keys == ["Ctrl+Space", "F9", "Shift+Ctrl+Space", "Shift+F9"]


@pytest.mark.parametrize("which", ["voice_cmds", "paste_last"])
def test_a_shortcut_leaves_no_left_ctrl_held_after_it(keyboard, monkeypatch, which):
    """The Voice Commands and Paste Last Dictation shortcuts grab the
    keyboards for a moment. With Left Ctrl still down when they let go,
    TuxTalk pressed it again for the desktop and nothing let go of it: Ctrl
    stayed held for every key typed until ctrl_kept.HOLD_LIMIT_S
    (discussion #52)."""
    combo = parse_hotkey_combo("Ctrl+Alt+V")
    keys = Hotkeys(F8, F9, "Ctrl+Alt+V", combo if which == "voice_cmds" else None,
                   combo if which == "paste_last" else None)
    shown = []
    monkeypatch.setattr(keyboard_grab, "grabbed_devices", [])
    monkeypatch.setattr(noted_keys, "_hidden", (frozenset(), ()))
    monkeypatch.setattr(hotkeys.tray_link, "show_voice_commands", lambda: shown.append(True))
    monkeypatch.setattr(rs.state, "paste_last", None, raising=False)
    board = Grabbable(lambda look: True, code=LCTRL)
    svc, held = SimpleNamespace(last_activity=0.0, input_device_idx=0), set()
    for code in (LCTRL, LALT, ecodes.KEY_V):
        hotkeys._on_key_event(KeyEvent(code, 1), keys, held, [board], Cfg(), svc, 1.0)
    assert bool(shown) if which == "voice_cmds" else rs.state.paste_last is not None
    assert keyboard.events == [] and not ctrl_kept.pressed()


def test_the_ctrl_pressed_again_is_let_go_after_the_keys_changed(keyboard, holding_the_pair):
    """The dictation keys changed in Preferences while Left Ctrl was still
    held after a Left Ctrl+Space hold: its release isn't a dictation key's
    any more, and the Ctrl TuxTalk pressed again must still go with it."""
    holding_the_pair(SPACE, 0)
    board = noted_keys._noted[0][0]
    board.pressed = lambda look: False
    feed(KeyEvent(LCTRL, 0), set(), SimpleNamespace(last_activity=0.0, input_device_idx=0),
         hold=F8, toggle=F9, devices=[board])
    assert keyboard.events == [(LCTRL, 1), (LCTRL, 0)] and not ctrl_kept.pressed()
