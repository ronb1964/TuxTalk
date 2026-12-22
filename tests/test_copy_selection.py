"""Copying the selection for a voice edit (clipboard.copy_selection): what
was selected comes back as text, and whatever the user had copied is put back
as it was, marked sensitive or as files when it was."""
import pytest

from tuxtalk.output import clipboard as cb
from voice_edit_rig import FakeBoard


def test_returns_the_selection_and_puts_the_clipboard_back(monkeypatch):
    board = FakeBoard()
    board.install(monkeypatch)
    text, put_back = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    assert text == "the selected text"
    put_back()
    assert board.data == b"what I copied"


def test_nothing_selected_is_none_and_the_clipboard_is_back(monkeypatch):
    board = FakeBoard(selected=None)
    board.install(monkeypatch)
    text, put_back = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    assert text is None
    assert board.data == b"what I copied"          # already restored


def test_the_probe_marker_is_kept_out_of_clipboard_history(monkeypatch):
    board = FakeBoard()
    board.install(monkeypatch)
    cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    assert board.sensitive_writes and board.sensitive_writes[0].startswith("tuxtalk-")


def test_an_empty_clipboard_is_left_empty(monkeypatch):
    board = FakeBoard(data=None)
    board.install(monkeypatch)
    text, put_back = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    put_back()
    assert text == "the selected text" and board.data is None


def test_a_slow_app_is_waited_for(monkeypatch):
    board = FakeBoard()
    board.install(monkeypatch)
    waits = []

    def slow_ctrl_c():
        return True                                # copies only after a wait

    def sleep(s):
        waits.append(s)
        if len(waits) == 3:
            board.data = b"late selection"
    text, _ = cb.copy_selection(slow_ctrl_c, sleep=sleep)
    assert text == "late selection"


def test_a_clipboard_that_cant_be_read_after_ctrl_c_says_so_and_comes_back(monkeypatch):
    """An app that took the clipboard with its Ctrl+C and doesn't answer is
    no "select some text first": copy_selection raises ClipboardUnavailable,
    which the edit tells as the clipboard that can't be used (see
    test_voice_editing's test_the_edit_says_the_clipboard_could_not_be_used),
    and what the user had copied goes back over the app's copy."""
    board = FakeBoard()
    board.install(monkeypatch)
    real_paste = cb._wl_paste

    def paste(mime, *_):
        if board.data == b"the selected text":
            raise OSError("wl-paste exited 1")
        return real_paste(mime)
    monkeypatch.setattr(cb, "_wl_paste", paste)
    with pytest.raises(cb.ClipboardUnavailable):
        cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    assert board.data == b"what I copied"


def test_a_clipboard_that_cannot_be_used_is_not_called_no_selection(monkeypatch):
    board = FakeBoard()
    board.install(monkeypatch)

    def broken(text):
        raise FileNotFoundError("wl-copy")
    monkeypatch.setattr(cb, "_wl_copy_sensitive", broken)
    with pytest.raises(cb.ClipboardUnavailable):
        cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    assert board.data == b"what I copied"


def test_a_failed_keystroke_means_no_selection(monkeypatch):
    board = FakeBoard()
    board.install(monkeypatch)
    text, _ = cb.copy_selection(lambda: False, sleep=lambda s: None)
    assert text is None and board.data == b"what I copied"


def test_an_empty_copy_still_puts_the_clipboard_back(monkeypatch):
    board = FakeBoard(selected="")
    board.install(monkeypatch)
    text, _ = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    assert text is None and board.data == b"what I copied"


def test_a_password_is_restored_marked_sensitive(monkeypatch):
    board = FakeBoard(data=b"hunter2")
    board.install(monkeypatch)
    monkeypatch.setattr(cb, "_wl_paste_types",
                        lambda *_: [board.mime, "x-kde-passwordManagerHint"] if board.data == b"hunter2" else [board.mime])
    _, put_back = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    put_back()
    assert board.data == b"hunter2" and board.written_sensitive is True


