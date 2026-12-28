"""The hotkeys, read from the keyboards themselves (evdev) or from the
installed hotkey helper: hold to dictate, tap to toggle, a double-tap for
hands-free, Shift for a voice edit, Esc to cancel, and the Voice Commands,
Paste Last Dictation and Open Preferences combos. run() is the input loop;
each pass it also runs the service's shared tick (service_tick.tick), and
keyboards that come and go are picked up while no recording runs."""
import atexit
import os
import sys
import threading
import time

from evdev import InputDevice, ecodes, list_devices

from tuxtalk.audio import beeps
from tuxtalk.hotkeys import (
    combo_keys,
    ctrl_kept,
    dictation_keys,
    helper_keyboard_access,
    hotkey_keys,
    keyboard_devices,
    keyboard_grab,
    modifier_hotkeys,
    uinput_helper,
)
from tuxtalk.hotkeys import (
    compose_key,
    noted_keys,
)
from tuxtalk.desktop import detect as desktop_detect
from tuxtalk.service import (
    delivery,
    delivery_notices,
    dictation_worker,
    notices,
    pipeline,
    recording,
    send_countdown,
    tick as service_tick,
    tray_link,
)
from tuxtalk.first_run import marker as first_run_marker
from tuxtalk.shortcuts import ctrl_space_clashes
from tuxtalk.pointer import mouse_grid
from tuxtalk.wake import listener as wake_listener
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.audio.beeps import CANCEL_BEEP
from tuxtalk.config import Settings
from tuxtalk.hotkeys.hotkey_keys import (MODIFIER_CODES, SHIFT_CODES, check_modifiers_held,
                                         dictation_keycode, keys_down, track_modifier)
from tuxtalk.i18n import tr
from tuxtalk.logger import FailureNotes, quietly, setup_logger
from tuxtalk.text.normalize import LINE_BREAK

logger = setup_logger(__name__)

# Hotkey test mode: while Preferences' Test Hotkeys dialog keeps its flag file
# fresh (service_launcher.hotkey_test_flag_path), hotkey presses are reported via
# the D-Bus HotkeyPressed signal instead of starting/stopping recording. This
# keeps the evdev grab alive and avoids XWayland phantom key-repeat floods.
_hotkey_test_flag = None    # the flag's path, worked out on first use

_hotkey_test_was_on = False  # for logging when test mode starts and ends

# Which combo dictation keys (Left Ctrl+Space, Alt+D) are down (combo_keys).
_combo_presses = combo_keys.Presses()
# The (hold, toggle) keys last looked at for others using Ctrl+Space.
_clash_lookup_for = None
# The dictation keys the user was last told type on this layout (_use_combos).
_said_typing_keys = ()
# The shortcuts left out of the hotkey helper's watch, said once.
_left_out_told = FailureNotes()
# How often the idle hotkey loop reads the keyboard options again (_Level3Watch).
LAYOUT_RECHECK_S = 20


def _hotkey_test_active() -> bool:
    """Whether the Test Hotkeys dialog is open: its flag exists and is fresh."""
    global _hotkey_test_flag, _hotkey_test_was_on
    from tuxtalk import service_launcher
    if _hotkey_test_flag is None:
        _hotkey_test_flag = service_launcher.hotkey_test_flag_path()
    try:
        touched = os.path.getmtime(_hotkey_test_flag)    # before the time: never ahead of it
        # A flag from the future is one from before the clock was set back:
        # fresh, it's touched again within HOTKEY_TEST_REFRESH_S.
        on = 0 <= time.time() - touched < service_launcher.HOTKEY_TEST_LEASE_S
    except OSError:
        on = False
    if on != _hotkey_test_was_on:
        _hotkey_test_was_on = on
        logger.info(f"Hotkey test mode {'on' if on else 'off'}")
    return on


def _claim_desktop_hotkeys(cfg):
    """Ask the desktop to keep the hotkeys away from the focused app.

    We read them below the desktop, so without this F8 also reaches the app
    ("~" in a terminal). On KDE a KWin script holds them (kwin_hotkeys); on
    GNOME the extension does, from the list sent to the tray here; on COSMIC
    shortcuts of its own (cosmic_hotkeys); on Hyprland and Sway their key
    bindings (tiling_hotkeys); on other X11 desktops the X server
    (x11_hotkeys). Called at startup and after every live settings change.
    None of it can fail dictation: the claims never raise, and the tray call
    is fire-and-forget.
    """
    from tuxtalk.shortcuts import (cosmic_hotkeys, gnome_hotkeys, kwin_hotkeys, tiling_hotkeys,
                                   x11_hotkeys)
    kwin_hotkeys.claim(cfg)
    cosmic_hotkeys.claim(cfg)
    tiling_hotkeys.claim(cfg)
    x11_hotkeys.claim(cfg)
    tray_link.call("NotifyClaimedHotkeys", gnome_hotkeys.accelerators(cfg), signature="as",
                   what="send the hotkeys to the tray")


# How long the input loop sleeps waiting for a key event before it does its
# other work: D-Bus start/stop commands, the auto-timeout, settings changes.
# Waiting on the devices instead of reading each one every few milliseconds
# lets an idle service sleep; a key press still wakes it at once.
INPUT_WAIT_S = 0.05

# The shortest pass through the input loop, so a mouse sending 1000 events a
# second can't spin the loop flat out.
INPUT_MIN_PASS_S = 0.005


def _rediscover_devices(devices) -> int:
    """Add keyboards that have appeared since the last scan. Returns how many.

    Without this, a device dropped by _drop_dead_devices (after a wireless
    receiver blip, a USB reset or a resume from suspend) would be gone for the
    life of the process, and on a single-keyboard machine the hotkey would
    silently stop working. Only keyboards are added, so the poll list never
    grows with power buttons; a Logitech mouse counts as one
    (keyboard_devices.is_keyboard_device), its movement kept from the reader.
    """
    added = keyboard_devices.open_new_keyboards(devices, list_devices, InputDevice)
    for dev in added:
        logger.info(f"Input device appeared, now monitoring: {dev.name}")
    helper_keyboard_access.log_keyboards_out_of_reach()
    return len(added)


