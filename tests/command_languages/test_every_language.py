"""What holds for every language whose commands are read as the English ones
(command_languages): the list shows only what works, each phrase does what
the English on its row does, and nothing works before its language is on."""
import functools
import importlib
import pathlib
import re
import time
import types
from dataclasses import replace

import pytest
from language_checks import DEFAULTS, is_typed, menu, ways_to_say

from tuxtalk.apps import app_commands
from tuxtalk.command_languages.languages import SAID_COMMANDS
from tuxtalk.commands import (command_phrases, reference, voice_actions, voice_commands,
                              voice_edit, voice_edit_rules, voice_navigation)
from tuxtalk.commands.voice_edit_rules import spoken_edit
from tuxtalk.languages import language_name
from tuxtalk.package_files import package_file
from tuxtalk.service import live_settings as live, pipeline, recording_state as rs
from tuxtalk.settings_schema import COMMAND_LANGUAGES
from tuxtalk.text import undo

LANGUAGES = sorted(SAID_COMMANDS)
# The menu of a desktop in each language, from its own tests.
MENUS = {lang: importlib.import_module(f"test_{language_name(lang).lower()}").MENU
         for lang in LANGUAGES}
ROWS = {command.said[0]: command for section in reference.SECTIONS
        for command in section.commands if command.said}
LISTED = [(lang, row, phrase) for lang in LANGUAGES
          for row, phrases in SAID_COMMANDS[lang].listed.items() for phrase in phrases]
WITHOUT_ACCENTS = str.maketrans("áàâãéèêíìîóôõúùûç", "aaaaeeeiiiooouuuc")
EDITED = "one, two Testing\n    - three"
# What each language's examples of the user's own words are: the word to take
# out, the two names to click and the words to search for.
OWN_WORDS = {
    "es": ("prueba", "guardar", "abrir", "neumáticos baratos"),
    "fr": ("test", "enregistrer", "ouvrir button", "pneus pas chers"),
    "it": ("prova", "salva", "apri button", "gomme economiche"),
    "pt": ("teste", "salvar", "abrir button", "pneus baratos"),
    "bg": ("тест", "запази", "отвори button", "евтини гуми"),
    "ru": ("тест", "сохранить", "открыть button", "дешёвые шины"),
}
# Rows with no phrase of their own in these languages: what only the AI acts
# on in English (a self-correction, a tone), said in its own words.
ENGLISH_ONLY = {"no wait", "see you then, make that formal"}
KINDS = {"undo", "fix", "remember", "click", "edit", "select", "action", "mouse", "exact",
         "format", "instruction"}


def _meaning(kind, phrase, lang):
    """What *phrase* does as a command of *kind*, comparable between
    languages; words of the user's own (a name to click, a search) aside."""
    language = SAID_COMMANDS.get(lang)
    word = OWN_WORDS[lang][0] if language else "Testing"
    edited = EDITED.replace("Testing", word) if word in phrase else EDITED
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
                or voice_edit_rules.mechanical_edit(edited, phrase, lang))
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
    """*app* without the article most languages say before an app's name, and
    as English asks for it, by any part of its name."""
    return replace(app, name=app.name.removeprefix("the "), whole_name=False)


@pytest.mark.parametrize("lang, row, phrase", LISTED)
def test_each_phrase_listed_does_what_its_row_says(lang, row, phrase):
    command, phrases = ROWS[row], SAID_COMMANDS[lang].listed[row]
    meant = [_meaning(command.kind, english, "en") for english in command.said]
    if len(phrases) == len(meant) and all(meant.count(one) == 1 for one in meant):
        meant = [meant[phrases.index(phrase)]]      # "all lower case" is not "all caps"
    # As the speech model writes it: a capital first, and a period.
    for written in (phrase, f"{phrase[0].upper()}{phrase[1:]}."):
        said = _meaning(command.kind, written, lang)
        assert said and said in meant, (written, said)


@pytest.mark.parametrize("lang, row, phrase", [
    listed for listed in LISTED if listed[2] != listed[2].translate(WITHOUT_ACCENTS)])
