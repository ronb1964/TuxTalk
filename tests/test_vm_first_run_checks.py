"""The VM first-run check on a desktop with no tray (Silverblue) closes
TuxTalk's menu window whenever it opened: left open, it took every later
check's click in the middle of the screen.
"""
import types

import pytest
from conftest import import_vm_tool

pytest.importorskip("tomllib", reason="the VM harness needs Python 3.11 or newer")
firstrun = import_vm_tool("checks_firstrun")

WHY = "INFO - No system tray and no extension running: showing the menu window\n"


def no_tray_run(log, menu_open):
    """A run whose log since the mark is *log*, with the menu window open
    if *menu_open*; Esc closes it."""
    vm = types.SimpleNamespace(taps=[], menu_open=menu_open)
    vm.ui = lambda *_args, timeout=20: {"name": "TuxTalk"} if vm.menu_open else None
    vm.tap = lambda key: (vm.taps.append(key), setattr(vm, "menu_open", False))
    return types.SimpleNamespace(vm=vm, log_since=lambda _mark: log, shot=lambda name: name)


@pytest.mark.parametrize("log, problem", [
    (WHY, None),
    ("", "menu window found: True; the log says why: False"),
])
def test_the_menu_window_is_closed_whether_or_not_the_log_says_why(log, problem):
    run = no_tray_run(log, menu_open=True)
    assert firstrun._menu_window(run, 0) == (problem, "menu-window")
    assert run.vm.taps == ["esc"] and not run.vm.menu_open


def test_the_log_is_read_after_waiting_for_the_menu_window():
    """The log was read before the wait for the window, so a line written as
    it opened was missed and the check failed though all was well."""
    log = []
    run = no_tray_run("", menu_open=True)
    run.log_since = lambda _mark: "".join(log)
    shown = run.vm.ui
    run.vm.ui = lambda *args, timeout=20: (log.append(WHY), shown(*args, timeout=timeout))[1]
    assert firstrun._menu_window(run, 0) == (None, "menu-window")


def test_no_menu_window_is_a_problem_and_nothing_is_pressed():
    run = no_tray_run(WHY, menu_open=False)
    assert firstrun._menu_window(run, 0)[0] == "menu window found: False; the log says why: True"
    assert run.vm.taps == []
