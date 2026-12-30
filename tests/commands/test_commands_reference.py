"""Every voice command Help and the Voice Commands window list really works.

Both screens show one table (commands_reference). Before, each had its own
list, and they had drifted: each knew phrases the other didn't. Here every
phrase in the table goes through the code that recognises it.
"""
import re

import gi

import pytest

from tuxtalk.ai import cleanup as ai_cleanup
from tuxtalk.apps import app_commands, app_finder
from tuxtalk.commands import (command_phrases, reference as commands_reference, german_edits,
                              key_commands, voice_commands, voice_edit_rules, voice_navigation)
from tuxtalk import explain
from tuxtalk.text import normalize, spoken_quotes, undo
from tuxtalk.help import commands_cards, outline as help_outline, text as help_text
from tuxtalk.pointer import mouse_phrases
from tuxtalk.pointer.click_phrases import ClickRequest, NumbersRequest

PHRASES = [(c.kind, phrase) for s in commands_reference.SECTIONS for c in s.commands
           for phrase in c.said]


def _plain(markup):
    return re.sub(r"<[^>]+>", "", markup)


def _opened(phrase):
    """What to say before *phrase*: a closing quote closes one that's open
    ("unquote" with none open is the word)."""
    return "open quote " if re.fullmatch(spoken_quotes.CLOSING, phrase) else ""


# What each listed "click" phrase makes: a click by the name said, a
# number picked, the numbers shown or hidden. A phrase listed without its
# line here fails, so a new one gets checked too.
_CLICK_MEANS = {
    "click Save": ClickRequest(name="save"), "click on Open": ClickRequest(name="open"),
    "click the save button": ClickRequest(name="the save button"),
    "klick auf Speichern": ClickRequest(name="speichern"),
    "auf Speichern klicken": ClickRequest(name="speichern"),
    **dict.fromkeys(("two", "click two", "zwei", "klick zwei"), ClickRequest(number=2)),
    **dict.fromkeys(("show numbers", "Nummern anzeigen"), NumbersRequest("show")),
    **dict.fromkeys(("hide numbers", "Nummern ausblenden"), NumbersRequest("hide")),
}


@pytest.mark.parametrize("kind,phrase", PHRASES)
def test_each_listed_phrase_is_recognised(kind, phrase, monkeypatch):
    if kind == "inline":
        # Said mid-sentence, the words turn into punctuation or formatting.
        typed = normalize.normalize_text(
            f"{_opened(phrase)}apple {phrase} banana {_opened(phrase)}{phrase} cherry")
        assert phrase not in typed.lower()
    elif kind == "key":
        key = "TAB" if "tab" in phrase else "ENTER"
        assert key_commands.split_key_command(f"see you at noon, {phrase}")[1] == key
    elif kind == "undo":
        assert undo.detect_undo_command(phrase) is not None
    elif kind == "fix":
        opened = []
        monkeypatch.setattr(explain, "start_helper_window", lambda *args: opened.append(args))
        # As the speech model writes it: a capital and a period.
        assert voice_commands.handle_fix_word(f"{phrase.capitalize()}.", False)
        assert opened[0][0] == "tuxtalk.fix_word_dialog"
    elif kind == "remember":
        assert voice_commands._said(f"{phrase.capitalize()}.") in voice_commands._REMEMBER_PHRASES
    elif kind == "click":
        assert command_phrases.parse(
            phrase, navigation=False, actions=True, numbers=True) == _CLICK_MEANS[phrase]
    elif kind == "edit":
        assert voice_edit_rules.spoken_edit(phrase)
    elif kind == "tone":
        assert voice_edit_rules.tone_at_end(phrase) or voice_edit_rules.spoken_edit(phrase)
    elif kind == "select":
        assert voice_navigation.parse(phrase) is not None
    elif kind == "action":
        assert command_phrases.parse(phrase, navigation=False, actions=True) is not None
    elif kind == "mouse":
        assert command_phrases.parse(phrase, navigation=False, actions=True, grid=True)
    elif kind == "correction":
        assert ai_cleanup.has_correction(f"Meet at 3, {phrase}, 4.")
    elif kind == "literal":
        word = re.sub(r"^(literal|the word) ", "", phrase)
        assert normalize.normalize_text(f"apple {phrase} banana") == f"Apple {word} banana."
    elif kind == "exact":
        assert _DONE_IN_CODE[phrase] == (
            "DELETE" if voice_edit_rules.is_delete(phrase)
            else voice_edit_rules.mechanical_edit(_EDITED, phrase))
    elif kind == "format":
        assert voice_edit_rules.formatting(phrase) in (["bold"], ["italic"], ["underline"])
    else:
        # Any wording works: the AI reads it, nothing in code takes it.
        assert kind == "instruction"
        assert not _done_in_code(phrase) and voice_edit_rules.formatting(phrase) is None


