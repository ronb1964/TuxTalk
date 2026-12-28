"""The move script (scripts/move_modules.py), run on a small repository of
its own: modules moved into a folder still load and are loaded, every name
and path that named them follows, the records of what was stay as written,
and what it stages passes the commit hook's moves-only check. The modules'
names are made up, so a real move never rewrites these tests."""
import collections
import importlib.util
import subprocess
import sys

import pytest
from git_repo import ENV, edit, git, make_repo
from places import ROOT, TESTS

SCRIPT = ROOT / "scripts" / "move_modules.py"
_spec = importlib.util.spec_from_file_location("move_modules", SCRIPT)
move_modules = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(move_modules)

FILES = {
    "src/tuxtalk/__init__.py": '"""TuxTalk."""\n',
    "src/tuxtalk/config.py": "APP_ID = 'tt'\n",
    "src/tuxtalk/garden_paths.py": '"""The paths."""\nfrom .config import APP_ID\n\n\n'
                                   "def card():\n    return APP_ID\n",
    "src/tuxtalk/garden_beds.py": (
        '"""The beds."""\nimport logging\n\nfrom . import config, garden_paths\n'
        'from .garden_paths import card\n\nlogger = logging.getLogger("tuxtalk.garden_beds")\n'
        "\n\ndef build(size):\n    from . import porch  # a cycle: the porch builds the beds\n"
        "    return config.APP_ID * size + garden_paths.card() + card() + porch.NAME\n"),
    "src/tuxtalk/porch.py": ('"""The porch."""\nfrom . import config, garden_beds\n\n'
                             'NAME = "!"\n\n\ndef menu():\n'
                             "    return garden_beds.build(2) + config.APP_ID\n\n\n"
                             "def light():\n"
                             "    from . import config, garden_paths  # late: the paths light it\n"
                             "    return config.APP_ID + garden_paths.card()\n"),
    "src/tuxtalk/lantern.py": '"""A lantern."""\n',
    "tests/test_garden_beds.py": (
        "from tuxtalk import garden_beds\nfrom tuxtalk.garden_paths import card\n\n\n"
        "def test_build(monkeypatch):\n"
        '    monkeypatch.setattr("tuxtalk.garden_beds.config.APP_ID", "x")\n'
        "    assert garden_beds.build(1) == card()\n"),
    "tests/code_health_baseline.json": '{"garden_beds.py::build": {"decisions": 16}}\n',
    "pyproject.toml": ('[tool.ruff.lint.per-file-ignores]\n'
                       '"src/tuxtalk/garden_beds.py" = ["B905"]\n'),
    "CLAUDE.md": "- `src/tuxtalk/garden_beds.py`: the beds\n",
    "CHANGELOG.md": "- garden_beds.py was split out of garden_paths.py\n",
}
GARDEN = ("garden", "--doc", "The garden.", "garden_beds", "garden_paths")
MARKED = "Into garden/\n\nDocs: none, modules moved into folders\nMoves-only: yes\n"

# A module moved into a folder of its own name, and one that runs it.
NAMESAKE = {
    "src/tuxtalk/garden.py": ('"""The garden."""\nfrom . import garden_paths\n\n\ndef main():\n'
                              '    print("garden", garden_paths.card())\n\n\n'
                              'if __name__ == "__main__":\n    main()\n'),
    "src/tuxtalk/gate.py": ('"""Opens the garden."""\nimport subprocess\nimport sys\n\n'
                            "from . import garden\n\n"
                            'RUN = [sys.executable, "-m", "tuxtalk.garden"]\n'
                            'ENTRY = "tuxtalk.garden:main"\n\n\n'
                            "def start():\n    return subprocess.run(RUN, capture_output=True, "
                            "text=True, check=True).stdout, garden.main\n"),
    "tests/test_gate.py": ("def test_main(monkeypatch):\n"
                           '    monkeypatch.setattr("tuxtalk.garden.garden_paths.card", str)\n'),
}


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path, FILES)


def _run(repo, *args):
    return subprocess.run([sys.executable, SCRIPT, *args], cwd=repo, env=ENV,
                          capture_output=True, text=True, check=False)


