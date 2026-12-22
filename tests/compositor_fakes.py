"""Stand-ins for Hyprland and Sway on real Unix sockets, each speaking its
compositor's protocol (Hyprland's command and event sockets, Sway's i3 IPC)
and recording what it was asked: the window commands' tests and the held
hotkeys' use them, and nothing reaches the real desktop.

The fixtures hyprland and sway put one in place of the desktop for a test.
"""
import json
import os
import re
import shutil
import socket
import struct
import tempfile
import threading

import pytest

from desktop_fakes import set_desktop
from tuxtalk.desktop import compositor_ipc, sway_config


def _patient(monkeypatch):
    """A longer wait for the stand-in's answer than the real 0.25 s: on a
    busy CI runner its thread has taken longer to answer, and the question
    timed out (tests/shortcuts/test_tiling_hotkeys.py, 2026-12-21)."""
    monkeypatch.setattr(compositor_ipc, "TIMEOUT", 5)


@pytest.fixture
def short_dir():
    """A folder with a short path: a Unix socket's path may be 107 bytes at most."""
    folder = tempfile.mkdtemp(prefix="tt-")
    yield folder
    shutil.rmtree(folder)


class _Server:
    """A stand-in compositor answering every connection on *path* with
    handle(request bytes) -> reply bytes, read by *read*(conn), until stop().
    A connection kept() after its reply stays open for events (send_event).
    A request it can't answer is kept in *errors*, which the fixtures check,
    and its connection closed: the server goes on serving."""

    def __init__(self, path, read):
        self.path = str(path)
        self.read = read
        self.listeners = []
        self.errors = []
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
            try:
                request = self.read(conn)
                conn.sendall(self.handle(request))
            except Exception as e:     # a request the fake doesn't know: the test fails on it
                self.errors.append(repr(e))
                conn.close()
                continue
            if self.kept(request):
                self.listeners.append(conn)
            else:
                conn.close()

    def handle(self, request):
        raise NotImplementedError

    def kept(self, _request):
        return False

    def send_event(self, data):
        for conn in self.listeners:
            conn.sendall(data)

    def stop(self):
        # Closing alone doesn't wake a thread waiting in accept() on Linux.
        self.sock.shutdown(socket.SHUT_RDWR)
        self.sock.close()
        for conn in self.listeners:
            conn.close()


# --- Hyprland ------------------------------------------------------------------------

# Hyprland's modifier names and their bits in j/binds' "modmask".
_HYPRLAND_MASKS = {"SHIFT": 1, "CTRL": 4, "CONTROL": 4, "ALT": 8, "SUPER": 64}
# TuxTalk's binds as hyprland_hotkeys writes them: hl.bind("CTRL + space",
# function() end, { description = "..." }).
_LUA_BIND = re.compile(r'hl\.bind\("([^"]+)", function\(\) end, \{ description = "([^"]+)" \}\)')


class _HyprlandEvents(_Server):
    """Hyprland's event socket: every connection stays open and hears each
    event line."""

    def __init__(self, path):
        super().__init__(path, lambda conn: b"")

    def handle(self, _request):
        return b""

    def kept(self, _request):
        return True


