"""Tests for install-type detection (installation) and the update path it picks.

The updater must know HOW TuxTalk was installed so it never tries to download
and run an AppImage on a .deb/.rpm/AUR/Flatpak install (that fails, e.g. missing
libfuse.so.2 on Fedora). get_install_type() is fully injectable so these tests
never touch the real environment.
"""
import subprocess
import sys

import pytest

from tuxtalk.install import installation
from tuxtalk.install.installation import get_install_type
from tuxtalk.install.update_install import get_package_asset, package_install_argv
from tuxtalk.prefs.system import how_it_updates_text
from tuxtalk.install.update_ui import get_update_guidance


def test_flatpak_detected_from_env():
    assert get_install_type(flatpak_env="io.github.ronb1964.TalkType",
                            appimage_env="", module_path="/app/lib/x.py") == "flatpak"


def test_aur_is_appimage_under_opt():
    # AUR ships the AppImage to /opt/talktype/TalkType.AppImage (pacman-managed)
    assert get_install_type(appimage_env="/opt/talktype/TalkType.AppImage",
                            module_path="/tmp/.mount_abc/usr/src/tuxtalk/u.py") == "aur"


def test_self_managed_appimage_under_home():
    assert get_install_type(appimage_env="/home/ron/AppImages/TalkType.AppImage",
                            module_path="/tmp/.mount_abc/usr/src/tuxtalk/u.py") == "appimage"


def test_an_appimage_variable_inherited_from_another_app_is_ignored():
    """A .deb install started from a terminal or editor that is itself an
    AppImage inherits that app's APPIMAGE. Taking it for TuxTalk's own made
    Uninstall delete the other app's file (review of 0.17)."""
    assert get_install_type(appimage_env="/home/ron/Apps/VSCodium.AppImage",
                            appdir_env="/tmp/.mount_VSCodiXYZ", flatpak_env="",
                            module_path="/opt/talktype/usr/src/tuxtalk/install/installation.py",
                            pkg_query=lambda: "deb") == "deb"


def test_an_extracted_appimage_counts_by_its_appdir():
    """--appimage-extract-and-run: no /.mount_ path, but the code is in APPDIR."""
    assert get_install_type(appimage_env="/home/ron/AppImages/TuxTalk.AppImage",
                            appdir_env="/tmp/appimage_extracted_abc", flatpak_env="",
                            module_path="/tmp/appimage_extracted_abc/usr/src/tuxtalk/u.py"
                            ) == "appimage"


def test_rpm_package_from_opt_tree():
    # .deb/.rpm ship the EXTRACTED tree; APPIMAGE is unset, source lives in /opt/talktype
    assert get_install_type(appimage_env="", flatpak_env="",
                            module_path="/opt/talktype/usr/src/tuxtalk/install/installation.py",
                            pkg_query=lambda: "rpm") == "rpm"


def test_deb_package_from_opt_tree():
    assert get_install_type(appimage_env="", flatpak_env="",
                            module_path="/opt/talktype/usr/src/tuxtalk/install/installation.py",
                            pkg_query=lambda: "deb") == "deb"


def test_generic_package_when_manager_unknown():
    assert get_install_type(appimage_env="", flatpak_env="",
                            module_path="/opt/talktype/usr/src/tuxtalk/install/installation.py",
                            pkg_query=lambda: None) == "package"


def test_dev_checkout():
    assert get_install_type(
        appimage_env="", flatpak_env="",
        module_path="/home/ron/Projects/TalkType/src/tuxtalk/install/installation.py",
        pkg_query=lambda: None) == "dev"


def test_guidance_appimage_swaps_in_place():
    g = get_update_guidance("appimage", "0.8.0")
    assert g["update_method"] == "appimage_swap"
    assert g["can_auto_update"] is True


def test_guidance_rpm_uses_pkexec_package():
    g = get_update_guidance("rpm", "0.8.0")
    assert g["update_method"] == "pkexec_package"
    assert g["can_auto_update"] is True
    assert "0.8.0" in g["message"]


def test_guidance_deb_uses_pkexec_package():
    g = get_update_guidance("deb", "0.8.0")
    assert g["update_method"] == "pkexec_package"
    assert g["can_auto_update"] is True


def test_guidance_aur_is_manual_with_helper_command():
    g = get_update_guidance("aur", "0.8.0")
    assert g["update_method"] == "manual"
    assert g["can_auto_update"] is False
    assert "tuxtalk-appimage" in g["command"]


def test_guidance_flatpak_is_manual_with_flatpak_command():
    g = get_update_guidance("flatpak", "0.8.0")
    assert g["update_method"] == "manual"
    assert "flatpak update" in g["command"]


