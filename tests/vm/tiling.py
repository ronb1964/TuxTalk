"""Hyprland and Sway, asked and told through their own tools inside the
desktop session (hyprctl, swaymsg): which workspace is in use, where a
window is and on which workspace, and the window made to float or tiled
again. Their workspaces are made when first used, so there is always a
second to go to.
"""
import json
import time

from harness import Abort, session_output

TILING = ("hyprland", "sway")


def kind(run):
    """"hyprland" or "sway" on those VMs, else None."""
    return next((t for t in TILING if t in run.vm.spec.tags), None)


def answer(run, what):
    """The compositor's JSON answer about *what* ("workspaces", "windows")."""
    if kind(run) == "hyprland":
        command = ("hyprctl", "-j", "activeworkspace" if what == "workspaces" else "clients")
    else:
        command = ("swaymsg", "-r", "-t", "get_workspaces" if what == "workspaces" else "get_tree")
    try:
        return json.loads(session_output(run, *command) or "null")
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


def window_mode(run, title):
    """The window *title*'s state as the compositor reports it, or None when
    it isn't found: Hyprland's fullscreen bits (0 tiled, 1 maximized, 2 full
    screen, 3 both) or Sway's fullscreen_mode (0, or 1 full screen)."""
    found = answer(run, "windows")
    if kind(run) == "hyprland":
        client = next((c for c in found or () if c.get("title") == title), None)
        return int(client.get("fullscreen") or 0) if client else None
    node = next((n for _w, n in sway_windows(found or {}) if n.get("name") == title), None)
    return int(node.get("fullscreen_mode") or 0) if node else None


def leave_fullscreen(run, title):
    """The window *title* neither maximized nor full screen, by the
    compositor's own command (the test window opens maximized): a window in
    either can't be floated, resized or moved on Hyprland. None when it
    left, else why not."""
    if kind(run) == "sway":
        done = run.vm.session("swaymsg", f'[title="^{title}$"] fullscreen disable',
                              check=False)
        refused = _refusal(done) if done.returncode else None
    else:
        refused = "; ".join(
            why for mode in ("fullscreen", "maximized")
            if (why := _dispatch(run, f'hl.dsp.window.fullscreen({{ window = "title:^{title}$", '
                                      f'mode = "{mode}", action = "unset" }})',
                                 "fullscreenstate 0 0")))
    time.sleep(0.5)
    if (mode := window_mode(run, title)) == 0:
        return None
    return f"still in mode {mode} ({refused or 'the command was taken'})"


def focus(run, title):
    """The keyboard focus on the window *title*, by the compositor's own
    command: None when it was taken, else why not."""
    if kind(run) == "sway":
        done = run.vm.session("swaymsg", f'[title="^{title}$"] focus', check=False)
        refused = _refusal(done) if done.returncode else None
    else:
        refused = _dispatch(run, f'hl.dsp.focus({{ window = "title:^{title}$" }})',
                            f"focuswindow title:^{title}$")
    time.sleep(0.5)
    return refused


def _refusal(done):
    """What a compositor command that wasn't taken said: its answer and its
    error output, with its exit status when that isn't 0."""
    said = "; ".join(text for text in (done.stdout.strip(), done.stderr.strip()) if text)
    return (said or "no answer") + (f" (exit status {done.returncode})" if done.returncode else "")


def _dispatch(run, lua, old_words):
    """Have Hyprland do *lua* (0.57 on) or, where that's refused (before,
    and 0.55 and 0.56 with a hyprland.conf), *old_words*: None when one was
    done, else what it answered to each."""
    replies = []
    for command in (lua, old_words):
        done = run.vm.session("hyprctl", "dispatch", command, check=False)
        if done.stdout.strip() == "ok":
            return None
        replies.append(f"{command.split('(')[0].split()[0]}: {_refusal(done)}")
    return " / ".join(replies)


def first_workspace(run):
    """Workspace 1 in use again, by the compositor's own command. Abort when
    it isn't, as every later check would run on the wrong workspace."""
    if kind(run) == "hyprland":
        refused = _dispatch(run, 'hl.dsp.focus({ workspace = "1" })', "workspace 1")
    else:
        done = run.vm.session("swaymsg", "workspace", "number", "1", check=False)
        refused = _refusal(done) if done.returncode else None
    time.sleep(0.5)
    if (now := current(run)) != 1:
        raise Abort(f"workspace 1 could not be brought back (workspace {now} in use; "
                    f"the command's answer: {refused or 'ok'})")


def float_window(run, title, floating):
    """The window *title* floating, 800 x 600 at the top left, or tiled
    again, by the compositor's own command: None when it was taken, else
    what was refused and why."""
    if kind(run) == "sway":
        what = ("floating enable, resize set 800 600, move position 0 0" if floating
                else "floating disable")
        done = run.vm.session("swaymsg", f'[title="^{title}$"] {what}', check=False)
        time.sleep(0.5)
        return None if done.returncode == 0 else f"swaymsg: {_refusal(done)}"
    if floating and (stuck := leave_fullscreen(run, title)):
        return f"couldn't leave full screen first: {stuck}"
    window = f'window = "title:^{title}$"'
    old_window = f"title:^{title}$"
    steps = ([(f'hl.dsp.window.float({{ {window}, action = "enable" }})',
               f"setfloating {old_window}"),
              (f"hl.dsp.window.resize({{ {window}, x = 800, y = 600 }})",
               f"resizewindowpixel exact 800 600,{old_window}"),
              (f"hl.dsp.window.move({{ {window}, x = 0, y = 0, relative = false }})",
               f"movewindowpixel exact 0 0,{old_window}")]
             if floating else
             [(f'hl.dsp.window.float({{ {window}, action = "disable" }})',
               f"settiled {old_window}")])
    refused = [why for lua, old_words in steps if (why := _dispatch(run, lua, old_words))]
    time.sleep(0.5)
    return "; ".join(refused) or None


def tile_again(run, title, found, cause=None):
    """The window *title* tiled again after the centring check, else Abort,
    saying why and what the check had *found*, the error that stopped it
    (*cause*) as its cause: the later checks click the middle of the screen."""
    if refused := float_window(run, title, False):
        raise Abort(f"the test window couldn't be tiled again, so the later checks "
                    f"would click beside it: {refused}{found}") from cause
