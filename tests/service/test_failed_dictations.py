"""A dictation the speech engine fails on isn't lost: the recording is kept,
and once the engine hears again the service, when idle, has it heard again
and its words go into Recent Dictations, never typed."""
import os
import stat
import time
import types

import numpy as np
import pytest

from tuxtalk import config
from tuxtalk.service import (dictation_worker, engine, failed_dictations, history, pipeline,
                             recording, tick as service_tick)
from tuxtalk.hotkeys import hotkeys
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs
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
    monkeypatch.setattr("tuxtalk.ui.notify.notify",
                        lambda title, body: seen["notices"].append((title, body)))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.is_password", lambda budget=None: False)
    monkeypatch.setattr(engine, "model", "a model")
    monkeypatch.setattr(history, "_came_back", {})      # a new service's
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
        service_tick._queue_kept_dictation(self.cfg, self.svc, self.now)


def _kept():
    folder = failed_dictations._folder()
    return [path for *_, path in failed_dictations._kept(folder)]


def _hearing(said):
    """The engine hearing a kept recording as *said*[its loudness], the
    loudness _fail_a_dictation gave it."""
    return lambda audio, language: said[round(float(audio.max()) * 32768)]


def _folder_path():
    return os.path.join(failed_dictations.private_session_dir(), failed_dictations.FOLDER_NAME)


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


def test_a_short_pause_between_dictations_doesnt_hear_it_again(monkeypatch, desk):
    """Hearing a long kept recording can't be stopped, and the next
    dictation would wait for it: ten seconds' pause isn't long enough."""
    service = _Service()
    _fail_a_dictation(monkeypatch)
    dictate(monkeypatch, "the meeting moved to Friday")
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "call me back")
    service.svc.last_activity = service.now
    service_tick._queue_kept_dictation(service.cfg, service.svc, service.now + 10)
    assert len(_kept()) == 1 and "Call me back." not in history.get_entries()


def test_said_again_since_it_stays_the_newest(monkeypatch, desk):
    """It failed, so it was said again, then something else: the kept one
    coming back with the same words mustn't make the other the newest, for
    Paste Last Dictation to type somewhere else."""
    service = _Service()
    _fail_a_dictation(monkeypatch)
    dictate(monkeypatch, "my appointment is Thursday")
    dictate(monkeypatch, "call me back")
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "call me back")
    service.idle_a_while()
    assert history.get_entries() == ["Call me back.", "My appointment is Thursday."]
    assert _kept() == []
    typed = len(desk["typed"])
    hotkeys._paste_last_dictation(service.cfg)
    assert desk["typed"][typed:] == ["Call me back. "]


def test_several_come_back_in_the_order_they_were_said(monkeypatch, desk):
    """Below the dictation that worked since, the newest of them first."""
    for loudness in (1000, 2000, 3000):
        _fail_a_dictation(monkeypatch, loudness)
    dictate(monkeypatch, "working again")
    monkeypatch.setattr(engine, "transcribe",
                        _hearing({1000: "first", 2000: "second", 3000: "third"}))
    service = _Service()
    for _ in range(3):
        service.idle_a_while()
    assert history.get_entries() == ["Working again.", "Third.", "Second.", "First."]


def test_after_restart_service_it_comes_back_with_nothing_said(monkeypatch, desk):
    """A new service starts with the engine working: once it's idle, the
    kept recording is heard, and with nothing newer it's on top."""
    _fail_a_dictation(monkeypatch)
    failed_dictations.ready_to_retry.set()      # as a new service starts
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "call me back")
    _Service().idle_a_while()
    assert history.get_entries() == ["Call me back."]
    assert desk["typed"] == []


def test_several_after_restart_service_come_back_in_the_order_said(monkeypatch, desk):
    """Nothing newer on top: the newest of them is, for Paste Last Dictation.
    The newest tried first too, as one that failed again more often is."""
    for loudness in (1000, 2000, 3000):
        _fail_a_dictation(monkeypatch, loudness)
    first, *_ = sorted(_kept())
    os.rename(first, first.replace("-0-", "-1-"))     # it needed a try more
    failed_dictations.ready_to_retry.set()
    monkeypatch.setattr(engine, "transcribe",
                        _hearing({1000: "first", 2000: "second", 3000: "third"}))
    service = _Service()
    for _ in range(3):
        service.idle_a_while()
    assert history.get_entries() == ["Third.", "Second.", "First."]


