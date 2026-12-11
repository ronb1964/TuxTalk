"""The VM release runner (tests/vm) tests the desktop it names, and only one
run uses a VM at a time.

Hyprland and Sway are snapshots of one VM, CachyOS, whose own clean
snapshot is Plasma. Any desktop counted as started, so a "hyprland" run
that booted Sway reported Sway's results as Hyprland's, and `prepare
hyprland` saved whatever session ran under Hyprland's name.
"""
import time
import types

import pytest
from conftest import import_vm_tool

pytest.importorskip("tomllib", reason="the VM harness needs Python 3.11 or newer")
vmlib = import_vm_tool("vmlib")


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
