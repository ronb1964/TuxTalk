"""Paste mode and the clipboard (GitHub issue #7).

Dictations are always marked sensitive, so clipboard managers that honour the
mark (Klipper, CopyQ 8 and later) don't save them to their history, and on
Wayland, with "Restore clipboard after pasting" on, whatever the user had
copied comes back after the paste. X11: output/test_x11_clipboard.py.
"""
import os
import subprocess
import threading
import time
import types

import pytest
from evdev import ecodes

from tuxtalk.output import clipboard as cb
from tuxtalk.output import clipboard_common
from tuxtalk import config as C
from tuxtalk.service import live_settings as live
from tuxtalk.output import keyboard_output
from voice_edit_rig import FakeBoard

_REAL_PRIMARY_TO_KEEP = cb._primary_to_keep


class FakeClipboard:
    """The Wayland clipboard as wl-paste / wl-copy see it."""

    def __init__(self, data=b"what I copied", mime="text/plain;charset=utf-8"):
        self.data, self.mime = data, mime
        self.password = False
        self.restores = []

    def types(self, timeout=1):
        if self.data is None:
            return []
        return ([self.mime] + (["TEXT"] if self.mime.startswith("text/") else [])
                + (["x-kde-passwordManagerHint"] if self.password else []))

    def read(self, mime, timeout=1):
        return self.data

    def write(self, data, mime, sensitive=False):
        self.data, self.mime, self.password = data, mime, sensitive
        self.restores.append((data, mime) + (("sensitive",) if sensitive else ()))

    def clear(self):
        self.data = None
        self.restores.append(None)


@pytest.fixture
def board(monkeypatch):
    fake = FakeClipboard()
    monkeypatch.setattr(cb, "_wl_paste_types", fake.types)
    monkeypatch.setattr(cb, "_wl_paste", fake.read)
    monkeypatch.setattr(cb, "_wl_copy_bytes", fake.write)
    monkeypatch.setattr(cb, "_wl_clear", fake.clear)
    return fake


@pytest.fixture
def keeper():
    pending = []
    k = cb.ClipboardKeeper(schedule=lambda delay, fn: pending.append(fn) or (lambda: pending.remove(fn)))
    k.pending = pending
    return k


def paste(keeper, board, text):
    """What keyboard_output.paste_text does around a paste: remember, paste, schedule restore."""
    keeper.before_paste()
    board.data, board.mime = text.encode(), "text/plain;charset=utf-8"
    keeper.after_paste(text)


def run_pending(keeper):
    while keeper.pending:
        keeper.pending.pop(0)()


def test_the_old_clipboard_comes_back_after_the_paste(keeper, board):
    paste(keeper, board, "dictated words")
    assert board.data == b"dictated words"          # the app can still read it...
    run_pending(keeper)
    assert board.data == b"what I copied"           # ...and then it's back


def test_something_copied_meanwhile_is_left_alone(keeper, board):
    paste(keeper, board, "dictated words")
    board.data = b"copied right after"
    run_pending(keeper)
    assert board.data == b"copied right after" and board.restores == []


def test_two_quick_dictations_restore_the_original_not_the_first(keeper, board):
    paste(keeper, board, "first")
    paste(keeper, board, "second")                  # before the first restore ran
    run_pending(keeper)
    assert board.data == b"what I copied" and len(board.restores) == 1


def test_something_copied_between_two_quick_dictations_is_what_comes_back(keeper, board):
    """Copied while the first dictation's restore was pending, it's the
    user's newest clipboard; the copy saved before the first is older."""
    paste(keeper, board, "first")
    board.data = b"copied in between"
    paste(keeper, board, "second")
    run_pending(keeper)
    assert board.data == b"copied in between"


def test_quitting_with_a_restore_pending_puts_the_clipboard_back_first(keeper, board):
    """The restore's timer would end with the service: restore_now() runs it
    before quitting, once the app has had its half second."""
    paste(keeper, board, "dictated words")
    started = time.monotonic()
    keeper.restore_now()
    assert board.data == b"what I copied" and keeper.pending == []
    assert time.monotonic() - started >= cb.RESTORE_DELAY_S - 0.05


def test_a_restore_whose_timer_cant_start_still_brings_the_clipboard_back(board):
    """No thread for the restore's timer: the next dictation's paste took
    the first one for what the user had copied, and quitting left it."""
    def no_thread(delay, fn):
        raise RuntimeError("can't start new thread")
    keeper = cb.ClipboardKeeper(schedule=no_thread, delay=0)
    paste(keeper, board, "first")
    paste(keeper, board, "second")
    keeper.restore_now()
    assert board.data == b"what I copied"


def test_an_empty_clipboard_stays_empty(keeper, board):
    board.data = None
    paste(keeper, board, "dictated words")
    run_pending(keeper)
    assert board.data is None and board.restores == [None]


def test_an_image_on_the_clipboard_comes_back_as_an_image(keeper, board):
    board.data, board.mime = b"\x89PNG...", "image/png"
    paste(keeper, board, "dictated words")
    run_pending(keeper)
    assert (board.data, board.mime) == (b"\x89PNG...", "image/png")


