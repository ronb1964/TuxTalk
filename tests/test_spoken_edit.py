"""Voice editing without its key: "edit that, make it shorter" right after a
dictation selects what TuxTalk typed and changes it (voice_edit.handle_spoken_edit,
voice_edit_rules.spoken_edit). Labs, with voice editing on."""
import time
import types

import numpy as np
import pytest

from tuxtalk.commands import edit_notices
from tuxtalk.service import pipeline
from tuxtalk.service import type_at_pause
from tuxtalk.output import keyboard_output
from tuxtalk.output import backends as output_backends
from tuxtalk.service import recording_state as rs
from tuxtalk.commands.voice_edit_rules import spoken_edit
from tuxtalk.service import live_settings as live
from tuxtalk.service import engine
from tuxtalk.service import notices
from tuxtalk.service import delivery
from tuxtalk.commands import voice_edit
from tuxtalk.desktop import focused_window
from tuxtalk.output import clipboard
from voice_edit_rig import FakeBoard, fake_edit_world

# The real one, before a test's fake world replaces it.
REAL_COPY_SELECTION = clipboard.copy_selection
REAL_PUT_BACK_LATER = clipboard.put_back_later

S = "SHIFT"


@pytest.mark.parametrize("raw, instruction", [
    ("Edit that, make it shorter.", "make it shorter."),
    ("edit that make it shorter", "make it shorter"),
    ("Edit that: more formal", "more formal"),
    ("Please edit that, fix the grammar.", "fix the grammar."),
    ("Edit that.", ""),
    ("edit that", ""),
    ("Edit that, file please", "file please"),        # a pause after it: a command
    ("Edit that, can you make it shorter?", "can you make it shorter?"),
])
def test_a_dictation_starting_with_edit_that_is_an_instruction(raw, instruction):
    assert spoken_edit(raw) == instruction


@pytest.mark.parametrize("raw", [
    "Edit that file and send it.",     # no pause, and "file" isn't a change
    "We should edit that later.",      # not at the start
    "Edited that yesterday.",
    "Edit thatch roofs.",
    "Make it shorter.",
    # Asked, not told.
    "Edit that? Delete it.", "Edit that?", "Edit that, delete this?", "Make that formal?",
    "Edit that, can you? Delete it.", "Edit that, can we talk?",
    # A hyphen joins one word, which is no change.
    "Edit that make-believe story.", "Edit that cut-and-paste job.", "Edit that add-on.",
    "Edit that write-up.",
    "",
])
def test_anything_else_is_words(raw):
    assert spoken_edit(raw) is None


@pytest.fixture
def editing(monkeypatch):
    """Voice editing on, KWrite in front with a dictation just typed into it.
    Returns (pressed chords, edits asked for, problems shown)."""
    pressed, edits, problems = [], [], []

    class Backend:
        def press_keys(self, chords, claim=None):
            pressed.extend(chords)
            return True

    monkeypatch.setattr(live, "voice_editing", True)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.look", lambda: ("org.kde.kwrite", None))
    monkeypatch.setattr(output_backends, "output_backend", lambda: Backend())
    monkeypatch.setattr(voice_edit, "edit_selection",
                        lambda get, beeps, mode, focused, t0, message, expected=None, window=None:
                        edits.append((get(), focused, expected is not None)) or True)
    monkeypatch.setattr(notices, "edit_problem", lambda kind, beeps: problems.append(kind))
    monkeypatch.setattr(rs.state, "last_inserted_text", "We meet at three. ")
    monkeypatch.setattr(rs.state, "last_inserted_window", "org.kde.kwrite")
    monkeypatch.setattr(rs.state.current.message, "edit_waiting", None)
    monkeypatch.setattr(rs.state.current.message, "held_mark", None)
    monkeypatch.setattr(rs.state.current.message, "held_cue", "")
    monkeypatch.setattr(rs.state, "sent", None)
    return pressed, edits, problems



def _said(raw, chunk_role=None):
    """voice_edit.handle_spoken_edit for *raw*, with beeps, typing and this recording's message."""
    return voice_edit.handle_spoken_edit(raw, chunk_role, True, "type", rs.state.current.message)

