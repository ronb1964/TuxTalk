"""What the tray says once at start-up, about what happened before it: an
old TalkType Flatpak it stopped, the update that just went in, and the
rename from TalkType; and the one question before TuxTalk turns on the
desktop's accessibility switch (a11y_switch), asked here, at a start or
just after first-run setup. Only from the tray's start, though a dictation may be
going on then (offer_a11y_switch says how that's handled)."""
import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from .logger import setup_logger  # noqa: E402
from .message_box import show_message  # noqa: E402

logger = setup_logger(__name__)

# Beside config.toml once the user has been told, at a start, that on GNOME
# fitting the sentence needs TuxTalk's extension too (uninstall.CONFIG_NAMES).
EXTENSION_TOLD_FILE = "gnome-extension-for-fitting-told"

OLD_FLATPAK_NOTICE_TITLE = "Stopped the old TalkType Flatpak"
OLD_FLATPAK_NOTICE_BODY = (
    "It was running next to TuxTalk, its new name, so everything you said "
    "would be typed twice. You can uninstall it from your software center, or "
    "with: flatpak uninstall io.github.ronb1964.TalkType")


A11Y_QUESTION_TITLE = "Let dictation fit into your sentences?"
A11Y_QUESTION_BODY = (
    "TuxTalk can match capitals and spaces to the text around your cursor, so dictating "
    "into the middle of a sentence doesn't start with a capital. To see that text in most "
    "apps, it needs your desktop's accessibility switch on, the one screen readers use. "
    "It stays on until you turn it off in Preferences. Apps use a little more memory with "
    "it on.")
A11Y_ON_TITLE = "Turned on"
A11Y_ON_BODY = (
    "Dictation now fits the sentence in apps that share the text around the cursor, like "
    "KDE and GNOME apps, Firefox, Chrome and Claude Desktop. An app that was already open "
    "may need to be closed and opened once, and Chrome and apps built on it always do. "
    "Anywhere else, dictation types as before.")
# On GNOME under Wayland only the extension says which app has the focus
# (focused_window.look), and without that no text around the cursor is read.
# The .deb, .rpm and AUR packages don't install it, so where it's missing
# the step is installing it, not the Extensions app.
A11Y_GNOME_EXTENSION = (
    " On GNOME it also needs TuxTalk's GNOME extension, which tells TuxTalk which app "
    "you're in: {step}")
EXTENSION_NEEDED_TITLE = "Dictation can't fit the sentence yet"
EXTENSION_NEEDED_BODY = (
    "TuxTalk's GNOME extension is {state}, and on GNOME it's how TuxTalk knows which app "
    "you're in, so dictating into the middle of a sentence still starts with a capital and "
    "ends with a period. {step}")
EXTENSION_TURN_ON = "Turn it on in the Extensions app, then log out and back in."
EXTENSION_INSTALL = ("Install it in Preferences → Advanced → Show system check → "
                     "Install Extension, then log out and back in.")


