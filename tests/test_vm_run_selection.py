"""The VM release runner (tests/vm/run.py) never passes a run that ran
nothing, and never mixes one run's results with another's.

A mistyped --only id used to filter every check away: the run touched the
VM, ran nothing and exited 0, which reads as "checked and fine".
"""
from datetime import datetime

import pytest
from conftest import import_vm_tool

# The harness reads its settings with tomllib, new in Python 3.11.
pytest.importorskip("tomllib", reason="the VM harness needs Python 3.11 or newer")
run = import_vm_tool("run")


def test_every_check_run_again_with_the_gnome_extension_exists():
    """A check renamed or removed would drop out of the extension's run
    without a word."""
    assert set(run.checks_extension.AGAIN) <= {c.id for c in run.CHECKS}


def test_a_check_id_that_doesnt_exist_is_refused():
    assert run.selection_problem(["kde"], {"basic_typo"}) == "no check called basic_typo"


def test_a_check_for_another_desktop_alone_is_refused():
    """The GNOME extension's checks don't run on KDE: nothing would."""
    assert run.selection_problem(["kde"], {"ext_install"}) == "ext_install doesn't run on kde"
    assert run.selection_problem(["ubuntu"], {"ext_install"}) is None


def test_a_full_run_and_a_real_selection_are_fine():
    assert run.selection_problem(["kde", "ubuntu"], None) is None
    assert run.selection_problem(["kde"], {"welcome"}) is None
    assert [c.id for c in run.selected(run.VMS["kde"], {"welcome"})] == ["welcome"]


def test_the_command_line_stops_before_any_vm_is_touched(monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(run, "test", lambda *a: started.append(a) or [])
    monkeypatch.setattr("sys.argv", ["run.py", "test", "kde", "--appimage", str(tmp_path),
                                     "--as-is", "--only", "welcome,basic_typo"])
    with pytest.raises(SystemExit) as stop:
        run.main()
    assert stop.value.code == 2 and started == []


def test_a_run_that_ran_nothing_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "test", lambda *a: [])
    monkeypatch.setattr("sys.argv", ["run.py", "test", "kde", "--appimage", str(tmp_path)])
    with pytest.raises(SystemExit) as stop:
        run.main()
    assert stop.value.code == 1


def test_a_middle_rerun_is_first_run_and_the_sections_named():
    """After a fix to one area, every VM runs first run (TuxTalk set up as
    a full run sets it) and that area, not the whole 45-minute run."""
    ids = run.section_checks(["mouse", "Desktop commands"])
    sections = {c.section for c in run.CHECKS if c.id in ids}
    assert sections == {"First run", "Mouse by voice", "Desktop commands by voice"}
    order = [c.id for c in run.selected(run.VMS["kde"], ids)]
    assert order[0] == "welcome" and "mouse_grid_desktop_zoom" in order


@pytest.mark.parametrize("name", ["windows-ish", "d"])
def test_a_section_name_that_isnt_one_stops_the_command_line(monkeypatch, tmp_path, name):
    """"d" starts Dictation and Desktop commands: run neither by guess."""
    started = []
    monkeypatch.setattr(run, "test", lambda *a: started.append(a) or [])
    monkeypatch.setattr("sys.argv", ["run.py", "test", "kde", "--appimage", str(tmp_path),
                                     "--sections", name])
    with pytest.raises(SystemExit) as stop:
        run.main()
    assert stop.value.code == 2 and started == []


def test_two_runs_started_in_the_same_second_get_folders_of_their_own(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "RUNS", tmp_path / "runs")
    at = datetime(2026, 10, 31, 12, 0, 1)
    first, second = run.new_run_folder(at), run.new_run_folder(at)
    assert first != second and first.is_dir() and second.is_dir()
    assert first.name == "2026-10-31-120001"


