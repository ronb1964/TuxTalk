"""
Undo voice-command parsing and character-length calculation.

Pure logic — no keyboard, GTK, or audio dependencies. Importable from tests
without dragging in CUDA/Whisper/etc. The keystroke-sending side
(`send_backspaces`, `send_select_all_delete`) lives in output/keyboard_output.py.
"""

import re
import unicodedata

# "Everything" phrases clear the entire input field (Ctrl+A + Backspace) and
# don't require any tracked dictation. Exact-match strings.
EVERYTHING_PATTERNS = frozenset({
    'undo everything', 'undo all',
    'delete everything', 'delete all',
    'clear everything', 'clear all',
})

# Spoken number words → integers. Used for counted undo like
# "delete last three sentences". "a"/"an" map to 1 because Whisper often
# transcribes "delete a sentence" instead of "delete one sentence".
NUMBER_WORDS = {
    'a': 1, 'an': 1,
    'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
    'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
}

# Counted/uncounted unit-undo regex. Matches:
#   "delete last word"            → ('word', 1)
#   "undo last two sentences"     → ('sentence', 2)
#   "remove last 3 paragraphs"    → ('paragraph', 3)
#   "delete the last five words"  → ('word', 5)
_UNDO_UNIT_RE = re.compile(
    r"^(?:undo|delete|remove)\s+(?:the\s+)?last\s+"
    r"(?:(\d+)\s+|(" + "|".join(re.escape(w) for w in NUMBER_WORDS) + r")\s+)?"
    r"(word|sentence|paragraph)s?$",
    re.IGNORECASE,
)


# German, verb last as most say it ("das letzte Wort löschen", "die letzten
# drei Wörter löschen") or first ("lösche den letzten Satz"); the verb's
# forms (lösch, lösche, löschen) all count.
GERMAN_NUMBER_WORDS = {
    'ein': 1, 'eine': 1, 'einen': 1, 'eins': 1,
    'zwei': 2, 'drei': 3, 'vier': 4, 'fünf': 5,
    'sechs': 6, 'sieben': 7, 'acht': 8, 'neun': 9, 'zehn': 10,
}
# Any German number said in words, as one word: "dreizehn", "zwanzig",
# "dreiundzwanzig", "zweihundert" (lower case; not "ein", the article).
GERMAN_NUMBER_PATTERN = (
    r"(?:null|eins|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf"
    r"|(?:drei|vier|fünf|sech|sieb|acht|neun)zehn"
    r"|(?:(?:ein|zwei|drei|vier|fünf|sechs|sieben|acht|neun)und)?"
    r"(?:zwanzig|dreißig|vierzig|fünfzig|sechzig|siebzig|achtzig|neunzig)"
    r"|(?:ein|zwei|drei|vier|fünf|sechs|sieben|acht|neun)?(?:hundert|tausend)[a-zäöüß]*)")
GERMAN_UNITS = {'wort': 'word', 'wörter': 'word', 'worte': 'word',
                 'satz': 'sentence', 'sätze': 'sentence',
                 'absatz': 'paragraph', 'absätze': 'paragraph'}
_GERMAN_VERB = re.compile(r"(?:lösch|entfern)(?:e|en)?")
_GERMAN_EVERYTHING = frozenset({'alles'})
_GERMAN_UNIT_RE = re.compile(
    r"(?:(?:das|den|die|der)\s+)?letzte[nsr]?\s+"
    r"(?:(\d+)\s+|(" + "|".join(GERMAN_NUMBER_WORDS) + r")\s+)?"
    r"(" + "|".join(GERMAN_UNITS) + r")"
)


