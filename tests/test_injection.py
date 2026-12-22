"""Tests for text injection reporting its real outcome.

Injection is the last step of every dictation. When it silently claims success
it causes the two worst failure modes this app has:

  * the wrong text lands in the document (a stale clipboard gets pasted)
  * the undo buffer records text the document never received, so a later
    "undo that" backspaces over the user's own writing

Every path here must return whether text actually reached the focused app.
"""

import subprocess
import types

import pytest

from tuxtalk.desktop import focused_window
from tuxtalk.service import delivery
from tuxtalk.commands import voice_commands
from tuxtalk.output import keyboard_layout
from tuxtalk.output import keyboard_output
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs


class FakeCompleted:
    """Stands in for subprocess.CompletedProcess."""

    def __init__(self, returncode=0, stderr=""):
        self.returncode = returncode
        self.stdout = ""
        self.stderr = stderr


class FakePopen:
    """Stands in for a wl-copy process.

    wl-copy forks by default: the process we spawn exits 0 once the clipboard
    is set, and non-zero when it cannot reach the compositor. returncode=None
    is one that never gets that far.
    """

    def __init__(self, returncode=None):
        self.returncode = None
        self._exits_with = returncode
        self.written = b""
        self.killed = False

    def communicate(self, input=None, timeout=None):
        self.written += input or b""
        if self._exits_with is None:
            raise subprocess.TimeoutExpired(cmd="wl-copy", timeout=timeout)
        self.returncode = self._exits_with
        return b"", b""

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed = True
        self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode


@pytest.fixture
def wayland(monkeypatch):
    """A working Wayland session with both tools present."""
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setattr(keyboard_output, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: None)
    monkeypatch.setattr("time.sleep", lambda s: None)


# --- the paste path must report its real outcome ---------------------------

@pytest.fixture
def no_keyboard(monkeypatch):
    """TuxTalk couldn't make its virtual keyboard (no access to /dev/uinput)."""
    from tuxtalk.output import virtual_keyboard
    monkeypatch.setattr(virtual_keyboard, "_open", lambda: None)


def test_paste_reports_failure_without_a_keyboard_to_press_ctrl_v(monkeypatch, wayland, no_keyboard):
    """Reporting a paste that never happened as success would make the undo
    buffer record text the document never got."""
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: FakePopen(returncode=0))
    monkeypatch.setattr(keyboard_output.subprocess, "run", lambda *a, **k: FakeCompleted(returncode=0))

    assert keyboard_output.paste_text("hello") is False


def test_paste_reports_failure_when_the_clipboard_tool_dies(monkeypatch, wayland):
    """If wl-copy can't reach the compositor the clipboard was never set —
    pressing Ctrl+V then pastes whatever the user had copied earlier."""
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: FakePopen(returncode=1))
    monkeypatch.setattr(keyboard_output.subprocess, "run", lambda *a, **k: FakeCompleted(returncode=0))

    assert keyboard_output.paste_text("hello") is False


def test_paste_reports_success_when_the_clipboard_is_set_and_ctrl_v_sent(monkeypatch, wayland, keyboard):
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: FakePopen(returncode=0))
    monkeypatch.setattr(keyboard_output.subprocess, "run", lambda *a, **k: FakeCompleted(returncode=0))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: "org.kde.kwrite")

    assert keyboard_output.paste_text("hello") is True
    assert keyboard.events == [(29, 1), (47, 1), (47, 0), (29, 0)]     # Ctrl+V


@pytest.mark.parametrize("gnome", [True, False])
def test_on_gnome_the_paste_key_waits_for_wl_copys_window_to_give_the_focus_back(
        monkeypatch, wayland, keyboard, gnome):
    """There the key could reach wl-copy's closing window, and the text was lost."""
    steps = []
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: FakePopen(returncode=0))
    monkeypatch.setattr(keyboard_output.subprocess, "run", lambda *a, **k: FakeCompleted(returncode=0))
    monkeypatch.setattr("tuxtalk.desktop.detect.is_gnome", lambda: gnome)
    monkeypatch.setattr("time.sleep", lambda s: steps.append(("wait", s)))
    monkeypatch.setattr(keyboard_output, "send_paste_keystroke",
                        lambda *a: steps.append(("key",)) or True)
    assert keyboard_output.paste_text("hello")
    before_key = steps[:steps.index(("key",))]
    assert (("wait", keyboard_output.WL_COPY_FOCUS_BACK_S) in before_key) is gnome


