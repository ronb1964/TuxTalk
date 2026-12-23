"""Windows and desktops on Hyprland, for the voice commands "close Firefox",
"switch to Firefox", "maximize window", "switch to desktop two", "move window
to desktop three" and the rest, and for "open Firefox" with it already open.

TuxTalk asks Hyprland over its command socket, as hyprctl does
(compositor_ipc): j/clients lists the windows, the app's used last first,
and a dispatch acts on one by its address. Hyprland 0.55 brought a Lua
config, and from 0.57 a dispatch is Lua only
(hl.dsp.window.close({ window = "address:0x..." })); older ones, and 0.55 and
0.56 with a hyprland.conf, take the old words (closewindow address:0x...).
Each is sent in Lua first and, refused, in the old words: each refuses the
other's without doing anything.

Closing is the window's own close request, so an app with unsaved work asks
to save; never killwindow. Maximize is Hyprland's own maximize (gaps and bar
kept); the old words have only a toggle for it, so the window's state is read
first. Desktops are workspaces, numbered and made when first gone to, so every
number exists; next and previous go one number up or down.

What Hyprland and Sway do alike, and what neither can do (minimize, snap,
show the desktop, the overview), is in tiling_windows. A tiled window has no
place of its own to centre in ("tiled").
"""
import json
import os

from tuxtalk.commands.command_phrases import numbered_desktop_after
from tuxtalk.desktop.compositor_ipc import Refused, hyprland_request, hyprland_text
from tuxtalk.desktop.tiling_windows import is_apps

# j/clients' "fullscreen", a set of bits: 1 maximized, 2 full screen, 3 both
# (older Hyprlands), which shows full screen; each bit's mode in Lua and in
# the old words' toggle.
_MAXIMIZED, _FULL_SCREEN = 1, 2
_MODES = {_MAXIMIZED: ("maximized", "fullscreen 1"), _FULL_SCREEN: ("fullscreen", "fullscreen 0")}


def _signature() -> str:
    return os.environ["HYPRLAND_INSTANCE_SIGNATURE"]


def _ask(question: bytes):
    """Hyprland's JSON answer to *question* (b"j/clients"...)."""
    return hyprland_request(_signature(), question)


def _lua(dispatcher: str, **fields) -> str:
    """hl.dsp.*dispatcher*({ field = value, ... }) in Lua. Every string goes in
    quoted: JSON's escapes for a quote and a backslash are Lua's too."""
    def value(v):
        return ("true" if v else "false") if isinstance(v, bool) else json.dumps(str(v))
    table = ", ".join(f"{key} = {value(v)}" for key, v in fields.items())
    return f"hl.dsp.{dispatcher}({{ {table} }})"


def _dispatch(lua: str, old_words: str) -> None:
    """Have Hyprland do *lua*, or *old_words* where it takes no Lua. Raises
    Refused, with Hyprland's reply, when it takes neither."""
    replies = []
    for command in (lua, old_words):
        reply = hyprland_text(_signature(), f"dispatch {command}".encode())
        if reply == "ok":
            return
        replies.append(reply)
    raise Refused(f"Hyprland refused the dispatch: {' / '.join(replies)}")


def _window(client: dict) -> str:
    """Hyprland's selector for the window *client* (from j/clients or
    j/activewindow): its address, which no other window has."""
    return f"address:{client['address']}"


# --- Windows -------------------------------------------------------------------------

def _classes(client: dict) -> set:
    """*client*'s class and the one it started with, without case."""
    return {name.casefold() for name in (client.get("class"), client.get("initialClass"))
            if name}


def targets(desktop_file: str, names, every: bool, window: str | None = None) -> list:
    """The windows to act on: with no *desktop_file* and no *names*, the one
    whose address is *window*, else the focused one; else the app's used
    last, or all of them with *every*."""
    if not desktop_file and not names:
        if window:
            return [c for c in _ask(b"j/clients") if c.get("address") == window]
        active = _ask(b"j/activewindow")
        return [active] if active.get("address") else []
    clients = sorted((c for c in _ask(b"j/clients") if c.get("mapped", True)),
                     key=lambda c: c.get("focusHistoryID", 0))
    found = [c for c in clients
             if is_apps(_classes(c), c.get("pid"), desktop_file, frozenset(names))]
    return found if every else found[:1]


def focus(client: dict) -> None:
    _dispatch(_lua("focus", window=_window(client)),
              f"focuswindow {_window(client)}")


def _set_maximized(client: dict, maximized: bool) -> None:
    """Maximize *client*, which has the focus, or put it back from maximized
    or full screen. Hyprland's fullscreen is a set of those two bits, so a
    window can be both (3); full screen is the one taken back first. Such a
    window shows full screen, so it isn't maximized yet: maximizing it is
    what the old words' toggle does too, going by what shows."""
    state = client.get("fullscreen") or 0
    if (state == _MAXIMIZED) if maximized else not state:
        return
    full = not maximized and state & _FULL_SCREEN
    mode, old_words = _MODES[_FULL_SCREEN if full else _MAXIMIZED]
    _dispatch(_lua("window.fullscreen", window=_window(client), mode=mode,
                   action="set" if maximized else "unset"),
              old_words)


def do(action: str, client: dict) -> None:
    """Close *client* ("close"), maximize it ("maximize") or put it back
    ("unmaximize", "restore"). Raises RuntimeError when Hyprland refuses,
    OSError when it can't be reached."""
    if action == "close":
        _dispatch(_lua("window.close", window=_window(client)),
                  f"closewindow {_window(client)}")
        return
    _set_maximized(client, action == "maximize")


# --- Desktops ------------------------------------------------------------------------

def go_to(workspace: int) -> str:
    _dispatch(_lua("focus", workspace=workspace), f"workspace {workspace}")
    return "done"


def _send_to(client: dict, workspace: int) -> str:
    """Move *client* to *workspace*, staying on the one shown, as the other
    desktops do."""
    _dispatch(_lua("window.move", window=_window(client), workspace=workspace,
                   follow=False),
              f"movetoworkspacesilent {workspace},{_window(client)}")
    return "done"


def _to_next_screen(client: dict) -> str:
    """Move *client* to the monitor after its own, the first after the last."""
    monitors = sorted(_ask(b"j/monitors"), key=lambda m: m.get("id", 0))
    if len(monitors) < 2:
        return "one_screen"
    ids = [m.get("id") for m in monitors]
    here = ids.index(client.get("monitor")) if client.get("monitor") in ids else 0
    name = monitors[(here + 1) % len(monitors)]["name"]
    _dispatch(_lua("window.move", window=_window(client), monitor=name),
              f"movewindow mon:{name}")
    return "done"


def on_window(action: str, number: int | None) -> str:
    """The commands for the focused window: centre it, or move it to a
    workspace or the next monitor."""
    client = _ask(b"j/activewindow")
    if not client.get("address"):
        return "no_window"
    if action == "center":
        if not client.get("floating"):
            return "tiled"
        _dispatch(_lua("window.center", window=_window(client)), "centerwindow")
        return "done"
    if action == "to next screen":
        return _to_next_screen(client)
    if action == "to desktop":
        return _send_to(client, number) if number is not None else "unknown"
    target = numbered_desktop_after((client.get("workspace") or {}).get("id", 0), action)
    return "edge" if target is None else _send_to(client, target)


def workspace_number() -> int:
    """The number of the workspace shown; a named workspace's id is below 1,
    with no number to step from."""
    return _ask(b"j/activeworkspace").get("id", 0)
