"""Chunked dictation: the pause detector and dictation worker on synthetic audio,
and the app's chunk pipeline with a fake engine and fake typing
(type_at_pause_rig.py).
"""

import time

import numpy as np
import pytest

from conftest import next_recording
from tuxtalk.service.history import add_entry as REAL_ADD_ENTRY
from tuxtalk.desktop import focused_window
from tuxtalk.service import recording_state as rs
from tuxtalk.service import live_settings as live
from tuxtalk.hotkeys import keyboard_grab
from tuxtalk.output import keyboard_output, backends as output_backends
from tuxtalk.service import engine
from tuxtalk.service import last_dictation
from tuxtalk.service import recording as capture
from tuxtalk.service import delivery, signals as service_signals
from tuxtalk.service import type_at_pause
from tuxtalk.service import after_words, dictation_worker
from tuxtalk.service import pipeline as dictation_pipeline
from tuxtalk.audio.beeps import CANCEL_BEEP, READY_BEEP
from tuxtalk.service import tick as service_tick
from type_at_pause_rig import (BLOCK, SR, blocks, fake_pipeline, feed, feed_block, frames_of,
                               noise, rng, speech, start_chunked_recording, stop,
                               type_chunk)



# --- the pause detector ------------------------------------------------------

def run_pauses(audio, pause=0.8, sr=SR, block=BLOCK):
    """Feed audio in blocks; return (times in s at which a boundary fired, detector)."""
    from tuxtalk.audio.chunking import PauseDetector
    det = PauseDetector(pause, sr)
    fired = []
    for i in range(0, len(audio), block):
        if det.feed(audio[i:i + block].tobytes()):
            fired.append((i + block) / sr)
    return fired, det


def test_a_pause_after_speech_is_a_boundary():
    fired, det = run_pauses(np.concatenate([speech(1.0), noise(1.5)]))
    assert len(fired) == 1
    # The voice ends at 1.0 s and the detector's speech a frame or three
    # later (its hysteresis), so 0.8 s of quiet is reached by about 1.9 s.
    assert 1.6 <= fired[0] <= 2.0
    assert det.last_pause >= 0.8


def test_a_short_pause_is_not_a_boundary():
    fired, _ = run_pauses(np.concatenate([speech(1.0), noise(0.5), speech(1.0), noise(0.2)]))
    assert fired == []


def test_it_rearms_after_each_boundary():
    audio = np.concatenate([speech(1.0), noise(1.0), speech(1.0), noise(1.0)])
    fired, _ = run_pauses(audio)
    assert len(fired) == 2


def test_a_cough_alone_is_not_a_boundary():
    fired, _ = run_pauses(np.concatenate([noise(0.5), speech(0.2), noise(2.0)]))
    assert fired == []


def test_long_silence_gives_one_boundary():
    fired, _ = run_pauses(np.concatenate([speech(1.0), noise(10.0)]))
    assert len(fired) == 1


def test_cough_in_a_long_silence_is_forgotten():
    """A cough after a boundary, then more silence, then another cough: the two
    coughs must not add up to 'enough speech' and cut a chunk of room noise."""
    audio = np.concatenate([speech(1.0), noise(1.0), speech(0.2), noise(3.0),
                            speech(0.2), noise(3.0)])
    fired, _ = run_pauses(audio)
    assert len(fired) == 1


def cut_at_each_pause(audio, block, pause=0.8):
    """Feed *audio* in blocks of *block* samples and split the blocks at
    each cut as the audio callback does (type_at_pause.cut_chunk). Returns
    the cuts, each (phrase start, phrase end, next phrase start) in samples,
    with every phrase's samples checked to be the audio's at those places."""
    from tuxtalk.audio.chunking import PauseDetector, take_cut
    det = PauseDetector(pause, SR)
    frames, start, cuts = [], 0, []
    for i in range(0, len(audio), block):
        frames.append(audio[i:i + block].tobytes())
        if det.feed(frames[-1]):
            fed = min(len(audio), i + block)
            phrase, frames = take_cut(frames, det.cut_from_end())
            phrase, rest = b"".join(phrase), b"".join(frames)
            end, resume = start + len(phrase) // 2, fed - len(rest) // 2
            assert phrase == audio[start:end].tobytes()
            assert rest == audio[resume:fed].tobytes()
            cuts.append((start, end, resume))
            start = resume
    return cuts


@pytest.mark.parametrize("block", [96, 320, 1024, 4096])
@pytest.mark.parametrize("gap", [0.70, 0.72, 0.73, 0.74, 0.76, 0.8, 1.2])
def test_a_cut_drops_only_the_middle_of_the_pause(block, gap):
    """Every sample around a cut lands in one phrase or the next, but for
    the middle of the pause. Whole blocks were trimmed before, so a word
    starting as the pause filled up, or later in the block the cut was
    heard in (a 4096-sample block is a quarter second), lost its start, or
    all of it, from both phrases."""
    from tuxtalk.audio.chunking import LEAD_KEEP_S, TAIL_KEEP_S
    # The first phrase's last syllable ends at 0.93 s; the next starts after the gap.
    audio = np.concatenate([speech(1.0), noise(gap), speech(1.0), noise(1.5)])
    last_sound, onset = int(0.93 * SR), int((1.0 + gap) * SR)
    cuts = cut_at_each_pause(audio, block)
    assert cuts, "the pause after the last phrase is always cut"
    for _start, end, resume in cuts:
        if resume > onset + SR:
            continue                        # the cut after the last phrase
        assert end >= last_sound + int(TAIL_KEEP_S * SR) - 320
        assert end <= resume <= onset
        assert resume >= min(end, onset - int(LEAD_KEEP_S * SR) - 320)


def test_a_soft_sound_late_in_a_pause_nothing_ended_stays_with_its_phrase():
    """A soft sound under speech's threshold half a second into the pause
    after the last phrase, then nothing more: it stays in that phrase. A
    lead taken without a word to start early moved it into the rest, which
    is dropped as speechless when nothing more is said."""
    t = np.arange(int(0.08 * SR)) / SR
    soft = (np.sin(2 * np.pi * 220 * t) * 80 + noise(0.08)).astype(np.int16)
    audio = np.concatenate([speech(1.0), noise(0.44), soft, noise(1.0)])
    (_start, end, resume), = cut_at_each_pause(audio, 4096)
    assert end >= int(1.52 * SR)
    assert resume == end


def test_works_at_48k():
    sr, block = 48000, 960
    audio = np.concatenate([speech(1.0, sr=sr), noise(1.5, sr=sr)])
    fired, _ = run_pauses(audio, sr=sr, block=block)
    assert len(fired) == 1
    assert 1.6 <= fired[0] <= 2.0


def test_a_quiet_dynamic_mic_still_gets_boundaries():
    """Measured on a Beyerdynamic M 70 PRO X into a MiniFuse 2 in a quiet room:
    the room at int16 RMS 1-6, speech at 50-600. Auto-stop's 300 minimum
    would never hear that as speech, so no pause would ever end a chunk."""
    audio = np.concatenate([speech(1.0, level=150.0, noise_level=2.0), noise(1.5, level=2.0),
                            speech(1.0, level=150.0, noise_level=2.0), noise(1.5, level=2.0)])
    fired, _ = run_pauses(audio)
    assert len(fired) == 2


