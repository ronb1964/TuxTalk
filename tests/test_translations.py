"""TuxTalk's windows in its seven languages (i18n.py, translations/*.po):
each text the code wraps in tr() can be translated, and a translation
keeps what the code fills in and the markup the window draws."""
import ast
import os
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
    included: tr(...), N_(...) for a text marked where it stays in English
    (i18n.N_), and ntr(one, many, count) for a counted text."""
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in names):
                yield path.relative_to(SRC).as_posix(), node


def _given_the_text(call):
    texts = call.args[:2] if call.func.id == "ntr" else call.args
    return (len(call.args) == (3 if call.func.id == "ntr" else 1)
            and all(isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                    for arg in texts))


TEXTS = {call.args[0].value for _module, call in _calls("tr", "N_", "ntr")
         if call.args and isinstance(call.args[0], ast.Constant)}


@pytest.mark.parametrize("lang, name, inside", [
    ("en", "Spanish", "Spanish"), ("de", "Spanisch", "Spanisch"),
    ("es", "Español", "español"), ("ru", "Испанский", "испанский"),
])
def test_a_languages_name_inside_a_sentence_is_written_as_the_language_writes_it(
        lang, name, inside):
    """A picker lists "Español"; a sentence says "comandos en español"."""
    i18n.use(lang)
    try:
        assert i18n.tr("Spanish") == name and i18n.inside_sentence(name) == inside
    finally:
        i18n.use("en")


def test_the_seven_languages_are_there():
    assert LANGUAGES == ["bg", "de", "es", "fr", "it", "pt", "ru"]


def test_every_tr_is_given_the_text_itself():
    """xgettext reads the text from the code: an f-string, a variable or a
    joined string would never reach a translator. What changes goes in with
    .format() after tr(). A text kept in English where it's written (a
    language's name, which whisper.cpp answers with too) is marked N_()
    there, and only that module translates it from a variable."""
    marking = {module for module, _call in _calls("N_")}
    wrong = [f"{module}:{call.lineno}" for module, call in _calls("tr", "N_", "ntr")
             if not _given_the_text(call) and (call.func.id != "tr" or module not in marking)]
    assert wrong == []


@pytest.mark.parametrize("lang", LANGUAGES)
def test_each_translation_is_of_a_text_the_code_still_shows(lang):
    """A text changed in the code leaves its old translation behind:
    packaging/update-translations.sh marks it, and it's checked again."""
    stale = set(i18n.read_po(f"{i18n.FOLDER}/{lang}.po")) - TEXTS
    assert stale == set()


@pytest.mark.parametrize("po", sorted(pathlib.Path(i18n.FOLDER).rglob("*.po")),
                         ids=lambda po: po.relative_to(i18n.FOLDER).as_posix())
def test_no_translation_waits_marked_fuzzy(po):
    """A translation marked fuzzy (msgmerge's guess for a changed text) is
    skipped, as gettext skips it: the window shows that text in English
    until someone checks the translation and takes the mark off."""
    fuzzy = [number for number, line in enumerate(po.read_text().splitlines(), 1)
             if line.startswith("#,") and "fuzzy" in line]
    assert fuzzy == []


_FILLED = re.compile(r"\{[^{}]*\}")
_TAGS = re.compile(r"</?\w+[^>]*>")


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_translation_keeps_what_the_code_fills_in_and_its_markup(lang):
    """"{hotkey} types the newest one again" needs its {hotkey}, and a <b>
    needs its </b>, or the window shows the braces or nothing at all. Each
    form of a counted text keeps its {count}, the first form's too, which
    Russian uses for 21 and 31 as well as for 1."""
    po = i18n.read_po(f"{i18n.FOLDER}/{lang}.po")
    wrong = [(text, form) for text, translated in po.items()
             for form in (translated if isinstance(translated, tuple) else (translated,))
             if sorted(_FILLED.findall(text)) != sorted(_FILLED.findall(form))
             or sorted(_TAGS.findall(text)) != sorted(_TAGS.findall(form))]
    assert wrong == []


