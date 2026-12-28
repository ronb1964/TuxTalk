"""Every program TuxTalk starts by its module's name (python -m, the
helper windows, the tuxtalk command) is there by that name: a module moved
into a folder keeps its run target only through the folder's __main__.py,
and a wrong name fails only on the user's computer, when that window opens."""
import ast
import importlib
import importlib.util
import itertools
import re
import subprocess

import pytest
from places import ROOT

from tuxtalk import config

# python -m tuxtalk.X in a launcher, or in a command line the code writes.
_SHELL = re.compile(r"-m (tuxtalk(?:\.\w+)+)")
_LAUNCHERS = ("src/tuxtalk", "packaging", "run-dev.sh", "scripts/container-build.sh")


def _in_code(text: str) -> set:
    """The names a module's code starts: [python, "-m", "tuxtalk.X"],
    start_helper_window("tuxtalk.X"), and "... -m tuxtalk.X" in a string
    that isn't a docstring or a statement of its own."""
    found, docs = set(), set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            docs.add(id(node.value))
        items = (node.elts if isinstance(node, (ast.List, ast.Tuple))
                 else node.args if isinstance(node, ast.Call) else [])
        values = [item.value if isinstance(item, ast.Constant) else None for item in items]
        found.update(name for flag, name in itertools.pairwise(values) if flag == "-m")
        if (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "start_helper_window"
                and values and values[0]):
            found.add(values[0])
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in docs):
            found.update(_SHELL.findall(node.value))
    return {name for name in found if isinstance(name, str) and name.startswith("tuxtalk.")}


def _started_names() -> list:
    files = subprocess.run(["git", "ls-files", *_LAUNCHERS], cwd=ROOT, capture_output=True,
                           text=True, check=True).stdout.split()
    names = set()
    for name in files:
        path = ROOT / name
        if path.suffix == ".py":
            names |= _in_code(path.read_text(encoding="utf-8"))
        elif path.suffix in (".sh", "") and path.is_file():
            names.update(_SHELL.findall(path.read_text(encoding="utf-8", errors="replace")))
    return sorted(names)


def test_the_programs_started_by_name_are_found():
    assert {"tuxtalk.app", "tuxtalk.prefs", "tuxtalk.tray", "tuxtalk.explain",
            "tuxtalk.parakeet_gpu_worker"} <= set(_started_names())


@pytest.mark.parametrize("name", _started_names())
def test_each_program_started_by_name_is_there_to_run(name):
    """A folder runs by its __main__.py; a module needs only to be found."""
    spec = importlib.util.find_spec(name)
    assert spec is not None, f"{name} isn't a module"
    if spec.submodule_search_locations is not None:
        assert importlib.util.find_spec(f"{name}.__main__") is not None, (
            f"{name} is a folder with no __main__.py")


def test_the_tuxtalk_command_s_entry_point_is_a_main_to_call():
    pyproject = config.parse_toml_text((ROOT / "pyproject.toml").read_text())
    module, _, function = pyproject["tool"]["poetry"]["scripts"]["tuxtalk"].partition(":")
    assert callable(getattr(importlib.import_module(module), function))
