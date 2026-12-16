"""A dictation the speech engine fails on isn't lost: the recording is kept,
and once the engine hears again the service, when idle, has it heard again
and its words go into Recent Dictations, never typed."""
import os
import stat
import time

import numpy as np
import pytest

from tuxtalk import (config, dictation_worker, engine, failed_dictations, history, hotkeys,
                     pipeline, service_tick)
from tuxtalk import recording_state as rs
from typing_rig import dictate, fake_desktop

# The real one: the typing rig leaves Recent Dictations out.
_real_add_entry = history.add_entry


@pytest.fixture
def desk(monkeypatch):
    """The typing rig with Recent Dictations and the notices recorded, a
    model loaded, and nothing failed yet, as in a service just started."""
    seen = fake_desktop(monkeypatch)
    seen["notices"] = []
    monkeypatch.setattr(history, "add_entry", _real_add_entry)
    monkeypatch.setattr("tuxtalk.notify.notify",
                        lambda title, body: seen["notices"].append((title, body)))
    monkeypatch.setattr("tuxtalk.focused_window.is_password", lambda budget=None: False)
    monkeypatch.setattr(engine, "model", "a model")
    failed_dictations.ready_to_retry.set()
    return seen


def _frames(loudness=1000):
    """One second of recording, as the microphone gives it."""
    return [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * loudness).tobytes()]


def _fail_a_dictation(monkeypatch, loudness=1000, language=None, chunk_role=None):
    """A dictation the engine fails on, as Parakeet's graphics helper does
    when it stops."""
    def broken(audio, language):
        raise RuntimeError("Parakeet stopped working on the graphics card.")
    monkeypatch.setattr(engine, "transcribe", broken)
    pipeline.transcribe_and_inject(_frames(loudness), engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False, language=language,
                                   chunk_role=chunk_role, message=rs.state.current.message)


class _Service:
    """The dictation service's tick, with its clock: it hears a kept
    dictation only HEAR_KEPT_AFTER_S after the last dictation."""

    def __init__(self):
        self.cfg = config.Settings()
        self.svc = service_tick.ServiceState(self.cfg)
        self.now = time.time()

    def idle_a_while(self):
        self.now += service_tick.HEAR_KEPT_AFTER_S + 1
        service_tick._hear_kept_dictation(self.cfg, self.svc, self.now)


def _kept():
    folder = failed_dictations._folder()
    return [path for *_, path in failed_dictations._kept(folder)]


def test_what_the_engine_failed_on_comes_back_once_it_hears_again(monkeypatch, desk):
    """Below the dictation that worked, so Paste Last Dictation still types
    that one: the older words were never typed anywhere."""
    service = _Service()
    _fail_a_dictation(monkeypatch)
    title, body = desk["notices"][-1]
    assert title == "Transcription failed" and failed_dictations.KEPT_NOTE in body
    service.idle_a_while()
    assert len(_kept()) == 1, "tried again before the engine worked"

    dictate(monkeypatch, "the meeting moved to Friday")
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "call me back")
    service.idle_a_while()
    assert history.get_entries() == ["The meeting moved to Friday.", "Call me back."]
    assert desk["notices"][-1][0] == "What you said is in Recent Dictations"
    assert desk["typed"] == ["The meeting moved to Friday. "], "heard again, and typed"
    assert _kept() == []

    hotkeys._paste_last_dictation(service.cfg)
    assert desk["typed"][-1] == "The meeting moved to Friday. "


def test_after_restart_service_it_comes_back_with_nothing_said(monkeypatch, desk):
    """A new service starts with the engine working: once it's idle, the
    kept recording is heard, and with nothing newer it's on top."""
    _fail_a_dictation(monkeypatch)
    failed_dictations.ready_to_retry.set()      # as a new service starts
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "call me back")
    _Service().idle_a_while()
    assert history.get_entries() == ["Call me back."]
    assert desk["typed"] == []