def _own_phrases(lang):
    """(kind, phrase, what its row shows) for each phrase listed in command
    language *lang*."""
    return [(c.kind, phrase, c.result_in(lang)) for s in commands_reference.SECTIONS
            for c in s.commands for phrase in c.said_in(lang)]


def _marks_and_keys(lang):
    """_own_phrases of the marks, breaks and keys said while dictating; the
    other commands of these languages are tested in tests/command_languages."""
    return [row for row in _own_phrases(lang) if row[0] in ("inline", "key", "literal")]


GERMAN, SPANISH, FRENCH = _own_phrases("de"), _marks_and_keys("es"), _marks_and_keys("fr")


@pytest.mark.parametrize("kind,phrase,result", GERMAN)
def test_each_german_phrase_listed_works_with_german_commands_on(kind, phrase, result,
                                                                 monkeypatch):
    from tuxtalk.service import live_settings
    monkeypatch.setattr(live_settings, "command_language", "de")
    if kind == "inline":
        typed = normalize.normalize_text(f"Apfel {phrase} Birne {phrase} Kirsche", lang="de")
        # Every word of it used up: "weicher" left of "weicher Zeilenumbruch"
        # would be a word typed that wasn't meant.
        left = [word for word in phrase.lower().split()
                if re.search(rf"\b{re.escape(word)}\b", typed.lower())]
        assert not left, typed
        # What the list shows for it, once for each time it was said (the
        # closing full stop is the dictation's own).
        symbol = result.split(" ")[0]
        if len(symbol) == 1:
            assert typed.count(symbol) == 2 + (symbol == ".")
        elif result.startswith(("tab character", "three spaces")):
            assert typed.count("\t" if result.startswith("tab") else "   ") == 2
        elif "line break" in result:
            breaks = 2 if result.startswith("double") else 1
            assert typed.count(normalize.LINE_BREAK) == 2 * breaks
    elif kind == "key":
        key = "TAB" if "tab" in phrase.lower() else "ENTER"
        assert key_commands.split_key_command(f"Bis morgen, {phrase}", "de")[1] == key
    elif kind == "undo":
        assert undo.detect_undo_command(phrase, "de") is not None
    elif kind == "fix":
        opened = []
        monkeypatch.setattr(explain, "start_helper_window", lambda *args: opened.append(args))
        assert voice_commands.handle_fix_word(f"{phrase.capitalize()}.", False)
    elif kind == "remember":
        assert (voice_commands._said(f"{phrase.capitalize()}.")
                in voice_commands._GERMAN_REMEMBER_PHRASES)
    elif kind == "click":
        assert command_phrases.parse(phrase, navigation=False, actions=True, numbers=True,
                                     lang="de") == _CLICK_MEANS[phrase]
    elif kind == "edit":
        assert voice_edit_rules.spoken_edit(phrase, "de")
    elif kind == "select":
        assert voice_navigation.parse(phrase, "de") is not None
    elif kind == "action":
        assert command_phrases.parse(phrase, navigation=False, actions=True, lang="de")
    elif kind == "mouse":
        assert command_phrases.parse(phrase, navigation=False, actions=True, grid=True,
                                     lang="de")
    elif kind == "exact":
        assert _DONE_IN_CODE_DE[phrase] == (
            "DELETE" if voice_edit_rules.is_delete(phrase, "de")
            else voice_edit_rules.mechanical_edit(_EDITED_DE, phrase, "de"))
    elif kind == "format":
        assert voice_edit_rules.formatting(phrase, "de") in (["bold"], ["italic"],
                                                            ["underline"])
    elif kind == "instruction":
        assert not _done_in_code(phrase, "de") and voice_edit_rules.formatting(phrase, "de") is None
    else:
        assert kind == "literal"
        word = re.sub(r"^(wörtlich|das Wort) ", "", phrase)
        # After a pause, where "wörtlich" is the command and not "literally".
        typed = normalize.normalize_text(f"Apfel, {phrase} Birne", lang="de")
        assert typed == f"Apfel, {word} Birne."


def _literal_rows(lang):
    return [c for s in commands_reference.SECTIONS for c in s.commands
            if c.kind == "literal" and c.said_in(lang)]


@pytest.mark.parametrize("command", _literal_rows("de"))
def test_with_german_on_a_literal_row_shows_what_its_english_ways_type(command):
    """German on, a row shows "wörtlich Punkt" beside "literal period": each
    types its own word, and the row says which."""
    for phrase in command.said:
        word = re.sub(r"^(literal|the word) ", "", phrase)
        assert normalize.normalize_text(f"Apfel, {phrase} Birne", lang="de") == (
            f"Apfel, {word} Birne.")
        assert f'"{word}"' in command.result_in("de")


