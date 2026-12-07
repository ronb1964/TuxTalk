"""Whether the capital the speech engine gave a word, only because it took
the word for a sentence's start, may be made small again: after a said
comma that took the engine's period, and where a dictation carries on a
sentence already there (sentence_fit, type_at_pause, a continued dictation).

In English the answer comes from a list (words/en-lowercase.txt.gz, built by
packaging/build-word-cases.py) of common words written only in lowercase,
every form of each. It leaves out a word a dictionary writes with a capital
(a place, a person, "More"), a first name given to US babies since 1880, a
family word, a single letter and an app's name ("China", "John", "Sage",
"Mom", "B", "Telegram"); the commonest words lose out only to a sure
capital or a name 5,000 babies had ("any", "can" and "small" are on it).
A word it doesn't hold keeps its capital, so it errs towards a capital too
many rather than a name made small. Read the first time it's needed, then
kept: about 72,000 words.

The list is English only. Where it can't tell (english=False), a capital
goes unless the word plainly isn't a sentence start: I, an acronym, one of
Your Words. Which rule a word gets, and none in a language that gives its
nouns capitals, is the caller's to say (pipeline._capitals).
"""
import functools
import gzip
import re
import zlib
from pathlib import Path

from .logger import setup_logger
from .word_spelling import starts_with_word

logger = setup_logger(__name__)

_LIST = Path(__file__).parent / "words" / "en-lowercase.txt.gz"
_CURLY_APOSTROPHE = "’"
# A word as dictated: letters first, then letters, digits, apostrophes and
# hyphens, so "Check-in" is one word for Your Words and "Don't" one word.
WORD = r"[^\W\d_][\w'’-]*"
_FIRST_WORD = re.compile(WORD)
# Where a name of Your Words can't run on: a line break as it's held before
# typing (normalize.LINE_BREAK, "§SHIFT_ENTER§", whose letters would join
# the name's), a newline or a tab.
_NAME_ENDS = re.compile("[\n\t\xa7]")


@functools.cache
def _lowercase_words() -> frozenset:
    try:
        return frozenset(gzip.decompress(_LIST.read_bytes()).decode("utf-8").split())
    except (OSError, EOFError, zlib.error, UnicodeDecodeError) as exc:
        logger.warning(f"Couldn't read the English word list ({exc}); capitals stay")
        return frozenset()


def is_everyday(word: str) -> bool:
    """Whether *word* is a common English word written in lowercase, or a
    number: what a speech engine seldom gets wrong, unlike a name or a term
    (correction_watch)."""
    word = word.lower()
    return word.isdigit() or word in _lowercase_words()


def lowercased(word: str, your_words=(), english: bool = True, text: str = "") -> str:
    """*word* without its first capital when that capital can only be a
    sentence start's ("Bring" is "bring", "Don’t" is "don’t", "Well-known" is
    "well-known"); else as it is: "I" and "I'm", "NASA", the start of one of
    *your_words* (Your Words) spelled with capitals ("Willow", "Check-in",
    "New York" when *text*, the words from *word* on, says "New York ...")
    and, with *english*, any word the list doesn't hold, so a name.
    Without *english* (a dictation that may be in another language, where
    the list can't tell) every other word loses its capital."""
    if not word[:1].isupper() or word[1:] != word[1:].lower():
        return word
    key = word.lower().replace(_CURLY_APOSTROPHE, "'")
    context = _NAME_ENDS.split(text or word, 1)[0]
    if key == "i" or key.startswith("i'") or starts_with_word(context, your_words):
        return word
    if english and key not in _lowercase_words() \
            and key.split("-", 1)[0] not in _lowercase_words():
        return word
    return word[0].lower() + word[1:]


def first_lowercased(text: str, uncapitalise) -> str:
    """*text* with its first word given to *uncapitalise* (lowercased, set up
    by the caller), carrying on a sentence; as it is without a rule."""
    if not uncapitalise:
        return text
    m = _FIRST_WORD.match(text)
    return uncapitalise(m[0], text=text) + text[m.end():] if m else text