def test_package_asset_picks_rpm():
    rel = {"rpm_url": "http://x/talktype-0.8.0-1.x86_64.rpm", "rpm_name": "talktype.rpm",
           "deb_url": "http://x/t.deb"}
    url, name = get_package_asset(rel, "rpm")
    assert url.endswith(".rpm") and name == "talktype.rpm"


def test_package_asset_picks_deb():
    rel = {"rpm_url": "http://x/t.rpm", "deb_url": "http://x/talktype_0.8.0_amd64.deb"}
    url, _ = get_package_asset(rel, "deb")
    assert url.endswith(".deb")


def test_install_argv_rpm_prefers_dnf():
    argv = package_install_argv("rpm", which=lambda c: "/usr/bin/" + c)
    assert argv == ["dnf", "install", "-y"]


def test_install_argv_rpm_falls_back_to_zypper():
    which = lambda c: "/usr/bin/zypper" if c == "zypper" else None
    argv = package_install_argv("rpm", which=which)
    assert argv == ["env", "ZYPP_LOCK_TIMEOUT=120", "zypper", "--non-interactive", "install",
                    "--allow-unsigned-rpm"]


def test_install_argv_deb_prefers_apt():
    argv = package_install_argv("deb", which=lambda c: "/usr/bin/" + c)
    assert argv == ["apt", "-o", "DPkg::Lock::Timeout=120", "install", "-y"]


def test_install_argv_deb_falls_back_to_dpkg():
    which = lambda c: "/usr/bin/dpkg" if c == "dpkg" else None
    argv = package_install_argv("deb", which=which)
    assert argv == ["dpkg", "-i"]


def test_install_argv_unsupported_returns_none():
    assert package_install_argv("aur", which=lambda c: None) is None
    assert package_install_argv("rpm", which=lambda c: None) is None


def test_apt_and_zypper_wait_for_the_desktops_own_updater():
    """Right after login PackageKit held zypper's lock in the openSUSE VM, and
    the update failed at once ("System management is locked"); dnf waits by
    itself."""
    everything = lambda command: "/usr/bin/" + command
    assert "DPkg::Lock::Timeout=120" in package_install_argv("deb", which=everything)
    only_zypper = lambda command: "/usr/bin/zypper" if command == "zypper" else None
    assert "ZYPP_LOCK_TIMEOUT=120" in package_install_argv("rpm", which=only_zypper)


def _type(path, **kw):
    return get_install_type(appimage_env="", flatpak_env="", appdir_env="", module_path=path, **kw)


def test_a_venv_in_the_home_folder_is_a_source_install():
    assert _type("/home/ann/.local/share/TuxTalk/venv/lib/python3.14/site-packages/"
                 "tuxtalk/install/installation.py") == "source"


def test_debians_sudo_pip_into_usr_local_is_a_source_install_too():
    """Debian's Python sends pip to /usr/local/lib/python3.X/dist-packages
    (a venv never has dist-packages)."""
    path = "/usr/local/lib/python3.11/dist-packages/tuxtalk/install/installation.py"
    assert _type(path) == "source"


def test_tuxtalk_in_the_systems_site_packages_is_a_system_install():
    assert _type("/usr/lib/python3.14/site-packages/tuxtalk/install/installation.py") == "system"
    assert _type("/usr/lib/python3/dist-packages/tuxtalk/install/installation.py") == "system"


def test_pip_into_usr_local_is_not_taken_for_a_package():
    path = "/usr/local/lib/python3.14/site-packages/tuxtalk/install/installation.py"
    assert _type(path) == "source"


def test_a_venv_under_opt_is_a_source_install_not_a_package():
    """Taken for the .deb, Check for Updates offered to install the package
    beside it as root, and Uninstall ran apt and left the venv."""
    assert _type("/opt/envs/tt/lib/python3.14/site-packages/tuxtalk/install/installation.py",
                 pkg_query=lambda: "deb") == "source"


def test_a_git_checkout_is_still_the_development_version():
    assert _type("/home/ron/Projects/TuxTalk/src/tuxtalk/install/installation.py") == "dev"


def test_an_appimage_and_a_flatpak_still_win_over_their_site_packages():
    assert get_install_type(
        appimage_env="/home/a/AppImages/TuxTalk.AppImage", appdir_env="", flatpak_env="",
        module_path="/tmp/.mount_x/usr/lib/python3.10/site-packages/tuxtalk/i.py") == "appimage"
    assert get_install_type(
        flatpak_env="io.github.ronb1964.TuxTalk", appimage_env="",
        module_path="/app/lib/python3.12/site-packages/tuxtalk/i.py") == "flatpak"


