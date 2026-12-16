"""A path as people read it in TuxTalk's messages, with the home folder
written as ~, and as a shell takes it in a command they may paste."""
import os
import shlex


def tilde(path, home=None) -> str:
    """*path* with *home* (the user's home folder by default) written as ~."""
    path, home = str(path), str(home or os.path.expanduser("~"))
    if path == home or path.startswith(home + os.sep):
        return "~" + path[len(home):]
    return path


def shell_path(path, home=None) -> str:
    """*path* as a shell takes it: `~/...` when it is under *home* and nothing
    in it needs quoting, else quoted whole (a `~` inside quotes doesn't
    expand)."""
    shown = tilde(path, home)
    if shown.startswith("~/") and shlex.quote(shown[1:]) == shown[1:]:
        return shown
    return shlex.quote(str(path))
