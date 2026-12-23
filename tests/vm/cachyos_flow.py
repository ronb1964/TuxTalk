"""What the CachyOS flows (cachyos.py) share: the VM in its Plasma session
with bash in front of its fish login shell, a flow's record of results and
commands, the files both install from, and the steps both take: setup,
first run, the log's start line and a dictation.
"""
import base64
import dataclasses
import json
import re
import shutil
import subprocess
import time
import tomllib
from datetime import date
from pathlib import Path

import checks_firstrun
import checks_uninstall
from harness import CHECKS, Run
from vmlib import REMOTE, TOOLS, VM, VMSpec

REPO = Path(__file__).resolve().parents[2]
with open(REPO / "pyproject.toml", "rb") as _pyproject:
    POETRY = tomllib.load(_pyproject)["tool"]["poetry"]
VERSION = POETRY["version"]
FOLDER = TOOLS / "runs" / f"{date.today():%Y-%m-%d}-cachyos-{VERSION}"
SERVE = FOLDER / "serve"        # what the README's two addresses give
AUR = FOLDER / "aur"            # the PKGBUILDs, tuxtalk's a test copy
DATA_FILES = FOLDER / "data-files.txt"  # src/tuxtalk's files that aren't Python
# The VM's Plasma session, the one its own snapshots hold; Hyprland and Sway
# are run.py's, from snapshots of their own.
CACHY = VMSpec("cachy", "CachyOS", "192.168.122.252", 1280, 800, ("kde",), ["konsole", "-e"],
               "plasmashell")
EXPECTED = "This is a test of the dictation system."
FIRST_RUN = ["language_list", "password_prompt", "fix_typing", "hotkey_test", "downloads",
             "setup_complete", "ready", "defaults", "helper_hotkeys", "ultra"]


class BashVM(VM):
    """The CachyOS VM, whose login shell is fish: every harness command goes
    through bash, except raw(), a command as the user's own terminal runs it."""

    def ssh(self, command, input=None, check=True, timeout=600):
        # Base64, so neither fish's quoting nor its backslash rules touch it.
        encoded = base64.b64encode(command.encode()).decode()
        return super().ssh(f'bash -c "$(echo {encoded} | base64 -d)"', input=input,
                           check=check, timeout=timeout)

    def raw(self, command, timeout=1800):
        return super().ssh(command, check=False, timeout=timeout)


class Flow:
    """One flow's VM and harness Run, and its record: <name>.json with a
    result for each thing checked, <name>.log with every command and answer."""

    def __init__(self, name, snapshot):
        self.name = name
        self.vm = BashVM(dataclasses.replace(CACHY, snapshot=snapshot))
        self.run = Run(self.vm, FOLDER, Path("/dev/null"))
        self.run.first_run_mark = 0
        self.results_file = FOLDER / f"{name}.json"
        self.results = json.loads(self.results_file.read_text()) if self.results_file.exists() \
            else []
        self.log = FOLDER / f"{name}.log"

    def say(self, text):
        print(text, flush=True)
        with open(self.log, "a") as log:
            log.write(text + "\n")

    def record(self, item, status, detail, shot=None):
        self.results.append({"item": item, "status": status, "detail": detail, "shot": shot})
        self.results_file.write_text(json.dumps(self.results, indent=1, ensure_ascii=False))
        self.say(f"== {item}: {status} :: {detail}" + (f" [{shot}]" if shot else ""))

    def sh(self, command, timeout=3600):
        """*command* in bash; logged with its answer."""
        done = self.vm.ssh(command, check=False, timeout=timeout)
        self.say(f"$ {command}\n{done.stdout}{done.stderr}[rc={done.returncode}]")
        return done

    def fish(self, command, timeout=2400):
        """*command* in the login shell (fish), as the user's terminal runs it."""
        done = self.vm.raw(command, timeout=timeout)
        self.say(f"fish$ {command}\n{done.stdout}{done.stderr}[rc={done.returncode}]")
        return done

    def check(self, name):
        """The harness check function *name* run here, as a dict; a check
        that stops the run comes back as "stopped"."""
        func = next(c.func for c in CHECKS if c.func.__name__ == name)
        try:
            return dataclasses.asdict(func(self.run))
        except Exception as error:      # Abort and the harness's own failures alike
            return {"status": "stopped", "detail": repr(error), "screenshot": None}


