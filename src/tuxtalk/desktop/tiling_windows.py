"""The window and desktop commands on the tiling compositors, Hyprland and
Sway: what they do alike. How to ask each one is in its own module,
hyprland_windows or sway_windows, which app_focus.tiling_compositor picks.

Neither has a way to minimize, show the desktop, open an overview or snap a
window: those answer None, which the callers turn into the "can't here" note.
"""
from tuxtalk.commands.command_phrases import (DESKTOP_STEPS, FRONT_WINDOW_ACTIONS,
                                              numbered_desktop_after)
from tuxtalk.apps.running_programs import flatpak_app

_NOT_HERE = ("show desktop", "overview")


def is_apps(classes: set, pid, desktop_file: str, names) -> bool:
    """Whether a window of *classes* (without case), drawn by the process
    *pid*, is the app's: a Flatpak's window is only a menu entry's of that
    Flatpak (its id, or its id and a suffix: LibreOffice's
    "org.libreoffice.LibreOffice.writer"), since the distro's Firefox and
    Flathub's both say "firefox"; then, as any other's, by its class, the
    menu entry (a Wayland app's id) or one of *names*."""
    entry = desktop_file.casefold()
    flatpak = ((flatpak_app(pid) if pid else None) or "").casefold()
    if flatpak and entry != flatpak and not entry.startswith(flatpak + "."):
        return False
    return (flatpak and entry == flatpak) or entry in classes or bool(classes & names)


def act(compositor, action: str, desktop_file: str, names, every: bool,
        window=None) -> bool | None:
    """Do *action* ("close", "maximize", "unmaximize" or "restore"; "find"
    only looks) on *compositor* to the app's windows (*desktop_file* and
    *names* as app_focus gives them) or, with neither, the window the
    command was heard in (*window*, the compositor's id for it), else the
    focused one. True when there was a window to act on, False when there
    was none, None for "minimize". Raises RuntimeError when the compositor
    refuses, OSError when it can't be reached."""
    if action == "minimize":
        return None
    targets = compositor.targets(desktop_file, names, every, window)
    if action != "find":
        named = bool(desktop_file or names)
        for window in targets:
            # Maximizing a named app's window and restoring one bring it
            # forward too, as on the other desktops.
            if action == "restore" or (action == "maximize" and named):
                compositor.focus(window)
            compositor.do(action, window)
    return bool(targets)


def activate(compositor, desktop_file: str, names) -> bool:
    """Bring the app's window used last forward, from any workspace. False
    when the app has none."""
    found = compositor.targets(desktop_file, names, False)
    if found:
        compositor.focus(found[0])
    return bool(found)


def desktop_act(compositor, action: str, number: int | None):
    """Do the desktop command *action* ("desktop" or "to desktop" with
    *number*, "next desktop", "to next screen", "center"...) on *compositor*
    and answer as desktop_actions reads it: "done", "no_window",
    "one_screen", "edge", "tiled" or "unknown"; None for snapping, show
    desktop and the overview. Raises as act() does."""
    if action in _NOT_HERE or action.startswith("snap "):
        return None
    if action in FRONT_WINDOW_ACTIONS:
        return compositor.on_window(action, number)
    if action == "desktop":
        return compositor.go_to(number) if number is not None else "unknown"
    if action in DESKTOP_STEPS:
        target = numbered_desktop_after(compositor.workspace_number(), action)
        return "edge" if target is None else compositor.go_to(target)
    return "unknown"
