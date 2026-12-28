"""Preferences → System → New versions: installed automatically where this
install can, told about, or not looked for."""
import pytest
from gi.repository import Gtk

from tuxtalk.install import auto_update, installation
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
    monkeypatch.setattr(installation, "get_install_type", lambda: install_type)
    said = system.how_it_updates_text(install_type)
    assert "with your password" in said and "can't install automatically here" in said


def test_a_screen_reader_names_the_dropdown(choice):
    label, = choice(True)[1].list_mnemonic_labels()
    assert isinstance(label, Gtk.Label) and label.get_text() == "New versions"