def _python(repo, code):
    env = {**ENV, "PYTHONPATH": str(repo / "src")}
    return subprocess.run([sys.executable, "-c", code], cwd=repo, env=env, capture_output=True,
                          text=True, check=True).stdout.strip()


def _hook(repo):
    (repo / "message").write_text(MARKED)
    return subprocess.run([sys.executable, ROOT / ".githooks" / "docs_in_commit.py",
                           repo / "message"], cwd=repo, env=ENV, capture_output=True,
                          text=True, check=False)


def test_moved_modules_still_load_and_are_loaded(repo):
    moved = _run(repo, *GARDEN)
    assert moved.returncode == 0, moved.stderr
    assert not (repo / "src/tuxtalk/garden_beds.py").exists()
    assert (repo / "src/tuxtalk/garden/__init__.py").read_text() == '"""The garden."""\n'
    assert _python(repo, "from tuxtalk import porch; print(porch.menu())") == "tttttttt!tt"
    assert _python(repo, "from tuxtalk.garden import beds; print(beds.logger.name)") \
        == "tuxtalk.garden.beds"


def test_imports_are_written_for_each_file_s_new_place(repo):
    """In full, inside a folder too, as every import is; the code keeps the
    names it used, and a lazy import keeps the comment saying why."""
    _run(repo, *GARDEN)
    beds = (repo / "src/tuxtalk/garden/beds.py").read_text()
    assert ("from tuxtalk import config\nfrom tuxtalk.garden import paths as garden_paths\n"
            "from tuxtalk.garden.paths import card\n") in beds
    assert "    from tuxtalk import porch  # a cycle: the porch builds the beds\n" in beds
    paths = (repo / "src/tuxtalk/garden/paths.py").read_text()
    assert "from tuxtalk.config import APP_ID\n" in paths
    porch = (repo / "src/tuxtalk/porch.py").read_text()
    assert "from tuxtalk import config\nfrom tuxtalk.garden import beds as garden_beds\n" in porch
    assert ("    from tuxtalk import config  # late: the paths light it\n"
            "    from tuxtalk.garden import paths as garden_paths  # late: the paths light it\n"
            in porch)


def test_every_name_and_path_follows_but_the_records_of_what_was(repo):
    _run(repo, *GARDEN)
    test = (repo / "tests/test_garden_beds.py").read_text()
    assert test.startswith("from tuxtalk.garden import beds as garden_beds\n"
                           "from tuxtalk.garden.paths import card\n")
    assert '"tuxtalk.garden.beds.config.APP_ID"' in test
    assert '"garden/beds.py::build"' in (repo / "tests/code_health_baseline.json").read_text()
    assert '"src/tuxtalk/garden/beds.py"' in (repo / "pyproject.toml").read_text()
    assert "src/tuxtalk/garden/beds.py" in (repo / "CLAUDE.md").read_text()
    assert (repo / "CHANGELOG.md").read_text() == FILES["CHANGELOG.md"]


def test_what_it_stages_passes_the_commit_hook(repo):
    _run(repo, *GARDEN)
    hook = _hook(repo)
    assert hook.returncode == 0, hook.stderr
    renames = git(repo, "diff", "--cached", "--find-renames=30%", "--name-status").stdout
    assert renames.count("\nR") + renames.startswith("R") == 2


def test_test_files_move_as_they_are(repo):
    _run(repo, *GARDEN)
    git(repo, "commit", "-q", "-m", "moved")
    assert _run(repo, "garden", "--tests", "test_garden_beds").returncode == 0
    assert "R  tests/test_garden_beds.py -> tests/garden/test_garden_beds.py" in git(
        repo, "status", "--porcelain").stdout


