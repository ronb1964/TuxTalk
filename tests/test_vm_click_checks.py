"""The VM checks for clicking by name (tests/vm/checks_click_by_name.py) say
what TuxTalk takes as a click, and read its log as it writes it. A phrase
TuxTalk typed as words, or a misread count, would fail or pass a check for
the wrong reason.
"""
import contextlib
import types

import pytest
from conftest import import_vm_tool

from tuxtalk import click_match, command_phrases
from tuxtalk.click_phrases import ClickRequest, NumbersRequest

pytest.importorskip("tomllib", reason="the VM harness needs Python 3.11 or newer")
clicks = import_vm_tool("checks_click_by_name")
voices = import_vm_tool("voices")
run = import_vm_tool("run")
CLICK_IDS = {"click_by_name", "click_by_name_numbers", "click_show_numbers"}


@pytest.mark.parametrize("key", sorted(run.VMS))
def test_every_vm_runs_the_click_checks(key):
    """The file manager's on KDE and GNOME only, and on GNOME each again
    with the extension: a check the runner stopped importing, or dropped
    from the extension's list, would leave the report without a word."""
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
    """A VM whose file manager opens a window when started, which a quit in
    the session closes if *quits*, and pkill if *killable*."""

    def __init__(self, tags, quits=True, killable=True):
        self.spec = types.SimpleNamespace(tags=tags)
        self.home, self.quits, self.killable = "/home/ron", quits, killable
        self.windows, self.session_calls = [], []

    def ssh(self, command, check=True):
        if command.startswith("pkill") and self.killable:
            self.windows = []

    def session(self, *command, check=True):
        self.session_calls.append(command)
        if self.quits:
            self.windows = []

    def session_background(self, _name, *_command):
        self.windows = [{"title": "Home"}]

    def ui(self, what, *args, timeout=20):
        if what == "windows":
            return self.windows
        return {"states": ["selected"]} if args[1] == f"~{clicks.FOLDER}" else None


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
