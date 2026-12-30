"""Voice edits that don't go to the AI.

The voice-editing model is good at rewording and poor at exact,
letter-by-letter jobs: asked for all caps it can write "DRYWALL ScreWz", it
doesn't reliably remove a comma, and "remove the word testing" can lose a
whole line. Those jobs are done here in code, exactly.

Formatting is not text at all: the edit is pasted back as plain words. Bold,
italics and underline are the app's own Ctrl+B / Ctrl+I / Ctrl+U, sent only to
word processors, where those keys are known to mean that (in KWrite Ctrl+B sets
a bookmark, in a browser it can open the bookmarks). Font, size and colour
can't be done at all, and the user is told so.

Every pattern here matches the whole instruction, so anything longer
("remove the word testing and make it formal") still goes to the AI. With
voice commands in another language, its wording of these edits counts too
(german_edits, and command_languages for the others).
"""
import collections
import re

from tuxtalk.command_languages.languages import SAID_COMMANDS
from tuxtalk.commands import german_edits
from tuxtalk.ai.cleanup import ends_with_correction
from tuxtalk.text import undo

# --- "edit that, ..." said in a dictation ------------------------------------------------

# Voice editing without its key: a dictation (or a Type at pause phrase) that
# STARTS with "edit that" is an instruction for what TuxTalk typed just
# before it. Anywhere else in a sentence it's words. So that "Edit that file
# and send it" stays words, the instruction must come after a pause (the
# engine writes a comma or a period there) or start with an editing word.
_SPOKEN_EDIT = re.compile(r"^\s*(?:please\s+)?edit\s+that\b"
                          r"(?P<pause>[\s]*[,.:;!-])?\s*(?P<rest>.*?)\s*$",
                          re.IGNORECASE | re.DOTALL)
_EDIT_WORDS = frozenset("""make change turn remove delete take add put replace rewrite reword
    fix correct shorten lengthen expand simplify use say write translate capitalize
    capitalise uppercase lowercase bold italicize underline swap move cut drop
    spell format convert please can could""".split())
# Those that ask for a change: "edit that, can you make it shorter?" is an
# instruction, and any other question ("edit that? delete it") is text.
_CAN_YOU = ("can you", "could you")
# German, with voice commands in German: "bearbeite das, mach es kürzer",
# or the verb last, "das bearbeiten, ...". Not "ändere das", a sentence on
# its own too. The instruction goes to the AI as any instruction the exact
# rules below don't know does.
_GERMAN_SPOKEN_EDIT = re.compile(
    r"^\s*(?:bitte\s+)?(?:bearbeite?\s+das|das\s+bearbeiten)"
    r"\b(?P<pause>[\s]*[,.:;!-])?\s*(?P<rest>.*?)\s*$", re.IGNORECASE | re.DOTALL)
_GERMAN_EDIT_WORDS = frozenset({
    "mach", "mache", "ändere", "änder", "schreib", "schreibe", "entferne", "entfern", "lösche",
    "lösch", "füge", "ersetze", "ersetz", "kürze", "kürz", "übersetze", "übersetz",
    "korrigiere", "korrigier", "formuliere", "formulier", "setze", "setz", "nimm", "verwandle",
    "wandle", "bitte", "kannst", "könntest"})
_GERMAN_CAN_YOU = ("kannst du", "könntest du", "können sie", "könnten sie")


def _spoken_edits(lang: str):
    """How "edit that, ..." is said in *lang*, then in English: the pattern,
    the words a change starts with, how one is asked for, and what ends a
    word."""
    if lang == "de":
        yield _GERMAN_SPOKEN_EDIT, _GERMAN_EDIT_WORDS, _GERMAN_CAN_YOU, r"\s"
    elif language := SAID_COMMANDS.get(lang):
        # Its verb may have a pronoun joined on: "rends-le plus court".
        yield language.spoken_edit, language.change_words, language.asking_words, r"[\s-]"
    yield _SPOKEN_EDIT, _EDIT_WORDS, _CAN_YOU, r"\s"


def _starts_with(said: str, starts) -> bool:
    """Whether *said* starts with one of *starts*, words in lower case."""
    said = " ".join(re.findall(r"\w+", said.lower())) + " "
    return any(said.startswith(f"{start} ") for start in starts)


def _asked(raw: str, rest: str, lang: str) -> bool:
    """Whether *rest*, what follows "edit that" in *raw*, asks or quotes
    instead of saying a change: what the editing key refuses
    (named_or_asked), any other question ("Make it shorter?") and "¿borra
    todo" with its "?" lost. A request for one, its "?" at the end ("can
    you make it shorter?"), is a change (_requested)."""
    if named_or_asked(rest, lang):
        return True
    if "?" not in raw and "¿" not in raw:
        return False
    return "?" in raw.rstrip(" .!?") or not _requested(rest, lang)


