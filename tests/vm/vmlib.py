"""Host-side control of the libvirt test VMs: snapshots, ssh, the VM's own
virtual keyboard (through QEMU, so the guest kernel sees real key events, the
same as a USB keyboard), screenshots, and the guest helpers in guest/.
"""
import contextlib
import fcntl
import functools
import json
import os
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

TOOLS = Path.home() / ".local/share/talktype-vm-tools"
SSH_KEY = TOOLS / "vmkey"
GUEST_DIR = Path(__file__).parent / "guest"
SNAPSHOT = "tuxtalk-clean"
REMOTE = "tt"           # folder in the guest's home for the harness's files


@dataclass(frozen=True)
class VMSpec:
    key: str            # short name used on the command line
    domain: str         # libvirt name
    ip: str
    width: int
    height: int
    tags: tuple         # what the checks can ask for: desktop, "no-tray", ...
    terminal: list      # command that opens a terminal running the rest of the line
    shell: str          # the process that shows this VM's desktop is up
    expected_device: str = '"cpu"'   # config.toml's device after first run (no GPU in a VM)
    snapshot: str = SNAPSHOT         # the libvirt snapshot a run starts from

    @property
    def tray(self):
        return "no-tray" not in self.tags


VMS = {v.key: v for v in (
    VMSpec("silverblue", "Fedora Silverblue 44", "192.168.122.198", 1920, 1200,
           ("gnome", "no-tray", "immutable"), ["ptyxis", "--new-window", "--"],
           "gnome-shell"),
    # Ubuntu 26.04 ships Ptyxis as its terminal, and no gnome-terminal.
    VMSpec("ubuntu", "ubuntu26.04", "192.168.122.32", 1920, 1200, ("gnome",),
           ["ptyxis", "--new-window", "--"], "gnome-shell"),
    # Cinnamon opens a terminal small in a corner, where clicking the middle
    # of the screen would land on the test window behind it.
    VMSpec("mint", "MintCinnamon", "192.168.122.199", 1920, 1080, ("cinnamon", "x11"),
           ["gnome-terminal", "--maximize", "--wait", "--"], "cinnamon"),
    VMSpec("kde", "fedora44-KDE", "192.168.122.227", 1920, 1080, ("kde",),
           ["konsole", "-e"], "plasmashell"),
    # Zorin's own taskbar and AppIndicator extension on GNOME 46, where a
    # user couldn't reach TuxTalk's menu.
    VMSpec("zorin", "ZorinOS18", "192.168.122.88", 1280, 800, ("gnome",),
           ["gnome-terminal", "--wait", "--"], "gnome-shell"),
    # COSMIC (System76's own desktop, Pop's default since 24.04). cosmic-term
    # can't be given a command to run, so the checks use gnome-terminal.
    VMSpec("pop", "Pop!_OS", "192.168.122.40", 1280, 800, ("cosmic",),
           ["gnome-terminal", "--maximize", "--wait", "--"], "cosmic-panel"),
    # Rolling release with the newest Plasma, and the .rpm outside Fedora.
    VMSpec("suse", "OpenSUSE_Tumbleweed", "192.168.122.182", 1280, 800, ("kde",),
           ["konsole", "-e"], "plasmashell"),
    # The oldest libraries of the .deb distros, and Xfce on X11.
    VMSpec("debian", "debian13", "192.168.122.168", 1280, 800, ("xfce", "x11"),
           ["xfce4-terminal", "--maximize", "-x"], "xfce4-session"),
    # Plasma 5 (5.27, the last before 6) on X11, Kubuntu 24.04's default:
    # KDE's X11 session and its older KWin scripting.
    VMSpec("kubuntu", "kubuntu2404", "192.168.122.71", 1280, 800, ("kde", "x11"),
           ["konsole", "-e"], "plasmashell"),
    # MATE on X11 (Ubuntu MATE 24.04), the GNOME 2 desktop many older and
    # smaller computers run.
    VMSpec("mate", "ubuntumate2404", "192.168.122.72", 1280, 800, ("mate", "x11"),
           ["mate-terminal", "--maximize", "-x"], "mate-panel"),
    # The tiling Wayland compositors Hyprland and Sway, each on the CachyOS VM
    # from a snapshot of its own: the VM's tuxtalk-clean stays Plasma for the
    # source and AUR installs. Waybar and swaybar hold the tray. Their screen
    # is drawn with virgl, which virsh can't take a picture of, so
    # screenshot() asks grim instead.
    VMSpec("hyprland", "CachyOS", "192.168.122.252", 1920, 1080, ("hyprland",), ["kitty"],
           "Hyprland", snapshot="tuxtalk-hyprland"),
    VMSpec("sway", "CachyOS", "192.168.122.252", 1920, 1080, ("sway",), ["foot"],
           "swaybar", snapshot="tuxtalk-sway"),
)}


