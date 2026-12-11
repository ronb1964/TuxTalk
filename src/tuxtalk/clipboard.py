"""
The clipboard, for TuxTalk's windows and for pasting dictations.

copy_text is a deliberate Copy (the tray's Recent Dictations, Fix a Word).
The rest is the dictation service's paste mode: dictations set through
TuxTalk's GNOME extension on GNOME (shell_may_set, copy_in_shell), else offered so that
clipboard managers can skip them on Wayland (wl-copy --sensitive),
ClipboardKeeper putting the user's clipboard back afterwards (on Wayland
here, on X11 through x11_clipboard), and copy_selection, which reads the
text selected in an app for voice editing (WaylandSelection here,
x11_clipboard.X11Selection on X11).
"""
import functools
import os
import re
import shutil
import subprocess
import threading
import time

from .logger import FailureNotes, setup_logger

logger = setup_logger(__name__)


def copy_text(text):
    """Copy *text*; returns True on success. Never raises.

    wl-copy first: a click in a KDE/GNOME tray menu is handled by the
    desktop's menu, not a GTK window of ours, and Wayland only lets a
    focused window set the clipboard through GTK. wl-copy has its own way
    in. GTK's clipboard covers X11.
    """
    try:
        if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
            subprocess.run(["wl-copy", "--type", TEXT_TYPES[0]], input=text.encode("utf-8"),
                           timeout=5, check=True)
        else:
            import gi
            gi.require_version('Gtk', '3.0')
            from gi.repository import Gtk, Gdk
            clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clipboard.set_text(text, -1)
            clipboard.store()
        return True
    except Exception as e:
        logger.error(f"Could not copy to the clipboard: {e}")
        return False


# --- Paste mode and the user's clipboard (see issue #7) -------------------------------
# Paste mode puts each dictation on the clipboard and sends Ctrl+V, which
# replaces what the user had copied, and clipboard managers such as KDE's
# Klipper would save every dictation to disk. Dictations are therefore offered
# with wl-copy --sensitive, the x-kde-passwordManagerHint=secret marker KeePassXC
# uses, which Klipper and other clipboard managers skip. With the
# restore_clipboard setting on, ClipboardKeeper also puts the old contents back
# once the app has had time to read the paste, on Wayland (WaylandBoard) and
# X11 (x11_clipboard.X11Board). It's off by default because some people
# re-paste a dictation that landed in the wrong window.

RESTORE_DELAY_S = 0.5           # apps read the clipboard asynchronously after Ctrl+V
MAX_SAVED_BYTES = 20 * 1024 * 1024
# wl-copy is given TEXT_TYPES[0]: left to guess, it takes text starting
# "From " for a mailbox and offers it only as application/mbox, which no
# app pastes.
TEXT_TYPES = ("text/plain;charset=utf-8", "text/plain", "UTF8_STRING", "STRING", "TEXT")
NOTHING = object()          # nothing saved (setting off, or the clipboard couldn't be read)
EMPTY = object()            # the clipboard was empty before the paste
_UNREADABLE = object()      # the primary selection couldn't be read: left as it is
# What wl-paste says for an empty clipboard: "Nothing is copied" since
# wl-clipboard 2.2, "No selection" in 2.0 and 2.1.
_NOTHING_COPIED = re.compile("Nothing is copied|No selection")
# KeePassXC and friends mark a copied password with this type; Klipper skips it.
PASSWORD_HINT = "x-kde-passwordManagerHint"


def time_left(deadline, at_most):
    """How long one step may wait: *at_most* seconds, or what's left before
    *deadline* (a time.monotonic() time, or None for none) when that's less."""
    if deadline is None:
        return at_most
    return max(0.0, min(at_most, deadline - time.monotonic()))


def _wl_copy_help():
    """What wl-copy --help prints. Raises when it fails: an error's text
    isn't its list of options."""
    result = subprocess.run(["wl-copy", "--help"], capture_output=True, text=True,
                            errors="replace", timeout=3)
    if result.returncode != 0:
        raise subprocess.CalledProcessError(result.returncode, "wl-copy --help")
    return result.stdout + result.stderr


@functools.lru_cache(maxsize=1)
def _wl_copy_marks():
    """Whether wl-copy has --sensitive (wl-clipboard 2.3.0, some distros
    back-port it), asked once a session. Raises when it can't be asked: an
    error isn't kept, so the next paste asks again."""
    return "--sensitive" in _wl_copy_help()