@pytest.mark.parametrize("command", _literal_rows("es"))
def test_with_spanish_on_a_literal_row_shows_what_its_english_ways_type(command):
    """Spanish on, a row shows "literal punto" beside "literal period": each
    types its own word, and the row says which."""
    for phrase in command.said:
        word = re.sub(r"^(literal|the word) ", "", phrase)
        assert normalize.normalize_text(f"Escribe {phrase} aquí", lang="es") == (
            f"Escribe {word} aquí.")
        assert f'"{word}"' in command.result_in("es")


# What each exact edit listed makes of _EDITED: done in code, not by the AI.
_EDITED = "one, two Testing\n    - three"
_DONE_IN_CODE = {
    "make this all caps": "ONE, TWO TESTING\n    - THREE",
    "make this lower case": "one, two testing\n    - three",
    "make this title case": "One, Two Testing\n    - Three",
    "indent this": "    one, two Testing\n        - three",
    "unindent this": "one, two Testing\n- three",
    "make this a bulleted list": "- one, two Testing\n    - three",
    "make this a numbered list": "1. one, two Testing\n    2. three",
    "remove the commas": "one two Testing\n    - three",
    "remove the word testing": "one, two\n    - three",
    "remove the bullets": "one, two Testing\n    three",
    "delete this": "DELETE",
}


# The same in German, with the word its "das Wort Test entfernen" takes out.
_EDITED_DE = "eins, zwei Test\n    - drei"
_DONE_IN_CODE_DE = {
    "alles in Großbuchstaben": "EINS, ZWEI TEST\n    - DREI",
    "alles in Kleinbuchstaben": "eins, zwei test\n    - drei",
    "jedes Wort großschreiben": "Eins, Zwei Test\n    - Drei",
    "das einrücken": "    eins, zwei Test\n        - drei",
    "Einzug verkleinern": "eins, zwei Test\n- drei",
    "als Aufzählung": "- eins, zwei Test\n    - drei",
    "als nummerierte Liste": "1. eins, zwei Test\n    2. drei",
    "die Kommas entfernen": "eins zwei Test\n    - drei",
    "das Wort Test entfernen": "eins, zwei\n    - drei",
    "die Aufzählungszeichen entfernen": "eins, zwei Test\n    drei",
    "das löschen": "DELETE",
}


def _done_in_code(phrase, lang="en", edited=_EDITED):
    """An edit made in code, not by the AI: a change to the text, or Delete."""
    changed = voice_edit_rules.mechanical_edit(edited, phrase, lang)
    return changed is not None or voice_edit_rules.is_delete(phrase, lang)


def test_a_symbol_comes_out_as_the_symbol_listed():
    for section in commands_reference.SECTIONS:
        for command in section.commands:
            if command.kind == "inline" and len(command.result) == 1:
                for phrase in command.said:
                    said = f"{_opened(phrase)}apple {phrase} banana"
                    assert command.result in normalize.normalize_text(said)


def test_formatting_comes_out_as_listed():
    """Not only gone from the text: each makes what the table says."""
    made = {"line break": normalize.LINE_BREAK, "double line break": normalize.LINE_BREAK * 2,
            "three spaces": "apple   banana", "tab character": "apple\tbanana"}
    checked = 0
    for section in commands_reference.SECTIONS:
        for command in section.commands:
            result = command.result.split(" (")[0]
            if command.kind != "inline" or result not in made:
                continue
            for phrase in command.said:
                typed = normalize.normalize_text(f"apple {phrase} banana")
                assert made[result].lower() in typed.lower(), phrase
                assert normalize.LINE_BREAK * 3 not in typed, phrase
                if result == "line break":
                    assert normalize.LINE_BREAK * 2 not in typed, phrase
                checked += 1
    assert checked == 9, "a formatting command was added: give it a line in *made*"


@pytest.fixture
def window_text():
    """Every tab of the Voice Commands window, as one text."""
    from gtk_text import tree_text
    from tuxtalk.help import voice_commands_dialog
    dialog = voice_commands_dialog.show_voice_commands_dialog()
    try:
        return "\n".join(tree_text(dialog))
    finally:
        dialog.destroy()


def _say_columns(root):
    """Each card row's "what to say" column, as its text."""
    from gi.repository import Gtk
    from gtk_text import widgets
    return [w.get_text() for w in widgets(root)
            if isinstance(w, Gtk.Label) and w.get_style_context().has_class("tt-say")]


def _labels(root):
    """The text of every label in *root*: what shows, without tooltips."""
    from gi.repository import Gtk
    from gtk_text import widgets
    return "\n".join(w.get_text() for w in widgets(root) if isinstance(w, Gtk.Label))


