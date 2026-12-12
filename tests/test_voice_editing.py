"""Voice editing: select text, hold Shift + the dictation key, say how to
change it ("make this more formal"), and the selection is rewritten by the
local AI model.
"""
import threading
import types

import pytest

from conftest import KeyEvent
from tuxtalk import clipboard as cb
from voice_edit_rig import FakeBoard
from tuxtalk import keyboard_grab
from tuxtalk import keyboard_devices
from tuxtalk import keyboard_output
from tuxtalk.output_backends import VirtualKeyboardOutputBackend
from tuxtalk.beeps import CANCEL_BEEP, READY_BEEP
from tuxtalk import recording
from tuxtalk import pipeline


# --- 1. grabbing the selection ------------------------------------------------------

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
    test_the_edit_says_the_clipboard_could_not_be_used), and what the user
    had copied goes back over the app's copy."""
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


def test_a_failed_keystroke_means_no_selection(monkeypatch):
    board = FakeBoard()
    board.install(monkeypatch)
    text, _ = cb.copy_selection(lambda: False, sleep=lambda s: None)
    assert text is None and board.data == b"what I copied"


# --- 2. the AI engine edits -----------------------------------------------------------

import io
import json

from tuxtalk import ai_cleanup, ai_download, ai_server, engine_process


class Reply:
    def __init__(self, content):
        self.body = json.dumps({"choices": [{"message": {"content": content}}]}).encode()

    def __enter__(self):
        return io.BytesIO(self.body)

    def __exit__(self, *a):
        return False


@pytest.fixture
def engine(monkeypatch):
    sent = []
    e = ai_cleanup.CorrectionEngine(ai_server.AIServer(warm_up=ai_cleanup.warm_up_messages()))
    e.server._port, e.server._key = 1234, "k"
    e.server._ready.set()

    def urlopen(request, timeout):
        sent.append((json.loads(request.data), timeout))
        return Reply("  We completed the electrical work today.  ")
    monkeypatch.setattr(engine_process, "open_local", urlopen)
    e.sent = sent
    return e


def test_edit_sends_the_text_and_instruction_with_examples(engine):
    out = engine.edit("We finished the electrical today.", "make it sound more professional")
    assert out == "We completed the electrical work today."
    body, _ = engine.sent[0]
    msgs = body["messages"]
    assert msgs[0]["role"] == "system" and "never answer it" in msgs[0]["content"]
    assert len(msgs) == 1 + 2 * len(ai_cleanup.EDIT_EXAMPLES) + 1
    assert msgs[-1]["content"] == ("TEXT:\nWe finished the electrical today.\n\n"
                                   "INSTRUCTION: make it sound more professional")
    assert body["temperature"] == 0


def test_edit_allows_room_for_a_longer_answer(engine):
    engine.edit("x" * 2000, "turn this into a bullet list")
    body, timeout = engine.sent[0]
    assert body["max_tokens"] >= 1000 and timeout >= 20


def test_edit_waits_for_the_engine_to_be_ready(engine):
    engine.server._ready.clear()
    assert engine.edit("text", "shorten this") is None
    assert engine.sent == []


def test_the_engine_has_room_for_a_selection(monkeypatch):
    """2048 tokens held the self-correction prompt; an edit carries up to
    MAX_EDIT_CHARS of text plus the answer."""
    import types
    started = []
    engine = ai_cleanup.CorrectionEngine(
        ai_server.AIServer(warm_up=ai_cleanup.warm_up_messages()))
    monkeypatch.setattr(ai_download, "is_installed", lambda setting=None: True)
    monkeypatch.setattr(ai_server, "kill_orphaned_engines", lambda: 0)
    monkeypatch.setattr(ai_download, "server_binary", lambda: "/x/llama-server")
    monkeypatch.setattr(ai_download, "model_path", lambda setting=None: "/x/model.gguf")
    monkeypatch.setattr(ai_server.subprocess, "Popen",
                        lambda argv, **k: started.append(argv)
                        or types.SimpleNamespace(pid=42, stderr=io.BytesIO()))
    monkeypatch.setattr(engine.server, "_wait_until_ready", lambda proc, output: None)
    engine.start()
    argv = started[0]
    assert int(argv[argv.index("-c") + 1]) >= 4096


# --- 3. the setting and the engine --------------------------------------------------

from tuxtalk import config
from tuxtalk import hotkeys
from tuxtalk import voice_edit
from tuxtalk import focused_window
from tuxtalk import notices
from tuxtalk import delivery
from tuxtalk import dictation_text
from tuxtalk import engine as speech_engine
from tuxtalk import live_settings as live
from tuxtalk import recording_state as rs


class FakeEngine:
    """The AI engine: counts its starts, and says when it's stopped (on a
    thread of its own, as live_settings stops it)."""
    started = 0

    def __init__(self, server):
        self.stopped = threading.Event()

    def start(self):
        FakeEngine.started += 1

    def stop(self):
        self.stopped.set()


@pytest.fixture
def no_engine(monkeypatch):
    monkeypatch.setattr(ai_cleanup, "CorrectionEngine", FakeEngine)
    monkeypatch.setattr(ai_download, "is_installed", lambda setting=None: True)
    monkeypatch.setattr(live, "ai_engine", None)
    monkeypatch.setattr(live, "ai_corrections", False)
    monkeypatch.setattr(live, "voice_editing", False)
    FakeEngine.started = 0


def test_off_by_default():
    assert config.Settings().voice_editing is False


def test_voice_editing_alone_starts_the_engine_but_not_self_corrections(no_engine):
    live.apply(config.Settings(voice_editing=True))
    assert FakeEngine.started == 1
    assert live.voice_editing is True and live.ai_corrections is False


def test_self_corrections_are_skipped_while_only_voice_editing_is_on(no_engine, monkeypatch):
    live.apply(config.Settings(voice_editing=True))
    called = []
    monkeypatch.setattr(ai_cleanup, "fix_self_corrections", lambda t, e, _: called.append(t) or t)
    monkeypatch.setattr(live, "commands", {})
    dictation_text.prepare_text("order two boxes, no wait, three boxes", True, True, False, settings=live)
    assert called == []


def test_the_engine_stops_when_both_are_off(no_engine):
    live.apply(config.Settings(voice_editing=True, ai_corrections=True))
    engine = live.ai_engine
    live.apply(config.Settings(voice_editing=False, ai_corrections=False))
    assert live.ai_engine is None
    assert engine.stopped.wait(5)


def test_turning_one_off_keeps_the_engine_for_the_other(no_engine):
    live.apply(config.Settings(voice_editing=True, ai_corrections=True))
    engine = live.ai_engine
    live.apply(config.Settings(voice_editing=True, ai_corrections=False))
    assert live.ai_engine is engine and not engine.stopped.is_set()


# --- 4. Shift + the dictation key, and the edit itself --------------------------------

from evdev import ecodes
import numpy as np

from voice_edit_rig import fake_edit_world

F8, F9 = ecodes.KEY_F8, ecodes.KEY_F9
SHIFT = ecodes.KEY_LEFTSHIFT


class Cfg:
    beeps = False
    notify = False
    smart_quotes = True
    language = ""
    auto_space = True
    auto_period = True
    injection_mode = "type"