@pytest.mark.parametrize("heard, entry", [
    ("send it press enter", "Send it."),
    ("undo that", "Undo that."),
], ids=["a key said after it", "a voice command"])
def test_a_kept_dictation_is_never_typed_nor_run_as_a_command(monkeypatch, desk, heard, entry):
    """The window it was said for may be gone."""
    _fail_a_dictation(monkeypatch)
    failed_dictations.ready_to_retry.set()
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: heard)
    _Service().idle_a_while()
    assert history.get_entries() == [entry]
    assert desk["typed"] == []


def test_press_tab_said_after_it_leaves_off_the_full_stop(monkeypatch, desk):
    """As a dictation into a form would have been typed: "John", not "John."."""
    _fail_a_dictation(monkeypatch)
    failed_dictations.ready_to_retry.set()
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "John press tab")
    _Service().idle_a_while()
    assert history.get_entries() == ["John"]


def test_it_is_heard_in_the_language_it_was_dictated_in(monkeypatch, desk):
    """French chosen then, English since: it's still French speech."""
    _fail_a_dictation(monkeypatch, language="fr")
    failed_dictations.ready_to_retry.set()
    asked = []
    monkeypatch.setattr(engine, "transcribe",
                        lambda audio, language: asked.append(language) or "à demain")
    _Service().idle_a_while()
    assert asked == ["fr"]


@pytest.mark.parametrize("busy", ["recording", "resting", "just dictated"])
def test_the_dictations_come_first(monkeypatch, desk, busy):
    """Not while a recording goes on, nor when Power Saving let the model
    go (it would load for this alone), nor right after a dictation, when
    another may follow."""
    _fail_a_dictation(monkeypatch)
    failed_dictations.ready_to_retry.set()
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "call me back")
    service = _Service()
    if busy == "recording":
        monkeypatch.setattr(rs.state, "is_recording", True)
    elif busy == "resting":
        monkeypatch.setattr(engine, "model", None)
    service.svc.last_activity = service.now + service_tick.HEAR_KEPT_AFTER_S \
        if busy == "just dictated" else 0.0
    service.idle_a_while()
    assert history.get_entries() == []
    assert len(_kept()) == 1


def test_one_the_engine_keeps_failing_on_is_deleted_and_doesnt_hold_up_another(
        monkeypatch, desk):
    """Each try waits for a dictation the engine hears, and one that fails
    goes behind the others; after MAX_TRIES more, it's deleted, and said so.
    On the service's real worker, which logs a failed job and carries on."""
    monkeypatch.setattr(dictation_worker, "_instance", dictation_worker.DictationWorker())
    service = _Service()
    _fail_a_dictation(monkeypatch, loudness=8000)
    _fail_a_dictation(monkeypatch, loudness=1000)

    def hears(audio, language):
        if audio.max() > 0.1:
            raise RuntimeError("out of memory")
        return "the quiet one"

    def a_dictation_works():
        dictate(monkeypatch, "hello")
        monkeypatch.setattr(engine, "transcribe", hears)
        service.idle_a_while()
        assert dictation_worker.worker().drain(5)

    a_dictation_works()             # the loud one, which fails
    service.idle_a_while()          # nothing: the engine hasn't worked since
    assert dictation_worker.worker().drain(5)
    assert len(_kept()) == 2
    a_dictation_works()             # the quiet one, tried less often
    assert history.get_entries()[1] == "The quiet one."
    for _ in range(failed_dictations.MAX_TRIES):
        a_dictation_works()
    assert _kept() == []
    assert desk["notices"][-1][0] == "A dictation TuxTalk kept is deleted"


def test_esc_while_the_engine_works_keeps_nothing(monkeypatch, desk):
    """The recording was cancelled: what it said mustn't come back."""
    def cancelled_then_fails(audio, language):
        rs.state.current.message.cancelled = True
        raise RuntimeError("Parakeet stopped working on the graphics card.")
    monkeypatch.setattr(engine, "transcribe", cancelled_then_fails)
    pipeline.transcribe_and_inject(_frames(), engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False,
                                   message=rs.state.current.message)
    assert _kept() == []
    assert failed_dictations.KEPT_NOTE not in desk["notices"][-1][1]