def handle_old_talktype_flatpak(stop=None, notify=None):
    """Stop an old TalkType Flatpak and say so; runs off the main thread, so
    the notice is handed to the main loop."""
    if stop is None:
        from .service_launcher import stop_old_talktype_flatpak as stop
    if notify is None:
        from .notify import notify as _notify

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
    """"Update Complete!" if this start follows an update, then the rename
    notice, never on top of it, then the chosen AI model offered, then the
    accessibility switch kept on or asked about (offer_a11y_switch_at_start).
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
    try:
        offer_a11y_switch_at_start()
    except Exception as e:
        logger.warning(f"Could not offer the accessibility switch: {e}")
    try:
        _say_extension_needed_once()
    except Exception as e:
        logger.warning(f"Could not say that the GNOME extension is needed: {e}")
    return False


def offer_a11y_switch_at_start():
    """At the tray's start: the switch on again after a yes (a11y_switch.keep_on),
    or the question, unless first-run setup is still to come, which has it
    asked once the dictation service runs (offer_a11y_switch_after_setup)."""
    from . import a11y_switch, first_run_marker
    a11y_switch.keep_on()
    if not first_run_marker.is_first_run():
        offer_a11y_switch()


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


def offer_a11y_switch(parent=None):
    """Ask once whether TuxTalk may turn on the desktop's accessibility
    switch, unless it's on already (a screen reader, the user's own) or
    there's none to turn on. After a yes, say where it works and that an
    app already open may need a restart.
    Enter alone says Not Now: TuxTalk's own auto-send presses Enter, and the
    question can come up while the user dictates, and it doesn't take the
    keyboard for the same reason."""
    from . import a11y_switch
    if a11y_switch.answer() or a11y_switch.is_on() is not False:
        return
    answer = show_message(parent, Gtk.MessageType.QUESTION, A11Y_QUESTION_TITLE,
                          A11Y_QUESTION_BODY, [("Not Now", Gtk.ResponseType.CANCEL),
                                               ("Turn On", Gtk.ResponseType.OK)],
                          keep_above=True, default=Gtk.ResponseType.CANCEL, take_focus=False)
    if answer != Gtk.ResponseType.OK:
        a11y_switch.decline()
    elif a11y_switch.allow():
        show_message(parent, Gtk.MessageType.INFO, A11Y_ON_TITLE, a11y_on_body(),
                     keep_above=True)


def a11y_on_body() -> str:
    """What's said once the switch is on: A11Y_ON_BODY, and on GNOME without
    TuxTalk's extension that it's needed too, which then counts as the
    once-at-a-start notice (_say_extension_needed_once): it isn't said twice."""
    missing = _gnome_extension_missing()
    if not missing:
        return A11Y_ON_BODY
    _remember_extension_told()
    return A11Y_ON_BODY + A11Y_GNOME_EXTENSION.format(step=_extension_step(missing))


def _gnome_extension_missing():
    """On GNOME under Wayland, "not installed" or "off" when TuxTalk's
    extension is; None when it runs, or is turned on and GNOME Shell just
    hasn't started it yet (at login, or before the logout after installing
    it), or anywhere else. It goes by the user's own setting, since Shell
    loads extensions alongside the apps that start at login."""
    from . import desktop_detect, extension_helper, gnome_extensions
    if not desktop_detect.is_gnome() or desktop_detect.is_x11_session(os.environ):
        return None
    if not extension_helper.is_extension_installed():
        return "not installed"
    if extension_helper.is_extension_enabled():
        return None
    enabled = gnome_extensions.read_enabled_extensions(timeout=5)
    if enabled is None or extension_helper.EXTENSION_UUID in enabled:
        return None         # unreadable: better nothing said than something wrong
    return "off"


def _extension_step(missing) -> str:
    """How to get the extension going, for *missing* (_gnome_extension_missing)."""
    return EXTENSION_INSTALL if missing == "not installed" else EXTENSION_TURN_ON


