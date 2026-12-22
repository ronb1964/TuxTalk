"""The app picked in Xfce's Default Applications behind its "Web Browser"
entry (xfce_helpers), and the default apps TuxTalk then finds: on Xfce the
default browser was the entry itself, whose windows never exist, so a web
search started a second browser window and gave up on it (#52)."""
import os

import pytest

from tuxtalk.apps import app_finder, launch_match, xfce_helpers

WEB = "xfce4-web-browser.desktop"


@pytest.fixture
def xdg(tmp_path, monkeypatch):
    """A user's and a system's config and data folders, an empty PATH that
    stands for /usr/bin, and Firefox's Flatpak, whose own command is firefox."""
    dirs = {name: tmp_path / name
            for name in ("config", "sysconfig", "data", "sysdata", "bin", "flatpak")}
    for folder in dirs.values():
        folder.mkdir()
    for deployment in ("current", f"{os.uname().machine}/stable"):
        write(dirs["flatpak"], f"app/org.mozilla.firefox/{deployment}/active/metadata",
              "[Application]\nname=org.mozilla.firefox\ncommand=firefox\n")
    monkeypatch.setattr(launch_match, "_SYSTEM_FLATPAK", str(dirs["flatpak"]))
    monkeypatch.setattr(launch_match, "_SYSTEM_BIN_DIRS", frozenset({str(dirs["bin"])}))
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


def helper(folder, name, commands, binaries="", category="WebBrowser"):
    write(folder, f"xfce4/helpers/{name}.desktop",
          f"[Desktop Entry]\nType=X-XFCE-Helper\nX-XFCE-Category={category}\n"
          f"X-XFCE-Commands={commands}\nX-XFCE-CommandsWithParameter={commands} %s\n"
          + (f"X-XFCE-Binaries={binaries}\n" if binaries else ""))


def installed(xdg, name):
    """A compiled program *name* in the fixture's PATH; its full path."""
    return program(xdg["bin"] / name)


def installed_at(path):
    """A compiled program at *path*; its path."""
    return program(path)


def test_a_browser_picked_by_its_command_is_found(xdg):
    """Xfce has no helper for LibreWolf: picking it writes a custom one."""
    write(xdg["config"], "xfce4/helpers.rc", "WebBrowser=custom-WebBrowser\n")
    helper(xdg["data"], "custom-WebBrowser", "/usr/bin/librewolf")
    assert xfce_helpers.chosen_command(WEB) == "/usr/bin/librewolf"


def test_xfces_own_helpers_name_the_first_program_installed(xdg):
    write(xdg["sysconfig"], "xfce4/helpers.rc", "WebBrowser=firefox\nMailReader=thunderbird\n")
    helper(xdg["sysdata"], "firefox", "%B;", "firefox-gtk;firefox;")
    program = installed(xdg, "firefox")
    assert xfce_helpers.chosen_command(WEB) == program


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
    ("WebBrowser=custom-WebBrowser\n", "custom-WebBrowser", "%B", WEB),       # none installed
])
def test_nothing_is_named_without_a_pick_that_can_be_read(xdg, rc, helper_name, commands,
                                                          launcher):
    write(xdg["config"], "xfce4/helpers.rc", rc)
    helper(xdg["data"], helper_name, commands, "nosuchbrowser")
    assert xfce_helpers.chosen_command(launcher) == ""


def test_a_pick_the_user_emptied_isnt_the_systems(xdg):
    write(xdg["sysconfig"], "xfce4/helpers.rc", "WebBrowser=custom-WebBrowser\n")
    write(xdg["config"], "xfce4/helpers.rc", "WebBrowser=\n")
    helper(xdg["data"], "custom-WebBrowser", "librewolf")
    assert xfce_helpers.chosen_command(WEB) == ""


def test_a_helper_for_another_category_is_no_pick(xdg):
    write(xdg["config"], "xfce4/helpers.rc", "WebBrowser=thunar\n")
    helper(xdg["data"], "thunar", "thunar", category="FileManager")
    assert xfce_helpers.chosen_command(WEB) == ""


def test_an_empty_folder_in_the_xdg_list_isnt_the_current_one(xdg, tmp_path, monkeypatch):
    """XDG_DATA_DIRS="/usr/share:" left a helper of the service's own
    folder to be read."""
    monkeypatch.chdir(tmp_path)
    write(tmp_path, "xfce4/helpers/stray.desktop",
          "[Desktop Entry]\nX-XFCE-Category=WebBrowser\nX-XFCE-Commands=stray\n")
    write(xdg["config"], "xfce4/helpers.rc", "WebBrowser=stray\n")
    monkeypatch.setenv("XDG_DATA_DIRS", f"{xdg['sysdata']}:")
    monkeypatch.setattr(xfce_helpers, "_XFCE_DATA_DIR", str(xdg["sysdata"]))
    assert xfce_helpers.chosen_command(WEB) == ""