def named_or_asked(instruction: str, lang: str) -> bool:
    """Whether *instruction* names a change or asks about cutting text
    rather than asking for it, so no key, rule or AI acts on it: a quote
    anywhere but around the words a removal takes out ("remove the word
    «please»") names one ("make the title say “Hi”", «delete everything»),
    and a deletion or removal said as a question asks about one ("Delete
    everything?", "Can you delete this?", "¿Quita la palabra prueba?"):
    cutting text is never a guess."""
    removed = _words_to_remove(instruction, _said(instruction, lang), lang)
    if undo.QUOTE.search(_without_quoted(instruction, removed)):
        return True
    return bool(re.search("[?¿]", instruction)) and bool(
        removed or is_delete(undo.EDGES.sub("", instruction), lang))


def _without_quoted(instruction: str, removed) -> str:
    """*instruction* without the words *removed* in their quotes, the words a
    removal takes out: "remove the word" alone of "remove the word «x»".
    They are matched word by word, as *removed* comes tidied ("«hello,
    world»" made "«hello world»")."""
    words = re.findall(r"\w+", removed or "")
    if not words:
        return instruction
    said = r"\W+".join(map(re.escape, words))
    return re.sub(rf"[{undo.QUOTE_MARKS}]\W*?{said}\W*?[{undo.QUOTE_MARKS}]", " ", instruction,
                  count=1, flags=re.IGNORECASE)


def _requested(instruction: str, lang: str) -> bool:
    """Whether *instruction* asks for a change, after any "please": "can you
    make it shorter?", "please could you...", "¿puedes acortarlo?"."""
    language = SAID_COMMANDS.get(lang)
    said = re.sub(r"^\W*please\b\W*", "", instruction, flags=re.IGNORECASE)
    said = language.without_please(said) if language else said
    return any(_starts_with(said, can_you) for _, _, can_you, _ in _spoken_edits(lang))


def asked_instead(said: str, lang: str = "en") -> bool:
    """Whether *said*, the phrase after "edit that" and a pause, asks or
    quotes instead of saying the change, read as the rest of "edit that,
    ..." is in any of the languages: then it's typed, and nothing edited."""
    return _asked(said, said, lang)


def _without_please(rest: str, lang: str) -> str:
    """*rest* without the "please" of the command language *lang*, unless
    it is the word a removal takes out ("quita la expresión por favor",
    "remove the word porfa"): then without a "please" before it alone."""
    language = SAID_COMMANDS.get(lang)
    if not language:
        return rest
    bare = language.without_please(rest)
    # The end held back, so that only a "please" before the words goes.
    after_please = language.without_please(f"{rest} \0").removesuffix(" \0")
    if _words_to_remove(after_please, _said(after_please, lang), lang) \
            and not _words_to_remove(bare, _said(bare, lang), lang):
        return after_please
    return bare


def spoken_edit(raw: str, lang: str = "en"):
    """The instruction in "edit that, make it shorter": "make it shorter";
    "" for "edit that" alone (the next phrase says what); None when the
    dictation doesn't start with "edit that", or what follows it reads as
    a sentence ("edit that file") or a question. With another *lang*, its own
    words for it too ("bearbeite das, ..."). A tone said alone ("make that
    formal") gives its instruction ("make this more formal"), as "edit that,
    make it more formal" would."""
    raw = raw or ""
    language = SAID_COMMANDS.get(lang)
    for pattern, words, _, word_end in _spoken_edits(lang):
        m = pattern.match(raw)
        if m is None:
            continue
        if _asked(raw, m.group("rest"), lang):
            return None
        rest = _without_please(m.group("rest"), lang)
        if not rest or m.group("pause"):
            return rest
        first = re.sub(r"[^\w]", "", re.split(word_end, rest)[0].lower())
        exact = language and language.edit_command(rest)
        return rest if exact or first in words else None
    alone = _TONE_ALONE.match(raw)
    return _TONES[alone.group("tone").lower()] if alone else None


# --- "..., make that formal" at the end of a dictation ----------------------------------

# A tone said as the last words of a dictation rewrites the rest before it is
# typed. A fixed list of tones, never "make that <anything>": "meet at three,
# make that four" is a self-correction. Each maps to the wording the AI's
# examples and Help already use. The phrase must follow a comma or sentence
# end, so "let's make that formal" stays a sentence.
_TONES = {
    "formal": "make this more formal",
    "professional": "make it sound more professional",
    "friendly": "make it friendlier", "friendlier": "make it friendlier",
    "casual": "make it more casual",
    "polite": "make this more polite", "politer": "make this more polite",
}
# What the AI is asked for a tone: such a rewrite, by either path (before
# typing, or "edit that" on the text on screen), must pass restyle_keeps_facts.
TONE_INSTRUCTIONS = frozenset(_TONES.values())
_TONE = (r"make\s+that\s+(?:sound\s+)?(?:a\s+(?:bit|little)\s+)?(?:more\s+)?"
         rf"(?P<tone>{'|'.join(_TONES)})\s*[.!]*\s*$")       # "make that formal?" asks
