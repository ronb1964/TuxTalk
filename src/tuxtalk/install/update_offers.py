"""What TuxTalk says by itself on starting after an update: a better setup
for this computer (once, a notification), and the offers of what it brings
that the computer doesn't have yet: a hotkey helper new enough for this
TuxTalk (asked at every start until it's updated: without it the dictation
keys can stop working, a Shift can stick, or on KDE Plasma Num Lock goes
off) and Parakeet
Ultra (asked once). At most one offer a start, so two never stack.

They come up while people may be typing, so they leave the keyboard where
it is (dictated words must not land in the box, nor a space press a
button), and Not Now is the default: an Enter meant for their own window
must not start a download or a password prompt.
"""
import os
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from tuxtalk.i18n import tr  # noqa: E402
from tuxtalk.logger import setup_logger  # noqa: E402
from tuxtalk.plain_words import listed  # noqa: E402

logger = setup_logger(__name__)

# Seconds after the tray starts: the dictation service is up by then, and
# the desktop has finished opening what it opens at login.
OFFER_AFTER_S = 20
NOTICE_AFTER_S = 15


def start(restart) -> None:
    """Make this start's notice and offer once dictation is running;
    *restart*(None) restarts dictation onto what was updated."""
    GLib.timeout_add_seconds(NOTICE_AFTER_S, maybe_show_recommend_notice)
    GLib.timeout_add_seconds(OFFER_AFTER_S, _offer_in_turn, restart)


def _offer_in_turn(restart) -> bool:
    """A GLib timeout: True (ask again next tick) until the dictation service
    is up, then the hotkey helper's offer or, without one, Parakeet Ultra's."""
    from tuxtalk.first_run.marker import is_first_run
    from tuxtalk.service_launcher import find_service_pids
    if is_first_run():
        return False
    if not find_service_pids():
        return True
    if not offer_helper_update():
        maybe_offer_parakeet_update(restart)
    return False


# --- The hotkey helper ----------------------------------------------------------

def offer_helper_update() -> bool:
    """While the installed hotkey helper is older than the one this TuxTalk
    or a dictation key set needs, lets a Shift stick, or turns Num Lock off
    on KDE Plasma (secure_input.update_reason), ask to update it, at every
    start until it is. True when it asked. One only older than the helper this TuxTalk
    brings, with nothing wrong here, is left to System check, which offers
    it without asking. The Flatpak has no helper to update."""
    try:
        from tuxtalk.hotkeys import secure_input
        if os.environ.get("FLATPAK_ID") or not secure_input.is_installed():
            return False
        running = secure_input.running_version()
        reason = secure_input.update_reason(running)
        if reason is None:
            return False
        if _ask_helper_update(running, reason):
            update_helper(say_helper_updated)
        else:
            logger.info("Hotkey helper update offer: not now")
        return True
    except Exception as e:
        logger.warning(f"Hotkey helper update offer skipped: {e}")
        return False


def helper_update_text(running, reason) -> str:
    """What the offer says to someone running helper version *running*,
    asked about for *reason* (secure_input.update_reason)."""
    from tuxtalk.hotkeys import secure_input
    from tuxtalk.hotkeys.hotkey_helper import VERSION
    # Only this person's own keys: one they don't use says nothing to them.
    keys = [key for key in dict.fromkeys(secure_input.saved_keys())
            if key and not secure_input.hears_key(running, key)]
    if missed := secure_input.missed_keyboard_reason(running):
        why = tr("{reason}, so your dictation keys may not work until it's updated.").format(
            reason=missed)
    # Num Lock before keys this person doesn't use, when their own keys work:
    # a key that helper can't report says nothing to them unless it's theirs.
    elif reason == "lights":
        why = tr("{reason}, so the number pad can stop typing numbers until it's "
                 "updated.").format(reason=secure_input.lock_lights_reason(running))
    elif reason == "shift":
        why = secure_input.stuck_shift_reason(running) + "."
    elif keys:
        why = (tr("Until it's updated, {keys} can't be a dictation key, and it misses this "
                  "version's fixes.") if len(keys) == 1
               else tr("Until it's updated, {keys} can't be dictation keys, and it misses "
                       "this version's fixes.")).format(keys=listed(keys))
    elif reason == "keys":
        why = secure_input.outdated_reason(running) + "."
    else:
        why = tr("The new one has fixes the one you have doesn't get.")
    return (tr("The hotkey helper is the small background service that reads your dictation "
               "keys. This computer runs version {running}, and this TuxTalk brings "
               "{version}.").format(running=running, version=VERSION) + " " + why + "\n\n"
            + tr("Updating asks for your password once. No restart is needed. Until it's "
                 "updated, TuxTalk asks each time it starts."))