def _drop_dead_devices(dead_devices, devices, cfg) -> None:
    """Remove input devices that failed mid-read, ending a recording we could
    no longer end any other way.

    A hold-key recording (the only kind that keeps the keyboards grabbed) is
    stopped by a key-up that can only come from the device the key was
    pressed on. If that device dies — a wireless receiver blip, a
    USB reset, a resume from suspend — the release event is unreachable and
    state.is_recording would stay True for the life of the process.

    That matters far more than the lost device: both the stranded-grab
    backstop and the auto-timeout are gated on `not state.is_recording`, so a
    stuck flag leaves every *other* keyboard exclusively grabbed indefinitely
    and stops the service ever timing out. The user cannot type anywhere, and
    the only way back is the tray. So: end the recording deliberately.
    """
    if not dead_devices:
        return

    for dev in dead_devices:
        if dev in devices:
            devices.remove(dev)

    # The hold key works whatever the configured mode, so the grabs, not the
    # mode, tell a hold recording apart. A toggle or hands-free recording
    # holds no grab and carries on: any keyboard can still stop it.
    if rs.state.is_recording and keyboard_grab.grabbed_devices:
        logger.warning(
            "Input device died while the hold hotkey was down — ending the "
            "recording, since its key-up can no longer arrive"
        )
        keyboard_grab.release_all()
        _stop_recording(cfg)

    dead_devices.clear()


def _forget_lost_presses(devices, keys) -> None:
    """After a keyboard went away or the hotkeys changed: forget dictation
    key presses no remaining keyboard reports down, or whose key isn't a
    dictation key now, since their release won't be read. Otherwise a space
    they held back waited until that key was pressed again."""
    down = keys_down(devices) & {keys.hold_key, keys.toggle_key}   # read outside the lock
    _combo_presses.forget(down)
    ctrl_kept.let_go(devices)           # its release won't be read either
    if send_countdown.forget_presses(down) and send_countdown.owes_space():
        dictation_worker.submit(send_countdown.give_back_space)


# A combo press whose keys aren't all let go within this long is dropped, so a
# missed key release can never make TuxTalk paste out of the blue later.
PASTE_LAST_EXPIRY_S = 5.0

# How long the end of a Shift+toggle edit waits for Shift to be let go.
EDIT_SHIFT_WAIT_S = 2.0

# A hold key's release stops its dictation once the key hasn't come down
# again within this long (seconds). A key remapper can repeat a held key as
# a press and a release each time the kernel repeats it, about every 33 ms
# (xremap does for a key its keymap remaps), and a person doesn't let go
# and press the same key again this fast to start a new dictation.
REPRESS_S = 0.1
# Nor sooner than this after the press (seconds): such a remapper sends the
# first press and release together, and its first repeat comes after the
# kernel's repeat delay, 0.25 s unless changed. A tap that waits for it is
# still timed to its release (recording._dropped_as_a_tap).
FIRST_REPEAT_S = 0.35

# (the recording, Shift shown) of a hold dictation whose key came up, until
# it stops (_stop_after_let_go) or the key comes down again (_pressed_again).
_let_go = None


def _held_shift(held_modifiers) -> set:
    """The Shift keys among *held_modifiers*: Shift + the dictation key starts
    a voice edit instead of a dictation."""
    return set(held_modifiers) & SHIFT_CODES


def _someone_elses_shortcut(held_modifiers, key) -> bool:
    """Dictation key *key* pressed with modifiers the desktop doesn't hold
    back for us (hotkey_claims.keys_to_claim: the plain key, a combo's own
    modifiers, and Shift with it when voice editing is on). Such a press reaches
    the app (Alt+F8 resizes the window on KDE and GNOME), so it mustn't
    start a dictation as well."""
    allowed = {key, *_combo_presses.held_with(key), *(SHIFT_CODES if live.voice_editing else ())}
    return bool(set(held_modifiers) - allowed)


def _alt_combo_press(event, dictation_keys, held_modifiers) -> bool:
    """Whether *event* is a combo dictation key with Left Alt (Alt+D) going
    down. To the app Left Alt went down and up with nothing between (the
    desktop took the D, and a hold hides Alt), which opens the menu bar:
    modifier_hotkeys.guard_alt_tap keeps that from happening. Not with
    another modifier held (Ctrl+Alt+D is someone else's shortcut): the
    guard's own Ctrl tap could let go of that Ctrl for the app, as
    modifier_hotkeys.right_alt_alone says."""
    return (event.value == 1 and event.code in dictation_keys
            and ecodes.KEY_LEFTALT in _combo_presses.held_with(event.code) & set(held_modifiers)
            and not _someone_elses_shortcut(held_modifiers, event.code))


def _edit_shift(held_modifiers, key) -> set:
    """The Shift keys among *held_modifiers* that make dictation key *key* a
    voice edit: none with voice editing off, or when Shift is part of the
    key itself (Ctrl+Shift+K, picked before voice editing was turned on),
    which then always dictates."""
    if not live.voice_editing:
        return set()
    return _held_shift(held_modifiers) - _combo_presses.held_with(key)


def _paste_last_dictation(cfg) -> None:
    """Type the newest Recent Dictations entry again, the way a dictation is
    typed (line breaks, injection mode, the trailing space)."""
    from tuxtalk.service.history import get_entries
    entries = get_entries()
    if not entries:
        logger.info("Paste last dictation: nothing dictated yet")
        beeps.beep(cfg.beeps, *CANCEL_BEEP)
        return
    text = entries[0].replace("\n", LINE_BREAK)
    if cfg.auto_space:
        text += " "
    logger.info("Paste last dictation")
    outcome = delivery.inject_text(text, cfg.injection_mode)
    if outcome in delivery_notices.NOTICES:
        notices.report_undelivered(outcome, cfg.beeps, entries[0])


def _report_test_press(code, hold_key, toggle_key) -> None:
    """In the hotkey test, tell the tray which dictation key *code* is."""
    if code == hold_key:
        tray_link.notify_hotkey_pressed("hold")
    elif toggle_key and code == toggle_key:
        tray_link.notify_hotkey_pressed("toggle")


def _hide_modifier_hotkey(event, toggle_key, devices, held_modifiers) -> None:
    """Hide a Right Ctrl or Right Alt dictation key from the desktop as soon
    as it's down: what TuxTalk types meanwhile (the dictation a tap stops, a
    phrase of hands-free, a send counting down) would otherwise arrive as
    Ctrl or Alt shortcuts (Ctrl+W closes the tab). The hold key hides itself
    when it starts a dictation (_handle_key_event). Kept until it's let go,
    or until something lets go of every grab sooner; the desktop has been
    told it's up either way. Not with another modifier held: that press is
    the user's own shortcut (Ctrl+Alt+T with Right Ctrl), which hiding the
    key would break."""
    if (event.value == 1 and not keyboard_grab.grabbed_devices
            and (event.code == toggle_key or rs.state.is_recording)
            and not _someone_elses_shortcut(held_modifiers, event.code)):
        keyboard_grab.grab_keyboards_hiding(devices, {event.code})
        rs.state.hidden_key = event.code
    elif event.value == 0:
        modifier_hotkeys.note_released(event.code)
        if event.code == rs.state.hidden_key:
            rs.state.hidden_key = None
            keyboard_grab.release_all()


