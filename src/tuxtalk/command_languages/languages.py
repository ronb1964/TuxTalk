"""The languages whose voice commands said_commands reads, by command language."""
from tuxtalk.command_languages.bulgarian import BULGARIAN
from tuxtalk.command_languages.french import FRENCH
from tuxtalk.command_languages.italian import ITALIAN
from tuxtalk.command_languages.portuguese import PORTUGUESE
from tuxtalk.command_languages.russian import RUSSIAN
from tuxtalk.command_languages.spanish import SPANISH

SAID_COMMANDS = {"es": SPANISH, "fr": FRENCH, "it": ITALIAN, "pt": PORTUGUESE,
                 "bg": BULGARIAN, "ru": RUSSIAN}