class FakeHyprland(_Server):
    """Hyprland's command socket: j/ questions answered from its windows,
    monitors, workspace and binds; each dispatch recorded and answered "ok"
    when it's in the syntax this Hyprland takes: Lua (0.55 and newer) or,
    with *lua* False, the old words; every one refused with *refuse*.

    An eval runs TuxTalk's own Lua as Hyprland would: the binds it made
    before are removed and the new ones made, each with its modmask and key
    read from its key string as Hyprland reads it. With *lua_config* False
    (a hyprland.conf), eval is refused, as Hyprland refuses it; with
    *lua_error* set, the Lua runs and then fails with that message."""

    def __init__(self, path):
        super().__init__(path, lambda conn: conn.recv(65536))
        self.events = _HyprlandEvents(os.path.join(os.path.dirname(path), ".socket2.sock"))
        self.clients, self.active, self.lua, self.refuse = [], None, True, False
        self.monitors = [{"id": 0, "name": "DP-1"}]
        self.workspace = 1
        self.dispatched = []
        self.taken = []         # the dispatches answered "ok"
        self.lua_config = True
        self.binds = []         # j/binds; the user's, and those an eval made ("ours")
        self.evals = []
        self.lua_error = None

    def window(self, address, cls, history, **more):
        """Add a window of class *cls*; *history* 0 is the one used last."""
        self.clients.append({"address": address, "class": cls, "initialClass": cls,
                             "mapped": True, "focusHistoryID": history, "fullscreen": 0,
                             "floating": False, "monitor": 0,
                             "workspace": {"id": self.workspace}, **more})
        return self.clients[-1]

    def bind(self, keys, description="", ours=False):
        """A bind on *keys* ("SUPER + F8"), as j/binds lists it."""
        *mods, key = [k.strip() for k in keys.split("+")]
        self.binds.append({"modmask": sum(_HYPRLAND_MASKS[m.upper()] for m in mods),
                           "key": key, "description": description, "dispatcher": "exec",
                           "ours": ours})

    def held(self):
        """The keys TuxTalk's binds hold now, as (modmask, key)."""
        return sorted((b["modmask"], b["key"]) for b in self.binds if b["ours"])

    def reload(self):
        """Reload the config: every bind made at run time goes, and the
        event socket says so."""
        self.binds = [b for b in self.binds if not b["ours"]]
        self.events.send_event(b"configreloaded>>\n")

    def handle(self, request):
        text = request.decode()
        if text.startswith("dispatch "):
            command = text.removeprefix("dispatch ")
            self.dispatched.append(command)
            if self.refuse:
                return b"no such window"
            if command.startswith("hl.dsp.") != self.lua:
                return b"Invalid dispatcher"
            self.taken.append(command)
            return b"ok"
        if text.startswith("eval "):
            return self._eval(text.removeprefix("eval "))
        answers = {"j/clients": self.clients, "j/monitors": self.monitors,
                   "j/activeworkspace": {"id": self.workspace},
                   "j/activewindow": next((c for c in self.clients
                                           if c["address"] == self.active), {}),
                   "j/binds": [{k: v for k, v in b.items() if k != "ours"}
                               for b in self.binds]}
        return json.dumps(answers[text]).encode()

    def _eval(self, lua):
        self.evals.append(lua)
        if not self.lua_config:
            return b"eval is only supported with the lua config manager"
        if "b:remove()" in lua:
            self.binds = [b for b in self.binds if not b["ours"]]
        for keys, description in _LUA_BIND.findall(lua):
            self.bind(keys, description, ours=True)
        return self.lua_error.encode() if self.lua_error else b"ok"

    def stop(self):
        super().stop()
        self.events.stop()

    def done(self):
        """What was done: the dispatches this Hyprland took."""
        return self.taken


@pytest.fixture
def hyprland(monkeypatch, short_dir):
    _patient(monkeypatch)
    folder = f"{short_dir}/hypr/sig"
    os.makedirs(folder)
    set_desktop(monkeypatch, "Hyprland", "wayland")
    monkeypatch.setenv("XDG_RUNTIME_DIR", short_dir)
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "sig")
    fake = FakeHyprland(f"{folder}/.socket.sock")
    yield fake
    fake.stop()
    assert fake.errors == [] and fake.events.errors == []


# --- Sway ----------------------------------------------------------------------------

_RUN_COMMAND, _SUBSCRIBE, _GET_VERSION, _GET_CONFIG, _GET_INPUTS = 0, 2, 7, 9, 100
_WORKSPACE_EVENT = 0x80000000


def _recv_exact(conn, length):
    """*length* bytes from *conn*; a client gone before sending them all is
    an error, not a wait for ever."""
    data = b""
    while len(data) < length:
        chunk = conn.recv(length - len(data))
        if not chunk:
            raise ConnectionError(f"the client hung up after {len(data)} of {length} bytes")
        data += chunk
    return data


def _read_i3(conn):
    head = _recv_exact(conn, 14)
    assert head[:6] == b"i3-ipc"
    length, kind = struct.unpack("<II", head[6:])
    return kind, _recv_exact(conn, length)