_TONE_AT_END = re.compile(
    r"^(?P<message>.*?\w.*?)(?P<pause>[,;:]|[.!?]|\s[-–—])\s+" + _TONE,
    re.IGNORECASE | re.DOTALL)
# A correction cue alone just before the tone: "casual. No, make that formal",
# "casual, wait, make that formal". After a word ("the answer is no") it's
# part of the message.
_BARE_CUE = re.compile(r"(?:^|[.!?,;:]|\s[-\u2013\u2014])\s*(?:oh\s+)?(?:no|wait|actually|sorry)"
                       r"(?:,?\s+(?:no|wait|actually))?\s*$", re.IGNORECASE)
# Said alone, right after a dictation, it changes what was just typed, as
# "edit that, make it more formal" does (spoken_edit).
_TONE_ALONE = re.compile(r"^\s*" + _TONE, re.IGNORECASE)


def tone_at_end(raw: str):
    """(the message, the AI's instruction) for a dictation ending in a tone
    ("Tell him Thursday, make that formal." gives "Tell him Thursday" and
    "make this more formal"); None when it doesn't end in one. A sentence end
    before the phrase stays with the message, a comma or dash doesn't. Nor
    right after a self-correction: "the dress code is casual, no wait, make
    that formal" corrects "casual", and a formal rewrite would say the
    opposite. The pause goes with the message for that check ("casual.
    Actually, make that formal"), and a bare "No," or "wait," before the
    phrase counts too; one earlier ("no wait times this week") doesn't."""
    m = _TONE_AT_END.match(raw or "")
    if (m is None or ends_with_correction(m.group("message") + m.group("pause"))
            or _BARE_CUE.search(m.group("message"))):
        return None
    message = m.group("message").rstrip()
    if m.group("pause") in ".!?":
        message += m.group("pause")
    return message, _TONES[m.group("tone").lower()]


_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}\b)")
# A number as written: its sign, and its decimals (a German "1,50" too), time
# or date parts. Thousands' commas are gone by then (_THOUSANDS). "3,40" and
# "3, 40" differ: one amount or two, so a rewrite that respaces it is refused.
_NUMBER = re.compile(r"[-\u2212]?\d+(?:[.,:/]\d+)*")
# A "not" in any spelling the engine writes, "don't" and "dont" alike, and
# the words a formal rewrite puts in its place ("We can't" is "We are unable
# to"). Those of the other languages a tone rewrites too, counted whatever
# the languages set ("Ich kann nicht kommen" made "Ich kann kommen"): German,
# Spanish, French, Italian, Portuguese, Dutch, Bulgarian and Russian. None is
# a common English word; "non" before a hyphen is English's prefix
# ("non-profit"), not counted. A language that says "not" twice in one
# sentence (Spanish "no viene nadie", French "il ne dit jamais rien") counts
# both, so a rewrite that says it once is refused: a fair rewrite lost, never
# a "not" dropped.
# A word that is a "not" in one language and not in another (Italian "mai"
# and German "Mai", French "pas" and Dutch "pas", "only") errs the same safe
# way: a rewrite that drops it is refused.
_NEGATION = re.compile(
    r"\b(?:not|never|no|none|nothing|nobody|cannot|neither|nor"
    r"|unable|unavailable|unwilling"
    r"|nicht|nichts|nie|niemals|niemand(?:en|em)?|kein(?:e|en|em|er|es)?|weder"
    r"|keinesfalls|keineswegs|nirgends|nirgendwo"
    r"|nunca|nada|nadie|jamás|tampoco|ningun(?:[oa]s?)?|ningún"
    r"|pas|jamais|rien|aucun(?:e|s|es)?"
    r"|mai|niente|nulla|nessun[oa]?"
    r"|não|nenhuma?|ninguém"
    r"|niet|nooit|geen|niets|nergens"
    r"|не|ни|нет|никогда|нельзя|ничего|никто|нигде|никак|никога|нищо|никой|няма|недей)\b"
    rf"|\bnon\b(?![-\u2010\u2011])|\b(?:{undo.NOT_JOINED_ON})\b",
    re.IGNORECASE)


def _numbers(text: str) -> collections.Counter:
    """The numbers in *text*, counted, spoken ones as digits: "1,500" is 1500,
    "$1.50" stays 1.50 and "1,50" 1,50, "-5" keeps its sign, "ten" is 10."""
    from tuxtalk.text.spoken_numbers import to_digits
    plain = _THOUSANDS.sub("", to_digits(text, "en")).replace("\u2212", "-")
    return collections.Counter(_NUMBER.findall(plain))


# An amount of time: "a week", "an hour", "two days" ("2 days" once the
# number words are digits). "A week" has no number to catch, and "a week
# late" made friendlier came back "a bit late".
_DURATION = re.compile(r"\b(an?|one|\d+(?:[.,]\d+)?)\s+"
                       r"(second|minute|hour|day|week|fortnight|month|year)s?\b", re.IGNORECASE)