def test_copied_files_come_back_as_files(monkeypatch):
    board = FakeBoard(data=b"file:///home/ron/a.txt")
    board.install(monkeypatch)
    types = ["text/plain;charset=utf-8", "text/uri-list", "application/x-kde4-urilist"]
    monkeypatch.setattr(cb, "_wl_paste_types", lambda *_: types if board.data.startswith(b"file:") else [board.mime])
    written = []
    monkeypatch.setattr(cb, "_wl_copy_bytes",
                        lambda data, mime, sensitive=False: written.append(mime) or board.write(data, mime))
    _, put_back = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    put_back()
    assert written[-1] == "text/uri-list" and board.data == b"file:///home/ron/a.txt"


def test_a_copied_whole_line_without_a_selection_is_not_a_selection(monkeypatch):
    """VS Code and JetBrains copy the current line on Ctrl+C with nothing selected."""
    board = FakeBoard(selected="the whole line\n")
    board.install(monkeypatch)
    monkeypatch.setattr(cb, "_primary_to_keep", lambda *_: "an older selection")
    text, _ = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    assert text is None
    assert board.data == b"what I copied"          # not the editor's line


def test_a_real_selection_ending_in_a_line_break_is_kept(monkeypatch):
    board = FakeBoard(selected="a selected line\n")
    board.install(monkeypatch)
    monkeypatch.setattr(cb, "_primary_to_keep", lambda *_: "a selected line\n")
    text, _ = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    assert text == "a selected line\n"


def test_put_back_leaves_a_newer_clipboard_alone(monkeypatch):
    board = FakeBoard()
    board.install(monkeypatch)
    _, put_back = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    board.data = b"something the user copied since"
    put_back()
    assert board.data == b"something the user copied since"


def test_put_back_after_a_pasted_rewrite_restores(monkeypatch):
    board = FakeBoard()
    board.install(monkeypatch)
    _, put_back = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    board.data = b"the rewrite"                       # paste mode left it there
    put_back(also=("the rewrite",))
    assert board.data == b"what I copied"


def test_an_app_without_primary_selection_keeps_a_line_selection(monkeypatch):
    board = FakeBoard(selected="a triple-clicked line\n")
    board.install(monkeypatch)
    monkeypatch.setattr(cb, "_primary_to_keep", lambda *_: None)
    text, _ = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    assert text == "a triple-clicked line\n"


def test_a_copied_link_stays_text():
    """A browser offers a link as text/uri-list and text; a file manager's copy is files."""
    assert cb.best_type(["text/uri-list", "text/plain;charset=utf-8"]) == "text/plain;charset=utf-8"
    assert cb.best_type(["text/uri-list", "x-special/gnome-copied-files", "text/plain"]) == "text/uri-list"


def test_the_probe_marker_is_not_left_when_the_clipboard_could_not_be_kept(monkeypatch):
    """When the old clipboard can't be read (too big, too slow) there is
    nothing to put back, and the next Ctrl+V must not paste
    "tuxtalk-selection-probe-…"."""
    board = FakeBoard(selected=None)
    board.install(monkeypatch)
    monkeypatch.setattr(cb, "_read_clipboard", lambda *_: cb.NOTHING)
    text, _ = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    assert text is None and board.data is None


def test_an_image_copied_during_the_probe_is_left_alone(monkeypatch):
    board = FakeBoard()
    board.install(monkeypatch)

    def copy_an_image():
        board.data, board.mime = b"\x89PNG", "image/png"
        return True
    monkeypatch.setattr(cb, "_wl_paste", lambda mime, *_: board.data if mime == board.mime else b"")
    monkeypatch.setattr(cb, "_wl_paste_types", lambda *_: [board.mime] if board.data is not None else [])
    text, _ = cb.copy_selection(copy_an_image, sleep=lambda s: None)
    assert text is None and board.data == b"\x89PNG"
