"""The search box Help and Preferences put over their tabs, and the results
it shows in their place.

Typing shows the matches instead of the tabs, with a screen reader hearing
how many with the box; Enter goes to the first, Up and Down step between
the box and the results, Esc empties the box and Ctrl+F comes back to it.
Each window brings what it searches, how a result looks and what going to
one does (help_dialog, prefs_search_box).
"""
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from tuxtalk.i18n import tr  # noqa: E402

# Under the count when a search found nothing.
NOTHING_FOUND_TIP = tr("Try a shorter word, or another name for it.")
# Where a typed letter is the widget's own: text boxes (the search box
# among them), and lists, which search themselves as you type.
_TAKES_TYPING = (Gtk.Editable, Gtk.TextView, Gtk.TreeView)


def count_line(found, query, none, some):
    """The line over the results, which a screen reader hears with the box:
    "3 results for 'labs'", "1 setting for 'quotes'", or "No results for
    'zzz'", from *none* or *some* (the form of a counted text that
    len(found) takes, i18n.ntr)."""
    return (some if found else none).format(count=len(found), query=query)


def focus_on_ctrl_f(window, box):
    """Ctrl+F in *window* puts the keyboard in its search *box*: an
    accelerator, so it works on a Cyrillic or Greek layout too."""
    keys = Gtk.AccelGroup()
    keys.connect(Gdk.KEY_f, Gdk.ModifierType.CONTROL_MASK, 0,
                 lambda *_args: box.grab_focus() or True)
    window.add_accel_group(keys)