def test_the_harness_modules_dont_stay_importable_by_their_plain_names(monkeypatch):
    """"run" and "report" are common names: another test's import must not
    get the VM harness's, and an earlier module of that name stays."""
    import sys
    import types
    earlier = types.ModuleType("report")
    monkeypatch.setitem(sys.modules, "report", earlier)
    again = import_vm_tool("run")
    assert again.report is not earlier and again.report.build
    assert sys.modules["report"] is earlier
    assert "run" not in sys.modules and "harness" not in sys.modules


def test_every_check_sits_in_a_section_the_run_orders():
    """A section missing from SECTION_ORDER makes the whole run fail on
    the first VM, once it reaches the sorting."""
    unordered = {c.section for c in run.CHECKS} - set(run.SECTION_ORDER)
    assert not unordered, unordered


def test_the_open_apps_checks_run_on_every_desktop_after_type_at_pause():
    ids = ["open_text_editor", "open_again_focuses", "open_unknown_app", "open_gtk_app"]
    for key in ("kde", "ubuntu", "mint", "pop"):
        chosen = [c.id for c in run.selected(run.VMS[key], set(ids))]
        assert chosen == ids, key
    order = [c.id for c in run.selected(run.VMS["kde"], None)]
    assert order.index("pause_statement") < order.index("open_text_editor") < order.index(
        "ai_self_correct")


def test_the_phrases_the_open_apps_checks_say_exist():
    checks = import_vm_tool("checks_open_apps")
    voices = import_vm_tool("voices")
    assert set(checks.PHRASES) <= set(voices.load_phrases())
    assert {phrase for _program, phrase in checks.GTK_APPS} <= set(checks.PHRASES)


class _AnswerRun:
    """A stand-in for harness.Run that answers the one ssh call with *stdout*."""

    def __init__(self, stdout):
        self.vm = self
        self.stdout = stdout
        self.sent = []

    def ssh(self, command, check=True):
        self.sent.append(command)
        return type("Done", (), {"stdout": self.stdout, "returncode": 0})()


def test_a_long_program_name_is_found_by_its_command_not_by_its_process_name():
    """pgrep -x matches 15 characters of a name: "gnome-calculator" and
    "gnome-text-editor" never matched, and the check passed on nothing."""
    import re
    checks = import_vm_tool("checks_open_apps")
    pattern = re.compile(checks._running("gnome-calculator").strip("'"))
    assert pattern.search("/usr/bin/gnome-calculator")
    assert pattern.search("gnome-calculator --new-window")
    assert not pattern.search("/usr/bin/gnome-calculator-search-provider")


@pytest.mark.parametrize("stdout, problem", [
    ("NOT_FOUND\n", "couldn't find meld's process"),
    ("PYTHONPATH=/tmp/.mount_x/usr\nAPPDIR=/tmp/.mount_x\nREAD\n",
     "meld started with TuxTalk's APPDIR, PYTHONPATH"),
    ("READ\n", None),
])
def test_the_clean_environment_check_fails_when_it_reads_nothing(stdout, problem):
    """An app whose process wasn't found is not "started clean"."""
    checks = import_vm_tool("checks_open_apps")
    problems = checks._inherited(_AnswerRun(stdout), "meld")
    assert (problems[0].startswith(problem) if problem else problems == [])


def test_an_app_already_running_or_missing_is_skipped_not_failed():
    checks = import_vm_tool("checks_open_apps")
    assert "already running" in checks._nothing_to_open("Brought kate forward: it was "
                                                       "already open", "editor")
    assert "no editor" in checks._nothing_to_open(checks.NO_MATCH, "editor")
    assert checks._nothing_to_open("Opened org.kde.kate.desktop", "editor") is None


def test_the_lock_screen_check_runs_last_in_its_section():
    """A lock that can't be undone ends the run: every check after it is
    skipped, so none of its section may come after it."""
    order = [c.id for c in run.selected(run.VMS["kde"])
             if c.section == run.checks_desktop_commands.SECTION]
    assert order[-1] == "lock_screen" and "volume_commands" in order
