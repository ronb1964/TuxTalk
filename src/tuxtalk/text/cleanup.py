"""
Dictation cleanup: remove "um"/"uh" and accidental repeated words.

Deterministic rules, no AI and no download: instant, and it only ever
deletes hesitation sounds and exact repeats. Repeats that are usually meant
(numbers, names like "Walla Walla", "had had") are left alone.
Self-corrections ("3, no wait, 4") need to understand the sentence, so those
are handled separately by the optional AI step (ai/cleanup.py).

Runs on the normalized text, after spoken commands have been turned into
punctuation, so an intentional "new line new line" (two line breaks) has
already become markers and is never mistaken for a stutter. A spoken "press
tab" is a real tab character by then, so these rules only ever touch spaces.
"""
import re

from tuxtalk.text.undo import GERMAN_NUMBER_PATTERN

# Hesitation sounds, English and German ("äh", "ähm", "öhm"), Italian's
# "ehm", Russian's "эм" and "ээ", Bulgarian's "ъм" and "ъъ". Deliberately
# narrow: "hmm" is often meant ("Hmm, not sure"), "er" is too close to real
# text, and "you know"/"like" depend on meaning, so none of those are touched.
_FILLER = r"(?:u+m+|u+h+m*|erm|ä+h+m*|ö+h+m*|e+h+m+|э+м+|ээ+|ъ+м+|ъъ+)"

# Words that are correctly doubled in ordinary English: "I know that that is
# true", "she had had enough", "what it is is...", "very very", "so so"; and
# in German, an article after a relative pronoun ("die Frau, die die Zeitung
# liest", "das Kind, das das Buch hat") and "ob sie sie kennt"; in French, the
# reflexive verbs ("nous nous sommes vus", "vous vous trompez") and the "si si"
# that insists on a yes, said in Spanish and Italian too; Dutch's "dat dat"
# as English's "that that", and "was was" ("what it was was", German's "Ich
# weiß nicht, was was kostet"); a yes or a "very" said twice in Portuguese,
# Italian, Bulgarian and Russian ("sim sim", "да да", "очень очень"), and
# Russian's "нет нет" and "так так". Not Portuguese's "o que que": Spanish
# stumbles on its "que" far more often. The AI's corrections
# are held to the same list (correction_safety). It holds whatever the
# language, which can't always be told: a stutter on Spanish's "si" (if) or
# an English "SI SI" stays as said, which beats taking out a word meant twice.
LEGIT_DOUBLES = {"that", "had", "is", "do", "very", "so", "bye", "no", "yeah", "ha", "really",
                 "far", "long", "die", "das", "der", "den", "dem", "sie",
                 "nous", "vous", "si", "sí", "sì", "dat", "was", "sim", "muito", "molto",
                 "да", "нет", "так", "очень", "много"}

# Numbers are read out digit by digit ("five five five", "4 4 7 1"), so a
# repeated number is a phone number or PIN, never a stutter. The AI's
# corrections may not put two of them side by side (correction_safety).
NUMBER_WORDS = {
    "zero", "oh", "one", "two", "three", "four", "five", "six", "seven",
    "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen",
    "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty",
    "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
    "hundred", "thousand", "million", "billion", "point", "double", "triple",
    "null", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun",
    "zehn", "elf", "zwölf", "hundert", "tausend",
    "zéro", "un", "deux", "trois", "quatre", "cinq", "sept", "huit", "neuf", "dix",
    "cent", "mille",
    "cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve",
    "diez", "cien", "mil",
    "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove", "dieci", "cento",
    "um", "uma", "dois", "duas", "três", "quatro", "sete", "oito", "dez", "cem",
    "ноль", "нуль", "один", "одна", "два", "две", "три", "четыре", "пять", "шесть", "семь",
    "восемь", "девять", "десять", "сто", "тысяча",
    "нула", "едно", "един", "една", "четири", "пет", "шест", "седем", "осем", "девет", "десет",
    "хиляда",
}
# German writes its bigger numbers as one word, too many to list.
_RE_GERMAN_NUMBER = re.compile(GERMAN_NUMBER_PATTERN)
# Also an article: French's and Spanish's "un" ("c'est un un problème"),
# Portuguese's "um", Italian's "una" and Bulgarian's "един": repeated, a
# number only beside another number ("cinq un un sept") or said three times
# ("um um um", a code read out), which a stumble rarely is.
_ALSO_AN_ARTICLE = frozenset({"un", "um", "uma", "una", "един", "една", "едно"})


def is_number_word(word: str) -> bool:
    """Whether *word* (lower case) is a number said in words: English or
    German, or a digit, ten, a hundred or a thousand in another language
    TuxTalk has voice commands in."""
    return word in NUMBER_WORDS or bool(_RE_GERMAN_NUMBER.fullmatch(word))

# Pronouns that are capitalized anywhere, so a capital says nothing about them.
_ALWAYS_CAPITAL = {"i", "i'm", "i'll", "i've", "i'd"}

# Words that keep their own comma when a filler after them is removed.
_COMMA_WORDS = {"okay", "ok", "yes", "yeah", "no", "well", "so", "alright", "right",
                "sure", "oh", "hey", "hi", "hello", "thanks", "now", "anyway", "also"}

