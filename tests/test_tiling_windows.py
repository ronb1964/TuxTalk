"""Window and desktop voice commands on Hyprland and Sway: "close Firefox",
"switch to Firefox", "maximize window", "switch to desktop three", "move
window to desktop two" and the rest are done over each compositor's own
socket; what a tiling compositor has no way to do (minimize, snap, show
desktop, the overview) gets the "can't here" note.

Each compositor is a stand-in on a real Unix socket that speaks its
protocol (Hyprland's command socket, Sway's i3 IPC) and records what it was
asked (compositor_fakes): nothing here reaches the real desktop.
"""
import logging
import os

import pytest

from conftest import CHAT_WINDOW
from desktop_fakes import set_desktop
from tuxtalk.apps import app_finder, app_focus, running_programs
from tuxtalk.desktop import compositor_ipc, focused_window, tiling_windows
from tuxtalk.commands import desktop_actions, window_actions
from tuxtalk.apps.app_commands import OpenRequest
from tuxtalk.apps.app_finder import AppEntry
from tuxtalk.commands.command_phrases import DesktopRequest, WindowRequest

FIREFOX = AppEntry("firefox.desktop", "Firefox", "Firefox", "Web Browser", "firefox", "")
KWRITE = AppEntry("org.kde.kwrite.desktop", "KWrite", "KWrite", "Text Editor", "kwrite", "")
FLATPAK_FIREFOX = AppEntry("org.mozilla.firefox.desktop", "Firefox", "Firefox", "Web Browser",
                           "flatpak", "flatpak")


@pytest.fixture
def apps(monkeypatch):
    """Firefox and KWrite in the menu, and no default apps."""
    monkeypatch.setattr(app_finder, "installed_apps", lambda: [FIREFOX, KWRITE])
    monkeypatch.setattr(app_finder, "default_apps", lambda: {})


@pytest.fixture
def flatpaks(monkeypatch):
    """{pid: Flatpak app id} for the windows' processes; any other runs outside one."""
    found = {}
    monkeypatch.setattr(tiling_windows, "flatpak_app", found.get)
    return found


def close(app="", every=False):
    return WindowRequest("close", OpenRequest(app) if app else None, every)


def test_close_firefox_on_hyprland_closes_its_window_used_last(hyprland, apps, actions_on):
    hyprland.window("0xa1", "firefox", 3)
    hyprland.window("0xb2", "org.kde.kwrite", 0)
    hyprland.window("0xc3", "firefox", 1)
    assert window_actions.run(close("firefox"), CHAT_WINDOW, False) is True
    assert hyprland.done() == ['hl.dsp.window.close({ window = "address:0xc3" })']


def test_an_older_hyprland_gets_the_old_words(hyprland, apps, actions_on):
    """Before 0.55, and with a hyprland.conf in 0.55 and 0.56, a dispatch
    is the old words; the Lua one is refused without anything done."""
    hyprland.lua = False
    hyprland.window("0xa1", "firefox", 0)
    assert window_actions.run(close("firefox"), CHAT_WINDOW, False) is True
    assert hyprland.done() == ["closewindow address:0xa1"]


def test_close_all_firefox_on_hyprland_closes_each(hyprland, apps, actions_on):
    hyprland.window("0xa1", "firefox", 1)
    hyprland.window("0xc3", "firefox", 0)
    assert window_actions.run(close("firefox", every=True), CHAT_WINDOW, False) is True
    assert hyprland.done() == ['hl.dsp.window.close({ window = "address:0xc3" })',
                               'hl.dsp.window.close({ window = "address:0xa1" })']


def test_close_window_on_hyprland_closes_the_focused_one(hyprland, actions_on):
    hyprland.window("0xa1", "firefox", 1)
    hyprland.window("0xb2", "foot", 0)
    hyprland.active = "0xb2"
    assert window_actions.run(close(), CHAT_WINDOW, False) is True
    assert hyprland.done() == ['hl.dsp.window.close({ window = "address:0xb2" })']