def test_a_custom_command_xfce_wrote_as_env_is_read_as_xfce_does(xdg):
    """With %s in a custom command Xfce writes only "env" as the command."""
    write(xdg["config"], "xfce4/helpers.rc", "WebBrowser=custom-WebBrowser\n")
    write(xdg["data"], "xfce4/helpers/custom-WebBrowser.desktop",
          "[Desktop Entry]\nX-XFCE-Category=WebBrowser\nX-XFCE-Commands=env\n"
          'X-XFCE-CommandsWithParameter=env MOZ_X11=1 librewolf "%s"\n')
    assert xfce_helpers.chosen_command(WEB) == "env MOZ_X11=1 librewolf"


class MenuApp:
    def __init__(self, app_id, command):
        self.app_id, self.command = app_id, command

    def get_id(self):
        return self.app_id

    def get_commandline(self):
        return self.command


LAUNCHER = MenuApp(WEB, "xfce-open --launch WebBrowser %u")
# A distribution's Firefox at a path no test machine has: the real
# /usr/lib/firefox/firefox (GitHub's Ubuntu runners have it) is one file,
# which tells it from the firefox the test installs.
FIREFOX = MenuApp("firefox.desktop", "/usr/lib/firefox-for-tests/firefox %u")
FIREFOX_FLATPAK = MenuApp("org.mozilla.firefox.desktop",
                          "/usr/bin/flatpak run --branch=stable --arch=x86_64 --command=firefox "
                          "--file-forwarding org.mozilla.firefox @@u %u @@")
FIREFOX_SNAP = MenuApp("firefox_firefox.desktop",
                       "env BAMF_DESKTOP_FILE_HINT=/var/lib/snapd/desktop/applications/"
                       "firefox_firefox.desktop /snap/bin/firefox %u")
WORK = MenuApp("firefox-work.desktop", "firefox -P Work %u")
FILES = "xfce4-file-manager.desktop"
LIBREWOLF = MenuApp("librewolf.desktop", "/usr/lib/librewolf/librewolf %u")
PRIVATE = MenuApp("librewolf-private.desktop", "librewolf --private-window %u")


def picked(xdg, command):
    """The user picks *command*; a program "{bin}/name" is installed in PATH."""
    if command.startswith("{bin}/"):
        installed(xdg, command.split()[0].removeprefix("{bin}/"))
        command = command.format(bin=xdg["bin"])
    write(xdg["config"], "xfce4/helpers.rc", "WebBrowser=custom-WebBrowser\n")
    helper(xdg["data"], "custom-WebBrowser", command)


@pytest.mark.parametrize(("command", "menu", "found"), [
    ("{bin}/librewolf", [LAUNCHER, PRIVATE, FIREFOX, LIBREWOLF], "librewolf.desktop"),
    ("librewolf --private-window", [LAUNCHER, LIBREWOLF, PRIVATE], "librewolf-private.desktop"),
    ("firefox -P Work", [LAUNCHER, FIREFOX, WORK], "firefox-work.desktop"),
    ("flatpak run --command=firefox org.mozilla.firefox", [LAUNCHER, FIREFOX, FIREFOX_FLATPAK],
     "org.mozilla.firefox.desktop"),
    ("flatpak run org.mozilla.firefox", [LAUNCHER, FIREFOX_FLATPAK, FIREFOX],
     "org.mozilla.firefox.desktop"),
    ("{bin}/firefox", [LAUNCHER, FIREFOX_FLATPAK, FIREFOX], "firefox.desktop"),
    ("{bin}/firefox", [LAUNCHER, FIREFOX_SNAP], "firefox_firefox.desktop"),       # Xubuntu
    ("flatpak run --branch stable --system org.mozilla.firefox",
     [LAUNCHER, MenuApp("sys.desktop", "flatpak run --installation=default --branch=stable "
                                       "--command=firefox org.mozilla.firefox @@u %u @@")],
     "sys.desktop"),
    ("env MOZ_X11=1 librewolf", [LAUNCHER, LIBREWOLF,
                                 MenuApp("librewolf-x11.desktop", "env MOZ_X11=1 librewolf %u")],
     "librewolf-x11.desktop"),
])
def test_the_default_is_the_copy_xfces_web_browser_starts(xdg, command, menu, found):
    """The same Flatpak, or the same program and arguments: never the other
    copy (another profile, other privacy settings), whatever the menu's order."""
    picked(xdg, command)
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == found
    assert app_finder._app_behind_xfce_launcher("firefox.desktop", menu) == "firefox.desktop"


def test_a_flatpak_isnt_its_private_window(xdg):
    picked(xdg, "flatpak run org.mozilla.firefox")
    private = MenuApp("org.mozilla.firefox-private.desktop",
                      "flatpak run --command=firefox org.mozilla.firefox --private-window "
                      "@@u %u @@")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, private, FIREFOX_FLATPAK]) \
        == "org.mozilla.firefox.desktop"