def loud_room(seconds, sr=SR):
    """cbox's onboard mic at full gain: steady hiss (int16 RMS ~380) plus a
    strong rumble below 20 Hz."""
    t = np.arange(int(seconds * sr)) / sr
    return np.clip(rng.normal(0, 380, t.size) + 600 * np.sin(2 * np.pi * 15 * t),
                   -32768, 32767).astype(np.int16)


def loud_speech(seconds, sr=SR, level=2000.0):
    """The reader over cbox's hiss and rumble."""
    voice = speech(seconds, sr=sr, level=level, noise_level=0.0).astype(np.float64)
    return np.clip(voice + loud_room(seconds, sr), -32768, 32767).astype(np.int16)


def test_a_loud_noisy_room_still_gets_boundaries():
    """Measured on cbox (ALC887, +50 dB): hiss at RMS 370-410 once the rumble
    is filtered out, speech at 600-4000. Taking the quietest block ever heard
    as the room, plus a fixed minimum, counted the hiss as speech forever."""
    audio = np.concatenate([loud_room(1.0), loud_speech(2.0), loud_room(1.5),
                            loud_speech(2.0), loud_room(1.5)])
    fired, _ = run_pauses(audio)
    assert len(fired) == 2


def test_a_dropout_does_not_poison_the_room_level():
    """A few blocks of digital silence (stream start, an xrun) must not make the
    detector take the room's hiss for speech for the rest of the recording."""
    audio = np.concatenate([np.zeros(BLOCK * 3, dtype=np.int16), loud_room(1.0),
                            loud_speech(2.0), loud_room(1.5),
                            np.zeros(BLOCK * 2, dtype=np.int16),
                            loud_speech(2.0), loud_room(1.5)])
    fired, _ = run_pauses(audio)
    assert len(fired) == 2


def test_the_room_level_follows_a_room_that_gets_noisier():
    """A fan starts: the hiss jumps. It may cost one stray cut while it still
    sounds like speech, but within ROOM_WINDOW_S it is the room, and the pause
    after the next words is found again."""
    audio = np.concatenate([speech(1.0), noise(1.0), noise(6.0, level=400.0),
                            loud_speech(2.0), loud_room(1.5)])
    fired, _ = run_pauses(audio)
    assert any(10.5 <= t <= 11.5 for t in fired)   # the words end at 10.0 s
    assert len(fired) <= 3


def test_tiny_audio_blocks_still_get_boundaries():
    """The service's callback on cbox delivered ~6 ms blocks; a block that
    small is too noisy a measurement, so the level is taken over fixed 20 ms
    windows whatever the block size."""
    audio = np.concatenate([loud_room(1.0), loud_speech(2.0), loud_room(1.5),
                            loud_speech(2.0), loud_room(1.5)])
    fired, _ = run_pauses(audio, block=64)
    assert len(fired) == 2


def test_lone_noise_spikes_do_not_hide_a_pause():
    """A click or a burst of hiss during a pause (shorter than a consonant)
    must not start the pause over."""
    room = loud_room(1.5)
    for start in (0.3, 0.7, 1.1):          # three 10 ms clicks in the pause
        i = int(start * SR)
        room[i:i + 160] = np.clip(room[i:i + 160].astype(np.int32) * 4, -32768, 32767)
    audio = np.concatenate([loud_room(1.0), loud_speech(2.0), room, loud_speech(2.0),
                            loud_room(1.5)])
    fired, _ = run_pauses(audio)
    assert len(fired) == 2


def test_a_syllable_in_a_pause_still_starts_it_over():
    """A word as short as one syllable, 60 ms, said in a pause is speech
    (a 70 ms burst rule took it for a thump and cut the phrase)."""
    talk = speech(1.0, level=4000.0, noise_level=300.0)
    syllable = speech(0.06, level=4000.0, noise_level=300.0)
    fired, _ = run_pauses(np.concatenate([noise(1.0, 300), talk, noise(0.6, 300), syllable,
                                          noise(0.6, 300), talk, noise(0.3, 300)]))
    assert fired == []


def test_snapshot_reports_what_the_detector_hears():
    from tuxtalk.audio.chunking import PauseDetector
    det = PauseDetector(0.8, SR)
    for b in blocks(np.concatenate([loud_room(2.0), loud_speech(2.0), loud_room(1.4)])):
        det.feed(b.tobytes())
    snap = det.snapshot()
    assert snap.cuts == 1
    assert snap.silence_s > 0.2
    assert snap.level > 0
    assert not snap.talking


# --- the dictation worker ----------------------------------------------------

def test_worker_runs_jobs_in_order():
    from tuxtalk.service.dictation_worker import DictationWorker
    w = DictationWorker()
    done = []
    for i in range(5):
        w.submit(lambda i=i: (time.sleep(0.01 * (5 - i)), done.append(i)))
    assert w.drain(5)
    assert done == [0, 1, 2, 3, 4]


def test_a_failing_chunk_does_not_stop_the_next():
    from tuxtalk.service.dictation_worker import DictationWorker
    w = DictationWorker()
    done = []

    def boom():
        raise RuntimeError("engine fell over")

    w.submit(lambda: done.append(1))
    w.submit(boom)
    w.submit(lambda: done.append(3))
    assert w.drain(5)
    assert done == [1, 3]



def test_a_call_from_another_thread_gets_the_job_s_answer_or_its_error(monkeypatch):
    """delivery.press_key's Enter waits for its answer on the send's timer
    thread; an error in it reaches that thread, and the worker goes on."""
    from tuxtalk.service import dictation_worker
    from tuxtalk.service.dictation_worker import DictationWorker
    monkeypatch.setattr(dictation_worker, "_instance", DictationWorker())

    def boom():
        raise RuntimeError("keyboard fell over")
    assert dictation_worker.call(lambda: "pressed") == "pressed"
    with pytest.raises(dictation_worker.JobFailed):
        dictation_worker.call(boom)
    assert dictation_worker.call(lambda: dictation_worker.call(lambda: "on the worker")) == \
        "on the worker"

def test_drain_waits_for_the_job_in_progress():
    from tuxtalk.service.dictation_worker import DictationWorker
    w = DictationWorker()
    w.submit(lambda: time.sleep(0.5))
    assert w.drain(0.1) is False
    assert w.drain(5) is True


def test_drain_with_nothing_queued_returns_at_once():
    from tuxtalk.service.dictation_worker import DictationWorker
    assert DictationWorker().drain(0.01) is True


def test_chunk_settings_default_off():
    from tuxtalk.config import Settings
    s = Settings()
    assert s.chunked_dictation is False
    assert s.chunk_pause_seconds == 0.8


@pytest.mark.parametrize("value,ok", [(0.8, True), (0.3, True), (3.0, True),
                                      (0.2, False), (3.5, False)])
def test_chunk_pause_range(value, ok):
    from tuxtalk import settings_schema
    settings = settings_schema.Settings(chunk_pause_seconds=value)
    problems = settings_schema._validation_problems(settings)
    flagged = any(key == "chunk_pause_seconds" for key, _msg in problems)
    assert flagged is (not ok)


def test_chunk_setting_follows_config(monkeypatch):
    from tuxtalk.config import Settings
    monkeypatch.setattr(live, "ai_engine", None)
    on = Settings(chunked_dictation=True, chunk_pause_seconds=1.0)
    live.apply(on)
    assert live.chunk_pause_seconds == 1.0
    assert live.settings is on
    live.apply(Settings(chunked_dictation=False, chunk_pause_seconds=1.0))
    assert live.chunk_pause_seconds == 0.0


