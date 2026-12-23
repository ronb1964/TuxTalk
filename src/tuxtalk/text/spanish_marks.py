"""
Spanish voice commands for normalize (command language "es"), a first try.
Built without a Spanish speaker yet (Discussion #60 asks for one): the
marks and line breaks only, read as the English words for them
(said_marks); ¿ and ¡, which English hasn't, go in as they are. The
cases where the word is just a word are held as said: "una coma",
"que coma" (the verb), "en coma", "a las tres en punto", "punto de vista",
"ganamos por dos puntos", "el guion de la película".
"""
import re

from tuxtalk.text.said_marks import MarkWords, address_joiner, phrases

# "guion bajo" is the underscore, in an address.
_ES_UNDERSCORE = r"gui[oó]n\s+bajo"
_ES_HYPHEN = r"gui[oó]n(?!\s+bajo\b)"
_ES_MARK = (rf"coma|punto(?:\s+y\s+(?:coma|aparte|seguido)|\s+final)?|dos\s+puntos|{_ES_HYPHEN}|"
            r"nuev[oa]\s+(?:l[ií]nea|p[aá]rrafo)|salto\s+de\s+l[ií]nea|puntos\s+suspensivos")
_ES_DETERMINER = (r"un|una|el|la|los|las|este|esta|ese|esa|aquel|aquella|cada|otro|otra|"
                  r"ning[uú]n|ninguna|alg[uú]n|alguna|sin|con|mi|tu|su|nuestro|nuestra|al|del|"
                  r"cierto|cierta")
# Words that end many a sentence ("Es lo mismo punto"): before a mark word
# they hold it only after a determiner ("el mismo punto", "un buen punto").
_ES_ADJECTIVE = r"buen|gran|primer|[uú]ltimo|[uú]ltima|mismo|misma"
_ES_NUMBER = (r"cero|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|"
              r"trece|catorce|quince|veinte|treinta|cuarenta|cincuenta|sesenta|setenta|"
              r"ochenta|noventa|cien|ciento|mil")
# Every mark phrase "la palabra" can type as words, the opening and closing ones too.
_ES_LITERAL_MARK = (_ES_MARK + rf"|{_ES_UNDERSCORE}|(?:abre|cierra)\s+(?:interrogaci[oó]n|"
                    r"exclamaci[oó]n|comillas|par[eé]ntesis)|"
                    r"signo\s+de\s+(?:interrogaci[oó]n|exclamaci[oó]n)")
# "literal coma" types the word, without "literal"; "la palabra coma" keeps
# "la palabra", which is part of what was said.
_RE_SPANISH_LITERAL = re.compile(rf"(?:\bliteral,?\s+|(\bla\s+palabra\s+))"
                                 rf"({_ES_LITERAL_MARK})\b", re.IGNORECASE)
_SPANISH_HOLD = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    rf"(\b(?:{_ES_DETERMINER})\s+(?:(?:{_ES_ADJECTIVE})\s+)?)({_ES_MARK})\b",
    # A decimal said in words: "tres coma cinco"; a whole number word after
    # it ("dos", not "dosis"), and not in a chain ("uno coma dos coma
    # tres"), which is a list.
    rf"(?<!\bcoma\s)(\b(?:{_ES_NUMBER})\s+)(coma)"
    rf"(?=\s+(?:{_ES_NUMBER}|\d+)\b(?!\s+coma\s+(?:{_ES_NUMBER}|\d+)\b))",
    # "coma" the verb ("que coma", "no se lo coma") and the medical word.
    r"(\b(?:que|no|se|lo|le|les|me|te|nos|en|de)\s+)(coma)\b",
    r"(\b(?:en|a|hasta)\s+)(punto)\b",
    r"()(punto(?:\s+final)?)(?=\s+(?:de|por|a)\b)",
    r"(\b(?:por|de|los|unos|sus|mis|tus|con|sin|a|en|hay|y|o)\s+)(dos\s+puntos)\b",
    r"()(dos\s+puntos)(?=\s+(?:de|m[aá]s|menos|por)\b)",
    r"()(gui[oó]n|nuev[oa]\s+(?:l[ií]nea|p[aá]rrafo))(?=\s+(?:de|del)\b)",
))
SPANISH = MarkWords(
    literal=_RE_SPANISH_LITERAL,
    hold=_SPANISH_HOLD,
    quotes=phrases(((r"abre\s+comillas", "open quote"), (r"cierra\s+comillas", "close quote"))),
    to_english=phrases((
        # A decimal said with digits: "3 coma 5" is 3,5.
        (r"(?<=\d)\s+coma\s+(?=\d)", ","),
        (r"punto\s+y\s+aparte", "full stop new paragraph"), (r"punto\s+y\s+seguido", "full stop"),
        (r"punto\s+y\s+coma", "semicolon"), (r"punto\s+final", "full stop"),
        (r"puntos\s+suspensivos", "ellipsis"), (r"dos\s+puntos", "colon"),
        (r"(?:signo\s+de|cierra)\s+interrogaci[oó]n", "question mark"),
        (r"(?:signo\s+de|cierra)\s+exclamaci[oó]n", "exclamation point"),
        (r"abre\s+interrogaci[oó]n", "¿"), (r"abre\s+exclamaci[oó]n", "¡"),
        (r"abre\s+par[eé]ntesis", "open parenthesis"),
        (r"cierra\s+par[eé]ntesis", "close parenthesis"),
        (r"nueva\s+l[ií]nea|salto\s+de\s+l[ií]nea", "new line"),
        (r"nuevo\s+p[aá]rrafo", "new paragraph"),
        (_ES_HYPHEN, "hyphen"), (r"coma", "comma"), (r"punto", "full stop"),
    )),
    # "juan arroba gmail punto com": an address, not a full stop. "es" is also
    # "is": "Ya terminé punto es hora de irnos" is a full stop and a sentence.
    join_addresses=address_joiner("arroba", "punto",
                                  {"-": _ES_HYPHEN, "_": _ES_UNDERSCORE},
                                  rf"{_ES_DETERMINER}|literal",
                                  r"com|es|org|net|mx|ar|co|cl|pe|io|edu|info|dev", "es"),
)