def _no_wl_copy(*_args, **_kwargs):
    raise AssertionError("wl-copy was started")


def test_on_gnome_the_extension_sets_the_clipboard_so_no_window_flashes(
        monkeypatch, wayland, keyboard, gnome, fake_extension):
    """wl-copy's window took the focus for a moment at every paste: a flash on
    the screen, and a wait before the paste key for the focus to come back."""
    steps = []
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", _no_wl_copy)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class",
                        lambda: "org.gnome.TextEditor")
    monkeypatch.setattr("time.sleep", lambda s: steps.append(("wait", s)))
    monkeypatch.setattr(keyboard_output, "send_paste_keystroke",
                        lambda *a: steps.append(("key",)) or True)
    assert keyboard_output.paste_text("hello")
    assert fake_extension.clipboard == "hello"
    assert steps[0] == ("key",)


def test_in_an_unknown_window_the_extension_sets_the_primary_selection_too(
        monkeypatch, wayland, keyboard, gnome, fake_extension):
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", _no_wl_copy)
    monkeypatch.setattr(keyboard_output.subprocess, "run", _no_wl_copy)
    assert keyboard_output.paste_text("hello")
    assert (fake_extension.clipboard, fake_extension.primary) == ("hello", "hello")


def test_an_extension_from_before_set_clipboard_leaves_it_to_wl_copy(
        monkeypatch, wayland, keyboard, gnome, no_clipboard_history):
    """GNOME Shell keeps the old extension until the user logs out after an update."""
    from desktop_fakes import FakeShell
    shell = FakeShell(extension="old")
    proc = FakePopen(returncode=0)
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: proc)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class",
                        lambda: "org.gnome.TextEditor")
    try:
        assert keyboard_output.paste_text("hello")
    finally:
        shell.stop()
    assert proc.written == b"hello"


def _paste_on_gnome(monkeypatch, enabled=(), copyq=False, marks=True, gpaste=False):
    """Paste "hello" on GNOME with TuxTalk's extension, the extensions
    *enabled* (None: the list can't be read), CopyQ running or not (None:
    the running programs can't be listed), GPaste running or not, and a
    wl-copy that can or can't mark it. (what wl-copy was given,
    what the extension was)."""
    from desktop_fakes import FakeGPaste, FakeShell
    from tuxtalk.output import clipboard
    monkeypatch.setattr("tuxtalk.desktop.gnome_extensions.read_enabled_extensions",
                        lambda timeout=None: None if enabled is None else list(enabled))
    monkeypatch.setattr("tuxtalk.apps.running_programs.is_running",
                        lambda name: None if copyq is None else copyq and name == "copyq")
    monkeypatch.setattr(clipboard, "_sensitive_supported", lambda: marks)
    proc = FakePopen(returncode=0)
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: proc)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class",
                        lambda: "org.gnome.TextEditor")
    shell = FakeShell()
    daemon = FakeGPaste() if gpaste else None
    try:
        assert keyboard_output.paste_text("hello")
    finally:
        shell.stop()
        if daemon:
            daemon.stop()
    return proc.written, shell.clipboard


@pytest.mark.parametrize("history", [
    {"gpaste": True},
    {"enabled": ["pano@elhan.io"]},
    {"enabled": ["clipboard-history@alexsaveau.dev"]},
    {"copyq": True},
    {"enabled": None},
    {"copyq": None},
], ids=["GPaste", "Pano", "Clipboard History", "CopyQ", "extensions unreadable",
        "programs unlistable"])