_help_failures = FailureNotes()
# After wl-copy failed to answer, how long before it's asked again: each
# ask can wait its whole timeout, and one paste asks up to four times.
HELP_RETRY_S = 60.0
_help_failed_at = None


def _sensitive_supported():
    """Whether a dictation can be marked for clipboard histories to skip.
    False with no wl-copy, and while it can't be asked (a timeout or an
    error, said in the log), asked again after HELP_RETRY_S: kept as the
    answer, that would leave every dictation of the session unmarked."""
    global _help_failed_at
    if _help_failed_at is not None and time.monotonic() - _help_failed_at < HELP_RETRY_S:
        return False
    try:
        marks = _wl_copy_marks()
    except FileNotFoundError:
        return False    # no wl-copy: nothing to mark
    except (OSError, subprocess.SubprocessError) as e:
        _help_failed_at = time.monotonic()
        if _help_failures.failed("wl-copy --help", type(e).__name__):
            logger.info(f"Could not ask wl-copy whether it can mark a dictation ({e}); "
                        f"asked again in {HELP_RETRY_S:g} s")
        return False
    _help_failed_at = None
    if _help_failures.worked("wl-copy --help"):
        logger.info("wl-copy answers again")
    return marks


def wl_copy_command():
    """The wl-copy command for putting a dictation on the clipboard."""
    flag = ["--sensitive"] if _sensitive_supported() else []
    return ["wl-copy", *flag, "--type", TEXT_TYPES[0]]


def _wl_paste_types(timeout=1):
    """The types the clipboard offers now; [] when it is empty. Raises
    OSError when it can't be read: taken for empty, a clipboard restored
    later would be emptied. errors="replace": an app may name a type with
    any bytes, and only text types are looked for."""
    result = subprocess.run(["wl-paste", "--list-types"], capture_output=True, text=True,
                            errors="replace", timeout=timeout)
    if result.returncode == 0:
        return [t for t in result.stdout.splitlines() if t.strip()]
    if _NOTHING_COPIED.search(result.stderr):
        return []
    raise OSError(f"wl-paste --list-types exited {result.returncode}")


def _wl_paste(mime, timeout=1):
    """The clipboard's contents as *mime*, in bytes. Raises OSError on failure."""
    result = subprocess.run(["wl-paste", "--no-newline", "--type", mime],
                            capture_output=True, timeout=timeout)
    if result.returncode != 0:
        raise OSError(f"wl-paste exited {result.returncode}")
    return result.stdout


def _wl_copy_bytes(data, mime, sensitive=False):
    """Offer *data* as *mime*; *sensitive* keeps it out of clipboard managers,
    as it came (a password copied from KeePassXC)."""
    flag = ["--sensitive"] if sensitive and _sensitive_supported() else []
    subprocess.run(["wl-copy", *flag, "--type", mime], input=data, timeout=3, check=True)


def _wl_clear():
    subprocess.run(["wl-copy", "--clear"], timeout=3, check=True)


def _wl_copy_sensitive(text):
    """Offer *text* marked sensitive, so clipboard managers don't keep it."""
    subprocess.run(wl_copy_command(), input=text.encode("utf-8"), timeout=3, check=True)


def _read_clipboard(deadline=None):
    """(bytes, mime, sensitive) of what is on the clipboard now, EMPTY, or
    NOTHING when it can't be read, in time for *deadline* too, or is too
    big to keep.

    It always goes back marked sensitive, for clipboard managers to skip:
    the types and the contents come from two wl-paste runs, and a password
    copied between them would be read with the types of what was there
    before, without a password manager's mark. What the user copied is in
    their clipboard manager's history from when they copied it."""
    try:
        types = _wl_paste_types(time_left(deadline, 1))
        if not types:
            return EMPTY
        mime = best_type(types)
        data = _wl_paste(mime, time_left(deadline, 1))
        if len(data) > MAX_SAVED_BYTES:
            logger.info("Clipboard contents too large to keep; not restoring them")
            return NOTHING
        return data, mime, True
    except Exception as e:
        logger.info(f"Couldn't read the clipboard to restore it later: {e}")
        return NOTHING


def _write_back(saved):
    """Put a _read_clipboard() result back. True if it was. Never raises."""
    if saved is NOTHING:
        return False
    try:
        if saved is EMPTY:
            _wl_clear()
        else:
            _wl_copy_bytes(*saved)
        return True
    except Exception as e:
        logger.warning(f"Couldn't restore the clipboard: {e}")
        return False