@pytest.fixture
def keyloop(monkeypatch):
    """_handle_key_event with recording and grabs recorded, not performed."""
    seen = {"starts": [], "stops": 0, "grab_codes": []}
    monkeypatch.setattr(live, "voice_editing", True)
    monkeypatch.setattr(rs.state, "is_recording", False)
    monkeypatch.setattr(rs.state.current, "edit_mode", False)
    monkeypatch.setattr(keyboard_grab, "grab_keyboards_hiding", lambda devs, codes: seen["grab_codes"].append(set(codes)))
    monkeypatch.setattr(keyboard_grab, "release_all", lambda: None)

    def start(beeps, notify, idx, from_toggle=False, edit_mode=False, held_send=False):
        seen["starts"].append({"from_toggle": from_toggle, "edit_mode": edit_mode})
        rs.state.is_recording = True
        rs.state.current.edit_mode = edit_mode
        return rs.state.current

    def stop(*a, **k):
        seen["stops"] += 1
        rs.state.is_recording = False
    monkeypatch.setattr(recording, "start_recording", start)
    monkeypatch.setattr(pipeline, "stop_recording", stop)
    monkeypatch.setattr(recording, "toggle_pressed_while_recording", lambda beeps: False)
    return seen


def key(code, value, held):
    hotkeys._handle_key_event(KeyEvent(code, value), F8, F9, None, held, [], Cfg(), 0)


def test_shift_f8_starts_an_edit_and_hides_shift_from_the_desktop(keyloop):
    key(F8, 1, {SHIFT})
    assert keyloop["starts"] == [{"from_toggle": False, "edit_mode": True}]
    assert keyloop["grab_codes"][0] == {F8, SHIFT}


def test_plain_f8_still_dictates(keyloop):
    key(F8, 1, set())
    assert keyloop["starts"][0]["edit_mode"] is False


def test_with_voice_editing_off_shift_f8_is_left_to_the_app(keyloop, monkeypatch):
    """The desktop doesn't hold Shift+F8 back then, so the app gets it: a
    dictation as well would answer one key twice."""
    monkeypatch.setattr(live, "voice_editing", False)
    key(F8, 1, {SHIFT})
    key(F9, 1, {SHIFT})
    assert keyloop["starts"] == []


@pytest.mark.parametrize("voice_editing", [False, True])
@pytest.mark.parametrize("mods", [(), ("Shift",), ("Alt",), ("Ctrl",), ("Ctrl", "Shift"), ("Meta",)])
def test_a_dictation_key_starts_only_as_the_desktop_holds_it(keyloop, monkeypatch,
                                                              voice_editing, mods):
    """What KDE, GNOME, COSMIC and the X server keep from the app
    (kwin_hotkeys.wanted_shortcuts) is exactly what starts a dictation.
    Alt+F8, which resizes the window on KDE and GNOME, did both."""
    import types
    from tuxtalk import kwin_hotkeys
    codes = {"Shift": SHIFT, "Alt": ecodes.KEY_LEFTALT, "Ctrl": ecodes.KEY_LEFTCTRL,
             "Meta": ecodes.KEY_LEFTMETA}
    monkeypatch.setattr(live, "voice_editing", voice_editing)
    cfg = types.SimpleNamespace(hotkey="F8", toggle_hotkey="F9", voice_commands_hotkey="",
                                paste_last_hotkey="", voice_editing=voice_editing)
    held = {qt for _name, _text, qt in kwin_hotkeys.wanted_shortcuts(cfg)}
    for code, name in ((F8, "F8"), (F9, "F9")):
        keyloop["starts"].clear()
        rs.state.is_recording = False
        key(code, 1, {codes[m] for m in mods})
        assert bool(keyloop["starts"]) == ("+".join(mods + (name,)) in held), name


def test_shift_f9_edits_without_arming_hands_free(keyloop):
    key(F9, 1, {SHIFT})
    assert keyloop["starts"] == [{"from_toggle": False, "edit_mode": True}]


@pytest.fixture
def edit_env(monkeypatch):
    """_transcribe_and_edit with every outside part faked (voice_edit_rig)."""
    return fake_edit_world(monkeypatch)


def run_edit(where=None):
    frames = [np.full(16000, 1000, dtype=np.int16).tobytes()]
    voice_edit.transcribe_and_edit(frames, 16000, False, "", "type", rs.state.current.message,
                                   where)


def test_esc_while_the_ai_rewrites_leaves_the_selection_alone(edit_env, monkeypatch):
    """"edit that" said in a phrase of a recording still going, then Esc
    while the AI rewrote it: the rewrite was typed over the selection."""
    message = rs.state.current.message
    answer = edit_env["engine"].edit

    def esc_meanwhile(text, instruction):
        message.cancelled = True
        return answer(text, instruction)
    monkeypatch.setattr(edit_env["engine"], "edit", esc_meanwhile)
    run_edit()
    assert edit_env["typed"] == [] and edit_env["history"] == []


def test_a_shift_f8_selection_stays_after_esc(edit_env, monkeypatch):
    """The user's own selection is theirs: nothing presses a key over it."""
    pressed = []
    monkeypatch.setattr(keyboard_output, "output_backend",
                        lambda: types.SimpleNamespace(press_keys=lambda *a, **k: pressed.append(a)))
    monkeypatch.setattr(rs.state.current.message, "cancelled", True)
    run_edit()
    assert pressed == [] and edit_env["typed"] == []


def test_edit_that_rewrites_what_it_selected_however_the_lines_are_spaced(edit_env):
    """The selection holds the dictation, with the app's own line ends and
    spaces: that is the text "edit that" counted back over."""
    done = voice_edit.edit_selection(lambda: "make it more professional", False, "type",
                                     "org.kde.kwrite", 0.0, rs.state.current.message,
                                     expected="We finished  the\nelectrical today. ")
    assert done and edit_env["typed"] == ["We completed the electrical work today."]


def test_edit_that_accepts_what_the_apps_autocorrect_did_to_it(edit_env):
    """LibreOffice Writer curls the apostrophe and capitalises the sentence
    TuxTalk typed: still the dictation, so it's rewritten."""
    edit_env["selection"]["text"] = "It\u2019s a test \u2013 \u201cdone\u201d\u2026"
    done = voice_edit.edit_selection(lambda: "make it more professional", False, "type",
                                     "org.kde.kwrite", 0.0, rs.state.current.message,
                                     expected='it\'s a test - "done"...')
    assert done and edit_env["typed"] == ["We completed the electrical work today."]


def test_edit_that_leaves_text_changed_by_hand_alone(edit_env, monkeypatch):
    """"edit that" counts back the last dictation's length from the cursor.
    Typed into by hand since, or with the cursor moved, that selects other
    text, which the AI then rewrote."""
    problems = []
    monkeypatch.setattr(notices, "edit_problem", lambda kind, beeps: problems.append(kind))
    edit_env["selection"]["text"] = "the electrical today. Then lunch."
    done = voice_edit.edit_selection(lambda: "make it more professional", False, "type",
                                     "org.kde.kwrite", 0.0, rs.state.current.message,
                                     expected="We finished the electrical today.")
    assert not done and edit_env["typed"] == [] and problems == ["not_the_dictation"]
    assert edit_env["put_back"] == 2    # after the edit's copy, and the look before letting go


def test_an_edit_waiting_its_turn_leaves_another_windows_selection_alone(edit_env, monkeypatch):
    """Shift+F8 let go in one KWrite document while a dictation was still
    typing; a click into a second one and a selection there before the
    edit's turn came: that selection was rewritten."""
    copied = []
    monkeypatch.setattr(cb, "copy_selection", lambda send_copy, **_: copied.append(1))
    monkeypatch.setattr(focused_window, "look", lambda: ("org.kde.kwrite", ("tray", "{second}")))
    monkeypatch.setattr(notices, "edit_problem", lambda kind, beeps: edit_env["notices"].append(kind))
    run_edit(where=("org.kde.kwrite", ("tray", "{first}")))
    assert copied == [] and edit_env["typed"] == [] and edit_env["notices"] == ["focus_moved"]


