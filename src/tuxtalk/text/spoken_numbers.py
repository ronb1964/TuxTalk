"""Write numbers as digits: "twenty-five chickens" becomes "25 chickens".

Parakeet writes small numbers, dates and ordinals as words ("three cats",
"october fifteenth"), while Whisper mostly writes digits, so the option
(Preferences → Text → Numbers) runs on the finished text and
works the same with every engine (GitHub Discussion #11).

The conversion itself is text2num's alpha2digit, which knows eight languages
and already leaves "no one", "one of them" and "the second one" alone. Around
it sit a few fixes for what it gets wrong in dictation:
- fractions stay words ("two thirds", not "two 3rds"), and so do number
  words that are everyday words there ("tu sei", "quoi de neuf");
- "a hundred people" stays as said (not "a 100 people");
- digits read out one at a time join up ("08 6 2 0" -> "08620");
- years join up ("19 84" -> "1984", "19 oh 5" -> "1905");
- times get their colon ("at 7 30" and Parakeet's "at 7.30" -> "at 7:30");
- with "Digits from 10 up", a count below 10 the engine wrote as a digit
  becomes a word again ("3 cats" -> "three cats"), as Parakeet Ultra often
  writes them.
The English-only fixes run for English alone; the rest is plain digits.
"""
import re

from tuxtalk.language_codes import locale_language
from tuxtalk.logger import error_without_words, setup_logger
from tuxtalk.text.normalize import LINE_BREAK
from tuxtalk.text.written_numbers import format_times

logger = setup_logger(__name__)

# The languages text2num reads.
SUPPORTED_LANGUAGES = frozenset({"en", "de", "es", "fr", "it", "pt", "nl", "da"})

# A lone number below this stays a word: text2num's own default (3) keeps "one"
# and "two", which are far more often words ("one of them", "two-way") than
# counts; _one_and_two then writes the ones that are labels or counts.
# Spelling out one to nine is the style-guide choice.
_ALL_THRESHOLD = 3
_SMALL_AS_WORDS_THRESHOLD = 10

_NUMBER_WORD = (r"(?:one|two|three|four|five|six|seven|eight|nine|ten|"
                r"eleven|twelve|a|an)")
_FRACTION_WORD = r"(?:third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|quarter)"

# English phrases that must reach the reader as words, hidden from text2num:
# "two thirds", "three quarters", "a third of it", "one fifth".
_RE_FRACTION = re.compile(
    rf"\b(?:{_NUMBER_WORD}[\s-]+)?{_FRACTION_WORD}s\b"          # plural: always a fraction
    rf"|\b(?:a|one)[\s-]+{_FRACTION_WORD}\b(?=\s+of\b)"          # "a third of", "one fifth of"
    rf"|\bone[\s-]+{_FRACTION_WORD}\b",                          # "one third" on its own
    re.IGNORECASE,
)
# What "per cento" counts when it's "for a hundred" ("sei per cento giorni"),
# plural as after a hundred, and maybe after more of it ("cento venti giorni"):
# "Sei per cento ora" is six per cent now.
_IT_COUNTED = (r"(?:(?:(?:vent|trent|quarant|cinquant|sessant|settant|ottant|novant)\w*"
               r"|dieci|undici|dodici|tredici|quattordici|quindici|sedici|dici\w+)\s+)?"
               r"(?:giorni|anni|mesi|settimane|ore|minuti|secondi|notti|volte|euro|dollari"
               r"|persone|metri|chilometri|chili|litri|pagine)")
# Number words that are everyday words too, held where they are those (the
# word itself is group 2): Italian "sei", you are, after a pronoun ("tu sei",
# "ci sei"), and at a sentence's start or after a word that may go with
# either ("Sei sicuro?", "che sei", "non sei") unless a decimal follows
# ("Forse sei virgola cinque", "non sei virgola cinque ma sette") or a per
# cent that counts nothing ("che sei per cento è troppo", but "che sei per
# cento giorni", for a hundred days); French "quoi de neuf", German "gib
# acht", take care.
_RE_EVERYDAY_WORD = {
    "it": re.compile(r"((?:^|[.!?]\s+|\b(?:dove|come|chi|cosa|che|se|quando|perché|già|"
                     r"sempre|mai|davvero|proprio|forse|così|non)\s+)"
                     rf"(?!sei\s+(?:virgola|per\s+cento(?!\s+{_IT_COUNTED}\b))\b)"
                     r"|\b(?:tu|ci|ne|mi|ti|gli)\s+)(sei)\b",
                     re.IGNORECASE),
    "fr": re.compile(r"(\b(?:quoi|rien)\s+de\s+)(neuf)\b", re.IGNORECASE),
    "de": re.compile(r"(\b(?:gib|gebt)\s+)(acht)\b", re.IGNORECASE),
}
# "a hundred people", unless more of the number follows ("a hundred and fifty").
_RE_A_HUNDRED = re.compile(
    r"\ban?\s+(?:hundred|thousand|million|billion)\b"
    r"(?!\s+(?:and\s+)?(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|"
    r"twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|"
    r"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand)\b)",
    re.IGNORECASE,
)

