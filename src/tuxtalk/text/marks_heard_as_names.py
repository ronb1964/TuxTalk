"""
A said "question mark" or "exclamation mark" that Parakeet wrote as a word
and a name ("Is that right question, Mark?"), back to the words said, which
normalize turns into the mark as it does any said mark, unless the words
before make it a question put to Mark ("a quick question, Mark?").
"""
import re

# Any space but a Tab: a said Tab never joins the words around it.
_SPACE = r"[^\S\t]"

# Words before "question" or "exclamation" that make it a thing, not a
# mark: "a question, Mark?", "quick question, Mark?" ask Mark something.
# French writes the same word: "une question, Mark ?". The pointing words:
_POINTERS = frozenset({
    "a", "an", "the", "another", "any", "no", "one", "some", "this", "that", "what",
    "which", "my", "your", "his", "her", "our", "their", "its", "every", "each",
    "quick", "last", "final", "more", "other", "side", "first", "second", "next", "same",
    "follow-up", "trick", "une", "la", "cette", "ma", "ta", "sa", "notre", "votre", "leur",
    "autre", "dernière", "seule", "première", "quel", "quelle", "literal", "word", "words",
})
# And the describing ones, which can also say what something is: "That is
# great exclamation, Mark!" ends on the mark (_says_what_it_is).
_DESCRIBING = frozenset({
    "good", "great", "simple", "real", "honest", "serious", "big", "small", "little", "stupid",
    "dumb", "silly", "important", "different", "interesting", "fair", "tough", "hard", "easy",
    "odd", "weird", "strange", "random", "personal", "technical", "general", "related", "new",
    "basic", "obvious", "valid", "nice", "tricky", "excellent", "bonne", "petite", "vraie",
    "grande",
})
_ASKS_SOMEONE_AFTER = _POINTERS | _DESCRIBING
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
# start of a noun. Not "so" or "really", which open a noun phrase too ("So
# quick question, Mark?").
_SAYS_WHAT_IT_IS = frozenset({"is", "was", "are", "were", "be", "been", "am", "looks", "look",
                              "sounds", "sound", "seems", "seem", "feels", "feel", "that's",
                              "it's", "he's", "she's", "they're", "you're", "we're", "i'm"})
# The subject between the verb and that word in a question: "Is that good".
_SUBJECTS = frozenset({"it", "that", "this", "he", "she", "they", "you", "we", "i", "there"})
# After one of these and a verb, "that" or "this" points at a question: "What
# was that great question, Mark?", "What was that tricky question, Mark?".
_ASKING_WORDS = frozenset({"what", "which", "how", "who", "where", "when", "why"})


def _says_what_it_is(prior, before):
    """True when *before* describes what something is ("is great", "is that
    good"), so it doesn't start a noun phrase with "question" after it."""
    if before not in _DESCRIBING or not prior or _points_at_one(prior):
        return False
    words = [w.lower().replace("\u2019", "'") for w in prior[-2:]]
    return words[-1] in _SAYS_WHAT_IT_IS or (
        len(words) == 2 and words[0] in _SAYS_WHAT_IT_IS and words[1] in _SUBJECTS)


def _begins_noun_phrase(prior):
    """True when the words before the one ahead of "question" open a noun
    phrase: an article, or _OPENS_A_NOUN_PHRASE starting the sentence."""
    opens = (len(prior) == 1 or len(prior) > 1 and prior[-2].endswith((".", "!", "?"))) \
        and prior[-1].lower() in _OPENS_A_NOUN_PHRASE
    return opens or bool({w.lower() for w in prior[-2:]} & _ARTICLES)


def _points_at_one(prior):
    """True for "what was that" or "which is this" just before the word
    ahead of "question": the question is a thing asked about."""
    words = [w.lower() for w in prior[-3:]]
    return len(words) == 3 and words[0] in _ASKING_WORDS and words[2] in ("that", "this")


def _mark_heard_as_a_name(m, commands):
    """The words said for "right question, Mark?" ("right question mark")
    or "done exclamation, Mark!": a said mark, which a line break said
    before it won't take for the engine's. Always right after one of
    *commands* ("new line question, Mark?"); elsewhere the words as written
    when the engine's own mark isn't the one said ("Good question, Mark!")
    or they ask someone: after a word of _ASKS_SOMEONE_AFTER, a possessive
    ("Sarah's question") or a number ("1 question"), or in a noun phrase
    unless the word before ends a clause. A describing word that says what
    something is, with no noun phrase begun, is the mark ("That is great
    exclamation, Mark!")."""
    before, said, written = m[1], m[2].lower(), m[3]
    mark = "?" if said == "question" else "!"
    if written != mark:
        return m[0]
    # A word run on after the engine's mark ("Mark?Next") keeps its space.
    words = f"{before} {said} mark" + (" " if m.string[m.end():m.end() + 1].isalnum() else "")
    if commands.search(m.string[:m.end(1)]):
        return words
    prior = m.string[:m.start(1)].split()
    noun_phrase = _begins_noun_phrase(prior)
    if not noun_phrase and _says_what_it_is(prior, before.lower()):
        return words
    if (before.isdigit() or before.lower() in _ASKS_SOMEONE_AFTER
            or m.string[:m.end(1)].lower().endswith(("'s", "\u2019s"))
            or (noun_phrase and before.lower() not in _ENDS_A_CLAUSE)):
        return m[0]
    return words


# Parakeet often hears a said mark as a word and a name ("Is that right
# question, Mark?"), sometimes after its own period ("right. Question,
# Mark?"). With the engine's own mark after the name it is the mark, unless
# the word before makes it a question asked ("a quick question, Mark?").
# With no word before, Mark is asked too; a dictation of nothing else is the
# mark (dictation_text reads it after a made-up word). Never across a Tab.
_RE_MARK_HEARD_AS_A_NAME = re.compile(
    rf"\b([\w-]+)(?:(?<=[^\W\d_])\.)?{_SPACE}+(question|exclamation),{_SPACE}+mark([?!])",
    re.IGNORECASE)


def marks_heard_as_names(text, commands: re.Pattern):
    """*text* with each said mark Parakeet wrote as a name put back;
    always after one of *commands* (a line break or Tab said), which ends
    with what it matches."""
    return _RE_MARK_HEARD_AS_A_NAME.sub(lambda m: _mark_heard_as_a_name(m, commands), text)
