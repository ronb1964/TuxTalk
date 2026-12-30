"""Saying "press enter" or "press tab" at the end of a dictation presses
that key.

"See you at noon, press enter" types "See you at noon." and then presses
Enter, so a chat message is sent, a terminal command runs or a form is
submitted, without touching the keyboard. "John press tab" types "John" and
presses Tab, which moves a form on to its next box; a tab character typed or
pasted there would stay in the box. Either command on its own just presses
the key. A spoken "new line" stays Shift+Enter (text/normalize.py), which starts a
new line without sending anything.

Only the very end of a dictation counts, so "press enter to continue" in the
middle of a sentence is typed as words, and a "press tab" mid-sentence types
a tab character (text/normalize.py). "press the tab key" and "press the enter key"
count at the end too, so "To indent, press the tab key." presses Tab, while
mid-sentence they're typed as words. "literal press enter" types the words.

"Send each dictation automatically" presses Enter without being asked, so it
holds back when the dictation was plainly cut off ("... and I think and"):
sending half a sentence can't be taken back (auto_send).
"""

import re

from tuxtalk.command_languages.languages import without_any_please
from tuxtalk.text import undo
from tuxtalk.text.french_marks import LITTERAL, MOT_ALONE
from tuxtalk.logger import setup_logger
from tuxtalk.text.german_marks import WOERTLICH
from tuxtalk.text.normalize import LITERAL_REPLACEMENTS
from tuxtalk.text.russian_marks import SLOVO

logger = setup_logger(__name__)

# The keys these commands and select and move by voice (commands/voice_navigation.py)
# press, by name, as Linux key codes: one table for both ways of typing
# (keyboard_output.send_chords, libei_ctypes.press_chords). Letters aren't in it: their
# keys depend on the keyboard layout.
KEY_CODES = {"CTRL": 29, "SHIFT": 42, "ALT": 56, "LEFT": 105, "RIGHT": 106, "UP": 103,
             "DOWN": 108, "HOME": 102, "END": 107, "PAGEUP": 104, "PAGEDOWN": 109,
             "ENTER": 28, "TAB": 15, "ESC": 1, "F5": 63, "DELETE": 111}

# Where the letters sit on a US keyboard: the Flatpak's keyboard types them
# there (libei_ctypes), and a shortcut's letter goes there on a layout without
# Latin letters (keyboard_layout.shortcut_keycode).
US_LETTER_KEYS = dict(zip("abcdefghijklmnopqrstuvwxyz",
                          (30, 48, 46, 32, 18, 33, 34, 35, 23, 36, 37, 38, 50,
                           49, 24, 25, 16, 19, 31, 20, 22, 47, 17, 45, 21, 44), strict=True))

# "press enter", "hit enter", "press the enter key", "press return", "press
# tab". Speech engines often capitalise and punctuate it ("... noon. Press
# Enter."), and a short pause after "press" comes out as a comma ("press,
# tab"). "literal" or "the word" before it types the words, with a pause
# after them too, which the engine writes as a comma or a colon ("literal:
# press enter"). Not a period: "... the word. Press enter." ends a sentence.
_LITERAL = r"(?:literal|the\s+words?)"
# What follows them: a space, or a comma or colon with or without one, as
# French puts a space before the colon and an engine may leave out the one
# after ("Littéral :appuie sur entrée").
_LITERAL_GAP = r"(?:\s*[,:]\s*|\s+)"
# The words before a command that only say "type it": these go, while "the
# word" and its kin in the other languages are typed with it. A French
# engine writes "literal" as "littéral", an Italian "letterale", a Russian
# or Bulgarian "литерал".
_DROPPED_LITERAL = re.compile(rf"(?:{LITTERAL}|letterale|литерал|wörtlich|mot){_LITERAL_GAP}",
                              re.IGNORECASE)
# With German on, either language's word for it does, before either's
# command: "literal Enter drücken" asked for the words as surely. "wörtlich"
# mid-sentence may be the everyday word ("Ich meine das wörtlich Enter
# drücken") or the command; pressing Enter could send a message, so there
# nothing is pressed and the words are typed as said (split_key_command).
_GERMAN_LITERAL = rf"(?:literal|the\s+words?|das\s+wort|die\s+wörter|{WOERTLICH})"


