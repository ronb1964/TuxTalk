"""
German voice commands for normalize (command language "de"): the mark and
break words, and the cases where one is only a word ("auf den Punkt", "um
Punkt 12 Uhr", "Punkt, Punkt, Komma, Strich"), held as said (hold_words)
and given back with the noun's capital (give_back). normalize's rules turn
the rest into marks, beside English's.
"""
import re

from tuxtalk.text.undo import GERMAN_NUMBER_PATTERN

# The mark words. A German one said as a word is held as a placeholder that
# keeps what was said, its noun capitalised as German writes it ("um punkt
# 12 Uhr" comes back "um Punkt 12 Uhr"); English placeholders give back a
# fixed word instead.
# Said in a real voice, Parakeet can write a compound as two words ("Frage
# Zeichen", "Doppel Punkt"), so these take either. "Strichpunkt",
# "Hochkomma" and "Gedankenstrich" don't: "Strich Punkt", "hoch Komma" and
# "in Gedanken strich sie" are ordinary German.
QUESTION = r"frage\s?zeichen"
EXCLAIM = r"(?:ausrufe?|ausrufungs)\s?zeichen"
COLON = r"doppel\s?punkt"
HYPHEN = r"binde\s?strich"
QUOTES = r"(?:anführungs\s?zeichen|gänsefü(?:ß|ss)chen)"
ELLIPSIS = r"auslassungs\s?punkte"
# Said for an ellipsis too; held as words only whole, after "wörtlich" or
# "das Wort", since each "Punkt" in it is a mark word of its own.
DOTS = r"punkt\s+punkt\s+punkt"
# A "weicher Zeilenumbruch" is Shift+Enter in a word processor, which is
# what TuxTalk's line break types.
NEW_LINE = r"(?:neue\s+zeile|(?:weiche[rn]?\s+)?zeilen\s?umbruch)"
NEW_PARAGRAPH = r"neue[nr]?\s+absatz"
EM_DASH = r"geviert\s?strich"
# At the end it presses Tab (key_commands); mid-sentence it is ordinary German
# ("du könntest Tab drücken, um ..."), so it is a mark word only to be held:
# "wörtlich Tab drücken" types the words.
_TAB = r"tab(?:ulator)?\s+drücken"
# The marks and breaks; with Tab, every word a German command holds as a word.
PUNCTUATION_WORDS = (rf"komma|beistrich|punkt|{QUESTION}|{EXCLAIM}|"
                     rf"{COLON}|semikolon|strichpunkt|apostroph|hochkomma|"
                     rf"hochstrich|{HYPHEN}|gedankenstrich|{EM_DASH}|"
                     rf"{NEW_LINE}|{NEW_PARAGRAPH}|{QUOTES}|{ELLIPSIS}")
_MARK_WORDS = rf"{PUNCTUATION_WORDS}|{_TAB}"
# Brackets are held only after "wörtlich" and "das Wort": said after an
# article they are still the bracket ("die Klammer auf, neu, Klammer zu").
_BRACKETS = r"(?:eckige\s+|geschweifte\s+)?klammer\s+(?:auf|zu)"
_NAMED = rf"{DOTS}|{_MARK_WORDS}|{_BRACKETS}"
# "wörtlich" as the literal command: only where nobody says the everyday
# "literally", at the start of the dictation or after a pause (the engine's
# comma or full stop, a double space), a spoken line break or dash, or a
# dash written. "Das meine ich wörtlich Ausrufezeichen" is the word and the
# mark: "Das meine ich wörtlich!". Each break word is a lookbehind of its
# own, since one must have a fixed length.
_BEFORE_WOERTLICH = ("neue zeile", "zeilenumbruch", "zeilen umbruch", "neuer absatz",
                     "neuen absatz", "neue absatz", "gedankenstrich", "geviertstrich",
                     "geviert strich")
WOERTLICH = ("(?:^\\s*|(?<=[,.!?;:])|(?<=[,.!?;:]\\s)|(?<=\\s\\s)|(?<=\\s[-\u2013\u2014]\\s)|"
             + "|".join(f"(?<={word}\\s)" for word in _BEFORE_WOERTLICH) + ")wörtlich")
