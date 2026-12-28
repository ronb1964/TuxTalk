"""The Voice Commands window: every voice command, a tab per group, in the
same cards as Help's Commands tab (commands_cards), so each group's heading
stands out and nothing has to be scrolled past to find it.

Opened from the tray menu → Voice Commands..., its key, or by saying "what
can I say".
"""

import os

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib

from tuxtalk.help import cards, commands_cards
from tuxtalk.help import text as help_text
from tuxtalk.commands import reference as commands_reference
from tuxtalk import languages
from tuxtalk.ui import style as ui_style, window_fit
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.settings_schema import COMMAND_LANGUAGES
from tuxtalk.ui.message_box import close_on_escape

logger = setup_logger(__name__)

# One window at a time: a second click brings the open one forward. Its
# tabs, and the command language and AI model they show (a note gives the
# AI's download size): built again when either has changed since.
_active_dialog = None
_active_tabs = None
_active_shows = None

WIDTH, HEIGHT = 900, 640

INTRO = tr("Hold your dictation key, say the command, let go. The commands are English "
           "words, whatever language you dictate in, or another language's as well with Voice "
           "commands in set to it in Preferences → Dictation → Language: German, or a first try "
           "in Spanish, French, Italian, Portuguese, Bulgarian or Russian.")
# With German on, each row shows its German words first and then the English
# ones, which still work: say so, or the English looks left over.
INTRO_GERMAN = tr("Hold your dictation key, say the command, let go. Voice commands are in "
                  "German and English: each row shows the German words first, and the English "
                  "ones after them work just the same. A few rows are English only, and say so.")
# Spanish and French are first tries with some commands only: say which, and
# where to help.
INTRO_SPANISH = tr("Hold your dictation key, say the command, let go. Voice commands are in "
                   "Spanish and English: rows with Spanish words show them first, and the "
                   "English ones work just the same. Spanish is a first try, written without a "
                   "Spanish speaker yet, and has most punctuation, line breaks, Enter and Tab; "
                   "the rest are English only for now. If a word sounds wrong, say so in "
                   "Discussion #60 on TuxTalk's GitHub.")
INTRO_FRENCH = tr("Hold your dictation key, say the command, let go. Voice commands are in "
                  "French and English: rows with French words show them first, and the "
                  "English ones work just the same. French is a first try, from a French "
                  "speaker's list, and has most punctuation, line breaks, Enter and Tab; the "
                  "rest are English only for now. If a word sounds wrong, say so in "
                  "Discussion #75 on TuxTalk's GitHub.")
# The later first tries, all written the same way so far: one text, the
# language named in it. A language added to the setting has it at once.
INTRO_FIRST_TRY = tr("Hold your dictation key, say the command, let go. Voice commands are in "
                     "{language} and English: rows with words in {language} show them first, "
                     "and the English ones work just the same. {language} is a first try, "
                     "written without a speaker of it yet, and has most punctuation, line breaks, "
                     "Enter and Tab; the rest are English only for now. If a word sounds wrong, "
                     "say so in Discussions on TuxTalk's GitHub.")
INTROS = {**{lang: INTRO_FIRST_TRY.format(language=languages.language_name(lang))
             for lang in COMMAND_LANGUAGES if lang != "en"},
          "de": INTRO_GERMAN, "es": INTRO_SPANISH, "fr": INTRO_FRENCH}
SNIPPETS = tr("<b>Snippets</b>: say a short phrase, get the full text. Add your own in "
              "<b>Preferences → Words</b>; wrap the text in <b>\"quotes\"</b> to type it "
              "exactly as written.")


