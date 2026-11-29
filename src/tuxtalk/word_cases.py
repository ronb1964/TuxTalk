"""Common English words that are never a name, to undo a capital the speech
engine gave one only because its own period came before it.

The list (words/en-lowercase.txt.gz, packaging/build-word-cases.py) holds
common words written only in lowercase, every form of each, and leaves out
any word a dictionary writes with a capital, any first name the US gave 100
or more babies since 1880, family words and app names ("John", "Will",
"Sage", "Mom", "Fedora"). A word it doesn't hold keeps its capital, so it
errs towards a capital too many, never a name made small. Read the first
time it's needed, then kept: about 71,000 words.
"""
import functools
import gzip
import zlib
from pathlib import Path

from .logger import setup_logger
from .word_spelling import starts_with_word

logger = setup_logger(__name__)

_LIST = Path(__file__).parent / "words" / "en-lowercase.txt.gz"
_CURLY_APOSTROPHE = "’"


@functools.cache
def _lowercase_words() -> frozenset:
    try:
        return frozenset(gzip.decompress(_LIST.read_bytes()).decode("utf-8").split())
    except (OSError, EOFError, zlib.error, UnicodeDecodeError) as exc:
        logger.warning(f"Couldn't read the English word list ({exc}); capitals stay")
        return frozenset()


def lowercased(word: str, your_words=()) -> str:
    """*word* without its first capital when it's on the list ("Bring" is
    "bring", "Don’t" is "don’t"); else as it is: a name, "I", "NASA", a word
    the list doesn't have, or one of *your_words* (Your Words) spelled with
    capitals ("Willow")."""
    if not word[:1].isupper() or word[1:] != word[1:].lower() or word == "I":
        return word
    key = word.lower().replace(_CURLY_APOSTROPHE, "'")
    if key not in _lowercase_words() or starts_with_word(word, your_words):
        return word
    return word[0].lower() + word[1:]
