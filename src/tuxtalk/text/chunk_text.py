"""The text side of Type at pause: lining each phrase up with the next one
and deciding the mark at the pause between them.

The engine punctuates each chunk as if it were a whole sentence, so nearly
every pause would end in a period. The chunk's final mark is held back
instead, and once the next chunk arrives the engine hears both together:
with the words (and the voice) on both sides of the pause, the mark it puts
at the seam is a real verdict. Only that mark is taken from the joint text;
the words typed come from each chunk's own transcription, except for a
phrase too short to be heard alone (words_in_context).

The pause detector that cuts the chunks is audio/chunking.py's.
"""
import difflib
import re

from tuxtalk.logger import setup_logger
from tuxtalk.text.word_cases import WORD

logger = setup_logger(__name__)

_WORD = re.compile(r"\w+(?:['’-]\w+)*")
_MARKS = ".?!…,;:"


def _seam(prev_raw: str, joint_raw: str):
    """(the words of *joint_raw*, the index of *prev_raw*'s last word among
    them), or None when the words can't be lined up or nothing follows them."""
    prev = [w.casefold() for w in _WORD.findall(prev_raw)]
    joint = list(_WORD.finditer(joint_raw))
    if not prev or not joint:
        return None
    words = [m.group().casefold() for m in joint]
    last = len(prev) - 1
    matcher = difflib.SequenceMatcher(None, prev, words, autojunk=False)
    for a, b, size in matcher.get_matching_blocks():
        if size and a <= last < a + size:
            j = b + (last - a)
            break
    else:
        return None
    if j == len(joint) - 1:
        return None
    return joint, j


def boundary_mark(prev_raw: str, joint_raw: str):
    """The punctuation the engine put after the last word of *prev_raw* when it
    transcribed that chunk together with the next one (*joint_raw*): ".", "?",
    ",", ... or "" for none. None when the words can't be lined up, or when
    nothing follows them (so there is no context to judge by)."""
    seam = _seam(prev_raw, joint_raw)
    if seam is None:
        return None
    joint, j = seam
    gap = joint_raw[joint[j].end():joint[j + 1].start()]
    marks = [c for c in gap if c in _MARKS]
    return marks[0] if marks else ""


def words_in_context(prev_raw: str, joint_raw: str):
    """What *joint_raw* says after the words of *prev_raw*: the next chunk as
    the engine heard it with the one before. None when they can't be lined up.

    A very short chunk alone is barely a word or two, and Parakeet sometimes
    invents a sentence for it: "it" came out as "It's a little bit
    more than a little bit.", while the joint pass heard "... run out it"."""
    seam = _seam(prev_raw, joint_raw)
    if seam is None:
        return None
    joint, j = seam
    return joint_raw[joint[j + 1].start():].strip()


# A first word on its own: not an address's, whose small letter is its own
# ("github.com", "ron@example.com").
_FIRST_WORD = re.compile(rf"({WORD})(?=[\s,]|$)")


def small_first_word(raw: str) -> str:
    """The word *raw* starts with, where the engine wrote it small, not
    "iPhone" nor an address; "" otherwise. On Parakeet that says it heard the
    middle of a sentence: of 273 sentences read aloud in English and German
    none started small, and of 213 cut at a pause inside 150 went on small."""
    first = _FIRST_WORD.match(raw.lstrip())
    return first[1] if first and first[1].islower() else ""


def engine_mark(raw: str) -> str:
    """The mark the engine ended *raw* with, "" for none."""
    return raw.rstrip()[len(raw.rstrip().rstrip(_MARKS)):]


def word_count(text: str) -> int:
    return len(re.findall(r"\w+", text))


def _last_word(text: str) -> str:
    words = re.findall(r"\w+", text.casefold())
    return words[-1] if words else ""


def hold_back_boundary(text: str, raw: str, comma: bool = False):
    """Split a middle chunk's text into what to type now and the final mark to
    hold back: (text, mark), or (text, None) when nothing is held back.

    The engine heard the chunk alone, so its final period or question mark
    (and with *comma*, a comma) is a guess; the next chunk decides it
    (type_at_pause.resolve_boundary). The trailing space waits too, so
    whatever comes next lands right after the last word."""
    core = text.rstrip(" ")
    if not core:
        return text, None
    m = re.search(r"(?:[.?!…]+|,)$" if comma else r"[.?!…]+$", core)
    mark = m.group() if m else ""
    if mark:
        core = core[:m.start()].rstrip()
        # A mark the speaker dictated ("Punkt") is theirs, not the engine's
        # guess: the word before it then isn't the raw text's last word.
        if not core or _last_word(core) != _last_word(raw):
            return text, None
    elif not core[-1].isalnum():
        return text, None   # ends in a line break, a quote, a bracket...
    return core, mark


# Words whose period is the abbreviation's own: "etc?" would lose it.
ABBREVIATIONS = frozenset({"dr", "mr", "mrs", "ms", "jr", "sr", "st", "etc", "vs",
                            "usw", "bzw"})

# The last word of a text ending in a period: a number with a decimal point
# ("3.14."), or a word with no period inside it ("p.m." has one).
_ENDS_IN_PERIOD = re.compile(r"(?<![.\w])(\d+(?:\.\d+)+|[\w'’-]*\w)\.$")


def engine_period(text: str, raw: str) -> bool:
    """Whether *text* ends with a period the engine put after the last word
    it heard (*raw*'s), or the auto-period where it put none, which a
    question mark may replace: not "...", an abbreviation ("p.m.", "etc.")
    or a period the speaker dictated. *raw* must end on that word, then
    nothing or a period: "is that it period" ends on the word the period
    was dictated with."""
    m = _ENDS_IN_PERIOD.search(text.rstrip())
    if m is None or m.group(1).casefold() in ABBREVIATIONS:
        return False
    tail = re.search(r"\w(\W*)$", raw)
    return (tail is not None and tail.group(1).strip() in ("", ".")
            and _last_word(m.group(1)) == _last_word(raw))


def carry_question(text: str) -> str:
    """End a phrase that finishes an open question with "?" instead of the
    period. Only a phrase holding one sentence: with a second one in it, the
    question has already ended somewhere the engine couldn't mark."""
    m = re.fullmatch(r"([^.?!]*\w)\.(\s*)", text)
    if not m:
        return text
    logger.info("The question goes on across the pause: it ends with ?")
    return m.group(1) + "?" + m.group(2)
