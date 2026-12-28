"""Which of a window's targets (click_targets) a spoken name means, for
"click Save". Pure: words in, positions in the list out.

Names are compared as the words people say: "Open a new tab (Ctrl+T)" is
"open a new tab", GNOME Files' "Documents. Folder" is "documents", "Save
As…" is "save as". A name said whole wins over one that starts with the
words said, and that over one that has them inside it: "click Save" takes
"Save" over "Save As…", and "click open" takes "Open File..." when there's
no "Open". All the targets that match as well as the best are given, so
two "Close" buttons are both found and the user picks one by number.
"""
import re

# Said after the name, a word or two for what kind of thing it is, and the
# kinds (click_targets') each means: "click the Save button", "click the
# Remember me check box". Left out of the name when nothing is called that
# whole. A toggle button is a button there; "menu" is a menu bar's menu or
# a menu's item.
_KINDS = {"button": {"button"}, "link": {"link"}, "tab": {"tab"},
          "menu": {"menu", "menu item"}, "menu item": {"menu item"},
          "check box": {"check box"}, "checkbox": {"check box"}, "box": {"check box"},
          "radio button": {"radio button"}, "toggle button": {"button"},
          "folder": {"entry"}, "file": {"entry"}, "icon": {"entry"}, "item": {"entry"}}
# Said before the name: "click on the Save button".
_LEADING = ("on", "the", "a")
_SHORTCUT = re.compile(r"\((?:ctrl|alt|shift|super|meta|f\d+)[^)]*\)", re.IGNORECASE)
_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")

EXACT, START, INSIDE = 3, 2, 1


def words(text: str) -> list[str]:
    """*text* as the words people say, lower case: no keyboard shortcut in
    brackets, nothing after the first full stop that ends a word ("Documents.
    Folder"), no marks, the underscore or ampersand of a mnemonic gone."""
    text = _SHORTCUT.sub(" ", text.replace("_", "").replace("&", ""))
    text = re.split(r"(?<=\w)\.\s", text, maxsplit=1)[0]
    return [w.replace("’", "'") for w in _WORD.findall(text.lower())]


def _how_well(name: list[str], said: list[str]) -> int:
    """EXACT, START, INSIDE or 0: how the name's words *name* hold *said*."""
    if not said or not name:
        return 0
    if name == said:
        return EXACT
    if name[:len(said)] == said:
        return START
    return INSIDE if any(name[i:i + len(said)] == said
                         for i in range(1, len(name) - len(said) + 1)) else 0


def matches(said: str, names: list[str], kinds: list[str] | None = None) -> list[int]:
    """The positions in *names* of the targets *said* means, all as good a
    match as the best one, in their order; [] for none. *kinds* are the
    targets' kinds, for a kind word said after the name ("Save button")."""
    spoken = words(said)
    while spoken and spoken[0] in _LEADING:
        spoken = spoken[1:]
    found = _best(spoken, names)
    split = _kind_said(spoken) if kinds is not None else None
    if split is None or (found and _how_well(words(names[found[0]]), spoken) == EXACT):
        return found
    # "the Save button": the name without the kind word, among those of
    # that kind only, so a link called Save doesn't hide a "Save As"
    # button; unless something is called that whole (a "Close tab"
    # button). With nothing of that kind, the words are a name after all:
    # "new tab" is Chrome's "Open a new tab" button.
    name, wanted = split
    of_kind = [i for i, kind in enumerate(kinds) if kind in wanted]
    return [of_kind[i] for i in _best(name, [names[i] for i in of_kind])] or found


def _kind_said(spoken: list[str]):
    """(the name's words, the kinds meant) when *spoken* ends in a kind's
    word or two, with words left for the name; else None."""
    for size in (2, 1):
        kinds = _KINDS.get(" ".join(spoken[-size:])) if len(spoken) > size else None
        if kinds is not None:
            return spoken[:-size], kinds
    return None


def _best(spoken: list[str], names: list[str]) -> list[int]:
    """The positions of the names that match *spoken* best, or []."""
    scores = [_how_well(words(name), spoken) for name in names]
    top = max(scores, default=0)
    return [i for i, score in enumerate(scores) if top and score == top]
