"""Preferences, Words tab: Your Words (names and words the speech model
should spell your way, with how it mishears them) above the snippets
(something short to say for something longer to type)."""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from tuxtalk import config
from tuxtalk.config import (ConfigNotLoadedError, load_custom_commands, merge_custom_command_edits,
                            save_custom_commands)
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.ui.message_box import show_message
from tuxtalk.prefs.tab import Page, Tab
from tuxtalk.ui.style import WARNING_AMBER

logger = setup_logger(__name__)


def _section(page, title, icon, text):
    """A card on *page* under *title*, opening with the line that says what
    it's for; returns (the title, a box to fill)."""
    vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, hexpand=True)
    card = page.card(title, icon)
    card.attach(vbox, 0, 0, 1, 1)
    desc = Gtk.Label(label=text, xalign=0)
    desc.set_line_wrap(True)
    desc.get_style_context().add_class("setting-description")
    vbox.pack_start(desc, False, False, 0)
    return page.title_of(card), vbox


def _table(vbox, store, height):
    """A list of *store*'s rows, *height* pixels high, scrolling past that."""
    tree = Gtk.TreeView(model=store)
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scrolled.set_min_content_height(height)
    scrolled.set_max_content_height(height)
    scrolled.set_shadow_type(Gtk.ShadowType.IN)
    scrolled.add(tree)
    vbox.pack_start(scrolled, False, False, 0)
    return tree


def _field(box, text, widget):
    """*text* above *widget* in a dialog's *box*, as its label: a screen
    reader names *widget* by it."""
    label = Gtk.Label(label=text, xalign=0)
    label.set_mnemonic_widget(widget)
    box.pack_start(label, False, False, 0)
    return label


def _buttons(vbox, *specs):
    """A row of buttons: (label, tooltip, handler, at the right end)."""
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    for label, tip, handler, at_end in specs:
        button = Gtk.Button(label=label)
        button.set_tooltip_text(tip)
        button.connect("clicked", handler)
        (box.pack_end if at_end else box.pack_start)(button, False, False, 0)
    vbox.pack_start(box, False, False, 0)


