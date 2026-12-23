"""The words of clicking by name (click_by_name): "click Save", "show
numbers", and while numbers show, "click seven", "seven" or "hide numbers".

Like the other command parsers this is pure and whole-recording only, so a
sentence that merely has "click" in it is typed. "click" with a name works
at any time; a number alone is an everyday word, so it counts only while
numbers show, as a mouse grid's do while a grid shows (mouse_phrases).
"""
import re
from dataclasses import dataclass

from tuxtalk.pointer.mouse_phrases import cell_number


@dataclass(frozen=True)
class ClickRequest:
    """Press what's called *name* in the window with the focus, or the
    thing showing *number*."""

    name: str = ""
    number: int | None = None


@dataclass(frozen=True)
class NumbersRequest:
    """Put a number beside everything that can be clicked ("show"), or take
    them down ("hide")."""

    action: str


_SHOW = frozenset({"show numbers", "show the numbers", "show me the numbers", "number them",
                   "number the buttons", "show button numbers"})
_HIDE = frozenset({"hide numbers", "hide the numbers", "close numbers", "numbers off"})
_CLICK = re.compile(r"click (?:on )?(?P<name>.+)")
_PICK = re.compile(r"(?:click |choose |pick )?(?:number )?(?P<number>.+)")


def parse(said: str, numbers: bool) -> ClickRequest | NumbersRequest | None:
    """The click request *said* (command_phrases' normalized form) is, or
    None. *numbers*: numbers show, so a number alone picks one."""
    if said in _SHOW:
        return NumbersRequest("show")
    if said in _HIDE or (numbers and said == "cancel"):
        return NumbersRequest("hide")
    if numbers and (m := _PICK.fullmatch(said)) and (number := cell_number(m["number"])):
        return ClickRequest(number=number)
    if m := _CLICK.fullmatch(said):
        return ClickRequest(name=m["name"])
    return None
