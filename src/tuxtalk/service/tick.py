"""The dictation service's tick, which both input backends run each pass:
the hotkey loop (hotkeys.run) and the Flatpak's portal loop
(input_backends). It takes the start and stop requests the tray, D-Bus,
the portal or the wake word listener made, lets the speech model rest when
Power Saving is on, and picks up settings changed in Preferences without a
restart."""
import time

from tuxtalk.output import (
    clipboard,
    keyboard_output,
    x11_clipboard,
)
from tuxtalk.service import (
    dictating_mark,
    dictation_worker,
    engine,
    failed_dictations,
    live_text,
    pipeline,
    recording,
    signals as service_signals,
)
from tuxtalk import settings_schema
from tuxtalk.hotkeys import (
    hotkey_keys,
    keyboard_grab,
)
from tuxtalk.sound import microphones
from tuxtalk.pointer import (
    mouse_grid,
    virtual_pointer,
)
from tuxtalk.wake import (
    listener as wake_listener,
    words as wake_words,
)
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.config import load_config
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

# How often to check whether the config file changed on disk. Preferences
# doesn't restart the service for settings that can be applied live, so this
# poll is what makes them take effect. One stat() per second.
CONFIG_RECHECK_SECONDS = 1.0


def _reload_live_settings(cfg, indicator):
    """Refresh settings that can change without restarting the service.

    Updates *cfg* IN PLACE — the whole service holds a reference to that one
    object and reads most settings off it at the point of use, so refreshing
    its fields is what makes them live.

    Deliberately leaves model and device alone: those describe the speech model
    that is already loaded, and rewriting them would make the config disagree
    with reality. Changing them still restarts the service.

    Returns the hotkeys (hotkey_keys.Hotkeys) for the caller to rebind its loop
    locals, or None if the config could not be read — in which case the previous settings stay in
    force. A damaged config must never degrade a running dictation session.
    """
    try:
        fresh = load_config()
    except Exception as e:
        # Runs from the input loop; log once per change, and
        # never let anything escape into the loop.
        logger.warning(f"Could not reload settings, keeping current ones: {e}")
        return None

    try:
        for key in settings_schema.LIVE_APPLIED_KEYS:
            setattr(cfg, key, getattr(fresh, key))

        keyboard_output.key_delay_ms = cfg.key_delay

        live.apply(cfg)

        if indicator is not None:
            from tuxtalk.indicator.recording_indicator import settings_in
            indicator.apply_settings(**settings_in(cfg))

        return hotkey_keys.Hotkeys.from_settings(cfg)
    except Exception as e:
        logger.warning(f"Could not apply reloaded settings: {e}", exc_info=True)
        return None


class ServiceState:
    """Backend-agnostic per-service state (auto-timeout tracking), shared by the
    evdev loop (Backend A) and the portal loop (Backend B) via tick."""

    def __init__(self, cfg, input_device_idx=None):
        """Made once the model is ready and the input loop starts."""
        # Held, not copied: _reload_live_settings updates cfg IN PLACE, so
        # reading through it keeps the auto-timeout settings live.
        self._cfg = cfg
        self.last_activity = time.monotonic()
        # Never checked, so the first idle tick reloads immediately.
        self.last_config_check = 0.0
        # The mic is configured by name but recorded from by device number, so
        # the number has to be re-resolved whenever the name changes. Owning it
        # here keeps one copy, which a reload can update.
        self.input_device_idx = input_device_idx
        self._resolved_mic = getattr(cfg, "mic", "")
        # Counted from 0 when the service said it was ready (app.main): one
        # sent while the model loaded was dropped there, one sent since counts.
        self.toggles_seen = 0
        # The microphone the wake word listens on, following a switched
        # desktop default as each recording does (FOLLOW_DEFAULT_S).
        self.wake_device = input_device_idx
        self.wake_device_at = 0.0
        # When the tick last looked for a kept dictation (HEAR_KEPT_AFTER_S).
        self.kept_looked_at = 0.0
        self.mark = dictating_mark.DictatingMark()

    def refresh_input_device(self) -> None:
        """Re-resolve the mic if its configured name changed.

        Called after a live reload. Resolving enumerates audio devices, so this
        is gated on the name actually changing rather than run every tick. A
        failure keeps the device currently in use — a mic that cannot be
        resolved must not take down the one that works.
        """
        mic = getattr(self._cfg, "mic", "")
        if mic == self._resolved_mic:
            return
        try:
            self.input_device_idx = microphones.pick_input_device(mic)
            logger.info(f"Microphone changed to {mic!r} (device {self.input_device_idx})")
        except Exception as e:
            logger.warning(f"Could not resolve microphone {mic!r}, keeping current: {e}")
        # Either way, do not retry the same name every second.
        self._resolved_mic = mic
        self.wake_device_at = 0.0       # the wake word follows at once

    @property
    def timeout_enabled(self) -> bool:
        return getattr(self._cfg, "auto_timeout_enabled", False)

    @property
    def timeout_minutes(self):
        return getattr(self._cfg, "auto_timeout_minutes", 5)

    @property
    def timeout_seconds(self):
        return self.timeout_minutes * 60


