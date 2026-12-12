"""A voice edit's "delete this" and what undo and "select that" may still
count on afterwards (voice_edit._press_delete)."""
import pytest

from tuxtalk import keyboard_output, virtual_keyboard, voice_edit
from tuxtalk import recording_state as rs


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
    (virtual_keyboard.StoppedPartway("delete"), False, True),
    # Nothing went out: the text is where it was.
    (virtual_keyboard.GaveUp("moved"), False, False),
    (False, False, False),
])
def test_once_delete_may_have_gone_out_the_dictation_before_is_forgotten(
        monkeypatch, result, pressed, forgotten):
    monkeypatch.setattr(rs.state, "last_inserted_text", " We finished early.")
    monkeypatch.setattr(keyboard_output, "send_keys", _sending(result))
    assert voice_edit._press_delete("org.kde.kwrite", None) is pressed
    assert (rs.state.last_inserted_text == "") is forgotten


def test_a_delete_stopped_after_its_press_is_forgotten_through_the_real_sender(monkeypatch):
    """The keyboard failing after Delete went down: send_keys must pass that
    on (raise_if_partial), not answer as if nothing went out."""
    def send(events, delay_ms, before_press, claim):
        raise virtual_keyboard.StoppedPartway("delete")
    monkeypatch.setattr(virtual_keyboard, "send", send)
    monkeypatch.setattr("tuxtalk.modifier_hotkeys.wait_while_held", lambda destination: None)
    monkeypatch.setattr(rs.state, "last_inserted_text", " We finished early.")
    assert voice_edit._press_delete("org.kde.kwrite", None) is False
    assert rs.state.last_inserted_text == ""