def test_with_a_clipboard_history_that_skips_marked_text_wl_copy_sets_it(
        monkeypatch, wayland, keyboard, gnome, history):
    """GNOME Shell can't mark a dictation as wl-copy --sensitive does, so
    a history that skips marked text would keep every one: wl-copy sets it
    there, and its window still flashes. So it does when TuxTalk can't tell."""
    assert _paste_on_gnome(monkeypatch, **history) == (b"hello", None)


@pytest.mark.parametrize("setup", [
    {"enabled": ["clipboard-indicator@tudmotu.com", "caffeine@patapon.info"]},
    {"gpaste": True, "marks": False},
], ids=["Clipboard Indicator keeps marked text too", "this wl-copy can't mark it"])
def test_where_wl_copy_would_keep_nothing_out_the_extension_sets_it(
        monkeypatch, wayland, keyboard, gnome, setup):
    assert _paste_on_gnome(monkeypatch, **setup) == (b"", "hello")


def test_a_kept_clipboard_is_set_by_wl_copy_and_the_paste_key_waits(
        monkeypatch, wayland, keyboard, gnome, fake_extension):
    """Kept, the clipboard is read and put back with wl-paste and wl-copy,
    whose windows take the focus: a paste key sent before it came back
    went to wl-paste's closing window, and the dictation was lost."""
    steps = []
    proc = FakePopen(returncode=0)
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: proc)
    monkeypatch.setattr(live, "restore_clipboard", True)
    monkeypatch.setattr(keyboard_output, "_keeper", lambda board: types.SimpleNamespace(
        before_paste=lambda: None))
    monkeypatch.setattr(keyboard_output, "_clipboard_keeper", types.SimpleNamespace(
        after_paste=lambda text: None))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class",
                        lambda: "org.gnome.TextEditor")
    monkeypatch.setattr("time.sleep", lambda s: steps.append(("wait", s)))
    monkeypatch.setattr(keyboard_output, "send_paste_keystroke",
                        lambda *a: steps.append(("key",)) or True)
    assert keyboard_output.paste_text("hello")
    assert (proc.written, fake_extension.clipboard) == (b"hello", None)
    assert steps.index(("wait", keyboard_output.WL_COPY_FOCUS_BACK_S)) < steps.index(("key",))


def test_paste_waits_for_wl_copy_to_set_the_clipboard(monkeypatch, wayland, keyboard):
    """The wl-copy we start exits once the clipboard is set. One still running
    has not got that far, so Ctrl+V would paste the old clipboard contents,
    and killing it afterwards would stop it before it could serve the new one."""
    proc = FakePopen(returncode=None)
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: proc)
    monkeypatch.setattr(keyboard_output.subprocess, "run", lambda *a, **k: FakeCompleted(returncode=0))

    assert keyboard_output.paste_text("hello") is False
    assert not keyboard.events, "pasted before the clipboard held the dictation"
    assert proc.killed and proc.returncode is not None, "a stuck wl-copy was left running"


def test_a_wl_copy_that_stops_reading_doesnt_hold_up_the_dictation(monkeypatch):
    """The write of a long dictation came before the time limit: a wl-copy
    that stopped reading its input held the dictation worker, and every
    dictation after it, for good."""
    import time
    monkeypatch.setattr(keyboard_output, "WL_COPY_READY_TIMEOUT_S", 0.2)
    # Asked of wl-copy once a minute, through the same Popen: run alone, the
    # test's stand-in answered that too.
    monkeypatch.setattr("tuxtalk.output.clipboard._sensitive_supported", lambda: True)
    proc = subprocess.Popen(["sleep", "30"], stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: proc)
    started = time.monotonic()
    assert keyboard_output._wl_copy_dictation("word " * 200_000) is False
    assert time.monotonic() - started < 5
    assert proc.returncode is not None, "left running, to set the clipboard later"


def test_a_wl_copy_that_handed_off_is_not_killed(monkeypatch, wayland):
    proc = FakePopen(returncode=0)
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: proc)
    monkeypatch.setattr(keyboard_output.subprocess, "run", lambda *a, **k: FakeCompleted(returncode=0))

    assert keyboard_output.paste_text("hello") is True
    assert not proc.killed


