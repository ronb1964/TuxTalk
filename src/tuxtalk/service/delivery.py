"""Putting a finished dictation into the focused window: paste or type, as
the window and the settings call for, with line breaks that don't send a
chat message (Shift+Enter) and never into a password field. The outcome
("ok", "partial", "failed", "password_field") says how much arrived, or
what stopped it before its first key ("moved", "key_held", "keys_down",
"cancelled" for Esc; for words fitted to a sentence, "elsewhere" where
another window may have the focus, and "terminal_panel" for a line break
in them where Kate's or Dolphin's terminal panel has it), and the undo
buffer holds only what did. Then what goes in after it: more typed onto
it, a key pressed after it, and the automatic send's Enter, and the end of
what was typed taken back (a correction across a pause, a mark said on its
own)."""
import os
import re
import time
from typing import NamedTuple

from tuxtalk.service import (
    delivery_notices,
    dictation_worker,
    last_dictation,
    send_countdown,
)
from tuxtalk.desktop import focused_window
from tuxtalk.hotkeys import modifier_hotkeys
from tuxtalk.output import (
    keyboard_output,
    backends as output_backends,
    virtual_keyboard,
)
from tuxtalk.service import live_settings as live
from tuxtalk.ui import notify as notify_module
from tuxtalk.service import recording_state as rs
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.text.normalize import LINE_BREAK
from tuxtalk.desktop.window_classes import (
    KDE_EDITOR_CLASSES_LOWER, has_terminal_panel, is_desktop_shell, tab_may_send)

logger = setup_logger(__name__)


def without_line_breaks(text: str) -> str:
    """*text* with each run of line breaks a single space."""
    # \r too: a snippet saved with Windows line endings, and a terminal
    # without bracketed paste takes a pasted carriage return as Enter.
    return re.sub(r"[ \t]*(?:" + re.escape(LINE_BREAK) + r"|\r\n|\r|\n)+[ \t]*", " ", text)


def line_breaks_for(text: str, window_class) -> str:
    """*text* ready to go into *window_class*. In a terminal every line
    break becomes a space, typed or pasted: typed, Shift+Enter is Enter
    there, and pasted, a newline is text only to programs that ask for
    bracketed paste. Either way the half-dictated command would run. From
    KDE's desktop line breaks become spaces too: the keys land in the last
    real window (wl-copy hands the focus back), which may be a terminal."""
    joined = without_line_breaks(text)
    # Only with a line break to change is a window the desktop can't name
    # asked about: that goes over the accessibility bus.
    if joined == text or not (is_desktop_shell(window_class)
                              or focused_window.is_terminal(window_class)):
        return text
    logger.info("Into a terminal, or from KDE's desktop: line breaks become spaces")
    return joined