# Offered only by a file manager's copy (GNOME Files, Dolphin), never a browser's link.
FILE_MANAGER_TYPES = ("x-special/gnome-copied-files", "application/x-kde4-urilist",
                      "application/x-kde-cutselection")


def best_type(types):
    """The type to save: copied files as files, plain text if offered, a
    picture as PNG, otherwise the first one.

    Only one type is kept on Wayland, because wl-copy offers only one: rich
    text comes back as plain text, and files cut in a file manager come back
    as copied (the cut marker is a second type). PNG, as Qt apps (Gwenview,
    Okular) list their own application/x-qt-image first."""
    if "text/uri-list" in types and any(t in types for t in FILE_MANAGER_TYPES):
        return "text/uri-list"      # files copied in a file manager, not a link
    for wanted in (*TEXT_TYPES, "image/png"):
        if wanted in types:
            return wanted
    return types[0] if types else None


def _timer(delay, fn):
    """Run *fn* after *delay* seconds on a daemon thread; returns its cancel()."""
    t = threading.Timer(delay, fn)
    t.daemon = True
    t.start()
    return t.cancel


class WaylandBoard:
    """The Wayland clipboard, for ClipboardKeeper: wl-paste and wl-copy.
    Whether the app has read a paste can't be seen, so the restore waits
    RESTORE_DELAY_S."""

    schedule = staticmethod(_timer)

    @staticmethod
    def wait_for_read(pasted_at, delay):
        """Wait as schedule() would for a paste made at *pasted_at*."""
        time.sleep(max(0.0, pasted_at + delay - time.monotonic()))

    @staticmethod
    def read():
        """What it holds: (bytes, type, sensitive), EMPTY or NOTHING."""
        return _read_clipboard()

    @staticmethod
    def put_back(saved, over):
        """Put a read() result back, but only while the clipboard holds the
        dictation *over*: something copied since, or a clipboard that can't
        be read, is left alone. True if it was put back."""
        try:
            current = _wl_paste(best_type(_wl_paste_types()) or "text/plain")
        except (OSError, subprocess.SubprocessError):
            current = None
        if current != over.encode("utf-8"):
            logger.info("Clipboard changed after the paste; leaving it as it is")
            return False
        return _write_back(saved)


class ClipboardKeeper:
    """Puts the user's clipboard back after a paste, on *board* (WaylandBoard
    or x11_clipboard.X11Board).

    before_paste() saves it; after_paste(text) restores it RESTORE_DELAY_S
    later (the board's schedule() may wait longer for the app to read the
    paste), but only if the clipboard still holds the dictation, so something
    the user copied in the meantime is left alone. A second paste before the
    restore keeps the original saved copy, so the user gets back what they
    copied, not the first dictation. Never raises: a clipboard that can't be
    read is simply not restored.

    before_primary() does the same for the primary selection, for a paste
    that puts the dictation there too, so a middle-click still pastes what
    the user last highlighted."""

    def __init__(self, board=WaylandBoard, schedule=None, delay=RESTORE_DELAY_S):
        self._board, self._delay = board, delay
        self._schedule = schedule or board.schedule
        self._lock = threading.Lock()
        self._saved = NOTHING
        self._primary = NOTHING     # the user's primary selection: text, or None if empty
        self._last_text = None      # the dictation the pending restore waits on
        self._cancel = None
        self._generation = 0
        self._pasted_at = float("-inf")

    def before_paste(self):
        """Save the user's clipboard before a dictation replaces it."""
        with self._lock:
            self._generation += 1
            if self._cancel is not None:
                # A restore is still pending. While the clipboard holds the
                # last dictation, the copy saved before it is the user's;
                # something they copied since is newer, and is kept instead.
                self._cancel()
                self._cancel = None
                current = self._board.read()
                if current is not NOTHING and not _holds(current, self._last_text):
                    self._saved = current
                return
            self._saved = self._board.read()

    def before_primary(self):
        """Save the primary selection before the dictation goes on it too.
        With a restore still pending, the copy already saved is kept while
        the selection still holds the last dictation (or can't be read);
        something highlighted since is newer, and is kept instead."""
        with self._lock:
            current = _primary_to_keep()
            last = self._last_text
            pending = self._primary is not NOTHING
            if (pending and (current is _UNREADABLE
                             or (last is not None and current in (last, last.rstrip("\n"))))):
                return
            self._primary = current

    def after_paste(self, text):
        """Schedule the restore, once the app has had time to read *text*."""
        with self._lock:
            if self._saved is NOTHING and self._primary is NOTHING:
                return
            generation, self._last_text = self._generation, text
            self._pasted_at = time.monotonic()
            self._cancel = self._schedule(self._delay, lambda: self._restore(text, generation))

    def paste_failed(self):
        """The dictation never reached the clipboard: an earlier one may
        still be on it, whose restore before_paste() called off, so it is
        scheduled again."""
        with self._lock:
            text = self._last_text
        if text is not None:
            self.after_paste(text)

    def restore_now(self):
        """Run a pending restore now, once the app has had its chance to
        read the paste, as the board waits for it: for quitting, as the
        restore's thread would end with the service."""
        with self._lock:
            cancel, self._cancel = self._cancel, None
            text, generation, pasted_at = self._last_text, self._generation, self._pasted_at
        if cancel is None:
            return
        cancel()
        self._board.wait_for_read(pasted_at, self._delay)
        self._restore(text, generation)

    def _restore(self, text, generation):
        """Put back what the clipboard held before the paste, but only while it
        still holds the dictation: a copy the user made meanwhile stays."""
        # Under the lock throughout: a paste starting meanwhile waits (the
        # clipboard's reads and writes are time-limited), so it can neither save
        # this dictation as the user's copy nor have its own dictation
        # overwritten by this restore before the app reads it.
        with self._lock:
            if generation != self._generation:
                return          # a newer paste took over; it will restore
            saved, self._saved, self._cancel = self._saved, NOTHING, None
            primary, self._primary = self._primary, NOTHING
            if primary not in (NOTHING, _UNREADABLE):
                _restore_primary(primary, text)
            if saved is not NOTHING and self._board.put_back(saved, text):
                logger.info("Clipboard restored after paste")


