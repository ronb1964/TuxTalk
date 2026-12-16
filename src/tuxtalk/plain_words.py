"""Lists put the way a sentence says them, for what TuxTalk tells people."""

from .i18n import tr


def listed(items) -> str:
    """*items*, one or more, as a sentence lists them: "a", "a and b",
    "a, b and c"."""
    if len(items) == 1:
        return items[0]
    return tr("{first} and {last}").format(first=", ".join(items[:-1]), last=items[-1])
