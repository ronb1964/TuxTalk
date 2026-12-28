"""What the tray says once at start-up: an old TalkType Flatpak it stopped,
the update that just went in, the rename from TalkType and the chosen AI
model to download; the one question before TuxTalk turns on the desktop's
accessibility switch (a11y_switch), at a start or just after first-run
setup, and the "Turned on" message after a yes, Preferences' too
(show_a11y_on); and, on GNOME, why the sentence isn't fitted when TuxTalk's
extension isn't running. A dictation may be going on as any of them comes
up (offer_a11y_switch says how that's handled)."""
import os
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from tuxtalk.ai import download as ai_download  # noqa: E402
from tuxtalk import __version__, config  # noqa: E402
from tuxtalk.desktop import (a11y_switch, detect as desktop_detect, extension_helper,
                             gnome_extensions)
from tuxtalk.install import auto_update, rename_migration, update_install
from tuxtalk.help import whats_new
from tuxtalk.first_run import marker as first_run_marker
from tuxtalk.i18n import tr  # noqa: E402
from tuxtalk.logger import setup_logger  # noqa: E402
from tuxtalk.ui import notify as desktop_notices  # noqa: E402
from tuxtalk.ui.message_box import show_message  # noqa: E402

logger = setup_logger(__name__)

# Beside config.toml once the user has been told, at a start, that on GNOME
# fitting the sentence needs TuxTalk's extension too (uninstall.CONFIG_NAMES).
EXTENSION_TOLD_FILE = "gnome-extension-for-fitting-told"

OLD_FLATPAK_NOTICE_TITLE = tr("Stopped the old TalkType Flatpak")
OLD_FLATPAK_NOTICE_BODY = (
    tr("It was running next to TuxTalk, its new name, so everything you said "
       "would be typed twice. You can uninstall it from your software center, or "
       "with: flatpak uninstall io.github.ronb1964.TalkType"))


A11Y_QUESTION_TITLE = tr("Let dictation fit into your sentences?")
A11Y_QUESTION_BODY = (
    tr("TuxTalk can match capitals and spaces to the text around your cursor, so dictating "
       "into the middle of a sentence doesn't start with a capital. To see that text in most "
       "apps, it needs your desktop's accessibility switch on, the one screen readers use. "
       "It stays on until you turn it off in Preferences → Text → Fine-tuning. Apps use a "
       "little more memory with it on."))
A11Y_ON_TITLE = tr("Turned on")
A11Y_ON_BODY = (
    tr("Dictation now fits the sentence in apps that share the text around the cursor, like "
       "KDE and GNOME apps, Firefox, Chrome and Claude Desktop. An app that was already open "
       "may need to be closed and opened once, and Chrome and apps built on it always do. "
       "Anywhere else, dictation types as before."))
# On GNOME under Wayland only the extension says which app has the focus
# (focused_window.look), and without that no text around the cursor is read.
# The .deb, .rpm and AUR packages don't install it, so where it's missing
# the step is installing it, not the Extensions app.
A11Y_GNOME_EXTENSION = (
    tr(" On GNOME it also needs TuxTalk's GNOME extension, which tells TuxTalk which app "
       "you're in: {step}"))
EXTENSION_NEEDED_TITLE = tr("Dictation can't fit the sentence yet")
EXTENSION_NEEDED_BODY = (
    tr("TuxTalk's GNOME extension is {state}, and on GNOME it's how TuxTalk knows which app "
       "you're in, so dictating into the middle of a sentence still starts with a capital and "
       "ends with a period. {step}"))