def test_paste_is_refused_outside_a_wayland_session(monkeypatch, keyboard):
    """On an X11 login the clipboard tool fails instantly, and sending Ctrl+V
    anyway would paste the user's previous clipboard contents into their document."""
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setattr(keyboard_output, "which", lambda name: f"/usr/bin/{name}")

    assert keyboard_output.paste_text("hello") is False
    assert not keyboard.events, "sent a paste keystroke on a session where the clipboard was never set"


# --- backspaces must report whether they landed ----------------------------

def test_send_backspaces_reports_failure_without_a_keyboard(wayland, no_keyboard):
    assert keyboard_output.send_backspaces(5) is False


def test_send_backspaces_presses_backspace_that_many_times(wayland, keyboard):
    assert keyboard_output.send_backspaces(5) is True
    assert keyboard.typed_keys() == [14] * 5


# --- partial injection must not re-send what already landed ----------------

def test_failed_chunk_only_retypes_the_remainder(monkeypatch, wayland):
    """A multi-line dictation whose third chunk fails must not fall back to
    re-injecting the *entire* text, which leaves the document with the first
    chunks followed by a complete second copy of everything."""
    typed = []
    pasted = []

    def fake_paste(part, *args, **kwargs):
        pasted.append(part)
        return part != "third"  # third chunk fails

    monkeypatch.setattr(keyboard_output, "paste_text", fake_paste)
    monkeypatch.setattr(keyboard_output, "type_text", lambda t: typed.append(t) or True)
    monkeypatch.setattr(keyboard_output, "send_shift_enter", lambda: True)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: ("paste", "test"))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: None)

    marker = "\xa7SHIFT_ENTER\xa7"
    text = marker.join(["first", "second", "third", "fourth"])
    delivery.inject_text(text, "paste")

    assert typed, "nothing was retyped after the failure"
    retyped = "".join(typed)
    assert "first" not in retyped, f"re-injected a chunk that already landed: {retyped!r}"
    assert "second" not in retyped, f"re-injected a chunk that already landed: {retyped!r}"
    assert "third" in retyped, "the failed chunk was dropped"
    assert "fourth" in retyped, "the remaining chunk was dropped"


def test_undo_buffer_records_only_what_actually_landed(monkeypatch, wayland):
    """The buffer must match the document, or the next undo deletes the user's
    own writing. A failed typing run may have typed part of the text before it
    stopped, so neither this dictation nor the previous one is a safe length
    to delete: the buffer is emptied, and undo then deletes nothing."""
    monkeypatch.setattr(keyboard_output, "paste_text", lambda *a, **k: False)
    monkeypatch.setattr(keyboard_output, "type_text", lambda t: False)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: ("paste", "test"))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: None)
    rs.state.last_inserted_text = "previous dictation"

    delivery.inject_text("brand new text", "paste")

    assert rs.state.last_inserted_text == "", \
        "undo buffer kept a length that no longer matches the document"


def test_undo_buffer_updates_on_a_successful_injection(monkeypatch, wayland):
    monkeypatch.setattr(keyboard_output, "paste_text", lambda *a, **k: True)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: ("paste", "test"))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: None)
    rs.state.last_inserted_text = "previous"

    delivery.inject_text("brand new text", "paste")

    assert rs.state.last_inserted_text == "brand new text"


# --- undo must confirm the deletion before shrinking its buffer ------------

@pytest.fixture
def undo_env(monkeypatch):
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a, **k: None)
    rs.state.last_inserted_text = "hello world"
    rs.state.continue_mid_sentence = False
    yield
    rs.state.last_inserted_text = ""


def test_undo_leaves_its_buffer_alone_when_the_backspaces_fail(monkeypatch, undo_env):
    """Otherwise TuxTalk reports a successful undo, nothing is deleted, and the
    next undo deletes that many characters of the user's own writing."""
    monkeypatch.setattr(keyboard_output, "send_backspaces", lambda count: False)

    voice_commands.handle_undo("undo last word", beeps_on=False, notify_on=False)

    assert rs.state.last_inserted_text == "hello world"


