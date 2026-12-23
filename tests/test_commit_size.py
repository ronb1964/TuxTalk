"""The commit size check (.githooks/commit_size.py), run by the commit hook
on commits staged in a small repository of its own: past 20 files a commit
gets a warning, unless it is marked Moves-only and holds only moves, which
the check confirms."""
import subprocess
import sys

import pytest
from git_repo import ENV, edit, git, make_repo
from places import ROOT

HOOK = ROOT / ".githooks" / "docs_in_commit.py"
MARKED = ("Move the garden's beds into garden/\n\n"
          "Docs: none, modules moved into folders\nMoves-only: yes\n")

FILES = {
    "src/tuxtalk/__init__.py": '"""TuxTalk."""\n',
    "src/tuxtalk/config.py": "APP_ID = 'tuxtalk'\n",
    "src/tuxtalk/garden_beds.py": (
        '"""The beds.\n\nWhat grows where."""\nfrom . import config\n\n'
        "try:\n    import tomllib\nexcept ImportError: import json as tomllib\n\n\n"
        "def build(size):\n    return config.APP_ID * size, tomllib\n\n\n"
        "def main():\n    print(build(1))\n"),
    "src/tuxtalk/porch.py": (
        '"""The porch."""\nimport os as place, sys as args\n\nfrom . import config, garden_beds\n\n'
        'TAB = "garden_beds"\n\n\n'
        "def menu():\n    # garden_beds.build makes the tab\n"
        "    return garden_beds.build(2), config.APP_ID, args.argv, place.sep\n"),
    "tests/test_garden_beds.py": (
        "def test_build(monkeypatch):\n"
        '    monkeypatch.setattr("tuxtalk.garden_beds.config.APP_ID", "x")\n'),
    "tests/code_health_baseline.json": '{"garden_beds.py::build": 1}\n',
}


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path, FILES)


def _move(repo):
    """garden_beds moved into garden/ by hand: the file renamed, its
    folder's __init__.py, and every line that names it rewritten."""
    (repo / "src/tuxtalk/garden").mkdir()
    git(repo, "mv", "src/tuxtalk/garden_beds.py", "src/tuxtalk/garden/beds.py")
    (repo / "src/tuxtalk/garden/__init__.py").write_text('"""The garden."""\n')
    (repo / "src/tuxtalk/garden/__main__.py").write_text(
        '"""python -m tuxtalk.garden."""\nfrom tuxtalk.garden.beds import main\n\nmain()\n')
    edit(repo, "src/tuxtalk/garden/beds.py", "from . import config", "from .. import config")
    edit(repo, "src/tuxtalk/porch.py", "from . import config, garden_beds",
         "from . import config\nfrom .garden import beds")
    edit(repo, "src/tuxtalk/porch.py", "garden_beds.build", "beds.build", count=2)
    edit(repo, "tests/test_garden_beds.py", "tuxtalk.garden_beds",
         "tuxtalk.garden.beds")
    edit(repo, "tests/code_health_baseline.json", "garden_beds.py", "garden/beds.py")


def _check(repo, message):
    git(repo, "add", "-A")
    (repo / "message").write_text(message)
    return subprocess.run([sys.executable, HOOK, repo / "message"], cwd=repo, env=ENV,
                          capture_output=True, text=True, check=False)


def test_a_commit_that_only_moves_a_module_passes(repo):
    _move(repo)
    checked = _check(repo, MARKED)
    assert checked.returncode == 0, checked.stderr


