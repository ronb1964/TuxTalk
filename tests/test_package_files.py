"""The files TuxTalk ships beside its code are found from the package
(package_files), so a module moved into a subfolder still finds them."""
import ast
import os
import pathlib

from tuxtalk import i18n, package_files
from tuxtalk.ui import style as ui_style
from tuxtalk.install import update_install
from tuxtalk.audio import voice_detector
from tuxtalk.text import word_cases
from tuxtalk.config import APP_ID
from tuxtalk.package_files import package_file

SRC = pathlib.Path(package_files.PACKAGE)


def test_each_file_shipped_beside_the_code_is_found():
    """A missing one fails quietly in use: English windows, boxes for emoji,
    no voice detection, capitals left on everyday words, no stylesheet."""
    shipped = [os.path.join(i18n.FOLDER, "de.po"), os.path.join(i18n.HELP_FOLDER, "de.po"),
               voice_detector.MODEL, ui_style.EMOJI_FONT, update_install.RPM_KEY_FILE,
               word_cases._LIST, word_cases._GERMAN_LIST, package_file("prefs_style.css"),
               package_file("icons", f"{APP_ID}.png")]
    assert [str(path) for path in shipped if not os.path.isfile(path)] == []


def _from_its_own_folder(node) -> bool:
    """Whether *node* takes a folder from the module's own path:
    os.path.dirname(...__file__...) or Path(__file__).parent(s)."""
    func = getattr(node, "func", None)
    takes_folder = ((isinstance(node, ast.Call)
                     and "dirname" in (getattr(func, "attr", None), getattr(func, "id", None)))
                    or (isinstance(node, ast.Attribute) and node.attr in ("parent", "parents")))
    return takes_folder and any(isinstance(inner, ast.Name) and inner.id == "__file__"
                                for inner in ast.walk(node))


def test_no_module_finds_a_file_from_its_own_folder():
    """A module that finds a file by its own folder loses it once the module
    moves into a subfolder. The package's own __init__ is the package's folder
    wherever it is, so it may."""
    found = sorted(str(path.relative_to(SRC)) for path in SRC.rglob("*.py")
                   if path != SRC / "__init__.py"
                   and any(map(_from_its_own_folder, ast.walk(ast.parse(path.read_bytes())))))
    assert found == [], f"Find these modules' files with package_files instead: {found}"