# A decimal said without the number before it, digit by digit ("point two
# six" is .26, "point zero six", which text2num gives as "point 06", .06).
# Two to four digits: one after "point" is a count as often ("at that point
# five people left"), and more is a phone number or a code. _point_digits
# guesses from the words around it, leaning towards leaving "point" a word.
_RE_POINT_DIGITS = re.compile(
    r"(?<![\w.,:])point (\d(?: \d){1,3}|0\d(?: \d){0,2})\b(?![-.,:]?\d|-| \d\b)",
    re.IGNORECASE)
# Words that put a number after them ("fix it for point two six", "rose
# point two five"). After any other word "point" is as often a noun ("at that
# point two six year olds came", "a point two three people made"), so it stays
# a word there: a decimal missed is typed as before, one made wrongly loses it.
_BEFORE_A_DECIMAL = frozenset({
    "for", "to", "by", "at", "of", "from", "than", "about", "around", "roughly", "nearly",
    "almost", "only", "just", "is", "was", "are", "were", "be", "been", "it's",
    "that's", "up", "down", "rose", "fell", "dropped", "grew", "gained", "lost", "increased",
    "decreased", "version", "plus", "minus", "times", "and", "or", "between", "over", "under",
})
# Three or more digits read out one at a time: a zip code, a PIN, a phone
# number. text2num gives "08 6 2 0" for "zero eight six two zero".
_RE_DIGIT_RUN = re.compile(r"(?<![\d.,:])\b(?:0\d|\d)(?: \d\b){2,}(?![.,:]?\d)")
_SMALL_WORDS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
# A digit, or one to nine as a word: text2num leaves those below 10 words
# with "Digits from 10 up", and "one" and "two" always (_one_and_two's).
_DIGIT = r"(?:\d|" + "|".join(_SMALL_WORDS) + ")"
# An hour's minutes as English says them: "30", or "oh 5" or "oh five" for :05.
_MINUTES = r"([0-5]\d|oh " + _DIGIT + ")"
# An hour of 1-12, "one" to "nine" too.
_HOUR = r"(1[0-2]|[1-9]|" + "|".join(_SMALL_WORDS) + ")"
# "at 7 30", "by 11 oh 5", "at one oh five": an hour and its minutes after a time word.
# "to" ends a range ("from nine to one oh five"), so "go to one oh nine", a
# room read out, is written 1:09 too: told apart, the ranges came out half
# converted ("from 9 to 1 oh 5"), the worse of the two.
_RE_TIME_AFTER_WORD = re.compile(
    r"\b(at|by|until|till|from|before|after|around|about|to)\s+" + _HOUR + " "
    + _MINUTES + r"\b", re.IGNORECASE)
# "7 15 pm", "12 oh 5 pm": an hour and minutes right before am/pm.
_RE_TIME_BEFORE_AMPM = re.compile(
    r"\b" + _HOUR + " " + _MINUTES + r"(?=\s*[ap]\.?\s*m\b\.?)", re.IGNORECASE)
# "19 84", "20 25": the two halves of a spoken year, in English, the
# language that says years this way. Only centuries people say (1300s to
# 2000s), so an hour and its minutes ("10 30", "11 45") or a price
# ("12 50") are never years.
_RE_YEAR = re.compile(r"(?<![\d.,:])\b(1[3-9]|20) ([1-9]\d)\b(?![.,:]?\d)")
# "um 11 45", "a las 20 30": an hour (0-23) and its minutes after a time word,
# in German and Spanish, which write them with a colon too.
_RE_TIME_AFTER_WORD_ELSEWHERE = {
    "de": re.compile(r"\b(um|ab|bis|gegen)\s+([01]?\d|2[0-3]) ([0-5]\d)\b", re.IGNORECASE),
    "es": re.compile(r"\b(las|la)\s+([01]?\d|2[0-3]) ([0-5]\d)\b", re.IGNORECASE),
}
# "19 oh 5": nineteen oh five, in the centuries _RE_YEAR takes, so "eleven
# oh five" is never the year 1105.
_RE_YEAR_OH = re.compile(r"\b(1[3-9]|20) oh (" + _DIGIT + r")\b", re.IGNORECASE)