def test_a_command_written_without_its_accents_is_the_same_command(lang, row, phrase):
    """As the engines may write it: "Selectionne tout."."""
    kind = ROWS[row].kind
    plain = phrase.translate(WITHOUT_ACCENTS)
    assert _meaning(kind, plain, lang) == _meaning(kind, phrase, lang)


@pytest.mark.parametrize("lang, said", [
    ("es", "Edita. Esto borra todo."), ("fr", "Modifie. Ça supprime tout."),
    ("it", "Modifica. Questo cancella tutto."), ("pt", "Edita. Isso apaga tudo."),
    ("bg", "Редактирай. Това промени всичко.")])
def test_a_sentence_after_the_word_edit_is_no_change(lang, said):
    assert spoken_edit(said, lang) is None


@pytest.mark.parametrize("lang, said", [
    ("es", "Borra la última frase, por favor?"), ("fr", "Efface tout, s'il vous plaît ?"),
    ("fr", "Cherche sur internet des hôtels, s'il te plaît ?"),
    ("it", "Cancella tutto, per favore?"), ("pt", "Por favor? Apaga tudo.")])
def test_a_question_that_says_please_is_typed(lang, said):
    language = SAID_COMMANDS[lang]
    assert not (language.undo_command(said) or language.action_command(said))


@pytest.mark.parametrize("lang, said, change", [
    ("es", "Edita eso, ¿podrias hacerlo más corto?", "¿podrias hacerlo más corto?"),
    ("it", "Modifica questo, puo accorciarlo?", "puo accorciarlo?"),
    ("fr", "Modifie ça reécris tout", "reécris tout")])
def test_a_change_may_miss_an_accent_too(lang, said, change):
    assert spoken_edit(said, lang) == change


def test_a_spanish_number_may_miss_its_accent():
    assert SAID_COMMANDS["es"].undo_command("Borra las ultimas veintidos palabras.") == (
        "delete last 22 words")


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_users_own_words_reach_the_command(lang):
    """A name to click, the words to search for, and the word to take out."""
    word, first, second, searched = OWN_WORDS[lang]
    listed = SAID_COMMANDS[lang].listed

    def asked(phrase):
        return command_phrases.parse(phrase, navigation=False, actions=True, lang=lang)
    assert [asked(phrase) for phrase in listed["click Save"]] == [
        command_phrases.ClickRequest(name) for name in (first, second)]
    assert asked(listed["web search cheap tires"][0]) == command_phrases.SearchRequest(searched)
    removal = listed["remove the commas"][1]
    assert voice_edit_rules.mechanical_edit(f"One {word}, two {word}", removal, lang) == (
        "One, two")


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
            wanted = template.format(n="2" if "<n>" in said else "", app="firefox", name="xyz")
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
    please = language.please[0]
    wrong = [asked for command in commands
             for asked in (f"{command}?", f"{command} ?!", f"{command}?...",
                           f"{command}? {please}.", f"{command}, {please}?",
                           f"{please.capitalize()}? {command}", f"?{command}", f'"{command}?"',
                           f"{please.capitalize()}, «{command}»", f"{please.capitalize()}: «{command}»",
                           f"'{command}'", f"… «{command}»")
             if not is_typed(asked, lang, menu(), DEFAULTS)]
    assert not wrong


def _quoted_around_please(please: str, command: str) -> tuple:
    """*command* quoted after a *please* with quotes of its own, and in the
    rarer quotes Unicode has."""
    first, _, more = please.partition(" ")
    return (f'{first} "{more}", "{command}"' if more else f'"{please}", "{command}"',
            f"“{please}”, «{command}»", f"❝{command}❞", f"｢{command}｣",
            f"\U0001F676{command}\U0001F677", f"{please}, `{command}`")


def _quoted_in_part(please: str, command: str) -> tuple:
    """*command* with only some of its words quoted, or its "please"."""
    first, _, more = command.partition(" ")
    return (f"{first} “{more}”" if more else f"“{first}”", f"{command}, «{please}»")


