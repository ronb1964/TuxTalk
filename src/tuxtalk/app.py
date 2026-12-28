"""The dictation service's shell: one process that loads the speech model,
reads the hotkeys (hotkeys/hotkeys.py) and runs each dictation through the pipeline
(service/pipeline.py). Here are its single-instance lock and signals, the
command-line toggle when no tray runs, and main(); the tick both input
backends run each pass is service/tick.py's."""
import os

# Before any engine loads: makes TuxTalk's CUDA download findable.
from tuxtalk.engines.cuda_preload import preload_cuda_libraries
preload_cuda_libraries()

import functools
import signal
import sys
import threading

from tuxtalk.download_utils import DownloadError, fetch_file, with_retries
from tuxtalk.indicator import ai_working
from tuxtalk.indicator import styles as indicator_styles
from tuxtalk.pointer import desktop_zoom
from tuxtalk.service import engine, gtk_loop, recording, signals as service_signals, tray_link
from tuxtalk import custom_words, single_instance
from tuxtalk.ui import style as ui_style
from tuxtalk.desktop import identity as desktop_identity
from tuxtalk.output import keyboard_output, virtual_keyboard
from tuxtalk.audio import voice_detector
from tuxtalk.sound import microphones
from tuxtalk.wake import listener as wake_listener
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.config import load_config, load_custom_commands
from tuxtalk.logger import setup_logger
from tuxtalk.indicator.recording_indicator import settings_in
from tuxtalk.service_launcher import QUIT_LIMIT_S, QUIT_WAIT_S
from tuxtalk.indicator.shell_indicator import create_recording_indicator

logger = setup_logger(__name__)


# The single-instance lock's file, open while the service runs.
_lockfile_handle = None
# How long a new service waits for the old one's lock: its quit.
LOCK_WAIT_S = QUIT_WAIT_S

# The service's own D-Bus service when no tray runs (_start_dbus_stand_in),
# held here for the life of the process.
dbus_service = None


def _acquire_single_instance():
    """Take the service's single-instance lock (single_instance.py), or exit
    if another service holds it. One started while the old service still
    types what it holds (Preferences with no tray, Dictation turned on again
    at once) waits for the lock as long as that may take."""
    global _lockfile_handle
    try:
        lockfile = single_instance.open_lock("talktype.lock")
        claimed = single_instance.claim(lockfile, wait_s=LOCK_WAIT_S)
    except OSError as e:        # no runtime folder, or it's full: not "already running"
        logger.warning(f"Could not take the single-instance lock: {e}")
        return
    if not claimed:
        logger.info("Another TuxTalk instance is already running. Exiting.")
        print("Another TuxTalk instance is already running. Exiting.", file=sys.stderr)
        sys.exit(0)
    _lockfile_handle = lockfile     # closing it, even by garbage collection, lets go


def _handle_sigusr1(signum, frame):
    """SIGUSR1 = toggle recording. Sent by the tray process via os.kill().
    Only counted here; the service tick turns it into a start or a stop. An
    Event set in a handler could wait forever on a lock the interrupted
    code holds (Event.clear on the same thread)."""
    service_signals.toggles_asked += 1


def _handle_sigusr2(signum, frame):
    """SIGUSR2 = pause the wake word or resume it: the tray's menu item.
    Counted like SIGUSR1; the service tick toggles it."""
    wake_listener.listener.mutes_asked += 1


def _handle_sigterm(signum, frame):
    """SIGTERM (Quit, Restart Service, an update): the input loop's next
    pass (service/tick.py's _quit) finishes what's being typed, then the process
    exits. Before the loop runs (waiting for the lock, the model loading)
    there's nothing to finish.

    The alarm is the quit's deadline: SIGALRM keeps its default action
    (_install_signal_handlers), so the kernel ends the process QUIT_LIMIT_S
    after this runs, whatever any thread is doing then (a hung exit hook,
    native code holding the GIL); a thread of our own couldn't promise that.
    Python runs this only between bytecodes of the main thread, so native
    code there delays the deadline's start too: whoever stops the service
    escalates as well (service_launcher.end_dictation_service). A second
    SIGTERM leaves the deadline alone. A plain flag, not an Event: Event.set
    takes a lock the interrupted code may hold."""
    if service_signals.quit_asked:
        return
    service_signals.quit_asked = True
    signal.alarm(QUIT_LIMIT_S)
    if not _service_ready:
        raise SystemExit(0)