def test_a_module_moved_into_its_namesake_folder_still_runs_by_its_old_name(tmp_path):
    """garden.py into garden/: `python -m tuxtalk.garden` runs through the
    folder's __main__.py, so a run target keeps its name while every name of
    the module's insides follows it."""
    repo = make_repo(tmp_path, {**FILES, **NAMESAKE})
    moved = _run(repo, *GARDEN[:3], "garden", *GARDEN[3:])
    assert moved.returncode == 0, moved.stderr
    assert "delete src/tuxtalk/garden/garden.py's `if __name__ ==` block" in moved.stdout
    gate = (repo / "src/tuxtalk/gate.py").read_text()
    assert 'RUN = [sys.executable, "-m", "tuxtalk.garden"]' in gate
    assert 'ENTRY = "tuxtalk.garden.garden:main"' in gate
    assert "from tuxtalk.garden import garden\n" in gate
    assert '"tuxtalk.garden.garden.garden_paths.card"' in (repo / "tests/test_gate.py").read_text()
    assert (repo / "src/tuxtalk/garden/__main__.py").read_text() == (
        '"""python -m tuxtalk.garden: the garden module\'s main()."""\n'
        "from tuxtalk.garden.garden import main\n\nmain()\n")
    assert _python(repo, "from tuxtalk import gate; print(gate.start()[0])") == "garden tt"
    hook = _hook(repo)
    assert hook.returncode == 0, hook.stderr


@pytest.mark.parametrize("files, why", [
    # Another test of __name__ isn't the program body main() stands for.
    ({"src/tuxtalk/garden.py": NAMESAKE["src/tuxtalk/garden.py"].replace("==", "!=")},
     "runs more than main()"),
    ({"src/tuxtalk/garden.py": NAMESAKE["src/tuxtalk/garden.py"] + "else:\n    print(1)\n"},
     "runs more than main()"),
    ({"src/tuxtalk/garden/__main__.py": '"""Kept."""\n'}, "__main__.py is taken"),
])
def test_a_namesake_it_cant_give_a_main_safely_is_refused(tmp_path, files, why):
    repo = make_repo(tmp_path, {**FILES, **NAMESAKE, **files})
    refused = _run(repo, *GARDEN[:3], "garden", *GARDEN[3:])
    assert refused.returncode != 0 and why in refused.stderr
    assert (repo / "src/tuxtalk/garden.py").exists()


@pytest.mark.parametrize("code, reported", [
    ("from tuxtalk import garden_beds", True),
    ("import tuxtalk.garden_beds as garden_beds", False),
])
def test_an_import_in_a_tests_program_is_found_unless_the_move_renames_it(tmp_path, code,
                                                                          reported):
    """A test's `python -c` program is a string: the move can't rewrite its
    imports, only the dotted names in it."""
    program = f'PROGRAM = """\n{code}\nprint(garden_beds.build(1))\n"""\n'
    repo = make_repo(tmp_path, {**FILES, "tests/test_program.py": program})
    moved = _run(repo, *GARDEN)
    assert ("tests/test_program.py:1 has code in a string" in moved.stderr) is reported
    assert moved.returncode == reported


def test_a_line_the_move_makes_too_long_is_found(repo):
    edit(repo, "src/tuxtalk/porch.py", '"""The porch."""\n',
         '"""The porch."""\n# ' + "-" * 79 + " tuxtalk.lantern\n")
    git(repo, "commit", "-qam", "a long comment")
    moved = _run(repo, *GARDEN, "lantern")
    assert moved.returncode == 1
    assert "src/tuxtalk/porch.py:2 is now over 100 characters" in moved.stderr


@pytest.mark.parametrize("change, args, why", [
    (("src/tuxtalk/config.py", "'tt'", "'TT'"), GARDEN, "clean tree"),
    (None, ["signal", "--doc", "S.", "garden_paths"], "isn't one of Python's modules"),
    (None, ["class", "--doc", "C.", "garden_paths"], "Python's modules or words"),
    (None, ["porch", "--doc", "P.", "garden_paths"], "porch.py would share its name"),
    (None, ["garden", "garden_paths"], "--doc"),
    (None, ["garden", "--doc", "x" * 95, "garden_paths"], "--doc: a line of at most 94"),
    (("tests/test_garden_beds.py", "def test_build", "HERE = __file__\n\n\ndef test_build"),
     ["garden", "--tests", "test_garden_beds"], "finds files from its own place"),
])
def test_a_move_it_cant_do_safely_is_refused_before_anything_moves(repo, change, args, why):
    if change:
        edit(repo, *change)
        if "tests/" in change[0]:
            git(repo, "commit", "-qam", "a test that finds files beside itself")
    refused = _run(repo, *args)
    assert refused.returncode != 0 and why in refused.stderr
    assert (repo / "src/tuxtalk/garden_paths.py").exists()
    assert not (repo / "src/tuxtalk/garden").exists()