# A filler with the commas and spaces around it:  ", um,"  "Um, "  " uh "
# One joined to a hyphen or apostrophe is part of a real word ("uh-huh",
# "uh-oh"), and one joined to a slash part of an address's path
# ("example.com/um"), so it stays.
_FILLER_AROUND = r"(?i)(, *)?(?<![-'’/])\b{word}\b(?![-'’/])[,.]? *"
_RE_FILLER = re.compile(_FILLER_AROUND.format(word=_FILLER))
# Where a plain "um" is a word ("um 14 Uhr" in German, "um carro" in
# Portuguese, "um þig" in Icelandic), only a drawn-out "umm" is a hesitation.
# Icelandic counts only as the desktop's language: the pickers don't offer
# it, and Whisper hearing it isn't trusted (language_limit.heard_in).
UM_IS_A_WORD = frozenset({"de", "pt", "is"})
_RE_FILLER_KEEPING_UM = re.compile(_FILLER_AROUND.format(word=rf"(?!um\b){_FILLER}"))


def um_is_a_word(languages) -> bool:
    """Whether a plain "um" is a word in one of *languages* (UM_IS_A_WORD),
    so neither these rules nor the AI may take it out."""
    return bool(languages & UM_IS_A_WORD)

# One to three words repeated immediately with only spaces between them:
# "the the", "will will", "I think I think". A comma between the copies
# ("no, no, no", "again, again") usually means the repeat was deliberate, and
# so does a tab ("total<tab>total" is two fields).
_RE_REPEAT = re.compile(r"(?i)\b((?:[\w']+ +){0,2}[\w']+)(?: +\1\b)+")


def _remove_fillers(text: str, keep_um: bool) -> str:
    """Delete hesitation sounds, with the commas that were only there for them;
    with *keep_um*, not a plain "um", a word in the dictation's language."""
    def repl(m):
        """What one filler match becomes: nothing, a space or the comma that
        was the sentence's own, plus a mark that capitalizes the next word
        when the filler opened the sentence."""
        start = m.start()
        at_line_start = start == 0 or text[:start].endswith(("\xa7", "\n", "\t"))
        # "Um, so we..." -> "So we...": when the filler opened a sentence (it
        # was capitalized), the word that now opens it takes the capital.
        capitalize = m.group(0).lstrip(", ")[:1].isupper()
        # ", uh," inside a sentence: both commas were only there for the
        # filler ("we should, uh, go" -> "we should go"). But after a word
        # like "okay" or "yes" the first comma is real punctuation:
        # "Okay, um, sounds good" -> "Okay, sounds good".
        prev = re.search(r"([\w']+)\W*$", text[:start])
        # A comma before the filler with none after it ("selected, um what")
        # was the sentence's own comma, so it stays too.
        trailing_comma = m.group(0).rstrip().endswith(",")
        keep_comma = bool(m.group(1)) and (
            not trailing_comma or (prev and prev.group(1).lower() in _COMMA_WORDS))
        sep = ", " if keep_comma else ("" if at_line_start else " ")
        return sep + ("\x00" if capitalize else "")
    out = (_RE_FILLER_KEEPING_UM if keep_um else _RE_FILLER).sub(repl, text)
    # \x00 marks "capitalize the next letter"; resolve it now.
    out = re.sub(r"\x00(\s*)(\w)", lambda m: m.group(1) + m.group(2).upper(), out)
    return out.replace("\x00", "")


def _is_name(m) -> bool:
    """A capitalized repeat in mid-sentence is a name ("Walla Walla")."""
    first = m.group(1).split()[0]
    if not first[0].isupper() or first.lower() in _ALWAYS_CAPITAL:
        return False
    before = m.string[:m.start()].rstrip(" \t\"'“‘([{")
    return bool(before) and not before.endswith((".", "?", "!", "…", "\xa7", "\n"))


def _beside_a_number(m) -> bool:
    """Whether the word before or after the repeat *m* is a number."""
    before = m.string[:m.start()].split()[-1:]
    after = m.string[m.end():].split()[:1]
    return any(w[0].isdigit() or is_number_word(w.lower().strip(",.;:!?"))
               for w in before + after)


def _collapse_repeats(text: str) -> str:
    """Collapse accidental repeats, keeping numbers, names and words meant twice."""
    def repl(m):
        phrase = m.group(1)
        if phrase.lower() in LEGIT_DOUBLES:
            return m.group(0)
        words = phrase.lower().split()
        if set(words) <= _ALSO_AN_ARTICLE:
            said_thrice = len(m.group(0).split()) >= 3 * len(words)
            return m.group(0) if said_thrice or _beside_a_number(m) else phrase
        if (any(is_number_word(w) and w not in _ALSO_AN_ARTICLE for w in words)
                or any(c.isdigit() for c in phrase)):
            return m.group(0)
        if _is_name(m):
            return m.group(0)
        return phrase
    return _RE_REPEAT.sub(repl, text)


def _tidy(text: str, original: str) -> str:
    """Fix the spacing, punctuation and capitals the deletions left behind."""
    text = re.sub(r" {2,}", " ", text)
    text = re.sub(r" +([,.!?;:\t])", r"\1", text)         # "word ," -> "word,"
    text = re.sub(r",( *[,.!?;:])", r"\1", text)          # ",." or ",," -> "."
    text = re.sub(r"^[ ,]+", "", text)                      # leading comma/space
    # Keep the original's trailing space (auto-space adds one).
    if original.endswith(" ") and not text.endswith(" "):
        text += " "
    return text


def clean_fillers_and_repeats(text: str, languages=frozenset()) -> str:
    """Remove "um"/"uh" and accidental repeated words from dictated text.
    *languages*: those the dictation may be in (language_limit.possible_languages);
    where "um" is a word in one of them (UM_IS_A_WORD), a plain "um" stays."""
    if not text:
        return text
    cleaned = _collapse_repeats(_remove_fillers(text, um_is_a_word(languages)))
    # Collapsing can make a repeat of its own ("I I think I think" becomes
    # "I think I think"), so once more.
    cleaned = _collapse_repeats(cleaned)
    if cleaned == text:
        return text  # nothing removed, so nothing for _tidy to repair
    return _tidy(cleaned, text)