def test_text_is_preferred_when_the_clipboard_offers_several_types(monkeypatch):
    monkeypatch.setattr(cb, "_wl_paste_types",
                        lambda *_: ["image/png", "text/html", "text/plain;charset=utf-8", "TEXT"])
    assert cb.best_type(cb._wl_paste_types()) == "text/plain;charset=utf-8"


def test_a_picture_is_kept_as_png_where_qt_lists_its_own_type_first():
    """Gwenview and Okular offer application/x-qt-image first, which only Qt
    apps can paste."""
    assert cb.best_type(["application/x-qt-image", "image/png", "image/bmp"]) == "image/png"


def test_a_clipboard_that_cannot_be_read_is_not_touched(keeper, board, monkeypatch):
    def broken(mime, *_):
        raise OSError("wl-paste timed out")
    monkeypatch.setattr(cb, "_wl_paste", broken)
    paste(keeper, board, "dictated words")
    run_pending(keeper)
    assert board.restores == []


@pytest.fixture
def primary(monkeypatch):
    """The primary selection (what was last highlighted), as wl-paste sees it."""
    sel = {"text": "my highlighted words", "writes": []}

    def write(text):
        sel["text"] = text
        sel["writes"].append(text)
    monkeypatch.setattr(cb, "read_primary", lambda: sel["text"])
    monkeypatch.setattr(cb, "_primary_to_keep", lambda *_: sel["text"])
    monkeypatch.setattr(cb, "_wl_copy_primary", write)
    return sel


def paste_with_primary(keeper, board, primary, text):
    """A paste into an unknown window, which puts the dictation on the
    primary selection as well."""
    keeper.before_paste()
    keeper.before_primary()
    board.data, board.mime = text.encode(), "text/plain;charset=utf-8"
    primary["text"] = text
    keeper.on_primary(text)
    keeper.after_paste(text)


def test_the_primary_selection_comes_back_too(keeper, board, primary):
    """A middle-click after dictating pastes what the user highlighted, not
    the dictation."""
    paste_with_primary(keeper, board, primary, "dictated words")
    run_pending(keeper)
    assert primary["text"] == "my highlighted words"
    assert board.data == b"what I copied"


def test_two_quick_dictations_restore_the_original_primary(keeper, board, primary):
    paste_with_primary(keeper, board, primary, "first")
    paste_with_primary(keeper, board, primary, "second")
    run_pending(keeper)
    assert primary["text"] == "my highlighted words" and primary["writes"] == [
        "my highlighted words"]


def test_a_highlight_between_two_quick_dictations_is_what_comes_back(keeper, board, primary):
    paste_with_primary(keeper, board, primary, "first")
    primary["text"] = "highlighted in between"
    paste_with_primary(keeper, board, primary, "second")
    run_pending(keeper)
    assert primary["text"] == "highlighted in between"


def test_a_newer_highlight_is_left_alone(keeper, board, primary):
    paste_with_primary(keeper, board, primary, "dictated words")
    primary["text"] = "highlighted right after"
    run_pending(keeper)
    assert primary["text"] == "highlighted right after" and primary["writes"] == []


def keeper_whose_timer(timer):
    """A keeper whose restore runs when the test says (*timer* "runs"), or
    whose timer can't start, so quitting runs it (restore_now)."""
    if timer == "runs":
        pending = []
        k = cb.ClipboardKeeper(schedule=lambda delay, fn: pending.append(fn)
                               or (lambda: pending.remove(fn)))
        k.pending = pending
        return k, lambda: run_pending(k)

    def no_thread(delay, fn):
        raise RuntimeError("can't start new thread")
    k = cb.ClipboardKeeper(schedule=no_thread, delay=0)
    return k, k.restore_now


@pytest.mark.parametrize("timer", ["runs", "can't start"])
def test_a_primary_selection_a_later_paste_left_alone_comes_back_too(board, primary, timer):
    """The first dictation went on the primary selection too, the second
    only on the clipboard (the window was known by then): the selection,
    compared with the second, was left holding the first."""
    keeper, restore = keeper_whose_timer(timer)
    paste_with_primary(keeper, board, primary, "first")
    paste(keeper, board, "second")
    restore()
    assert primary["text"] == "my highlighted words" and board.data == b"what I copied"


@pytest.mark.parametrize("timer", ["runs", "can't start"])
def test_a_primary_selection_a_later_paste_failed_to_set_comes_back_too(board, primary, timer):
    """The second dictation's write to the primary selection failed: it
    still held the first, which was taken for something highlighted since."""
    keeper, restore = keeper_whose_timer(timer)
    paste_with_primary(keeper, board, primary, "first")
    keeper.before_paste()
    keeper.before_primary()                 # and the write that follows fails
    board.data, board.mime = b"second", "text/plain;charset=utf-8"
    keeper.after_paste("second")
    restore()
    assert primary["text"] == "my highlighted words" and board.data == b"what I copied"


def test_an_empty_primary_selection_is_cleared_again(keeper, board, primary):
    primary["text"] = None
    paste_with_primary(keeper, board, primary, "dictated words")
    run_pending(keeper)
    assert primary["writes"] == [None]


