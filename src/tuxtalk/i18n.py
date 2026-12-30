"""
TuxTalk's windows in the desktop's language: tr() gives a text's
translation, or the text as written (English) where there is none. The
translations are the .po files in translations/, read as they are, so there is no
build step and a translator's file works the moment it is saved. The
desktop's language is the one gettext would pick
(language_codes.display_locale). Each text is wrapped where it is written,
tr("Preferences"), and xgettext finds the same calls (translations/README.md);
not _(), which TuxTalk's code uses for values it ignores. A text with a
count in it is ntr()'s, which picks the form the count takes. Help's pages
have a catalog of their own, translations/help/, a heading or paragraph an
entry (help_outline.translated).
"""
import ast
import os
import re
# gettext's own reader of a Plural-Forms rule, which checks the rule is only
# arithmetic before it runs it. Not in gettext's documented names, but kept
# in every Python TuxTalk runs on.
from gettext import c2py

from tuxtalk.language_codes import display_locale, locale_language
from tuxtalk.logger import setup_logger
from tuxtalk.package_files import package_file

logger = setup_logger(__name__)

FOLDER = package_file("translations")
HELP_FOLDER = os.path.join(FOLDER, "help")
# The text -> translation of the language in use; empty for English.
_TRANSLATIONS: dict = {}
_HELP: dict = {}
# A counted text's English one form -> its forms in the language in use, and
# which of them a count takes (English's: one, or many).
_PLURALS: dict = {}
_ENGLISH_PLURAL = c2py("n != 1")
_plural_form = [_ENGLISH_PLURAL]
# The thousands separator and decimal point of the language in use, where
# they aren't English's: 1.234,5 in German, 1 234,5 in French and Russian.
_NUMBER_MARKS = {"de": (".", ","), "es": (".", ","), "fr": ("\u202f", ","), "it": (".", ","),
                 "pt": (".", ","), "bg": ("\u00a0", ","), "ru": ("\u00a0", ",")}
_marks = [",", "."]
# Whether the language in use writes a language's name small inside a sentence:
# all but English and German do.
_small_names = [False]


def read_po(path: str) -> dict:
    """{text: translation} from the .po file at *path*: every entry with a
    translation, the fuzzy ones left out as gettext leaves them out. A
    counted text's translation is the tuple of its forms (msgstr[0], [1]
    and so on), there only with every form written."""
    found, entry, field, fuzzy = {}, {}, None, False

    def keep():
        forms = tuple(entry[key] for key in sorted(entry) if key.startswith("msgstr["))
        if fuzzy or not entry.get("msgid"):
            return
        if forms and all(forms):
            found[entry["msgid"]] = forms
        elif entry.get("msgstr"):
            found[entry["msgid"]] = entry["msgstr"]

    with open(path, encoding="utf-8") as po:
        for line in map(str.strip, po):
            if not line:
                keep()
                entry, field, fuzzy = {}, None, False
            elif line.startswith("#,"):
                fuzzy = "fuzzy" in line
            elif line.startswith(("msgid ", "msgid_plural ", "msgstr ", "msgstr[")):
                field, _, text = line.partition(" ")
                # A .po string is written as Python writes one: "a\"b\n".
                entry[field] = ast.literal_eval(text)
            elif line.startswith('"') and field:
                entry[field] += ast.literal_eval(line)
    keep()
    return found


def plural_rule(path: str):
    """Which form of a counted text a count takes, by the Plural-Forms
    header of the .po file at *path* ("plural=(n%10==1 && n%100!=11 ? 0 :
    ...)" in Russian): English's without one, or with one gettext can't
    read, which a translator's slip shouldn't turn into a crash at start."""
    with open(path, encoding="utf-8") as po:
        found = re.search(r"Plural-Forms:[^\n]*\bplural=([^;\n\\]+)", po.read(4096))
    try:
        return c2py(found.group(1)) if found else _ENGLISH_PLURAL
    except ValueError as e:
        logger.warning(f"Can't read the plural rule in {os.path.basename(path)}: {e}")
        return _ENGLISH_PLURAL


def use(lang: str) -> None:
    """Show the windows in *lang* ("fr"), or English when it has no
    translation."""
    _marks[:] = _NUMBER_MARKS.get(lang, (",", "."))
    for catalog in (_TRANSLATIONS, _HELP, _PLURALS):
        catalog.clear()
    _plural_form[0] = _ENGLISH_PLURAL
    path = os.path.join(FOLDER, f"{lang}.po")
    if os.path.exists(path):
        for text, translated in read_po(path).items():
            (_PLURALS if isinstance(translated, tuple) else _TRANSLATIONS)[text] = translated
        _plural_form[0] = plural_rule(path)
    _small_names[0] = bool(_TRANSLATIONS) and lang != "de"
    help_path = os.path.join(HELP_FOLDER, f"{lang}.po")
    if os.path.exists(help_path):
        _HELP.update(read_po(help_path))


def tr(text: str) -> str:
    """*text* in the desktop's language, or as written."""
    return _TRANSLATIONS.get(text, text)


def inside_sentence(name: str) -> str:
    """*name*, a language's name as the pickers list it, written as it is
    inside a sentence: "comandos en español", "commands in Spanish"."""
    return name.lower() if _small_names[0] else name


def ntr(one: str, many: str, count: int) -> str:
    """The form of a counted text that *count* takes in the desktop's
    language: *one* or *many* in English, one of three in Russian ("{count}
    файл", "файла", "файлов"). Both keep {count}, as Russian's one form is
    for 21 and 31 too; .format() fills it in after, as with tr()."""
    forms = _PLURALS.get(one)
    if forms:
        return forms[min(_plural_form[0](int(count)), len(forms) - 1)]
    return one if count == 1 else many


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