def test_a_rewrite_never_goes_into_another_window_of_the_same_app(edit_env, monkeypatch):
    """The selection was copied in one KWrite document; a click into a
    second while the AI worked: the rewrite went in there, over whatever it
    had selected, as only the app was compared."""
    first, second = ("org.kde.kwrite", ("tray", "{first}")), ("org.kde.kwrite", ("tray", "{second}"))
    looks = iter([first])                       # the check at the edit's start, then...
    monkeypatch.setattr(focused_window, "look", lambda: next(looks, second))
    monkeypatch.setattr(notices, "edit_problem", lambda kind, beeps: edit_env["notices"].append(kind))
    run_edit(where=first)
    assert edit_env["engine"].asked and edit_env["typed"] == []
    assert edit_env["notices"] == ["window_changed"]


@pytest.mark.parametrize("said, focused", [
    ("Delete this.", "org.kde.kwrite"),
    ("Make this bold.", "libreoffice-writer"),
])
def test_no_key_goes_to_a_window_switched_to_while_it_waited(edit_env, keyboard, monkeypatch,
                                                            said, focused):
    """Every check passed, then the key waited (a Right Ctrl dictation key
    still down, or the password-field question): a click into a second
    document of the same app meanwhile got the Delete or the Ctrl+B."""
    first, second = (focused, ("tray", "{first}")), (focused, ("tray", "{second}"))
    now = {"look": first}
    monkeypatch.setattr(focused_window, "look", lambda: now["look"])
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: focused)
    monkeypatch.setattr("tuxtalk.keyboard_layout.active_layout", lambda: ("us", "", ""))
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: said)

    def wait_while_held(destination=None):
        def before_press():
            now["look"] = second                # the click, while the key waited
        return before_press
    monkeypatch.setattr("tuxtalk.modifier_hotkeys.wait_while_held", wait_while_held)
    run_edit(where=first)
    assert keyboard.events == [] and edit_env["typed"] == []
    assert len(edit_env["notices"]) == 1 and "switched windows" in edit_env["notices"][0]


def test_no_ctrl_c_goes_to_a_terminal_switched_to_during_the_password_check(edit_env, keyboard,
                                                                            monkeypatch):
    """The selection is copied with Ctrl+C after the password-field question,
    which can take a quarter of a second: in a terminal clicked into
    meanwhile, Ctrl+C stopped the program running there."""
    kwrite, konsole = ("org.kde.kwrite", ("tray", "{kwrite}")), ("org.kde.konsole", ("tray", "{konsole}"))
    now = {"look": kwrite}
    monkeypatch.setattr(focused_window, "look", lambda: now["look"])
    monkeypatch.setattr("tuxtalk.keyboard_layout.active_layout", lambda: ("us", "", ""))

    def password_check(beeps):
        now["look"] = konsole                   # the click, while it was asked
        return False
    monkeypatch.setattr(notices, "refuse_password_field", password_check)

    def copy_selection(send_copy, **_):
        return ("selected text" if send_copy() else None), lambda also=(): None
    monkeypatch.setattr(cb, "copy_selection", copy_selection)
    run_edit(where=kwrite)
    assert keyboard.events == [] and edit_env["typed"] == []
    assert len(edit_env["notices"]) == 1 and "switched windows" in edit_env["notices"][0]

def test_a_rewrite_goes_only_into_the_window_the_edit_started_in(edit_env, monkeypatch):
    """Checked once more right before its keys (delivery.inject_text's
    *into*): a click into another document after the last check here must
    not get the rewrite either."""
    first = ("org.kde.kwrite", ("tray", "{first}"))
    monkeypatch.setattr(focused_window, "look", lambda: first)
    into = []
    monkeypatch.setattr(delivery, "inject_text",
                        lambda text, mode, one_block=False, **kw: into.append(kw.get("into")) or "ok")
    run_edit(where=first)
    assert into == [first]

def test_a_rewrite_kept_out_of_another_window_says_the_window_changed(edit_env, monkeypatch):
    """Its notice was the dictation's, about waiting for Right Ctrl or Right
    Alt to come up, to an F8 user who never pressed either."""
    monkeypatch.setattr(delivery, "inject_text", lambda text, mode, **kw: "moved")
    run_edit()
    from tuxtalk import edit_notices
    assert edit_env["notices"] == [edit_notices.NOTICES["window_changed"]]


def test_a_selection_changed_while_the_ai_worked_is_left_alone(edit_env, monkeypatch):
    """Select paragraph A, ask for it shorter, then select paragraph B while
    the AI works: A's rewrite replaced B."""
    answer = edit_env["engine"].edit

    def select_other_text_meanwhile(text, instruction):
        edit_env["selection"]["text"] = "Paragraph B, which the user selected next."
        return answer(text, instruction)
    monkeypatch.setattr(edit_env["engine"], "edit", select_other_text_meanwhile)
    run_edit()
    from tuxtalk import edit_notices
    assert edit_env["typed"] == []
    assert edit_env["history"] == ["We completed the electrical work today."]
    assert edit_env["notices"] == [edit_notices.NOTICES["selection_changed"]]


def test_a_selection_changed_during_an_edit_done_in_code_doesnt_blame_the_ai(
        edit_env, monkeypatch):
    """"remove the commas" needs no AI, yet the notice for a selection
    changed meanwhile said "while the AI was working"."""
    from tuxtalk import clipboard, edit_notices
    from tuxtalk import engine as speech_engine
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "remove the commas")
    edit_env["selection"]["text"] = "Eggs, milk, bread."
    first_copy = clipboard.copy_selection

    def copy_then_select_other_text(send_copy, **kw):
        copied = first_copy(send_copy, **kw)
        edit_env["selection"]["text"] = "Paragraph B, which the user selected next."
        return copied
    monkeypatch.setattr(clipboard, "copy_selection", copy_then_select_other_text)
    run_edit()
    assert edit_env["typed"] == [] and edit_env["engine"].asked == []
    assert edit_env["notices"] == [edit_notices.NOTICES["selection_changed"]]
    assert "AI" not in edit_env["notices"][0]


def test_a_selection_clicked_away_while_the_ai_worked_says_it_changed(edit_env, monkeypatch):
    """Clicking away (nothing selected any more) said the clipboard couldn't
    be used, which wasn't so: the selection changed, and the rewrite waits in
    Recent Dictations."""
    answer = edit_env["engine"].edit

    def click_away_meanwhile(text, instruction):
        edit_env["selection"]["text"] = ""
        return answer(text, instruction)
    monkeypatch.setattr(edit_env["engine"], "edit", click_away_meanwhile)
    run_edit()
    from tuxtalk import edit_notices
    assert edit_env["typed"] == []
    assert edit_env["history"] == ["We completed the electrical work today."]
    assert edit_env["notices"] == [edit_notices.NOTICES["selection_changed"]]


@pytest.mark.parametrize("meanwhile", ["we finished the electrical today.",
                                       "    We finished the electrical today."])
def test_a_case_or_indent_changed_meanwhile_is_left_alone(edit_env, monkeypatch, meanwhile):
    """Changed only in its capitals or indent while the AI worked, the
    selection still matched, and the rewrite undid the change."""
    answer = edit_env["engine"].edit

    def change_meanwhile(text, instruction):
        edit_env["selection"]["text"] = meanwhile
        return answer(text, instruction)
    monkeypatch.setattr(edit_env["engine"], "edit", change_meanwhile)
    run_edit()
    assert edit_env["typed"] == []


def test_a_selection_that_cant_be_read_again_says_so(edit_env, monkeypatch):
    """A failed second copy isn't a changed selection."""
    from tuxtalk import edit_notices
    answer = edit_env["engine"].edit

    def clipboard_gone(text, instruction):
        def unavailable(send_copy, **_):
            raise cb.ClipboardUnavailable("gone")
        monkeypatch.setattr(cb, "copy_selection", unavailable)
        return answer(text, instruction)
    monkeypatch.setattr(edit_env["engine"], "edit", clipboard_gone)
    run_edit()
    assert edit_env["typed"] == []
    assert edit_env["notices"] == [edit_notices.NOTICES["no_clipboard"]]


