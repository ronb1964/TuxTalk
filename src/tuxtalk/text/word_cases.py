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
many rather than a name made small, but for a verb it leaves off as a name
right after a subject pronoun ("so I Will be" is "so I will be"). Read the
first time it's needed, then kept: about 72,000 words.

The list is English only. Where it can't tell (english=False), a capital
goes unless the word plainly isn't a sentence start: I, an acronym, one of
Your Words. Where nouns have capitals (German), only a word that is seldom
or never a noun loses it: one German writers put small at least nine times
in ten inside a sentence (words/de-lowercase.txt.gz, built by
packaging/build-german-cases.py from the Leipzig Corpora Collection: "gut",
"nächste", about 11,000 words), the un- of one of its -lich words
("unförmlich"), one of a short list of German pronouns, articles,
conjunctions, prepositions, adverbs and verb forms
(_GERMAN_NEVER_NOUNS), or of English ones where the dictation may be
English. So "und Hand" and "der Morgen" keep their capitals, "ganz Gut"
and "und Dann" go small. A word on the German list keeps its capital where
the word before plainly makes it a noun: "alles Gute", "etwas Neues".
Only that one word is looked at, and it says little: "der", "die" and
"das" are as often pronouns before a verb ("dass das funktioniert"), and
"Frau" as often a wife as a title, so "der Nächste", "das Gut" and a
surname that's also a common word ("Herr Lange") go small too: Your Words
keeps such a word. Which rule a word gets is the caller's to say
(pipeline._capitals, and pipeline._fitting_rule by the text around it).
"""
import functools
import gzip
import re
import zlib
from pathlib import Path

from tuxtalk.logger import setup_logger
from tuxtalk.package_files import package_file
from tuxtalk.text.word_spelling import starts_with_word

logger = setup_logger(__name__)

_LIST = Path(package_file("words", "en-lowercase.txt.gz"))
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
# Before a German adjective made a noun, by its ending: "alles Gute",
# "etwas Neues", "nichts Gutes". Not "alles andere", "etwas anderes" nor an
# adverb ending so ("alles lange geplant"), written small all the same.
_NOUN_ENDING_AFTER = {"alles": "e", "etwas": "es", "nichts": "es", "viel": "es", "wenig": "es"}
_SMALL_ALL_THE_SAME = frozenset(("andere", "anderes", "alleine", "gerne", "lange", "leise"))

# English words that are never nouns and aren't German nouns either, for a
# dictation that may be English or German ("and Then" goes small, while
# "hand", English everyday but a German noun, keeps its capital).
_ENGLISH_NEVER_NOUNS = frozenset((
    "the", "and", "but", "or", "then", "because", "so", "it", "we", "they", "he", "she", "you",
    "this", "that", "there", "which", "who", "what", "where", "how", "why", "if", "when", "while",
    "also", "just", "my", "our", "your", "their", "his", "her", "its", "maybe", "now", "still",
    "too", "very", "really",
))

# Common English verbs the list leaves off as first names (Will, Mark) or a
# title (Miss): right after a pronoun that is only ever a subject they are
# nearly always the verb, "so I will be", "we hope". Not after "you" or
# "it", which can come before a name ("Thank you Will", "see you May 5th",
# "I called it Hope"), nor in a question that puts "be" first ("Is he Mark
# Twain?"), nor with a comma between ("I, Will, ...").
_VERBS_ALSO_NAMES = frozenset((
    "will", "may", "hope", "love", "wonder", "tell", "miss", "mark", "drew", "grant",
    "bill", "sue", "chase", "pat", "rob"))
_SUBJECT_AT_END = re.compile(r"\b(?:i|we|they|he|she)\s*$", re.IGNORECASE)
_BE_FIRST = re.compile(r"(?:(?:^|[.!?¿¡,;:\"“(\n—–])\s*(?:(?:so|and|but|or|then)\s+)?"
                       r"|\b(?:why|where|when|how|who|what|which)\s+)"
                       r"(?:am|is|are|was|were)(?:n[’']t)?\s+\w+\s*$", re.IGNORECASE)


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
               nouns: bool = False, before: str = "") -> str:
    """*word* without its first capital when that capital can only be a
    sentence start's ("Bring" is "bring", "Don’t" is "don’t", "Well-known" is
    "well-known"); else as it is: "I" and "I'm", "NASA", the start of one of
    *your_words* (Your Words) spelled with capitals ("Willow", "Check-in",
    "New York" when *text*, the words from *word* on, says "New York ...")
    and, with *english*, a word English doesn't write small there, so a name
    (_small_in_english, by *before*, the text in front of it). Without
    *english* (a dictation that may be in another language, where the list
    can't tell) every other word loses its capital. With *nouns* (one that
    may be German) only a word that is seldom or never a noun loses it:
    German's ("gut", not "Morgen"; _small_in_german), and with *english*
    English's."""
    if not word[:1].isupper() or word[1:] != word[1:].lower():
        return word
    key = word.lower().replace(_CURLY_APOSTROPHE, "'")
    context = _NAME_ENDS.split(text or word, 1)[0]
    if key == "i" or key.startswith("i'") or starts_with_word(context, your_words):
        return word
    if nouns:
        if english and key in _VERBS_ALSO_NAMES:
            # English's first name before German's verb: "Will" is "will" only
            # right after a subject pronoun.
            small = _verb_after_subject(key, before)
        else:
            small = _small_in_german(key, before) or english and key in _ENGLISH_NEVER_NOUNS
        return word[0].lower() + word[1:] if small else word
    if english and not _small_in_english(key, before):
        return word
    return word[0].lower() + word[1:]