class SearchPane:
    """A search box (.box) over *tabs*, which go in .stack with the results
    shown in their place while the box holds words.

    *find*(query) gives the matches, best first; *results_page*(matches,
    query, go_to) the widget showing them and its result buttons, in order;
    *count_line*(matches, query) what a screen reader hears with the box;
    *go_to*(match) shows one, called after the box is emptied.
    *on_empty_escape*(), if given, is what Esc does with the box already
    empty (Help closes). What a result went to is lit with *found_class*
    (light).
    """

    def __init__(self, window, tabs, placeholder, name, *, find, results_page, count_line,
                 go_to, found_class, on_empty_escape=None):
        """The box and the stack for *window*; *placeholder* is the box's
        dim hint, *name* what a screen reader calls it."""
        self.window = window
        self._found_class = found_class
        self._lit, self._watching, self._page_scrolls = [], False, []
        # First of the window's key handlers, which may stop a key. A click
        # on a button or a tab never reaches the window's button-press-event:
        # in the capture phase, before them, a gesture sees it and claims
        # nothing, so the click still goes where it was going.
        window.connect("key-press-event", self._on_input)
        window.connect("scroll-event", self._on_input)
        self._clicks = Gtk.GestureMultiPress.new(window)
        self._clicks.set_button(0)
        self._clicks.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self._clicks.connect("pressed", self._on_input)
        self._find, self._results_page, self._count_line = find, results_page, count_line
        self._go_to, self._on_empty_escape = go_to, on_empty_escape
        self.box = Gtk.SearchEntry(placeholder_text=placeholder)
        self.box.get_accessible().set_name(name)
        # search-changed waits a moment while typing goes on: results built
        # at every letter made typing stutter.
        self.box.connect("search-changed", self.show_matches)
        self.box.connect("activate", self._pick_first)
        # Esc in the box comes through the box, after an input method has
        # had it (Esc there ends a word being composed, not the search).
        self.box.connect("stop-search", lambda _box: self.escape())
        self.stack = Gtk.Stack()
        self.stack.add_named(tabs, "tabs")
        self.results, self.buttons, self.matches, self.query = None, [], [], ""
        window.connect("key-press-event", self._on_key)
        focus_on_ctrl_f(window, self.box)

    def show_matches(self, *_args):
        """Show the matches for the box's words, or the tabs when it's
        empty. Searched anew each time, so what's shown is what's there now."""
        if self.results is not None:
            self.stack.remove(self.results)
            self.results, self.buttons = None, []
        self.query = self.box.get_text().strip()
        if not self.query:
            self.matches = []
            self.box.get_accessible().set_description("")
            self.stack.set_visible_child_name("tabs")
            return
        self.matches = self._find(self.query)
        self.results, self.buttons = self._results_page(self.matches, self.query, self.go_to)
        self.box.get_accessible().set_description(self._count_line(self.matches, self.query))
        self.results.show_all()
        self.stack.add_named(self.results, "results")
        self.stack.set_visible_child_name("results")

    def clear(self):
        """Back to the tabs, the box empty."""
        self.box.set_text("")
        self.show_matches()

    def go_to(self, match):
        """Empty the box, back to the tabs, and show *match* there."""
        self.clear()
        self._go_to(match)

    def light(self, widgets):
        """Light *widgets*, what a result went to, until the person next
        clicks, presses a key or scrolls in the window, so a glance back
        after looking away still finds it. Watching starts once the click or
        Enter that went there is over."""
        self.unlight()
        self._lit = list(widgets)
        for widget in self._lit:
            widget.get_style_context().add_class(self._found_class)
        GLib.idle_add(self._watch, self._lit)

    def _watch(self, lit):
        """Watch for what takes the light off, *lit* still being lit: the
        wheel over a page goes to the page, never to the window."""
        if lit is self._lit:
            for area in {area for widget in lit for area in _scrolled_around(widget)}:
                self._page_scrolls.append((area, area.connect("scroll-event", self._on_input)))
            self._watching = True
        return False

    def _on_input(self, *_args):
        if self._watching:
            self.unlight()
        return False    # the event goes on to where it was going

    def unlight(self):
        """Take the light off what a result went to, if it's on."""
        for widget in self._lit:
            widget.get_style_context().remove_class(self._found_class)
        for area, handler in self._page_scrolls:
            if area.handler_is_connected(handler):      # not gone with a rebuilt page
                area.disconnect(handler)
        self._lit, self._watching, self._page_scrolls = [], False, []

    def _pick_first(self, _box):
        """Enter in the box goes to the first match, of what the box holds
        now: Enter can come before search-changed has."""
        if self.box.get_text().strip() != self.query:
            self.show_matches()
        if self.matches:
            self.go_to(self.matches[0])

    def escape(self):
        """Esc: a search is emptied, the keyboard back in the box; with none,
        on_empty_escape's, if any. True when it did something."""
        if self.box.get_text():
            self.clear()
            self.box.grab_focus()
            return True
        if self._on_empty_escape is not None:
            self._on_empty_escape()
            return True
        return False

    def _on_key(self, _window, event):
        """Keys before the widget with the focus has them: Esc outside the
        box (in it, the box's stop-search), the arrows through the results,
        and a letter typed where nothing takes typing, which goes into the
        box: the window opens with the keyboard on its tabs, so the box's
        hint shows, and typing still searches."""
        focus = self.window.get_focus()
        if event.keyval == Gdk.KEY_Escape and focus is not self.box:
            return self.escape()
        if event.keyval in (Gdk.KEY_Down, Gdk.KEY_Up):
            return self._step(event.keyval == Gdk.KEY_Down)
        modified = event.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK)
        typed = chr(Gdk.keyval_to_unicode(event.keyval))
        if (not modified and typed.isprintable() and not typed.isspace()
                and not isinstance(focus, _TAKES_TYPING)):
            self.box.grab_focus_without_selecting()     # the key then goes into it
        return False

    def _step(self, down):
        """Move the keyboard one step Down (*down*) or Up between the box and
        the result buttons; False when the key isn't for that (no results,
        the keyboard elsewhere)."""
        buttons = self.buttons
        if self.window.get_focus() is self.box:
            if down and buttons:
                buttons[0].grab_focus()
                return True
            return False
        at = next((n for n, button in enumerate(buttons) if button.has_focus()), None)
        if at is None:
            return False
        if down:
            buttons[min(at + 1, len(buttons) - 1)].grab_focus()
        else:
            (buttons[at - 1] if at else self.box).grab_focus()
        return True


def _scrolled_around(widget):
    """The scrolled areas *widget* is in, innermost first."""
    area = widget.get_ancestor(Gtk.ScrolledWindow)
    while area is not None:
        yield area
        parent = area.get_parent()
        area = parent.get_ancestor(Gtk.ScrolledWindow) if parent is not None else None
