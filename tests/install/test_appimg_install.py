"""An AppImage installed with appimg stays appimg's (issue #76).

appimg keeps the AppImage in ~/.local/share/appimages and writes the menu
entry, marked X-AppImg-Managed=true, which is its only record of the
install. TuxTalk's first run copied itself into ~/AppImages, the next start
rewrote that entry for the copy, and the app dropped out of `appimg list`
with appimg's copy left behind, tracked by nothing.
"""
import pathlib
import types

import pytest

from tuxtalk.install import (appimage_copy, appimg, autostart, desktop_launcher, installation,
                             update_ui)
from tuxtalk import config
from tuxtalk.prefs import system as prefs_system

# Set as APPDIR: this code runs from inside the AppImage APPIMAGE names.
CODE = str(pathlib.Path(installation.__file__).resolve().parent)


def _appimg_entry(binary, extra=""):
    """The menu entry appimg 0.4 writes for an AppImage given no update source."""
    return ("[Desktop Entry]\nType=Application\nName=TuxTalk\n"
            f'Exec="{binary}" %U\nIcon=tuxtalk\nCategories=Utility;\n'
            "X-AppImg-Managed=true\nX-AppImg-Slug=tuxtalk\nX-AppImg-Version=0.28.0\n"
            f"X-AppImg-UpdateSource=manual\n{extra}")


@pytest.fixture
def home(tmp_path, monkeypatch):
    """TuxTalk running from the AppImage appimg installed, with appimg's
    menu entry, and the copy into ~/AppImages a first run before this fix
    made. Returns (appimg's AppImage, its menu entry, the ~/AppImages copy)."""
    data = tmp_path / ".local/share"
    binary = data / "appimages/tuxtalk.AppImage"
    entry = data / "applications/tuxtalk.desktop"
    copy = tmp_path / "AppImages/TuxTalk.AppImage"
    for path in (binary, copy):
        path.parent.mkdir(parents=True)
        path.write_text("")
        path.chmod(0o755)
    entry.parent.mkdir(parents=True)
    entry.write_text(_appimg_entry(binary))
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.setenv("APPIMAGE", str(binary))
    monkeypatch.setenv("APPDIR", CODE)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(config, "DEV_MODE", False)
    monkeypatch.setattr(installation, "APPIMAGE_PATH", str(copy))
    monkeypatch.setattr(desktop_launcher, "DESKTOP_FILE_PATH", str(entry))
    monkeypatch.setattr(desktop_launcher.menu_cache, "refresh_menu_cache", lambda: None)
    monkeypatch.setattr(desktop_launcher.menu_cache, "refresh_icon_caches", lambda base: None)
    monkeypatch.setattr(autostart, "_autostart_desktop_path",
                        lambda: str(tmp_path / ".config/autostart/tuxtalk.desktop"))
    return binary, entry, copy


def test_the_next_start_leaves_appimgs_menu_entry_as_it_is(home):
    """The reporter's repro: install with appimg, run, start again."""
    _binary, entry, _copy = home
    before = entry.read_text()

    assert desktop_launcher.repair_stale_launcher() is False
    assert desktop_launcher.add_launcher_actions() is False
    assert entry.read_text() == before


def test_a_failed_copy_doesnt_point_appimgs_entry_elsewhere(home, tmp_path):
    _binary, entry, _copy = home
    before = entry.read_text()

    ok, _msg = desktop_launcher.create_desktop_launcher(str(tmp_path / "Downloads/x.AppImage"))
    assert ok is False
    assert entry.read_text() == before


def test_first_run_makes_no_copy_and_no_launcher_and_starts_appimgs_copy(home, monkeypatch):
    binary, entry, copy = home
    copy.unlink()
    before = entry.read_text()
    copied = []
    monkeypatch.setattr(appimage_copy, "start", copied.append)
    monkeypatch.setattr(config, "load_config", lambda: types.SimpleNamespace(launch_at_login=True))

    assert appimage_copy.put_in_place() == (False, False)
    assert copied == []
    assert not copy.exists()
    assert entry.read_text() == before
    assert autostart.get_launch_command(prefer_installed_appimage=True) == str(binary)