def _install_signal_handlers():
    """Handle SIGUSR1, SIGUSR2 and SIGTERM from the very start: unhandled,
    they end the process, and the tray and Preferences can send them while
    the model is still loading. Ctrl+C and a terminal hanging up
    (SIGINT, SIGHUP: the tray's terminal reaches its service too) quit as
    SIGTERM does, typing what's held. SIGALRM gets its default action and
    is unblocked, whatever this process inherited: it is the quit's deadline."""
    signal.signal(signal.SIGUSR1, _handle_sigusr1)
    signal.signal(signal.SIGUSR2, _handle_sigusr2)
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, _handle_sigterm)
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGALRM})


# tuxtalk --toggle/--start/--stop (tray/control.py). The tray normally answers
# them; these serve a service running without a tray, which then owns the
# D-Bus name itself.
_service_ready = False
_ready_lock = threading.Lock()
_waiting_start = None       # control.WaitingStart, made on first use


def _control_in_service(action):
    """A command-line action for a service with no tray; returns its status."""
    from tuxtalk.tray import control
    global _waiting_start
    with _ready_lock:
        if not _service_ready:
            if _waiting_start is None:
                _waiting_start = control.WaitingStart()
            return _waiting_start.apply(action)
    send, status = control.act_now(action, rs.state.is_recording)
    if send:
        if rs.state.is_recording:
            service_signals.stop_requested.set()
        else:
            service_signals.start_requested.set()
    return status


def _mark_service_ready():
    """From here a toggle is acted on: start a recording the command line
    asked for meanwhile, and tell the tray (NotifyServiceReady)."""
    global _service_ready
    with _ready_lock:
        _service_ready = True
        start = _waiting_start is not None and _waiting_start.take()
    if start:
        logger.info("Starting the recording the command line asked for")
        service_signals.start_requested.set()
    from tuxtalk.service_launcher import write_ready_pid
    write_ready_pid(os.getpid())
    tray_link.call("NotifyServiceReady", os.getpid(), signature="u",
                   what="tell the tray the service is ready")


def _dbus_main_loop_first():
    """Give dbus-python's shared session connection GLib's main loop, before
    anything can make it: one made without a main loop can't export the
    stand-in D-Bus service, and with no tray the GNOME extension and the
    KWin script got no answer (an early notification made it, when
    notifications still went over dbus-python). Blocking calls from other
    threads go on dbus_calls' connection instead."""
    try:
        import dbus.mainloop.glib
    except ImportError:
        return      # no dbus-python: the stand-in says so when it's made
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)


def main():
    """The dictation service: load the settings, start GTK (the stand-in
    D-Bus service and the recording indicator) and the speech model, then
    run the input loop for the life of the process."""
    _dbus_main_loop_first()     # before anything can make the shared bus
    cfg = _load_settings()
    input_device_idx = microphones.pick_input_device(cfg.mic)
    gtk_ok = _start_gtk(cfg)
    _load_model(cfg, gtk_ok)
    # The AI engine (if on) loads in the background, sized to the graphics
    # memory the speech model left (live_settings.start_ai). The indicator
    # shows it working on a request that takes a while.
    live.on_ai_busy = ai_working.AIWorking(lambda: recording.indicator).busy
    live.start_ai()
    # The voice detector hears every recording (audio/silence.py), and Type at
    # pause and hands-free judge it as it arrives: loaded now, the first
    # recording doesn't wait for it.
    if os.path.isfile(voice_detector.MODEL):
        voice_detector.load()
    else:
        threading.Thread(target=_download_voice_detector, name="voice-detector-download",
                         daemon=True).start()
    # A toggle sent while the model was loading would otherwise start a
    # recording seconds later, out of the blue, when the input loop starts.
    # One asked for on the command line waits in the tray instead (tray/control.py).
    service_signals.start_requested.clear()
    service_signals.stop_requested.clear()
    service_signals.started_from_toggle_key.clear()
    service_signals.toggles_asked = 0
    _mark_service_ready()

    # Run the input backend chosen by FLATPAK_ID: evdev everywhere
    # (EvdevInputBackend -> hotkeys.run), portals inside a Flatpak.
    from tuxtalk.hotkeys.input_backends import get_input_backend
    get_input_backend(cfg=cfg, input_device_idx=input_device_idx).start()