def _durations(text: str, written_only: bool = False) -> collections.Counter:
    """The amounts of time in *text*, counted as (how many, unit): "a week"
    and "one week" are both ("1", "week"). *written_only*: only those whose
    amount is a number, which _numbers counts too ("one week", not "a week")."""
    from tuxtalk.text.spoken_numbers import to_digits
    return collections.Counter(
        ("1" if amount.lower() in ("a", "an", "one") else amount, unit.lower())
        for amount, unit in _DURATION.findall(to_digits(text, "en"))
        if not (written_only and amount.lower() in ("a", "an")))


# A formal rewrite often closes with "please don't hesitate to ask", a "not"
# that changes nothing said, so one the rewrite adds isn't counted. One said
# is ("do not hesitate to cancel" made "please hesitate to cancel" flips it),
# unless the rewrite says "feel free" in its place, which means the same.
_HESITATE = re.compile(r"\b(?:do not|don['\u2019]?t) hesitate\b", re.IGNORECASE)
_FEEL_FREE = re.compile(r"\bfeel free\b", re.IGNORECASE)


def _keeps_negations(before: str, after: str) -> bool:
    """Whether *after* says "not" in any form (_NEGATION) as many times as
    *before*, a "don't hesitate" it adds, or makes "feel free", aside."""
    hesitated = len(_HESITATE.findall(before)) - len(_HESITATE.findall(after))
    freed = len(_FEEL_FREE.findall(after)) - len(_FEEL_FREE.findall(before))
    added = max(0, -hesitated)
    reworded = max(0, min(hesitated, freed))
    return len(_NEGATION.findall(before)) - reworded == len(_NEGATION.findall(after)) - added


def restyle_keeps_facts(before: str, after: str) -> bool:
    """Whether *after*, the AI's rewrite of *before* in another tone, can be
    typed in its place: every number and amount of time kept, as many times
    and as written, and none added but one spelling out an amount of time
    said (a date, a price, a phone number or a delay changed, or "$50" made
    "$50 plus $500", is the harm that matters), as many "not"s as were
    said (one dropped or added flips the meaning), not empty, and not
    padded out to several times the length (made-up details)."""
    if not after.strip() or _numbers(before) - _numbers(after):
        return False
    # A number added only spells out an amount of time said ("a week" as "one
    # week"): written as a number in the rewrite, and no more often than it
    # was said, so "a week and pay $1" or "one week and one week" adds one.
    # Dropped or changed, an amount of time is refused below.
    said = _durations(before)
    spelled = collections.Counter()
    for (amount, unit), times in _durations(after, written_only=True).items():
        spelled[amount] += min(times, said[(amount, unit)])
    if (_numbers(after) - _numbers(before)) - spelled:
        return False
    if _durations(before) - _durations(after):
        return False
    if not _keeps_negations(before, after):
        return False
    return len(after) <= max(3 * len(before), len(before) + 80)


# --- the instruction, tidied ------------------------------------------------------------

def _norm(instruction: str) -> str:
    """Lower case, no closing punctuation, "please" or "can you", single
    spaces."""
    s = " ".join(instruction.lower().replace(",", " ").split())
    s = s.strip(" .!?")
    s = re.sub(r"^(?:please\s+)?(?:(?:can|could) you\s+)?(?:please\s+)?", "", s)
    return re.sub(r"\s+please$", "", s)


def _said(instruction: str, lang: str) -> str:
    """*instruction* tidied (_norm); an edit done in code said in another
    *lang* as the English one it means ("die Kommas entfernen" is "remove
    the commas")."""
    said = _norm(instruction)
    if lang == "de":
        return german_edits.to_english(said) or said
    language = SAID_COMMANDS.get(lang)
    return (language.edit_command(instruction) if language else None) or said


_TARGET = (r"(?:this|it|that|these|everything|all of (?:this|it)|the (?:whole )?(?:text|selection"
           r"|selected text|words?|sentences?|lines?|thing)"
           r"|(?:these|those|each|every) (?:lines?|sentences?))")
# "make this", "change it to", "put everything in", or nothing at all
_LEAD = (r"(?:(?:make|change|turn|convert|put|set|switch|write)\s+"
         rf"(?:{_TARGET}\s+)?(?:(?:to|in|into)\s+)?)?")


def _case_rule(words: str, verbs: str) -> re.Pattern:
    """"make this all caps" and "uppercase this" shapes for one kind of case."""
    return re.compile(rf"^(?:{_LEAD}(?:all\s+)?(?:{words})(?:\s+letters)?"
                      rf"|(?:{verbs})\s+(?:{_TARGET}|all))$")


_UPPER = _case_rule(r"caps|capitals|capital letters|upper ?case|block capitals|caps lock",
                    r"capitali[sz]e|upper ?case")
