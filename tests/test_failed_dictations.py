"""A dictation the speech engine fails on isn't lost: the recording is kept,
and once the engine hears again (the next dictation, or Restart Service)
its words go into Recent Dictations, never typed."""
import os
import stat

import numpy as np
import pytest

from tuxtalk import config, dictation_worker, engine, failed_dictations, history, pipeline
from tuxtalk import recording_state as rs
from typing_rig import dictate, fake_desktop

# The real one: the typing rig leaves Recent Dictations out.
_real_add_entry = history.add_entry


@pytest.fixture
def desk(monkeypatch):
    """The typing rig with Recent Dictations and the notices recorded."""
    seen = fake_desktop(monkeypatch)
    seen["notices"] = []
    monkeypatch.setattr(history, "add_entry", _real_add_entry)
    monkeypatch.setattr("tuxtalk.notify.notify",
                        lambda title, body: seen["notices"].append((title, body)))
    monkeypatch.setattr("tuxtalk.focused_window.is_password", lambda budget=None: False)
    return seen


def _engine_fails(monkeypatch, why="Parakeet stopped working on the graphics card."):
    def broken(audio, language):
        raise RuntimeError(why)
    monkeypatch.setattr(engine, "transcribe", broken)


def _fail_a_dictation(monkeypatch):
    """One second of speech the engine fails on."""
    _engine_fails(monkeypatch)
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False,
                                   message=rs.state.current.message)


def _recover():
    """What the service does once the engine works (the tests' dictation
    worker runs it at once)."""
    pipeline.recover_kept_later(None, False, True, True)


def _kept():
    return failed_dictations._kept(failed_dictations._folder())


def test_what_the_engine_failed_on_comes_back_after_the_next_dictation(monkeypatch, desk):
    _fail_a_dictation(monkeypatch)
    title, body = desk["notices"][-1]
    assert title == "Transcription failed"
    assert "kept" in body and "Recent Dictations" in body
    assert len(_kept()) == 1

    heard = iter(["the meeting moved to Friday", "call me back"])
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: next(heard))
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False,
                                   message=rs.state.current.message)
    assert desk["typed"] == ["The meeting moved to Friday. "], "only the new dictation is typed"
    assert history.get_entries() == ["Call me back.", "The meeting moved to Friday."]
    assert desk["notices"][-1][0] == "What you said is in Recent Dictations"
    assert _kept() == []


def test_restart_service_brings_it_back_once_the_model_is_loaded(monkeypatch, desk):
    """After Restart Service nothing is said yet: the new service hears the
    kept recording as soon as its model is loaded."""
    from tuxtalk import app, model_helper
    _fail_a_dictation(monkeypatch)
    monkeypatch.setattr(model_helper, "is_model_cached_fast", lambda name: True)
    monkeypatch.setattr(engine, "build_or_exit", lambda cfg: "a model")
    monkeypatch.setattr(engine, "notify_tray", lambda: None)
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "call me back")
    app._load_model(config.Settings(), gtk_ok=False)
    assert history.get_entries() == ["Call me back."]
    assert desk["typed"] == [], "words heard later were typed into whatever has the focus"
    assert _kept() == []


def test_a_kept_recording_is_never_typed_nor_run_as_a_command(monkeypatch, desk):
    """The window it was said for may be gone: a key said at its end isn't
    pressed, and its words are only put in Recent Dictations."""
    _fail_a_dictation(monkeypatch)
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "send it press enter")
    _recover()
    assert history.get_entries() == ["Send it."]
    assert desk["typed"] == []


def test_a_recording_the_engine_still_fails_on_waits_for_the_next_try(monkeypatch, desk):
    """On the service's real worker, which logs the failure and carries on."""
    _fail_a_dictation(monkeypatch)
    monkeypatch.setattr(dictation_worker, "_instance", dictation_worker.DictationWorker())
    _recover()
    assert dictation_worker.worker().drain(5)
    assert len(_kept()) == 1
    assert history.get_entries() == []


def test_a_kept_recording_with_no_speech_is_dropped_quietly(monkeypatch, desk):
    _fail_a_dictation(monkeypatch)
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: None)
    _recover()
    assert _kept() == []
    assert desk["notices"][-1][0] == "Transcription failed"


def test_only_the_newest_recordings_are_kept(monkeypatch, desk):
    """An engine failing on every dictation mustn't pile them up."""
    for _ in range(failed_dictations.MAX_KEPT + 2):
        _fail_a_dictation(monkeypatch)
    assert len(_kept()) == failed_dictations.MAX_KEPT


def test_a_password_field_s_recording_is_never_kept(monkeypatch, desk):
    """Its words would go into Recent Dictations, which never holds a password."""
    monkeypatch.setattr("tuxtalk.focused_window.is_password", lambda budget=None: True)
    _fail_a_dictation(monkeypatch)
    assert _kept() == []
    assert "kept" not in desk["notices"][-1][1]


def test_without_a_private_folder_nothing_is_kept_nor_promised(monkeypatch, desk):
    """Like Recent Dictations: never where what was said could outlive the session."""
    monkeypatch.setattr(failed_dictations, "private_session_dir", lambda: None)
    _fail_a_dictation(monkeypatch)
    assert "kept" not in desk["notices"][-1][1]


def test_a_kept_recording_that_cant_be_read_back_is_dropped(monkeypatch, desk):
    """Cut short as the computer went down: it mustn't stop the others."""
    _fail_a_dictation(monkeypatch)
    _fail_a_dictation(monkeypatch)
    with open(_kept()[0], "wb") as f:
        f.write(b"half a file")
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "the second one")
    _recover()
    assert history.get_entries() == ["The second one."]
    assert _kept() == []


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
    assert stat.S_IMODE(os.stat(_kept()[0]).st_mode) == 0o600