def test_edit_that_selects_the_dictation_and_edits_it(editing):
    pressed, edits, problems = editing
    assert _said("Edit that, make it shorter.")
    # Over the trailing space, then select the sentence, exactly.
    assert pressed == [((), "LEFT")] + [((S,), "LEFT")] * len("We meet at three.")
    assert edits == [("make it shorter.", "org.kde.kwrite", True)]
    assert problems == []
    assert rs.state.last_inserted_text == ""        # undo can't count into the rewrite


def test_a_dictation_that_cant_be_selected_can_still_be_undone(editing, monkeypatch):
    """No keys select it, so it's on screen as typed: it was forgotten all
    the same, and "undo that" couldn't reach it."""
    from tuxtalk.commands import voice_navigation
    pressed, edits, problems = editing
    monkeypatch.setattr(voice_navigation, "plan", lambda *a, **k: None)
    assert _said("Edit that, make it shorter.")       # taken as the command, not typed
    assert pressed == [] and edits == [] and problems == ["shortcut_failed"]
    assert rs.state.last_inserted_text == "We meet at three. "


@pytest.mark.parametrize("keys_went_out, refused_on_second_claim", [
    (False, False), (True, False), (False, True)])
def test_select_keys_that_never_went_out_leave_the_dictation_to_undo(
        editing, monkeypatch, keys_went_out, refused_on_second_claim):
    """The window changed right before the keys that select the dictation,
    so none went out: it was forgotten all the same, and "undo that"
    couldn't reach it. The same when the claim, made once, is made again
    after a wait for a held key and refused then. Keys that stopped partway
    did change what's there."""
    from tuxtalk.output import virtual_keyboard
    pressed, edits, problems = editing
    claims = []

    def only_into(*where):
        def claim():
            claims.append(1)
            if refused_on_second_claim and len(claims) == 2:
                raise virtual_keyboard.GaveUp("moved")
            return lambda: None
        return claim
    monkeypatch.setattr(voice_edit, "_only_into", only_into)

    def press_keys(chords, claim=None):
        if keys_went_out:
            claim()()
        if refused_on_second_claim:     # as virtual_keyboard._ready_for_key does
            claim()
            try:
                claim()()
            except virtual_keyboard.GaveUp:
                return False
        return False
    monkeypatch.setattr(output_backends, "output_backend",
                        lambda: types.SimpleNamespace(press_keys=press_keys))
    assert _said("Edit that, make it shorter.")
    assert edits == [] and problems == ["shortcut_failed"]
    assert rs.state.last_inserted_text == ("" if keys_went_out else "We meet at three. ")


def test_with_type_at_pause_it_edits_every_phrase_on_screen(editing):
    """Phrases since the last Enter are one message: "edit that" takes all of
    them, not only the last phrase."""
    pressed, edits, _ = editing
    rs.state.last_message = rs.state.current.message
    rs.state.last_message.shown = "Hi Sam. We meet at three. "
    assert _said("edit that make it friendlier", "middle")
    assert pressed.count(((S,), "LEFT")) == len("Hi Sam. We meet at three.")


def test_said_in_the_next_recording_it_edits_every_phrase_of_the_last(editing):
    """Type at pause's "Hi Sam" (pause) "we meet at three", then a new
    recording saying "edit that": it selected only the last phrase, while
    "fix that word" said there got the whole recording."""
    pressed, edits, _ = editing
    last = rs.state.last_message = rs.Message(serial=1)
    last.shown = "Hi Sam. We meet at three. "
    rs.state.current.message = rs.Message(serial=2)
    assert _said("edit that make it friendlier")
    assert pressed.count(((S,), "LEFT")) == len("Hi Sam. We meet at three.")


def test_nothing_just_typed_means_the_words_are_typed(editing):
    _pressed, edits, _ = editing
    rs.state.last_inserted_text = ""
    assert not _said("Edit that, make it shorter.")
    assert edits == []


def test_a_dictation_in_another_window_isnt_edited(editing, monkeypatch):
    _pressed, edits, _ = editing
    monkeypatch.setattr("tuxtalk.desktop.focused_window.look", lambda: ("google-chrome", None))
    assert not _said("Edit that, make it shorter.")
    assert edits == []


def test_off_unless_voice_editing_is_on(editing, monkeypatch):
    _pressed, edits, _ = editing
    monkeypatch.setattr(live, "voice_editing", False)
    assert not _said("Edit that, make it shorter.")
    assert edits == []


