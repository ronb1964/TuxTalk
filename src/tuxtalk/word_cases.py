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
Your Words. Where nouns have capitals (German), only a word that is seldom
or never a noun loses it: one German writers put small at least nine times
in ten inside a sentence (words/de-lowercase.txt.gz, built by
packaging/build-german-cases.py from the Leipzig Corpora Collection: "gut",
"nächste", about 11,000 words), one of a short list of German pronouns,
articles, conjunctions, prepositions, adverbs and verb forms
(_GERMAN_NEVER_NOUNS), or of English ones where the dictation may be
English. So "und Hand" and "der Morgen" keep their capitals, "ganz Gut"
and "und Dann" go small. A word on the German list can still be a noun or
a name: right after an article or "alles" with no noun after it ("der
Nächste bitte", "alles Gute zum"), or after "Herr" or "Frau" ("Herr
Lange"), it keeps its capital, while "die nächste Woche" goes small. A
surname that's also a common word said elsewhere ("ask Groß") loses it:
Your Words keeps it. Which rule a word gets is the caller's to say
(pipeline._capitals).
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
_GERMAN_LIST = _LIST.with_name("de-lowercase.txt.gz")
_CURLY_APOSTROPHE = "’"
# A word as dictated: letters first, then letters, digits, apostrophes and
# hyphens, so "Check-in" is one word for Your Words and "Don't" one word.
WORD = r"[^\W\d_][\w'’-]*"
_FIRST_WORD = re.compile(WORD)
# Where a name of Your Words can't run on: a line break as it's held before
# typing (normalize.LINE_BREAK, "§SHIFT_ENTER§", whose letters would join
# the name's), a newline or a tab.
_NAME_ENDS = re.compile("[\n\t\xa7]")

# German words that are never nouns, so never keep a capital mid-sentence:
# pronouns, articles, conjunctions, prepositions, adverbs and verb forms.
# Left out: "sie", "ihr" and their forms (formal "Sie", "Ihr" have capitals),
# and words that are also nouns ("morgen", "mal", "recht", infinitives).
# Most are on the German list too; it misses "du" and its forms (letters
# write "Du") and the conjunctions that open a clause after a comma, which
# its short sentences seldom have ("warum", "obwohl"), and they never take
# a noun's capital whatever comes before them.
_GERMAN_NEVER_NOUNS = frozenset((
    "ich", "du", "er", "es", "wir", "mich", "mir", "dich", "dir", "ihn", "ihm", "uns", "euch",
    "sich", "man", "mein", "meine", "meinen", "meinem", "meiner", "meines", "dein", "deine",
    "deinen", "deinem", "deiner", "deines", "sein", "seine", "seinen", "seinem", "seiner",
    "seines", "unser", "unsere", "unseren", "unserem", "unserer", "euer", "eure", "euren", "eurem",
    "eurer", "jemand", "niemand", "nichts", "etwas", "alles", "alle", "beide", "viele", "einige",
    "manche", "jeder", "jede", "jedes", "jeden", "jedem", "dieser", "diese", "dieses", "diesen",
    "diesem", "welcher", "welche", "welches", "welchen", "welchem", "was", "wer", "wen", "wem",
    "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem", "einer", "eines",
    "kein", "keine", "keinen", "keinem", "keiner", "keines",
    "und", "oder", "aber", "denn", "sondern", "doch", "dass", "ob", "weil", "wenn", "als", "wie",
    "obwohl", "bevor", "nachdem", "damit", "sodass", "falls", "sowie", "sowohl", "weder",
    "entweder", "warum", "wieso", "weshalb", "weswegen", "wobei", "indem", "sofern", "womit",
    "wodurch", "worauf", "zumal", "obgleich", "wenngleich",
    "in", "im", "an", "am", "auf", "aus", "bei", "beim", "mit", "nach", "von", "vom", "vor", "zu",
    "zum", "zur", "für", "über", "unter", "um", "durch", "gegen", "ohne", "bis", "seit",
    "zwischen", "hinter", "neben", "trotz", "wegen", "während",
    "dann", "auch", "noch", "schon", "nicht", "nur", "sehr", "so", "jetzt", "hier", "da", "dort",
    "immer", "nie", "oft", "wieder", "heute", "gestern", "bald", "gleich", "gerade", "eben", "ja",
    "nein", "vielleicht", "also", "sonst", "trotzdem", "deshalb", "deswegen", "darum", "außerdem",
    "zuerst", "danach", "dabei", "dafür", "dazu", "davon", "daher", "wohl", "etwa", "ganz", "fast",
    "mehr", "weniger", "sogar", "eigentlich", "natürlich", "wirklich", "bitte", "danke",
    "bin", "bist", "ist", "sind", "seid", "war", "warst", "waren", "habe", "hast", "hat", "habt",
    "hatte", "hatten", "wird", "wirst", "werde", "würde", "würden", "kann", "kannst", "konnte",
    "muss", "musst", "musste", "will", "willst", "wollte", "soll", "sollte", "darf", "möchte",
    "mag",
))
# Before a German word that's an adjective made a noun when no noun follows
# ("der Nächste bitte", "alles Gute"): articles and words used as one.
_GERMAN_ARTICLES = frozenset((
    "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem", "einer", "eines",
    "kein", "keine", "keinen", "keinem", "keiner", "keines", "dieser", "diese", "dieses",
    "diesen", "diesem", "jeder", "jede", "jedes", "jeden", "jedem", "mein", "meine", "meinen",
    "meinem", "meiner", "dein", "deine", "deinen", "deinem", "deiner", "sein", "seine",
    "seinen", "seinem", "seiner", "unser", "unsere", "unseren", "unserem", "unserer",
    "alles", "etwas", "nichts", "viel", "wenig",
))
# Written small after an article all the same ("die beiden", "die anderen").
_SMALL_AFTER_ARTICLES = frozenset((
    "beide", "beiden", "andere", "anderen", "anderer", "anderes", "meisten", "wenigen",
    "vielen", "einzelnen",
))
# Before a German name: what comes next keeps its capital ("Herr Lange").
_GERMAN_TITLES = frozenset(("herr", "herrn", "frau", "familie"))
_LAST_WORD = re.compile(rf"({WORD})\s*$")

# English words that are never nouns and aren't German nouns either, for a
# dictation that may be English or German ("and Then" goes small, while
# "hand", English everyday but a German noun, keeps its capital).
_ENGLISH_NEVER_NOUNS = frozenset((
    "the", "and", "but", "or", "then", "because", "so", "it", "we", "they", "he", "she", "you",
    "this", "that", "there", "which", "who", "what", "where", "how", "why", "if", "when", "while",
    "also", "just", "my", "our", "your", "their", "his", "her", "its", "maybe", "now", "still",
    "too", "very", "really",
))


def _read(path: Path, language: str) -> frozenset:
    try:
        return frozenset(gzip.decompress(path.read_bytes()).decode("utf-8").split())
    except (OSError, EOFError, zlib.error, UnicodeDecodeError) as exc:
        logger.warning(f"Couldn't read the {language} word list ({exc}); capitals stay")
        return frozenset()


@functools.cache
def _lowercase_words() -> frozenset:
    return _read(_LIST, "English")


@functools.cache
def _german_lowercase_words() -> frozenset:
    return _read(_GERMAN_LIST, "German")


def is_everyday(word: str) -> bool:
    """Whether *word* is a common English word written in lowercase, or a
    number: what a speech engine seldom gets wrong, unlike a name or a term
    (correction_watch)."""
    word = word.lower()
    return word.isdigit() or word in _lowercase_words()


def lowercased(word: str, your_words=(), english: bool = True, text: str = "",
               nouns: bool = False, before: str = "", after: str = "") -> str:
    """*word* without its first capital when that capital can only be a
    sentence start's ("Bring" is "bring", "Don’t" is "don’t", "Well-known" is
    "well-known"); else as it is: "I" and "I'm", "NASA", the start of one of
    *your_words* (Your Words) spelled with capitals ("Willow", "Check-in",
    "New York" when *text*, the words from *word* on, says "New York ...")
    and, with *english*, any word the list doesn't hold, so a name.
    Without *english* (a dictation that may be in another language, where
    the list can't tell) every other word loses its capital. With *nouns*
    (one that may be German, whose nouns have capitals) only a word that is
    seldom or never a noun loses it: German's ("gut", not "Morgen"; *before*
    and *after*, the text on either side of the dictation, can say it's a
    noun or a name all the same, _small_in_german), and English's too with
    *english*."""
    if not word[:1].isupper() or word[1:] != word[1:].lower():
        return word
    key = word.lower().replace(_CURLY_APOSTROPHE, "'")
    context = _NAME_ENDS.split(text or word, 1)[0]
    if key == "i" or key.startswith("i'") or starts_with_word(context, your_words):
        return word
    if nouns:
        small = _small_in_german(key, before, text or word, after) \
            or english and key in _ENGLISH_NEVER_NOUNS
        return word[0].lower() + word[1:] if small else word
    if english and key not in _lowercase_words() \
            and key.split("-", 1)[0] not in _lowercase_words():
        return word
    return word[0].lower() + word[1:]


def _small_in_german(key: str, before: str, text: str, after: str) -> bool:
    """Whether German writes *key* (a word in small letters, *text* the words
    from it on, *after* the field's after them) small after *before*: never a noun, or seldom one and not
    made one here, by an article with no noun after it ("der Nächste bitte",
    but "die nächste Woche") or a title before a name ("Herr Lange")."""
    if key in _GERMAN_NEVER_NOUNS:
        return True
    if key not in _german_lowercase_words():
        return False
    m = _LAST_WORD.search(before)
    previous = m[1].lower() if m else ""
    if previous in _GERMAN_TITLES:
        return False
    if previous in _GERMAN_ARTICLES and key not in _SMALL_AFTER_ARTICLES:
        following = re.findall(WORD, text)[1:2] or re.findall(WORD, after)[:1]
        return bool(following) and following[0][:1].isupper()
    return True


def first_lowercased(text: str, uncapitalise, before: str = "", after: str = "") -> str:
    """*text* with its first word given to *uncapitalise* (lowercased, set up
    by the caller), carrying on a sentence between *before* and *after*
    where they're known; as it is without a rule."""
    if not uncapitalise:
        return text
    m = _FIRST_WORD.match(text)
    return uncapitalise(m[0], text=text, before=before, after=after) + text[m.end():] \
        if m else text