def tick(cfg, svc: "ServiceState") -> "hotkey_keys.Hotkeys | None":
    """One iteration of backend-agnostic service work: consume the thread-safe
    start/stop commands (set by the evdev loop OR the portal signal handlers),
    enforce the auto-timeout, and pick up settings changed in Preferences. Safe
    from either backend — keyboard_grab.release_all() is a no-op when nothing is
    grabbed (the portal case).

    Returns the reloaded hotkeys when the config changed, so a caller that
    keeps loop locals (the evdev loop's hold_key and toggle_key) can rebind them; None
    otherwise. The return value matters because live.config_file_changed() is
    edge-triggered: it reports a given change exactly once, so the caller cannot
    simply ask again.

    The microphone comes off *svc*, not a parameter: it is re-resolved on a
    live reload, and a caller holding its own copy would keep the startup one."""
    if service_signals.quit_asked:
        _quit(cfg, svc)
    now = time.monotonic()
    _take_toggle(svc)
    _take_start_request(cfg, svc, now)
    _take_wake(cfg, svc, now)
    _take_stop_request(cfg, svc, now)
    _end_recording_a_command_cancelled()
    live_text.tick(now)
    _queue_kept_dictation(cfg, svc, now)
    svc.mark.show(rs.state.is_recording or not dictation_worker.idle())
    # Not mid-dictation, nor with one waiting to be typed; idle counts from key-up.
    # Nor while the wake word listens: its dictation would wait on the model.
    if (svc.timeout_enabled and not rs.state.is_recording and engine.model is not None
            and dictation_worker.idle()
            and wake_listener.state() != wake_listener.LISTENING
            and now - svc.last_activity > svc.timeout_seconds):
        engine.rest(svc.timeout_minutes)
    # Nor while a dictation is typed: a reload can stop the AI engine a
    # correction across a pause is using.
    if (not rs.state.is_recording and dictation_worker.idle()
            and now - svc.last_config_check >= CONFIG_RECHECK_SECONDS):
        return _reload_if_changed(cfg, svc, now)
    return None


def _take_toggle(svc: ServiceState) -> None:
    """A toggle (SIGUSR1) since the last pass: a start or a stop request.
    Several before one pass count as one, as letting the handler set the
    request itself did."""
    if service_signals.toggles_asked == svc.toggles_seen:
        return
    svc.toggles_seen = service_signals.toggles_asked
    if rs.state.is_recording:
        service_signals.stop_requested.set()
    else:
        service_signals.start_requested.set()


def _take_start_request(cfg, svc: ServiceState, now: float) -> None:
    """Start a recording if the tray, D-Bus or the portal asked for one."""
    if not service_signals.start_requested.is_set():
        return
    service_signals.start_requested.clear()
    # Only the Flatpak's toggle shortcut can double-tap; menus and the hold key can't.
    from_toggle = service_signals.started_from_toggle_key.is_set()
    service_signals.started_from_toggle_key.clear()
    if not rs.state.is_recording:
        recording.start_recording(cfg.beeps, cfg.notify, svc.input_device_idx,
                                  from_toggle=from_toggle)
        svc.last_activity = now


