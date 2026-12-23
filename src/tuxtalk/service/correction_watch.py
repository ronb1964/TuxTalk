"""Learning from corrections: a word the user retyped by hand in their last
dictation is noticed when the next recording starts, and remember_note
offers to remember it, as Fix a Word would (vocabulary.save_fix).

The last dictation as typed (last_dictation.on_screen) is looked for in the
text around the cursor, read over the accessibility bus. A correction is
one run of one to three words replaced by one to three others, with most of
the dictation still there as it was, and a name or a term among the new
words: changing "big" to "large" is editing, not a mishearing. Up to
MAX_FIXES such runs are each a fix of their own; an edit among them is left
out. A run whose words would mean anything on their own takes a word beside
it into the fix. Apps that don't answer are skipped, as fitting the
sentence skips them.

Nothing the user wrote is logged or kept: the pairs declined are stored as
hashes only (declined-fixes.txt), so the file holds no dictated words.
"""
import difflib
import hashlib
import os
import re
import threading
from dataclasses import dataclass
from typing import NamedTuple

from tuxtalk.desktop import atspi_helper, focused_window
from tuxtalk.service import last_dictation
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

DECLINED_FILE = "declined-fixes.txt"
MAX_WORDS = 3            # a fix replaces at most this many words, with at most this many
MAX_FIXES = 3            # more runs changed than this is rewriting, not fixing
# Of the dictation's words, each fixed run counted as one, at least this
# share, and at least two, must be there unchanged: less, and it was
# rewritten, not fixed.
KEPT_SHARE = 0.6
# Around the cursor, the dictation's length twice over plus this, at most
# MAX_READ: enough to find it again after a fix that made it longer.
READ_MARGIN, MAX_READ = 200, 2000

_WORD = re.compile(r"\S+")
# A word ending a sentence: its mark, and any quote or bracket closing after it.
_CLOSING_TAIL = r"[\"'\u201d\u2019)\]}]*$"
_SENTENCE_END = re.compile(r"[.!?\u2026]" + _CLOSING_TAIL)
# A word without the quotes, brackets and sentence marks around it, so a
# name's own marks stay: "C#", "C++".
_EDGES = re.compile(r"^[\"'\u201c\u201d\u2018\u2019(\[{\u00bf\u00a1]*(.*?)"
                    r"[\"'\u201c\u201d\u2018\u2019)\]}.,;:!?\u2026]*$", re.DOTALL)
_checked = None          # the last dictation's Message, once it has been looked at
_checked_lock = threading.Lock()   # two recordings started quickly check on two threads


@dataclass(frozen=True)
class Correction:
    """*heard*, the words as dictated (lowercased, as a fix's phrase is), and
    *meant*, what the user typed over them, as they wrote it."""
    heard: str
    meant: str


class _Word(NamedTuple):
    """A word of the text: *low*, its core lowercased; *core*, as written
    without the quotes and marks around it; *raw*, with them."""
    low: str
    core: str
    raw: str

    @property
    def mark_after(self) -> bool:
        """Whether a mark follows it ("MB." or "on,"): no phrase runs across."""
        return not self.raw.endswith(self.core)

    @property
    def mark_before(self) -> bool:
        """Whether a mark comes before it ('"MB"'), as mark_after."""
        return not self.raw.startswith(self.core)


def _words(text):
    """The _Words of *text*."""
    found, start = [], 0
    for m in _WORD.finditer(text):
        core = _EDGES.match(m.group()).group(1)
        if re.search(r"\w", core):
            found.append(_Word(core.lower(), core, m.group()))
            start = m.start()
        elif found:
            # A dash on its own is no word, but a mark after the one before,
            # with the space between kept as written ("Kubernetes \u2014 Engine").
            found[-1] = found[-1]._replace(raw=text[start:m.end()])
    return found


