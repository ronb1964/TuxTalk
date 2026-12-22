"""TuxTalk's windows in its seven languages (i18n.py, translations/*.po):
each text the code wraps in tr() can be translated, and a translation
keeps what the code fills in and the markup the window draws."""
import ast
import pathlib
import re

import pytest

from tuxtalk import i18n

SRC = pathlib.Path(i18n.__file__).parent
LANGUAGES = sorted(path.stem for path in pathlib.Path(i18n.FOLDER).glob("*.po"))


def _tr_calls():
    """(module, call) for each tr(...) in src/tuxtalk."""
    for path in sorted(SRC.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "tr"):
                yield path.name, node


TEXTS = {call.args[0].value for _module, call in _tr_calls()
         if call.args and isinstance(call.args[0], ast.Constant)}


def test_the_seven_languages_are_there():
    assert LANGUAGES == ["bg", "de", "es", "fr", "it", "pt", "ru"]


def test_every_tr_is_given_the_text_itself():
    """xgettext reads the text from the code: an f-string, a variable or a
    joined string would never reach a translator. What changes goes in with
    .format() after tr()."""
    wrong = [f"{module}:{call.lineno}" for module, call in _tr_calls()
             if len(call.args) != 1 or not isinstance(call.args[0], ast.Constant)
             or not isinstance(call.args[0].value, str)]
    assert wrong == []


@pytest.mark.parametrize("lang", LANGUAGES)
def test_each_translation_is_of_a_text_the_code_still_shows(lang):
    """A text changed in the code leaves its old translation behind:
    packaging/update-translations.sh marks it, and it's checked again."""
    stale = set(i18n.read_po(f"{i18n.FOLDER}/{lang}.po")) - TEXTS
    assert stale == set()


_FILLED = re.compile(r"\{[^{}]*\}")
_TAGS = re.compile(r"</?\w+[^>]*>")


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_translation_keeps_what_the_code_fills_in_and_its_markup(lang):
    """"{hotkey} types the newest one again" needs its {hotkey}, and a <b>
    needs its </b>, or the window shows the braces or nothing at all."""
    wrong = [text for text, translated in i18n.read_po(f"{i18n.FOLDER}/{lang}.po").items()
             if sorted(_FILLED.findall(text)) != sorted(_FILLED.findall(translated))
             or sorted(_TAGS.findall(text)) != sorted(_TAGS.findall(translated))]
    assert wrong == []


def test_the_windows_show_the_desktop_s_language_and_english_without_one():
    try:
        i18n.use("fr")
        assert i18n.tr("Quit TuxTalk") == "Quitter TuxTalk"
        i18n.use("ja")
        assert i18n.tr("Quit TuxTalk") == "Quit TuxTalk"
    finally:
        i18n.use("en")


def test_a_po_file_is_read_as_gettext_reads_it(tmp_path):
    """Text over several lines, escapes, and a fuzzy translation (one whose
    English changed) left out, as gettext leaves it out."""
    po = tmp_path / "xx.po"
    po.write_text('msgid ""\nmsgstr "Language: xx\\n"\n\n'
                  'msgid "Say \\"hi\\""\nmsgstr ""\n"Dis "\n"\\"salut\\""\n\n'
                  '#, fuzzy\nmsgid "Old"\nmsgstr "Vieux"\n', encoding="utf-8")
    assert i18n.read_po(str(po)) == {'Say "hi"': 'Dis "salut"'}