# The first GNOME version the extension's metadata names (shell-version).
EXTENSION_FIRST_GNOME = 45
# What keeps the extension from running (_gnome_extension_missing): how the
# notice puts it, and what to do about it. ", system": installed by the
# distribution, where Preferences can't uninstall or update it.
EXTENSION_PROBLEMS = {
    "not installed": (tr("not installed"),
                      tr("Install it in Preferences → System → Show system check → Install "
                         "Extension, then log out and back in.")),
    "off": (tr("off"), tr("Turn it on in the Extensions app, then log out and back in.")),
    "all off": (tr("off, like all your extensions"),
                tr("Switch extensions on in the Extensions app, then log out and back in.")),
    "not working": (tr("not working, often after a GNOME upgrade"),
                    tr("Install it again in Preferences → System → Show system check: "
                       "Uninstall Extension, then Install Extension, then log out and back in. "
                       "Preferences → System → Check for Updates may also have a "
                       "newer one.")),
    "not working, system": (tr("not working, often after a GNOME upgrade"),
                            tr("Your distribution installed it: an update of its package may fix "
                               "it. Or install TuxTalk's own copy, which GNOME uses in its place: "
                               "Preferences → System → Show system check → Install Extension, "
                               "then log out and back in.")),
    "too old": (tr("not installed"),
                tr("It needs GNOME {version} or newer, so on this GNOME dictation types as it "
                   "always did. In a GNOME on Xorg session TuxTalk can tell which app you're in "
                   "without it.").format(version=EXTENSION_FIRST_GNOME)),
    "out of date": (tr("not made for this version of GNOME"),
                    tr("GNOME before version {version} can't run it. On a newer GNOME, "
                       "Preferences → System → Check for Updates may have a newer one; then "
                       "log out and back in.").format(version=EXTENSION_FIRST_GNOME)),
    "out of date, system": (tr("not made for this version of GNOME"),
                            tr("GNOME before version {version} can't run it. On a newer GNOME, "
                               "an update of your distribution's package may have a newer one, "
                               "or install TuxTalk's own copy, which GNOME uses in its place: "
                               "Preferences → System → Show system check → Install Extension, "
                               "then log out and back in.").format(
                                   version=EXTENSION_FIRST_GNOME)),
}


def handle_old_talktype_flatpak(stop=None, notify=None):
    """Stop an old TalkType Flatpak and say so; runs off the main thread, so
    the notice is handed to the main loop."""
    if stop is None:
        from tuxtalk.service_launcher import stop_old_talktype_flatpak as stop
    if notify is None:
        from tuxtalk.ui.notify import notify as _notify

        def notify(title, body):
            def show():
                _notify(title, body)
                return False    # once
            GLib.idle_add(show)
    try:
        if stop():
            notify(OLD_FLATPAK_NOTICE_TITLE, OLD_FLATPAK_NOTICE_BODY)
    except Exception as e:      # never stop the tray from starting
        logger.warning(f"Could not check for the pre-rename Flatpak: {e}")


def show_after_start(restart_service):
    """What's new or "Update Complete!" if this start follows an update,
    then the rename notice, never on top of it, then the chosen AI model
    offered, then the accessibility switch kept on or asked about
    (offer_a11y_switch_at_start).
    *restart_service* puts the service on a model just downloaded. False,
    for its GLib timer."""
    try:
        _show_update_complete_once()
    except Exception as e:
        logger.warning(f"Could not show the update notice: {e}")
    try:
        _show_rename_notice_once()
    except Exception as e:
        logger.warning(f"Could not show the rename notice: {e}")
    try:
        _offer_chosen_ai_model_once(restart_service)
    except Exception as e:
        logger.warning(f"Could not offer the chosen AI model: {e}")
    turned_on = False
    try:
        turned_on = offer_a11y_switch_at_start()
    except Exception as e:
        logger.warning(f"Could not offer the accessibility switch: {e}")
    try:
        if not turned_on:       # "Turned on" says it already, where it's needed
            _say_extension_needed_once()
    except Exception as e:
        logger.warning(f"Could not say that the GNOME extension is needed: {e}")
    return False


def offer_a11y_switch_at_start():
    """At the tray's start: the switch on again after a yes (a11y_switch.keep_on),
    or the question, unless first-run setup is still to come, which has it
    asked once the dictation service runs (offer_a11y_switch_after_setup).
    True when the question was asked and it was turned on."""
    a11y_switch.keep_on()
    return not first_run_marker.is_first_run() and offer_a11y_switch()