def _replaced_runs(typed, around, case=False):
    """The (typed slice, around slice) of each run of words replaced in
    *around*'s copy of *typed* (both _words lists), in order, or None when
    there's none, a word was added or taken out (an edit), or a change is
    at an end, which can't be told from the text around it (find_corrections
    anchors the ends where it can). With *case*, words differing only in
    capitals differ."""
    def key(word):
        return word.core if case else word.low
    ops = difflib.SequenceMatcher(None, [key(w) for w in typed], [key(w) for w in around],
                                  autojunk=False).get_opcodes()
    equal = [i for i, op in enumerate(ops) if op[0] == "equal"]
    if not equal:
        return None
    inner = ops[equal[0]:equal[-1] + 1]
    if ops[equal[0]][1] != 0 or ops[equal[-1]][2] != len(typed):
        return None
    changed = [op for op in inner if op[0] != "equal"]
    if not changed or any(op[0] != "replace" for op in changed):
        return None
    return [((i1, i2), (j1, j2)) for _tag, i1, i2, j1, j2 in changed]


def _any_word(word) -> bool:
    """Whether *word* (a _Word) as a fix's whole phrase would be rewritten
    everywhere: an everyday word, one Fix a Word calls risky, or an
    abbreviation the engine wrote in capitals ("MB": every megabyte)."""
    from tuxtalk.vocabulary import is_risky
    from tuxtalk.text.word_cases import is_everyday
    return is_everyday(word.low) or is_risky(word.low) or word.core.isupper()


def _capital_only(typed, around, run) -> bool:
    """Whether *run* (as _replaced_runs gives it) is a name given its
    capital by hand ("jellyfin" to "Jellyfin"), not a capital starting a
    sentence split by hand ("report. Will you"), an everyday word's, or one
    taken away."""
    (i1, i2), (j1, j2) = run
    pairs = list(zip(typed[i1:i2], around[j1:j2], strict=False))
    before = around[j1 - 1].raw
    starts_sentence = _SENTENCE_END.search(before) or re.search(":" + _CLOSING_TAIL, before)
    return not (i2 - i1 != j2 - j1 or starts_sentence
                or any(t.low != a.low or _any_word(t) or a.core.islower() for t, a in pairs))


def _with_a_neighbour(typed, around, run):
    """*run* with the unchanged word after it, else the one before, where no
    mark comes between ("on box", not "MB. Then" nor 'said "MB"'), so a fix
    of a word that means anything on its own ("on" to "Onn") changes only
    that phrase; None when neither is joined to it."""
    (i1, i2), (j1, j2) = run

    def joined(words, left, right):
        return not words[left].mark_after and not words[right].mark_before
    if joined(typed, i2 - 1, i2) and joined(around, j2 - 1, j2):
        return (i1, i2 + 1), (j1, j2 + 1)
    if joined(typed, i1 - 1, i1) and joined(around, j1 - 1, j1):
        return (i1 - 1, i2), (j1 - 1, j2)
    return None


def find_corrections(typed, before, after, edges=None, from_start=False,
                     to_end=False) -> list[Correction]:
    """The corrections the user made to the dictation *typed*, from the text
    *before* and *after* the cursor now, in order; none when it was
    rewritten rather than fixed. *edges* is the text on either side of it
    when it was typed (rs.Message.edges), None when unknown; *from_start*
    and *to_end*, that *before* and *after* reach the ends of the app's
    text. Words are compared without their capitals first, so an app's own
    capitals elsewhere don't hide a fix; only when nothing else changed are
    capitals alone fixes (_capital_only)."""
    if " ".join(typed.split()) in " ".join((before + after).split()):
        return []
    around = ([_START] if from_start else []) + _words(before + after) + (
        [_END] if to_end else [])
    lead, trail = _anchors(edges)
    fixes = _corrections(lead + _words(typed) + trail, around, len(lead), len(trail))
    if not fixes and (lead or trail):
        # Text typed beside the dictation since then is an insert next to an
        # anchor, which hides a fix inside it from the anchored match.
        fixes = _corrections(_words(typed), around, 0, 0)
    return fixes