@pytest.mark.parametrize("lang", LANGUAGES)
def test_each_reader_refuses_a_command_asked_about_or_quoted(lang):
    """No caller can run one by leaving the pipeline's check out: with the
    voice editing key, «borra todo» deleted the selection."""
    language, listed = SAID_COMMANDS[lang], SAID_COMMANDS[lang].listed
    clear, please = listed["delete everything"][0], language.please[0].capitalize()
    edit = listed["edit that, make it shorter"][0].split(",")[0]
    assert language.undo_command(clear) == "delete everything"
    for asked in (f"{clear}?", f"«{clear}»", f"{please}, «{clear}»", f"… «{clear}»",
                  f"¡«{clear}»!", f"… {please}, «{clear}»", f"¡{please}, «{clear}»!",
                  f"{please.replace(' ', '  ')}, «{clear}»", f"{please.replace(' ', ', ')}, «{clear}»",
                  f"{please.replace(' ', '… ')}, «{clear}»", f"‟{clear}”", f"Please, «{clear}»",
                  *_quoted_around_please(please, clear)):
        assert language.undo_command(asked) is None
        assert language.edit_command(asked) is None
        assert voice_edit_rules.asked_instead(asked, lang), asked
    # The edit reader drops the quotes; "edit that" and the editing key
    # refuse them before it (named_or_asked).
    for asked in (*_quoted_in_part(please, clear), clear.replace(" ", "«", 1) + "»"):
        assert language.undo_command(asked) is None
        assert voice_edit_rules.asked_instead(asked, lang), asked
        assert voice_edit_rules.spoken_edit(f"{edit}, {asked}", lang) is None, asked
        assert voice_edit_rules.named_or_asked(asked, lang), asked
    assert language.select_command(f"{listed['select all'][0]}?") is None
    assert language.action_command(f"{listed['new tab'][0]}?") is None
    assert not language.is_fix_word(f"{listed['fix that word'][0]}?")
    assert not language.is_remember(f"«{listed['remember that'][0]}»")


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_clear_asked_or_quoted_changes_nothing_after_edit_that_too(lang, monkeypatch):
    """The real undo and spoken edit, only the clearing and the edit
    recorded: the "?" around a "please" asks ("Borra todo, por favor?"), and
    a quote after marks and a "please" names it, with "edit that" waiting
    for its instruction too, which undo is asked about before."""
    monkeypatch.setattr(live, "command_language", lang)
    monkeypatch.setattr(live, "voice_editing", True)
    changed = []
    monkeypatch.setattr(voice_commands, "_clear_text_box", lambda *_: changed.append("clear"))
    monkeypatch.setattr(voice_edit, "_edit_target", lambda *said: changed.append(said[0]))
    message = rs.state.current.message
    job = types.SimpleNamespace(message=message, beeps_on=False, notify_on=False,
                                chunk_role=None, injection_mode="type")
    language = SAID_COMMANDS[lang]
    clear, please = language.listed["delete everything"][0], language.please[0]
    for said in (f"{clear}, {please}?", f"{please.capitalize()}? {clear}", f"?{clear}",
                 f"… «{clear}»", f"{please.capitalize()}: «{clear}»", f"… {please}, «{clear}»",
                 f"¡{please}, «{clear}»!", f"{please.replace(' ', ', ')}, «{clear}»", f"‟{clear}”",
                 f"Please, «{clear}»", *_quoted_around_please(please, clear),
                 *_quoted_in_part(please, clear)):
        for waiting in (None, "the last dictation"):
            monkeypatch.setattr(message, "edit_waiting", waiting)
            assert not pipeline._ran_as_command(said, job), said
    assert changed == []
    # A long run of marks inside, a confused engine's, is read quickly too.
    start = time.perf_counter()
    assert not pipeline._ran_as_command(clear + "," * 12000 + "-", job)
    assert time.perf_counter() - start < 1
    assert pipeline._ran_as_command(f"{clear}, {please}.", job)
    assert changed == ["clear"]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_an_address_opens_only_with_every_question_mark_its_own(lang):
    """A "?" is a query's in an address that keeps it, said in English as in
    the language, its dots said or a "please" with it; a search that ends in
    an address, or an address that drops its "?", asks: nothing is opened
    or searched."""
    language = SAID_COMMANDS[lang]
    go_to, _, rest = language.listed["go to youtube dot com"][0].partition(" youtube ")
    dot, please = rest.removesuffix(" com"), language.please[0]
    slash = ways_to_say(language.slash.replace("?:", ""))[0]
    for said in ("Go to example.com/a?b=c", f"{go_to} example.com/a?b=c",
                 f"{go_to} example {dot} com/a?b=c", f"{go_to} example.com/a?b=c {please}"):
        assert command_phrases.parse(said, navigation=True, actions=True, lang=lang) \
            == command_phrases.AddressRequest("https://example.com/a?b=c"), said
    for said in ("Web search example.com/private?", "Go to example.com/a?",
                 f"{go_to} example.com/a?", f"{go_to} example.com/a?b=c?", f"{go_to} example.com/a?,",
                 "Go to example.com/a?b=c. Confidential.", "Go to example.com/a?b=c... Secret.",
                 "Go to example.com/a?b=c. Slash secret.", "Go to example.com/a?b=c. Dot secret.",
                 "Go to example.com/a?b=c? Slash secret.", "Go to example.com/a?b=c.” Slash secret.",
                 "Go to example.com/a?b=c?“ Slash secret.", "Go to example.com/a?b=c.」 Slash secret.",
                 "Go to example.com/a.“ Slash secret.", f"{go_to} example.com/a.“ {slash} privado",
                 f"{go_to} example.com/a?b=c. {slash.capitalize()} secreto.",
                 f"{go_to} example.com/a?b=c? {slash} privado", f"{go_to} example.com/a?b=c?« {slash} privado",
                 "Go to example.com/a?b=c。 Slash secret.", "Go to example.com/a?b=c！ Slash secret.",
                 f"{go_to} example.com/a?b=c。 {slash} privado", f"{go_to} example.com/a?b=c？{slash} privado"):
        assert command_phrases.parse(said, navigation=True, actions=True, lang=lang) is None, said


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_please_before_edit_that_may_have_a_longer_pause(lang):
    """"Por  favor edita eso, …" with two spaces, as the pause came out."""
    edit = SAID_COMMANDS[lang].listed["edit that, make it shorter"][0]
    instruction = spoken_edit(edit, lang)
    assert instruction
    for please in SAID_COMMANDS[lang].please:
        assert spoken_edit(f"{please.replace(' ', '  ')} {edit}", lang) \
            == spoken_edit(f"{please} {edit}", lang) == instruction, please


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_pipeline_asks_no_command_about_a_question(lang, monkeypatch):
    """The gate stands before every kind of command, English ones included,
    and before a password field lets a command's words through."""
    monkeypatch.setattr(live, "command_language", lang)
    for setting in ("voice_navigation", "open_apps", "voice_editing"):
        monkeypatch.setattr(live, setting, True)
    asked = []
    for handler in ("undo", "navigation", "fix_word", "remember", "voice_action"):
        monkeypatch.setattr(voice_commands, f"handle_{handler}",
                            lambda raw, *rest, handler=handler: asked.append((handler, raw)))
    job = types.SimpleNamespace(message=rs.state.current.message, beeps_on=False,
                                notify_on=False, chunk_role=None, injection_mode="type")
    listed = SAID_COMMANDS[lang].listed
    for row in ("delete everything", "select that", "fix that word", "open Firefox"):
        for said in (f"{listed[row][0]}?", f"«{listed[row][0]}»", f"»{listed[row][0]}«",
                     f"{row}?"):
            assert not pipeline._ran_as_command(said, job)
            assert not voice_actions.types_nothing(said)
    assert asked == []
    assert not pipeline._ran_as_command(listed["what can I say"][0], job)
    assert len(asked) == 5