# Before a German mark word, what types the word itself, English's "literal"
# too. Not "die Wörter": "Ich kenne die Wörter Punkt und Komma" keeps them.
_LITERAL = rf"(?:\bliteral|{WOERTLICH})"
# Said with German commands on, a mark word is the mark, as in Dragon, and
# "wörtlich" before it types the word. Rules can't parse German, so only
# the clear cases keep it a word ("Ich sehe das Fragezeichen" is typed "Ich
# sehe das?"):
# - right after an article that is never a clause's last word ("auf den
#   Punkt", "kein Komma", "zum Punkt"), or "ein", "kein" or a possessive
#   with an adjective ending as such adjectives do ("ein großes
#   Fragezeichen", "ein ganz wichtiger Punkt");
# - after der, die, das, mit, sein, ihr, ein or ohne, which end clauses too
#   ("Was ist das Fragezeichen", "Kommst du mit Fragezeichen"), only with
#   more of the sentence after it, maybe with an adjective between; after
#   Komma that more isn't a conjunction ("Es könnte sein Komma dass er kommt");
# - "mit", "ohne" and "ein" before a mark other than the sentence's end
#   ("mit Bindestrich", "ohne Komma"), unless a conjunction follows a
#   "mit" or "ein" ("Kommst du mit Komma oder bleibst du");
# - in numbers and times, compounds and the rhyme below.
_ARTICLE = (r"\b(?i:den|dem|des|"
            r"(?:ein|kein|mein|dein|unser|eur|sein|ihr)(?:e|en|em|er|es)|"
            r"kein|mein|dein|unser|euer|"
            r"dies(?:e|en|em|er|es)|jed(?:e|en|em|er|es)|"
            r"am|im|zum|zur|beim|vom|ins|ans)\s+")
_DEGREE = r"(?:(?i:ganz|sehr|so|zu|recht|ziemlich|besonders|wirklich|echt)\s+)?"
_STRONG = (rf"\b(?i:ein|kein|mein|dein|unser|euer)\s+{_DEGREE}"
           r"(?-i:[a-zäöüß]+(?:er|es))\s+")
_CLAUSE_END = r"\b(?i:der|die|das|mit|sein|ihr|ein|ohne)\s+"
# An adjective written small between one and a mark that more of the
# sentence follows ("der springende Punkt bei der Sache"), but not before
# Komma: there it's the verb that ends a clause ("Wenn wir das machen Komma
# dann klappt es").
_ADJECTIVE = (rf"{_DEGREE}(?-i:(?!(?:hier|immer|wieder|später|lieber|aber|oder|"
              r"sehr|mehr|weiter|früher|länger|öfter|der)\s)[a-zäöüß]+(?:e|en|er|es))\s+")
_CONJUNCTION = r"(?i:und|oder|aber|dass|ob|weil|wenn|bitte)\b"
_SENTENCE_END = rf"(?i:{QUESTION}|{EXCLAIM}|punkt)\b"
_NUMBER = rf"(?:\d+|(?i:{GERMAN_NUMBER_PATTERN})\b)"


def _hold(m: re.Match) -> str:
    """The protected mark word *m* matched as a placeholder that keeps it."""
    return m.group(1) + "__LITDE_" + "_".join(m.group(2).split()) + "__"


# The words of a held phrase that German writes small: the adjectives of
# "neue Zeile", "neuen Absatz", "weicher Zeilenumbruch" and "eckige Klammer
# auf", the verb of "Tab drücken", and a bracket's "auf" and "zu".
_SMALL = ("neue", "weiche", "drücken", "eckige", "geschweifte", "auf", "zu")


def give_back(held: str) -> str:
    """The German words *held* ("neue_Zeile") as said, nouns with a capital."""
    return " ".join(word if word.lower().startswith(_SMALL)
                    else word[:1].upper() + word[1:] for word in held.split("_"))