def _toggle_tap_holds_send(event, toggle_key, held_modifiers) -> bool:
    """A press of the toggle key while a send counts down holds it, and does
    nothing else. Asked before a Right Ctrl or Right Alt toggle is hidden
    (_hide_modifier_hotkey): once hidden, the send's Enter, which waits for
    the key, could go out before the hold."""
    return (event.code == toggle_key and event.value == 1 and not rs.state.is_recording
            and not _someone_elses_shortcut(held_modifiers, toggle_key)
            and not _edit_shift(held_modifiers, toggle_key)
            and send_countdown.hold(announce=True))


def _hide_hold_key(hold_key, held_modifiers, devices) -> set:
    """Grab the keyboards, hiding the hold key from the desktop, and with it
    a combo's modifiers and the Shift of a voice edit; that Shift is
    returned."""
    shift = _edit_shift(held_modifiers, hold_key)
    # A combo's modifiers held with it (Left Ctrl of Left Ctrl+Space, Alt of
    # Alt+D) are hidden too, so what Type at pause types isn't shortcuts.
    pair = _combo_presses.held_with(hold_key) & set(held_modifiers)
    if ecodes.KEY_LEFTCTRL in pair:
        ctrl_kept.let_go()      # a Ctrl given back after the last hold is hidden too
    keyboard_grab.grab_keyboards_hiding(devices, {hold_key, *pair, *shift})
    _combo_presses.modifier_hidden(
        {code for code in pair if noted_keys.hidden_by_own_grab(code)})
    return shift


def _start_hold_recording(hold_key, held_modifiers, devices, cfg, input_device_idx) -> None:
    """The hold key went down: hold a send counting down, then hide the key
    (with Left Ctrl for Left Ctrl+Space, and Shift for voice editing) from
    the desktop, and record.

    The send goes first: once the key is hidden, an Enter that waits for it
    to come up goes out. The grab keeps the hotkey from the focused app,
    without leaving the desktop thinking it's still held (see
    keyboard_grab.grab_keyboards_hiding); start_recording lets go of it if the mic fails
    to open. Shift unhidden, the Ctrl+C that copies the selection would
    arrive as Ctrl+Shift+C."""
    send_countdown.key_pressed(hold_key)
    held = send_countdown.hold(announce=False)
    shift = _hide_hold_key(hold_key, held_modifiers, devices)
    rec = recording.start_recording(cfg.beeps, cfg.notify, input_device_idx,
                                    edit_mode=bool(shift), held_send=held)
    if rec is not None and rec.held_send:
        # The hold time counts from the press to when its release is read,
        # which waits for the start: 0.15 to 0.2 s in the test VMs, so a
        # quick tap to hold the send came to over MIN_HOLD_MS on Pop!_OS and
        # recorded instead. A key already up after a start that quick was a
        # tap; after a slower one it could have been a short word, so the
        # hold time decides.
        rec.released_while_starting = (
            time.monotonic() - rec.press_t0 < 2 * recording.MIN_HOLD_MS / 1000
            and keyboard_grab.wait_for_keys_up(devices, {hold_key}, 0))


def _handle_key_event(event, hold_key, toggle_key, voice_cmds_combo, held_modifiers,
                      devices, cfg, input_device_idx, paste_last_combo=None, prefs_combo=None,
                      wake_mute_combo=None):
    """Handle a single keyboard event. The hold and toggle keys work side by side;
    either is None when switched off.

    Grabbed devices are tracked in module state (see keyboard_grab), not
    returned, so that every way recording can end — release, toggle, ESC, or an
    exception inside start_recording — releases the keyboard.
    """
    if (modifier_hotkeys.right_alt_alone(event, (hold_key, toggle_key), held_modifiers)
            or _alt_combo_press(event, (hold_key, toggle_key), held_modifiers)):
        modifier_hotkeys.guard_alt_tap()
    compose_key.note_compose_key(event, (hold_key, toggle_key), held_modifiers)

    if _on_test_or_combo(event, hold_key, toggle_key,
                         _press_actions(voice_cmds_combo, prefs_combo, wake_mute_combo),
                         paste_last_combo, held_modifiers, devices, cfg):
        return
    if toggle_key and _toggle_tap_holds_send(event, toggle_key, held_modifiers):
        send_countdown.key_pressed(toggle_key)
        return   # the tap only held the send: no recording
    if event.code in MODIFIER_CODES and event.code in (hold_key, toggle_key):
        _hide_modifier_hotkey(event, toggle_key, devices, held_modifiers)

    if event.code == hold_key:
        _on_hold_key(event, hold_key, held_modifiers, devices, cfg, input_device_idx)
    if (toggle_key and event.code == toggle_key
            and _on_toggle_key(event, toggle_key, held_modifiers, devices, cfg, input_device_idx)):
        return   # a voice edit was cancelled

    if event.code == ecodes.KEY_ESC and event.value == 1:
        _on_esc(cfg)


def _on_esc(cfg) -> None:
    """Esc cancels the recording in any mode, and after its key is up too,
    while what was said is still being transcribed or typed. The keyboard
    comes back first: stopping the stream can take seconds with a slow
    sound server. With nothing of that to cancel, it closes the mouse grid,
    which never takes the keyboard to hear Esc itself, and takes down the
    click numbers, which don't either."""
    rec = rs.state.current
    if rs.state.is_recording:
        keyboard_grab.release_all()
        recording.cancel_recording(rec, cfg.beeps, cfg.notify, tr("Cancelled by ESC"))
    elif rec.message.finishing:
        recording.cancel_finishing(rec, cfg.beeps, cfg.notify)
    else:
        mouse_grid.close("Esc")
        from tuxtalk.pointer import click_by_name
        click_by_name.hide("Esc", wait=False)


