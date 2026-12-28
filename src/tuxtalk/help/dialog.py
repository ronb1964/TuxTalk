"""The Help window, shared by the tray and Preferences: one tab along the
top for each situation, as help/text.py writes it for this computer, its
topics as cards (help_pages; Commands: commands_cards), in Preferences'
look (ui_style.use_tuxtalk_style), so the two windows match.

A search box over the tabs finds a card by the words a person knows
(help_search), as a feature known by name has no tab of its own; while it
holds a word, the matches (help_results) stand in for the tabs.

Tabs can't wrap to a second row in GTK 3, so each section added makes the
row wider; on a screen too narrow for it the row scrolls with arrows.
"""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Pango

from tuxtalk.help import (cards, commands_cards, outline as help_outline, help_pages,
                          results as help_results, search as help_search)
from tuxtalk.help import text as help_text, tours
from tuxtalk.ui import style as ui_style, web_links, window_fit
from tuxtalk.i18n import tr
from tuxtalk.help.search_pane import SearchPane
from tuxtalk.help.text import (COMMANDS_TITLE, FEEDBACK_URL, PROBLEMS_TITLE, REPORT_BUTTON,
                               REPORT_LINK, REPORT_NOTE)

# Help's text flows to the cards' width; a line about this many of the
# font's characters long reads easily, so the window is that plus
# _CARD_FRAME_PX of margins, the cards' borders and padding and the scroll
# bar, or the row of tabs plus _TABS_FRAME_PX if that is wider.
_LINE_CHARS = 87
_CARD_FRAME_PX = 100
_TABS_FRAME_PX = 60
HEIGHT = 600
# How far below the top of the page the card a search went to is put (room
# for the feature's title over it).
_ABOVE_FOUND_PX = 40
# How long the page keeps the found card in place while its cards wrap and
# settle.
_SETTLE_MS = 2500


def _open_report(_widget):
    """Open Report a Problem (a window of its own; see problem_report_window)."""
    from tuxtalk.help.problem_report_window import ReportWindow
    ReportWindow()


def _on_link(label, uri):
    """Help's Report a problem link opens its window, a "tour:" link its
    Show me tour (help/tours.py); any other link is a web page
    (web_links.open_web_page)."""
    if uri.startswith(tours.LINK):
        tours.show(uri.removeprefix(tours.LINK))
        return True
    if uri != REPORT_LINK:
        return web_links.open_web_page(uri)
    _open_report(label)
    return True


def _problems_page(markup, found):
    """The Problems section, with a Report a Problem button above its cards:
    the first thing seen there, not a link near the bottom of the page."""
    report = Gtk.Button(label=REPORT_BUTTON)
    report.get_style_context().add_class("suggested-action")
    report.connect("clicked", _open_report)
    report.set_valign(Gtk.Align.CENTER)     # not as tall as the two lines beside it
    note = Gtk.Label(label=REPORT_NOTE, xalign=0)
    note.set_line_wrap(True)
    note.get_style_context().add_class("dim-label")
    row = Gtk.Box(spacing=14)
    row.set_margin_bottom(6)
    row.pack_start(report, False, False, 0)
    row.pack_start(note, True, True, 0)
    return help_pages.page(markup, PROBLEMS_TITLE, _on_link, found, above=[row])


def _add_sections(notebook, sections, found):
    """A page in *notebook* for each of *sections*, help_text.tabs()' list;
    *found* gets each card's (focus, card) widgets by (tab, feature, heading),
    as help_search's entries name them."""
    for title, markup in sections:
        cards_here = {}
        if title == PROBLEMS_TITLE:
            page = _problems_page(markup, cards_here)
        elif title == COMMANDS_TITLE:
            # Its cards are the commands: its text is only a title and an
            # intro (a test keeps it so).
            commands = help_outline.parse(markup)
            page = commands_cards.all_groups_page(
                commands.title, commands.parts[0].intro,
                help_text.filled_page("commands_examples"), cards_here)
        else:
            page = help_pages.page(markup, title, _on_link, cards_here)
        found.update({(title, *key): widgets for key, widgets in cards_here.items()})
        notebook.append_page(page, Gtk.Label(label=title))