def test_not_in_a_terminal(editing, monkeypatch):
    pressed, edits, problems = editing
    monkeypatch.setattr("tuxtalk.desktop.focused_window.look", lambda: ("org.kde.konsole", None))
    monkeypatch.setattr(rs.state, "last_inserted_window", "org.kde.konsole")
    assert _said("Edit that, make it shorter.")
    assert problems == ["terminal"] and pressed == [] and edits == []


def test_not_in_kates_terminal_panel(editing, monkeypatch):
    """Kate's terminal panel has Kate's window class; the accessibility
    bus tells it's a terminal, whose Ctrl+C would stop its program."""
    pressed, edits, problems = editing
    kate = ("org.kde.kate", ("tray", "{5e2a}"))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.look", lambda: kate)
    monkeypatch.setattr(rs.state, "last_inserted_window", "org.kde.kate")
    monkeypatch.setattr(rs.state, "last_inserted_where", kate)
    monkeypatch.setattr("tuxtalk.desktop.atspi_helper.focused_is_terminal", lambda **_: True)
    assert _said("Edit that, make it shorter.")
    assert problems == ["terminal"] and pressed == [] and edits == []


def test_edit_that_then_a_pause_waits_for_the_next_phrase(editing):
    pressed, edits, _ = editing
    assert _said("Edit that.", "middle")
    assert pressed == [] and edits == []
    assert _said("Make it more formal.", "middle")
    assert edits == [("Make it more formal.", "org.kde.kwrite", True)]
    assert pressed.count(((S,), "LEFT")) == len("We meet at three.")


@pytest.mark.parametrize("lang, asked", [
    ("en", "Delete it?"), ("en", "Is that right?"), ("en", "«Delete it»"), ("en", "'Delete it'"),
    ("es", "¿Borra todo?"), ("es", "¿Borra todo"), ("es", "Por favor, «borra todo»"),
    ("ru", "Удали всё?"),
])
def test_a_question_after_edit_that_and_a_pause_is_typed(editing, monkeypatch, lang, asked):
    """A pause makes no question an instruction: "Edit that", a pause, then
    "Delete it?" is typed, as "Edit that? Delete it" said in one go is."""
    pressed, edits, problems = editing
    monkeypatch.setattr(live, "command_language", lang)
    assert _said("Edit that.", "middle")
    assert not _said(asked, "middle")
    assert pressed == [] and edits == [] and problems == []


@pytest.mark.parametrize("lang, change", [
    ("en", "Can you make it shorter?"), ("es", "¿Puedes hacerlo más corto?")])
def test_a_change_asked_for_after_edit_that_and_a_pause_is_made(editing, monkeypatch, lang,
                                                                  change):
    _pressed, edits, _ = editing
    monkeypatch.setattr(live, "command_language", lang)
    assert _said("Edit that.", "middle")
    assert _said(change, "middle")
    assert [edit[0] for edit in edits] == [change]


def test_a_switch_during_the_pause_after_edit_that_changes_nothing(editing, monkeypatch):
    """"edit that", a pause, a click into another app, then what to change:
    as many characters of the other app's text were selected and rewritten."""
    pressed, edits, problems = editing
    assert _said("Edit that.", "middle")
    monkeypatch.setattr("tuxtalk.desktop.focused_window.look", lambda: ("google-chrome", None))
    assert _said("Make it more formal.", "middle")       # not typed into Chrome either
    assert pressed == [] and edits == [] and problems == ["focus_moved"]


def test_the_wait_ends_with_the_recording(editing):
    _pressed, edits, _ = editing
    assert _said("Edit that.", "middle")
    rs.state.current.message = rs.Message(serial=1)     # a new recording, its own
    assert not _said("Make it more formal.", "middle")
    assert edits == []


def test_edit_that_alone_at_the_end_asks_what_to_change(editing):
    _pressed, edits, problems = editing
    assert _said("Edit that.")
    assert problems == ["edit_that_what"] and edits == []


