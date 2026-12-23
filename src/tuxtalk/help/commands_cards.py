"""The voice commands as cards (help/cards.py), for Help's Commands tab and the
Voice Commands window: one card per section of commands_reference, in its
group's colour, the same in both windows, with two columns, what to say and
what it does.

Each card takes the keyboard focus, so Tab goes card by card, and a screen
reader hears its heading and its commands. With voice commands in another
language (German, Spanish, Russian, ...) each command shows its words first.
"""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from tuxtalk.help import cards
from tuxtalk.commands import reference as ref
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.plain_words import listed

logger = setup_logger(__name__)

# Each group's class in prefs_style.css (its colours) and its icon.
GROUP_LOOK = {
    ref.DICTATION: ("dictation", "format-text-bold-symbolic"),
    ref.FIXING: ("fixing", "edit-undo-symbolic"),
    ref.EDITING: ("editing", "edit-select-all-symbolic"),
    ref.APPS: ("apps", "window-new-symbolic"),
    ref.KEYS: ("keys", "input-keyboard-symbolic"),
    ref.SOUND: ("sound", "audio-volume-high-symbolic"),
}
# The width of the "what to say" column, in the font's characters.
_SAY_CHARS = 30


def labs_line(sections):
    """The line over a group's cards naming the TuxTalk Labs tickboxes its
    Labs cards need, or "" when none do."""
    boxes = dict.fromkeys(s.labs for s in sections if s.labs)
    if not boxes:
        return ""
    need = listed([f"<b>{cards.escape(box)}</b>" for box in boxes])
    return tr("<b>Labs</b>: the cards tagged Labs need {boxes} ticked in "
              "<b>Preferences → Labs</b>.").format(boxes=need)


def follow_settings(window, refresh):
    """While *window* is open, call *refresh* on GTK's thread each time the
    settings are saved: Voice commands in changed in Preferences left an open
    Help or Voice Commands window in the old language until it was opened
    again. *refresh* checks whether anything it shows changed."""
    from gi.repository import Gio, GLib
    from tuxtalk.config import CONFIG_PATH
    try:
        monitor = Gio.File.new_for_path(CONFIG_PATH).monitor_file(Gio.FileMonitorFlags.NONE,
                                                                  None)
    except GLib.Error as e:     # the window then follows them when opened again, as before
        logger.warning(f"Not following the settings while this window is open: {e.message}")
        return None
    monitor.connect("changed", lambda *_: GLib.idle_add(lambda: refresh() and False))
    window.connect("destroy", lambda *_: monitor.cancel())
    return monitor


def command_language() -> str:
    """The language voice commands are said in (Voice commands in): "en", or
    one of settings_schema.COMMAND_LANGUAGES' others ("de", "ru")."""
    from tuxtalk.config import load_config
    return load_config().command_language


def _phrases(command, lang: str) -> tuple:
    """The ways to say *command* shown: in another language (*lang*), that
    language's first; a command only that language has shows only then."""
    return (*command.said_in(lang), *command.said)


def _row(command, say_width, lang):
    """One command: the ways to say it, bold, beside what it does (and its
    note under that); None for a command with no ways to say it in *lang*."""
    phrases = _phrases(command, lang)
    if not phrases:
        return None
    said = ", ".join(f"<b>{cards.escape(p)}</b>" for p in phrases)
    say = cards.label(said, "tt-say")
    say.set_width_chars(_SAY_CHARS)
    say.set_max_width_chars(_SAY_CHARS)
    say.set_valign(Gtk.Align.START)
    say_width.add_widget(say)
    does = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    does.pack_start(cards.label(command.result_in(lang), "tt-does"), False, False, 0)
    if command.note:
        does.pack_start(cards.label(command.note, "tt-note"), False, False, 0)
    row = Gtk.Box(spacing=16)
    row.get_style_context().add_class("tt-card-row")
    row.pack_start(say, False, False, 0)
    row.pack_start(does, True, True, 0)
    return row


def spoken(section, lang="en"):
    """What a screen reader says on *section*'s card: each command, what it
    does, and the notes, the text the card shows."""
    lines = [f"{', '.join(_phrases(c, lang))}: {cards.plain(c.result_in(lang))}"
             + (f". {cards.plain(c.note)}" if c.note else "") for c in section.commands
             if _phrases(c, lang)]
    if section.note:
        lines.append(cards.plain(ref.section_note(section)))
    return ".\n".join(lines)


def section_card(section, say_width, lang="en"):
    """The card of *section*: its heading band, then a row per command, and
    its note; *say_width* lines the "what to say" column up across cards.
    The card takes the keyboard focus, named for a screen reader by its
    heading and read out as its commands: its rows are labels no key reaches."""
    look, icon = GROUP_LOOK[section.group]
    labs = (tr("Needs {box} ticked in Preferences → Labs").format(box=section.labs)
            if section.labs else "")
    head, _labels = cards.card_head(section.title, look, icon, labs=labs)
    rows = cards.card_box(head)
    for command in section.commands:
        if row := _row(command, say_width, lang):
            rows.pack_start(row, False, False, 0)
    if section.note:
        note = cards.label(ref.section_note(section), "tt-note")
        note.get_style_context().add_class("tt-card-row")
        rows.pack_start(note, False, False, 0)
    # Windowless: an EventBox with its own window drops the card's margin
    # and border, so the cards would touch. It only holds the focus.
    card = Gtk.EventBox(visible_window=False, can_focus=True)
    card.get_style_context().add_class("tt-card-focus")
    card.add(rows)
    name = (tr("{title}, needs Labs: {box}").format(title=section.title, box=section.labs)
            if section.labs else section.title)
    card.get_accessible().set_name(name)
    card.get_accessible().set_description(spoken(section, lang))
    return card


def _group_children(group, say_width, found=None):
    """*group*'s cards, under the line naming the Labs tickboxes they need.
    *found*, a dict, gets each card (focusable, outlined) by (group, title)."""
    sections = [s for s in ref.SECTIONS if s.group == group]
    lang = command_language()
    children = [section_card(s, say_width, lang) for s in sections]
    if found is not None:
        for section, card in zip(sections, children, strict=True):
            found[(group, section.title)] = (card, card.get_child())
    if line := labs_line(sections):
        children.insert(0, cards.paragraph(line))
    return children


def group_page(group, extra=None):
    """The Voice Commands window's tab for *group*: its cards, then *extra*
    (markup)."""
    children = _group_children(group, Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL))
    if extra:
        children.append(cards.paragraph(extra))
    return cards.page(children)


# The examples under the Commands tab's cards, as Help's search names them;
# help/pages/commands_examples.txt starts with the same words.
EXAMPLES_TITLE = tr("Usage Examples")


def all_groups_page(title, intro, outro, found):
    """Help's Commands tab: its *title*, *intro* (markup), then each group
    under its own title in its colour, then *outro* (the examples). *found*
    as for _group_children, so Help's search can go to a card; the intro and
    the examples are under the first group, as help_search finds them."""
    say_width = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
    intro_text, examples = cards.paragraph(intro), cards.paragraph(outro)
    found[(ref.GROUPS[0], title)] = (intro_text, intro_text)
    found[(ref.GROUPS[0], EXAMPLES_TITLE)] = (examples, examples)
    children = [cards.page_title(title), intro_text]
    for group in ref.GROUPS:
        children.append(cards.group_title(ref.GROUP_TITLES[group], GROUP_LOOK[group][0])[0])
        children.extend(_group_children(group, say_width, found))
    children.append(examples)
    return cards.page(children)
