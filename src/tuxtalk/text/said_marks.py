"""
Marks and line breaks said in a command language that normalize reads as
English (Spanish, French, Italian, Portuguese, Bulgarian, Russian): each
language's module lists its phrases in a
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
    _restore_protected_words gives back what's between "__LITSAID_" and "__"
    (give_back)."""
    return (m.group(1) or "") + "__LITSAID_" + "_".join(m.group(2).split()).translate(
        _HELD_MARKS) + "__"


def give_back(held: str) -> str:
    """The words _hold held, as said."""
    return held.translate(_GIVEN_BACK)


def not_after(words: str) -> str:
    """A lookbehind that fails after any of *words* ("un|le|à"), each one
    on its own, as Python's lookbehind takes one length at a time."""
    return "".join(rf"(?<!\b{word} )" for word in words.split("|"))


def after(words: str) -> str:
    """A lookbehind that holds after any of *words* ("un|le"), each one on
    its own, as not_after does."""
    return "(?:" + "|".join(rf"(?<=\b{word} )" for word in words.split("|")) + ")"


def decimal_in_words(comma: str, numbers: str) -> str:
    """A hold for the *comma* of a decimal said in words ("tres coma
    cinco"): a whole number word of *numbers* after it ("dos", not "dosis"),
    and not in a chain ("uno coma dos coma tres"), which is a list."""
    number = rf"(?:{numbers}|\d+)\b"
    return (rf"(?<!\b{comma}\s)(\b(?:{numbers})\s+)({comma})"
            rf"(?=\s+{number}(?!\s+{comma}\s+{number}))")


def not_a_decimal(ones: str, comma: str, numbers: str) -> str:
    """A lookahead that fails at one of *ones* before *comma* and a number
    ("uno virgola due"): a decimal, left to decimal_in_words, though the
    word for one is an article too."""
    return rf"(?!(?:{ones})\s+{comma}\s+(?:{numbers}|\d+)\b)"


def decimal_with_digits(comma: str) -> tuple[str, str]:
    """The (pattern, English) pair for a decimal said with digits: "3 coma 5" is 3,5."""
    return rf"(?<=\d)\s+{comma}\s+(?=\d)", ","


def phrases(pairs) -> tuple:
    """(said, English) pairs as (pattern, English) pairs, each said phrase a
    whole word or words, any case."""
    return tuple((re.compile(rf"\b(?:{said})\b", re.IGNORECASE), english)
                 for said, english in pairs)


# Articles, before a "point", "punto" or "ponto" that isn't a dot ("un
# punto info", "il punto com").
_ARTICLE = r"(?:le|la|les|un|une|au|du|ce|el|los|las|una|del|al|il|lo|o|um|uma|do|da)"


def address_joiner(at: str, dot: str, name_marks: dict[str, str], not_names: str,
                   endings: str, end_only: str = "(?!)") -> Callable[[str], str]:
    """What writes a language's spoken addresses: "name *at* host *dot*
    ending" is name@host.ending, and "host *dot* ending" host.ending; a
    name may be words joined by the spoken *name_marks* (a mark: the
    pattern for its words), "jean tiret pierre" or "jean tiret bas pierre",
    unless the word before the mark is one of *not_names*, which make it a
    word ("un tiret", "sans tiret bas", "littéral tiret bas").
    Each of *endings* must be one the English rules know, written in small
    letters (spoken_addresses._EMAIL_TLDS_ALL), or the address is taken apart again
    after; "punto com'è" is no ending. *end_only* is an ending that is also
    an everyday word ("es", "is"): without *at*, it ends an address only at
    the end of what's said (by default none, "(?!)" never matching). An
    article is no host: "le point info du jour" is a French office phrase."""
    marks = "|".join(name_marks.values())
    joiners = tuple((re.compile(rf"\s+(?:{said})\s+", re.IGNORECASE), mark)
                    for mark, said in name_marks.items())
    ends = r"(?![\w'’])"
    address = re.compile(rf"\b(?!(?:{not_names})\s+(?:{marks})\s)"
                         rf"(?P<name>\w[\w.]*(?:\s+(?:{marks})\s+\w[\w.]*)*)"
                         rf"\s+{at}\s+(?P<host>\w+)\s+{dot}\s+(?P<ending>{endings}){ends}",
                         re.IGNORECASE)
    domain = re.compile(rf"\b(?!{_ARTICLE}\b)(\w+)\s+{dot}\s+((?!{end_only}\b)(?:{endings}){ends}|"
                        rf"(?:{end_only})\b(?=[\s.,;:!?]*$))", re.IGNORECASE)

    def written(m: re.Match) -> str:
        name = m["name"]
        for words, mark in joiners:
            name = words.sub(mark, name)
        return f"{name}@{m['host']}.{m['ending'].lower()}"

    def join(text: str) -> str:
        return domain.sub(lambda m: f"{m[1]}.{m[2].lower()}", address.sub(written, text))
    return join
