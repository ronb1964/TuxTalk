"""What holds for every language whose commands are read as the English ones
(command_languages): the list shows only what works, each phrase does what
the English on its row does, and nothing works before its language is on."""
import pathlib
import re
from dataclasses import replace

import pytest
from language_checks import is_typed, menu, ways_to_say

from tuxtalk.apps import app_commands
from tuxtalk.command_languages.languages import SAID_COMMANDS
from tuxtalk.commands import (command_phrases, reference, voice_edit_rules, voice_navigation)
from tuxtalk.languages import language_name
from tuxtalk.package_files import package_file
from tuxtalk.settings_schema import COMMAND_LANGUAGES
from tuxtalk.text import undo

LANGUAGES = sorted(SAID_COMMANDS)
ROWS = {command.said[0]: command for section in reference.SECTIONS
        for command in section.commands if command.said}
LISTED = [(lang, row, phrase) for lang in LANGUAGES
          for row, phrases in SAID_COMMANDS[lang].listed.items() for phrase in phrases]
EDITED = "one, two Testing\n    - three"
# Rows with no phrase of their own in these languages: what only the AI acts
# on in English (a self-correction, a tone), said in its own words.
ENGLISH_ONLY = {"no wait", "see you then, make that formal"}
KINDS = {"undo", "fix", "remember", "click", "edit", "select", "action", "mouse", "exact",
         "format", "instruction"}


def _meaning(kind, phrase, lang):
    """What *phrase* does as a command of *kind*, comparable between
    languages; words of the user's own (a name to click, a search) aside."""
    language = SAID_COMMANDS.get(lang)
    if kind == "undo":
        english = language.undo_command(phrase) if language else None
        return undo.detect_undo_command(english or phrase)
    if kind == "fix":
        return language.is_fix_word(phrase) if language else True
    if kind == "remember":
        return language.is_remember(phrase) if language else True
    if kind == "edit":
        return bool(voice_edit_rules.spoken_edit(phrase, lang))
    if kind == "select":
        command = voice_navigation.parse(phrase, lang)
        return command and (command.said_unit, command.count, command.keys, command.first)
    if kind == "exact":
        return (voice_edit_rules.is_delete(phrase, lang)
                or voice_edit_rules.mechanical_edit(EDITED, phrase, lang))
    if kind == "format":
        return voice_edit_rules.formatting(phrase, lang)
    if kind == "instruction":
        return (voice_edit_rules.mechanical_edit(EDITED, phrase, lang),
                voice_edit_rules.formatting(phrase, lang))
    request = command_phrases.parse(phrase, navigation=False, actions=True, lang=lang,
                                    grid=kind == "mouse", numbers=kind == "click")
    if isinstance(request, command_phrases.SearchRequest):
        return "search"
    if isinstance(request, command_phrases.ClickRequest):
        return "click", request.number
    if isinstance(request, command_phrases.WindowRequest) and request.app:
        return replace(request, app=_bare(request.app))
    return _bare(request) if isinstance(request, app_commands.OpenRequest) else request


def _bare(app):
    """*app* without the article most languages say before an app's name."""
    return replace(app, name=app.name.removeprefix("the "))


@pytest.mark.parametrize("lang, row, phrase", LISTED)
def test_each_phrase_listed_does_what_its_row_says(lang, row, phrase):
    command = ROWS[row]
    meant = [_meaning(command.kind, english, "en") for english in command.said]
    # As the speech model writes it: a capital first, and a period.
    for written in (phrase, f"{phrase[0].upper()}{phrase[1:]}."):
        said = _meaning(command.kind, written, lang)
        assert said and said in meant, (written, said)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_row_has_a_phrase_in_the_language(lang):
    rows = {row for row, command in ROWS.items() if command.kind in KINDS | {"tone", "correction"}}
    assert rows - set(SAID_COMMANDS[lang].listed) == ENGLISH_ONLY


@pytest.mark.parametrize("lang, row, phrase", LISTED)
def test_a_phrase_waits_for_its_language(lang, row, phrase):
    """With the commands in English, its words are typed. An app's name
    after a word English knows too ("minimize") isn't one's own phrase."""
    assert undo.detect_undo_command(phrase) is None
    assert voice_navigation.parse(phrase) is None
    assert command_phrases.parse(phrase, navigation=True, actions=True) is None


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("table, reads", [
    ("undo", "undo_command"), ("select", "select_command"), ("actions", "action_command"),
    ("edits", "edit_command")])
def test_every_way_to_say_a_command_is_that_command(lang, table, reads):
    """None is out of reach behind an earlier phrase that takes its words
    for something else, a name to click say."""
    language = SAID_COMMANDS[lang]
    two = next(word for word, number in language.numbers.items() if number == 2)
    wrong = []
    for template, phrases in getattr(language, table).items():
        for said in (way for phrase in phrases for way in ways_to_say(phrase)):
            wanted = template.format(n="2" if "<n>" in said else "", app="firefox", name="xyz",
                                     **{"the app": "the firefox"})
            spoken = said.replace("<n>", two).replace("<app>", "firefox").replace("<name>", "xyz")
            read = getattr(language, reads)(spoken)
            if read != " ".join(wanted.split()):
                wrong.append((spoken, read))
    assert not wrong


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_question_about_a_command_is_typed(lang):
    """Whatever stands after its question mark: "Delete everything?!" must
    never empty the text box."""
    language = SAID_COMMANDS[lang]
    commands = [way for phrases in language.undo.values() for phrase in phrases
                for way in ways_to_say(phrase.replace("<n>", "2"))]
    commands += list(language.listed["close window"]) + [
        way for phrase in language.edit_that for way in ways_to_say(phrase)]
    wrong = [asked for command in commands
             for asked in (f"{command}?", f"{command} ?!", f"{command}?...",
                           f"{command}? {language.please[0]}.", f'"{command}?"')
             if not is_typed(asked, lang, menu(), {})]
    assert not wrong