def test_chunk_pause_stays_below_auto_stop(monkeypatch):
    from tuxtalk.config import Settings
    monkeypatch.setattr(live, "ai_engine", None)
    live.apply(Settings(chunked_dictation=True, chunk_pause_seconds=1.5,
                        auto_stop_silence=True, auto_stop_seconds=1.0))
    assert live.chunk_pause_seconds == pytest.approx(0.8)
    live.apply(Settings(chunked_dictation=False))


# --- chunk roles in the pipeline ---------------------------------------------

@pytest.fixture
def pipeline(monkeypatch):
    """The fake engine and typing (type_at_pause_rig.fake_pipeline): texts,
    what the engine 'hears' in call order. Returns (texts, typed, beeps)."""
    return fake_pipeline(monkeypatch)


def test_middle_chunk_types_without_the_ready_beep(pipeline):
    texts, typed, beeps = pipeline
    texts.append("we meet")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == ["We meet"]
    assert READY_BEEP not in beeps


def test_middle_chunk_holds_back_its_final_mark(pipeline):
    """The engine heard the chunk alone and ended it with a period; that is a
    guess, so it is not typed yet (nor the space after it)."""
    texts, typed, _ = pipeline
    texts.append("we meet.")
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    assert typed == ["We meet"]
    assert rs.state.current.message.held_mark["mark"] == "."