class _KeptTo:
    """The check right before each line, line break and paste key of text
    fitted to the cursor of the window *made_for* (a look; keyboard_output.
    only_where), after the clipboard is ready, as wl-copy can hand the focus
    from the desktop back to a terminal: GaveUp("elsewhere") before the
    first where another window may have the focus (focused_window.Held),
    GaveUp("terminal_panel") for a line break spoken in *text* where the focus is in
    Kate's or Dolphin's terminal panel now, and GaveUp("moved") for another
    window once a check passed. *seen*: a look at the window as the
    delivery began, held too where it tells the window (focused_window.
    Held.matches), and where it tells another, the first check refuses. The
    window is looked at once more after the password field question
    (still). A check is asked again before a key held back (a dictation key
    still down), and the focus may move meanwhile: keys stop there too, as
    "moved", never typed again from the start."""

    def __init__(self, made_for, seen=None, text: str = ""):
        self._held, self._passed = focused_window.Held(made_for), False
        self._lines = LINE_BREAK in text or "\n" in text
        self._moved = (seen is not None and focused_window.told_apart(seen)
                       and self._held.matches(seen) is False)

    def __call__(self) -> None:
        self._check(focused_window.quick_look()[0],
                    "Fitted for another window than has the focus now")

    def still(self) -> bool:
        """After the password field question: the window must still be the
        one held, and a line break in the text not go into a terminal panel:
        a click into another window, or into Kate's or Dolphin's terminal
        panel, while it was asked. One
        quick look, with no second one to confirm a new source by: waiting
        here would leave the password answer stale. True where the look
        took longer than the question may (a busy tray, the terminal panel
        asked again), so the password field is asked once more
        (keyboard_output). Where only a source not held yet names it (X11,
        for a tray slow just then), a full look tells, and the question is
        asked again too. From here the window's sources are settled."""
        now, slow = focused_window.quick_look()
        if self._held.unconfirmed(now):
            now, slow = focused_window.look(), True
        # Checked right before the question: a window known to be another
        # now opened meanwhile (a popup), and gets nothing, not the words as
        # heard; one only a new source names may be the same.
        self._passed = self._passed or self._held.known_elsewhere(now)
        self._check(now, "The focus moved while the password field was asked about",
                    confirm=False)
        self._passed = True
        self._held.settle()
        return slow or self._lines and has_terminal_panel(now[0])

    def _check(self, now, why: str, confirm: bool = True) -> None:
        if self._moved or self._held.matches(now, confirm) is False:
            self._refuse(why)
        if self._lines and focused_window.in_terminal_panel(now, self._held) is True:
            logger.info("A spoken line break would go into a terminal panel now")
            raise virtual_keyboard.GaveUp("terminal_panel")

    def _refuse(self, why: str):
        logger.info(why)
        raise virtual_keyboard.GaveUp("moved" if self._passed else "elsewhere")


def determine_injection_method(injection_mode: str) -> tuple[str, str]:
    """("type" or "paste", the reason, for the log) for this dictation, from
    the *injection_mode* setting: "type", "type_only" (typed, and
    keyboard_output keeps it off the clipboard), "paste" or "auto". Auto
    pastes on Wayland, with the paste keys picked for the focused window
    (Ctrl+Shift+V in a terminal), and types on X11. In a Flatpak, and with
    No Clipboard on, every dictation is typed."""
    # Inside a Flatpak, clipboard-paste needs wl-copy (not bundled) and the libei
    # output backend types directly — always type, never attempt paste.
    if os.environ.get("FLATPAK_ID"):
        return ("type", "Flatpak: libei typing")
    # The live setting, not only the dictation's own copy of it: No Clipboard
    # turned on while this one was transcribed holds for it too.
    if live.no_clipboard:
        return ("type", "Keystroke Typing (No Clipboard)")

    # If not auto mode, use user's choice directly
    if injection_mode.lower() != "auto":
        mode = "paste" if injection_mode.lower() == "paste" else "type"
        return (mode, f"User selected {mode} mode")

    # Pasting needs wl-copy, which only talks to a Wayland compositor. On X11
    # every paste would fail and fall back to typing anyway.
    if not keyboard_output.is_wayland_session():
        return ("type", "Auto: not a Wayland session, typing")
    return ("paste", "Auto: paste")


def plan_line_breaks(text: str, one_paste: bool) -> list[str]:
    """How to deliver *text*'s line breaks: the chunks to paste, in order.
    One chunk (*one_paste*, KDE's editors) is one paste with real newlines
    in it: Shift+Enter there is Insert Smart Newline, which copies the
    symbols the line above starts with, and a plain Enter would run in
    Kate's terminal panel. More than one means paste each with Shift+Enter
    between, as everywhere else: in a chat box like Claude Desktop's, a
    pasted newline sends the message. A terminal gets no line breaks at all
    (line_breaks_for)."""
    normalised = text.replace("\n", LINE_BREAK)
    if one_paste:
        return [normalised.replace(LINE_BREAK, "\n")]
    return normalised.split(LINE_BREAK)


