"""The VM checks for clicking by name (tests/vm/checks_click_by_name.py) say
what TuxTalk takes as a click, and read its log as it writes it. A phrase
TuxTalk typed as words, or a misread count, would fail or pass a check for
the wrong reason.
"""
import contextlib
import os
import subprocess
import types

import pytest
from conftest import import_vm_tool

from tuxtalk.pointer import click_match
from tuxtalk.commands import command_phrases
from tuxtalk.pointer.click_phrases import ClickRequest, NumbersRequest

pytest.importorskip("tomllib", reason="the VM harness needs Python 3.11 or newer")
clicks = import_vm_tool("checks_click_by_name")
voices = import_vm_tool("voices")
run = import_vm_tool("run")
CLICK_IDS = {"click_by_name", "click_by_name_numbers", "click_show_numbers"}


@pytest.mark.parametrize("key", sorted(run.VMS))
def test_every_vm_runs_the_click_checks(key):
    """The file manager's on KDE and GNOME only, and on GNOME each again
    with the extension: a check renamed, given the wrong desktops or
    dropped from the extension's list would leave the report without a
    word."""
    spec = run.VMS[key]
    ids = {c.id for c in run.selected(spec)}
    wanted = CLICK_IDS | ({"click_folder_by_name"} if {"kde", "gnome"} & set(spec.tags)
                          else set())
    if "gnome" in spec.tags:
        wanted |= {f"ext_{i}" for i in wanted}
    assert wanted <= ids
    assert ("click_folder_by_name" in ids) == bool({"kde", "gnome"} & set(spec.tags))


@pytest.mark.parametrize("phrase_id, numbers, expected", [
    ("click_apple", False, ClickRequest(name="apple")),
    ("click_cherry", False, ClickRequest(name="cherry")),
    ("click_recipes", False, ClickRequest(name="recipes")),
    ("click_number_two", True, ClickRequest(number=2)),
    ("show_numbers", False, NumbersRequest("show")),
    ("hide_numbers", True, NumbersRequest("hide")),
])
def test_each_phrase_the_checks_say_is_the_click_they_mean(phrase_id, numbers, expected):
    said = voices.load_phrases()[phrase_id]["say"]
    assert command_phrases.parse(said, navigation=False, actions=True,
                                 numbers=numbers) == expected


def test_the_folder_clicked_in_the_file_manager_is_the_only_thing_called_that():
    """GNOME Files and Dolphin both list Documents in their sidebar too: two
    things called that are numbered, not clicked, and the check failed. The
    names are the home folder's, in the sidebar and in the list."""
    places = ["Recent", "Starred", "Home", "Desktop", "Documents", "Downloads", "Music",
              "Pictures", "Videos", "Trash", "Network", "Other Locations"]
    names = places + [f"{name}. Folder" for name in places[3:9]]
    names.append(f"{clicks.FOLDER}. Folder")
    said = command_phrases.parse(voices.load_phrases()["click_recipes"]["say"],
                                 navigation=False, actions=True)
    assert click_match.matches(said.name, names) == [len(names) - 1]


def test_the_count_of_numbers_shown_is_the_last_the_log_gives():
    log = ("INFO - Click numbers: 2 shown\nINFO - Click numbers hidden: asked\n"
           "INFO - Click numbers: 9 shown\n")
    assert clicks.numbers_shown(log) == 9
    assert clicks.numbers_shown("INFO - Click numbers not shown: no X display") is None


