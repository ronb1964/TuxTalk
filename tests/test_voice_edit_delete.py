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