# A lone digit 1-9 before a lowercase word: a count Parakeet Ultra wrote as a
# digit ("3 cats"), which "Digits from 10 up" writes as a word.
_RE_SMALL_DIGIT = re.compile(r"(?<![\w.,:$€£#+\-/])([1-9])(?=\s+([a-z][\w'-]*))")
_RE_RANGE_AFTER = re.compile(r"\s+(?:to|and|or|through|out of|x|by)\s+\d")
_RE_RANGE_BEFORE = re.compile(r"\d\s+(?:to|and|or|through|out of|x|by)$")
# Words that put a number on something rather than count it ("page 3").
_LABELS = frozenset({
    "page", "pages", "chapter", "step", "version", "level", "number", "no", "room", "row",
    "line", "gate", "track", "season", "episode", "part", "volume", "grade", "floor",
    "platform", "channel", "verse", "figure", "table", "option", "round", "day", "week",
    "slide", "section", "item", "zone", "phase", "stage", "seat", "lane", "bus", "route",
})
# Everyday nouns that number something only where the number ends the phrase
# ("test one", "plan two"): mid-sentence the number starts the next part ("just
# in case one of them breaks", "a question one might ask").
_LABELS_AT_THE_END = frozenset({
    "test", "plan", "thing", "team", "player", "act", "scene", "model", "type", "size",
    "class", "group", "unit", "case", "exhibit", "article", "rule", "question", "problem",
    "exercise", "lesson", "task", "camera", "server", "account", "file", "folder", "tab",
    "screen", "monitor", "door", "box", "column", "field", "sheet", "tier", "batch",
    "sprint", "suite", "building", "block", "terminal", "studio", "court", "ward",
})
# Of _LABELS, the ones that also count time or places, which a number after
# them mid-sentence usually begins something new ("every day one of them is
# late", "in the room two people were talking").
_COUNTING_LABELS = frozenset({"day", "week", "room", "line", "row", "round", "seat"})
# Units and clock words a digit stays in front of ("3 pm", "2 kg").
_UNITS = frozenset({
    "am", "pm", "kg", "km", "cm", "mm", "m", "g", "mg", "lb", "lbs", "oz", "ft", "mph",
    "kph", "gb", "mb", "kb", "tb", "ms", "hz", "khz", "ghz", "v", "w", "x", "k", "percent",
})

# "at 7.30": Parakeet writes a spoken "seven thirty" with a dot. Only on the
# quarter hour after a time word, and not when it's an amount: before what
# it counts ("at 1.30 a share", "at 9.45 seconds") or after what has a price
# or a level ("priced at 4.15", "went up by 1.30"), or after "by" or "around"
# in a sentence about sums or money ("multiply it by 1.15", "the euro is
# around 1.15": Whisper writes a spoken "one point one five" so). A spoken
# "ten" is "10", never "10.00".
_RE_DOTTED_TIME = re.compile(
    r"\b(?:(\w+)\s+)?(at|by|until|till|before|after|around)\s+(0?[1-9]|1[0-2])\.(15|30|45)"
    r"(?![.,]?\d)(?!\s*(?:%|(?:percent|per|times|dollars?|euros?|pounds?|cents?|bucks|"
    r"points?|seconds?|minutes?|kilos?|miles?|meters?|metres?|inch(?:es)?|feet|foot|"
    r"degrees?|each(?!\s+\w)|(?:a|an|each)\s+(?:share|piece|unit|item|pound|kilo|"
    r"gallon|litre|liter|ticket|head|person|box|pack)s?|usd|eur|gbp|cad|aud|chf|jpy|"
    + "|".join(sorted(_UNITS - {"am", "pm"})) + r")\b))", re.IGNORECASE)
# Before at: what has a price. Before by: what goes up or down by an amount.
_AMOUNT_BEFORE = {
    "at": frozenset({"priced", "price", "cost", "costs", "closed", "opened", "opens", "trading",
                     "trades", "traded", "sold", "sells", "selling", "bought", "odds", "valued",
                     "value", "rated", "paid"}),
    "by": frozenset({"up", "down", "rose", "fell", "dropped", "increased", "decreased",
                     "grew", "raised", "cut"}),
}


# Earlier in the sentence, what makes "by 1.15" or "around 1.15" a number.
_RE_SUMS_OR_MONEY = re.compile(
    r"\b(?:multipl\w*|divid\w*|scal\w*|times|factor|ratio|rate|exchange|euros?|"
    r"dollars?|pounds?|yen|francs?|prices?|stocks?|shares?|index)\b", re.IGNORECASE)


def _dotted_time(m: re.Match) -> str:
    """The time *m* (_RE_DOTTED_TIME) with a colon, or as written when the
    word before says it's an amount, or for "by" and "around", the sentence
    is about sums or money. Whatever space was there stays (a Tab said
    before the time is a Tab)."""
    word = m[2].lower()
    if (m[1] or "").lower() in _AMOUNT_BEFORE.get(word, ()):
        return m[0]
    sentence = re.split(r"[.!?]\s", m.string[:m.start()])[-1]
    if word in ("by", "around") and _RE_SUMS_OR_MONEY.search(sentence + " " + (m[1] or "")):
        return m[0]
    dot = m.start(4) - 1 - m.start()
    return m[0][:dot] + ":" + m[0][dot + 1:]


def _as_digits(number: str) -> str:
    """*number* in digits: "5" stays "5", a word from "one" to "nine" is its digit."""
    return number if number.isdigit() else str(_SMALL_WORDS.index(number.lower()) + 1)


def _two_digits(minutes: str) -> str:
    """_MINUTES as a clock writes them: "oh 5" and "oh five" are "05"."""
    return "0" + _as_digits(minutes.split()[-1]) if minutes.lower().startswith("oh") \
        else minutes