def test_context_without_a_period_carries_the_sentence_on(pipeline):
    texts, typed, _ = pipeline
    texts.extend(["we meet.", "at three.", "we meet at three."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == ["We meet", " ", "at three"]


def test_context_with_a_period_ends_the_sentence(pipeline):
    texts, typed, _ = pipeline
    texts.extend(["we meet.", "the end.", "we meet. The end."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == ["We meet", ". ", "The end"]


def test_context_with_a_comma_types_the_comma(pipeline):
    texts, typed, _ = pipeline
    texts.extend(["we meet.", "at three.", "we meet, at three."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == ["We meet", ", ", "at three"]


def test_no_verdict_keeps_the_engines_mark(pipeline):
    texts, typed, _ = pipeline
    texts.extend(["we meet.", "the end.", "something else entirely"])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == ["We meet", ". ", "The end"]


def test_last_chunk_gets_the_auto_period(pipeline):
    texts, typed, _ = pipeline
    texts.extend(["we meet", "at three", "we meet at three"])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    assert typed == ["We meet", " ", "at three. "]


def test_stop_after_a_pause_types_the_held_mark(pipeline):
    texts, typed, beeps = pipeline
    texts.append("are you there?")
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk([], "last", auto_period=True)
    assert typed == ["Are you there", "? "]
    assert rs.state.last_inserted_text == "Are you there? "
    assert beeps == [READY_BEEP]


def test_stop_after_a_pause_adds_the_auto_period(pipeline):
    texts, typed, _ = pipeline
    texts.append("we meet")
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk([], "last", auto_period=True)
    assert typed == ["We meet", ". "]


def test_a_command_after_a_pause_sees_the_finished_chunk(pipeline, monkeypatch):
    """'delete last sentence' must delete the chunk before it, mark and all."""
    from types import SimpleNamespace
    texts, typed, _ = pipeline
    erased = []
    monkeypatch.setattr(output_backends, "output_backend",
                        lambda: SimpleNamespace(backspaces=lambda n: (erased.append(n), True)[1]))
    texts.extend(["we meet.", "delete last sentence", "we meet. Delete last sentence."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == ["We meet", ". "]
    assert erased == [len("We meet. ")]


def esc_during_the_context_pass(monkeypatch, texts):
    """The engine's third pass, hearing the two phrases together, takes long
    enough for the user to press Esc."""
    calls = []

    def transcribe(audio, lang):
        calls.append(len(audio))
        if len(calls) == 3:
            rs.state.current.message.cancelled = True
        return texts.pop(0)
    monkeypatch.setattr(engine, "transcribe", transcribe)


def test_esc_during_the_context_pass_types_no_mark(pipeline, monkeypatch):
    texts, typed, _ = pipeline
    texts.extend(["we meet.", "the end.", "we meet. The end."])
    esc_during_the_context_pass(monkeypatch, texts)
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == ["We meet"]


def test_esc_during_the_context_pass_runs_no_command(pipeline, monkeypatch):
    """"delete last sentence" after a pause, and Esc while the engine heard
    both phrases: the sentence before was still deleted."""
    from types import SimpleNamespace
    texts, typed, _ = pipeline
    erased = []
    monkeypatch.setattr(output_backends, "output_backend",
                        lambda: SimpleNamespace(backspaces=lambda n: (erased.append(n), True)[1]))
    texts.extend(["we meet.", "delete last sentence", "we meet. Delete last sentence."])
    esc_during_the_context_pass(monkeypatch, texts)
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == ["We meet"] and erased == []


def test_esc_during_the_context_pass_presses_no_enter(pipeline, monkeypatch):
    """A short phrase the context pass hears as "press enter", and Esc
    meanwhile: the Enter still went out and sent the message."""
    texts, typed, _ = pipeline
    pressed = []
    monkeypatch.setattr(after_words, "press_said", lambda *a, **k: pressed.append(a))
    texts.extend(["we meet.", "press center.", "we meet. Press enter."])
    esc_during_the_context_pass(monkeypatch, texts)
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == ["We meet"] and pressed == []


def test_silent_middle_chunk_is_dropped_without_a_sound(pipeline):
    texts, typed, beeps = pipeline
    type_chunk(frames_of(noise(0.4)), "middle")
    assert typed == [] and beeps == []


def test_last_chunk_with_no_speech_still_beeps_ready(pipeline):
    _, typed, beeps = pipeline
    type_chunk(frames_of(noise(0.4)), "last")
    assert typed == []
    assert beeps == [READY_BEEP]


def test_last_chunk_with_no_audio_beeps_ready(pipeline):
    _, typed, beeps = pipeline
    type_chunk([], "last")
    assert typed == [] and beeps == [READY_BEEP]


def test_whole_dictation_is_unchanged(pipeline):
    """chunk_role=None: today's behaviour, a silent tap gets the cancel beep."""
    _, typed, beeps = pipeline
    type_chunk(frames_of(noise(0.4)), None)
    assert typed == [] and beeps == [CANCEL_BEEP]


def test_held_mark_never_reaches_the_next_recording(pipeline):
    texts, typed, _ = pipeline
    texts.extend(["we meet.", "hello there"])
    type_chunk(frames_of(speech(1.0)), "middle")
    next_recording(SR)            # the next recording starts
    assert rs.state.current.message.held_mark is None
    type_chunk(frames_of(speech(1.0)), None)
    assert typed[1].strip() == "Hello there"


# --- chunks cut during a recording -------------------------------------------

@pytest.fixture
def recording(monkeypatch, pipeline):
    """A recording in progress at 16 kHz with chunking on, no real stream, a
    worker that runs each job at once and the fake engine/typing from `pipeline`."""
    start_chunked_recording(monkeypatch)
    yield pipeline
    rs.state.is_recording = False


def test_two_pauses_give_three_chunks_in_order(recording):
    texts, typed, beeps = recording
    texts.extend(["we meet.", "at three.", "we meet at three.",
                  "in the garden", "at three in the garden"])
    feed(np.concatenate([speech(1.0), noise(1.0), speech(1.0), noise(1.0), speech(0.8)]))
    stop()
    assert "".join(typed) == "We meet at three in the garden "
    assert beeps.count(READY_BEEP) == 1
    assert rs.state.current.chunks_submitted == 2


def test_chunking_off_types_one_dictation(recording, monkeypatch):
    texts, typed, beeps = recording
    monkeypatch.setattr(live, "chunk_pause_seconds", 0.0)
    next_recording(SR)
    assert rs.state.current.chunker is None
    texts.append("we meet at three in the garden")
    feed(np.concatenate([speech(1.0), noise(1.0), speech(1.0), noise(1.0), speech(0.8)]))
    stop()
    assert len(typed) == 1
    assert beeps.count(READY_BEEP) == 1


def test_a_voice_edit_is_never_chunked(recording):
    rec = rs.Recording(edit_mode=True)
    type_at_pause.arm_chunker(rec)
    assert rec.chunker is None


def test_auto_stop_after_a_cut_beeps_ready_once(recording):
    """The rest after the cut is only room noise: one ready beep, not two."""
    texts, typed, beeps = recording
    texts.append("we meet")
    feed(np.concatenate([speech(1.0), noise(1.2)]))
    stop()
    assert "".join(typed) == "We meet "
    assert beeps == [READY_BEEP]


def test_a_silent_rest_never_reaches_the_engine(recording):
    """After the last cut only the room was heard (1.2 s, too long for the tap
    check): the engine must not get it, or it invents a "Yeah."."""
    texts, typed, beeps = recording
    texts.extend(["we meet", "yeah"])
    feed(np.concatenate([speech(1.0), noise(2.0)]))
    stop(auto_period=True)
    assert "".join(typed) == "We meet. "
    assert texts == ["yeah"]
    assert beeps == [READY_BEEP]


def test_a_block_after_the_stop_took_the_audio_adds_and_cuts_nothing(recording):
    """A callback still under way when the stop takes the audio must not add
    its block to frames the stop already owns, nor cut a chunk from them."""
    feed(speech(1.0))
    cap = capture.finish_capture(rs.state.current, beeps_on=False, notify_on=False)
    assert cap is not None
    frames = list(cap[0])
    rs.state.is_recording = True            # the stream still delivering
    feed(noise(1.0))                        # a pause: it would cut
    assert cap[0] == frames
    assert rs.state.current.chunks_submitted == 0


@pytest.mark.parametrize("block", [320, 4096])
def test_a_word_that_ends_the_pause_reaches_the_engine_whole(recording, monkeypatch, block):
    """The next word starts 20 ms before the pause would have filled, and
    the microphone sends 4096-sample blocks: the block the cut is heard in
    holds the word's start. It was trimmed with the pause, and the engine
    heard the phrase without its first sound. The detector takes a word
    for speech a few frames in, so the pause still fills and cuts."""
    heard = []
    monkeypatch.setattr(type_at_pause, "transcribe_phrase",
                        lambda frames, *a, **k: heard.append(b"".join(frames)))
    monkeypatch.setattr(dictation_pipeline, "transcribe_and_inject",
                        lambda frames, *a, **k: heard.append(b"".join(frames)))
    # The same reading and room up to the word, so the pause fills where it
    # was measured: other noise could move it by one of the detector's frames.
    before = np.concatenate([speech(1.0), noise(2.0)])
    filled, _ = run_pauses(before)
    onset = int((filled[0] - 0.04) * SR)    # the word 20 ms before, at a 20 ms block's end
    audio = np.concatenate([before[:onset], speech(1.0), noise(0.3)])
    for i in range(0, len(audio), block):
        feed_block(audio[i:i + block])
    stop()
    assert rs.state.current.chunks_submitted == 1
    assert audio[onset:onset + SR].tobytes() in heard[-1], "the word lost its start"


def test_drop_tail_samples_keeps_partial_blocks():
    """Only whole blocks go: 700 samples off three blocks of 320 leaves the
    first block as it was, and less than a block takes nothing."""
    from tuxtalk.audio import chunking
    frames = [bytes([n]) * 640 for n in (1, 2, 3)]     # 320 samples of 2 bytes each
    chunking.drop_tail_samples(frames, 700)
    assert frames == [bytes([1]) * 640]
    frames = [bytes([n]) * 640 for n in (1, 2, 3)]
    chunking.drop_tail_samples(frames, 300)
    assert frames == [bytes([n]) * 640 for n in (1, 2, 3)]


def test_flatpak_stop_queues_the_last_chunk_on_the_worker(recording, monkeypatch):
    from types import SimpleNamespace
    texts, typed, _ = recording
    texts.extend(["we meet", "at three", "we meet at three"])
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")
    monkeypatch.setattr(keyboard_grab, "release_all", lambda: None)
    feed(np.concatenate([speech(1.0), noise(1.0), speech(0.8)]))
    svc = SimpleNamespace(input_device_idx=None, last_activity=0.0, toggles_seen=0,
                          timeout_enabled=False, last_config_check=time.time(), kept_looked_at=0.0)
    monkeypatch.setattr(service_signals, "toggles_asked", 0)
    service_signals.stop_requested.set()
    service_tick.tick(live.settings, svc)
    assert dictation_worker.worker().drain(5)
    assert "".join(typed) == "We meet at three "


def test_arming_starts_the_worker(monkeypatch):
    """The worker must exist before the first cut, so the audio callback never
    has to build it (a thread start and an import on the audio thread)."""
    monkeypatch.setattr(dictation_worker, "_instance", None)
    monkeypatch.setattr(live, "chunk_pause_seconds", 0.8)
    type_at_pause.arm_chunker(rs.Recording())
    assert dictation_worker._instance is not None


def test_a_cut_queues_its_chunk_before_releasing_the_lock(recording, monkeypatch):
    """Otherwise the stop could slip in between counting the chunk and queuing
    it, and queue the last chunk ahead of this one."""
    from types import SimpleNamespace
    held = []
    monkeypatch.setattr(dictation_worker, "_instance",
                        SimpleNamespace(submit=lambda job: held.append(type_at_pause.chunk_lock.locked())))
    feed(np.concatenate([speech(1.0), noise(1.0)]))
    assert held == [True]


def test_a_recording_without_a_pause_says_why(recording, caplog):
    """When no pause was found, the log names the room level, the threshold and
    the loudest block, so a mic the detector can't read is easy to spot."""
    import logging
    caplog.set_level(logging.INFO)
    feed(speech(2.0))
    capture.finish_capture(rs.state.current, beeps_on=False, notify_on=False)
    assert any("no pause found" in r.getMessage() and "room" in r.getMessage()
               for r in caplog.records)


# --- the context setting -----------------------------------------------------

def test_punctuation_from_context_is_on_by_default():
    from tuxtalk.config import Settings
    assert Settings().chunk_context_marks is True


def test_service_reads_the_context_setting(monkeypatch):
    from tuxtalk.config import Settings
    monkeypatch.setattr(live, "ai_engine", None)
    live.apply(Settings(chunked_dictation=True, chunk_context_marks=False))
    assert live.chunk_context_marks is False
    live.apply(Settings(chunked_dictation=False))
    assert live.chunk_context_marks is True


def test_an_old_config_with_the_noise_filter_still_loads():
    """The Noise filter (chunk_speech_db) went with the voice detector; a
    config or a backup that still has it loads, the rest of it intact."""
    from tuxtalk import config
    s = config.Settings()
    assert config.apply_toml(s, {"chunk_speech_db": 9.0, "chunk_pause_seconds": 1.2}) == []
    assert s.chunk_pause_seconds == 1.2


def test_context_marks_off_types_the_engines_mark(pipeline, monkeypatch):
    """Off: the chunk is typed as Parakeet wrote it, mark and space included,
    and nothing waits for the next chunk."""
    monkeypatch.setattr(live, "chunk_context_marks", False)
    texts, typed, _ = pipeline
    texts.append("we meet.")
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    assert typed == ["We meet. "]
    assert rs.state.current.message.held_mark is None


def test_context_marks_off_carries_on_after_a_comma(pipeline, monkeypatch):
    """Off, a chunk ending in a comma (or no mark) is mid-sentence: the next one
    must not start with a capital."""
    monkeypatch.setattr(live, "chunk_context_marks", False)
    texts, typed, _ = pipeline
    texts.extend(["we meet,", "at the station"])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "last")
    assert typed[1].strip().startswith("at the station")


def test_context_marks_off_does_not_carry_past_the_recording(pipeline, monkeypatch):
    monkeypatch.setattr(live, "chunk_context_marks", False)
    texts, typed, _ = pipeline
    texts.append("we meet,")
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk([], "last")
    assert rs.state.continue_mid_sentence is False


# --- a correction said after a pause (AI self-corrections on) -----------------

class FakeAI:
    """Stands in for the local AI: drops "three" and the cue, as the model does."""
    def __init__(self):
        self.asked = []

    def correct(self, text):
        self.asked.append(text)
        return "Meet at four." if "three" in text.lower() else text


@pytest.fixture
def ai_on(pipeline, monkeypatch):
    """`pipeline` with AI self-corrections on and backspaces recorded."""
    from types import SimpleNamespace
    ai = FakeAI()
    erased = []
    monkeypatch.setattr(live, "ai_corrections", True)
    monkeypatch.setattr(live, "ai_engine", ai)
    monkeypatch.setattr(output_backends, "output_backend",
                        lambda: SimpleNamespace(backspaces=lambda n: (erased.append(n), True)[1]))
    monkeypatch.setattr(rs.state.current.message, "held_cue", "")
    monkeypatch.setattr(rs.state, "last_inserted_window", None)
    texts, typed, beeps = pipeline
    return texts, typed, erased, ai


def test_correction_after_a_pause_fixes_the_phrase_before(ai_on):
    """"meet at three" ... "no wait, four": the AI hears both, the first
    phrase is backspaced and the fixed sentence typed in its place."""
    texts, typed, erased, _ = ai_on
    texts.extend(["meet at three.", "no wait, four.", "meet at three. No wait, four."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert erased == [len("Meet at three. ")]
    assert typed[-1] == "Meet at four"
    assert rs.state.current.message.held_mark["mark"] == "."


@pytest.mark.parametrize("before", ["meet at three.", "um, meet at three."])
def test_a_correction_after_a_pause_counts_its_words_once(ai_on, monkeypatch, tmp_path, before):
    """Your Stats counted "Meet at four." as three more words, though it
    only took the place of the phrase before, counted when it was typed;
    and taking that back, a correction adding no more words than it
    replaced lost its seconds as well."""
    from tuxtalk.service import stats
    texts, _, _, _ = ai_on
    monkeypatch.setattr(live, "usage_stats", True)
    monkeypatch.setattr(stats, "stats_path", lambda: str(tmp_path / "stats.json"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    texts.extend([before, "no wait, four.", f"{before} No wait, four."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    (today,) = stats.load().values()
    assert today == {"dictations": 2, "words": 3, "seconds": 2.0}


def test_esc_while_the_ai_corrects_a_phrase_types_none_of_it(ai_on, monkeypatch):
    """Type at pause: Esc while the AI looked at a phrase's self-correction.
    Cancelled was checked only before, so the phrase was still typed."""
    texts, typed, erased, ai = ai_on
    texts.append("meet at three, no wait, four")

    def esc_meanwhile(text):
        rs.state.current.message.cancelled = True
        return FakeAI.correct(ai, text)
    monkeypatch.setattr(ai, "correct", esc_meanwhile)
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == [] and erased == []


def test_esc_while_the_ai_corrects_across_a_pause_takes_nothing_back(ai_on, monkeypatch):
    """"meet at three" ... "no wait, four", and Esc while the AI heard both:
    the phrase before was backspaced and the correction typed all the same."""
    texts, typed, erased, ai = ai_on
    texts.extend(["meet at three.", "no wait, four.", "meet at three. No wait, four."])
    type_chunk(frames_of(speech(1.0)), "middle")

    def esc_meanwhile(text):
        rs.state.current.message.cancelled = True
        return FakeAI.correct(ai, text)
    monkeypatch.setattr(ai, "correct", esc_meanwhile)
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed[0] == "Meet at three" and erased == []
    assert not any("four" in text for text in typed)


def _erase_then(monkeypatch, then):
    """Backspaces that run *then* while they go out: the moment the phrase
    before a correction has been taken back. What they erased."""
    from types import SimpleNamespace
    erased = []

    def backspaces(count):
        erased.append(count)
        then()
        return True
    monkeypatch.setattr(output_backends, "output_backend",
                        lambda: SimpleNamespace(backspaces=backspaces))
    return erased


def test_esc_while_a_correction_backspaces_still_types_the_correction(ai_on, monkeypatch):
    """Esc during the backspacing of "Meet at three. ": the phrase was gone
    and its correction dropped as cancelled, so neither was on screen."""
    texts, typed, _, _ = ai_on
    texts.extend(["meet at three.", "no wait, four.", "meet at three. No wait, four."])
    type_chunk(frames_of(speech(1.0)), "middle")
    erased = _erase_then(monkeypatch,
                         lambda: setattr(rs.state.current.message, "cancelled", True))
    type_chunk(frames_of(speech(1.0)), "middle")
    assert erased == [len("Meet at three. ")] and typed[-1] == "Meet at four"


def test_a_password_field_after_a_correction_backspaced_says_to_check_the_text(ai_on,
                                                                              monkeypatch):
    """The focus moved into a password field while the phrase before was
    backspaced: the correction is refused there, and the phrase before is
    gone, which was said nowhere."""
    texts, typed, _, _ = ai_on
    texts.extend(["meet at three.", "no wait, four.", "meet at three. No wait, four."])
    type_chunk(frames_of(speech(1.0)), "middle")
    password = []
    monkeypatch.setattr("tuxtalk.desktop.focused_window.is_password", lambda **k: bool(password))
    said = []
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, body="": said.append(title))
    erased = _erase_then(monkeypatch, lambda: password.append(True))
    type_chunk(frames_of(speech(1.0)), "middle")
    assert erased == [len("Meet at three. ")] and typed[0] == "Meet at three"
    assert not any("four" in text for text in typed)
    assert "A correction wasn't typed" in said


FIRST_DOC = ("org.kde.kwrite", ("tray", "{first}"))
SECOND_DOC = ("org.kde.kwrite", ("tray", "{second}"))


@pytest.fixture
def corrected_in_another_document(ai_on, monkeypatch):
    """"meet at three" in one KWrite document, then "no wait, four" with a
    click into another one while the correction's backspaces waited. The
    focus: switch it by setting [0]. (typed, erased, trimmed: what Recent
    Dictations was told was taken back), and the AI."""
    texts, typed, erased, ai = ai_on
    texts.extend(["meet at three.", "no wait, four.", "meet at three. No wait, four."])
    focus = [FIRST_DOC]
    monkeypatch.setattr(focused_window, "look", lambda: focus[0])
    type_chunk(frames_of(speech(1.0)), "middle")
    trimmed = []
    monkeypatch.setattr(last_dictation, "trim_shown", lambda *a: trimmed.append(a))
    return focus, typed, erased, trimmed, ai


def _typed_as_said(typed):
    """A refused correction: the phrase before stays, the new one is typed
    as said after it, once, and Recent Dictations keeps both."""
    assert typed == ["Meet at three", ". ", "No wait, four"]
    assert rs.state.current.message.said == "Meet at three. No wait, four"


def test_a_correction_backspaces_nothing_in_a_document_clicked_into_meanwhile(
        corrected_in_another_document, monkeypatch):
    """The Flatpak's portal got its keyboard ready after the checks, and
    the backspaces deleted the other document's text."""
    focus, typed, erased, trimmed, _ = corrected_in_another_document

    class Portal:
        def backspaces(self, count):
            focus[0] = SECOND_DOC                   # the click, while the keyboard got ready
            check = keyboard_output.checks_before_keys()
            if check is not None:
                check()                             # as output_backends._with_session
            erased.append(count)
            return True
    monkeypatch.setattr(output_backends, "output_backend", lambda: Portal())
    type_chunk(frames_of(speech(1.0)), "middle")
    assert erased == [] and trimmed == []
    _typed_as_said(typed)


def test_a_correction_presses_no_backspace_in_a_document_clicked_into_meanwhile(
        corrected_in_another_document, monkeypatch, keyboard):
    """The same on TuxTalk's own keyboard, with the click during the
    password-field question before the backspaces."""
    from tuxtalk.output.backends import VirtualKeyboardOutputBackend
    focus, typed, _, trimmed, ai = corrected_in_another_document
    corrected = []
    monkeypatch.setattr(ai, "correct", lambda text: corrected.append(1) or FakeAI.correct(ai, text))

    def asked(budget=None):
        if corrected:                               # the correction's own question
            focus[0] = SECOND_DOC
        return False
    monkeypatch.setattr(focused_window, "is_password", asked)
    monkeypatch.setattr(output_backends, "output_backend", VirtualKeyboardOutputBackend)
    type_chunk(frames_of(speech(1.0)), "middle")
    assert keyboard.events == [] and trimmed == []
    _typed_as_said(typed)


def test_correction_on_the_last_phrase(ai_on):
    texts, typed, erased, _ = ai_on
    texts.extend(["meet at three.", "no wait, four.", "meet at three. No wait, four."])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    assert erased == [len("Meet at three. ")]
    assert typed[-1] == "Meet at four. "


def test_a_bare_cue_waits_for_the_value(ai_on):
    """"meet at three" ... "no wait" ... "four": nothing is typed for the cue
    alone; the value after it makes the correction."""
    texts, typed, erased, ai = ai_on
    texts.extend(["meet at three.", "no wait.", "meet at three. No wait.", "four."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == ["Meet at three", ". "]          # the cue is held
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    assert erased == [len("Meet at three. ")]
    assert typed[-1] == "Meet at four. "


def test_a_bare_cue_said_last_is_typed(ai_on):
    texts, typed, erased, _ = ai_on
    texts.extend(["meet at three.", "no wait.", "meet at three. No wait."])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk([], "last", auto_period=True)
    assert (typed, erased) == (["Meet at three", ". ", "No wait. "], [])
    message = rs.state.current.message      # in Recent Dictations too
    assert message.held_cue == "" and message.said == "Meet at three. No wait."


def test_a_bare_cue_said_last_stays_in_its_window(ai_on, monkeypatch):
    """"meet at three", a pause, "no wait", a pause, a click into another
    window, and the key let go: "No wait. " was typed into that window."""
    texts, typed, erased, _ = ai_on
    focus = {"now": "kwrite"}
    monkeypatch.setattr(focused_window, "look", lambda: (focus["now"], None))
    typing = delivery.inject_text

    def inject(text, mode, one_block=False, into=None, message=None, **_):
        if into is not None and focused_window.changed(into, focused_window.look()):
            return "moved"
        rs.state.last_inserted_where = focused_window.look()
        return typing(text, mode, one_block, into, message)
    monkeypatch.setattr(delivery, "inject_text", inject)
    texts.extend(["meet at three.", "no wait.", "meet at three. No wait."])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    focus["now"] = "konsole"
    type_chunk([], "last", auto_period=True)
    assert typed == ["Meet at three", ". "]


def test_no_correction_types_the_phrase_as_said(ai_on):
    texts, typed, erased, ai = ai_on
    texts.extend(["meet at three.", "in the garden.", "meet at three in the garden."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert erased == [] and ai.asked == []
    assert typed == ["Meet at three", " ", "in the garden"]


def test_ai_unchanged_types_the_phrase_as_said(ai_on):
    """The AI found nothing to fix: nothing is erased."""
    texts, typed, erased, _ = ai_on
    texts.extend(["we meet.", "no wait, four.", "we meet. No wait, four."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert erased == []
    assert typed[-1] == "No wait, four"


def test_correction_never_reaches_into_another_window(ai_on, monkeypatch):
    texts, typed, erased, _ = ai_on
    texts.extend(["meet at three.", "no wait, four.", "meet at three. No wait, four."])
    type_chunk(frames_of(speech(1.0)), "middle")
    rs.state.last_inserted_window = "kwrite"
    monkeypatch.setattr(focused_window, "look", lambda: ("konsole", None))
    type_chunk(frames_of(speech(1.0)), "middle")
    assert erased == []
    assert typed[-1] == "No wait, four"


def test_correction_never_reaches_into_the_dictation_before(ai_on):
    """A new recording's first phrase never changes the last recording's text."""
    texts, typed, erased, _ = ai_on
    rs.state.last_inserted_text = "Meet at three. "
    texts.append("no wait, four.")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert erased == []


def test_ai_off_leaves_a_correction_after_a_pause_alone(ai_on, monkeypatch):
    monkeypatch.setattr(live, "ai_corrections", False)
    texts, typed, erased, _ = ai_on
    texts.extend(["meet at three.", "no wait, four.", "meet at three. No wait, four."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert erased == []
    assert typed[-1] == "No wait, four"


def test_the_context_pass_hears_only_the_seconds_around_the_pause(pipeline, monkeypatch):
    """A long phrase isn't transcribed a second time whole."""
    texts, typed, _ = pipeline
    heard = []
    real = engine.transcribe
    monkeypatch.setattr(engine, "transcribe",
                        lambda audio, lang: (heard.append(len(audio) / SR), real(audio, lang))[1])
    texts.extend(["we meet.", "at three.", "we meet at three."])
    type_chunk(frames_of(speech(20.0)), "middle")
    type_chunk(frames_of(speech(20.0)), "middle")
    assert heard[:2] == [20.0, 20.0]
    assert heard[2] == pytest.approx(2 * type_at_pause.CONTEXT_S + type_at_pause.JOINT_GAP_S)
    assert typed == ["We meet", " ", "at three"]


def test_describe_says_how_close_a_pause_came():
    from tuxtalk.audio.chunking import PauseDetector
    det = PauseDetector(0.8, SR)
    for b in blocks(np.concatenate([speech(1.0), noise(0.5), speech(1.0)])):
        assert not det.feed(b)
    # 0.5 s of room: the voice detector's speech runs a frame or so past the
    # voice, and the noise moves that by a frame (0.38 to 0.42 s over 30 seeds).
    assert 0.3 < det.longest_quiet < 0.5
    assert f"longest quiet {det.longest_quiet:.2f}s of the 0.80s" in det.describe()
    # The voice detector decides a pause, so the log says what it heard first.
    assert det.describe().startswith(f"speech {det.speech_time:.1f}s, ")
    assert det.speech_time > 1.5


# --- one recording, one Recent Dictations entry -------------------------------

@pytest.fixture
def recent(pipeline, monkeypatch, tmp_path):
    """`pipeline` with the real Recent Dictations list (in a private runtime
    folder) and a recording just started."""
    from tuxtalk.service import history
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(history, "add_entry", REAL_ADD_ENTRY)    # `pipeline` stubbed it
    next_recording(SR)
    return pipeline


def test_a_recording_is_one_recent_dictation(recent):
    """Phrases typed at pauses make one entry, so Fix a Word and Paste Last
    get the whole recording, not its last phrase."""
    from tuxtalk.service import history
    texts, typed, _ = recent
    texts.extend(["we meet.", "the end.", "we meet. The end."])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    assert typed == ["We meet", ". ", "The end. "]
    assert history.get_entries() == ["We meet. The end."]
    next_recording(SR)            # the next recording is an entry of its own
    texts.append("hello there.")
    type_chunk(frames_of(speech(1.0)), None, auto_period=True)
    assert history.get_entries() == ["Hello there.", "We meet. The end."]


def test_a_mark_held_back_across_clear_history_isnt_an_entry_of_its_own(recent):
    """Recent Dictations cleared after a phrase whose mark was held back:
    the mark goes on screen, and the next phrase starts the entry, not "."."""
    from tuxtalk.service import history
    texts, typed, _ = recent
    texts.extend(["we meet.", "the end.", "we meet. The end."])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    history.clear()
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    assert typed == ["We meet", ". ", "The end. "]
    assert history.get_entries() == ["The end."]


def test_a_correction_across_a_pause_leaves_one_entry(recent, ai_on):
    from tuxtalk.service import history
    texts, typed, erased, _ = ai_on
    texts.extend(["meet at three.", "no wait, four.", "meet at three. No wait, four."])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    assert typed[-1] == "Meet at four. "
    assert history.get_entries() == ["Meet at four."]


@pytest.fixture
def fix_word(recent, monkeypatch):
    """`recent`, with "fix that word" handing its in-place file to a list
    instead of opening the window. Returns (texts, typed, opened)."""
    import json
    import types
    from tuxtalk import explain
    opened = []

    def fake_start(module, *args):
        data = None
        if args:
            with open(args[1]) as f:
                data = json.load(f)
        opened.append(data)
        return types.SimpleNamespace(wait=lambda: 0)     # read it, and closed

    monkeypatch.setattr(explain, "start_helper_window", fake_start)
    texts, typed, _ = recent
    return texts, typed, opened


def say_fix_that_word(texts):
    next_recording(SR)
    texts.append("fix that word")
    type_chunk(frames_of(speech(1.0)), None)


def test_fix_that_word_gets_the_whole_recording(fix_word):
    texts, typed, opened = fix_word
    texts.extend(["we meet.", "the end.", "we meet. The end."])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    say_fix_that_word(texts)
    assert opened[0]["text"] == "We meet. The end. "


def test_fix_that_word_after_a_delete_gets_what_is_left(fix_word, monkeypatch):
    from types import SimpleNamespace
    texts, typed, opened = fix_word
    monkeypatch.setattr(output_backends, "output_backend",
                        lambda: SimpleNamespace(backspaces=lambda n: True))
    texts.extend(["we meet.", "the end is near.", "we meet. The end is near."])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    next_recording(SR)
    texts.append("delete last word")
    type_chunk(frames_of(speech(1.0)), None)
    left = rs.state.last_inserted_text
    assert left and "near" not in left
    say_fix_that_word(texts)
    assert opened[0]["text"] == "We meet. " + left


def test_fix_that_word_after_a_window_change_gets_the_last_phrase(fix_word, monkeypatch):
    """The phrases landed in two windows: only the last one is at the cursor,
    so fixing in place may only count on that one."""
    texts, typed, opened = fix_word
    windows = iter(["kwrite", "kwrite", "konsole"])

    def fake_inject(text, mode, one_block=False, into=None, message=None, **_):
        typed.append(text)
        rs.state.last_inserted_text = text
        rs.state.last_inserted_window = next(windows)
        return "ok"

    monkeypatch.setattr(delivery, "inject_text", fake_inject)
    texts.extend(["we meet.", "the end.", "we meet. The end."])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    say_fix_that_word(texts)
    assert opened[0]["text"] == "The end. "


def test_fix_that_word_after_a_voice_move_gets_the_last_phrase(fix_word, monkeypatch):
    """A phrase moved the cursor ("go to the start of the line"): what came
    before isn't beside the cursor any more."""
    texts, typed, opened = fix_word
    texts.extend(["we meet.", "the end.", "we meet. The end."])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    rs.state.last_inserted_text = ""       # what a voice move does
    last_dictation.forget_shown()
    texts.extend(["at noon.", "the end. At noon."])
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    say_fix_that_word(texts)
    assert opened[0]["text"] == "At noon. "


def test_a_sentence_made_up_for_a_short_phrase_gives_way_to_the_context(pipeline):
    """The user said "it" after a pause; alone, 1.7 s of audio came
    out "It's a little bit more than a little bit.", while heard with the
    phrase before it was "... run out it"."""
    texts, typed, _ = pipeline
    texts.extend(["then let the timer run out", "It's a little bit more than a little bit.",
                  "then let the timer run out it"])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk(frames_of(speech(1.7)), "middle", auto_period=True)
    assert "".join(typed) == "Then let the timer run out it"


def test_a_longer_phrase_keeps_the_words_it_was_heard_with(pipeline):
    texts, typed, _ = pipeline
    texts.extend(["then let the timer run out", "and it inserted a carriage return.",
                  "then let the timer run out and it inserted"])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk(frames_of(speech(3.0)), "middle", auto_period=True)
    assert "".join(typed) == "Then let the timer run out and it inserted a carriage return"


def test_a_short_phrase_the_context_hears_differently_keeps_its_own_words(pipeline):
    """Only fewer words in context: a word heard differently is the engine's
    call either way, and alone it heard this phrase on its own terms."""
    texts, typed, _ = pipeline
    texts.extend(["we meet at three", "at the press center.",
                  "we meet at three at the press enter"])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk(frames_of(speech(1.5)), "middle", auto_period=True)
    assert "".join(typed) == "We meet at three at the press center"


def test_a_phrase_waiting_its_turn_holds_hands_free_open(monkeypatch):
    """Hands-free's "stop when quiet" is held from the moment a phrase is cut
    until it's typed: held only once its turn came, a phrase waiting behind
    the last dictation let the quiet count, and the recording stopped while
    the user waited for the phrase to appear."""
    from types import SimpleNamespace
    events, jobs = [], []

    class Detector:
        def hold(self):
            events.append("hold")

        def release(self):
            events.append("release")
    from tuxtalk.config import Settings
    monkeypatch.setattr(live, "settings", Settings())
    monkeypatch.setattr(type_at_pause, "transcribe_phrase", lambda *a, **k: events.append("work"))
    monkeypatch.setattr(dictation_worker, "_instance", SimpleNamespace(submit=jobs.append))
    pause = SimpleNamespace(cut_from_end=lambda: (0, 0), last_pause=1.0)
    rec = rs.Recording(silence=Detector(), chunker=pause, frames=[b"\0\0"], samplerate=SR)
    with type_at_pause.chunk_lock:
        type_at_pause.cut_chunk(rec, pause)
    assert events == ["hold"]                    # queued, not typed yet
    jobs[0]()
    assert events == ["hold", "work", "release"]


def test_a_held_mark_stays_in_the_window_its_phrase_went_to(pipeline, monkeypatch):
    """"What's next" typed into the wrong window, a click into
    the chat, "What's next" again: the chat got "? What's next". The first
    phrase's held "?" belongs in the first window; the chat starts afresh."""
    texts, typed, _ = pipeline
    focus = {"now": "brave-browser"}
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: focus["now"])
    monkeypatch.setattr(focused_window, "look", lambda: (focus["now"], None))
    texts.extend(["what's next?", "what's next?"])
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    rs.state.current.message.held_mark["where"] = ("brave-browser", None)
    focus["now"] = "com.anthropic.Claude"             # the click into the chat
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    assert typed == ["What's next", "What's next"]
    assert texts == []                                # no context pass across windows


def test_a_question_goes_on_across_a_pause(pipeline):
    """"do you think ... feature" (pause) "to make it work
    better" came out ending in a period. The engine heard a question before
    the pause and a sentence going on across it, so the question ends at the
    end of the next phrase."""
    texts, typed, _ = pipeline
    texts.extend(["do you think we need a setting?", "to make it work better.",
                  "do you think we need a setting to make it work better."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    assert typed[:2] == ["Do you think we need a setting", " "]
    assert typed[2].rstrip() == "to make it work better?"
    assert rs.state.current.message.question_open is False


def test_a_question_that_ended_at_the_pause_is_not_carried(pipeline):
    texts, typed, _ = pipeline
    texts.extend(["is it ready?", "yes it is.", "is it ready? Yes it is."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    assert typed[1] == "? "
    assert typed[2].rstrip() == "Yes it is."


def test_a_carried_question_skips_a_phrase_with_two_sentences(pipeline):
    """The question ended somewhere in there; guessing where would be worse."""
    texts, typed, _ = pipeline
    texts.extend(["do you think we should", "go now. I do.",
                  "do you think we should go now. I do."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "last", auto_period=True)
    assert typed[-1].rstrip() == "go now. I do."


def test_the_screen_copy_ends_at_another_window_of_the_same_app(monkeypatch):
    """Two KWrite documents: phrases in each made one copy, so "edit that"
    selected the first document's length of the second's text."""
    message = rs.Message()
    monkeypatch.setattr(rs.state, "last_inserted_window", "org.kde.kwrite")
    monkeypatch.setattr(rs.state, "last_inserted_where", ("org.kde.kwrite", ("tray", "{first}")))
    last_dictation.remember_shown("See you at noon.", chunked=True, ok=True, message=message)
    monkeypatch.setattr(rs.state, "last_inserted_where", ("org.kde.kwrite", ("tray", "{second}")))
    last_dictation.remember_shown(" How are you?", chunked=True, ok=True, message=message)
    assert message.shown is None


def test_after_enter_the_screen_copy_starts_in_the_window_typed_into_next(monkeypatch):
    """Hands-free: "see you at noon, press enter" in one chat, then a click
    into another and "how are you": the new message's copy was compared
    with the first chat's window and dropped, so "edit that" had nothing."""
    message = rs.Message()
    monkeypatch.setattr(rs.state, "last_inserted_window", "brave-browser")
    monkeypatch.setattr(rs.state, "last_inserted_where", ("brave-browser", ("tray", "{one}")))
    last_dictation.remember_shown("See you at noon.", chunked=True, ok=True, message=message)
    type_at_pause.start_afresh(message)
    monkeypatch.setattr(rs.state, "last_inserted_where", ("brave-browser", ("tray", "{two}")))
    last_dictation.remember_shown("How are you?", chunked=True, ok=True, message=message)
    assert message.shown == "How are you?"


def test_the_screen_copy_survives_the_two_spellings_of_one_app(monkeypatch):
    """Plasma's X11 session: KWin says "google-chrome", X11 "Google-chrome",
    and a busy tray leaves a phrase's look to X11. The copy "edit that" and
    "fix that word" work on was dropped as if the phrase went elsewhere."""
    message = rs.Message()
    monkeypatch.setattr(rs.state, "last_inserted_window", "google-chrome")
    last_dictation.remember_shown("See you at noon.", chunked=True, ok=True, message=message)
    monkeypatch.setattr(rs.state, "last_inserted_window", "Google-chrome")
    last_dictation.remember_shown(" How are you?", chunked=True, ok=True, message=message)
    assert message.shown == "See you at noon. How are you?"
    monkeypatch.setattr(rs.state, "last_inserted_window", "org.kde.kwrite")
    last_dictation.remember_shown(" Bye.", chunked=True, ok=True, message=message)
    assert message.shown is None                       # another app: not trusted


@pytest.mark.parametrize("last", ["chunk", "pause"])
def test_period_at_the_end_never_leaves_off_the_recordings_last_full_stop(
        pipeline, monkeypatch, last):
    """The full stop between two phrases stays; only the one ending the
    recording goes, typed with the last phrase or after the pause it ended in."""
    monkeypatch.setattr(live, "no_final_period", True)
    texts, typed, _ = pipeline
    texts.extend(["we meet.", "the end.", "we meet. The end."])
    type_chunk(frames_of(speech(1.0)), "middle")
    if last == "chunk":
        type_chunk(frames_of(speech(1.0)), "last")
        assert typed == ["We meet", ". ", "The end "]
    else:
        type_chunk(frames_of(speech(1.0)), "middle")
        type_chunk([], "last")
        assert typed == ["We meet", ". ", "The end", " "]


def test_period_at_the_end_never_keeps_an_abbreviations_dot_after_the_pause(
        pipeline, monkeypatch):
    """The recording's last mark held back after "U.S" is its dot, not a
    sentence's full stop."""
    monkeypatch.setattr(live, "no_final_period", True)
    texts, typed, _ = pipeline
    texts.append("we live in the U.S.")
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk([], "last")
    assert "".join(typed).rstrip() == "We live in the U.S."


@pytest.mark.parametrize("key", ["enter", "tab"])
def test_period_at_the_end_never_leaves_it_off_a_phrase_a_key_said_ends(
        pipeline, monkeypatch, key):
    """With Never, a phrase that "press enter" or "press tab" ends mid-recording
    is typed without its full stop: before Enter it would be the sent
    message's last, and Tab leaves the box. The next phrase, in the new
    message or box, ends without one too, as the recording's last."""
    monkeypatch.setattr(live, "no_final_period", True)
    texts, typed, _ = pipeline
    pressed = []
    monkeypatch.setattr(after_words, "press_said", lambda *a, **k: pressed.append(a[0]))
    texts.extend([f"see you at noon. Press {key}.", "bye."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "last")
    assert typed == ["See you at noon", "Bye "]
    assert pressed == [key.upper()]
