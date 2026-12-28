"""Typing and pasting into the focused window, outside the Flatpak: keys
through TuxTalk's own virtual keyboard (output/virtual_keyboard.py) or, where it
has none, wtype; text through the clipboard and the paste shortcut the
window takes. output_backends.VirtualKeyboardOutputBackend is how the rest
of the service reaches this. A dictation's keys don't go into a field the
accessibility bus says is a password field, asked right before them
(refuse_password_field), and the text beside the cursor that shapes them is
read once the dictation key is up (text_around_cursor)."""
import contextlib
import functools
import os
import shutil
import subprocess
import tempfile
import threading
import time
from typing import NamedTuple

from evdev import ecodes

from tuxtalk.desktop import atspi_helper, detect as desktop_detect, focused_window
from tuxtalk.hotkeys import compose_key, ctrl_kept, modifier_hotkeys
from tuxtalk.output import virtual_keyboard
from tuxtalk.text import cursor_language, sentence_fit
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.commands.key_commands import KEY_CODES
from tuxtalk.logger import error_without_words, setup_logger
from tuxtalk.text.normalize import LINE_BREAK
from tuxtalk.desktop.window_classes import (
    KDE_EDITOR_CLASSES_LOWER, is_terminal_class)
from tuxtalk.hotkeys.hotkey_keys import MODIFIER_CODES

logger = setup_logger(__name__)

# clipboard.ClipboardKeeper, made by the first paste that needs it (_keeper).
_clipboard_keeper = None

# Cached tool path lookups — avoids searching PATH on every text injection
_tool_cache = {}

# While a dictation is typed, the focused window is looked at before this
# many keys go down (_FocusWatch), about 20 ms at the default key delay: a
# window that opens gets three letters or so (six let four in on the KDE
# VM). A look is the tray's answer from its cache, a millisecond or two.
WATCH_FOCUS_KEYS = 4
# However slow the looks, no more keys than this go down unlooked at: a
# couple of words, about what COSMIC's own delay in telling lets in.
WATCH_MOST_KEYS = 24
# GNOME Shell can pass a key's press to a window that just took the focus
# after the key's release (seen in the VMs, through its input method), and
# that app repeats the key until another one comes: once typing stopped for
# the window, it filled with one letter. End, pressed and let go after the
# late press is in, ends the repeat, at the end of the letters that went in
# there; where none did, it moves the cursor there to its line's end, the
# lesser harm (_end_stray_repeat).
STRAY_REPEAT_END_S = 0.3


def which(name):
    """Cached shutil.which() — tools don't move during a session."""
    if name not in _tool_cache:
        _tool_cache[name] = shutil.which(name)
    return _tool_cache[name]


# Milliseconds after each typed key event (config key_delay, set in main)
key_delay_ms = virtual_keyboard.KEY_DELAY_MS


def is_wayland_session() -> bool:
    """True when a Wayland compositor is available for wl-copy to talk to.

    Not desktop_detect.is_x11_session's question, which is about the session:
    this asks only whether wl-copy has a compositor to reach, which a
    compositor nested in an X11 session gives it too."""
    return bool(os.environ.get("WAYLAND_DISPLAY"))


# The wtype fallback types a whole utterance, so it needs far longer than a
# single keystroke. wtype has no per-key delay, so a fixed ceiling is enough.
WTYPE_TIMEOUT_S = 20.0

# How long wl-copy may take to hand the dictation to the compositor. It is
# usually a few milliseconds; a slower one is stuck, and nothing is pasted.
WL_COPY_READY_TIMEOUT_S = 1.0
# GNOME has no data-control protocol, so wl-copy sets the clipboard from a
# window of its own, which has the focus until GNOME has handled its closing
# (20 to 35 ms in the Zorin VM). wl-copy exits without waiting for that, and
# a paste key sent at once can reach that window, and the text is lost.
WL_COPY_FOCUS_BACK_S = 0.1

# Shortcuts and single keys (Ctrl+V, Enter, Delete) keep ydotool's pace from
# before TuxTalk had its own keyboard: they're a few key events, so speed
# doesn't show, and every app TuxTalk knows has taken them like this.
SHORTCUT_DELAY_MS = 12


# LibreOffice handles typed keys in the order it gets round to them, and on
# a slow computer a key that arrives while it's still busy with the one
# before can jump ahead ("Dokument" typed "D-okumenta", issue #57,
# LibreOffice bug tdf#139807, open since 6.1). 6 ms a key cured it on such a
# computer, with 3 ms and up clean in the bug report; where it doesn't
# happen it costs next to nothing. Kept even once LibreOffice is fixed:
# older versions stay in distros for years.
LIBREOFFICE_KEY_DELAY_MS = 6


def key_delay() -> int:
    """The wait after each key of typed text, backspaces and moves."""
    return max(1, min(50, key_delay_ms))


def key_delay_for(wm_class: str | None) -> int:
    """key_delay(), at least LIBREOFFICE_KEY_DELAY_MS when typing into LibreOffice."""
    from tuxtalk.desktop.window_classes import is_libreoffice
    if is_libreoffice(wm_class):
        return max(key_delay(), LIBREOFFICE_KEY_DELAY_MS)
    return key_delay()


