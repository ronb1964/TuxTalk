"""How a time and a letter's number are written once the words are in.

The engines mangle times ("11. 30 p. m.") and write a key or a grid square
one time joined ("F8") and the next apart ("F eight"). normalize_text tidies
both on every dictation, and spoken_numbers the times its digits make.
"""

import re

# Fix the engines' mangled times: "11. 30 p. m." → "11:30 PM", "11 p. m." → "11 PM".
# Minutes are optional, and AM/PM may be written "p. m.", "p. M.", "p.m.", "PM",
# "a. m.", "a.m." or "AM" (any case or spacing). The trailing (?![A-Za-z]) stops
# the AM/PM group from matching the start of ordinary words: "5 among us" and
# "3 amazing" are not times.
# Minutes may also come run together with the hour: Parakeet writes a spoken
# "six forty-one p.m." as "6.41 p.m." one time and "641 p.m." the next. Only an
# hour of 1-12 and minutes of 00-59 count, so "2000 pm" is left alone.
_RE_TIME_FORMAT = re.compile(
    r'\b(1[0-2]|0?[1-9])(?:[.:]\s*([0-5][0-9])|([0-5][0-9]))?'
    r'\s+([Pp]\.?\s*[Mm]\.?|[Aa]\.?\s*[Mm]\.?)(?![A-Za-z])',
    re.IGNORECASE
)

# "F eight" -> "F8", "B five A seven" -> "B5 A7": a capital letter and a
# number name one thing (a key, a grid square, a seat, vitamin B12), so the
# number stays a digit whatever "Write numbers as digits" does with eight on
# its own. Parakeet writes "F8" one time and "F eight" the next. "A" and "I"
# are words too ("A five minute walk"), so they are joined only beside
# another pair ("B five A seven"); after one, Parakeet may write the A as the
# word, after a comma of its own ("B5, a 7"), joined only with English
# commands and where the pair ends the clause: "a" is Spanish, Italian and
# Portuguese for "at" ("la sala B2, a 5 minutos"), and "a 7 seat car" is a
# quantity. A lowercase "f" counts because
# Whisper writes "f eight". A number counting the word after it is a
# quantity, not part of a name: "plan B two weeks later", "team B one hundred
# dollars" and "plan B two more days" stay as said.
_LETTER_NUMBERS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
                   "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
                   "ten": "10", "eleven": "11", "twelve": "12"}
_COUNTED = (r"(?i:seconds?|minutes?|hours?|days?|nights?|weeks?|months?|years?|times|"
            r"hundred|thousand|million|billion|dozen|dollars?|euros?|pounds?|cents?|percent|"
            r"more|fewer|less|extra|additional)")
_NUM = (r"((?i:" + "|".join(_LETTER_NUMBERS) + r")|\d{1,2})\b"
        r"(?!\s+" + _COUNTED + r"\b)")
_RE_LETTER_NUMBER = re.compile(r"(?<![\w'\u2019.-])([B-HJ-Zf])[ -]" + _NUM)
_RE_A_I_AFTER_PAIR = re.compile(r"(\b[B-HJ-Z]\d{1,2})(,?)(\s+)([AIa])[ -]" + _NUM)
# A mark before a digit is part of a number ("a 2.5 litre", "a 1,000"); a
# marker (\xa7) is a spoken line break or key, and a tab a spoken Tab. A
# straight quote closes a clause only after one opened (join_letter_numbers):
# else 7" is inches.
_CLAUSE_END = re.compile(r"\s*(?:[,.;:!?](?!\d)|[)\]\u201d\xa7\t]|$)")
_CLOSING_QUOTE = re.compile(r'[ \t]?"')
_OPENING_QUOTE = re.compile(r'(?<!\d)"')    # after a digit it's inches
_RE_A_I_BEFORE_PAIR = re.compile(r"(?<![\w'\u2019.-])([AI])[ -]" + _NUM + r"(?=\s+[B-HJ-Z]\d)")


def _letter_number(letter: str, number: str) -> str:
    return letter.upper() + _LETTER_NUMBERS.get(number.lower(), number)


def join_letter_numbers(text: str, lang: str) -> str:
    """*text* with each letter and its number joined: "F eight" -> "F8";
    *lang* is the command language."""
    def ends_clause(m) -> bool:
        return bool(_CLAUSE_END.match(m.string, m.end())) or bool(
            _CLOSING_QUOTE.match(m.string, m.end())
            and len(_OPENING_QUOTE.findall(m.string, 0, m.start())) % 2)

    def after_pair(m):
        loose = m.group(2) or m.group(4) == "a"      # Parakeet's "B5, a 7"
        if loose and (lang != "en" or not ends_clause(m)):
            return m.group(0)
        return m.group(1) + m.group(3) + _letter_number(m.group(4), m.group(5))
    text = _RE_LETTER_NUMBER.sub(lambda m: _letter_number(m.group(1), m.group(2)), text)
    text = _RE_A_I_AFTER_PAIR.sub(after_pair, text)
    return _RE_A_I_BEFORE_PAIR.sub(lambda m: _letter_number(m.group(1), m.group(2)), text)


# German "am" is a word ("um 12 am Montag", "um 5 am Bahnhof"): after one of
# German's time words it isn't the English "a.m.".
_GERMAN_BEFORE_HOUR = re.compile(r"\b(?:um|ab|bis|gegen|vor|nach|seit|von)\s+$", re.IGNORECASE)


def _fix_time_ampm(m: re.Match) -> str:
    """Normalize a matched time string to HH:MM AM/PM or HH AM/PM format.

    The trailing period of "a.m." can double as the sentence's full stop, which
    rewriting it to "AM" would drop. It is kept only when the abbreviation ends
    the text. Mid-text it is left out: "9 a.m. We should be early" and "8 a.m.
    Tuesday" look the same (the engines capitalize names as well as sentence
    starts), and a wrong sentence break is worse than a missing full stop.
    """
    hour = m.group(1)
    minute = m.group(2) or m.group(3)  # "6.41" / "641"; None if no minutes
    raw_ampm = m.group(4)
    if raw_ampm == "am" and _GERMAN_BEFORE_HOUR.search(m.string, 0, m.start()):
        return m.group(0)
    ampm = re.sub(r'[\s.]', '', raw_ampm).upper()  # "p. m." / "p. M." → "PM"

    following = m.string[m.end():].strip()
    ends_sentence = raw_ampm.rstrip().endswith(".") and not following
    tail = "." if ends_sentence else ""

    if minute:
        return f"{hour}:{minute} {ampm}{tail}"
    return f"{hour} {ampm}{tail}"


def format_times(text: str) -> str:
    """Tidy every time in *text*: "7:15 p. m." -> "7:15 PM" (see _fix_time_ampm)."""
    return _RE_TIME_FORMAT.sub(_fix_time_ampm, text)