def test_of_two_programs_of_one_name_the_one_at_the_helpers_path(xdg, tmp_path):
    """/opt/work/firefox and /opt/personal/firefox are two browsers."""
    work, personal = (installed_at(tmp_path / f"opt/{name}/firefox")
                      for name in ("work", "personal"))
    menu = [LAUNCHER, MenuApp("personal.desktop", f"{personal} %u"),
            MenuApp("work.desktop", f"{work} %u")]
    picked(xdg, work)
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == "work.desktop"
    assert app_finder._app_behind_xfce_launcher(WEB, menu[:2]) == WEB     # only the other
    picked(xdg, str(tmp_path / "opt/gone/firefox"))
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == WEB


def test_arch_s_librewolf_is_found_by_the_file_its_command_leads_to(xdg, tmp_path):
    """Arch's /usr/bin/librewolf is a link to the file LibreWolf's entry
    runs, /usr/lib/librewolf/librewolf; a private window runs it too."""
    program = installed_at(tmp_path / "usr/lib/librewolf/librewolf")
    (xdg["bin"] / "librewolf").symlink_to(program)
    menu = [LAUNCHER, MenuApp("private.desktop", f"{program} --private-window %u"),
            MenuApp("librewolf.desktop", f"{program} %u")]
    picked(xdg, str(xdg["bin"] / "librewolf"))
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == "librewolf.desktop"


def test_a_helper_whose_program_is_gone_leaves_xfces_entry(xdg):
    """Xfce couldn't run it either: its entry says why, no other app opens."""
    picked(xdg, str(xdg["bin"] / "librewolf"))
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, LIBREWOLF]) == WEB


def test_another_librewolf_earlier_in_path_doesnt_hide_the_distros(xdg, tmp_path,
                                                                    monkeypatch):
    """/usr/local/bin/librewolf before /usr/bin: the helper's /usr/bin one is
    still the distro's wrapper of the file LibreWolf's entry runs."""
    local = tmp_path / "local"
    installed_at(local / "librewolf")
    monkeypatch.setenv("PATH", f"{local}:{xdg['bin']}")
    picked(xdg, "{bin}/librewolf")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, LIBREWOLF]) \
        == "librewolf.desktop"


def test_a_path_of_its_own_is_only_that_file_even_in_path(xdg, tmp_path, monkeypatch):
    work, personal = (installed_at(tmp_path / f"opt/{name}/firefox")
                      for name in ("work", "personal"))
    monkeypatch.setenv("PATH", f"{tmp_path / 'opt/work'}:{xdg['bin']}")
    picked(xdg, work)
    menu = [LAUNCHER, MenuApp("personal.desktop", f"{personal} %u")]
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == WEB


def test_a_flatpaks_own_command_comes_from_the_installation_it_runs_from(xdg):
    """A user copy saying sh doesn't make --system run sh."""
    write(xdg["data"], "flatpak/app/org.mozilla.firefox/current/active/metadata",
          "[Application]\ncommand=sh\n")
    picked(xdg, "flatpak run --system org.mozilla.firefox")
    menu = [LAUNCHER,
            MenuApp("sh.desktop", "flatpak run --system --command=sh org.mozilla.firefox"),
            MenuApp("ff.desktop", "flatpak run --system --command=firefox org.mozilla.firefox")]
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == "ff.desktop"


def test_flathubs_chrome_is_found_through_xfces_own_helper(xdg, monkeypatch):
    """Its entry runs --command=/app/bin/chrome, its metadata says chrome."""
    write(xdg["flatpak"], "app/com.google.Chrome/current/active/metadata",
          "[Application]\ncommand=chrome\n")
    exports = xdg["flatpak"] / "exports/bin"
    installed_at(exports / "com.google.Chrome")
    monkeypatch.setenv("PATH", f"{xdg['bin']}:{exports}")
    write(xdg["sysconfig"], "xfce4/helpers.rc", "WebBrowser=google-chrome\n")
    helper(xdg["sysdata"], "google-chrome", "%B;", "google-chrome;com.google.Chrome;")
    chrome = MenuApp("com.google.Chrome.desktop",
                     "/usr/bin/flatpak run --branch=stable --arch=x86_64 "
                     "--command=/app/bin/chrome --file-forwarding com.google.Chrome @@u %U @@")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, chrome]) \
        == "com.google.Chrome.desktop"


def test_debians_firefox_script_leads_to_firefox_esr(xdg, tmp_path):
    """Xfce's own Firefox helper runs /usr/bin/firefox, on Debian a script
    ending "exec firefox-esr"; Firefox's entry runs
    /usr/lib/firefox-esr/firefox-esr, which /usr/bin/firefox-esr links to."""
    esr = installed_at(tmp_path / "usr/lib/firefox-esr/firefox-esr")
    (xdg["bin"] / "firefox-esr").symlink_to(esr)
    write(xdg["bin"], "firefox", '#!/bin/sh\n\nFIREFOX="$(command -v firefox)"\n'
          '[ -x "$FIREFOX.real" ] && exec "$FIREFOX.real" "$@"\n\nexec firefox-esr "$@"\n')
    os.chmod(xdg["bin"] / "firefox", 0o755)
    write(xdg["sysconfig"], "xfce4/helpers.rc", "WebBrowser=firefox\n")
    helper(xdg["sysdata"], "firefox", "%B;", "firefox;firefox-gtk2;org.mozilla.firefox;")
    menu = [LAUNCHER, MenuApp("firefox-esr.desktop", f"{esr} %u"), LIBREWOLF]
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == "firefox-esr.desktop"
    # A Firefox of the user's own diverted to firefox.real runs instead.
    program(xdg["bin"] / "firefox.real")
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == WEB