def _point_digits(m: re.Match) -> str:
    """A _RE_POINT_DIGITS match as a decimal (".26"), else as it was. Only
    after a word that puts a number after it, or at a phrase's start, and
    only where the number ends the phrase or "percent" follows: "point" said
    before a count is a noun or a verb ("we got to point two three people",
    "point two six year olds to the exit"), and a decimal missed is typed as
    it always was, where one made wrongly would lose the word."""
    before = re.search(r"([\w'\u2019]+)[ \t]*\Z", m.string[:m.start()])
    if before and before.group(1).lower().replace("\u2019", "'") not in _BEFORE_A_DECIMAL:
        return m.group()
    after = m.string[m.end():]
    if not re.match(r"\s*(?:$|[.,;:!?)\]\u201d\"]|%|percent\b)", after, re.IGNORECASE):
        return m.group()
    return "." + m.group(1).replace(" ", "")


def _small_digits_as_words(text: str) -> str:
    """The counts below 10 that the engine wrote as digits, as words. A digit
    after a name or a label ("Python 3", "page 3"), before a unit ("3 GB",
    "3 pm") or in a range ("2 to 4") stays a digit."""
    def word(m: re.Match) -> str:
        """One to nine back as a word ("3 cats" -> "three cats"), capitalized
        at a sentence's start, but kept a digit with a unit, in a range, or
        after a name or a label ("Python 3", "page 4")."""
        digit, after = m.group(1), m.group(2)
        before = text[:m.start()].rstrip()
        prev = re.search(r"([\w'-]+)\W*$", before)
        if after.lower() in _UNITS:
            return digit
        if _RE_RANGE_AFTER.match(text, m.end()) or _RE_RANGE_BEFORE.search(before):
            return digit                                    # "2 to 4", "3 out of 10"
        sentence_start = _starts_sentence(text, m.start())
        if prev and not sentence_start:
            before_word = prev.group(1)
            # A name: any capital in it ("Python 3", "iPhone 5"), not "I".
            if before_word.lower() in _LABELS or (before_word != "I"
                                                  and not before_word.islower()):
                return digit
        spelled = _SMALL_WORDS[int(digit) - 1]
        return spelled.capitalize() if sentence_start else spelled
    return _RE_SMALL_DIGIT.sub(word, text)


# --- "one" and "two" with digits on, by the shape of the phrase ---
# A word, the space-free runs between words (with any mark, a phrase
# boundary), and what text2num left of "one" and "two".
_RE_WORD = re.compile(r"[^\W_][\w'’-]*")
_ONE_TWO = ("one", "two")
# Before "one" or "two", these make it a pronoun ("the right one", "this
# one", "which one", "my two cents"), two words back too ("the blue one").
_POINTERS = frozenset({
    "the", "a", "an", "this", "that", "these", "those", "which", "each", "every", "no",
    "any", "some", "another", "other", "either", "neither", "my", "your", "his", "her",
    "its", "our", "their", "both", "all", "only", "same", "last", "first", "next", "top", "not",
    "right", "wrong", "good", "nice", "great", "big", "little", "new", "old", "best",
    "better", "worst", "favorite", "favourite", "lucky", "special",
})
# Words that aren't a label before a number at a phrase's end ("I want one",
# "call me at one", "table for two"), nor a counted thing after one ("one is
# enough", "two are coming").
_FUNCTION_WORDS = frozenset({
    "i", "me", "you", "he", "him", "she", "it", "we", "us", "they", "them", "who",
    "is", "are", "was", "were", "be", "been", "am", "do", "does", "did", "have", "has",
    "had", "will", "would", "can", "could", "should", "may", "might", "must", "shall",
    "want", "need", "take", "took", "get", "got", "give", "gave", "buy", "bought", "make",
    "made", "pick", "choose", "see", "saw", "find", "found", "use", "add", "try", "call",
    "keep", "show", "send", "bring", "say", "said", "like", "love", "ask", "hold", "wait",
    "pay", "cost", "costs", "sell", "order", "go", "goes", "went", "come", "came", "count",
    "of", "for", "to", "in", "on", "at", "by", "with", "from", "about", "into", "than",
    "as", "and", "or", "but", "so", "if", "then", "between", "after", "before", "around",
    "under", "over", "until", "since", "per", "via", "only", "just", "also", "too",
    "again", "more", "less", "here", "there", "now", "even", "still", "maybe", "exactly",
    "almost", "least", "most", "very", "really", "each", "not", "today", "tomorrow",
    "yesterday", "tonight", "up", "down", "out", "off", "away", "back", "later", "soon",
    "please", "either", "ever", "yet", "already", "left", "free", "never", "always",
    "usually", "often", "against", "versus", "vs", "all", "sharp", "nil", "apiece", "win",
    "lose", "without", "ish",
})
# Past forms after "one" that make it a person ("if one knew", "one thought so").
_PAST_VERBS = frozenset({
    "knew", "thought", "felt", "took", "made", "got", "went", "saw", "found", "kept", "meant",
    "said", "told", "came", "gave", "left", "ran", "won", "lost", "bought", "brought",
})
# After "one", phrases where it isn't a count ("one of", "one day", "one
# more thing", "one small step"); after "two", the same few ("two of", "my
# two cents").
_IDIOMS_AFTER = {
    "one": frozenset({
        "of", "another", "by", "at", "way", "or", "and", "too", "day", "time", "thing",
        "more", "last", "point", "hand", "side", "sec", "second", "minute", "moment",
        "bit", "kind", "sort", "each", "either", "other", "half", "small", "big",
        "little", "single", "whole", "such", "short", "after", "piece", "condition"}),
    "two": frozenset({"of", "or", "and", "cents", "each", "by", "at", "way"}),
}


