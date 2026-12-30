"""The languages whose voice commands said_commands reads, by command language."""
from tuxtalk.command_languages.bulgarian import BULGARIAN
from tuxtalk.command_languages.french import FRENCH
from tuxtalk.command_languages.italian import ITALIAN
from tuxtalk.command_languages.portuguese import PORTUGUESE
from tuxtalk.command_languages.russian import RUSSIAN
from tuxtalk.command_languages.spanish import SPANISH
from tuxtalk.text import undo

SAID_COMMANDS = {"es": SPANISH, "fr": FRENCH, "it": ITALIAN, "pt": PORTUGUESE,
                 "bg": BULGARIAN, "ru": RUSSIAN}


def without_any_please(lang: str):
    """What the quote and question checks of the command language *lang*
    look past: its "please" or English's, or English's and German's."""
    language = SAID_COMMANDS.get(lang)
    return language.without_any_please if language else undo.without_please
