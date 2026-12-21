"""
A said "question mark" or "exclamation mark" that Parakeet wrote as a word
and a name ("Is that right question, Mark?"), back to the mark, unless the
words before make it a question put to Mark ("a quick question, Mark?").
"""
import re

# Any space but a Tab: a said Tab never joins the words around it.
_SPACE = r"[^\S\t]"

# A word before "question" or "exclamation" that makes it a thing, not a
# mark: "a question, Mark?", "quick question, Mark?" ask Mark something.
# French writes the same word: "une question, Mark ?".
_ASKS_SOMEONE_AFTER = frozenset({
    "a", "an", "the", "another", "any", "no", "one", "some", "this", "that", "what",
    "which", "my", "your", "his", "her", "our", "their", "its", "every", "each",
    "quick", "last", "final", "more", "good", "great", "simple", "real", "honest",
    "serious", "big", "small", "little", "stupid", "dumb", "silly", "important", "other",
    "different", "side", "interesting", "fair", "tough", "hard", "easy", "odd", "weird",
    "strange", "random", "personal", "technical", "general", "related", "first", "second",
    "next", "same", "new", "follow-up", "trick", "basic", "obvious", "valid", "nice",
    "une", "la", "cette", "ma", "ta", "sa", "notre", "votre", "leur", "bonne", "petite",
    "autre", "dernière", "seule", "vraie", "grande", "première", "quel", "quelle",
    "literal", "word", "words",
})
# An article or a possessive up to three words before "question" makes it a
# thing whatever the words between say: "an excellent question, Mark?", "a
# quick work question, Mark?". Not "this" or "that", which end a question
# as often ("Is that right question mark").
_ARTICLES = frozenset({"a", "an", "the", "my", "your", "his", "her", "our", "their", "its",
                       "une", "la", "ma", "ta", "sa", "notre", "votre", "leur", "cette"})
# These start a noun phrase too, but only at the sentence's start ("Quick
# budget question, Mark?"): mid-sentence they begin what is asked ("Do you
# have any plans question mark", "Can you get more milk question mark").
_OPENS_A_NOUN_PHRASE = _ASKS_SOMEONE_AFTER - {"this", "that", "what", "which", "one", "no"}
# Words that end a clause, so none of that makes "question" a noun after
# them: "Did you finish the report right question, Mark?" asks nothing.
_ENDS_A_CLAUSE = frozenset({"it", "you", "me", "him", "them", "us", "this", "that", "there",
                            "here", "now", "then", "right", "ok", "okay", "yet", "too", "again",
                            "well", "already", "done", "ready", "true"})
# A describing word just after one of these is what something is, not the
# start of a noun: "That is great exclamation, Mark!" and "Is that good
# question, Mark?" end on the mark. Not "so" or "really", which open one
# too ("So quick question, Mark?").
_SAYS_WHAT_IT_IS = frozenset({"is", "was", "are", "were", "be", "been", "am", "looks", "look",
                              "sounds", "sound", "seems", "seem", "feels", "feel", "that's",
                              "it's", "he's", "she's", "they're", "you're", "we're", "i'm",
                              "that\u2019s", "it\u2019s"})
_SUBJECTS = frozenset({"it", "that", "this", "he", "she", "they", "you", "we", "i", "there"})
# The words of _ASKS_SOMEONE_AFTER that point at a thing rather than describe it.
_POINTERS = _ARTICLES | {"another", "any", "no", "one", "some", "this", "that", "what", "which",
                         "every", "each", "literal", "word", "words"}


def _says_what_it_is(prior, before):
    """True when *before* describes what something is ("is great", "is that
    good"), so it doesn't start a noun phrase with "question" after it."""
    if before in _POINTERS or not prior:
        return False
    words = [w.lower() for w in prior[-2:]]
    return words[-1] in _SAYS_WHAT_IT_IS or (
        len(words) == 2 and words[0] in _SAYS_WHAT_IT_IS and words[1] in _SUBJECTS)


def _mark_heard_as_a_name(m):
    """The said mark for "right question, Mark?" or "done exclamation,
    Mark!", or the words as written when they ask someone: after a word of
    _ASKS_SOMEONE_AFTER, a possessive ("Sarah's question") or a number
    ("1 question"), with a noun phrase begun just before (an article, or
    _OPENS_A_NOUN_PHRASE starting the sentence) unless the word before ends
    a clause, or when the engine's own mark
    isn't the one said ("Good question, Mark!")."""
    before, said, written = m[1], m[2].lower(), m[3]
    mark = "?" if said == "question" else "!"
    prior = m.string[:m.start(1)].split()
    opens = (len(prior) == 1 or len(prior) > 1 and prior[-2].endswith((".", "!", "?"))) \
        and prior[-1].lower() in _OPENS_A_NOUN_PHRASE
    noun_phrase = opens or {w.lower() for w in prior[-2:]} & _ARTICLES
    if written == mark and not noun_phrase and _says_what_it_is(prior, before.lower()):
        return before + mark
    if (written != mark or before.isdigit() or before.lower() in _ASKS_SOMEONE_AFTER
            or m.string[:m.end(1)].lower().endswith(("'s", "\u2019s"))
            or (noun_phrase and before.lower() not in _ENDS_A_CLAUSE)):
        return m[0]
    return before + mark


# Parakeet often hears a said mark as a word and a name ("Is that right
# question, Mark?"), sometimes after its own period ("right. Question,
# Mark?"). With the engine's own mark after the name it is the mark, unless
# the word before makes it a question asked ("a quick question, Mark?").
# With no word before, Mark is asked too; a dictation of nothing else is the
# mark (dictation_text reads it after a made-up word). Never across a Tab.
_RE_MARK_HEARD_AS_A_NAME = re.compile(
    rf"\b([\w-]+)(?:(?<=[^\W\d_])\.)?{_SPACE}+(question|exclamation),{_SPACE}+mark([?!])",
    re.IGNORECASE)


def marks_heard_as_names(text):
    """*text* with each said mark Parakeet wrote as a name put back."""
    return _RE_MARK_HEARD_AS_A_NAME.sub(_mark_heard_as_a_name, text)
