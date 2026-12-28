"""Fitting a dictation into the text on either side of the cursor: no
capital in the middle of a sentence, a space in front where one is missing,
and no closing period or doubled space when text follows on the line.

The text around the cursor comes from the app (atspi_helper), a few
characters each side; when the app doesn't say, nothing here runs and the
dictation is typed as it always was."""
import re

from tuxtalk.text import chunk_text
from tuxtalk.language_codes import locale_language
from tuxtalk.text.word_cases import first_lowercased

# How many characters on each side of the cursor are asked for: enough to
# look past a few spaces to the nearest visible one.
WINDOW = 8

_SENTENCE_ENDS = ".!?"
# A line break as apps report it: Qt's rich text boxes give U+2029.
_LINE_BREAKS = "\n\r\u2028\u2029"
# After one of these, a dictation goes in without a space in front; after
# a quote that may close too only when it opens (_opens): a straight one,
# or \u201c and \u2018, which close a German quotation.
_OPENERS = "([{\u201e\u201a"
_EITHER_WAY_QUOTES = "\"'\u201c\u2018"
# Closing marks that can follow a sentence's end: (see the note.) Also
# German's closing quotes, \u201c and \u2018, and guillemets of either kind.
_CLOSERS = ")]}\u201d\u2019\"'\u201c\u2018\u00bb\u00ab"
_BLANKS = " \t"
# A mark that may end a sentence, the word it follows, and the closing marks
# and space after it; with more after it inside a dictation.
_MARK_THEN_SPACE = re.compile(rf"([\w.'\u2019-]*)([.!?])[{re.escape(_CLOSERS)}]*\s+")
_MARK_THEN_MORE = re.compile(_MARK_THEN_SPACE.pattern + r"\S")
_DOTTED_LETTERS = re.compile(r"(?:[^\W\d_]\.)*[^\W\d_]")
# A line break, with any other space on either side and blank lines after.
_LINE_BREAK = re.compile(rf"[^\S{_LINE_BREAKS}]*(?:[{_LINE_BREAKS}][^\S{_LINE_BREAKS}]*)+")
_LINE_THEN_MORE = re.compile(_LINE_BREAK.pattern + r"\s*\S")
# Languages that write every noun with a capital, so a capital at the start
# of a dictation says nothing about where the sentence begins.
_NOUN_CAPITALS = {"de", "lb"}


# The marks a dictation can start with when said on its own (dictation_text),
# which join the text before it as they are (_fit_start).
MARKS = ".,;:!?"
# A web page's box gives a line's last space as a no-break space.
_BLANKS_AT_END = re.compile(r"[ \t\xa0]*\Z")
# The word a full stop ends, its own dots with it ("U.S" of "U.S.").
_WORD_BEFORE_STOP = re.compile(r"[\w.]*(?=\.\Z)")


def split_blanks(text: str) -> tuple[str, str]:
    """*text* without the spaces and Tabs it ends with, and those, a no-break
    space as a space: a line break is no blank."""
    blanks = _BLANKS_AT_END.search(text).group()
    return text[:len(text) - len(blanks)], blanks.replace("\xa0", " ")


def taken_by_mark(before: str, mark: str) -> str:
    """The end of *before*, the text before the cursor, that a dictation
    starting with *mark*, said on its own, goes in place of: the blanks
    after the last word, with the full stop after it ("Is it ready. " then
    "question mark" is "Is it ready?"), not an ellipsis's nor an
    abbreviation's (is_abbreviation_stop), and for a full stop said, the
    question and exclamation marks too ("Is it ready? " then "full stop").
    A question or exclamation mark said goes after a different one, which
    is how "?!" is made, and in place of the same one: the engine often
    writes "Is it ready?" itself, and "question mark" then made "??".
    Nothing past a line break."""
    blanks = _BLANKS_AT_END.search(before).group()
    text = before[:len(before) - len(blanks)]
    if not text or text[-1] in _LINE_BREAKS:
        return ""       # the mark starts the line: nothing before it on it
    if text[-1] in "?!":
        # All of them: "ready?!" then "full stop" is "ready.", not "ready?.".
        if mark == ".":
            return text[len(text.rstrip("?!")):] + blanks
        return mark + blanks if text[-1] == mark else blanks
    if not text.endswith(".") or text.endswith(".."):
        return blanks
    word = _WORD_BEFORE_STOP.search(text).group()
    return blanks if is_abbreviation_stop(word) else "." + blanks


def fit(text: str, before: str, after: str, uncapitalise=None) -> str:
    """*text*, a dictation shaped for typing, fitted between *before* and
    *after*, the text on either side of the cursor ("" at the start or end
    of the field). *uncapitalise* (word_cases.lowercased, set up for the
    dictation's languages and Your Words: where nouns have capitals, it
    takes only a word's that is seldom or never a noun, given *before*)
    answers whether its first word's capital may go mid-sentence; None keeps
    every capital."""
    if not text:
        return text
    own_sentence = _starts_sentence(before) or _breaks_inside(text.rstrip())
    # A full stop said on its own was put there by the user, text after it or not.
    said_stop = text.rstrip(_BLANKS) == "."
    return _fit_end(_fit_start(text, before, uncapitalise), after, own_sentence,
                    keep_stop=said_stop)


def fit_end(text: str, after: str) -> str:
    """The end of *text* fitted before *after*, the text after the cursor:
    the last phrase of a recording typed at each pause (type_at_pause), or
    the mark and space held back after it. As a whole dictation's end, but
    its period stays before a capital: where its sentence began can't be
    read back (the read is a few characters, and the phrase's keys may not
    have landed yet), and a period too many is easier to see than two
    sentences run together."""
    return _fit_end(text, after, own_sentence=True) if text else text


