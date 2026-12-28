"""Wake words' listener (TuxTalk Labs, off unless turned on; outside the
Flatpak). While TuxTalk waits, a microphone stream of its own feeds the
voice detector, and while someone talks, the two phrase spotters
(wake/spotter.py). When the wake phrase is heard (wake_words.Judge), the
listener lets go of the microphone and asks for a hands-free dictation,
which the service tick starts (service_tick._take_wake): it ends when the
speaker goes quiet, with nothing typed when nothing is said after the beep.

It doesn't listen while a dictation is recorded or typed, nor for
wake_pauses' reasons. The spotters hear only speech: the voice detector
costs a fraction of what they do (a tenth, twice that on quiet audio, which
it judges twice), so a quiet room costs almost nothing, and
a dishwasher or a keyboard never reaches them. "Hey" often begins before
the detector is sure it's speech, so they're handed the moment before too.

The Listener's methods run on its own thread, but take_start and make_way:
the service loop takes a start through tick(), which also hands it the
settings and the microphone, and a dictation makes way before it opens its
own. toggle_mute runs where a pause is asked for (the key, the tray's
signal through tick())."""
import collections
import queue
import threading
import time

import numpy as np
import sounddevice as sd

from tuxtalk.service import dictation_worker, tray_link
from tuxtalk.audio import mic_stream, voice_detector
from tuxtalk.wake import (models as wake_models, pauses as wake_pauses, spotter as wake_spotter,
                          words as wake_words)
from tuxtalk.service import recording_state as rs
from tuxtalk.i18n import tr
from tuxtalk.logger import error_without_words, setup_logger

logger = setup_logger(__name__)

BLOCK_S = 0.1
# How much of the moment before speech began the spotters are handed, and
# how long after it ends they keep listening (the end of "TuxTalk" can be
# soft enough to drop under the detector).
PRE_ROLL_S = 0.8
HANG_S = 1.0
# Not listening: how often to look again whether it may.
IDLE_LOOK_S = 0.25
# After a microphone wouldn't open, wait this long before trying again.
RETRY_OPEN_S = 10.0
# A start asked for and not taken by then (the service busy quitting, say)
# is dropped, and listening goes on.
START_TAKEN_WITHIN_S = 5.0
QUEUE_BLOCKS = 50       # 5 s of audio; a fuller queue drops new blocks
# How long a dictation whose microphone wouldn't open waits for the listener
# to close its own: it notices within a block, and some microphones (ALSA
# hw: devices) open for one stream at a time.
MAKE_WAY_S = 1.0
FAILURE_LOGGED_EVERY_S = 60.0

STARTING = tr("starting a dictation")
DICTATING = tr("a dictation is under way")
UNAVAILABLE = tr("the phrase spotter isn't available")
NO_MICROPHONE = tr("the microphone won't open")


class _Settings:
    """What the service tick hands the listener: plain values, read whole."""
    __slots__ = ("on", "phrase", "sensitivity", "pause_for_sound", "device")

    def __init__(self, on=False, phrase=wake_words.DEFAULT_PHRASE,
                 sensitivity=wake_words.NORMAL, pause_for_sound=True, device=None):
        self.on, self.phrase, self.sensitivity = on, phrase, sensitivity
        self.pause_for_sound, self.device = pause_for_sound, device


