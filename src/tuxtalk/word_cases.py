"""English words only ever written in lowercase, to undo a capital the speech
engine gave a word only because its own period came before it.

The list (words/en-lowercase.txt.gz, packaging/build-word-cases.py) comes
from the English spell-check dictionary: a word it also knows with a capital
("John", "Mark", "Will", "Monday") isn't on it, and neither is one it
doesn't know, so a name never loses its capital here. Read the first time
it's needed, then kept: about 87,000 words.
"""
import functools
import gzip
from pathlib import Path

from .logger import setup_logger

logger = setup_logger(__name__)

_LIST = Path(__file__).parent / "words" / "en-lowercase.txt.gz"


@functools.cache
def _lowercase_words() -> frozenset:
    try:
        return frozenset(gzip.decompress(_LIST.read_bytes()).decode("utf-8").split())
    except (OSError, EOFError, UnicodeDecodeError) as exc:
        logger.warning(f"Couldn't read the English word list ({exc}); capitals stay")
        return frozenset()


def lowercased(word: str) -> str:
    """*word* without its first capital when it's an English word written
    only in lowercase ("Bring" is "bring"); else *word* as it is ("John",
    "I", "NASA", a word the list doesn't have)."""
    if not word[:1].isupper() or word[1:] != word[1:].lower():
        return word
    low = word.lower()
    return low if low in _lowercase_words() else word
