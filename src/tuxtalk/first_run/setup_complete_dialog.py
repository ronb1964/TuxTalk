"""Setup Complete, the last first-run screen: what was installed, the three
steps of dictating, a few tips, and either a way into Preferences or, when
the typing setup needs it, the restart.
"""

import os

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk

from tuxtalk.desktop import detect as desktop_detect, extension_helper
from tuxtalk.config import saved_hold_key
from tuxtalk.hotkeys.dictation_keys import shown_name
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.ui.message_box import show_message
from tuxtalk.ui.style import more_below_bar
from tuxtalk.ui.web_links import follow_links

logger = setup_logger(__name__)

_WIDTH = 480
# The marks to say in the tip, in each command language (German has its own tip).
_SAY_EXAMPLES = {"en": ("period", "comma", "new line"),
                 "fr": ("point", "virgule", "à la ligne"),
                 "es": ("punto", "coma", "nueva línea"),
                 "it": ("punto", "virgola", "a capo"),
                 "pt": ("ponto", "vírgula", "nova linha"),
                 "bg": ("точка", "запетая", "нов ред"),
                 "ru": ("точка", "запятая", "новая строка")}


def _open_preferences():
    """Launch the Preferences window as its own process, the same way the
    tray does (service_launcher.launch_preferences).

    Never raises: failing to open Preferences must not prevent the user from
    dismissing the final screen and getting on with dictating.
    """
    try:
        from tuxtalk.service_launcher import launch_preferences
        launch_preferences()
    except Exception as e:
        logger.warning(f"Could not open Preferences: {e}")


def _ready_tips(is_flatpak):
    """The dim lines under Setup Complete's three steps, as markup: the
    keys this user has, where the menu is, and launch at login when on."""
    from tuxtalk.config import load_config
    cfg = load_config()
    # In German for German voice commands even when the windows are English:
    # this line is how a German speaker learns the commands are theirs too.
    # Neither "sag" nor "Sagen Sie": "zum Beispiel" suits everyone. The menu
    # item is named as the menu shows it.
    menu_item = GLib.markup_escape_text(tr("Voice Commands...").rstrip("."))
    lang = getattr(cfg, "command_language", "en")
    tips = (['💡 <span lang="de">Sprachbefehle gehen auch auf Deutsch, zum Beispiel „Komma“, '
             '„neue Zeile“ oder „Enter drücken“. Alle Befehle stehen im TuxTalk-Menü unter '
             f'{menu_item}.</span>']
            if lang == "de"
            else ['💡 ' + tr('Say "{0}", "{1}" or "{2}" as you talk').format(
                *_SAY_EXAMPLES.get(lang, _SAY_EXAMPLES["en"]))])
    if not is_flatpak and getattr(cfg, "toggle_hotkey", ""):
        tips.append("⏯️ " + tr("Or tap <b>{key}</b> to start, and tap it again to stop").format(
            key=GLib.markup_escape_text(shown_name(cfg.toggle_hotkey))))
    # The portal registers only the two dictation keys, so not on the Flatpak.
    if not is_flatpak and getattr(cfg, "paste_last_hotkey", ""):
        tips.append("📋 " + tr("Typed into the wrong window? Press <b>{key}</b> to type it again")
                    .format(key=GLib.markup_escape_text(shown_name(cfg.paste_last_hotkey))))
    where = GLib.markup_escape_text(extension_helper.menu_location())
    if is_flatpak:
        # The desktop's shortcut settings hold the Flatpak's keys, not TuxTalk.
        tips.append("⚙️ " + GLib.markup_escape_text(desktop_detect.flatpak_hotkey_hint()))
        tips.append("⚙️ " + tr("Open the TuxTalk menu ({where}) for everything else")
                    .format(where=where))
    else:
        tips.append("⚙️ " + tr("Open the TuxTalk menu ({where}) to change these keys and more")
                    .format(where=where))
    # Onboarding turns on launch at login (appimage_copy._start_at_login) and
    # records it only once its file is written: say so, and where to turn it off.
    if getattr(cfg, "launch_at_login", False):
        tips.append("🔁 " + tr("TuxTalk will start automatically when you log in "
                              "(turn this off in Preferences → Dictation)"))
    return tips