@pytest.mark.parametrize("lang", LANGUAGES)
def test_only_the_question_what_can_i_say_is_a_command(lang):
    language = SAID_COMMANDS[lang]
    for phrase in language.actions["what can i say"]:
        for way in ways_to_say(phrase):
            asked = command_phrases.parse(f"{way}?", navigation=True, actions=True, lang=lang)
            assert asked == command_phrases.SystemRequest("commands"), way
            assert is_typed(f'"{way}?"', lang, menu(), DEFAULTS), way


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("row", ["open Firefox", "close Firefox"])
def test_an_app_opens_and_closes_by_its_whole_name_alone(lang, row):
    """On a menu in the language: some of a name's words, or a number before
    it, are a sentence's ("abre dos archivos", "cierra conexiones")."""
    language = SAID_COMMANDS[lang]
    entries = MENUS[lang]
    phrase = language.listed[row][0]
    two = next(word for word, number in language.numbers.items() if number == 2)
    known = {said for entry in entries for said in (entry.name.lower(), entry.program)} | set(
        language.apps) | {"chrome", "writer"}
    wrong = []
    for name in (entry.name for entry in entries):
        said = [f"2 {name}", f"{two} {name}"]
        said += [part for part in (name.split()[0], name.split()[-1], " ".join(name.split()[:2]))
                 if part != name and part.lower() not in known]
        wrong += [phrase.replace("Firefox", words) for words in said
                  if not is_typed(phrase.replace("Firefox", words), lang, entries, DEFAULTS)]
    assert not wrong
    assert not is_typed(phrase, lang, entries, DEFAULTS)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_please_goes_before_or_after_a_command(lang):
    language = SAID_COMMANDS[lang]
    phrase = language.listed["new tab"][0]
    for please in language.please:
        for said in (f"{please}, {phrase}.", f"{phrase}, {please}."):
            assert language.action_command(said) == "new tab", said