class VMBusy(RuntimeError):
    """Another run holds the VM's libvirt domain."""


@contextlib.contextmanager
def domains_held(specs, holder=None):
    """Holds a lock on the libvirt domain of each of *specs* while a run
    uses them, or raises VMBusy at once, naming who holds it. Hyprland and
    Sway are one domain: two runs reverting it at once would each test the
    other's desktop. The lock file says who holds it: *holder*, or this
    command line."""
    holder = holder or f"run.py {' '.join(sys.argv[1:])}"
    folder = TOOLS / "locks"
    folder.mkdir(parents=True, exist_ok=True)
    with contextlib.ExitStack() as stack:
        for domain in sorted({spec.domain for spec in specs}):
            # Opened without truncating: the holder's words must stay for the refused.
            lock = stack.enter_context(open(folder / f"{domain}.lock", "a+"))
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                lock.seek(0)
                raise VMBusy(f"the VM {domain} is held by {lock.read().strip() or 'another run'}"
                             ) from None
            lock.truncate(0)
            lock.write(f"{holder} (pid {os.getpid()}, since {time.strftime('%b %d %H:%M')})")
            lock.flush()
        yield


def held_domains():
    """{domain: who holds it} for each VM a run or a hold has now."""
    held = {}
    for path in sorted((TOOLS / "locks").glob("*.lock")):
        with open(path, "a+") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                lock.seek(0)
                held[path.stem] = lock.read().strip()
    return held


def _virsh(*args, check=True):
    return subprocess.run(["virsh", "-c", "qemu:///system", *args],
                          check=check, capture_output=True, text=True)


