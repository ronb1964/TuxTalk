"""Right Ctrl and Right Alt as dictation keys, and the modifiers a combo
dictation key is held with (Left Ctrl of Left Ctrl+Space, Alt of Alt+D).

All are modifiers: a key TuxTalk presses while one is down arrives as a
shortcut (Ctrl+W closes the tab), and a lone tap of Alt opens an app's menu
bar. The hotkey loop notes its keyboards and dictation keys (hotkeys/noted_keys.py),
and typing asks here before each key whether it must wait, or end a compose
a Compose dictation key began (hotkeys/compose_key.py); the text beside the cursor
is read only once they're up too (wait_until_let_go).
"""
import threading
import time

from evdev import ecodes

from tuxtalk.hotkeys import compose_key, noted_keys
from tuxtalk.desktop import focused_window
from tuxtalk.hotkeys import ctrl_kept
from tuxtalk.output import virtual_keyboard
from tuxtalk.hotkeys.hotkey_keys import MODIFIER_CODES, SHIFT_CODES, keys_down
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

# How long typing, or a read of the text beside the cursor before it, waits
# for the key to come up while the desktop can see it.
# Pressed again while the last dictation is still being typed, it starts the
# next recording, whose grab hides it within moments, and typing carries on
# under it (noted_keys.note_hidden). Longer than nearly any dictation all the
# same: a key that reads as down and unhidden for longer is stuck (a KVM
# switch, a remapper's keyboard that never sent the release). Typing then
# stops, and the dictation stays in Recent Dictations: typing on would turn
# the rest into Ctrl shortcuts wherever the desktop sees the key down too.
HELD_LIMIT_S = 30.0
# Keys found stuck: the next keys give up at once while they stay down,
# rather than each fallback (paste, then typing) waiting all over again.
# Taken under _stuck_lock together with the sample that found the keys
# down, so a release the hotkey loop reads in between isn't added back.
_stuck = set()
_stuck_lock = threading.Lock()
# Alt, Ctrl and Super: a key TuxTalk presses while one is down is a shortcut
# (Alt+Space opens KRunner). Not Shift: Shift+Space is still a space.
SHORTCUT_MODIFIERS = frozenset(MODIFIER_CODES - SHIFT_CODES)


def note_released(code) -> None:
    """The hotkey loop read *code* come up. A key typing had found stuck
    isn't any more: the next typing waits for it again rather than giving
    up at once, also when it's down again by then (a stop tap held)."""
    with _stuck_lock:
        _stuck.discard(code)


def stuck() -> bool:
    """Whether typing gave up on a key that's still down (HELD_LIMIT_S)."""
    return bool(_stuck)


def shortcut_keys_down() -> bool:
    """Whether Alt, Ctrl or Super is down on the hotkey loop's keyboards,
    one a grab hides from the desktop aside. Complete only where TuxTalk
    reads the keyboards itself: through the hotkey helper (the default) a
    modifier is known only while held with a dictation key, so Alt pressed
    on its own isn't seen (CODE_HEALTH task 46)."""
    return bool(keys_down(noted_keys.keyboards()) & (SHORTCUT_MODIFIERS - noted_keys.hidden_now()))


def shift_shown() -> bool:
    """Whether a Shift the desktop can see is down on the hotkey loop's
    keyboards: one a grab hides aside. A voice edit's Shift stays seen when
    the hotkey helper refused to hide it (a keyboard that's a mouse too, or
    one it may only read, holds it), or held on a keyboard TuxTalk never
    grabs (keyboard_grab.grab_keyboards_hiding)."""
    return bool(keys_down(noted_keys.keyboards()) & (SHIFT_CODES - noted_keys.hidden_now()))


def shortcut_keys_maybe_down(keys=SHORTCUT_MODIFIERS) -> bool:
    """As shortcut_keys_down, for *keys*, a check made with TuxTalk's
    keyboard held, right before a key: nothing it asks may wait. The hotkey
    helper's last word is used (HelperKeyboard.held_now), never asked for
    again; while the helper isn't connected the keys can't be known, and
    they may be down."""
    down = set()
    for keyboard in noted_keys.keyboards():
        if not hasattr(keyboard, "held_now"):
            down |= keys_down([keyboard])       # an ioctl: answers at once
        elif (held := keyboard.held_now()) is None:
            return True
        else:
            down |= held
    return bool(down & (keys - noted_keys.hidden_now()))


def _held(keyboards, modifiers):
    """The dictation modifiers among *modifiers* down on *keyboards* that the
    desktop can see, with the Left Ctrl TuxTalk holds for the desktop
    (ctrl_kept) until it's let go: the real one may be up a moment before."""
    kept = {ctrl_kept.CODE} if ctrl_kept.pressed() else set()
    return keys_down(keyboards) & (modifiers - noted_keys.hidden_now()) | kept


def wait_until_let_go(cancelled=lambda: False) -> None:
    """Wait while a dictation modifier the desktop can see is down, as typing
    does (wait_while_held), until *cancelled* says the dictation was
    cancelled. Kept down, it's still the user's: Left Ctrl kept after a Left
    Ctrl+Space hold makes A select all, and the dictation replaces it, so the
    text beside the cursor is read only once the key is up. A key known to
    be stuck isn't waited for, and one down for HELD_LIMIT_S is noted as
    stuck, so typing gives up on it at once instead of waiting as long again."""
    modifiers = noted_keys.modifiers()
    if not modifiers and not ctrl_kept.pressed():
        return
    keyboards = noted_keys.keyboards()
    give_up_at = time.monotonic() + HELD_LIMIT_S
    while (still := _held(keyboards, modifiers)) and not still & _stuck and not cancelled():
        if time.monotonic() >= give_up_at:
            _note_stuck(lambda: _held(keyboards, modifiers), "TuxTalk stopped waiting for it")
            return
        time.sleep(0.02)