def _fit(window, notebook):
    """Size Help: a page _LINE_CHARS wide, or the row of tabs if wider. On a
    screen narrower than that (large text, a small or portrait screen) Help
    takes the screen less a margin, its lines wrap and the tabs scroll."""
    context = window.get_pango_context()
    char = context.get_metrics(context.get_font_description(), None).get_approximate_char_width()
    tabs = notebook.get_preferred_width()[0] + _TABS_FRAME_PX
    wanted = max(int(_LINE_CHARS * char / Pango.SCALE + _CARD_FRAME_PX), tabs)
    width = window_fit.width_on_screen(wanted)
    notebook.set_scrollable(width < wanted)
    window.set_default_size(width, HEIGHT)


def _page_of(notebook, title):
    """The number of *notebook*'s tab called *title*, or -1."""
    return next((number for number in range(notebook.get_n_pages())
                 if notebook.get_tab_label_text(notebook.get_nth_page(number)) == title), -1)


def open_section(notebook, word):
    """Show the section whose title contains *word* ("writing"), if any."""
    for number in range(notebook.get_n_pages()):
        if word.lower() in notebook.get_tab_label_text(notebook.get_nth_page(number)).lower():
            notebook.set_current_page(number)
            return


class _Help:
    """An open Help window's tabs, its search (search_pane.SearchPane) and
    what the search finds: Help's text as it was last written for this
    computer, and the language its voice commands were shown in."""

    def __init__(self, window, sections):
        """The parts for *window*, written from *sections* (help_text.tabs())."""
        self.window = window
        self.notebook = Gtk.Notebook()
        self.notebook.get_accessible().set_name(tr("Help sections"))
        self.search = SearchPane(
            window, self.notebook, tr("Search Help: a feature, a command, any word"),
            tr("Search Help"),
            find=lambda query: help_search.search(self.entries, query),
            results_page=help_results.page, count_line=help_results.count_line,
            go_to=self.jump, found_class="tt-found", on_empty_escape=window.destroy)
        self.write(sections)

    def write(self, sections):
        """Write the tabs, and what the search box searches, from *sections*
        (help_text.tabs()), on the tab shown; a search shown is run again.
        The Commands tab shows the voice commands in the language set now.
        The keyboard in a page, which goes with it, comes back to the tabs."""
        self.written = _written(sections)
        self.entries = help_search.index(sections)
        self.found = {}
        focus = self.search.window.get_focus()
        held = focus is not None and focus is not self.notebook and focus.is_ancestor(
            self.notebook)
        shown = self.notebook.get_current_page()
        while self.notebook.get_n_pages():
            self.notebook.remove_page(-1)
        _add_sections(self.notebook, sections, self.found)
        self.notebook.show_all()     # GTK won't show a hidden page
        if shown >= 0:      # -1 when first written; GTK reads -1 as the last tab
            self.notebook.set_current_page(shown)
        if held:
            self.notebook.grab_focus()
        self.search.show_matches()

    def jump(self, entry):
        """Open *entry*'s tab at its card, outlined until the next click, key
        or scroll, with the keyboard (and a screen reader) on it near the top."""
        focus, card = self.found[(entry.tab, entry.part, entry.title)]
        number = _page_of(self.notebook, entry.tab)
        self.notebook.set_current_page(number)
        self.search.light([card])
        focus.grab_focus()
        # Focusing alone scrolls only as far as it must, the card at the bottom.
        cards.scroll_to(self.notebook.get_nth_page(number), card, _ABOVE_FOUND_PX, _SETTLE_MS)


_open_help = None     # the _Help while Help is open


def _written(sections):
    """What Help shows from *sections*: their text and the language its
    voice commands are in (Voice commands in), which the text doesn't say."""
    return sections, commands_cards.command_language()


