"""Preferences' search box, above the tabs.

Typing in it shows the settings its words match (prefs_search) in place of
the tabs, as Help's search does, each named as the window names it with
where it is ("Advanced → Fine-tuning → Formatting"). Picking one (a click,
Enter, or the arrow keys then Enter) goes to it: its tab, every fold it's
in opened, scrolled into view, the keyboard on it, and lit a moment so
it's plain what was found. Esc empties the box; Ctrl+F comes back to it.
"""
import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from . import cards, prefs_search, word_search
from .message_box import focus_on_ctrl_f, step_through_results

# How long a setting gone to stays lit (prefs_style.css's .prefs-found), as
# long as Help's found card.
_FOUND_MS = 2500
_FOUND_CLASS = "prefs-found"
# After the folds' slide-down (and their own scroll to show what they hold),
# so the scroll to the setting is the last one. It goes near the top, the
# heading over it in view, never under the "more below" fade at the bottom.
_AFTER_FOLDS_MS = 120
_ABOVE_FOUND_PX = 60
_SETTLE_MS = 500


def count_line(found, query):
    """The line over the results: 2 settings for 'quotes', or none."""
    if not found:
        return f"No settings found for '{query}'"
    return f"{len(found)} setting{'' if len(found) == 1 else 's'} for '{query}'"


def _result(setting, query, on_pick):
    """*setting*'s result: its name, the words matched in bold, over where it
    is; a button, named for a screen reader by both."""
    name = Gtk.Label(xalign=0)
    name.set_markup(word_search.highlight(setting.name, query))
    name.set_line_wrap(True)
    where = Gtk.Label(label=" → ".join(setting.where), xalign=0)
    where.set_line_wrap(True)
    where.set_opacity(0.7)
    lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    lines.pack_start(name, False, False, 0)
    lines.pack_start(where, False, False, 0)
    button = Gtk.Button()
    button.set_relief(Gtk.ReliefStyle.NONE)
    # Lit under the keyboard and the pointer (prefs_style.css): a flat
    # button shows no focus of its own in most themes, so the arrows moved
    # through the list with nothing to show which one Enter would open.
    button.get_style_context().add_class("prefs-result")
    button.add(lines)
    button.get_accessible().set_name(f"{setting.name}, {', '.join(setting.where)}")
    button.connect("clicked", lambda _b: on_pick(setting))
    return button


def _light(widgets):
    """Light *widgets* a moment."""
    for widget in widgets:
        widget.get_style_context().add_class(_FOUND_CLASS)

    def unlight():
        """Stop lighting them (a GLib timeout that doesn't repeat)."""
        for widget in widgets:
            widget.get_style_context().remove_class(_FOUND_CLASS)
        return False
    GLib.timeout_add(_FOUND_MS, unlight)


def _keyboard_target(control):
    """Where the keyboard goes for *control*: itself, or for one greyed out
    until a tickbox before it in its row is ticked (Hands-free's seconds,
    Send's delay), that tickbox, which can take it; None for neither."""
    if control.is_sensitive():
        return control
    child, parent = control, control.get_parent()
    while isinstance(parent, Gtk.Box):
        siblings = parent.get_children()
        for sibling in reversed(siblings[:siblings.index(child)]):
            if isinstance(sibling, Gtk.CheckButton) and sibling.is_sensitive():
                return sibling
        child, parent = parent, parent.get_parent()
    return None