def test_undo_shrinks_its_buffer_when_the_backspaces_land(monkeypatch, undo_env):
    monkeypatch.setattr(keyboard_output, "send_backspaces", lambda count: True)

    voice_commands.handle_undo("undo last word", beeps_on=False, notify_on=False)

    assert rs.state.last_inserted_text == "hello "


# --- line breaks are part of the text, and part of the report ---------------

def test_type_text_reports_failure_when_the_shift_enter_key_fails(monkeypatch):
    """A dictation containing "new line" is typed in parts with Shift+Enter
    between them, so keyboard_output.type_text must check what the key returns as well as
    the text parts. Otherwise the undo buffer counts a line break the
    document never got, and "undo that" backspaces into the user's own text."""
    monkeypatch.setattr(keyboard_output, "type_text_raw", lambda t: True)
    monkeypatch.setattr(keyboard_output, "send_shift_enter", lambda: False)

    from tuxtalk.output import virtual_keyboard
    with pytest.raises(virtual_keyboard.StoppedPartway):     # "hello" is in
        keyboard_output.type_text("hello§SHIFT_ENTER§world")


def test_type_text_reports_success_when_every_part_lands(monkeypatch):
    monkeypatch.setattr(keyboard_output, "type_text_raw", lambda t: True)
    monkeypatch.setattr(keyboard_output, "send_shift_enter", lambda: True)

    assert keyboard_output.type_text("hello§SHIFT_ENTER§world") is True


def test_type_text_still_reports_failure_when_a_text_part_fails(monkeypatch):
    monkeypatch.setattr(keyboard_output, "type_text_raw", lambda t: False)
    monkeypatch.setattr(keyboard_output, "send_shift_enter", lambda: True)

    assert keyboard_output.type_text("hello§SHIFT_ENTER§world") is False


def test_injection_method_forces_type_in_flatpak(monkeypatch):
    """Inside a Flatpak there is no wl-copy, and libei types directly — so the
    method must be 'type', never 'paste', regardless of the configured mode."""
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TalkType")
    for mode in ("auto", "paste", "type"):
        actual, _reason = delivery.determine_injection_method(mode)
        assert actual == "type", mode


def test_injection_method_respects_user_choice_on_host(monkeypatch):
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    assert delivery.determine_injection_method("paste")[0] == "paste"
    assert delivery.determine_injection_method("type")[0] == "type"


# --- Keystroke Typing (No Clipboard), from Christian Reiß's pull request #50 ----------------

@pytest.fixture
def untypable(monkeypatch):
    """A layout with no keys for the text, and the pastes made instead."""
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(focused_window, "look", lambda: ("editor", None))
    monkeypatch.setattr(focused_window, "window_class", lambda: "editor")
    pastes = []
    monkeypatch.setattr(keyboard_output, "paste_text", lambda text: pastes.append(text) or True)
    monkeypatch.setattr(keyboard_output, "paste_text_x11",
                        lambda text: pastes.append(text) or True)

    def no_keys(text):
        raise keyboard_layout.UntypableText("us", text)
    monkeypatch.setattr(keyboard_layout, "layout_key_events", no_keys)
    return pastes


@pytest.mark.parametrize("wayland_session", [True, False])
def test_without_the_clipboard_untypable_text_is_never_pasted(untypable, monkeypatch,
                                                              wayland_session):
    """The dictation fails (the notice points to Recent Dictations) rather
    than going through the clipboard; plain Keystroke Typing still pastes it."""
    monkeypatch.setattr(keyboard_output, "is_wayland_session", lambda: wayland_session)
    monkeypatch.setattr(live, "no_clipboard", True)
    assert delivery.inject_text("unsupported", "type_only") == "failed"
    assert untypable == []
    monkeypatch.setattr(live, "no_clipboard", False)
    assert delivery.inject_text("unsupported", "type") == "ok"
    assert untypable == ["unsupported"]


def test_every_way_text_is_typed_keeps_off_the_clipboard(untypable, monkeypatch):
    """A spoken web search and Fix a Word type through type_text, not the
    dictation's delivery: the setting is read there, so they keep to it too."""
    monkeypatch.setattr(keyboard_output, "is_wayland_session", lambda: True)
    monkeypatch.setattr(live, "no_clipboard", True)
    assert keyboard_output.type_text("ünsupported query") is False
    assert untypable == []