def _centered(markup, top=0):
    """A centered line of markup."""
    label = Gtk.Label()
    label.set_markup(markup)
    label.set_halign(Gtk.Align.CENTER)
    label.set_justify(Gtk.Justification.CENTER)
    label.set_margin_top(top)
    return label


def _install_summary(vbox, appimage_installed, launcher_created):
    """Where the AppImage went and the menu entry, when first run did that."""
    if not (appimage_installed or launcher_created):
        return
    install_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    install_box.set_margin_top(10)
    if appimage_installed:
        install_box.pack_start(_centered(
            '<span>📁 ' + tr('Installed to: <b>{path}</b>').format(
                path='~/AppImages/TuxTalk.AppImage') + '</span>'), False, False, 0)
    if launcher_created:
        install_box.pack_start(_centered('<span>✅ ' + tr('Added to Applications menu') + '</span>'),
                               False, False, 0)
    vbox.pack_start(install_box, False, False, 0)


def _how_it_works(vbox, is_flatpak):
    """The three steps, naming the hold key the user has."""
    heading = Gtk.Label()
    heading.set_markup('<b>🚀 ' + tr('How It Works') + '</b>')
    heading.set_halign(Gtk.Align.START)
    vbox.pack_start(heading, False, False, 0)

    steps_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    steps_box.set_margin_start(5)
    steps_box.set_margin_top(5)
    hold_step = (tr("1. Hold your <b>Hold-to-talk</b> key") if is_flatpak
                 else tr("1. Hold {key}").format(
                     key=f"<b>{GLib.markup_escape_text(saved_hold_key())}</b>"))
    let_go = tr("3. Let go: your words are typed where your cursor is")
    for step in (hold_step, tr("2. Talk"), let_go):
        step_label = Gtk.Label()
        step_label.set_markup(f'<span>{step}</span>')
        step_label.set_halign(Gtk.Align.START)
        steps_box.pack_start(step_label, False, False, 0)
    vbox.pack_start(steps_box, False, False, 0)


def _tips(vbox, is_flatpak):
    """What is worth knowing on day one (_ready_tips), dim, under the steps."""
    for i, tip in enumerate(_ready_tips(is_flatpak)):
        tip_label = Gtk.Label()
        tip_label.set_markup(f'<span><i>{tip}</i></span>')
        tip_label.set_halign(Gtk.Align.START)
        tip_label.set_line_wrap(True)
        tip_label.set_margin_top(8 if i == 0 else 2)
        tip_label.set_opacity(0.85)
        vbox.pack_start(tip_label, False, False, 0)


def _note(markup, width=-1):
    """A wrapped, left-aligned note set apart from the line above."""
    label = Gtk.Label()
    label.set_markup(markup)
    follow_links(label)
    label.set_halign(Gtk.Align.START)
    label.set_xalign(0)
    label.set_margin_top(10)
    label.set_line_wrap(True)
    label.set_max_width_chars(width)
    return label


def _notes(vbox, extension_installed):
    """The feedback invitation, and the log-out note when the GNOME
    extension went in (it starts after logging out and back in)."""
    # A single, passive feedback invitation. It lives here on purpose: this
    # screen is seen once and dismissed, so the ask never interrupts dictation
    # later. The link opens in the user's default browser (follow_links).
    vbox.pack_start(_note(
        '<span>' + tr('Once you\'ve tried it out, I\'d love to hear how it\'s '
                      'working for you, good or bad. Leave a note on the '
                      '<a href="{url}">TuxTalk Discussions page</a>.').format(
            url="https://github.com/ronb1964/TuxTalk/discussions") + '</span>', width=55),
        False, False, 0)
    if extension_installed:
        vbox.pack_start(_note(
            '<span color="#FF9800">' + tr('<b>Log out and back in</b> to start the '
                                         'GNOME extension (TuxTalk in the top bar).')
            + '</span>'), False, False, 0)