def _small_in_english(key: str, before: str) -> bool:
    """Whether English writes *key* small inside a sentence: on the list,
    whole or by its first part ("well-known"), or a verb the list leaves off
    as a name right after a subject pronoun in *before* (_verb_after_subject)."""
    return key in _lowercase_words() or key.split("-", 1)[0] in _lowercase_words() \
        or _verb_after_subject(key, before)


def _verb_after_subject(key: str, before: str) -> bool:
    """Whether *key* is a verb also a name (_VERBS_ALSO_NAMES) and *before*,
    the text in front of it, ends with a subject pronoun: "so I will"."""
    tail = _end_of(before)
    return key in _VERBS_ALSO_NAMES and bool(_SUBJECT_AT_END.search(tail)) \
        and not _BE_FIRST.search(tail)


def _negated_on_list(key: str) -> bool:
    """An un- adjective in -lich too rare for the list whose positive is on
    it ("unförmlich", from "förmlich"). Not any -lich word: the list keeps
    "fröhlich" off for the surname, and towns end in it ("Jülich")."""
    return key.startswith("un") and key.endswith("lich") \
        and key[2:] in _german_lowercase_words()


def _small_in_german(key: str, before: str) -> bool:
    """Whether German writes *key* (a word in small letters) small after
    *before*: never a noun, or seldom one (on the list, or the un- of a
    -lich word on it) and not made a noun by the word before it ("alles
    Gute", "etwas Neues")."""
    if key in _GERMAN_NEVER_NOUNS:
        return True
    if key not in _german_lowercase_words() and not _negated_on_list(key):
        return False
    words = re.findall(WORD, _end_of(before))
    previous = words[-1].lower() if words else ""
    ending = _NOUN_ENDING_AFTER.get(previous)
    return not (ending and key.endswith(ending) and key not in _SMALL_ALL_THE_SAME)


def _end_of(before: str) -> str:
    """The end of *before*, the text in front of a word, as far as the words
    just before it: *before* can be a whole document."""
    return before[-40:]


def first_word(text: str) -> str:
    """The word *text* starts with ("Will" of "Will, go"); "" where none does."""
    m = _FIRST_WORD.match(text)
    return m[0] if m else ""


def first_lowercased(text: str, uncapitalise, before: str = "") -> str:
    """*text* with its first word given to *uncapitalise* (lowercased, set up
    by the caller), carrying on a sentence after *before* where that's known;
    as it is without a rule."""
    word = first_word(text) if uncapitalise else ""
    return uncapitalise(word, text=text, before=before) + text[len(word):] if word else text
