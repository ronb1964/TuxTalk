"""
Parakeet through the Vulkan engine: on the graphics chip, or on the processor
while the chip can't be used.

Used when the device is "Vulkan (any GPU)" and the model is Parakeet. On an
RTX 4070 Super it transcribed 66 s of speech in 0.17 s, against 2.15 s for the
processor engine (engines/parakeet_engine.py), with no loss of accuracy.

whisper.cpp has no Parakeet server, so the model runs in a helper process of
TuxTalk's own (parakeet_gpu_worker.py) that the dictation service starts and
talks to over pipes. Like the other engines (engine_process.py) it dies with
the service.

If the helper fails twice in a row (a game holding the graphics memory, a
lost device), the same recording goes to a second helper that runs the same
model file on the processor, and so do the next ones. The card is tried
again after a growing wait, in a helper of its own beside the processor's,
which goes on serving until the card's one has come up. A card that can't
be used when the model is loaded starts it on the processor the same way. If
the processor's helper fails too, the next dictation tries the card again.
"""
import json
import os
import select
import subprocess
import sys
import threading
import time

import numpy as np

from tuxtalk import engine_process
from tuxtalk.audio.pieces import cut_points
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.engines.parakeet_name import PARAKEET_MODEL
from tuxtalk.parakeet_gpu_worker import (PROCESSOR, WARM_UP_SECONDS, encode_hold, encode_request,
                                         encode_words)
from tuxtalk.engines.processor_cores import physical_cores

logger = setup_logger(__name__)

SAMPLE_RATE = 16000
# The very first run on a chip compiles shaders (8 s on an RTX 4070 Super).
START_TIMEOUT = 180
MIN_SAMPLES = SAMPLE_RATE    # shorter recordings are padded with silence to one second
REPLY_TIMEOUT = 60           # for one recording, plus
REPLY_PER_AUDIO_S = 1.0      # this many seconds per second of audio
# The engine's graphics memory grows with the recording and none of it is
# split, so a long dictation goes to the helper in pieces of at most what its
# warm-up already took, cut at a quiet moment after MIN_PIECE_S. Measured with
# Parakeet Ultra on Vulkan: 1.3 GB for 90 s, 2.0 GB for 3 minutes and 3.8 GB
# for 5, more than a 4 GB card has, and the dictation was lost.
MAX_PIECE_S = WARM_UP_SECONDS[-1]
MIN_PIECE_S = 60
# How long after moving to the processor the graphics card is tried again,
# doubling each time it fails to the most: a game holds its memory for hours,
# and every try that fails is a helper that crashes.
CARD_RETRY_S = 120
CARD_RETRY_MAX_S = 30 * 60
# What a helper that can't start or answer raises.
HELPER_ERRORS = (OSError, RuntimeError, ValueError)