def _ask_helper_update(running, reason) -> bool:
    """The question; True for Update Helper."""
    from tuxtalk.ui.message_box import show_message
    answer = show_message(
        None, Gtk.MessageType.QUESTION, tr("TuxTalk's hotkey helper needs an update"),
        helper_update_text(running, reason),
        [(tr("Not Now"), Gtk.ResponseType.CANCEL), (tr("Update Helper"), Gtk.ResponseType.OK)],
        keep_above=True, default=Gtk.ResponseType.CANCEL, take_focus=False)
    return answer == Gtk.ResponseType.OK


# update_helper's thread, by which updating_helper knows it.
_HELPER_UPDATE = "helper-update"


def updating_helper() -> bool:
    """Whether update_helper waits for the password or installs. TuxTalk must
    not quit meanwhile: root's shell reads the helper from it, and would run
    the half it has."""
    return any(thread.name == _HELPER_UPDATE for thread in threading.enumerate())


def update_helper(done) -> None:
    """Update the hotkey helper as System check's button does, off the GTK
    thread (pkexec waits for the password), then *done*(ok, message) on
    GTK's thread. Dictation needn't restart: the service's helper connection
    comes back within a second (hotkey_helper_client) and asks for its keys
    again, and a restart would throw away a dictation under way."""
    from tuxtalk.hotkeys import secure_input

    def work():
        try:
            ok, message = secure_input.install_with_pkexec()
        except Exception as e:
            logger.warning(f"Updating the hotkey helper failed: {e}")
            ok, message = False, str(e)

        def finish():
            done(ok, message)
            return False        # once
        GLib.idle_add(finish)
    threading.Thread(target=work, daemon=True, name=_HELPER_UPDATE).start()


def say_helper_updated(ok, message, source="from the offer at start") -> None:
    """An update nobody is waiting on is over (the offer's, or one that
    outlasted Preferences' wait): say so, or that it wasn't updated (a
    cancelled password prompt says nothing more: the offer comes back next
    start). *source* says in the log where it was asked for."""
    from tuxtalk.ui.notify import notify
    if ok:
        logger.info(f"Updated the hotkey helper {source}")
        notify(tr("Hotkey helper updated"), tr("Your dictation keys use it straight away."))
    elif "cancelled" in message.lower():
        logger.info("Hotkey helper update: the password prompt was cancelled")
    else:
        logger.warning(f"Hotkey helper update failed: {message}")
        notify(tr("The hotkey helper wasn't updated"),
               message + " " + tr("TuxTalk offers it again when it next starts."))


# --- Parakeet Ultra -------------------------------------------------------------

def _offer_parakeet_update(device):
    """Ask, then download. True when Parakeet Ultra arrived, False when the
    user said no or cancelled, None when the download failed (ask again on
    the next start)."""
    from tuxtalk.ui.message_box import show_message
    from tuxtalk.engines.model_helper import download_parakeet_update, parakeet_update_size
    size_text = parakeet_update_size(device)
    answer = show_message(
        None, Gtk.MessageType.QUESTION, tr("Parakeet got more accurate"),
        tr("TuxTalk now uses Parakeet Ultra, a retrained Parakeet that makes fewer mistakes at "
           "the same speed. It's a one-time {size} download, and your Parakeet keeps working "
           "while it downloads.").format(size=size_text),
        [(tr("Not Now"), Gtk.ResponseType.CANCEL),
         (tr("Download ({size})").format(size=size_text), Gtk.ResponseType.OK)],
        keep_above=True, default=Gtk.ResponseType.CANCEL, take_focus=False)
    if answer != Gtk.ResponseType.OK:
        logger.info("Parakeet Ultra offer: not now")
        return False
    updated = download_parakeet_update(device)
    if updated is None:
        from tuxtalk.ui.notify import notify
        notify(tr("The Parakeet update didn't finish"),
               tr("TuxTalk will offer it again the next time it starts."))
    return updated