def test_a_comma_said_takes_the_capital_after_it_as_when_typed(monkeypatch, desk):
    _fail_a_dictation(monkeypatch)
    failed_dictations.ready_to_retry.set()
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "Okay comma. So we go.")
    _Service().idle_a_while()
    dictate(monkeypatch, "Okay comma. So we go.")
    assert history.get_entries() == [desk["typed"][-1].strip()] * 1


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
        pipeline.hear_kept_dictation(service.cfg)       # the job, when it started meanwhile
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


def test_a_try_lost_after_the_engine_heard_it_waits_for_a_dictation(monkeypatch, desk):
    """Tried again on every tick instead, it would use up its tries in
    seconds and be deleted, though the engine works."""
    monkeypatch.setattr(dictation_worker, "_instance", dictation_worker.DictationWorker())
    _fail_a_dictation(monkeypatch)
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "call me back")
    shape = pipeline._words_heard_again

    def broken(*a):
        raise ValueError("a bug shaping the words")
    monkeypatch.setattr(pipeline, "_words_heard_again", broken)
    service = _Service()
    for _ in range(failed_dictations.MAX_TRIES + 1):
        service.idle_a_while()
        assert dictation_worker.worker().drain(5)
    assert len(_kept()) == 1
    monkeypatch.setattr(pipeline, "_words_heard_again", shape)
    dictate(monkeypatch, "hello")
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "call me back")
    service.idle_a_while()
    assert dictation_worker.worker().drain(5)
    assert history.get_entries() == ["Hello.", "Call me back."]


def test_it_waits_while_the_ai_starts(monkeypatch, desk):
    """The AI sizes itself to the graphics card's free memory as it starts:
    the engine working on the card then would leave it less."""
    _fail_a_dictation(monkeypatch)
    failed_dictations.ready_to_retry.set()
    starting = [True]
    monkeypatch.setattr(live, "ai_engine", types.SimpleNamespace(starting=lambda: starting[0]))
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "call me back")
    service = _Service()
    service.idle_a_while()
    assert history.get_entries() == []
    starting[0] = False
    service.idle_a_while()
    assert history.get_entries() == ["Call me back."]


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


def test_esc_later_on_the_recording_deletes_a_phrase_kept_from_it(monkeypatch, desk):
    """Type at pause: the engine failed on a phrase, the user talked on,
    then cancelled the recording."""
    _fail_a_dictation(monkeypatch, chunk_role="first")
    assert len(_kept()) == 1
    recording.cancel_recording(rs.state.current, False, False, "Cancelled by ESC")
    assert _kept() == []


@pytest.mark.parametrize("first_phrase", ["heard", "lost"])
def test_a_phrase_lost_mid_recording_stops_the_automatic_enter(chat, keyboard, monkeypatch,
                                                              first_phrase):
    """Type at pause into a chat with "Send each dictation automatically"
    on: an Enter would send the message with a hole in it."""
    focus, heard, typed, notices = chat
    monkeypatch.setattr("tuxtalk.desktop.focused_window.is_password", lambda budget=None: False)
    if first_phrase == "lost":
        _fail_a_dictation(monkeypatch, chunk_role="first")
    else:
        heard.append("I'll be late")
        pipeline.transcribe_and_inject(_frames(), engine.SAMPLE_RATE, beeps_on=False,
                                       smart_quotes=False, notify_on=False, chunk_role="first",
                                       message=rs.state.current.message)
    heard.append("see you at noon")
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: heard.pop(0))
    pipeline.transcribe_and_inject(_frames(), engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False, chunk_role="last",
                                   message=rs.state.current.message)
    assert typed[-1][0].lower() == "see you at noon."
    assert bool(keyboard.typed_keys()) is (first_phrase == "heard")