def inject_text(text: str, injection_mode: str, one_block: bool = False, into=None,
                message=None, fitted_for=None, replacing: bool = False) -> str:
    """Insert *text* into the active app (deliver_text), then remember the
    window it landed in, for undo, "fix that word" and select and move.
    *into*, a look taken earlier, is the only window it may go into: "moved"
    when another has the focus by the time it would, or, *replacing* text
    taken back there, unless it's confirmed to be that one. Words of *message*
    (recording_state.Message) are added to it, with where they went, for an
    automatic Enter or a key said after them (_note_where_it_went).
    *fitted_for*: the window (a look) whose cursor *text* was fitted to: its
    keys go only there, all into one window, and a line break in it not into
    a terminal panel (_KeptTo); "elsewhere" or "terminal_panel" when they can't by
    the first, and nothing went in.
    """
    before = focused_window.destination()
    if message is not None and before.password:
        message.password_seen = True    # the full check found it, whatever comes of the words
    sends_before, landed = keyboard_output.this_thread.sends, None
    # deliver_text takes the window for this text's before its first key.
    kept_window = (rs.state.last_inserted_window, rs.state.last_inserted_where)
    try:
        # Checked again right before each line, line break and paste key,
        # after the waits for the paste (wl-copy) or a dictation key held
        # (keyboard_output.send_keys), and so is the password field.
        kept = _KeptTo(fitted_for, before[:2], text) if fitted_for else None
        with (keyboard_output.delivering(into, before[:2], replacing),
              keyboard_output.only_where(kept, still=kept and kept.still)):
            if into is not None:
                focused_window.claim_into(into, before, replacing)
            outcome = deliver_text(text, injection_mode, one_block, where=before)
    except (virtual_keyboard.StoppedPartway, virtual_keyboard.GaveUp) as stop:
        typed_some = keyboard_output.this_thread.sends != sends_before
        outcome = _delivery_stopped(stop, typed_some=typed_some)
        if outcome in ("cancelled", "terminal_panel", "elsewhere"):
            # Nothing typed: the text before is where it was, and undo of it
            # must not reach into the window this one would have gone to.
            rs.state.last_inserted_window, rs.state.last_inserted_where = kept_window
        if outcome in ("terminal_panel", "elsewhere"):
            return outcome      # the caller types the words as said, or unfitted
    except Exception:
        # Any of it may be in the app: undo mustn't count on the dictation
        # before, nor a voice move on where the cursor was. The caller
        # reports it.
        forget_typed()
        raise
    if outcome in ("ok", "partial"):
        landed = _note_where_it_went(before, outcome)
    if message is not None:
        # Words that may be in the app make it the last dictation, which
        # "fix that word" works on; refused before its first key, the
        # dictation before stays the last.
        if outcome not in GAVE_UP_UNTYPED and not (outcome == "password_field"
                                                    and before.password):
            last_dictation.becomes_last(message)
        message.add(outcome, landed)
    return outcome


def _note_where_it_went(before, outcome: str):
    """After words went in (*outcome* "ok" or "partial"), with the focus
    *before* them (a destination): the window that has them, for undo and
    "select that", and where an automatic Enter may go (send_countdown.landed;
    None for part of the words). Looked at again, as the report before can
    be out of date: on KDE, a click on the desktop reports plasmashell, and
    wl-copy's clipboard window hands the focus back to the last real window,
    where the text lands and "delete last sentence" must work, though no
    automatic Enter follows (a move as the words went in can't be told from
    the user switching). From any other window, a move means the user
    switched (another KWrite document): which window has the words can't be
    told, so undo and "select that" count on none."""
    after = typed_in = focused_window.look()
    if focused_window.changed(before, after) and not is_desktop_shell(before.wm_class):
        logger.info("The focus moved to another window as the text went in: undo won't "
                    "count on it")
        forget_typed()
        typed_in = (None, before.window)
    if typed_in[0]:
        last = rs.state.last_inserted_window
        if last and typed_in[0].casefold() != last.casefold():
            logger.info("The text went to a different app from the last dictation")
        rs.state.last_inserted_window = typed_in[0]
    rs.state.last_inserted_where = (rs.state.last_inserted_window, typed_in[1])
    return send_countdown.landed(before, after) if outcome == "ok" else None


