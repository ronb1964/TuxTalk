"""German voice-editing instructions done in code, said as English.

With voice commands in German, an instruction such as "alles in
Großbuchstaben", "die Kommas entfernen" or "das löschen" is read as the
English one it means ("make this all caps", "remove the commas", "delete
this"), and voice_edit_rules does it exactly, as it does the English. Only
for matching: the AI, when the edit needs it, still gets the words as said.
The words of "das Wort ... entfernen" are the user's own, so they are found
apart (word_to_remove), never read as part of a command.

Like german_commands, most instructions put the verb last ("die Kommas
entfernen"); one said first ("entferne die Kommas") is read with the verb
moved to the end, so each rule is written once. Only a whole instruction
counts: anything else gives None and goes to the AI, as any instruction the
rules don't know does.
"""
import re

from tuxtalk.commands.german_commands import swiss_pattern, swiss_words
from tuxtalk.commands.voice_navigation import german_verb_last

# A verb said first, as the infinitive it is said last as.
_VERBS_FIRST = {
    "mach": "machen", "mache": "machen", "schreib": "schreiben", "schreibe": "schreiben",
    "setz": "setzen", "setze": "setzen", "entfern": "entfernen", "entferne": "entfernen",
    "lösch": "löschen", "lösche": "löschen", "streich": "streichen", "streiche": "streichen",
    "nummerier": "nummerieren", "nummeriere": "nummerieren", "formatier": "formatieren",
    "formatiere": "formatieren", "unterstreich": "unterstreichen",
    "unterstreiche": "unterstreichen", "färb": "färben", "färbe": "färben",
    "zentrier": "zentrieren", "zentriere": "zentrieren", "änder": "ändern", "ändere": "ändern",
    "durchstreich": "durchstreichen", "durchstreiche": "durchstreichen",
}

# What the instruction is about, if it says: "das", "alles", "den Text".
_TARGET = (r"(?:(?:das|dies|es|alles|das alles|den text|die auswahl|die zeilen|jede zeile"
           r"|alle zeilen|daraus|den ganzen text) )?")
# How a change of form ends, if it does: "in Großbuchstaben (schreiben)".
_MAKE = r"(?: (?:machen|schreiben|setzen|umwandeln|formatieren))?"
_TAKE_OUT = r"(?:entfernen|löschen|weg machen|wegmachen|rausnehmen|herausnehmen|streichen)"
_ALL = r"(?:(?:alle|die|sämtliche) )?"

# The marks "die Kommas entfernen" takes out, as voice_edit_rules names them.
_MARKS = {
    "kommas": "commas", "kommata": "commas", "beistriche": "commas", "punkte": "periods",
    "fragezeichen": "question marks", "ausrufezeichen": "exclamation points",
    "semikolons": "semicolons", "semikola": "semicolons", "strichpunkte": "semicolons",
    "doppelpunkte": "colons", "anführungszeichen": "quotes", "gänsefüßchen": "quotes",
    "apostrophe": "apostrophes", "bindestriche": "hyphens", "gedankenstriche": "dashes",
    "striche": "dashes", "klammern": "brackets", "satzzeichen": "punctuation",
}
_MARKS = swiss_words(_MARKS)
_SHORTCUTS = {"fett": "bold", "kursiv": "italic", "unterstrichen": "underlined"}
_SHORTCUT = rf"(?:in )?(?:{'|'.join(_SHORTCUTS)})"
# How text looks, which no keyboard shortcut changes: said in English to
# voice_edit_rules.formatting, whose answer is that it can't be done, rather
# than the AI's "no change" after it tried. A size only of the lettering:
# "den Text kleiner machen" may mean shorter, and "hervorheben" may mean to
# bring the point out, so those go to the AI.
_COLOURS = swiss_words({"rot": "red", "blau": "blue", "grün": "green", "gelb": "yellow",
                        "orange": "orange", "lila": "purple", "violett": "purple",
                        "schwarz": "black", "weiß": "white", "grau": "gray", "rosa": "pink",
                        "pink": "pink", "braun": "brown"})
_SIZES = swiss_words({"größer": "bigger", "kleiner": "smaller"})
_LAYOUT = {"zentrieren": "center this", "durchstreichen": "make this strikethrough"}