def test_an_edit_replaces_the_selection(edit_env):
    run_edit()
    assert edit_env["engine"].asked == [("We finished the electrical today.", "make it more professional")]
    assert edit_env["typed"] == ["We completed the electrical work today."]
    assert edit_env["history"] == ["We completed the electrical work today."]
    # Once for the second look at the selection, once for the user's clipboard.
    assert edit_env["put_back"] == 2 and edit_env["notices"] == []


def test_a_multi_line_rewrite_goes_in_as_one_block(edit_env, monkeypatch):
    """Line by line with Enter in between, KWrite continues each "- " list
    line and the dashes pile up ("- - 2", "- - - 3")."""
    calls = []
    monkeypatch.setattr(delivery, "inject_text", lambda text, mode, one_block=False, **kw: calls.append((text, one_block)) or "ok")
    edit_env["engine"].answer = "- Buy plywood\n- Call George"
    run_edit()
    assert calls == [("- Buy plywood\n- Call George", True)]


@pytest.mark.parametrize("setup, words", [
    (lambda env: env["selection"].update(text=None), "Select the text"),
    (lambda env: env["selection"].update(text="x" * 3001), "too much text"),
    (lambda env: setattr(env["engine"], "ready", False), "still starting"),
    (lambda env: setattr(env["engine"], "answer", None), "may already read that way"),
    (lambda env: setattr(env["engine"], "answer", "We finished the electrical today."), "may already read that way"),
])
def test_each_problem_says_what_to_do(edit_env, setup, words):
    setup(edit_env)
    run_edit()
    assert edit_env["typed"] == []
    assert len(edit_env["notices"]) == 1 and words in edit_env["notices"][0]
    assert edit_env["beeps"] == [CANCEL_BEEP]


def test_without_the_ai_downloaded_it_says_where_to_turn_it_on(edit_env, monkeypatch):
    monkeypatch.setattr(live, "ai_engine", None)
    run_edit()
    assert "Preferences" in edit_env["notices"][0] and edit_env["typed"] == []


def test_in_a_password_field_the_selection_isnt_even_read(edit_env, monkeypatch):
    from tuxtalk import atspi_helper
    monkeypatch.setattr(atspi_helper, "focused_is_password", lambda *a, **k: True)
    monkeypatch.setattr(cb, "copy_selection", lambda send_copy, **_: pytest.fail("read the selection"))
    run_edit()
    assert edit_env["typed"] == [] and edit_env["history"] == []
    assert edit_env["engine"].asked == [] and edit_env["beeps"] == [CANCEL_BEEP]


def test_a_rewrite_is_not_typed_or_kept_if_the_focus_moved_to_a_password_field(edit_env,
                                                                                monkeypatch):
    from tuxtalk import atspi_helper
    answers = [False]       # a text box at the start, a password field by the end
    monkeypatch.setattr(atspi_helper, "focused_is_password",
                        lambda *a, **k: answers.pop(0) if answers else True)
    run_edit()
    assert edit_env["typed"] == [] and edit_env["history"] == []
    assert edit_env["beeps"] == [CANCEL_BEEP] and edit_env["put_back"] == 1


def test_the_clipboard_comes_back_even_when_typing_fails(edit_env, monkeypatch):
    monkeypatch.setattr(delivery, "inject_text", lambda text, mode, one_block=False, **kw: (_ for _ in ()).throw(RuntimeError("boom")))
    run_edit()
    assert edit_env["put_back"] == 2        # the second look's, then the user's


# --- 5. KDE and GNOME hold Shift + the keys back -----------------------------------------

from tuxtalk import kwin_hotkeys, gnome_hotkeys


def _keys(cfg):
    return [k for _n, _w, k in kwin_hotkeys.wanted_shortcuts(cfg)]


def test_shift_keys_are_claimed_only_with_voice_editing_on():
    on = config.Settings(hotkey="F8", toggle_hotkey="F9", voice_editing=True)
    off = config.Settings(hotkey="F8", toggle_hotkey="F9", voice_editing=False)
    assert {"Shift+F8", "Shift+F9"} <= set(_keys(on))
    assert "Shift+F8" not in _keys(off) and "Shift+F9" not in _keys(off)


def test_gnome_gets_them_as_accelerators():
    on = config.Settings(hotkey="F8", toggle_hotkey="F9", voice_editing=True)
    assert "<Shift>F8" in gnome_hotkeys.accelerators(on)


# --- Shift release, the clipboard, terminals and window changes --------------------------

class FakeKeyboard:
    """A keyboard whose held keys change over successive active_keys() calls."""
    def __init__(self, held_sequence):
        self.seq = list(held_sequence)

    def active_keys(self):
        return self.seq.pop(0) if len(self.seq) > 1 else self.seq[0]


def test_stopping_with_shift_waits_for_it_without_injecting_keys(keyloop, monkeypatch):
    """Injected key events replayed after a slow edit would start a new
    recording, so TuxTalk just waits for the real Shift release."""
    monkeypatch.setattr(keyboard_devices, "is_keyboard_device", lambda d: True)
    kb = FakeKeyboard([[SHIFT], [SHIFT], []])
    key(F9, 1, {SHIFT})
    keyloop["grab_codes"].clear()
    hotkeys._handle_key_event(KeyEvent(F9, 1), F8, F9, None, {SHIFT}, [kb], Cfg(), 0)
    assert keyloop["stops"] == 1 and keyloop["grab_codes"] == []


def test_shift_held_too_long_cancels_the_edit(keyloop, monkeypatch):
    monkeypatch.setattr(keyboard_devices, "is_keyboard_device", lambda d: True)
    monkeypatch.setattr(hotkeys, "EDIT_SHIFT_WAIT_S", 0.05)
    cancelled = []
    monkeypatch.setattr(recording, "cancel_recording",
                        lambda rec, b, n, reason="": cancelled.append(reason))
    key(F9, 1, {SHIFT})
    hotkeys._handle_key_event(KeyEvent(F9, 1), F8, F9, None, {SHIFT}, [FakeKeyboard([[SHIFT]])],
                              Cfg(), 0)
    assert keyloop["stops"] == 0 and cancelled and "Shift" in cancelled[0]


class HelperRefusal(FakeKeyboard):
    """The hotkey helper as the loop sees it, whose answer to hiding the
    hold key and Shift was *hidden* (no: a mouse too, or a keyboard it may
    only read, held that Shift, and the desktop saw it down all along)."""
    def __init__(self, held_sequence, hidden):
        super().__init__(held_sequence)
        self.hidden = hidden


@pytest.fixture
def hold_edit(keyloop, monkeypatch):
    """A Shift+F8 edit through the hotkey helper: returns hold(keyboard),
    which presses Shift+F8 and lets go of F8, and what was cancelled."""
    from tuxtalk import modifier_hotkeys
    monkeypatch.setattr(modifier_hotkeys, "_noted", ([], frozenset()))
    monkeypatch.setattr(modifier_hotkeys, "_hidden", (frozenset(), ()))
    monkeypatch.setattr(keyboard_devices, "is_keyboard_device", lambda d: True)
    monkeypatch.setattr(modifier_hotkeys, "is_keyboard_device", lambda d: True)
    monkeypatch.setattr(hotkeys, "EDIT_SHIFT_WAIT_S", 0.05)
    cancelled = []
    monkeypatch.setattr(recording, "cancel_recording",
                        lambda rec, b, n, reason="": cancelled.append(reason))
    # As the real grab and release do it: the helper's keyboard noted with
    # the keys asked hidden, and forgotten when the grab ends.
    monkeypatch.setattr(keyboard_grab, "release_all", lambda: modifier_hotkeys.note_hidden(()))

    def hold(kb):
        modifier_hotkeys.note([kb], F8, F9)
        monkeypatch.setattr(keyboard_grab, "grab_keyboards_hiding",
                            lambda devs, codes: modifier_hotkeys.note_hidden(codes, [kb]))
        hotkeys._handle_key_event(KeyEvent(F8, 1), F8, F9, None, {SHIFT}, [kb], Cfg(), 0)
        hotkeys._handle_key_event(KeyEvent(F8, 0), F8, F9, None, {SHIFT}, [kb], Cfg(), 0)
    return hold, cancelled


