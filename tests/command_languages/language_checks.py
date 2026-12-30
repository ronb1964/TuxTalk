"""What each language's tests share: a menu in that language, and what a
whole dictation does with voice commands on."""
import re

from tuxtalk.apps import app_commands, app_finder
from tuxtalk.commands import (command_phrases, key_commands, voice_edit_rules,
                              voice_navigation)
from tuxtalk.text import undo
from tuxtalk.command_languages.languages import SAID_COMMANDS

# Apps named alike whatever the language: (menu name, program).
_EVERYWHERE = (("Firefox", "firefox"), ("Google Chrome", "google-chrome"), ("Konsole", "konsole"),
               ("LibreOffice Writer", "libreoffice"), ("Telegram", "telegram-desktop"),
               ("Visual Studio Code", "code"), ("Steam", "steam"), ("Discord", "discord"),
               ("KWrite", "kwrite"), ("Dolphin", "dolphin"), ("VLC media player", "vlc"),
               ("Kontact", "kontact"), ("Kate", "kate"), ("Discover", "plasma-discover"))
# What a desktop opens for "the browser" and the like, among the tests' apps.
DEFAULTS = {"browser": "Firefox.desktop", "email": "Mail.desktop", "files": "Files.desktop",
            "text editor": "Text Editor.desktop", "terminal": "Konsole.desktop"}


def menu(**localized):
    """The menu of a desktop in the language, with *localized* names by
    English name (Files="Archivos")."""
    named = [(name, name, program) for name, program in _EVERYWHERE]
    named += [(name, english.replace("_", " "), english.lower())
              for english, name in localized.items()]
    return [app_finder.AppEntry(f"{english}.desktop", name, english, "", program, "")
            for name, english, program in named]


def _found(request, entries, defaults):
    """What app_finder finds for *request*, one that opens an app or acts on
    its window, as the voice commands ask it."""
    if isinstance(request, command_phrases.WindowRequest):
        return app_finder.find(request.app, entries, defaults, strict=True)
    return app_finder.find(request, entries, defaults)


def _names_an_app(request):
    return isinstance(request, app_commands.OpenRequest) or bool(getattr(request, "app", None))


def app_for(raw, lang, entries, defaults):
    """The English name of the app the dictation *raw* opens, brings
    forward or closes among *entries*; None when it names none."""
    request = command_phrases.parse(raw, navigation=True, actions=True, lang=lang)
    if not _names_an_app(request):
        return None
    found = _found(request, entries, defaults)
    return found.entries[0].english_name if found.kind == "one" else None


def english_for(raw, lang):
    """The English command *raw* is, whichever setting it needs."""
    language = SAID_COMMANDS[lang]
    return (language.undo_command(raw) or language.select_command(raw)
            or language.action_command(raw) or language.edit_command(raw))


def ways_to_say(phrase):
    """Each way to say *phrase*, in said_commands' notation: "[la ]ventana"
    is "ventana" and "la ventana"."""
    def choices(at):
        ways, said = [], [""]
        while at < len(tokens) and tokens[at] not in "])":
            token, at = tokens[at], at + 1
            if token == "|":
                ways, said = ways + said, [""]
                continue
            if token in "[(":
                inner, at = choices(at)
                inner = inner + [""] if token == "[" else inner
            else:
                inner = [token]
            said = [first + then for first in said for then in inner]
        return ways + said, at + 1
    tokens = re.findall(r"[][()|]|[^][()|]+", phrase)
    return choices(0)[0]


def is_typed(raw, lang, entries, defaults):
    """Whether the dictation *raw* is text to type with every voice command
    on, as pipeline._ran_as_command asks: no undo, no edit, no select and
    move, no action, and no app of *entries* by the name it says, where one
    is asked for. One that acts only on an open window (a part of an app's
    name: app_finder.Found.partial) is used up when there is one, so it
    counts as a command."""
    language = SAID_COMMANDS[lang]
    if (voice_edit_rules.spoken_edit(raw, lang) is not None
            or key_commands.split_key_command(raw, lang)[1]):
        return False
    if not language.asked_or_quoted(raw) and (
            undo.detect_undo_command(language.undo_command(raw) or raw)
            or voice_navigation.parse(raw, lang) or language.is_fix_word(raw)
            or language.is_remember(raw)):
        return False
    request = command_phrases.parse(raw, navigation=True, actions=True, lang=lang)
    if _names_an_app(request):
        return _found(request, entries, defaults).kind == "none"
    return request is None