@pytest.mark.parametrize("lang", LANGUAGES)
def test_an_english_please_is_words_a_command_keeps(lang):
    """English's "please" only keeps a quoted or asked command from acting
    with the language on: searched for, in an address or the word to take
    out, it stays, and a command with it is typed, as before these
    languages had their commands."""
    language = SAID_COMMANDS[lang]
    search = ways_to_say(language.web_search[0])[0]
    go_to = language.listed["go to youtube dot com"][0].partition(" youtube ")[0]
    slash = ways_to_say(language.slash.replace("?:", ""))[0]
    remove = ways_to_say(language.remove_word[0].removesuffix(" <name>"))[0]
    clear = language.listed["delete everything"][0]
    parse = functools.partial(command_phrases.parse, navigation=True, actions=True, lang=lang)
    assert parse(f"{search} please") == command_phrases.SearchRequest("please")
    assert parse(f"{search} pretty please") == command_phrases.SearchRequest("pretty please")
    assert parse(f"{go_to} example.com {slash} please") == command_phrases.AddressRequest(
        "https://example.com/please")
    assert language.word_to_remove(f"{remove} please") == "please"
    for said in (f"Please. {clear}.", f"{clear}. Please.", f"{clear} please"):
        assert language.undo_command(said) is None, said


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_please_in_an_address_or_a_word_stays(lang):
    """A "please" at the end goes only with a space before it: joined on,
    in an address or a word, it's what was said ("example.com/porfa",
    "example.com/a?b=c:porfa")."""
    language = SAID_COMMANDS[lang]
    search = ways_to_say(language.web_search[0])[0]
    go_to = language.listed["go to youtube dot com"][0].partition(" youtube ")[0]
    parse = functools.partial(command_phrases.parse, navigation=True, actions=True, lang=lang)
    for please in language.please:
        bare = please.replace(" ", "-")
        assert parse(f"{search} super-{please}") == command_phrases.SearchRequest(f"super-{please}")
        assert parse(f"{go_to} example.com/{bare}") == command_phrases.AddressRequest(
            f"https://example.com/{bare}")
        for mark in ("=", ":", ";", "!", ","):
            assert parse(f"{go_to} example.com/a?b=c{mark}{bare}") == command_phrases.AddressRequest(
                f"https://example.com/a?b=c{mark}{bare}")


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_languages_please_is_a_word_an_english_removal_takes_out(lang):
    """"Edit that, remove the word porfa" takes out "porfa", with the
    selection kept, as "remove the word «porfa»" does."""
    language = SAID_COMMANDS[lang]
    for please in language.please:
        instruction = spoken_edit(f"Edit that, remove the word {please}", lang)
        assert instruction == f"remove the word {please}"
        assert not voice_edit_rules.is_delete(instruction, lang)
        assert voice_edit_rules.mechanical_edit(f"Keep {please} here", instruction, lang) \
            == "Keep here", please


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_stray_closing_quote_or_a_please_joined_on_is_typed(lang):
    """Any quote mark keeps the words words, a stray one the engine added
    too, and a "please" with no space before it is part of them ("Borra
    todo;por favor"); with a space it's no part of the command."""
    language = SAID_COMMANDS[lang]
    clear = language.listed["delete everything"][0]
    for said in (f"{clear}»", f"{clear}”", f"{clear}”.", *(f"{clear}{mark}{please}" for mark in (";", "...")
                                                          for please in language.please)):
        assert language.undo_command(said) is None, said
    for please in language.please:
        assert language.undo_command(f"{clear}, {please}.") == "delete everything", please


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_languages_own_please_can_be_the_words_taken_out(lang):
    """"Edita eso, quita la palabra por favor" takes out "por favor"."""
    language = SAID_COMMANDS[lang]
    edit = language.listed["edit that, make it shorter"][0].split(",")[0]
    remove = ways_to_say(language.remove_word[0].removesuffix(" <name>"))[0]
    for please in language.please:
        assert spoken_edit(f"{edit}, {remove} {please}", lang) == f"{remove} {please}"
        assert spoken_edit(f"{edit}, {please}, {remove} {please}", lang) == f"{remove} {please}"
        assert voice_edit_rules.mechanical_edit(f"Say {please} now", f"{remove} {please}", lang) \
            == "Say now", please


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_long_run_of_marks_after_a_please_stays_quick(lang):
    language, please = SAID_COMMANDS[lang], SAID_COMMANDS[lang].please[0]
    said = f"x {please}" + "." * 20000 + "a"
    commas = "Web search Paris" + "," * 20000 + "-"
    start = time.perf_counter()
    assert language.without_please(said) == said
    assert language.without_please(commas) == commas
    assert not language.asked_or_quoted(f"{please} " * 2000)
    assert language.undo_command(commas) is None and undo.detect_undo_command(commas, "de") is None
    assert time.perf_counter() - start < 1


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
    return template.format(n=2, app="firefox", name="save")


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
            assert is_typed(sentence, lang, menu(), DEFAULTS), sentence