_LOWER = _case_rule(r"lower ?case|small letters|no capitals|no caps", r"lower ?case")
_TITLE = re.compile(rf"^(?:{_LEAD}title case|capitali[sz]e (?:the first letter of )?"
                    r"(?:each|every|all the) words?)$")

# What "remove the commas" removes. Commas and points between two digits stay:
# 1,250.50 is a number, not punctuation.
_MARKS = {
    "commas": ",", "periods": ".", "full stops": ".", "dots": ".",
    "exclamation points": "!¡", "exclamation marks": "!¡", "question marks": "?¿",
    "semicolons": ";", "colons": ":", "quotes": "\"“”„«»‹›",
    "quotation marks": "\"“”„«»‹›", "apostrophes": "'’",
    "dashes": "-–—", "hyphens": "-–—",
    "brackets": "()[]", "square brackets": "[]", "parentheses": "()",
    "punctuation": ",.!?¡¿;:\"“”„«»‹›–—",
}
# German's single quotes too, ‚so‘, with German commands on: in English ‘ is
# a single quote's opening, whose closing ’ is also the apostrophe, so
# taking ‘ alone would leave half a pair.
_GERMAN_SINGLE_QUOTES = {"quotes": "‚‘", "quotation marks": "‚‘", "punctuation": "‚‘"}
_REMOVE = r"(?:remove|delete|take out|get rid of|drop|strip(?: out)?|lose|cut)"
_FROM = rf"(?:\s+(?:from|in|out of)\s+{_TARGET})?(?:\s+everywhere)?"
_REMOVE_MARKS = re.compile(rf"^{_REMOVE}\s+(?:all\s+)?(?:of\s+)?(?:the\s+)?"
                           rf"({'|'.join(sorted(_MARKS, key=len, reverse=True))}){_FROM}$")
_REMOVE_BULLETS = re.compile(rf"^{_REMOVE}\s+(?:all\s+)?(?:of\s+)?(?:the\s+)?"
                             r"(?:bullets?|bullet points|numbering|list (?:markers|numbers))"
                             rf"{_FROM}$")
# A list line's marker: "- ", "* ", "• ", "2. ", "10) ". Not a German date
# opening the line ("3. Oktober"): the day stays.
_MONTHS = (r"januar|jänner|februar|feber|märz|april|mai|juni|juli|august|september|oktober"
           r"|november|dezember")
_BULLET = re.compile(rf"^(?:[-*\u2022\u2013]|\d+[.)](?!\s+(?i:{_MONTHS})\b))\s+")
_BULLETED = re.compile(rf"^(?:{_LEAD}|add\s+|use\s+)?(?:an?\s+)?"
                       r"(?:bullet(?:ed)?(?: point)?s?(?: list)?"
                       r"|bullet points|list with bullets)$")
_NUMBERED = re.compile(rf"^(?:{_LEAD}(?:an?\s+)?numbered list"
                       rf"|number (?:{_TARGET}|them|the lines|each line)"
                       r"|add numbers|numbered)$")
_INDENT = re.compile(rf"^(?:indent\s+(?:{_TARGET}|them|each line)"
                     r"|add (?:an |some )?indent(?:ation)?"
                     rf"(?:\s+(?:to|in)\s+{_TARGET})?|{_LEAD}indented)$")
_UNINDENT = re.compile(rf"^(?:(?:unindent|outdent|dedent)(?:\s+(?:{_TARGET}|them))?"
                       rf"|{_REMOVE}\s+(?:the\s+|all\s+the\s+)?(?:indent|indents|indentation)"
                       rf"{_FROM})$")
# Four spaces, not a tab: typed out (rather than pasted), Tab moves the focus
# in some apps.
INDENT = "    "
_REMOVE_WORD = re.compile(rf"^{_REMOVE}\s+(?:all\s+)?(?:of\s+)?(?:the\s+|every\s+)?"
                          rf"(?:words?|phrase|term)\s+(.+?){_FROM}$")


# --- doing it ----------------------------------------------------------------------------

def _per_line(text: str, change) -> str:
    """Apply *change* to each line's content, keeping its indentation and the
    line breaks exactly where they were."""
    out = []
    for line in text.split("\n"):
        body = line.lstrip()
        out.append(line[:len(line) - len(body)] + change(body) if body else line)
    return "\n".join(out)


def _tidy(body: str) -> str:
    """Spaces after something was taken out: no doubles, none before
    punctuation, no comma left leading the line or doubled."""
    body = re.sub(r"[ \t]{2,}", " ", body)
    body = re.sub(r" +([,.!?;:])|(?<=[¿¡]) +", r"\1", body)
    body = re.sub(r",(?:\s*,)+", ",", body)
    body = re.sub(r",(?=[.!?;:])", "", body)
    return body.strip().lstrip(",;: ")