def test_a_count_picks_its_form_by_the_language_s_rule(tmp_path, monkeypatch):
    """Russian's rule: 1 and 21 take the first form, 2 to 4 and 22 the
    second, 5 to 20 and 11 the third. English without a translation."""
    po = tmp_path / "ru.po"
    po.write_text('msgid ""\nmsgstr ""\n"Plural-Forms: nplurals=3; plural=(n%10==1 && '
                  'n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);\\n"\n\n'
                  'msgid "{count} pause"\nmsgid_plural "{count} pauses"\n'
                  'msgstr[0] "{count} пауза"\nmsgstr[1] "{count} паузы"\nmsgstr[2] "{count} пауз"\n',
                  encoding="utf-8")
    monkeypatch.setattr(i18n, "FOLDER", str(tmp_path))
    try:
        i18n.use("ru")
        said = {n: i18n.ntr("{count} pause", "{count} pauses", n).format(count=n)
                for n in (1, 2, 5, 11, 21, 22)}
        assert said == {1: "1 пауза", 2: "2 паузы", 5: "5 пауз", 11: "11 пауз", 21: "21 пауза",
                        22: "22 паузы"}
    finally:
        i18n.use("en")
    assert i18n.ntr("{count} pause", "{count} pauses", 1) == "{count} pause"
    assert i18n.ntr("{count} pause", "{count} pauses", 2) == "{count} pauses"


def test_a_plural_rule_gettext_can_t_read_leaves_english_s(tmp_path):
    po = tmp_path / "xx.po"
    po.write_text('msgid ""\nmsgstr ""\n"Plural-Forms: nplurals=2; plural=(n import os);\\n"\n',
                  encoding="utf-8")
    rule = i18n.plural_rule(str(po))
    assert (rule(1), rule(2)) == (0, 1)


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


# update-translations.sh's exit code for a gettext older than 0.23.
_GETTEXT_TOO_OLD = 3


def _with_gettext(tmp_path, version):
    """update-translations.sh run with fakes of the gettext programs that
    give *version*, and leave a mark if they're asked anything more."""
    (tmp_path / "packaging").mkdir()
    shutil.copy(SRC.parent.parent / "packaging" / "update-translations.sh", tmp_path / "packaging")
    (tmp_path / "bin").mkdir()
    for program in ("xgettext", "msgmerge", "msginit"):
        fake = tmp_path / "bin" / program
        fake.write_text(f'#!/bin/sh\n[ "$1" = --version ] && echo "{program} (GNU gettext-tools) '
                        f'{version}" && exit\ntouch "$0.ran"\n')
        fake.chmod(0o755)
    return subprocess.run(["bash", tmp_path / "packaging" / "update-translations.sh"],
                          capture_output=True, text=True, check=False,
                          env={**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"})


@pytest.mark.parametrize("version", ["0.21", "0.22.5", "0.21-4ubuntu4", "0.21 (Ubuntu) 24.04",
                                     "0.09"])
def test_an_older_gettext_is_refused_before_a_translation_is_touched(tmp_path, version):
    r"""An xgettext before 0.23 misses texts written with "\u201c" or inside an
    f-string, and msgmerge would mark their translations obsolete: the script
    stops before any gettext program reads the code."""
    run = _with_gettext(tmp_path, version)
    assert run.returncode == _GETTEXT_TOO_OLD
    assert f"0.23 or newer, which reads Python 3; this is: xgettext (GNU gettext-tools) " \
        f"{version}\n" in run.stderr
    assert list((tmp_path / "bin").glob("*.ran")) == []


@pytest.mark.parametrize("version", ["0.23", "0.23.1", "0.26 ", "1.0"])
def test_gettext_0_23_or_newer_goes_on_to_read_the_code(tmp_path, version):
    (tmp_path / "src" / "tuxtalk").mkdir(parents=True)
    run = _with_gettext(tmp_path, version)
    assert "0.23 or newer" not in run.stderr
    assert (tmp_path / "bin" / "xgettext.ran").exists()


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
    (copy / "help" / "pages" / "more").mkdir()
    (copy / "help" / "pages" / "more" / "moved.txt").write_text("A page in a folder.\n")
    run = subprocess.run(["bash", tmp_path / "packaging" / "update-translations.sh"],
                         capture_output=True, text=True, check=False)
    if run.returncode == _GETTEXT_TOO_OLD:
        pytest.skip(run.stderr.strip())
    assert run.returncode == 0, run.stderr
    for lang in LANGUAGES:
        for folder, text in (("translations", "A text in a folder"),
                             ("translations/help", "A page in a folder.")):
            po = copy / folder / f"{lang}.po"
            assert f'\nmsgid "{text}"\n' in po.read_text(encoding="utf-8")
            assert i18n.read_po(str(po)) == i18n.read_po(str(SRC / folder / f"{lang}.po"))