def test_it_is_never_typed_as_text(editing, monkeypatch):
    """Through the whole pipeline: the command phrase is acted on, not typed."""
    typed = []
    monkeypatch.setattr(engine, "transcribe", lambda audio, lang: "Edit that, make it shorter.")
    monkeypatch.setattr(delivery, "inject_text", lambda text, *a, **k: typed.append(text) or "ok")
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a: None)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a, **k: None)
    monkeypatch.setattr(live, "voice_navigation", False)
    monkeypatch.setattr(live, "usage_stats", False)
    speech = (np.sin(np.linspace(0, 2000, 16000)) * 8000).astype(np.int16)
    pipeline.transcribe_and_inject([speech.tobytes()], 16000, True, True, False, None,
                               True, True, "type", chunk_role="middle",
                               message=rs.state.current.message)
    assert typed == []
    _pressed, edits, _ = editing
    assert edits and edits[0][0] == "make it shorter."


def test_edit_that_right_after_an_automatic_send_says_why(editing, monkeypatch):
    """The countdown sent the sentence (in KWrite, a new line), then "edit
    that, make it more formal" was typed as words."""
    _pressed, edits, problems = editing
    monkeypatch.setattr(rs.state, "last_inserted_text", "")
    monkeypatch.setattr(rs.state, "sent", {"at": time.monotonic(), "automatic": True})
    assert _said("Edit that, make it more formal.")
    assert problems == ["already_sent_auto"] and edits == []


def test_edit_that_after_saying_press_enter_says_it_was_sent(editing, monkeypatch):
    _pressed, _edits, problems = editing
    monkeypatch.setattr(rs.state, "last_inserted_text", "")
    monkeypatch.setattr(rs.state, "sent", {"at": time.monotonic(), "automatic": False})
    assert _said("Edit that, make it shorter.")
    assert problems == ["already_sent"]


def test_long_after_a_send_edit_that_is_words_again(editing, monkeypatch):
    _pressed, _edits, problems = editing
    monkeypatch.setattr(rs.state, "last_inserted_text", "")
    monkeypatch.setattr(rs.state, "sent", {"at": time.monotonic() - 3600, "automatic": True})
    assert not _said("Edit that, make it shorter.")
    assert problems == []


def test_every_notice_has_a_short_label():
    assert set(edit_notices.NOTICES) == set(edit_notices.LABELS)


def test_pressing_enter_remembers_the_send(monkeypatch):
    class Backend:
        def press_keys(self, chords, claim=None):
            return True
    monkeypatch.setattr(output_backends, "output_backend", lambda: Backend())
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(rs.state, "sent", None)
    delivery.press_key("ENTER", "Send each dictation automatically is on")
    assert rs.state.sent["automatic"] is True
    delivery.press_key("ENTER", 'said "press enter"')
    assert rs.state.sent["automatic"] is False


def test_an_edit_that_went_in_leaves_the_message_to_be_sent(editing):
    assert _said("Edit that, make it shorter.")
    assert rs.state.current.message.complete


@pytest.mark.parametrize("why", ["no rewrite", "not selected", "nothing asked"])
def test_an_edit_that_didnt_change_the_text_isnt_sent_as_it_was(editing, monkeypatch, why):
    """Type at pause with "Send each dictation automatically": "edit that,
    make it less angry", the AI had no answer, and the stop sent the angry
    original."""
    pressed, edits, problems = editing
    raw = "Edit that, make it less angry."
    if why == "no rewrite":
        monkeypatch.setattr(voice_edit, "edit_selection", lambda *a, **k: False)
    elif why == "not selected":
        monkeypatch.setattr(output_backends, "output_backend", lambda: types.SimpleNamespace(
            press_keys=lambda chords, claim=None: False))
    else:
        raw = "Edit that."
    assert _said(raw)
    assert not rs.state.current.message.complete


def test_edit_that_then_only_a_pause_isnt_sent_as_it_was(editing, monkeypatch):
    """Type at pause and "Send each dictation automatically": "edit that",
    a pause, then the recording ended with nothing said. The message went
    out unchanged."""
    pressed, edits, problems = editing
    sent = []
    monkeypatch.setattr(live, "press_enter_after", True)
    monkeypatch.setattr(delivery, "send_automatically", lambda *a: sent.append(a))
    rs.state.current.message.add("ok", rs.state.current.message.to)       # the message's words
    assert _said("Edit that.", "middle")                    # waits for what to change
    type_at_pause.end_in_a_pause(rs.state.current.message, False, True, True, "type", None)
    assert sent == [] and problems == ["edit_that_what"]
    assert rs.state.current.message.edit_waiting is None