_EDGE_MARK = r"""[\s.,!?;:…"'“”„«»¿¡]"""
# A run at the end is tried from its start alone: from each of its marks, a
# long one took a while.
EDGES = re.compile(rf"^{_EDGE_MARK}*|(?<!{_EDGE_MARK}){_EDGE_MARK}+$")
# Every mark Unicode files or names as a quote (opening, closing, straight,
# low, corner, fullwidth, ornamental), from the blocks that hold them all,
# and the backtick and acute accent some write as one: one can open words
# named rather than said, anywhere before the first word, as a command's
# reader drops all of it ("… «Delete everything»"). Letters named so ("ʼ")
# are no marks.
QUOTE_BLOCKS = (range(0x600), range(0x2000, 0x2E80), range(0x3000, 0x3040),
                range(0xFE10, 0xFE50), range(0xFF00, 0xFFF0), range(0x1F650, 0x1F680))
QUOTE_NAMES = ("QUOTATION", "APOSTROPHE", "CORNER BRACKET")


def is_quote_mark(c: str) -> bool:
    category = unicodedata.category(c)
    return category in ("Pi", "Pf") or (
        category[0] in "PS" and any(word in unicodedata.name(c, "") for word in QUOTE_NAMES))


_QUOTE_CHARS = "`´" + "".join(
    c for block in QUOTE_BLOCKS for c in map(chr, block) if is_quote_mark(c))
QUOTE_MARKS = re.escape(_QUOTE_CHARS)
OPENING_QUOTE = re.compile(rf"^\W*[{QUOTE_MARKS}]")
# The marks written as an apostrophe inside a word ("s'il", "l’ultima",
# "don´t"); any other quote mark there is a quote ("borra«todo»").
# The fullwidth one by its code: the emoji font's check reads the marks
# written out here as shown ones.
APOSTROPHES = "'’‘´`՚" + chr(0xFF07)
_IN_WORD = re.escape(APOSTROPHES)
QUOTE = re.compile(rf"[{re.escape(''.join(c for c in _QUOTE_CHARS if c not in APOSTROPHES))}]"
                   rf"|(?<!\w)[{_IN_WORD}]|[{_IN_WORD}](?!\w)")
# A question mark or "¿" anywhere asks, read on the words as the engine
# wrote them: a reader drops the marks around a command and a "please".
ASKED_OR_QUOTED = re.compile(rf"[?¿]|{OPENING_QUOTE.pattern}")
_PLEASE = re.compile(r"^(?:please|bitte)\b", re.IGNORECASE)


def without_please(said: str) -> str:
    """*said* without an English or German "please" first."""
    return _PLEASE.sub("", said)


_WORD = re.compile(r"\w+(?:'\w+)*")


def _past_please(text: str, without_please) -> tuple[str, str]:
    """*text* split before its first word past any "please" *without_please*
    takes off, any number of times, as a reader drops them and every mark
    around them before it reads a command ("por, favor", "s’il te, plaît",
    'por "favor"'); its marks dropped but quotes."""
    text = re.sub(rf"(?<=\w)[{_IN_WORD}](?=\w)", "'", text)
    said = " ".join(re.sub(rf"[^\w\s{QUOTE_MARKS}]+", " ", text).split())
    words = list(_WORD.finditer(said))
    first = 0
    while first < len(words):
        # The next few words, more than a "please" has, and an end that
        # holds back the one a "please" may have after the command.
        line = " ".join(word.group() for word in words[first:first + 6]) + " \0"
        taken = len(_WORD.findall(line[:len(line) - len(without_please(line))]))
        if not taken:
            break
        first += taken
    cut = words[first].start() if first < len(words) else len(said)
    return said[:cut], said[cut:]


def quoted(text: str, without_please=without_please) -> bool:
    """Whether a quote comes before the first word of *text* past any marks
    and "please": "… por favor, «borra todo»" names the command as «borra
    todo» does, and so does 'por "favor", "borra todo"'."""
    return bool(QUOTE.search(_past_please(text, without_please)[0]))


def only_please(text: str, without_please=without_please) -> bool:
    """Whether *text* says nothing but "please", any number of times, with
    any marks ("Please, please", "¿Por, favor"), or nothing at all."""
    return not _past_please(text, without_please)[1]


