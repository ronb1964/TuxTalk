"""What the service remembers of the dictation in progress: its entry in
Recent Dictations (one per recording, added to phrase by phrase when Type
at pause is on), and its screen copy, the text it believes is in the box,
which voice edits and "edit that" work from. The copy is dropped as soon as
it can't be trusted."""
import time

from tuxtalk.desktop import focused_window
from tuxtalk.service import history, recording_state as rs
from tuxtalk.text.normalize import LINE_BREAK


def remember_said(text: str, chunked: bool, message, takes_back: str = "") -> str:
    """Put *text* in Recent Dictations, one entry per recording: a phrase of
    a recording typed at pauses (*chunked*) adds to its recording's entry,
    kept on its *message* (recording_state.Message.said), while that's
    listed: cleared since, the phrase starts an entry of its own, and the
    cleared ones stay out, as does a phrase cleared as it was saved (or
    where when it began can't be read), and earlier ones never saved where
    it can't be told they weren't (_unsure_of). *takes_back* is the end of
    that entry a correction across a pause replaced ("Meet at three. " for
    "Meet at four"), with words of the last dictation before it where the
    recording carried its sentence on: those stay in that one's entry.
    Returns the entry as it was before, for unsay."""
    text = text.replace(LINE_BREAK, "\n")
    seen = history.cleared_at()     # a clear from here on keeps this phrase out too
    old = message.said if chunked else ""
    if not old:
        _begin_entry(message, seen)
    if takes_back.endswith(old):
        base, text = "", text.removeprefix(takes_back.removesuffix(old))
    else:
        base = old.removesuffix(takes_back)
    message.said = base + text
    unsure = bool(old) and _unsure_of(message)
    if not unsure and _keep_unless_cleared(message):
        return old
    message.said = ""
    # Cleared since the entry began: the phrase alone, unless the clear may
    # have come after it began, which can't be told without its time.
    if old and (unsure or seen != history.UNKNOWN):
        message.said, old = text, ""
        _begin_entry(message, seen)
        if not _keep_unless_cleared(message):
            message.said = ""
    return old


def remember_boundary(tail: str, message) -> None:
    """*tail*, the mark or space typed between two of *message*'s phrases
    (type_at_pause), on the end of its recording's entry; nowhere where
    that's gone with a Clear History, and the next phrase starts an entry
    of its own: a "." is no dictation."""
    if not message.said:
        return
    message.said += tail.replace(LINE_BREAK, "\n")
    if _unsure_of(message) or not _keep_unless_cleared(message):
        message.said = ""


def becomes_last(message) -> None:
    """*message*'s words went in, or may have: it's the last dictation now.
    The audio of the one before was kept for this one only."""
    if message is not rs.state.last_message:
        rs.state.last_message.heard_last = None
    rs.state.last_message = message


def let_go_once_cleared() -> None:
    """Clear History, which the tray's process runs, takes the last
    dictation's audio too (Message.heard_last)."""
    last = rs.state.last_message
    if last.heard_last is not None and history.cleared_at() != last.clear_seen:
        last.heard_last = None


def unsay(message, before: str) -> None:
    """Undo the last remember_said of *message*, which returned *before*:
    the text went into Recent Dictations first and was then refused for a
    password field, so it may be the password itself (history.forget)."""
    said, message.said = message.said, before
    if message.listed_as == said:
        message.listed_as = before or None
    history.forget(said, put_back=before)


def say_instead(text: str, tried: str, message) -> None:
    """*text* was typed, or tried, instead of *tried*, which *message*'s last
    remember_said added to its Recent Dictations entry: words fitted to the
    cursor, typed as heard instead (pipeline._deliver). They take its place, after the recording's
    earlier phrases (_keep_unless_cleared); nowhere where that kept them
    out, or where they were never saved and may have been cleared since
    (_unsure_of)."""
    if not message.said or _unsure_of(message):
        return
    tried = tried.replace(LINE_BREAK, "\n")
    message.said = message.said.removesuffix(tried) + text.replace(LINE_BREAK, "\n")
    _keep_unless_cleared(message)


def _begin_entry(message, seen: int) -> None:
    """*message*'s words start an entry of their own, from a list as last
    cleared at *seen* (history.cleared_at)."""
    message.listed_as, message.clear_seen = None, seen


def _unsure_of(message) -> bool:
    """Whether *message*'s words, never saved yet, may have been said before
    a Clear History: when the list was last cleared couldn't be read as its
    entry began (history.UNKNOWN), and a clear can't be told from that
    since. A listed entry tells: a clear takes it."""
    return message.listed_as is None and message.clear_seen == history.UNKNOWN


def _keep_unless_cleared(message) -> bool:
    """Make *message*'s Recent Dictations entry what it said (Message.said):
    in place of the one saved for it (Message.listed_as), or added where
    none was saved, as long as Recent Dictations wasn't cleared since its
    entry began. False where it was, so the cleared words stay out and
    nothing is added; True otherwise, saved or not (a full runtime folder:
    the next phrase tries again)."""
    if message.listed_as is None:
        done = history.add_entry(message.said, since=message.clear_seen)
    else:
        done = history.replace_entry(message.listed_as, message.said, since=message.clear_seen)
    if done is None:
        message.listed_as = None
        return False
    if done:
        message.listed_as = message.said
    return True


def remember_shown(piece: str, chunked: bool, ok: bool, message) -> None:
    """*piece* was just typed (*ok*) or tried: add it to the screen copy of
    *message*'s recording. The copy is only trusted while every piece
    landed, in one window, one after the other."""
    if not chunked or message.shown_window is None:
        message.shown, message.shown_window = "", where_typed()
    if message.shown is None:
        return
    if ok and focused_window.same_window(message.shown_window, where_typed()) is not False:
        message.shown += piece
    else:
        message.shown = None


def on_screen() -> str:
    """The last dictation as it is on screen, ending at the cursor: every
    phrase of its recording since the last Enter while its screen copy can
    be trusted, else what it typed last (undo's record). What "fix that
    word" and "edit that" both work on."""
    typed = rs.state.last_inserted_text
    shown = rs.state.last_message.shown
    return shown if typed and shown and shown.endswith(typed) else typed


def edges() -> tuple | None:
    """The text on either side of the last dictation when it was typed (its
    message's edges), while on_screen is that whole dictation; else None."""
    message = rs.state.last_message
    return message.edges if message.shown and on_screen() == message.shown else None


def where_typed():
    """(class, which window) the last piece went to, as focused_window looks."""
    return rs.state.last_inserted_window, rs.state.last_inserted_where[1]


def forget_after_key(key: str, why: str) -> None:
    """TuxTalk pressed *key* ("ENTER" or "TAB") after a dictation, for *why*:
    what's behind it is out of reach of undo, "edit that" and voice moves,
    which would count on a dictation that's gone. After Enter, "edit that"
    says it was sent. Run on the dictation worker in the same step as the
    key (delivery.press_key), so nothing can be typed between them."""
    rs.state.last_inserted_text, rs.state.nav_context = "", None
    if key == "ENTER":
        rs.state.sent = {"at": time.monotonic(), "automatic": why.startswith("Send each")}


def trim_shown(tail: str, count: int) -> None:
    """*count* characters were backspaced off *tail*, the newest typing."""
    last = rs.state.last_message
    if last.shown is not None:
        last.shown = (last.shown[:len(last.shown) - count]
                      if tail and last.shown.endswith(tail) else None)


def forget_shown() -> None:
    """The cursor moved or the text changed: the screen copy of the last
    dictation can't be trusted."""
    rs.state.last_message.shown = None
