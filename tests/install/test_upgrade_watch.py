"""apt, dnf or pacman upgrading TuxTalk under the running copy: the tray
notices and offers a restart once, unless Check for Updates asks itself."""

import types

import pytest

from stand_ins import progress_in_place
from tuxtalk.install import installation, update_ui, upgrade_watch
from tuxtalk.tray import tray


def _installed(path, version):
    path.write_text(f'"""TuxTalk"""\n\n__version__ = "{version}"\n')


def test_an_upgrade_is_offered_once_after_two_looks_read_it(tmp_path):
    """The first look can come while the package manager still writes the
    rest of the files, and a file taken away meanwhile reads as nothing."""
    init = tmp_path / "__init__.py"
    watch = upgrade_watch.UpgradeWatch(str(init), running="0.30.0")
    assert watch.newly_installed() is None                  # gone mid-upgrade
    _installed(init, "0.30.0")
    assert watch.newly_installed() is None                  # the running one
    _installed(init, "0.31.0")
    assert watch.newly_installed() is None                  # read once
    assert watch.newly_installed() == "0.31.0"
    assert watch.newly_installed() is None                  # offered already
    _installed(init, "0.32.0")
    looks = [watch.newly_installed(), watch.newly_installed()]
    assert looks == [None, "0.32.0"]


def test_a_version_check_for_updates_installs_is_left_to_its_own_prompt(tmp_path):
    """It asks Restart Now or Later itself; a second ask after Later, from
    the tray, would be the same question again. One whose install didn't
    go in is offered if a package manager puts it in after all."""
    init = tmp_path / "__init__.py"
    _installed(init, "0.31.0")
    upgrade_watch.updater_installs("0.31.0")
    watch = upgrade_watch.UpgradeWatch(str(init), running="0.30.0")
    assert [watch.newly_installed(), watch.newly_installed()] == [None, None]
    upgrade_watch.updater_installs(None)
    upgrade_watch.updater_installs(None)                    # nothing left to take away
    watch = upgrade_watch.UpgradeWatch(str(init), running="0.30.0")
    assert [watch.newly_installed(), watch.newly_installed()] == [None, "0.31.0"]


def _package_update(monkeypatch, installed):
    """run_package_update with a download and an install that went in or
    not: the version Check for Updates noted for the watch afterwards."""
    monkeypatch.setattr(update_ui.update_install, "get_package_asset",
                        lambda release, kind: ("https://x/tuxtalk.deb", "tuxtalk.deb"))
    monkeypatch.setattr(update_ui.update_install, "download_update",
                        lambda *a, **k: update_ui.update_install.Downloaded("/tmp/x.deb",
                                                                            "a" * 64, 7))
    monkeypatch.setattr(update_ui.update_install, "install_package_update",
                        lambda path, kind, exited: (installed, ""))
    monkeypatch.setattr(update_ui, "installed_restart_prompt", lambda restart=None: None)
    monkeypatch.setattr(update_ui, "_error", lambda message: None)
    progress_in_place(monkeypatch)
    update_ui.run_package_update({"tag_name": "v0.31.0"}, "deb")
    return upgrade_watch._updater_version()


@pytest.mark.parametrize("installed, noted", [(True, "0.31.0"), (False, None)])
def test_check_for_updates_notes_the_version_it_installs(monkeypatch, installed, noted):
    assert _package_update(monkeypatch, installed) == noted


def _tray(**fields):
    return types.SimpleNamespace(_quitting=False, restart_app=lambda: None, **fields)


@pytest.mark.parametrize("kind, watched", [("deb", True), ("rpm", True), ("system", True),
                                           ("dev", False), ("appimage", False),
                                           ("aur", False), ("flatpak", False)])
def test_only_a_package_managers_install_is_watched(monkeypatch, kind, watched):
    """An AppImage and the Flatpak keep running the files they started
    from, and a checkout's files change as its developer works."""
    timers = []
    monkeypatch.setattr(installation, "get_install_type", lambda: kind)
    monkeypatch.setattr(tray.GLib, "timeout_add_seconds",
                        lambda seconds, look: timers.append(seconds))
    stub = _tray(_offer_restart_after_upgrade=None)
    tray.DictationTray._watch_for_upgrades(stub)
    assert timers == ([upgrade_watch.CHECK_S] if watched else [])


def test_the_tray_offers_the_restart_that_restarts_it(monkeypatch):
    asked = []
    monkeypatch.setattr(update_ui, "installed_restart_prompt", asked.append)
    stub = _tray(_upgrade_watch=types.SimpleNamespace(newly_installed=lambda: "0.31.0"))
    assert tray.DictationTray._offer_restart_after_upgrade(stub) is True
    assert asked == [stub.restart_app]
    stub._quitting = True
    assert tray.DictationTray._offer_restart_after_upgrade(stub) is False
    assert len(asked) == 1
