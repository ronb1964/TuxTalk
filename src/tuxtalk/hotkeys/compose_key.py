"""The Compose key among the dictation keys. Where the keyboard options make
Right Ctrl or Right Alt the Compose key (Pop!_OS's Right Ctrl), its press
reaches the focused app before TuxTalk can hide it and begins a compose
there, which would swallow the next keys typed. The hotkey loop notes the
press (note_compose_key), and Compose is pressed once more to end it
before the first key typed, or once the key is let go (end_compose, which
modifier_hotkeys.wait_while_held asks for).
"""
import itertools
import threading
import time
from dataclasses import dataclass, field

from evdev import ecodes

from tuxtalk.desktop import focused_window
from tuxtalk.hotkeys import noted_keys
from tuxtalk.output import keyboard_layout, virtual_keyboard
from tuxtalk.hotkeys.hotkey_keys import SHIFT_CODES
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

# Right Ctrl or Right Alt when the keyboard options make it Compose, as
# (code, with Shift) pairs (keyboard_layout.compose_keys), read when the
# hotkey loop starts watching and after each dictation (read_compose_keys),
# not on each press: the desktop can take a moment to answer.
_compose_keys = frozenset()
# The press of a Compose dictation key that began a compose in the focused
# app TuxTalk hasn't ended yet (note_compose_key), or None; set on the
# hotkey loop, ended there or by typing. Cleared only once the press that
# ends it has gone, under _compose_lock, so typing that finds it set waits
# for that. Lock order: _compose_lock, then the hotkey helper's
# (HelperKeyboard, waiting for its answer) or virtual_keyboard's.
_compose = None
_compose_lock = threading.Lock()
_compose_numbers = itertools.count(1)
# How long ending a compose waits for the hotkey helper's answer to hiding
# its press, when that hasn't come in yet: it takes milliseconds.
_ANSWER_WAIT_S = 0.25
# How long ending a compose waits for the look at the focused window taken
# at the press, and for each question to the tray in the one taken then
# (_moved): it can run on the hotkey loop with every keyboard grabbed. The
# tray answers from a cache in a millisecond; focused_window.TRAY_TIMEOUT_S
# is for questions that can wait.
_LOOK_WAIT_S = 0.15
# How long the desktop gets to see a key it wasn't hidden from go up before
# Compose is pressed again: a compositor drops a press of a key it holds
# down, and reads a key event within a frame (16 ms at 60 Hz).
_SETTLE_S = 0.05
# The dictation keys the keyboard options can make Compose.
_MAY_BE_COMPOSE = frozenset({ecodes.KEY_RIGHTCTRL, ecodes.KEY_RIGHTALT})


@dataclass(eq=False)
class _ComposePress:
    """One press of a Compose dictation key. *number* counts presses from
    the start, so an answer about an earlier one confirms nothing here.

    *hidden*: hiding the press is known to have worked (note_compose_hidden).
    Only then does the desktop take the key to be up, so a second press
    isn't dropped, and the key didn't come through a key remapper, whose
    keyboard is never held (kanata takes TuxTalk's keyboard too unless told
    not to, and would hand Compose pressed again back as the dictation key:
    a recording that ends its own compose again, without end). A press left
    to the desktop (the hotkey test, a tap that only holds a send, the
    user's own shortcut, a tap already up when it was read) isn't.

    *shown*: the hotkey helper refused to hide it for a reason it gives
    only for a press on no remapper's keyboard (note_compose_shown): the
    desktop saw it as it was, so once it's up there, Compose pressed again
    ends the compose as for a hidden one.

    *where*: the focused window soon after the press (_look_later), None
    until *looked* is set, or when the look failed. *tries*: left for the
    press that ends the compose, when sending it fails."""
    number: int
    code: int
    shift: bool
    hidden: bool = False
    shown: bool = False
    where: tuple | None = None
    looked: threading.Event = field(default_factory=threading.Event)
    tries: int = 2


def compose_press():
    """The number of the press whose compose isn't ended yet, or None, for
    an answer about hiding it (note_compose_hidden) to name."""
    press = _compose
    return None if press is None else press.number


def note_compose_hidden(codes, number) -> None:
    """Hiding press *number* (compose_press) of *codes* worked: a grab
    TuxTalk holds caught them still down on a keyboard it grabbed (never a
    remapper's), or the hotkey helper said OK to hiding them. That press's
    compose is TuxTalk's to end (end_compose). Without the lock: set on the
    press itself, so a late answer can't reach another, and the helper's
    answer can come in on a thread holding virtual_keyboard's lock."""
    press = _compose
    if press is not None and press.number == number and press.code in codes:
        press.hidden = True


def note_compose_shown(codes, number) -> None:
    """The hotkey helper refused to hide press *number* (compose_press) of
    *codes*, which it does only after finding the press on no remapper's
    keyboard (a keyboard that's a mouse too held a modifier with it): that
    press's compose is TuxTalk's to end too, once the key is up. Without
    the lock, as note_compose_hidden."""
    press = _compose
    if press is not None and press.number == number and press.code in codes:
        press.shown = True


def read_compose_keys() -> None:
    """Read which keys the keyboard options make Compose, for
    note_compose_key: when the hotkey loop starts watching, and after each
    dictation, so options changed meanwhile count from the next press
    rather than the next start. Only when a dictation key is Right Ctrl or
    Right Alt: the desktop can take a moment to answer, and Left Ctrl (held
    with Space) is never asked about."""
    dictation_keys = noted_keys.modifiers() & _MAY_BE_COMPOSE
    note_compose_keys(keyboard_layout.compose_keys() if dictation_keys else ())