def _help_bullets(name, after):
    """The bold phrases of each bullet of the language called *name* in Help →
    Writing, past the words *after*."""
    pages = pathlib.Path(package_file("help", "pages", "writing.txt")).read_text("utf-8")
    bullet = pages.split(after)[1].split(f"• {name}: ")[1].split("\n  •")[0].split("\n\n")[0]
    return [" ".join(phrase.split()) for phrase in re.findall(r"<b>([^<]+)</b>", bullet)]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_each_command_help_shows_for_a_language_works(lang):
    """Every phrase in the language's bullet in Help → Writing."""
    shown = _help_bullets(language_name(lang), "\n### The other commands in your language")
    assert len(shown) >= 7
    for phrase in shown:
        assert any(_meaning(kind, phrase, lang) for kind in KINDS - {"instruction"}), phrase


@pytest.mark.parametrize("lang", LANGUAGES)
def test_each_edit_help_shows_for_a_language_is_made_exactly_or_split(lang):
    name = language_name(lang)
    capitals, commas, bold = _help_bullets(name, "its own are done exactly too:")
    assert _meaning("exact", capitals, lang) == EDITED.upper()
    assert _meaning("exact", commas, lang) == EDITED.replace(",", "")
    assert _meaning("format", bold, lang)
    joined, then = _help_bullets(name, 'or their "then" after a pause')
    first, second = voice_edit_rules.split_steps(joined, lang)
    assert first == commas
    word = re.search(r"\w+", then)[0]
    assert voice_edit_rules.split_steps(f"{first}, {word} {second}", lang) == [first, second]


def test_each_language_can_be_picked():
    assert set(SAID_COMMANDS) <= set(COMMAND_LANGUAGES)
    assert all(language.lang == lang for lang, language in SAID_COMMANDS.items())
