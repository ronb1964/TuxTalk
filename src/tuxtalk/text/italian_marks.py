"""
Italian voice commands for normalize (command language "it"), a first try,
written without an Italian speaker yet: the marks and line breaks, read as
the English words for them (said_marks). The cases where the word is just
a word are held as said: "una virgola", "tre virgola cinque" (a decimal),
"punto di vista", "mettere a punto", "alle tre in punto", "a capo del
progetto", "abbiamo vinto per due punti".
"""
import re

from tuxtalk.text.said_marks import MarkWords, address_joiner, phrases

# "trattino basso" is the underscore, in an address.
_IT_UNDERSCORE = r"trattino\s+basso"
_IT_HYPHEN = r"trattino(?!\s+basso\b)"
_IT_MARK = (r"virgola|punto(?:\s+e\s+virgola|\s+(?:interrogativo|esclamativo)|\s+di\s+domanda|"
            rf"\s+(?:e\s+)?a\s+capo)?|due\s+punti|punt(?:in)?i\s+di\s+sospensione|{_IT_HYPHEN}|"
            r"nuov[oa]\s+(?:riga|paragrafo)|a\s+capo")
_IT_DETERMINER = (r"il|lo|la|i|gli|le|un|uno|una|questo|questa|quel|quello|quella|ogni|"
                  r"nessun|nessuna|del|dello|della|al|allo|alla|nel|nella|sul|sulla|mio|mia|"
                  r"tuo|tua|suo|sua|nostro|nostra|vostro|vostra|qualche|senza|con")
# Words that end many a sentence ("È lo stesso punto"): before a mark word
# they hold it only after a determiner ("un buon punto", "un certo punto").
_IT_ADJECTIVE = r"buon|bel|primo|ultimo|ultima|stesso|stessa|solo|altro|altra|certo|piccolo"
# An article elided before an adjective's vowel: "l'ultimo punto", "un'altra virgola".
_IT_ELIDED = r"(?:l|un|dell|all|nell|sull|quest|quell)['’]"
_IT_NUMBER = (r"zero|uno|una|due|tre|quattro|cinque|sei|sette|otto|nove|dieci|undici|dodici|"
              r"venti|trenta|quaranta|cinquanta|sessanta|settanta|ottanta|novanta|cento|mille")
# Every mark phrase "la parola" can type as words, the opening and closing ones too.
_IT_LITERAL_MARK = (_IT_MARK + rf"|{_IT_UNDERSCORE}|(?:apri|chiudi)\s+(?:la\s+parentesi|"
                    r"le\s+virgolette|parentesi|virgolette)")
# "literal virgola" types the word, without "literal" (an Italian engine
# may write "letterale"); "la parola virgola" keeps "la parola", which is
# part of what was said.
_RE_ITALIAN_LITERAL = re.compile(rf"(?:\b(?:literal|letterale),?\s+|(\bla\s+parola\s+))"
                                 rf"({_IT_LITERAL_MARK})\b", re.IGNORECASE)
_ITALIAN_HOLD = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    # "uno virgola due" is a number, left to the decimal rule below.
    rf"(\b(?!(?:un|uno|una)\s+virgola\s+(?:{_IT_NUMBER}|\d+)\b)(?:(?:{_IT_DETERMINER})\s+"
    rf"(?:(?:{_IT_ADJECTIVE})\s+)?|{_IT_ELIDED}(?:{_IT_ADJECTIVE})\s+))({_IT_MARK})\b",
    # A decimal said in words: "tre virgola cinque"; a whole number word
    # after it, and not in a chain ("uno virgola due virgola tre"), a list.
    rf"(?<!\bvirgola\s)(\b(?:{_IT_NUMBER})\s+)(virgola)"
    rf"(?=\s+(?:{_IT_NUMBER}|\d+)\b(?!\s+virgola\s+(?:{_IT_NUMBER}|\d+)\b))",
    r"(\b(?:a|in|di)\s+)(punto)\b",
    r"()(punto)(?=\s+(?:di(?!\s+domanda\b)|del|della|dello|dei|degli|delle|per|in\s+comune)\b)",
    r"(\b(?:per|di|con|da|e|o|ha|hanno|abbiamo|ho|hai|segnato|vinto|perso|che)\s+)"
    r"(due\s+punti)\b",
    r"()(due\s+punti)(?=\s+(?:di|in|su|per|più|meno)\b)",
    # "è a capo del progetto" is its head.
    r"()(a\s+capo)(?=\s+(?:di|del|della|dello|dei|degli|delle|dell['’]))",
    r"()(nuov[oa]\s+(?:riga|paragrafo)|trattino)(?=\s+(?:di|del|della)\b)",
    # "Non ci vado punto e basta": the end of an argument, said as one.
    r"()(punto)(?=\s+e\s+basta[\s.!?,]*$)",
))
ITALIAN = MarkWords(
    literal=_RE_ITALIAN_LITERAL,
    hold=_ITALIAN_HOLD,
    quotes=phrases(((r"apri\s+(?:le\s+)?virgolette", "open quote"),
                    (r"chiudi\s+(?:le\s+)?virgolette", "close quote"))),
    to_english=phrases((
        # A decimal said with digits: "3 virgola 5" is 3,5.
        (r"(?<=\d)\s+virgola\s+(?=\d)", ","),
        (r"punto\s+(?:e\s+)?a\s+capo", "full stop new line"),
        (r"punto\s+e\s+virgola", "semicolon"),
        (r"punto\s+interrogativo|punto\s+di\s+domanda", "question mark"),
        (r"punto\s+esclamativo", "exclamation mark"),
        (r"punt(?:in)?i\s+di\s+sospensione", "ellipsis"), (r"due\s+punti", "colon"),
        (r"apri\s+(?:la\s+)?parentesi", "open parenthesis"),
        (r"chiudi\s+(?:la\s+)?parentesi", "close parenthesis"),
        (r"nuovo\s+paragrafo", "new paragraph"), (r"a\s+capo|nuova\s+riga", "new line"),
        (_IT_HYPHEN, "hyphen"), (r"virgola", "comma"), (r"punto", "full stop"),
    )),
    # "mario chiocciola gmail punto it": an address, not a full stop. "io" is
    # also "I", so it ends an address only at the end.
    join_addresses=address_joiner("chiocciola", "punto",
                                  {"-": _IT_HYPHEN, "_": _IT_UNDERSCORE},
                                  rf"{_IT_DETERMINER}|literal|letterale",
                                  r"com|it|org|net|eu|ch|io|edu|info|dev", "io"),
)