def send_keys(events, what: str = "keystroke", delay_ms: float = SHORTCUT_DELAY_MS,
              raise_if_partial: bool = False, claim=None, right_before=None) -> bool:
    """Press keys [(evdev code, 1 down / 0 up)] on TuxTalk's virtual keyboard.
    True only if all of them were sent: keystrokes that never happened must
    not reach the undo buffer.

    Each key waits while a Right Ctrl or Right Alt dictation key is down and
    not yet hidden from the desktop (modifier_hotkeys): pressed under it,
    letters are shortcuts (Ctrl+W closes the tab). Typing on the dictation
    worker can get to a key before the hotkey loop has read the press and
    hidden it.

    With *raise_if_partial*, a keyboard that failed partway raises
    virtual_keyboard.StoppedPartway instead of returning False, for a caller
    that must tell "none of the keys were sent" from "some of them were";
    and a wait that gave up raises virtual_keyboard.GaveUp: the text must
    not go out another way (wtype, the clipboard) either. *claim* is
    virtual_keyboard.send's; in a delivery that may only go into one window
    (delivery.inject_text's *into*), the claim checks it's still that one.
    *right_before* runs with the keyboard held right before the first key
    goes down, after every check and wait.
    """
    claim = _delivery_claim(claim)
    if this_thread.last_check is not None:
        claim = _then(claim, this_thread.last_check)
    if right_before is not None:
        claim = _last(claim, right_before)
    before_press = modifier_hotkeys.wait_while_held(focused_window.destination)
    watch = _FocusWatch(before_press) if this_thread.typing_into is not None else None
    try:
        sent = virtual_keyboard.send(events, delay_ms, watch or before_press, claim)
    except virtual_keyboard.StoppedPartway as stop:
        _end_stray_repeat_later(watch)
        if stop.reason is None:     # a wait that gave up said why already
            logger.error(f"{what}: the virtual keyboard stopped partway")
        if raise_if_partial:
            raise
        return False
    except virtual_keyboard.GaveUp:
        # A stop before its first key repeats none, unless an earlier send
        # of the dictation's had keys out moments before.
        if this_thread.sends != this_thread.sends_from:
            _end_stray_repeat_later(watch)
        if raise_if_partial:
            raise
        return False        # nothing sent (logged there)
    if not sent:
        logger.error(f"Couldn't send {what}: TuxTalk's virtual keyboard isn't working")
    else:
        this_thread.sends += 1
    return sent


def _delivery_claim(claim):
    """*claim*, else (None) the claim of the delivery on this thread
    (_ThisThread): only where its own check passes (only_where), only into
    its window, never into a password field, in that order. The checks
    that can wait (for the tray twice, the accessibility bus for the
    terminal panel) come before the password field question; after it, a
    quick look that the window is still the one they passed for (still,
    _looked_again): a click into another window, or into a password field of
    this one where that look was slow, which asks again; then the text at
    the cursor (only_at_text). All are asked in the claim, with the keyboard
    free, after the clipboard and the keyboard layout are ready, and for
    every send: each line, line break and paste key of a dictation. Last,
    right before the first key, whether Esc has cancelled it."""
    into = this_thread.into if claim is None else None
    into_claim = into and functools.partial(focused_window.claim_into, into,
                                            replacing=this_thread.replacing)
    password, held = this_thread.no_password_field, this_thread.typing_into
    still = this_thread.only_where_still
    if still is None and into is not None:
        still = _looked_again(held, into_claim) if password else None
        claim = None if password else into_claim
    elif still is None and held is not None:
        still = _looked_again(held)
    if still is not None:
        claim = _first(_still(still, password, this_thread.text_check), claim)
    if password:
        claim = _first(refuse_password_field, claim)
    if into is not None and password:
        claim = _first(into_claim, claim)
    if this_thread.only_where is not None:
        claim = _first(this_thread.only_where, claim)
    if this_thread.cancel_with is not None:
        claim = _then(claim, functools.partial(refuse_cancelled, this_thread.cancel_with))
    return claim


def _first(check, claim):
    """*check*, then *claim* (None for none), in the claim: with the
    keyboard free, before the claim's own checks."""
    def claimed():
        check()
        return claim() if claim is not None else lambda: None
    return claimed


def _still(still, password: bool, text_check=None):
    """*still*, the delivery's look after the password field question, as
    a check; where it had to wait (*still*() says so), the password field
    is asked again, as a click into one may have come meanwhile. Then
    *text_check*, if any (only_at_text)."""
    def check():
        if still() and password:
            refuse_password_field()
        if text_check is not None:
            text_check()
    return check


def _looked_again(held, claim_into=None):
    """The look after the password field question, which can wait for the
    accessibility bus, as a still for _still: GaveUp("moved") where the
    focused window is known to be another than a dictation's (*held*, a
    focused_window.Held, which holds the look), or than the one window
    *claim_into*(now) lets its keys into (only_into); True where the look
    was slow, so the field is asked again. A window opening meanwhile would
    get a whole paste, or a whole line through wtype or the Flatpak's
    portal."""
    def still() -> bool:
        now, slow = focused_window.quick_look()
        if claim_into is not None:
            claim_into(now)
        if held.known_elsewhere(now):
            logger.warning("Not typed: another window took the focus")
            raise virtual_keyboard.GaveUp("moved")
        held.hold(now)
        return slow
    return still


class _FocusWatch:
    """before_press for a dictation's keys (virtual_keyboard.send): *then*
    first (modifier_hotkeys.wait_while_held's, or None), and before the
    first key and every WATCH_FOCUS_KEYS or more after it, a look at the
    focused window, held with the delivery's own (this_thread.typing_into):
    GaveUp("moved") once another window is known to have the focus, or
    for a correction's backspaces (erasing), a window a new source numbers
    can't be confirmed to be the one, its look kept in *took*. A long line takes a second or more to
    type, and a window that opens meanwhile, a question or a password
    prompt, took the rest of it. The look runs with the keyboard free."""

    def __init__(self, then):
        self.then = then
        self.keys_left = 0          # before the next look
        self.took = None            # the look at the window that took the focus

    def __call__(self):
        wait = self.then() if self.then is not None else None
        if wait is not None:
            return wait
        if not self.keys_left:
            return self._look
        self.keys_left -= 1
        return None

    def _look(self):
        """One look at the focused window: GaveUp("moved") where it's known
        to be another than the window typed into. A look naming it by an id
        from a source not held yet is held too: the delivery's own look may
        have named only the app, and on Plasma's X11 session the tray and
        X11 each number the window their own way. A correction's backspaces
        wait for the full look where the quick one named nothing, and go on
        a few at a time: a switch then would take another document's text."""
        erasing, started = this_thread.erasing, time.monotonic()
        now = (focused_window.quick_look()[0] if erasing
               else focused_window.look(focused_window.QUICK_LOOK_S))
        # A key takes a few milliseconds: a key a millisecond of the look
        # keeps a slow one (a busy tray) to a fraction of the typing time.
        took_ms = round((time.monotonic() - started) * 1000)
        self.keys_left = (WATCH_FOCUS_KEYS if erasing
                          else min(WATCH_MOST_KEYS, max(WATCH_FOCUS_KEYS, took_ms)))
        held = this_thread.typing_into
        if held.known_elsewhere(now):
            logger.warning("Stopped typing: another window took the focus")
        # A correction's backspaces go on in a window a new source numbers
        # only once a look confirms it (Held.matches): on Plasma's X11 session
        # it may be another window of the app.
        elif erasing and focused_window.told_apart(now) \
                and held.matches(now) is False:
            logger.warning("Stopped erasing: the window couldn't be confirmed")
        else:
            held.hold(now)
            return
        self.took = now
        raise virtual_keyboard.GaveUp("moved")