def test_open_files_is_thunar_not_its_bulk_rename(xdg):
    """Both run thunar; Bulk Rename's window isn't Thunar's."""
    write(xdg["sysconfig"], "xfce4/helpers.rc", "FileManager=thunar\n")
    helper(xdg["sysdata"], "thunar", "%B;", "Thunar;thunar;", category="FileManager")
    installed(xdg, "thunar")
    menu = [MenuApp(FILES, "xfce-open --launch FileManager %u"),
            MenuApp("thunar-bulk-rename.desktop", "thunar --bulk-rename %F"),
            MenuApp("thunar.desktop", "thunar %U")]
    assert app_finder._app_behind_xfce_launcher(FILES, menu) == "thunar.desktop"


def test_a_search_goes_to_chrome_not_one_of_its_web_apps(xdg):
    """Xfce's helper runs google-chrome, Chrome's entry google-chrome-stable,
    a web app the very program both lead to: Ctrl+T, the words and Enter
    went into the web app (a chat's message box)."""
    chrome = xdg["bin"] / "chrome"
    installed(xdg, "chrome")
    for name in ("google-chrome", "google-chrome-stable"):
        (xdg["bin"] / name).symlink_to(chrome)
    write(xdg["sysconfig"], "xfce4/helpers.rc", "WebBrowser=google-chrome\n")
    helper(xdg["sysdata"], "google-chrome", "%B;", "google-chrome;")
    menu = [LAUNCHER, MenuApp("chrome-abc-Default.desktop", f"{chrome} --app-id=abc"),
            MenuApp("google-chrome.desktop", "google-chrome-stable %U")]
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == "google-chrome.desktop"


def test_snaps_arent_alike_for_all_leading_to_snap(xdg, tmp_path, monkeypatch):
    """Every command in /snap/bin is a link to snap itself: Xubuntu's Snap
    Chromium, found there by Xfce's own helper, was any Snap's twin, and
    the search went into Thunderbird."""
    snap = tmp_path / "usr/bin/snap"
    snap.parent.mkdir(parents=True)
    snap.write_text("#!/bin/sh\n")
    os.chmod(snap, 0o755)
    snap_bin = tmp_path / "snap/bin"
    snap_bin.mkdir(parents=True)
    for name in ("thunderbird", "snap-store", "chromium"):
        (snap_bin / name).symlink_to(snap)
    monkeypatch.setenv("PATH", f"{xdg['bin']}:{snap_bin}")
    write(xdg["sysconfig"], "xfce4/helpers.rc", "WebBrowser=chromium\n")
    helper(xdg["sysdata"], "chromium", "%B;", "chromium;chromium-browser;")
    hint = "env BAMF_DESKTOP_FILE_HINT=/var/lib/snapd/desktop/applications/"
    menu = [LAUNCHER] + [MenuApp(f"{name}_{name}.desktop",
                                 f"{hint}{name}_{name}.desktop {snap_bin}/{name} %U")
                         for name in ("thunderbird", "snap-store", "chromium")]
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == "chromium_chromium.desktop"


def test_a_flatpak_picked_through_xfces_own_helper_is_found(xdg, monkeypatch):
    """Xfce's helpers list a Flatpak's command in exports/bin (org.mozilla.firefox)."""
    write(xdg["sysconfig"], "xfce4/helpers.rc", "WebBrowser=firefox\n")
    helper(xdg["sysdata"], "firefox", "%B;", "firefox;org.mozilla.firefox;")
    exports = xdg["flatpak"] / "exports/bin"
    installed_at(exports / "org.mozilla.firefox")
    monkeypatch.setenv("PATH", f"{xdg['bin']}:{exports}")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, FIREFOX, FIREFOX_FLATPAK]) \
        == "org.mozilla.firefox.desktop"