class _Helper:
    """One running helper process and the pipes to it."""

    def __init__(self, launcher, command):
        """Start *command* and wait for it to say it's ready. Raises
        RuntimeError with the helper's reason when it doesn't, with the
        helper stopped."""
        self._proc = launcher.popen(command, stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.pid = self._proc.pid
        # Kept to explain a helper that dies while starting, and dropped once
        # it's ready: after a dictation they could hold its words.
        self._output = engine_process.OutputTail(self._proc.stderr)
        # The pipes are used through their descriptors, never the buffered
        # files, so a reply that stops halfway or a helper that stops reading
        # ends at the deadline instead of blocking the dictation worker.
        os.set_blocking(self._proc.stdin.fileno(), False)
        self._unread = b""          # the output past the last full line
        self.sent_words = ()        # the settings this helper has (none yet)
        self.sent_held = frozenset()
        logger.info(f"Parakeet helper starting (pid {self.pid})")
        try:
            reply = self.read_reply(START_TIMEOUT)
        except BaseException:
            # A helper that never answered would otherwise keep running
            # (and holding graphics memory) for the rest of the session.
            self.stop()
            raise
        if not reply.get("ready"):
            # The reply says only that loading failed; the engine's last lines
            # say why (out of graphics memory, a lost device), and nothing
            # dictated has reached this helper yet.
            why = reply.get("error") or "the helper did not start"
            said = self._engine_messages()
            self.stop()
            raise RuntimeError(f"{why} ({said})" if said else why)
        self._output = None
        logger.info("Parakeet helper ready")

    def alive(self):
        return self._proc.poll() is None

    def _engine_messages(self):
        """The last lines the engine printed while starting, to explain why
        it didn't; nothing once it's ready."""
        return self._output.text() if self._output is not None else ""

    def read_reply(self, timeout):
        """The helper's next JSON reply, waiting at most *timeout* seconds."""
        deadline = time.monotonic() + timeout
        fd = self._proc.stdout.fileno()
        while b"\n" not in self._unread:
            left = max(0.0, deadline - time.monotonic())
            if not select.select([fd], [], [], left)[0]:
                raise RuntimeError(f"the helper did not answer within {timeout:.0f} s")
            chunk = os.read(fd, 65536)
            if not chunk:
                why = self._engine_messages() or "no message"
                raise RuntimeError(f"the helper stopped ({why})")
            self._unread += chunk
        line, _, self._unread = self._unread.partition(b"\n")
        return json.loads(line)

    def write(self, data, timeout):
        """Send *data* to the helper, giving up after *timeout* seconds."""
        deadline = time.monotonic() + timeout
        fd = self._proc.stdin.fileno()
        view = memoryview(data)
        while view:
            left = max(0.0, deadline - time.monotonic())
            if not select.select([], [fd], [], left)[1]:
                raise RuntimeError(f"the helper took no audio for {timeout:.0f} s")
            try:
                view = view[os.write(fd, view):]
            except BlockingIOError:
                continue

    def stop(self):
        if self._proc.poll() is None:
            self._proc.kill()
            self._proc.wait()


class ParakeetGpuModel:
    """Parakeet running on graphics chip *device_index* in a helper process,
    or in one on the processor while the chip can't be used (on_processor).

    Offers recognize(), like the processor's ParakeetModel, so the dictation
    code treats the two the same."""

    def __init__(self, device_index, threads=None, command=None, on_move=None):
        """Start Parakeet's helper on *device_index* with *threads* processor
        threads, on the processor when the card's doesn't come up. *command*
        replaces the helper (the tests' stand-in, given the device as its
        last argument). *on_move* is called with this model once a dictation
        has been transcribed on the processor instead, and once the work is
        back on the card; it reads which from settled_on_processor, as a
        later move's call can overtake an earlier one.
        Raises when neither helper comes up."""
        self.device_index = device_index
        self.on_processor = False
        self._on_move = on_move
        # Where the last work that succeeded ran, or the helper that loaded:
        # what the menus should say. on_processor also changes mid-dictation.
        self.settled_on_processor = False
        self._threads = threads or physical_cores()
        self._command = command
        self._helper = None
        self._words = ()
        self._held = frozenset()    # the alphabets to hold back (parakeet_alphabets)
        self._retry = None          # the timer of the next try of the card
        self._retry_wait = CARD_RETRY_S
        self._lock = threading.Lock()
        self._launcher = engine_process.Launcher("parakeet-gpu")
        try:
            self._helper = self._start_helper(device_index)
        except HELPER_ERRORS as card_error:
            logger.warning(f"Parakeet can't start on the graphics chip: {card_error}")
            try:
                self._helper = self._start_helper(PROCESSOR)
            except HELPER_ERRORS as e:
                self._launcher.close()
                raise card_error from e
            self.on_processor = self.settled_on_processor = True
            self._schedule_card_retry()

    # --- the helper process ---------------------------------------------------

    def _helper_command(self, device):
        """The helper's command line for *device* and the engine and model on
        disk now. Worked out at every start: an engine update during the
        session (whisper_vulkan.update_in_background) puts a newer build in
        place, and the update after it removes the build the helper started
        from."""
        from tuxtalk.engines import whisper_vulkan as wv
        model = wv.model_path(PARAKEET_MODEL)
        if model is None:
            raise RuntimeError("Parakeet's model file for the Vulkan engine is gone")
        logger.info(f"Parakeet from {os.path.basename(model)}")
        command = [sys.executable, "-m", "tuxtalk.parakeet_gpu_worker", wv.engine_dir(),
                   model, str(device), str(self._threads)]
        return engine_process.parent_death_command(command)[0]     # its own environment

    def _start_helper(self, device):
        """A new helper on *device*, a graphics chip's number or PROCESSOR."""
        command = ([*self._command, str(device)] if self._command
                   else self._helper_command(device))
        logger.info(f"Parakeet helper for device {device}")
        return _Helper(self._launcher, command)

    def _stop(self):
        helper, self._helper = self._helper, None
        if helper is not None:
            helper.stop()

    # --- moving between the card and the processor ----------------------------

    def _schedule_card_retry(self):
        wait, self._retry_wait = self._retry_wait, min(2 * self._retry_wait, CARD_RETRY_MAX_S)
        self._retry = threading.Timer(wait, self._try_card)
        self._retry.daemon = True
        self._retry.start()
        logger.info(f"Parakeet tries the graphics card again in {wait:g} s")

    def _cancel_card_retry(self):
        """Drop the next try of the card; one already running is discarded
        when it ends (_try_card)."""
        if self._retry is not None:
            self._retry.cancel()
            self._retry = None

    def _try_card(self):
        """On the timer's thread: start the card's helper beside the
        processor's, which serves dictations meanwhile. Only one that came
        up, its warm-up on a long recording done, takes over."""
        this_try = threading.current_thread()
        try:
            helper = self._start_helper(self.device_index)
        except HELPER_ERRORS as e:
            logger.info(f"The graphics card still can't run Parakeet: {e}")
            with self._lock:
                if self._retry is this_try:
                    self._schedule_card_retry()
            return
        with self._lock:
            if self._retry is not this_try:     # closed, or the card is in use again
                helper.stop()
                return
            self._retry = None
            self._stop()
            self._helper = helper
            self.on_processor = False
            moved = self._settle()
        logger.info("Parakeet is back on the graphics card")
        self._tell(moved)

    def _settle(self) -> bool:
        """Note where the work runs now; whether that's a move."""
        moved = self.settled_on_processor != self.on_processor
        self.settled_on_processor = self.on_processor
        return moved

    def _tell(self, moved):
        """Call *on_move* after a move. Outside the lock, so the menus' update
        holds up no dictation."""
        if moved and self._on_move is not None:
            self._on_move(self)

    def _send_words(self):
        """Give the helper Your Words when they changed since it last had them.
        A helper that answers it can't take them costs only the steering. One
        that doesn't answer (a broken pipe, a timeout) is raised: it can't
        take the recording either, so that counts as a failed try."""
        if self._helper.sent_words == self._words:
            return
        reply = self._ask(encode_words(self._words), "your words")
        self._helper.sent_words = self._words
        if "error" in reply:
            logger.warning(f"Parakeet's helper can't take your words: {reply['error']}")
        elif reply.get("words") is None:
            logger.info("This Vulkan engine can't steer Parakeet toward your words; "
                        "only the spelling pass applies")
        else:
            logger.info(f"Your Words for Parakeet's helper: {reply['words']} spellings "
                        f"of {len(self._words)} words")

    def _send_held(self):
        """Tell the helper which alphabets to hold back when that changed since
        it last heard; failing the same way as _send_words. An engine from
        before build 3 can't, and the dictation goes ahead without."""
        if self._helper.sent_held == self._held:
            return
        reply = self._ask(encode_hold(self._held), "the alphabets to hold back")
        self._helper.sent_held = self._held
        if "error" in reply:
            logger.warning(f"Parakeet's helper can't hold alphabets back: "
                           f"{reply['error']}")
        elif reply.get("held") is None:
            logger.info("This Vulkan engine can't hold Parakeet to your languages' alphabets; "
                        "the next engine update can")
        elif self._held:
            logger.info(f"Parakeet's helper held from "
                        f"{' and '.join(sorted(self._held)).lower()} letters "
                        f"({reply['held']} pieces)")

    def _ask(self, request, what):
        """Send the helper a setting and return its reply; a helper that
        doesn't answer is logged and raised."""
        try:
            self._helper.write(request, 30)
            return self._helper.read_reply(30)
        except Exception as e:
            logger.warning(f"Couldn't give Parakeet's helper {what}: {e}")
            raise

    def _recognize_in_helper(self, audio):
        """Send one recording to the helper (restarting it if it died), in
        pieces when it's longer than MAX_PIECE_S, and return its text."""
        if self._helper is None or not self._helper.alive():
            logger.warning("Parakeet helper had stopped; starting it again")
            self._stop()
            self._helper = self._start_helper(PROCESSOR if self.on_processor
                                              else self.device_index)
        self._send_words()
        self._send_held()
        pieces = cut_points(audio, SAMPLE_RATE, MIN_PIECE_S, MAX_PIECE_S)
        texts = (self._recognize_piece(audio[start:end]) for start, end in pieces)
        return " ".join(text for text in texts if text)

    def _recognize_piece(self, audio):
        """The helper's text for *audio*, one request."""
        if len(audio) < MIN_SAMPLES:        # a long recording's last few words
            audio = np.pad(audio, (0, MIN_SAMPLES - len(audio)))
        timeout = REPLY_TIMEOUT + REPLY_PER_AUDIO_S * len(audio) / SAMPLE_RATE
        self._helper.write(encode_request(audio), timeout)
        reply = self._helper.read_reply(timeout)
        if "error" in reply:
            raise RuntimeError(reply["error"])
        return reply.get("text", "").strip()

    # --- what the dictation service calls ------------------------------------

    def recognize(self, audio_f32) -> str:
        """Transcribe 16 kHz mono float32 audio and return the text."""
        audio = np.ascontiguousarray(audio_f32, dtype="<f4")
        if len(audio) < MIN_SAMPLES:
            audio = np.pad(audio, (0, MIN_SAMPLES - len(audio)))
        with self._lock:
            text = None if self.on_processor else self._recognize_on_card(audio)
            if text is None:
                text = self._recognize_on_processor(audio)
            moved = self._settle()
        self._tell(moved)
        return text

    def _recognize_on_card(self, audio):
        """The card's text for *audio*, or None when its helper failed twice:
        the card is full, or something is wrong with it or its driver."""
        for attempt in (1, 2):
            try:
                text = self._recognize_in_helper(audio)
            except Exception as e:
                logger.warning(f"Parakeet on the graphics chip failed (try {attempt}): {e}")
                self._stop()
            else:
                self._retry_wait = CARD_RETRY_S
                return text
        return None

    def _recognize_on_processor(self, audio):
        """The processor's text for *audio*, moving there first if the card
        has just failed. When this fails too, the next dictation starts with
        the card again, which may well be free by then."""
        moving, self.on_processor = not self.on_processor, True
        if moving:
            logger.warning("Parakeet moves to the processor")
            # Before transcribing: an error not caught here mustn't leave
            # the work on the processor with no try of the card to come.
            self._schedule_card_retry()
        try:
            text = self._recognize_in_helper(audio)
        except HELPER_ERRORS as e:
            logger.warning(f"Parakeet on the processor failed: {e}")
            self._stop()
            self._cancel_card_retry()
            self.on_processor = False
            # The notice is all the user sees, so it says what brings
            # dictation back: a new service starts afresh.
            raise RuntimeError(tr("Parakeet stopped working on the graphics card. "
                                  "Choose Restart Service in the TuxTalk menu.")) from e
        return text

    def set_words(self, words) -> None:
        """Your Words: sent to the helper before the next recording (a
        Vulkan engine with TuxTalk's patch steers Parakeet with them)."""
        self._words = tuple(words or ())

    def set_languages(self, languages) -> None:
        """Hold Parakeet to the alphabets of *languages*: sent to the helper
        before the next recording."""
        from tuxtalk.engines.parakeet_alphabets import held_back
        self._held = held_back(tuple(languages or ()))

    def close(self):
        """Stop the helper for good, and the tries of the card."""
        with self._lock:
            self._cancel_card_retry()
            self._stop()
        self._launcher.close()