@pytest.fixture
def screens(monkeypatch):
    """Help's Commands page and the Voice Commands window, built, not shown."""
    from gi.repository import Gtk
    from gtk_text import widgets
    from tuxtalk import config
    from tuxtalk.help import dialog as help_dialog, voice_commands_dialog
    monkeypatch.setattr(config, "load_config", config.Settings)
    monkeypatch.setattr(Gtk.Window, "show_all", lambda self: None)
    monkeypatch.setattr(Gtk.Window, "present", lambda self: None)
    help_window = help_dialog.show_help_dialog()
    window = voice_commands_dialog.show_voice_commands_dialog()
    notebook = next(w for w in widgets(help_window) if isinstance(w, Gtk.Notebook))
    commands = next(notebook.get_nth_page(n) for n in range(notebook.get_n_pages())
                    if notebook.get_tab_label_text(notebook.get_nth_page(n)) == "Commands")
    yield commands, window
    help_window.destroy()
    window.destroy()


def test_both_screens_show_every_command_on_its_own_row(screens):
    """Each command's phrases, on a row of their own, in both (German's own
    quotes only with German commands on)."""
    listed = [", ".join(c.said) for s in commands_reference.SECTIONS for c in s.commands
              if c.said]
    for screen in screens:
        assert _say_columns(screen) == listed


def test_the_voice_commands_window_keeps_each_note(window_text):
    """It said that "press tab" at the end presses Tab, and which keys
    clearing the box presses; a note only Help showed was lost there."""
    for section in commands_reference.SECTIONS:
        for command in section.commands:
            if command.note:
                assert _plain(command.note) in window_text, command.note


def test_both_screens_say_which_labs_tickbox_each_group_needs(screens):
    """In text that shows, not only a tooltip a keyboard never reaches."""
    for group in commands_reference.GROUPS:
        sections = [s for s in commands_reference.SECTIONS if s.group == group]
        line = _plain(commands_cards.labs_line(sections))
        for screen in screens:
            assert (line in _labels(screen)) if line else True, group
        for section in sections:
            if section.labs:
                assert section.labs in line
    boxes = {s.labs for s in commands_reference.SECTIONS} - {""}
    assert boxes == {commands_reference.LABS_EDIT, commands_reference.LABS_SELECT,
                     commands_reference.LABS_ACTIONS}


def test_the_labs_tickboxes_named_are_the_ones_in_preferences(prefs_window):
    from gi.repository import Gtk
    from gtk_text import widgets
    window = prefs_window()
    shown = {w.get_label() for w in widgets(window.window) if isinstance(w, Gtk.CheckButton)}
    for box in (commands_reference.LABS_EDIT, commands_reference.LABS_SELECT,
                commands_reference.LABS_ACTIONS):
        assert box in shown, box


def test_help_says_what_can_i_say_needs_labs(help_pages):
    """Said with the box unticked, "what can I say" is typed as words."""
    assert command_phrases.parse("what can I say", navigation=False, actions=False) is None
    intro = help_pages["Commands"].split("what can I say", 1)[0]
    assert commands_reference.LABS_ACTIONS in " ".join(intro.split())


def test_a_screen_reader_hears_each_card_by_its_heading_and_commands():
    """Its rows are labels no key reaches: the card that takes the focus
    carries them."""
    from gi.repository import Gtk
    for section in commands_reference.SECTIONS:
        card = commands_cards.section_card(section, Gtk.SizeGroup())
        accessible = card.get_accessible()
        assert card.get_can_focus()
        assert accessible.get_name().startswith(section.title)
        if section.labs:
            assert section.labs in accessible.get_name()
        else:
            assert "Labs" not in accessible.get_name()
        for command in section.commands:
            for phrase in command.said:
                assert phrase in accessible.get_description()
            if command.said:
                assert _plain(command.result) in accessible.get_description()


def test_a_heading_with_an_ampersand_still_shows():
    from gi.repository import Gtk
    from gtk_text import widgets
    section = commands_reference.Section("Apps & Windows", commands_reference.APPS, ())
    card = commands_cards.section_card(section, Gtk.SizeGroup())
    texts = [w.get_text() for w in widgets(card) if isinstance(w, Gtk.Label)]
    assert "Apps & Windows" in texts


def test_both_screens_show_the_one_literal_words_list(help_pages, window_text):
    """Help and the Voice Commands window each had their own, worded
    differently."""
    for page in (help_pages["Commands"], window_text):
        assert page.count("Literal Words") == 1
        assert "It works with: comma, period, full stop" in page


def test_help_shows_commands_right_after_start_here_and_problems_last(help_pages):
    titles = list(help_pages)
    assert titles[:2] == ["Start Here", "Commands"]
    assert titles[-2:] == ["Tips", "Problems"]