def _start(literal: str) -> str:
    """What comes before a command at the end: the start or a mark, then
    maybe *literal*, the words that keep it words. Spanish opens a question
    or an exclamation with a mark of its own, before the command or after
    those words ("literal ¿Press tab?"). A run of marks is tried from its
    start alone: from each of its marks, a long one took seconds."""
    return (r"(?P<lead>^|(?<![\s,;:.!?])[\s,;:.!?]+)(?:[¿¡]\s*)?"
            rf"(?:(?P<literal>{literal}{_LITERAL_GAP})(?:[¿¡]\s*)?)?")


def _english_trailing(literal: str) -> re.Pattern:
    """The English command at the end, with *literal* the words that keep it
    words."""
    return re.compile(
        _start(literal) + r"(?:press|hit),?\s+(?:the\s+)?(?P<key>enter|return|tab)(?:\s+key)?"
        r"[\s.!?,]*$",
        re.IGNORECASE,
    )


# German: "Enter drücken", "Eingabe drücken", "Tab-Taste drücken", the verb
# last as most say it, or first ("drück Enter").
_GERMAN_LEAD = _start(_GERMAN_LITERAL)
_GERMAN_KEY = r"(?P<key>enter|eingabe|return|tab|tabulator)(?:[\s-]?taste)?"
_GERMAN_TRAILING = (
    re.compile(_GERMAN_LEAD + r"(?:die\s+)?" + _GERMAN_KEY + r",?\s+drücken[\s.!?,]*$",
               re.IGNORECASE),
    re.compile(_GERMAN_LEAD + r"drück(?:e|en)?,?\s+(?:die\s+)?" + _GERMAN_KEY
               + r"[\s.!?,]*$", re.IGNORECASE),
)


def _said_key(literal: str, verbs: str, before_key: str, keys: str) -> re.Pattern:
    """A language's command at the end: one of its *verbs*, maybe
    *before_key* ("la tecla"), one of its *keys*; *literal* is the words
    that keep it words."""
    return re.compile(_start(literal) + rf"(?:{verbs}),?\s+(?:(?:{before_key})\s+)?"
                      rf"(?P<key>{keys})[\s.!?,]*$", re.IGNORECASE)


# Spanish: "pulsa intro", "presiona enter", "pulsa la tecla tabulador".
_SPANISH_LITERAL = r"(?:literal|the\s+words?|la\s+palabra|las\s+palabras)"
_SPANISH_TRAILING = _said_key(_SPANISH_LITERAL, r"pulsa|presiona|pulsar|presionar|dale\s+a",
                              r"la\s+tecla", r"intro|enter|tabulador|tab")
# French: "appuie sur entrée", "appuyez sur la touche tabulation".
_FRENCH_LITERAL = rf"(?:{LITTERAL}|the\s+words?|le\s+mot|les\s+mots|{MOT_ALONE})"
_FRENCH_TRAILING = _said_key(_FRENCH_LITERAL, r"appuie|appuyez|appuyer|tape|tapez",
                             r"sur\s+la\s+touche|sur|la\s+touche",
                             r"entr[ée]e|entrer|enter|tabulation|tab")
# Italian: "premi invio", "premi il tasto tab".
_ITALIAN_LITERAL = r"(?:literal|letterale|the\s+words?|la\s+parola|le\s+parole)"
_ITALIAN_TRAILING = _said_key(_ITALIAN_LITERAL, r"premi|premere|schiaccia",
                              r"(?:il\s+)?tasto", r"invio|enter|tabulazione|tab")
# Brazilian Portuguese: "aperte enter", "pressione a tecla tab".
_PORTUGUESE_LITERAL = r"(?:literal|the\s+words?|a\s+palavra|as\s+palavras)"
_PORTUGUESE_TRAILING = _said_key(_PORTUGUESE_LITERAL,
                                 r"aperte|aperta|apertar|pressione|pressiona|tecle",
                                 r"(?:a\s+)?tecla|o", r"enter|tab")