def _corrections(dictation, around, lead, trail) -> list[Correction]:
    """find_corrections's work, for *dictation* with its first *lead* and
    last *trail* words the anchors beside it."""
    runs = _replaced_runs(dictation, around)
    if runs is None:
        runs = _replaced_runs(dictation, around, case=True) or []
        runs = [run for run in runs if _capital_only(dictation, around, run)]
    if not runs:
        return []
    # Cut before the lengths are judged: "Kubernetes. Thanks for all your
    # help" typed over "cooper netties." is a one-word fix. A run refused
    # there is still judged at its full length.
    cut = [_within_a_sentence(dictation, around, run, lead, len(dictation) - trail)
           for run in runs]
    if _edited(dictation, [c or run for c, run in zip(cut, runs, strict=True)], lead, trail):
        return []
    fixes = (_as_correction(dictation, around, run) for run in cut if run is not None)
    return [fix for fix in fixes if fix is not None]


# The start and the end of the app's text, as words: matched like any other,
# they tell a change at either end of a dictation from the text beyond it.
# The start counts as a sentence's end before it (_capital_only), and
# neither joins a word beside it (_with_a_neighbour).
_START = _Word("\x00start", "\x00start", ".")
_END = _Word("\x00end", "\x00end", "")


def _anchors(edges) -> tuple[list, list]:
    """The words just before and after the dictation when it was typed, to
    find its ends by: a side shorter than what was read for it
    (sentence_fit.WINDOW) reached the start or end of the text, else its
    outermost word may be cut and is left out. None (unknown) anchors
    neither end."""
    from tuxtalk.text.sentence_fit import WINDOW
    if edges is None:
        return [], []
    before, after = edges
    lead, trail = _words(before), _words(after)
    lead = [_START, *lead] if len(before) < WINDOW else lead[1:]
    trail = [*trail, _END] if len(after) < WINDOW else trail[:-1]
    return lead, trail


def _edited(typed, runs, lead, trail) -> bool:
    """Whether *runs* (as _replaced_runs gives them) of the dictation *typed*
    are editing rather than fixed words: the text beside the dictation (its
    first *lead* and last *trail* words) changed, too many runs, too long a
    run, or too little left as it was. Each run counts once there, however
    many words the engine split the name into: "cooper netties" and "hyper
    land" are two mistakes in an eight-word sentence, not half of it
    rewritten. find_corrections then looks again without the text beside
    it, so a change there blocks only a fix at the dictation's ends."""
    if any(i1 < lead or i2 > len(typed) - trail for (i1, i2), _ in runs):
        return True
    kept = len(typed) - lead - trail - sum(i2 - i1 for (i1, i2), _ in runs)
    return (len(runs) > MAX_FIXES or kept < max(2, KEPT_SHARE * (kept + len(runs)))
            or any(i2 - i1 > MAX_WORDS or j2 - j1 > MAX_WORDS for (i1, i2), (j1, j2) in runs))


def _final_mark(word):
    """The sentence mark *word* (a _Word) ends with, and any closing quote or
    bracket after it, an abbreviation's stop too ("in C.", "Jr."): at the
    end of a dictation it ends the sentence all the same. None for none."""
    end = _SENTENCE_END.search(word.raw)
    return end.group() if end else None


def _sentence_end(word):
    """_final_mark, but None for an abbreviation's stop ("Dr.", "J."), for a
    word with more of the sentence after it."""
    from tuxtalk.text.sentence_fit import is_abbreviation_stop
    end = _final_mark(word)
    if end and end.startswith(".") and is_abbreviation_stop(word.core):
        return None
    return end