def deliver_text(text: str, injection_mode: str, one_block: bool = False, *, where) -> str:
    """Paste or type *text* into the active app, as determine_injection_method
    decides, typing whatever a failed paste could not deliver. "ok" (all of
    it arrived), "partial" (some chunks did, then it stopped), "failed" (none
    did) or "password_field": the caller tells the user about all but "ok".

    *where* (focused_window.destination, asked right before) says whether
    the focus moved into a password field since the text was made.
    *one_block* (voice editing) pastes text with line breaks in one go, real
    newlines and all: line by line, an editor continues each "- " list line
    and the dashes pile up. Typed, every line break is Shift+Enter, since a
    plain Enter would send a chat message.
    """
    # inject_text checks again right before each line, line break and paste
    # key (keyboard_output.refuse_password_field); nothing closes the
    # milliseconds between the last answer and the keys after it.
    if where.password:
        return "password_field"
    # Which window this text goes into, so select and move by voice only
    # trusts "what I just said" in that same window.
    rs.state.last_inserted_window = focused_class = where.wm_class
    if tab_may_send(focused_class) or is_desktop_shell(focused_class):
        # A tab as four spaces, however it goes in: a real Tab moves the
        # focus from Claude Desktop's box to the Send button, and the next
        # space typed sends the message. On KDE's desktop the keys land in
        # the last real window, which may be that one.
        text = text.replace("\t", "    ")
    # A line break pasted into a terminal is held as text only where the
    # program there asks for bracketed paste (modern bash and zsh); an older
    # one over ssh, dash or Python's prompt runs the half-said command.
    acting = focused_window.acts_as(focused_class)
    text = line_breaks_for(text, acting)
    actual_mode, reason = determine_injection_method(injection_mode)
    injection_start = time.monotonic()

    use_paste = (actual_mode == "paste")
    logger.info(f"Injection mode: configured={injection_mode!r}, actual={actual_mode!r}, "
                f"reason={reason}")

    # Tracks whether text actually reached the focused app. Only a confirmed
    # injection updates the undo buffer; otherwise a later "undo last word"
    # would backspace characters the user's document never received.
    inject_ok = True
    if use_paste and not one_block and (LINE_BREAK in text or "\n" in text):
        outcome = _paste_in_parts(text, acting)
        if outcome is not None:
            return outcome
    elif not (use_paste and _paste_whole(text, injection_start)):
        text, inject_ok = _type_all(text, injection_start)

    return _remember_delivered(text, inject_ok)


def forget_typed() -> None:
    """Forget what undo, "select that" and the next dictation's capital
    count on: what's in the app since the last delivery isn't known."""
    rs.state.last_inserted_text = ""
    rs.state.continue_mid_sentence = False
    rs.state.nav_context = None
    last_dictation.forget_shown()


class Erased(NamedTuple):
    """What erase_typed took back: from *where*, a look, the only window
    what goes in its place may go into, and all of it (*whole*) or only
    part, where the backspaces stopped (another window took the focus)."""
    where: tuple
    whole: bool


# The notice when erase_typed stops partway, for each *what* it's given.
_STOPPED_PARTWAY = {
    "Correction across a pause": tr("Correction across a pause stopped partway"),
    "Fitting the mark": tr("Fitting the mark stopped partway"),
}


def erase_typed(text: str, what: str = "Correction across a pause", read_in=None):
    """Backspace over *text*, the end of the text before the cursor: the
    phrase before the pause, just typed, or what a mark said on its own goes
    in place of (pipeline._join_said_mark). An Erased, whose window is the
    only one what takes its place may go into (inject_text's *into*), as
    said where the backspaces stopped partway; None when it can't be done
    safely, and then nothing more is erased.
    *what* names the change in the log and the notification. *read_in*: the
    look *text* was read from the app in; then the focus must still be
    there, else in the window the last dictation went to, by its id where
    that was known (focused_window.confirmed)."""
    where = focused_window.look()
    known = read_in if read_in is not None else rs.state.last_inserted_where
    if (read_in is None and keyboard_output.not_where_typed(where[0], where)
            or known is not None and not focused_window.confirmed(known, where)):
        logger.info(f"{what} skipped: the text is in another window")
        return None
    # Time enough since the text was read (the AI that found a correction,
    # the app's own answer) to click into a password field of the same window.
    if focused_window.is_password():
        logger.info(f"{what} skipped: a password field has the focus")
        return None
    # Only into the window checked here and never a password field, as a
    # dictation's keys: the Flatpak's portal can take a while to get its
    # keyboard ready, and a Right Ctrl dictation key held makes them wait,
    # time enough to click into another document, whose text they'd delete.
    try:
        with keyboard_output.delivering(where, where, replacing=True, erasing=True):
            deleted = output_backends.output_backend().backspaces(len(text))
    except virtual_keyboard.GaveUp as stop:
        logger.info(f"{what} skipped before its backspaces: {stop.reason}")
        return None
    except virtual_keyboard.StoppedPartway:
        logger.error(f"{what} stopped partway; typing as said, only into that window")
        forget_typed()
        notify_module.notify(_STOPPED_PARTWAY[what], tr("Check the text before it."))
        return Erased(where, False)
    if deleted:
        last_dictation.trim_shown(text, len(text))
        # A voice move's place in the text (nav_context) was in what's gone.
        # Not forget_typed(): the rest on screen is known (trim_shown), and
        # the text typed next continues the sentence as before.
        rs.state.last_inserted_text, rs.state.nav_context = "", None
    return Erased(where, True) if deleted else None


