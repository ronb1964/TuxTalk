"""The app picked in Xfce's Default Applications behind its "Web Browser"
entry (xfce_helpers), and the default apps TuxTalk then finds: on Xfce the
default browser was the entry itself, whose windows never exist, so a web
search started a second browser window and gave up on it (#52)."""
import os

import pytest

from tuxtalk import app_finder, xfce_helpers

WEB = "xfce4-web-browser.desktop"


@pytest.fixture
def xdg(tmp_path, monkeypatch):
    """A user's and a system's config and data folders, and an empty PATH."""
    dirs = {name: tmp_path / name for name in ("config", "sysconfig", "data", "sysdata", "bin")}
    for folder in dirs.values():
        folder.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(dirs["config"]))
    monkeypatch.setenv("XDG_CONFIG_DIRS", str(dirs["sysconfig"]))
    monkeypatch.setenv("XDG_DATA_HOME", str(dirs["data"]))
    monkeypatch.setenv("XDG_DATA_DIRS", str(dirs["sysdata"]))
    monkeypatch.setenv("PATH", str(dirs["bin"]))
    return dirs


def write(folder, name, text):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def helper(folder, name, commands, binaries=""):
    write(folder, f"xfce4/helpers/{name}.desktop",
          "[Desktop Entry]\nType=X-XFCE-Helper\nX-XFCE-Category=WebBrowser\n"
          f"X-XFCE-Commands={commands}\nX-XFCE-CommandsWithParameter={commands} %s\n"
          + (f"X-XFCE-Binaries={binaries}\n" if binaries else ""))


def test_a_browser_picked_by_its_command_is_found(xdg):
    """Xfce has no helper for LibreWolf: picking it writes a custom one."""
    write(xdg["config"], "xfce4/helpers.rc", "WebBrowser=custom-WebBrowser\n")
    helper(xdg["data"], "custom-WebBrowser", "/usr/bin/librewolf")
    assert xfce_helpers.chosen_command(WEB) == "/usr/bin/librewolf"


def test_xfces_own_helpers_name_the_first_program_installed(xdg):
    write(xdg["sysconfig"], "xfce4/helpers.rc", "WebBrowser=firefox\nMailReader=thunderbird\n")
    helper(xdg["sysdata"], "firefox", "%B;", "firefox-gtk;firefox;")
    program = xdg["bin"] / "firefox"
    program.write_text("#!/bin/sh\n")
    os.chmod(program, 0o755)
    assert xfce_helpers.chosen_command(WEB) == "firefox"


def test_the_users_pick_comes_before_the_systems(xdg):
    write(xdg["sysconfig"], "xfce4/helpers.rc", "WebBrowser=firefox\n")
    write(xdg["config"], "xfce4/helpers.rc", "# picked in Settings\nWebBrowser=custom-WebBrowser\n")
    helper(xdg["sysdata"], "firefox", "firefox")
    helper(xdg["data"], "custom-WebBrowser", "librewolf")
    assert xfce_helpers.chosen_command(WEB) == "librewolf"


@pytest.mark.parametrize(("rc", "helper_name", "commands", "launcher"), [
    ("WebBrowser=custom-WebBrowser\n", "custom-WebBrowser", "librewolf", "firefox.desktop"),
    ("MailReader=thunderbird\n", "custom-WebBrowser", "librewolf", WEB),       # none picked
    ("WebBrowser=gone\n", "custom-WebBrowser", "librewolf", WEB),             # no such helper
    ("WebBrowser=../custom-WebBrowser\n", "custom-WebBrowser", "librewolf", WEB),
    ("WebBrowser=custom-WebBrowser\n", "custom-WebBrowser", "%B", WEB),       # none installed
])
def test_nothing_is_named_without_a_pick_that_can_be_read(xdg, rc, helper_name, commands,
                                                          launcher):
    write(xdg["config"], "xfce4/helpers.rc", rc)
    helper(xdg["data"], helper_name, commands, "nosuchbrowser")
    assert xfce_helpers.chosen_command(launcher) == ""


class MenuApp:
    def __init__(self, app_id, command):
        self.app_id, self.command = app_id, command

    def get_id(self):
        return self.app_id

    def get_commandline(self):
        return self.command


MENU = [MenuApp(WEB, "xfce-open --launch WebBrowser %u"),
        MenuApp("firefox.desktop", "/usr/lib/firefox/firefox %u"),
        MenuApp("librewolf.desktop", "/usr/bin/librewolf %u")]


def test_the_default_browser_is_the_one_xfces_web_browser_starts(xdg):
    write(xdg["config"], "xfce4/helpers.rc", "WebBrowser=custom-WebBrowser\n")
    helper(xdg["data"], "custom-WebBrowser", "/usr/bin/librewolf")
    assert app_finder._past_xfce_launcher(WEB, MENU) == "librewolf.desktop"
    assert app_finder._past_xfce_launcher("firefox.desktop", MENU) == "firefox.desktop"


def test_xfces_web_browser_stays_the_default_when_its_pick_isnt_in_the_menu(xdg):
    write(xdg["config"], "xfce4/helpers.rc", "WebBrowser=custom-WebBrowser\n")
    helper(xdg["data"], "custom-WebBrowser", "/opt/vivaldi/vivaldi")
    assert app_finder._past_xfce_launcher(WEB, MENU) == WEB