def _i3_message(kind, reply):
    body = json.dumps(reply).encode()
    return b"i3-ipc" + struct.pack("<II", len(body), kind) + body


class FakeSway(_Server):
    """Sway's i3 IPC: GET_TREE from its windows, GET_WORKSPACES,
    GET_OUTPUTS, GET_VERSION (naming *config_file*, the config Sway started
    with: "" stands for one in $XDG_CONFIG_HOME/sway), GET_CONFIG (*config*)
    and GET_INPUTS (*inputs*), and each RUN_COMMAND recorded and answered as
    done. bindsym and unbindsym change the bindings of the mode the user is
    in (*mode*), or of the one named first ("mode default bindsym ..."), as
    Sway's would: one binding per key combo, and unbinding one that isn't
    there fails. *bindings* are the default mode's. A reload makes them the
    config's bindsym lines again, and subscribers hear it."""

    def __init__(self, path):
        super().__init__(path, _read_i3)
        self.tiled, self.floating, self.focus = [], [], []
        self.outputs = [{"name": "DP-1", "active": True}]
        self.workspace = 1
        self.commands = []
        self.refuse = False
        self.config = ""
        self.config_file = ""
        self.inputs = []
        self.bindings = {}          # key combo -> command, in the default mode
        self.modes = {"default": self.bindings}
        self.mode = "default"

    def handle(self, request):
        kind, payload = request
        if kind == _RUN_COMMAND:
            command = payload.decode()
            self.commands.append(command)
            reply = [{"success": False, "error": "No matching node"} if self.refuse
                     else self._run(command)]
        elif kind == _SUBSCRIBE:
            reply = {"success": True}
        else:
            reply = {1: [{"num": self.workspace, "focused": True, "output": "DP-1"}],
                     3: self.outputs, 4: self._tree(), _GET_CONFIG: {"config": self.config},
                     _GET_VERSION: {"major": 1, "minor": 11,
                                    "loaded_config_file_name": self.config_file},
                     _GET_INPUTS: self.inputs}[kind]
        return _i3_message(kind, reply)

    def _run(self, command):
        words = command.split()
        bindings = self.modes[self.mode]
        if words[0] == "mode":
            bindings, words = self.modes.setdefault(words[1], {}), words[2:]
        if words[0] == "bindsym":
            combo, *rest = [w for w in words[1:] if not w.startswith("--")]
            bindings[combo] = " ".join(rest)
        elif words[0] == "unbindsym":
            if bindings.pop(words[1], None) is None:
                return {"success": False, "error": f"Could not find binding `{words[1]}`"}
        return {"success": True}

    def kept(self, request):
        return request[0] == _SUBSCRIBE

    def reload(self):
        """Reload the config: every binding made at run time goes, the
        config's own (its top-level bindsym lines) are made again, and
        subscribers to workspace events hear "reload"."""
        for mode in self.modes.values():
            mode.clear()
        self.mode = "default"
        for line in self.config.splitlines():
            if line.split()[:1] == ["bindsym"]:
                self._run(line)
        self.send_event(_i3_message(_WORKSPACE_EVENT, {"change": "reload", "current": None}))

    def _tree(self):
        workspace = {"type": "workspace", "id": 10, "num": self.workspace,
                     "nodes": self.tiled, "floating_nodes": self.floating, "focus": self.focus}
        output = {"type": "output", "id": 2, "nodes": [workspace], "floating_nodes": [],
                  "focus": [10]}
        return {"type": "root", "id": 1, "nodes": [output], "floating_nodes": [], "focus": [2]}


@pytest.fixture
def sway(monkeypatch, short_dir):
    _patient(monkeypatch)
    set_desktop(monkeypatch, "sway", "wayland")
    monkeypatch.setenv("XDG_RUNTIME_DIR", short_dir)
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    path = f"{short_dir}/sway.sock"
    monkeypatch.setenv("SWAYSOCK", path)
    monkeypatch.setattr(sway_config, "_loaded_configs", {})     # each test's own Sway
    fake = FakeSway(path)
    yield fake
    fake.stop()
    assert fake.errors == []