class Listener:
    """The listener thread and what it shares with the service loop."""

    def __init__(self, pauses=None, clock=time.monotonic):
        """Not listening yet: off until the service tick hands it settings
        that turn it on. *pauses* and *clock* stand in for tests."""
        self.settings = _Settings()
        self.muted = False
        self._clock = clock
        self._pauses = pauses or wake_pauses.Pauses()
        self._start_asked_at = None
        self._lock = threading.Lock()
        self._thread = None
        # Held from deciding to listen until the stream is open (make_way).
        self._opening = threading.Lock()
        self._mic_closed = threading.Event()
        self._mic_closed.set()
        # The listener thread's own:
        self._blocks = queue.Queue(QUEUE_BLOCKS)
        self._stream = None
        self._stream_device = None      # the device it was opened on
        self._open_failed_at = None
        self._spotters = None
        self._spotting = None           # (phrase, sensitivity) they were made for
        self._unavailable_said = False
        self._judge = None
        self._voice = None
        self._resampler = None
        self._pre_roll = collections.deque()
        self._last_voice = None
        self._feeding = False
        self.paused_for = "off"         # read by the tray's state; set here alone
        # The tray's pause item: SIGUSR2s counted by app's handler, taken by tick().
        self.mutes_asked = 0
        self._mutes_seen = 0
        self._state_told = "off"

    # The service loop's side.

    def take_start(self) -> bool:
        """Whether the wake phrase was heard and a dictation should start
        now; True once for each time it was."""
        with self._lock:
            asked, self._start_asked_at = self._start_asked_at, None
        if asked is not None and self._clock() - asked > START_TAKEN_WITHIN_S:
            logger.info("Wake words: the dictation asked for wasn't started in time; "
                        "listening again")
            return False
        return asked is not None

    def make_way(self) -> None:
        """Called by a dictation whose microphone wouldn't open (it set
        is_recording, so the listener closes its stream on its next block):
        wait, up to MAKE_WAY_S, until the listener's own stream is closed.
        Taking the opening lock first means a stream the listener was
        opening as the recording began is waited for too."""
        if self._thread is None:
            return
        if self._opening.acquire(timeout=MAKE_WAY_S):
            self._opening.release()
        if not self._mic_closed.wait(MAKE_WAY_S):
            logger.info("Wake words: the listener's microphone didn't close in time; "
                        "the dictation opens its own anyway")

    def ensure_running(self) -> None:
        """Start the listener thread, once."""
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True,
                                            name="tt-wake-words")
            self._thread.start()

    # The listener thread's side.

    def _run(self) -> None:
        said, said_at = None, 0.0
        while True:
            try:
                self._pass()
            except Exception as e:      # the thread must outlive any one failure
                # A failure that comes back each second is logged once a minute.
                error, now = error_without_words(e), time.monotonic()
                if error != said or now - said_at >= FAILURE_LOGGED_EVERY_S:
                    said, said_at = error, now
                    logger.error(f"Wake words: listening failed, starting over: {error}",
                                 exc_info=True)
                self._let_go()
                time.sleep(1.0)

    def _pass(self) -> None:
        """Listen to one block, or wait a moment when it mustn't listen."""
        with self._opening:
            why_not = self._why_not()
            if why_not is None and not self._ready_to_hear():
                why_not = NO_MICROPHONE
            if why_not is not None:
                self._let_go()
        if why_not != self.paused_for:
            logger.info("Wake words: listening" if why_not is None
                        else f"Wake words: not listening ({why_not})")
            self.paused_for = why_not
        if why_not is not None:
            time.sleep(IDLE_LOOK_S)
            return
        try:
            block = self._blocks.get(timeout=0.5)
        except queue.Empty:
            return
        self._hear(block)

    def _why_not(self) -> str | None:
        """Why not to listen now, or None to listen."""
        s = self.settings
        if not s.on:
            self._spotters = self._spotting = None      # let the models' memory go
            return "off"
        with self._lock:
            asked = self._start_asked_at
        if asked is not None:
            return STARTING
        if not self._have_spotters(s):
            return UNAVAILABLE
        why_not = self._pauses.reason(self.muted, s.pause_for_sound)
        # Asked last, after the slow questions (loading the spotters, the
        # sound server): a dictation begun meanwhile is seen before opening.
        if rs.state.is_recording or not dictation_worker.idle():
            return DICTATING
        return why_not

    def _have_spotters(self, s) -> bool:
        """Load the spotters for the phrase and sensitivity set, when they
        changed; whether there are any."""
        wanted = (s.phrase, s.sensitivity)
        if self._spotting == wanted:
            return self._spotters is not None
        self._spotting = wanted
        try:
            self._spotters = wake_spotter.both(s.phrase, wake_models.folders())
        except wake_spotter.Unavailable as e:
            self._spotters = None
            if isinstance(e, wake_spotter.NotDownloaded):
                self._spotting = None   # asked again once Preferences has fetched them
            if not self._unavailable_said:
                logger.warning(f"Wake words can't listen: {e}")
                self._unavailable_said = True
            return False
        self._judge = wake_words.Judge(s.sensitivity)
        logger.info(f"Wake words: listening for "
                    f"\"{wake_words.PHRASES[s.phrase].name}\" ({s.sensitivity})")
        return True

    def _ready_to_hear(self) -> bool:
        """Open the microphone stream if it isn't open on the right
        microphone; whether one is open."""
        device = self.settings.device
        if self._stream is not None and self._stream_device == device:
            return True
        self._let_go()
        now = self._clock()
        if self._open_failed_at is not None and now - self._open_failed_at < RETRY_OPEN_S:
            return False
        if mic_stream.stuck():
            return False        # opening would wait on the stuck stream
        stream = None
        # make_way waits from here: asking PortAudio can take a while.
        self._mic_closed.clear()
        try:
            rate = mic_stream.input_samplerate(device, wake_words.SAMPLE_RATE)
            stream = sd.InputStream(device=device, channels=1, dtype="int16", samplerate=rate,
                                    blocksize=int(rate * BLOCK_S), callback=self._arrived)
            mic_stream.start(stream)
        except Exception as e:
            self._open_failed_at = now
            logger.warning(f"Wake words: the microphone wouldn't open ({e}); "
                           f"trying again in {RETRY_OPEN_S:g} s")
            if stream is not None and not isinstance(e, mic_stream.NotAnswering):
                mic_stream.close(stream)
            self._mic_closed.set()
            return False
        self._open_failed_at = None
        self._stream, self._stream_device = stream, device
        self._start_hearing(rate)
        return True

    def _arrived(self, indata, frames, time_info, status) -> None:
        """sounddevice's callback: hand the block to the listener thread. A
        full queue means that thread fell behind; the block is dropped."""
        try:
            self._blocks.put_nowait(indata.tobytes())
        except queue.Full:
            pass

    def _start_hearing(self, rate: int) -> None:
        """Fresh detectors for a stream at *rate*: nothing heard yet."""
        try:
            self._voice = voice_detector.VoiceDetector(rate)
        except voice_detector.Unavailable:
            self._voice = None          # the spotters then hear everything
        self._resampler = (None if rate == wake_words.SAMPLE_RATE
                           else voice_detector.Resampler(rate))
        self._pre_roll.clear()
        self._last_voice = None
        self._feeding = False
        for spotter in self._spotters:
            spotter.forget()

    def _let_go(self) -> None:
        """Close the microphone stream, if it's open, and forget its audio."""
        stream, self._stream = self._stream, None
        if stream is not None:
            mic_stream.close(stream)
        self._mic_closed.set()
        while not self._blocks.empty():
            self._blocks.get_nowait()

    def _hear(self, block: bytes) -> None:
        """One block of the microphone: to the voice detector, and while
        someone talks, with the moment before, to the spotters."""
        now = self._clock()
        if self._voice is None or any(talking for talking, _ in self._voice.feed(block)):
            self._last_voice = now
        samples = np.frombuffer(block, dtype=np.int16).astype(np.float32) / 32768.0
        if self._resampler is not None:
            samples = self._resampler.feed(samples)
        self._pre_roll.append(samples)
        while len(self._pre_roll) * BLOCK_S > PRE_ROLL_S:
            self._pre_roll.popleft()
        talking = self._last_voice is not None and now - self._last_voice <= HANG_S
        if not talking:
            if self._feeding:
                for spotter in self._spotters:
                    spotter.forget()
                self._feeding = False
            return
        audio = np.concatenate(self._pre_roll) if not self._feeding else samples
        self._feeding = True
        for spotter in self._spotters:
            if spotter.feed(audio) and self._judge.hit(spotter.model, now):
                self._heard()
                return

    def _heard(self) -> None:
        """The wake phrase: let go of the microphone, then ask for the
        dictation, so its own stream is the only one open."""
        logger.info(f"Wake words: heard \"{wake_words.PHRASES[self._spotting[0]].name}\"; "
                    "starting a hands-free dictation")
        self._let_go()
        with self._lock:
            self._start_asked_at = self._clock()


