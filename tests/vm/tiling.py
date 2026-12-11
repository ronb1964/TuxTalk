"""Hyprland and Sway, asked and told through their own tools inside the
desktop session (hyprctl, swaymsg): which workspace is in use, where a
window is and on which workspace, and the window made to float or tiled
again. Their workspaces are made when first used, so there is always a
second to go to.
"""
import json
import time

from harness import Abort

TILING = ("hyprland", "sway")


def kind(run):
    """"hyprland" or "sway" on those VMs, else None."""
    return next((t for t in TILING if t in run.vm.spec.tags), None)


def _tool(run, *command):
    """The standard output of *command* run inside the desktop session."""
    return run.vm.session(*command, check=False).stdout


def answer(run, what):
    """The compositor's JSON answer about *what* ("workspaces", "windows")."""
    if kind(run) == "hyprland":
        command = ("hyprctl", "-j", "activeworkspace" if what == "workspaces" else "clients")
    else:
        command = ("swaymsg", "-r", "-t", "get_workspaces" if what == "workspaces" else "get_tree")
    try:
        return json.loads(_tool(run, *command) or "null")
    except json.JSONDecodeError:
        return None


def current(run):
    """The number of the workspace in use, or None."""
    found = answer(run, "workspaces")
    if kind(run) == "hyprland":
        return (found or {}).get("id")
    return next((w.get("num") for w in found or () if w.get("focused")), None)


def sway_windows(node, workspace=None):
    """(the number of its workspace, the node) of each window in Sway's tree."""
    if node.get("type") == "workspace":
        workspace = node.get("num")
    if node.get("type") in ("con", "floating_con") and node.get("name"):
        yield workspace, node
    for child in node.get("nodes", []) + node.get("floating_nodes", []):
        yield from sway_windows(child, workspace)


def sway_window_workspace(node, title):
    """The number of the workspace holding the window *title* in Sway's tree."""
    return next((w for w, n in sway_windows(node) if n.get("name") == title), None)


def window_desktop(run, title):
    """The number of the workspace the window *title* is on, or None."""
    found = answer(run, "windows")
    if kind(run) == "hyprland":
        return next(((c.get("workspace") or {}).get("id") for c in found or ()
                     if c.get("title") == title), None)
    return sway_window_workspace(found or {}, title)


def window_place(run, title):
    """(x, y, width, height) of the window *title* as the compositor places
    it, or None."""
    found = answer(run, "windows")
    if kind(run) == "hyprland":
        client = next((c for c in found or () if c.get("title") == title), None)
        return (*client["at"], *client["size"]) if client else None
    node = next((n for _w, n in sway_windows(found or {}) if n.get("name") == title), None)
    rect = (node or {}).get("rect")
    return (rect["x"], rect["y"], rect["width"], rect["height"]) if rect else None


def first_workspace(run):
    """Workspace 1 in use again, by the compositor's own command: Hyprland's
    in Lua (0.57 on) and, where that's refused (a hyprland.conf), in the old
    words. Abort when it isn't, as every later check would run on the wrong
    workspace."""
    if kind(run) == "hyprland":
        _tool(run, "hyprctl", "dispatch", 'hl.dsp.focus({ workspace = "1" })')
        time.sleep(0.5)
        if current(run) != 1:
            _tool(run, "hyprctl", "dispatch", "workspace", "1")
    else:
        _tool(run, "swaymsg", "workspace", "number", "1")
    time.sleep(0.5)
    if (now := current(run)) != 1:
        raise Abort(f"workspace 1 could not be brought back (workspace {now} in use)")


def float_window(run, title, floating):
    """The window *title* floating, 800 x 600 at the top left, or tiled
    again, by the compositor's own command."""
    if kind(run) == "hyprland":
        window = f'window = "title:^{title}$"'
        commands = ([f'hl.dsp.window.float({{ {window}, action = "enable" }})',
                     f"hl.dsp.window.resize({{ {window}, x = 800, y = 600 }})",
                     f"hl.dsp.window.move({{ {window}, x = 0, y = 0, relative = false }})"]
                    if floating else [f'hl.dsp.window.float({{ {window}, action = "disable" }})'])
        for command in commands:
            _tool(run, "hyprctl", "dispatch", command)
    else:
        what = ("floating enable, resize set 800 600, move position 0 0" if floating
                else "floating disable")
        _tool(run, "swaymsg", f'[title="^{title}$"] {what}')
    time.sleep(0.5)
