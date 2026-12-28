"""Tells speech from other sound: hands-free's stop, Type at pause's cuts and
the checks of whether a word was said.

Loudness alone can't tell a soft word from a dryer's thump, a cough or a
kitchen's clatter, so those decisions used to rest on rules about the room's
noise that each new kind of noise broke. This asks a model trained on speech
instead: Silero VAD v6.2.3 (MIT, models/LICENSE; snakers4/silero-vad at commit
5cd7945676eb32225748052e2e6a0580e4686a08, its silero_vad_16k_op15.onnx), 1.3 MB,
run through the onnxruntime TuxTalk already ships for Parakeet. It judges 32 ms
frames of 16 kHz audio, at well under 1 ms of one core per frame, running
the model twice on a quiet one.

The model isn't kept in git: the packages' builds download it into models/
(packaging/fetch-voice-detector.sh), and an install without it (from source,
the dev version) downloads it there on its first start (app.py).

Measured on 125 recorded readers in twelve noises, six of them recorded rooms,
from 40 to 10 dB under the voice, on the audio as recorded: it hears 97 to 99%
of speech at any voice level and takes under 0.3% of machine and room noise
for speech down to 20 dB, 1 to 3% at 10 dB. Other people talking is
speech to it too; no detector of speech can tell the speaker from a TV.

A voice far from the microphone, or one on a microphone turned far down, is
what it can miss, so quiet audio is judged a second time, turned up (_LEVEL).
Only the detector's copy: turned up, a quiet recording gave Parakeet Ultra no
fewer word errors.
"""
import os
import threading

import numpy as np

from tuxtalk.logger import error_without_words, setup_logger
from tuxtalk.package_files import package_file

logger = setup_logger(__name__)

SAMPLE_RATE = 16000
# The frame the model judges, and the samples of the one before it that it
# sees with each (as Silero's own OnnxWrapper feeds it).
FRAME = 512
FRAME_S = FRAME / SAMPLE_RATE
_CONTEXT = 64

# Speech from this probability on, until it falls under SPEECH_ENDS: Silero's
# own threshold and the hysteresis of its VADIterator, so one uncertain frame
# in the middle of a word doesn't end it.
SPEECH = 0.5
SPEECH_ENDS = SPEECH - 0.15
# Anything at least this likely may be a word: where audio is dropped or
# trimmed, this is what has to be clear of it. Clipped 0.1 s fragments of
# speech reach it 98.6% of the time (0.5: 95.7%), while 0.33% of 0.16 s
# stretches of noise do (measured on audio as recorded).
MAYBE = 0.1

# A frame under this loudness (RMS of full scale, -26 dBFS) is judged again
# turned up to it, by at most _MOST_GAIN (10 dB), and the likelier verdict
# counts. Both, as turning up alone lost some speech heard as it was.
#
# The gain follows the loudest frame judged to be speech, so a click or the
# start beep doesn't set it, and after a voice at that loudness or above a
# fainter one stays as faint as it was. After a quiet speaker the gain stays
# above 1, so a fainter voice is turned up too. The level never falls: after
# one loud phrase nothing is turned up for as long as the detector lives (a
# recording; for the wake word, as long as its stream is open).
#
# 10 dB, as more let in much more that nobody said. 26 LibriSpeech readers,
# 52 clips at -55 dBFS: 0.3 s taps heard 39 without it, 49 with 10 dB, 50
# with 15, 52 with 30; another voice at -60 dBFS counted as speech in a 1 s
# press 11, 28, 39 and 51 times.
_LEVEL = 0.05
_MOST_GAIN = 3.16

MODEL = package_file("models", "silero_vad.onnx")
MODEL_URL = ("https://github.com/snakers4/silero-vad/raw/5cd7945676eb32225748052e2e6a0580e4686a08/"
             "src/silero_vad/data/silero_vad_16k_op15.onnx")
MODEL_SHA256 = "7ed98ddbad84ccac4cd0aeb3099049280713df825c610a8ed34543318f1b2c49"

_session = None
_load_failed = False
_session_lock = threading.Lock()


class Unavailable(RuntimeError):
    """The model couldn't be loaded: not downloaded yet (the download logs
    how that went), or onnxruntime missing or the file broken, which the log
    says once, when it was tried."""


def _model():
    """The loaded model, shared by every detector: onnxruntime's run() may
    be called from several threads at once, and each detector carries its
    own state. One thread each, as the audio is judged as it arrives.

    Loaded on first use and tried once: a model that failed to load raises
    Unavailable from then on. One not downloaded yet is tried again."""
    global _session, _load_failed
    with _session_lock:
        if _session is None and not os.path.isfile(MODEL):
            raise Unavailable("the voice detector isn't downloaded yet")
        if _session is None and not _load_failed:
            try:
                import onnxruntime
                options = onnxruntime.SessionOptions()
                options.inter_op_num_threads = 1
                options.intra_op_num_threads = 1
                _session = onnxruntime.InferenceSession(
                    MODEL, sess_options=options, providers=["CPUExecutionProvider"])
            except Exception as e:
                _load_failed = True
                logger.error("The voice detector didn't load, so Type at pause doesn't type "
                             "at pauses, hands-free doesn't stop by itself, and no recording "
                             f"is dropped as silent: {error_without_words(e)}")
        if _session is None:
            raise Unavailable("the voice detector didn't load")
        return _session


