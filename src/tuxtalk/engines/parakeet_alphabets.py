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
"""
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
