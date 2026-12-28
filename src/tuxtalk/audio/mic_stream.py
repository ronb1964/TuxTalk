"""Opening a microphone at a rate it records at, and starting and closing
its stream without hanging on a microphone or audio system that stopped
answering, or quitting while one is stuck. Shared by the dictation service,
Preferences' microphone tests and the beeps.
"""
import atexit
import threading

import sounddevice as sd

from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

# How long stopping a stream may take before the caller carries on without
# it. A stream that vanished from PipeWire mid-recording (the microphone
# muted) made PortAudio's stop() wait forever: in the service the indicator
# stayed up and no hotkey worked again until it was restarted.
STOP_TIMEOUT_S = 2.0
# How long starting a stream may take. A USB microphone that stopped sending
# audio kept PortAudio's start() waiting ten minutes for its first block, with
# every hotkey queued behind it.
START_TIMEOUT_S = 3.0
# How long a stream being closed as TuxTalk quits may take to close.
EXIT_WAIT_S = 0.5
# Streams being stopped and closed, with those whose stop() or start() never
# returned, which stay: nothing closes them again from another thread (a few
# kilobytes each). _closed is notified as each one is closed.
_closing = set()
_closed = threading.Condition()
# Of those, the ones given up on, a start or a stop that outlasted its time
# limit: they may still hold the audio system up, and opening another stream
# would wait on them, maybe for ever. Each leaves once it's closed.
_stuck = set()
# PortAudio's error for stopping a stream that was opened and never started
# (its start failed): there was nothing to stop.
_NEVER_STARTED = sd._lib.paStreamIsStopped
# PortAudio's error for a device another program has open: a sound card's
# input opened directly (ALSA hw:) takes one program at a time.
_DEVICE_UNAVAILABLE = sd._lib.paDeviceUnavailable


def in_use(error) -> bool:
    """Whether *error*, from opening or checking a stream, says another
    program has the device."""
    return isinstance(error, sd.PortAudioError) and error.args[1:2] == (_DEVICE_UNAVAILABLE,)


def input_samplerate(device, preferred):
    """*preferred* where input *device* records mono at it, else the
    device's own rate: some ALSA hw: devices take only theirs (often
    48000 Hz), and the recording is resampled afterwards. Where neither
    checks out, *preferred*, so that opening the stream says what's wrong.
    A device another program has raises at once (in_use): PortAudio waits a
    second for a busy device at every check, and at the stream's opening."""
    try:
        sd.check_input_settings(device=device, samplerate=preferred, channels=1)
        return preferred
    except sd.PortAudioError as e:
        if in_use(e):
            raise
    try:
        own = int(sd.query_devices(device)["default_samplerate"])
        sd.check_input_settings(device=device, samplerate=own, channels=1)
    except Exception as e:
        if in_use(e):           # taken since the first check
            raise
        logger.info(f"Microphone {device} takes neither {preferred} Hz nor its own rate: {e}")
        return preferred
    logger.info(f"Microphone {device} doesn't take {preferred} Hz; recording at {own} Hz")
    return own


class NotAnswering(Exception):
    """No stream can be had from the microphone now: its stream didn't start
    within START_TIMEOUT_S, or (StillStuck) an earlier one is stuck."""


class StillStuck(NotAnswering):
    """A stream given up on earlier still hasn't closed (stuck()), so no
    other may be opened: only a new process frees PortAudio."""