def _restart_reminder(vbox):
    """The deferred restart reminder. It appears here, at the true end of
    setup (model downloaded, everything installed), instead of interrupting
    mid-onboarding where the user might reboot too early."""
    restart_sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
    restart_sep.set_margin_top(12)
    restart_sep.set_margin_bottom(8)
    vbox.pack_start(restart_sep, False, False, 0)

    reminder = _centered(
        '<span size="medium"><b>⚠️ ' + tr('One last step: restart your computer')
        + '</b></span>\n<span>' + tr('Typing and hotkeys need a restart to activate. '
                                     'Logging out is often not enough.') + '</span>')
    reminder.set_line_wrap(True)
    reminder.set_max_width_chars(50)
    vbox.pack_start(reminder, False, False, 0)


def _confirm_and_restart(dialog, button):
    """Restart computer now: ask first (a reboot closes everything), mark
    first run done, and reboot once the AppImage copy has finished."""
    resp = show_message(
        dialog, Gtk.MessageType.QUESTION, tr("Restart now?"),
        tr("Save any work in your other apps first — this will close everything."),
        [(tr("Cancel"), Gtk.ResponseType.CANCEL),
         (tr("Restart computer now"), Gtk.ResponseType.OK)],
        destructive=Gtk.ResponseType.OK)
    if resp != Gtk.ResponseType.OK:
        return
    # Mark onboarding complete BEFORE rebooting. The reboot happens here,
    # inside the dialog, so the normal completion path in tray/tray.py (which
    # calls mark_first_run_complete after this dialog returns) never runs
    # — without this the machine reboots mid-completion and the next
    # launch starts onboarding all over again.
    try:
        from tuxtalk.first_run.marker import mark_first_run_complete
        mark_first_run_complete()
    except Exception as e:
        # If we can't mark completion, DON'T reboot — a reboot now would
        # re-run the whole wizard on next launch. Keep the working session
        # and let the user restart manually once things are healthy.
        logger.error(f"Could not mark first run complete; aborting reboot: {e}")
        show_message(dialog,
                     Gtk.MessageType.WARNING,
                     tr("Couldn't finish setup"),
                     tr("TuxTalk couldn't save its setup state, so it won't restart "
                        "automatically. Please restart your computer yourself in a "
                        "moment to finish."))
        return
    from tuxtalk.install import appimage_copy
    appimage_copy.reboot_when_copied(dialog, button)


def _button(label, width, on_click, main=False):
    """A bottom button of the given width; *main* is the suggested one."""
    button = Gtk.Button(label=label)
    button.set_size_request(width, 35)
    if main:
        button.get_style_context().add_class("suggested-action")
    button.connect("clicked", on_click)
    return button


def _buttons(dialog, needs_restart, model_ready=True):
    """(box, main button). When a restart is owed, the choice IS restart now
    or later: dictation won't work until the reboot, so "Start Using
    TuxTalk!" would mislead. Otherwise start dictating, or adjust settings."""
    button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    button_box.set_halign(Gtk.Align.CENTER)
    button_box.set_margin_top(12)
    button_box.set_margin_bottom(16)

    def close(_button):
        dialog.response(Gtk.ResponseType.OK)

    if needs_restart:
        left = _button(tr("I'll restart later"), 150, close)
        main = _button(tr("Restart computer now"), 150,
                       lambda button: _confirm_and_restart(dialog, button), main=True)
    else:
        def open_preferences(_button):
            # Close this dialog too — leaving it floating above Preferences would
            # sit on top of the window the user just asked for.
            _open_preferences()
            dialog.response(Gtk.ResponseType.APPLY)     # not also the practice run
        # Setup is finished here, so it is safe to send the user to Preferences.
        left = _button(tr("Open Preferences"), 150, open_preferences)
        left.set_tooltip_text(
            tr("Adjust models, hotkeys, punctuation, the recording indicator and more"))
        # Without a model there's nothing to start using yet.
        main = _button(tr("Start Using TuxTalk!") if model_ready else tr("Continue"), 180, close,
                       main=True)
    button_box.pack_start(left, False, False, 0)
    button_box.pack_start(main, False, False, 0)
    return button_box, main


