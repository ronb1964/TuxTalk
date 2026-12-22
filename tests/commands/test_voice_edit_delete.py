"""A voice edit's "delete this" and what undo and "select that" may still
count on afterwards (voice_edit._press_delete)."""
import pytest

from tuxtalk.output import keyboard_output, virtual_keyboard
from tuxtalk.commands import voice_edit
from tuxtalk.service import recording_state as rs


def _sending(result):
    """keyboard_output.send_keys that returns *result*, or raises it."""
    def send_keys(events, **_):
        if isinstance(result, Exception):
            raise result
        return result
    return send_keys


@pytest.mark.parametrize("result, pressed, forgotten", [
    (True, True, True),
    # The press went out without its release: the selection may be gone.
    (virtual_keyboard.StoppedPartway("delete"), "partway", True),
    # Nothing went out: the text is where it was.
    (virtual_keyboard.GaveUp("moved"), False, False),
    (False, False, False),
])
def test_once_delete_may_have_gone_out_the_dictation_before_is_forgotten(
        monkeypatch, result, pressed, forgotten):
    monkeypatch.setattr(rs.state, "last_inserted_text", " We finished early.")
    monkeypatch.setattr(keyboard_output, "send_keys", _sending(result))
    assert voice_edit._press_delete("org.kde.kwrite", None) == pressed
    assert (rs.state.last_inserted_text == "") is forgotten


def test_a_delete_stopped_after_its_press_is_forgotten_through_the_real_sender(monkeypatch):
    """The keyboard failing after Delete went down: send_keys must pass that
    on (raise_if_partial), not answer as if nothing went out."""
    def send(events, delay_ms, before_press, claim):
        raise virtual_keyboard.StoppedPartway("delete")
    monkeypatch.setattr(virtual_keyboard, "send", send)
    monkeypatch.setattr("tuxtalk.hotkeys.modifier_hotkeys.wait_while_held",
                        lambda destination: None)
    monkeypatch.setattr(rs.state, "last_inserted_text", " We finished early.")
    assert voice_edit._press_delete("org.kde.kwrite", None) == "partway"
    assert rs.state.last_inserted_text == ""


def test_a_delete_that_may_have_gone_says_so(monkeypatch):
    """It said "couldn't press the keys, do it yourself", and pressing Delete
    again then took out text the first press had already uncovered."""
    told = []
    monkeypatch.setattr(voice_edit, "focus_moved", lambda *a: False)
    monkeypatch.setattr(voice_edit.notices, "refuse_password_field", lambda beeps_on: False)
    monkeypatch.setattr(voice_edit, "_selection_unchanged", lambda *a: True)
    monkeypatch.setattr(voice_edit, "_press_delete", lambda *a: "partway")
    monkeypatch.setattr(voice_edit.notices, "edit_problem", lambda kind, beeps_on: told.append(kind))
    assert voice_edit._delete_selection("word", "org.kde.kwrite", None, False, None) is False
    assert told == ["delete_partway"]


def test_one_app_named_with_and_without_its_domain_is_no_move(monkeypatch):
    """KWin says "org.kde.kate" and X11 "kate": the edit was refused as if
    the user had switched windows."""
    monkeypatch.setattr(voice_edit.focused_window, "window_class", lambda: "kate")
    assert voice_edit.focus_moved("org.kde.kate") is False
    monkeypatch.setattr(voice_edit.focused_window, "window_class", lambda: "org.kde.dolphin")
    assert voice_edit.focus_moved("org.kde.kate") is True