def test_a_highlight_that_could_not_be_read_is_not_cleared(keeper, board, primary,
                                                            monkeypatch):
    """A wl-paste that times out isn't an empty selection: clearing it
    after the paste would lose what the user had highlighted."""
    def wl_paste_hangs(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, 1)
    monkeypatch.setattr(cb, "_primary_to_keep", _REAL_PRIMARY_TO_KEEP)
    monkeypatch.setattr(cb.subprocess, "run", wl_paste_hangs)
    paste_with_primary(keeper, board, primary, "dictated words")
    paste_with_primary(keeper, board, primary, "more words")
    run_pending(keeper)
    assert primary["writes"] == []


def test_the_primary_comes_back_even_when_the_clipboard_cannot(keeper, board, primary,
                                                                 monkeypatch):
    monkeypatch.setattr(cb, "_read_clipboard", lambda *_: cb.NOTHING)
    paste_with_primary(keeper, board, primary, "dictated words")
    run_pending(keeper)
    assert primary["text"] == "my highlighted words"
    assert board.restores == []


def test_a_paste_that_leaves_the_primary_alone_does_not_touch_it(keeper, board, primary):
    paste(keeper, board, "dictated words")
    run_pending(keeper)
    assert primary["writes"] == []


def test_the_unknown_window_paste_saves_the_primary_before_setting_it(monkeypatch):
    """The dictation goes on the primary selection too when the window is
    unknown; what the user had highlighted is kept first, or it's lost."""
    import types
    done = []

    class Keeper:
        def before_paste(self):
            done.append("keeps the clipboard")

        def before_primary(self):
            done.append("keeps the primary")

        def on_primary(self, text):
            done.append("knows it's on the primary")

        def after_paste(self, text):
            done.append("puts them back")

    wl_copy = types.SimpleNamespace(communicate=lambda input, timeout: (b"", b""),
                                    returncode=0, poll=lambda: 0)
    monkeypatch.setattr(keyboard_output, "is_wayland_session", lambda: True)
    monkeypatch.setattr(keyboard_output, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(live, "restore_clipboard", True)
    monkeypatch.setattr(keyboard_output, "_clipboard_keeper", Keeper())
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: wl_copy)
    monkeypatch.setattr(cb, "_sensitive_supported", lambda: False)     # it would run the fake
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: None)
    monkeypatch.setattr(cb, "copy_to_primary", lambda text, timeout: done.append("sets the primary") or True)
    monkeypatch.setattr(keyboard_output, "send_paste_keystroke", lambda cls, primary: done.append("pastes") or True)
    assert keyboard_output.paste_text("dictated words") is True
    assert done == ["keeps the clipboard", "keeps the primary", "sets the primary",
                    "knows it's on the primary", "pastes", "puts them back"]


def test_a_rewrite_pasted_over_a_selection_leaves_the_primary_selection_alone(monkeypatch):
    """GNOME without TuxTalk's extension: the window is unknown, and taking
    the primary selection makes a GTK app drop its own, so a voice edit's
    rewrite landed beside the text instead of over it."""
    import types
    sent = []
    wl_copy = types.SimpleNamespace(communicate=lambda input, timeout: (b"", b""),
                                    returncode=0, poll=lambda: 0)
    monkeypatch.setattr(keyboard_output, "is_wayland_session", lambda: True)
    monkeypatch.setattr(keyboard_output, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(live, "restore_clipboard", False)
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: wl_copy)
    monkeypatch.setattr(cb, "_sensitive_supported", lambda: False)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: None)
    monkeypatch.setattr(cb, "copy_to_primary", lambda text, timeout: sent.append("primary") or True)
    monkeypatch.setattr(keyboard_output, "send_paste_keystroke",
                        lambda cls, primary: sent.append(("paste", primary)) or True)
    with keyboard_output.over_selection():
        assert keyboard_output.paste_text("the rewrite") is True
    assert sent == [("paste", False)]
    assert keyboard_output.paste_text("a dictation") is True
    assert sent[1:] == ["primary", ("paste", True)]


# --- marking dictations sensitive --------------------------------------------------

def test_dictations_are_marked_sensitive_when_wl_copy_can(monkeypatch):
    monkeypatch.setattr(cb, "_wl_copy_help", lambda: "  --sensitive  Hint that the content is sensitive.")
    cb._wl_copy_marks.cache_clear()
    assert cb.wl_copy_command() == ["wl-copy", "--sensitive", "--type", cb.TEXT_TYPES[0]]


def test_an_older_wl_copy_still_pastes_without_the_hint(monkeypatch):
    monkeypatch.setattr(cb, "_wl_copy_help", lambda: "  -t, --type mime/type  Override the MIME type")
    cb._wl_copy_marks.cache_clear()
    assert cb.wl_copy_command() == ["wl-copy", "--type", cb.TEXT_TYPES[0]]


@pytest.mark.parametrize("failure", [subprocess.TimeoutExpired("wl-copy", 3),
                                     subprocess.CalledProcessError(1, "wl-copy --help")])