# Bulgarian: "натисни ентър", "натиснете клавиша таб".
_BULGARIAN_LITERAL = r"(?:literal|литерал|the\s+words?|думата|думите)"
_BULGARIAN_TRAILING = _said_key(_BULGARIAN_LITERAL, r"натисни|натиснете", r"клавиша|бутона",
                                r"ентър|enter|таб|tab")
# Russian: "нажми ввод", "нажми на энтер", "нажмите клавишу таб".
_RUSSIAN_LITERAL = rf"(?:literal|литерал|the\s+words?|{SLOVO}|слова)"
_RUSSIAN_TRAILING = _said_key(_RUSSIAN_LITERAL, r"нажми|нажмите|жми", r"(?:на\s+)?клавишу|на",
                              r"ввод|энтер|ентер|enter|таб|tab")
# Each language's patterns, its own first; English is understood in every one.
_TRAILING = _english_trailing(_LITERAL)
_TRAILING_BY_LANGUAGE = {"en": (_TRAILING,),
                         "de": (*_GERMAN_TRAILING, _english_trailing(_GERMAN_LITERAL)),
                         "es": (_SPANISH_TRAILING, _english_trailing(_SPANISH_LITERAL)),
                         "fr": (_FRENCH_TRAILING, _english_trailing(_FRENCH_LITERAL)),
                         "it": (_ITALIAN_TRAILING, _english_trailing(_ITALIAN_LITERAL)),
                         "pt": (_PORTUGUESE_TRAILING, _english_trailing(_PORTUGUESE_LITERAL)),
                         "bg": (_BULGARIAN_TRAILING, _english_trailing(_BULGARIAN_LITERAL)),
                         "ru": (_RUSSIAN_TRAILING, _english_trailing(_RUSSIAN_LITERAL))}
_TAB_NAMES = frozenset({"tab", "tabulator", "tabulador", "tabulation", "tabulazione", "таб"})
_WOERTLICH_BEFORE = re.compile(r"\bwörtlich\s*$", re.IGNORECASE)
# English words left as words at the end that normalize would make a Tab or
# a line break: "press tab", and "return" of "press return".
_KEY_WORDS_AT_END = re.compile(r"\b(?:(?P<tab>press,?\s+tab)|return)\b(?=[\s.!?,]*$)",
                               re.IGNORECASE)


def _held_as_words(raw: str, match: re.Match) -> str:
    """*raw* with the English key words at its end, and the key *match*
    found, held as words through normalize, in any language: German says
    the verb after it, and "Return drücken?" made a line break."""
    if match.group("key").lower() == "return":
        raw = raw[:match.start("key")] + LITERAL_REPLACEMENTS["return"] + raw[match.end("key"):]
    return _KEY_WORDS_AT_END.sub(
        lambda m: LITERAL_REPLACEMENTS["press tab" if m.group("tab") else "return"], raw)


# More words than any "please", said a few times, has.
_PLEASE_WORDS = 12


def _told_after_words(raw: str, match: re.Match, lang: str) -> bool:
    """Whether the command *match* found in *raw* follows a pause after
    words of its sentence, more than a "please", whatever marks are in it:
    "Call me back, press enter", not "Should I press enter", "Please…
    please, press enter" or "Hola. Por… favor, pulsa intro"."""
    if not any(mark in ",;:" for mark in match.group("lead")):
        return False
    head = raw[:match.start()]
    # From the start, or from a sentence end among the last words: "please"
    # said a few times has no more words than that. A run of marks, spaced
    # or not, is one end ("Por. . . . Favor").
    words = list(re.finditer(r"\w+", head))
    near = words[-_PLEASE_WORDS].start() if len(words) >= _PLEASE_WORDS else 0
    starts = [0, *[m.end() for m in re.finditer(r"[.!?…][\s.!?…]*", head) if m.end() >= near]]
    return not any(undo.only_please(head[start:], without_any_please(lang)) for start in starts)


def _opened_for_key(raw: str, match: re.Match, lang: str) -> bool:
    """Whether a Spanish "¿" or "¡" still open before the key command
    *match* found in *raw* has nothing but a "please" between it and the
    command, and so asks about the key: "Hola, ¿pulsa intro?", "ls, ¿por
    favor, pulsa intro?"."""
    mark = max(raw.rfind("¿", 0, match.start("key")), raw.rfind("¡", 0, match.start("key")))
    between = raw[mark + 1:max(mark + 1, match.start())]
    return mark >= 0 and not re.search("[?!]", raw[mark:match.start("key")]) \
        and undo.only_please(between, without_any_please(lang))


