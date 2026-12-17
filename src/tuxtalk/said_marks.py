"""
Marks and line breaks said in a command language that normalize reads as
English (Spanish, French): each language's module lists its phrases in a
MarkWords, and these turn them into the English command words, so the
English rules do the rest (the engine's pause marks, spacing, quotes).
First the cases where the word is just a word ("una coma", "un point de
vue") are held as said, and the spoken addresses joined.
"""
import re
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class MarkWords:
    """One language's phrases. *literal* finds what "literal" or the
    language's "the word" types as words: its group 1 is what stays of the
    command ("la palabra"), group 2 the words. Each of *hold* finds a word
    that is only a word, the same two groups. *quotes* and *to_english* are
    (pattern, English words) pairs, longest first; *join_addresses* writes
    the spoken addresses ("juan arroba gmail punto com")."""
    literal: re.Pattern
    hold: tuple
    quotes: tuple
    to_english: tuple
    join_addresses: Callable[[str], str]

    def held_and_quoted(self, text: str) -> str:
        """*text* with what "literal" or "the word" types held as said, its
        addresses joined, and its quotation marks said as English says them,
        so normalize keeps a quotation's words as it does English's."""
        text = self.literal.sub(_hold, self.join_addresses(text))
        for pattern, english in self.quotes:
            text = pattern.sub(english, text)
        return text

    def english(self, text: str) -> str:
        """*text*, outside a quotation, with its marks and breaks said as
        English command words, the ones that are only words held first."""
        for pattern in self.hold:
            text = pattern.sub(_hold, text)
        for pattern, english in self.to_english:
            text = pattern.sub(english, text)
        return text


# A held phrase's apostrophes and hyphens ("point d'interrogation",
# "point-virgule") as letters no dictation has, so the placeholder stays one
# word for every rule that runs before it is given back.
_HELD_MARKS = str.maketrans({"'": "ǀ", "’": "ǁ", "-": "ǂ"})
_GIVEN_BACK = str.maketrans({"ǀ": "'", "ǁ": "’", "ǂ": "-", "_": " "})


def _hold(m: re.Match) -> str:
    """The word or words *m* matched held as said, after what its first group
    kept ("la palabra"; "literal" isn't kept): normalize's
    _restore_protected_words gives back what's between "__LITES_" and "__"
    (give_back)."""
    return (m.group(1) or "") + "__LITES_" + "_".join(m.group(2).split()).translate(
        _HELD_MARKS) + "__"


def give_back(held: str) -> str:
    """The words _hold held, as said."""
    return held.translate(_GIVEN_BACK)


def phrases(pairs) -> tuple:
    """(said, English) pairs as (pattern, English) pairs, each said phrase a
    whole word or words, any case."""
    return tuple((re.compile(rf"\b(?:{said})\b", re.IGNORECASE), english)
                 for said, english in pairs)


# French and Spanish articles, before a "point" or "punto" that isn't a dot.
_ARTICLE = r"(?:le|la|les|un|une|au|du|ce|el|los|las|una|del|al)"


def address_joiner(at: str, dot: str, hyphen: str, endings: str,
                   end_only: str) -> Callable[[str], str]:
    """What writes a language's spoken addresses: "name *at* host *dot*
    ending" is name@host.ending, and "host *dot* ending" host.ending; a
    name may be words joined by *hyphen* ("jean tiret pierre"). Each
    of *endings* must be one the English rules know as one
    (normalize._EMAIL_TLDS_ALL), or the address is taken apart again after.
    *end_only* is an ending that is also an everyday word ("es", "is"):
    without *at*, it ends an address only at the end of what's said. An
    article is no host or name: "le point info du jour" is a French office
    phrase, and "un tiret" in "mettez un tiret pierre arobase ..." a word."""
    address = re.compile(rf"\b(?!{_ARTICLE}\b)(\w[\w.]*(?:\s+(?:{hyphen})\s+\w[\w.]*)*)\s+{at}\s+"
                         rf"(\w+)\s+{dot}\s+"
                         rf"({endings})\b", re.IGNORECASE)
    name_hyphen = re.compile(rf"\s+(?:{hyphen})\s+", re.IGNORECASE)
    domain = re.compile(rf"\b(?!{_ARTICLE}\b)(\w+)\s+{dot}\s+((?!{end_only}\b)(?:{endings})\b|"
                        rf"(?:{end_only})\b(?=[\s.,;:!?]*$))", re.IGNORECASE)

    def join(text: str) -> str:
        return domain.sub(r"\1.\2", address.sub(
            lambda m: f"{name_hyphen.sub('-', m[1])}@{m[2]}.{m[3]}", text))
    return join