@pytest.mark.parametrize(("command", "menu"), [
    ("/opt/vivaldi/vivaldi", [LAUNCHER, FIREFOX, LIBREWOLF]),               # not in the menu
    ("firefox -P Home", [LAUNCHER, FIREFOX, WORK]),                         # no entry for it
    ("flatpak run org.mozilla.firefox", [LAUNCHER, FIREFOX]),               # the Flatpak's gone
    ("{bin}/firefox", [LAUNCHER, FIREFOX_SNAP,
                       MenuApp("snapped.desktop", "/snap/bin/firefox")]),     # two copies
    ("flatpak run org.mozilla.firefox -P Work", [LAUNCHER, FIREFOX_FLATPAK]),   # its profile
    ("flatpak run --command=firefox org.mozilla.firefox",
     [LAUNCHER, MenuApp("shell.desktop", "flatpak run --command=sh org.mozilla.firefox")]),
    ("env HOME=/home/me/work firefox", [LAUNCHER, FIREFOX]),                  # its own settings
    ("flatpak run org.mozilla.firefox",                    # Flatpak runs firefox, not sh
     [LAUNCHER, MenuApp("shell.desktop", "flatpak run --command=sh org.mozilla.firefox")]),
    ("env HOME=/work flatpak run org.mozilla.firefox", [LAUNCHER, FIREFOX_FLATPAK]),
    ("flatpak run --env=HOME=/work org.mozilla.firefox", [LAUNCHER, FIREFOX_FLATPAK]),
    ("flatpak run --branch=beta org.mozilla.firefox", [LAUNCHER, FIREFOX_FLATPAK]),
    ("env HOME=/work HOME=/home firefox",                  # the last of each counts
     [LAUNCHER, MenuApp("home.desktop", "env HOME=/home HOME=/work firefox %u")]),
    ("flatpak run --clear-env org.mozilla.firefox", [LAUNCHER, FIREFOX_FLATPAK]),
    ("flatpak run --arch=aarch64 --branch=stable org.mozilla.firefox", [LAUNCHER, FIREFOX_FLATPAK]),
    ("flatpak run --user org.mozilla.firefox",
     [LAUNCHER, MenuApp("sys.desktop",
                        "flatpak run --system --command=firefox org.mozilla.firefox")]),
    ("env BAMF_DESKTOP_FILE_HINT=x firefox", [LAUNCHER, FIREFOX]),        # only a Snap's is skipped
    ("flatpak run --share=network --unshare=network --command=firefox org.mozilla.firefox",
     [LAUNCHER, MenuApp("net.desktop", "flatpak run --unshare=network --share=network "
                                       "--command=firefox org.mozilla.firefox")]),   # in order
    ("flatpak run --branch=beta --command=firefox org.mozilla.firefox",          # its branch
     [LAUNCHER, MenuApp("default.desktop", "flatpak run --command=firefox org.mozilla.firefox")]),
    ("flatpak run org.example.Browser",                    # what either runs isn't known
     [LAUNCHER, MenuApp("browser.desktop", "flatpak run org.example.Browser")]),
])
def test_xfces_web_browser_stays_the_default_without_one_entry_for_its_pick(xdg, command, menu):
    picked(xdg, command)
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == WEB


class MenuEntry(MenuApp):
    """A menu entry as installed_apps reads one."""

    def get_name(self):
        return self.app_id.removesuffix(".desktop")

    get_string = get_generic_name = get_startup_wm_class = get_categories = lambda self, *_: ""


def test_a_web_search_waits_for_the_browser_xfce_starts(xdg, monkeypatch):
    """From the menu's own entries: with Xfce's "Web Browser" the default
    for web links, the browser the search brings forward or starts, and
    whose window it waits for, is LibreWolf."""
    from tuxtalk.commands import web_commands
    menu = [MenuEntry(WEB, "xfce-open --launch WebBrowser %u"),
            MenuEntry("librewolf.desktop", "/usr/lib/librewolf/librewolf %u")]
    picked(xdg, "{bin}/librewolf")
    monkeypatch.setattr(app_finder, "_desktop_apps", lambda: menu)
    monkeypatch.setattr(app_finder, "_kde_terminal", lambda: "")
    monkeypatch.setattr(app_finder, "_desktop_defaults", lambda: {"browser": WEB})
    browser = web_commands._default_browser()
    assert browser.entry.app_id == "librewolf.desktop"
    assert "librewolf" in browser.classes


def test_a_web_search_goes_into_the_browser_xfce_starts(xdg, monkeypatch):
    """The whole search, not only the browser it picks: from a text editor,
    LibreWolf (Xfce's pick) is brought forward and the words go into its new
    tab once its window has the focus."""
    from conftest import FakeClock
    from tuxtalk.apps import app_focus
    from tuxtalk.desktop import focused_window
    from tuxtalk.output import keyboard_output
    from tuxtalk.commands import web_commands
    from tuxtalk.commands.command_phrases import SearchRequest
    menu = [MenuEntry(WEB, "xfce-open --launch WebBrowser %u"),
            MenuEntry("librewolf.desktop", "/usr/lib/librewolf/librewolf %u")]
    picked(xdg, "{bin}/librewolf")
    monkeypatch.setattr(app_finder, "_desktop_apps", lambda: menu)
    monkeypatch.setattr(app_finder, "_kde_terminal", lambda: "")
    monkeypatch.setattr(app_finder, "_desktop_defaults", lambda: {"browser": WEB})
    monkeypatch.setattr(web_commands, "time", FakeClock())
    looks, raised, typed = [("mousepad", ("x11", "1"))], [], []

    def focus_running(entry, *_args, **_kwargs):
        raised.append(entry.app_id)
        looks[:] = [("librewolf", ("x11", "2"))]
        return True
    monkeypatch.setattr(app_focus, "focus_running", focus_running)
    monkeypatch.setattr(focused_window, "look", lambda *_a, **_k: looks[0])
    monkeypatch.setattr(keyboard_output, "type_text", lambda text: typed.append(text) or True)
    assert web_commands.search(SearchRequest("cheap tires"), looks[0], False) is True
    assert raised == ["librewolf.desktop"]
    assert "".join(typed) == "cheap tires"


