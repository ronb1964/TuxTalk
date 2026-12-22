"""Whether a program is running, for the checks that change what TuxTalk does
while one is: an input method's Ctrl+Space, a clipboard history; and which
Flatpak a process runs in, for telling a Flatpak's windows from the distro
copy's of the same app."""
import os
import re

from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)


def own_pids(proc: str = "/proc") -> list[int]:
    """The pids of this user's other processes, this one left out. Raises
    OSError when *proc* can't be listed."""
    me, uid = os.getpid(), os.getuid()
    pids = []
    for entry in os.listdir(proc):
        if not entry.isdigit() or int(entry) == me:
            continue
        try:
            if os.stat(os.path.join(proc, entry)).st_uid == uid:
                pids.append(int(entry))
        except OSError:     # the process ended while we looked
            continue
    return pids


def is_running(name: str, proc: str = "/proc") -> bool | None:
    """Whether this user has a process called *name* (its /proc/<pid>/comm,
    which keeps 15 characters: names must stay short); None when the
    running programs can't be listed, for a caller to decide."""
    try:
        pids = own_pids(proc)
    except OSError as e:
        logger.info(f"Could not list the running programs: {e}")
        return None
    for pid in pids:
        try:
            # errors="replace": comm's 15 bytes can end inside a character.
            with open(os.path.join(proc, str(pid), "comm"), encoding="utf-8",
                      errors="replace") as f:
                if f.read().strip() == name:
                    return True
        except OSError:     # the process ended while we looked
            continue
    return False


# The systemd scope Flatpak starts each app in: "app-flatpak-<app id>-<n>.scope".
_FLATPAK_SCOPE = re.compile(r"/app-flatpak-([^/]+)-\d+\.scope(?:/|$)", re.MULTILINE)


def flatpak_app(pid: int, proc: str = "/proc") -> str | None:
    """The id of the Flatpak the process *pid* runs in ("org.mozilla.firefox"),
    from its cgroup; None outside one, or when that can't be read (a process
    gone, a system without systemd's scopes)."""
    try:
        with open(os.path.join(proc, str(pid), "cgroup"), encoding="utf-8",
                  errors="replace") as f:
            match = _FLATPAK_SCOPE.search(f.read())
    except OSError:
        return None
    return match.group(1) if match else None
