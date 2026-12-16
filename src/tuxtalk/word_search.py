"""Finding what a person means by the few words they type, the way Help's
search and Preferences' search both do.

Several words match in any order, each where it starts a word ("ai" isn't
in "again"), with case, spacing, accents and filler words ("how to", "not
working") not counting, and a few everyday names for what TuxTalk calls by
another (CPU for "the processor"). rank() says how well one place answers a
search: the words in its heading first, then anywhere in it.
"""
import re
import unicodedata
from typing import NamedTuple

from gi.repository import GLib

# Everyday words for what TuxTalk calls by another name: CPU is always "the
# processor" in Help, GPU "the graphics card", starting with the desktop
# "Launch TuxTalk at login".
SYNONYMS = {
    "cpu": ("processor",),
    "gpu": ("graphics card",),
    "mic": ("microphone",),
    "hotkey": ("dictation key",),
    "hotkeys": ("dictation key",),
    "autostart": ("at login",),
    "startup": ("at login",),
    "login": ("at login",),
    "remove": ("uninstall",),
    "filler": ("um",),
    "bilingual": ("two or more languages",),
    "multilingual": ("two or more languages",),
    "mixed": ("two or more languages",),
    "music": ("other sound",),
    "punctuation": ("period", "quotes"),
    "capitals": ("caps",),
}
_LABS_WORDS = ("lab", "labs", "tuxtalk labs")

# Words a question is made of that say nothing about what's wanted: "how
# to uninstall" is a search for "uninstall", "mic not working" for "mic";
# everything searched is about TuxTalk.
_FILLER = frozenset({
    "a", "an", "and", "are", "can", "do", "does", "for", "how", "i", "in", "is", "it", "me",
    "my", "not", "of", "on", "the", "to", "what", "when", "where", "why", "with", "work",
    "working", "tuxtalk"})


class _PlainLetters(dict):
    """For str.translate: each letter without its accents ("é" is "e"),
    worked out the first time it's met. One character stays one character,
    so a place found in the plain text is the same place in the text shown."""

    def __missing__(self, code):
        parts = unicodedata.normalize("NFD", chr(code))
        plain = parts[0] if all(unicodedata.combining(mark) for mark in parts[1:]) else chr(code)
        self[code] = plain
        return plain


_PLAIN_LETTERS = _PlainLetters()


def _plain(text):
    """*text* without accents, as long as it was."""
    return text if text.isascii() else text.translate(_PLAIN_LETTERS)


class Query(NamedTuple):
    """A search, ready to match: the whole of it as one phrase, then each
    word that counts, with whether that word asks for TuxTalk Labs."""
    phrase: re.Pattern
    words: tuple


def _pattern(*names):
    """Where any of *names* starts a word ("ai" isn't in "again"), any case,
    any spacing between a name's words."""
    return re.compile("|".join(r"(?<!\w)" + r"\s+".join(map(re.escape, name.split()))
                               for name in dict.fromkeys(names)), re.IGNORECASE)


def _names(word):
    """*word* and its other names; a plural also finds its singular."""
    stem = word[:-1] if len(word) > 3 and word.endswith("s") else word
    return (stem, *SYNONYMS.get(word, ()), *SYNONYMS.get(stem, ()))


def parse(query):
    """*query* ready to match, or None for one with no words."""
    words = _plain(" ".join(query.lower().split())).split()
    if not words:
        return None
    kept = [word for word in words if word not in _FILLER] or words
    return Query(_pattern(" ".join(words), *SYNONYMS.get(" ".join(words), ())),
                 tuple((_pattern(*_names(word)), word in _LABS_WORDS) for word in kept))


# rank()'s answers up to here have every word of the search.
_EVERY_WORD = 2


def rank(heading, rest, query, labs=False):
    """How well a place with *heading* and the words *rest* answers *query*
    (parse's), best first: the phrase in the heading (0), every word there
    (1), the phrase or every word anywhere (2), then fewer words found (3
    and on); None when none is. A *labs* place answers a word asking for
    TuxTalk Labs."""
    heading, rest = _plain(heading), _plain(rest)
    if query.phrase.search(heading):
        return 0
    if all(word.search(heading) for word, _labs in query.words):
        return 1
    found = sum(bool(word.search(heading) or word.search(rest) or (asks_labs and labs))
                for word, asks_labs in query.words)
    if query.phrase.search(rest) or found == len(query.words):
        return 2
    return 3 + len(query.words) - found if found else None


def search(items, query, rank_of):
    """The *items* answering *query*, best first by *rank_of*(item, parsed
    query), rank()'s answer for that item; each rank in the items' order.
    Places with only some of the words are left out when any has them all:
    "two languages" isn't answered by everything that says "two"."""
    query = parse(query)
    if query is None:
        return []
    ranked = sorted((rank_of_item, n) for n, item in enumerate(items)
                    if (rank_of_item := rank_of(item, query)) is not None)
    if ranked and ranked[0][0] <= _EVERY_WORD:
        ranked = [(rank_of_item, n) for rank_of_item, n in ranked if rank_of_item <= _EVERY_WORD]
    return [items[n] for _rank, n in ranked]


def first_match(text, query):
    """(start, end) of the first place in *text* that *query* matches, the
    whole phrase before any one word; None when it's nowhere."""
    query = parse(query)
    if query is None:
        return None
    text = _plain(text)
    found = query.phrase.search(text) or min(
        (hit for word, _labs in query.words if (hit := word.search(text))),
        key=lambda hit: hit.start(), default=None)
    return found.span() if found else None


def highlight(text, query):
    """*text* as Pango markup with the first place *query* matches in bold."""
    span = first_match(text, query)
    escape = GLib.markup_escape_text
    if span is None:
        return escape(text)
    start, end = span
    return f"{escape(text[:start])}<b>{escape(text[start:end])}</b>{escape(text[end:])}"