def _on_test_or_combo(event, hold_key, toggle_key, press_actions, paste_last_combo,
                      held_modifiers, devices, cfg) -> bool:
    """The hotkey test (presses reported to Preferences instead of
    recording) and the combos (Paste Last Dictation's, and *press_actions*,
    see _press_actions); True when *event* was theirs."""
    if event.value == 1 and _hotkey_test_active():
        _report_test_press(event.code, hold_key, toggle_key)
        return True
    return (_on_paste_last(event, paste_last_combo, held_modifiers, devices, cfg,
                           (hold_key, toggle_key))
            or _on_press_combo(event, press_actions, held_modifiers, devices))


def _stop_recording(cfg) -> None:
    """Stop the recording and type what was said, with *cfg*'s settings."""
    pipeline.stop_recording(cfg.beeps, cfg.smart_quotes, cfg.notify, cfg.language,
                            cfg.auto_space, cfg.auto_period, cfg.injection_mode)


def _on_paste_last(event, combo, held_modifiers, devices, cfg, dictation_keys) -> bool:
    """Paste Last Dictation's combo (e.g. Ctrl+Alt+P); True when *event* was
    its. Typed only once every key of the combo is let go: typing while Ctrl
    and Alt are still down would turn each letter into a Ctrl+Alt shortcut.
    *dictation_keys* (hold, toggle) are never the combo's, even a Right Ctrl."""
    pending = rs.state.paste_last
    combo_modifiers = MODIFIER_CODES - set(dictation_keys)
    if pending is not None:
        if time.monotonic() - pending["at"] > PASTE_LAST_EXPIRY_S:
            rs.state.paste_last = None
        elif event.value == 0 and (event.code == pending["key"]
                                   or event.code in combo_modifiers):
            # Only the combo's own keys are waited for. Any other release
            # goes on to the handlers: swallowing it would lose a hold
            # key's key-up and leave that recording running.
            if event.code == pending["key"]:
                pending["key_up"] = True
            if pending["key_up"] and not held_modifiers & combo_modifiers:
                rs.state.paste_last = None
                if not rs.state.is_recording:
                    # After what's still being typed, not into the middle of it.
                    dictation_worker.submit(lambda: _paste_last_dictation(cfg))
            return True
    if combo and event.value == 1 and not rs.state.is_recording:
        required_mods, main_key = combo
        if event.code == main_key and check_modifiers_held(required_mods, held_modifiers):
            # Same brief grab as the Voice Commands combo, so the key
            # press doesn't reach the focused app: grabbed and let go at
            # once, it tells the desktop the keys are up, so nothing repeats
            # into the app while they're held.
            with keyboard_grab.hidden_briefly(devices, {main_key, *held_modifiers}):
                pass
            rs.state.paste_last = {"key": main_key, "key_up": False, "at": time.monotonic()}
            return True
    return False


def _press_actions(voice_cmds_combo, prefs_combo, wake_mute_combo):
    """(combo, what it does) for the combos that act as they're pressed: the
    Voice Commands one (Ctrl+Alt+V) opens the cheat sheet, the Preferences
    one (Ctrl+Alt+O) opens Preferences or brings it to the front, both
    through the tray, and the wake word's (Ctrl+Alt+W) pauses listening or
    resumes it."""
    return ((voice_cmds_combo, tray_link.show_voice_commands),
            (prefs_combo, tray_link.open_preferences),
            (wake_mute_combo, wake_listener.toggle_mute))


def _on_press_combo(event, press_actions, held_modifiers, devices) -> bool:
    """Do what the combo of *press_actions* (_press_actions) that *event*
    completes does; True when it completed one. Not while recording: the
    brief grab ends by releasing every grab, which would also drop the ones
    a hold recording depends on."""
    if event.value != 1 or rs.state.is_recording:
        return False
    for combo, act in press_actions:
        if (combo and event.code == combo[1]
                and check_modifiers_held(combo[0], held_modifiers)):
            # Briefly grab the keyboards (not the pointer) to stop the
            # keypress leaking into the focused app. The same tracked grabs
            # as recording, released even when the tray call fails, so it
            # can't strand them. The modifiers are balanced too: a stuck Ctrl
            # in the desktop would be far worse than a stuck F8.
            with keyboard_grab.hidden_briefly(devices, {combo[1], *held_modifiers}):
                act()
            return True
    return False


def _on_hold_key(event, hold_key, held_modifiers, devices, cfg, input_device_idx) -> None:
    """Hold-to-talk: the hold key down records, let go stops and types. A
    release stops only the recording its own press saw (rs.state.hold_stops),
    so letting go of Alt+F8 doesn't end a recording F9 started; it stops
    once the key stays up (_stop_after_let_go). An auto-repeat (value 2)
    is the key still held: nothing to do."""
    global _let_go
    if event.value == 0:
        _dictation_key_up(hold_key)
        stops, rs.state.hold_stops = rs.state.hold_stops, None
        if rs.state.is_recording and stops is rs.state.current:
            # Asked while the grab is held: letting go forgets what it hid.
            shift_shown = stops.edit_mode and modifier_hotkeys.shift_shown()
            # Let go of the keyboards at once, so the user's own keys reach
            # the app again, even while the stop waits.
            keyboard_grab.release_all()
            stops.let_go_at = time.monotonic()
            _let_go = (stops, shift_shown)
            _stop_after_let_go(devices, cfg)
    elif event.value == 1:
        rs.state.hold_stops = None
        if _someone_elses_shortcut(held_modifiers, hold_key):
            return
        if not _pressed_again(hold_key, held_modifiers, devices) and not rs.state.is_recording:
            _start_hold_recording(hold_key, held_modifiers, devices, cfg, input_device_idx)
        rs.state.hold_stops = rs.state.current


def _pressed_again(hold_key, held_modifiers, devices) -> bool:
    """The hold key came down again before its dictation stopped
    (REPRESS_S): True, and that dictation goes on, the key hidden again.
    The hold's length is still timed from the first press."""
    global _let_go
    if _let_go is None or not _still_recording(_let_go[0]):
        return False
    rec, _let_go = _let_go[0], None
    rec.let_go_at = None
    # That release was the remapper's, not the key let go while starting.
    rec.released_while_starting = False
    send_countdown.key_pressed(hold_key)
    if not rec.pressed_again:
        rec.pressed_again = True
        logger.info("Dictation key down again before its dictation stopped (a key remapper's"
                    " repeat?): it goes on, the keyboards held again without a log line each")
    if not keyboard_grab.grabbed_devices:   # a Right Ctrl hides itself
        with quietly():
            _hide_hold_key(hold_key, held_modifiers, devices)
    return True


def _still_recording(rec) -> bool:
    """Whether *rec* is the recording running now."""
    return rs.state.is_recording and rec is rs.state.current