def test_a_wl_copy_that_failed_to_answer_is_asked_again_a_minute_later(monkeypatch, failure):
    """Kept as "can't mark", one slow or failed answer at the first paste
    left every dictation of the session unmarked for clipboard histories;
    asked at every paste, it could add its wait to each one."""
    answers, now = [failure, "  --sensitive  Hint ..."], [100.0]

    def help_text():
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(cb, "_wl_copy_help", help_text)
    monkeypatch.setattr(cb, "_help_failed_at", None)
    monkeypatch.setattr(cb.time, "monotonic", lambda: now[0])
    cb._wl_copy_marks.cache_clear()
    assert cb._sensitive_supported() is False
    now[0] += cb.HELP_RETRY_S - 1
    assert cb._sensitive_supported() is False and answers     # not asked yet
    now[0] += 1
    assert cb._sensitive_supported() is True


@pytest.mark.parametrize("copy", [keyboard_output._wl_copy_dictation, cb._wl_copy_primary,
                                  cb.copy_text], ids=["paste", "primary selection", "copy"])
def test_text_starting_with_from_is_offered_as_text(tmp_path, monkeypatch, copy):
    """Left to guess, wl-copy offers text starting "From " only as a mailbox
    (application/mbox): TuxTalk said it pasted, and nothing came."""
    from shell_stubs import stub
    log = tmp_path / "wl-copy.log"
    stub(tmp_path, "wl-copy", f'printf "%s\\n" "$@" >> {log}; cat > /dev/null')
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setattr(cb, "_sensitive_supported", lambda: True)
    copy("From the start of the function")
    assert "--type\ntext/plain;charset=utf-8\n" in log.read_text()


# --- the setting -----------------------------------------------------------------------

def test_restoring_is_off_unless_asked_for():
    """A dictation that landed in the wrong window can be re-pasted from the
    clipboard; restoring by default would take that away."""
    assert C.Settings().restore_clipboard is False


def test_paste_uses_the_keeper_only_when_the_setting_is_on(monkeypatch):
    events = []

    class Keeper:
        def before_paste(self): events.append("save")
        def after_paste(self, text): events.append(("restore", text))

    class Pipe:
        def write(self, data): pass
        def close(self): pass

    class Proc:
        returncode = 0
        stdin = Pipe()
        stderr = None
        def poll(self): return 0
        def communicate(self, *a, **k): return b"", b""
        def wait(self, *a, **k): return 0
        def terminate(self): pass
        def kill(self): pass

    commands = []
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setattr(keyboard_output, "which", lambda name: True)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: "kwrite")
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda cmd, **kw: commands.append(cmd) or Proc())
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(cb, "wl_copy_command", lambda: ["wl-copy", "--sensitive"])
    monkeypatch.setattr(keyboard_output, "_clipboard_keeper", Keeper())

    monkeypatch.setattr(live, "restore_clipboard", False)
    assert keyboard_output.paste_text("hello") is True
    assert events == [] and commands[-1] == ["wl-copy", "--sensitive"]

    monkeypatch.setattr(live, "restore_clipboard", True)
    assert keyboard_output.paste_text("hello") is True
    assert events == ["save", ("restore", "hello")]


class _WlCopyInto:
    """A wl-copy that puts what it's given on the fake clipboard *board*."""

    returncode = 0
    stderr = None

    def __init__(self, board):
        self.board = board

    def communicate(self, input=None, timeout=None):
        self.board.data, self.board.mime = input, "text/plain;charset=utf-8"
        return b"", b""

    def poll(self):
        return 0


@pytest.fixture
def typing_into_kwrite(monkeypatch, board, keyboard):
    """Keystroke Typing into KWrite on Wayland with "Restore clipboard" off,
    as it is unless asked for, over the fake clipboard *board*. Returns the
    restores waiting to run."""
    pending = []
    monkeypatch.setattr(keyboard_output, "_clipboard_keeper", cb.ClipboardKeeper(
        schedule=lambda delay, fn: pending.append(fn) or (lambda: pending.remove(fn))))
    monkeypatch.setattr(live, "restore_clipboard", False)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setattr(keyboard_output, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(cb, "wl_copy_command", lambda: ["wl-copy", "--sensitive"])
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda cmd, **kw: _WlCopyInto(board))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.look", lambda: ("org.kde.kwrite", None))
    monkeypatch.setattr("time.sleep", lambda s: None)
    return pending


def test_a_typed_line_break_in_kwrite_gives_the_clipboard_back(monkeypatch, board,
                                                               typing_into_kwrite):
    """KWrite's line breaks are pasted newlines: the user's copied link was
    gone, and Ctrl+V pasted a newline."""
    monkeypatch.setattr(keyboard_output, "type_text_raw", lambda text: True)
    assert keyboard_output.type_text("Dear Sam,\xa7SHIFT_ENTER\xa7Thanks") is True
    assert board.data == b"\n"         # for KWrite to read the paste
    while typing_into_kwrite:
        typing_into_kwrite.pop(0)()
    assert board.data == b"what I copied"