def test_close_an_app_with_no_window_on_hyprland_says_so(hyprland, apps, actions_on):
    hyprland.window("0xb2", "org.kde.kwrite", 0)
    assert window_actions.run(close("firefox"), CHAT_WINDOW, False) is False
    assert actions_on == ["Firefox has no open window"] and hyprland.dispatched == []


def test_minimize_on_hyprland_says_it_cant(hyprland, actions_on):
    hyprland.window("0xb2", "foot", 0)
    hyprland.active = "0xb2"
    assert window_actions.run(WindowRequest("minimize"), CHAT_WINDOW, False) is False
    assert actions_on == ["Can't minimize here"] and hyprland.dispatched == []


def test_maximize_firefox_on_hyprland_brings_it_forward_maximized(hyprland, apps, actions_on):
    hyprland.window("0xa1", "firefox", 1)
    request = WindowRequest("maximize", OpenRequest("firefox"))
    assert window_actions.run(request, CHAT_WINDOW, False) is True
    assert hyprland.done() == [
        'hl.dsp.focus({ window = "address:0xa1" })',
        'hl.dsp.window.fullscreen({ window = "address:0xa1", mode = "maximized", '
        'action = "set" })']


def test_close_window_on_hyprland_closes_the_window_it_was_heard_in(
        hyprland, actions_on, monkeypatch):
    """Another window taking the focus between the check and the close
    isn't closed: the close names the window the command was heard in."""
    hyprland.window("0xa1", "firefox", 0)
    hyprland.window("0xb2", "foot", 1)
    hyprland.active = "0xa1"
    heard_in = ("foot", ("compositor", "0xb2"))
    monkeypatch.setattr(focused_window, "look", lambda: heard_in)
    assert window_actions.run(close(), heard_in, False) is True
    assert hyprland.done() == ['hl.dsp.window.close({ window = "address:0xb2" })']


def test_close_firefox_leaves_the_flatpak_copys_window_alone(hyprland, apps, actions_on,
                                                             flatpaks):
    """The distro's Firefox and Flathub's both have the class firefox: each
    window is told apart by the Flatpak its process runs in."""
    hyprland.window("0xa1", "firefox", 0, pid=200)
    hyprland.window("0xb2", "firefox", 1, pid=100)
    flatpaks[200] = "org.mozilla.firefox"
    assert window_actions.run(close("firefox"), CHAT_WINDOW, False) is True
    assert hyprland.done() == ['hl.dsp.window.close({ window = "address:0xb2" })']


def test_close_the_flatpak_firefox_closes_only_its_window(hyprland, actions_on, flatpaks,
                                                         monkeypatch):
    monkeypatch.setattr(app_finder, "installed_apps", lambda: [FLATPAK_FIREFOX])
    monkeypatch.setattr(app_finder, "default_apps", lambda: {})
    hyprland.window("0xa1", "firefox", 0, pid=100)
    hyprland.window("0xb2", "firefox", 1, pid=200)
    flatpaks[200] = "org.mozilla.firefox"
    assert window_actions.run(close("firefox"), CHAT_WINDOW, False) is True
    assert hyprland.done() == ['hl.dsp.window.close({ window = "address:0xb2" })']


def test_a_flatpak_whose_menu_entry_adds_to_its_id_is_found_by_class(hyprland, actions_on,
                                                                     flatpaks, monkeypatch):
    """Flathub's LibreOffice: Writer's entry is org.libreoffice.LibreOffice.writer,
    its window says libreoffice-writer, and Calc's window is Calc's."""
    writer = AppEntry("org.libreoffice.LibreOffice.writer.desktop", "LibreOffice Writer",
                      "LibreOffice Writer", "Word Processor", "flatpak", "flatpak",
                      wm_class="libreoffice-writer")
    monkeypatch.setattr(app_finder, "installed_apps", lambda: [writer])
    monkeypatch.setattr(app_finder, "default_apps", lambda: {})
    hyprland.window("0xa1", "libreoffice-calc", 0, pid=100)
    hyprland.window("0xb2", "libreoffice-writer", 1, pid=100)
    flatpaks[100] = "org.libreoffice.LibreOffice"
    assert window_actions.run(close("libreoffice writer"), CHAT_WINDOW, False) is True
    assert hyprland.done() == ['hl.dsp.window.close({ window = "address:0xb2" })']