def test_every_command_phrase_help_spells_out_works(monkeypatch):
    """Help can't list a desktop command the parser doesn't know."""
    from tuxtalk import config
    monkeypatch.setattr(config, "load_config", lambda: config.Settings(hotkey="F6"))
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    writing = next(text for title, text in help_text.tabs() if title == "Writing")
    shown = ("Snapping and moving windows", "Desktops", "Sound and music",
             "Lock, screenshot and help")
    body = "\n".join(s.body for part in help_outline.parse(writing).parts
                     for s in part.sections if s.title in shown)
    phrases = [p for p in re.findall(r"<b>([^<]+)</b>", body) if p != "F6"]
    assert len(phrases) > 20
    for phrase in phrases:
        assert command_phrases.parse(phrase, navigation=False, actions=True), phrase


# The other way round: each fixed rule of the parsers (a key or desktop
# action, a window verb, a top-level alternative of a fixed phrase, an exact
# edit, an undo unit, a spoken mark) is shown by a phrase here, so such a
# command added without a row fails these. A new wording of an action
# already listed, or an alternative nested inside a phrase, isn't caught;
# nor are the other wordings of "remember that" and the click numbers
# ("remember those words", "number them", "close numbers"), left off the
# list on purpose so a row doesn't grow long.

def _listed(kind, lang=None):
    """The phrases listed for commands of *kind*: the English ones, or with
    *lang* that language's own."""
    return [p for s in commands_reference.SECTIONS for c in s.commands if c.kind == kind
            for p in (c.said if lang is None else c.said_in(lang))]


def _requests():
    return [command_phrases.parse(p, navigation=False, actions=True) for p in _listed("action")]


def test_every_select_and_move_command_is_listed():
    listed = _listed("select")
    missing = [pattern.pattern for pattern, _build in voice_navigation._COMPILED
               if not any(pattern.match(phrase) for phrase in listed)]
    assert missing == []


def test_every_key_command_is_listed():
    keys = {r.name for r in _requests() if isinstance(r, command_phrases.KeyRequest)}
    assert keys == set(command_phrases.KEY_PHRASES.values()) | {"scroll up", "scroll down"}


def test_every_desktop_command_is_listed():
    actions = {r.action for r in _requests() if isinstance(r, command_phrases.DesktopRequest)}
    assert actions == command_phrases.DESKTOP_ACTIONS


def test_every_sound_music_and_system_command_is_listed():
    made = {(type(r).__name__, r.action) for r in _requests()
            if isinstance(r, (command_phrases.SoundRequest, command_phrases.MusicRequest,
                              command_phrases.SystemRequest))}
    assert made == {("SoundRequest", a) for a in ("volume up", "volume down", "mute", "unmute")} \
        | {("MusicRequest", a) for a in ("pause", "play", "next", "previous")} \
        | {("SystemRequest", a) for a in ("lock", "screenshot", "window screenshot", "commands")}


def _alternatives(pattern):
    """*pattern*'s top-level alternatives ("a|b(?:c|d)" -> "a", "b(?:c|d)")."""
    parts, depth, start = [], 0, 0
    for i, char in enumerate(pattern):
        if char == "(" and pattern[i - 1:i] != "\\":
            depth += 1
        elif char == ")" and pattern[i - 1:i] != "\\":
            depth -= 1
        elif char == "|" and depth == 0:
            parts.append(pattern[start:i])
            start = i + 1
    return parts + [pattern[start:]]


def test_every_fixed_command_phrasing_is_listed():
    """Each way the parser takes a fixed phrase ("turn down the volume"),
    an alternative added to one ("show the voice commands") included."""
    listed = [p.lower() for p in _listed("action")]
    missing = [alternative for pattern, _build in command_phrases._FIXED
               for alternative in _alternatives(pattern.pattern)
               if not any(re.fullmatch(alternative, phrase) for phrase in listed)]
    assert missing == []


def test_every_window_command_is_listed():
    """Every window action, for the window you're in and for an app by name,
    taken from the parser's own tables: a new verb needs a row."""
    windows = {(r.action, r.app is not None, r.every) for r in _requests()
               if isinstance(r, command_phrases.WindowRequest)}
    this_window = {(action, False, False) for _pattern, action in command_phrases._WINDOW_ACTIONS}
    named = {(action, True, False) for action in command_phrases._NAMED_WINDOW_VERBS.values()}
    assert windows == this_window | named | {("close", True, True), ("switch", True, False)}


def test_every_way_to_open_an_app_is_listed():
    """Each verb, a second one, a copy (Flatpak, Snap, AppImage) and the
    desktop's own app for a job ("open the browser")."""
    opened = [r for r in _requests() if isinstance(r, command_phrases.OpenRequest)]
    verbs = {p.split()[0] for p in _listed("action")
             if isinstance(command_phrases.parse(p, navigation=False, actions=True),
                           command_phrases.OpenRequest)}
    assert verbs == set(app_commands.VERBS)
    assert any(r.new for r in opened)
    assert {r.install for r in opened} == {"", *app_commands._INSTALL_WORDS}
    jobs = {app_finder._DEFAULT_WORDS.get(re.sub(r"^the ", "", r.name)) for r in opened}
    assert jobs - {None} == set(app_finder._DEFAULT_WORDS.values())