def test_a_phrase_lost_mid_recording_stops_the_automatic_enter(monkeypatch, desk):
    """Type at pause: a send would let out the message with a hole in it."""
    _fail_a_dictation(monkeypatch, chunk_role="middle")
    assert rs.state.current.message.complete is False


def test_only_the_first_recordings_are_kept(monkeypatch, desk):
    """An engine failing on every dictation mustn't pile them up, nor push
    out what was really said with the "testing, hello?" after it; the
    notice promises nothing for one not kept."""
    for _ in range(failed_dictations.MAX_KEPT + 2):
        _fail_a_dictation(monkeypatch)
    promised = [failed_dictations.KEPT_NOTE in body for _, body in desk["notices"]]
    assert promised == [True] * failed_dictations.MAX_KEPT + [False, False]
    assert len(_kept()) == failed_dictations.MAX_KEPT


def test_a_password_field_s_recording_is_never_kept(monkeypatch, desk):
    """Its words would go into Recent Dictations, which never holds a password."""
    monkeypatch.setattr("tuxtalk.focused_window.is_password", lambda budget=None: True)
    _fail_a_dictation(monkeypatch)
    assert _kept() == []
    assert failed_dictations.KEPT_NOTE not in desk["notices"][-1][1]


def test_without_a_private_folder_nothing_is_kept_nor_promised(monkeypatch, desk):
    """Like Recent Dictations: never where what was said could outlive the session."""
    monkeypatch.setattr(failed_dictations, "private_session_dir", lambda: None)
    _fail_a_dictation(monkeypatch)
    assert failed_dictations.KEPT_NOTE not in desk["notices"][-1][1]


def test_a_damaged_kept_recording_is_dropped_and_the_next_heard(monkeypatch, desk):
    """Cut short somehow: it mustn't stop the others."""
    _fail_a_dictation(monkeypatch)
    _fail_a_dictation(monkeypatch)
    with open(_kept()[0], "wb") as f:
        f.write(b"half a sample")
    failed_dictations.ready_to_retry.set()
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "the second one")
    _Service().idle_a_while()
    assert history.get_entries() == ["The second one."]
    assert _kept() == []


def test_a_kept_recording_whose_words_cant_be_saved_waits(monkeypatch, desk):
    """Recent Dictations held by a stuck tray: deleted, the words were lost."""
    _fail_a_dictation(monkeypatch)
    failed_dictations.ready_to_retry.set()
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "call me back")
    monkeypatch.setattr(history, "_take_lock", lambda wait_s: None)
    _Service().idle_a_while()
    assert len(_kept()) == 1
    assert desk["notices"][-1][0] == "Transcription failed"


def test_clear_history_deletes_the_kept_recordings_too(monkeypatch, desk):
    """Their words would come back into the list just cleared."""
    _fail_a_dictation(monkeypatch)
    assert history.clear()
    assert _kept() == []


def test_clear_history_while_one_is_heard_isnt_undone(monkeypatch, desk):
    def cleared_meanwhile(audio, language):
        history.clear()
        return "call me back"
    _fail_a_dictation(monkeypatch)
    failed_dictations.ready_to_retry.set()
    monkeypatch.setattr(engine, "transcribe", cleared_meanwhile)
    _Service().idle_a_while()
    assert history.get_entries() == []


def test_a_failure_after_the_words_were_heard_keeps_nothing(monkeypatch, desk):
    """Not the engine's: kept, the words would come back a second time."""
    def broken(*a, **k):
        raise RuntimeError("typing failed")
    monkeypatch.setattr(pipeline, "_type_the_words", broken)
    dictate(monkeypatch, "hello there")
    assert desk["notices"][-1][0] == "Transcription failed"
    assert _kept() == []


def test_the_kept_recording_is_readable_by_the_user_alone(monkeypatch, desk):
    _fail_a_dictation(monkeypatch)
    [path] = _kept()
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode) == 0o700