def program(path, script=""):
    """A program at *path*: a launcher script with *script* after its #!
    line, or else a compiled program (not a script); its path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(f"#!/bin/sh\n{script}".encode() if script else b"\x7fELF\x02\x01\x01")
    os.chmod(path, 0o755)
    return str(path)


def firefox_at(path):
    """Firefox's menu entry, running the program at *path*."""
    return MenuApp("firefox.desktop", f"{path} %u")


def test_the_distros_firefox_isnt_a_firefox_of_its_own_elsewhere(xdg, tmp_path):
    """Arch's /usr/bin/firefox runs /usr/lib/firefox/firefox: with only a
    Firefox unpacked in /opt in the menu, a search went to it by name."""
    arch = program(tmp_path / "usr/lib/firefox/firefox")
    program(xdg["bin"] / "firefox", f'exec {arch} "$@"\n')
    personal = MenuApp("personal.desktop", f"{program(tmp_path / 'opt/personal/firefox')} %u")
    picked(xdg, str(xdg["bin"] / "firefox"))
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, personal]) == WEB
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, personal, firefox_at(arch)]) \
        == "firefox.desktop"


@pytest.mark.parametrize("script", [
    'exec "$FIREFOX" -P Work "$@"\n',
    'if [ -n "$WORK" ]; then\n    exec firefox -P Work "$@"\nfi\nexec firefox "$@"\n',
    '/usr/lib/firefox/firefox -P Work "$@"\n',
])
def test_a_wrapper_that_cant_be_read_through_isnt_plain_firefox_by_its_name(xdg, tmp_path,
                                                                           script):
    """A script in PATH called firefox whose hand-over can't be read (a
    variable, an exec inside an if, no exec at all) may start another
    profile: a web search went to the plain Firefox entry by the name alone."""
    arch = program(tmp_path / "usr/lib/firefox/firefox")
    program(xdg["bin"] / "firefox", script)
    picked(xdg, "firefox")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, firefox_at(arch)]) == WEB
    # An entry running that very script is still it.
    assert app_finder._app_behind_xfce_launcher(
        WEB, [LAUNCHER, MenuApp("own.desktop", "firefox %u")]) == "own.desktop"


def test_ubuntus_firefox_script_leads_to_the_snaps_entry(xdg, tmp_path, monkeypatch):
    """Xubuntu's helper runs /usr/bin/firefox, a script that checks for the
    Snap and runs /snap/bin/firefox; the menu has only the Snap's entry."""
    snap_bin = tmp_path / "snap/bin"
    program(snap_bin / "firefox")
    program(xdg["bin"] / "firefox",
            'set -e\nif ! [ -x /snap/bin/firefox ]; then\n    echo "needs the snap" >&2\n'
            f'    exit 1\nfi\nexec {snap_bin / "firefox"} "$@"\n')
    monkeypatch.setenv("PATH", f"{xdg['bin']}:{snap_bin}")
    picked(xdg, "firefox")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, FIREFOX_SNAP]) \
        == "firefox_firefox.desktop"


def test_a_wrapper_that_adds_a_profile_isnt_plain_firefox(xdg, tmp_path):
    """"exec firefox -P Work" is another profile: a web search went to the
    plain Firefox entry, in the wrong profile."""
    arch = program(tmp_path / "usr/lib/firefox/firefox")
    program(xdg["bin"] / "firefox", f'exec {arch} -P Work "$@"\n')
    picked(xdg, str(xdg["bin"] / "firefox"))
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, firefox_at(arch)]) == WEB


@pytest.mark.parametrize("before", ['export HOME="$HOME/work"\n', "cd /srv/work\n",
                                    "HOME=/srv/work\n", ". /etc/firefox-work.conf\n",
                                    "set -- -P Work\n", ": & export HOME=/srv/work\n",
                                    ": & cd /srv/work\n", "true | cd /srv/work\n",
                                    "printf -v HOME %s /srv/work\n"])
def test_a_wrapper_that_changes_how_firefox_runs_before_its_exec_isnt_plain_firefox(
        xdg, tmp_path, before):
    """Another HOME, folder or arguments set and then Arch's Firefox run is
    another profile: a web search went to the plain Firefox entry."""
    arch = program(tmp_path / "usr/lib/firefox/firefox")
    program(xdg["bin"] / "firefox", f'{before}exec {arch} "$@"\n')
    picked(xdg, "firefox")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, firefox_at(arch)]) == WEB


