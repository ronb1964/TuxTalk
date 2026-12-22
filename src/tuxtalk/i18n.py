"""
TuxTalk's windows in the desktop's language: tr() gives a text's
translation, or the text as written (English) where there is none. The
translations are the .po files in translations/, read as they are, so there is no
build step and a translator's file works the moment it is saved. The
desktop's language is the one gettext would pick
(language_codes.display_locale). Each text is wrapped where it is written,
tr("Preferences"), and xgettext finds the same calls (translations/README.md);
not _(), which TuxTalk's code uses for values it ignores. Help's pages
have a catalog of their own, translations/help/, a heading or paragraph an
entry (help_outline.translated).
"""
import ast
import os

from .language_codes import display_locale, locale_language
from .package_files import package_file

FOLDER = package_file("translations")
HELP_FOLDER = os.path.join(FOLDER, "help")
# The text -> translation of the language in use; empty for English.
_TRANSLATIONS: dict = {}
_HELP: dict = {}
# The thousands separator and decimal point of the language in use, where
# they aren't English's: 1.234,5 in German, 1 234,5 in French and Russian.
_NUMBER_MARKS = {"de": (".", ","), "es": (".", ","), "fr": ("\u202f", ","), "it": (".", ","),
                 "pt": (".", ","), "bg": ("\u00a0", ","), "ru": ("\u00a0", ",")}
_marks = [",", "."]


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
    _marks[:] = _NUMBER_MARKS.get(lang, (",", "."))
    for catalog, folder in ((_TRANSLATIONS, FOLDER), (_HELP, HELP_FOLDER)):
        path = os.path.join(folder, f"{lang}.po")
        catalog.clear()
        if os.path.exists(path):
            catalog.update(read_po(path))


def tr(text: str) -> str:
    """*text* in the desktop's language, or as written."""
    return _TRANSLATIONS.get(text, text)


def N_(text: str) -> str:
    """*text* as written, marked for translation: for a text kept in English
    that tr() translates where it's shown. xgettext finds both."""
    return text


def number(value, decimals: int = 0) -> str:
    """*value* written as the language in use writes numbers: 1,234.5 in
    English, 1.234,5 in German."""
    thousands, point = _marks
    return (f"{value:,.{decimals}f}".replace(",", "\0").replace(".", point)
            .replace("\0", thousands))


def help_tr(text: str) -> str:
    """A heading or paragraph of Help's pages in the desktop's language, or
    as written."""
    return _HELP.get(text, text)


use(locale_language(display_locale()) or "en")
