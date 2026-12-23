"""Exclusive grabs on the keyboards while the dictation service records.

While recording, the service holds an exclusive grab on the keyboard so the
hotkey doesn't leak through to whatever app has the focus. A grab taken and
never released leaves the keyboard dead system-wide until TuxTalk exits, so
the grabbed devices are kept here (grabbed_devices) rather than threaded
through return values: every way a recording ends (a normal stop, cancel,
the toggle key, Esc, or an exception) can release them with one call.

Keeping the desktop's key state honest across a grab: the desktop (libinput,
in KWin or GNOME Shell) sees a hotkey go down before the grab, but the grab
hides it going up. libinput counts presses minus releases per key, so the
key stays "held" for the rest of the session and each dictation adds
another. Most apps never notice; anything that asks which keys are held (VM
viewers, remote desktop, games) sees F8 stuck and auto-repeats it
(freedesktop bug 101796). So before grabbing, the release the desktop is
owed is sent through the same keyboard, and after grabbing the press is
sent back, which only TuxTalk sees, so the real release still arrives when
the key comes up. The service's own read loop hears both injected events
and skips them (is_own_injected_event), or the injected release would end
the recording it just started.

Every other modifier down on a keyboard being grabbed is balanced the same
way: one pressed after the hotkey but before the grab (Right Shift just
after a Right Ctrl dictation key, for a voice edit) and let go while grabbed
left the desktop holding Shift until it was pressed again, and the
dictation came out in capitals (Discussion #68).

Everything here runs on the input thread.
"""
import contextlib
import time

from evdev import InputDevice, ecodes

from tuxtalk.hotkeys import compose_key, noted_keys
from tuxtalk.hotkeys import ctrl_kept, keyboard_devices
from tuxtalk.service import recording_state as rs
from tuxtalk.hotkeys.hotkey_keys import MODIFIER_CODES, keys_down
from tuxtalk.logger import is_quiet, setup_logger

logger = setup_logger(__name__)

# Devices we currently hold an exclusive grab on.
grabbed_devices = []

_INJECTED_TTL_S = 2.0
# An event's kernel time is in whole microseconds; time.time() isn't.
_STAMP_SLACK_S = 2e-6

_injected_pending: list = []   # [(device path, code, value, sent at, expiry time)]

# Why each keyboard last refused a grab, by its path (grab_all_devices).
_refused: dict = {}

# Those of grabbed_devices taken inside logger.quietly() (a key remapper's
# repeats, hotkeys._pressed_again), whose release, outside it, isn't logged either.
_quiet_grabs: list = []


def inject_key(dev, code: int, value: int) -> bool:
    """Send a key event through *dev* and remember to skip it when it comes back."""
    sent = time.time()      # before the write: the kernel stamps the event after it
    try:
        dev.write(ecodes.EV_KEY, code, value)
        dev.write(ecodes.EV_SYN, ecodes.SYN_REPORT, 0)
    except Exception as e:
        logger.warning(f"Could not inject key {code}={value} on {getattr(dev, 'name', dev)}: {e}")
        return False
    _injected_pending.append((getattr(dev, "path", None), code, value, sent,
                              sent + _INJECTED_TTL_S))
    return True


def is_own_injected_event(dev, event) -> bool:
    """True (once) if *event* is one we injected. Stale entries expire, so a
    lost injection can never swallow a real key event later.

    One the kernel stamped before we sent ours is real, whatever it looks
    like: the key came up between grab_keyboards_hiding's look at the keys
    and its release, and the kernel dropped our copy as saying nothing new.
    Taken for ours, that release was lost and the recording never ended;
    the "down again" we sent after it is then undone (_undo_down_again)."""
    now = time.time()
    _injected_pending[:] = [p for p in _injected_pending if p[4] > now]
    path = getattr(dev, "path", None)
    stamp = event.timestamp() if hasattr(event, "timestamp") else None
    for i, (p, code, value, sent, _) in enumerate(_injected_pending):
        if p == path and code == event.code and value == event.value:
            del _injected_pending[i]
            if stamp is not None and stamp < sent - _STAMP_SLACK_S:
                if value == 0:
                    _undo_down_again(dev, code)
                return False
            return True
    return False