def _neighbours(text: str, words: list, i: int):
    """(the two words before words[i], the two after), each lower case and
    None past a phrase boundary: anything but spaces between two words."""
    def joined(a, b):
        return not text[words[a].end():words[b].start()].strip(" \t")
    before = [None, None]
    if i >= 1 and joined(i - 1, i):
        before[1] = words[i - 1].group().lower()
        if i >= 2 and joined(i - 2, i - 1):
            before[0] = words[i - 2].group().lower()
    after = [None, None]
    if i + 1 < len(words) and joined(i, i + 1):
        after[0] = words[i + 1].group().lower()
        if i + 2 < len(words) and joined(i + 1, i + 2):
            after[1] = words[i + 2].group().lower()
    return before, after


# After a number, words that leave it the end of its phrase: "test one and
# two", "go to room two now", "the version two we installed".
_PHRASE_GOES_ON = frozenset({
    "and", "or", "but", "then", "now", "today", "tomorrow", "tonight", "yesterday",
    "later", "again", "please", "too", "instead", "i", "we", "you", "he", "she", "they",
})


def _after_a_label(word: str, prev: str, prev2: str, ends: bool) -> bool:
    """Whether *prev* numbers this "one" or "two" ("page two of it", "test
    one" where the phrase *ends*). Not after a determiner ("the room two
    people were in"); "no one" is nobody, and "my number one" the one liked
    best."""
    if prev2 in _POINTERS and not (ends and prev in _LABELS):
        return False
    if prev in _LABELS_AT_THE_END or prev in _COUNTING_LABELS:
        # "the round one" is the one that's round.
        return ends and not (prev in _COUNTING_LABELS and prev2 in _POINTERS)
    if prev not in _LABELS or prev == "no":
        return False
    return not (prev == "number" and word == "one" and prev2 in _POINTERS)


def _looks_past(word: str) -> bool:
    """Whether *word* reads as a verb's past ("wanted", "learned"), not a
    short word or one in -eed ("red", "bed", "speed")."""
    return word.endswith("ed") and len(word) >= 5 and not word.endswith("eed")


def _counts(word: str, nxt: str) -> bool:
    """Whether this "one" or "two" counts *nxt*, the word after it ("two
    cats"), rather than starting an idiom ("one of", "one day") or standing
    before a verb or small word ("one is", "two came"). One of something is
    never plural, so "one" before a word in -s is a person or thing doing
    it ("if one breaks", "one says yes"), and so it is before a past form
    ("one knew", "what one wanted")."""
    if word == "one" and (nxt in _PAST_VERBS or _looks_past(nxt)
                          or (nxt.endswith("s") and not nxt.endswith(("ss", "us", "is")))):
        return False
    return (nxt not in _IDIOMS_AFTER[word] and nxt not in _FUNCTION_WORDS
            and nxt[:1].isalpha())


def _as_digit(word: str, before: list, after: list, name: bool) -> bool:
    """Whether this "one" or "two" is a label or a count, by the words
    around it: after a label word ("test one", "part two of it") or a name
    at a phrase's end ("Python two"), or a count before what it counts
    ("two cats", "my two cats"). A pronoun ("the right one", "which one",
    "the one thing"), an idiom ("one of them", "one or two") and a number
    after a verb ("I want one", "we sold two") stay words."""
    prev2, prev = before
    nxt, nxt2 = after
    if prev in ("or", "and", "to") and prev2 in _ONE_TWO:
        return False                                    # "one or two people"
    ends = nxt is None or nxt in _PHRASE_GOES_ON
    if _after_a_label(word, prev, prev2, ends):
        return True
    if nxt in ("or", "and", "to") and nxt2 is not None and nxt2[:1].isdigit():
        return True                                     # "two or 3" -> "2 or 3"
    if ends:
        return name and prev not in _POINTERS          # "I still use Python two"
    if prev in _POINTERS or prev2 in _POINTERS:
        return word == "two" and _counts(word, nxt)     # "my 2 cats", "the one thing"
    return _counts(word, nxt)


def _starts_sentence(text: str, pos: int) -> bool:
    """Whether the word at *pos* is the first of its sentence or line."""
    before = text[:pos].rstrip(" \t")
    return not before or before.endswith((".", "!", "?", "\n", LINE_BREAK))