def _asked_as_words(raw: str, match: re.Match, key: str, lang: str) -> bool:
    """Whether the command *match* found at the end of *raw* is typed as
    words: after German's "wörtlich", which may be the everyday word, or
    Enter asked about, which may be said to someone ("Press Enter?",
    "Should I press enter?", Spanish "¿Pulsa intro?", "¡No hay que pulsar
    intro!"): pressing Enter could send a message. Said after a pause that
    follows other words, its "?" or Spanish marks are theirs: "Can you
    call me back, press enter?" and "¿Me llamas luego, pulsa intro?" are sent."""
    head = raw[:match.start("key")]
    asked = _opened_for_key(raw, match, lang) or (not _told_after_words(raw, match, lang) and (
        "?" in raw[match.end("key"):] or head.rfind("¿") > head.rfind("?")
        or head.rfind("¡") > head.rfind("!")))
    return (lang == "de" and bool(_WOERTLICH_BEFORE.search(raw, 0, match.start()))) \
        or (key == "ENTER" and asked and not match.group("literal"))


def _words_before(raw: str, match: re.Match, key: str) -> str:
    """The words said before the key command *match* found in *raw*. Before
    Enter they keep their own sentence-ending punctuation ("noon."), but a
    comma or colon that only led into the command is dropped, and a "?" or
    "!" after the command ends them ("Call me back, press enter?"). Before
    Tab a period goes too: the engine ends "John" with one, and a name or a
    number in a form box doesn't; a "?" or "!" was said and stays."""
    lead, words = match.group("lead").strip(), raw[:match.start()].rstrip(" ,;:")
    if not words.strip():
        return ""
    after = next((c for c in raw[match.end("key"):] if c in "?!"), "") if key == "ENTER" else ""
    ending = next((c for c in lead if c in ("!?" if key == "TAB" else ".!?")), "") or after
    return (words + ending).strip()


def split_key_command(raw: str, lang: str = "en") -> tuple[str, str]:
    """(the dictation without a closing "press enter" or "press tab", the key
    said: "ENTER", "TAB" or ""), with *lang*'s words for it understood too
    ("Enter drücken")."""
    match = next((m for pattern in _TRAILING_BY_LANGUAGE.get(lang, (_TRAILING,))
                  if raw and (m := pattern.search(raw))), None)
    if not match:
        return raw, ""
    key = "TAB" if match.group("key").lower() in _TAB_NAMES else "ENTER"
    if _asked_as_words(raw, match, key, lang):
        return _held_as_words(raw, match), ""
    if match.group("literal"):
        # Typed as words, without "literal", like "literal new line", and
        # with "the words" ("das Wort", "la palabra", "le mot"), which are
        # part of what was said.
        held = _held_as_words(raw, match)
        if _DROPPED_LITERAL.match(match.group("literal")):
            held = held[:match.start("literal")] + held[match.end("literal"):]
        return held, ""
    return _words_before(raw, match, key), key


# Words an English sentence doesn't end on: letting go of the key after one
# means the dictation was cut off. Kept short on purpose. "so", "to", "that"
# and "then" are left out because "I think so", "I'd love to", "I like that"
# and "see you then" are whole sentences.
# Not "with" or "of": a sentence can end on either ("to play around with",
# "what it's made of"), and holding back a finished message looks as if
# sending were off.
_UNFINISHED = frozenset({
    "and", "but", "or", "because", "the", "a", "an", "if",
    "my", "your", "our", "their", "um", "uh",
})
# English ones that are everyday sentence ends in German and French: a
# separable verb's "an" and "um" ("Ich rufe dich morgen an."), "il y a".
_ENGLISH_ONLY = frozenset({"a", "an", "um"})
# German's, with voice commands in German. Not "aber", "oder" or "ein", which
# end whole sentences ("Ich will aber!", "Du kommst, oder?", "Ich lade dich
# ein."), nor an article that can be a pronoun ("Ich weiß das.").
_GERMAN_UNFINISHED = (_UNFINISHED - _ENGLISH_ONLY) | {
    "und", "weil", "dass", "wenn", "eine", "einen", "des", "mein", "dein", "unser", "äh", "ähm"}