def _marks_named(name: str, lang: str) -> str:
    """The marks "remove the *name*" takes out; with *lang* "de" German's
    single quotes are quotes too."""
    return _MARKS[name] + (_GERMAN_SINGLE_QUOTES.get(name, "") if lang == "de" else "")


# In German a day's number ends in a period before its month ("am 3. Oktober"),
# which taking the periods out mustn't take; so does each day of a span
# before it ("3./4. Mai", "3. bis 5. Mai").
_DAY = r"(?:0?[1-9]|[12]\d|3[01])"
_GERMAN_DATE_PERIOD = re.compile(
    rf"(?<!\w){_DAY}(\.)(?=(?:\s*(?:[/–-]|bis|und)\s*{_DAY}\.)*\s*(?i:{_MONTHS})\b)")


def _remove_marks(text: str, marks: str, lang: str) -> str:
    """*text* without the punctuation *marks*, line by line; with *lang* "de"
    a German date keeps its period. The no-break space French sets before a
    mark, or inside «, goes with it, whatever language the edit is said in."""
    cls = re.escape(marks)
    # A mark goes unless it sits between two digits. Dashes become a space, so
    # "well-known" reads "well known" rather than "wellknown".
    pattern = re.compile(rf"(?<!\d)[{cls}]|[{cls}](?!\d)")
    inside = r"|(?<=«)[\u00a0\u202f]" if "«" in marks else ""
    text = re.sub(rf"[\u00a0\u202f](?=[{cls}]){inside}", "", text)
    keep_dates = lang == "de" and "." in marks

    def change(body):
        kept = {m.start(1) for m in _GERMAN_DATE_PERIOD.finditer(body)} if keep_dates else set()
        if all(m.start() in kept for m in pattern.finditer(body)):
            return body                   # a line without the mark stays as it is
        return _tidy(pattern.sub(lambda m: m.group() if m.start() in kept
                                 else " " if m.group() in "-–—" else "", body))
    return _per_line(text, change)


_QUOTE_OR_SPACE = rf"[\s{undo.QUOTE_MARKS}]"


def _remove_phrase(text: str, phrase: str):
    """*text* without *phrase* (whole words, any case): as said, quotes and
    all, when the text has it so ("players’"), else without its quotes, and
    with the text's quotes around it ("Mira «esto» ya" loses «esto»);
    None if it isn't there."""
    said = phrase.strip()
    bare = re.sub(rf"^{_QUOTE_OR_SPACE}+|(?<!{_QUOTE_OR_SPACE}){_QUOTE_OR_SPACE}+$", "", said)
    if not bare:
        return None
    quote, words = f"[{undo.QUOTE_MARKS}]", re.escape(bare)
    ways = [re.escape(said)] if said != bare else []
    ways.append(f"{quote}{words}{quote}|{words}")
    found = (re.compile(rf"(?<!\w)(?:{way})(?!\w)", re.IGNORECASE) for way in ways)
    pattern = next((p for p in found if p.search(text)), None)
    if not pattern:
        return None                       # not there: let the AI make sense of it

    def change(body):
        """*body* without the phrase, with the word that then opens a sentence
        capitalised."""
        if not pattern.search(body):
            return body                   # a line without the phrase stays as it is
        out, pos, capitalise = [], 0, False
        for m in pattern.finditer(body):
            before = body[pos:m.start()]
            if capitalise:
                before, capitalise = _capitalise_first(before)
            out.append(before)
            # The phrase opened a sentence: the word after it opens it now.
            # Only that word: other sentences keep their letters ("iPhone").
            head = "".join(out)
            capitalise = capitalise or (m.group().lstrip(undo.QUOTE_CHARS)[:1].isupper()
                                        and re.search(r"(?:^|[.!?])\s*[¿¡]?$", head) is not None)
            pos = m.end()
        tail = body[pos:]
        if capitalise:
            tail, _ = _capitalise_first(tail)
        out.append(tail)
        return _tidy("".join(out))
    return _per_line(text, change)


def _capitalise_first(segment: str):
    """*segment* with its first letter in upper case, and True when it has
    no letter or digit, so the capital still goes to whatever follows it. A
    sentence that now opens with a number keeps its letters as they were."""
    m = re.search(r"[^\W_]", segment)
    if not m:
        return segment, True
    i = m.start()
    if not segment[i].isalpha():
        return segment, False
    return segment[:i] + segment[i].upper() + segment[i + 1:], False


def _title(body: str) -> str:
    """Title Case: every word's first letter in upper case."""
    # Not after an apostrophe: "don't" must not become "Don'T".
    return re.sub(r"(?<![\w'’])([^\W\d_])", lambda m: m.group(1).upper(), body)


