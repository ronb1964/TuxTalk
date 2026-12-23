"""What's new: once, at the first start after an update, a small window with
the two or three new things worth trying, each with a button that shows it
(a Show me tour) or goes there (Preferences on its tab).

Only a release with something listed in NEWS shows it, and only to someone
who had TuxTalk before: setup marks the version seen, so a new user's first
day is still hold the key, talk, let go. Which version was last shown is a
small file beside config.toml.
"""
import os
from typing import NamedTuple

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from tuxtalk import __version__, config  # noqa: E402
from tuxtalk.ui import style as ui_style  # noqa: E402
from tuxtalk.help import tours  # noqa: E402
from tuxtalk.first_run import marker as first_run_marker  # noqa: E402
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger  # noqa: E402
from tuxtalk.ui.message_box import close_on_escape  # noqa: E402
from tuxtalk.service_launcher import launch_preferences  # noqa: E402

logger = setup_logger(__name__)

SEEN_FILE = "whats-new-seen"     # beside config.toml (uninstall.CONFIG_NAMES)


class Item(NamedTuple):
    """One new thing: its *title*, a line on it, and its button: *button*'s
    words and what it opens, ("tour", a tour's name) or ("preferences", a tab)."""
    title: str
    text: str
    button: str
    opens: tuple


NEWS = {
    "0.29": (
        Item(tr("Preferences, sorted by what you do"),
             tr("Tabs named for what you do, from Dictation to System, and a short line "
                "under every setting saying what it does. The search understands everyday "
                "words too, and can pass a search on to Help."),
             tr("Open Preferences"), ("preferences", "dictation")),
        Item(tr("Speak two languages?"),
             tr("Pick “Two or more languages” under I speak, in Preferences → Dictation → "
                "Language, and TuxTalk listens for each of them."),
             tr("Go there"), ("preferences", "dictation")),
        Item(tr("Show me tours"),
             tr("Short practice runs, with a box to try things in, like hands-free. "
                "Also in Help."),
             tr("Try hands-free"), ("tour", "hands_free")),
        Item(tr("TuxTalk in your language"),
             tr("Windows, menus and Help in French, German and Spanish, following your "
                "desktop's language, and voice commands in French as a first try."),
             tr("Go there"), ("preferences", "dictation")),
    ),
    "0.30": (
        Item(tr("Lists and paragraphs"),
             tr("Count your points (\u201cfirst, \u2026 second, \u2026\u201d) and they're typed "
                "as a numbered list; a long dictation gets paragraphs where you change subject. "
                "Turn it on in TuxTalk Labs."),
             tr("Go there"), ("preferences", "labs")),
        Item(tr("TuxTalk in your language"),
             tr("Windows, menus and Help in Italian, Portuguese, Bulgarian and Russian too, "
                "and voice commands in each of them as a first try."),
             tr("Go there"), ("preferences", "dictation")),
    ),
}


def release():
    """The release running, as NEWS names it: "0.29" for 0.29.2."""
    return ".".join(__version__.split(".")[:2])


def _seen_path():
    return os.path.join(os.path.dirname(config.CONFIG_PATH), SEEN_FILE)


def _seen():
    """The release whose What's new was last shown (or marked seen), or ""."""
    try:
        with open(_seen_path(), encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""       # never shown: a new install, or an update from before it
    except (OSError, UnicodeDecodeError) as e:
        logger.warning(f"Couldn't read which What's new was last shown: {e}")
        return ""


def mark_seen():
    """Remember that this release's What's new needn't show: shown, or
    TuxTalk set up new with it. A failed write is logged; it shows again."""
    try:
        os.makedirs(os.path.dirname(_seen_path()), exist_ok=True)
        with open(_seen_path(), "w", encoding="utf-8") as f:
            f.write(release())
    except OSError as e:
        logger.warning(f"Could not remember that What's new was shown: {e}")


def due():
    """This release's news, when it hasn't been shown to someone who had
    TuxTalk before; else ()."""
    if first_run_marker.is_first_run() or _seen() == release():
        return ()
    return NEWS.get(release(), ())


def _open(opens):
    """Do what an item's button says (Item.opens)."""
    kind, name = opens
    if kind == "tour":
        tours.show(name)
    else:
        launch_preferences(name)


def _item(item):
    """An item's card: title, line, button."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    title = Gtk.Label(label=item.title, xalign=0)
    title.get_style_context().add_class("setting-name")
    text = Gtk.Label(label=item.text, xalign=0, wrap=True, width_chars=50, max_width_chars=58)
    text.get_style_context().add_class("setting-description")
    button = Gtk.Button(label=item.button, halign=Gtk.Align.START)
    # Several say "Go there": a screen reader going button to button hears where.
    button.get_accessible().set_description(item.title)
    button.connect("clicked", lambda _b: _open(item.opens))
    for widget in (title, text, button):
        box.pack_start(widget, False, False, 0)
    frame = Gtk.Frame()
    frame.set_shadow_type(Gtk.ShadowType.NONE)
    frame.get_style_context().add_class("prefs-card")
    frame.add(box)
    return frame


def window(news):
    """The What's new window for *news* (Items), not yet shown."""
    win = Gtk.Window(title=tr("What's new in TuxTalk"))
    win.set_position(Gtk.WindowPosition.CENTER)
    # Wide enough that GTK doesn't size the wrapped lines at their narrowest,
    # which left the window a third empty.
    win.set_default_size(500, -1)
    ui_style.use_tuxtalk_style(win)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    for side in ("top", "bottom", "start", "end"):
        getattr(box, f"set_margin_{side}")(18)
    heading = Gtk.Label(label=tr("New in TuxTalk {version}").format(version=release()), xalign=0)
    heading.get_style_context().add_class("section-title")
    box.pack_start(heading, False, False, 0)
    for item in news:
        box.pack_start(_item(item), False, False, 0)
    close = Gtk.Button(label=tr("Close"), halign=Gtk.Align.END)
    close.connect("clicked", lambda _b: win.destroy())
    box.pack_start(close, False, False, 0)
    win.add(box)
    close_on_escape(win)
    return win


def show_once():
    """Show this release's What's new if it's due, and remember it was.
    True when it showed."""
    news = due()
    if not news:
        return False
    mark_seen()
    win = window(news)
    # It can come up mid-dictation: typing must not land in it.
    win.set_focus_on_map(False)
    win.show_all()
    logger.info(f"Showed What's new for {release()}")
    return True
