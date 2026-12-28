"""The .rpm's automatic updates by dnf: where they're possible, and turning
them on and off (install/dnf_updates.py). Nothing here reaches systemd or a
password prompt."""
import re

import pytest

from places import ROOT
from tuxtalk import config, pkexec_runner
from tuxtalk.install import auto_update, dnf_updates, installation


@pytest.fixture
def rpm(monkeypatch, tmp_path):
    """TuxTalk installed from an .rpm that brings the timer, on a system with
    dnf and systemd; the link that says the timer is on."""
    unit, enabled = tmp_path / "unit.timer", tmp_path / "enabled.timer"
    unit.write_text("[Timer]\n")
    monkeypatch.setattr(installation, "get_install_type", lambda: "rpm")
    monkeypatch.setattr(dnf_updates, "TIMER_UNIT", str(unit))
    monkeypatch.setattr(dnf_updates, "TIMER_ENABLED", str(enabled))
    monkeypatch.setattr(dnf_updates, "DNF", str(unit))
    monkeypatch.setattr(dnf_updates, "OSTREE_BOOTED", str(tmp_path / "ostree-booted"))
    monkeypatch.setattr(dnf_updates, "SYSTEMD_RUNS", str(tmp_path))
    return enabled


def test_the_timer_goes_before_the_settings(rpm):
    config.save_changes(auto_check_updates=True, auto_install_updates=True)
    assert auto_update.possible()
    assert not auto_update.is_on()                  # a backup can't have turned it on
    rpm.symlink_to("/usr/lib/systemd/system/tuxtalk-update.timer")
    config.save_changes(auto_install_updates=False)
    assert auto_update.is_on()                      # another user here did


def test_the_timer_looked_for_is_the_one_the_rpm_brings():
    assert (ROOT / "packaging/dnf-update" / dnf_updates.TIMER).is_file()


def test_it_is_offered_exactly_where_the_service_would_run():
    """With a dnf elsewhere on the PATH, or on an OSTree system, Preferences
    said automatic updates were on while the service skipped every run."""
    unit = (ROOT / "packaging/dnf-update/tuxtalk-update.service").read_text()
    assert set(re.findall(r"^Condition(.*)$", unit, re.M)) == {
        f"PathExists={dnf_updates.DNF}", f"PathExists=!{dnf_updates.OSTREE_BOOTED}"}
    assert re.findall(r"^Exec\w+=(\S+)", unit, re.M) == [dnf_updates.DNF]


@pytest.mark.parametrize("missing", ["the timer", "dnf", "systemd", "the .rpm",
                                     "a system dnf can change"])
def test_it_needs_the_rpm_its_timer_dnf_and_systemd(rpm, monkeypatch, missing):
    """openSUSE's zypper can't read the repository, and an OSTree system
    (Silverblue) isn't dnf's to change."""
    assert dnf_updates.possible()
    if missing == "the timer":
        monkeypatch.setattr(dnf_updates, "TIMER_UNIT", "/nonexistent.timer")
    elif missing == "dnf":
        monkeypatch.setattr(dnf_updates, "DNF", "/nonexistent/dnf")
    elif missing == "systemd":
        monkeypatch.setattr(dnf_updates, "SYSTEMD_RUNS", "/nonexistent")
    elif missing == "a system dnf can change":
        monkeypatch.setattr(dnf_updates, "OSTREE_BOOTED", dnf_updates.TIMER_UNIT)
    else:
        monkeypatch.setattr(installation, "get_install_type", lambda: "deb")
    assert not dnf_updates.possible() and not auto_update.possible()


@pytest.mark.parametrize("on, verb", [(True, "enable"), (False, "disable")])
def test_root_runs_only_the_systems_systemctl_on_the_packages_timer(rpm, monkeypatch, on, verb):
    """By its whole path: pkexec looks a bare name up in the user's PATH, so
    a systemctl in ~/.local/bin got the password and ran as root."""
    ran = []

    def run(argv, timeout):
        ran.append(argv)
        rpm.symlink_to("x") if on else rpm.unlink()
        return pkexec_runner.Outcome(pkexec_runner.DONE)
    if not on:
        rpm.symlink_to("x")
    monkeypatch.setattr(pkexec_runner, "run", run)
    assert dnf_updates.switch(on) == (True, "")
    assert ran == [["/usr/bin/systemctl", verb, "--now", "tuxtalk-update.timer"]]


@pytest.mark.parametrize("status, detail, said", [
    (pkexec_runner.DECLINED, "", ""),
    (pkexec_runner.MISSING, "", "pkexec isn't installed"),
    (pkexec_runner.TIMED_OUT, "", "took too long"),
    (pkexec_runner.FAILED, "Access denied", "Access denied"),
    (pkexec_runner.DONE, "", "unknown reason")])
def test_a_switch_that_didnt_happen_says_why(rpm, monkeypatch, status, detail, said):
    """A cancelled prompt says nothing: the user knows."""
    monkeypatch.setattr(pkexec_runner, "run",
                        lambda argv, timeout: pkexec_runner.Outcome(status, detail=detail))
    ok, why = dnf_updates.switch(True)
    assert not ok and said in why and bool(why) == bool(said)


def test_a_switch_that_outlasted_the_wait_goes_by_what_is_there(rpm, monkeypatch):
    rpm.symlink_to("x")
    monkeypatch.setattr(pkexec_runner, "run",
                        lambda argv, timeout: pkexec_runner.Outcome(pkexec_runner.UNKNOWN))
    assert dnf_updates.switch(True) == (True, "")