def _end_stray_repeat_later(watch) -> None:
    """On GNOME Wayland, once a dictation's keys stopped for a window that
    took the focus (*watch*, its _FocusWatch, or None) and were let go, End
    for that window STRAY_REPEAT_END_S later (_end_stray_repeat)."""
    if (watch is not None and watch.took is not None
            and desktop_detect.is_gnome() and is_wayland_session()):
        threading.Timer(STRAY_REPEAT_END_S, _end_stray_repeat,
                        (watch.took, virtual_keyboard.emitted())).start()


def _end_stray_repeat(took, sent: int) -> None:
    """End pressed and let go in *took*, a look at the window that took the
    focus, only while that very window has it, no key went out since the
    stopped dictation's last (*sent*, virtual_keyboard.emitted(): a
    dictation or a command since), and no modifier (a dictation key held for
    the next one, a Shift for a capital), kept Ctrl or compose is down: End
    would be part of a shortcut, or select. Never into TuxTalk's own window:
    End would turn Preferences to its last tab."""
    def claim():
        now = focused_window.look(focused_window.QUICK_LOOK_S)
        if focused_window.same_window(took, now) is not True or focused_window.is_own(now):
            raise virtual_keyboard.GaveUp("moved")

        def take():
            if virtual_keyboard.emitted() != sent:
                raise virtual_keyboard.GaveUp("typed_meanwhile")
            if (modifier_hotkeys.shortcut_keys_maybe_down(MODIFIER_CODES) or ctrl_kept.pressed()
                    or compose_key.compose_press() is not None):
                raise virtual_keyboard.GaveUp("keys_down")
        return take
    try:
        virtual_keyboard.send([(ecodes.KEY_END, 1), (ecodes.KEY_END, 0)], claim=claim)
    except virtual_keyboard.GaveUp as stop:
        logger.info(f"No End after the stopped typing: {stop.reason}")
    except virtual_keyboard.StoppedPartway:
        logger.error("End after the stopped typing: the virtual keyboard stopped partway")


def refuse_password_field() -> None:
    """GaveUp("password_field") when the cursor is in a password field now:
    a dictation's next line, its line break or its paste key goes nowhere.
    A line break there could submit the form."""
    if focused_window.is_password(budget=atspi_helper.RECHECK_BUDGET_S):
        logger.warning("Stopped typing: a password field has the focus now")
        raise virtual_keyboard.GaveUp("password_field")


def refuse_cancelled(message) -> None:
    """GaveUp("cancelled") when Esc has cancelled *message*, the dictation
    being delivered (until_cancelled), since its words were checked: Esc a
    moment after the key comes up lands while the delivery looks at the
    window and picks how to type, and none of its keys may go in. A line
    already going in is typed to the end."""
    if message.cancelled:
        logger.info("Not typed: Esc cancelled the dictation as it was about to go in")
        raise virtual_keyboard.GaveUp("cancelled")


def checks_before_keys():
    """The delivery's checks on this thread (_delivery_claim) as one call
    that raises GaveUp, for keys that go out another way than send_keys:
    the Flatpak's portal (output_backends._with_session) and wtype, where a
    dictation's window is looked at before a line, not every few keys
    (_FocusWatch). None when there are none."""
    claim = _delivery_claim(None)
    return None if claim is None else lambda: claim()()


def _then(claim, check):
    """*claim* (None for none), then *check*, which raises GaveUp to stop the
    keys: asked in the claim's take, with the keyboard held, right before
    the first key. Not before the claim, whose checks (which window has the
    focus) take a while: a key pressed meanwhile would be missed."""
    def claimed():
        take = claim() if claim is not None else None

        def checked_take():
            check()
            if take is not None:
                take()
        return checked_take
    return claimed


def _last(claim, fn):
    """*claim* (None for none), then *fn* once the claim's take has let the
    keys go ahead, right before the first key: never for keys it stopped."""
    def claimed():
        take = claim() if claim is not None else None

        def take_then_fn():
            if take is not None:
                take()
            fn()
        return take_then_fn
    return claimed


class _ThisThread(threading.local):
    """What send_keys knows of the delivery on this thread (delivery.inject_text):
    how many sends went out whole, so a wait that gives up after earlier
    lines were typed stopped it partway, not before it began; the only
    window it may go into, else None, and whether its keys replace text
    taken back there (only_into); a check of the focused window its
    keys must pass (only_where), and its look again after the password
    field question, else None; a check of the text at the cursor, asked
    before the first of them (only_at_text), else None; whether it's a dictation, which
    never goes into a password field; the dictation Esc may cancel (a
    recording_state.Message), else None; whether its pastes keep the user's
    clipboard (_keeping); a last check its keys must pass right
    before the first goes down, else None (a held send's space on its own
    may not go out with Alt or a dictation key down:
    send_countdown.give_back_space); whether it replaces a selection
    (over_selection); the wait after each typed key for the app it goes
    into (key_delay_for), else None for the setting's; and the window a
    dictation's keys are watched going into (a focused_window.Held,
    _FocusWatch), else None, with the sends before its first, and whether
    they take text back (erasing)."""
    sends = 0
    into = None
    replacing = False
    only_where = None
    only_where_still = None
    text_check = None
    no_password_field = False
    cancel_with = None
    keep_clipboard = False
    last_check = None
    over_selection = False
    key_delay = None
    typing_into = None
    sends_from = 0
    erasing = False


