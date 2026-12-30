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

The first phrase that fits all of the words counts, so a longer command
stands before a shorter one that would take it for a name. German's commands
put the verb last, and have modules of their own (commands.german_commands).
"""
import re
from dataclasses import dataclass
from functools import cached_property

from tuxtalk.text import spoken_numbers
from tuxtalk.text.said_marks import MarkWords
from tuxtalk.text.undo import EDGES

_PARTS = {"n": r"\d+|[^\W\d]+(?: [^\W\d]+){0,2}", "app": ".+", "name": ".+"}
_NOTATION = {"[": "(?:", "]": ")?", "(": "(?:", ")": ")", "|": "|"}
_TOKEN = re.compile(r"<(?P<part>\w+)>|(?P<mark>[][()|])|(?P<words>[^][()|<>]+)")
# The engine's curly apostrophe, and Russian's ё, which is mostly written е.
_ONE_SPELLING = str.maketrans({"’": "'", "ё": "е", "Ё": "Е"})
# "¿Borra todo?" asks what a button does, whatever stands after its ?, and
# «Borrar todo» names it. Only one command is a question itself.
_ASKED_OR_QUOTED = re.compile(r"""^\s*[¿"“„«]|\?""")
_A_QUESTION = "what can i say"
_INSTALL = re.compile(r"(?P<name>.+?)(?P<install> (?:flatpak|snap|appimage))?")
_CYRILLIC = re.compile(r"[а-я]")
_HOST = re.compile(r"[\w-]+(?:\.[\w-]+)+")
_SCHEME = re.compile(r"((?i:https?://)?)(.*)", re.DOTALL)
# Apps mostly called by one word of their menu name. After an article
# app_finder takes only a whole name ("Open the file." is a sentence), and
# in Portuguese, say, an app is hardly ever named without one ("abre o Chrome").
_MENU_NAMES = {"chrome": "google chrome", "vs code": "visual studio code",
               "writer": "libreoffice writer", "calc": "libreoffice calc",
               "impress": "libreoffice impress"}


def pattern(phrase: str) -> str:
    """*phrase*, in this module's notation, as a regular expression. A part's
    group has its place in its name, as a phrase may have it twice
    ("(últimas <n>|<n> últimas) palabras"); _found reads them."""
    def written(m: re.Match) -> str:
        if m["part"]:
            return f"(?P<{m['part']}_{m.start()}>{_PARTS[m['part']]})"
        if m["mark"]:
            return _NOTATION[m["mark"]]
        return re.escape(m["words"]).replace("'", "['’]")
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


def _any_of(phrases: tuple) -> str:
    return pattern("(" + "|".join(phrases) + ")")