def mechanical_edit(text: str, instruction: str, lang: str = "en"):
    """*text* changed exactly as *instruction* asks, for the jobs done in code,
    or None for everything that goes to the AI; another *lang*'s wording
    counts too."""
    said = _said(instruction, lang)
    if _UPPER.match(said):
        return text.upper()
    if _LOWER.match(said):
        return text.lower()
    if _TITLE.match(said):
        return _per_line(text, _title)
    m = _REMOVE_MARKS.match(said)
    if m:
        return _remove_marks(text, _marks_named(m.group(1), lang), lang)
    lines = [line for line in text.split("\n") if line.strip()]
    # A list of lines is made exactly. One paragraph into points needs the AI,
    # which decides where the points are.
    if len(lines) > 1 and _BULLETED.match(said):
        return _per_line(text, lambda body: "- " + _BULLET.sub("", body))
    if len(lines) > 1 and _NUMBERED.match(said):
        count = iter(range(1, len(lines) + 1))
        return _per_line(text, lambda body: f"{next(count)}. " + _BULLET.sub("", body))
    if _INDENT.match(said):
        return "\n".join(INDENT + line if line.strip() else line for line in text.split("\n"))
    if _UNINDENT.match(said):
        return "\n".join(_one_level_less(line) for line in text.split("\n"))
    if _REMOVE_BULLETS.match(said):
        return _per_line(text, lambda body: _BULLET.sub("", body))
    if words := _words_to_remove(instruction, said, lang):
        return _remove_phrase(text, words)
    return None


def _words_to_remove(instruction: str, said: str, lang: str):
    """What "remove the word testing" (*said*, as _said made it) takes out,
    or None; in another *lang* the words of "das Wort Test entfernen", found
    in *instruction* as said, so none of them is read as a command."""
    if lang == "de":
        words = german_edits.word_to_remove(_norm(instruction))
    else:
        language = SAID_COMMANDS.get(lang)
        words = language.word_to_remove(instruction) if language else None
    if words:
        return words
    m = _REMOVE_WORD.match(said)
    return m.group(1) if m else None


def _one_level_less(line: str) -> str:
    """*line* with one indent taken off: a tab, or up to INDENT's spaces."""
    if line.startswith("\t"):
        return line[1:]
    return line[min(len(INDENT), len(line) - len(line.lstrip(" "))):]


# Not "cut": people expect a cut to land on the clipboard.
_DELETE = re.compile(rf"^(?:delete|remove|erase|clear|get rid of|take out)\s+"
                     rf"(?:{_TARGET}|all|it all|all of that)$")


def is_delete(instruction: str, lang: str = "en") -> bool:
    """"Delete this" ("das löschen" in German): the selection goes,
    with the Delete key. Sent to the AI, it can come back as "None.", which
    would replace the text."""
    return bool(_DELETE.match(_said(instruction, lang)))


# --- formatting --------------------------------------------------------------------------

CANT_FORMAT = "cant_format"

_SHORTCUTS = {"bold": "bold", "bolded": "bold", "italic": "italic", "italics": "italic",
              "italicize": "italic", "italicise": "italic", "italicized": "italic",
              "italicised": "italic", "underline": "underline", "underlined": "underline"}
_CANT = {"font", "fonts", "typeface", "size", "bigger", "larger", "smaller", "tiny", "huge",
         "color", "colour", "colors", "colours", "highlight", "highlighted", "strikethrough",
         "center", "centre", "centered", "centred", "align", "justify", "superscript",
         "subscript"}
# Words that leave a formatting request a formatting request. Anything else
# ("make this sound bold and confident") means it's about the wording.
_FILLER = {"make", "this", "it", "that", "these", "the", "text", "selection", "selected",
           "word", "words", "all", "everything", "in", "into", "to", "put", "turn", "set",
           "change", "and", "a", "an", "style", "letters", "be", "of", "whole", "thing",
           "font", "type", "please", "point", "pt"}
# One colour is a colour to make the text ("make this red"); two are words to
# swap ("change red to blue"), which is about the wording.
_COLOURS = {"red", "blue", "green", "yellow", "orange", "purple", "black", "white", "gray",
            "grey", "pink", "brown"}


def formatting(instruction: str, lang: str = "en"):
    """None for an instruction about the words. Otherwise the shortcut kinds
    asked for, in order (["bold", "italic"]), or CANT_FORMAT for formatting no
    shortcut does (font, size, colour); another *lang*'s words for both
    count too ("fett", "kursiv", "mach das rot")."""
    said = _said(instruction, lang)
    said = re.sub(r"\b(?:strike ?through|strike ?out|cross(?:ed)? out)\b", "strikethrough", said)
    said = re.sub(r"\b(\d+)\s*-?\s*(?:pt|points?)\b", r"\1 point", said)     # "14pt", "14-point"
    words = said.split()
    keys = [_SHORTCUTS[w] for w in words if w in _SHORTCUTS]
    cant = [w for w in words if w in _CANT]
    colours = [w for w in words if w in _COLOURS]
    if len(colours) == 1:
        cant += colours
    if "point" in words and any(w.isdigit() for w in words):
        cant.append("point")                        # a font size: "make it 14 point"
    if not keys and not cant:
        return None
    leftover = [w for w in words if w not in _SHORTCUTS and w not in _CANT
                and w not in _FILLER and w not in _COLOURS and not w.isdigit()]
    if leftover:
        return None
    if cant:
        return CANT_FORMAT
    return list(dict.fromkeys(keys))


