"""Asking a compositor a question over its local socket: Sway's and i3's IPC,
Hyprland's command socket and niri's. compositor_focus asks them which
window has focus and where it is, keyboard_layout which layout is on,
hyprland_windows and sway_windows ask them to close, focus or move a window,
and tiling_hotkeys has them hold the dictation keys back from apps.

Each question is one short connection with a short timeout: Hyprland serves
its socket synchronously and freezes the desktop while a connection stays
open, and these answer in about a millisecond anyway. Events are the
exception, a connection that stays open on a thread of its own: Hyprland
sends them on a second socket that holds nothing up.
"""
import glob
import json
import os
import re
import socket
import struct

from . import desktop_detect
from .single_instance import session_runtime_dir

TIMEOUT = 0.25      # seconds

_I3_MAGIC = b"i3-ipc"
I3_RUN_COMMAND = 0
I3_GET_WORKSPACES = 1
I3_SUBSCRIBE = 2
I3_GET_OUTPUTS = 3
I3_GET_TREE = 4
I3_GET_CONFIG = 9
I3_GET_INPUTS = 100


def exchange(path, request, read_reply):
    """Connect to *path*, send *request*, return read_reply(sock); always closes."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(TIMEOUT)
        sock.connect(path)
        sock.sendall(request)
        return read_reply(sock)


def _recv_exact(sock, n):
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError("the compositor hung up mid-reply")
        data += chunk
    return data


def _recv_until_closed(sock):
    chunks = []
    while chunk := sock.recv(65536):
        chunks.append(chunk)
    return b"".join(chunks)


def _recv_line(sock):
    """One line of reply, newline included; less if the compositor hangs up."""
    data = b""
    while not data.endswith(b"\n"):
        chunk = sock.recv(65536)
        if not chunk:
            break
        data += chunk
    return data


def _i3_reply(sock):
    head = _recv_exact(sock, 14)
    if head[:6] != _I3_MAGIC:
        raise ValueError("not an i3 IPC reply")
    length, _kind = struct.unpack("<II", head[6:])
    return json.loads(_recv_exact(sock, length))


def niri_request(path, request):
    """niri's JSON answer to *request* (b'"FocusedWindow"', a JSON value) on
    its socket at *path*; each goes on one line, both ways."""
    return json.loads(exchange(path, request + b"\n", _recv_line))


def i3_request(path, kind, payload=b""):
    """Sway's or i3's answer to message *kind* (I3_GET_TREE...) with
    *payload* (a command, for I3_RUN_COMMAND) on the IPC socket at *path*,
    decoded from its JSON."""
    return exchange(path, _I3_MAGIC + struct.pack("<II", len(payload), kind) + payload,
                    _i3_reply)


def i3_events(path, kinds):
    """Sway's or i3's events of *kinds* (["workspace"]) on the IPC socket at
    *path*, each decoded from its JSON, as they come, until the socket
    closes (ConnectionError). For a thread of its own: it waits for them."""
    payload = json.dumps(kinds).encode()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(TIMEOUT)
        sock.connect(path)
        sock.sendall(_I3_MAGIC + struct.pack("<II", len(payload), I3_SUBSCRIBE) + payload)
        if not _i3_reply(sock).get("success"):
            raise ConnectionError(f"the compositor refused to send {kinds} events")
        sock.settimeout(None)
        while True:
            yield _i3_reply(sock)


def hyprland_socket(signature):
    """The command socket of the Hyprland session *signature*."""
    return os.path.join(session_runtime_dir(), "hypr", signature, ".socket.sock")


def hyprland_request(signature, request):
    """Hyprland's JSON answer to *request* (b"j/activewindow", as hyprctl
    sends it); Hyprland replies and hangs up. {} for an empty reply."""
    return json.loads(exchange(hyprland_socket(signature), request, _recv_until_closed)
                      or b"{}")


def hyprland_text(signature, request):
    """Hyprland's plain answer to *request* (b"dispatch ..."): "ok", or what
    went wrong."""
    reply = exchange(hyprland_socket(signature), request, _recv_until_closed)
    return reply.decode(errors="replace").strip()


def hyprland_events(signature):
    """The event lines ("configreloaded>>") of the Hyprland session
    *signature*, as they come, until it closes its event socket. For a
    thread of its own: it waits for them."""
    path = os.path.join(os.path.dirname(hyprland_socket(signature)), ".socket2.sock")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.connect(path)
        with sock.makefile("r", encoding="utf-8", errors="replace") as lines:
            for line in lines:
                yield line.rstrip("\n")


_SWAY_SET = re.compile(r"^[ \t]*set[ \t]+(\$\S+)[ \t]+(.*?)[ \t]*$", re.MULTILINE)
_SWAY_INCLUDE = re.compile(r"^[ \t]*include[ \t]+(.+?)[ \t]*$", re.MULTILINE)
_SWAY_MOST_FILES = 50       # a config including itself, or a glob gone wide


def _with_variables(text, defined_in):
    """*text* with the $variables set in *defined_in* filled in, the longest
    names first, so $mod doesn't eat into $modkey."""
    variables = dict(_SWAY_SET.findall(defined_in))
    for name in sorted(variables, key=len, reverse=True):
        text = text.replace(name, variables[name])
    return text


def _read_text(path) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ""


def sway_config(path) -> str:
    """The config of the Sway on the IPC socket at *path* as it loaded it,
    with the files it includes, and the $variables filled in. An include's
    relative path is taken from Sway's folder in the user's config, where
    Sway finds a user's own config. Raises OSError when Sway can't be asked."""
    texts = [i3_request(path, I3_GET_CONFIG).get("config", "")]
    folder = os.path.join(desktop_detect.config_home(), "sway")
    seen = set()
    for text in texts:              # grows as included files are read
        for pattern in _SWAY_INCLUDE.findall(_with_variables(text, "\n".join(texts))):
            pattern = os.path.expanduser(os.path.expandvars(pattern.strip("'\"")))
            for found in sorted(glob.glob(os.path.join(folder, pattern))):
                if found not in seen and len(texts) < _SWAY_MOST_FILES:
                    seen.add(found)
                    texts.append(_read_text(found))
    whole = "\n".join(texts)
    return _with_variables(whole, whole)