def _search_for(help_window, query):
    """Show what Help's search finds for *query*, the keyboard in the box."""
    help_window.search.box.set_text(query)
    help_window.search.show_matches()
    help_window.search.box.grab_focus_without_selecting()


def _bring_forward(tab, query):
    """Bring the open Help forward, on *tab* when one is named (a search
    shown makes way for it), or showing what it finds for *query*; its
    text up to date with the settings, the keyboard on what's shown.
    Returns the window."""
    sections = help_text.tabs()
    if _written(sections) != _open_help.written:
        _open_help.write(sections)
    search = _open_help.search
    if tab:
        search.clear()
        open_section(_open_help.notebook, tab)
    showing_tabs = search.stack.get_visible_child_name() == "tabs"
    (_open_help.notebook if showing_tabs else search.box).grab_focus()
    if query:
        _search_for(_open_help, query)
    from tuxtalk.ui.raise_window import raise_window
    raise_window(_open_help.window)
    return _open_help.window


def _buttons(window):
    """The feedback link and the Close button under the sections. The link
    is passive, there whichever section is open: Help never asks for
    feedback on its own; this is only for people who go looking."""
    feedback_link = Gtk.LinkButton.new_with_label(
        FEEDBACK_URL, tr("Questions or feedback? Leave a note on TuxTalk Discussions"))
    web_links.follow_links(feedback_link)
    feedback_link.set_halign(Gtk.Align.START)
    feedback_link.set_margin_top(6)
    close_button = Gtk.Button(label=tr("Close"))
    close_button.connect("clicked", lambda w: window.destroy())
    buttons = Gtk.Box()
    buttons.set_margin_top(6)
    buttons.pack_end(close_button, False, False, 0)
    return feedback_link, buttons


def show_help_dialog(tab=None, query=""):
    """Show Help, on its first section (Start Here), or on the section whose
    title contains *tab* ("writing" from Labs), or with what its search
    finds for *query* (Preferences' search passing a search on). An open
    Help is brought forward instead (_bring_forward). Returns the window.

    A plain window, not a Gtk.Dialog: KWin keeps a dialog with no parent
    above every other window of its app, so the Report a Problem window it
    opens came up behind it."""
    global _open_help
    if _open_help is not None:
        return _bring_forward(tab, query)

    window = Gtk.Window(title=tr("TuxTalk Help"))
    window.set_position(Gtk.WindowPosition.CENTER)
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    for side in ("top", "bottom", "start", "end"):
        getattr(content, f"set_margin_{side}")(10)
    window.add(content)

    ui_style.use_tuxtalk_style(window)
    title = Gtk.Label()
    title.set_markup(tr("<big><b>TuxTalk Help</b></big>"))
    content.pack_start(title, False, False, 6)
    help_window = _Help(window, help_text.tabs())
    help_window.search.box.set_margin_bottom(6)
    content.pack_start(help_window.search.box, False, False, 0)
    content.pack_start(help_window.search.stack, True, True, 0)
    for widget in _buttons(window):
        content.pack_start(widget, False, False, 0)

    content.show_all()      # a hidden widget asks for no width
    _fit(window, help_window.notebook)
    if tab:
        open_section(help_window.notebook, tab)
    _open_help = help_window
    window.connect("destroy", _forget_help)
    help_window.settings_monitor = commands_cards.follow_settings(window, _follow_settings)
    window.show_all()
    window.present()  # Bring to front and focus
    # The keyboard and a screen reader start on the tabs, at the section
    # shown: the arrows change section and Tab goes into its text; a letter
    # typed there starts a search. Once shown: a grab before can fail, and
    # GTK then starts on the search box, the first thing that takes focus.
    help_window.notebook.grab_focus()
    if query:
        _search_for(help_window, query)
    return window


def _follow_settings():
    """The settings were saved while Help is open: its text follows them (the
    keys it names, the language of its voice commands)."""
    if _open_help is not None:
        sections = help_text.tabs()
        if _written(sections) != _open_help.written:
            _open_help.write(sections)


def _forget_help(_window):
    """Help was closed: the next open builds it again."""
    global _open_help
    _open_help = None