def prepare():
    """The run's folder, with what both flows install: SERVE (the source
    archive and the constraints file), AUR (both PKGBUILDs, the tuxtalk
    copy's sha256 set to the archive's) and DATA_FILES."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    archive = FOLDER / f"TuxTalk-{VERSION}.tar.gz"
    subprocess.run(["git", "-C", str(REPO), "archive", f"--prefix=TuxTalk-{VERSION}/",
                    "-o", str(archive), "HEAD"], check=True)
    SERVE.mkdir(exist_ok=True)
    shutil.copy(archive, SERVE / f"v{VERSION}.tar.gz")
    shutil.copy(REPO / "packaging/source-install-constraints.txt", SERVE)
    for package in ("python-onnx-asr", "tuxtalk"):
        shutil.copytree(REPO / "aur" / package, AUR / package, dirs_exist_ok=True)
    shutil.copy(archive, AUR / "tuxtalk" / f"tuxtalk-{VERSION}.tar.gz")
    pkgbuild = AUR / "tuxtalk/PKGBUILD"
    digest = subprocess.run(["sha256sum", str(archive)], capture_output=True, text=True,
                            check=True).stdout.split()[0]
    pkgbuild.write_text(re.sub(r"^sha256sums=\('[^']*'", f"sha256sums=('{digest}'",
                               pkgbuild.read_text(), flags=re.M))
    listed = subprocess.run(["git", "-C", str(REPO), "ls-files", "src/tuxtalk"],
                            capture_output=True, text=True, check=True).stdout.split()
    left_out = tuple(f"{path}/" for path in POETRY.get("exclude", ()))
    DATA_FILES.write_text("\n".join(path.removeprefix("src/tuxtalk/") for path in listed
                                     if not path.endswith(".py")
                                     and not path.startswith(left_out)) + "\n")


def setup(flow):
    """The flow's snapshot booted, the guest helpers and pretend microphones
    in place, and no speech model cached, so first run really downloads."""
    flow.vm.revert_and_boot()
    flow.vm.install_guest_helpers()
    flow.vm.ssh(f"find ~ -path ~/{REMOTE} -prune -o \\( -iname '*tuxtalk*' -o -iname "
                f"'*talktype*' \\) -print 2>/dev/null > ~/{REMOTE}/before-install.txt",
                check=False)
    flow.vm.ssh(f"~/{REMOTE}/vmic.sh", check=False)
    flow.sh("rm -rf ~/.cache/huggingface/hub/models--* ~/.cache/huggingface/hub/blobs "
            "~/.cache/huggingface/hub/.locks")


def first_run(flow, command, how):
    """Start TuxTalk with *command* in the session, then the harness's
    first-run checks from its welcome screen on."""
    flow.vm.tap("esc")
    time.sleep(1)
    flow.run.first_run_mark = flow.run.log_mark()
    flow.vm.session_background("tuxtalk", command)
    found = flow.vm.ui("find", "dialog", checks_firstrun.WELCOME, timeout=180)
    if found is None:
        # The first look once gave up at once with the window already there.
        flow.say("welcome not found on the first look; looking again")
        found = flow.vm.ui("find", "dialog", checks_firstrun.WELCOME, timeout=120)
    if found is None:
        flow.record("first run: welcome", "fail", "the welcome screen never appeared",
                    flow.run.shot(f"{flow.name}-welcome-missing"))
        flow.sh(f"cat ~/.config/tuxtalk/tuxtalk.log; cat ~/{REMOTE}/tuxtalk.out")
        raise SystemExit(1)
    time.sleep(2)
    flow.record(f"first run: welcome (started with {how})", "pass", "welcome screen",
                flow.run.shot(f"{flow.name}-welcome"))
    for name in FIRST_RUN:
        result = flow.check(name)
        flow.record(f"first run: {name}", result["status"], result["detail"],
                    result.get("screenshot"))
        if result["status"] == "stopped":
            break


def started_ok(flow, kind):
    """The log says this version started as a *kind* install, with no traceback."""
    done = flow.sh("grep -nE 'starting;|Dictation service is ready|Loading Parakeet' "
                   "~/.config/tuxtalk/tuxtalk.log | head -8; "
                   "grep -nE 'Traceback|ERROR' ~/.config/tuxtalk/tuxtalk.log | cut -c1-240 | head")
    line = next((l for l in done.stdout.splitlines() if "starting;" in l), "no starting line")
    want = f"TuxTalk {VERSION} ({kind}) starting"
    flow.record(f"log: {want}", "pass" if want in line else "fail", line)
    # Packaged, or downloaded on a source install's first start: either way
    # it says so in the log only when it didn't load or download.
    broken = [l for l in done.stdout.splitlines() if "voice detector" in l.lower()]
    flow.record("the voice detector is there and loads", "fail" if broken else "pass",
                "; ".join(broken) or "no error about it in the log")


def dictate(flow, what):
    """F8 held while the basic phrase plays types it into the test window."""
    flow.vm.ssh(f"~/{REMOTE}/vmic.sh", check=False)
    flow.run.sink_ready(fresh=True)
    typed, heard, log = flow.run.say("basic")
    ok = (typed or "").strip() == EXPECTED
    flow.record(f"F8 types the phrase into the test window{what}", "pass" if ok else "fail",
                f"typed {typed!r}; heard {heard!r}",
                None if ok else flow.run.shot(f"{flow.name}-dictation"))
    if not ok:
        flow.say(log[-2500:])
    flow.run.close_sink()


def uninstall_question(flow):
    """Preferences → Uninstall's question, its words kept for the record
    (how it names this kind of install), then cancelled."""
    words = checks_uninstall.ask_from_preferences(flow.run)
    flow.record("the uninstall question", "info", " ".join(words or [])[:600],
                flow.run.shot(f"{flow.name}-uninstall-question"))
    flow.vm.ui("click", "button", "Cancel", checks_uninstall.ASK_BOX)
    time.sleep(1)
    flow.vm.ui("click", "button", "Cancel", checks_uninstall.PREFS)
    time.sleep(2)