def test_a_hold_edit_waits_for_a_shift_the_helper_couldnt_hide(hold_edit, keyloop):
    """The desktop still saw Shift down when F8 came up, so the edit's
    Ctrl+C would have arrived as Ctrl+Shift+C (a browser's inspector)."""
    hold, cancelled = hold_edit
    kb = HelperRefusal([[SHIFT], [SHIFT], []], hidden=False)
    hold(kb)
    assert keyloop["stops"] == 1 and cancelled == [] and kb.seq == [[]]


def test_a_hold_edit_with_that_shift_held_on_is_cancelled_before_any_key(hold_edit, keyloop):
    hold, cancelled = hold_edit
    hold(HelperRefusal([[SHIFT]], hidden=False))
    assert keyloop["stops"] == 0 and cancelled and "Shift" in cancelled[0]


def test_a_hold_edit_whose_shift_was_hidden_goes_on_at_once(hold_edit, keyloop):
    """The desktop was told Shift went up: still held, it's no harm."""
    hold, cancelled = hold_edit
    hold(HelperRefusal([[SHIFT]], hidden=True))
    assert keyloop["stops"] == 1 and cancelled == []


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
    assert written[-1] == "text/uri-list"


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


def test_each_ai_request_logs_how_long_it_took(engine, monkeypatch, caplog):
    """On a slow processor an answer can come after its time limit, and the
    words are typed as said: the log shows how close each one came."""
    import logging
    caplog.set_level(logging.INFO)
    engine.edit("some text", "make this more formal")

    def too_slow(request, timeout):
        raise TimeoutError("timed out")
    monkeypatch.setattr(engine_process, "open_local", too_slow)
    engine.correct("Meet at 3, no wait, 4.")
    assert "answered in" in caplog.text
    assert "failed after" in caplog.text and "the limit is 6.0 s" in caplog.text


def test_a_cut_off_answer_is_not_used(engine, monkeypatch):
    def urlopen(request, timeout):
        body = json.dumps({"choices": [{"message": {"content": "half a rewr"},
                                        "finish_reason": "length"}]}).encode()
        return type("R", (), {"__enter__": lambda s: io.BytesIO(body), "__exit__": lambda s, *a: False})()
    monkeypatch.setattr(engine_process, "open_local", urlopen)
    assert engine.edit("some long text", "translate this to Japanese") is None


def test_no_edit_in_a_terminal(edit_env, monkeypatch):
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: "org.kde.konsole")
    run_edit()
    assert edit_env["typed"] == [] and "terminal" in edit_env["notices"][0]


def test_an_unknown_window_that_is_a_terminal_gets_no_ctrl_c(edit_env, monkeypatch):
    """GNOME without TuxTalk's extension: Ctrl+C in GNOME Terminal or Ptyxis
    would stop the program running there."""
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: None)
    monkeypatch.setattr("tuxtalk.focused_window.unknown_is_terminal", lambda: True)
    run_edit()
    assert edit_env["typed"] == [] and "terminal" in edit_env["notices"][0]


def test_an_unknown_window_that_isnt_a_terminal_is_edited(edit_env, monkeypatch):
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: None)
    monkeypatch.setattr("tuxtalk.focused_window.unknown_is_terminal", lambda: False)
    run_edit()
    assert edit_env["typed"] == ["We completed the electrical work today."]


def test_a_window_change_while_the_ai_works_keeps_the_rewrite_safe(edit_env, monkeypatch):
    classes = iter(["org.kde.kwrite", "org.mozilla.firefox"])
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: next(classes))
    run_edit()
    assert edit_env["typed"] == []
    assert edit_env["history"] == ["We completed the electrical work today."]
    assert "Recent Dictations" in edit_env["notices"][0]


# --- primary selection, links, pasted rewrites and the toggle key ---------------------------

def test_an_app_without_primary_selection_keeps_a_line_selection(monkeypatch):
    board = FakeBoard(selected="a triple-clicked line\n")
    board.install(monkeypatch)
    monkeypatch.setattr(cb, "_primary_to_keep", lambda *_: None)
    text, _ = cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    assert text == "a triple-clicked line\n"


def test_a_copied_link_stays_text(monkeypatch):
    """A browser offers a link as text/uri-list and text; only a file manager's
    copy is files."""
    assert cb.best_type(["text/uri-list", "text/plain;charset=utf-8"]) == "text/plain;charset=utf-8"
    assert cb.best_type(["text/uri-list", "x-special/gnome-copied-files", "text/plain"]) == "text/uri-list"


def test_a_line_by_line_pasted_rewrite_still_restores(edit_env, monkeypatch):
    """Paste mode pastes each line on its own, leaving only the last one."""
    alsos = []
    monkeypatch.setattr(cb, "copy_selection", lambda send, **_: ("old text", lambda also=(): alsos.append(set(also))))
    edit_env["engine"].answer = "- Buy plywood\n- Call George"
    run_edit()
    assert "- Call George" in alsos[-1]     # the user's clipboard comes back last


def test_tapping_the_toggle_key_during_a_hold_edit_lets_go_of_the_keyboard(keyloop, monkeypatch):
    released = []
    monkeypatch.setattr(keyboard_grab, "release_all", lambda: released.append(True))
    key(F8, 1, {SHIFT})                      # hold edit: keyboards grabbed
    key(F9, 1, set())                        # brush the toggle key
    assert keyloop["stops"] == 1 and released


# --- pasting a rewrite, and nothing said ----------------------------------------------------

@pytest.fixture
def injection(monkeypatch):
    """_inject_text with the desktop faked: what was pasted, typed, keyed."""
    seen = {"pasted": [], "typed": [], "shift_enter": 0}
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: "org.kde.kwrite")
    monkeypatch.setattr(keyboard_output, "paste_text", lambda t: seen["pasted"].append(t) or True)
    monkeypatch.setattr(keyboard_output, "send_shift_enter", lambda: seen.__setitem__("shift_enter", seen["shift_enter"] + 1) or True)

    from tuxtalk.output_backends import OutputBackend

    class Backend(OutputBackend):
        def type_text(self, t):
            seen["typed"].append(t)
            return True
    monkeypatch.setattr(keyboard_output, "output_backend", lambda: Backend())
    return seen


def test_one_block_is_pasted_once_with_its_line_breaks(injection, monkeypatch):
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("paste", "test"))
    delivery.inject_text("- 1\n- 2\n- 3", "auto", one_block=True)
    assert injection["pasted"] == ["- 1\n- 2\n- 3"] and injection["shift_enter"] == 0


def test_dictation_still_pastes_line_by_line(injection, monkeypatch):
    """In a chat app; KDE's editors get one paste (test_terminal_line_breaks)."""
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: "discord")
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("paste", "test"))
    delivery.inject_text("one§SHIFT_ENTER§two", "auto")
    assert injection["pasted"] == ["one", "two"] and injection["shift_enter"] == 1


def test_a_typed_block_uses_shift_enter_not_enter(injection, monkeypatch):
    """Typing a plain Enter would send the message in a chat box."""
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("type", "test"))
    delivery.inject_text("- 1\n- 2", "type", one_block=True)
    assert injection["typed"] == ["- 1§SHIFT_ENTER§- 2"]


def test_nothing_selected_says_so_even_with_nothing_said(edit_env, monkeypatch):
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: None)
    edit_env["selection"]["text"] = None
    run_edit()
    assert len(edit_env["notices"]) == 1 and "Select the text" in edit_env["notices"][0]