# How often the wake word asks the desktop for its default microphone: it
# runs wpctl, so not each pass.
FOLLOW_DEFAULT_S = 3.0


def _take_wake(cfg, svc: ServiceState, now: float) -> None:
    """Hand the wake word listener its settings, and start a hands-free
    dictation if it heard the wake phrase. One heard as a recording began
    some other way is dropped: the user is dictating already."""
    if not ((getattr(cfg, "wake_words", False) and wake_words.offered())
            or wake_listener.listener.settings.on):
        return          # off, and the listener knows it
    if wake_listener.listener.settings.on and now - svc.wake_device_at >= FOLLOW_DEFAULT_S:
        svc.wake_device_at = now
        svc.wake_device = microphones.follow_system_default(svc.input_device_idx)
    if not wake_listener.tick(cfg, svc.wake_device) or rs.state.is_recording:
        return
    rec = recording.start_recording(cfg.beeps, cfg.notify, svc.input_device_idx)
    if rec is not None:
        recording.stop_when_quiet(rec, cfg.auto_stop_seconds)
    svc.last_activity = now


# How long after the last dictation a dictation the engine failed on is heard
# again, and how often the tick looks for one. Hearing it can't be stopped,
# and a dictation started meanwhile waits for all of it: a minute's recording
# on the processor, or two tries where the graphics helper hangs (60 s and
# more each), so it waits until a pause in dictating is likely a real one.
HEAR_KEPT_AFTER_S = 60.0


def _queue_kept_dictation(cfg, svc: ServiceState, now: float) -> None:
    """Give the dictation worker a dictation the engine failed on, to hear
    again (failed_dictations), one at a time, when nothing else needs the
    engine: HEAR_KEPT_AFTER_S since the last dictation, nothing recording or
    waiting to be typed, the model loaded (not resting) and working since a
    try last failed, and the AI not starting: it sizes itself to the
    graphics card's free memory then (ai_server)."""
    if (now - max(svc.last_activity, svc.kept_looked_at) < HEAR_KEPT_AFTER_S
            or rs.state.is_recording or engine.model is None
            or (live.ai_engine is not None and live.ai_engine.starting())
            or not failed_dictations.ready_to_retry.is_set()):
        return
    svc.kept_looked_at = now
    if failed_dictations.waiting():
        dictation_worker.submit_if_idle(lambda: pipeline.hear_kept_dictation(cfg))


# How long quitting waits for the dictation worker: a long dictation on the
# processor, or the model woken from Power Saving, takes a while. Within
# service_launcher.QUIT_LIMIT_S, with the exit hooks.
QUIT_DRAIN_S = 20.0


def _quit(cfg, svc: ServiceState) -> None:
    """Quit (app's SIGTERM handler: Quit, Restart Service, an update): a
    recording under way stops as letting go of the key would (Recent
    Dictations gets it), what the dictation worker holds is typed, up to
    QUIT_DRAIN_S (past that, a notification says one wasn't typed), and the
    process exits, so its exit hooks run: the music plays again, the other
    sounds come back up. Killed outright, recordings not transcribed yet
    were lost without a word."""
    if rs.state.is_recording:
        service_signals.stop_requested.set()
        _take_stop_request(cfg, svc, time.monotonic())
    if not dictation_worker.drain(QUIT_DRAIN_S):
        logger.warning(f"Quitting with dictation work still unfinished after {QUIT_DRAIN_S:g} s")
        # Not when the only work left is a kept dictation heard again: it
        # stays kept for the next start. Counted first, so one ending in
        # between can add a notice, never take a dictation's away.
        if dictation_worker.unfinished() > 1 or not failed_dictations.hearing.is_set():
            from tuxtalk.ui.notify import notify
            notify(tr("A dictation wasn't typed"),
                   tr("TuxTalk was quitting and couldn't finish it in time. Say it again once "
                      "TuxTalk is back."))
    # No pass of the loop comes after this one: an update waiting for a quiet
    # moment counts it from here, not from the start of that recording.
    svc.mark.show(False)
    _leave_the_clipboard()
    mouse_grid.close("quitting")
    virtual_pointer.close()
    logger.info("Quitting")
    raise SystemExit(0)