def test_opening_an_address_and_a_web_search_are_listed():
    kinds = {type(r).__name__ for r in _requests()}
    assert {"OpenRequest", "AddressRequest", "SearchRequest"} <= kinds


# The edits done in code, each one phrasing (voice_edit_rules): every one
# needs a phrase in the list, in English and in German.
_EXACT_EDITS = (voice_edit_rules._UPPER, voice_edit_rules._LOWER, voice_edit_rules._TITLE,
                voice_edit_rules._REMOVE_MARKS, voice_edit_rules._BULLETED,
                voice_edit_rules._NUMBERED, voice_edit_rules._INDENT,
                voice_edit_rules._UNINDENT, voice_edit_rules._REMOVE_BULLETS,
                voice_edit_rules._REMOVE_WORD, voice_edit_rules._DELETE)


def test_every_edit_done_in_code_is_listed():
    """Each exact edit (all caps, a list, indent, remove a word, Delete) and
    each formatting shortcut has a phrase: they work only as worded."""
    listed = [voice_edit_rules._norm(p) for p in _listed("exact")]
    missing = [rule.pattern for rule in _EXACT_EDITS if not any(rule.match(p) for p in listed)]
    assert missing == []
    shortcuts = {k for p in _listed("format") for k in voice_edit_rules.formatting(p)}
    assert shortcuts == set(voice_edit_rules._SHORTCUTS.values())


def test_every_edit_done_in_code_has_a_german_phrase_listed():
    """German's list shows each exact edit too: every rule some German
    phrase listed is read as."""
    said = [voice_edit_rules._norm(p) for s in commands_reference.SECTIONS
            for c in s.commands if c.kind == "exact" for p in c.said_in("de")]
    listed = [german_edits.to_english(p) or (f"remove the word {german_edits.word_to_remove(p)}"
                                             if german_edits.word_to_remove(p) else None)
              for p in said]
    missing = [rule.pattern for rule in _EXACT_EDITS
               if not any(rule.match(p) for p in listed if p)]
    assert missing == []


def test_every_command_has_its_german_or_says_why_not():
    """With voice commands in German, each row shows a German way to say
    it, or what it shows then (or its section's note) says why there's none:
    20 rows had neither and nobody noticed until the list was read in German."""
    bare = [c.said[0] for s in commands_reference.SECTIONS for c in s.commands
            if c.said and not c.said_in("de")
            and "English only" not in c.result_in("de") + s.note]
    assert bare == []


def test_every_undo_and_fix_a_word_command_is_listed():
    units = {undo.detect_undo_command(p)[0] for p in _listed("undo")}
    assert units == {"word", "sentence", "paragraph", "everything"}
    fixes = {p for p in voice_commands._FIX_WORD_PHRASES if not p.endswith(" please")}
    assert fixes == set(_listed("fix"))


def test_every_spoken_mark_is_listed():
    """Each rule normalize turns words into a mark or a break by is shown."""
    listed = _listed("inline")
    rules = normalize._MULTI_WORD_REPLACEMENTS + normalize._SINGLE_WORD_REPLACEMENTS
    missing = [pattern.pattern for pattern, _mark in rules
               if not any(pattern.search(f"apple {p} banana") for p in listed)]
    assert missing == []


@pytest.mark.parametrize("lang, trailing", [("es", key_commands._SPANISH_TRAILING),
                                             ("fr", key_commands._FRENCH_TRAILING),
                                             ("it", key_commands._ITALIAN_TRAILING),
                                             ("pt", key_commands._PORTUGUESE_TRAILING),
                                             ("bg", key_commands._BULGARIAN_TRAILING),
                                             ("ru", key_commands._RUSSIAN_TRAILING)])
def test_every_first_try_mark_and_key_is_listed(lang, trailing):
    """With voice commands in a first try (Spanish, French, ...), each of
    its phrases normalize turns into a mark or a break is shown on that
    language's list, and so is a way to press each key it presses at the
    end: one added to the code without a row fails here. A decimal comma
    ("3 virgule 5") is a number, not a command."""
    words = normalize.SAID_MARKS[lang]
    missing = [pattern.pattern for pattern, english in words.quotes + words.to_english
               if english != "," and not any(pattern.fullmatch(p)
                                             for p in _listed("inline", lang))]
    assert missing == []
    keys = {key_commands.split_key_command(f"Bonne nuit, {p}", lang)[1]
            for p in _listed("key", lang)}
    assert keys == {"ENTER", "TAB"}
    assert all(trailing.search(p) for p in _listed("key", lang))


