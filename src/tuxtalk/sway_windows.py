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

Minimizing, showing the desktop, the overview and snapping have nothing to
do on a tiling compositor: None, which the callers turn into the "can't
here" note. A tiled window has no place of its own to centre in ("tiled").
"""
import json
import os

from .command_phrases import DESKTOP_STEPS, FRONT_WINDOW_ACTIONS, numbered_desktop_after
from .compositor_ipc import (I3_GET_OUTPUTS, I3_GET_TREE, I3_GET_WORKSPACES, I3_RUN_COMMAND,
                             i3_request)

# What a tiling compositor has no way to do; the snaps go with them.
_NOT_HERE = ("show desktop", "overview")
_WINDOW_TYPES = ("con", "floating_con")


def _ask(kind: int, payload: bytes = b""):
    return i3_request(os.environ["SWAYSOCK"], kind, payload)


def _run(command: str) -> None:
    """Have Sway run *command*. Raises RuntimeError, with Sway's reason,
    when it refuses."""
    refused = [r.get("error", "") for r in _ask(I3_RUN_COMMAND, command.encode())
               if not r.get("success")]
    if refused:
        raise RuntimeError(f"Sway refused {command!r}: {'; '.join(refused)}")


def _on(window: dict, command: str) -> None:
    """Run *command* on *window* alone, whether it has the focus or not."""
    _run(f"[con_id={window['id']}] {command}")


# --- Windows -------------------------------------------------------------------------

def _windows(node: dict):
    """The windows under *node*, the one that had the focus last first. A
    window is a container with no children that an app drew: a Wayland app
    names its app_id, an XWayland one its X11 class."""
    children = node.get("nodes", []) + node.get("floating_nodes", [])
    if not children:
        if node.get("type") in _WINDOW_TYPES and _classes(node):
            yield node
        return
    order = node.get("focus", [])
    children.sort(key=lambda c: order.index(c["id"]) if c.get("id") in order else len(order))
    for child in children:
        yield from _windows(child)


def _classes(window: dict) -> set:
    names = {window.get("app_id"), (window.get("window_properties") or {}).get("class")}
    return {name.casefold() for name in names if name}


def _targets(desktop_file: str, names, every: bool) -> list:
    """The windows to act on: with no *desktop_file* and no *names*, the
    focused one; else the app's used last, or all of them with *every*."""
    windows = list(_windows(_ask(I3_GET_TREE)))
    if not desktop_file and not names:
        return [w for w in windows if w.get("focused")]
    found = [w for w in windows
             if desktop_file.casefold() in _classes(w) or _classes(w) & frozenset(names)]
    return found if every else found[:1]


def _do(action: str, window: dict, named: bool) -> None:
    """Do *action* to *window*. Maximizing a *named* app's window and
    restoring one also bring it forward, as on the other desktops."""
    if action == "close":
        _on(window, "kill")
        return
    if action == "restore" or (action == "maximize" and named):
        _on(window, "focus")
    _on(window, "fullscreen enable" if action == "maximize" else "fullscreen disable")


def act(action: str, desktop_file: str, names, every: bool) -> bool | None:
    """Do *action* ("close", "maximize", "unmaximize" or "restore"; "find"
    only looks) to the app's windows (*desktop_file* and *names* as
    app_focus gives them) or, with neither, the focused one. True when there
    was a window to act on, False when there was none, None for "minimize",
    which a tiling compositor doesn't have. Raises RuntimeError when Sway
    refuses, OSError when it can't be reached."""
    if action == "minimize":
        return None
    targets = _targets(desktop_file, names, every)
    if action != "find":
        for window in targets:
            _do(action, window, bool(desktop_file or names))
    return bool(targets)


def activate(desktop_file: str, names) -> bool:
    """Bring the app's window used last forward, from any workspace. False
    when the app has none."""
    found = _targets(desktop_file, names, False)
    if found:
        _on(found[0], "focus")
    return bool(found)


# --- Desktops ------------------------------------------------------------------------

def _go_to(workspace: int) -> str:
    _run(f"workspace number {workspace}")
    return "done"


def _focused_workspace() -> dict:
    return next((w for w in _ask(I3_GET_WORKSPACES) if w.get("focused")), {})


def _to_next_screen(window: dict) -> str:
    """Move *window* to the screen after the one shown, the first after the last."""
    outputs = [o["name"] for o in _ask(I3_GET_OUTPUTS) if o.get("active")]
    if len(outputs) < 2:
        return "one_screen"
    here = _focused_workspace().get("output")
    after = outputs[(outputs.index(here) + 1) % len(outputs)] if here in outputs else outputs[0]
    _on(window, f"move container to output {json.dumps(after)}")
    return "done"


def _on_window(action: str, number: int | None) -> str:
    """The commands for the focused window: centre it, or move it to a
    workspace or the next screen."""
    focused = _targets("", (), False)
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
    # A workspace with only a name has num -1: there's no number to step from.
    target = number if action == "to desktop" else numbered_desktop_after(
        _focused_workspace().get("num", -1), action)
    if target is None:
        return "edge" if action in DESKTOP_STEPS else "unknown"
    _on(window, f"move container to workspace number {target}")
    return "done"


def desktop_act(action: str, number: int | None):
    """Do the desktop command *action* ("desktop" or "to desktop" with
    *number*, "next desktop", "to next screen", "center"...) and answer as
    desktop_actions reads it: "done", "no_window", "one_screen", "edge",
    "tiled" or "unknown"; None for what Sway doesn't have (snapping, show
    desktop, the overview). Raises as act() does."""
    if action in _NOT_HERE or action.startswith("snap "):
        return None
    if action in FRONT_WINDOW_ACTIONS:
        return _on_window(action, number)
    if action == "desktop":
        return _go_to(number) if number is not None else "unknown"
    if action in DESKTOP_STEPS:
        target = numbered_desktop_after(_focused_workspace().get("num", -1), action)
        return "edge" if target is None else _go_to(target)
    return "unknown"