class SearchBox:
    """The search box of the Preferences *window* and the results it shows in
    place of *notebook*: put .box above .stack, which holds the notebook."""

    def __init__(self, window, notebook):
        """The box, and the stack that shows *notebook* or the results in its
        place; Ctrl+F and the keys that move through the results go on *window*."""
        self.window = window
        self.notebook = notebook
        self.box = Gtk.SearchEntry(placeholder_text="Search settings: a name or any word")
        self.box.get_accessible().set_name("Search Preferences")
        # search-changed waits a moment while typing goes on.
        self.box.connect("search-changed", self.show_matches)
        self.box.connect("activate", self._pick_first)
        # Esc in the box comes through the box, after an input method has
        # had it (Esc there ends a word being composed, not the search).
        self.box.connect("stop-search", lambda _box: self.clear())
        self.results = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.results.set_margin_top(10)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.results)
        self.stack = Gtk.Stack()
        self.stack.add_named(notebook, "tabs")
        self.stack.add_named(scroll, "results")
        self.matches, self.buttons, self.query = [], [], ""
        window.connect("key-press-event", self._on_key)
        focus_on_ctrl_f(window, self.box)

    def show_matches(self, *_args):
        """Show the settings the box's words match, or the tabs when it's
        empty; a screen reader hears the count with the box. Read from the
        window each time, so what's shown now is what's found."""
        for child in self.results.get_children():
            child.destroy()
        self.query = self.box.get_text().strip()
        if not self.query:
            self.matches, self.buttons = [], []
            self.box.get_accessible().set_description("")
            self.stack.set_visible_child_name("tabs")
            return
        shown = [setting for setting in prefs_search.index(self.notebook)
                 if prefs_search.can_show(setting, self.notebook)]
        self.matches = prefs_search.search(shown, self.query)
        count = count_line(self.matches, self.query)
        self.box.get_accessible().set_description(count)
        heading = Gtk.Label(xalign=0)
        heading.set_markup(f"<b>{GLib.markup_escape_text(count)}</b>")
        self.results.pack_start(heading, False, False, 0)
        if not self.matches:
            self.results.pack_start(Gtk.Label(label="Try a shorter word, or another name for it.",
                                              xalign=0), False, False, 0)
        self.buttons = [_result(setting, self.query, self.go_to) for setting in self.matches]
        for button in self.buttons:
            self.results.pack_start(button, False, False, 0)
        self.results.show_all()
        self.stack.set_visible_child_name("results")

    def clear(self):
        """Back to the tabs, the box empty."""
        self.box.set_text("")
        self.show_matches()

    def _pick_first(self, _box):
        """Enter in the box goes to the first match, of what the box holds
        now: Enter can come before search-changed has."""
        if self.box.get_text().strip() != self.query:
            self.show_matches()
        if self.matches:
            self.go_to(self.matches[0])

    def go_to(self, setting):
        """Show *setting*: its tab, its folds opened, scrolled into view once
        they've slid open, the keyboard on it (or on the tickbox that turns
        it on, while it's greyed out) and it lit; the box empties."""
        self.clear()
        self.notebook.set_current_page(setting.page)
        opening = [fold for fold in setting.folds if not fold.is_open()]
        for fold in opening:
            fold.set_open(True)
        (_keyboard_target(setting.control) or self.box).grab_focus()
        _light(setting.lit)
        page = self.notebook.get_nth_page(setting.page)

        def scroll():
            """Scroll once (a GLib timeout that doesn't repeat)."""
            cards.scroll_to(page, setting.control, _ABOVE_FOUND_PX, _SETTLE_MS)
            return False
        slide = max((fold.revealer.get_transition_duration() for fold in opening), default=0)
        GLib.timeout_add(slide + _AFTER_FOLDS_MS, scroll)

    def _on_key(self, _window, event):
        """While results show, keys before the widget with the focus has them:
        Esc outside the box (in it, the box's stop-search) and the arrows
        through the results."""
        if self.stack.get_visible_child_name() != "results":
            return False
        if event.keyval == Gdk.KEY_Escape and self.window.get_focus() is not self.box:
            self.clear()
            self.box.grab_focus()
            return True
        if event.keyval in (Gdk.KEY_Down, Gdk.KEY_Up):
            return step_through_results(self.window, self.box, self.buttons,
                                        event.keyval == Gdk.KEY_Down)
        return False