def _stop_after_let_go(devices, cfg) -> None:
    """Stop the hold dictation whose key came up (_let_go), once that key
    hasn't come down again in time: REPRESS_S after the release, and not
    before FIRST_REPEAT_S after the press. Called on each pass of the
    hotkey loop, and at the release itself."""
    global _let_go
    if _let_go is None:
        return
    rec, shift_shown = _let_go
    if _still_recording(rec) and time.monotonic() < _stop_due(rec):
        return
    _let_go = None
    if not _still_recording(rec):
        return      # ended meanwhile: Esc, the toggle key, the auto-timeout
    try:
        if not (shift_shown and _edit_cancelled_for_shift(devices, cfg)):
            _stop_recording(cfg)
    except Exception as e:
        # As in _act_on: from the hotkey loop itself, nothing else would
        # catch it, and the service would end.
        logger.error(f"Error stopping the dictation: {e}", exc_info=True)


def _stop_due(rec) -> float:
    """When (time.monotonic()) a hold dictation whose key came up stops."""
    return max(rec.let_go_at + REPRESS_S, (rec.press_t0 or 0) + FIRST_REPEAT_S)


def _input_wait() -> float:
    """How long the hotkey loop may wait for a key event: no longer than
    until a let-go dictation is due to stop."""
    if _let_go is None:
        return INPUT_WAIT_S
    return min(INPUT_WAIT_S, max(0.0, _stop_due(_let_go[0]) - time.monotonic()))


def _dictation_key_up(key) -> None:
    """Dictation key *key* came up. When its press was TuxTalk's
    (send_countdown.key_pressed) and its recording is over already (a tap
    that only held a send, Esc, a microphone that didn't open), the space a
    held send left off may go in (send_countdown.give_back_space, which
    looks at the keys again when it runs). A recording still running gives
    it back when it ends."""
    if send_countdown.key_released(key) and not rs.state.is_recording:
        # After what's still being typed.
        dictation_worker.submit(send_countdown.give_back_space)


def _on_toggle_key(event, toggle_key, held_modifiers, devices, cfg, input_device_idx) -> bool:
    """Tap-to-toggle: a tap starts a recording, the next stops it, and a
    quick second tap makes it hands-free. With Shift (voice editing on) it
    is a voice edit. True when a voice edit was cancelled."""
    if event.value == 0:
        _dictation_key_up(toggle_key)
    if event.value != 1 or _someone_elses_shortcut(held_modifiers, toggle_key):
        return False
    send_countdown.key_pressed(toggle_key)
    shift = _edit_shift(held_modifiers, toggle_key)
    if not rs.state.is_recording:
        if shift:
            # An edit: no double-tap hands-free, so not "from_toggle".
            recording.start_recording(cfg.beeps, cfg.notify, input_device_idx, edit_mode=True)
        else:
            recording.start_recording(cfg.beeps, cfg.notify, input_device_idx, from_toggle=True)
    elif rs.state.current.edit_mode:
        return _stop_edit(shift, devices, cfg)
    elif not recording.toggle_pressed_while_recording(cfg.beeps):
        # Not the second tap of a double-tap (that one keeps recording,
        # hands-free). Also reached by brushing the toggle key mid-hold:
        # release first, or the hold key's release is skipped and the grab
        # is stranded.
        keyboard_grab.release_all()
        _stop_recording(cfg)
    return False


def _stop_edit(shift, devices, cfg) -> bool:
    """The toggle key stops a voice edit; True when it was cancelled instead."""
    # A hold edit holds the keyboards (brushing the toggle key mid-hold
    # lands here): let go first, or they stay grabbed for the whole edit.
    keyboard_grab.release_all()
    # If Shift is down again, wait for the user to let go. Hiding it with
    # injected key events, as the hold key does, would replay them after a
    # slow edit and start a new recording by itself.
    if shift and _edit_cancelled_for_shift(devices, cfg):
        return True
    _stop_recording(cfg)
    return False


def _edit_cancelled_for_shift(devices, cfg) -> bool:
    """Wait for a Shift the desktop sees down to be let go before a voice
    edit goes on: the Ctrl+C that copies the selection would arrive as
    Ctrl+Shift+C (a browser's inspector). True, with the edit cancelled
    and the user told, when it stays down."""
    if keyboard_grab.wait_for_keys_up(devices, SHIFT_CODES, EDIT_SHIFT_WAIT_S):
        return False
    recording.cancel_recording(rs.state.current, cfg.beeps, cfg.notify,
                               tr("Voice edit cancelled: let go of Shift to finish it"))
    return True


def _helper_counts_it(spec: str) -> bool:
    """Whether the hotkey helper counts WATCH *spec* among its shortcuts: a
    combo it takes (an F-key under Ctrl is reported bare, a refused one not
    at all)."""
    from tuxtalk.hotkeys.hotkey_helper import parse_spec
    try:
        return parse_spec(spec)[0] == "combo"
    except ValueError:
        return False


def _specs_within_limit(dictation_keys, letters, shortcuts) -> list[str]:
    """The WATCH specs for *dictation_keys* (hold, toggle; with their
    combo *letters*), Esc and *shortcuts* ((name, combo) each). The helper
    refuses a whole WATCH with too many shortcuts, and then reports no key
    at all: the last shortcuts listed are left out until it fits, and the
    user is told, once until what's left out changes (this runs on every
    settings reload)."""
    from tuxtalk.hotkeys.hotkey_helper import MAX_COMBOS
    from tuxtalk.hotkeys.hotkey_helper_client import watch_specs
    shortcuts, left_out = list(shortcuts), []
    while True:
        specs = watch_specs(*dictation_keys, ecodes.KEY_ESC,
                            [combo for _, combo in shortcuts], letters)
        if sum(_helper_counts_it(spec) for spec in specs) <= MAX_COMBOS:
            if not left_out:
                _left_out_told.worked("shortcuts")
            elif _left_out_told.failed("shortcuts", left_out):
                notices.warn_shortcut_left_out(MAX_COMBOS)
            return specs
        what, _ = shortcuts.pop()
        left_out.append(what)
        logger.warning(f"The {what} shortcut won't work with the hotkey helper: it "
                       f"watches {MAX_COMBOS} shortcuts at most, dictation keys included")