def test_pacman_names_the_package_that_owns_a_system_install():
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout="tuxtalk\n", stderr="")
    path = "/usr/lib/python3.14/site-packages/tuxtalk/install/installation.py"
    assert installation._owning_package(
        path, run=run, which=lambda n: "/usr/bin/pacman") == "tuxtalk"
    assert calls[0][:2] == ["pacman", "-Qqo"] and calls[0][-1] == path


def test_without_pacman_or_its_ownership_there_is_no_known_owner():
    path = "/usr/lib/python3.14/site-packages/tuxtalk/install/installation.py"
    assert installation._owning_package(path, which=lambda n: None) is None

    def not_owned(argv, **kw):
        return subprocess.CompletedProcess(argv, 1, stdout="", stderr="")
    assert installation._owning_package(
        path, run=not_owned, which=lambda n: "/usr/bin/pacman") is None


def test_a_source_install_is_shown_the_install_command_and_told_to_quit_first(monkeypatch):
    monkeypatch.setattr(sys, "prefix", "/home/ann/.local/share/TuxTalk/venv")
    g = get_update_guidance("source", "0.21.0")
    assert (g["update_method"], g["can_auto_update"]) == ("manual", False)
    assert g["command"] == (
        "/home/ann/.local/share/TuxTalk/venv/bin/python -m pip install -c "
        "https://raw.githubusercontent.com/ronb1964/TuxTalk/v0.21.0/packaging/"
        "source-install-constraints.txt "
        "https://github.com/ronb1964/TuxTalk/archive/refs/tags/v0.21.0.tar.gz")
    assert "Quit TuxTalk, run this in a terminal, then open TuxTalk again" in g["message"]


def test_a_pip_install_outside_a_venv_is_told_to_update_it_as_it_was_installed(monkeypatch):
    """No command: /usr/bin/pip doesn't exist, and pip into the system's own
    Python is refused on most distros."""
    monkeypatch.setattr(sys, "prefix", "/usr")
    monkeypatch.setattr(sys, "base_prefix", "/usr")
    g = get_update_guidance("source", "0.21.0")
    assert g["command"] is None
    assert g["message"] == ("TuxTalk 0.21.0 is available. Quit TuxTalk, update it the way "
                            "you installed it, then open TuxTalk again.")
    assert how_it_updates_text("source") == (
        "Installed from source: update it the way you installed it.")


def test_a_system_install_from_the_aur_is_told_its_aur_helper_command_and_to_quit_first():
    """The AUR helper replaces TuxTalk's files under the running tray and
    service, which load some of them only when first used."""
    g = get_update_guidance("system", "0.21.0", owner=lambda: "tuxtalk")
    assert g["command"] == "yay -S tuxtalk   # or: paru -S tuxtalk"
    assert g["message"] == ("TuxTalk 0.21.0 is available. Quit TuxTalk, update its tuxtalk "
                            "package, then open TuxTalk again. Installed from the AUR, "
                            "run this in a terminal:")


def test_a_system_install_with_no_known_owner_is_sent_to_its_package_manager():
    """Told to quit first, as the AUR one is: the update replaces the files
    a running TuxTalk still imports from."""
    g = get_update_guidance("system", "0.21.0", owner=lambda: None)
    assert g["command"] is None and g["message"] == (
        "TuxTalk 0.21.0 is available. Quit TuxTalk, update it with the package manager "
        "you installed it with, then open TuxTalk again.")


def test_a_package_install_of_unknown_kind_is_sent_to_its_package_manager_or_github():
    g = get_update_guidance("package", "0.21.0")
    assert g["command"] is None and g["message"] == (
        "TuxTalk 0.21.0 is available. Please update using your system's package manager, "
        "or download it from the release page.")


@pytest.mark.parametrize("install_type", ["rpm", "deb", "package"])
def test_preferences_promises_an_installed_package_only_where_check_for_updates_installs_it(
        install_type):
    """A package tree whose package manager isn't known gets manual
    guidance from Check for Updates: Preferences promised it installed the
    update with your password."""
    installs_it = get_update_guidance(install_type, "0.21.0")["can_auto_update"]
    assert installs_it is (install_type != "package")
    assert ("with your password" in how_it_updates_text(install_type)) is installs_it


def test_preferences_says_in_one_line_how_each_new_type_updates():
    assert how_it_updates_text("source") == ("Installed from source: Check for Updates shows "
                                             "the command that installs the new version.")
    assert how_it_updates_text("system", owner=lambda: "tuxtalk") == (
        "Installed from the AUR: update with your AUR helper (yay -S tuxtalk).")
    assert how_it_updates_text("system", owner=lambda: None) == (
        "Installed by your system's package manager: update TuxTalk with it.")
    assert how_it_updates_text("dev") == "Development version: update with git pull."