def test_each_section_is_in_one_of_the_groups():
    assert {s.group for s in commands_reference.SECTIONS} == set(commands_reference.GROUPS)


def test_every_mouse_action_is_listed():
    """Each thing the grid can do, from the parser's own request type, has a
    listed phrase; so do the clicks that need no grid."""
    made = [command_phrases.parse(p, navigation=False, actions=True, grid=True)
            for p in _listed("mouse")]
    assert {r.action for r in made} == set(mouse_phrases.ACTIONS)
    assert all(isinstance(r, mouse_phrases.MouseRequest) for r in made)
    no_grid = [p for p in _listed("mouse")
               if command_phrases.parse(p, navigation=False, actions=True, grid=False)]
    assert {"mouse grid", "left click", "right click"} <= set(no_grid)
    assert "click" not in no_grid and "five" not in no_grid


def test_with_german_commands_the_cards_show_the_german_words_first(monkeypatch):
    from tuxtalk import config
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    section = next(s for s in commands_reference.SECTIONS if s.title == "Punctuation")
    monkeypatch.setattr(config, "load_config", lambda: config.Settings(command_language="de"))
    assert commands_cards.spoken(section, commands_cards.command_language()).startswith(
        "Komma, Beistrich, comma: ,")
    card = commands_cards.section_card(section, Gtk.SizeGroup(), lang="de")
    assert "Anführungszeichen unten" in card.get_accessible().get_description()


def test_with_english_commands_the_cards_show_no_german():
    section = next(s for s in commands_reference.SECTIONS if s.title == "Punctuation")
    text = commands_cards.spoken(section)
    assert "Komma" not in text and "Anführungszeichen" not in text


def test_with_german_commands_the_window_says_english_keeps_working(monkeypatch):
    """With German on, the English words after the German looked left over."""
    from gi.repository import Gtk
    from tuxtalk import config
    from tuxtalk.help import voice_commands_dialog
    monkeypatch.setattr(config, "load_config", lambda: config.Settings(command_language="de"))
    monkeypatch.setattr(Gtk.Window, "show_all", lambda self: None)
    monkeypatch.setattr(Gtk.Window, "present", lambda self: None)
    dialog = voice_commands_dialog.show_voice_commands_dialog()
    try:
        assert voice_commands_dialog.INTRO_GERMAN in _labels(dialog)
    finally:
        dialog.destroy()


@pytest.mark.parametrize("kind,phrase,result", SPANISH)
def test_each_spanish_phrase_listed_works_with_spanish_commands_on(kind, phrase, result):
    """Each mark or key phrase types what its row shows, mid-sentence and
    twice, or presses its key at the end."""
    if kind == "inline":
        typed = normalize.normalize_text(f"manzana {phrase} pera {phrase} cereza", lang="es")
        left = [word for word in phrase.lower().split()
                if re.search(rf"\b{re.escape(word)}\b", typed.lower())]
        assert not left, typed
        symbol = result.split(" ")[0]
        if result.startswith("period, then"):
            assert typed.count(".") == 3 and typed.count(normalize.LINE_BREAK) == 4
        elif len(symbol) == 1:
            assert typed.count(symbol) == 2 + (symbol == "."), typed
        elif "line break" in result:
            breaks = 2 if result.startswith("double") else 1
            assert typed.count(normalize.LINE_BREAK) == 2 * breaks
    elif kind == "key":
        key = "TAB" if "tab" in phrase.lower() else "ENTER"
        assert key_commands.split_key_command(f"Hasta mañana, {phrase}", "es")[1] == key
    else:
        assert kind == "literal"
        word = phrase.removeprefix("literal ")
        assert normalize.normalize_text(f"Escribe {phrase} aquí", lang="es") == (
            f"Escribe {word} aquí.")


@pytest.mark.parametrize("kind,phrase,result", FRENCH)
def test_each_french_phrase_listed_works_with_french_commands_on(kind, phrase, result):
    """As Spanish's: each phrase types what its row shows, mid-sentence and
    twice, or presses its key at the end."""
    if kind == "inline":
        typed = normalize.normalize_text(f"pomme {phrase} poire {phrase} cerise", lang="fr")
        left = [word for word in re.split(r"[\s']", phrase.lower())
                if re.search(rf"\b{re.escape(word)}\b", typed.lower())]
        assert not left, typed
        if "line break" in result:
            breaks = 2 if result.startswith("double") else 1
            assert typed.count(normalize.LINE_BREAK) == 2 * breaks, typed
        else:
            mark = re.search(r"^[,.]|[?!;:«»()…-]", result.replace("no-break", ""))[0]
            assert typed.count(mark) == 2 + (mark == "."), typed
    elif kind == "key":
        key = "TAB" if "tabulation" in phrase else "ENTER"
        assert key_commands.split_key_command(f"À demain, {phrase}", "fr")[1] == key
    else:
        assert kind == "literal"
        word = phrase.removeprefix("literal ")
        assert normalize.normalize_text(f"Écris {phrase} ici", lang="fr") == f"Écris {word} ici."