def _load_settings():
    """Take the single-instance lock and the signals, then load the settings
    and everything they switch on: the virtual keyboard, the live options,
    custom commands and Your Words. Returns the settings."""
    desktop_identity.apply()        # TuxTalk's icon on its windows, not KDE's generic one
    ui_style.prepare_windows()   # emoji that show, buttons clear of panels and docks
    # The signals first: a restart's tray signals this service by its PID
    # (a toggle from the GNOME menu) while it still waits for the lock, and
    # an unhandled SIGUSR1 ends the process.
    _install_signal_handlers()
    _acquire_single_instance()

    cfg = load_config()
    _log_what_runs(cfg)
    engine.guard_large_v3_without_cuda(cfg)

    keyboard_output.key_delay_ms = cfg.key_delay
    # Made now, so the desktop has taken it on long before the first
    # dictation is typed. The Flatpak types through the portal instead.
    if not os.environ.get("FLATPAK_ID"):
        virtual_keyboard.start()
    # A service that stopped while the mouse grid had the desktop zoomed in.
    desktop_zoom.restore_left_over()

    # A service that stopped mid-dictation may have left other apps quiet.
    try:
        from tuxtalk.sound.audio_duck import restore_left_over
        restore_left_over()
    except Exception as e:
        logger.info(f"Could not check for sounds left turned down: {e}")
    # The live options. The AI engine waits for the speech model (main).
    live.apply(cfg, start_ai=False)

    live.commands = load_custom_commands()
    if live.commands:
        logger.info(f"Loaded {len(live.commands)} custom voice command(s)")
    live.words = custom_words.load()
    if live.words:
        logger.info(f"Loaded your words ({len(live.words)})")
    return cfg


def _log_what_runs(cfg) -> None:
    """The version, how it's installed and the hands-free setting, at the top
    of each start in the log: a log sent with a bug report then says what it
    came from."""
    from tuxtalk import __version__
    from tuxtalk.install.installation import get_install_type
    hands_free = (f"stops after {cfg.auto_stop_seconds:g} s of quiet" if cfg.auto_stop_silence
                  else "off")
    logger.info(f"TuxTalk {__version__} ({get_install_type()}) starting; "
                f"hands-free (double-tap): {hands_free}")


def _start_gtk(cfg) -> bool:
    """Start GTK's main loop and make what needs it, the stand-in D-Bus
    service and the recording indicator, on its thread; whether GTK could be
    set up at all."""
    global dbus_service
    dbus_service = None
    recording.indicator = None
    try:
        import gi
        gi.require_version('Gtk', '3.0')
        from gi.repository import Gtk  # noqa: F401  (fails here when GTK can't load)
    except Exception as e:
        logger.error(f"GTK initialization failed: {e}", exc_info=True)
        return False
    try:
        gtk_loop.start()
    except RuntimeError as e:
        logger.error(f"GTK's main loop wouldn't run: {e}")
        return False
    gtk_loop.call(_make_gtk_parts, cfg)
    return True


def _make_gtk_parts(cfg) -> None:
    """On GTK's thread: the stand-in D-Bus service, the indicator if it's on,
    and the live text window."""
    global dbus_service
    dbus_service = _start_dbus_stand_in(cfg)
    if cfg.recording_indicator:
        _make_indicator(cfg)
    # Made whether or not live text is on: it's a Labs setting that applies
    # without a restart, and the window costs nothing until it's shown.
    from tuxtalk.service import live_text, live_text_window
    live_text.window = live_text_window.make(lambda: recording.indicator)


