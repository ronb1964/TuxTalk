"""Window and desktop voice commands on Hyprland and Sway: "close Firefox",
"switch to Firefox", "maximize window", "switch to desktop three", "move
window to desktop two" and the rest are done over each compositor's own
socket; what a tiling compositor has no way to do (minimize, snap, show
desktop, the overview) gets the "can't here" note.

Each compositor is a stand-in on a real Unix socket that speaks its
protocol (Hyprland's command socket, Sway's i3 IPC) and records what it was
asked: nothing here reaches the real desktop.
"""
import json
import logging
import os
import shutil
import socket
import struct
import tempfile
import threading

import pytest

from conftest import CHAT_WINDOW
from desktop_fakes import set_desktop
from tuxtalk import app_finder, app_focus, desktop_actions, window_actions
from tuxtalk.app_commands import OpenRequest
from tuxtalk.app_finder import AppEntry
from tuxtalk.command_phrases import DesktopRequest, WindowRequest

FIREFOX = AppEntry("firefox.desktop", "Firefox", "Firefox", "Web Browser", "firefox", "")
KWRITE = AppEntry("org.kde.kwrite.desktop", "KWrite", "KWrite", "Text Editor", "kwrite", "")


@pytest.fixture
def apps(monkeypatch):
    """Firefox and KWrite in the menu, and no default apps."""
    monkeypatch.setattr(app_finder, "installed_apps", lambda: [FIREFOX, KWRITE])
    monkeypatch.setattr(app_finder, "default_apps", lambda: {})


@pytest.fixture
def short_dir():
    """A folder with a short path: a Unix socket's path may be 107 bytes at most."""
    folder = tempfile.mkdtemp(prefix="tt-")
    yield folder
    shutil.rmtree(folder)


class _Server:
    """A stand-in compositor answering every connection on *path* with
    handle(request bytes) -> reply bytes, read by *read*(conn), until stop()."""

    def __init__(self, path, read):
        self.read = read
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(str(path))
        self.sock.listen(8)
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:         # stop() closed the socket
                return
            with conn:
                conn.sendall(self.handle(self.read(conn)))

    def stop(self):
        self.sock.close()


# --- Hyprland ------------------------------------------------------------------------

class FakeHyprland(_Server):
    """Hyprland's command socket: j/ questions answered from its windows,
    monitors and workspace, and each dispatch recorded and answered "ok" when
    it's in the syntax this Hyprland takes: Lua (0.55 and newer) or, with
    *lua* False, the old words; every one refused with *refuse*."""

    def __init__(self, path):
        super().__init__(path, lambda conn: conn.recv(4096))
        self.clients, self.active, self.lua, self.refuse = [], None, True, False
        self.monitors = [{"id": 0, "name": "DP-1"}]
        self.workspace = 1
        self.dispatched = []

    def window(self, address, cls, history, **more):
        """Add a window of class *cls*; *history* 0 is the one used last."""
        self.clients.append({"address": address, "class": cls, "initialClass": cls,
                             "mapped": True, "focusHistoryID": history, "fullscreen": 0,
                             "floating": False, "monitor": 0,
                             "workspace": {"id": self.workspace}, **more})
        return self.clients[-1]

    def handle(self, request):
        text = request.decode()
        if text.startswith("dispatch "):
            command = text.removeprefix("dispatch ")
            self.dispatched.append(command)
            if self.refuse:
                return b"no such window"
            return b"ok" if command.startswith("hl.dsp.") == self.lua else b"Invalid dispatcher"
        answers = {"j/clients": self.clients, "j/monitors": self.monitors,
                   "j/activeworkspace": {"id": self.workspace},
                   "j/activewindow": next((c for c in self.clients
                                           if c["address"] == self.active), {})}
        return json.dumps(answers[text]).encode()

    def done(self):
        """What was done: the dispatches this Hyprland took."""
        return [d for d in self.dispatched if d.startswith("hl.dsp.") == self.lua]


@pytest.fixture
def hyprland(monkeypatch, short_dir):
    folder = f"{short_dir}/hypr/sig"
    os.makedirs(folder)
    set_desktop(monkeypatch, "Hyprland", "wayland")
    monkeypatch.setenv("XDG_RUNTIME_DIR", short_dir)
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "sig")
    fake = FakeHyprland(f"{folder}/.socket.sock")
    yield fake
    fake.stop()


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
    assert actions_on == ["Can't minimize or maximize here"] and hyprland.dispatched == []


