"""Lists put the way a sentence says them, for what TuxTalk tells people."""


def listed(items) -> str:
    """*items*, one or more, as a sentence lists them: "a", "a and b",
    "a, b and c"."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