# Spanish's. Not "o", which ends a question ("¿Vienes o no?" can be cut to
# "¿Vienes o?") as rarely as "or" does, so it waits for a speaker's word.
_SPANISH_UNFINISHED = _UNFINISHED | {"y", "pero", "porque", "que", "el", "la", "los", "las",
                                     "un", "una", "de", "mi", "tu", "nuestro", "eh", "em"}
# French's. Not "ou", "mais" or "si" ("Non mais !", "Mais si !"), nor "un"
# or "une" ("J'en veux une."), nor "son" or "ton", which are also nouns.
_FRENCH_UNFINISHED = (_UNFINISHED - _ENGLISH_ONLY) | {
    "et", "parce", "que", "le", "la", "les", "des", "du", "mon", "notre", "votre", "euh", "heu"}
# Italian's. Not "perché" ("Perché?"), "una" ("Ne voglio una.") or "mio"
# ("È mio."), nor "i", which is English's "I" lower-cased ("So do I").
_ITALIAN_UNFINISHED = _UNFINISHED | {"e", "ma", "il", "lo", "la", "gli", "un", "di", "del",
                                     "della", "ehm"}
# Portuguese's. Not "um", "uma" ("Quero uma.") or "meu" ("Esse é meu."),
# nor "ou", for Spanish's "o"'s reason.
_PORTUGUESE_UNFINISHED = (_UNFINISHED - _ENGLISH_ONLY) | {
    "e", "mas", "porque", "que", "o", "a", "os", "as", "de", "do", "da"}
# Bulgarian's and Russian's: their own words can't be English ones. Not
# those that ask or answer alone: "Ами ако?", "Аз съм за.", "А что?", "А
# если?".
_BULGARIAN_UNFINISHED = _UNFINISHED | {"и", "но", "защото", "че", "на", "от", "в", "с", "ъъ",
                                       "ъм"}
_RUSSIAN_UNFINISHED = _UNFINISHED | {"и", "но", "а", "чтобы", "в", "на", "с", "к", "по", "из",
                                     "для", "эм", "ээ"}
_UNFINISHED_BY_LANGUAGE = {"de": _GERMAN_UNFINISHED, "es": _SPANISH_UNFINISHED,
                           "fr": _FRENCH_UNFINISHED, "it": _ITALIAN_UNFINISHED,
                           "pt": _PORTUGUESE_UNFINISHED, "bg": _BULGARIAN_UNFINISHED,
                           "ru": _RUSSIAN_UNFINISHED}


def ends_unfinished(text: str, lang: str = "en") -> str:
    """The word a cut-off dictation ends on ("and"), or "" when it looks
    whole; with *lang* another command language ("de", "es", "ru"), that
    language's words count too ("und", "y", "и")."""
    words = text.split()
    if not words:
        return ""
    last = words[-1].strip(".,;:!?\"'“”„‘’«»").lower()
    return last if last in _UNFINISHED_BY_LANGUAGE.get(lang, _UNFINISHED) else ""


def auto_send(words: str, why_not: str, lang: str = "en") -> tuple[bool, str]:
    """For "Send each dictation automatically": (whether these words are
    sent, the word they were cut off on or "").

    *why_not* is window_classes.why_no_automatic_enter's answer for the
    window: where it gives a reason nothing is sent, but a cut-off dictation
    is still reported, since it gets no period either."""
    cut_off = ends_unfinished(words, lang)
    if why_not:
        logger.info(f"Not sending: {why_not}")
        return False, cut_off
    if cut_off:
        # The key came up mid-sentence: type it, but don't send half a
        # message. Saying "press enter" always sends.
        log_held_back(cut_off)
    return not cut_off, cut_off


def log_held_back(cut_off: str) -> None:
    """Say in the log that the automatic Enter waits: the dictation ended on
    *cut_off* ("and"), a word from a fixed list, never the user's words.
    The VM checks look for this line."""
    logger.info(f'Held back the Enter: the dictation ended on "{cut_off}"')
