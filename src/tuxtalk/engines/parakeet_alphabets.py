"""Keep Parakeet to the alphabets of the languages the user dictates in.

Parakeet picks the language itself, among its 25, and nothing can tell it
which: a short dictation with no ordinary words around it can come out in
the wrong one. "www.youtube.com" said alone was typed as "Дабдаблюдаблюдот
ютюб дотком." (issue #61): the English words, sounded out in Cyrillic.

Its decoder writes one word piece at a time, so the pieces of an alphabet
none of the user's languages use can be taken out of its choices: it then
writes its best guess among the rest, which for English speech is the
English words. Speech in the user's own alphabet is never touched, since
only pieces it would not have picked are removed.

Three of Parakeet's languages are written in Cyrillic and one in Greek; the
rest in Latin letters, which always stay. When a language outside Parakeet's
25 is among the user's, its alphabet isn't known here and nothing is held.
Those 25 are listed here (PARAKEET_LANGUAGES), for the model choice too.

Speech that really is in a held-back alphabet's language (Russian from
someone set up for English) comes out held as a few stray letters and
digits, "12, 10, 70,." for a 14 s sentence; held_or_own then runs it again
with nothing held and keeps that when it reads as one of those languages.
"""
import re
import unicodedata

import numpy as np

# The 25 languages Parakeet TDT 0.6B v3 knows (ISO 639-1), from NVIDIA's model
# card. It detects which one is spoken by itself and ignores TuxTalk's
# language setting, so for any other language the user needs a Whisper model.
PARAKEET_LANGUAGES = frozenset({
    "bg", "hr", "cs", "da", "nl", "en", "et", "fi", "fr", "de", "el", "hu", "it",
    "lv", "lt", "mt", "pl", "pt", "ro", "sk", "sl", "es", "sv", "ru", "uk",
})

# The alphabets that can be held back, and Parakeet's languages written in them.
ALPHABETS = {"CYRILLIC": frozenset({"bg", "ru", "uk"}), "GREEK": frozenset({"el"})}


# Fewer letters a second than this, written held back (a second of the
# recording left out, for the silence around a word), and the speech may be
# in a held-back alphabet's language: all 356 Russian recordings of Google's
# FLEURS (dev), held to English's alphabets, came out under 4.5 a second,
# while 7 of 670 English ones were under 6, mostly digits and single words.
FEW_LETTERS_PER_S = 6.0

# The commonest words of the languages each held-back alphabet writes
# (Russian, Ukrainian and Bulgarian; Greek): one is in every one of those
# 356 recordings, and none in English sounded out in Cyrillic ("Дабдаблюдот").
# A word of one or two letters counts only among three words or more:
# English "No." can come out as "Но.", while the shortest of those 356 has seven.
_CYRILLIC_WORDS = """
    и в с к у о а я не на что он как это по но они мы из за от так же все она бы вы да
    нет ты был было была были его ее её для то только или когда уже если там тут где кто
    их при до после со чем хотя спасибо привет хорошо пожалуйста здравствуйте сегодня
    можно надо очень есть будет может который которая которое которые которых котором
    і з й що він це та від але ми ви вони вона бо коли вже ще де хто був була було буде
    дякую привіт добре який яка які щоб тому також лише
    е се че са той тя те аз ние вие като ако това този тази има няма беше ще които
    благодаря здравей много още вече къде кой"""
_GREEK_WORDS = """
    και το η ο να του της την τον σε με για που από δεν είναι θα τα οι στο στη στην ένα
    μια αλλά ή ναι όχι ευχαριστώ γεια καλά πολύ αυτό εγώ εσύ εμείς"""
COMMON_WORDS = {"CYRILLIC": frozenset(_CYRILLIC_WORDS.split()),
                "GREEK": frozenset(_GREEK_WORDS.split())}


def held_back(languages) -> frozenset[str]:
    """The alphabets ("CYRILLIC", "GREEK") none of *languages* is written in:
    nothing for no languages, or when one isn't Parakeet's."""
    languages = frozenset(languages or ())
    if not languages or not languages <= PARAKEET_LANGUAGES:
        return frozenset()
    return frozenset(name for name, speakers in ALPHABETS.items()
                     if not languages & speakers)


def alphabet_of(char):
    """The held-back alphabet *char* is a letter of, or None."""
    name = unicodedata.name(char, "")
    return next((alphabet for alphabet in ALPHABETS if name.startswith(alphabet)), None)


def held_or_own(alphabets, held_text, seconds, own_letters) -> tuple[str, bool]:
    """What *seconds* of speech said, from *held_text*, written with
    *alphabets* held back, and when that has no letters or few of them
    (FEW_LETTERS_PER_S) the text *own_letters*() writes with nothing held:
    that one when the held text is empty or it reads as speech in one of
    *alphabets*' languages (_reads_as). Whether it was the second, too.
    Held text with no letters at all ("12.") is run again however short."""
    letters = sum(c.isalpha() for c in held_text)
    if letters and letters >= FEW_LETTERS_PER_S * (seconds - 1):
        return held_text, False
    text = own_letters()
    own = not held_text or any(_reads_as(text, name) for name in alphabets)
    return (text, True) if own else (held_text, False)


def _reads_as(text, alphabet) -> bool:
    """Whether *text* reads as speech in a language *alphabet* writes: most
    of its letters that alphabet's, and one of its COMMON_WORDS among its
    words (a short one only among three words or more)."""
    letters = [c for c in text if c.isalpha()]
    theirs = sum(alphabet_of(c) == alphabet for c in letters)
    if not letters or theirs * 5 < len(letters) * 4:
        return False
    words = re.findall(r"\w+", text.lower())
    return any(len(word) > 2 or len(words) >= 3
               for word in words if word in COMMON_WORDS[alphabet])


def blocked_pieces(vocab, alphabets) -> np.ndarray:
    """The ids of the pieces in *vocab* (id -> piece) holding a letter of one
    of *alphabets*."""
    return np.array(sorted(pid for pid, piece in vocab.items()
                           if any(alphabet_of(c) in alphabets for c in piece)), dtype=np.int64)


class HeldDecoder:
    """onnx-asr's one-step decoder (asr._decode) with *blocked* pieces never
    chosen. Records each piece it held back (held, their ids), for the log
    and as a sign of speech in that alphabet (language_offer)."""

    def __init__(self, decode, blocked):
        self.plain = decode
        self.blocked = blocked
        self._blocked_ids = frozenset(int(pid) for pid in blocked)
        self.held = []

    def __call__(self, *args, **kwargs):
        logits, step, state = self.plain(*args, **kwargs)
        best = int(np.argmax(logits))
        if best in self._blocked_ids:
            self.held.append(best)
        logits = np.array(logits, copy=True)
        logits[self.blocked] = -np.inf
        return logits, step, state