def test_hyprland_gone_says_the_desktop_didnt_answer(hyprland, apps, actions_on):
    """A Hyprland restarted since TuxTalk started has no socket at the old
    place: that isn't "can't on this desktop"."""
    hyprland.window("0xa1", "firefox", 0)
    os.remove(hyprland.path)
    assert window_actions.run(close("firefox"), CHAT_WINDOW, False) is False
    assert actions_on == ["The desktop didn't answer"]


def test_an_older_hyprland_toggles_maximize_only_when_it_changes(hyprland, actions_on):
    """The old words have only a toggle: a window already maximized is left so."""
    hyprland.lua = False
    hyprland.window("0xa1", "foot", 0, fullscreen=1)
    hyprland.active = "0xa1"
    assert window_actions.run(WindowRequest("maximize"), CHAT_WINDOW, False) is True
    assert window_actions.run(WindowRequest("unmaximize"), CHAT_WINDOW, False) is True
    assert hyprland.done() == ["fullscreen 1"]


def test_restore_window_on_hyprland_takes_a_full_screen_window_back(hyprland, actions_on):
    """A video or game gone full screen (not maximized) is restored too."""
    hyprland.window("0xa1", "mpv", 0, fullscreen=2)
    hyprland.active = "0xa1"
    assert window_actions.run(WindowRequest("unmaximize"), CHAT_WINDOW, False) is True
    assert hyprland.done() == ['hl.dsp.window.fullscreen({ window = "address:0xa1", '
                               'mode = "fullscreen", action = "unset" })']
    hyprland.lua = False
    assert window_actions.run(WindowRequest("unmaximize"), CHAT_WINDOW, False) is True
    assert hyprland.done()[1:] == ["fullscreen 0"]


def test_restore_window_on_hyprland_takes_back_a_window_maximized_and_full_screen(
        hyprland, actions_on):
    """Hyprland's full screen state is a set of bits: 3 is maximized and
    full screen at once, which "restore window" failed on."""
    hyprland.window("0xa1", "mpv", 0, fullscreen=3)
    hyprland.active = "0xa1"
    assert window_actions.run(WindowRequest("unmaximize"), CHAT_WINDOW, False) is True
    assert hyprland.done() == ['hl.dsp.window.fullscreen({ window = "address:0xa1", '
                               'mode = "fullscreen", action = "unset" })']


def test_maximize_window_on_hyprland_maximizes_one_showing_full_screen_with_both_bits(
        hyprland, actions_on):
    """3 (maximized and full screen) shows full screen: "maximize window"
    makes it maximized, as Hyprland's own toggle does, not nothing."""
    hyprland.lua = False
    hyprland.window("0xa1", "mpv", 0, fullscreen=3)
    hyprland.active = "0xa1"
    assert window_actions.run(WindowRequest("maximize"), CHAT_WINDOW, False) is True
    assert hyprland.done() == ["fullscreen 1"]


def test_switch_to_firefox_on_hyprland_focuses_its_window(hyprland, apps, actions_on):
    hyprland.window("0xa1", "firefox", 1, workspace={"id": 4})
    request = WindowRequest("switch", OpenRequest("firefox"))
    assert window_actions.run(request, CHAT_WINDOW, False) is True
    assert hyprland.done() == ['hl.dsp.focus({ window = "address:0xa1" })']


def test_open_firefox_already_open_on_hyprland_brings_it_forward(hyprland):
    hyprland.window("0xa1", "Firefox", 0)
    assert app_focus.focus_running(FIREFOX) is True
    assert hyprland.done() == ['hl.dsp.focus({ window = "address:0xa1" })']