@pytest.mark.parametrize("folder, name, becomes", [
    ("prefs", "prefs_dictation", "dictation"),
    ("wake", "wake_words", "words"),
    ("sound", "sound_signal", "sound_signal"),      # signal is Python's own
    ("tray", "tray", "tray"),
    ("ui", "window_fit", "window_fit"),
])
def test_a_module_loses_its_folder_s_prefix_unless_python_has_that_name(folder, name, becomes):
    assert move_modules.new_name(folder, name) == becomes


def test_a_module_keeps_its_prefix_beside_a_folder_of_that_name(tmp_path, monkeypatch):
    """garden/beds/ holding the beds' data: garden_beds.py beside it as
    beds.py would hide it from import and confuse every reader."""
    (tmp_path / "src/tuxtalk/garden/beds").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    assert move_modules.new_name("garden", "garden_beds") == "garden_beds"
    assert move_modules.new_name("garden", "garden_paths") == "paths"


def test_a_test_that_names_another_module_s_file_can_still_move():
    """garden_beds.__file__ is where that module is, from any folder."""
    assert move_modules.finds_files_from_its_place("HERE = __file__\n")
    assert not move_modules.finds_files_from_its_place(
        "from tuxtalk import garden_beds\nHERE = garden_beds.__file__\n")


def test_no_test_finds_files_from_its_own_place():
    """A test that did would lose them on moving into a folder of tests/,
    which the move script refuses to do; tests/places.py says where they
    are. The VM harness's tools are copied into the VMs, so they stay."""
    found = sorted(str(path.relative_to(TESTS)) for path in TESTS.rglob("*.py")
                   if path.name != "places.py" and path.relative_to(TESTS).parts[0] != "vm"
                   and move_modules.finds_files_from_its_place(path.read_text(encoding="utf-8")))
    assert found == [], f"Find these tests' files through tests/places.py: {found}"


def test_no_two_test_files_share_a_name():
    """tests/ has no __init__.py files, so pytest loads each test file by
    its name alone: a second tests/*/test_dictation.py stops the whole run
    with "import file mismatch". A test moving into a folder keeps its name."""
    names = collections.Counter(path.name for path in TESTS.rglob("test_*.py"))
    assert [name for name, count in names.items() if count > 1] == []


def test_a_comment_inside_an_import_s_brackets_stays():
    """A file's noqa or reason on a bracketed import isn't lost when the
    import is written again for a moved module."""
    written = move_modules.rewrite_imports(
        "from . import (config,  # noqa: E402\n               garden_beds)\n",
        "src/tuxtalk/porch.py", "src/tuxtalk/porch.py",
        {"tuxtalk.garden_beds": "tuxtalk.garden.beds"})
    assert written.split("\n")[0].endswith("# noqa: E402")
    assert "beds as garden_beds" in written
    many = ", ".join(f"lantern_{n}" for n in range(12))
    long = move_modules.rewrite_imports(
        f"from . import ({many},  # noqa: E402\n               garden_beds)\n",
        "src/tuxtalk/porch.py", "src/tuxtalk/porch.py",
        {"tuxtalk.garden_beds": "tuxtalk.garden.beds"})
    assert max(map(len, long.split("\n"))) <= 100
    assert long.split("\n")[0].endswith("# noqa: E402")


def test_another_folder_s_file_of_the_same_name_keeps_its_name():
    """garden_beds' folder already holds porch/beds.py when beds.py moves
    into garden/: only beds.py itself, by any of its paths, follows."""
    names = move_modules.commit_size.new_names(
        [("src/tuxtalk/beds.py", "src/tuxtalk/garden/beds.py")])
    rename = move_modules.commit_size.renamer(move_modules.commit_size.written(names))
    assert rename("porch/beds.py::water, src/tuxtalk/porch/beds.py") == (
        "porch/beds.py::water, src/tuxtalk/porch/beds.py")
    assert rename("beds.py::water, src/tuxtalk/beds.py, ./beds.py, tuxtalk.beds") == (
        "garden/beds.py::water, src/tuxtalk/garden/beds.py, ./garden/beds.py, tuxtalk.garden.beds")
