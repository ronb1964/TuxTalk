"""Which installs can have automatic updates, and what is remembered of
them (install/auto_update.py)."""
import pytest

from tuxtalk import __version__, config
from tuxtalk.install import auto_update, dnf_updates, installation


@pytest.fixture
def appimage(monkeypatch):
    """TuxTalk run from an AppImage of the user's own."""
    monkeypatch.setattr(installation, "get_install_type", lambda: "appimage")
    monkeypatch.setattr(auto_update.appimg, "running_entry", lambda: None)


@pytest.mark.parametrize("install_type", [
    "deb", "rpm", "package", "aur", "system", "flatpak", "source", "dev"])
def test_other_installs_have_none_whatever_the_settings_say(monkeypatch, install_type):
    """A backup from an AppImage, loaded where TuxTalk is a .deb: it asks as
    it always did, rather than wait for an update that never comes. The .rpm
    is one from before it brought dnf's timer."""
    monkeypatch.setattr(installation, "get_install_type", lambda: install_type)
    monkeypatch.setattr(dnf_updates, "TIMER_UNIT", "/nonexistent.timer")
    config.save_changes(auto_check_updates=True, auto_install_updates=True)
    assert not auto_update.possible() and not auto_update.is_on()


@pytest.mark.parametrize("auto_check, auto_install, on", [
    (True, True, True), (True, False, False), (False, True, False)])
def test_the_appimages_follow_the_settings(appimage, auto_check, auto_install, on):
    config.save_changes(auto_check_updates=auto_check, auto_install_updates=auto_install)
    assert auto_update.is_on() is on


def test_an_appimage_appimg_installed_is_left_to_appimg(appimage, monkeypatch):
    monkeypatch.setattr(auto_update.appimg, "running_entry", lambda: {"Exec": "x"})
    assert not auto_update.possible()


def test_nothing_is_automatic_until_its_chosen():
    """Settings from before it existed keep their meaning: told about updates."""
    saved = config.Settings()
    assert saved.auto_check_updates and not saved.auto_install_updates


def test_an_update_that_went_in_is_noticed_once():
    auto_update.note_tried("99.0.0")
    assert not auto_update.just_went_in()           # not here yet
    auto_update.note_tried(__version__)
    assert auto_update.just_went_in()
    assert not auto_update.just_went_in()
    # Kept: an older copy started again mustn't fetch the version once more.
    assert config.load_config().auto_update_tried == __version__


def test_one_installed_by_hand_after_all_didnt_go_in_by_itself():
    """It failed by itself, the window asked, and Download & Install put it in."""
    auto_update.note_tried(__version__)
    auto_update.note_told()
    assert not auto_update.just_went_in()


def test_a_note_that_cant_be_saved_says_so(monkeypatch):
    def full(**changes):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(auto_update, "save_changes", full)
    assert auto_update.note_tried("99.0.0") is False