def test_without_the_clipboard_kde_editors_get_typed_line_breaks(monkeypatch, wayland):
    """Normally a pasted newline, so Kate's Smart Newline doesn't copy "$"
    onto the next line; without the clipboard, Shift+Enter instead."""
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(focused_window, "window_class", lambda: "org.kde.kate")
    monkeypatch.setattr(focused_window, "look", lambda: ("org.kde.kate", None))
    monkeypatch.setattr(live, "no_clipboard", True)
    typed = []
    monkeypatch.setattr(keyboard_output, "type_text_raw", lambda t: typed.append(t) or True)
    monkeypatch.setattr(keyboard_output, "send_shift_enter",
                        lambda: typed.append("Shift+Enter") or True)
    monkeypatch.setattr(keyboard_output, "paste_text",
                        lambda text: pytest.fail("this mode must not paste"))
    assert delivery.inject_text("first\nsecond", "type_only") == "ok"
    assert typed == ["first", "Shift+Enter", "second"]


def test_the_setting_turns_it_on_and_off(monkeypatch):
    from tuxtalk.config import Settings
    monkeypatch.setattr(live, "ai_engine", None)
    live.apply(Settings(injection_mode="type_only"))
    assert live.no_clipboard is True
    live.apply(Settings(injection_mode="auto"))
    assert live.no_clipboard is False


def test_auto_mode_pastes_without_scanning_processes(monkeypatch):
    """Auto always pastes, so the answer must not cost a pgrep over every
    process on each dictation."""
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")

    def no_subprocess(*a, **k):
        raise AssertionError("auto mode must not start a process")
    monkeypatch.setattr(keyboard_output.subprocess, "run", no_subprocess)

    assert delivery.determine_injection_method("auto")[0] == "paste"


# --- a typed line break must never run a terminal command --------------------
# Mint (X11) test, 2026-10-13: gnome-terminal treats Shift+Enter as Enter, so
# "first line new line second line" ran "First line." as a command.

MARK = "\xa7SHIFT_ENTER\xa7"


def _typing_into(monkeypatch, window_class, mode="type"):
    typed = []
    monkeypatch.setattr(keyboard_output, "type_text", lambda t: typed.append(t) or True)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: (mode, "test"))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: window_class)
    monkeypatch.setattr(focused_window, "look", lambda: (window_class, None))
    return typed


@pytest.mark.parametrize("window", ["Gnome-terminal", "org.kde.konsole", "xfce4-terminal"])
def test_typed_line_breaks_become_spaces_in_a_terminal(monkeypatch, window):
    typed = _typing_into(monkeypatch, window)
    assert delivery.inject_text(f"First line.{MARK}Second line.", "type") == "ok"
    assert typed == ["First line. Second line."]
    assert rs.state.last_inserted_text == "First line. Second line."


def test_a_snippet_newline_becomes_a_space_in_a_terminal(monkeypatch):
    typed = _typing_into(monkeypatch, "Gnome-terminal")
    delivery.inject_text("Best,\nRon", "type")
    assert typed == ["Best, Ron"]


def test_typed_line_breaks_stay_line_breaks_in_other_apps(monkeypatch):
    typed = _typing_into(monkeypatch, "xed")
    delivery.inject_text(f"First line.{MARK}Second line.", "type")
    assert typed == [f"First line.{MARK}Second line."]


def test_text_typed_after_a_failed_paste_has_no_breaks_in_a_terminal(monkeypatch, wayland):
    typed = _typing_into(monkeypatch, "org.kde.konsole", mode="paste")
    monkeypatch.setattr(keyboard_output, "paste_text", lambda *a, **k: False)
    delivery.inject_text(f"First line.{MARK}Second line.", "paste")
    assert typed and all(MARK not in t and "\n" not in t for t in typed)


