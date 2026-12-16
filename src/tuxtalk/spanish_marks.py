"""
Spanish voice commands for normalize (command language "es"), a first try.
Built without a Spanish speaker yet (Discussion #60 asks for one): the
marks and line breaks only. Each Spanish phrase is turned into the English
words for it, so the English rules do the rest (the engine's pause marks,
spacing, quotes); ¿ and ¡, which English hasn't, go in as they are. First
the cases where the word is just a word are held as said: "una coma",
"que coma" (the verb), "en coma", "a las tres en punto", "punto de vista",
"ganamos por dos puntos", "el guion de la película".
"""
import re

_ES_MARK = (r"coma|punto(?:\s+y\s+(?:coma|aparte|seguido)|\s+final)?|dos\s+puntos|gui[oó]n|"
            r"nuev[oa]\s+(?:l[ií]nea|p[aá]rrafo)|salto\s+de\s+l[ií]nea|puntos\s+suspensivos")
_ES_DETERMINER = (r"un|una|el|la|los|las|este|esta|ese|esa|aquel|aquella|cada|otro|otra|"
                  r"ning[uú]n|ninguna|alg[uú]n|alguna|sin|con|mi|tu|su|nuestro|nuestra|al|del|"
                  r"cierto|cierta|buen|gran|primer|[uú]ltimo|[uú]ltima|mismo|misma")
# Every mark phrase "la palabra" can type as words, the opening and closing ones too.
_ES_LITERAL_MARK = (_ES_MARK + r"|(?:abre|cierra)\s+(?:interrogaci[oó]n|exclamaci[oó]n|comillas|"
                    r"par[eé]ntesis)|signo\s+de\s+(?:interrogaci[oó]n|exclamaci[oó]n)")
# "literal coma" types the word, without "literal"; "la palabra coma" keeps
# "la palabra", which is part of what was said.
_RE_SPANISH_LITERAL = re.compile(rf"(?:\bliteral,?\s+|(\bla\s+palabra\s+))"
                                 rf"({_ES_LITERAL_MARK})\b", re.IGNORECASE)
_SPANISH_HOLD = [re.compile(pattern, re.IGNORECASE) for pattern in (
    rf"(\b(?:{_ES_DETERMINER})\s+)({_ES_MARK})\b",
    # "coma" the verb ("que coma", "no se lo coma") and the medical word.
    r"(\b(?:que|no|se|lo|le|les|me|te|nos|en|de)\s+)(coma)\b",
    r"(\b(?:en|a|hasta)\s+)(punto)\b",
    r"()(punto(?:\s+final)?)(?=\s+(?:de|por|a)\b)",
    r"(\b(?:por|de|los|unos|sus|mis|tus|con|sin|a|en|hay|y|o)\s+)(dos\s+puntos)\b",
    r"()(dos\s+puntos)(?=\s+(?:de|m[aá]s|menos|por)\b)",
    r"()(gui[oó]n|nuev[oa]\s+(?:l[ií]nea|p[aá]rrafo))(?=\s+(?:de|del)\b)",
)]
# "juan arroba gmail punto com": an address, not a full stop. Each ending is
# one the English rules know as one (normalize._EMAIL_TLDS_ALL), or the address is
# taken apart again after ("Juan@gmail. Info.").
_ES_ENDINGS = r"com|es|org|net|mx|ar|co|cl|pe|io|edu|info|dev"
_RE_SPANISH_ADDRESS = re.compile(
    rf"\b(\w[\w.]*)\s+arroba\s+(\w+)\s+punto\s+({_ES_ENDINGS})\b", re.IGNORECASE)
# Without "arroba", "es" ends an address only at the end of what's said:
# "Ya terminé punto es hora de irnos" is a full stop and a sentence.
_RE_SPANISH_DOT_DOMAIN = re.compile(
    rf"\b(\w+)\s+punto\s+((?!es\b)(?:{_ES_ENDINGS})\b|es\b(?=[\s.,;:!?]*$))",
    re.IGNORECASE)
# Spanish phrase -> what the English rules read; longest first.
SPANISH_QUOTES = [(re.compile(r"\babre\s+comillas\b", re.IGNORECASE), "open quote"),
                  (re.compile(r"\bcierra\s+comillas\b", re.IGNORECASE), "close quote")]
SPANISH_TO_ENGLISH = [(re.compile(rf"\b{said}\b", re.IGNORECASE), english) for said, english in (
    (r"punto\s+y\s+aparte", "period new paragraph"), (r"punto\s+y\s+seguido", "period"),
    (r"punto\s+y\s+coma", "semicolon"), (r"punto\s+final", "period"),
    (r"puntos\s+suspensivos", "ellipsis"), (r"dos\s+puntos", "colon"),
    (r"(?:signo\s+de|cierra)\s+interrogaci[oó]n", "question mark"),
    (r"(?:signo\s+de|cierra)\s+exclamaci[oó]n", "exclamation point"),
    (r"abre\s+interrogaci[oó]n", "¿"), (r"abre\s+exclamaci[oó]n", "¡"),
    (r"abre\s+par[eé]ntesis", "open parenthesis"), (r"cierra\s+par[eé]ntesis", "close parenthesis"),
    (r"nueva\s+l[ií]nea|salto\s+de\s+l[ií]nea", "new line"),
    (r"nuevo\s+p[aá]rrafo", "new paragraph"),
    (r"gui[oó]n", "hyphen"), (r"coma", "comma"), (r"punto", "period"),
)]


def _hold(m: re.Match) -> str:
    """The word or words *m* matched held as said, after what its first group
    kept ("la palabra"; "literal" isn't kept): normalize's
    _restore_protected_words gives back what's between "__LITES_" and "__"."""
    return (m.group(1) or "") + "__LITES_" + "_".join(m.group(2).split()) + "__"


def join_spanish_addresses(text: str) -> str:
    """*text* with its spoken Spanish addresses written: "juan arroba gmail
    punto com" is juan@gmail.com, "google punto com" google.com."""
    text = _RE_SPANISH_ADDRESS.sub(r"\1@\2.\3", text)
    return _RE_SPANISH_DOT_DOMAIN.sub(r"\1.\2", text)


def held_and_quoted(text: str) -> str:
    """*text* with what "literal" or "la palabra" types held as said, its
    addresses joined, and "abre comillas" and "cierra comillas" as English
    says them, so normalize keeps a quotation's words as it does English's."""
    text = _RE_SPANISH_LITERAL.sub(_hold, join_spanish_addresses(text))
    for pattern, english in SPANISH_QUOTES:
        text = pattern.sub(english, text)
    return text


def to_english(text: str) -> str:
    """*text*, outside a quotation, with its Spanish marks and breaks said
    as English command words, the ones that are only words held first."""
    for pattern in _SPANISH_HOLD:
        text = pattern.sub(_hold, text)
    for pattern, english in SPANISH_TO_ENGLISH:
        text = pattern.sub(english, text)
    return text