@pytest.mark.parametrize("path, old, new, why", [
    ("src/tuxtalk/porch.py", "beds.build(2)", "beds.build(3)", "more than the moved"),
    ("src/tuxtalk/porch.py", "import os as place, sys as args\n",
     "import os as place, sys as args\nimport shutil\n", "load other modules"),
    # Each import binding what it bound before, and where it did it.
    ("src/tuxtalk/porch.py", "import os as place, sys as args", "import os as args, sys as place",
     "more than the moved"),
    ("src/tuxtalk/porch.py", "import os as place, sys as args\n\n", "\n\n",
     "load other modules"),
    ("src/tuxtalk/garden/beds.py", "except ImportError: import json",
     "except OSError: import json", "more than the moved"),
    # A string that happens to be a moved module's plain name is a value, not a name.
    ("src/tuxtalk/porch.py", 'TAB = "garden_beds"', 'TAB = "beds"', "more than the moved"),
    ("src/tuxtalk/garden/beds.py", "The beds.\n\nWhat", "The beds.\n\n\nWhat",
     "more than the moved"),
    ("tests/code_health_baseline.json", "{", "\n{", "more than the moved"),
    ("src/tuxtalk/garden/beds.py", "from .. import config", "from .. import config as c",
     "bind new names"),
    ("tests/code_health_baseline.json", ": 1}", ": 2}", "more than the moved"),
    ("src/tuxtalk/porch.py", "from .garden import beds",
     "from .garden import beds; beds.build(9)", "more than the moved"),
    ("src/tuxtalk/garden/__init__.py", '"""The garden."""\n',
     '"""The garden."""\nimport shutil\nshutil.rmtree("beds")\n', "more than a docstring"),
    ("src/tuxtalk/garden/__init__.py", '"""The garden."""\n',
     '"""The garden."""\nfrom unrelated import main\nmain()\n', "more than a docstring"),
    ("src/tuxtalk/garden/__main__.py", "from tuxtalk.garden.beds import main\n\n", "",
     "a moved module's main imported"),
    ("src/tuxtalk/garden/__main__.py", "main()\n", "main()\nmain()\n",
     "a moved module's main imported"),
    # A module of that name outside the folder isn't the one moved in.
    ("src/tuxtalk/garden/__main__.py", "from tuxtalk.garden.beds", "from tuxtalk.beds",
     "a moved module's main imported"),
])
def test_a_marked_commit_that_changes_more_is_refused(repo, path, old, new, why):
    """A number raised in a baseline, a new import, a changed call, code on
    an import's line or in a new folder's __init__.py hides among hundreds
    of renamed lines, so the mark has to be checked."""
    _move(repo)
    edit(repo, path, old, new)
    checked = _check(repo, MARKED)
    assert checked.returncode == 1 and path in checked.stderr and why in checked.stderr


def test_imports_binding_one_name_swapped_are_refused(tmp_path):
    """Python binds in order, so the later of two imports of one name wins:
    swapped, the code calls the other one, though the run's set is the same."""
    imports = "import os as place, sys as args\n"
    porch = FILES["src/tuxtalk/porch.py"].replace(imports, imports + "import shutil as place\n")
    repo = make_repo(tmp_path, {**FILES, "src/tuxtalk/porch.py": porch})
    _move(repo)
    edit(repo, "src/tuxtalk/porch.py", "import os as place, sys as args\nimport shutil as place",
         "import shutil as place\nimport os as place, sys as args")
    checked = _check(repo, MARKED)
    assert checked.returncode == 1 and "more than the moved" in checked.stderr


def test_an_import_moved_into_a_function_is_refused(repo):
    _move(repo)
    edit(repo, "src/tuxtalk/porch.py", "import os as place, sys as args\n\n", "")
    edit(repo, "src/tuxtalk/porch.py", "def menu():\n",
         "def menu():\n    import os as place, sys as args\n")
    checked = _check(repo, MARKED)
    assert checked.returncode == 1 and "more than the moved" in checked.stderr


def test_a_file_made_executable_is_refused(repo):
    _move(repo)
    (repo / "src/tuxtalk/config.py").chmod(0o755)
    checked = _check(repo, MARKED)
    assert checked.returncode == 1 and "config.py changes its file mode" in checked.stderr


def test_a_new_file_or_no_move_at_all_is_refused(repo):
    _move(repo)
    (repo / "src/tuxtalk/garden/sounds.py").write_text("VOLUME = 1\n")
    assert "sounds.py is new" in _check(repo, MARKED).stderr
    (repo / "src/tuxtalk/garden/sounds.py").unlink()
    git(repo, "reset", "-q", "--hard")
    edit(repo, "src/tuxtalk/config.py", "'tuxtalk'", "'TuxTalk'")
    assert "renames no file" in _check(repo, MARKED).stderr


def test_amending_a_marked_commit_is_measured_from_the_commit_before_it(repo):
    """An amend's commit is everything since the commit before it; measured
    from HEAD, the move being amended, it renamed nothing and was refused."""
    hook = repo / ".git/hooks/commit-msg"
    hook.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{HOOK}" "$1"\n')
    hook.chmod(0o755)
    _move(repo)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", MARKED)
    amended = subprocess.run(["git", "commit", "-q", "--amend", "--no-edit"], cwd=repo,
                             env=ENV, capture_output=True, text=True, check=False)
    assert amended.returncode == 0, amended.stderr


@pytest.mark.parametrize("count, warned, message", [
    (20, False, "Many tests\n"), (21, True, "Many tests\n"),
    (21, True, "Many tests\n\nMoves-only: no\n"),
])
def test_past_20_files_an_unmarked_commit_is_warned_about(repo, count, warned, message):
    for number in range(count):
        (repo / f"tests/test_{number}.py").write_text("")
    checked = _check(repo, message)
    assert checked.returncode == 0 and ("past about 20" in checked.stderr) is warned