def test_a_selection_with_nothing_said_says_so(edit_env, monkeypatch):
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: None)
    run_edit()
    assert edit_env["typed"] == []
    assert len(edit_env["notices"]) == 1 and "didn't catch" in edit_env["notices"][0]
    assert edit_env["put_back"] == 1


# --- lines the AI must not lose ------------------------------------------------------------

def scripted_engine(engine, monkeypatch, answers):
    """The engine's AI answers, in turn, with *answers*."""
    replies = iter(answers)

    def urlopen(request, timeout):
        engine.sent.append((json.loads(request.data), timeout))
        return Reply(next(replies))
    monkeypatch.setattr(engine_process, "open_local", urlopen)


def test_merged_lines_are_edited_again_line_by_line(engine, monkeypatch):
    """Two selected lines can come back as one ("Testing one, two, three,
    four! Testing one, two, three!"), and for some edits the second line is
    lost."""
    scripted_engine(engine, monkeypatch, ["Testing one, two, three, four!",
                                          "Testing one, two, three, four!", "Testing one, two, three!"])
    out = engine.edit("Testing one, two, three, four.\n\n  Testing one, two, three.", "add an exclamation point")
    assert out == "Testing one, two, three, four!\n\n  Testing one, two, three!"
    asked = [body["messages"][-1]["content"].split("\n")[1] for body, _ in engine.sent]
    assert asked == ["Testing one, two, three, four.", "Testing one, two, three, four.",
                     "Testing one, two, three."]


def test_a_list_or_a_shorter_text_may_change_the_lines(engine, monkeypatch):
    scripted_engine(engine, monkeypatch, ["Buy plywood and call George."])
    assert engine.edit("Buy plywood.\nCall George.", "join these into one sentence") == "Buy plywood and call George."
    assert len(engine.sent) == 1


def test_a_failed_line_fails_the_whole_edit(engine, monkeypatch):
    replies = iter(["merged", "first!"])

    def urlopen(request, timeout):
        try:
            return Reply(next(replies))
        except StopIteration:
            raise OSError("server gone") from None
    monkeypatch.setattr(engine_process, "open_local", urlopen)
    assert engine.edit("first\nsecond", "add an exclamation point") is None


# --- done without the AI, and formatting --------------------------------------------------

def test_exact_jobs_are_done_in_code_even_before_the_ai_is_ready(edit_env, monkeypatch):
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "Make this all caps.")
    edit_env["selection"]["text"] = "Testing one.\nTesting two."
    edit_env["engine"].ready = False
    run_edit()
    assert edit_env["engine"].asked == []
    assert edit_env["typed"] == ["TESTING ONE.\nTESTING TWO."]


@pytest.fixture
def keys_sent(edit_env, monkeypatch):
    sent = []
    monkeypatch.setattr(keyboard_output, "send_keys", lambda keys, what="", **kw: sent.append(list(keys)) or True)
    monkeypatch.setattr("tuxtalk.keyboard_layout.active_layout", lambda: ("us", "", ""))
    return sent


def test_bold_in_a_word_processor_is_its_shortcut(edit_env, keys_sent, monkeypatch):
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "Make this bold and italic.")
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: "libreoffice-writer")
    run_edit()
    assert keys_sent == [[(29, 1), (48, 1), (48, 0), (29, 0)], [(29, 1), (23, 1), (23, 0), (29, 0)]]
    assert edit_env["typed"] == [] and edit_env["notices"] == [] and edit_env["engine"].asked == []
    assert edit_env["beeps"] == [READY_BEEP]
    assert edit_env["put_back"] == 2        # the second look's, then the user's


def test_bold_in_a_plain_text_app_says_where_it_works(edit_env, keys_sent, monkeypatch):
    """KWrite has no bold; its Ctrl+B sets a bookmark."""
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "Make this bold.")
    run_edit()
    assert keys_sent == [] and edit_env["typed"] == [] and edit_env["engine"].asked == []
    assert "LibreOffice" in edit_env["notices"][0]


def test_font_size_says_it_cant(edit_env, keys_sent, monkeypatch):
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "Make this text larger.")
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: "libreoffice-writer")
    run_edit()
    assert keys_sent == [] and edit_env["typed"] == []
    assert "font, size or color" in edit_env["notices"][0]


@pytest.mark.parametrize("answer", ["None.", "none", "  ", "N/A", "null"])
def test_a_none_answer_is_no_answer(engine, monkeypatch, answer):
    """"Delete this" can get "None." from the AI, once per line."""
    scripted_engine(engine, monkeypatch, [answer, "x", "x"])
    assert engine.edit("Testing one.\nTesting two.", "make it nicer") is None
    assert len(engine.sent) == 1


def test_delete_this_presses_delete(edit_env, keys_sent, monkeypatch):
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "Delete this.")
    run_edit()
    assert keys_sent == [[(111, 1), (111, 0)]]
    assert edit_env["typed"] == [] and edit_env["engine"].asked == [] and edit_env["notices"] == []


def test_after_delete_this_the_dictation_before_is_forgotten(edit_env, keys_sent, monkeypatch):
    """Text selected with the mouse, then "delete this": "select that" or
    "delete last word" next must not count back over the dictation before,
    which may be what was deleted, from wherever the cursor is now."""
    monkeypatch.setattr(rs.state, "last_inserted_text", " We finished early.")
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "Delete this.")
    run_edit()
    assert keys_sent == [[(111, 1), (111, 0)]]
    assert rs.state.last_inserted_text == ""


@pytest.mark.parametrize("said, focused", [
    ("Delete this.", "org.kde.kwrite"),
    ("Make this bold.", "libreoffice-writer"),
])
def test_other_text_selected_while_it_was_heard_is_left_alone(edit_env, keys_sent, monkeypatch,
                                                              said, focused):
    """Select A, say "delete this", then select B while it's heard: B was
    deleted. The notice says nothing was changed: there is no AI rewrite
    waiting in Recent Dictations, as a rewrite's notice says."""
    where = (focused, ("tray", "{doc}"))
    monkeypatch.setattr(focused_window, "look", lambda: where)
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: focused)

    def heard_then_reselected(audio, lang):
        edit_env["selection"]["text"] = "Paragraph B, which the user selected next."
        return said
    monkeypatch.setattr(speech_engine, "transcribe", heard_then_reselected)
    run_edit(where=where)
    assert keys_sent == []
    assert len(edit_env["notices"]) == 1
    assert "nothing was changed" in edit_env["notices"][0]
    assert "Recent Dictations" not in edit_env["notices"][0]


def test_esc_while_the_instruction_is_heard_deletes_nothing(edit_env, keys_sent, monkeypatch):
    """Shift+F8, "delete this", let go, then Esc while it's still being
    heard: "Cancelled by ESC" was said, so the selection stays."""
    message = rs.state.current.message

    def heard_then_esc(audio, lang):
        monkeypatch.setattr(message, "cancelled", True)
        return "Delete this."
    monkeypatch.setattr(speech_engine, "transcribe", heard_then_esc)
    run_edit()
    assert keys_sent == [] and edit_env["typed"] == [] and edit_env["put_back"] == 1


@pytest.mark.parametrize("said, focused", [
    ("Delete this.", "org.kde.kwrite"),
    ("Make this bold.", "libreoffice-writer"),
])
def test_esc_while_a_delete_or_bold_waits_presses_nothing(edit_env, keyboard, monkeypatch,
                                                         said, focused):
    """Esc a moment after the key came up, while the Delete or the Ctrl+B
    waited (a Right Ctrl dictation key still down): it went all the same,
    after "Cancelled by ESC", and nothing else is said."""
    where = (focused, ("tray", "{doc}"))
    message = rs.state.current.message
    problems = []
    monkeypatch.setattr(focused_window, "look", lambda: where)
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: focused)
    monkeypatch.setattr("tuxtalk.keyboard_layout.active_layout", lambda: ("us", "", ""))
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: said)
    monkeypatch.setattr(notices, "edit_problem", lambda kind, beeps: problems.append(kind))

    def wait_while_held(destination=None):
        def before_press():
            monkeypatch.setattr(message, "cancelled", True)     # Esc, while the key waited
        return before_press
    monkeypatch.setattr("tuxtalk.modifier_hotkeys.wait_while_held", wait_while_held)
    run_edit(where=where)
    assert keyboard.events == [] and problems == [] and edit_env["beeps"] == []