def _within_a_sentence(typed, around, run, first, last):
    """*run* with its typed-over side ending where the heard side does, for a
    run at the dictation's first word (*first*) or after its last (*last*):
    only there can words typed beside the dictation since sit next to it.
    "cooper netties." fixed to "Kubernetes. Thanks" means "Kubernetes". None
    when that side runs across a sentence end it can't be cut at (the run
    starts the dictation, or the heard side has no such end), doesn't end
    with the heard side's own mark ("Kubernetes, thanks!"), or, at an end
    the heard side has no mark at, has more than one word: with no mark,
    nothing tells the name from words typed after it ("Kubernetes thanks"
    over "cooper netties"). A name of several words fixed there isn't
    offered, the safe side of it."""
    (i1, i2), (j1, j2) = run
    if i1 != first and i2 != last:
        return run
    heard_end = _final_mark(typed[i2 - 1])
    for j in range(j1, j2 - 1):
        meant_end = _sentence_end(around[j])
        if meant_end:
            if i1 == first or meant_end != heard_end:
                return None
            return (i1, i2), (j1, j + 1)
    if i2 == last and heard_end and _final_mark(around[j2 - 1]) != heard_end:
        return None
    if i2 == last and not heard_end and j2 - j1 > 1:
        return None
    return run


def _as_correction(typed, around, run) -> Correction | None:
    """The Correction *run* (as _replaced_runs gives it) makes, or None when
    it's an edit rather than a misheard name."""
    from tuxtalk.vocabulary import is_risky
    from tuxtalk.text.word_cases import is_everyday
    (i1, i2), (j1, j2) = run
    # Only everyday words typed in is an edit, not a misheard name: asked of
    # what was typed, before a word beside it ("big" to "large" before a
    # name) can make it look like one.
    if all(is_everyday(w.low) for w in around[j1:j2]):
        return None
    # One word that means anything on its own, or a run of only the most
    # common words ("on the"), takes a word beside it; "see sharp" is a
    # phrase already. The run is inside the dictation (_replaced_runs), so
    # it has a word on each side.
    heard = typed[i1:i2]
    if _any_word(heard[0]) if len(heard) == 1 else all(is_risky(w.low) for w in heard):
        run = _with_a_neighbour(typed, around, run)
        if run is None:
            return None
        (i1, i2), (j1, j2) = run
    return Correction(" ".join(w.low for w in typed[i1:i2]), _as_written(around[j1:j2]))


# Quotes and brackets, opening mark to closing mark. Single quotes are
# left out: ' and \u2019 are apostrophes too ("O\u2019Brien"); but an opening
# \u2018 never is, so a \u2019 after the words closes one left open among them
# (_single_quote_open).
_PAIRED = {'"': '"', "\u201c": "\u201d", "(": ")", "[": "]", "{": "}"}
_PAIRED_BACK = {closing: opening for opening, closing in _PAIRED.items()}
# A \u2019 that closes a quote: not inside a word, where it's an apostrophe.
_CLOSING_SINGLE = re.compile(r"\u2019(?!\w)")


def _as_written(words):
    """*words* (_Words) as the user wrote them, with the marks between them
    ("J. K. Rowling") but not the ones around them all: a quote or bracket
    opened or closed among the words keeps its partner from beside them
    ('Dr. "Kubernetes"', not 'Dr. "Kubernetes')."""
    first, last = words[0], words[-1]
    head = first.raw[:first.raw.index(first.core)]
    tail = last.raw[last.raw.index(last.core) + len(last.core):]
    text = " ".join(w.raw for w in words)
    body = text[len(head):len(text) - len(tail)]
    for mark in tail:
        if _more_of(body, _PAIRED_BACK.get(mark), mark) or (
                mark == "\u2019" and _single_quote_open(body)):
            body += mark
    for mark in reversed(head):
        if _more_of(body, _PAIRED.get(mark), mark):
            body = mark + body
    return body


def _single_quote_open(text) -> bool:
    """Whether *text* opens a curly single quote (\u2018) it doesn't close."""
    return text.count("\u2018") > len(_CLOSING_SINGLE.findall(text))


def _more_of(text, mark, partner) -> bool:
    """Whether *text* has *mark* (one half of a quote or a bracket, None for
    none) more times than its *partner*, the other half: a straight quote,
    both halves at once, an odd number of times."""
    if mark is None:
        return False
    if mark == partner:
        return text.count(mark) % 2 == 1
    return text.count(mark) > text.count(partner)