class VM:
    def __init__(self, spec: VMSpec):
        self.spec = spec

    # Power and snapshots

    @functools.cached_property
    def home(self):
        """The test user's home folder: /var/home/ron on Silverblue, /home/ron elsewhere."""
        return self.ssh("echo $HOME").stdout.strip()

    def state(self):
        return _virsh("domstate", self.spec.domain).stdout.strip()

    def power_off(self, timeout=90):
        if self.state() == "shut off":
            return
        self.ssh("sudo -n systemctl poweroff", check=False)
        deadline = time.monotonic() + timeout
        while self.state() != "shut off":
            if time.monotonic() > deadline:
                _virsh("destroy", self.spec.domain, check=False)   # a test VM: nothing to save
                break
            time.sleep(2)

    def reboot(self):
        """Restart the guest and wait for the auto-login desktop again."""
        if self.ssh("sudo -n systemctl reboot", check=False).returncode != 0:
            _virsh("reboot", self.spec.domain)
        deadline = time.monotonic() + 60
        while self.ssh("true", check=False, timeout=10).returncode == 0:   # still going down
            if time.monotonic() > deadline:
                break
            time.sleep(2)
        self.wait_for_desktop()

    def take_clean_snapshot(self):
        self.power_off()
        _virsh("snapshot-delete", self.spec.domain, self.spec.snapshot, check=False)
        _virsh("snapshot-create-as", self.spec.domain, self.spec.snapshot,
               "No TuxTalk, no hotkey helper (release-test harness base)")

    def revert_and_boot(self):
        if self.state() != "shut off":
            _virsh("destroy", self.spec.domain, check=False)
        _virsh("snapshot-revert", self.spec.domain, self.spec.snapshot)
        _virsh("start", self.spec.domain)
        self.wait_for_desktop()

    def running_shells(self):
        """The desktop shells of VMS running in the test user's session."""
        shells = "|".join(sorted({spec.shell for spec in VMS.values()}))
        found = self.ssh(f"pgrep -u $(id -u) -l -x '{shells}'", check=False).stdout
        return {line.split()[-1] for line in found.splitlines() if line.strip()}

    def wait_for_desktop(self, timeout=240):
        """Until ssh answers and the auto-login desktop has settled. A
        desktop that isn't this VM's raises at once: the CachyOS domain runs
        Plasma, Hyprland or Sway, and a Hyprland run that tested Sway would
        report Sway's results as Hyprland's."""
        deadline = time.monotonic() + timeout
        while self.ssh("true", check=False, timeout=10).returncode != 0:
            if time.monotonic() > deadline:
                raise TimeoutError(f"{self.spec.key}: no ssh after {timeout}s")
            time.sleep(3)
        while not (shells := self.running_shells()):
            if time.monotonic() > deadline:
                raise TimeoutError(f"{self.spec.key}: the desktop never started")
            time.sleep(3)
        self.expect_desktop(shells)
        time.sleep(10)   # the shell is up before its panel and audio are

    def expect_desktop(self, shells=None):
        """Raises unless this VM's desktop is the one running (*shells*, as
        running_shells gives them, else asked now)."""
        shells = self.running_shells() if shells is None else shells
        if self.spec.shell not in shells:
            raise RuntimeError(f"{self.spec.key}: the VM runs "
                               f"{', '.join(sorted(shells)) or 'no desktop'}, "
                               f"not {self.spec.shell}")

    # ssh

    def ssh(self, command, input=None, check=True, timeout=600):
        result = subprocess.run(
            ["ssh", "-i", str(SSH_KEY), "-o", "BatchMode=yes", "-o",
             "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=8",
             f"ron@{self.spec.ip}", command],
            input=input, capture_output=True, text=True, timeout=timeout)
        if check and result.returncode != 0:
            raise RuntimeError(f"{self.spec.key}: {command!r} failed ({result.returncode}): "
                               f"{result.stderr.strip() or result.stdout.strip()}")
        return result

    def put(self, local, remote):
        subprocess.run(["scp", "-q", "-i", str(SSH_KEY), "-o", "BatchMode=yes", str(local),
                        f"ron@{self.spec.ip}:{remote}"], check=True)

    def get(self, remote, local):
        subprocess.run(["scp", "-q", "-i", str(SSH_KEY), "-o", "BatchMode=yes",
                        f"ron@{self.spec.ip}:{remote}", str(local)], check=True)

    def read(self, remote):
        """A guest file's text, or "" when it isn't there."""
        return self.ssh(f"cat {remote} 2>/dev/null", check=False).stdout

    def install_guest_helpers(self):
        self.ssh(f"mkdir -p ~/{REMOTE}")
        # Files only: running the unit tests can leave a __pycache__ folder here.
        for path in GUEST_DIR.iterdir():
            if path.is_file():
                self.put(path, f"{REMOTE}/{path.name}")
        self.ssh(f"chmod +x ~/{REMOTE}/*")

    def install_appimage(self, appimage):
        """The AppImage at *appimage* copied to ~/AppImages, ready to run."""
        self.ssh("mkdir -p ~/AppImages")
        self.put(appimage, f"AppImages/{appimage.name}")
        self.ssh(f"chmod +x ~/{shlex.quote(f'AppImages/{appimage.name}')}")

    # The desktop session

    def session(self, *command, check=True, timeout=120):
        """Run *command* in the desktop session and wait for it."""
        line = " ".join(shlex.quote(c) for c in command)
        return self.ssh(f"~/{REMOTE}/session-run.sh {line}", check=check, timeout=timeout)

    def session_background(self, name, *command):
        """Start *command* in the desktop session and leave it running; its
        output goes to ~/tt/NAME.out."""
        line = " ".join(shlex.quote(c) for c in command)
        self.ssh(f"setsid -f ~/{REMOTE}/session-run.sh {line} "
                 f"> ~/{REMOTE}/{name}.out 2>&1 < /dev/null")

    def ui(self, *args, timeout=20, check=False, hidden=False, app=None, index=None,
           pid=None):
        """Run guest/ui.py; its JSON answer, or None when it found nothing.
        *app*: only that application's windows; *pid*: only the application
        of that process; *index*: only its window of that index (ui.py
        windows' "index" and "pid")."""
        options = ["--timeout", str(timeout)] + (["--hidden"] if hidden else [])
        options += ["--app", app] if app else []
        options += ["--pid", str(pid)] if pid is not None else []
        options += ["--index", str(index)] if index is not None else []
        line = " ".join(shlex.quote(a) for a in options + list(args))
        result = self.ssh(f"~/{REMOTE}/session-run.sh python3 ~/{REMOTE}/ui.py {line}",
                          check=False, timeout=timeout + 60)
        try:
            answer = json.loads(result.stdout.strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError):
            answer = {"error": result.stderr.strip() or result.stdout.strip()}
        if result.returncode != 0 or (isinstance(answer, dict) and "error" in answer):
            if check:
                raise RuntimeError(f"ui.py {line}: {answer}")
            return None
        return answer

    # Keyboard and mouse through QEMU

    def _qmp_input(self, events):
        command = {"execute": "input-send-event", "arguments": {"events": events}}
        _virsh("qemu-monitor-command", self.spec.domain, json.dumps(command))

    @staticmethod
    def _key(qcode, down):
        return {"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": qcode}}}

    def key_down(self, *qcodes):
        self._qmp_input([self._key(q, True) for q in qcodes])

    def key_up(self, *qcodes):
        self._qmp_input([self._key(q, False) for q in reversed(qcodes)])

    def tap(self, *qcodes, hold=0.08):
        self.key_down(*qcodes)
        try:
            time.sleep(hold)
        finally:
            self.key_up(*qcodes)

    def move(self, x, y):
        """Put the pointer at screen pixel (x, y); QEMU's tablet counts 0-32767."""
        def axis(name, value, size):
            return {"type": "abs", "data": {"axis": name, "value": int(value * 32767 / (size - 1))}}
        self._qmp_input([axis("x", x, self.spec.width), axis("y", y, self.spec.height)])

    def click(self, x, y):
        self.move(x, y)
        time.sleep(0.05)
        for down in (True, False):
            self._qmp_input([{"type": "btn", "data": {"down": down, "button": "left"}}])
            time.sleep(0.05)

    def click_centre(self):
        self.click(self.spec.width // 2, self.spec.height // 2)

    def screenshot(self, path):
        ppm = Path(path).with_suffix(".ppm")
        taken = _virsh("screenshot", self.spec.domain, str(ppm), check=False)
        if taken.returncode:
            if not {"hyprland", "sway"} & set(self.spec.tags):
                raise OSError(f"no screenshot: {taken.stderr.strip()}")
            # QEMU has no picture of a screen drawn with virgl ("no surface"):
            # the compositor's own, through grim (wlroots' screencopy).
            remote = f"{self.home}/{REMOTE}/screen.ppm"
            grabbed = self.session("grim", "-t", "ppm", remote, check=False)
            if grabbed.returncode:
                raise OSError(f"no screenshot: {taken.stderr.strip()}; grim: "
                              f"{grabbed.stderr.strip()}")
            self.get(remote, ppm)
        image = Image.open(ppm).convert("RGB")
        image.thumbnail((1280, 1280))
        image.save(path, quality=72)
        ppm.unlink()
        return Path(path)
