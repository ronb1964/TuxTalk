"""The README's From source steps on CachyOS, run as written from snapshot
tuxtalk-clean: the release's archive and constraints file are served inside
the VM in place of GitHub's, then first run, the menu and autostart
entries, Help's command, a dictation and Preferences → Uninstall.
"""
import re
import time

from cachyos_flow import (DATA_FILES, FOLDER, REPO, SERVE, VERSION, dictate, first_run, setup,
                          started_ok, uninstall_question)
from vmlib import REMOTE

VENV = "~/.local/share/TuxTalk/venv"
BASE = "http://127.0.0.1:8000"


def from_source():
    """The README's From source section."""
    text = (REPO / "README.md").read_text()
    return text.split("### From source", 1)[1].split("\n### ", 1)[0]


def readme_steps():
    """The README's Arch steps, its own words: the system packages, the
    venv, the pip line and the link. Only the two GitHub hosts become the
    server in the VM, which has this version's files under GitHub's names,
    and pacman gets sudo -n and --noconfirm: nobody answers it over ssh."""
    blocks = [block.strip() for block in re.findall(r"```bash\n(.*?)```", from_source(), re.S)]
    pacman = next(b for b in blocks if "pacman -S" in b)
    pip = next(b for b in blocks if "pip install" in b)
    pip = re.sub(r"https://raw\.githubusercontent\.com/\S+?/packaging/", f"{BASE}/", pip)
    pip = re.sub(r"https://github\.com/\S+?/archive/refs/tags/", f"{BASE}/", pip)
    return [pacman.replace("sudo pacman -S", "sudo -n pacman -S --noconfirm"),
            next(b for b in blocks if "-m venv" in b), pip,
            next(b for b in blocks if "ln -sf" in b).splitlines()[0]]


def set_up(flow):
    """The snapshot booted, and the archive and constraints file served
    where the README's addresses now point."""
    setup(flow)
    flow.vm.ssh("mkdir -p ~/srv")
    for path in SERVE.iterdir():
        flow.vm.put(path, f"srv/{path.name}")
    flow.vm.ssh("setsid -f python3 -m http.server 8000 --bind 127.0.0.1 --directory ~/srv "
                f"> ~/{REMOTE}/http.out 2>&1 < /dev/null; sleep 1")
    flow.sh(f"curl -sI {BASE}/v{VERSION}.tar.gz | head -1; . /etc/os-release; "
            "echo $PRETTY_NAME; echo $SHELL; pacman -Q tuxtalk 2>&1")


def install(flow):
    """Each README step in the login shell (fish), as a user's terminal runs it."""
    flow.record("python3 --version", "info", flow.fish("python3 --version").stdout.strip())
    pacman, venv, pip, link = readme_steps()
    tags = re.findall(r"/v(\d+\.\d+\.\d+)", from_source())
    flow.record(f"the README's install line names v{VERSION}",
                "pass" if tags and set(tags) == {VERSION} else "fail", f"it names {tags}")
    done = flow.fish(pacman + " 2>&1")
    (FOLDER / "source-pacman.txt").write_text(done.stdout + done.stderr)
    ok = done.returncode == 0 and "error:" not in done.stdout.lower()
    flow.record("README step 1, the pacman line, installs as written", "pass" if ok else "fail",
                f"rc={done.returncode}; " + " | ".join(done.stdout.strip().splitlines()[-3:]))
    done = flow.fish(venv)
    flow.record("README step 2, the venv", "pass" if done.returncode == 0 else "fail",
                f"rc={done.returncode}")
    done = flow.fish(pip + " 2>&1", timeout=2400)
    (FOLDER / "source-pip.txt").write_text(done.stdout + done.stderr)
    lines = done.stdout.splitlines()
    built = [line.strip() for line in lines if "Building wheel for" in line]
    errors = [line for line in lines if line.lstrip().startswith("ERROR")]
    ok = (done.returncode == 0 and "Successfully installed" in done.stdout and not errors
          and all("tuxtalk" in line for line in built))
    flow.record("README step 3: pip builds nothing but tuxtalk, no ERROR line",
                "pass" if ok else "fail",
                f"rc={done.returncode}; wheels built: {built or 'none'}; ERROR lines: {errors}")
    done = flow.fish(link)
    flow.record("README step 4, the link", "pass" if done.returncode == 0 else "fail",
                f"rc={done.returncode}")


def first_start(flow):
    first_run(flow, f"{flow.vm.home}/.local/share/TuxTalk/venv/bin/tuxtalk",
              "the venv's tuxtalk")


