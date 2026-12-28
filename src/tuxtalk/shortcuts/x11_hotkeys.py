"""Stop the dictation hotkeys reaching the focused app on other X11 desktops:
Cinnamon, Xfce, MATE and the rest.

Same leak as on KDE and GNOME (see kwin_hotkeys): the service reads the
keyboard below the desktop, so the X server hands F8 to the focused window
as well, and a terminal types "^[[19~" before the words. Here the X server
itself can stop it: a passive grab (GrabKey) on the root window delivers the
key to us instead of the focused window. evdev and the hotkey helper read
below X, so they still see the press and release.

The grab is on an XCB connection (xcb_ctypes says why XCB) the service keeps
open for its whole life. The X server drops a client's grabs when it closes,
so a stop, the auto-timeout, a crash or a SIGKILL hand the keys back by
themselves: unlike on KDE, there's nothing to release. A hotkey change
ungrabs all on the connection and grabs the new keys.

When a grabbed key goes down, X hands us the whole keyboard until it comes
up, and F9 types a dictation on the press: with F9 held, the text would come
to us instead of the app. A thread reading the connection ends that at once,
as kglobalaccel does on KDE's X11 session; the key's release then reaches the
app, which ignores it.

The X server's keycodes are evdev's plus 8 (evdev and libinput drivers
alike), so the grab is on the key the service listens to (for a letter in a
combo, the one that types it on the active layout). Which keys are held is
hotkey_claims' choice, as on KDE and GNOME: F-keys, Scroll Lock and modifier
combos, never a bare letter.

Nothing here may be fatal: a key not held costs stray text, never dictation.
"""

import ctypes
import os
import threading

from tuxtalk.desktop import detect as desktop_detect
from tuxtalk.shortcuts.hotkey_claims import keys_to_claim
from tuxtalk.logger import setup_logger
from tuxtalk.desktop.xcb_ctypes import free, x11_root, xcb_lib

logger = setup_logger(__name__)

_EVDEV_TO_X_KEYCODE = 8
_MODIFIER_MASKS = {"Shift": 1, "Ctrl": 4, "Alt": 8, "Meta": 64}   # Shift, Control, Mod1, Mod4
# A grab matches its modifiers exactly, so it is taken again with Caps Lock
# (Lock) and Num Lock (Mod2) on, or F8 would leak whenever either is.
_LOCK_VARIANTS = (0, 2, 16, 2 | 16)
_GRAB_MODE_ASYNC = 1
_ANY_KEY = 0
_ANY_MODIFIER = 0x8000
_BAD_ACCESS = 10
_KEY_PRESS = 2
_CURRENT_TIME = 0

# (connection, root window) once claim() has connected; kept until exit.
_x = None


def should_claim() -> bool:
    """An X11 session that is neither KDE nor GNOME, outside a Flatpak (which
    gets its keys from the GlobalShortcuts portal)."""
    if os.environ.get("FLATPAK_ID") or not desktop_detect.is_x11_session(os.environ):
        return False
    return desktop_detect.get_desktop_environment() not in ("kde", "gnome")


def x_grab(qt_sequence):
    """(X keycode, modifier mask) for a key from keys_to_claim ("Shift+F8")."""
    from evdev import ecodes

    from tuxtalk.output.keyboard_layout import shortcut_keycode

    *mods, key = qt_sequence.split("+")
    mask = 0
    for mod in mods:
        mask |= _MODIFIER_MASKS[mod]
    # A letter is the key that types it, as hotkey_keys.keycode_from_name listens for.
    code = shortcut_keycode(key.lower()) if len(key) == 1 else ecodes.ecodes[f"KEY_{key.upper()}"]
    return code + _EVDEV_TO_X_KEYCODE, mask


