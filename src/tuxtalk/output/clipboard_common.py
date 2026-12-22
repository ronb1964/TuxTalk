"""What the two clipboards share, clipboard's (Wayland's, and the choice
between the two) and x11_clipboard's: the types a copy is offered and
saved in, the markers for what was saved, and how long a step may wait."""
import time

RESTORE_DELAY_S = 0.5           # apps read the clipboard asynchronously after Ctrl+V
MAX_SAVED_BYTES = 20 * 1024 * 1024
# wl-copy is given TEXT_TYPES[0]: left to guess, it takes text starting
# "From " for a mailbox and offers it only as application/mbox, which no
# app pastes.
TEXT_TYPES = ("text/plain;charset=utf-8", "text/plain", "UTF8_STRING", "STRING", "TEXT")
NOTHING = object()          # nothing saved (setting off, or the clipboard couldn't be read)
EMPTY = object()            # the clipboard was empty before the paste
UNREADABLE = object()       # the primary selection couldn't be read: left as it is
# Offered only by a file manager's copy (GNOME Files, Dolphin), never a browser's link.
FILE_MANAGER_TYPES = ("x-special/gnome-copied-files", "application/x-kde4-urilist",
                      "application/x-kde-cutselection")


def time_left(deadline, at_most):
    """How long one step may wait: *at_most* seconds, or what's left before
    *deadline* (a time.monotonic() time, or None for none) when that's less."""
    if deadline is None:
        return at_most
    return max(0.0, min(at_most, deadline - time.monotonic()))


def best_type(types):
    """The type to save: copied files as files, plain text if offered, a
    picture as PNG, otherwise the first one.

    Only one type is kept on Wayland, because wl-copy offers only one: rich
    text comes back as plain text, and files cut in a file manager come back
    as copied (the cut marker is a second type). PNG, as Qt apps (Gwenview,
    Okular) list their own application/x-qt-image first."""
    if "text/uri-list" in types and any(t in types for t in FILE_MANAGER_TYPES):
        return "text/uri-list"      # files copied in a file manager, not a link
    for wanted in (*TEXT_TYPES, "image/png"):
        if wanted in types:
            return wanted
    return types[0] if types else None