class WordsTab(Tab):
    """The Words tab. Snippets are saved by Apply and OK through save(), apart
    from the settings; the window asks changed() before it closes."""

    def __init__(self, win):
        super().__init__(win)
        self._word_rows = []        # (word, its mishearings), as on disk
        self._warning_pending = False

    def build(self):
        """The tab's page: Your Words, each with the mishearings fixed to it,
        then the Snippets. Underneath, every mishearing and snippet is a
        custom voice command (custom_commands.toml); the ones that type one of
        Your Words (custom_words.txt) are that word's (vocabulary.py)."""
        from tuxtalk import vocabulary
        page = Page()

        # Once: word fixes saved before this tab existed are listed with
        # their word, not among the snippets.
        try:
            if vocabulary.adopt_fixes():
                logger.info("Word fixes moved under Your Words")
        except Exception as e:
            logger.warning(f"Word fixes not moved under Your Words: {e}")

        self._build_words(page)
        snippets = self._build_snippets(page)

        # Load both lists, and follow the files while this window is open:
        # Fix a Word (tray or the button above) writes to them directly.
        self._fill_commands_store(load_custom_commands())
        self._show_read_problem()
        self._watch_custom_commands_file()

        tips = Gtk.Label(xalign=0)
        tips.set_line_wrap(True)
        # A width to wrap at: without one the opening height counts this as one
        # line, it wraps to two, and the tab grows a scrollbar for the difference.
        tips.set_max_width_chars(90)
        tips.set_markup(
            tr('<small>Click a snippet to edit it. Use \\n in the text for a line break, and '
               'wrap it in "quotes" to type it exactly as written. Snippets are saved '
               'when you click Apply or OK; words are saved right away. Both work from '
               'your next dictation.</small>'))
        snippets.pack_start(tips, False, False, 0)
        return page

    def _build_words(self, page):
        """Your Words: saved as soon as a word is saved or removed, like Fix a
        Word, which adds to this list from the tray too."""
        heading, vbox = _section(page, tr("Your Words"), "📖",
                           tr("Names and terms TuxTalk spells your way. Add what it hears them "
                              "as, and it fixes those too."))
        self.words_store = Gtk.ListStore(str, str)      # word, its mishearings
        # Fixed heights: a tree view measures its rows only once the window is
        # on screen, too late for the opening height (_fit_to_screen), so a
        # list sized by its rows opened squeezed. About six words; then it scrolls.
        self.words_tree = _table(vbox, self.words_store, 190)
        heading.set_mnemonic_widget(self.words_tree)   # what a screen reader names the list by
        for i, (title, expand) in enumerate(((tr("Spelled"), False),
                                             (tr("Also fixes when it hears"), True))):
            column = Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=i)
            column.set_expand(expand)
            column.set_min_width(150)
            self.words_tree.append_column(column)
        self.words_tree.connect("row-activated", lambda *_: self._on_edit_word(None))
        _buttons(vbox,
                 (tr("Add Word"), tr("Add a name or term to spell your way"),
                  self._on_add_word, False),
                 (tr("Edit Word..."), tr("Change the selected word or what TuxTalk hears it as"),
                  self._on_edit_word, False),
                 (tr("Remove Word"), tr("Remove the selected word"), self._on_remove_word, False),
                 (tr("Fix a Word..."),
                  tr("Teach TuxTalk a word from one of your recent dictations"),
                  self._on_fix_word, True))
        vbox.pack_start(self._offer_to_remember_check(), False, False, 0)

    def _offer_to_remember_check(self):
        """The box that turns off the offer to remember a word fixed by hand
        (correction_watch), on by default."""
        check = Gtk.CheckButton(label=tr("Offer to remember a word I fix by hand after dictating"))
        check.set_active(bool(self.config.get("offer_to_remember", True)))
        check.connect("toggled", lambda c: self.update_config("offer_to_remember",
                                                              c.get_active()))
        check.set_tooltip_text(
            tr("Retype a name TuxTalk got wrong (\u201ccooper netties\u201d to "
               "\u201cKubernetes\u201d) and start\n"
               "your next dictation: a small note asks whether to remember it, as Fix a Word\n"
               "would. No word is saved unless you click Remember.\n"
               "Or, after fixing it, hold your dictation key and say \u201cremember that\u201d:\n"
               "that works with this box off too.\n\n"
               "It reads the text around the cursor, in apps that allow it, as fitting the\n"
               "sentence does. English only for now."))
        return check

    def _build_snippets(self, page):
        """The snippets: edited in place, saved with Apply or OK. Returns
        their card's box."""
        heading, vbox = _section(page, tr("Snippets"), "✂️",
                           tr('Say a short phrase and TuxTalk types the full text. For example, '
                              'say "my email" and it types user@example.com.'))
        # Shown while custom_commands.toml can't be read (_show_read_problem).
        self.read_problem = Gtk.Label(xalign=0)
        self.read_problem.set_line_wrap(True)
        self.read_problem.set_max_width_chars(90)
        self.read_problem.set_no_show_all(True)
        vbox.pack_start(self.read_problem, False, False, 0)
        self.commands_store = Gtk.ListStore(str, str)   # phrase, replacement
        self.commands_tree = _table(vbox, self.commands_store, 140)   # about four snippets
        heading.set_mnemonic_widget(self.commands_tree)
        # The hints are drawn only in an empty cell, never stored, so a row
        # added and left untouched saves nothing.
        for column_idx, (title, hint, edited, width) in enumerate((
                (tr("You Say"), tr("new phrase"), self._on_phrase_edited, 150),
                (tr("TuxTalk Types"), tr("replacement text"), self._on_replacement_edited, 200))):
            renderer = Gtk.CellRendererText()
            renderer.set_property("editable", True)
            renderer.set_property("placeholder-text", hint)
            renderer.connect("edited", edited)
            renderer.connect("editing-started", self._on_cell_editing_started, column_idx)
            column = Gtk.TreeViewColumn(title, renderer, text=column_idx)
            column.set_expand(True)
            column.set_min_width(width)
            self.commands_tree.append_column(column)
        _buttons(vbox,
                 (tr("Add Snippet"), tr("Add a new snippet"), self._on_add_command, False),
                 (tr("Edit Snippet..."), tr("Change the selected snippet"), self._on_edit_command,
                  False),
                 (tr("Remove Snippet"), tr("Remove the selected snippet"), self._on_remove_command,
                  False))
        return vbox

    def _on_cell_editing_started(self, renderer, editable, path, column_idx):
        """A snippet cell being edited: leaving it commits the text, and Tab
        moves to the next cell."""
        def on_focus_out(widget, event):
            text = widget.get_text()
            if column_idx == 0:
                self._on_phrase_edited(renderer, path, text)
            else:
                self._on_replacement_edited(renderer, path, text)
            return False

        editable.connect("focus-out-event", on_focus_out)

        def on_key_press(widget, event):
            """Tab keeps the edit and moves on to the next cell."""
            from gi.repository import Gdk
            if event.keyval == Gdk.KEY_Tab:
                text = widget.get_text()
                if column_idx == 0:
                    self._on_phrase_edited(renderer, path, text)
                else:
                    self._on_replacement_edited(renderer, path, text)

                widget.editing_done()
                widget.remove_widget()

                # Tab: from the phrase to its replacement, from a replacement
                # to the next row's phrase.
                if column_idx == 0:
                    GLib.idle_add(lambda: self.commands_tree.set_cursor(
                        Gtk.TreePath.new_from_string(path),
                        self.commands_tree.get_column(1),
                        True
                    ))
                else:
                    current_path = Gtk.TreePath.new_from_string(path)
                    next_idx = current_path.get_indices()[0] + 1
                    if next_idx < len(self.commands_store):
                        GLib.idle_add(lambda: self.commands_tree.set_cursor(
                            Gtk.TreePath.new_from_indices([next_idx]),
                            self.commands_tree.get_column(0),
                            True
                        ))
                return True     # the Tab is handled: GTK mustn't move the focus too
            return False

        editable.connect("key-press-event", on_key_press)

    def _on_phrase_edited(self, renderer, path, new_text):
        """A phrase typed into a snippet row.

        A phrase another row already has is refused: the snippets are saved
        by phrase, so one of the two rows would silently disappear.
        """
        phrase = new_text.strip().lower()
        if not phrase:
            return
        for word, phrases in self._word_rows:
            if phrase in phrases:
                self._warn_once(tr("That phrase already fixes a word"),
                                tr("\u201c{phrase}\u201d is how TuxTalk hears {word}, under "
                                   "Your Words. Change it there, or pick a different phrase.")
                                .format(phrase=phrase, word=word))
                return
        row_index = int(str(path))
        for i, row in enumerate(self.commands_store):
            if i != row_index and row[0].strip().lower() == phrase:
                self._warn_once(tr("That phrase is already a snippet"),
                                tr("You already have a snippet for \u201c{phrase}\u201d. "
                                   "Change that one, or pick a different phrase.").format(
                                       phrase=phrase))
                return
        self.commands_store[path][0] = phrase

    def _warn_once(self, title, text):
        """Say once why a phrase was refused.

        Focus-out, Tab and "edited" all commit the same edit, and the message
        box itself takes the focus away, so the warning waits for the idle
        loop and a second call while it is pending adds nothing.
        """
        if self._warning_pending:
            return
        self._warning_pending = True

        def show():
            self._warning_pending = False
            show_message(self.window, Gtk.MessageType.WARNING, title, text)
            return False
        GLib.idle_add(show)

    def _on_replacement_edited(self, renderer, path, new_text):
        """A replacement typed into a snippet row."""
        self.commands_store[path][1] = new_text

    def _on_add_command(self, button):
        """Add an empty snippet row and start editing its phrase."""
        iter = self.commands_store.append(["", ""])
        path = self.commands_store.get_path(iter)
        self.commands_tree.set_cursor(path, self.commands_tree.get_column(0), True)

    def _apply_snippet_edit(self, original, phrase, text):
        """Put the Edit Snippet... window's *phrase* and *text* into the row
        that still holds *original* (its phrase and text when the window
        opened). The list can be refilled while the window is open (Fix a
        Word, a hand edit), so a row number could name another snippet.
        False, with nothing changed, when that snippet has gone or changed, or
        for an empty phrase or one another row or word already has."""
        wanted = phrase.strip().lower()
        if not wanted:
            return False
        path = next((str(i) for i, row in enumerate(self.commands_store)
                     if tuple(row) == original), None)
        if path is None:
            show_message(self.window, Gtk.MessageType.WARNING,
                         tr("That snippet changed elsewhere"),
                         tr("It was changed or removed outside this window while you "
                            "edited it. Copy your words, press Cancel, and edit it again."))
            return False
        self._on_phrase_edited(None, path, phrase)
        if self.commands_store[path][0] != wanted:
            return False
        self.commands_store[path][1] = text
        return True

    def _on_edit_command(self, _button):
        """Edit the selected snippet in a small window, the way Your Words'
        Edit Snippet... works. Like editing in the list, it's saved with Apply or OK."""
        model, it = self.commands_tree.get_selection().get_selected()
        if it is None:
            show_message(self.window, Gtk.MessageType.INFO, tr("Pick a snippet first"),
                         tr("Click a snippet in the list, then Edit."))
            return
        original = (model[it][0], model[it][1])
        dialog = Gtk.Dialog(title=tr("Snippet"), transient_for=self.window, modal=True)
        dialog.add_button(tr("Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(tr("Save"), Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        box = dialog.get_content_area()
        for side in ("start", "end", "top", "bottom"):
            getattr(box, f"set_margin_{side}")(16)
        box.set_spacing(8)
        entries = []
        for label, value, hint in ((tr("You say"), model[it][0], "my email"),
                                   (tr("TuxTalk types"), model[it][1], "user@example.com")):
            entry = Gtk.Entry(text=value)
            _field(box, label, entry)
            entry.set_placeholder_text(hint)
            entry.set_width_chars(48)
            entry.set_activates_default(True)
            box.pack_start(entry, False, False, 0)
            entries.append(entry)
        note = Gtk.Label(xalign=0)
        note.set_line_wrap(True)
        note.set_max_width_chars(56)
        note.set_markup(tr('<small>Use \\n in the text for a line break, and wrap it in '
                           '"quotes" to type it exactly as written.</small>'))
        box.pack_start(note, False, False, 0)
        dialog.show_all()
        try:
            while dialog.run() == Gtk.ResponseType.OK:
                phrase, text = (e.get_text() for e in entries)
                if not phrase.strip():
                    show_message(self.window, Gtk.MessageType.WARNING, tr("Type what you'll say"),
                                 tr("A snippet needs a phrase to say."))
                    continue
                if self._apply_snippet_edit(original, phrase, text):
                    break
        finally:
            dialog.destroy()

    def _on_remove_command(self, button):
        """Remove the selected snippet."""
        selection = self.commands_tree.get_selection()
        model, iter = selection.get_selected()
        if iter:
            model.remove(iter)

    def _watch_custom_commands_file(self):
        """Follow custom_commands.toml and custom_words.txt, which Fix a Word
        writes from outside this window."""
        from gi.repository import Gio
        from tuxtalk import config, custom_words
        self._file_monitors = []
        for path in (config.CUSTOM_COMMANDS_PATH, custom_words.path()):
            try:
                monitor = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.NONE, None)
                monitor.connect("changed", lambda *_: GLib.idle_add(self._on_commands_file_changed))
                self._file_monitors.append(monitor)
            except Exception as e:
                logger.warning(f"Not watching {path} for outside changes: {e}")

    def _on_commands_file_changed(self):
        """Show what was saved from outside this window (Fix a Word), or by
        the word dialog.

        Your Words are saved as they're made, so that list is always shown as
        it is on disk. The snippets are left alone while the user has unsaved
        edits there: refilling would throw those away. Saving merges instead
        (save()), so nothing on disk is lost either way.
        """
        on_disk = load_custom_commands()
        self._show_read_problem()
        rows, _snippets = self._split_commands(on_disk)
        if self._commands_from_store() == self._commands_loaded:
            self._fill_commands_store(on_disk)
        else:
            self._fill_words_store(rows)
        return False  # one-shot idle callback

    def _selected_word(self):
        """(word, its mishearings) for the selected Your Words row, or None."""
        model, it = self.words_tree.get_selection().get_selected()
        if it is None:
            return None
        index = model.get_path(it).get_indices()[0]
        rows = self._word_rows
        return rows[index] if index < len(rows) else None

    def _on_add_word(self, _button):
        self._edit_word_dialog(None, [])

    def _on_edit_word(self, _button):
        row = self._selected_word()
        if row is None:
            show_message(self.window, Gtk.MessageType.INFO, tr("Pick a word first"),
                         tr("Click a word in the list, then Edit. Double-clicking it works too."))
            return
        self._edit_word_dialog(*row)

    def _on_remove_word(self, _button):
        """Remove the selected word, after asking, with what it fixes."""
        from tuxtalk import vocabulary
        row = self._selected_word()
        if row is None:
            return
        word, phrases = row
        answer = show_message(
            self.window, Gtk.MessageType.QUESTION, tr("Remove {word}?").format(word=word),
            tr("TuxTalk stops spelling it your way, and stops fixing what it hears instead "
               "({phrases}).").format(phrases=", ".join(phrases)) if phrases
            else tr("TuxTalk stops spelling it your way."),
            buttons=Gtk.ButtonsType.YES_NO)
        if answer != Gtk.ResponseType.YES:
            return
        try:
            vocabulary.remove_word(word)
        except Exception as e:
            # The type only: the message can hold the word, kept out of the log.
            logger.warning(f"A word wasn't removed: {type(e).__name__}")
            show_message(self.window, Gtk.MessageType.ERROR, tr("That word wasn't removed"), str(e))
        self._on_commands_file_changed()

    def _edit_word_dialog(self, old, phrases):
        """Add a word (*old* None) or change one: its spelling and the phrases
        TuxTalk hears instead, one per line. Saved straight away."""
        from tuxtalk import vocabulary
        dialog = Gtk.Dialog(title=tr("Your Word") if old else tr("Add a Word"),
                            transient_for=self.window, modal=True)
        dialog.add_button(tr("Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(tr("Save"), Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        box = dialog.get_content_area()
        for side in ("start", "end", "top", "bottom"):
            getattr(box, f"set_margin_{side}")(16)
        box.set_spacing(8)

        entry = Gtk.Entry(text=old or "")
        _field(box, tr("Spelled"), entry)
        entry.set_placeholder_text("TuxTalk")
        entry.set_activates_default(True)
        box.pack_start(entry, False, False, 0)

        view = Gtk.TextView()
        heard = _field(box, "", view)
        heard.set_markup(tr("What TuxTalk hears instead, <b>one per line</b> (if anything)"))
        heard.set_margin_top(6)
        view.set_left_margin(6)
        view.get_buffer().set_text("\n".join(phrases))
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_min_content_height(110)
        scrolled.set_min_content_width(380)
        scrolled.set_shadow_type(Gtk.ShadowType.IN)
        scrolled.add(view)
        box.pack_start(scrolled, True, True, 0)

        how = Gtk.Label(xalign=0)
        how.set_line_wrap(True)
        how.set_max_width_chars(56)
        how.set_markup(
            tr("<small>Whisper models are told about your words before they listen. "
               "Every model, Parakeet included, fixes them when they come out split up "
               "or with the wrong capitals (\u201ctux talk\u201d becomes TuxTalk), and "
               "fixes what you list above.</small>"))
        box.pack_start(how, False, False, 0)

        dialog.show_all()
        try:
            while dialog.run() == Gtk.ResponseType.OK:
                buf = view.get_buffer()
                lines = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).splitlines()
                try:
                    vocabulary.save_word(entry.get_text(), lines, old=old)
                except vocabulary.WordProblem as e:
                    show_message(self.window, Gtk.MessageType.WARNING, tr("That word wasn't saved"),
                                 str(e))
                    continue
                except Exception as e:
                    logger.warning(f"A word wasn't saved: {type(e).__name__}")    # not the word
                    show_message(self.window, Gtk.MessageType.ERROR, tr("That word wasn't saved"),
                                 str(e))
                break
        finally:
            dialog.destroy()
        self._on_commands_file_changed()

    def _on_fix_word(self, _button):
        from tuxtalk.fix_word_dialog import show_fix_word_dialog
        show_fix_word_dialog(0)

    def _commands_from_store(self):
        """The commands as shown in the list, in the form they are saved."""
        commands = {}
        for row in self.commands_store:
            phrase = row[0].strip().lower()
            if phrase:  # Only save non-empty phrases
                commands[phrase] = row[1]
        return commands

    def _split_commands(self, commands):
        """*commands* as (Your Words rows, snippets): see vocabulary.split_commands."""
        from tuxtalk import custom_words, vocabulary
        return vocabulary.split_commands(custom_words.load(), commands)

    def _fill_words_store(self, rows):
        """Show Your Words, *rows* of (word, its mishearings)."""
        self._word_rows = rows
        self.words_store.clear()
        for word, phrases in rows:
            self.words_store.append([word, ", ".join(phrases)])

    def _fill_commands_store(self, commands):
        """Show *commands* in the two lists (the ones typing one of Your Words
        under it, the rest as snippets) and remember the snippets as the saved
        state, so that later only the user's own edits count as changes."""
        rows, snippets = self._split_commands(commands)
        self._fill_words_store(rows)
        self.commands_store.clear()
        for phrase, replacement in snippets.items():
            self.commands_store.append([phrase, replacement])
        self._commands_loaded = self._commands_from_store()

    def _show_read_problem(self):
        """Say on the tab, while it's so, that custom_commands.toml can't be
        read: the list is empty because of that, not because the snippets
        are gone, and edits to it can't be saved."""
        unreadable = config.custom_commands_unreadable()
        if unreadable:
            path = GLib.markup_escape_text(config.CUSTOM_COMMANDS_PATH)
            self.read_problem.set_markup(
                f'<span color="{WARNING_AMBER}" weight="bold">⚠ '
                + tr("Your snippets file can't be read, so its snippets don't show here and "
                     "nothing can be saved to it.") + '</span> '
                + tr("Fix or move {path} and they come back.").format(path=path))
        self.read_problem.set_visible(unreadable)

    def save(self):
        """Save the snippets: only the user's edits, on top of what is on
        disk right now, so a word fixed from the tray meanwhile is kept.

        True when they're saved, or there was nothing of the user's to save.
        False when edits weren't saved, which the user has been told: the
        window then stays open, so they aren't thrown away.
        """
        try:
            # Under the lock Fix a Word saves under (vocabulary._locked), so
            # one saved between this read and the write isn't lost.
            with config.locked():
                commands = merge_custom_command_edits(
                    self._commands_loaded, self._commands_from_store(), load_custom_commands())
                save_custom_commands(commands)
        except ConfigNotLoadedError:
            # The file can't be read, and writing over it would delete every
            # snippet in it. With no edits here, nothing is lost by waiting.
            self._show_read_problem()
            if not self.changed():
                return True
            logger.warning("Snippets not saved: custom_commands.toml can't be read")
            show_message(self.window, Gtk.MessageType.ERROR, tr("Your snippets weren't saved"),
                         tr("TuxTalk can't read {path}, and saving over it would delete the "
                            "snippets in it. Fix or move that file, then click Apply again. "
                            "Your edits stay here until then.").format(
                                path=config.CUSTOM_COMMANDS_PATH))
            return False
        except OSError as e:
            # A full disk or read-only config folder: say so.
            logger.warning(f"Snippets not saved: {e}")
            show_message(self.window, Gtk.MessageType.ERROR, tr("Your snippets weren't saved"),
                         str(e))
            return False
        self._fill_commands_store(commands)
        return True

    def changed(self):
        """Whether the snippets were edited since they were loaded or saved."""
        return self._commands_from_store() != self._commands_loaded