def test_open_firefox_not_open_on_hyprland_starts_it(hyprland):
    hyprland.window("0xb2", "foot", 0)
    assert app_focus.focus_running(FIREFOX) is False and hyprland.dispatched == []


def test_hyprland_refusing_says_it_said_no(hyprland, apps, actions_on, caplog):
    """It answered, so "didn't answer in time, it may still have done it"
    was wrong: nothing was done."""
    hyprland.window("0xa1", "firefox", 0)
    hyprland.refuse = True
    with caplog.at_level(logging.INFO, logger="tuxtalk"):
        assert window_actions.run(close("firefox"), CHAT_WINDOW, False) is False
    assert actions_on == ["The desktop said no"]
    assert "no such window" in caplog.text


def desktop(action, number=None):
    return desktop_actions.run(DesktopRequest(action, number), CHAT_WINDOW, False)


def test_switch_to_desktop_three_on_hyprland(hyprland, actions_on):
    assert desktop("desktop", 3) is True
    assert hyprland.done() == ['hl.dsp.focus({ workspace = "3" })']


def test_next_and_previous_desktop_on_hyprland_go_one_number(hyprland, actions_on):
    hyprland.lua = False
    hyprland.workspace = 2
    assert desktop("next desktop") is True and desktop("previous desktop") is True
    assert hyprland.done() == ["workspace 3", "workspace 1"]


def test_previous_desktop_from_the_first_on_hyprland_says_so(hyprland, actions_on):
    assert desktop("previous desktop") is False
    assert actions_on == ["No desktop that way"] and hyprland.dispatched == []


def test_move_window_to_desktop_two_on_hyprland_stays_where_you_are(hyprland, actions_on):
    hyprland.window("0xa1", "foot", 0)
    hyprland.active = "0xa1"
    assert desktop("to desktop", 2) is True
    hyprland.lua = False
    assert desktop("to next desktop") is True
    assert hyprland.done() == [
        'hl.dsp.window.move({ window = "address:0xa1", workspace = "2", follow = false })',
        "movetoworkspacesilent 2,address:0xa1"]


def test_center_on_hyprland_needs_a_floating_window(hyprland, actions_on):
    tiled = hyprland.window("0xa1", "foot", 0)
    hyprland.active = "0xa1"
    assert desktop("center") is False
    assert actions_on == ["Only a floating window can be centered"]
    tiled["floating"] = True
    assert desktop("center") is True
    assert hyprland.done() == ['hl.dsp.window.center({ window = "address:0xa1" })']


def test_move_to_the_other_screen_on_hyprland(hyprland, actions_on):
    hyprland.window("0xa1", "foot", 0)
    hyprland.active = "0xa1"
    assert desktop("to next screen") is False
    assert actions_on == ["There's only one screen"]
    hyprland.monitors.append({"id": 1, "name": "HDMI-A-1"})
    assert desktop("to next screen") is True
    assert hyprland.done() == [
        'hl.dsp.window.move({ window = "address:0xa1", monitor = "HDMI-A-1" })']


def test_desktop_commands_with_a_focused_window_gone_say_so(hyprland, actions_on):
    assert desktop("to desktop", 2) is False
    assert actions_on == ["Couldn't tell which window"]


@pytest.mark.parametrize("action, note", [
    ("snap left", "Can't move windows on this desktop"),
    ("show desktop", "Can't switch desktops here"),
    ("overview", "No window overview here"),
])
def test_what_hyprland_has_no_way_to_do_says_it_cant(hyprland, actions_on, action, note):
    hyprland.window("0xa1", "foot", 0)
    hyprland.active = "0xa1"
    assert desktop(action) is False
    assert actions_on == [note] and hyprland.dispatched == []


# --- Sway ----------------------------------------------------------------------------

def _con(con_id, app_id=None, x11_class=None, **more):
    return {"type": "con", "id": con_id, "app_id": app_id, "focused": False,
            "window_properties": {"class": x11_class} if x11_class else None,
            "nodes": [], "floating_nodes": [], **more}


