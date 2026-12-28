"""Preferences → System → New versions: installed automatically where this
install can, told about, or not looked for."""
from types import SimpleNamespace

import pytest
from gi.repository import GLib, Gtk

from tuxtalk import config
from tuxtalk.install import auto_update, dnf_updates, installation
from tuxtalk.prefs import system


@pytest.fixture
def choice(prefs_window, monkeypatch):
    """choice(possible, **settings): Preferences where updates can install
    by themselves or can't: (the window, its dropdown)."""
    def build(possible, **settings):
        monkeypatch.setattr(auto_update, "possible", lambda: possible)
        window = prefs_window(**settings)
        return window, window.system_tab.updates_combo
    return build


def _entries(combo):
    return [row[0] for row in combo.get_model()]


@pytest.mark.parametrize("settings, shown", [
    ({}, "tell"), ({"auto_check_updates": False}, "off"),
    ({"auto_install_updates": True}, "install"),
    ({"auto_check_updates": False, "auto_install_updates": True}, "off")])
def test_saved_settings_keep_their_meaning(choice, settings, shown):
    """The old tickbox, on by default, meant "tell me"."""
    assert choice(True, **settings)[1].get_active_id() == shown


@pytest.mark.parametrize("picked, checks, installs", [
    ("install", True, True), ("tell", True, False), ("off", False, False)])
def test_a_choice_is_two_settings(choice, picked, checks, installs):
    window, combo = choice(True, auto_check_updates=picked == "off")
    combo.set_active_id(picked)
    assert (window.config["auto_check_updates"], window.config["auto_install_updates"]) == (
        checks, installs)


def test_where_updates_cant_install_themselves_its_not_offered(choice):
    """And a backup from an AppImage doesn't make it look on."""
    _window, combo = choice(False, auto_install_updates=True)
    assert _entries(combo) == ["Tell me about updates", "Don't check for updates"]
    assert combo.get_active_id() == "tell"


@pytest.mark.parametrize("install_type", ["deb", "rpm"])
def test_a_package_says_why_it_cant(monkeypatch, install_type):
    """An .rpm without dnf too, as on openSUSE."""
    monkeypatch.setattr(installation, "get_install_type", lambda: install_type)
    monkeypatch.setattr(dnf_updates.shutil, "which", lambda name: None)
    said = system.how_it_updates_text(install_type)
    assert "with your password" in said and "can't install automatically here" in said


@pytest.fixture
def dnf(choice, monkeypatch, tmp_path):
    """Preferences on an .rpm dnf can update: .window, .combo, what the timer
    was .asked for, and .answer, whether it was switched or why not."""
    timer = tmp_path / "timer"
    state = SimpleNamespace(answer=(True, ""), asked=[])

    def switch(on):
        state.asked.append(on)
        if state.answer[0]:
            timer.touch() if on else timer.unlink()
        return state.answer
    monkeypatch.setattr(dnf_updates, "possible", lambda: True)
    monkeypatch.setattr(dnf_updates, "TIMER_ENABLED", str(timer))
    monkeypatch.setattr(dnf_updates, "switch", switch)
    state.window, state.combo = choice(True)

    def pick(entry):
        """Pick *entry*, and wait until the root step has answered."""
        state.combo.set_active_id(entry)
        context, deadline = GLib.MainContext.default(), GLib.get_monotonic_time() + 5_000_000
        while state.window._busy and GLib.get_monotonic_time() < deadline:
            context.iteration(False)
    state.pick = pick
    return state


def _saved():
    saved = config.load_config()
    return saved.auto_check_updates, saved.auto_install_updates


def test_dnfs_timer_is_switched_and_saved_when_chosen_and_when_left(dnf):
    """At once, not on Apply: Cancel left the timer on and the settings off."""
    dnf.pick("install")
    assert dnf.asked == [True] and dnf.combo.get_active_id() == "install"
    assert _saved() == (True, True) and not dnf.window.has_unapplied_changes()
    dnf.pick("off")
    assert dnf.asked == [True, False] and _saved() == (False, False)
    dnf.pick("tell")                        # neither is automatic: no password
    assert dnf.asked == [True, False]


@pytest.mark.parametrize("why", ["", "Access denied"])
def test_a_timer_that_wasnt_switched_leaves_the_choice_as_it_was(dnf, message_boxes, why):
    dnf.answer = (False, why)
    dnf.pick("install")
    assert dnf.combo.get_active_id() == "tell" and _saved() == (True, False)
    assert [box.text for box in message_boxes.shown] == ([why] if why else [])


def test_the_rpm_says_its_updates_need_no_password(dnf):
    said = system.how_it_updates_text("rpm")
    assert "the updates don't" in said and "can't install automatically" not in said


def test_a_screen_reader_names_the_dropdown(choice):
    label, = choice(True)[1].list_mnemonic_labels()
    assert isinstance(label, Gtk.Label) and label.get_text() == "New versions"
