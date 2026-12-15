"""Whether the text around the cursor is English or German, for the first
word's capital where a dictation is fitted into it (pipeline._fitting_rule).

The speech engine can't tell this for a word or two said on their own:
Whisper's guess is often wrong there ("ganz" heard as English), and
Parakeet doesn't say at all. The sentence the word goes into can: a few of
each language's commonest little words settle it. Each list leaves out a
word the other language, or a nearby one, also writes ("in", "so", "was",
"will", "also" and "die"; French "on", "or" and "du"; Spanish "a", "me" and
"es"; Danish "der", "den" and "mit"); "I" counts only with its capital,
as Italian writes "i". None when the text is too short, mixes both, or is
neither.
"""
import re

from .word_cases import WORD

LANGUAGES = frozenset(("en", "de"))
# Characters read on either side of the cursor: the sentence the word joins,
# a few dozen words, not the whole document.
CHARS = 200

_ENGLISH = frozenset((
    "the", "and", "is", "are", "to", "of", "you", "it", "that", "this", "with", "for", "have",
    "has", "be", "not", "we", "they", "he", "she", "my", "your", "our", "their", "at", "if",
    "can", "does", "did", "would", "could", "should", "there", "what", "when", "how", "just",
    "very", "from", "about", "been", "were", "it's", "i'm", "don't", "him", "them", "its", "his",
    "her", "these", "those", "which", "who", "than", "then",
))
_GERMAN = frozenset((
    "das", "und", "ist", "nicht", "ich", "ein", "eine", "einen", "zu", "auf", "sich", "auch",
    "wir", "sie", "für", "von", "sind", "noch", "aber", "schon", "wenn", "oder", "dass", "kann",
    "nur", "hier", "jetzt", "mir", "mich", "dir", "wird", "werden", "habe", "haben", "sehr",
    "ganz", "bei", "nach", "aus", "über", "doch", "wieder", "dann", "keine", "kein", "zum",
    "zur", "im", "vom", "einem", "einer", "eines", "weil", "denn", "nichts", "etwas", "dieser",
))
# Hits needed for a verdict, and how far ahead the winner must be.
_ENOUGH = 2
_AHEAD = 2


def of(before: str, after: str = "") -> str | None:
    """"en" or "de": the language of the text *before* and *after* the
    cursor, when its little words make it plain; None otherwise."""
    words = re.findall(WORD, before) + re.findall(WORD, after)
    keys = [word.lower().replace("’", "'") for word in words]
    english = sum(key in _ENGLISH for key in keys) + words.count("I")
    german = sum(key in _GERMAN for key in keys)
    if max(english, german) < _ENOUGH:
        return None
    if english >= german + _AHEAD:
        return "en"
    if german >= english + _AHEAD:
        return "de"
    return None