# Three words to dictate between, a line to press a key after, a sentence
# to write a word in, and "the word", in each of the later first tries.
_FIRST_TRIES = {
    "it": (("mela", "pera", "ciliegia"), "A domani, {}", "Scrivi {} qui", "la parola"),
    "pt": (("maçã", "pera", "cereja"), "Até amanhã, {}", "Escreva {} aqui", "a palavra"),
    "bg": (("ябълка", "круша", "череша"), "До утре, {}", "Пиши {} тук", "думата"),
    "ru": (("яблоко", "груша", "вишня"), "До завтра, {}", "Пиши {} тут", "слово"),
}


@pytest.mark.parametrize("lang,kind,phrase,result", [
    (lang, *row) for lang in _FIRST_TRIES for row in _marks_and_keys(lang)])
def test_each_phrase_of_the_later_first_tries_works(lang, kind, phrase, result):
    """As Spanish's: each phrase types what its row shows, mid-sentence and
    twice, or presses its key at the end."""
    (first, second, third), key_line, sentence, _the_word = _FIRST_TRIES[lang]
    if kind == "inline":
        typed = normalize.normalize_text(f"{first} {phrase} {second} {phrase} {third}", lang=lang)
        left = [word for word in phrase.lower().split()
                if re.search(rf"\b{re.escape(word)}\b", typed.lower())]
        assert not left, typed
        if "line break" in result:
            breaks = 2 if "double" in result else 1
            assert typed.count(normalize.LINE_BREAK) == 2 * breaks, typed
            if result.startswith("period"):
                assert typed.count(".") == 3, typed
        else:
            mark = result if len(result) == 1 else result.split(" ")[0]
            assert typed.count(mark) == 2 + (mark == "."), typed
    elif kind == "key":
        key = "TAB" if re.search(r"\b(?:tab|таб)\b", phrase) else "ENTER"
        assert key_commands.split_key_command(key_line.format(phrase), lang)[1] == key
    else:
        assert kind == "literal"
        word = phrase.removeprefix("literal ")
        assert normalize.normalize_text(sentence.format(phrase), lang=lang) == (
            sentence.format(word) + ".")


@pytest.mark.parametrize("lang", _FIRST_TRIES)
def test_the_word_types_every_mark_phrase_the_list_shows(lang):
    """The Literal Words note says "la parola", "a palavra", "думата" and
    "слово" before a mark type its words, with them."""
    _words, _key_line, sentence, the_word = _FIRST_TRIES[lang]
    phrases = [phrase for section in commands_reference.SECTIONS
               for command in section.commands if command.kind == "inline"
               for phrase in command.said_in(lang)]
    assert phrases
    for phrase in phrases:
        said = sentence.format(f"{the_word} {phrase}")
        assert normalize.normalize_text(said, lang=lang).lower() == f"{said}.".lower(), phrase


def test_with_spanish_commands_the_cards_show_the_spanish_words_first_and_say_its_a_first_try(
        monkeypatch):
    from gi.repository import Gtk
    from tuxtalk import config
    from tuxtalk.help import voice_commands_dialog
    section = next(s for s in commands_reference.SECTIONS if s.title == "Punctuation")
    assert commands_cards.spoken(section, "es").startswith("coma, comma: ,")
    assert "abre interrogación: ¿" in commands_cards.spoken(section, "es")
    assert "¿" not in commands_cards.spoken(section, "en")
    monkeypatch.setattr(config, "load_config", lambda: config.Settings(command_language="es"))
    monkeypatch.setattr(Gtk.Window, "show_all", lambda self: None)
    monkeypatch.setattr(Gtk.Window, "present", lambda self: None)
    dialog = voice_commands_dialog.show_voice_commands_dialog()
    try:
        assert voice_commands_dialog.INTROS["es"] in _labels(dialog)
    finally:
        dialog.destroy()


def test_with_russian_commands_the_window_names_russian_as_a_first_try(monkeypatch):
    """The later first tries share one intro, with the language named in it."""
    from gi.repository import Gtk
    from tuxtalk import config
    from tuxtalk.help import voice_commands_dialog
    monkeypatch.setattr(config, "load_config", lambda: config.Settings(command_language="ru"))
    monkeypatch.setattr(Gtk.Window, "show_all", lambda self: None)
    monkeypatch.setattr(Gtk.Window, "present", lambda self: None)
    dialog = voice_commands_dialog.show_voice_commands_dialog()
    try:
        assert "The words in Russian are a first try" in _labels(dialog)
    finally:
        dialog.destroy()