this_thread = _ThisThread()


@contextlib.contextmanager
def _on_this_thread(**values):
    """this_thread's *values* while inside, then back as they were."""
    before = {name: getattr(this_thread, name) for name in values}
    for name, value in values.items():
        setattr(this_thread, name, value)
    try:
        yield
    finally:
        for name, value in before.items():
            setattr(this_thread, name, value)


def only_into(window):
    """Keys sent on this thread inside go only into *window*, a look taken
    when what they do was decided (this_thread.into): checked right before
    the first goes down, after every wait, on the virtual keyboard and
    through the Flatpak's portal alike, whose handshake can take minutes.
    Another window by then: virtual_keyboard.GaveUp("moved"), nothing sent."""
    return _on_this_thread(into=window)


def only_where(check, still=None):
    """Keys sent on this thread inside go only while *check*() passes: a
    question about the focused window that raises virtual_keyboard.GaveUp,
    asked with the keyboard free right before each send (text fitted to one
    window, and a line break in it not into a terminal panel: delivery._KeptTo).
    None: no check.
    *still*(), where given, is asked after the password field question
    (refuse_password_field), which can wait for the accessibility bus: the
    window *check* passed for must still have the focus. It returns True
    where it waited itself, and the password field is asked once more."""
    return _on_this_thread(only_where=check, only_where_still=still)


def only_at_text(check):
    """A delivery's keys (delivering) begin on this thread inside only where
    *check*() says the text at the cursor is still the one they were made
    for: asked last, right before the first of them, as the checks before it
    take a while. Not again once it passed, since the keys change that text
    themselves. Else GaveUp("moved"), nothing sent. None: no check."""
    passed = []

    def unchanged():
        if not passed and not check():
            logger.info("The text at the cursor isn't the one the keys were for now")
            raise virtual_keyboard.GaveUp("moved")
        passed.append(True)
    return _on_this_thread(text_check=check and unchanged)


def delivering(into, looked, replacing: bool = False, erasing: bool = False):
    """A dictation's delivery on this thread: none of its keys go into a
    password field (refuse_password_field), nor into another window than
    *looked*, a look taken right before (_FocusWatch); and with *into*, a
    look, only into that window (only_into); *replacing* text taken back
    there, only where it's confirmed by its id (focused_window.confirmed).
    *erasing*: backspaces taking a dictation back."""
    return _on_this_thread(into=into, replacing=replacing, no_password_field=True,
                           typing_into=focused_window.Held(looked), erasing=erasing,
                           sends_from=this_thread.sends)


def until_cancelled(message):
    """Keys sent on this thread inside stop going in once Esc has cancelled
    *message*, a recording_state.Message (refuse_cancelled); None: they don't."""
    return _on_this_thread(cancel_with=message)


def over_selection():
    """A paste on this thread inside replaces the app's selection (a voice
    edit's rewrite): the primary selection is left alone, since a GTK app
    drops its own selection when another program takes it, and the rewrite
    then lands in front of the text instead of over it. Ctrl+V pastes the
    clipboard in every app voice editing works in."""
    return _on_this_thread(over_selection=True)


def esc_cancelled() -> bool:
    """Whether Esc has cancelled the dictation the keys sent on this thread
    belong to (until_cancelled): keys it stopped need no notice, as Esc
    said so itself (refuse_cancelled logs it)."""
    message = this_thread.cancel_with
    return message is not None and message.cancelled


def esc_check():
    """esc_cancelled() as a check that another thread can make later, about
    this thread's dictation: the media worker acts for it after a wait."""
    message = this_thread.cancel_with
    return lambda: message is not None and message.cancelled


def esc_stopped(what: str) -> bool:
    """esc_cancelled(), logging "Not *what*: Esc cancelled the dictation" when
    it is: for a command that checks right before it acts."""
    if esc_cancelled():
        logger.info(f"Not {what}: Esc cancelled the dictation")
        return True
    return False


def not_where_typed(focused, now=None) -> bool:
    """Whether the focused window, of class *focused*, is known to be another
    one than the last dictation or phrase went to, for undo, select and move,
    "edit that", "fix that word" and the lowercase carry-on. By the desktop's
    window id where it gives one, so two KWrite documents aren't taken for
    one, else by the class (focused_window.same_window). *now* is a look
    already taken, else one is taken here.

    The whole looks first: one window by its id may be named two ways
    ("org.kde.kate", "kate"), which the classes alone would take for two
    apps. Only when the ids can't tell is *focused* compared by class."""
    now = focused_window.look() if now is None else now
    same = focused_window.same_window(rs.state.last_inserted_where, now)
    if same is not None:
        return not same
    return focused_window.same_window((focused, None),
                                      (rs.state.last_inserted_window, None)) is False


def text_around_cursor(cancelled=lambda: False, for_dictation: bool = False) \
        -> tuple[str, str] | None:
    """Wait while a dictation modifier is down, then read the few characters
    (sentence_fit.WINDOW) on either side of the cursor in the app with the
    focus (atspi_helper.text_around_cursor); *for_dictation*, the read a
    dictation is fitted by, takes enough to tell its language
    (cursor_language.CHARS) and longer to answer (atspi_helper.FIT_BUDGET_S).
    None when that can't be told, or when *cancelled* says the dictation was
    cancelled meanwhile. While the key is down the user may still be changing
    the text (modifier_hotkeys.wait_until_let_go), and typing waits for it
    anyway."""
    modifier_hotkeys.wait_until_let_go(cancelled)
    if cancelled():
        return None
    focused_app = focused_window.focused_app
    if for_dictation:
        return atspi_helper.text_around_cursor(cursor_language.CHARS, atspi_helper.FIT_BUDGET_S,
                                               focused_app=focused_app)
    return atspi_helper.text_around_cursor(sentence_fit.WINDOW, focused_app=focused_app)


def send_shift_enter():
    """Send Shift+Enter keystrokes to create line break without submitting."""
    return send_keys([(ecodes.KEY_LEFTSHIFT, 1), (ecodes.KEY_ENTER, 1), (ecodes.KEY_ENTER, 0),
                       (ecodes.KEY_LEFTSHIFT, 0)], what="shift+enter", raise_if_partial=True)