def _start_dbus_stand_in(cfg):
    """The service's own D-Bus service, for the GNOME extension when no tray
    runs; None in the normal case, where the tray owns the name."""
    try:
        from tuxtalk.tray.dbus_service import TuxTalkDBusService
        from tuxtalk.service.dbus import AppInstance

        app_instance = AppInstance(cfg, service_signals.start_requested,
                                   service_signals.stop_requested, _control_in_service)
        # A stand-in only: the tray owns the bus name (see
        # TuxTalkDBusService). This succeeds only with no tray running.
        service = TuxTalkDBusService(app_instance, primary=False)

        # Emit initial state so extension syncs properly
        service.emit_service_state(True)
        service.emit_model_changed(cfg.model)

        logger.info("D-Bus service started successfully (no tray running)")
        return service
    except ImportError as e:
        # No dbus-python, which _dbus_main_loop_first let go.
        logger.error(f"D-Bus service initialization failed: {e}")
        return None
    except Exception as e:
        from dbus.exceptions import NameExistsException     # dbus_service has loaded it
        if isinstance(e, NameExistsException):
            # The normal case: the tray already owns the name.
            logger.info("The tray owns the D-Bus name; the service doesn't register its own")
        else:
            logger.error(f"D-Bus service initialization failed: {e}", exc_info=True)
        return None


def _make_indicator(cfg) -> None:
    """The recording indicator, with its spectrum for the bars style."""
    try:
        recording.indicator = create_recording_indicator(**settings_in(cfg))
        # Spectrum processor for the bars style; recording.feed_indicator uses it.
        from tuxtalk.audio.indicator_dsp import SpectrumProcessor
        recording.spectrum_processor = SpectrumProcessor(bins=indicator_styles.BARS)
        logger.info(f"Recording indicator initialized at position: {cfg.indicator_position}, "
                    f"size: {cfg.indicator_size}")
    except Exception as e:
        logger.error(f"Recording indicator initialization failed: {e}", exc_info=True)


def _download_voice_detector() -> None:
    """Download the voice detector where the packages carry it, then load it:
    an install from source and the dev version don't have it, as it isn't
    kept in git. Until it's in, recordings go on without it, as when it
    fails to load."""
    try:
        with_retries(functools.partial(
            fetch_file, voice_detector.MODEL_URL, voice_detector.MODEL, timeout=60,
            expected_sha256=voice_detector.MODEL_SHA256), "the voice detector")
    except DownloadError as e:
        logger.error(f"The voice detector couldn't be downloaded ({e}), so Type at pause "
                     "doesn't type at pauses, hands-free doesn't stop by itself, and no "
                     "recording is dropped as silent; the service tries again when it starts")
        return
    logger.info("Voice detector downloaded")
    voice_detector.load()


def _load_model(cfg, gtk_ok: bool) -> None:
    """Load the speech model. One still to be downloaded is downloaded on
    GTK's thread, which its windows need; one already downloaded (the
    normal case) loads here, while GTK's loop answers D-Bus meanwhile."""
    from tuxtalk.engines.model_helper import is_model_cached_fast
    if gtk_ok and not is_model_cached_fast(cfg.model):
        engine.model = gtk_loop.call(engine.build_or_exit, cfg)
    else:
        engine.model = engine.build_or_exit(cfg)
    engine.built_from = cfg
    logger.info(f"Configuration: model={cfg.model}, device={cfg.device}, "
                f"language={cfg.language or 'auto'}, auto_space={cfg.auto_space}, "
                f"auto_period={cfg.auto_period}")
    engine.notify_tray()


def _run_service_entry():
    """Entry for `python -m tuxtalk.app` (the dictation service).

    `-m` runs this file as the module "__main__", and anything importing
    "tuxtalk.app" (the tests do) gets a DIFFERENT module object with its own
    globals. Running the package module's main() keeps one copy of what
    main() sets: the ready flag, the lock and the stand-in D-Bus service.
    """
    from tuxtalk.app import main
    main()


if __name__ == "__main__":
    _run_service_entry()
