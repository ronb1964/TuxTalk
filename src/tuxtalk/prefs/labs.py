"""Preferences, Labs tab: the experiments, each in a card of its own:
editing by voice, lists and paragraphs, apps and windows by voice, While
you talk (Type at pause, prefs/type_at_pause.py) and the wake word
(prefs/wake_words.py). Not built
on the Flatpak: its portal input can't see Shift or send Ctrl+C, so none of
them work there yet."""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from tuxtalk import explain
from tuxtalk.help import dialog as help_dialog, tours
from tuxtalk.wake import words as wake_words
from tuxtalk.commands.reference import LABS_ACTIONS, LABS_EDIT, LABS_SELECT
from tuxtalk.hotkeys.dictation_keys import shown_name
from tuxtalk.i18n import tr
from tuxtalk.prefs.ai import ai_model
from tuxtalk.prefs.tab import Page, Tab, setting
from tuxtalk.prefs.type_at_pause import TypeAtPause
from tuxtalk.prefs.wake_words import WakeWords
from tuxtalk.ui.web_links import follow_links


class LabsTab(Tab):
    """The Labs tab. Type at pause's live test holds the microphone, so the
    window stops it (stop) when another tab or window is shown."""

    def __init__(self, win):
        super().__init__(win)
        self.type_at_pause = TypeAtPause(win)

    def stop(self, closing=False):
        """Stop Type at pause's live test; closing, wait until the
        microphone is free."""
        self.type_at_pause.stop_test(closing)

    def refresh(self):
        """Bring the While you talk note up to the Device chosen since it was shown."""
        self.type_at_pause.show_choice()

    def build(self):
        """The tab's page: what Labs is, a card a feature, then the links."""
        page = Page()
        # Experimental features: they work but are still being refined, so
        # they live here with a note saying so, the Help page about them, and
        # a feedback link.
        note = Gtk.Label(xalign=0)
        note.set_text(tr("Experimental features we\u2019re still shaping, so they may change "
                         "and won\u2019t always get it right. If you try one, we\u2019d love to "
                         "hear how it went or what you\u2019d change: use Send feedback below. "
                         "Your ideas help make TuxTalk better."))
        note.set_line_wrap(True)
        note.get_style_context().add_class("setting-description")
        note.set_margin_top(12)
        page.pack_start(note, False, False, 0)
        self._editing(page.card(tr("Editing by voice"), "✏️"))
        self._lists(page.card(tr("Lists and paragraphs"), "📋"))
        self._open_apps(page.card(tr("Controlling your computer"), "🖱️"))
        self.type_at_pause.build(page.card(tr("Seeing your words as you talk"), "💬"), 0)
        if wake_words.offered():
            WakeWords(self.win).build(page.card(tr("Wake word"), "👂"), 0)
        self._links(page)
        return page

    def _editing(self, grid):
        """Editing by voice: voice editing, select and move, Show tips again."""
        # Voice editing (voice_edit.transcribe_and_edit): the AI that fixes
        # self-corrections rewrites the selected text the way the user says.
        check = self.win.ai.add("voice_editing", LABS_EDIT,
                                tr("Download the AI for voice editing?"))
        hold = shown_name(self.config.get("hotkey") or "F8")      # the key Help names too
        check.set_tooltip_text(tr(
            "Select some text in any app, hold Shift+{key} (Shift first, then your hold key;\n"
            "or hold Shift and tap your toggle key), and say what you want:\n"
            "“make this more formal”, “shorten this”, “fix the grammar”,\n"
            "“turn this into a bullet list”.\n"
            "The selection is replaced with the rewrite. Ctrl+Z puts it back.\n"
            "Or, right after dictating, say “edit that, make it shorter”: no keys needed,\n"
            "handy with hands-free and Type at pause, and the way to go when your\n"
            "dictation key already has Shift in it (Ctrl+Shift+K).\n"
            "Or end a dictation with a tone, “..., make that formal”, and it's typed\n"
            "already rewritten (also professional, friendlier, casual, polite).\n\n"
            "Uses the same AI as self-corrections (one shared {size} download),\n"
            "on this computer. Simple, clear changes work best.").format(
                key=hold, size=ai_model(self.config).download_size_text))
        row = setting(grid, 0, check, tr(
            "Select some text, hold Shift and {key}, and say how to change it: "
            "\u201cmake it shorter\u201d, \u201cmore formal\u201d.").format(key=hold),
                      tours.show_me("voice_editing", tr("voice editing")))

        # Select and move by voice (commands/voice_navigation.py): a dictation that
        # is only "select the last sentence" or "go to the end" is done as
        # a command. Works with or without voice editing.
        nav_check = Gtk.CheckButton(label=LABS_SELECT)
        nav_check.set_active(bool(self.config.get("voice_navigation", False)))
        nav_check.set_tooltip_text(tr(
            "When a dictation is only one of these commands, TuxTalk does it instead of\n"
            "typing it. Inside a longer sentence the words are typed as usual.\n\n"
            "• Right after you dictate, on what you just said: “select that”,\n"
            "  “select the last sentence”, “select the last 3 words”\n"
            "• Around the cursor: “select all”, “select the line”,\n"
            "  “select the next word”, “select to the end of the line”\n"
            "• Moving: “go to the end”, “go to the start of the line”,\n"
            "  “go back 3 words”, “go up 2 lines”\n"
            "• “unselect”\n\n"
            "With voice editing on, the Shift key understands them too: Shift+{key}\n"
            "“select the last sentence”, then Shift+{key} “make it more formal”.\n"
            "Not in terminals. The full list is in Help, on the Writing page.").format(key=hold))
        nav_check.connect("toggled", lambda c: self.update_config(
            "voice_navigation", c.get_active()))
        row = setting(grid, row, nav_check, tr("Say \u201cselect the last sentence\u201d or "
                         "\u201cgo to the end\u201d."))

        # Brings back the "how it works" windows of these two features that
        # were ticked "Don't explain this again" (explain.py).
        tips_again = Gtk.Button(label=tr("Show tips again"))
        tips_again.set_tooltip_text(
            tr("Bring back the small windows that explain how voice editing and select\n"
               "and move work, for any you ticked \u201cDon't explain this again\u201d."))

        def _tips_again(button):
            explain.reset()
            button.set_label(tr("\u2713 Tips will show again"))
            button.set_sensitive(False)
        tips_again.connect("clicked", _tips_again)
        tips_again.set_halign(Gtk.Align.START)
        grid.attach(tips_again, 0, row, 2, 1)

    def _lists(self, grid):
        """Lists and paragraphs (ai/layout.py): the AI that fixes
        self-corrections finds a dictation's lists and paragraphs."""
        check = self.win.ai.add("lists_and_paragraphs", tr("Lists and paragraphs"),
                                tr("Download the AI for lists and paragraphs?"))
        check.set_tooltip_text(tr(
            "Count your points and they're typed as a numbered list:\n"
            "\u201cThings for tomorrow. First, call the inspector.\n"
            "Second, order the plywood.\u201d\n"
            "Three or more short points after a sentence that introduces them become\n"
            "a bulleted list (not yet with the smaller AI model), and a long dictation\n"
            "gets a new paragraph where you move on to another subject.\n\n"
            "Your words are typed as you said them, only laid out, apart from a numbered\n"
            "list's counting words: the AI never rewrites them. Not in terminals TuxTalk\n"
            "knows, code editors, spreadsheets or Type at pause: turn it off before you\n"
            "use a terminal it doesn't know.\n"
            "Nor on GNOME on Wayland without TuxTalk's extension.\n\n"
            "Uses the same AI as self-corrections (one shared {size} download),\n"
            "on this computer.").format(size=ai_model(self.config).download_size_text))
        setting(grid, 0, check, tr(
            "Count your points (\u201cfirst, \u2026 second, \u2026\u201d) and they're typed "
            "as a list; long dictations get paragraphs."))

    def _open_apps(self, grid):
        """Voice commands for apps, windows and keys (commands/voice_actions.py).

        The setting keeps its old name, `open_apps`, so saved configs and
        backups keep their meaning.
        """
        hold = shown_name(self.config.get("hotkey") or "F8")      # the key Help names too
        check = Gtk.CheckButton(label=LABS_ACTIONS)
        check.set_active(bool(self.config.get("open_apps", False)))
        check.set_tooltip_text(tr(
            "Hold {key}, say a command, let go: it happens and nothing is typed.\n"
            "\u201copen Firefox\u201d, \u201csnap left\u201d, \u201cvolume up\u201d, "
            "and many more:\n"
            "say \u201cwhat can I say\u201d for the list, or see Help's Commands tab.\n\n"
            "Inside a longer sentence the words are typed as usual, and \u201cliteral\u201d\n"
            "before a command types the words instead.").format(key=hold))
        check.connect("toggled", lambda c: self.update_config("open_apps", c.get_active()))
        setting(grid, 0, check, tr("\u201copen Firefox\u201d, \u201cnew tab\u201d, "
                   "\u201cclick Save\u201d, \u201cmouse grid\u201d: said alone, they're done, "
                   "not typed."))

    def _links(self, page):
        """How these work and Send feedback, at the end of Labs."""
        labs_links = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        labs_links.set_margin_top(16)
        labs_help = Gtk.Button(label=tr("How these work"))
        labs_help.set_tooltip_text(tr("Open Help at Writing, where Labs starts"))
        labs_help.connect("clicked", lambda _b: help_dialog.show_help_dialog(tab=tr("Writing")))
        labs_links.pack_start(labs_help, False, False, 0)
        labs_feedback = Gtk.LinkButton.new_with_label(help_dialog.FEEDBACK_URL, tr("Send feedback"))
        follow_links(labs_feedback)
        labs_feedback.set_tooltip_text(tr("Tell us how the Labs features work for you "
                                          "(TuxTalk Discussions on GitHub)"))
        labs_links.pack_start(labs_feedback, False, False, 0)
        page.pack_start(labs_links, False, False, 0)