@pytest.mark.parametrize("lang", LANGUAGES)
def test_please_goes_before_or_after_a_command(lang):
    language = SAID_COMMANDS[lang]
    phrase = language.listed["new tab"][0]
    for please in language.please:
        for said in (f"{please}, {phrase}.", f"{phrase}, {please}."):
            assert language.action_command(said) == "new tab", said


@pytest.mark.parametrize("lang", LANGUAGES)
def test_dropping_the_selection_never_deletes_it(lang):
    for phrase in SAID_COMMANDS[lang].select["unselect"]:
        assert not any(voice_edit_rules.is_delete(way, lang) for way in ways_to_say(phrase))


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_top_and_bottom_work_with_select_and_move_on(lang):
    """An action never comes back as a move, which the action's caller
    would type."""
    for phrase in (*SAID_COMMANDS[lang].actions["go to the top"],
                   *SAID_COMMANDS[lang].actions["go to the bottom"]):
        for way in ways_to_say(phrase):
            request = command_phrases.parse(way, navigation=True, actions=True, lang=lang)
            assert isinstance(request, command_phrases.KeyRequest) or (
                request == voice_navigation.parse(way, lang) is not None), way


def _said(template):
    return template.format(n=2, app="firefox", name="save", **{"the app": "the firefox"})


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_english_command_a_language_names_is_one(lang):
    """A typing mistake in the English side would make a phrase that is
    recognised and does nothing."""
    language = SAID_COMMANDS[lang]
    for template in language.undo:
        assert undo.detect_undo_command(_said(template)), template
    for template in language.select:
        assert voice_navigation.parse(_said(template)), template
    for template in language.actions:
        said = _said(template)
        assert (command_phrases.parse(said, navigation=False, actions=True, grid=True)
                or command_phrases.parse(said, navigation=False, actions=True, numbers=True)
                ), template
    for template in language.edits:
        said = _said(template)
        assert (voice_edit_rules.mechanical_edit(EDITED, said) is not None
                or voice_edit_rules.is_delete(said) or voice_edit_rules.formatting(said)), template


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_language_has_every_command_english_has(lang):
    """Its phrases cover each thing the English ones on the list do, a
    further way to say the same aside."""
    language = SAID_COMMANDS[lang]
    actions = {_kind_of(command_phrases.parse(_said(t), navigation=False, actions=True, grid=grid))
               for t in language.actions for grid in (False, True)}
    wanted = {_kind_of(command_phrases.parse(p, navigation=False, actions=True,
                                             grid=c.kind == "mouse"))
              for c in ROWS.values() if c.kind in ("action", "mouse") for p in c.said}
    # Said with an address or words to look for, so in no table of phrases.
    assert wanted - actions <= {("AddressRequest", None), ("SearchRequest", None)}
    moves = [_said(t) for t in language.select]
    missing = [pattern.pattern for pattern, _build in voice_navigation._COMPILED
               if not any(pattern.match(move) for move in moves)]
    assert missing == []


def _kind_of(request):
    return type(request).__name__, getattr(request, "action", getattr(request, "name", None)
                                           if isinstance(request, command_phrases.KeyRequest)
                                           else None)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_literal_before_a_command_types_its_words(lang):
    language = SAID_COMMANDS[lang]
    for row in ("open Firefox", "new tab"):
        phrase = language.listed[row][0]
        assert command_phrases.literal_words(f"Literal {phrase}", navigation=True, actions=True,
                                             lang=lang) == phrase


@pytest.mark.parametrize("lang", LANGUAGES)
def test_commands_need_their_labs_settings(lang):
    listed = SAID_COMMANDS[lang].listed
    assert command_phrases.parse(listed["open Firefox"][0], navigation=True, actions=False,
                                 lang=lang) is None
    assert command_phrases.parse(listed["select the line" if "select the line" in listed
                                        else "select that"][0],
                                 navigation=False, actions=True, lang=lang) is None


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_command_inside_a_sentence_is_typed(lang):
    language = SAID_COMMANDS[lang]
    for row in ("delete last word", "select that", "close window", "volume up"):
        phrase = language.listed[row][0]
        for sentence in (f"Firefox {phrase}", f"{phrase} Firefox KDE"):
            assert is_typed(sentence, lang, menu(), {}), sentence


@pytest.mark.parametrize("lang", LANGUAGES)
def test_each_command_help_shows_for_a_language_works(lang):
    """Every phrase in the language's bullet in Help → Writing."""
    pages = pathlib.Path(package_file("help", "pages", "writing.txt")).read_text("utf-8")
    section = pages.split("\n### The other commands in your language")[1].split("\n### ")[0]
    bullet = section.split(f"• {language_name(lang)}: ")[1].split("\n  •")[0].split("\n\n")[0]
    shown = [" ".join(phrase.split()) for phrase in re.findall(r"<b>([^<]+)</b>", bullet)]
    assert len(shown) >= 7
    for phrase in shown:
        assert any(_meaning(kind, phrase, lang) for kind in KINDS - {"instruction"}), phrase


def test_each_language_can_be_picked():
    assert set(SAID_COMMANDS) <= set(COMMAND_LANGUAGES)
    assert all(language.lang == lang for lang, language in SAID_COMMANDS.items())