# --- the pairs declined -----------------------------------------------------------------------

def _declined_path():
    from tuxtalk import config
    return os.path.join(os.path.dirname(config.CONFIG_PATH), DECLINED_FILE)


def _key(correction):
    return hashlib.sha256(f"{correction.heard}\n{correction.meant}".encode()).hexdigest()


def was_declined(correction) -> bool:
    """Whether the user said No to *correction* before; True too when the
    list can't be read, so a No isn't asked again."""
    try:
        with open(_declined_path(), encoding="utf-8") as f:
            return _key(correction) in f.read().split()
    except FileNotFoundError:
        return False
    except (OSError, UnicodeDecodeError) as e:
        logger.warning(f"Couldn't read the declined fixes ({type(e).__name__}); not offering")
        return True


def decline(correction) -> None:
    """Never offer *correction* again. The list is this user's alone: its
    hashes can confirm a guessed pair of words."""
    try:
        fd = os.open(_declined_path(), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(_key(correction) + "\n")
    except OSError as e:
        logger.warning(f"Couldn't keep a declined fix ({e}); it may be offered again")


# --- when a recording starts --------------------------------------------------------------------

def worth_offering(correction) -> bool:
    """Whether to ask about *correction*: not declined, nor remembered already."""
    from tuxtalk import vocabulary
    return (not was_declined(correction)
            and vocabulary.existing_fix(correction.heard) != correction.meant)


def check_last_dictation(offer) -> None:
    """Look once at the last dictation, if the focus is still on the window it
    went to, and hand the words the user corrected in it to *offer*, which
    offers to remember them (remember_note.offer). Run on a thread of its own
    as a recording starts: it reads over D-Bus. A problem is logged, never
    raised: nothing would catch it on that thread."""
    try:
        _check_last_dictation(offer)
    except Exception as e:
        logger.warning(f"Couldn't look for a corrected word ({type(e).__name__})")


def _first_look(message) -> bool:
    """Whether *message* is to be looked at: not yet, with the setting on."""
    global _checked
    from tuxtalk.service import live_settings as live
    with _checked_lock:
        if message is _checked or not getattr(live.settings, "offer_to_remember", False):
            return False
        _checked = message
    return True


def _check_last_dictation(offer):
    """check_last_dictation's work."""
    from tuxtalk.service import recording_state as rs
    message = rs.state.last_message
    if not _first_look(message):
        return
    fixes = [fix for fix in corrections_now(message) or [] if worth_offering(fix)]
    if not fixes:
        return
    logger.info(f"The last dictation was corrected by hand ({len(fixes)} fixes); offering "
                "to remember the fixes")
    offer(fixes)


def dictating_in_english() -> bool:
    """Whether English is among the languages dictated in: the list that
    tells a name from an everyday word is English."""
    from tuxtalk.engines import language_limit
    from tuxtalk.service import live_settings as live
    return "en" in language_limit.possible_languages(live.settings, live.settings.language)


def corrections_now(message) -> list[Correction] | None:
    """The words the user fixed by hand in the dictation *message* (the
    last one typed), read from the focused window now; None when it can't
    be told: dictating in another language, the focus in another window,
    an app that doesn't answer, or another dictation typed meanwhile."""
    from tuxtalk.service import recording_state as rs
    if not dictating_in_english():
        return None
    typed, where = last_dictation.on_screen(), last_dictation.where_typed()
    if not typed.strip() or focused_window.same_window(where, focused_window.look()) is not True:
        return None
    chars = min(MAX_READ, 2 * len(typed) + READ_MARGIN)
    text = atspi_helper.text_around_cursor(chars, focused_app=focused_window.focused_app)
    # A dictation typed meanwhile makes *typed* another one's text: no fix to find.
    if text is None or rs.state.last_message is not message:
        return None
    before, after = text
    # Less than asked for on a side: it reaches the text's start or end.
    return find_corrections(typed, before, after, last_dictation.edges(),
                            from_start=len(before) < chars, to_end=len(after) < chars)