@dataclass(frozen=True)
class SaidCommands:
    """One language's commands. *undo*, *select*, *actions* and *edits* are
    {English command: (phrases, ...)}, kept apart as each needs its own
    setting; the other fields are what the parsers need besides them. In an
    English command {the app} is an <app> whose article is part of the word
    before it ("cambia al <app>")."""
    lang: str
    please: tuple          # said before or after a command, no part of it
    numbers: dict          # small numbers in every form ("una"), as text2num leaves them
    articles: dict         # before an app's name: {"el": "the", "una": "a", "mi": "my"}
    sentence_words: str    # one in a "name" makes it a sentence ("abre eso otra vez")
    apps: dict             # what an app is called here, as app_finder knows it; may name
                           # one with its article ("i file"), where the bare noun is a file
    never_apps: str        # everyday nouns that only look like the start of an app's name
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
    and_word: str
    then_words: str        # "luego|después|también", between two changes
    relayout: str          # words of an edit that lays the text out anew ("lista|une")
    go_to: tuple           # before a web address
    dot: str
    slash: str
    web_search: tuple
    not_searched: str      # after "busca en la web", makes it a sentence: "de Ana", "pero ..."
    listed: dict           # what the Voice Commands list shows: {a row's first English way: ways}

    def undo_command(self, raw: str) -> str | None:
        """The English undo *raw* is. A mark inside it makes it text to type,
        as in English (undo.detect_undo_command)."""
        said = EDGES.sub("", self.without_please(raw))
        return None if re.search(r"[^\w\s'’]", said) else self._english(raw, self._undo)

    def select_command(self, raw: str) -> str | None:
        """The English select and move command *raw* is."""
        return self._english(raw, self._select)

    def action_command(self, raw: str) -> str | None:
        """The English app, window, key, sound or mouse command *raw* is; a
        spoken mark ("abre comillas") opens no app."""
        said = self._tidy(raw)
        if any(mark.fullmatch(said) for mark, _ in (*self.marks.quotes, *self.marks.to_english)):
            return None
        return self._web_page(raw) or self._english(raw, self._actions)

    def edit_command(self, raw: str) -> str | None:
        """The English instruction for an edit done in code *raw* is."""
        return self._english(raw, self._edits)

    def word_to_remove(self, raw: str) -> str | None:
        """The words "quita la palabra prueba" takes out ("prueba"), with the
        marks they were said with ("teórico-práctico")."""
        said = EDGES.sub("", raw)
        m = self._remove_word.fullmatch(said.translate(_ONE_SPELLING))
        if not m:
            return None
        words = EDGES.sub("", said[-len(_found(m)["name"]):])
        return self.without_please(words) or words

    def is_fix_word(self, raw: str) -> bool:
        """Whether *raw* is "fix that word"."""
        return self._says(self._fix_word, raw)

    def is_remember(self, raw: str) -> bool:
        """Whether *raw* is "remember that"."""
        return self._says(self._remember, raw)

    def is_change(self, raw: str) -> bool:
        """Whether *raw* is said as a change of its own, an edit's verb first."""
        return self._tidy(raw).partition(" ")[0] in self.change_words

    def without_please(self, words: str) -> str:
        """*words* without a "please" before or after them."""
        return self._please.sub("", words)

    @cached_property
    def change_words(self) -> frozenset:
        """The words a change to the text starts with."""
        return frozenset(self.edit_verbs.split())

    @cached_property
    def spoken_edit(self) -> re.Pattern:
        """What finds "edit that, ..." at the start of a dictation, as
        voice_edit_rules reads its groups."""
        said = _any_of(self.edit_that).replace(r"\ ", r"\s+")
        return re.compile(rf"^\s*(?:{_any_of(self.please)}\s+)?{said}\b"
                          r"(?P<pause>\s*[,.:;!-])?\s*(?P<rest>.*?)\s*$",
                          re.IGNORECASE | re.DOTALL)

    @cached_property
    def step_break(self) -> re.Pattern:
        """What stands between two changes: ", luego", "y también", "y", a comma."""
        link, then = self.and_word, self.then_words
        return re.compile(rf"\s*(?:,\s*(?:{link}\s+)?(?:{then})|\s+{link}\s+(?:{then})"
                          rf"|,?\s+{link}|,)\s+", re.IGNORECASE)

    @cached_property
    def new_layout(self) -> re.Pattern:
        """What finds a word of an edit that may change the lines."""
        return re.compile(rf"\b(?:{self.relayout})\b")

    @cached_property
    def literal_start(self) -> re.Pattern:
        """What finds "literal" before a command, typed as the words after it."""
        return re.compile(rf"^\s*(?:{'|'.join(self.literal)}),?\s+(?P<rest>.+)$",
                          re.IGNORECASE)

    # The patterns, made when the language is first used: only one of them is.
    @cached_property
    def _never_apps(self) -> frozenset:
        return frozenset(self.never_apps.split())

    @cached_property
    def _sentence_words(self) -> frozenset:
        return frozenset(self.sentence_words.split())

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
    def _please(self) -> re.Pattern:
        please = _any_of(self.please)
        return re.compile(rf"^\s*{please}\b[\s,.!?]*|[\s,]*\b{please}[\s.!?]*$", re.IGNORECASE)

    @cached_property
    def _go_to(self) -> re.Pattern:
        return re.compile(rf"^\s*{_any_of(self.go_to)}\s+(?P<page>.+?)[\s.!?]*$",
                          re.IGNORECASE)

    @cached_property
    def _web_search(self) -> re.Pattern:
        return re.compile(rf"^\s*{_any_of(self.web_search)}\s*[,:]?\s+(?!(?:{self.not_searched})\b)"
                          r"(?P<words>(?:(?![.!?]\s+\S).)+?)[\s.!?]*$", re.IGNORECASE)

    def _says(self, command: re.Pattern, raw: str) -> bool:
        """Whether *raw* is *command*, said and not asked about."""
        return not _ASKED_OR_QUOTED.search(raw) and bool(command.fullmatch(self._tidy(raw)))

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
            if english != _A_QUESTION and _ASKED_OR_QUOTED.search(raw):
                return None
            found = _found(m)
            parts = {"n": ""} | {part: self._part(part, words) for part, words in found.items()}
            if "{the app}" in english:
                parts["the app"] = self._app(found["app"], contracted=True)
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
        their capitals. Only a host with a dot in it is a page ("ve a casa"),
        and a search is one sentence, as what follows it is no part of it."""
        raw = self.without_please(raw)
        if m := self._web_search.match(raw):
            return f"web search {m['words']}"
        if not (m := self._go_to.match(raw)):
            return None
        scheme, page = _SCHEME.match(m["page"]).groups()
        page = re.sub(rf"\s+{self.slash}\s+", "/", page, flags=re.IGNORECASE)
        host, slash, path = page.partition("/")
        host = re.sub(rf"\s+{self.dot}\s+", ".", host, flags=re.IGNORECASE)
        # A full stop before a capital ends a sentence: "Ve a casa. No."
        host = re.sub(r"\s*\.(?!\s+[^\W\d_a-zа-я])\s*", ".", host)
        host = re.sub(r"(?i)^www ", "www.", host)
        return f"go to {scheme}{host}{slash}{path}" if _HOST.fullmatch(host) else None

    def _number(self, words: str) -> str | None:
        """*words* ("cinco", "veinticinco", "25") as digits, or None."""
        if words in self.numbers:
            return str(self.numbers[words])
        digits = spoken_numbers.to_digits(words, self.lang)
        return digits if digits.isascii() and digits.isdigit() else None

    def _app(self, said: str, contracted: bool = False) -> str | None:
        """The app *said* names, its article in English, or None for an
        everyday noun ("archivo", which Archivos starts with).

        app_finder takes the start of a name, or one spelled nearly so, only
        for a name said bare, and knows a sentence by its English words. So
        one with *sentence_words* gets a "the", and so does one in Cyrillic:
        Bulgarian and Russian say "открой файл" with no article, which must
        not open Файлы. *contracted* says its article went with the word
        before it ("al Chrome")."""
        if said in self.apps:
            return self.apps[said]
        first, _, rest = re.sub(r"^(l|un|dell)'", r"\1' ", said).partition(" ")
        article, name = (self.articles[first], rest) if first in self.articles and rest \
            else ("the" if contracted else "", said)
        if name in self._never_apps:
            return None
        name, install = _INSTALL.fullmatch(name).group("name", "install")
        name = self.apps.get(name, _MENU_NAMES.get(name, name) if article else name)
        if not article and (self._sentence_words.intersection(name.split())
                            or _CYRILLIC.search(name)):
            article = "the"
        return f"{article} {name}{install or ''}".lstrip()