def test_a_wrapper_that_only_checks_and_comments_before_its_exec_is_still_followed(
        xdg, tmp_path):
    arch = program(tmp_path / "usr/lib/firefox/firefox")
    program(xdg["bin"] / "firefox",
            f'# Arch\'s Firefox\nset -eu\n[ -x {arch} ] || exit 1\nexec {arch} "$@"\n')
    picked(xdg, "firefox")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, firefox_at(arch)]) \
        == "firefox.desktop"


def test_a_wrapper_handing_over_to_another_snap_isnt_its_own_names_snap(
        xdg, tmp_path, monkeypatch):
    """A script called firefox running /snap/bin/chromium kept the name
    firefox, so the search went to Firefox's Snap."""
    snap = program(tmp_path / "usr/bin/snap")
    snap_bin = tmp_path / "snap/bin"
    snap_bin.mkdir(parents=True)
    (snap_bin / "chromium").symlink_to(snap)
    monkeypatch.setenv("PATH", f"{xdg['bin']}:{snap_bin}")
    program(xdg["bin"] / "firefox", f'exec {snap_bin / "chromium"} "$@"\n')
    picked(xdg, "firefox")
    hint = "env BAMF_DESKTOP_FILE_HINT=/var/lib/snapd/desktop/applications/"
    chromium = MenuApp("chromium_chromium.desktop",
                       f"{hint}chromium_chromium.desktop {snap_bin}/chromium %U")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, FIREFOX_SNAP]) == WEB
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, FIREFOX_SNAP, chromium]) \
        == "chromium_chromium.desktop"


def test_a_wrapper_whose_last_exec_may_not_run_isnt_followed_to_it(xdg, tmp_path):
    """An earlier exec inside an if may be the one that runs: the script
    led only to its last one, Arch's Firefox, over the work one."""
    arch = program(tmp_path / "usr/lib/firefox/firefox")
    work = program(tmp_path / "opt/work/firefox")
    program(xdg["bin"] / "firefox",
            f'if [ -n "$WORK" ]; then\n    exec {work} "$@"\nfi\nexec {arch} "$@"\n')
    picked(xdg, str(xdg["bin"] / "firefox"))
    menu = [LAUNCHER, MenuApp("work.desktop", f"{work} %u"), firefox_at(arch)]
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == WEB


def test_a_personal_wrapper_earlier_in_path_is_followed_to_the_distros_program(
        xdg, tmp_path, monkeypatch):
    """~/.local/bin/firefox runs /usr/bin/firefox, which runs Arch's
    /usr/lib/firefox/firefox: both scripts are read through to it."""
    arch = program(tmp_path / "usr/lib/firefox/firefox")
    program(xdg["bin"] / "firefox", f'exec {arch} "$@"\n')
    local = tmp_path / "home/.local/bin"
    program(local / "firefox", f'exec {xdg["bin"] / "firefox"} "$@"\n')
    monkeypatch.setenv("PATH", f"{local}:{xdg['bin']}")
    picked(xdg, "firefox")
    personal = MenuApp("personal.desktop", f"{program(tmp_path / 'opt/firefox/firefox')} %u")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, personal]) == WEB
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, personal, firefox_at(arch)]) \
        == "firefox.desktop"


def test_debians_sensible_browser_is_the_browser_its_alternative_picks(xdg, tmp_path,
                                                                       monkeypatch):
    """Debian's helper runs sensible-browser, which runs x-www-browser on a
    display: /etc/alternatives' link to Firefox ESR."""
    esr = program(tmp_path / "usr/lib/firefox-esr/firefox-esr")
    program(xdg["bin"] / "sensible-browser", 'Try "$@"\n')
    (xdg["bin"] / "x-www-browser").symlink_to(esr)
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.delenv("BROWSER", raising=False)
    monkeypatch.delenv("GNOME_DESKTOP_SESSION_ID", raising=False)
    picked(xdg, "sensible-browser")
    menu = [LAUNCHER, MenuApp("firefox-esr.desktop", f"{esr} %u"), LIBREWOLF]
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == "firefox-esr.desktop"
    monkeypatch.setenv("BROWSER", "librewolf")      # its own pick: anything at all
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == WEB


def test_snap_run_is_the_snaps_own_entry(xdg):
    picked(xdg, "snap run firefox")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, FIREFOX, FIREFOX_SNAP]) \
        == "firefox_firefox.desktop"
    picked(xdg, "snap run --shell firefox")                       # a shell in the snap
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, FIREFOX_SNAP]) == WEB


@pytest.mark.parametrize("option", ["--cwd /tmp", "--filesystem home", "-u", "--persist .x"])
def test_flatpak_run_options_with_a_space_dont_hide_the_app_id(xdg, option):
    """--cwd /tmp: /tmp was taken for the app id, so nothing was found."""
    write(xdg["data"], "flatpak/app/org.mozilla.firefox/current/active/metadata",
          "[Application]\ncommand=firefox\n")
    picked(xdg, f"flatpak run {option} org.mozilla.firefox")
    same = MenuApp("same.desktop", f"flatpak run {option} --command=firefox "
                                   "org.mozilla.firefox @@u %u @@")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, FIREFOX, same]) == "same.desktop"