# Three or more mark words in a row with the engine's commas between them
# ("Punkt, Punkt, Komma, Strich" in the children's rhyme) are words; two
# can be commands said with a pause ("Komma, neue Zeile"). So are the
# rhyme's two before "Strich", "Punkt für Punkt" and "null Komma nichts".
# A line break isn't in any rhyme: "Komma, neue Zeile, neuer Absatz" types all three.
_RUN_WORDS = (rf"komma|beistrich|punkt|{QUESTION}|{EXCLAIM}|"
              rf"{COLON}|semikolon|strichpunkt|apostroph|hochkomma|"
              rf"hochstrich|{HYPHEN}|gedankenstrich|{EM_DASH}|"
              rf"{QUOTES}|{ELLIPSIS}")
_RE_MARK_RUN = re.compile(
    rf"\b(?:{_RUN_WORDS})(?:,\s+(?:{_RUN_WORDS})\b){{2,}}"
    r"|\bpunkt\s+für\s+punkt\b|\bnull\s+komma\s+nichts\b"
    rf"|\b(?:{_RUN_WORDS})(?:,\s+(?:{_RUN_WORDS})\b)+"
    r",\s+strich\b",
    re.IGNORECASE)
_RE_MARK_WORD = re.compile(rf"()({_MARK_WORDS})", re.IGNORECASE)


def _hold_run(m: re.Match) -> str:
    """Every mark word in the run *m* matched, held as a word."""
    return _RE_MARK_WORD.sub(_hold, m.group())


_PROTECT_PATTERNS = [
    # "wörtlich Komma": the word itself, without "wörtlich"; "das Wort Punkt"
    # keeps "das Wort", which is part of what was said. The engine writes a
    # pause after "wörtlich" as a comma, which is still the command.
    re.compile(rf"{_LITERAL},?\s+()({_NAMED})\b", re.IGNORECASE),
    re.compile(rf"(\b(?i:das\s+wort)\s+)({_NAMED})\b", re.IGNORECASE),
    # "Komma-Fehler": a mark word starting a compound.
    re.compile(rf"(\b)({_MARK_WORDS})(?=-\w)", re.IGNORECASE),
    re.compile(rf"({_ARTICLE}|{_STRONG})({_MARK_WORDS})\b", re.IGNORECASE),
    re.compile(rf"(\b(?i:ohne)\s+)(?!(?i:{QUESTION}|{EXCLAIM})\b)"
               rf"({_MARK_WORDS})\b", re.IGNORECASE),
    re.compile(rf"(\b(?i:mit|ein)\s+)(?!{_SENTENCE_END})({_MARK_WORDS})\b"
               rf"(?!\s+{_CONJUNCTION})", re.IGNORECASE),
    re.compile(rf"({_CLAUSE_END})(komma|beistrich)\b(?=\s+(?!{_CONJUNCTION})"
               r"[^\W\d_])", re.IGNORECASE),
    re.compile(rf"({_CLAUSE_END}(?:{_ADJECTIVE})?)"
               rf"((?!komma\b|beistrich\b){_MARK_WORDS})\b(?=\s+[^\W\d_])", re.IGNORECASE),
    # "Er hat den letzten Punkt vergessen", "Mit dem neuen Komma ist es besser".
    re.compile(rf"({_ARTICLE}{_ADJECTIVE})({_MARK_WORDS})\b"
               r"(?=\s+[^\W\d_])", re.IGNORECASE),
    # "Punkt 12 Uhr", "um Punkt zwölf", "um Punkt halb acht": the time.
    re.compile(rf"(\b)(punkt)(?=\s+(?:{_NUMBER}|(?i:halb|viertel|ein\s+uhr)\b))",
               re.IGNORECASE),
    # "drei Komma fünf", "ein Komma fünf" are 3,5 and 1,5 (the engines mostly
    # write them so already).
    re.compile(rf"((?<!\w)(?:{_NUMBER}|(?i:ein)\b)\s+)(komma)(?=\s+{_NUMBER})",
               re.IGNORECASE),
]


def hold_words(text: str) -> str:
    """*text* with each mark word that is only a word held as a placeholder
    that keeps it, for give_back."""
    text = _RE_MARK_RUN.sub(_hold_run, text)
    for pat in _PROTECT_PATTERNS:
        text = pat.sub(_hold, text)
    return text