def start(stream):
    """Start *stream* on a thread of its own, for at most START_TIMEOUT_S.

    Raises what start() raised, or NotAnswering once the time is up. The
    stream is then left to its start, which may still hold the audio system
    up, so it counts as stuck(); should the start ever return, the stream is
    closed and stops counting."""
    errors = []
    outcome = {"done": False, "gave_up": False}

    def run():
        try:
            stream.start()
        except Exception as e:
            logger.info(f"The microphone stream didn't start: {e}")
            errors.append(e)
        with _closed:
            outcome["done"] = True
            late = outcome["gave_up"]
        if late:
            _stop_and_close(stream)

    starter = threading.Thread(target=run, daemon=True, name="tt-mic-start")
    starter.start()
    starter.join(START_TIMEOUT_S)
    with _closed:
        if not outcome["done"]:
            outcome["gave_up"] = True
            _closing.add(stream)
            _stuck.add(stream)
    if outcome["gave_up"]:
        logger.error(f"The microphone stream didn't start within {START_TIMEOUT_S:g}s "
                     "(the microphone sends no audio); giving up on it")
        raise NotAnswering(f"no audio within {START_TIMEOUT_S:g}s")
    if errors:
        raise errors[0]


def close(stream, wait=True):
    """Stop and close *stream* on a thread of its own; close() runs even
    when stop() fails (an unplugged microphone), so the device is free to
    be opened again.

    With *wait*, for at most STOP_TIMEOUT_S: False if it hadn't stopped by
    then, and it counts as stuck() until it closes. Without, it returns at
    once (a window's thread) with an Event set once the stream is closed or
    given up on, and a stream that never stops is logged all the same."""
    with _closed:
        _closing.add(stream)
    if not wait:
        over = threading.Event()

        def close_then_say_so():
            try:
                close(stream)
            finally:
                over.set()
        threading.Thread(target=close_then_say_so, daemon=True, name="tt-mic-close").start()
        return over
    closer = threading.Thread(target=_stop_and_close, args=(stream,), daemon=True,
                              name="tt-mic-stop")
    closer.start()
    closer.join(STOP_TIMEOUT_S)
    if closer.is_alive():
        with _closed:
            if stream in _closing:      # unless it closed since the join
                _stuck.add(stream)
        logger.error(f"The microphone stream didn't stop within {STOP_TIMEOUT_S:g}s "
                     "(the audio system stopped answering); carrying on without it")
        return False
    return True


def _stop_and_close(stream):
    """Stop and close *stream*, logging what fails: sounddevice ignores
    PortAudio's errors on these unless told not to."""
    try:
        stream.stop(ignore_errors=False)
    except Exception as e:
        if e.args[1:2] != (_NEVER_STARTED,):
            logger.warning(f"Could not stop the microphone stream: {e}")
    finally:
        try:
            stream.close(ignore_errors=False)
        except Exception as e:
            logger.warning(f"Could not close the microphone stream: {e}")
        with _closed:
            _closing.discard(stream)
            _stuck.discard(stream)
            _closed.notify_all()


def stuck():
    """Whether a stream given up on, its start or its stop, still hasn't
    closed, so opening another would hang until it does."""
    with _closed:
        return bool(_stuck)


def leave_portaudio_running():
    """Keep sounddevice's exit handler from ending PortAudio under a stream
    that is stuck as TuxTalk quits: ending it while another thread is still
    in that stream can hang, or crash. sounddevice is told PortAudio was
    never started, so its handler leaves it, and the system closes the
    stream with the process. For exit handlers registered after
    sounddevice's own, which run before it (atexit.unregister can't stop a
    handler once exit has begun)."""
    sd._initialized = 0


def _at_exit():
    """Let a microphone stream being closed as TuxTalk quits finish closing,
    briefly. One still in PortAudio by then is stuck in it, and left to the
    system (leave_portaudio_running)."""
    with _closed:
        if not _closed.wait_for(lambda: not _closing, EXIT_WAIT_S):
            leave_portaudio_running()


def _check_exit_handler(module):
    """Whether *module* (sounddevice) counts the times it started PortAudio
    in _initialized, which its exit handler ends PortAudio by and
    leave_portaudio_running sets. A sounddevice that doesn't is logged: a
    stream stuck as TuxTalk quits can then hold up quitting."""
    if isinstance(getattr(module, "_initialized", None), int):
        return True
    logger.warning("This sounddevice keeps no _initialized count: a sound or microphone stuck "
                   "as TuxTalk quits can hold up quitting")
    return False


_check_exit_handler(sd)
atexit.register(_at_exit)
