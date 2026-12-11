"""The VM release runner (tests/vm) tests the desktop it names, and only one
run uses a VM at a time.

Hyprland and Sway are snapshots of one VM, CachyOS, whose own clean
snapshot is Plasma. Any desktop counted as started, so a "hyprland" run
that booted Sway reported Sway's results as Hyprland's, and `prepare
hyprland` saved whatever session ran under Hyprland's name.
"""
import contextlib
import shlex
import time
import types
from pathlib import Path

import pytest
from conftest import import_vm_tool

pytest.importorskip("tomllib", reason="the VM harness needs Python 3.11 or newer")
vmlib = import_vm_tool("vmlib")
run = import_vm_tool("run")


def booted(key, running, monkeypatch):
    """The VM of *key* with ssh answering and *running* as its user's
    processes (pgrep -l's lines), and no waiting."""
    vm = vmlib.VM(vmlib.VMS[key])

    def ssh(command, check=True, timeout=600, input=None):
        listed = "".join(f"{n} {name}\n" for n, name in enumerate(running, 100))
        return types.SimpleNamespace(returncode=0, stdout=listed if "pgrep" in command else "")
    monkeypatch.setattr(vm, "ssh", ssh)
    monkeypatch.setattr(vmlib, "time", types.SimpleNamespace(monotonic=time.monotonic,
                                                             sleep=lambda seconds: None))
    return vm


def test_a_hyprland_run_that_finds_sway_stops(monkeypatch):
    vm = booted("hyprland", ["swaybar"], monkeypatch)
    with pytest.raises(RuntimeError, match="runs swaybar, not Hyprland"):
        vm.wait_for_desktop()


def test_each_desktop_is_found_on_its_own_vm(monkeypatch):
    for key, spec in vmlib.VMS.items():
        booted(key, [spec.shell], monkeypatch).wait_for_desktop()


def test_a_vm_another_run_uses_is_refused(monkeypatch, tmp_path):
    """Two runs reverting CachyOS at once would each test the other's
    desktop: the second is refused before it touches the VM."""
    monkeypatch.setattr(vmlib, "TOOLS", tmp_path)
    with vmlib.domains_held([vmlib.VMS["hyprland"]]):
        with pytest.raises(vmlib.VMBusy, match="CachyOS"), \
                vmlib.domains_held([vmlib.VMS["sway"]]):
            pass
        with vmlib.domains_held([vmlib.VMS["kde"]]):
            pass
    with vmlib.domains_held([vmlib.VMS["sway"]]):
        pass


def test_hyprland_and_sway_in_one_run_hold_their_vm_once(monkeypatch, tmp_path):
    monkeypatch.setattr(vmlib, "TOOLS", tmp_path)
    with vmlib.domains_held([vmlib.VMS["hyprland"], vmlib.VMS["sway"]]):
        pass


def test_an_as_is_hyprland_run_on_sway_left_running_stops(monkeypatch, tmp_path):
    """--as-is reverts nothing, so nothing had asked which desktop runs:
    `test hyprland --as-is` on Sway labelled Sway's results Hyprland's."""
    class SwayLeftRunning(run.VM):
        def ssh(self, command, check=True, timeout=600, input=None):
            return types.SimpleNamespace(returncode=0,
                                         stdout="100 swaybar\n" if "pgrep" in command else "")

        def install_guest_helpers(self):
            raise AssertionError("the run went on with the wrong desktop")
    monkeypatch.setattr(run, "VM", SwayLeftRunning)
    monkeypatch.setattr(run, "RUNS", tmp_path)
    monkeypatch.setattr(run, "domains_held", lambda _specs: contextlib.nullcontext())
    with pytest.raises(RuntimeError, match="runs swaybar, not Hyprland"):
        run.test(["sway", "hyprland"], Path("TuxTalk.AppImage"), True, as_is=True)
    assert list(tmp_path.iterdir()) == [], "a refused run left an empty run folder"


def test_the_appimage_is_made_runnable_whatever_its_file_is_called():
    """The name went into the guest's shell unquoted: a space in it made
    chmod miss the file, and the first-run checks found nothing to start."""
    class Recording(vmlib.VM):
        def ssh(self, command, check=True, timeout=600, input=None):
            self.sent.append(command)

        def put(self, local, remote):
            self.sent.append(("put", remote))
    vm = Recording(vmlib.VMS["kde"])
    vm.sent = []
    vm.install_appimage(Path("/home/ron/AppImages/TuxTalk test build.AppImage"))
    assert ("put", "AppImages/TuxTalk test build.AppImage") in vm.sent
    assert shlex.split(vm.sent[-1]) == ["chmod", "+x", "~/AppImages/TuxTalk test build.AppImage"]


def test_a_run_refused_as_busy_leaves_no_folder(monkeypatch, tmp_path):
    def busy(_specs):
        raise run.VMBusy("another run is using the VM CachyOS")
    monkeypatch.setattr(run, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(run, "domains_held", busy)
    with pytest.raises(run.VMBusy):
        run.test(["sway"], Path("TuxTalk.AppImage"), False)
    assert not (tmp_path / "runs").exists()