class FakeVM:
    """A VM whose file manager opens a window called Home when started,
    which a quit in the session closes if *quits*, and pkill if *killable*.
    *windows* are open before; *folder_there*: ~/Recipes or a bookmark to
    it already is; *selected_in*: the process whose list has Recipes
    selected after the click (the file manager's by default); *plasma*:
    what plasmashell --version says."""

    PID = 300

    def __init__(self, tags, quits=True, killable=True, windows=(), folder_there=False,
                 selected_in=PID, plasma="plasmashell 6.5.4"):
        self.spec = types.SimpleNamespace(tags=tags)
        self.plasma = plasma
        self.home, self.quits, self.killable = "/home/ron", quits, killable
        self.others, self.files, self.folder_there = list(windows), [], folder_there
        self.session_calls, self.ssh_calls, self.answers = [], [], True
        self.selected_in, self.searched = selected_in, []
        app = "dolphin" if "kde" in tags else "org.gnome.Nautilus"
        self.files_window = {"app": app, "pid": self.PID, "index": 0, "title": "Home"}

    @property
    def windows(self):
        return self.others + self.files

    def ssh(self, command, check=True):
        self.ssh_calls.append(command)
        if "plasmashell --version" in command:
            return types.SimpleNamespace(returncode=0, stdout=self.plasma, stderr="")
        if command.startswith("pgrep"):
            running = any(w["app"] == self.files_window["app"] for w in self.windows)
            return types.SimpleNamespace(returncode=0 if running else 1, stderr="")
        if command.startswith("pkill") and self.killable:
            self.files = []
            self.others = [w for w in self.others if w["app"] != self.files_window["app"]]
        there = "mkdir" in command and self.folder_there
        return types.SimpleNamespace(returncode=clicks.FOLDER_THERE if there else 0, stderr="")

    def session(self, *command, check=True):
        self.session_calls.append(command)
        if self.quits:
            self.files = []

    def session_background(self, _name, *_command):
        self.files = [self.files_window]

    def ui(self, what, *args, timeout=20, app=None, pid=None, index=None):
        """ui.py: "windows", or a search in the windows of *index* that
        *app* and *pid* narrow it to, as ui.py does, every app's without."""
        if what == "windows":
            return self.windows if self.answers else None
        looked = [w for w in self.windows if w["index"] == index
                  and app in (None, w["app"]) and pid in (None, w["pid"])]
        self.searched.extend(w["pid"] for w in looked)
        found = args[1] == f"~{clicks.FOLDER}" and any(
            w["pid"] == self.selected_in for w in looked)
        return {"states": ["selected"]} if found else None


class FakeRun:
    """A run whose test window logged the presses *presses*."""

    def __init__(self, presses="", tags=("kde",), **vm):
        self.presses, self.vm = presses, FakeVM(tags, **vm)

    def window_blind(self):
        return None

    def sink_ready(self, **_ready):
        pass

    def close_sink(self, _name):
        pass

    def sink_text(self, _name):
        return self.presses

    def shot(self, name):
        return name


@pytest.fixture
def said(monkeypatch):
    """The log each phrase brings (phrase id: log); a step whose line isn't
    in it fails. Nothing waits, and nothing is switched on."""
    logs = {}

    def step(_run, phrase_id, line):
        log = logs.get(phrase_id, "")
        return log, None if line in log else clicks.Outcome("fail", f"no {line}")
    monkeypatch.setattr(clicks, "_step", step)
    monkeypatch.setattr(clicks, "_mouse_on", lambda _run: contextlib.nullcontext())
    monkeypatch.setattr(clicks, "apps_seen", lambda _run: contextlib.nullcontext())
    now = [0.0]
    fake = types.SimpleNamespace(monotonic=lambda: now[0],
                                 sleep=lambda s: now.__setitem__(0, now[0] + s))
    monkeypatch.setattr(clicks, "time", fake)
    monkeypatch.setitem(clicks._until.__globals__, "time", fake)
    monkeypatch.setitem(clicks._buttons.__wrapped__.__globals__, "time", fake)
    return logs


CLICKED = "INFO - Clicked by name: a button\n"


@pytest.mark.parametrize("presses, status", [
    ("Apple 1\n", "pass"), ("", "fail"), ("Banana 1\n", "fail"), ("Apple 1\nApple 1\n", "fail"),
])
def test_click_apple_passes_on_apples_press_alone(said, presses, status):
    said["click_apple"] = CLICKED
    assert clicks.click_by_name(FakeRun(presses)).status == status


def test_click_apple_fails_when_tuxtalk_never_clicked(said):
    assert clicks.click_by_name(FakeRun("Apple 1\n")).status == "fail"


@pytest.mark.parametrize("presses, status", [
    ("Cherry 2\n", "pass"), ("Cherry 1\n", "fail"), ("", "fail"),
])
def test_number_two_must_press_the_second_cherry(said, presses, status):
    said["click_cherry"] = "INFO - Click numbers: 2 shown\n"
    said["click_number_two"] = "INFO - Click numbers hidden: one was picked\n" + CLICKED
    assert clicks.click_by_name_numbers(FakeRun(presses)).status == status


def test_click_cherry_numbering_anything_but_two_fails(said):
    said["click_cherry"] = "INFO - Click numbers: 4 shown\n"
    said["click_number_two"] = "INFO - Click numbers hidden: one was picked\n" + CLICKED
    assert clicks.click_by_name_numbers(FakeRun("Cherry 2\n")).status == "fail"