def detect_undo_command(raw_text: str, lang: str = "en") -> tuple[str, int] | None:
    """
    Check if the raw transcription is an undo command, in English or, when
    *lang* is "de", in German too.

    Returns a (undo_type, count) tuple or None.
    - undo_type: 'word', 'sentence', 'paragraph', or 'everything'
    - count: how many units to remove (always 1 for 'everything')
    """
    # A command is words alone: a mark inside it ("1.5", ".5", German's
    # "1,5", "--delete-all", "clear-all") makes it text to type, never a
    # count or a clear. Only the engine's sentence marks around it go. A
    # question mark anywhere or a quote opening it makes it text too:
    # "Delete everything?" asks about the command and «Delete everything»
    # names it, as the other languages read it (said_commands).
    if ASKED_OR_QUOTED.search(raw_text):
        return None
    said = EDGES.sub('', raw_text.lower())
    if re.search(r'[^\w\s]', said):
        return None
    normalized = ' '.join(said.split())
    return (_german_undo(normalized) if lang == "de" else None) or _english_undo(normalized)


def _english_undo(normalized: str) -> tuple[str, int] | None:
    """"delete last three words", "clear everything": (undo_type, count)."""
    if normalized in EVERYTHING_PATTERNS:
        return ('everything', 1)
    m = _UNDO_UNIT_RE.match(normalized)
    if not m:
        return None
    digit, word, unit = m.groups()
    return (unit.lower(), _count(digit, word, NUMBER_WORDS))


def _german_undo(normalized: str) -> tuple[str, int] | None:
    """"die letzten drei Wörter löschen", "alles löschen": (undo_type, count)."""
    words = normalized.split()
    if len(words) < 2:
        return None
    if _GERMAN_VERB.fullmatch(words[-1]):
        rest = " ".join(words[:-1])
    elif _GERMAN_VERB.fullmatch(words[0]):
        rest = " ".join(words[1:])
    else:
        return None
    if rest in _GERMAN_EVERYTHING:
        return ('everything', 1)
    m = _GERMAN_UNIT_RE.fullmatch(rest)
    if not m:
        return None
    digit, word, unit = m.groups()
    return (GERMAN_UNITS[unit], _count(digit, word, GERMAN_NUMBER_WORDS))


def _count(digit, word, number_words) -> int:
    """How many units: the digits said, the number word, or one."""
    if digit:
        return int(digit)
    return number_words[word] if word else 1


def single_unit_length(text: str, undo_type: str) -> int:
    """
    Length (in characters) of the LAST word/sentence/paragraph in `text`.

    Returns len(text) when no internal boundary is found (i.e. the whole
    remaining buffer is the last unit). The 'everything' type is handled
    by the caller — it's not a per-unit measurement.
    """
    if not text:
        return 0

    text_to_analyze = text.rstrip()

    if undo_type == 'word':
        # Any whitespace ends a word: a line break (the buffer stores one as
        # '\n', one backspace), a tab, a no-break space.
        last_ws = next((i for i in range(len(text_to_analyze) - 1, -1, -1)
                        if text_to_analyze[i].isspace()), -1)
        if last_ws == -1:
            return len(text)
        return len(text) - last_ws - 1

    if undo_type == 'sentence':
        # Skip any trailing sentence-ending punctuation, and the closing quote
        # or bracket after it, so we find the PREVIOUS sentence end, not the
        # current one.
        text_stripped = text_to_analyze.rstrip('.?!… ' + _SENTENCE_CLOSERS)
        for i in range(len(text_stripped) - 1, -1, -1):
            if text_stripped[i] in '.?!…' and _is_sentence_end(text_stripped, i):
                # Delete from just past the punctuation — and past any closing
                # quote or bracket that belongs with it, and the space or line
                # break after it — to the end. That space stays, as it does for
                # a word: the next dictation brings only a space of its own at
                # its END, so "message." would run on into "message.The".
                end = _end_of_sentence(text_stripped, i)
                while end < len(text_stripped) and text_stripped[end] in ' \t\n':
                    end += 1
                return len(text) - end
        return len(text)

    if undo_type == 'paragraph':
        # The buffer stores line breaks as '\n', like the word case above.
        newline_pos = text_to_analyze.rfind('\n')
        if newline_pos != -1:
            return len(text) - newline_pos - 1
        return len(text)

    return 0