def erase_before_mark(tail: str, read_in, as_read):
    """Backspace over *tail*, the end of the text before the cursor as read
    in the window *read_in* (a look), for the mark that goes in its place:
    erase_typed's answer, or None with text selected, or where the app
    doesn't say. The first Backspace would delete the selection instead:
    typing replaces it. *as_read*(), whether the text at the cursor is still
    the one read, is asked last, right before the first Backspace: what the
    user typed while the selection and the password field were asked about
    would go instead of *tail*."""
    if not tail or focused_window.has_selection() is not False:
        return None

    def still() -> bool:
        if not as_read():
            logger.info("The text before the cursor changed: nothing is taken back")
            raise virtual_keyboard.GaveUp("text_changed")
        return False        # asking the password field again would take that time again
    with keyboard_output.only_where(None, still=still):
        return erase_typed(tail, "Fitting the mark", read_in=read_in)


def press_key_now(key: str, why: str, claim=None) -> bool:
    """A real "ENTER" or "TAB" after a dictation (commands/key_commands.py): Enter
    sends a chat message, runs a command or submits a form; Tab moves on to
    a form's next box. Undo can't reach what's behind either; the caller
    forgets the dictation once it's pressed (press_key). Not pressed, a key
    stuck down says so (an automatic send says it its own way), and Esc
    said so itself (keyboard_output.until_cancelled). *claim* can still
    stop it right before it goes down (send_countdown)."""
    time.sleep(0.05)   # let the app take in the typed text first
    if not output_backends.output_backend().press_keys([((), key)], claim=claim):
        if keyboard_output.esc_cancelled():
            return False
        logger.warning(f"{key.title()} not pressed ({why})")
        if claim is None and modifier_hotkeys.stuck():
            notify_module.notify(*delivery_notices.key_not_pressed(key))
        return False
    logger.info(f"Pressed {key.title()} ({why})")
    return True


def press_key(key: str, why: str, claim=None) -> bool:
    """press_key_now, and the dictation behind the key forgotten
    with it, in one step on the dictation worker. An automatic send's Enter
    comes from a timer thread: pressed there, it could go down between a
    delivery's checks and its keys, and the forgetting take a dictation
    typed after it. From another thread it waits its turn, after what the
    worker is typing; a tap meanwhile still holds the send (*claim*)."""
    def press_and_forget():
        pressed = press_key_now(key, why, claim=claim)
        if pressed:
            last_dictation.forget_after_key(key, why)
        return pressed
    return dictation_worker.call(press_and_forget)


def send_automatically(space: str, injection_mode: str, message) -> None:
    """"Send each dictation automatically": Enter where *message* went
    (send_countdown). Held when a newer recording has begun since, as a
    press of the hold key during the countdown holds it: what's said there
    is added to this message and sent at its end. A newer one that was
    only a tap (or heard nothing, or its microphone didn't open) is over
    already: that's said, and the space left off goes in now, unless its
    key is still down; then it goes in when the key comes up (hotkeys)."""
    if send_countdown.send_automatically("Send each dictation automatically is on", message,
                                         press_key, type_onto_dictation, space,
                                         injection_mode):
        newer = rs.state.current.message
        if (newer.cancelled and not rs.state.is_recording
                and send_countdown.say_held_for(newer.serial)):
            send_countdown.give_back_space()