# --- two changes at once --------------------------------------------------------------

# Words a change starts with. A piece of an instruction is a change of its own
# only if it starts with one, so "make it shorter and simpler" stays one
# instruction ("simpler" is no command) while "make it formal and remove the
# commas" is two.
_COMMANDS = frozenset("""
    make change turn convert put set switch write rewrite reword rephrase remove
    delete take get drop strip lose cut add use insert capitalize capitalise
    uppercase lowercase fix correct translate shorten expand lengthen simplify
    replace swap sort number indent unindent outdent dedent join combine merge
    split separate summarize summarise spell keep start end begin""".split())
# ", then" / "and then" / "and also" / ", and" / "and" / a bare comma, longest first.
_STEP_BREAK = re.compile(r"\s*(?:,\s*(?:and\s+)?then|\s+and\s+(?:then|also)|,?\s+and|,)\s+",
                         re.IGNORECASE)
# The same in German: ", dann", "und dann", "und auch", "und", a bare comma.
_GERMAN_STEP_BREAK = re.compile(
    r"\s*(?:,\s*(?:und\s+)?dann|\s+und\s+(?:dann|auch)|,?\s+und|,)\s+", re.IGNORECASE)
MAX_STEPS = 3
_QUOTED = re.compile(r"""«[^«»]*»|[“„][^“„”]*[”“]|"[^"]*\"""")


def split_steps(instruction: str, lang: str = "en") -> list:
    """*instruction* as the changes it asks for, in order: "make it formal and
    remove the commas" -> ["make it formal", "remove the commas"]; in
    another *lang* too, "die Kommas entfernen und mach es kürzer".

    Split only where every piece is said as a change (a command word first,
    or German's verb first or last); otherwise, and for more than MAX_STEPS
    pieces, the whole instruction is one step, as before. Bold, italics and
    Delete press keys in the app, which can't follow a rewrite that's typed
    in afterwards, so an instruction holding one of those stays whole too."""
    text = instruction.strip().rstrip(".!?")
    steps = []
    if lang == "de":
        steps = _split(text, _GERMAN_STEP_BREAK, german_edits.is_change, lang)
    elif language := SAID_COMMANDS.get(lang):
        steps = _split(text, language.step_break, language.is_change, lang)
    # English is understood with another language's commands on, so its split
    # is tried too.
    return steps or _split(text, _STEP_BREAK, _is_change, lang) or [instruction.strip()]


def _is_change(said: str) -> bool:
    """Whether *said* (_norm) starts with a word a change starts with."""
    return said.partition(" ")[0] in _COMMANDS


def _split(text, step_break, is_change, lang):
    """*text* split at *step_break* where *is_change* says every piece is a
    change (split_steps); [] where one isn't. Never inside quotes: «come and
    remove the commas» can be words to take out."""
    quoted = [m.span() for m in _QUOTED.finditer(text)]
    pieces, start = [], 0
    for m in step_break.finditer(text):
        if not any(first < m.start() < last for first, last in quoted):
            pieces.append(text[start:m.start()])
            start = m.end()
    pieces = [p.strip() for p in (*pieces, text[start:]) if p.strip()]
    if not 1 < len(pieces) <= MAX_STEPS:
        return []
    for piece in pieces:
        if not is_change(_norm(piece)) or is_delete(piece, lang) or formatting(piece, lang):
            return []
    return pieces


# --- which edits may change the lines -----------------------------------------------------

_RELAYOUT = re.compile(
    r"\b(?:lists?|bulleted|numbered|join|combine|merge|one line|single line|paragraphs?"
    r"|shorten|shorter|summar\w*|condense|e-?mail|letter|split|separate|sentences|sort"
    r"|alphabeti\w*|reorder|poem|haiku|into|table|outline"
    # The same in German ("mach es kürzer", "als Liste").
    r"|liste|aufzählung|nummeriert\w*|zusammen\w*|verbinde\w*|eine zeile|absätze?"
    r"|kürzer|kürze\w*|brief|aufteile\w*|trenne\w*|sätze|sortier\w*"
    r"|alphabetisch\w*|gedicht|tabelle|gliederung)\b")


def keeps_lines(instruction: str, lang: str = "en") -> bool:
    """Whether the edit should come back with the selection's lines: false
    for edits that lay the text out anew (lists, joining, shortening), said
    in English, German or *lang*."""
    said = _norm(instruction)
    language = SAID_COMMANDS.get(lang)
    return not (_RELAYOUT.search(said) or (language and language.new_layout.search(said)))