def _helper_watch(devices, hold_key, toggle_key, voice_cmds_combo, paste_last_combo,
                  prefs_combo, wake_mute_combo=None):
    """Tell the hotkey helper, when it stands in for the keyboards, which keys
    to report: the dictation keys, Esc, and the More shortcuts' combos."""
    for dev in devices:
        if hasattr(dev, "watch"):
            from tuxtalk.hotkeys.hotkey_helper_client import refused_combo
            shortcuts = [(what, combo) for what, combo in (
                ("Voice Commands", voice_cmds_combo),
                ("Paste Last Dictation", paste_last_combo),
                ("Open Preferences", prefs_combo),
                ("Pause wake word", wake_mute_combo)) if combo]
            for what, combo in shortcuts:
                why = combo and refused_combo(*combo)
                if why:
                    logger.warning(f"The {what} shortcut won't work with the hotkey helper "
                                   f"({why}). Pick one with Ctrl, Alt or Super.")
            # A combo whose modifier types on this layout (_use_combos) isn't
            # asked for: each such character would be reported to TuxTalk.
            combos = {code: _combo_presses.combo_for(code) for code in (hold_key, toggle_key)}
            usable = [code if not combos[code] or all(combos[code].mods) else None
                      for code in (hold_key, toggle_key)]
            letters = {code: combo.letters for code, combo in combos.items() if combo}
            dev.watch(_specs_within_limit(usable, letters, shortcuts))


def run(cfg: Settings, input_device_idx, keyboards=None):
    """The input loop: read hotkey presses and act on them, for the life of
    the service.

    *keyboards* is the hotkey helper (hotkey_helper_client.HelperKeyboard) when
    it is installed: then no keyboard is opened here at all."""
    # X11 as the hotkey grab and the keyboard layout decide it: a startx
    # session sets no XDG_SESSION_TYPE, or keeps the console's "tty", and is
    # X11 all the same.
    logger.info(f"Session type: {os.environ.get('XDG_SESSION_TYPE') or 'not set'}, "
                f"X11: {desktop_detect.is_x11_session(os.environ)}")
    # Both hotkeys work whatever the mode setting says.
    logger.info(f"Hold key: {cfg.hotkey or 'none'}, Toggle key: {cfg.toggle_hotkey or 'none'}")
    svc = service_tick.ServiceState(cfg, input_device_idx)
    logger.info(f"Auto-timeout: enabled={svc.timeout_enabled}, minutes={svc.timeout_minutes}")

    use_helper = keyboards is not None
    devices = _open_keyboards(keyboards)
    last_device_scan = time.monotonic()
    # Establish both files' current mtimes so the first poll does not report a
    # spurious change and re-apply what the service just started with.
    # The recheck timer itself lives on ServiceState — service_tick.tick owns it
    # for both backends.
    live.config_file_changed()
    live.commands_file_changed()
    live.words_file_changed()

    keys = _keys_to_watch(cfg, devices)
    if keys is None:
        return
    _watch(cfg, devices, keys)
    # The desktop holds the hotkeys back from the focused app until
    # stop_dictation_service, the tray or this exit hook releases them;
    # registered even if the claim failed, since a later change can succeed.
    from tuxtalk.service_launcher import release_desktop_hotkeys
    atexit.register(release_desktop_hotkeys)

    # Which modifier keys are held now, for combo detection.
    held_modifiers: set[int] = set()
    level3_watch = _Level3Watch()
    while True:
        current_time = time.monotonic()
        # Backend-agnostic work: D-Bus/portal start/stop commands, the
        # auto-timeout, and Preferences changes. Not live.config_file_changed()
        # here: that check is edge-triggered, and the tick has consumed it.
        reloaded = service_tick.tick(cfg, svc)
        if reloaded is not None:
            keys = reloaded
            # Re-claimed even if the hotkeys look unchanged: claiming is cheap.
            _watch(cfg, devices, keys)
            _forget_lost_presses(devices, keys)
            logger.info("Applied settings change without restarting")

        keys = _recheck_layout(level3_watch, cfg, devices, keys, current_time, held_modifiers)

        dead_devices = _read_key_events(devices, keys, held_modifiers, cfg, svc, current_time)
        _stop_after_let_go(devices, cfg)
        if dead_devices:
            # Their modifiers' key-ups can't come now, and a Ctrl left held
            # here would stop F8 dictating (_someone_elses_shortcut).
            held_modifiers.clear()
            _drop_dead_devices(dead_devices, devices, cfg)
            _forget_lost_presses(devices, keys)

        # Pick up keyboards that have (re)appeared. Only while idle: rescanning
        # mid-recording would add an ungrabbed device to a grabbed set, letting
        # the hotkey leak into the focused app. Throttled because it opens
        # every node under /dev/input.
        if (not use_helper and not rs.state.is_recording
                and current_time - last_device_scan >= keyboard_devices.RESCAN_SECONDS):
            last_device_scan = current_time
            _rediscover_devices(devices)

        # Backstop: we must never hold a keyboard grab while not recording.
        keyboard_grab.release_if_not_recording()
        ctrl_kept.let_go_if_held_too_long()

        pass_time = time.monotonic() - current_time
        if pass_time < INPUT_MIN_PASS_S:
            time.sleep(INPUT_MIN_PASS_S - pass_time)


def _open_keyboards(keyboards) -> list:
    """The devices to read: the hotkey helper's one stand-in keyboard, or
    every keyboard (one that vanishes meanwhile is skipped). evdev opens them
    non-blocking, which the read loop relies on."""
    if keyboards is not None:
        logger.info("Hotkeys come from the TuxTalk hotkey helper; no keyboard is opened here")
        return list(keyboards)
    devices = []
    _rediscover_devices(devices)
    return devices


def _keys_to_watch(cfg: Settings, devices):
    """The hotkeys to watch; None when there are none yet: first-run setup
    isn't finished, or no dictation key is chosen."""
    if first_run_marker.is_first_run():
        logger.info("First run detected - onboarding not complete")
        # Also on stderr: started from a terminal, that's where the user looks.
        print("Onboarding not complete. No hotkeys will be active until setup is finished.",
              file=sys.stderr)
        return None

    keys = hotkey_keys.Hotkeys.from_settings(cfg)
    if keys.hold_key is None and keys.toggle_key is None:
        logger.info("No hotkey configured - service will not monitor any keys")
        print("No hotkey configured. Complete onboarding to activate dictation.",
              file=sys.stderr)
        return None

    # A hotkey is configured and onboarding is done, so from here on every
    # keypress is supposed to reach us. If none can, say so now rather than
    # running a poll loop that hears nothing, forever.
    problem = _why_no_hotkey_reaches_us(cfg.hotkey or cfg.toggle_hotkey, devices)
    if problem is not None:
        for_log, for_user = problem
        logger.error(for_log)
        print(for_log, file=sys.stderr)
        notices.warn_no_keyboard(for_user)
    if keys.voice_cmds_combo:
        logger.info(f"Voice Commands hotkey: {keys.vc_hotkey_str}")
    if keys.prefs_combo:
        logger.info(f"Preferences hotkey: {cfg.preferences_hotkey}")
    return keys