def test_esc_before_the_edit_s_turn_copies_nothing(edit_env, monkeypatch):
    """Esc while the edit waited behind a dictation still being typed: no
    Ctrl+C goes to the app either."""
    copied = []
    monkeypatch.setattr(cb, "copy_selection",
                        lambda send_copy, **_: copied.append(send_copy) or ("x", lambda also=(): None))
    monkeypatch.setattr(rs.state.current.message, "cancelled", True)
    run_edit()
    assert copied == [] and edit_env["typed"] == []


def test_an_ai_answer_that_only_changes_spacing_is_no_change(edit_env, monkeypatch):
    """An answer that only trims the line ends (as the AI does for "Select
    all") changes nothing."""
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "Select all.")
    edit_env["selection"]["text"] = "Testing one. \nTesting two. "
    edit_env["engine"].answer = "Testing one.\nTesting two."
    run_edit()
    assert edit_env["typed"] == [] and "may already read that way" in edit_env["notices"][0]


def test_indenting_still_counts_as_a_change(edit_env, monkeypatch):
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "Indent this.")
    edit_env["selection"]["text"] = "One\nTwo"
    run_edit()
    assert edit_env["typed"] == ["    One\n    Two"]


# --- X11 and a clipboard that can't be used ----------------------------------------------

def test_on_x11_the_selection_is_edited_as_on_wayland(edit_env, monkeypatch):
    """On X11 the edit goes ahead, with the X11 clipboard chosen to read the
    selection (#52, Xfce); the reading itself is test_x11_clipboard's."""
    monkeypatch.setattr(keyboard_output, "is_wayland_session", lambda: False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    from tuxtalk import x11_clipboard
    assert cb._selection_board() is x11_clipboard.X11Selection
    run_edit()
    assert edit_env["typed"] and edit_env["notices"] == []


def test_a_clipboard_that_cannot_be_used_is_not_called_no_selection(monkeypatch):
    board = FakeBoard()
    board.install(monkeypatch)

    def broken(text):
        raise FileNotFoundError("wl-copy")
    monkeypatch.setattr(cb, "_wl_copy_sensitive", broken)
    with pytest.raises(cb.ClipboardUnavailable):
        cb.copy_selection(board.ctrl_c, sleep=lambda s: None)
    assert board.data == b"what I copied"


def test_the_edit_says_the_clipboard_could_not_be_used(edit_env, monkeypatch):
    def unavailable(send, **_):
        raise cb.ClipboardUnavailable("wl-copy failed")
    monkeypatch.setattr(cb, "copy_selection", unavailable)
    run_edit()
    assert len(edit_env["notices"]) == 1 and "clipboard" in edit_env["notices"][0]
    assert "Select" not in edit_env["notices"][0]


# --- the window must still be the same one before any key is pressed ----------------------

@pytest.mark.parametrize("said, focused", [
    ("Delete this.", "org.kde.kwrite"),
    ("Make this bold.", "libreoffice-writer"),
])
def test_no_key_goes_to_a_window_switched_to_while_transcribing(edit_env, keys_sent, monkeypatch,
                                                                said, focused):
    """Delete and Ctrl+B are sent after transcription, so without a check they
    could land in whatever window the user had clicked into."""
    classes = iter([focused, "org.kde.konsole"])
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: next(classes))
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: said)
    run_edit()
    assert keys_sent == [] and edit_env["typed"] == []
    assert len(edit_env["notices"]) == 1 and "switched windows" in edit_env["notices"][0]
    assert "Recent Dictations" not in edit_env["notices"][0]


@pytest.mark.parametrize("said", ["Delete this.", "Make this bold."])
def test_no_key_is_pressed_when_the_window_is_unknown(edit_env, keys_sent, monkeypatch, said):
    """Unknown both times (None == None) is not "the same window", or a
    switch during transcription goes unnoticed."""
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: None)
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: said)
    run_edit()
    assert keys_sent == [] and edit_env["typed"] == []
    assert len(edit_env["notices"]) == 1


@pytest.mark.parametrize("said", ["Delete this.", "Make this bold.", "make it more professional"])
def test_a_window_that_cant_be_found_after_transcribing_counts_as_moved(edit_env, keys_sent,
                                                                       monkeypatch, said):
    classes = iter(["libreoffice-writer", None])
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: next(classes))
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: said)
    run_edit()
    assert keys_sent == [] and edit_env["typed"] == []
    assert len(edit_env["notices"]) == 1 and "switched windows" in edit_env["notices"][0]


def test_a_rewrite_is_still_typed_where_the_window_is_never_known(edit_env, monkeypatch):
    """Refusing would turn voice editing off on desktops that can't report
    the window; the rewrite is typed like ordinary dictation."""
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: None)
    run_edit()
    assert edit_env["typed"] == ["We completed the electrical work today."]
    assert edit_env["notices"] == []


@pytest.mark.parametrize("said, selected, typed", [
    ("Indent this.", "One", "    One"),
    ("Unindent this.", "    One", "One"),
])
def test_indenting_one_line_counts_as_a_change(edit_env, monkeypatch, said, selected, typed):
    """The only change is spacing, which a strip() comparison would remove."""
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: said)
    edit_env["selection"]["text"] = selected
    run_edit()
    assert edit_env["typed"] == [typed] and edit_env["notices"] == []


# --- deleting and formatting need no AI ------------------------------------------------------

def test_delete_and_exact_jobs_work_without_the_ai_downloaded(edit_env, keys_sent, monkeypatch):
    """Edits done with a key or in code must not say "needs its AI" when the
    AI download is missing."""
    monkeypatch.setattr(live, "ai_engine", None)
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "Delete this.")
    run_edit()
    assert keys_sent == [[(111, 1), (111, 0)]] and edit_env["notices"] == []
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "Make this all caps.")
    run_edit()
    assert edit_env["typed"] == ["WE FINISHED THE ELECTRICAL TODAY."] and edit_env["notices"] == []


def test_a_long_selection_can_still_be_deleted_or_made_bold(edit_env, keys_sent, monkeypatch):
    edit_env["selection"]["text"] = "x " * 2000
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "Delete this.")
    run_edit()
    monkeypatch.setattr("tuxtalk.focused_window.window_class", lambda: "libreoffice-writer")
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "Make this bold.")
    run_edit()
    assert keys_sent == [[(111, 1), (111, 0)], [(29, 1), (48, 1), (48, 0), (29, 0)]]
    assert edit_env["notices"] == []


# --- put_back leaves only what the user had ------------------------------------------------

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


def test_a_rewrite_uses_ss_with_swiss_spelling_on(edit_env, monkeypatch):
    """The AI writes ß like the speech engines do (issue #10)."""
    monkeypatch.setattr(live, "swiss_spelling", True)
    edit_env["engine"].answer = "Die Straße ist gross."
    run_edit()
    assert edit_env["typed"] == ["Die Strasse ist gross."]


def test_two_changes_are_done_one_after_the_other(edit_env, monkeypatch):
    """"make it formal and remove the commas": the AI rewords, then the
    commas go in code, exactly."""
    monkeypatch.setattr(speech_engine, "transcribe",
                        lambda audio, lang: "make it formal and remove the commas")
    edit_env["engine"].answer = "We completed the electrical work, as planned, today."
    run_edit()
    assert [i for _t, i in edit_env["engine"].asked] == ["make it formal"]
    assert edit_env["typed"] == ["We completed the electrical work as planned today."]