def _holds(saved, text):
    """Whether a _read_clipboard() result is the dictation *text*."""
    return isinstance(saved, tuple) and text is not None and saved[0] == text.encode("utf-8")


def _wl_copy_primary(text, timeout=3):
    """Put *text* on the primary selection, marked sensitive as dictations
    are, or clear it when *text* is None. Raises OSError when wl-copy
    failed (a desktop without a primary selection), or SubprocessError."""
    if text is None:
        command, data = ["wl-copy", "--primary", "--clear"], None
    else:
        command, data = wl_copy_command() + ["--primary"], text.encode("utf-8")
    result = subprocess.run(command, input=data, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=timeout)
    if result.returncode != 0:
        raise OSError(f"wl-copy exited {result.returncode}")


_shell_failures = FailureNotes()
# GNOME Shell can't offer a second type with the text (GJS refuses the
# selection source's read_async vfunc), so a dictation it sets lacks
# wl-copy --sensitive's mark, which most clipboard histories skip. Those
# found here keep wl-copy: GPaste's daemon by its D-Bus name; clipboard
# extensions by their ids, any with "clip" in it (Clipboard History, ClipSafe
# and the rest) and Pano's, except Clipboard Indicator, which keeps marked
# text too; CopyQ, which has no D-Bus name, by its program's.
_GPASTE_DAEMON = "org.gnome.GPaste"
_PANO_UUID = "pano@elhan.io"
_KEEPS_MARKED_TEXT = ("clipboard-indicator@tudmotu.com",)
_COPYQ = "copyq"


def _history_skipping_marked():
    """What keeps a clipboard history that skips marked text (GPaste, a
    clipboard extension's id, CopyQ), or why that can't be told; None when
    nothing does."""
    import dbus
    from . import dbus_calls, gnome_extensions, running_programs
    try:
        if dbus_calls.session().name_has_owner(_GPASTE_DAEMON):
            return "GPaste"
    except dbus.exceptions.DBusException as e:
        return f"a session bus that can't say whether GPaste runs ({e.get_dbus_name()})"
    # A second at most: a hung dconf holds the paste, and None keeps wl-copy.
    enabled = gnome_extensions.read_enabled_extensions(timeout=1)
    if enabled is None:
        return "GNOME's list of extensions, which can't be read"
    for uuid in enabled:
        if (uuid == _PANO_UUID or "clip" in uuid.lower()) and uuid not in _KEEPS_MARKED_TEXT:
            return uuid
    copyq = running_programs.is_running(_COPYQ)
    if copyq is None:
        return "the running programs, which can't be listed for CopyQ"
    if copyq:
        return "CopyQ"
    return None


