"""A dictation that never reaches the window must not fail silently.

Transcription can work perfectly (Recent Dictations holds the text word for
word) while nothing reaches the window, for example when paste is unavailable
on X11 and typing fails too. Without a notice the app simply seems not to work.

delivery.inject_text reports how it went ("ok", "partial" or "failed"), and
pipeline.transcribe_and_inject tells the user about anything but "ok": always with a
desktop notification, like a missing microphone, and with the low cancel beep
when beeps are on. The notification points at Recent Dictations, where the text
is saved before injection is even attempted.
"""

import numpy as np
import pytest

from tuxtalk.desktop import focused_window
from tuxtalk.service import pipeline
from tuxtalk.service import recording_state as rs
from tuxtalk.service import delivery
from tuxtalk.service import engine
from tuxtalk.service import live_settings as live
from tuxtalk.output import keyboard_output
from tuxtalk.service import dictation_text
from tuxtalk.audio.beeps import CANCEL_BEEP, READY_BEEP

MARKER = "\xa7SHIFT_ENTER\xa7"


@pytest.fixture
def quiet(monkeypatch):
    """No real tools, sleeps or focus lookups."""
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: None)
    monkeypatch.setattr(keyboard_output, "send_shift_enter", lambda: True)
    monkeypatch.delenv("FLATPAK_ID", raising=False)


def _paste_mode(monkeypatch):
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: ("paste", "test"))


# --- delivery.inject_text reports its outcome ----------------------------------

def test_a_paste_that_lands_is_ok(monkeypatch, quiet):
    _paste_mode(monkeypatch)
    monkeypatch.setattr(keyboard_output, "paste_text", lambda *a, **k: True)
    assert delivery.inject_text("hello", "auto") == "ok"


def test_nothing_landing_is_failed(monkeypatch, quiet):
    """Paste unavailable on X11, then typing fails too."""
    _paste_mode(monkeypatch)
    monkeypatch.setattr(keyboard_output, "paste_text", lambda *a, **k: False)
    monkeypatch.setattr(keyboard_output, "type_text", lambda t: False)
    assert delivery.inject_text("Привіт", "auto") == "failed"


def test_typing_that_lands_after_a_refused_paste_is_ok(monkeypatch, quiet):
    _paste_mode(monkeypatch)
    monkeypatch.setattr(keyboard_output, "paste_text", lambda *a, **k: False)
    monkeypatch.setattr(keyboard_output, "type_text", lambda t: True)
    assert delivery.inject_text("hello", "auto") == "ok"


def test_some_chunks_landing_is_partial(monkeypatch, quiet):
    _paste_mode(monkeypatch)
    monkeypatch.setattr(keyboard_output, "paste_text", lambda part, *a, **k: part != "third")
    monkeypatch.setattr(keyboard_output, "type_text", lambda t: False)
    text = MARKER.join(["first", "second", "third"])
    assert delivery.inject_text(text, "auto") == "partial"


def test_type_mode_failure_is_failed(monkeypatch, quiet):
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: ("type", "test"))
    monkeypatch.setattr(keyboard_output, "type_text", lambda t: False)
    assert delivery.inject_text("hello", "type") == "failed"


def test_claude_desktop_is_pasted_into_at_once(monkeypatch, quiet):
    """Since TuxTalk has its own keyboard, Claude Desktop takes its Ctrl+V:
    typed key by key, a long dictation took seconds to go in."""
    cls = "com.anthropic.Claude"
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: cls)
    monkeypatch.setattr(focused_window, "look", lambda: (cls, None))
    _paste_mode(monkeypatch)
    pasted = []
    monkeypatch.setattr(keyboard_output, "paste_text", lambda t, *a, **k: pasted.append(t) or True)
    monkeypatch.setattr(keyboard_output, "type_text_raw", lambda t: pytest.fail("typed"))
    assert delivery.inject_text("hello there", "auto") == "ok"
    assert pasted == ["hello there"]


# --- pipeline.transcribe_and_inject tells the user --------------------------------------

@pytest.fixture
def dictation(monkeypatch):
    """A dictation that transcribes to "Hello there." with everything recorded."""
    notes, beeps = [], []
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "hello there")
    monkeypatch.setattr(dictation_text, "prepare_text", lambda raw, *a, **k: "Hello there. ")
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, body: notes.append(f"{title}\n{body}"))
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda enabled, *tone, **k: enabled and beeps.append(tone))
    monkeypatch.setattr("tuxtalk.service.history.add_entry", lambda text, since=None: False)
    monkeypatch.setattr(live, "usage_stats", False, raising=False)

    def run(outcome, beeps_on=True, notify_on=False):
        if isinstance(outcome, Exception):
            def boom(*a, **k):
                raise outcome
            monkeypatch.setattr(delivery, "inject_text", boom)
        else:
            monkeypatch.setattr(delivery, "inject_text", lambda text, mode, **kw: outcome)
        frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
        pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=beeps_on,
                                   smart_quotes=False, notify_on=notify_on,
                                   message=rs.state.current.message)
        return notes, beeps

    return run


def test_a_failure_is_announced_even_with_notifications_off(dictation):
    notes, _ = dictation("failed", notify_on=False)
    assert len(notes) == 1
    assert "Recent Dictations" in notes[0] and "Ctrl+V" in notes[0]


def test_a_partial_delivery_is_announced_as_partial(dictation):
    notes, _ = dictation("partial")
    assert len(notes) == 1 and "part" in notes[0].lower()
    assert "Recent Dictations" in notes[0]


def test_a_failure_plays_the_low_beep_after_the_ready_beep(dictation):
    _, beeps = dictation("failed", beeps_on=True)
    assert beeps == [READY_BEEP, CANCEL_BEEP]


def test_no_beep_when_beeps_are_off(dictation):
    _, beeps = dictation("failed", beeps_on=False)
    assert beeps == []


def test_success_stays_quiet(dictation):
    notes, beeps = dictation("ok", beeps_on=True, notify_on=False)
    assert notes == [] and beeps == [READY_BEEP]


def test_an_exception_while_typing_is_a_failure_too(dictation):
    """It is a typing failure, not a "Transcription error" shown only with
    notifications on: the transcription worked."""
    notes, beeps = dictation(RuntimeError("the keyboard layout went away"), beeps_on=True)
    assert len(notes) == 1 and "Recent Dictations" in notes[0]
    assert beeps == [READY_BEEP, CANCEL_BEEP]
