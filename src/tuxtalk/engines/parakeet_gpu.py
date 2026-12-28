"""
Parakeet on the graphics chip, through the Vulkan engine.

Used when the device is "Vulkan (any GPU)" and the model is Parakeet. On an
RTX 4070 Super it transcribed 66 s of speech in 0.17 s, against 2.15 s for the
processor engine (engines/parakeet_engine.py), with no loss of accuracy.

whisper.cpp has no Parakeet server, so the model runs in a helper process of
TuxTalk's own (parakeet_gpu_worker.py) that the dictation service starts and
talks to over pipes. Like the other engines (engine_process.py) it dies with
the service.

If the helper fails twice in a row, transcription moves to the processor
engine for the rest of the session, when Parakeet's processor copy is
downloaded too. A Vulkan setup downloads only the graphics card's, so
without it that dictation fails, its notice names Restart Service (which
brings the helper back with a new service), and the next dictation tries
the graphics chip again.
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
from tuxtalk.engines.parakeet_engine import keep_to, load_parakeet_model, steer
from tuxtalk.engines.parakeet_name import PARAKEET_MODEL
from tuxtalk.parakeet_gpu_worker import WARM_UP_SECONDS, encode_hold, encode_request, encode_words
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


class ParakeetGpuModel:
    """Parakeet running on graphics chip *device_index* in a helper process.

    Offers recognize(), like the processor's ParakeetModel, so the dictation
    code treats the two the same."""

    def __init__(self, device_index, threads=None, command=None, on_fallback=None):
        """Start the graphics card's Parakeet helper on *device_index* with
        *threads* processor threads, or *command* instead (the tests'
        stand-in). *on_fallback* is called once if the work moves to the
        processor for good. Raises when the helper doesn't come up."""
        self.device_index = device_index
        self._on_fallback = on_fallback
        self._threads = threads or physical_cores()
        self._command = command
        self._proc = None
        self._output = None         # the helper's messages while it starts (OutputTail)
        self._unread = b""          # the helper's output past the last full line
        self._cpu = None
        self._words = ()
        self._languages = ()
        self._held = frozenset()    # the alphabets to hold back (parakeet_alphabets)
        self._sent_words = ()       # the list the running helper has (a new one has none)
        self._sent_held = frozenset()
        self._lock = threading.Lock()
        self._launcher = engine_process.Launcher("parakeet-gpu")
        self._start()

    # --- the helper process ---------------------------------------------------

    def _helper_command(self):
        """The helper's command line for the engine and model on disk now.
        Worked out at every start: an engine update during the session
        (whisper_vulkan.update_in_background) puts a newer build in place,
        and the update after it removes the build the helper started from."""
        from tuxtalk.engines import whisper_vulkan as wv
        model = wv.model_path(PARAKEET_MODEL)
        logger.info(f"Parakeet on the graphics card from {os.path.basename(model)}")
        command = [sys.executable, "-m", "tuxtalk.parakeet_gpu_worker", wv.engine_dir(),
                   model, str(self.device_index), str(self._threads)]
        return engine_process.parent_death_command(command)[0]     # its own environment

    def _start(self):
        """Start the helper (again) and wait for it to say it's ready. Raises
        RuntimeError with the helper's reason when it doesn't, with the
        helper stopped."""
        self._stop()
        self._proc = self._launcher.popen(self._command or self._helper_command(),
                                          stdin=subprocess.PIPE,
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        # Kept to explain a helper that dies while starting, and dropped once
        # it's ready: after a dictation they could hold its words.
        self._output = engine_process.OutputTail(self._proc.stderr)
        # The pipes are used through their descriptors, never the buffered
        # files, so a reply that stops halfway or a helper that stops reading
        # ends at the deadline instead of blocking the dictation worker.
        os.set_blocking(self._proc.stdin.fileno(), False)
        self._unread = b""
        logger.info(f"Parakeet graphics helper starting (pid {self._proc.pid}, "
                    f"device {self.device_index})")
        try:
            reply = self._read_reply(START_TIMEOUT)
        except BaseException:
            # A helper that never answered would otherwise keep running
            # (and holding graphics memory) for the rest of the session.
            self._stop()
            raise
        if not reply.get("ready"):
            # The reply says only that loading failed; the engine's last lines
            # say why (out of graphics memory, a lost device), and nothing
            # dictated has reached this helper yet.
            why = reply.get("error") or "the helper did not start"
            said = self._engine_messages()
            self._stop()
            raise RuntimeError(f"{why} ({said})" if said else why)
        self._sent_words = ()
        self._sent_held = frozenset()
        self._output = None
        logger.info("Parakeet graphics helper ready")

    def _engine_messages(self):
        """The last lines the engine printed while starting, to explain why
        it didn't; nothing once it's ready."""
        return self._output.text() if self._output is not None else ""

    def _read_reply(self, timeout):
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

    def _write(self, data, timeout):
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

    def _stop(self):
        proc, self._proc = self._proc, None
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait()
        self._output = None

    def _send_words(self):
        """Give the helper Your Words when they changed since it last had them.
        A helper that answers it can't take them costs only the steering. One
        that doesn't answer (a broken pipe, a timeout) is raised: it can't
        take the recording either, so that counts as a failed try."""
        if self._sent_words == self._words:
            return
        reply = self._ask(encode_words(self._words), "your words")
        self._sent_words = self._words
        if "error" in reply:
            logger.warning(f"Parakeet on the graphics chip can't take your words: {reply['error']}")
        elif reply.get("words") is None:
            logger.info("This Vulkan engine can't steer Parakeet toward your words; "
                        "only the spelling pass applies")
        else:
            logger.info(f"Your Words for Parakeet on the graphics chip: {reply['words']} spellings "
                        f"of {len(self._words)} words")

    def _send_held(self):
        """Tell the helper which alphabets to hold back when that changed since
        it last heard; failing the same way as _send_words. An engine from
        before build 3 can't, and the dictation goes ahead without."""
        if self._sent_held == self._held:
            return
        reply = self._ask(encode_hold(self._held), "the alphabets to hold back")
        self._sent_held = self._held
        if "error" in reply:
            logger.warning(f"Parakeet on the graphics chip can't hold alphabets back: "
                           f"{reply['error']}")
        elif reply.get("held") is None:
            logger.info("This Vulkan engine can't hold Parakeet to your languages' alphabets; "
                        "the next engine update can")
        elif self._held:
            logger.info(f"Parakeet on the graphics chip held from "
                        f"{' and '.join(sorted(self._held)).lower()} letters "
                        f"({reply['held']} pieces)")

    def _ask(self, request, what):
        """Send the helper a setting and return its reply; a helper that
        doesn't answer is logged and raised."""
        try:
            self._write(request, 30)
            return self._read_reply(30)
        except Exception as e:
            logger.warning(f"Couldn't give Parakeet on the graphics chip {what}: {e}")
            raise

    def _recognize_on_gpu(self, audio):
        """Send one recording to the helper (restarting it if it died), in
        pieces when it's longer than MAX_PIECE_S, and return its text."""
        if self._proc is None or self._proc.poll() is not None:
            logger.warning("Parakeet graphics helper had stopped; starting it again")
            self._start()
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
        self._write(encode_request(audio), timeout)
        reply = self._read_reply(timeout)
        if "error" in reply:
            raise RuntimeError(reply["error"])
        return reply.get("text", "").strip()

    # --- what the dictation service calls ------------------------------------

    def recognize(self, audio_f32) -> str:
        """Transcribe 16 kHz mono float32 audio and return the text."""
        audio = np.ascontiguousarray(audio_f32, dtype="<f4")
        if len(audio) < MIN_SAMPLES:
            audio = np.pad(audio, (0, MIN_SAMPLES - len(audio)))
        fell_back = False
        try:
            with self._lock:
                if self._cpu is not None:
                    return self._cpu.recognize(audio)
                for attempt in (1, 2):
                    try:
                        return self._recognize_on_gpu(audio)
                    except Exception as e:
                        logger.warning(f"Parakeet on the graphics chip failed (try {attempt}): {e}")
                        self._stop()
                # Twice in a row: something is wrong with the chip or its
                # driver. Use the processor for the rest of this session.
                try:
                    self._cpu = load_parakeet_model()
                except Exception as e:
                    logger.warning(f"No processor copy of Parakeet to fall back to ({e}); "
                                   "the next dictation tries the graphics card again")
                    # The notice is all the user sees, so it says what brings
                    # dictation back: a new service starts the helper afresh.
                    raise RuntimeError(tr("Parakeet stopped working on the graphics card. "
                                          "Choose Restart Service in the TuxTalk menu.")) from e
                fell_back = True
                logger.warning("Parakeet moved to the processor for the rest of this session")
                steer(self._cpu, self._words)
                keep_to(self._cpu, self._languages)
                return self._cpu.recognize(audio)
        finally:
            # Outside the lock, once this dictation's text is in hand, so the
            # menus' update holds up neither it nor the next; and even when
            # the processor's first read fails, as every later one goes there.
            if fell_back and self._on_fallback is not None:
                self._on_fallback()

    @property
    def held_back_text(self) -> str:
        """What the processor's copy held back from the last dictation, once
        this has fallen back to it (ParakeetModel.recognize); the helper on
        the graphics chip doesn't say."""
        return getattr(self._cpu, "held_back_text", "")

    def set_words(self, words) -> None:
        """Your Words: sent to the helper before the next recording (a
        Vulkan engine with TuxTalk's patch steers Parakeet with them), and
        handed to the processor engine if this has fallen back to it."""
        self._words = tuple(words or ())
        if self._cpu is not None:
            steer(self._cpu, self._words)

    def set_languages(self, languages) -> None:
        """Hold Parakeet to the alphabets of *languages*: sent to the helper
        before the next recording, and handed to the processor engine if this
        has fallen back to it."""
        from tuxtalk.engines.parakeet_alphabets import held_back
        self._languages = tuple(languages or ())
        self._held = held_back(self._languages)
        if self._cpu is not None:
            keep_to(self._cpu, self._languages)

    def close(self):
        """Stop the helper for good."""
        with self._lock:
            self._stop()
        self._launcher.close()
