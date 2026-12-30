"""Voice commands said in another language, read as the English ones.

Each language's module lists its phrases in a SaidCommands, by the English
command they mean, and the parsers that read English do the rest: one place
decides what every command does, whatever language it was said in. Only a
whole dictation counts; anything else gives None and is typed.

A phrase is written as it is said, in lower case, with [words] that may be
left out, (one|another) to choose from, and the parts that vary: <n> a
number, <app> an app's name, <name> any words. So a speaker of the language
can read and correct the lists without knowing the code:

    "scroll down {n}": ("desplázate hacia abajo[ <n>]",),

An accent may be missing from what the engine wrote ("Selectionne tout"), but
one it wrote counts: "fermé la fenêtre" isn't "ferme la fenêtre".

The first phrase that fits all of the words counts, so a longer command
stands before a shorter one that would take it for a name. German's commands
put the verb last, and have modules of their own (commands.german_commands).
"""
import re
from dataclasses import dataclass
from functools import cached_property
from itertools import product

from tuxtalk.text import spoken_numbers
from tuxtalk.text.said_marks import MarkWords
from tuxtalk.text.spoken_addresses import ends_sentence_in_path, opened_address, split_scheme
from tuxtalk.text.undo import EDGES, quoted

_PARTS = {"n": r"\d+|[^\W\d]+(?: [^\W\d]+){0,2}", "app": ".+", "name": ".+"}
_NOTATION = {"[": "(?:", "]": ")?", "(": "(?:", ")": ")", "|": "|"}
_TOKEN = re.compile(r"<(?P<part>\w+)>|(?P<mark>[][()|])|(?P<words>[^][()|<>]+)")
# The engine's curly apostrophe, and Russian's ё, which is mostly written е.
# What engines write for an apostrophe ("l’onglet", "S´il").
_APOSTROPHES = "'’‘´"
_ONE_SPELLING = str.maketrans({**dict.fromkeys(_APOSTROPHES[1:], "'"), "ё": "е", "Ё": "Е"})
# An accented letter in a phrase stands for the plain one too. Not ñ, a letter
# of its own, nor any Cyrillic one, nor in the words whose plain spelling is
# an everyday word: Portuguese "dê" and "dá" (give) are "de" and "da" (of),
# and "De dois cliques" would click.
_ACCENTED, _PLAIN = "áàâãäéèêëíìîïóòôõöúùûüç", "aaaaaeeeeiiiiooooouuuuc"
_WITHOUT_ACCENTS = str.maketrans(_ACCENTED, _PLAIN)
_EITHER_LETTER = str.maketrans({a: f"[{a}{b}]" for a, b in zip(_ACCENTED, _PLAIN, strict=True)})
_ACCENT_KEPT = frozenset({"dê", "dá"})


def _accents_optional(words: str) -> str:
    """*words*, an expression's words, with their accents optional."""
    return re.sub(r"\w+", lambda word: word[0] if word[0].lower() in _ACCENT_KEPT
                  else word[0].translate(_EITHER_LETTER), words)


_A_QUESTION = "what can i say"
_CYRILLIC = re.compile(r"[а-я]")
_INSTALL = re.compile(r"(?P<name>.+?)(?P<install> (?:flatpak|snap|appimage))?")
_HOST = re.compile(r"[\w-]+(?:\.[\w-]+)+")


def pattern(phrase: str) -> str:
    """*phrase*, in this module's notation, as a regular expression. A part's
    group has its place in its name, as a phrase may have it twice
    ("(últimas <n>|<n> últimas) palabras"); _found reads them."""
    def written(m: re.Match) -> str:
        if m["part"]:
            return f"(?P<{m['part']}_{m.start()}>{_PARTS[m['part']]})"
        if m["mark"]:
            return _NOTATION[m["mark"]]
        return _accents_optional(re.escape(m["words"]).replace("'", f"[{_APOSTROPHES}]"))
    return _TOKEN.sub(written, phrase.translate(_ONE_SPELLING))


def _found(m: re.Match) -> dict:
    """What each part of the phrase *m* matched is ({"n": "tres"}), None for
    one left out."""
    found: dict = {}
    for group, words in m.groupdict().items():
        part = group.partition("_")[0]
        found[part] = found.get(part) or words
    return found


def _compiled(commands: dict) -> tuple:
    """(pattern, English command) for each phrase of *commands*, in order."""
    return tuple((re.compile(pattern(phrase)), english)
                 for english, phrases in commands.items() for phrase in phrases)


def numbers_to_99(small: dict, tens: dict, link: str) -> dict:
    """The numbers of a language text2num doesn't read, from its *small* ones
    (1 to 19) and its *tens*, with *link* between a ten and a one."""
    return small | tens | {f"{ten}{link}{one}": high + low for ten, high in tens.items()
                           for one, low in small.items() if low < 10}