def shell_may_set() -> bool:
    """Whether a dictation pasted now may go on the clipboard through
    TuxTalk's extension inside GNOME Shell (copy_in_shell) rather than
    wl-copy, which can only set it on GNOME from a window of its own: one
    that takes the focus for a moment and flashes on the screen at each
    paste. Not while a clipboard history that skips marked text keeps one,
    nor when that can't be told, unless this wl-copy can't mark it either."""
    from . import desktop_detect
    if not desktop_detect.is_gnome():
        return False
    history = _history_skipping_marked() if _sensitive_supported() else None
    if history:
        if _shell_failures.failed("SetClipboard", history):
            logger.info(f"Clipboard history: {history}. Dictations go through wl-copy, "
                        "marked so a history skips them, whose window flashes at each paste")
        return False
    return True


def copy_in_shell(text: str, primary: bool, timeout: float) -> bool:
    """Put the dictation *text* on GNOME's clipboard, or with *primary* on
    its primary selection, through TuxTalk's extension inside GNOME Shell,
    as plain text only (shell_may_set says when). False where the extension
    can't: none, or one from before SetClipboard, still loaded until the
    next login."""
    import dbus
    from . import app_focus
    try:
        app_focus.call_extension("SetClipboard", "sb", (text, primary), timeout)
    except dbus.exceptions.DBusException as e:
        if _shell_failures.failed("SetClipboard", e.get_dbus_name()):
            logger.info(f"GNOME Shell can't set the clipboard ({e.get_dbus_name()}); "
                        "using wl-copy, whose window flashes at each paste")
        return False
    if _shell_failures.worked("SetClipboard"):
        logger.info("GNOME Shell sets the clipboard again")
    return True


def copy_to_primary(text: str, timeout: float) -> bool:
    """Put the dictation *text* on the primary selection as well, within
    *timeout* seconds. True once wl-copy has handed it to the compositor;
    False if the desktop has no primary selection or wl-copy failed."""
    try:
        _wl_copy_primary(text, timeout)
    except (OSError, subprocess.SubprocessError) as e:
        logger.info(f"Could not set the primary selection: {e}")
        return False
    return True


def _restore_primary(saved, text):
    """Put the user's primary selection back (clear it if *saved* is None),
    unless something other than the dictation *text* is on it now."""
    if read_primary() not in (text, text.rstrip("\n")):
        logger.info("Primary selection changed after the paste; leaving it as it is")
        return
    try:
        _wl_copy_primary(saved)
        logger.info("Primary selection restored after paste")
    except Exception as e:
        logger.warning(f"Couldn't restore the primary selection: {e}")


# --- Voice editing: the text selected in the focused app -----------------------------

COPY_WAIT_S = 0.6               # how long an app may take to put its selection on the clipboard
_COPY_POLL_S = 0.05
# The longest copy_selection takes to find the selection, whatever the apps
# and the X server do. Each question to an app may wait a second or two
# (x11_clipboard.READ_WAIT_S, wl-paste's timeout), and asked one after the
# other an app with no text to give held a voice edit about ten seconds.
# Room for the user's copy to be read and a slow app's copy (COPY_WAIT_S).
SELECTION_READ_S = 3.0
# How long the put back after finding nothing selected may read the
# clipboard, however little of SELECTION_READ_S is left.
_PUT_BACK_READ_S = 1.0


def _primary_to_keep(deadline=None):
    """The primary selection (the highlighted text) as text, None when
    nothing is highlighted, or _UNREADABLE when wl-paste failed (or didn't
    answer by *deadline*): a selection that couldn't be read mustn't be
    cleared as if it were empty."""
    try:
        result = subprocess.run(["wl-paste", "--primary", "--no-newline"],
                                capture_output=True, timeout=time_left(deadline, 1))
    except (OSError, subprocess.SubprocessError) as e:
        logger.info(f"Couldn't read the primary selection: {e}")
        return _UNREADABLE
    if result.returncode == 0:
        return result.stdout.decode("utf-8", "replace")
    if _NOTHING_COPIED.search(result.stderr.decode("utf-8", "replace")):
        return None
    logger.info(f"Couldn't read the primary selection (wl-paste exit {result.returncode})")
    return _UNREADABLE


def read_primary():
    """The primary selection (the highlighted text) as text, or None."""
    text = _primary_to_keep()
    return None if text is _UNREADABLE else text


# The selection check reads the clipboard every 50 ms: a read failing the
# same way again is logged once, and again by each selection check.
_read_failures = FailureNotes()