def _one_and_two(text: str) -> str:
    """The "one" and "two" text2num left as words, as digits where they are
    labels or counts ("number 1", "test 2", "2 cats"), words where they are
    pronouns or idioms ("this one", "one of them", "no one")."""
    words = list(_RE_WORD.finditer(text))
    out, pos, digits = [], 0, set()
    for i, m in enumerate(words):
        word = m.group().lower()
        if word not in _ONE_TWO:
            continue
        before, after = _neighbours(text, words, i)
        # A capital is a name's ("Python two"), but not a sentence's first
        # word's ("Pick one.").
        name = bool(before[1]) and words[i - 1].group()[:1].isupper() and not (
            _starts_sentence(text, words[i - 1].start()))
        # "page one of two": the second number goes with the first.
        of_a_digit = before[1] == "of" and i - 2 in digits
        if of_a_digit or _as_digit(word, before, after, name):
            out += [text[pos:m.start()], "1" if word == "one" else "2"]
            pos = m.end()
            digits.add(i)
    return "".join(out) + text[pos:]


# A decimal text2num left split: the engine wrote part of it in digits
# ("trois virgule 25"), or a whole number below 10 stayed a word ("Tre
# virgola 25", small numbers as words). The spoken marks (french_marks,
# spanish_marks, italian_marks, portuguese_marks) kept the word only where
# it is one.
_RE_DECIMAL_WORD = {lang: re.compile(rf"\b(\w+) {word} (\d+)\b", re.IGNORECASE)
                    for lang, word in (("fr", "virgule"), ("es", "coma"),
                                       ("it", "virgola"), ("pt", "vírgula"))}
# "Per cent" said after a number ("cinq pour cent", "(5 por ciento"): its
# "cent" is hidden from text2num, which reads it as a hundred and joins it to
# a number after it ("cinque per cento e due" was "5 per 102 e due", and
# "per cento una volta" "per 101 volta"). After a word it is a hundred
# ("pour cent euros", "PS5 per cento venti euro"), and so it is right before
# a currency, or where a sale was said, a price (_kept_as_said).
_RE_SAID_PER_CENT = {lang: re.compile(rf"(\S+)( +{per} +)({cent})\b", re.IGNORECASE)
                     for lang, per, cent in (("fr", "pour", "cent"), ("es", "por", "ciento"),
                                             ("it", "per", "cento"), ("pt", "por", "cento"))}
# After "cent": any more of a number (group 1), and a currency, a country's
# own or not: "PlayStation 5 per cento venti euro", "iPhone 12 pour cent
# vingt pesos".
_RE_THEN_A_PRICE = re.compile(
    r"((?: +\S+){0,4}?) +(?:euros?|dollars?|d[óo]lar(?:es)?|dollari|pesos?|francs?|francos?|"
    r"franchi|yens?|yenes|ienes|reais|reales|real|livres?|libras?|sterline)\b", re.IGNORECASE)
_AND = {"fr": "et", "es": "y", "it": "e", "pt": "e"}
# Words for selling or buying and for a fee: "Je vends mon Pixel 7 pour cent
# vingt euros" is 120 euros, "Je prélève neuf pour cent deux euros" nine per
# cent and two euros. Not "price" or "pay", which a fee is said with too ("la
# commission sur le prix", "Pago il cinque per cento"); the verbs by their
# forms, as "vendredi", "comprendre" and "compreso" begin the same.
_SALE_AND_FEE = {
    "fr": (r"vend(?:s|ue?s?|ons|ez|ent|ais|ait|ions|iez|aient|ant|eu(?:rs?|ses?)"
           r"|r(?:e|ai[st]?|aient|as?|ons|ez|ont|ions|iez))?|ventes?|achats?|ach[eè]t\w*",
           r"pr[eé]l[eè]v\w*|commissions?|frais|r[eé]ductions?|remises?|tax\w*|tva|marges?"),
    "es": (r"vend\w*|ventas?|compr(?:[oaeéó][sn]?|ad[oa]s?|ar|aban?|aste|amos|aron|ando)",
           r"cobr\w*|comisi[oó]n\w*|tarifas?|descuentos?|impuestos?|iva|recargos?|reten\w*"
           r"|gastos?"),
    "it": (r"vend\w*|compr(?:[oaiò]|at[oaie]|are|avo|ava|ai|iamo|ando|ano|er\w*)|acquist\w*",
           r"tratten\w*|tratteng\w*|commission\w*|tariff\w*|scont\w*|tass\w*|iva|spes[ae]"),
    "pt": (r"vend\w*|compr(?:[oa][sm]?|e[sm]?|ei|ou|ad[oa]s?|ar|avam?|amos|aram|ando)",
           r"cobr\w*|comiss\w*|taxas?|descontos?|impostos?|tarifas?|despesas?"),
}
_RE_SOLD_OR_CHARGED = {lang: re.compile(rf"\b(?:(?P<sale>{sale})|(?P<fee>{fee}))\b",
                                        re.IGNORECASE)
                       for lang, (sale, fee) in _SALE_AND_FEE.items()}