def _extension_told_marker() -> str:
    """The file whose presence says the extension notice was given."""
    from . import config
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
    sentence, on GNOME with the extension off or not installed, which stops
    it, say so. Those who turned the switch on before the "Turned on" message
    said it saw every dictation start with a capital and no reason why
    (issue #66)."""
    from . import a11y_switch
    if os.path.exists(_extension_told_marker()) or not a11y_switch.is_on():
        return
    missing = _gnome_extension_missing()
    if not missing:
        return
    body = EXTENSION_NEEDED_BODY.format(state=missing, step=_extension_step(missing))
    show_message(None, Gtk.MessageType.INFO, EXTENSION_NEEDED_TITLE, body,
                 keep_above=True, take_focus=False)
    _remember_extension_told()
    logger.info("Said that fitting the sentence needs the GNOME extension")


def _show_update_complete_once():
    """"Update Complete!", once, when the updater's marker says this start
    is the first of a new version (update_install.check_just_updated)."""
    from . import __version__, update_install
    if not update_install.check_just_updated():
        return
    show_message(None, Gtk.MessageType.INFO, "Update Complete!",
                 f"TuxTalk has been updated to <b>v{__version__}</b>\n\n"
                 "The update was installed automatically and "
                 "TuxTalk has restarted with the new version.",
                 keep_above=True, markup=True)



# The start-up question for someone with the AI on whose chosen model isn't
# downloaded but the other one is: the larger one after an update from before
# 0.26, or the smaller one on a computer with little memory (#63).
MODEL_OFFERS = {
    "large": ("A better AI for TuxTalk",
              "TuxTalk's AI now uses a bigger model that keeps your meaning far better when it "
              "fixes a self-correction or rewrites your text. It's a one-time download of "
              "{size}, and the old model is deleted afterwards. It needs about {memory} of "
              "memory while it's on.\n\n"
              "Until then the one you have keeps working. Later, it's in Preferences, Advanced."),
    "small": ("A lighter AI for this computer",
              "TuxTalk's AI needs about {other_memory} of memory while it's on, a lot for this "
              "computer, and it can slow dictation down. A smaller model needs about {memory}, "
              "though it makes more mistakes when it rewrites text. It's a one-time download "
              "of {size}, and the larger model is deleted afterwards.\n\n"
              "Until then the one you have keeps working. Later, it's the Download button "
              "in Preferences, Advanced. To keep the larger one, pick it in Fine-tuning, "
              "AI model."),
}


def _offer_chosen_ai_model_once(restart_service):
    """Ask once, for someone with the AI on and only the model not chosen
    downloaded, whether to fetch the chosen one now; then restart the
    service onto it. Asked or not, Preferences offers it until it's there.
    Not Now is the default: the question can come up mid-dictation."""
    from . import ai_download, config
    cfg = config.load_config()
    choice = ai_download.chosen(cfg.ai_model)
    marker = os.path.join(os.path.dirname(config.CONFIG_PATH), ai_download.OFFERED_FILES[choice])
    if (os.path.exists(marker) or not (cfg.ai_corrections or cfg.voice_editing)
            or not ai_download.chosen_model_waiting(cfg.ai_model)):
        return
    model = ai_download.MODELS[choice]
    other = ai_download.MODELS[ai_download.other(choice)]
    title, body = MODEL_OFFERS[choice]
    answer = show_message(None, Gtk.MessageType.QUESTION, title,
                          body.format(size=model.size_text, memory=model.memory_text,
                                      other_memory=other.memory_text),
                          [("Not Now", Gtk.ResponseType.CANCEL),
                           ("Download", Gtk.ResponseType.OK)],
                          keep_above=True, default=Gtk.ResponseType.CANCEL, take_focus=False)
    with open(marker, "w"):
        pass
    from .download_progress_dialog import download_chosen_ai_model
    if answer == Gtk.ResponseType.OK and download_chosen_ai_model():
        logger.info(f"Downloaded {model.name}; restarting the service onto it")
        restart_service()


def _show_rename_notice_once():
    """'TalkType is now TuxTalk', once, after this start converted an old
    TalkType install (rename_migration leaves a marker for it). It is cleared
    only once the message has been seen, so quitting first just shows it on
    the next start."""
    from . import config, rename_migration
    folder = os.path.dirname(config.CONFIG_PATH)
    if not rename_migration.notice_pending(folder):
        return
    show_message(None, Gtk.MessageType.INFO, "TalkType is now TuxTalk", "\n\n".join((
        "Same app, new name. Your settings, models, snippets and stats all came "
        "across. Look for TuxTalk in your app menu from now on.",
        "Why the change: another company owns the name TalkType for dictation "
        "software.")), [("Got it", Gtk.ResponseType.OK)], keep_above=True)
    rename_migration.notice_shown(folder)
    logger.info("Rename to TuxTalk: showed the one-time notice")
