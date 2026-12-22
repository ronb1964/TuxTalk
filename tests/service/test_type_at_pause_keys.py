"""Type at pause through real delivery and TuxTalk's own keyboard (a
recording stand-in, conftest's keyboard): the space or the mark between two
phrases arrives as keys before the next phrase's, in order. The boundary
test (service/test_type_at_pause_boundary.py) pins the mode asked for through a
fake inject_text, which wouldn't see the keys come out in another order."""
import pytest
from evdev import ecodes

from tuxtalk.service import delivery, history
from tuxtalk.desktop import focused_window
from tuxtalk.output import keyboard_output
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs
from type_at_pause_rig import frames_of, speech, type_chunk

WINDOW = ("org.kde.kwrite", ("kwin", "1"))
_KEYS = {getattr(ecodes, f"KEY_{c.upper()}"): c for c in "abcdefghijklmnopqrstuvwxyz"}
_KEYS.update({ecodes.KEY_SPACE: " ", ecodes.KEY_DOT: ".", ecodes.KEY_COMMA: ","})


def as_text(keyboard):
    """What the key events spell, letters, spaces and marks, Shift giving
    capitals; a key that isn't one of those as <code>."""
    out, shift = [], False
    for code, value in keyboard.events:
        if code in (ecodes.KEY_LEFTSHIFT, ecodes.KEY_RIGHTSHIFT):
            shift = value != 0
        elif value == 1:
            char = _KEYS.get(code, f"<{code}>")
            out.append(char.upper() if shift else char)
    return "".join(out)


@pytest.fixture
def kwrite(monkeypatch, keyboard):
    """Phrases heard in turn (*texts*) and typed for real into KWrite."""
    from tuxtalk.service import engine
    texts = []
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: texts.pop(0))
    monkeypatch.setattr(focused_window, "look", lambda *a, **k: WINDOW)
    monkeypatch.setattr(focused_window, "window_class", lambda: WINDOW[0])
    monkeypatch.setattr(keyboard_output, "text_around_cursor",
                        lambda cancelled=None, for_dictation=False: None)
    monkeypatch.setattr("tuxtalk.desktop.atspi_helper.focused_is_password", lambda *a, **k: False)
    monkeypatch.setattr("tuxtalk.output.keyboard_layout.input_method_in_use", lambda: False)
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a, **k: None)
    monkeypatch.setattr(history, "add_entry", lambda text, replaces=None: None)
    monkeypatch.setattr(live, "adapt_to_app", False)
    monkeypatch.setattr(live, "usage_stats", False)
    monkeypatch.setattr(rs.state, "continue_mid_sentence", False)
    monkeypatch.setattr(rs.state, "last_inserted_text", "")
    monkeypatch.setattr(rs.state.current.message, "held_mark", None)
    monkeypatch.setattr(rs.state.current.message, "sentence_audio", [])
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("type", "test"))
    return texts


@pytest.mark.parametrize(("heard", "typed"), [
    (["see you at noon", "bring snacks", "see you at noon bring snacks"],
     "See you at noon bring snacks"),
    (["see you at noon.", "bring snacks", "see you at noon. Bring snacks"],
     "See you at noon. Bring snacks"),
])
def test_the_space_or_mark_between_phrases_arrives_before_the_next_phrase(
        kwrite, keyboard, heard, typed):
    kwrite.extend(heard)
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert as_text(keyboard) == typed