def test_showing_and_hiding_numbers_must_press_nothing(said):
    said["show_numbers"] = "INFO - Click numbers: 4 shown\n"
    said["hide_numbers"] = "INFO - Click numbers hidden: asked\n"
    assert clicks.click_show_numbers(FakeRun()).status == "pass"
    assert clicks.click_show_numbers(FakeRun("Apple 1\n")).status == "fail"


def test_the_file_manager_is_quit_inside_the_desktop_session(said):
    """`nautilus -q` over plain ssh has no session bus to find Files by: its
    window stayed open in front of the next checks."""
    said["click_recipes"] = CLICKED
    run = FakeRun(tags=("gnome",))
    assert clicks.click_folder_by_name(run).status == "pass"
    assert run.vm.session_calls == [("nautilus", "-q")] and run.vm.windows == []


def test_a_file_manager_that_stays_open_fails_the_check(said):
    said["click_recipes"] = CLICKED
    outcome = clicks.click_folder_by_name(FakeRun(quits=False, killable=False))
    assert outcome.status == "fail" and "stayed open" in outcome.detail


def test_a_recipes_folder_already_there_is_left_alone(said):
    """With --as-is on a VM that had one, the check's rmdir removed a
    folder it never made; and a second thing called Recipes is numbered,
    not clicked."""
    said["click_recipes"] = CLICKED
    run = FakeRun(folder_there=True)
    assert clicks.click_folder_by_name(run).status == "skip"
    assert not any("rmdir" in c for c in run.vm.ssh_calls) and run.vm.files == []


def test_the_folder_the_check_made_is_removed(said):
    said["click_recipes"] = CLICKED
    run = FakeRun()
    clicks.click_folder_by_name(run)
    assert run.vm.ssh_calls[-1] == f"rmdir ~/{clicks.FOLDER}"


def test_a_window_called_home_already_open_doesnt_hide_the_file_managers(said):
    said["click_recipes"] = CLICKED
    run = FakeRun(windows=[{"app": "Notes", "pid": 50, "index": 0, "title": "Home"}])
    assert clicks.click_folder_by_name(run).status == "pass"


def test_another_apps_window_opening_first_isnt_taken_for_the_file_manager(said):
    """A notification showing before Dolphin's window was taken for the
    file manager's: the check then waited for the notification to close."""
    said["click_recipes"] = CLICKED
    run = FakeRun()
    vm, start_files, windows_of = run.vm, run.vm.session_background, run.vm.ui

    def a_notification_first(*_command):
        vm.others.append({"app": "plasmashell", "pid": 60, "index": 3, "title": "Note"})

    def ui(what, *args, **where):
        if what == "windows" and vm.others and not vm.files:
            start_files("file-manager")     # its window comes a moment later
            return list(vm.others)
        return windows_of(what, *args, **where)
    vm.session_background, vm.ui = a_notification_first, ui
    outcome = clicks.click_folder_by_name(run)
    assert outcome.status == "pass", outcome.detail


def test_recipes_selected_in_another_app_isnt_the_file_managers(said):
    said["click_recipes"] = CLICKED
    run = FakeRun(windows=[{"app": "Notes", "pid": 50, "index": 0, "title": "Notes"}],
                  selected_in=50)
    outcome = clicks.click_folder_by_name(run)
    assert outcome.status == "fail" and "neither opened nor selected" in outcome.detail
    assert set(run.vm.searched) == {FakeVM.PID}


@pytest.mark.parametrize("tags, app", [
    (("kde",), "dolphin"),
    (("gnome",), "org.gnome.Nautilus"),
])
def test_a_file_manager_already_running_is_left_alone(said, tags, app):
    """With --as-is and a Dolphin or Files already open, the check's
    `pkill -x dolphin` or `nautilus -q` afterwards ended that one too, with
    every window the VM user had in it. The check skips, saying why."""
    said["click_recipes"] = CLICKED
    theirs = {"app": app, "pid": 100, "index": 0, "title": "Downloads"}
    run = FakeRun(tags=tags, windows=[theirs])
    outcome = clicks.click_folder_by_name(run)
    assert outcome.status == "skip" and "already running" in outcome.detail
    assert run.vm.windows == [theirs] and run.vm.session_calls == []
    assert not any(c.startswith("pkill") or "mkdir" in c for c in run.vm.ssh_calls)


def test_plasma_5s_dolphin_is_skipped_as_help_says(said):
    """Dolphin in Plasma 5 (Kubuntu 24.04) doesn't say its folders can be
    selected, which Help tells users: the check skips there, saying so,
    and opens nothing."""
    said["click_recipes"] = CLICKED
    run = FakeRun(plasma="plasmashell 5.27.12")
    outcome = clicks.click_folder_by_name(run)
    assert outcome.status == "skip" and "Plasma 5" in outcome.detail
    assert run.vm.session_calls == [] and run.vm.files == []


