"""Windows and desktops on Sway, for the voice commands "close Firefox",
"switch to Firefox", "maximize window", "switch to desktop two", "move window
to desktop three" and the rest, and for "open Firefox" with it already open.

TuxTalk asks Sway over its IPC socket ($SWAYSOCK, compositor_ipc), as
swaymsg does: GET_TREE lists the windows, and RUN_COMMAND acts on one by its
con id ("[con_id=7] focus"). The tree keeps, at each level, which child had
the focus last, so walking it in that order finds the app's window used last
first.

Closing is Sway's kill, which despite its name sends the window its own
close request, so an app with unsaved work asks to save. Sway has no
maximize: full screen is the nearest it has, so maximize makes the window
full screen and restore takes it back. Desktops are workspaces, numbered and
made when first gone to, so every number exists; next and previous go one
number up or down.

What Sway and Hyprland do alike, and what neither can do (minimize, snap,
show the desktop, the overview), is in tiling_windows. A tiled window has no
place of its own to centre in ("tiled").
"""
import json
import os

from tuxtalk.commands.command_phrases import DESKTOP_STEPS, numbered_desktop_after
from tuxtalk.desktop.compositor_ipc import (I3_GET_OUTPUTS, I3_GET_TREE, I3_GET_WORKSPACES,
                                            i3_request, sway_command)
from tuxtalk.desktop.tiling_windows import is_apps

_WINDOW_TYPES = ("con", "floating_con")


def _ask(kind: int):
    return i3_request(os.environ["SWAYSOCK"], kind)


def _run(command: str) -> None:
    sway_command(os.environ["SWAYSOCK"], command)


def _on(window: dict, command: str) -> None:
    """Run *command* on *window* alone, whether it has the focus or not."""
    _run(f"[con_id={window['id']}] {command}")


# --- Windows -------------------------------------------------------------------------

def _windows(node: dict):
    """The windows under *node*, the one that had the focus last first: the
    containers with no children, each an app's window (with no app_id or
    class when the app gave none)."""
    children = node.get("nodes", []) + node.get("floating_nodes", [])
    if not children:
        if node.get("type") in _WINDOW_TYPES:
            yield node
        return
    order = node.get("focus", [])
    children.sort(key=lambda c: order.index(c["id"]) if c.get("id") in order else len(order))
    for child in children:
        yield from _windows(child)


def _classes(window: dict) -> set:
    """*window*'s app_id (a Wayland app's) and X11 class (an XWayland
    one's), without case."""
    names = {window.get("app_id"), (window.get("window_properties") or {}).get("class")}
    return {name.casefold() for name in names if name}


def targets(desktop_file: str, names, every: bool, window: int | None = None) -> list:
    """The windows to act on: with no *desktop_file* and no *names*, the one
    whose con id is *window*, else the focused one; else the app's used
    last, or all of them with *every*."""
    windows = list(_windows(_ask(I3_GET_TREE)))
    if not desktop_file and not names:
        return [w for w in windows if (w.get("id") == window if window else w.get("focused"))]
    found = [w for w in windows
             if is_apps(_classes(w), w.get("pid"), desktop_file, frozenset(names))]
    return found if every else found[:1]


def focus(window: dict) -> None:
    _on(window, "focus")


def do(action: str, window: dict) -> None:
    """Close *window* ("close"), maximize it ("maximize") or put it back
    ("unmaximize", "restore"). Raises RuntimeError when Sway refuses,
    OSError when it can't be reached."""
    if action == "close":
        _on(window, "kill")
        return
    _on(window, "fullscreen enable" if action == "maximize" else "fullscreen disable")


# --- Desktops ------------------------------------------------------------------------

def go_to(workspace: int) -> str:
    _run(f"workspace number {workspace}")
    return "done"


def _focused_workspace() -> dict:
    return next((w for w in _ask(I3_GET_WORKSPACES) if w.get("focused")), {})


def workspace_number() -> int:
    """The number of the workspace shown; -1 for one with only a name,
    which has no number to step from."""
    return _focused_workspace().get("num", -1)


def _to_next_screen(window: dict) -> str:
    """Move *window* to the screen after the one shown, the first after the last."""
    outputs = [o["name"] for o in _ask(I3_GET_OUTPUTS) if o.get("active")]
    if len(outputs) < 2:
        return "one_screen"
    here = _focused_workspace().get("output")
    after = outputs[(outputs.index(here) + 1) % len(outputs)] if here in outputs else outputs[0]
    _on(window, f"move container to output {json.dumps(after)}")
    return "done"


def on_window(action: str, number: int | None) -> str:
    """The commands for the focused window: centre it, or move it to a
    workspace or the next screen."""
    focused = targets("", (), False)
    if not focused:
        return "no_window"
    window = focused[0]
    if action == "center":
        if window.get("type") != "floating_con":
            return "tiled"
        _on(window, "move position center")
        return "done"
    if action == "to next screen":
        return _to_next_screen(window)
    target = number if action == "to desktop" else numbered_desktop_after(
        workspace_number(), action)
    if target is None:
        return "edge" if action in DESKTOP_STEPS else "unknown"
    _on(window, f"move container to workspace number {target}")
    return "done"