def load() -> bool:
    """Load the model now, on the calling thread, so the first recording
    neither waits for it nor loads it on the audio thread, where a slow
    start would drop audio. False when it can't be loaded."""
    try:
        _model()
    except Unavailable:
        return False
    return True


class Resampler:
    """Linear resampling to 16 kHz as blocks arrive, carrying the position
    from one block to the next, so a 44.1 kHz microphone's blocks join up
    without a click or a drift where each one ends."""

    def __init__(self, rate: int):
        self.step = rate / SAMPLE_RATE
        self.buffer = np.zeros(0, np.float32)
        self.position = 0.0     # of the next output sample, in self.buffer

    def feed(self, samples):
        """The 16 kHz samples *samples* completes, as floats; what falls past
        the last whole step waits for the next block."""
        self.buffer = np.concatenate([self.buffer, samples])
        if not self.buffer.size:
            return self.buffer
        count = max(0, int(np.ceil((len(self.buffer) - 1 - self.position) / self.step)))
        points = self.position + self.step * np.arange(count)
        out = np.interp(points, np.arange(len(self.buffer)), self.buffer).astype(np.float32)
        self.position += self.step * count
        # The last sample stays: the next output may fall between it and the
        # next block's first. Dropping more than the buffer held would move
        # the position back and repeat samples, a drift that grows.
        used = min(int(self.position), len(self.buffer) - 1)
        self.buffer = self.buffer[used:]
        self.position -= used
        return out


class VoiceDetector:
    """One recording's listener. feed() takes its int16 blocks as they come
    and judges each whole 32 ms frame. After it, talking is whether the last
    frame was speech, and since_maybe the time since the last frame that may
    have been (MAYBE)."""

    def __init__(self, sample_rate: int = SAMPLE_RATE):
        """A listener for audio at *sample_rate*, nothing heard yet. The
        model is loaded here, never in feed(), which runs on the audio
        thread: Unavailable when it can't be."""
        self._session = _model()
        self.sample_rate = int(sample_rate)
        self._resampler = (None if self.sample_rate == SAMPLE_RATE
                           else Resampler(self.sample_rate))
        # What the model carries from frame to frame, for the audio as it
        # is and for the turned-up copy.
        self._as_recorded = (np.zeros((2, 1, 128), np.float32),
                             np.zeros((1, _CONTEXT), np.float32))
        self._turned_up = self._as_recorded
        self._pending = np.zeros(0, np.float32)
        self.talking = False
        self.since_maybe = 0.0
        self._voice_level = 0.0     # RMS of the loudest frame judged speech

    def pending_seconds(self) -> float:
        """Audio fed and not judged yet: less than a frame."""
        return self._pending.size / SAMPLE_RATE

    def feed(self, block) -> list:
        """Judge the whole frames *block* (int16 samples, as bytes or an
        array) completes, the rest kept for the next: (speech, probability)
        for each, in order."""
        samples = np.frombuffer(block, dtype=np.int16).astype(np.float32) / 32768.0
        if self._resampler is not None:
            samples = self._resampler.feed(samples)
        joined = np.concatenate([self._pending, samples])
        whole = joined.size - joined.size % FRAME
        self._pending = joined[whole:].copy()
        return [self._judge(frame) for frame in joined[:whole].reshape(-1, FRAME)]

    def _judge(self, frame):
        """(speech, probability) for one frame, judged as recorded and, when
        it is quiet, turned up as well."""
        probability, self._as_recorded = self._run(frame, self._as_recorded)
        level = max(self._voice_level, float(np.sqrt(np.mean(frame * frame))))
        gain = min(_LEVEL / max(level, 1e-9), _MOST_GAIN)
        if gain > 1.0:
            louder, self._turned_up = self._run(np.clip(frame * gain, -1.0, 1.0),
                                                self._turned_up)
            probability = max(probability, louder)
        else:
            self._turned_up = self._as_recorded
        self.talking = probability >= (SPEECH_ENDS if self.talking else SPEECH)
        if self.talking:
            self._voice_level = level
        self.since_maybe = 0.0 if probability >= MAYBE else self.since_maybe + FRAME_S
        return self.talking, probability

    def _run(self, frame, carried):
        """The model's probability that *frame* is speech, following what it
        *carried* from the frame before, and what it carries to the next."""
        state, context = carried
        x = np.concatenate([context, frame[None, :]], axis=1)
        out, state = self._session.run(None, {"input": x, "state": state,
                                              "sr": np.array(SAMPLE_RATE, np.int64)})
        return float(out[0, 0]), (state, x[:, -_CONTEXT:])


def speech_seconds(audio_f32, sample_rate: int, up_to: float | None = None) -> float:
    """Seconds of *audio_f32* (a whole recording, -1..1) that Silero judges
    at least SPEECH likely to be speech, counted only until they reach
    *up_to* when it's given: a minute of audio takes about 0.3 s to judge, 0.6 s
    when it is quiet, and whether a word was said is known at the first."""
    block = (np.clip(np.asarray(audio_f32), -1.0, 1.0) * 32767).astype(np.int16)
    detector = VoiceDetector(sample_rate)
    frames = 0
    for start in range(0, len(block), int(sample_rate)):        # a second at a time
        judged = detector.feed(block[start:start + int(sample_rate)].tobytes())
        frames += sum(probability >= SPEECH for _, probability in judged)
        if up_to is not None and frames * FRAME_S >= up_to:
            break
    return frames * FRAME_S