def _starts_sentence(before):
    """Whether text put after *before* starts a sentence: at the start of
    the field or a line, or after a sentence's end."""
    visible = before.rstrip(_BLANKS)
    return not visible or visible[-1] in _LINE_BREAKS \
        or visible.rstrip(_CLOSERS).endswith(tuple(_SENTENCE_ENDS))


def starts_with_said_mark(text: str) -> bool:
    """Whether *text* starts with a punctuation mark said on its own
    ("question mark", "comma and then he left"), not a word or number that
    starts with one (".NET", ".env", ".25 percent")."""
    return text[:1] in tuple(MARKS) and not text[1:2].isalnum()


def _fit_start(text, before, uncapitalise):
    """The start of *text* after *before*: carried on in lowercase in the
    middle of a sentence, with a space in front where one is missing.
    Punctuation said on its own and a line break go in as they are."""
    visible = before.rstrip(_BLANKS)
    if starts_with_said_mark(text) or text[0] in _LINE_BREAKS + _BLANKS or not visible \
            or visible[-1] in _LINE_BREAKS:
        return text     # joins as it is, or a new line: a new sentence, as always
    if not _starts_sentence(before):
        text = first_lowercased(text, uncapitalise, before)
    if before[-1] in _BLANKS or _opens(before):
        return text
    return " " + text


def _breaks_inside(text):
    """Whether *text* ends a sentence or a line before its last sentence
    ("After lunch. We left."); an abbreviation's period ("U.S.", "Dr.", an
    initial) ends none."""
    if _LINE_THEN_MORE.search(text):
        return True
    return any(mark != "." or not is_abbreviation_stop(word)
               for word, mark in _MARK_THEN_MORE.findall(text))


def lines(text: str) -> list[str]:
    """*text* cut at its line breaks (Qt's U+2029 among them), without the
    space around them or blank lines."""
    return _LINE_BREAK.split(text)


def sentences(line: str) -> list[str]:
    """*line* cut after each sentence's end, the closing marks and space
    after it with it; not after an abbreviation's period ("z. B.", "e.g.",
    is_abbreviation_stop)."""
    pieces, start = [], 0
    for end in _MARK_THEN_SPACE.finditer(line):
        word, mark = end.groups()
        if mark != "." or not is_abbreviation_stop(word):
            pieces.append(line[start:end.end()])
            start = end.end()
    return [*pieces, line[start:]]


def is_abbreviation_stop(word):
    """Whether a full stop after *word* is the abbreviation's
    (is_abbreviation), not a sentence's: "I" and "a" alone end sentences
    ("Neither do I."). False for no word, as after a closing quote."""
    return bool(word) and word not in ("I", "a", "A") and is_abbreviation(word)


def is_abbreviation(word):
    """Whether *word*, before a period, is an abbreviation: single letters
    with periods between ("U.S", "e.g"), an initial, or a known one
    (chunk_text). A number ("3.14") or an address ("github.com") isn't."""
    return _DOTTED_LETTERS.fullmatch(word) is not None \
        or word.casefold() in chunk_text.ABBREVIATIONS


def _opens(before):
    """Whether *before* ends on an opening bracket or quote: a quote that
    may close too opens after a space, a line break, another opening mark or
    nothing ('he said "'), and closes after a word or mark ('er rief „Los!“')."""
    last = before[-1]
    if last in _OPENERS:
        return True
    return last in _EITHER_WAY_QUOTES and (len(before) == 1 or before[-2] in _BLANKS + _LINE_BREAKS
                                           or _opens(before[:-1]))


def _fit_end(text, after, own_sentence, keep_stop=False):
    """The end of *text* before *after*: no space of its own to double, and
    no closing period when the sentence goes on after it on the same line.
    A sentence of its own (*own_sentence*: it starts one, or holds a break
    before its last) put before a capital keeps it: whether "I" or a name
    there starts a sentence can't be told, and a period too many is easier
    to see than two sentences run together. *keep_stop*: the period is the
    whole dictation, said on its own, and stays. A dictation ending in a
    line break ends as it is."""
    if text.rstrip(_BLANKS)[-1:] in tuple(_LINE_BREAKS):
        return text.rstrip(_BLANKS)
    if after and after[0] in _BLANKS:
        text = text.rstrip(_BLANKS)
    following = after.lstrip(_BLANKS)
    if not following or following[0] in _LINE_BREAKS:
        return text
    text = text.rstrip(_BLANKS)
    if text.endswith(".") and not text.endswith("..") and not keep_stop \
            and not (own_sentence and following[0].isupper()):
        text = text[:-1]
    if after[0] not in _BLANKS and following[0].isalnum():
        text += " "
    return text


def dictation_languages(language, auto_languages, usual_language: str) -> set[str]:
    """The languages a dictation may be in, as "en" or "de": *language*, the
    dictation's own when set; else *auto_languages* (those auto-detect picks
    from); else *usual_language*, the one first run picked or the desktop's
    (languages.effective_language)."""
    if language:
        return {locale_language(language)}
    if auto_languages:
        return {locale_language(code) for code in auto_languages}
    return {locale_language(usual_language)}


def capitalised_nouns(languages: set[str]) -> bool:
    """Whether any of *languages* (dictation_languages) capitalises its nouns,
    so a dictation that may be in it loses a capital only on a word that is
    seldom or never a noun (word_cases.lowercased's *nouns*)."""
    return bool(languages & _NOUN_CAPITALS)