def _connection():
    """Our X connection and its root window, connecting the first time; None
    when the X server can't be reached. A connection that breaks isn't
    replaced: the X server went away, and the desktop session with it."""
    global _x
    lib = xcb_lib()
    if _x is not None:
        return None if lib.xcb_connection_has_error(_x[0]) else _x
    screen_number = ctypes.c_int(0)
    conn = lib.xcb_connect(None, ctypes.byref(screen_number))   # $DISPLAY
    root = (x11_root(lib, conn, screen_number.value)
            if conn and not lib.xcb_connection_has_error(conn) else None)
    if not root:
        if conn:
            lib.xcb_disconnect(conn)
        return None
    _x = (conn, root)
    threading.Thread(target=_end_keyboard_grabs, args=(conn,), daemon=True,
                     name="tt-x11-hotkeys").start()
    return _x


def _end_keyboard_grabs(conn):
    """Let go of the whole keyboard each time a grabbed key brings it to us
    (see the module docstring). The key stays ours. Returns when the
    connection breaks. XCB connections are thread-safe."""
    lib = xcb_lib()
    while event := lib.xcb_wait_for_event(conn):
        if ctypes.c_uint8.from_address(event).value & 0x7f == _KEY_PRESS:
            lib.xcb_ungrab_keyboard(conn, _CURRENT_TIME)
            lib.xcb_flush(conn)
        free(event)


def _grabbed(lib, conn, root, key, keycode, mask, cookies) -> bool:
    """Whether the X server holds *key* in every Caps and Num Lock state, the
    answers to its grab *cookies* read. Held in only some, it would reach
    the app or not by a lock light: those grabs are let go of, as the
    warning says."""
    errors = [lib.xcb_request_check(conn, c) for c in cookies]
    codes = {e.contents.error_code for e in errors if e}
    for e in errors:
        if e:
            free(e)
    if not codes:
        return True
    # Checked, so the key is free for others before the warning is logged.
    ungrabs = [lib.xcb_ungrab_key_checked(conn, keycode, root, mask | lock)
               for lock, error in zip(_LOCK_VARIANTS, errors, strict=True) if not error]
    for cookie in ungrabs:
        if failed := lib.xcb_request_check(conn, cookie):
            logger.warning(f"Could not let go of {key}: error {failed.contents.error_code}")
            free(failed)
    if codes == {_BAD_ACCESS}:
        logger.warning(f"Another program already takes {key} (a desktop shortcut, "
                       f"most likely), so pressing {key} will do that as well as dictating")
    else:
        logger.warning(f"The X server would not hold {key} back: error {sorted(codes)}")
    return False


def claim(cfg) -> bool:
    """Grab *cfg*'s hotkeys, after letting go of any grabbed before. True if
    the X server holds at least one for us."""
    if not should_claim():
        return False
    try:
        x = _connection()
        if x is None:
            logger.warning("Could not reach the X server to hold the hotkeys back")
            return False
        conn, root = x
        lib = xcb_lib()
        lib.xcb_ungrab_key(conn, _ANY_KEY, root, _ANY_MODIFIER)
        # Every request goes out before the first answer is read, so this
        # costs one round trip however many keys there are (one more for a
        # key held in only some lock states, let go of).
        cookies = []
        for _role, _what, key in keys_to_claim(cfg):
            keycode, mask = x_grab(key)
            cookies.append((key, keycode, mask, [lib.xcb_grab_key_checked(
                conn, 0, root, mask | lock, keycode, _GRAB_MODE_ASYNC, _GRAB_MODE_ASYNC)
                for lock in _LOCK_VARIANTS]))
        held = [key for key, keycode, mask, key_cookies in cookies
                if _grabbed(lib, conn, root, key, keycode, mask, key_cookies)]
        lib.xcb_flush(conn)
        if lib.xcb_connection_has_error(conn):
            # A broken connection answers every check with "no error".
            logger.warning("Lost the X server while holding the hotkeys back")
            return False
    except Exception as e:
        logger.warning(f"Could not hold the hotkeys back from the focused app: {e}")
        return False
    if held:
        logger.info("The X server now holds the hotkeys back from the focused app: "
                    + ", ".join(held))
    return bool(held)