def test_a_named_flatpak_installation_is_read_where_installations_d_says(
        xdg, tmp_path, monkeypatch):
    extra = tmp_path / "extra-flatpak"
    write(extra, "app/org.mozilla.firefox/current/active/metadata",
          "[Application]\ncommand=firefox\n")
    conf = tmp_path / "installations.d"
    write(conf, "extra.conf", f'[Installation "extra"]\nPath={extra}\n')
    monkeypatch.setattr(launch_match, "_FLATPAK_INSTALLATIONS", str(conf))
    picked(xdg, "flatpak run --installation=extra org.mozilla.firefox")
    menu = [LAUNCHER, MenuApp("extra.desktop", "flatpak run --installation=extra "
                                               "--command=firefox org.mozilla.firefox")]
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == "extra.desktop"
    picked(xdg, "flatpak run --installation=other org.mozilla.firefox")    # named nowhere
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == WEB


def test_flatpaks_installations_folder_that_cant_be_listed_is_logged(tmp_path, monkeypatch,
                                                                       caplog):
    """No folder is the usual case and says nothing; one that can't be read
    (not a folder, no permission) is a problem worth a line in the log."""
    import logging
    monkeypatch.setattr(launch_match, "_FLATPAK_INSTALLATIONS", str(tmp_path / "none"))
    with caplog.at_level(logging.INFO, logger=launch_match.logger.name):
        assert launch_match._named_installation("extra") == ""
    assert caplog.text == ""
    monkeypatch.setattr(launch_match, "_FLATPAK_INSTALLATIONS",
                        str(write(tmp_path, "installations.d", "")))
    with caplog.at_level(logging.INFO, logger=launch_match.logger.name):
        assert launch_match._named_installation("extra") == ""
    assert "Couldn't list" in caplog.text


def test_each_flatpak_branch_and_arch_is_read_from_its_own_metadata(xdg):
    """A beta whose command is firefox-beta isn't the stable copy's firefox."""
    arch = os.uname().machine
    write(xdg["flatpak"], f"app/org.mozilla.firefox/{arch}/beta/active/metadata",
          "[Application]\ncommand=firefox-beta\n")
    write(xdg["flatpak"], "app/org.mozilla.firefox/aarch64/stable/active/metadata",
          "[Application]\ncommand=firefox-arm\n")
    menu = [LAUNCHER,
            MenuApp("beta.desktop", "flatpak run --branch=beta --command=firefox-beta "
                                    "org.mozilla.firefox"),
            MenuApp("stable.desktop", "flatpak run --branch=stable --command=firefox "
                                      "org.mozilla.firefox")]
    picked(xdg, "flatpak run --branch=beta org.mozilla.firefox")
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == "beta.desktop"
    picked(xdg, "flatpak run --branch=stable org.mozilla.firefox")
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == "stable.desktop"
    picked(xdg, "flatpak run --arch=aarch64 --branch=stable org.mozilla.firefox")
    assert app_finder._app_behind_xfce_launcher(WEB, menu) == WEB


def test_a_flatpak_whose_metadata_cant_be_read_is_no_ones(xdg):
    """Its command can't be known: no entry is sure to be it."""
    metadata = xdg["flatpak"] / "app/org.mozilla.firefox/current/active/metadata"
    metadata.unlink()
    metadata.mkdir()        # there, but reading it fails
    picked(xdg, "flatpak run org.mozilla.firefox")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, FIREFOX_FLATPAK]) == WEB


def test_the_users_exported_flatpak_comes_before_the_systems(xdg, tmp_path, monkeypatch):
    """Both installations export org.mozilla.firefox: Flatpak runs the
    user's, whose own command here is firefox-user."""
    write(xdg["data"], "flatpak/app/org.mozilla.firefox/current/active/metadata",
          "[Application]\ncommand=firefox-user\n")
    user_exports = xdg["data"] / "flatpak/exports/bin"
    system_exports = xdg["flatpak"] / "exports/bin"
    for exports in (user_exports, system_exports):
        installed_at(exports / "org.mozilla.firefox")
    monkeypatch.setenv("PATH", f"{xdg['bin']}:{user_exports}:{system_exports}")
    write(xdg["sysconfig"], "xfce4/helpers.rc", "WebBrowser=firefox\n")
    helper(xdg["sysdata"], "firefox", "%B;", "firefox;org.mozilla.firefox;")
    user = MenuApp("user.desktop", "flatpak run --command=firefox-user org.mozilla.firefox")
    assert app_finder._app_behind_xfce_launcher(WEB, [LAUNCHER, FIREFOX_FLATPAK, user]) \
        == "user.desktop"