def _read_text(deadline=None):
    """The clipboard as text, None when it holds no text, or _UNREADABLE
    when wl-paste failed (an app that took it with its Ctrl+C and doesn't
    answer, by *deadline* too): that is no answer about the selection, as
    on X11."""
    try:
        types = _wl_paste_types(time_left(deadline, 1))
        mime = next((t for t in TEXT_TYPES if t in types), None)
        text = _wl_paste(mime, time_left(deadline, 1)).decode("utf-8", "replace") if mime else None
    except (OSError, subprocess.SubprocessError) as e:
        if _read_failures.failed("read", e):
            logger.info(f"Couldn't read the clipboard: {e}")
        return _UNREADABLE
    _read_failures.worked("read")
    return text


def _line_copied(copied, selections_on_primary, primary):
    """Whether *copied* is the whole current line a code editor (VS Code,
    JetBrains, Sublime, KDE's) copies on Ctrl+C with nothing selected,
    newline and all, rather than a selection. A real selection is also the
    highlighted text (the primary selection, as *primary*() reads it); an
    app that may not set one gets the benefit of the doubt when it's empty
    or unreadable."""
    if not copied.endswith("\n"):
        return False
    primary = primary()
    if not primary:
        return selections_on_primary
    return primary is not _UNREADABLE and primary != copied


class WaylandSelection:
    """The Wayland clipboard for copy_selection: wl-copy and wl-paste, the
    primary selection too. x11_clipboard.X11Selection is X11's. Each step
    takes copy_selection's *deadline*: a read (wl-paste, an app answering)
    waits no longer than it. A write (wl-copy) asks no app anything and
    takes its own few seconds at most, since one cut short would leave the
    clipboard empty, not put back late."""

    # schedule() has run its fn by the later of its delay and this: no read
    # by an app is waited for.
    LATEST_RUN_S = 0.0

    @staticmethod
    def schedule(delay, fn):
        """Run *fn* after *delay* seconds; returns its cancel(). Not a daemon
        thread: quitting right after an edit still puts the clipboard back."""
        timer = threading.Timer(delay, fn)
        timer.daemon = False        # else it inherits the dictation worker's
        timer.start()
        return timer.cancel

    @staticmethod
    def read(deadline=None):
        """What the clipboard holds, as WaylandBoard.read() gives it."""
        return _read_clipboard(deadline)

    @staticmethod
    def offer_probe(marker, saved, deadline=None):
        """Put *marker* on the clipboard; raises when it can't be. A wl-copy
        that fails leaves no probe for the user's copy *saved* to go back
        over."""
        _wl_copy_sensitive(marker)

    @staticmethod
    def text(deadline=None):
        """The clipboard as text, None when it holds none, or _UNREADABLE."""
        return _read_text(deadline)

    @staticmethod
    def is_empty(deadline=None):
        """Whether nothing at all is on it; False when it can't be read."""
        try:
            return not _wl_paste_types(time_left(deadline, 1))
        except (OSError, subprocess.SubprocessError) as e:
            logger.info(f"Couldn't tell whether the clipboard is empty: {e}")
            return False

    @staticmethod
    def clear(deadline=None):
        """Leave the clipboard empty."""
        _wl_clear()

    @staticmethod
    def write_back(saved, deadline=None):
        """Put a read() result back; never raises."""
        _write_back(saved)

    @staticmethod
    def write_back_unanswered(saved, deadline=None):
        """write_back, over an app that took the clipboard and didn't answer.
        Wayland can't tell whether something was copied after it."""
        _write_back(saved)

    @staticmethod
    def primary(deadline=None):
        """The highlighted text, None, or _UNREADABLE (_primary_to_keep)."""
        return _primary_to_keep(deadline)


def _selection_board():
    """The clipboard copy_selection reads: X11's in an X11 session, where the
    apps are, even with a Wayland compositor nested in it; else Wayland's."""
    from . import desktop_detect
    if not desktop_detect.is_x11_session(os.environ):
        return WaylandSelection
    from .x11_clipboard import X11Selection
    return X11Selection


# The latest voice edit's put back while put_back_later holds it: (when its
# schedule has run it at the latest, run it, set once it has finished), for
# put_back_now and the next voice edit.
_waiting_put_back = None
_waiting_lock = threading.Lock()
# How long the quit, or the next voice edit, waits for a put back already
# under way on its own thread. Most take a moment; one held up may not: on
# Wayland each read gives up on an app after a second, and wl-copy after a
# few; on X11 getting onto GTK's thread is given up on after READ_WAIT_S and
# the owner's answer after READ_WAIT_S more, but a callback GTK's thread has
# started runs to its end, which a slow X server can hold up.
PUT_BACK_FINISH_S = 2.0