def test_undo_counts_what_was_typed_after_a_failed_paste_in_a_terminal(monkeypatch, wayland):
    """The lines are joined with one space, spaces around the break and all,
    and undo must count that text, not the text as dictated: three
    characters longer here, so "undo that" deleted three of the user's own."""
    typed = _typing_into(monkeypatch, "org.kde.konsole", mode="paste")
    monkeypatch.setattr(keyboard_output, "paste_text", lambda *a, **k: False)
    assert delivery.inject_text(f"First line. {MARK} Second line.", "paste") == "ok"
    assert typed == ["First line. Second line."]
    assert rs.state.last_inserted_text == "First line. Second line."


# --- the remembered window is the one the text landed in -------------------

def _focus_moves_on_paste(monkeypatch, before, after):
    """The focus report says *before* until the paste lands, then *after*.
    On KDE, clicking the desktop reports plasmashell, then wl-copy's brief
    clipboard window hands the focus back to the last real window, so the
    text lands there (Ron, 2026-10-15)."""
    focus = {"now": before}

    def fake_paste(*a, **k):
        focus["now"] = after
        return True

    monkeypatch.setattr(keyboard_output, "paste_text", fake_paste)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: ("paste", "test"))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: focus["now"])
    monkeypatch.setattr(focused_window, "look", lambda: (focus["now"], None))


def test_the_window_the_text_landed_in_is_remembered(monkeypatch, wayland):
    """Ron clicked the desktop, dictated, and the text landed in Claude. Undo
    then refused to delete it there, saying it went to plasmashell."""
    _focus_moves_on_paste(monkeypatch, "plasmashell", "com.anthropic.Claude")
    assert delivery.inject_text("Testing 1, 2, 3. ", "paste") == "ok"
    assert rs.state.last_inserted_window == "com.anthropic.Claude"


def test_an_unknown_window_after_typing_keeps_the_one_before(monkeypatch, wayland):
    _focus_moves_on_paste(monkeypatch, "org.kde.kwrite", None)
    delivery.inject_text("Hello. ", "paste")
    assert rs.state.last_inserted_window == "org.kde.kwrite"


def test_a_switch_to_another_document_as_the_text_goes_in_leaves_nothing_to_undo(
        monkeypatch, wayland):
    """Two KWrite documents, one class: the user switched to the second just
    as the words went into the first. Taken for where they went, "delete
    last sentence" there deleted the second document's own text."""
    first, second = ("org.kde.kwrite", ("tray", "{a1}")), ("org.kde.kwrite", ("tray", "{b2}"))
    focus = [first]

    def paste_then_switch(*a, **k):
        focus[0] = second
        return True
    monkeypatch.setattr(keyboard_output, "paste_text", paste_then_switch)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: ("paste", "test"))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: focus[0][0])
    monkeypatch.setattr(focused_window, "look", lambda: focus[0])
    assert delivery.inject_text("Testing 1, 2, 3. ", "paste") == "ok"
    assert rs.state.last_inserted_text == ""


@pytest.mark.parametrize("mode", ["type", "auto"])
def test_a_tab_said_mid_sentence_is_four_spaces_in_claude_desktop_however_it_types(
        monkeypatch, mode):
    """With Keystroke Typing too: a real Tab there jumps to the Send button,
    and the next space typed sends the message halfway through."""
    typed = _typing_into(monkeypatch, "com.anthropic.Claude", mode="type")
    monkeypatch.setattr(keyboard_output, "type_text_raw", lambda t: typed.append(t) or True)
    assert delivery.inject_text("Name\taddress. ", mode) == "ok"
    assert typed == ["Name    address. "]
    assert rs.state.last_inserted_text == "Name    address. "