def _spellings(word: str) -> set[str]:
    """*word* with any of its accents left out: "réécris", "reécris", ..."""
    return {"".join(letters) for letters in product(
        *({letter, letter.translate(_WITHOUT_ACCENTS)} for letter in word))}


def _any_of(phrases: tuple) -> str:
    return pattern("(" + "|".join(phrases) + ")")


def _please_around(please: str) -> re.Pattern:
    """What finds the expression *please* before or after a command's words,
    never with the "?" that makes the command a question, and right after
    a pause's mark too ("Borra todo;por favor"), never a word's or an
    address's ("example.com/porfa", "super-porfa"). A run of marks is read
    once, from its start, as going back and forth over a long one took a
    while."""
    return re.compile(rf"^\s*{please}\b[\s,.!]*|(?<![\s,])(?:[\s,]+|(?<=[;:!…])|(?<=\.\.))"
                      rf"{please}(?=[\s.!?]*$)[\s.!]*", re.IGNORECASE)


@dataclass(frozen=True)
class SaidCommands:
    """One language's commands. *undo*, *select*, *actions* and *edits* are
    {English command: (phrases, ...)}, kept apart as each needs its own
    setting; the other fields are what the parsers need besides them."""
    lang: str
    please: tuple          # said before or after a command, no part of it
    numbers: dict          # small numbers in every form ("una"), as text2num leaves them
    articles: dict         # before an app's name: {"el": "the", "una": "a", "mi": "my"}
    apps: dict             # what an app is called here, as app_finder knows it, with its
                           # article where that tells it apart ("i file", the app, from
                           # "il file"); None for words that are mostly no app
    marks: MarkWords       # its spoken marks: "abre comillas" opens no app
    literal: tuple         # before a command, types its words
    undo: dict
    select: dict
    actions: dict
    edits: dict
    remove_word: tuple     # "quita la palabra <name>"
    fix_word: tuple        # "fix that word"
    remember: tuple        # "remember that"
    edit_that: tuple       # starts a dictation that changes the last one
    edit_verbs: str        # the words a change to the text starts with
    can_you: str           # and those that ask for one: "¿puedes hacerlo más corto?"
    and_word: str
    # These two are expressions: an accented letter stands on its own there,
    # never inside [ ], as it's made optional ("después" fits "despues").
    then_words: str        # "luego|después|también", between two changes
    relayout: str          # words of an edit that lays the text out anew ("lista|une")
    go_to: tuple           # before a web address
    dot: str
    slash: str
    web_search: tuple
    not_searched: str      # after "busca en la web", makes it a sentence: "de Ana", "pero ..."
    listed: dict           # what the Voice Commands list shows: {a row's first English way: ways}
    edit_that_apart: str = ""   # an expression for edit_that with its pause heard too early

    def asked_or_quoted(self, raw: str) -> bool:
        """Whether *raw* asks about a command or names it, and so is never
        one, whatever it says: "¿Borra todo?" asks what a button does, and
        «Borrar todo» is what it says. Only "what can I say" is a command
        that is a question itself, and "go to" a web address that keeps every
        "?" said, in its query ("ve a example.com/buscar?q=hola", "go to
        example.com/a?b=c"). A quote after a "please", the language's or
        English's, names it too: "Por favor, «borra todo»".

        The readers of the language's own words for a command said alone
        (undo, select, action, edit, fix that word, remember that) ask this
        themselves; English words said with the language on are asked about
        by the dictation pipeline, before any command."""
        if quoted(raw, self.without_any_please):
            return True
        if "¿" not in raw and ("?" not in raw or self._opens_page(raw)):
            return False
        said = self.without_please(raw)
        return (self._english(said, self._actions) != _A_QUESTION
                and self._tidy(said) != _A_QUESTION)

    def _opens_page(self, raw: str) -> bool:
        """Whether *raw* opens a web address that holds every "?" said, in
        the language's words or in English, read by the reader that opens
        it: a search is no page, and a "?" the address drops ("Ve a
        example.com/a?") asks."""
        page = self._web_page(raw) or ""
        url = opened_address(page if page.startswith("go to ") else raw) or ""
        return url.count("?") == raw.count("?")

    def undo_command(self, raw: str) -> str | None:
        """The English undo *raw* is. A mark inside it makes it text to type,
        as in English (undo.detect_undo_command)."""
        said = EDGES.sub("", self.without_please(raw))
        if self.asked_or_quoted(raw) or re.search(rf"[^\w\s{_APOSTROPHES}]", said):
            return None
        return self._english(raw, self._undo)

    def select_command(self, raw: str) -> str | None:
        """The English select and move command *raw* is."""
        return None if self.asked_or_quoted(raw) else self._english(raw, self._select)

    def action_command(self, raw: str) -> str | None:
        """The English app, window, key, sound or mouse command *raw* is; a
        spoken mark ("abre comillas") opens no app."""
        said = self._tidy(raw)
        if self.asked_or_quoted(raw) or any(
                mark.fullmatch(said) for mark, _ in (*self.marks.quotes, *self.marks.to_english)):
            return None
        return self._web_page(raw) or self._english(raw, self._actions)

    def edit_command(self, raw: str) -> str | None:
        """The English instruction for an edit done in code *raw* is."""
        return None if self.asked_or_quoted(raw) else self._english(raw, self._edits)

    def word_to_remove(self, raw: str) -> str | None:
        """The words "quita la palabra prueba" takes out ("prueba"), with the
        marks they were said with ("teórico-práctico")."""
        # First without a "please" at the end of all of it, never of the words
        # quoted («ven, por favor»); then with, as it may be the word itself.
        for said in (EDGES.sub("", self.without_please(raw)), EDGES.sub("", raw)):
            if m := self._remove_word.fullmatch(said.translate(_ONE_SPELLING)):
                return EDGES.sub("", said[-len(_found(m)["name"]):])
        return None

    def is_fix_word(self, raw: str) -> bool:
        """Whether *raw* is "fix that word"."""
        return not self.asked_or_quoted(raw) and self._says(self._fix_word, raw)

    def is_remember(self, raw: str) -> bool:
        """Whether *raw* is "remember that"."""
        return not self.asked_or_quoted(raw) and self._says(self._remember, raw)

    def is_change(self, raw: str) -> bool:
        """Whether *raw* is said as a change of its own, an edit's verb first."""
        return self._tidy(raw).partition(" ")[0] in self.change_words

    def without_please(self, words: str) -> str:
        """*words* without a "please" before or after them."""
        return self._please.sub("", words)

    def without_any_please(self, words: str) -> str:
        """*words* without the language's or English's "please", which the
        checks for a quote or a question about a command look past, as
        English commands work beside the language's. A command's reader
        takes off only the language's: "busca en la web please" searches."""
        return self._any_please.sub("", words)

    @cached_property
    def change_words(self) -> frozenset:
        """The words a change to the text starts with."""
        verbs = (spelling for verb in self.edit_verbs.split() for spelling in _spellings(verb))
        return frozenset([*verbs, *self.asking_words])

    @cached_property
    def asking_words(self) -> frozenset:
        """The words a question that asks for a change starts with."""
        return frozenset(s for word in self.can_you.split() for s in _spellings(word))

    @cached_property
    def spoken_edit(self) -> re.Pattern:
        """What finds "edit that, ..." at the start of a dictation, as
        voice_edit_rules reads its groups."""
        said = _any_of(self.edit_that).replace(r"\ ", r"\s+")
        if self.edit_that_apart:
            said = f"(?:{said}|{self.edit_that_apart})"
        return re.compile(rf"^\s*(?:{self._please_words}\s+)?{said}\b"
                          r"(?P<pause>\s*[,.:;!-])?\s*(?P<rest>.*?)\s*$",
                          re.IGNORECASE | re.DOTALL)

    @cached_property
    def step_break(self) -> re.Pattern:
        """What stands between two changes: ", luego", "y también", "y", a comma."""
        link, then = self.and_word, _accents_optional(self.then_words)
        return re.compile(rf"\s*(?:,\s*(?:{link}\s+)?(?:{then})|\s+{link}\s+(?:{then})"
                          rf"|,?\s+{link}|,)\s+", re.IGNORECASE)

    @cached_property
    def new_layout(self) -> re.Pattern:
        """What finds a word of an edit that may change the lines."""
        return re.compile(rf"\b(?:{_accents_optional(self.relayout)})\b")

    @cached_property
    def literal_start(self) -> re.Pattern:
        """What finds "literal" before a command, typed as the words after it."""
        return re.compile(rf"^\s*{_any_of(self.literal)},?\s+(?P<rest>.+)$",
                          re.IGNORECASE)

    # Made when the language is first used, as most users never use one.
    @cached_property
    def _apps(self) -> dict:
        return {spelling: app for name, app in self.apps.items() for spelling in _spellings(name)}

    @cached_property
    def _undo(self) -> tuple:
        return _compiled(self.undo)

    @cached_property
    def _select(self) -> tuple:
        return _compiled(self.select)

    @cached_property
    def _actions(self) -> tuple:
        return _compiled(self.actions)

    @cached_property
    def _edits(self) -> tuple:
        return _compiled(self.edits)

    @cached_property
    def _remove_word(self) -> re.Pattern:
        return re.compile(_any_of(self.remove_word), re.IGNORECASE)

    @cached_property
    def _fix_word(self) -> re.Pattern:
        return re.compile(_any_of(self.fix_word))

    @cached_property
    def _remember(self) -> re.Pattern:
        return re.compile(_any_of(self.remember))

    @cached_property
    def _please_words(self) -> str:
        # A longer pause between its words is more space ("моля  те").
        return _any_of(self.please).replace(r"\ ", r"\s+")

    @cached_property
    def _please(self) -> re.Pattern:
        return _please_around(self._please_words)

    @cached_property
    def _any_please(self) -> re.Pattern:
        return _please_around(f"(?:{self._please_words}|please)")

    @cached_property
    def _go_to(self) -> re.Pattern:
        return re.compile(rf"^\s*{_any_of(self.go_to)}\s+(?P<page>.+?)[\s.!?]*$",
                          re.IGNORECASE)

    @cached_property
    def _web_search(self) -> re.Pattern:
        return re.compile(rf"^\s*{_any_of(self.web_search)}(?:\s*[,:])?\s+(?P<words>.+)$",
                          re.IGNORECASE | re.DOTALL)

    @cached_property
    def _not_searched(self) -> re.Pattern:
        return re.compile(rf"(?:{self.not_searched})\b", re.IGNORECASE)

    def _says(self, command: re.Pattern, raw: str) -> bool:
        return bool(command.fullmatch(self._tidy(raw)))

    def _tidy(self, raw: str) -> str:
        """*raw* in lower case, letters, digits and single spaces, no "please"."""
        words = re.sub(r"[^\w\s']", " ", raw.translate(_ONE_SPELLING).lower())
        return self.without_please(" ".join(words.split()))

    def _english(self, raw: str, commands: tuple) -> str | None:
        """The English command of *commands* that *raw* is, its number in
        digits and its app's name as app_finder reads it."""
        said = self._tidy(raw)
        for phrase, english in commands:
            if not (m := phrase.fullmatch(said)):
                continue
            found = _found(m)
            parts = {"n": ""} | {part: self._part(part, words) for part, words in found.items()}
            if None not in parts.values():
                return " ".join(english.format(**parts).split())
        return None

    def _part(self, part: str, words: str | None) -> str | None:
        """What <n>, <app> or <name> found in a phrase, for the English one:
        nothing for a number left out, None where the words can't be it."""
        if words is None:
            return ""
        return {"n": self._number, "app": self._app}.get(part, str)(words)

    def _web_page(self, raw: str) -> str | None:
        """"go to youtube.com" or "web search ..." for the page or the search
        *raw* asks for, from the words as said: a path and a search keep
        their capitals. Only a host with a dot in it is a page, one said or
        written with no space after it ("Ve a casa. No." is two sentences),
        and a search is one sentence, as what follows it is no part of it."""
        raw = self.without_please(raw)
        if m := self._web_search.match(raw):
            words = m["words"].strip(" \t\n\u00a0,:;.!")
            sentence = self._not_searched.match(words) or re.search(r"[.!]\s", words)
            return f"web search {words}" if words and not sentence else None
        if not (m := self._go_to.match(raw)) or ends_sentence_in_path(m["page"], self.slash):
            return None
        scheme, page = split_scheme(m["page"])
        page = re.sub(rf"\s+{self.slash}\s+", "/", page, flags=re.IGNORECASE)
        host, slash, path = page.partition("/")
        host = re.sub(rf"\s+{self.dot}\s+", ".", host, flags=re.IGNORECASE)
        host = re.sub(r"(?i)^www ", "www.", host)
        is_page = _HOST.fullmatch(host) and not re.search(r"\s", path)
        return f"go to {scheme}{host}{slash}{path}" if is_page else None

    def _number(self, words: str) -> str | None:
        """*words* ("cinco", "veinticinco", "25") as digits, or None."""
        return spoken_numbers.number_said(words, self.numbers, self.lang)

    def _app(self, said: str) -> str | None:
        """The app *said* names, its article in English, or None for words
        that are mostly no app ("la caja").

        The article stays, as "restore the files" is a sentence on a desktop
        that can't tell which windows are open (window_actions). A name in
        Cyrillic gets one: Bulgarian and Russian say "восстанови файлы" of
        files too, with no article to tell."""
        first, _, rest = re.sub(r"^(l|un|dell)'", r"\1' ", said).partition(" ")
        article, name = (self.articles[first], rest) if first in self.articles and rest \
            else ("the" if _CYRILLIC.search(said) else "", said)
        name, install = _INSTALL.fullmatch(name).group("name", "install")
        name = self._apps[said] if said in self._apps else self._apps.get(name, name)
        return f"{article} {name}{install or ''}".lstrip() if name else None