def _leave_the_clipboard() -> None:
    """Before the service exits: let the app read a dictation just pasted on
    X11, put the user's copy back if that is still pending (after a paste,
    or a voice edit), and hand it to the clipboard manager to keep.
    A voice edit's put back can take several seconds: its delay, then
    reads that each give up on an app after a second or two; on X11 a
    callback GTK's thread has started runs to its end, however long a slow
    X server holds it."""
    x11_clipboard.wait_for_paste()
    keyboard_output.restore_clipboard_now()
    clipboard.put_back_now()
    x11_clipboard.keep_copy_at_quit()


def _take_stop_request(cfg, svc: ServiceState, now: float) -> None:
    """Stop the recording and type it if the tray, D-Bus or the portal
    asked, or hands-free heard the speaker finish it."""
    asked = service_signals.stop_requested.is_set()
    if asked:
        service_signals.stop_requested.clear()
    if not (rs.state.is_recording and (asked or rs.state.current.went_quiet)):
        return
    if not asked:
        _log_auto_stop(rs.state.current)
    keyboard_grab.release_all()
    pipeline.stop_recording(cfg.beeps, cfg.smart_quotes, cfg.notify, cfg.language,
                            cfg.auto_space, cfg.auto_period, cfg.injection_mode)
    svc.last_activity = now


def _end_recording_a_command_cancelled() -> None:
    """End the recording under way if a phrase of it was a voice command that
    acted: the dictation worker cancelled its message (commands/voice_actions.py), so
    nothing more of it is typed, and this stops the microphone. Only that
    recording: one started since has a message of its own. No cancel beep and
    no notification: the ready beep said it worked."""
    rec = rs.state.current
    if rs.state.is_recording and rec.message.cancelled:
        keyboard_grab.release_all()
        recording.cancel_recording(rec, False, False, reason="A voice command acted")


def _log_auto_stop(rec) -> None:
    """Say why hands-free is stopping recording *rec*."""
    detector = rec.silence          # read once: a stop elsewhere clears it
    if detector is None or not detector.nothing_said:
        logger.info("Auto-stop: speaker went quiet, stopping the recording")
    elif rec.chunks_submitted:
        logger.info("Auto-stop: nothing said loud enough for hands-free, but Type at pause "
                    "heard phrases; stopping and typing the rest")
    else:
        logger.info("Auto-stop: nothing said, stopping without typing anything")


def _reload_if_changed(cfg, svc: ServiceState, now: float):
    """Pick up Preferences changes without a restart (indicator style and
    position, typing delay, etc.); the reloaded hotkeys, or None.

    Both backends run this from the tick: Backend B (the Flatpak's portal
    path) runs only the tick, so without it live settings would never apply
    there. Idle-only and throttled. _reload_live_settings updates cfg in
    place and pushes the new values into the running recording indicator."""
    svc.last_config_check = now
    # Custom commands live in their own file and are checked on the same
    # tick. Unconditionally, and before the config check: an edit to the
    # Commands tab alone leaves config.toml untouched, so gating this on a
    # config change would be gating it on the thing that did not happen.
    if live.commands_file_changed():
        live.reload_commands()
    if live.words_file_changed():
        live.reload_words()
    if not live.config_file_changed():
        return None
    # Saving settings is activity too. Switching the auto-timeout on must
    # not stop the service a second later because the clock still counts
    # from the last D-Bus command.
    svc.last_activity = now
    reloaded = _reload_live_settings(cfg, recording.indicator)
    # cfg.mic is fresh now; the device number behind it may not be.
    svc.refresh_input_device()
    return reloaded