def test_a_pasted_line_after_a_kwrite_line_break_gives_the_clipboard_back_too(
        monkeypatch, board, typing_into_kwrite):
    """A line the layout can't type (an emoji) is pasted: pasted before the
    line break's restore ran, it took the clipboard, and the restore, seeing
    it changed, left the line there instead of what the user had copied."""
    from tuxtalk.output import keyboard_layout

    def keys(text):
        if "\U0001f389" in text:
            raise keyboard_layout.UntypableText(("us", "", ""), "\U0001f389")
        return [(30, 1), (30, 0)]
    monkeypatch.setattr(keyboard_layout, "layout_key_events", keys)
    assert keyboard_output.type_text("Dear Sam,\xa7SHIFT_ENTER\xa7Congratulations \U0001f389") is True
    assert board.data == "Congratulations \U0001f389".encode()
    while typing_into_kwrite:
        typing_into_kwrite.pop(0)()
    assert board.data == b"what I copied"


def test_a_restore_that_cant_be_scheduled_leaves_a_paste_that_went_in_alone(monkeypatch,
                                                                            board, keyboard):
    """No thread to be had for the restore's timer: the paste had gone in,
    and the error after it made it a failed paste, typed again."""
    def no_thread(delay, fn):
        raise RuntimeError("can't start new thread")
    monkeypatch.setattr(keyboard_output, "_clipboard_keeper",
                        cb.ClipboardKeeper(schedule=no_thread))
    monkeypatch.setattr(live, "restore_clipboard", True)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setattr(keyboard_output, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(cb, "wl_copy_command", lambda: ["wl-copy", "--sensitive"])
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda cmd, **kw: _WlCopyInto(board))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.look", lambda: ("org.kde.kwrite", None))
    monkeypatch.setattr("time.sleep", lambda s: None)
    assert keyboard_output.paste_text("Meet at noon.") is True
    assert board.data == b"Meet at noon."
    assert keyboard.typed_keys() == [ecodes.KEY_LEFTCTRL, ecodes.KEY_V]     # one Ctrl+V


class _WlCopyFailing(_WlCopyInto):
    """A wl-copy that fails before the clipboard changes."""

    returncode = 1

    def communicate(self, input=None, timeout=None):
        return b"", b""

    def poll(self):
        return 1


def test_a_failed_paste_after_a_kwrite_line_break_still_gives_the_clipboard_back(
        monkeypatch, board, typing_into_kwrite):
    """The emoji line's wl-copy failed after the line break was pasted: the
    restore waited on the emoji line, which never reached the clipboard,
    and Ctrl+V pasted a newline instead of what the user had copied."""
    from tuxtalk.output import keyboard_layout

    def keys(text):
        if "\U0001f389" in text:
            raise keyboard_layout.UntypableText(("us", "", ""), "\U0001f389")
        return [(30, 1), (30, 0)]
    copies = iter([_WlCopyInto(board)])
    monkeypatch.setattr(keyboard_layout, "layout_key_events", keys)
    monkeypatch.setattr(keyboard_output.subprocess, "Popen",
                        lambda cmd, **kw: next(copies, _WlCopyFailing(board)))
    from tuxtalk.output.virtual_keyboard import StoppedPartway
    with pytest.raises(StoppedPartway):         # the first line went in, the second didn't
        keyboard_output.type_text("Dear Sam,\xa7SHIFT_ENTER\xa7Congratulations \U0001f389")
    assert board.data == b"\n"
    while typing_into_kwrite:
        typing_into_kwrite.pop(0)()
    assert board.data == b"what I copied"