def test_only_the_first_recordings_are_kept(monkeypatch, desk):
    """An engine failing on every dictation mustn't pile them up, nor push
    out what was really said with the "testing, hello?" after it; the
    notice promises nothing for one not kept."""
    for loudness in (1000, 2000, 3000, 4000, 5000):
        _fail_a_dictation(monkeypatch, loudness)
    promised = [failed_dictations.KEPT_NOTE in body for _, body in desk["notices"]]
    assert promised == [True, True, True, False, False]
    dictate(monkeypatch, "working again")
    monkeypatch.setattr(engine, "transcribe", _hearing(
        {1000: "first", 2000: "second", 3000: "third", 4000: "fourth", 5000: "fifth"}))
    service = _Service()
    for _ in range(5):
        service.idle_a_while()
    assert history.get_entries() == ["Working again.", "Third.", "Second.", "First."]


def test_a_password_field_s_recording_is_never_kept(monkeypatch, desk):
    """Its words would go into Recent Dictations, which never holds a password."""
    monkeypatch.setattr("tuxtalk.desktop.focused_window.is_password", lambda budget=None: True)
    _fail_a_dictation(monkeypatch)
    assert _kept() == []
    assert failed_dictations.KEPT_NOTE not in desk["notices"][-1][1]


def test_a_password_field_left_while_the_engine_failed_keeps_nothing(monkeypatch, desk):
    """Said into a password field, then the focus moved on while the engine
    worked: the field there now is no password field, but what was said is."""
    field = {"password": True}
    message = rs.state.current.message

    def broken(audio, language):
        for look in getattr(message, "password_looks", ()):     # the looks started beside it
            look.join()
        field["password"] = False          # the focus moves on meanwhile
        raise RuntimeError("Parakeet stopped working on the graphics card.")
    monkeypatch.setattr("tuxtalk.desktop.focused_window.is_password",
                        lambda budget=None: field["password"])
    monkeypatch.setattr(engine, "transcribe", broken)
    pipeline.transcribe_and_inject(_frames(), engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False, message=message)
    assert _kept() == []


def test_without_a_private_folder_nothing_is_kept_nor_promised(monkeypatch, desk):
    """Like Recent Dictations: never where what was said could outlive the session."""
    monkeypatch.setattr(failed_dictations, "private_session_dir", lambda: None)
    _fail_a_dictation(monkeypatch)
    assert failed_dictations.KEPT_NOTE not in desk["notices"][-1][1]


def test_a_damaged_kept_recording_is_dropped_and_the_next_heard(monkeypatch, desk):
    """Cut short somehow: it mustn't stop the others, nor a file that isn't
    one, whatever its name."""
    _fail_a_dictation(monkeypatch)
    _fail_a_dictation(monkeypatch)
    with open(_kept()[0], "wb") as f:
        f.write(b"half a sample")
    with open(os.path.join(_folder_path(), "oops.f32"), "wb") as f:
        f.write(b"")
    failed_dictations.ready_to_retry.set()
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "the second one")
    _Service().idle_a_while()
    assert history.get_entries() == ["The second one."]
    assert _kept() == []


def test_a_kept_recording_whose_words_cant_be_saved_waits(monkeypatch, desk):
    """Recent Dictations held by a stuck tray: deleted, the words were lost,
    and each try that heard them but couldn't save them used one up."""
    _fail_a_dictation(monkeypatch)
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "call me back")
    take_lock = history._take_lock
    monkeypatch.setattr(history, "_take_lock", lambda wait_s: None)
    service = _Service()
    for _ in range(failed_dictations.MAX_TRIES + 1):
        failed_dictations.ready_to_retry.set()
        service.idle_a_while()
    assert len(_kept()) == 1
    assert desk["notices"][-1][0] == "Transcription failed"
    monkeypatch.setattr(history, "_take_lock", take_lock)
    failed_dictations.ready_to_retry.set()
    service.idle_a_while()
    assert history.get_entries() == ["Call me back."]


def test_one_heard_again_that_leaves_no_words_is_deleted_and_said(monkeypatch, desk):
    _fail_a_dictation(monkeypatch)
    failed_dictations.ready_to_retry.set()
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "press enter")
    _Service().idle_a_while()
    assert _kept() == [] and history.get_entries() == []
    assert desk["notices"][-1][0] == "Nothing to keep from a dictation TuxTalk kept"
    assert desk["typed"] == []