# inject_text's outcomes that are sure nothing was typed: it gave up before the
# first key (_delivery_stopped). "failed" may follow some of it (wtype timing
# out), and "password_field" earlier lines.
GAVE_UP_UNTYPED = frozenset({"moved", "key_held", "keys_down", "cancelled", "terminal_panel",
                             "elsewhere"})


def type_onto_dictation(text: str, injection_mode: str, into=None) -> str:
    """Type *text* right after the dictation, keeping undo's record of it
    whole; inject_text's outcome, and *into* is its. When none of it went
    in (a space refused because the focus moved), the dictation is in the
    app as it was, and so is everything that remembers it."""
    last = rs.state.last_message
    kept = (rs.state.last_inserted_text, rs.state.continue_mid_sentence, rs.state.nav_context,
            last.shown, rs.state.last_inserted_window, rs.state.last_inserted_where)
    outcome = inject_text(text, injection_mode, into=into)
    if outcome == "ok" and rs.state.last_inserted_text:  # else forgotten: the focus moved
        rs.state.last_inserted_text = kept[0] + text
    elif outcome in GAVE_UP_UNTYPED:
        # The window too: typing takes it for the dictation's before the first key.
        (rs.state.last_inserted_text, rs.state.continue_mid_sentence, rs.state.nav_context,
         last.shown, rs.state.last_inserted_window, rs.state.last_inserted_where) = kept
    return outcome


def _delivery_stopped(stop, typed_some: bool) -> str:
    """The outcome of a delivery that *stop* ended early, after forgetting
    what undo, "select that" and the next dictation's capital count on: the
    reason "password_field" (refuse_password_field: the lines before it are
    in the app untracked); StoppedPartway, an unknown part of the text in
    the app, which typing again would double; or GaveUp: a Right Ctrl or
    Right Alt dictation key stayed down, the window changed while typing
    waited (modifier_hotkeys, claim_into), Esc (refuse_cancelled), or a
    fitted text's window or its line breaks don't fit (_KeptTo). Typing
    another way (wtype, the clipboard) would do what the wait prevents.
    *typed_some*: the virtual keyboard sent earlier lines (the portal's
    aren't counted: it raises StoppedPartway). Esc or fitted text refused
    before the first key leaves the app, and what undo knows of it, as it was."""
    untyped = isinstance(stop, virtual_keyboard.GaveUp) and not typed_some
    if stop.reason in ("cancelled", "terminal_panel", "elsewhere") and untyped:
        return stop.reason          # logged where it gave up
    forget_typed()
    if stop.reason == "password_field":
        return "password_field"     # logged where it gave up
    if untyped:
        return stop.reason          # logged where it gave up
    if stop.reason:
        logger.warning(f"Typing stopped partway through the dictation ({stop.reason})")
    else:
        logger.error("The virtual keyboard stopped partway through the dictation")
    return "partial"


def _paste_whole(text, injection_start):
    """Paste *text* in one go; True if it went in."""
    if not keyboard_output.paste_text(text):
        return False
    injection_time = time.monotonic() - injection_start
    logger.info(f"Text injected via paste: {len(text)} chars in {injection_time:.2f}s")
    if injection_time > 1.0:
        logger.warning(f"Paste injection slow: {injection_time:.2f}s")
    return True


def _remember_delivered(text, inject_ok):
    """Keep what was delivered for undo, and return the outcome."""
    # Track injected text for undo — but ONLY when injection actually
    # succeeded. Line-break markers are stored as '\n' (one keystroke on
    # screen = one character in the buffer) so undo backspace counts stay in
    # sync with what was typed. A failed typing run may have typed part of
    # the text before it stopped, so the buffer matches neither this
    # dictation nor the last one: empty it, and undo then deletes nothing.
    if inject_ok:
        rs.state.last_inserted_text = text.replace(LINE_BREAK, "\n")
        logger.debug(f"Kept {len(rs.state.last_inserted_text)} chars for undo")
    else:
        rs.state.last_inserted_text = ""
        logger.warning("Injection failed — undo buffer cleared")
    return "ok" if inject_ok else "failed"


