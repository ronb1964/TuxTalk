"""
TuxTalk's windows in the desktop's language: tr() gives a text's
translation, or the text as written (English) where there is none. The
translations are the .po files in translations/, read as they are, so there is no
build step and a translator's file works the moment it is saved. The
desktop's language is the one gettext would pick
(language_codes.display_locale). Each text is wrapped where it is written,
tr("Preferences"), and xgettext finds the same calls (translations/README.md);
not _(), which TuxTalk's code uses for values it ignores.
"""
import ast
import os

from .language_codes import display_locale, locale_language

FOLDER = os.path.join(os.path.dirname(__file__), "translations")
# The text -> translation of the language in use; empty for English.
_TRANSLATIONS: dict = {}


def read_po(path: str) -> dict:
    """{text: translation} from the .po file at *path*: every entry with a
    translation, the fuzzy ones left out as gettext leaves them out."""
    found, entry, field, fuzzy = {}, {}, None, False

    def keep():
        if not fuzzy and entry.get("msgid") and entry.get("msgstr"):
            found[entry["msgid"]] = entry["msgstr"]

    with open(path, encoding="utf-8") as po:
        for line in map(str.strip, po):
            if not line:
                keep()
                entry, field, fuzzy = {}, None, False
            elif line.startswith("#,"):
                fuzzy = "fuzzy" in line
            elif line.startswith(("msgid ", "msgstr ")):
                field, _, text = line.partition(" ")
                # A .po string is written as Python writes one: "a\"b\n".
                entry[field] = ast.literal_eval(text)
            elif line.startswith('"') and field:
                entry[field] += ast.literal_eval(line)
    keep()
    return found


def use(lang: str) -> None:
    """Show the windows in *lang* ("fr"), or English when it has no
    translation."""
    path = os.path.join(FOLDER, f"{lang}.po")
    _TRANSLATIONS.clear()
    if os.path.exists(path):
        _TRANSLATIONS.update(read_po(path))


def tr(text: str) -> str:
    """*text* in the desktop's language, or as written."""
    return _TRANSLATIONS.get(text, text)


use(locale_language(display_locale()) or "en")