def offer_a11y_switch_after_setup():
    """The question, a moment after first-run setup started the dictation
    service. Asked at setup's end, it held the service back until it was
    answered: dictation didn't start for anyone who left it unanswered.
    False, for its GLib timer."""
    try:
        offer_a11y_switch()
    except Exception as e:
        logger.warning(f"Could not offer the accessibility switch: {e}")
    return False


def offer_a11y_switch(parent=None) -> bool:
    """Ask once whether TuxTalk may turn on the desktop's accessibility
    switch, unless it's on already (a screen reader, the user's own) or
    there's none to turn on. After a yes, say where it works and that an
    app already open may need a restart (show_a11y_on); True then.
    Enter alone says Not Now: TuxTalk's own auto-send presses Enter, and the
    question can come up while the user dictates, and it doesn't take the
    keyboard for the same reason."""
    if a11y_switch.answer() or a11y_switch.is_on() is not False:
        return False
    answer = show_message(parent, Gtk.MessageType.QUESTION, A11Y_QUESTION_TITLE,
                          A11Y_QUESTION_BODY, [(tr("Not Now"), Gtk.ResponseType.CANCEL),
                                               (tr("Turn On"), Gtk.ResponseType.OK)],
                          keep_above=True, default=Gtk.ResponseType.CANCEL, take_focus=False)
    if answer != Gtk.ResponseType.OK:
        a11y_switch.decline()
        return False
    if not a11y_switch.allow():
        return False
    show_a11y_on(parent)
    return True


def show_a11y_on(parent=None):
    """Say the switch is on (A11Y_ON_BODY), and on GNOME without TuxTalk's
    extension running that it's needed too, which then counts as the
    once-at-a-start notice (_say_extension_needed_once): it isn't said twice.
    Shown once the extension has been looked at, a moment later."""
    def show(missing):
        body = A11Y_ON_BODY
        if missing:
            body += A11Y_GNOME_EXTENSION.format(step=EXTENSION_PROBLEMS[missing][1])
        # A moment after the yes at a start, maybe mid-dictation: the keyboard
        # stays put. Over Preferences, whose tickbox asked, it's modal: the
        # keyboard goes to it, or none of Preferences' keys would work.
        show_message(parent, Gtk.MessageType.INFO, A11Y_ON_TITLE, body, keep_above=True,
                     take_focus=parent is not None)
        if missing:
            _remember_extension_told()
    _look_at_extension(show)


def _look_at_extension(deliver):
    """Call *deliver(_gnome_extension_missing())* on GTK's thread. On GNOME
    under Wayland the look asks GNOME Shell and GNOME's settings, which can
    take seconds, so it's made on a thread of its own: this is called from
    GTK's thread, at the tray's start or from Preferences."""
    if not _on_gnome_wayland():
        deliver(None)
        return

    def look():
        try:
            missing = _gnome_extension_missing()
        except Exception as e:
            logger.warning(f"Could not tell whether the GNOME extension runs: {e}")
            missing = None

        def hand_over():
            try:
                deliver(missing)
            except Exception as e:
                logger.warning(f"Could not say whether the GNOME extension is needed: {e}")
            return False
        GLib.idle_add(hand_over)
    threading.Thread(target=look, name="extension-look", daemon=True).start()


def _on_gnome_wayland() -> bool:
    """Where TuxTalk needs its GNOME extension to know the app with the focus."""
    return desktop_detect.is_gnome() and not desktop_detect.is_x11_session(os.environ)


def _gnome_extension_missing():
    """On GNOME under Wayland, what keeps TuxTalk's extension from running,
    as a key of EXTENSION_PROBLEMS; None when it runs, or is turned on and
    GNOME Shell just hasn't started it yet (at login, or before the logout
    after installing it), or when that can't be told. GNOME Shell's own
    info says first; the user's settings when Shell doesn't know it, since
    Shell loads extensions alongside the apps that start at login."""
    uuid = extension_helper.EXTENSION_UUID
    info = gnome_extensions.extension_info(uuid)
    if info:
        return _what_shell_says(info, uuid)
    if not gnome_extensions.is_installed_anywhere(uuid):
        # No copy runs on a GNOME older than its metadata names: installing
        # one would only bring "not made for this version" next time.
        version = gnome_extensions.shell_version()
        too_old = version is not None and version < EXTENSION_FIRST_GNOME
        return "too old" if too_old else "not installed"
    return _what_settings_say(uuid)