def test_a_window_without_a_process_id_is_searched_in_its_own_app_alone(said):
    """With the file manager's process id unreadable, the search for Recipes
    went without --pid, in every app's window of that index: one selected
    in another app passed the check."""
    said["click_recipes"] = CLICKED
    run = FakeRun(windows=[{"app": "Notes", "pid": 50, "index": 0, "title": "Notes"}],
                  selected_in=50)
    run.vm.files_window["pid"] = None
    outcome = clicks.click_folder_by_name(run)
    assert outcome.status == "fail" and "neither opened nor selected" in outcome.detail


def test_another_window_opening_meanwhile_isnt_the_file_manager_staying_open(said):
    said["click_recipes"] = CLICKED
    run = FakeRun(tags=("gnome",))
    quit_files = run.vm.session

    def quit_and_a_note_opens(*command, check=True):
        quit_files(*command, check=check)
        run.vm.others.append({"app": "Notes", "pid": 50, "index": 0, "title": "Note"})
    run.vm.session = quit_and_a_note_opens
    assert clicks.click_folder_by_name(run).status == "pass"


def test_an_accessibility_bus_that_stops_answering_isnt_taken_for_the_window_gone(said):
    said["click_recipes"] = CLICKED
    run = FakeRun(tags=("gnome",), quits=False, killable=False)

    def quit_and_the_bus_fails(*_command, check=True):
        run.vm.answers = False
    run.vm.session = quit_and_the_bus_fails
    outcome = clicks.click_folder_by_name(run)
    assert outcome.status == "fail" and "couldn't be read" in outcome.detail


class Shell:
    """A VM whose ssh commands run in a real shell here, with *home* as the
    home folder: the folder check's own command, not a stand-in's idea of it."""

    def __init__(self, home):
        self.home = home

    def ssh(self, command, check=True):
        env = {"HOME": str(self.home), "PATH": os.environ["PATH"], "LC_ALL": "C"}
        return subprocess.run(["bash", "-c", command], env=env, capture_output=True,
                              text=True, timeout=10)


@pytest.mark.parametrize("place, where", [
    ("file:///home/ron/Documents/food Recipes\n", ".config/gtk-3.0/bookmarks"),
    ('<bookmark href="file:///home/ron/Kochbuch"><title>Recipes</title></bookmark>\n',
     ".local/share/user-places.xbel"),
    ("file:///home/ron/Recipes\n", ".config/gtk-3.0/bookmarks"),
])
def test_a_place_already_called_recipes_is_left_alone(tmp_path, place, where):
    """A place counts by the name the file manager shows, not only where it
    leads: GTK's "food Recipes" and KDE's place titled Recipes went unseen."""
    (tmp_path / where).parent.mkdir(parents=True)
    (tmp_path / where).write_text(place)
    run = types.SimpleNamespace(vm=Shell(tmp_path))
    assert "places already name Recipes" in (clicks._make_folder(run) or "")
    assert not (tmp_path / clicks.FOLDER).exists()


def test_a_recipes_folder_already_in_the_home_folder_is_not_taken_for_one_made(tmp_path):
    """`mkdir -p` would succeed here, and the check would then remove the
    VM's own folder."""
    (tmp_path / clicks.FOLDER).mkdir()
    (tmp_path / clicks.FOLDER / "soup.txt").write_text("")
    run = types.SimpleNamespace(vm=Shell(tmp_path))
    assert "already has a Recipes in its home folder" in (clicks._make_folder(run) or "")


def test_the_folder_is_made_when_nothing_is_called_that(tmp_path):
    run = types.SimpleNamespace(vm=Shell(tmp_path))
    assert clicks._make_folder(run) is None
    assert (tmp_path / clicks.FOLDER).is_dir()


def test_a_folder_that_cant_be_made_says_why(tmp_path):
    """A home folder it can't write to isn't "already has a Recipes folder"."""
    if os.geteuid() == 0:
        pytest.skip("root can write anywhere")
    home = tmp_path / "home"
    home.mkdir(mode=0o500)
    try:
        why = clicks._make_folder(types.SimpleNamespace(vm=Shell(home)))
    finally:
        home.chmod(0o700)
    assert why.startswith("~/Recipes couldn't be made") and "Permission denied" in why