def put_back_later(put_back, delay, also):
    """put_back(also=also), a copy_selection() put_back, once *delay* has
    passed; on X11 also once the app has read a rewrite pasted meanwhile
    (x11_clipboard.X11Board.schedule), so a slow app isn't handed the
    user's copy instead. Run once, whichever of that and put_back_now
    comes first; it stays put_back_now's to wait for until it has finished."""
    global _waiting_put_back
    board = _selection_board()
    started, done = threading.Event(), threading.Event()

    def run():
        global _waiting_put_back
        with _waiting_lock:
            if started.is_set():
                return
            started.set()
        try:
            put_back(also=also)
        finally:
            with _waiting_lock:
                done.set()
                if _waiting_put_back is not None and _waiting_put_back[1] is run:
                    _waiting_put_back = None
    with _waiting_lock:
        _waiting_put_back = (time.monotonic() + max(delay, board.LATEST_RUN_S), run, done)
    board.schedule(delay, run)


def put_back_now():
    """Before the service exits: see the latest voice edit's put back done
    (_finish_waiting_put_back). On X11 its thread ends with the service, and
    the user's copy only outlives TuxTalk if the clipboard manager is handed
    it after this (keep_copy_at_quit)."""
    _finish_waiting_put_back()


def _finish_waiting_put_back():
    """Wait for the latest voice edit's put back to run as scheduled (on X11
    once the app has read the rewrite pasted, so a slow app isn't handed
    the user's copy or the next edit's probe), at most until its schedule
    would have run it (LATEST_RUN_S), and run it then if it hasn't started.
    One already started is waited for up to PUT_BACK_FINISH_S more. Whether
    it has finished: False while it is still under way."""
    with _waiting_lock:
        waiting = _waiting_put_back
    if waiting is None:
        return True
    latest, run, done = waiting
    if not done.wait(max(0.0, latest - time.monotonic())):
        run()
    if not done.wait(PUT_BACK_FINISH_S):
        logger.warning("The last voice edit's clipboard was still being put back")
        return False
    return True


class ClipboardUnavailable(Exception):
    """The clipboard couldn't be used to read the selection (wl-copy failed
    or is missing, or X11's wouldn't take the probe). Not the same as
    nothing being selected."""


class ClipboardBusy(ClipboardUnavailable):
    """The last voice edit's clipboard is still going back: a moment later
    the clipboard is free again."""


def copy_selection(send_copy, wait=COPY_WAIT_S, sleep=None, on_line_copied=None,
                   selections_on_primary=False):
    """The text selected in the focused app, and put_back() to restore what
    the user had on the clipboard. The text is None when nothing is selected.

    The app copies its own selection: *send_copy* presses Ctrl+C and returns
    whether the keystroke went out. A unique marker goes on the clipboard
    first: an app with nothing selected leaves the clipboard alone, so the
    marker still being there once the app has had its whole *wait* means no
    selection. With nothing selected, the clipboard is put back before
    returning.
    *on_line_copied* is called with the line an editor copied instead of a
    selection (some move the cursor when they do). *selections_on_primary*
    says the app puts every selection on the primary selection, so with
    nothing there nothing was selected. Raises ClipboardBusy when the edit
    before's clipboard is still being put back, and ClipboardUnavailable
    when the marker can't be put on the clipboard, the app the clipboard
    went to doesn't answer, or the clipboard can't be read within
    SELECTION_READ_S: no step that waits
    for an app or the X server waits past it, and the user's copy then goes
    back as for an app that doesn't answer. Wayland's clipboard or X11's
    (_selection_board)."""
    import secrets
    sleep = sleep or time.sleep
    # The edit before's put back goes first, as it was scheduled (a slow
    # app may not have read the rewrite pasted yet): else its rewrite would
    # be saved here as the user's copy, and the copy lost. One still under
    # way could land over this edit's probe, so this edit waits for another
    # go rather than share the clipboard with it.
    if not _finish_waiting_put_back():
        raise ClipboardBusy("the last voice edit's clipboard is still being put back")
    board = _selection_board()
    deadline = time.monotonic() + SELECTION_READ_S
    _read_failures.worked("read")       # this check logs its own first failure
    saved = board.read(deadline=deadline)
    marker = f"tuxtalk-selection-probe-{secrets.token_hex(8)}"
    text = None

    def put_back(also=(), deadline=None):
        """Restore the user's clipboard, unless something newer is on it:
        only the marker, the selection or *also* (a pasted rewrite, or what
        the app copied instead of a selection) may be replaced, or nothing at
        all. A password goes back marked sensitive, as it came. *deadline*
        is copy_selection's own, when it puts the clipboard back itself."""
        current = board.text(deadline=deadline)
        if current is _UNREADABLE:
            replaceable = False
        elif current is None:
            # No text: empty is safe to fill, but an image the user just
            # copied, or a clipboard that can't be read, is left alone.
            replaceable = board.is_empty(deadline=deadline)
        else:
            replaceable = current in {s for s in (marker, text, *also) if s is not None}
        if not replaceable:
            logger.info("Clipboard changed during the voice edit; leaving it as it is")
            return
        if saved is NOTHING:
            # The user's clipboard couldn't be kept; at least the probe
            # marker mustn't be what their next Ctrl+V pastes.
            if current == marker:
                try:
                    board.clear(deadline=deadline)
                except Exception as e:
                    logger.warning(f"Couldn't clear the clipboard: {e}")
            return
        board.write_back(saved, deadline=deadline)

    try:
        board.offer_probe(marker, saved, deadline=deadline)
    except Exception as e:
        logger.warning(f"Couldn't use the clipboard to read the selection: {e}")
        raise ClipboardUnavailable(str(e)) from e
    current, had_its_wait = _copy_put_there(board, send_copy, marker, wait, deadline, sleep)
    why = _no_answer(current, marker, had_its_wait, deadline)
    if why:
        _give_up_unanswered(board, saved, current == marker, put_back, deadline, why)
    copied = current if current not in (None, _UNREADABLE, marker) else None
    rejected = copied
    if copied and _line_copied(copied, selections_on_primary,
                               lambda: board.primary(deadline=deadline)):
        logger.info("Ctrl+C copied a whole line with nothing selected; not a selection")
        copied = None
        if on_line_copied is not None:
            on_line_copied(rejected)
    if not copied:
        # What the app copied instead of a selection (that whole line, or
        # nothing) is on the clipboard now, and may be replaced.
        put_back(also=(rejected,), deadline=_time_to_read(deadline))
        return None, put_back
    text = copied
    return text, put_back