def test_edit_that_edits_nothing_in_a_window_switched_to_after_the_target_was_found(editing,
                                                                                   monkeypatch):
    """The dictation was found in the first KWrite document, then a click
    into a second: as many characters of the second one's text were selected
    and rewritten."""
    from tuxtalk.desktop import focused_window
    pressed, edits, problems = editing
    first, second = ("org.kde.kwrite", ("tray", "{first}")), ("org.kde.kwrite", ("tray", "{second}"))
    looks = iter([first, first])                # finding what was typed there, then...
    monkeypatch.setattr(focused_window, "look", lambda: next(looks, second))
    monkeypatch.setattr(rs.state, "last_inserted_where", first)
    assert _said("Edit that, make it shorter.")
    assert pressed == [] and edits == [] and problems == ["focus_moved"]


def test_edit_that_selects_nothing_in_a_window_switched_to_before_the_keys(editing, monkeypatch):
    """A click into a second KWrite document between "edit that" and its
    select keys: Shift+Left there would select as many characters of that
    document's text, and the rewrite would replace them."""
    from tuxtalk.desktop import focused_window
    from tuxtalk.output import virtual_keyboard
    pressed, edits, problems = editing
    first, second = ("org.kde.kwrite", ("tray", "{first}")), ("org.kde.kwrite", ("tray", "{second}"))
    now = {"look": first}
    monkeypatch.setattr(focused_window, "look", lambda: now["look"])
    monkeypatch.setattr(rs.state, "last_inserted_where", first)

    class Backend:
        def press_keys(self, chords, claim=None):
            now["look"] = second                # the click, right before the keys
            try:
                if claim is not None:
                    claim()
            except virtual_keyboard.GaveUp:
                return False
            pressed.extend(chords)
            return True
    monkeypatch.setattr(output_backends, "output_backend", lambda: Backend())
    assert _said("Edit that, make it shorter.")
    assert pressed == [] and edits == [] and problems == ["shortcut_failed"]


# --- what "edit that" selected, when it changes nothing ----------------------------

@pytest.fixture
def edit_env(monkeypatch):
    """The voice edit's outside parts faked (voice_edit_rig)."""
    return fake_edit_world(monkeypatch)


DICTATED = "We finished the electrical today. "
# What "edit that" presses to select DICTATED, and the keys that undo it.
SELECT_DICTATED = [((), "LEFT")] + [(("SHIFT",), "LEFT")] * len(DICTATED.rstrip())
LET_GO_OF_IT = [(("SHIFT",), "RIGHT")] * len(DICTATED.rstrip()) + [((), "RIGHT")]


@pytest.fixture
def edit_that(edit_env, monkeypatch):
    """"edit that, make it more formal" said right after DICTATED went into
    KWrite: edit_that() runs it, through the real edit_selection. Returns
    the chords pressed, one list per press."""
    where = ("org.kde.kwrite", ("tray", "{doc}"))
    pressed = []

    class Backend:
        def press_keys(self, chords, claim=None):
            pressed.append(list(chords))
            return True
    monkeypatch.setattr(output_backends, "output_backend", lambda: Backend())
    monkeypatch.setattr(live, "voice_editing", True)
    monkeypatch.setattr(focused_window, "look", lambda: where)
    monkeypatch.setattr(rs.state, "last_inserted_text", DICTATED)
    monkeypatch.setattr(rs.state, "last_inserted_window", where[0])
    monkeypatch.setattr(rs.state, "last_inserted_where", where)
    monkeypatch.setattr(rs.state.current.message, "edit_waiting", None)

    def run(said="Edit that, make it more formal."):
        assert voice_edit.handle_spoken_edit(said, None, False, "type",
                                             rs.state.current.message)
        return pressed
    return run