# German instruction (verb last) -> English instruction; the first whose
# pattern matches all of the words counts.
_RULES = [
    (rf"{_TARGET}(?:in |zu |als )?(?:großbuchstaben|versalien){_MAKE}",
     lambda m: "make this all caps"),
    (rf"{_TARGET}(?:(?:in |zu |als )?kleinbuchstaben{_MAKE}|klein ?schreiben)",
     lambda m: "make this lower case"),
    (r"(?:jedes wort|alle wörter|jeden anfangsbuchstaben|alle anfangsbuchstaben)"
     r" groß(?: ?schreiben| machen)?", lambda m: "make this title case"),
    (rf"{_ALL}({'|'.join(_MARKS)}) {_TAKE_OUT}", lambda m: f"remove the {_MARKS[m[1]]}"),
    (rf"{_ALL}(?:aufzählungszeichen|aufzählungspunkte|spiegelstriche|nummerierung)"
     rf" {_TAKE_OUT}",
     lambda m: "remove the bullets"),
    (rf"{_TARGET}(?:als |zu |in )?(?:eine[nr]? )?nummerierte[nr]? liste(?: daraus)?{_MAKE}"
     rf"|{_TARGET}nummerieren", lambda m: "make this a numbered list"),
    (rf"{_TARGET}(?:als |zu |in )?(?:eine[nr]? )?(?:aufzählung|stichpunkte|stichpunktliste"
     rf"|liste mit (?:aufzählungszeichen|aufzählungspunkten|spiegelstrichen)|liste)"
     rf"(?: daraus)?{_MAKE}",
     lambda m: "make this a bulleted list"),
    (rf"{_TARGET}(?:einrücken|einzug vergrößern)", lambda m: "indent this"),
    (rf"{_TARGET}ausrücken|(?:den )?einzug (?:verkleinern|entfernen)"
     rf"|(?:die )?einrückung (?:entfernen|aufheben)", lambda m: "unindent this"),
    # The verb said first, its particle last: "rück das ein".
    (r"rücke? (?:das |es |alles )?(ein|aus)",
     lambda m: "indent this" if m[1] == "ein" else "unindent this"),
    # As an instruction "alles" is the selection. Said as a dictation of its
    # own, without the editing key, "alles löschen" is undo's "clear
    # everything" instead.
    (rf"(?:das|dies|es|alles|das alles|die auswahl|den text) {_TAKE_OUT}",
     lambda m: "delete this"),
    (rf"{_TARGET}({_SHORTCUT}(?: und {_SHORTCUT})*){_MAKE}",
     lambda m: "make this " + " and ".join(_SHORTCUTS[w] for w in m[1].split()
                                           if w in _SHORTCUTS)),
    (rf"{_TARGET}unterstreichen", lambda m: "underline this"),
    (rf"{_TARGET}(?:die schrift )?(?:in )?({'|'.join(_COLOURS)})(?: (?:machen|färben|schreiben))?",
     lambda m: f"make this {_COLOURS[m[1]]}"),
    (rf"(?:die )?(?:schrift|buchstaben|schriftgröße) ({'|'.join(_SIZES)})(?: machen)?",
     lambda m: f"make this {_SIZES[m[1]]}"),
    (r"(?:die |eine andere )?(?:schriftart|schrift|schriftgröße|schriftfarbe|textfarbe|farbe"
     r"|größe) (?:ändern|wechseln|wählen|nehmen|verwenden|vergrößern|verkleinern)",
     lambda m: "change the font"),
    # The lettering's colour only: "die Farbe in Rot ändern" may be about
    # the words ("Die Farbe ist blau.").
    (rf"(?:die )?(?:schrift|text)farbe (?:in|auf) ({'|'.join(_COLOURS)}) ändern",
     lambda m: f"make this {_COLOURS[m[1]]}"),
    # "streich das durch": the particle last, as German says it.
    (rf"{_TARGET}durch ?streichen", lambda m: "make this strikethrough"),
    (rf"{_TARGET}({'|'.join(_LAYOUT)})", lambda m: _LAYOUT[m[1]]),
]


# Swiss spelling, ss for ß, matched too ("Grossbuchstaben").
_COMPILED = [(re.compile(swiss_pattern(pattern)), build) for pattern, build in _RULES]


# "das Wort Test entfernen" or "entferne das Wort Test", with "bitte" before
# or after the command, never taken from the words themselves.
_WORDS = r"(?:das wort|den begriff|den ausdruck|die wörter)"
_REMOVE_FIRST = r"(?:entferne?|lösche?|streiche?)"
_WORD_TO_REMOVE = re.compile(
    rf"(?:bitte )?(?:{_REMOVE_FIRST} (?:bitte )?{_WORDS} (?P<first>.+?)"
    rf"|{_WORDS} (?P<last>.+?) {_TAKE_OUT})"
    r"(?: bitte)?")


def word_to_remove(said: str) -> str | None:
    """The words "das Wort Test entfernen" takes out ("test"), from *said*
    as to_english takes it, or None when it isn't that edit."""
    m = _WORD_TO_REMOVE.fullmatch(said)
    return (m["first"] or m["last"]) if m else None


# The verbs a German change is said with, besides _VERBS_FIRST's, which
# split_steps needs to tell two changes from one ("kürzer und freundlicher").
_MORE_VERBS_FIRST = {
    "kürz", "kürze", "verkürz", "verkürze", "übersetz", "übersetze", "korrigier",
    "korrigiere", "vereinfach", "vereinfache", "verbessere", "verbesser", "ersetz", "ersetze",
    "sortier", "sortiere", "formulier", "formuliere", "teil", "teile", "verbind", "verbinde",
    "füg", "füge", "fass", "fasse", "rück", "rücke",
}
_VERBS_LAST = {
    *_VERBS_FIRST.values(), "kürzen", "verkürzen", "übersetzen", "korrigieren",
    "vereinfachen", "verbessern", "ersetzen", "sortieren", "formulieren", "umformulieren",
    "teilen", "aufteilen", "verbinden", "hinzufügen", "einfügen", "zusammenfassen",
    "einrücken", "ausrücken", "großschreiben", "kleinschreiben",
}


def is_change(said: str) -> bool:
    """Whether *said* (as to_english takes it) is said as a change of its
    own: with an edit's verb first ("mach es kürzer") or last ("die Kommas
    entfernen"); "freundlicher" alone is part of the change before it."""
    words = [w for w in said.split() if w != "bitte"]
    return bool(words) and (words[0] in _VERBS_FIRST or words[0] in _MORE_VERBS_FIRST
                            or words[-1] in _VERBS_LAST)


def to_english(said: str) -> str | None:
    """The English instruction the German one *said* (lower case, single
    spaces: voice_edit_rules._norm) is, or None when it is none of the
    edits done in code."""
    said = german_verb_last(said, _VERBS_FIRST)
    for pattern, build in _COMPILED:
        if m := pattern.fullmatch(said):
            return build(m)
    return None
