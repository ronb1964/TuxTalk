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

Hyprland tiles, so minimizing, showing the desktop, the overview and
snapping have nothing to do here: None, which the callers turn into the
"can't here" note. A tiled window has no place of its own to centre in
("tiled").
"""
import json
import os

from .command_phrases import DESKTOP_STEPS, FRONT_WINDOW_ACTIONS, numbered_desktop_after
from .compositor_ipc import hyprland_request, hyprland_text

# j/clients' "fullscreen", a set of bits: 1 maximized, 2 full screen, 3 both
# (older Hyprlands), which shows full screen; each bit's mode in Lua and in
# the old words' toggle.
_MAXIMIZED, _FULL_SCREEN = 1, 2
_MODES = {_MAXIMIZED: ("maximized", "fullscreen 1"), _FULL_SCREEN: ("fullscreen", "fullscreen 0")}
# What a tiling compositor has no way to do; the snaps go with them.
_NOT_HERE = ("show desktop", "overview")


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
    RuntimeError, with Hyprland's reply, when it takes neither."""
    replies = []
    for command in (lua, old_words):
        reply = hyprland_text(_signature(), f"dispatch {command}".encode())
        if reply == "ok":
            return
        replies.append(reply)
    raise RuntimeError(f"Hyprland refused the dispatch: {' / '.join(replies)}")


def _window(client: dict) -> str:
    """Hyprland's selector for the window *client* (from j/clients or
    j/activewindow): its address, which no other window has."""
    return f"address:{client['address']}"


# --- Windows -------------------------------------------------------------------------

def _is_apps(client: dict, desktop_file: str, names) -> bool:
    """Whether *client* is the app's: its class, or the one it started with,
    is the menu entry (a Wayland app's id) or one of *names*."""
    classes = {(client.get(key) or "").casefold() for key in ("class", "initialClass")}
    return desktop_file.casefold() in classes or bool(classes & names)


def _targets(desktop_file: str, names, every: bool) -> list:
    """The windows to act on: with no *desktop_file* and no *names*, the
    focused one; else the app's used last, or all of them with *every*."""
    if not desktop_file and not names:
        active = _ask(b"j/activewindow")
        return [active] if active.get("address") else []
    clients = sorted((c for c in _ask(b"j/clients") if c.get("mapped", True)),
                     key=lambda c: c.get("focusHistoryID", 0))
    found = [c for c in clients if _is_apps(c, desktop_file, frozenset(names))]
    return found if every else found[:1]


def _focus(client: dict) -> None:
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


def _do(action: str, client: dict, named: bool) -> None:
    """Do *action* to *client*. Maximizing a *named* app's window and
    restoring one also bring it forward, as on the other desktops."""
    if action == "close":
        _dispatch(_lua("window.close", window=_window(client)),
                  f"closewindow {_window(client)}")
        return
    if action == "restore" or (action == "maximize" and named):
        _focus(client)
    _set_maximized(client, action == "maximize")


def act(action: str, desktop_file: str, names, every: bool) -> bool | None:
    """Do *action* ("close", "maximize", "unmaximize" or "restore"; "find"
    only looks) to the app's windows (*desktop_file* and *names* as
    app_focus gives them) or, with neither, the focused one. True when there
    was a window to act on, False when there was none, None for "minimize",
    which a tiling compositor doesn't have. Raises RuntimeError when
    Hyprland refuses, OSError when it can't be reached."""
    if action == "minimize":
        return None
    targets = _targets(desktop_file, names, every)
    if action != "find":
        for client in targets:
            _do(action, client, bool(desktop_file or names))
    return bool(targets)


def activate(desktop_file: str, names) -> bool:
    """Bring the app's window used last forward, from any workspace. False
    when the app has none."""
    found = _targets(desktop_file, names, False)
    if found:
        _focus(found[0])
    return bool(found)


# --- Desktops ------------------------------------------------------------------------

def _go_to(workspace: int) -> str:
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


def _on_window(action: str, number: int | None) -> str:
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


def desktop_act(action: str, number: int | None):
    """Do the desktop command *action* ("desktop" or "to desktop" with
    *number*, "next desktop", "to next screen", "center"...) and answer as
    desktop_actions reads it: "done", "no_window", "one_screen", "edge",
    "tiled" or "unknown"; None for what Hyprland doesn't have (snapping,
    show desktop, the overview). Raises as act() does."""
    if action in _NOT_HERE or action.startswith("snap "):
        return None
    if action in FRONT_WINDOW_ACTIONS:
        return _on_window(action, number)
    if action == "desktop":
        return _go_to(number) if number is not None else "unknown"
    if action in DESKTOP_STEPS:
        # A named workspace's id is below 1: there's no number to step from.
        target = numbered_desktop_after(_ask(b"j/activeworkspace").get("id", 0), action)
        return "edge" if target is None else _go_to(target)
    return "unknown"