def test_a_login_entry_left_on_the_old_copy_moves_to_appimgs(home, tmp_path):
    """The reporter's login entry starts the ~/AppImages copy: deleting that
    copy would stop TuxTalk starting at login."""
    binary, _entry, copy = home
    login = tmp_path / ".config/autostart/tuxtalk.desktop"
    login.parent.mkdir(parents=True)
    login.write_text(f"[Desktop Entry]\nType=Application\nName=TuxTalk\nExec={copy}\n")

    assert autostart.repair_stale_appimage_autostart() is True
    assert f"Exec={binary}\n" in login.read_text()


def test_check_for_updates_sends_the_update_through_appimg(home):
    guidance = update_ui.get_update_guidance("appimage", "0.29.0")
    assert guidance["can_auto_update"] is False
    assert guidance["update_method"] == "manual"
    assert "appimg" in guidance["message"]
    # No update source: appimg is given TuxTalk's releases first.
    assert guidance["command"] == ("appimg update-source tuxtalk github:ronb1964/TuxTalk"
                                   " && appimg update tuxtalk")
    assert "appimg" in prefs_system.how_it_updates_text("appimage")


def test_an_install_appimg_can_update_gets_the_update_command_alone(home):
    binary, entry, _copy = home
    entry.write_text(_appimg_entry(binary, "X-AppImg-UpdateInfo=gh-releases-zsync|a|b|latest|c\n"))
    assert update_ui.get_update_guidance("appimage", "0.29.0")["command"] == (
        "appimg update tuxtalk")


@pytest.mark.parametrize("slug, used", [
    ("tux-talk_2.0", "tux-talk_2.0"),
    ("tuxtalk; rm -rf ~", "tuxtalk"),
    ("tux talk", "tuxtalk"),
    ("--all", "tuxtalk"),
])
def test_the_update_command_carries_only_a_slug_of_appimgs_shape(home, slug, used):
    """It's pasted into a terminal: a hand-edited slug can't add a command."""
    binary, entry, _copy = home
    entry.write_text(_appimg_entry(binary, "X-AppImg-UpdateInfo=gh-releases-zsync|a|b|latest|c\n")
                     .replace("X-AppImg-Slug=tuxtalk", f"X-AppImg-Slug={slug}"))
    assert update_ui.get_update_guidance("appimage", "0.29.0")["command"] == (
        f"appimg update {used}")


def test_another_appimage_beside_an_appimg_install_isnt_taken_for_it(home, tmp_path,
                                                                    monkeypatch):
    """A download run while appimg keeps another copy: TuxTalk's own update
    and launch at login, but appimg's entry is still never rewritten."""
    _binary, entry, copy = home
    download = tmp_path / "Downloads/TuxTalk-v0.29.0-x86_64.AppImage"
    download.parent.mkdir()
    download.write_text("")
    download.chmod(0o755)
    monkeypatch.setenv("APPIMAGE", str(download))
    before = entry.read_text()

    assert appimg.running_entry() is None
    assert appimg.installed_appimage_path() == str(copy)
    assert update_ui.get_update_guidance("appimage", "0.29.0")["can_auto_update"] is True
    assert desktop_launcher.repair_stale_launcher() is False
    assert entry.read_text() == before


def test_tuxtalks_own_launcher_is_still_repaired(home):
    """Without appimg's keys the entry is TuxTalk's, and an old download in
    it is still pointed at the installed copy, as before."""
    binary, entry, copy = home
    entry.write_text(f"[Desktop Entry]\nName=TuxTalk\nExec={binary.parent}/TuxTalk-old.AppImage\n")

    assert desktop_launcher.repair_stale_launcher() is True
    assert f"Exec={copy}\n" in entry.read_text()


@pytest.mark.parametrize("marker", ["# X-AppImg-Managed=true\n",
                                    "[Desktop Action new]\nX-AppImg-Managed=true\n"])
def test_an_entry_only_mentioning_appimgs_mark_isnt_appimgs(home, marker):
    """A comment or an action group that says X-AppImg-Managed doesn't make
    the menu entry appimg's, so updates aren't sent to appimg for it."""
    binary, entry, _copy = home
    entry.write_text(_appimg_entry(binary).replace("X-AppImg-Managed=true\n", "") + marker)
    assert appimg.running_entry() is None


def test_appimgs_entry_is_found_under_a_data_folder_with_brackets(home, tmp_path, monkeypatch):
    binary, entry, _copy = home
    data = tmp_path / "data [1]"
    (data / "applications").mkdir(parents=True)
    (data / "applications/tuxtalk.desktop").write_text(entry.read_text())
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    assert appimg.running_entry() is not None