def _paste_part(part) -> bool:
    """Paste one part of a hybrid paste, then give it a moment to land."""
    logger.info(f"Pasting a part: {len(part)} chars")
    if not keyboard_output.paste_text(part):
        return False
    time.sleep(0.08)
    return True


def _paste_in_parts(text, focused_class):
    """Smart hybrid paste: text with line breaks pasted part by part with
    Shift+Enter between, and whatever a failed paste couldn't deliver typed.
    None when the paste put all of it in, else the outcome of typing the rest
    or where it stopped."""
    # KDE's editors get one chunk carrying real newlines (plan_line_breaks);
    # a terminal's text has none left (line_breaks_for).
    parts = plan_line_breaks(text, (focused_class or "").lower() in KDE_EDITOR_CLASSES_LOWER)
    logger.info(f"Smart hybrid mode: {len(parts)} part(s)")
    delivered = keyboard_output.deliver_lines(parts, _paste_part, 0, 0.05)
    if not delivered.stopped:
        logger.info(f"Smart hybrid paste completed: {len(parts)} chunks")
        return None
    # Only the rest is typed: delivering the whole text again would
    # duplicate the chunks that landed, which undo can't clean up.
    if delivered.stopped == "part":
        logger.warning(f"Paste failed on part {delivered.parts + 1}; will type the remainder")
    else:
        logger.warning(f"Line break failed after part {delivered.parts}; "
                       "will type the remainder")
    return _type_rest(parts, delivered)


def _type_rest(parts, delivered):
    """Type the parts a hybrid paste stopped before, with the line break
    that failed first when that's where it stopped: the outcome, with what
    went in kept for undo."""
    remainder = ((LINE_BREAK if delivered.stopped == "break" else "")
                 + LINE_BREAK.join(parts[delivered.parts:]))
    # A KDE editor's single chunk carries real newlines, typed as line
    # breaks again. The window is asked anew: if a terminal has the focus
    # by now, line_breaks_for turns them into spaces there.
    remainder = line_breaks_for(remainder.replace("\n", LINE_BREAK),
                                focused_window.acts_as(focused_window.window_class()))
    if not output_backends.output_backend().type_text(remainder):
        # The chunks before the failure reached the document, and so did
        # the line break after the last of them unless that break is what
        # failed. Recording only those makes undo delete too little rather
        # than too much if part of the remainder was typed as well.
        rs.state.last_inserted_text = delivered.landed(parts)
        logger.warning(
            f"Injection stopped after {delivered.parts}/{len(parts)} chunks \u2014 "
            f"undo buffer holds only what landed"
        )
        return "partial" if delivered.parts else "failed"
    # Undo counts what's on screen: in a terminal the typed rest has spaces
    # where the dictation had line breaks, fewer of them than it had.
    rs.state.last_inserted_text = (delivered.landed(parts) + remainder).replace(LINE_BREAK, "\n")
    return "ok"


def _type_all(text, injection_start):
    """Type *text*: (the text as typed, whether it all went in)."""
    # Typed, a real newline is a plain Enter, which sends a chat message or
    # runs a terminal's half-typed command. A snippet's line breaks are real
    # newlines, so they go in as Shift+Enter like a spoken "new line".
    text = line_breaks_for(text.replace("\n", LINE_BREAK),
                           focused_window.acts_as(focused_window.window_class()))
    backend = output_backends.output_backend()
    # The Flatpak's keyboard path types "…" as "..." and "café" as "cafe";
    # recording that form below keeps undo's backspace count right.
    text = backend.typeable(text)
    inject_ok = backend.type_text(text)
    injection_time = time.monotonic() - injection_start
    logger.info(f"Text injected via typing: {len(text)} chars in {injection_time:.2f}s")
    if injection_time > 1.0:
        logger.warning(f"Typing injection slow: {injection_time:.2f}s")
    return text, inject_ok