def note_compose_keys(bindings) -> None:
    """Remember which of the Right Ctrl and Right Alt dictation keys the
    keyboard options make Compose, as (code, with Shift) pairs
    (keyboard_layout.compose_keys), for note_compose_key. Another key a
    desktop holds back from apps (Scroll Lock) begins no compose, and one
    that isn't dictating is left to the desktop."""
    global _compose_keys
    dictation_keys = noted_keys.modifiers() & _MAY_BE_COMPOSE
    keys = frozenset(b for b in bindings if b[0] in dictation_keys)
    if keys != _compose_keys:
        names = sorted(("Shift+" if shift else "") + noted_keys.name(code)
                       for code, shift in keys)
        logger.info(f"Compose among the dictation keys: {', '.join(names) or 'none'}")
    _compose_keys = keys


def note_compose_key(event, dictation_keys, held_modifiers=frozenset()) -> None:
    """Where the keyboard options make a Right Ctrl or Right Alt dictation
    key the Compose key (Pop!_OS makes Right Ctrl one), alone or with the
    Shift in *held_modifiers*, its press reaches the focused app before
    TuxTalk can hide it and begins a compose there, which swallows the next
    keys sent: a paste's Ctrl+V, or the first letters typed. Compose pressed
    once more ends it, and is swallowed with it: no compose begins with
    two. That press goes when the key is let go, or before the first key
    typed while it's held (end_compose), once the desktop has been told
    it's up: a compositor drops a second press of a key it holds down. One
    per press: a toggle's start and stop taps each end their own. Called
    before the press is hidden or acted on, so the compose is known before
    anything is typed."""
    global _compose
    press = _compose
    if event.value == 0 and press is not None and event.code == press.code:
        end_compose()       # also once it's no longer a dictation key
    elif event.value == 1 and event.code in dictation_keys:
        shift = bool(held_modifiers & SHIFT_CODES)
        if (event.code, shift) in _compose_keys:
            press = _ComposePress(next(_compose_numbers), event.code, shift)
            with _compose_lock:
                _compose = press
            _look_later(press)


def _await_answer(press) -> None:
    """Give the hotkey helper a moment to answer whether it hid *press*,
    when the key is found up first: by the hotkey loop reading its release,
    or by typing under it (Type at pause). The press was hidden all the
    same, and its compose would be left begun (HelperKeyboard.await_hide)."""
    for keyboard in noted_keys.keyboards():
        await_hide = getattr(keyboard, "await_hide", None)
        if await_hide is not None:
            await_hide(press.number, _ANSWER_WAIT_S)


def _look_later(press) -> None:
    """Note which window has the focus for *press* (_moved), off the hotkey
    loop: the tray can take a moment to answer, and the key isn't hidden
    yet."""
    threading.Thread(target=_look, args=(press,), name="compose-look", daemon=True).start()


def _look(press) -> None:
    try:
        press.where = focused_window.look()
    finally:
        press.looked.set()


def _moved(press) -> bool:
    """Whether another window is known to have the focus since *press*
    (held in one window, let go in another after a click): Compose pressed
    again there would begin a compose in it. The one the press began stays
    in the first window, out of reach.

    The look at the press may not have come back yet: it's waited for. It
    starts on its own thread as the key goes down and names the window the
    tray knows when it answers, so a click in its first few milliseconds
    would be missed. A look that doesn't come back in _LOOK_WAIT_S leaves
    the window unknown, which isn't another window, as for typing
    (focused_window.changed): treating it as one would cost the first keys
    of every dictation while the tray is busy, a far more common case than
    a click into another window meanwhile (CODE_HEALTH row 76)."""
    if not press.looked.wait(_LOOK_WAIT_S) or press.where is None:
        logger.info("Compose pressed again without knowing which window the dictation "
                    "key went down in")
        return False
    if not focused_window.changed(press.where, focused_window.look(_LOOK_WAIT_S)):
        return False
    logger.info("Compose not pressed again: another window has the focus since the "
                "dictation key went down")
    return True


def end_compose() -> None:
    """Press the Compose key once more if a press of the dictation key began
    a compose that nothing has ended yet (note_compose_key). Typing that
    finds the compose begun waits here until it's ended.

    Only for a press whose hiding is known to have worked, or was refused
    on no remapper's keyboard (_ComposePress says why), in the window it
    went to. The hotkey helper's answer may still be on its way when the
    key is found up (_await_answer), whether by the hotkey loop or by
    typing. A key no longer hidden (a toggle's stop tap lets go of the grab
    as it's pressed, and a refused one never was) gets a moment to be seen
    going up first. A press that didn't go out is tried once more, before
    the next key typed."""
    global _compose
    with _compose_lock:
        press = _compose
        if press is None:
            return
        if not (press.hidden or press.shown):
            _await_answer(press)
        if not (press.hidden or press.shown) or _moved(press):
            _compose = None
            return
        if press.code not in noted_keys.hidden_now():
            time.sleep(_SETTLE_S)
        press.tries -= 1
        # Shift too for a key that is Compose only with it: the desktop was
        # told Shift went up with the press.
        shift = [(ecodes.KEY_LEFTSHIFT, 1)] if press.shift else []
        try:
            if not virtual_keyboard.send(shift + [(press.code, 1), (press.code, 0)]
                                         + [(k, 0) for k, _ in shift]):
                logger.error("Couldn't press Compose again to end the compose the dictation "
                             "key began; the first keys typed may be lost")
                if press.tries > 0:
                    return
        except virtual_keyboard.StoppedPartway:
            # Not tried again: had it gone out, another would begin a compose.
            logger.warning("Compose pressed again went out only partly; the first keys "
                           "typed may be lost")
        _compose = None