def show_voice_commands_dialog():
    """Show the cheat sheet of every voice command, or bring the open one
    forward, in the command language set now. Returns the window (None when
    one was already open)."""
    global _active_dialog
    if _active_dialog is not None:
        # A body built again took the focus with it: on the tabs again.
        _show_body(_active_dialog).grab_focus()
        from tuxtalk.ui.raise_window import raise_window
        raise_window(_active_dialog)
        return None

    dialog = Gtk.Dialog(title=tr("Voice Commands"))
    dialog.set_default_size(window_fit.width_on_screen(WIDTH), HEIGHT)
    ui_style.use_tuxtalk_style(dialog)
    dialog.set_resizable(True)
    dialog.set_modal(False)
    dialog.set_position(Gtk.WindowPosition.CENTER)
    dialog.set_keep_above(True)
    close_on_escape(dialog)

    content = dialog.get_content_area()
    content.set_margin_top(8)
    content.set_margin_bottom(8)
    content.set_margin_start(12)
    content.set_margin_end(12)
    dialog.add_action_widget(Gtk.Button(label=tr("Close")), Gtk.ResponseType.CLOSE)
    dialog.connect("response", lambda d, r: d.destroy())

    def _on_destroy(widget):
        global _active_dialog, _active_tabs
        _active_dialog = _active_tabs = None
    dialog.connect("destroy", _on_destroy)

    _active_dialog = dialog
    tabs = _show_body(dialog)
    # Kept with the window, which the monitor lives as long as.
    dialog.settings_monitor = commands_cards.follow_settings(dialog, lambda: _refresh(dialog))
    dialog.show_all()
    # On the tabs, as in Help: the intro, which can be selected, would take
    # the focus first, and Left and Right would move a cursor in it.
    tabs.grab_focus()
    dialog.present()
    return dialog


def _refresh(dialog) -> None:
    """The settings saved while *dialog* is open: its body built again if
    what it shows changed, the keyboard back on the tabs if it was in the
    old body. Nothing for a window closed since the refresh was queued: it
    would leave its tabs behind for the next window to show."""
    if _active_dialog is not dialog:
        return
    old = _active_tabs
    focus = dialog.get_focus()
    held = focus is not None and focus.is_ancestor(old.get_parent())
    tabs = _show_body(dialog)
    if held and tabs is not old:
        tabs.grab_focus()


def _show_body(dialog):
    """Put the intro, a tab per group and the tip in *dialog*, the commands
    in the language set now and the tip with the key set now, unless it
    already shows them so; a body built again stays on the tab shown.
    Returns the tabs."""
    global _active_tabs, _active_shows
    from tuxtalk.ai import download as ai_download
    lang = commands_cards.command_language()
    hint_markup = _hint_markup()
    # The intro says "hold your dictation key".
    note = help_text.off_key_note("", says_hold=True)
    shows = (lang, ai_download.chosen(), hint_markup, note)
    shown = 0
    if _active_tabs is not None:
        if shows == _active_shows:
            return _active_tabs
        shown = _active_tabs.get_current_page()
        _active_tabs.get_parent().destroy()
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    body.pack_start(cards.paragraph(INTROS.get(lang, INTRO)), False, False, 0)
    if note:
        body.pack_start(cards.paragraph(f"<b>{note}</b>"), False, False, 0)
    tabs = _group_tabs()
    body.pack_start(tabs, True, True, 0)
    if hint_markup:
        hint = Gtk.Label()
        hint.set_markup(f'<span size="small" color="#888888">{hint_markup}</span>')
        hint.set_xalign(0.5)
        hint.set_margin_top(6)
        hint.set_margin_bottom(4)
        body.pack_start(hint, False, False, 0)
    dialog.get_content_area().pack_start(body, True, True, 0)
    body.show_all()
    tabs.set_current_page(shown)
    _active_tabs, _active_shows = tabs, shows
    return tabs


def _hint_markup():
    """The tip under the cheat sheet: the key that opens it, or where to set
    one; none on the Flatpak, which has no such key."""
    if os.environ.get("FLATPAK_ID"):
        return ""
    try:
        from tuxtalk.config import load_config
        hotkey = getattr(load_config(), "voice_commands_hotkey", "")
    except Exception as e:
        logger.warning(f"Could not read the Voice Commands key from the settings: {e}")
        hotkey = ""
    if hotkey:
        return tr("Tip: Press <b>{key}</b> anytime to open this reference").format(
            key=GLib.markup_escape_text(hotkey))
    return tr("Tip: Set a key for it in Preferences → Dictation → Show more shortcuts → "
              "Commands cheat sheet")


def _group_tabs():
    """A tab per group of commands, as Help's tabs look; the Dictation tab
    ends with how snippets work."""
    tabs = Gtk.Notebook()
    tabs.set_scrollable(True)
    tabs.get_accessible().set_name(tr("Voice command groups"))
    for group in commands_reference.GROUPS:
        extra = SNIPPETS if group == commands_reference.DICTATION else None
        tabs.append_page(commands_cards.group_page(group, extra),
                         Gtk.Label(label=commands_reference.GROUP_TITLES[group]))
    return tabs