def test_esc_while_edit_that_is_rewritten_undoes_its_selection(edit_env, edit_that,
                                                               monkeypatch):
    """"edit that, make it more formal", then Esc while the AI rewrote it:
    the dictation stayed selected, and the next key the user typed replaced
    it. Its selection is undone key for key, the cursor back after the
    space, where the next dictation goes on ("today. See you", not
    "today.See you"; a lone Right in LibreOffice Writer lands inside it)."""
    message = rs.state.current.message
    answer = edit_env["engine"].edit

    def esc_meanwhile(text, instruction, keep_lines):
        monkeypatch.setattr(message, "cancelled", True)
        return answer(text, instruction, keep_lines=keep_lines)
    monkeypatch.setattr(edit_env["engine"], "edit", esc_meanwhile)
    assert edit_that() == [SELECT_DICTATED, LET_GO_OF_IT]
    assert edit_env["typed"] == [] and edit_env["engine"].asked


def test_edit_that_with_the_ai_not_ready_lets_go_of_its_selection(edit_env, edit_that):
    """The edit stopped with a notice and the dictation still selected: the
    user's next words replaced it."""
    edit_env["engine"].ready = False
    assert edit_that() == [SELECT_DICTATED, LET_GO_OF_IT]
    assert edit_env["typed"] == [] and edit_env["notices"]


def test_edit_that_the_ai_left_as_it_was_lets_go_of_its_selection(edit_env, edit_that):
    edit_env["engine"].answer = DICTATED.rstrip()
    assert edit_that() == [SELECT_DICTATED, LET_GO_OF_IT]
    assert edit_env["typed"] == [] and "may already read that way" in edit_env["notices"][0]


def test_edit_that_partly_typed_leaves_the_cursor_where_typing_stopped(edit_env, edit_that,
                                                                      monkeypatch):
    """Part of the rewrite replaced the selection: there's none to let go
    of, and Right keys would move the cursor."""
    monkeypatch.setattr(delivery, "inject_text", lambda text, mode, **kw: "partial")
    monkeypatch.setattr(notices, "report_undelivered", lambda *a: None)
    assert edit_that() == [SELECT_DICTATED]


def test_edit_that_typed_over_after_esc_moves_nothing_of_the_users(edit_env, edit_that,
                                                                   monkeypatch):
    """Esc, and the user typed on while the AI still worked: their first key
    replaced the dictation, and undoing the selection seconds later selected
    their own text and moved their cursor. The selection is looked at
    again first, and only the dictation is let go of."""
    message = rs.state.current.message
    answer = edit_env["engine"].edit

    def esc_then_typed_over(text, instruction, keep_lines):
        monkeypatch.setattr(message, "cancelled", True)
        edit_env["selection"]["text"] = None            # nothing selected any more
        return answer(text, instruction, keep_lines=keep_lines)
    monkeypatch.setattr(edit_env["engine"], "edit", esc_then_typed_over)
    assert edit_that() == [SELECT_DICTATED]


def test_edit_that_with_a_move_it_cant_make_lets_go_of_its_selection(edit_env, edit_that,
                                                                      monkeypatch):
    """"edit that, select the last word": "edit that" has just taken the
    dictation, so there's no word to count back over and nothing moves.
    The dictation was left selected."""
    monkeypatch.setattr(live, "voice_navigation", True)
    assert edit_that("Edit that, select the last word.") == [SELECT_DICTATED, LET_GO_OF_IT]


class HeldTimer:
    """threading.Timer, held until the test says the time has passed."""
    pending = []

    def __init__(self, delay, fn, kwargs=None):
        self.call = lambda: fn(**(kwargs or {}))

    def start(self):
        HeldTimer.pending.append(self.call)

    def cancel(self):
        if self.call in HeldTimer.pending:
            HeldTimer.pending.remove(self.call)


def _time_passes():
    """A second or more goes by: every timer started so far runs."""
    while HeldTimer.pending:
        HeldTimer.pending.pop(0)()