def test_a_typed_line_break_in_kwrite_on_x11_gives_the_clipboard_back(monkeypatch):
    """X11 types every dictation, so this is where KWrite's pasted line
    breaks are most: TuxTalk kept "\n" on the clipboard until it quit."""
    from tuxtalk.output import x11_clipboard
    done = []

    class Keeper:
        def before_paste(self):
            done.append("keeps it")

        def after_paste(self, text):
            done.append(("puts it back over", text))
    monkeypatch.setattr(keyboard_output, "_keeper", lambda board: done.append(board) or Keeper())
    monkeypatch.setattr(live, "restore_clipboard", False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setattr(x11_clipboard, "offer_dictation", lambda text: True)
    monkeypatch.setattr(keyboard_output, "send_paste_keystroke", lambda *a, **k: True)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.look", lambda: ("kate", None))
    monkeypatch.setattr(keyboard_output, "type_text_raw", lambda text: True)
    monkeypatch.setattr("time.sleep", lambda s: None)
    assert keyboard_output.type_text("one\xa7SHIFT_ENTER\xa7two") is True
    assert done == [x11_clipboard.X11Board, "keeps it", ("puts it back over", "\n")]


# --- a copied password stays a password ---------------------------------------------------

def test_a_password_comes_back_marked_for_clipboard_managers_to_skip(keeper, board):
    """Restored as plain text, Klipper would save it in its history."""
    board.data, board.password = b"hunter2", True
    paste(keeper, board, "dictated words")
    board.password = False
    run_pending(keeper)
    assert board.restores == [(b"hunter2", "text/plain;charset=utf-8", "sensitive")]


def test_a_password_copied_while_the_clipboard_is_read_goes_back_marked(keeper, board,
                                                                       monkeypatch):
    """The types and the contents are two wl-paste runs: a password copied
    from KeePassXC between them was read with the plain text's types, and
    put back unmarked, for Klipper to save to disk."""
    read = board.read

    def password_copied_meanwhile(mime, *_):
        board.data, board.password = b"hunter2", True
        return read(mime)
    monkeypatch.setattr(cb, "_wl_paste", password_copied_meanwhile)
    keeper.before_paste()
    monkeypatch.setattr(cb, "_wl_paste", read)
    board.data, board.password = b"dictated words", False
    keeper.after_paste("dictated words")
    run_pending(keeper)
    assert board.restores == [(b"hunter2", "text/plain;charset=utf-8", "sensitive")]


def test_the_sensitive_restore_uses_wl_copy_sensitive(monkeypatch):
    runs = []
    monkeypatch.setattr(cb, "_sensitive_supported", lambda: True)
    monkeypatch.setattr(cb.subprocess, "run", lambda cmd, **kw: runs.append(cmd))
    cb._wl_copy_bytes(b"hunter2", "text/plain", sensitive=True)
    cb._wl_copy_bytes(b"words", "text/plain")
    assert runs == [["wl-copy", "--sensitive", "--type", "text/plain"],
                    ["wl-copy", "--type", "text/plain"]]


def test_a_paste_waits_for_a_restore_that_is_under_way(keeper, board, monkeypatch):
    """The restore holds the lock while it reads and writes the clipboard, so
    a new paste can't start in between and have its dictation overwritten."""
    held = []
    write = board.write
    monkeypatch.setattr(cb, "_wl_copy_bytes",
                        lambda *a, **k: held.append(keeper._lock.locked()) or write(*a, **k))
    paste(keeper, board, "dictated words")
    run_pending(keeper)
    assert held == [True] and board.data == b"what I copied"


@pytest.mark.parametrize("said", [b"No selection\n",            # wl-clipboard 2.0, 2.1
                                  b"Nothing is copied\n"])      # 2.2 on
def test_nothing_highlighted_is_empty_in_every_wl_paste(monkeypatch, said):
    """Ubuntu 22.04 and Debian 12 ship a wl-paste that says it differently;
    read as "couldn't read", the dictation stayed highlighted after the paste."""
    import types
    monkeypatch.setattr(cb.subprocess, "run",
                        lambda cmd, **kw: types.SimpleNamespace(returncode=1, stdout=b"",
                                                                stderr=said))
    assert _REAL_PRIMARY_TO_KEEP() is None


def test_a_clipboard_type_name_in_another_encoding_does_not_stop_the_restore(
        tmp_path, monkeypatch):
    """wl-paste --list-types and wl-copy --help are read as text: an app that
    offers a type with an odd byte in its name mustn't make the clipboard
    restore or the voice-edit selection probe fail."""
    from shell_stubs import stub
    stub(tmp_path, "wl-paste", r"printf 'text/plain\napplication/x-caf\351\n'")
    stub(tmp_path, "wl-copy", r"printf 'Usage: wl-copy [--sensitive] caf\351\n'")
    monkeypatch.setenv("PATH", str(tmp_path))
    assert "text/plain" in cb._wl_paste_types()
    assert "--sensitive" in cb._wl_copy_help()



@pytest.mark.parametrize("message", ["Nothing is copied", "No selection"])
def test_an_empty_clipboard_is_empty_in_every_wl_clipboard(tmp_path, monkeypatch, message):
    from shell_stubs import stub
    stub(tmp_path, "wl-paste", f"echo '{message}' >&2; exit 1")
    monkeypatch.setenv("PATH", str(tmp_path))
    assert cb._wl_paste_types() == []
    assert cb._read_clipboard() is cb.EMPTY


def test_a_clipboard_that_cant_be_read_is_never_emptied_later(tmp_path, monkeypatch):
    """Taken for empty, it was "put back" empty after the paste, and what
    the user had copied was gone."""
    from shell_stubs import stub
    stub(tmp_path, "wl-paste", "echo 'Failed to connect to a Wayland server' >&2; exit 1")
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(OSError):
        cb._wl_paste_types()
    assert cb._read_clipboard() is cb.NOTHING


def test_a_clipboard_read_failing_again_and_again_is_logged_once(tmp_path, monkeypatch, caplog):
    """The selection check reads it every 50 ms: one line, not thirteen."""
    from shell_stubs import stub
    stub(tmp_path, "wl-paste", "echo 'Failed to connect to a Wayland server' >&2; exit 1")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(cb, "_read_failures", cb.FailureNotes())
    with caplog.at_level("INFO", logger="tuxtalk.output.clipboard"):
        for _ in range(5):
            assert cb._read_text() is cb.UNREADABLE
    assert sum("Couldn't read the clipboard" in r.message for r in caplog.records) == 1


def test_a_failed_look_at_whether_the_clipboard_is_empty_is_logged(tmp_path, monkeypatch,
                                                                    caplog):
    """It was taken for "not empty" in silence, and the log then said only
    "Clipboard changed during the voice edit", which wasn't so."""
    from shell_stubs import stub
    stub(tmp_path, "wl-paste", "echo 'Failed to connect to a Wayland server' >&2; exit 1")
    monkeypatch.setenv("PATH", str(tmp_path))
    with caplog.at_level("INFO", logger="tuxtalk.output.clipboard"):
        assert cb.WaylandSelection.is_empty() is False
    assert any("Couldn't tell whether the clipboard is empty" in r.message
               for r in caplog.records)


# --- Voice editing: reading the selection (clipboard.copy_selection) ----------

def _hand_clock(monkeypatch):
    """[now], a clock the test moves by hand, for clipboard and for the
    time_left it asks how long a step may wait."""
    clock = [0.0]
    hand = types.SimpleNamespace(monotonic=lambda: clock[0])
    monkeypatch.setattr(cb, "time", hand)
    monkeypatch.setattr(clipboard_common, "time", hand)
    return clock


@pytest.mark.parametrize("users_copy, left", [
    (b"what I copied", b"what I copied"),
    (None, None),                   # couldn't be kept: at least the probe goes
])
def test_nothing_selected_seen_at_the_time_limit_is_still_nothing_selected(
        monkeypatch, users_copy, left):
    """The app had its whole wait and the look after Ctrl+C was so slow the
    time to read the selection was up, with the probe still on the clipboard.
    That is nothing selected. The bug: it said the clipboard couldn't be
    used, and either left the probe for the next Ctrl+V to paste or, given
    no time to read the clipboard, never put the user's copy back over it."""
    board = FakeBoard(selected=None)
    board.install(monkeypatch)
    if users_copy is None:
        monkeypatch.setattr(cb, "_read_clipboard", lambda deadline=None: cb.NOTHING)
    clock = _hand_clock(monkeypatch)
    in_time, pressed = cb._wl_paste_types, []

    def paste_types(timeout=1):
        if timeout <= 0:            # as wl-paste given no time does
            raise subprocess.TimeoutExpired("wl-paste", timeout)
        answer = in_time(timeout)
        if pressed:                 # the look after Ctrl+C answered slowly
            clock[0] = cb.SELECTION_READ_S
        return answer
    monkeypatch.setattr(cb, "_wl_paste_types", paste_types)

    def ctrl_c():
        pressed.append(1)
        return board.ctrl_c()
    text, _ = cb.copy_selection(ctrl_c, sleep=lambda s: None)
    assert text is None and board.data == left


@pytest.mark.parametrize("users_copy, copy_lands, left", [
    (b"what I copied", True, b"what I copied"),
    (None, False, None),            # couldn't be kept: at least the probe goes
])
def test_a_slow_app_cut_short_by_the_time_limit_is_not_nothing_selected(
        monkeypatch, users_copy, copy_lands, left):
    """Saving the user's copy and offering the probe used up most of the
    time, so the app had less than its wait to copy. The probe still there
    then isn't an answer: the bug took it for nothing selected ("select some
    text first"), and the app's copy landing just after was left over the
    user's copy. It's the clipboard not answering: the user's copy goes
    back at once, or with none kept, the probe goes."""
    board = FakeBoard(selected=None)
    board.install(monkeypatch)
    if users_copy is None:
        monkeypatch.setattr(cb, "_read_clipboard", lambda deadline=None: cb.NOTHING)
    clock = _hand_clock(monkeypatch)
    offer, pressed = board.write_sensitive, []

    def slow_offer(text):
        clock[0] = cb.SELECTION_READ_S - 0.25
        offer(text)
    monkeypatch.setattr(cb, "_wl_copy_sensitive", slow_offer)
    in_time = cb._wl_paste_types

    def paste_types(timeout=1):
        if pressed:
            clock[0] += 0.1
            if copy_lands and clock[0] >= cb.SELECTION_READ_S + 0.1:  # the app's copy
                board.data = b"the selected text"
        return in_time(timeout)
    monkeypatch.setattr(cb, "_wl_paste_types", paste_types)

    def ctrl_c():
        pressed.append(1)
        return board.ctrl_c()
    with pytest.raises(cb.ClipboardUnavailable):
        cb.copy_selection(ctrl_c, sleep=lambda s: None)
    assert board.data == left


def test_quitting_right_after_a_voice_edit_still_puts_the_copy_back(monkeypatch):
    """On X11 the wait for a pasted rewrite's read is a thread that ends
    with the service: a quit inside it lost the user's copy. The quit runs
    the put back itself, once, as soon as its delay is up."""
    class Board(cb.WaylandSelection):
        @staticmethod
        def schedule(delay, fn):
            fired.append(fn)            # held: the service quits first
    fired, put_back = [], []
    monkeypatch.setattr(cb, "_selection_board", lambda: Board)
    cb.put_back_later(lambda also=(): put_back.append(also), 0.01, ("the rewrite",))
    cb.put_back_now()
    assert put_back == [("the rewrite",)]
    fired[0]()                          # the thread getting there after all
    cb.put_back_now()
    assert put_back == [("the rewrite",)]


def test_two_quick_voice_edits_put_back_the_copy_not_the_first_rewrite(monkeypatch):
    """A second voice edit started before the first one's clipboard went
    back: it saved the first rewrite as the user's copy, the first edit's
    timer then left the second selection alone, and the second edit put
    the first rewrite back. What the user had copied was lost."""
    board = FakeBoard(selected="first selection")
    board.install(monkeypatch)
    timers = []
    monkeypatch.setattr(cb.WaylandSelection, "schedule",
                        staticmethod(lambda delay, fn: timers.append(fn)))
    _, put_back_a = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    board.data = b"first rewrite"                       # pasted
    cb.put_back_later(put_back_a, 1.0, ("first rewrite",))
    board.selected = "second selection"
    _, put_back_b = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    timers[0]()                                         # the first edit's timer
    board.data = b"second rewrite"
    put_back_b(also=("second rewrite",))
    assert board.data == b"what I copied"


def test_a_voice_edit_waits_out_the_last_edits_delay_before_its_copy(monkeypatch):
    """The next edit ran the last one's put back at once: a slow app
    (LibreOffice, or any app on X11) that hadn't yet read the rewrite pasted
    then pasted the user's copy instead. It runs once the delay is up."""
    board = FakeBoard(selected="second selection")
    board.install(monkeypatch)
    put_back_at = []
    monkeypatch.setattr(cb.WaylandSelection, "schedule", staticmethod(lambda delay, fn: None))
    started = time.monotonic()
    cb.put_back_later(lambda also=(): put_back_at.append(time.monotonic() - started), 0.3,
                      ("first rewrite",))
    cb.copy_selection(board.ctrl_c, sleep=lambda s: None)      # the next edit, at once
    assert len(put_back_at) == 1 and put_back_at[0] >= 0.3


def test_on_x11_the_next_voice_edit_waits_for_the_app_to_read_the_last_rewrite(monkeypatch):
    """On X11 the put back waits for the app to read the rewrite pasted, but
    the next edit ran it as soon as the delay was up: a slow app then pasted
    the user's copy, or the next edit's probe, instead of the rewrite."""
    from tuxtalk.output import x11_clipboard as x11
    board = FakeBoard(selected="second selection")
    board.install(monkeypatch)
    read, read_first = threading.Event(), []
    monkeypatch.setattr(x11, "_offer", types.SimpleNamespace(read=read))
    monkeypatch.setattr(cb, "_selection_board", lambda: x11.X11Selection)
    cb.put_back_later(lambda also=(): read_first.append(read.is_set()), 0.05, ("first rewrite",))
    board.install(monkeypatch)          # the next edit's own selection
    threading.Timer(0.3, read.set).start()      # the app reads the rewrite late
    text, _put_back = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    assert read_first == [True] and text == "second selection"


def test_a_voice_edit_isnt_started_while_the_last_ones_copy_is_still_going_back(monkeypatch):
    """The last edit's put back was still inside its write when the next
    edit gave up waiting for it: the next edit saved the last rewrite as
    the user's copy, and the late write landed over its probe. The next
    edit is refused instead (the notice says to try again in a moment),
    the clipboard left to the put back under way."""
    board = FakeBoard(selected="second selection")
    board.install(monkeypatch)
    monkeypatch.setattr(cb, "PUT_BACK_FINISH_S", 0.05)
    began, finish = threading.Event(), threading.Event()

    def put_back(also=()):
        began.set()
        finish.wait(5)                  # wl-copy not done yet

    class Board(cb.WaylandSelection):
        @staticmethod
        def schedule(delay, fn):
            threading.Thread(target=fn, daemon=True).start()
    monkeypatch.setattr(cb, "_selection_board", lambda: Board)
    cb.put_back_later(put_back, 0.0, ("first rewrite",))
    assert began.wait(5)
    try:
        with pytest.raises(cb.ClipboardBusy):
            cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
        assert board.sensitive_writes == []     # no probe offered
    finally:
        finish.set()


def test_quitting_while_the_copy_is_going_back_waits_for_it(monkeypatch):
    """The put back's own thread had just started when the user quit: the
    quit saw nothing waiting and went on, and the thread ended with the
    service halfway through, the user's copy lost."""
    began, finish, finished = threading.Event(), threading.Event(), []

    def put_back(also=()):
        began.set()
        finish.wait(5)
        finished.append(also)

    class Board(cb.WaylandSelection):
        @staticmethod
        def schedule(delay, fn):
            threading.Thread(target=fn, daemon=True).start()
    monkeypatch.setattr(cb, "_selection_board", lambda: Board)
    cb.put_back_later(put_back, 0.0, ("the rewrite",))
    assert began.wait(5)
    threading.Timer(0.2, finish.set).start()
    cb.put_back_now()
    assert finished == [("the rewrite",)]


@pytest.mark.parametrize("printed, logged", [
    (b"Failed to connect to a Wayland server\n", "failed to connect to a wayland server"),
    (b"\x1b[31mcan't write dictated words to the pipe" + b"x" * 400, "reason unknown"),
], ids=["known", "unknown"])
def test_a_failing_wl_copy_is_logged_by_its_reason_alone(caplog, printed, logged):
    """What wl-copy printed went into the log, a dictated word with it
    where it quoted one."""
    import io
    import types
    proc = types.SimpleNamespace(communicate=lambda input, timeout: None, returncode=1)
    errors = io.BytesIO(printed)
    with caplog.at_level("ERROR"):
        assert keyboard_output._hand_to_wl_copy(proc, "dictated words", errors) is False
    (line,) = [r.getMessage() for r in caplog.records if "wl-copy failed" in r.getMessage()]
    assert logged in line and "dictated" not in line and "\x1b" not in line
