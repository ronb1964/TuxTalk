"""TuxTalk's windows in its seven languages (i18n.py, translations/*.po):
each text the code wraps in tr() can be translated, and a translation
keeps what the code fills in and the markup the window draws."""
import ast
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

from tuxtalk import i18n

SRC = pathlib.Path(i18n.__file__).parent
LANGUAGES = sorted(path.stem for path in pathlib.Path(i18n.FOLDER).glob("*.po"))


def _calls(*names):
    """(module, call) for each call of *names* in src/tuxtalk, subfolders
    included: tr(...), and N_(...) for a text marked where it stays in
    English (i18n.N_)."""
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in names):
                yield path.relative_to(SRC).as_posix(), node


def _given_the_text(call):
    return (len(call.args) == 1 and isinstance(call.args[0], ast.Constant)
            and isinstance(call.args[0].value, str))


TEXTS = {call.args[0].value for _module, call in _calls("tr", "N_")
         if call.args and isinstance(call.args[0], ast.Constant)}


def test_the_seven_languages_are_there():
    assert LANGUAGES == ["bg", "de", "es", "fr", "it", "pt", "ru"]


def test_every_tr_is_given_the_text_itself():
    """xgettext reads the text from the code: an f-string, a variable or a
    joined string would never reach a translator. What changes goes in with
    .format() after tr(). A text kept in English where it's written (a
    language's name, which whisper.cpp answers with too) is marked N_()
    there, and only that module translates it from a variable."""
    marking = {module for module, _call in _calls("N_")}
    wrong = [f"{module}:{call.lineno}" for module, call in _calls("tr", "N_")
             if not _given_the_text(call) and (call.func.id == "N_" or module not in marking)]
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


@pytest.mark.skipif(not (shutil.which("xgettext") and shutil.which("msgmerge"))
                    or sys.version_info < (3, 11),
                    reason="needs GNU gettext, and tomllib (3.11) for help-template.py")
def test_a_text_or_help_page_in_a_folder_reaches_every_translation(tmp_path):
    """packaging/update-translations.sh, run on a copy with a module and a
    Help page in folders of their own: both join every language, untranslated,
    and no translation already there is lost. A file the script missed would
    leave the template, msgmerge would mark its translations obsolete, and
    its window would quietly turn English."""
    copy = tmp_path / "src" / "tuxtalk"
    shutil.copytree(SRC, copy, ignore=shutil.ignore_patterns(
        "__pycache__", "models", "fonts", "icons", "words"))
    (tmp_path / "packaging").mkdir()
    for script in ("update-translations.sh", "help-template.py"):
        shutil.copy(SRC.parent.parent / "packaging" / script, tmp_path / "packaging")
    (copy / "moved").mkdir()
    (copy / "moved" / "window.py").write_text('LABEL = tr("A text in a folder")\n')
    (copy / "help" / "pages").mkdir()
    (copy / "help" / "pages" / "moved.txt").write_text("A page in a folder.\n")
    run = subprocess.run(["bash", tmp_path / "packaging" / "update-translations.sh"],
                         capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr
    for lang in LANGUAGES:
        for folder, text in (("translations", "A text in a folder"),
                             ("translations/help", "A page in a folder.")):
            po = copy / folder / f"{lang}.po"
            assert f'\nmsgid "{text}"\n' in po.read_text(encoding="utf-8")
            assert i18n.read_po(str(po)) == i18n.read_po(str(SRC / folder / f"{lang}.po"))