def test_close_firefox_on_sway_kills_politely_the_one_used_last(sway, apps, actions_on):
    """An XWayland Firefox is known by its X11 class; Sway's kill is the
    window's own close request, so unsaved work is asked about."""
    sway.tiled = [_con(7, x11_class="firefox"), _con(8, "foot"), _con(9, "firefox")]
    sway.focus = [8, 9, 7]
    assert window_actions.run(close("firefox"), CHAT_WINDOW, False) is True
    assert sway.commands == ["[con_id=9] kill"]


def test_close_window_on_sway_closes_the_focused_one(sway, actions_on):
    sway.tiled = [_con(7, "firefox"), _con(8, "foot", focused=True)]
    assert window_actions.run(close(), CHAT_WINDOW, False) is True
    assert sway.commands == ["[con_id=8] kill"]


def test_close_window_on_sway_closes_the_window_it_was_heard_in(sway, actions_on,
                                                                monkeypatch):
    sway.tiled = [_con(7, "firefox", focused=True), _con(8, "foot")]
    heard_in = ("foot", ("compositor", 8))
    monkeypatch.setattr(focused_window, "look", lambda: heard_in)
    assert window_actions.run(close(), heard_in, False) is True
    assert sway.commands == ["[con_id=8] kill"]


def test_close_window_on_sway_closes_a_window_that_names_no_app(sway, actions_on):
    """An app may give its window no app_id or class; it's still the focused window."""
    sway.tiled = [_con(7, "firefox"), _con(8, focused=True)]
    assert window_actions.run(close(), CHAT_WINDOW, False) is True
    assert sway.commands == ["[con_id=8] kill"]


def test_close_firefox_on_sway_leaves_the_flatpak_copys_window_alone(sway, apps, actions_on,
                                                                     flatpaks):
    sway.tiled = [_con(7, "firefox", pid=200), _con(8, "firefox", pid=100)]
    sway.focus = [7, 8]
    flatpaks[200] = "org.mozilla.firefox"
    assert window_actions.run(close("firefox"), CHAT_WINDOW, False) is True
    assert sway.commands == ["[con_id=8] kill"]


def test_maximize_on_sway_is_full_screen_and_restore_takes_it_back(sway, apps, actions_on):
    sway.tiled = [_con(7, "firefox"), _con(8, "foot", focused=True)]
    assert window_actions.run(WindowRequest("maximize"), CHAT_WINDOW, False) is True
    request = WindowRequest("restore", OpenRequest("firefox"))
    assert window_actions.run(request, CHAT_WINDOW, False) is True
    assert sway.commands == ["[con_id=8] fullscreen enable", "[con_id=7] focus",
                             "[con_id=7] fullscreen disable"]


def test_minimize_on_sway_says_it_cant(sway, actions_on):
    sway.tiled = [_con(8, "foot", focused=True)]
    assert window_actions.run(WindowRequest("minimize"), CHAT_WINDOW, False) is False
    assert actions_on == ["Can't minimize here"] and sway.commands == []


def test_switch_to_firefox_on_sway_focuses_it(sway, apps, actions_on):
    sway.floating = [{**_con(7, "firefox"), "type": "floating_con"}]
    request = WindowRequest("switch", OpenRequest("firefox"))
    assert window_actions.run(request, CHAT_WINDOW, False) is True
    assert sway.commands == ["[con_id=7] focus"]


def test_switch_to_an_app_not_open_on_sway_says_so(sway, apps, actions_on):
    sway.tiled = [_con(8, "foot")]
    request = WindowRequest("switch", OpenRequest("firefox"))
    assert window_actions.run(request, CHAT_WINDOW, False) is False
    assert actions_on == ["Firefox isn't open"] and sway.commands == []


