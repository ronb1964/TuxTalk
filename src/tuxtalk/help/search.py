"""Searching Help by the words a person knows.

Help is sorted by situation (Chatting, Writing, Terminals), so a feature
known only by its name, a TuxTalk Labs one above all, has no tab to look
under. The index holds everything Help shows this person (their own keys
filled in), each under the place a result jumps to: every card, the lines
at the top of a page or a feature, the voice command cards of the Commands
tab in the language they're said in, and that tab's intro and examples.
What stands between those places (a page's title, the Labs line over a
group of commands, Problems' Report a Problem button) is found with the
card under it; help_dialog shows the matches and jumps to the one picked.
"""
import re
from typing import NamedTuple

from tuxtalk.help import cards, commands_cards, outline as help_outline, word_search
from tuxtalk.commands import reference as ref
from tuxtalk.help.text import (COMMANDS_TITLE, PROBLEMS_TITLE, REPORT_BUTTON, REPORT_NOTE,
                               filled_page)


class Entry(NamedTuple):
    """One card Help can jump to: its tab, the feature it's under ("" for
    none), its heading and dim note, whether it's a Labs one, and its words
    as plain text; on a page's first card, the page's title, searched as a
    heading is."""
    tab: str
    part: str
    title: str
    note: str
    labs: bool
    text: str
    page: str = ""


# Help's links (<a href>) are a GtkLabel's, which Pango's own parser doesn't
# know; their words stay.
_LINK_TAG = re.compile(r"</?a\b[^>]*>")


def _plain(markup):
    """*markup* as plain text, links included."""
    return cards.plain(_LINK_TAG.sub("", markup))


# What a tab shows above its first card besides its title (help_dialog).
_ABOVE = {PROBLEMS_TITLE: f"{REPORT_BUTTON}\n{REPORT_NOTE}"}


def _help_entries(tab, markup):
    """The entries of the Help tab *tab*: a feature's opening lines count as
    a card of their own, under the feature's name. The first carries the
    page's title and what's shown above it (_ABOVE)."""
    page = help_outline.parse(markup)
    entries = []
    for part in page.parts:
        if part.intro:
            # A page's own opening lines, before any feature, under its tab's name.
            entries.append(Entry(tab, part.title, part.title or tab, part.note, part.labs,
                                 _plain(part.intro)))
        entries.extend(Entry(tab, part.title, section.title, section.note,
                             section.labs or part.labs, _plain(section.body))
                       for section in part.sections)
    above = _ABOVE.get(tab)
    entries[0] = entries[0]._replace(
        page=page.title, text=entries[0].text + (f"\n{above}" if above else ""))
    return entries


def _command_entries(markup):
    """The Commands tab: its intro, one entry per card under its group's
    name, with the command language's words when the cards show them, and the examples
    under the cards. The intro and examples are found under the first
    group, whose page they're on (commands_cards.all_groups_page); the line
    over a group naming the Labs tickboxes it needs, with its first card."""
    first = ref.GROUPS[0]
    page = help_outline.parse(markup)
    yield Entry(COMMANDS_TITLE, first, page.title, "", False, _plain(page.parts[0].intro))
    lang = commands_cards.command_language()
    for group in ref.GROUPS:
        sections = [s for s in ref.SECTIONS if s.group == group]
        labs = commands_cards.labs_line(sections)
        for number, section in enumerate(sections):
            text = commands_cards.spoken(section, lang)
            if labs and not number:
                text += "\n" + _plain(labs)
            yield Entry(COMMANDS_TITLE, group, section.title, "", bool(section.labs), text)
    yield Entry(COMMANDS_TITLE, first, commands_cards.EXAMPLES_TITLE, "", False,
                _plain(filled_page("commands_examples")))


def index(sections):
    """Every card of *sections* (help_text.tabs()' list), in Help's order."""
    entries = []
    for tab, markup in sections:
        entries.extend(_command_entries(markup) if tab == COMMANDS_TITLE
                       else _help_entries(tab, markup))
    return tuple(entries)


def _rank(entry, query):
    """How well *entry* answers *query* (word_search.rank): its page, feature
    and card titles are its heading; a command card's group by the name its
    heading shows, not the English key it's found by."""
    part = entry.part
    if entry.tab == COMMANDS_TITLE:
        part = ref.GROUP_TITLES.get(part, part)
    return word_search.rank(f"{entry.page} {part} {entry.title}",
                            f"{entry.note} {entry.text} {entry.tab}", query, entry.labs)


def search(entries, query):
    """The *entries* answering *query*, best first (_rank), each rank in
    Help's order. Case, spacing, accents and filler words don't count."""
    return word_search.search(entries, query, _rank)