# What makes the amount a fee's, right after it: the fee named ("deux euros
# de frais", "due euro di commissione"), the least it comes to ("deux euros
# minimum", "dos euros como mínimo"), more on top ("deux euros de plus") or
# each sale or order ("dos euros por operación").
_EACH = {"fr": r"par +(?:transaction|op[eé]ration|vente|commande|article)s?",
         "es": r"por +(?:operaci[oó]n|transacci[oó]n|venta|pedido|art[ií]culo)",
         "it": r"(?:a|per|ogni|ad) +(?:transazione|operazione|vendita|ordine|articolo)",
         "pt": r"por +(?:transa[cç][aã]o|opera[cç][aã]o|venda|pedido|artigo)"}
_MORE = {"fr": r"(?:de|en) +plus", "es": r"(?:adicionales|m[aá]s|extra)",
         "it": r"(?:in|di) +pi[uù]", "pt": r"(?:a +mais|adicionais|extra)"}
_RE_FEE_AFTER = {lang: re.compile(rf" +(?:(?:de|di|d['’]) *(?:{fee})\b|(?:\w+ +)?m[ií]nim"
                                  rf"|(?:{_EACH[lang]}|{_MORE[lang]})\b)", re.IGNORECASE)
                 for lang, (_sale, fee) in _SALE_AND_FEE.items()}
# Paying, which a fee is said with as often as a price: with a sale named,
# the amount may be either ("Sur chaque article que j'achète je paie cinq
# pour cent deux euros"). By its forms, as "página" begins as "pago".
_RE_PAID = {"fr": re.compile(r"\b(?:pai(?:e[sn]?t?|ent)|pay(?:e[rsz]?|ons|ent|é[es]?|ai[st]?))\b",
                             re.IGNORECASE),
            **{lang: re.compile(rf"\bpag(?:{forms})\b", re.IGNORECASE) for lang, forms in (
                ("es", r"o|a[sn]?|amos|ar|u[eé]\w*|ad[oa]s?|ab\w+|ando|ó|aron"),
                ("it", r"o|hi|a|hiamo|ate|ano|are|at[oaie]|av\w+|ando|her\w+"),
                ("pt", r"o|a[sm]?|amos|ar|ue\w*|ou|aram|ad[oa]s?|av\w+|ando"))}}
# A fee said to be none, the word right before it, or a word for none: "Sans
# frais, je vends ...", "Sin ninguna comisión, ...", not the invoice of "sans
# facture, commission de ...".
_RE_WITHOUT = re.compile(r"\b(?:sans|sin|senza|sem)(?: +(?:aucune?s?|ning[uú]n[ao]?s?|alcun[aoe]?"
                         r"|nessun[ao]?|nenhum[a]?s?))? +$", re.IGNORECASE)
_RE_NUMBER_WRITTEN = re.compile(r"[+−-]?\d+(?:[.,]\d+)?")
_OPENING_MARKS = "([{«\"“‘'¿¡"


def _held_as_words(text: str, lang: str, hide, number) -> str:
    """*text* with what text2num must read as words hidden by *hide*: in
    English fractions and "a hundred", elsewhere everyday words
    (_RE_EVERYDAY_WORD), then a said "per cent" after what *number* reads
    as one, a verb hidden first being none ("Tu sei per cento giorni"),
    and the amount after it where it may be a price (_kept_as_said)."""
    if lang == "en":
        text = _RE_FRACTION.sub(lambda m: hide(m.group()), text)
        text = _RE_A_HUNDRED.sub(lambda m: hide(m.group()), text)
    if lang in _RE_EVERYDAY_WORD:
        text = _RE_EVERYDAY_WORD[lang].sub(lambda m: m.group(1) + hide(m.group(2)), text)
    if lang not in _RE_SAID_PER_CENT:
        return text
    pieces, at = [], 0
    for said in _RE_SAID_PER_CENT[lang].finditer(text):
        end = None if said.start() < at else _kept_as_said(said, number, lang)
        if end is not None:
            pieces += [text[at:said.start(3)], hide(text[said.start(3):end])]
            at = end
    return "".join(pieces) + text[at:]


def _kept_as_said(said: re.Match, number, lang: str) -> int | None:
    """Where the words to keep as said from *said*'s "cent" on end
    (_RE_SAID_PER_CENT); None where it is a hundred, read with what follows:
    after a word ("PS5 per cento venti"), right before a currency ("iPhone 12
    pour cent euros"), or before more of a number and one (_price_after)
    where selling or buying was named and no fee (_named: a clue, not
    proof). After a number it is a per cent, kept to "cent" where a fee was
    named and no sale ("Je prélève neuf pour cent deux euros") or an "and"
    follows, which only Portuguese says in a hundred ("cento e vinte"). With
    both named, or neither, the amount stays as said too ("J'ai eu mon
    iPhone 12 pour cent vingt euros"): not a sum nobody said, nor split."""
    before = said.group(1).lstrip(_OPENING_MARKS)
    if not (_RE_NUMBER_WRITTEN.fullmatch(before) or number(before)):
        return None
    price = _price_after(said, number, lang)
    if price is None:
        return said.end(3)
    words = price.group(1).split()
    if not words:
        return None
    if lang != "pt" and words[0].casefold() == _AND[lang]:
        return said.end(3)
    sold, charged = _named(said, price, lang)
    if sold != charged:
        return None if sold else said.end(3)
    return price.end(1)