def _what_shell_says(info, uuid):
    """_gnome_extension_missing from GNOME Shell's *info* on the extension.
    Its "enabled" says the extension is on the user's list and not held off
    (disabled-extensions, the switch for all extensions), which settles it
    where GNOME's settings can't be read, as in the Flatpak. GNOME 44 and
    older don't send it; there INACTIVE (DISABLED) says the same, and a
    state on the way to running (loading, enabling) leaves it to the
    settings."""
    if gnome_extensions.is_running(info):
        return None
    state = info.get("state")
    if state in (gnome_extensions.STATE_ERROR, gnome_extensions.STATE_OUT_OF_DATE):
        problem = "not working" if state == gnome_extensions.STATE_ERROR else "out of date"
        # The one Preferences' Uninstall and Update Extension buttons work on.
        own = gnome_extensions.is_extension_installed(uuid)
        return problem if own else f"{problem}, system"
    if "enabled" not in info and state != gnome_extensions.STATE_INACTIVE:
        return _what_settings_say(uuid)
    if info.get("enabled"):
        return None
    return "all off" if gnome_extensions.user_extensions_disabled(timeout=2) else "off"


def _what_settings_say(uuid):
    """_gnome_extension_missing from GNOME's settings alone."""
    enabled = gnome_extensions.read_enabled_extensions(timeout=2)
    if enabled is None:
        return None         # unreadable: better nothing said than something wrong
    if uuid not in enabled:
        return "off"
    return "all off" if gnome_extensions.user_extensions_disabled(timeout=2) else None


def _extension_told_marker() -> str:
    """The file whose presence says the extension notice was given."""
    return os.path.join(os.path.dirname(config.CONFIG_PATH), EXTENSION_TOLD_FILE)


def _remember_extension_told():
    """Write the marker; a failed write is logged, and the notice comes back
    at the next start."""
    try:
        with open(_extension_told_marker(), "w"):
            pass
    except OSError as e:
        logger.warning(f"Could not remember that the GNOME extension notice was given: {e}")


def _say_extension_needed_once():
    """At a start, once: with the switch on, so dictation should fit the
    sentence, on GNOME with the extension not running, which stops it, say
    so and why. Those who turned the switch on before the "Turned on"
    message said it saw every dictation start with a capital and no reason
    why (issue #66)."""
    if os.path.exists(_extension_told_marker()) or not a11y_switch.is_on():
        return

    def say(missing):
        if not missing or os.path.exists(_extension_told_marker()):
            return
        state, step = EXTENSION_PROBLEMS[missing]
        show_message(None, Gtk.MessageType.INFO, EXTENSION_NEEDED_TITLE,
                     EXTENSION_NEEDED_BODY.format(state=state, step=step),
                     keep_above=True, take_focus=False)
        _remember_extension_told()
        logger.info(f"Said that fitting the sentence needs the GNOME extension ({missing})")
    _look_at_extension(say)


def _show_update_complete_once():
    """What's new in this release, once after an update to it, however it
    was installed (whats_new); else "Update Complete!", once, when the
    updater's marker says this start is the first of a new version
    (update_install.check_just_updated), or that the new one didn't start."""
    update_install.drop_previous_appimage()
    just_updated = update_install.check_just_updated()     # read once: it's deleted
    if just_updated == __version__:
        logger.error(f"The update didn't start; back on {__version__}")
        auto_update.note_told()
        show_message(None, Gtk.MessageType.ERROR, tr("The update didn't start"),
                     tr("TuxTalk's new version didn't start on this computer, so TuxTalk went "
                        "back to {version}. Check for Updates still offers the new one.").format(
                            version=__version__),
                     keep_above=True, wait=False, take_focus=False)
        return
    if auto_update.just_went_in():
        # Nobody asked for it just now, and it can come up mid-sentence: a
        # notification only, and What's new waits for the next start.
        desktop_notices.notify(
            tr("TuxTalk is now version {version}").format(version=__version__),
            tr("It updated by itself. About TuxTalk, in its menu, says what's new."))
        return
    if whats_new.show_once() or not just_updated:
        return
    show_message(None, Gtk.MessageType.INFO, tr("Update Complete!"),
                 tr("TuxTalk has been updated to <b>v{version}</b>\n\nThe update was "
                    "installed automatically and TuxTalk has restarted with the new "
                    "version.").format(version=__version__),
                 keep_above=True, markup=True)



