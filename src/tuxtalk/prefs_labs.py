"""Preferences, Labs tab: the experiments, each in a card of its own:
editing by voice, apps and windows by voice, While you talk (Type at pause,
prefs_type_at_pause.py) and the wake word (prefs_wake_words.py). Not built
on the Flatpak: its portal input can't see Shift or send Ctrl+C, so none of
them work there yet."""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from . import tours, wake_words
from .commands_reference import LABS_ACTIONS, LABS_EDIT, LABS_SELECT
from .prefs_ai import ai_model
from .prefs_tab import Page, Tab, setting
from .prefs_type_at_pause import TypeAtPause
from .prefs_wake_words import WakeWords
from .web_links import follow_links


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
        note.set_text("Experimental features we\u2019re still shaping, so they may change "
                      "and won\u2019t always get it right. If you try one, we\u2019d love to "
                      "hear how it went or what you\u2019d change: use Send feedback below. "
                      "Your ideas help make TuxTalk better.")
        note.set_line_wrap(True)
        note.get_style_context().add_class("setting-description")
        note.set_margin_top(12)
        page.pack_start(note, False, False, 0)
        self._editing(page.card("Editing by voice", "✏️"))
        self._open_apps(page.card("Controlling your computer", "🖱️"))
        self.type_at_pause.build(page.card("Seeing your words as you talk", "💬"), 0)
        if wake_words.offered():
            WakeWords(self.win).build(page.card("Wake word", "👂"), 0)
        self._links(page)
        return page

    def _editing(self, grid):
        """Editing by voice: voice editing, select and move, Show tips again."""
        from . import explain
        # Voice editing (voice_edit.transcribe_and_edit): the AI that fixes
        # self-corrections rewrites the selected text the way the user says.
        check = self.win.ai.add("voice_editing", LABS_EDIT,
                                "Download the AI for voice editing?")
        hold = self.config.get("hotkey") or "F8"      # the key Help names too
        check.set_tooltip_text(
            f"Select some text in any app, hold Shift+{hold} (Shift first, then your hold key;\n"
            "or hold Shift and tap your toggle key), and say what you want:\n"
            "“make this more formal”, “shorten this”, “fix the grammar”,\n"
            "“turn this into a bullet list”.\n"
            "The selection is replaced with the rewrite. Ctrl+Z puts it back.\n"
            "Or, right after dictating, say “edit that, make it shorter”: no keys needed,\n"
            "handy with hands-free and Type at pause, and the way to go when your\n"
            "dictation key already has Shift in it (Ctrl+Shift+K).\n"
            "Or end a dictation with a tone, “..., make that formal”, and it's typed\n"
            "already rewritten (also professional, friendlier, casual, polite).\n\n"
            "Uses the same AI as self-corrections (one shared "
            f"{ai_model(self.config).download_size_text} download),\n"
            "on this computer. Simple, clear changes work best.")
        row = setting(grid, 0, check, f"Select some text, hold Shift and {hold}, and say how to "
                      "change it: \u201cmake it shorter\u201d, \u201cmore formal\u201d.",
                      tours.show_me("voice_editing", "voice editing"))

        # Select and move by voice (voice_navigation.py): a dictation that
        # is only "select the last sentence" or "go to the end" is done as
        # a command. Works with or without voice editing.
        nav_check = Gtk.CheckButton(label=LABS_SELECT)
        nav_check.set_active(bool(self.config.get("voice_navigation", False)))
        nav_check.set_tooltip_text(
            "When a dictation is only one of these commands, TuxTalk does it instead of\n"
            "typing it. Inside a longer sentence the words are typed as usual.\n\n"
            "• Right after you dictate, on what you just said: “select that”,\n"
            "  “select the last sentence”, “select the last 3 words”\n"
            "• Around the cursor: “select all”, “select the line”,\n"
            "  “select the next word”, “select to the end of the line”\n"
            "• Moving: “go to the end”, “go to the start of the line”,\n"
            "  “go back 3 words”, “go up 2 lines”\n"
            "• “unselect”\n\n"
            f"With voice editing on, the Shift key understands them too: Shift+{hold}\n"
            f"“select the last sentence”, then Shift+{hold} “make it more formal”.\n"
            "Not in terminals. The full list is in Help, on the Writing page.")
        nav_check.connect("toggled", lambda c: self.update_config(
            "voice_navigation", c.get_active()))
        row = setting(grid, row, nav_check, "Say \u201cselect the last sentence\u201d or "
                      "\u201cgo to the end\u201d.")

        # Brings back the "how it works" windows of these two features that
        # were ticked "Don't explain this again" (explain.py).
        tips_again = Gtk.Button(label="Show tips again")
        tips_again.set_tooltip_text(
            "Bring back the small windows that explain how voice editing and select\n"
            "and move work, for any you ticked \u201cDon't explain this again\u201d.")

        def _tips_again(button):
            explain.reset()
            button.set_label("\u2713 Tips will show again")
            button.set_sensitive(False)
        tips_again.connect("clicked", _tips_again)
        tips_again.set_halign(Gtk.Align.START)
        grid.attach(tips_again, 0, row, 2, 1)

    def _open_apps(self, grid):
        """Voice commands for apps, windows and keys (voice_actions.py).

        The setting keeps its old name, `open_apps`, so saved configs and
        backups keep their meaning.
        """
        hold = self.config.get("hotkey") or "F8"      # the key Help names too
        check = Gtk.CheckButton(label=LABS_ACTIONS)
        check.set_active(bool(self.config.get("open_apps", False)))
        check.set_tooltip_text(
            f"Hold {hold}, say a command, let go: it happens and nothing is typed.\n\n"
            "\u2022 \u201copen\u201d, \u201claunch\u201d or \u201cstart\u201d: "
            "\u201copen Firefox\u201d, \u201copen new Firefox\u201d,\n"
            "  \u201copen the browser\u201d, \u201copen email\u201d\n"
            "\u2022 \u201cclose Firefox\u201d, \u201cclose all Firefox\u201d, "
            "\u201cclose window\u201d,\n"
            "  \u201cswitch to Firefox\u201d, \u201cminimize window\u201d, "
            "\u201cmaximize window\u201d,\n"
            "  \u201crestore window\u201d\n"
            "\u2022 \u201cnew tab\u201d, \u201cclose tab\u201d, \u201cnext tab\u201d, "
            "\u201cprevious tab\u201d,\n"
            "  \u201creopen tab\u201d, \u201cgo back a page\u201d, \u201cgo forward a page\u201d, "
            "\u201creload the page\u201d,\n"
            "  \u201cscroll up\u201d, \u201cscroll down\u201d (add a number for more),\n"
            "  \u201cpage up\u201d, \u201cpage down\u201d, \u201cgo to the top\u201d, "
            "\u201cgo to the bottom\u201d,\n"
            "  \u201cfind on page\u201d, \u201csave the file\u201d, \u201cselect all\u201d, "
            "\u201ccopy the selection\u201d,\n"
            "  \u201cpaste it\u201d, \u201cpress escape\u201d\n"
            "\u2022 \u201csnap left\u201d, \u201csnap top right\u201d, "
            "\u201ccenter window\u201d,\n"
            "  \u201cmove window to desktop two\u201d,\n"
            "  \u201cmove window to the other screen\u201d, "
            "\u201cminimize Firefox\u201d,\n"
            "  \u201crestore Firefox\u201d\n"
            "\u2022 \u201cshow desktop\u201d, \u201cshow all windows\u201d, "
            "\u201cnext desktop\u201d,\n"
            "  \u201cswitch to desktop two\u201d\n"
            "\u2022 \u201cvolume up\u201d, \u201cvolume down\u201d, "
            "\u201cmute sound\u201d,\n"
            "  \u201cpause music\u201d, \u201cplay music\u201d, \u201cnext track\u201d\n"
            "\u2022 \u201clock screen\u201d, \u201ctake a screenshot\u201d, "
            "\u201cwhat can I say\u201d\n"
            "\u2022 \u201ctake a screenshot of this window\u201d\n"
            "\u2022 \u201cclick Save\u201d: presses what\u2019s called that in the window;\n"
            "  \u201cshow numbers\u201d numbers everything that can be clicked\n"
            "\u2022 \u201cmouse grid\u201d, then a number and \u201cclick\u201d: "
            "click with your voice;\n"
            "  \u201cleft 3\u201d, \u201cup\u201d\u2026 move the dot\n"
            "\u2022 \u201cgo to youtube.com\u201d: opens the address\n"
            "  (in a browser, replaces the page)\n"
            "\u2022 \u201cweb search cheap tires\u201d: your browser\u2019s own search,\n"
            "  in a new tab\n"
            "\u2022 \u201cliteral open Firefox\u201d: \u201cliteral\u201d before\n"
            "  any of these types the words instead\n\n"
            "Inside a longer sentence the words are typed as usual.\n"
            "One word alone (copy, pause, next) is typed as a word.\n"
            "Said in a hands-free or Type at pause recording, it ends the recording.\n"
            "On GNOME the window commands and clicking need TuxTalk\u2019s extension;\n"
            "Hyprland and Sway have no minimize, snapping or show desktop.\n"
            "More in Help, on the Writing page.")
        check.connect("toggled", lambda c: self.update_config("open_apps", c.get_active()))
        setting(grid, 0, check, "\u201copen Firefox\u201d, \u201cnew tab\u201d, "
                "\u201cclick Save\u201d, \u201cmouse grid\u201d: said alone, they're done, "
                "not typed.")

    def _links(self, page):
        """How these work and Send feedback, at the end of Labs."""
        from .help_dialog import FEEDBACK_URL, show_help_dialog
        labs_links = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        labs_links.set_margin_top(16)
        labs_help = Gtk.Button(label="How these work")
        labs_help.set_tooltip_text("Open Help at Writing, where Labs starts")
        labs_help.connect("clicked", lambda _b: show_help_dialog(tab="writing"))
        labs_links.pack_start(labs_help, False, False, 0)
        labs_feedback = Gtk.LinkButton.new_with_label(FEEDBACK_URL, "Send feedback")
        follow_links(labs_feedback)
        labs_feedback.set_tooltip_text("Tell us how the Labs features work for you "
                                       "(TuxTalk Discussions on GitHub)")
        labs_links.pack_start(labs_feedback, False, False, 0)
        page.pack_start(labs_links, False, False, 0)