def _price_after(said: re.Match, number, lang: str) -> re.Match | None:
    """_RE_THEN_A_PRICE's match after *said*'s "cent" where only a number
    ("vingt", "e vinte") and a currency follow it; None elsewhere."""
    price = _RE_THEN_A_PRICE.match(said.string, said.end(3))
    if price is None or not all(word.casefold() == _AND[lang]
                                or _RE_NUMBER_WRITTEN.fullmatch(word) or number(word)
                                for word in price.group(1).split()):
        return None
    return price


def _named(said: re.Match, price: re.Match, lang: str) -> tuple[bool, bool]:
    """(selling or buying, a fee): which *said*'s sentence names before it
    (_RE_SOLD_OR_CHARGED), a fee said to be none ("Sans frais") not one, or
    as a fee right after its *price* ("deux euros de frais", _RE_FEE_AFTER).
    Paying with a sale named may be a fee's (_RE_PAID)."""
    sentence = re.split(r"[.!?]", said.string[:said.start()])[-1]
    named = {m.lastgroup for m in _RE_SOLD_OR_CHARGED[lang].finditer(sentence)
             if m.lastgroup == "sale" or not _RE_WITHOUT.search(sentence, 0, m.start())}
    if (_RE_FEE_AFTER[lang].match(said.string, price.end())
            or "sale" in named and _RE_PAID[lang].search(sentence)):
        named.add("fee")
    return "sale" in named, "fee" in named


def to_digits(text: str, language: str, small_as_words: bool = False) -> str:
    """*text* with its spoken numbers written as digits.

    *language* is the dictation language ("en", "de_CH", ...); for one
    text2num doesn't read, the text comes back unchanged. With
    *small_as_words*, a lone number below 10 stays a word ("three cats",
    "25 chickens"); digits read out one at a time are joined either way.
    """
    lang = locale_language(language)
    if not text or lang not in SUPPORTED_LANGUAGES:
        return text
    try:
        from text_to_num import alpha2digit
    except ImportError:
        logger.warning("Numbers as digits is on, but text2num isn't installed")
        return text

    english = lang == "en"
    # Hide the phrases that must stay words behind private-use characters,
    # which text2num reads as ordinary non-number words.
    hidden: list[str] = []

    def hide(words: str) -> str:
        hidden.append(words)
        return chr(0xE000 + len(hidden) - 1)

    def number(word: str) -> str | None:
        """*word* as digits when it's a number, said or written; else None."""
        digits = alpha2digit(word, lang, threshold=0)
        return digits if digits.isdigit() else None

    threshold = _SMALL_AS_WORDS_THRESHOLD if small_as_words else _ALL_THRESHOLD
    try:
        text = _held_as_words(text, lang, hide, number)
        text = alpha2digit(text, lang, threshold=threshold)
        if lang in _RE_DECIMAL_WORD:
            text = _RE_DECIMAL_WORD[lang].sub(
                lambda m: f"{whole},{m.group(2)}" if (whole := number(m.group(1))) else m.group(),
                text)
    except Exception as e:  # a parser surprise must never cost the dictation
        # The error can quote a dictated word: its type and where it was raised only.
        logger.warning(f"Couldn't convert numbers to digits: {error_without_words(e)}")

    if english:
        text = _RE_DOTTED_TIME.sub(_dotted_time, text)
        text = _RE_TIME_AFTER_WORD.sub(
            lambda m: f"{m.group(1)} {_as_digits(m.group(2))}:{_two_digits(m.group(3))}",
            text)
        text = _RE_TIME_BEFORE_AMPM.sub(
            lambda m: f"{_as_digits(m.group(1))}:{_two_digits(m.group(2))}", text)
        text = format_times(text)
        text = _RE_YEAR_OH.sub(lambda m: f"{m.group(1)}0{_as_digits(m.group(2))}", text)
        text = _RE_YEAR.sub(lambda m: m.group(1) + m.group(2), text)
        text = _RE_POINT_DIGITS.sub(_point_digits, text)
    elif lang in _RE_TIME_AFTER_WORD_ELSEWHERE:
        text = _RE_TIME_AFTER_WORD_ELSEWHERE[lang].sub(
            lambda m: f"{m.group(1)} {m.group(2)}:{m.group(3)}", text)
    text = _RE_DIGIT_RUN.sub(lambda m: m.group().replace(" ", ""), text)
    if english and small_as_words:
        text = _small_digits_as_words(text)
    elif english:
        text = _one_and_two(text)

    for i, phrase in enumerate(hidden):
        text = text.replace(chr(0xE000 + i), phrase)
    return text


def number_said(words: str, small: dict[str, int], language: str) -> str | None:
    """The one number *words* are ("fünf", "veinticinco", "25") in digits, or
    None; *small* holds the forms of the small ones that to_digits leaves as
    words ("una")."""
    if words in small:
        return str(small[words])
    digits = to_digits(words, language)
    return digits if digits.isascii() and digits.isdigit() else None