@pytest.mark.parametrize("typed_over", [False, True])
def test_after_esc_on_edit_that_the_users_clipboard_comes_back(edit_env, edit_that, monkeypatch,
                                                               typed_over):
    """Esc while the AI rewrote it, so the selection is looked at once more
    before it's let go of: a second copy through the clipboard. Typed over
    meanwhile, that copy waits for a selection that never comes, and the
    edit's own restore, a second after the first copy, found the second
    copy's probe and gave up; the second copy then put back the first one's
    text. The user's next Ctrl+V pasted the dictation."""
    board = FakeBoard(data=b"the user's clipboard", selected=DICTATED.rstrip())
    board.install(monkeypatch)
    # The copy's wait lets every timer run; only its own sleep, not every thread's.
    monkeypatch.setattr(clipboard, "copy_selection",
                        lambda send, **_: REAL_COPY_SELECTION(send, sleep=lambda s: _time_passes()))
    monkeypatch.setattr(keyboard_output, "send_copy_keystroke", lambda claim=None: board.ctrl_c())
    monkeypatch.setattr(clipboard, "put_back_later", REAL_PUT_BACK_LATER)
    monkeypatch.setattr(HeldTimer, "pending", [])
    monkeypatch.setattr("threading.Timer", HeldTimer)
    message = rs.state.current.message
    answer = edit_env["engine"].edit

    def esc_meanwhile(text, instruction, keep_lines):
        monkeypatch.setattr(message, "cancelled", True)
        if typed_over:
            board.selected = None
        return answer(text, instruction, keep_lines=keep_lines)
    monkeypatch.setattr(edit_env["engine"], "edit", esc_meanwhile)
    pressed = edit_that()
    _time_passes()
    assert board.data == b"the user's clipboard"
    assert len(pressed) == (1 if typed_over else 2)


@pytest.mark.parametrize("outcome", ["ai_not_ready", "no_change", "rewritten"])
def test_the_users_clipboard_waits_only_for_a_pasted_rewrite(edit_env, edit_that, monkeypatch,
                                                             outcome):
    """The second before the user's clipboard comes back lets an app read
    a pasted rewrite. An edit that changed nothing kept the dictation on
    the clipboard that second as well, so a quick Ctrl+V after the notice
    pasted it instead of what the user had copied."""
    board = FakeBoard(data=b"the user's clipboard", selected=DICTATED.rstrip())
    board.install(monkeypatch)
    monkeypatch.setattr(clipboard, "copy_selection",
                        lambda send, **_: REAL_COPY_SELECTION(send, sleep=lambda s: None))
    monkeypatch.setattr(keyboard_output, "send_copy_keystroke", lambda claim=None: board.ctrl_c())
    monkeypatch.setattr(clipboard, "put_back_later", REAL_PUT_BACK_LATER)
    monkeypatch.setattr(HeldTimer, "pending", [])
    monkeypatch.setattr("threading.Timer", HeldTimer)
    if outcome == "ai_not_ready":
        edit_env["engine"].ready = False
    elif outcome == "no_change":
        edit_env["engine"].answer = DICTATED.rstrip()
    edit_that()
    assert (board.data == b"the user's clipboard") is (outcome != "rewritten")
    _time_passes()
    assert board.data == b"the user's clipboard"


def test_an_edit_right_after_the_last_says_to_try_again_in_a_moment(edit_env, monkeypatch):
    """The last edit's clipboard was still going back: the notice said the
    clipboard couldn't be used, with no hint that a moment later it can."""
    def busy(send_copy, **_):
        raise clipboard.ClipboardBusy("the last voice edit's clipboard is still being put back")
    monkeypatch.setattr(clipboard, "copy_selection", busy)
    frames = [np.full(16000, 1000, dtype=np.int16).tobytes()]
    voice_edit.transcribe_and_edit(frames, 16000, False, "", "type", rs.state.current.message,
                                   None)
    assert edit_env["typed"] == []
    assert edit_env["notices"] == [edit_notices.NOTICES["clipboard_busy"]]


def test_a_voice_edit_with_nothing_said_beeps_like_a_dictation(edit_env, monkeypatch):
    """A Shift tap with no words did nothing at all, where the same tap for
    a dictation gives the cancel beep."""
    from tuxtalk.audio import beeps
    from tuxtalk.audio.beeps import CANCEL_BEEP
    played = []
    monkeypatch.setattr(beeps, "beep", lambda on, *tone: played.append(tone))
    monkeypatch.setattr("tuxtalk.audio.silence.is_speechless_tap", lambda audio, rate: True)
    frames = [np.zeros(1600, dtype=np.int16).tobytes()]
    voice_edit.transcribe_and_edit(frames, 16000, True, "", "type", rs.state.current.message,
                                   None)
    assert played == [CANCEL_BEEP] and edit_env["typed"] == []
