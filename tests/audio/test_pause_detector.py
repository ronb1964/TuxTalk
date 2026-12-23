"""Type at pause's pause detector (audio/chunking.py PauseDetector) on a
recorded reading in generated room noise (type_at_pause_rig): where a pause
ends a phrase, in rooms quiet and loud, with coughs, dropouts and tiny blocks.
"""
import numpy as np
import pytest

from type_at_pause_rig import BLOCK, SR, blocks, noise, rng, run_pauses, speech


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