# The start-up question for someone with the AI on whose chosen model isn't
# downloaded but the other one is: the larger one after an update from before
# 0.26, or the smaller one on a computer with little memory (#63).
MODEL_OFFERS = {
    "large": (tr("A better AI for TuxTalk"),
              tr("TuxTalk's AI now uses a bigger model that keeps your meaning far better when it "
                 "fixes a self-correction or rewrites your text. It's a one-time download of "
                 "{size}, and the old model is deleted afterwards. It needs about {memory} of "
                 "memory while it's on.\n\n"
                 "Until then the one you have keeps working. Later, it's in Preferences, Text.")),
    "small": (tr("A lighter AI for this computer"),
              tr("TuxTalk's AI needs about {other_memory} of memory while it's on, a lot for this "
                 "computer, and it can slow dictation down. A smaller model needs about {memory}, "
                 "though it makes more mistakes when it rewrites text. It's a one-time download "
                 "of {size}, and the larger model is deleted afterwards.\n\n"
                 "Until then the one you have keeps working. Later, it's the Download button "
                 "in Preferences, Text. To keep the larger one, pick it in Fine-tuning, "
                 "AI model.")),
}


def _offer_chosen_ai_model_once(restart_service):
    """Ask once, for someone with the AI on and only the model not chosen
    downloaded, whether to fetch the chosen one now; then restart the
    service onto it. Asked or not, Preferences offers it until it's there.
    Not Now is the default: the question can come up mid-dictation."""
    cfg = config.load_config()
    choice = ai_download.chosen(cfg.ai_model)
    marker = os.path.join(os.path.dirname(config.CONFIG_PATH), ai_download.OFFERED_FILES[choice])
    if (os.path.exists(marker) or not any(getattr(cfg, f) for f in ai_download.FEATURES)
            or not ai_download.chosen_model_waiting(cfg.ai_model)):
        return
    model = ai_download.MODELS[choice]
    other = ai_download.MODELS[ai_download.other(choice)]
    title, body = MODEL_OFFERS[choice]
    answer = show_message(None, Gtk.MessageType.QUESTION, title,
                          body.format(size=model.size_text, memory=model.memory_text,
                                      other_memory=other.memory_text),
                          [(tr("Not Now"), Gtk.ResponseType.CANCEL),
                           (tr("Download"), Gtk.ResponseType.OK)],
                          keep_above=True, default=Gtk.ResponseType.CANCEL, take_focus=False)
    with open(marker, "w"):
        pass
    from tuxtalk.ui.download_progress_dialog import download_chosen_ai_model
    if answer == Gtk.ResponseType.OK and download_chosen_ai_model():
        logger.info(f"Downloaded {model.name}; restarting the service onto it")
        restart_service()


def _show_rename_notice_once():
    """'TalkType is now TuxTalk', once, after this start converted an old
    TalkType install (rename_migration leaves a marker for it). It is cleared
    only once the message has been seen, so quitting first just shows it on
    the next start."""
    folder = os.path.dirname(config.CONFIG_PATH)
    if not rename_migration.notice_pending(folder):
        return
    show_message(None, Gtk.MessageType.INFO, tr("TalkType is now TuxTalk"), "\n\n".join((
        tr("Same app, new name. Your settings, models, snippets and stats all came "
           "across. Look for TuxTalk in your app menu from now on."),
        tr("Why the change: another company owns the name TalkType for dictation "
           "software."))), [(tr("Got it"), Gtk.ResponseType.OK)], keep_above=True)
    rename_migration.notice_shown(folder)
    logger.info("Rename to TuxTalk: showed the one-time notice")