def ctrl_keys(letter: str, shift: bool = False) -> list:
    """Ctrl+*letter* (Ctrl+Shift with *shift*), on the key that is that letter
    on the user's keyboard layout. On AZERTY the US A key is Q, so Ctrl+A
    sent by position quit the app; on Dvorak the US V key is K."""
    from tuxtalk.output.keyboard_layout import shortcut_keycode
    key = shortcut_keycode(letter)
    held = [42, 29] if shift else [29]          # KEY_LEFTSHIFT, KEY_LEFTCTRL
    return ([(k, 1) for k in held] + [(key, 1), (key, 0)]
            + [(k, 0) for k in reversed(held)])


def send_select_all_delete():
    """Ctrl+A, then Backspace: "delete everything" clears the whole box,
    whatever put the text there. Esc between them keeps the box: Right lets
    go of the select-all instead (at its end, in GTK, Qt, browsers and
    LibreOffice), which the next key the user types would replace."""
    if not send_keys(ctrl_keys("a"), what="select-all"):
        return False
    time.sleep(0.05)
    if send_keys([(14, 1), (14, 0)], what="delete"):    # KEY_BACKSPACE
        return True
    if esc_cancelled():
        right = KEY_CODES["RIGHT"]
        with until_cancelled(None):
            send_keys([(right, 1), (right, 0)], what="unselect")
    return False


class Delivered(NamedTuple):
    """How far deliver_lines got."""
    parts: int      # parts confirmed in the app, from the first
    breaks: int     # line breaks confirmed after them
    stopped: str    # "" when all of it went in, else "part" or "break"

    def went_in(self, parts) -> bool:
        """Whether any of *parts* or a line break between them reached the
        app: an empty first part ("new line" said first) counts as done."""
        return bool(self.breaks or any(parts[:self.parts]))

    def landed(self, parts) -> str:
        """What of *parts* reached the app, its line breaks as "\n" (one
        Shift+Enter, one character for undo to backspace)."""
        text = "\n".join(parts[:self.parts])
        return text + "\n" if self.parts and self.breaks == self.parts else text


def deliver_lines(parts, put, before_break_s: float, after_break_s: float,
                  send_break=None) -> Delivered:
    """Deliver *parts* one by one with put(part), a Shift+Enter between each
    two (or send_break()), waiting *before_break_s* and *after_break_s*
    around each break.

    Stops at the first part or line break that fails: going on after a gap
    would run the later lines into the earlier ones. In a dictation, a
    password field stops it right before the part or line break that would
    go into it (refuse_password_field)."""
    done = breaks = 0
    for i, part in enumerate(parts):
        if part and not put(part):
            return Delivered(done, breaks, "part")
        done = i + 1
        if i < len(parts) - 1:
            time.sleep(before_break_s)
            if not (send_break or send_shift_enter)():
                return Delivered(done, breaks, "break")
            breaks += 1
            time.sleep(after_break_s)
    return Delivered(done, breaks, "")


def type_text(text: str) -> bool:
    """Type text, its line-break markers as Shift+Enter, or in KDE's editors
    as a pasted newline (_paste_newline). Returns True if it was actually
    typed into the focused app, False if none of it was (deliver_lines).
    Raises virtual_keyboard.StoppedPartway when a later line or a line
    break failed after earlier lines went in: told "Couldn't type the
    dictation", the user would paste it all again over them."""
    acting = focused_window.acts_as(focused_window.window_class())
    # KDE's editors get a pasted newline (_paste_newline), as Shift+Enter
    # there is Insert Smart Newline; with No Clipboard they get Shift+Enter
    # all the same, its smart newline the price of keeping off the clipboard.
    in_kde_editor = (not live.no_clipboard
                     and (acting or "").lower() in KDE_EDITOR_CLASSES_LOWER)
    lines = text.split(LINE_BREAK)
    # The line breaks there are pastes, and so is a line holding an emoji:
    # the user's clipboard is kept from the first and comes back after the
    # last, whatever the "Restore clipboard" setting. That's off so a pasted
    # dictation can be pasted again, and these pastes are only parts of one.
    with _on_this_thread(keep_clipboard=in_kde_editor and len(lines) > 1,
                         key_delay=key_delay_for(acting)):
        delivered = deliver_lines(lines, type_text_raw, 0.05, 0.05,
                                  send_break=_paste_newline if in_kde_editor else None)
    if delivered.stopped and delivered.went_in(lines):
        raise virtual_keyboard.StoppedPartway(
            f"{delivered.parts} of {len(lines)} lines",
            "a line break failed" if delivered.stopped == "break" else "a line failed")
    return not delivered.stopped


def _paste_newline() -> bool:
    """A line break in KDE's editors, where Shift+Enter is Insert Smart
    Newline: "$45", new line, "$25" came out as "$$25". A plain Enter won't
    do either, since in Kate's terminal panel it runs the line; a pasted
    newline is a plain one in both, as the paste path delivers it."""
    return paste_text("\n") if is_wayland_session() else paste_text_x11("\n")