def started(flow):
    """Started as a source install, with every file the repo ships beside
    its Python (the emoji font, the CSS, the icon); the voice detector,
    downloaded on the first start, is started_ok's."""
    started_ok(flow, "source")
    shipped = set(DATA_FILES.read_text().split())
    done = flow.vm.ssh(f"cd {VENV}/lib/python3*/site-packages/tuxtalk && find . -type f "
                       "! -name '*.py' ! -name '*.pyc' | sed 's#^./##' | sort", check=False)
    missing = sorted(shipped - set(done.stdout.split()))
    flow.record("the data files are installed", "fail" if missing else "pass",
                f"missing: {missing}" if missing else f"all {len(shipped)} present")


def entries(flow):
    """The menu entry and autostart start the venv's tuxtalk by its full
    path: ~/.local/bin isn't on Arch's PATH."""
    done = flow.sh("cat ~/.local/share/applications/tuxtalk.desktop; echo ---; "
                   "cat ~/.config/autostart/tuxtalk.desktop; echo ---; "
                   "desktop-file-validate ~/.local/share/applications/tuxtalk.desktop; "
                   "echo valid=$?")
    launcher, autostart, validated = (done.stdout.split("---") + ["", ""])[:3]
    want = f"Exec={flow.vm.home}/.local/share/TuxTalk/venv/bin/tuxtalk\n"
    flow.record("menu entry: Exec is the venv's tuxtalk", "pass" if want in launcher else "fail",
                "; ".join(line for line in launcher.splitlines()
                          if line.startswith(("Exec", "Icon"))) + f"; {validated.strip()}")
    flow.record("autostart: Exec is the venv's tuxtalk", "pass" if want in autostart else "fail",
                "; ".join(line for line in autostart.splitlines() if line.startswith("Exec")))


def help_command(flow):
    """Help → Terminals names the venv's tuxtalk --toggle."""
    flow.run.dbus("ShowHelp")
    time.sleep(3)
    flow.vm.ui("tab", "Terminals", "~Help")
    time.sleep(2)
    line = next((t for t in flow.vm.ui("texts", "~Help") or [] if "--toggle" in t), "")
    want = f"{flow.vm.home}/.local/share/TuxTalk/venv/bin/tuxtalk --toggle"
    flow.record("Help → Terminals names the venv's command", "pass" if want in line else "fail",
                f"wanted {want!r}; found {line[:300]!r}", flow.run.shot("source-help"))
    flow.vm.tap("esc")
    time.sleep(1)


def uninstall(flow):
    """Preferences → Uninstall, settings kept: the venv, the link, the
    hotkey helper, its udev rule and the log go."""
    flow.vm.ssh(f"~/{REMOTE}/vmic.sh; rm -f ~/{REMOTE}/pkexec-calls.log", check=False)
    uninstall_question(flow)
    result = flow.check("uninstall_keep")
    flow.record("Preferences → Uninstall (harness check uninstall_keep)", result["status"],
                result["detail"], result.get("screenshot"))
    out = flow.sh(f"ls -d {VENV} ~/.local/bin/tuxtalk 2>&1; "
                  "systemctl status tuxtalk-hotkeys 2>&1 | head -1; "
                  "ls /usr/local/libexec/tuxtalk 2>&1; echo RULES: $(ls /etc/udev/rules.d); "
                  "echo CONFIG: $(ls ~/.config/tuxtalk); "
                  "ls ~/.config/tuxtalk/tuxtalk.log ~/.config/tuxtalk/tuxtalk.log.old 2>&1"
                  ).stdout
    gone = {"the venv": "TuxTalk/venv': No such file" in out,
            "the link": ".local/bin/tuxtalk': No such file" in out,
            "the helper": "could not be found" in out and "libexec/tuxtalk': No such" in out,
            "the udev rule": "70-tuxtalk" not in out.split("RULES:")[1],
            "the log": "tuxtalk.log': No such file" in out and ".old': No such file" in out}
    kept = "config.toml" in out
    flow.record("after Uninstall: venv, link, helper, udev rule and log gone; settings kept",
                "pass" if all(gone.values()) and kept else "fail",
                f"left: {[what for what, ok in gone.items() if not ok]}; settings kept={kept}")


STEPS = {"setup": set_up, "install": install, "first_run": first_start, "started": started,
         "entries": entries, "help_command": help_command,
         "dictate": lambda flow: dictate(flow, " (source install)"), "uninstall": uninstall}