def _no_answer(current, marker, had_its_wait, deadline):
    """Why *current*, what the clipboard held after the copy, says nothing
    about the selection, or None when it does: the app took the clipboard
    with its Ctrl+C and doesn't answer, or the time is up with no answer
    either way. The probe (*marker*) still there is only an answer (nothing
    selected) once the app has had its whole wait: a slow app's copy may
    yet land over it."""
    if current is _UNREADABLE or (current is None and time.monotonic() >= deadline):
        return "the clipboard didn't answer in time"
    if current == marker and not had_its_wait:
        return "too little time was left for the app to copy"
    return None


def _give_up_unanswered(board, saved, probe_there, put_back, deadline, why):
    """For copy_selection when the clipboard gave no answer (*why*): the
    user's copy *saved* goes back over whatever is there rather than be lost
    with it; with none kept, the probe (when *probe_there*) mustn't be the
    next Ctrl+V. Raises ClipboardUnavailable."""
    logger.warning(f"Can't tell what's selected: {why}")
    if saved is not NOTHING:
        board.write_back_unanswered(saved, deadline=deadline)
    elif probe_there:
        put_back(deadline=_time_to_read(deadline))
    raise ClipboardUnavailable(why)


def _time_to_read(deadline):
    """*deadline*, or later when that leaves less than _PUT_BACK_READ_S: the
    read that puts the user's copy back still gets time once a check has
    used up its own (unread, the copy was left lost under the probe)."""
    return max(deadline, time.monotonic() + _PUT_BACK_READ_S)


def _copy_put_there(board, send_copy, marker, wait, deadline, sleep):
    """Press the copy (*send_copy*) and wait up to *wait* seconds, and no
    later than *deadline*, for the app to put its selection on *board*.
    Returns what board.text() gives once something other than *marker* is
    there, or when the wait is over (None when the keystroke didn't go
    out), and whether the app had its whole *wait*: not when *deadline*
    cut it short."""
    if not send_copy():
        return None, True
    current = None
    had_its_wait = time.monotonic() + wait <= deadline
    until = min(time.monotonic() + wait, deadline)
    # Counted for the tests' sleep, and timed: on X11 a read of an app's
    # copy may take up to a second or two of its own.
    for _ in range(int(wait / _COPY_POLL_S) + 1):
        current = board.text(deadline=deadline)
        if current not in (None, _UNREADABLE, marker) or time.monotonic() >= until:
            break
        sleep(_COPY_POLL_S)
    return current, had_its_wait