def _undo_down_again(dev, code) -> None:
    """*code* came up on *dev* just before our release, which the kernel
    dropped. Our "down again" that followed it left the key down in the
    kernel, which would drop the next real press too: put it up there
    again, behind it. The keyboard is still held, so only we see that."""
    path = getattr(dev, "path", None)
    if any(p[:3] == (path, code, 1) for p in _injected_pending):
        inject_key(dev, code, 0)


def grab_keyboards_hiding(devices, codes) -> None:
    """Grab the keyboards without leaving the desktop believing *codes* are held,
    or any other modifier (see the top).

    Only keys the kernel still reports as down are balanced: if one was already
    released (a very fast tap), the desktop saw that release and nothing is owed.
    A keyboard that's a mouse too is left alone (keyboard_devices.is_keyboard_and_mouse),
    so with kanata running, or on a Logitech one, the hotkey still reaches the
    focused app.
    """
    keyboards, held, shown = _let_up_for_desktop(devices, set(codes) | MODIFIER_CODES)
    hid = {code for _dev, code in held}
    if also := hid - set(codes):
        # A stuck Shift or Ctrl can then be told from one TuxTalk never saw.
        names = ", ".join(sorted(ecodes.KEY[code] for code in also))
        logger.info(f"Also hid from the desktop, held down as the keyboard was grabbed: {names}")
    grab_all_devices(keyboards)
    # Mark the keys down again. With the grab in place only we see this, and it
    # lets the kernel pass us the real release when the key comes up. On a
    # device the grab failed on, the desktop sees it too, but then it also sees
    # the real release, so it stays balanced either way.
    for dev, code in held:
        inject_key(dev, code, 1)
        if dev not in grabbed_devices:
            shown.add(code)
    # Caught down and held here; the hotkey helper says so itself once it has.
    # Before note_hidden: typing let go on by it must find the compose its own.
    compose_key.note_compose_hidden({code for dev, code in held if dev in grabbed_devices
                                     and not hasattr(dev, "held_now")},
                                    compose_key.compose_press())
    noted_keys.note_hidden((set(codes) | hid) - shown,
                           [d for d in devices if d in grabbed_devices])


def _let_up_for_desktop(devices, codes):
    """Tell the desktop that those of *codes* down on *devices* went up,
    before they're grabbed: (the keyboards to grab, [(keyboard, code)] for
    each release sent, the codes the desktop may still see down)."""
    keyboards, shown = [], set()
    for dev in devices:
        mouse_too = keyboard_devices.pointer_if_keyboard(dev)
        if mouse_too is None:
            continue
        if mouse_too:
            # Held there, the desktop sees the key down all along: typing
            # under a Right Ctrl would turn into shortcuts.
            shown |= codes & keys_down([dev])
        else:
            keyboards.append(dev)
    held = []
    for dev in keyboards:
        try:
            down = set(dev.active_keys())
        except Exception as e:
            logger.info(f"Could not read which keys {getattr(dev, 'name', dev)} holds: {e}")
            continue
        for code in codes & down:
            if inject_key(dev, code, 0):
                held.append((dev, code))
            else:
                shown.add(code)
    return keyboards, held, shown


def grab_all_devices(devices) -> None:
    """Take an exclusive grab on each device, tracking the ones that succeed.

    Devices that refuse the grab (permissions, already grabbed) are skipped and
    left untracked so we never try to release something we don't hold. Each
    refusal is logged once, until a grab of that device succeeds or it's
    refused for another reason: a key remapper holds its keyboards for good.
    """
    for dev in devices:
        name = getattr(dev, "name", dev)
        which = getattr(dev, "path", None) or name
        try:
            dev.grab()
            grabbed_devices.append(dev)
            _refused.pop(which, None)
            if is_quiet():
                _quiet_grabs.append(dev)
            logger.info(f"Grabbed device: {name}")
        except Exception as e:
            if _refused.get(which) != str(e):
                _refused[which] = str(e)
                logger.warning(f"Could not grab {name}: {e}")