def test_a_step_with_no_change_does_not_stop_the_others(edit_env, monkeypatch):
    monkeypatch.setattr(speech_engine, "transcribe",
                        lambda audio, lang: "make it formal and make it all caps")
    edit_env["engine"].answer = None              # the AI has nothing for step one
    run_edit()
    assert edit_env["typed"] == ["WE FINISHED THE ELECTRICAL TODAY."]


def test_a_rewording_step_needs_the_ai(edit_env, monkeypatch):
    monkeypatch.setattr(live, "ai_engine", None)
    monkeypatch.setattr(speech_engine, "transcribe",
                        lambda audio, lang: "remove the commas and make it formal")
    run_edit()
    assert edit_env["typed"] == []
    assert edit_env["notices"]


def test_the_edit_key_understands_select_commands_with_nothing_selected(edit_env, monkeypatch):
    """Shift+F8 "select the last sentence", then Shift+F8 "make it formal"."""
    pressed = []
    monkeypatch.setattr(live, "voice_navigation", True)
    monkeypatch.setattr(keyboard_output, "output_backend",
                        lambda: type("B", (), {"press_keys": lambda self, c: pressed.append(c) or True})())
    monkeypatch.setattr(rs.state, "last_inserted_text", "One. Two.")
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "select the last sentence")
    edit_env["selection"]["text"] = ""
    run_edit()
    assert len(pressed) == 1 and edit_env["notices"] == [] and edit_env["typed"] == []


@pytest.mark.parametrize("esc_when", ["heard", "keys"])
def test_esc_on_a_select_command_with_nothing_selected_selects_nothing(
        edit_env, monkeypatch, keyboard, esc_when):
    """Shift+F8, nothing selected, "select the last sentence", Esc: no keys, no word."""
    message = rs.state.current.message
    monkeypatch.setattr(message, "cancelled", False)

    def esc(*args):
        message.cancelled = True
        return "select the last sentence" if esc_when == "heard" else (lambda: None)
    monkeypatch.setattr(live, "voice_navigation", True)
    monkeypatch.setattr(keyboard_output, "output_backend", VirtualKeyboardOutputBackend)
    monkeypatch.setattr(rs.state, "last_inserted_text", "One. Two.")
    monkeypatch.setattr(speech_engine, "transcribe", esc if esc_when == "heard"
                        else lambda audio, lang: "select the last sentence")
    if esc_when == "keys":
        monkeypatch.setattr("tuxtalk.modifier_hotkeys.wait_while_held", esc)
    edit_env["selection"]["text"] = ""
    run_edit()
    assert keyboard.events == [] and edit_env["notices"] == []


def test_select_with_the_edit_key_goes_only_into_the_window_it_was_said_in(
        edit_env, monkeypatch, keyboard):
    """Shift+F8 in KWrite with nothing selected, "select the line", and a
    click into another document while it was transcribed: the selection
    keys went into that one."""
    kwrite, other = ("org.kde.kwrite", ("tray", "{1}")), ("org.kde.kwrite", ("tray", "{2}"))
    focus = [kwrite]

    def heard_while_the_user_clicks_away(audio, lang):
        focus[0] = other
        return "select the line"
    monkeypatch.setattr(live, "voice_navigation", True)
    monkeypatch.setattr(keyboard_output, "output_backend", VirtualKeyboardOutputBackend)
    monkeypatch.setattr(focused_window, "look", lambda: focus[0])
    monkeypatch.setattr(speech_engine, "transcribe", heard_while_the_user_clicks_away)
    edit_env["selection"]["text"] = ""
    run_edit(where=kwrite)
    assert keyboard.events == [] and edit_env["typed"] == []


def test_with_the_labs_switch_off_nothing_selected_still_says_select_first(edit_env, monkeypatch):
    monkeypatch.setattr(live, "voice_navigation", False)
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: "select the last sentence")
    edit_env["selection"]["text"] = ""
    run_edit()
    assert edit_env["notices"] and "Select the text" in edit_env["notices"][0]


@pytest.mark.parametrize("answer, typing, went_in", [
    ("We completed the electrical work today.", "ok", True),
    (None, "ok", False),                                    # the AI had nothing
    ("We completed the electrical work today.", "failed", False),
])
def test_an_edit_says_whether_the_change_went_in(edit_env, monkeypatch, answer, typing, went_in):
    """"edit that" holds back the automatic Enter when it didn't (voice_edit.handle_spoken_edit)."""
    edit_env["engine"].answer = answer
    monkeypatch.setattr(delivery, "inject_text", lambda text, mode, **kw: typing)
    done = voice_edit.edit_selection(lambda: "make it more professional", False, "type",
                               "org.kde.kwrite", 0.0, rs.state.current.message,
                               expected="We finished the electrical today.")
    assert bool(done) is went_in


def test_an_edits_clipboard_restore_outlives_the_dictation_worker():
    """The restore a second after a pasted rewrite runs on a timer; made
    from the dictation worker, a daemon thread, it was one too, and quitting
    meanwhile lost the user's clipboard (release re-check, Codex)."""
    import threading
    made = []
    worker = threading.Thread(target=lambda: made.append(
        cb.WaylandSelection.schedule(60, lambda: None)), daemon=True)
    worker.start()
    worker.join()
    timer = made[0].__self__
    try:
        assert timer.daemon is False
    finally:
        made[0]()


@pytest.mark.parametrize("fails", [False, True])
def test_a_rewrite_goes_in_as_a_replacement_and_the_next_delivery_does_not(monkeypatch, fails):
    """The rewrite's paste is marked as over the selection, so the primary
    selection is left alone (GTK drops its selection when another program
    takes it: GNOME VMs typed the rewrite in front of the text); a delivery
    after it, even after one that failed, is an ordinary one again."""
    from tuxtalk import delivery, voice_edit
    seen = []

    def inject(text, mode, **_):
        seen.append(keyboard_output.this_thread.over_selection)
        if fails:
            raise OSError("wl-copy went away")
        return "ok"
    monkeypatch.setattr(delivery, "inject_text", inject)
    monkeypatch.setattr(voice_edit.beeps, "beep", lambda *args: None)
    monkeypatch.setattr(voice_edit.notices, "report_undelivered", lambda *args: None)
    voice_edit._type_rewrite("The rewrite.", "auto", rs.state.current.message, False, None)
    assert seen == [True]
    assert keyboard_output.this_thread.over_selection is False


@pytest.mark.parametrize("said, typed", [
    ("remove the commas", "I have two cats three dogs and one fish."),
    ("make this all caps", "I HAVE TWO CATS, THREE DOGS, AND ONE FISH."),
])
def test_an_edit_done_in_code_leaves_the_users_number_words(edit_env, monkeypatch, said, typed):
    """With digits on, "remove the commas" also made "two cats" "2 cats"."""
    import re
    monkeypatch.setattr("tuxtalk.dictation_text.numbers_to_digits",
                        lambda text, settings: re.sub(r"(?i)\btwo\b", "2", text))
    edit_env["selection"]["text"] = "I have two cats, three dogs, and one fish."
    monkeypatch.setattr(speech_engine, "transcribe", lambda audio, lang: said)
    run_edit()
    assert edit_env["typed"] == [typed] and edit_env["engine"].asked == []


def test_the_ais_rewrite_gets_digits_as_dictation_does(edit_env, monkeypatch):
    monkeypatch.setattr("tuxtalk.dictation_text.numbers_to_digits",
                        lambda text, settings: text.replace("two", "2"))
    edit_env["engine"].answer = "We finished two rooms of electrical work today."
    run_edit()
    assert edit_env["typed"] == ["We finished 2 rooms of electrical work today."]
