"""Asking a compositor a question over its local socket: Sway's and i3's IPC,
Hyprland's command socket and niri's; session_compositor says which of
them this session runs. compositor_focus asks them which
window has focus and where it is, keyboard_layout which layout is on,
sway_config what Sway's config says, hyprland_windows and sway_windows ask
them to close, focus or move a window, and tiling_hotkeys has them hold the
dictation keys back from apps.

Each question is one short connection with a short timeout: Hyprland serves
its socket synchronously and freezes the desktop while a connection stays
open, and these answer in about a millisecond anyway. Events are the
exception, a connection that stays open on a thread of its own: Hyprland
sends them on a second socket that holds nothing up.
"""
import json
import os
import socket
import struct

from tuxtalk.single_instance import session_runtime_dir

TIMEOUT = 0.25      # seconds

_I3_MAGIC = b"i3-ipc"
I3_RUN_COMMAND = 0
I3_GET_WORKSPACES = 1
I3_SUBSCRIBE = 2
I3_GET_OUTPUTS = 3
I3_GET_TREE = 4
I3_GET_VERSION = 7
I3_GET_CONFIG = 9
I3_GET_INPUTS = 100


def session_compositor(env=None) -> str | None:
    """Which compositor's socket this session's programs reach: "hyprland",
    "sway", "i3" or None. Each sets its variable for what it starts, so one
    started from inside the other's session has both: XDG_CURRENT_DESKTOP,
    which the session names, decides then, and Hyprland when it names
    neither."""
    env = os.environ if env is None else env
    hyprland = bool(env.get("HYPRLAND_INSTANCE_SIGNATURE"))
    other = "sway" if env.get("SWAYSOCK") else "i3" if env.get("I3SOCK") else None
    if hyprland and other:
        return other if other in env.get("XDG_CURRENT_DESKTOP", "").casefold().split(":") \
            else "hyprland"
    return "hyprland" if hyprland else other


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


class Refused(RuntimeError):
    """A compositor said no to a command, with its reason: it answered, so
    unlike a timeout nothing was done."""


def sway_command(path, command: str) -> None:
    """Have the Sway on the IPC socket at *path* run *command*. Raises
    Refused, with Sway's reason, when it refuses."""
    refused = [r.get("error", "") for r in i3_request(path, I3_RUN_COMMAND, command.encode())
               if not r.get("success")]
    if refused:
        raise Refused(f"Sway refused {command!r}: {'; '.join(refused)}")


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