@pytest.mark.parametrize("in_the_way", ["a file", "a folder that can't be read"])
def test_a_folder_that_cant_be_used_stops_nothing(monkeypatch, desk, in_the_way):
    """Nothing is kept nor promised, and dictation, the tick and Clear
    History carry on; one that can't be read may hold recordings, so Clear
    History can't say they're gone."""
    if in_the_way == "a file":
        with open(_folder_path(), "w") as f:
            f.write("not a folder")
    else:
        os.mkdir(_folder_path(), 0o700)
        os.chmod(_folder_path(), 0)
    service = _Service()
    _fail_a_dictation(monkeypatch)
    assert failed_dictations.KEPT_NOTE not in desk["notices"][-1][1]
    service.idle_a_while()
    dictate(monkeypatch, "hello")
    assert history.get_entries() == ["Hello."]
    assert history.clear() is (in_the_way == "a file") and history.get_entries() == []
    if in_the_way != "a file":
        os.chmod(_folder_path(), 0o700)


def test_clear_history_cant_say_a_recording_is_gone_when_its_folder_cant_be_read(
        monkeypatch, desk):
    """It said so, and the recording was heard again once the folder could
    be read, its words back in the list just cleared."""
    _fail_a_dictation(monkeypatch)
    os.chmod(_folder_path(), 0)
    try:
        assert history.clear() is False
    finally:
        os.chmod(_folder_path(), 0o700)
    assert len(_kept()) == 1


def test_a_folder_a_link_leads_to_is_neither_used_nor_emptied(monkeypatch, desk, tmp_path):
    """Clear History deletes what's in the folder: one of the user's, linked
    in its place, mustn't lose its files."""
    elsewhere = tmp_path / "my-files"
    elsewhere.mkdir(mode=0o700)
    (elsewhere / "1-0-en.f32").write_bytes(b"\0\0\0\0")
    os.symlink(elsewhere, _folder_path())
    _fail_a_dictation(monkeypatch)
    assert failed_dictations.KEPT_NOTE not in desk["notices"][-1][1]
    assert history.clear()
    assert sorted(p.name for p in elsewhere.iterdir()) == ["1-0-en.f32"]


def test_clear_history_deletes_the_kept_recordings_too(monkeypatch, desk):
    """Their words would come back into the list just cleared."""
    _fail_a_dictation(monkeypatch)
    assert history.clear()
    assert _kept() == []


def test_clear_history_as_a_try_takes_one_still_deletes_it(monkeypatch, desk):
    """The tray's Clear History lists the recordings, then the service takes
    one for a try, which renames it: deleted by its old name, it was missed,
    and its words came back into the list just cleared."""
    _fail_a_dictation(monkeypatch)
    discard, taken = failed_dictations.discard, []

    def a_try_first(path):
        if not taken:
            taken.append(failed_dictations.next_try())
        return discard(path)
    monkeypatch.setattr(failed_dictations, "discard", a_try_first)
    assert history.clear()
    assert not failed_dictations.still_kept(taken[0].path)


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


@pytest.mark.parametrize("language", ["en-US", "pt_BR", "../x", "日本"])
def test_a_hand_edited_language_still_gives_a_recording_tried_and_cleared(desk, language):
    """A recording named with "en-US" was written, then never found again:
    never tried, never counted toward the few kept, never cleared."""
    path = failed_dictations.keep(np.zeros(160, np.float32).tobytes(), language)
    assert path is not None and os.path.dirname(path) == failed_dictations._folder()
    assert _kept() == [path]
    assert failed_dictations.discard_all() and _kept() == []


def test_clear_history_isnt_called_done_with_their_folder_made_unprivate(desk):
    """A folder others could read isn't looked in, and was taken for empty:
    Clear History said done, and the recordings were heard again once the
    folder was private again."""
    path = failed_dictations.keep(np.zeros(160, np.float32).tobytes(), "en")
    folder = os.path.dirname(path)
    os.chmod(folder, 0o750)
    try:
        assert failed_dictations.discard_all() is False
    finally:
        os.chmod(folder, 0o700)
    assert _kept() == [path]