def _text_area(content):
    """(scrolled window, box inside it, height cap or None): the text
    scrolls only on a screen too short for it; the buttons stay below."""
    from tuxtalk.ui.window_fit import workarea_height
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scrolled.set_propagate_natural_height(True)
    avail = workarea_height()
    text_cap = max(240, avail - 96 - 80) if avail else None
    if text_cap:
        scrolled.set_max_content_height(text_cap)
    content.pack_start(scrolled, True, True, 0)

    vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    vbox.set_margin_start(25)
    vbox.set_margin_end(25)
    vbox.set_margin_top(20)
    vbox.set_margin_bottom(6)
    scrolled.add(vbox)
    return scrolled, vbox, text_cap


def show_setup_complete_dialog(appimage_installed=False, launcher_created=False,
                               needs_restart=False, extension_installed=False,
                               model_ready=True):
    """Show Setup Complete, the last first-run screen: ready to dictate. It
    says where the AppImage went (*appimage_installed*, to ~/AppImages/) and
    that a launcher was made (*launcher_created*); with *needs_restart*
    (typing and hotkey permissions changed this run) it asks for a restart
    and offers "Restart computer now"; with *extension_installed*, that the
    GNOME extension works after logging out and in. Without *model_ready*
    (no speech model downloaded) it says so instead of "ready to use".
    Returns whether to open Your first dictation (help/tours.py) once dictation
    is on: a tickbox, ticked, when dictating can work straight away."""
    from tuxtalk.ui.window_fit import fit_dialog_to_screen
    ready_now = model_ready and not needs_restart
    dialog = Gtk.Dialog(title=tr("TuxTalk - Ready!") if ready_now
                        else tr("TuxTalk - Setup Complete"))
    dialog.set_border_width(0)
    fit_dialog_to_screen(dialog, _WIDTH, -1)  # auto-height, resizable; capped when realized
    dialog.set_position(Gtk.WindowPosition.CENTER)
    dialog.set_keep_above(True)
    content = dialog.get_content_area()
    content.set_spacing(0)
    scrolled, vbox, text_cap = _text_area(content)

    vbox.pack_start(_centered('<span size="x-large"><b>' + tr('Setup Complete!') + '</b></span>'),
                    False, False, 0)
    ready = (tr('TuxTalk is ready to use.') if not needs_restart else
             tr('TuxTalk is ready to use once your computer restarts.'))
    vbox.pack_start(_centered(ready if model_ready else
                              '<span color="#FF9800">' + tr(
                                  '<b>The speech model isn\'t downloaded yet.</b>\n'
                                  'TuxTalk asks to download it when it starts.') + '</span>',
                              top=4), False, False, 0)
    _install_summary(vbox, appimage_installed, launcher_created)
    sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
    sep.set_margin_top(10)
    sep.set_margin_bottom(8)
    vbox.pack_start(sep, False, False, 0)
    is_flatpak = bool(os.environ.get("FLATPAK_ID"))
    _how_it_works(vbox, is_flatpak)
    _tips(vbox, is_flatpak)
    _notes(vbox, extension_installed)
    if needs_restart:
        _restart_reminder(vbox)
    button_box, main_button = _buttons(dialog, needs_restart, model_ready)

    # GTK sizes the scroller at its narrowest width, where the wrapped lines
    # are taller, and comes up short: ask for their height at the window's
    # width (less the side margins). Hidden widgets measure 0, so show first.
    vbox.show_all()
    _minimum, natural = vbox.get_preferred_height_for_width(_WIDTH - 50)
    scrolled.set_min_content_height(min(natural, text_cap) if text_cap else natural)

    content.pack_start(more_below_bar(scrolled), False, False, 0)
    practice = None
    if model_ready and not needs_restart:
        practice = Gtk.CheckButton(label=tr("Next, try a first dictation in a practice box"),
                                   active=True, halign=Gtk.Align.CENTER)
        practice.set_margin_top(10)
        content.pack_start(practice, False, False, 0)
    content.pack_start(button_box, False, False, 0)
    # Left to GTK, the focus went to the Discussions link in the scrolling
    # part, and on a short screen the window opened scrolled down to it with
    # "Setup Complete!" cut off, as Welcome did.
    dialog.set_focus(main_button)

    dialog.show_all()
    answer = dialog.run()
    wanted = answer == Gtk.ResponseType.OK and practice is not None and practice.get_active()
    dialog.destroy()
    return wanted