listener = Listener()

# What the tray shows (state): listening, or why not.
LISTENING = "listening"


def state() -> str:
    """What the tray shows of the listener: "off", LISTENING (while a
    dictation it started runs too), or why it waits (wake_pauses' reasons,
    UNAVAILABLE). Off as soon as its settings are: its thread sets
    paused_for a pass later."""
    if not listener.settings.on:
        return "off"
    why = listener.paused_for
    return LISTENING if why in (None, STARTING, DICTATING) else why


def toggle_mute(say: bool = True) -> None:
    """Pause listening, or resume it: the mute key (*say*: with a
    notification, as nothing else shows a key did something where there's
    no tray) or the tray's menu. Lasts until toggled again or the service
    restarts."""
    listener.muted = muted = not listener.muted
    logger.info("Wake words: muted" if muted else "Wake words: unmuted")
    if say:
        from tuxtalk.ui.notify import notify
        name = wake_words.PHRASES[listener.settings.phrase].name
        if muted:
            title, body = tr("Wake word paused"), tr("Press the key again to listen again.")
        else:
            title = tr("Wake word on")
            body = tr("Listening for “{phrase}” again.").format(phrase=name)
        # Off this thread: the key that asked is grabbed until this returns.
        threading.Thread(target=notify, args=(title, body), daemon=True,
                         name="tt-wake-mute-notice").start()


def tick(cfg, device) -> bool:
    """From the service loop, each pass: hand the listener *cfg*'s wake
    word settings and the microphone (*device*), starting it the first time
    they're on, take the tray's pause item, and tell the tray what it shows
    when that changed; whether it asks for a dictation now."""
    asked = listener.mutes_asked
    if asked != listener._mutes_seen:
        if (asked - listener._mutes_seen) % 2:      # two before one pass undo each other
            toggle_mute(say=False)
        listener._mutes_seen = asked
    on = bool(getattr(cfg, "wake_words", False)) and wake_words.offered()
    if on:
        listener.settings = _Settings(on, cfg.wake_phrase, cfg.wake_sensitivity,
                                      cfg.wake_pause_for_sound, device)
        listener.ensure_running()
    elif listener.settings.on:
        listener.settings = _Settings()
    # After the settings: turned off, this is the last pass the service
    # loop hands it (service_tick._take_wake), so the tray hears it now.
    now = state()
    if now != listener._state_told:
        # Not again when the tray doesn't answer: with none running, each
        # pass would log it.
        listener._state_told = now
        tray_link.call("NotifyWakeState", now, what="tell the tray the wake word's state")
    # Taken either way, so a phrase heard just before a pause or turning it
    # off is dropped, not started later.
    return listener.take_start() and on and not listener.muted