def test_maximize_firefox_on_hyprland_brings_it_forward_maximized(hyprland, apps, actions_on):
    hyprland.window("0xa1", "firefox", 1)
    request = WindowRequest("maximize", OpenRequest("firefox"))
    assert window_actions.run(request, CHAT_WINDOW, False) is True
    assert hyprland.done() == [
        'hl.dsp.focus({ window = "address:0xa1" })',
        'hl.dsp.window.fullscreen({ window = "address:0xa1", mode = "maximized", '
        'action = "set" })']


def test_an_older_hyprland_toggles_maximize_only_when_it_changes(hyprland, actions_on):
    """The old words have only a toggle: a window already maximized is left so."""
    hyprland.lua = False
    hyprland.window("0xa1", "foot", 0, fullscreen=1)
    hyprland.active = "0xa1"
    assert window_actions.run(WindowRequest("maximize"), CHAT_WINDOW, False) is True
    assert window_actions.run(WindowRequest("unmaximize"), CHAT_WINDOW, False) is True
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


def test_hyprland_refusing_says_the_desktop_didnt_answer(hyprland, apps, actions_on, caplog):
    hyprland.window("0xa1", "firefox", 0)
    hyprland.refuse = True
    with caplog.at_level(logging.INFO, logger="tuxtalk"):
        assert window_actions.run(close("firefox"), CHAT_WINDOW, False) is False
    assert actions_on == ["The desktop didn't answer"]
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
    assert hyprland.dispatched[0] == (
        'hl.dsp.window.move({ window = "address:0xa1", workspace = "2", follow = false })')
    assert hyprland.done() == ["movetoworkspacesilent 2,address:0xa1"]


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

def _read_i3(conn):
    head = conn.recv(14)
    assert head[:6] == b"i3-ipc"
    length, kind = struct.unpack("<II", head[6:])
    payload = b""
    while len(payload) < length:
        payload += conn.recv(length - len(payload))
    return kind, payload


def _con(con_id, app_id=None, x11_class=None, **more):
    return {"type": "con", "id": con_id, "app_id": app_id, "focused": False,
            "window_properties": {"class": x11_class} if x11_class else None,
            "nodes": [], "floating_nodes": [], **more}


class FakeSway(_Server):
    """Sway's i3 IPC: GET_TREE from its windows, GET_WORKSPACES and
    GET_OUTPUTS, and each RUN_COMMAND recorded and answered as done."""

    def __init__(self, path):
        super().__init__(path, _read_i3)
        self.tiled, self.floating, self.focus = [], [], []
        self.outputs = [{"name": "DP-1", "active": True}]
        self.workspace = 1
        self.commands = []
        self.refuse = False

    def handle(self, request):
        kind, payload = request
        if kind == 0:
            self.commands.append(payload.decode())
            reply = [{"success": False, "error": "No matching node"} if self.refuse
                     else {"success": True}]
        else:
            reply = {1: [{"num": self.workspace, "focused": True, "output": "DP-1"}],
                     3: self.outputs, 4: self._tree()}[kind]
        body = json.dumps(reply).encode()
        return b"i3-ipc" + struct.pack("<II", len(body), kind) + body

    def _tree(self):
        workspace = {"type": "workspace", "id": 10, "num": self.workspace,
                     "nodes": self.tiled, "floating_nodes": self.floating, "focus": self.focus}
        output = {"type": "output", "id": 2, "nodes": [workspace], "floating_nodes": [],
                  "focus": [10]}
        return {"type": "root", "id": 1, "nodes": [output], "floating_nodes": [], "focus": [2]}


@pytest.fixture
def sway(monkeypatch, short_dir):
    set_desktop(monkeypatch, "sway", "wayland")
    path = f"{short_dir}/sway.sock"
    monkeypatch.setenv("SWAYSOCK", path)
    fake = FakeSway(path)
    yield fake
    fake.stop()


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
    assert actions_on == ["Can't minimize or maximize here"] and sway.commands == []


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


def test_sway_refusing_says_the_desktop_didnt_answer(sway, apps, actions_on):
    sway.tiled = [_con(7, "firefox")]
    sway.refuse = True
    assert window_actions.run(close("firefox"), CHAT_WINDOW, False) is False
    assert actions_on == ["The desktop didn't answer"]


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
    """i3 has an IPC socket too, but its windows are X11's."""
    monkeypatch.setenv("I3SOCK", "/nonexistent/i3.sock")
    assert app_focus.tiling_compositor() is None