def release_all(give_ctrl_back=True) -> None:
    """Release every grab we hold. Idempotent, and safe to call from any path.

    One unplugged device must not strand the grabs on every other keyboard, so
    each release is attempted independently and the registry is always cleared.
    A Left Ctrl a hold hid that is still held is pressed again for the
    desktop (ctrl_kept), after typing has been told it's no longer hidden, so
    the next key typed waits for it; not with *give_ctrl_back* False
    (hidden_briefly).
    """
    global grabbed_devices
    ctrl_hidden = give_ctrl_back and noted_keys.hidden(ctrl_kept.CODE)
    released, grabbed_devices = grabbed_devices, []
    quiet = list(_quiet_grabs)
    _quiet_grabs.clear()
    for dev in released:
        try:
            _ungrab(dev)
            if not any(dev is q for q in quiet):
                logger.info(f"Ungrabbed device: {getattr(dev, 'name', dev)}")
        except Exception as e:
            logger.warning(f"Could not ungrab {getattr(dev, 'name', dev)}: {e}")
    noted_keys.note_hidden(())
    if ctrl_hidden:
        ctrl_kept.press_if_held(released)


_LOCK_LIGHTS = frozenset({ecodes.LED_NUML, ecodes.LED_CAPSL, ecodes.LED_SCROLLL})


def _ungrab(dev) -> None:
    """Let go of *dev*, a keyboard with its lock lights as they were: the
    ungrab makes Linux restart the text console's keyboard code on it, which
    sets the console's lights there (Num Lock off) for the desktop too
    (issue #34). The hotkey helper does the same for the keyboards it holds."""
    lit = _lock_lights(dev) if isinstance(dev, InputDevice) else None
    dev.ungrab()
    now = None if lit is None else _lock_lights(dev)
    if now is None or now == lit:
        return
    try:
        for code in sorted(lit ^ now):
            dev.set_led(code, int(code in lit))
    except OSError as e:
        logger.info(f"Couldn't put back the lock lights of {dev.name}: {e}")


def _lock_lights(dev):
    """The lock lights lit on *dev*, or None when the kernel can't say."""
    try:
        return _LOCK_LIGHTS & set(dev.leds())
    except OSError as e:
        logger.info(f"Couldn't read the lock lights of {dev.name}: {e}")
        return None


@contextlib.contextmanager
def hidden_briefly(devices, codes):
    """Grab the keyboards while one of TuxTalk's shortcuts acts, so its key
    doesn't reach the focused app, hiding *codes* (grab_keyboards_hiding).

    Left Ctrl isn't pressed again afterwards: that's for a dictation held
    with it (ctrl_kept), whose release TuxTalk watches. After a shortcut
    nothing watched for it, so a Ctrl still held when Ctrl+Alt+V let go was
    held for the desktop until ctrl_kept.HOLD_LIMIT_S. The desktop saw it go
    up before the grab, and drops its real release as a key already up; a
    Ctrl still held is Ctrl for the desktop again once pressed again."""
    grab_keyboards_hiding(devices, codes)
    try:
        yield
    finally:
        release_all(give_ctrl_back=False)


def release_if_not_recording() -> bool:
    """Safety net: holding an exclusive grab while not recording is always a bug.

    Called once per event-loop pass so that any path which fails to release —
    including one added later — self-heals within milliseconds instead of
    leaving the user with a dead keyboard. Returns True if it had to recover.
    """
    if grabbed_devices and not rs.state.is_recording:
        logger.warning(f"Releasing {len(grabbed_devices)} stranded input grab(s)")
        release_all()
        return True
    return False


def wait_for_keys_up(devices, codes, timeout) -> bool:
    """Wait until none of *codes* is down on any keyboard. False on timeout."""
    keyboards = [d for d in devices if keyboard_devices.is_keyboard_device(d)]
    # The clock that never jumps: setting the time back would stretch the wait.
    deadline = time.monotonic() + timeout
    while True:
        if not keys_down(keyboards) & set(codes):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.02)