def _why_no_hotkey_reaches_us(key: str, devices):
    """(for the log, for the user) when no keyboard reaches the service at
    start, or None: the hotkey helper isn't answering, or it or this
    service reads no keyboard while one is plugged in. With none plugged
    in yet (a Bluetooth one connects after login) nothing is wrong: the
    rescan, or the helper, picks it up when it comes."""
    from tuxtalk.hotkeys.hotkey_helper_client import HelperKeyboard
    helper = next((dev for dev in devices if isinstance(dev, HelperKeyboard)), None)
    if helper is not None and helper.sock is None:
        if helper_keyboard_access.someone_else_at_the_screen():
            logger.info("Another user is at the screen, so the hotkey helper doesn't "
                        "answer; the hotkeys work once this session is in front again")
            return None
        return _from_system_check(uinput_helper.HELPER_NOT_ANSWERING)
    reads_none = not devices if helper is None else helper.helper_keyboards == 0
    if not reads_none:
        return None
    if not helper_keyboard_access.keyboard_plugged_in():
        logger.info("No keyboard is plugged in yet; the hotkeys work once one is")
        return None
    if helper is not None:
        return _from_system_check(uinput_helper.HELPER_SEES_NO_KEYBOARD)
    advice = uinput_helper.input_access_advice()
    return (f"No readable keyboard found, so the hotkeys can't work. {advice}",
            tr("{key} won't start dictation yet.").format(key=key) + " " + advice)


def _from_system_check(state: str):
    """(for the log, for the user) from what System check says about the
    hotkey helper, with where that is for the user."""
    return state, tr("{state}. Open {where}.").format(state=state,
                                                       where=uinput_helper.SYSTEM_CHECK_PATH)


def _log_ctrl_space_clashes(keys: "hotkey_keys.Hotkeys") -> None:
    """Say in the log who else uses Ctrl+Space, once per change of dictation
    keys. It asks gsettings and the like, which a hung dconf can stall for
    seconds, so it runs beside the hotkey loop; it only logs."""
    global _clash_lookup_for
    pair = (keys.hold_key, keys.toggle_key)
    if pair == _clash_lookup_for:
        return
    _clash_lookup_for = pair
    if ecodes.KEY_SPACE in pair:
        threading.Thread(target=ctrl_space_clashes.log_clashes, daemon=True).start()


class _Level3Watch:
    """The keys the keyboard options make AltGr (keyboard_layout.level3_keys)
    and the layout itself (active_layout), read again beside the hotkey loop
    every LAYOUT_RECHECK_S while it's idle: an option set while TuxTalk runs
    can make a combo's modifier type characters, a switched layout moves a
    combo's letter to another key (Alt+Y on US and German), and the desktop
    can take seconds to answer."""

    def __init__(self):
        self.due = time.monotonic() + LAYOUT_RECHECK_S     # _watch has just read them
        self.found = None       # set by the reading thread, taken by poll
        self.found_lock = threading.Lock()  # so poll never clears an answer it didn't take
        self.last = None        # the read before, which a new answer must match
        self.failed = False
        self.built_for = None   # the layout the hotkey loop's keys were made on

    def poll(self, now) -> tuple | None:
        """(AltGr keys, layout) read since the last call when the read before
        said the same, or None; starts a read when due. Two in a row: a
        desktop slow to answer once gives the system's layout instead
        (active_layout), which would switch a combo on and off with a notice
        each time."""
        if now >= self.due:
            self.due = now + LAYOUT_RECHECK_S
            threading.Thread(target=self._read, daemon=True).start()
        with self.found_lock:
            found, self.found = self.found, None
        if found is None:
            return None
        agreed, self.last = found == self.last, found
        return found if agreed else None

    def _read(self) -> None:
        from tuxtalk.output.keyboard_layout import active_layout, level3_keys
        try:
            found = (level3_keys(), active_layout())
            with self.found_lock:
                self.found = found
            self.failed = False
        except Exception as e:      # a bug of TuxTalk's own: the hotkeys go on as they are
            if not self.failed:
                logger.warning(f"Reading the AltGr keys again failed: {e!r}")
            self.failed = True


def _recheck_layout(level3_watch, cfg: Settings, devices, keys: "hotkey_keys.Hotkeys",
                    now: float, held_modifiers=()) -> "hotkey_keys.Hotkeys":
    """While idle with a combo dictation key and no modifier held (a combo
    may be half pressed), apply a changed answer of *level3_watch*
    (_Level3Watch): a switched layout makes the keys again from the
    settings, a combo's letter maybe sitting elsewhere now, and then the
    desktop's claims are made again too (X11 grabs keys, not letters); a
    changed AltGr alone only moves the combos, the helper's watch list and
    the modifier-key check (KDE lets go of the keys while it claims). The
    keys to use from now on."""
    if not _letter_combos(keys) or rs.state.is_recording or held_modifiers:
        return keys
    found = level3_watch.poll(now)
    if found is None:
        return keys
    level3, layout = found
    now_keys = keys
    if layout != level3_watch.built_for:
        level3_watch.built_for = layout
        now_keys = hotkey_keys.Hotkeys.from_settings(cfg)
    if now_keys != keys:
        _watch(cfg, devices, now_keys, level3)
    elif level3 != _combo_presses.level3:
        _follow_combos(cfg, devices, now_keys, level3)
    return now_keys


def _letter_combos(keys: "hotkey_keys.Hotkeys") -> bool:
    """Whether a dictation key is a combo a keyboard option can affect: any
    but Left Ctrl+Space, whose Left Ctrl is never AltGr."""
    return any(combo != hotkey_keys.LEFT_CTRL_SPACE for combo in keys.combos)


