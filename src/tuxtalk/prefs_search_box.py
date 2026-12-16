"""Preferences' search box, above the tabs.

Typing in it shows the settings its words match (prefs_search) in place of
the tabs, as Help's search does, each named as the window names it with
where it is ("Text → Fine-tuning → Formatting") and what it does. Picking one (a click,
Enter, or the arrow keys then Enter) goes to it: its tab, every fold it's
in opened, scrolled into view, the keyboard on it, and lit a moment so
it's plain what was found. Esc empties the box; Ctrl+F comes back to it.
"""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from . import cards, prefs_search, search_pane, word_search
from .help_dialog import show_help_dialog
from .i18n import tr
from .prefs_tab import description

# A setting gone to is lit a moment (prefs_style.css's .prefs-found).
_FOUND_CLASS = "prefs-found"
# After the folds' slide-down (and their own scroll to show what they hold),
# so the scroll to the setting is the last one. It goes near the top, the
# heading over it in view, never under the "more below" fade at the bottom.
_AFTER_FOLDS_MS = 120
_ABOVE_FOUND_PX = 60
_SETTLE_MS = 500


def count_line(found, query):
    """The line over the results: 2 settings for 'quotes', or none."""
    return search_pane.count_line(found, query, (
        tr("No settings for '{query}'"), tr("1 setting for '{query}'"),
        tr("{count} settings for '{query}'")))


def _result(setting, query, on_pick):
    """*setting*'s result: its name, the words matched in bold, over what it
    does (the line under it on its tab) and where it is; a button, named
    for a screen reader by its name and place."""
    name = Gtk.Label(xalign=0)
    name.set_markup(word_search.highlight(setting.name, query))
    name.set_line_wrap(True)
    lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    lines.pack_start(name, False, False, 0)
    about = description(setting.control)
    if about:
        does = Gtk.Label(label=about, xalign=0)
        does.set_line_wrap(True)
        does.get_style_context().add_class("setting-description")
        lines.pack_start(does, False, False, 0)
    where = Gtk.Label(label=" → ".join(setting.where), xalign=0)
    where.set_line_wrap(True)
    where.set_opacity(0.7)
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
    GLib.timeout_add(search_pane.FOUND_MS, unlight)


def _before(child, parent):
    """What comes before *child* in *parent*, nearest first: the box's
    children before it, or the grid's cells left of it in its row."""
    if isinstance(parent, Gtk.Grid):
        row = parent.child_get_property(child, "top-attach")
        column = parent.child_get_property(child, "left-attach")
        return [cell for cell in parent.get_children()
                if parent.child_get_property(cell, "top-attach") == row
                and parent.child_get_property(cell, "left-attach") < column]
    siblings = parent.get_children()
    return list(reversed(siblings[:siblings.index(child)]))


def _tickbox_in(widget):
    """The tickbox *widget* is or holds, if it can take the keyboard."""
    boxes = widget.get_children() if isinstance(widget, Gtk.Box) else [widget]
    return next((w for w in boxes if isinstance(w, Gtk.CheckButton) and w.is_sensitive()), None)


def _keyboard_target(control):
    """Where the keyboard goes for *control*: itself, or for one greyed out
    until a tickbox before it in its row is ticked (Hands-free's seconds,
    Send's delay), that tickbox, which can take it; None for neither."""
    if control.is_sensitive():
        return control
    child, parent = control, control.get_parent()
    while isinstance(parent, (Gtk.Box, Gtk.Grid)):
        for widget in _before(child, parent):
            if (tickbox := _tickbox_in(widget)) is not None:
                return tickbox
        if isinstance(parent, Gtk.Grid):
            return None
        child, parent = parent, parent.get_parent()
    return None


def _results_page(found, query, on_pick):
    """The page of results for *query*: the count, a button for each of
    *found*, and one passing the search on to Help; (the page, its buttons)."""
    results = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    results.set_margin_top(10)
    heading = Gtk.Label(xalign=0)
    heading.set_markup(f"<b>{GLib.markup_escape_text(count_line(found, query))}</b>")
    results.pack_start(heading, False, False, 0)
    if not found:
        results.pack_start(Gtk.Label(label=search_pane.NOTHING_FOUND_TIP, xalign=0),
                           False, False, 0)
    buttons = [_result(setting, query, on_pick) for setting in found]
    # What a setting is for, or how to do something, may be in Help.
    in_help = Gtk.Button(label=tr("Search Help for “{query}”").format(query=query),
                         halign=Gtk.Align.START)
    in_help.set_margin_top(8)
    in_help.connect("clicked", lambda _b: show_help_dialog(query=query))
    buttons.append(in_help)
    for button in buttons:
        results.pack_start(button, False, False, 0)
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.add(results)
    return scroll, buttons


def _go_to(notebook, setting, box):
    """Show *setting*: its tab, its folds opened, scrolled into view once
    they've slid open, the keyboard on it (or on the tickbox that turns it
    on, while it's greyed out, else in the search *box*) and it lit."""
    notebook.set_current_page(setting.page)
    opening = [fold for fold in setting.folds if not fold.is_open()]
    for fold in opening:
        fold.set_open(True)
    (_keyboard_target(setting.control) or box).grab_focus()
    _light(setting.lit)
    page = notebook.get_nth_page(setting.page)

    def scroll():
        """Scroll once (a GLib timeout that doesn't repeat)."""
        cards.scroll_to(page, setting.control, _ABOVE_FOUND_PX, _SETTLE_MS)
        return False
    slide = max((fold.revealer.get_transition_duration() for fold in opening), default=0)
    GLib.timeout_add(slide + _AFTER_FOLDS_MS, scroll)


def search_box(window, notebook):
    """The search box of the Preferences *window* and the results it shows
    in place of *notebook* (search_pane.SearchPane): put .box above .stack,
    which holds the notebook. Read from the window at each search, so what's
    found is what's shown now."""
    def find(query):
        shown = [setting for setting in prefs_search.index(notebook)
                 if prefs_search.can_show(setting, notebook)]
        return prefs_search.search(shown, query)
    pane = search_pane.SearchPane(window, notebook,
                                  tr("Search settings, like “microphone” or “numbers”"),
                                  tr("Search Preferences"), find=find, results_page=_results_page,
                                  count_line=count_line,
                                  go_to=lambda setting: _go_to(notebook, setting, pane.box))
    return pane