def wait_while_held(destination=None,
                    gave_up="typing stopped; the dictation is in Recent Dictations"):
    """A check for virtual_keyboard.send to make before each key: None when
    no dictation modifier (noted_keys.note) the desktop can see is down and
    no compose one began is left to end, otherwise before_press, which
    returns what to run before the key (a wait until none is down, or
    compose_key.end_compose), None once nothing is: call it, and what it
    returns, until it returns None. send runs them with the keyboard free
    for other threads. The wait gives up after HELD_LIMIT_S and raises
    virtual_keyboard.GaveUp("key_held").
    A compose left to end may be one whose ending failed, from before the
    keys changed.

    *destination*, if given, says where the keys go (focused_window.destination: the
    focused window's class, which window it is, and whether the cursor is in
    a password field). It's asked when a wait starts and when it ends, and
    GaveUp("moved") stops the typing if the answers differ in a part both
    know (focused_window.changed): the checks made before typing began are
    out of date by then, and the user may have clicked into a password
    field meanwhile. *gave_up* says in the log what giving up stopped."""
    modifiers = noted_keys.modifiers()
    if not modifiers and compose_key.compose_press() is None and not ctrl_kept.pressed():
        return None
    keyboards = noted_keys.keyboards()

    def held():
        return _held(keyboards, modifiers)

    def wait():
        """Until no such key is down, guarding a Right Alt first; GaveUp
        when it stays down or the destination changed meanwhile. The guard
        goes before the destination is asked: that can take a moment, and
        a quick tap let go before the guard opens the menu bar."""
        still = held()
        if ecodes.KEY_RIGHTALT in still and not still & _stuck:
            _guard_if_alone(keyboards)
        where = destination() if destination else None
        give_up_at = time.monotonic() + HELD_LIMIT_S
        while still := held():
            if still & _stuck or time.monotonic() >= give_up_at:
                ctrl_kept.let_go()
                _give_up(held, gave_up)
            ctrl_kept.let_go(keyboards)     # if the real one is up already
            time.sleep(0.02)
        _stuck.clear()
        if destination and focused_window.changed(where, destination()):
            logger.info("Typing stopped: the window changed while it waited for the key")
            raise virtual_keyboard.GaveUp("moved")
        compose_key.end_compose()

    def before_press():
        if held():
            return wait
        _stuck.clear()
        return compose_key.end_compose if compose_key.compose_press() is not None else None
    return before_press


def guard_alt_tap() -> None:
    """Press Ctrl while a Right Alt dictation key, or Left Alt of a combo
    one (Alt+D), is down. To the desktop and
    apps a lone tap of Alt opens the menu bar (Firefox, LibreOffice), and what
    TuxTalk types next would go into the menu. Any key between Alt's press and
    release makes it a shortcut instead; Ctrl+Alt alone does nothing. keyd
    does the same for the same reason. Pressed at once: it goes with the key
    that typing waits for."""
    try:
        if not virtual_keyboard.send([(ecodes.KEY_LEFTCTRL, 1), (ecodes.KEY_LEFTCTRL, 0)]):
            logger.error("Couldn't press Ctrl to keep Alt from opening a menu")
    except virtual_keyboard.StoppedPartway:
        pass            # logged by send, which let go of the Ctrl


def _guard_if_alone(keyboards) -> None:
    """Typing that waits for a Right Alt dictation key presses the guard
    itself, rather than count on the hotkey loop having read the press
    first (it guards it as it reads it): typing, on the dictation worker,
    can get to the key before the loop does, and the desktop would see a
    lone Alt tap. Not with another modifier down, for right_alt_alone's
    reason."""
    if not keys_down(keyboards) & (MODIFIER_CODES - {ecodes.KEY_RIGHTALT}):
        guard_alt_tap()


def _note_stuck(held_now, what: str) -> bool:
    """Note the keys *held_now()* finds down as stuck, saying in the log
    what that stopped (*what*) the first time; False when none is down any
    more. The keys are sampled again under the lock note_released takes: one
    read coming up after an earlier sample would otherwise be marked stuck
    after it was let go."""
    with _stuck_lock:
        held = held_now()
        new = held and not held & _stuck
        _stuck.update(held)
    if new:
        names = " and ".join(sorted(noted_keys.name(code) for code in held))
        logger.warning(f"{names} has been down for {HELD_LIMIT_S:g} s, so {what}")
    return bool(held)


def _give_up(held_now, what: str) -> None:
    if _note_stuck(held_now, what):
        raise virtual_keyboard.GaveUp("key_held")


def right_alt_alone(event, dictation_keys, held_modifiers) -> bool:
    """Whether *event* is a Right Alt dictation key going down with no other
    modifier held, which guard_alt_tap keeps from opening a menu. Not
    with another modifier: the key isn't dictating then, and if Left Ctrl is
    down, the guard letting go of it could let it go there too."""
    return (event.value == 1 and event.code == ecodes.KEY_RIGHTALT
            and event.code in dictation_keys
            and not held_modifiers - {ecodes.KEY_RIGHTALT})