def _use_combos(cfg: Settings, combos, level3=None) -> None:
    """Make *combos* the combo dictation keys, a modifier that types on this
    layout (*level3*, read now when None) not counting
    (combo_keys.Presses.use). A key it leaves unusable is said in the log,
    and to the user once per such key: Preferences refuses it, but a layout
    option set later or a restored backup can bring one in."""
    global _said_typing_keys
    if level3 is None:
        from tuxtalk.output.keyboard_layout import level3_keys
        level3 = level3_keys()
    dead = {combo.code for combo in _combo_presses.use(combos, level3)}
    if not dead:
        _said_typing_keys = ()
        return
    typing = hotkey_keys.typing_modifiers(level3)
    names = tuple(name for name in (cfg.hotkey, cfg.toggle_hotkey)
                  if name and dictation_keycode(name) in dead)
    if names != _said_typing_keys:
        for name in names:
            logger.warning(f"{name} won't start dictation: "
                           f"{dictation_keys.types_here(name, typing)}")
    if names and names != _said_typing_keys:
        notices.warn_dictation_key_types(names[0], dictation_keys.types_here(names[0], typing))
    _said_typing_keys = names


def _watch(cfg: Settings, devices, keys: "hotkey_keys.Hotkeys", level3=None) -> None:
    """Have the desktop hold *keys* back from the focused app (see
    _claim_desktop_hotkeys), and tell the hotkey helper and the modifier-key
    check which keys to look for, and which of them the keyboard options
    make Compose (read now, not on each press: the desktop can be slow).
    *level3*: the keys the keyboard options make AltGr, read now when None."""
    _claim_desktop_hotkeys(cfg)
    _follow_combos(cfg, devices, keys, level3)
    compose_key.read_compose_keys()
    _log_ctrl_space_clashes(keys)


def _follow_combos(cfg: Settings, devices, keys: "hotkey_keys.Hotkeys", level3) -> None:
    """Make *keys*' combos the ones that count with AltGr keys *level3*
    (_use_combos), and tell the hotkey helper and the modifier-key check."""
    _use_combos(cfg, keys.combos, level3)
    _helper_watch(devices, keys.hold_key, keys.toggle_key, keys.voice_cmds_combo,
                  keys.paste_last_combo, keys.prefs_combo, keys.wake_mute_combo)
    noted_keys.note(devices, keys.hold_key, keys.toggle_key,
                    *_combo_presses.held_with(keys.hold_key),
                    *_combo_presses.held_with(keys.toggle_key))


def _on_shortcuts(event, keys: "hotkey_keys.Hotkeys", held_modifiers, devices, cfg) -> bool:
    """Paste Last Dictation's combo and the ones that act as they're
    pressed (_press_actions) for *event*, a key the combo dictation keys
    didn't pass on (combo_keys.Presses). True when *event* was one of them."""
    return (_on_paste_last(event, keys.paste_last_combo, held_modifiers, devices, cfg,
                           (keys.hold_key, keys.toggle_key))
            or _on_press_combo(event, _press_actions(
                keys.voice_cmds_combo, keys.prefs_combo, keys.wake_mute_combo),
                held_modifiers, devices))


def _on_key_event(event, keys: "hotkey_keys.Hotkeys", held_modifiers, devices, cfg: Settings,
                  svc, now: float) -> None:
    """Act on one key event read from a keyboard, TuxTalk's own aside."""
    track_modifier(held_modifiers, event)
    combo_up = event.value == 0 and event.code in (_combo_presses.held_with(keys.hold_key)
                                                   | _combo_presses.held_with(keys.toggle_key))
    if combo_up:
        # As for a Right Ctrl dictation key (_hide_modifier_hotkey): typing
        # that found it stuck waits for it again.
        modifier_hotkeys.note_released(event.code)
    if combo_up or (event.value == 0 and event.code == ctrl_kept.CODE):
        # Once no keyboard holds the real one. Any Left Ctrl coming up, not
        # only a dictation key's: the keys may have changed in Preferences
        # since TuxTalk pressed it again, and then nothing let go of it.
        ctrl_kept.let_go(devices)
    passed = _combo_presses.events(event, held_modifiers, (keys.hold_key, keys.toggle_key))
    # A combo dictation key's key typed without its modifiers is still the
    # end of TuxTalk's own shortcuts: Ctrl+Alt+P with Super+P dictating.
    if event not in passed and _on_shortcuts(event, keys, held_modifiers, devices, cfg):
        svc.last_activity = now
    for key_event in passed:
        # A hotkey counts as activity whether or not the auto-timeout is on
        # now: it can be switched on later, and must then count from the
        # last real use.
        if keys.used(key_event, held_modifiers,
                     rs.state.is_recording or rs.state.current.message.finishing):
            svc.last_activity = now
        _handle_key_event(key_event, keys.hold_key, keys.toggle_key, keys.voice_cmds_combo,
                          held_modifiers, devices, cfg, svc.input_device_idx,
                          paste_last_combo=keys.paste_last_combo,
                          prefs_combo=keys.prefs_combo,
                          wake_mute_combo=keys.wake_mute_combo)


def _read_key_events(devices, keys: "hotkey_keys.Hotkeys", held_modifiers, cfg: Settings, svc,
                     now: float) -> list:
    """Act on the key events waiting on *devices*; the devices that failed."""
    dead_devices = []
    for dev in keyboard_devices.devices_with_events(devices, _input_wait()):
        try:
            for event in dev.read():
                if event.type != ecodes.EV_KEY:
                    continue
                # Our own injected key events (see keyboard_grab) come back
                # through this same read; they are not input.
                if keyboard_grab.is_own_injected_event(dev, event):
                    continue
                _act_on(event, keys, held_modifiers, devices, cfg, svc, now)
        except BlockingIOError:
            pass
        except OSError as e:
            # Device unplugged or suspended mid-read. Drop it so we stop
            # polling a dead handle, but keep serving the others.
            logger.warning(f"Input device {getattr(dev, 'name', dev)} failed, dropping it: {e}")
            dead_devices.append(dev)
        except Exception as e:
            # Reading, not handling (_act_on): a bug here must not end the
            # hotkey loop, and so the service, without a word.
            logger.error(f"Error reading input events: {e}", exc_info=True)
    return dead_devices


def _act_on(event, keys: "hotkey_keys.Hotkeys", held_modifiers, devices, cfg: Settings, svc,
            now: float) -> None:
    """_on_key_event for one event, whatever goes wrong in it: the events
    read with it still count, a hold key's release among them, or the
    recording would run on with every keyboard grabbed. An error here is
    TuxTalk's, not the keyboard's, so the device stays."""
    try:
        _on_key_event(event, keys, held_modifiers, devices, cfg, svc, now)
    except Exception as e:
        # Never swallow silently: an unlogged exception here would turn
        # a microphone error into an unexplained keyboard lockup.
        logger.error(f"Error handling input event: {e}", exc_info=True)