def test_a_stalled_wtype_is_killed_and_reported(monkeypatch):
    """wtype, used when TuxTalk can't make its virtual keyboard, has a time
    limit: a compositor that stalls would otherwise freeze dictation with no
    text and no error."""
    monkeypatch.setattr(keyboard_output, "which", lambda name: name == "wtype")
    monkeypatch.setattr(keyboard_output, "is_wayland_session", lambda: True)
    # No access to /dev/uinput: wtype is the way left to type.
    from tuxtalk.output import virtual_keyboard
    monkeypatch.setattr(virtual_keyboard, "_open", lambda: None)

    killed = []

    class HungProc:
        returncode = None

        def communicate(self, input=None, timeout=None):
            if not killed:
                raise subprocess.TimeoutExpired(cmd="wtype", timeout=timeout)
            return (b"", b"")

        def kill(self):
            killed.append(True)

    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: HungProc())

    with pytest.raises(virtual_keyboard.StoppedPartway):
        keyboard_output.type_text_raw("hello")      # some may be typed: never again
    assert killed, "a hung wtype must be killed, not left typing later"


@pytest.mark.parametrize("stderr, partway", [
    (b"Compositor does not support the virtual keyboard protocol", False),
    (b"Wayland connection failed", False),
    (b"Connection to the compositor lost", True)])
def test_a_failed_wtype_says_whether_it_may_have_typed(monkeypatch, stderr, partway):
    """A wtype that typed part and then failed said nothing went in, and the
    user typed it all again; one the desktop refuses outright typed nothing."""
    from tuxtalk.output import virtual_keyboard
    monkeypatch.setattr(keyboard_output, "which", lambda name: name == "wtype")
    monkeypatch.setattr(keyboard_output, "is_wayland_session", lambda: True)
    monkeypatch.setattr(virtual_keyboard, "_open", lambda: None)

    class Failed:
        returncode = 1

        def communicate(self, input=None, timeout=None):
            return b"", stderr
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: Failed())
    if partway:
        with pytest.raises(virtual_keyboard.StoppedPartway):
            keyboard_output.type_text_raw("hello")
    else:
        assert keyboard_output.type_text_raw("hello") is False


def test_what_a_failed_wtype_says_about_a_letter_stays_out_of_the_log(monkeypatch, caplog):
    """wtype's own error may quote the dictated character it stopped at."""
    from tuxtalk.output import virtual_keyboard
    monkeypatch.setattr(keyboard_output, "which", lambda name: name == "wtype")
    monkeypatch.setattr(keyboard_output, "is_wayland_session", lambda: True)
    monkeypatch.setattr(virtual_keyboard, "_open", lambda: None)

    class Failed:
        returncode = 1

        def communicate(self, input=None, timeout=None):
            return b"", b"Unable to map character 'Zebulon'"
    monkeypatch.setattr(keyboard_output.subprocess, "Popen", lambda *a, **k: Failed())
    caplog.set_level("DEBUG")
    with pytest.raises(virtual_keyboard.StoppedPartway):
        keyboard_output.type_text_raw("Zebulon")
    assert "wtype exited with 1" in caplog.text and "zebulon" not in caplog.text.lower()


def test_no_clipboard_turned_on_mid_dictation_holds_for_it(monkeypatch, wayland):
    """The dictation was queued with Auto; No Clipboard came on while it was
    transcribed (release review, Codex): it's typed, not pasted."""
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(live, "no_clipboard", True)
    assert delivery.determine_injection_method("auto")[0] == "type"
    assert delivery.determine_injection_method("paste")[0] == "type"


def test_fix_a_word_keeps_to_no_clipboard(monkeypatch, tmp_path):
    """Fix a Word types its fix in a process of its own, which never read
    the setting (release review, Claude): it does now, from the settings file."""
    import json
    from tuxtalk import config, fix_word_dialog
    from tuxtalk.output import virtual_keyboard
    monkeypatch.setattr(live, "no_clipboard", False)
    monkeypatch.setattr(config, "load_config", lambda: config.Settings(injection_mode="type_only"))
    monkeypatch.setattr(virtual_keyboard, "start", lambda: None)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    hand_over = tmp_path / "fix.json"
    hand_over.write_text(json.dumps({"text": "the word", "window": None, "where": None}))

    class Stop(Exception):
        pass

    def stop(*a, **k):
        raise Stop
    monkeypatch.setattr(fix_word_dialog, "_FixWordDialog", stop)
    with pytest.raises(Stop):
        fix_word_dialog.main(["--in-place", str(hand_over)])
    assert live.no_clipboard is True