def type_text_raw(text: str) -> bool:
    """Type *text* on TuxTalk's virtual keyboard, with the keys of the active
    layout (keyboard_layout). True only if it was typed.

    Text the layout has no keys for (an emoji, Latin text on a Ukrainian
    layout) is pasted instead, which works on any layout, unless Keystroke
    Typing (No Clipboard) is chosen (live.no_clipboard). Without a virtual
    keyboard (no access to /dev/uinput), wtype, where the desktop has one.
    Raises virtual_keyboard.StoppedPartway when the keyboard failed partway:
    some of the text is in the app, and nothing may type it again; and
    virtual_keyboard.GaveUp when typing stopped for a dictation key held
    down (send_keys). The wait after each key event is type_text's for the
    app (key_delay_for), else key_delay()."""
    from tuxtalk.output import keyboard_layout
    events = None
    try:
        events = keyboard_layout.layout_key_events(text)
    except keyboard_layout.UntypableText as e:
        layout, blocker = e.args
        if live.no_clipboard:
            # The failure notice points to Recent Dictations where it was
            # saved there, else says to say it again (notices.report_undelivered).
            logger.info(f"The {layout} keyboard layout can't type {live.loggable(blocker)}, "
                        "and Keystroke Typing (No Clipboard) doesn't paste it")
            return False
        logger.info(f"The {layout} keyboard layout can't type {live.loggable(blocker)}; "
                    "pasting instead")
        if is_wayland_session():
            return paste_text(text)
        return paste_text_x11(text)
    except OSError as e:
        # No libxkbcommon, or one older than 1.0 without the calls it needs.
        logger.error(f"Couldn't load libxkbcommon to work out the keys: {e}")
    if events is not None:
        started = time.monotonic()
        delay = this_thread.key_delay or key_delay()
        if send_keys(events, what=f"{len(text)} chars", delay_ms=delay, raise_if_partial=True):
            logger.info(f"Typed {len(text)} chars in {time.monotonic() - started:.2f}s "
                        f"({delay} ms a key event)")
            return True
    if which("wtype") and is_wayland_session():     # wtype is Wayland's alone
        return _type_with_wtype(text)
    # Not put on the clipboard instead: that would replace what the user
    # copied, unmarked for clipboard managers to keep. The failure notice
    # points to Recent Dictations where it was saved there, else says to
    # say it again (notices.report_undelivered).
    logger.error("Could not type text: no virtual keyboard, and wtype works only on Wayland")
    return False


# What wtype says when it stops before typing anything (wtype.c).
_WTYPE_BEFORE_KEYS = ("does not support", "wayland connection failed", "no seat found")