def _is_sentence_end(text: str, i: int) -> bool:
    """True if the punctuation at index *i* really ends a sentence.

    A decimal or an abbreviation is not a boundary: taking one for it deletes
    far too little ("I paid $19.99 for the book." would leave "I paid $19.",
    which still looks like a finished sentence and is easy to miss).
    """
    ch = text[i]
    prev = text[i - 1] if i > 0 else ''
    prev2 = text[i - 2] if i > 1 else ''
    immediate = text[i + 1] if i + 1 < len(text) else ''

    # Decimals, prices and version numbers: 19.99, 2.5
    if ch == '.' and prev.isdigit() and immediate.isdigit():
        return False

    # Step over any closers that belong to this sentence. normalize_text moves
    # sentence punctuation INSIDE a closing smart quote, so `."` is a shape this
    # app produces itself; missing the boundary there would delete the previous
    # sentence too, often the whole text.
    end = _end_of_sentence(text, i)

    if ch in '?!…':
        return True

    nxt = text[end] if end < len(text) else ''

    # A sentence end is followed by whitespace, or by nothing at all.
    if nxt and not nxt.isspace():
        return False

    # A line break said after it ends it, whatever came before ("Plan A.").
    if text[end:].lstrip(' \t')[:1] == '\n':
        return True

    if prev.isalpha() and (prev2 == '.' or not prev2.isalnum()):
        return _ends_after_a_letter(text, i, text[end:].lstrip())

    return True


# A single letter and its period, as in a spaced abbreviation (German's
# "z. B.", "d. h.") or initials ("J. R. R. Tolkien"): just before the letter
# at hand, or the next word.
_INITIAL_BEFORE = re.compile(r"(?:^|[\s(])[^\W\d_]\.[ \t]+$")
_INITIAL_AFTER = re.compile(r"[^\W\d_]\.(?:\s|$)")


def _ends_after_a_letter(text: str, i: int, following: str) -> bool:
    """Whether the period at *i*, after a single letter, ends a sentence.
    In an abbreviation run together (U.S., a.m., e.g.) it may be the full
    stop as well, which a capital after it shows; in a spaced one (z. B.)
    or initials it never is, a capital being a German noun or a name; after
    a letter alone ("Plan A.", "option B.") it is, before a capital or a
    number ("Plan A. 2 items remain.")."""
    if text[i - 2:i - 1] == '.':
        return following[:1].isupper()
    if _INITIAL_BEFORE.search(text[:i - 1]) or _INITIAL_AFTER.match(following):
        return False
    return not following or following[0].isupper() or following[0].isdigit()


# Closing marks that belong to the sentence they follow, not to the next one;
# “ is German's closing quote („Hallo.“).
_SENTENCE_CLOSERS = '"\'”“’)]}'


def _end_of_sentence(text: str, i: int) -> int:
    """Index just past the punctuation at *i* and any closing quotes/brackets."""
    j = i + 1
    while j < len(text) and text[j] in _SENTENCE_CLOSERS:
        j += 1
    return j


def calculate_undo_length(text: str, undo_type: str, count: int = 1) -> int:
    """How many characters to delete (backspaces to send) from the end of
    *text*, the last dictation typed, to take back *count* of *undo_type*:
    'word', 'sentence', 'paragraph' or 'everything' (all of it, for any
    *count* of 1 or more). Never more than there is: "delete last 50 words"
    after three words deletes three."""
    if not text or count < 1:
        return 0

    if undo_type == 'everything':
        return len(text)

    total = 0
    remaining = text
    completed = 0
    while completed < count and remaining:
        single = single_unit_length(remaining, undo_type)
        if single > 0:
            total += single
            remaining = remaining[:len(remaining) - single]
            completed += 1
            continue
        # Nothing measurable is left to remove; stop rather than loop forever.
        break
    return total