def maybe_offer_parakeet_update(restart) -> None:
    """Once, on the first start after updating: offer someone still on the
    original Parakeet v3 the download of Parakeet Ultra (engines/parakeet_ultra.py),
    then *restart* dictation onto it. Their Parakeet works either way."""
    try:
        from tuxtalk.config import load_config, save_changes
        cfg = load_config()
        if cfg.parakeet_update_offered:
            return
        from tuxtalk.engines.model_helper import parakeet_update_needed
        device = parakeet_update_needed(cfg)
        if device is None:
            return
        updated = _offer_parakeet_update(device)
        if updated is None:
            return
        save_changes(parakeet_update_offered=True)
        if updated:
            logger.info(f"Parakeet Ultra downloaded ({device}); restarting dictation onto it")
            restart(None)
    except Exception as e:
        logger.warning(f"Parakeet update offer skipped: {e}")


# --- The recommended setup ------------------------------------------------------

def recommend_notice_text(setup):
    """The one-time notice for an existing user whose setup isn't the
    recommended one. *setup* is recommend.Setup; its title says what and where."""
    return setup.title + ". " + tr("Choose Performance → Recommended for this computer in "
                                   "the TuxTalk menu to switch.")


def maybe_show_recommend_notice():
    """Once, on the first start after updating: tell existing users when the
    recommended setup differs from theirs. Never on first run
    (first run sets recommend_notice_shown) or the Flatpak. Runs as a GLib
    timeout: True (ask again) until the dictation service is up, then False."""
    try:
        from tuxtalk.config import load_config
        from tuxtalk.first_run.marker import is_first_run
        if os.environ.get("FLATPAK_ID") or is_first_run():
            return False
        from tuxtalk.service_launcher import find_service_pids
        if not find_service_pids():
            return True        # the service isn't up yet: ask again next tick
        if load_config().recommend_notice_shown:
            return False
        # Looking at the hardware runs nvidia-smi and the Vulkan probe,
        # seconds when a driver is slow: not on GTK's thread.
        threading.Thread(target=_compare_with_recommendation, daemon=True,
                         name="recommend-notice").start()
    except Exception as e:      # a nicety: never worth breaking the tray's timer
        logger.info(f"Recommended-setup notice skipped: {e}")
    return False


def _compare_with_recommendation():
    """On its own thread: the recommended setup, when it differs from the
    one in use, handed to GTK's thread to tell."""
    from tuxtalk.engines import language_limit, recommend
    from tuxtalk.config import load_config
    try:
        cfg = load_config()
        better = recommend.differs_from_recommendation(cfg, language_limit.dictated(cfg),
                                                       recommend.detect_hardware(cfg))
    except Exception as e:      # a nicety, as above
        logger.info(f"Recommended-setup notice skipped: {e}")
        return
    GLib.idle_add(_tell_about_recommendation, better)


def _tell_about_recommendation(better):
    """On GTK's thread, where the tray saves its settings: the notice, if
    *better* is a setup, and that it's been given."""
    from tuxtalk.config import save_changes
    try:
        if better is not None:
            from tuxtalk.ui.notify import notify as _notify
            _notify(tr("A better setup for this computer"), recommend_notice_text(better))
            logger.info(f"Told the user about the recommended setup: {better.title}")
        save_changes(recommend_notice_shown=True)
    except Exception as e:      # a nicety, as above
        logger.info(f"Recommended-setup notice not recorded: {e}")
    return False