def test_sway_refusing_says_it_said_no(sway, apps, actions_on):
    sway.tiled = [_con(7, "firefox")]
    sway.refuse = True
    assert window_actions.run(close("firefox"), CHAT_WINDOW, False) is False
    assert actions_on == ["The desktop said no"]


def test_desktops_on_sway_go_by_number(sway, actions_on):
    sway.workspace = 2
    assert desktop("desktop", 5) is True and desktop("next desktop") is True
    assert desktop("previous desktop") is True
    assert sway.commands == ["workspace number 5", "workspace number 3", "workspace number 1"]
    sway.workspace = 1
    assert desktop("previous desktop") is False
    assert actions_on == ["No desktop that way"]


def test_move_window_to_a_desktop_or_screen_on_sway(sway, actions_on):
    sway.tiled = [_con(8, "foot", focused=True)]
    assert desktop("to desktop", 4) is True
    assert desktop("to next screen") is False
    sway.outputs.append({"name": "HDMI-A-1", "active": True})
    assert desktop("to next screen") is True
    assert sway.commands == ["[con_id=8] move container to workspace number 4",
                             '[con_id=8] move container to output "HDMI-A-1"']
    assert actions_on == ["There's only one screen"]


def test_center_on_sway_needs_a_floating_window(sway, actions_on):
    sway.tiled = [_con(8, "foot", focused=True)]
    assert desktop("center") is False
    assert actions_on == ["Only a floating window can be centered"]
    sway.tiled, sway.floating = [], [{**_con(8, "foot", focused=True), "type": "floating_con"}]
    assert desktop("center") is True
    assert sway.commands == ["[con_id=8] move position center"]


def test_snap_on_sway_says_it_cant(sway, actions_on):
    sway.tiled = [_con(8, "foot", focused=True)]
    assert desktop("snap left") is False
    assert actions_on == ["Can't move windows on this desktop"] and sway.commands == []


def test_i3_on_x11_is_asked_as_an_x11_window_manager(monkeypatch):
    """i3 has an IPC socket too, but its windows are X11's: asked as X11's
    even when a Sway socket is set as well."""
    set_desktop(monkeypatch, "i3", "x11")
    monkeypatch.setenv("SWAYSOCK", "/nonexistent/sway.sock")
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    monkeypatch.setenv("I3SOCK", "/nonexistent/i3.sock")
    asked = []
    monkeypatch.setattr(app_focus.x11_activate, "activate",
                        lambda desktop_file, names: asked.append(desktop_file) or True)
    assert app_focus.bring_forward(FIREFOX, 1.0, False) is True
    assert asked == ["firefox"]


# --- Which compositor ------------------------------------------------------------------

@pytest.mark.parametrize("current, expected", [("sway", "sway"), ("Hyprland", "hyprland"),
                                               ("", "hyprland")])
def test_a_session_with_both_compositors_variables_goes_by_the_session_named(
        current, expected):
    """Sway started from a terminal in Hyprland (or the other way round)
    inherits the other's variable too."""
    env = {"HYPRLAND_INSTANCE_SIGNATURE": "sig", "SWAYSOCK": "/run/user/1000/sway.sock",
           "XDG_CURRENT_DESKTOP": current}
    assert compositor_ipc.session_compositor(env) == expected


def test_a_flatpaks_process_is_known_by_its_systemd_scope(tmp_path):
    for pid, cgroup in ((100, "0::/user.slice/user-1000.slice/user@1000.service/app.slice/"
                              "app-org.kde.konsole-4242.scope\n"),
                        (200, "0::/user.slice/user-1000.slice/user@1000.service/app.slice/"
                              "app-flatpak-org.mozilla.firefox-3851.scope\n")):
        (tmp_path / str(pid)).mkdir()
        (tmp_path / str(pid) / "cgroup").write_text(cgroup)
    assert running_programs.flatpak_app(100, str(tmp_path)) is None
    assert running_programs.flatpak_app(200, str(tmp_path)) == "org.mozilla.firefox"
    assert running_programs.flatpak_app(300, str(tmp_path)) is None
