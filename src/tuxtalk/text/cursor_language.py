"""Whether the text around the cursor is English or German, for the first
word's capital where a dictation is fitted into it (pipeline._fitting_rule).

The speech engine can't tell this for a word or two said on their own:
Whisper's guess is often wrong there ("ganz" heard as English), and
Parakeet doesn't say at all. The sentence the word goes into can: a few of
each language's commonest little words settle it. Where that sentence has
too few, the rest of its paragraph is read, a sentence each side at a time,
then the text around it the same way, so a German sentence isn't outvoted
by an English paragraph above it (issue #71). Where the first stretch with
enough mixes both, all the text read decides. The words of a quotation on
one side of the cursor ("Yes we can" in a German sentence) aren't counted.

Each list leaves out a word the other language, or a nearby one, also
writes ("in", "so", "was", "will", "also" and "die"; French "on", "or" and
"du"; Spanish "a", "me" and "es"; Danish "der", "den" and "mit"); "I"
counts only with its capital, as Italian writes "i".
"""
import re

from tuxtalk.text import sentence_fit
from tuxtalk.text.word_cases import WORD

LANGUAGES = frozenset(("en", "de"))
# Characters read on either side of the cursor: the sentence the word joins
# and a few around it, not the whole document.
CHARS = 200
# A quotation, opened and closed on one side of the cursor: a title or a
# saying, often in another language than the sentence around it. A single
# ’ with a letter after it is an apostrophe ("it’s"), not a quotation's end.
_QUOTED = re.compile(r'["„“»«][^"„“”»«]*["“”»«]|‚[^‚‘]*‘|‘[^‘]*?’(?!\w)')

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
    "mein", "meine", "meinen", "meinem", "meiner", "deine", "unsere",
))
# German words left out of _GERMAN, as nearby languages write them too, but
# that English seldom does: a sentence begun with them after an English one
# ("Mit der") may be German begun, too short to tell (carried_on).
_GERMAN_TOO = frozenset(("der", "den", "dem", "des", "mit"))
# Hits that are enough to go by, of either language or both, and how far
# ahead the winner must be.
_ENOUGH = 2
_AHEAD = 2


def of(before: str, after: str = "") -> str | None:
    """"en" or "de": the language of the text at the cursor, between *before*
    and *after* it, as the module says; None when its little words don't
    make it plain."""
    behind = [sentence_fit.sentences(line)[::-1]
              for line in sentence_fit.lines(_unquoted(before))[::-1]]
    ahead = [sentence_fit.sentences(line) for line in sentence_fit.lines(_unquoted(after))]
    nearest = (_first_enough([], behind[0], ahead[0])
               or _first_enough(behind[0] + ahead[0], _joined(behind[1:]), _joined(ahead[1:])))
    if nearest is None:
        return None
    return _plain(nearest) or _plain(_count(_joined(behind) + _joined(ahead)))


def carried_on(text: str) -> str | None:
    """"en" or "de": the language words typed after *text* carry it on in,
    for a sentence a recording carries on (pipeline._carried_by): that of
    the sentence *text* ends with, where its little words make it plain.
    Where it has none of either language's ("Please speak"), the text
    before it decides, as `of` reads it, as much as a cursor's read would
    be; where it has only German ones ("Meine", "Mit der", after an English
    sentence), it's German begun, too short to tell: None."""
    sentence = _unquoted(last_sentence(text))
    english, german = _count([sentence])
    if english + german >= _ENOUGH:
        return _plain((english, german))
    if not english and (german or any(word.lower() in _GERMAN_TOO
                                      for word in re.findall(WORD, sentence))):
        return None
    return of(text[-CHARS:])


def last_sentence(text: str) -> str:
    """The sentence *text* ends with, on its last line: the one words typed
    after it carry on."""
    return sentence_fit.sentences(sentence_fit.lines(text)[-1])[-1]


def _unquoted(text: str) -> str:
    """*text* without the words of its quotations; their marks stay, to end
    a sentence."""
    return _QUOTED.sub(lambda quotation: re.sub(WORD, "", quotation.group()), text)


def _joined(lines: list[list[str]]) -> list[str]:
    """The sentences of *lines*, in order."""
    return [sentence for line in lines for sentence in line]


def _first_enough(base: list[str], behind: list[str], ahead: list[str]) -> tuple[int, int] | None:
    """_count of *base* with the first sentence of *behind* and of *ahead*
    (each nearest the cursor first), then the first two of each, and so on:
    the first with enough hits to go by; None when even all of them hasn't."""
    for reach in range(1, max(len(behind), len(ahead)) + 1):
        counts = _count(base + behind[:reach] + ahead[:reach])
        if sum(counts) >= _ENOUGH:
            return counts
    return None


def _count(sentences: list[str]) -> tuple[int, int]:
    """The English and the German little words in *sentences*."""
    words = [word for sentence in sentences for word in re.findall(WORD, sentence)]
    keys = [word.lower().replace("’", "'") for word in words]
    return (sum(key in _ENGLISH for key in keys) + words.count("I"),
            sum(key in _GERMAN for key in keys))


def _plain(counts: tuple[int, int]) -> str | None:
    """"en" or "de" when one of *counts* (_count) is far enough ahead."""
    english, german = counts
    if english >= german + _AHEAD:
        return "en"
    if german >= english + _AHEAD:
        return "de"
    return None