def _type_with_wtype(text: str) -> bool:
    """type_text_raw without TuxTalk's keyboard: wtype types *text*, after
    the checks the keyboard's claim makes (only into the delivery's window,
    never a password field, not after Esc, and the delivery's last check).
    False when wtype couldn't start typing; StoppedPartway once it typed
    some and failed or stalled: typing it all again would double that part.
    A Right Ctrl or Right Alt dictation key still down is waited out first,
    as send_keys does: typed under it, the letters are shortcuts."""
    before_press = modifier_hotkeys.wait_while_held(focused_window.destination)
    while before_press is not None and (wait := before_press()):
        wait()
    check = checks_before_keys()
    if check is not None:
        check()
    if this_thread.last_check is not None:
        this_thread.last_check()
    # The real exit code, so the undo buffer tracks only typed text; a
    # bounded wait, so a stalled compositor can't freeze dictation; the
    # text on stdin ("-"), as every user can read a command line. wtype
    # reads stdin in its locale's encoding, and under a C locale stops at
    # the first letter outside ASCII, dropping the rest without an error.
    proc = subprocess.Popen(["wtype", "-"], stdin=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=dict(os.environ, LC_ALL="C.UTF-8"))
    try:
        _out, err = proc.communicate(text.encode("utf-8"), timeout=WTYPE_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        # Kill and reap, so it cannot come back to life and type into
        # whatever the user has focused by then.
        proc.kill()
        proc.communicate()
        logger.error(f"wtype timed out after {WTYPE_TIMEOUT_S}s; killed the process")
        raise virtual_keyboard.StoppedPartway("wtype timed out") from None
    if proc.returncode != 0:
        message = (err or b"").decode("utf-8", "replace").lower()
        # A desktop without the virtual-keyboard protocol (GNOME), or no
        # connection or seat, stops it before the first key; any other
        # failure may come after some. Only those known reasons are logged:
        # the rest of what it says may quote a dictated character.
        before = next((said for said in _WTYPE_BEFORE_KEYS if said in message), None)
        logger.error(f"wtype exited with {proc.returncode}"
                     + (f": {before}" if before else ""))
        if before:
            return False
        raise virtual_keyboard.StoppedPartway(f"wtype exited with {proc.returncode}")
    this_thread.sends += 1      # as send_keys counts: a stop after it is partway
    return True


def send_paste_keystroke(focused_class: str | None, primary_holds_text: bool = False,
                         right_before=None) -> bool:
    """Send the paste shortcut for *focused_class*. True if it was sent.

    A terminal gets Ctrl+Shift+V (Ctrl+V is readline's quoted-insert there and
    shows nothing) and other known apps Ctrl+V. An unknown window gets
    Shift+Insert when the primary selection holds the text too: GUI toolkits
    paste the clipboard on Shift+Insert and terminals paste the primary
    selection, so it lands either way. Without that, Ctrl+V, which suits most
    apps. *right_before* as for send_keys."""
    if is_terminal_class(focused_class):
        keys = ctrl_keys("v", shift=True)
        logger.info("Paste: Ctrl+Shift+V (a terminal)")
    elif focused_class is None and primary_holds_text:
        keys = [(42, 1), (110, 1), (110, 0), (42, 0)]  # Shift+Insert (KEY_INSERT=110)
        logger.info("Paste: Shift+Insert (window unknown; clipboard and primary selection set)")
    else:
        keys = ctrl_keys("v")
        logger.info("Paste: Ctrl+V")
    if not send_keys(keys, what="paste", raise_if_partial=True, right_before=right_before):
        # The keystroke never reached the desktop: the text is sitting on the
        # clipboard but never made it into the app.
        logger.error("Paste keystroke failed — text was not inserted")
        return False
    return True


def _keeping() -> bool:
    """Whether a paste keeps the user's clipboard to put back: with
    "Restore clipboard" on, and in a dictation typed into KDE's editors
    (type_text)."""
    return live.restore_clipboard or this_thread.keep_clipboard


def _keeper(board):
    """The clipboard.ClipboardKeeper, made by the first paste that keeps the
    user's clipboard, on *board*: a session pastes on one kind for its life."""
    from tuxtalk.output import clipboard
    global _clipboard_keeper
    if _clipboard_keeper is None:
        _clipboard_keeper = clipboard.ClipboardKeeper(board)
    return _clipboard_keeper


def restore_clipboard_now() -> None:
    """Before the service exits: put the user's clipboard back now if a
    restore is still pending (clipboard.ClipboardKeeper.restore_now)."""
    if _clipboard_keeper is not None:
        _clipboard_keeper.restore_now()


def paste_text_x11(text: str) -> bool:
    """Paste on an X11 session, for text the keyboard layout can't type.

    paste_text needs wl-copy, which only talks to Wayland. Here the service
    puts the text on the X11 clipboard through its own GTK loop and then sends
    the same paste keystroke. It's only the fallback for untypable text
    (Latin words on a Ukrainian layout, an emoji); ordinary X11 dictation is
    still typed. The user's clipboard comes back afterwards as in
    paste_text (_keeping). True only if the text reached the app.
    """
    from tuxtalk.output import x11_clipboard
    keeper = _keeper(x11_clipboard.X11Board) if _keeping() else None
    if keeper is not None:
        keeper.before_paste()
    if not x11_clipboard.offer_dictation(text):
        # The clipboard never changed: only an earlier dictation's restore,
        # called off by before_paste(), is left to do.
        logger.error("X11 paste: couldn't put the text on the clipboard; nothing was inserted")
        if keeper is not None:
            keeper.paste_failed()
        return False
    try:
        time.sleep(0.08)    # let the selection settle before the app asks for it
        return send_paste_keystroke(focused_window.acts_as(focused_window.window_class()),
                                    right_before=x11_clipboard.reads_from_now)
    finally:
        if keeper is not None:
            keeper.after_paste(text)


def _wl_copy_dictation(text) -> bool:
    """Put *text* on the clipboard with wl-copy and wait until it holds it:
    False when it doesn't, so nothing is pasted. --sensitive keeps the
    dictation out of clipboard managers' history (Klipper saves every entry
    to disk) where wl-copy supports it.

    Its stderr goes to a file, not a pipe: the copy wl-copy leaves serving
    the clipboard keeps stderr open, and reading a pipe to its end would
    wait for that copy to quit."""
    from tuxtalk.output import clipboard
    with tempfile.TemporaryFile() as errors:
        proc = subprocess.Popen(clipboard.wl_copy_command(), stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, stderr=errors)
        try:
            return _hand_to_wl_copy(proc, text, errors)
        finally:
            # Only a wl-copy that never finished handing off is still ours to
            # stop, and reaped: let go, it would set the clipboard after the
            # paste was given up. The background copy serving it is not ours.
            if proc.poll() is None:
                proc.kill()
                proc.wait()


_WL_COPY_REASONS = ("failed to connect to a wayland server", "does not seem to support",
                    "does not support", "no seat")


def _hand_to_wl_copy(proc, text, errors):
    """Give *text* to the wl-copy process *proc*, whose stderr is the file
    *errors*, and wait until the clipboard holds it: False when it doesn't."""
    # wl-copy forks a background copy to serve the clipboard once the
    # compositor has accepted the selection, and the process we started then
    # exits 0. Until it exits the clipboard may still hold the old contents,
    # and pasting would insert those. The time limit covers the writing too:
    # a wl-copy that stopped reading would hold a long dictation's write.
    try:
        proc.communicate(text.encode("utf-8"), timeout=WL_COPY_READY_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        logger.error(f"wl-copy did not set the clipboard within "
                     f"{WL_COPY_READY_TIMEOUT_S}s — skipping paste")
        return False
    if proc.returncode != 0:
        errors.seek(0)
        # Only a reason known by its words is logged, as for wtype: the rest
        # of what it printed may quote the dictation.
        said = errors.read(400).decode(errors="replace").lower()
        reason = next((known for known in _WL_COPY_REASONS if known in said), "reason unknown")
        logger.error(f"wl-copy failed (exit {proc.returncode}): {reason} — "
                     "clipboard not set, skipping paste")
        return False
    return True


def _send_paste(text, keeping, through_shell):
    """With the clipboard set, the paste key. Where the window is unknown the
    primary selection gets the text too, so the key works in a terminal as
    well, unless the paste replaces a selection (over_selection).
    *keeping*: the user's clipboard is being kept to put back.
    *through_shell*: GNOME Shell set the clipboard (clipboard.copy_in_shell)
    and may set the primary selection too, so no wl-copy window has the
    focus to give back, unless wl-copy sets the primary selection after all."""
    from tuxtalk.output import clipboard
    focused_class = focused_window.acts_as(focused_window.window_class())
    primary_holds_text = False
    focus_away = not through_shell
    if focused_class is None and not this_thread.over_selection:
        if keeping:
            _clipboard_keeper.before_primary()
        primary_holds_text = through_shell and clipboard.copy_in_shell(
            text, True, WL_COPY_READY_TIMEOUT_S)
        if not primary_holds_text:
            primary_holds_text = clipboard.copy_to_primary(text, WL_COPY_READY_TIMEOUT_S)
            focus_away = True
        if keeping and primary_holds_text:
            _clipboard_keeper.on_primary(text)
    if focus_away and desktop_detect.is_gnome():
        time.sleep(WL_COPY_FOCUS_BACK_S)
    keystroke_start = time.monotonic()
    if not send_paste_keystroke(focused_class, primary_holds_text):
        return False
    logger.info(f"TIMING: paste keystroke took {time.monotonic() - keystroke_start:.3f}s")
    time.sleep(0.05)        # for the paste to register
    return True


def _set_in_shell(text, keeping):
    """Whether GNOME Shell put *text* on the clipboard for this paste
    (clipboard.shell_may_set says when it may). Not while the clipboard is
    *keeping*: it's read and put back with wl-paste and wl-copy, whose
    windows take the focus anyway, so the paste key must wait for it as it
    does after wl-copy."""
    from tuxtalk.output import clipboard
    return (not keeping and clipboard.shell_may_set()
            and clipboard.copy_in_shell(text, False, WL_COPY_READY_TIMEOUT_S))


def paste_text(text: str) -> bool:
    """Wayland paste: put *text* on the clipboard (through TuxTalk's extension
    on GNOME, else with wl-copy), then send the paste keystroke
    (send_paste_keystroke picks Ctrl+V, Ctrl+Shift+V or Shift+Insert), and
    put the user's clipboard back afterwards where it's kept (_keeping).

    Returns True only when the text actually reached the focused app: the undo
    buffer records it, and a paste over an unset clipboard would insert
    whatever the user copied earlier. *text* must not contain §SHIFT_ENTER§.
    """
    # wl-copy talks to a Wayland compositor. On an X11 login it fails instantly,
    # and firing Ctrl+V anyway pastes the previous clipboard contents.
    if not is_wayland_session():
        logger.info("Paste unavailable: not a Wayland session — falling back to typing")
        return False

    if not which("wl-copy"):
        logger.info("Paste unavailable: wl-copy isn't installed, typing instead")
        return False
    try:
        paste_start = time.monotonic()
        logger.info(f"TIMING: Starting paste operation for {len(text)} chars")
        # Optionally keep what the user had copied, to put back afterwards
        # (issue #7). Off by default: a dictation left on the clipboard can
        # be re-pasted if it landed in the wrong window.
        from tuxtalk.output import clipboard
        keeping = _keeping()
        if keeping:
            _keeper(clipboard.WaylandBoard).before_paste()
        handed_off = False
        try:
            through_shell = _set_in_shell(text, keeping)
            if not through_shell and not _wl_copy_dictation(text):
                return False
            handed_off = True
            setter = "GNOME Shell" if through_shell else "wl-copy"
            set_time = time.monotonic() - paste_start
            logger.info(f"TIMING: {setter} set the clipboard in {set_time:.3f}s")
            if not _send_paste(text, keeping, through_shell):
                return False
            total_paste_time = time.monotonic() - paste_start
            logger.info(f"TIMING: Total paste operation time: {total_paste_time:.3f}s")
            return True
        finally:
            # Restore even after a failed paste, so the user's clipboard
            # isn't lost either way. A clipboard never set may still hold
            # an earlier paste, whose restore before_paste() called off.
            if keeping and handed_off:
                _clipboard_keeper.after_paste(text)
            elif keeping:
                _clipboard_keeper.paste_failed()
    except (virtual_keyboard.StoppedPartway, virtual_keyboard.GaveUp):
        raise       # the paste may have happened, or must not: nothing may deliver it now
    except Exception as e:
        logger.error(f"Paste injection failed: {error_without_words(e)}")
    return False


def send_backspaces(count: int) -> bool:
    """Send *count* backspace keypresses. True only if they were delivered.

    The caller updates the undo buffer from this result, so a wrong answer here
    desynchronises the buffer from the document and the next undo eats the
    user's own writing. Raises virtual_keyboard.StoppedPartway when the
    keyboard failed after some of the backspaces had already landed.
    """
    if count <= 0:
        return True
    # KEY_BACKSPACE = 14, pressed and released once per character.
    try:
        return send_keys([(14, 1), (14, 0)] * count, what=f"{count} backspaces",
                         delay_ms=key_delay(), raise_if_partial=True)
    except virtual_keyboard.GaveUp:
        return False        # none sent, and there's no other way to send them


def nav_keycode(name: str) -> int:
    """The key code for a key name of send_chords: a letter (Ctrl+A) is
    looked up on the active layout, as Ctrl shortcuts are matched by letter."""
    if name in KEY_CODES:
        return KEY_CODES[name]
    from tuxtalk.output.keyboard_layout import shortcut_keycode
    return shortcut_keycode(name.lower())


def send_chords(chords, claim=None) -> bool:
    """Press [(modifiers, key)] in order. Consecutive keys with the same
    modifiers share one press of them (Shift held once across forty Lefts,
    not pressed forty times), which halves the events and never leaves a
    modifier flapping. True only if they were delivered. *claim* is
    virtual_keyboard.send's."""
    events = []
    held = ()
    for mods, key in list(chords) + [((), None)]:
        if tuple(mods) != held:
            events += [(nav_keycode(m), 0) for m in reversed(held)]
            events += [(nav_keycode(m), 1) for m in mods]
            held = tuple(mods)
        if key is not None:
            code = nav_keycode(key)
            events += [(code, 1), (code, 0)]
    return send_keys(events, what=f"{len(chords)} navigation keys", delay_ms=key_delay(),
                     claim=claim)


def send_scroll(clicks: int) -> bool:
    """Turn the wheel *clicks* notches, up when positive, with the checks of
    the delivery on this thread (only_into, Esc) and the wait for a Ctrl held
    down (send_keys). True when it was sent. Only
    the virtual keyboard turns a wheel: the Flatpak's voice commands are off,
    so the libei backend never gets here."""
    try:
        return virtual_keyboard.scroll(clicks, key_delay(), _delivery_claim(None),
                                       modifier_hotkeys.wait_while_held(focused_window.destination))
    except virtual_keyboard.GaveUp:
        return False


def send_only_into(where, send):
    """*send*(), a call of the output backend, with its keys going only into
    *where*, the look the command was checked against (only_into): True when
    they went in, "moved" when another window had the focus by the time they
    would have, "cancelled" when Esc stopped them (said already: the caller
    says nothing more), else False."""
    try:
        with only_into(where):
            if send():
                return True
    except virtual_keyboard.GaveUp as stop:
        # The portal's way of saying it (output_backends._with_session).
        return stop.reason if stop.reason in ("moved", "cancelled") else False
    # The virtual keyboard's: it doesn't say why nothing was sent.
    if esc_cancelled():
        return "cancelled"
    return "moved" if focused_window.changed(where, focused_window.look()) else False


def send_copy_keystroke(claim=None) -> bool:
    """Ctrl+C. Terminals never get here (voice_edit.transcribe_and_edit turns them away:
    Ctrl+C would stop the running program). True if it was sent. *claim* is
    virtual_keyboard.send's."""
    return send_keys(ctrl_keys("c"), what="copy", claim=claim)


_FORMAT_LETTERS = {"bold": "b", "italic": "i", "underline": "u"}


def send_format_shortcut(kind: str, claim=None) -> bool:
    """Ctrl+B, Ctrl+I or Ctrl+U, on the key that is that letter on the user's
    keyboard layout. Sent only to word processors (voice_edit_rules).
    *claim* is virtual_keyboard.send's."""
    return send_keys(ctrl_keys(_FORMAT_LETTERS[kind]), what=kind, claim=claim)
