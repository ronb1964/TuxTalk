"""makepkg of aur/python-onnx-asr and a test copy of aur/tuxtalk on CachyOS,
from snapshot tuxtalk-aur-deps (TuxTalk's Arch dependencies installed):
both build, their checks pass and namcap is clean, then first run with
plain `tuxtalk`, a dictation, the AUR wording in Check for Updates, and the
three ways it comes off: Preferences → Uninstall, pacman -Rs, and pacman -Rs
with the hotkey helper set up.
"""
import re
import time

from cachyos_flow import (AUR, FOLDER, VERSION, dictate, first_run, setup, started_ok,
                          uninstall_question)
from checks_prefs import open_fold
from checks_uninstall import PREFS
from vmlib import REMOTE

PACKAGE = f"~/rel/tuxtalk/tuxtalk-{VERSION}-1-any.pkg.tar.zst"
LEFT = ("pacman -Q tuxtalk python-onnx-asr 2>&1; systemctl status tuxtalk-hotkeys 2>&1 | head -1; "
        "ls /usr/local/libexec/tuxtalk 2>&1; echo RULES: $(ls /etc/udev/rules.d); "
        "echo CONFIG: $(ls ~/.config/tuxtalk)")


def set_up(flow):
    """The snapshot booted and both package folders copied to ~/rel."""
    setup(flow)
    flow.sh("rm -rf ~/rel; mkdir -p ~/rel/python-onnx-asr ~/rel/tuxtalk")
    for package in ("python-onnx-asr", "tuxtalk"):
        for path in (AUR / package).iterdir():
            flow.vm.put(path, f"rel/{package}/{path.name}")


def sync(flow):
    """An Arch user is up to date, and the snapshot's clock and package
    lists are as old as it is: mirrors 404 and TLS refuses. The clock is
    set, everything updated, and the VM rebooted."""
    flow.sh(f"sudo -n date -u -s '{time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime())}'")
    # The disk is small: the old package cache goes first, and the update
    # isn't tried under 5 GB free (a full disk mid-update left a kernel
    # that wouldn't boot).
    # Not --noconfirm: it takes the default of -Scc's question, which is No.
    done = flow.sh("yes | sudo -n pacman -Scc >/dev/null 2>&1; "
                   "df -BG --output=avail / | tail -1")
    free = int(re.sub(r"\D", "", done.stdout.strip().splitlines()[-1]) or 0)
    if free < 5:
        raise SystemExit(f"only {free} GB free after emptying the package cache")
    done = flow.sh("sudo -n pacman -Syu --noconfirm > ~/rel/syu.log 2>&1; echo syu_rc=$?; "
                   "tail -4 ~/rel/syu.log")
    flow.vm.get("rel/syu.log", FOLDER / "aur-syu.log")
    if "syu_rc=0" not in done.stdout:
        raise SystemExit(f"the system update failed: see {FOLDER / 'aur-syu.log'}")
    flow.vm.reboot()
    flow.sh(f"sudo -n date -u -s '{time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime())}'")
    flow.vm.install_guest_helpers()
    flow.vm.ssh(f"~/{REMOTE}/vmic.sh", check=False)


def makepkg(flow, package, summary):
    """makepkg -si in ~/rel/*package*: its answer, the lines matching
    *summary* and its pacman -Qi lines; its whole log is kept. Tried once
    more after a system update when pacman couldn't fetch a dependency
    (makepkg's 8): a mirror behind the others answers 404. Only the lists
    refreshed (-Syy) would make it a partial upgrade, which Arch doesn't
    support: onnxruntime then couldn't find its protobuf library."""
    build = (f"cd ~/rel/{package} && makepkg -si --noconfirm > ~/rel/{package}.log 2>&1; "
             "rc=$?; ")
    # The update before the retry gets sync's 5 GB guard too.
    roomy = "[ $(df -BG --output=avail / | tail -1 | tr -dc 0-9) -ge 5 ]"
    done = flow.sh(build + f"if [ $rc = 8 ] && {roomy}; then "
                   "sudo -n pacman -Syu --noconfirm >/dev/null; " + build
                   + f"fi; echo makepkg_rc=$rc; grep -nE '{summary}' ~/rel/{package}.log | "
                   f"tail -20; pacman -Qi {package} | "
                   "grep -E '^(Name|Version|Install Reason|Depends On)'")
    flow.vm.get(f"rel/{package}.log", FOLDER / f"aur-{package}-build.log")
    return done.stdout


def build_onnx_asr(flow):
    out = makepkg(flow, "python-onnx-asr", "Starting check|passed|failed|Finished making")
    # A mirror's "failed retrieving file" isn't a failed test: only pytest's count is.
    ok = ("makepkg_rc=0" in out and re.search(r"\d+ passed", out)
          and not re.search(r"\d+ failed", out))
    line = next((line for line in out.splitlines() if " passed" in line), "no pytest summary")
    flow.record("python-onnx-asr: makepkg -si builds, check() passes, installs",
                "pass" if ok else "fail", f"{line.strip()} || " + " | ".join(
                    line for line in out.splitlines()
                    if line.startswith(("makepkg_rc", "Version", "Install Reason"))))


def build_tuxtalk(flow):
    out = makepkg(flow, "tuxtalk", "Validating|Passed|FAILED|Finished making")
    ok = "makepkg_rc=0" in out and f"{VERSION}-1" in out
    flow.record("tuxtalk (test copy, this checkout's archive): makepkg -si builds and installs",
                "pass" if ok else "fail", " | ".join(
                    line for line in out.splitlines()
                    if line.startswith(("makepkg_rc", "Version")) or "Validating" in line
                    or "Passed" in line))


def namcap(flow):
    """namcap on both PKGBUILDs; on the built packages, for the record."""
    flow.sh("pacman -Q namcap || sudo -n pacman -S --needed --noconfirm namcap | tail -2")
    for package in ("python-onnx-asr", "tuxtalk"):
        out = flow.sh(f"cd ~/rel/{package} && namcap PKGBUILD; echo namcap_rc=$?").stdout
        said = [line for line in out.splitlines()
                if line.strip() and not line.startswith("namcap_rc")]
        flow.record(f"namcap {package}/PKGBUILD",
                    "pass" if not said and "namcap_rc=0" in out else "fail",
                    " | ".join(said) or "clean")
        out = flow.sh(f"cd ~/rel/{package} && namcap *.pkg.tar.zst 2>&1 | "
                      "grep -v 'uninstalled dependency'").stdout
        flow.record(f"namcap {package} package (for the record)", "info",
                    " | ".join(out.strip().splitlines()) or "clean")


def update_check(flow):
    """Check for Updates tells an AUR install to update with its AUR helper."""
    flow.run.dbus("OpenPreferencesUpdates")
    if flow.vm.ui("find", "button", "Check for Updates", PREFS, timeout=30) is None:
        flow.record("Check for Updates: AUR wording", "fail", "Preferences never opened")
        return
    flow.vm.ui("click", "button", "Check for Updates", PREFS)
    status, aur = [], []
    deadline = time.monotonic() + 60
    while not status and time.monotonic() < deadline:
        texts = flow.vm.ui("texts", PREFS) or []
        status = [t for t in texts if "up to date" in t.lower() or "is available" in t
                  or "latest version" in t]
        aur = [t for t in texts if "AUR" in t]
        time.sleep(2)
    want = "Installed from the AUR: update with your AUR helper (yay -S tuxtalk)."
    flow.record("Preferences → Updates & Backup → Check for Updates: AUR wording",
                "pass" if status and any(want in t for t in aur) else "fail",
                f"status {status!r}; AUR lines {aur!r}", flow.run.shot("aur-update-check"))
    flow.vm.ui("click", "button", "Cancel", PREFS)
    time.sleep(1)


def uninstall(flow):
    """Preferences → Uninstall, settings kept: the package (through pkexec
    and pacman), the hotkey helper, its rule and the log go."""
    flow.vm.ssh(f"~/{REMOTE}/vmic.sh; rm -f ~/{REMOTE}/pkexec-calls.log", check=False)
    uninstall_question(flow)
    result = flow.check("uninstall_keep")
    flow.record("Preferences → Uninstall (harness check uninstall_keep)", result["status"],
                result["detail"], result.get("screenshot"))
    out = flow.sh(LEFT + "; ls ~/.config/tuxtalk/tuxtalk.log ~/.config/tuxtalk/tuxtalk.log.old "
                  "2>&1; echo ORPHANS: $(pacman -Qtdq 2>&1)").stdout
    gone = "package 'tuxtalk' was not found" in out and "could not be found" in out
    log_gone = "tuxtalk.log': No such file" in out and ".old': No such file" in out
    ok = gone and "70-tuxtalk" not in out.split("RULES:")[1] and "config.toml" in out and log_gone
    flow.record("after Uninstall: no package, helper, rule or log; settings kept",
                "pass" if ok else "fail", f"log gone={log_gone} || "
                + " | ".join(out.strip().splitlines()))


def pacman_rs(flow):
    """The built package installed again and removed with pacman -Rs; what
    becomes of python-onnx-asr, installed explicitly, is recorded."""
    out = flow.sh(f"sudo -n pacman -U --noconfirm {PACKAGE} 2>&1 | tail -3; "
                  "sudo -n pacman -Rs --noconfirm tuxtalk 2>&1 | tail -25; " + LEFT).stdout
    removed = "package 'tuxtalk' was not found" in out
    kept = "package 'python-onnx-asr' was not found" not in out
    flow.record("sudo pacman -Rs tuxtalk removes it", "pass" if removed else "fail",
                f"python-onnx-asr kept={kept} || "
                + " | ".join(line for line in out.splitlines() if "Packages (" in line))


def rs_with_helper(flow):
    """As an AUR helper leaves it (python-onnx-asr a dependency) and with the
    hotkey helper set up from Preferences: pacman -Rs takes the package,
    the helper, its rule and python-onnx-asr, and keeps the settings."""
    flow.sh(f"sudo -n pacman -U --noconfirm {PACKAGE} 2>&1 | tail -2; "
            "sudo -n pacman -D --asdeps python-onnx-asr")
    flow.vm.ssh(f"~/{REMOTE}/vmic.sh; rm -f ~/{REMOTE}/pkexec-calls.log", check=False)
    mark = flow.run.log_mark()
    flow.vm.session_background("tuxtalk", "tuxtalk")
    flow.run.wait_log(mark, "Dictation service is ready", timeout=120)
    time.sleep(5)
    fix_typing_from_preferences(flow)
    before = flow.vm.ssh("systemctl is-active tuxtalk-hotkeys; ls /etc/udev/rules.d",
                         check=False).stdout.split()
    flow.run.dbus("Quit")
    time.sleep(6)
    flow.vm.ssh("pkill -f '[t]uxtalk\\.'", check=False)
    out = flow.sh("sudo -n pacman -Rs --noconfirm tuxtalk 2>&1 | grep -vE '^\\(|==>' | "
                  "tail -20; " + LEFT).stdout
    ok = ("package 'tuxtalk' was not found" in out and "could not be found" in out
          and "70-tuxtalk" not in out.split("RULES:")[1] and "config.toml" in out)
    onnx_gone = "package 'python-onnx-asr' was not found" in out
    # Fix Typing's failures are its own to log: without this the helper's
    # removal passed when it had never been set up.
    set_up = before[:1] == ["active"] and any("70-tuxtalk" in rule for rule in before[1:])
    flow.record("sudo pacman -Rs tuxtalk with the helper set up, python-onnx-asr a dependency",
                "pass" if set_up and ok and onnx_gone else "fail",
                f"before: helper {before[0] if before else '?'}, rules {before[1:]}; after: "
                f"tuxtalk, helper and rule gone={ok}; python-onnx-asr gone={onnx_gone} || "
                + " | ".join(out.strip().splitlines()))


def fix_typing_from_preferences(flow):
    """Preferences → System → Fix Typing Permissions, answered Yes, then OK."""
    flow.run.dbus("OpenPreferences")
    flow.vm.ui("find", "page tab", "System", PREFS, timeout=30)
    flow.vm.ui("tab", "System", PREFS)
    time.sleep(2)
    open_fold(flow.run, "Show system check")
    flow.vm.ui("click", "button", "Fix Typing Permissions", PREFS)
    if flow.vm.ui("find", "button", "Yes", "Question", timeout=15) is not None:
        flow.vm.ui("click", "button", "Yes", "Question")
    if flow.vm.ui("find", "button", "OK", "Information", timeout=60) is not None:
        flow.vm.ui("click", "button", "OK", "Information")
    flow.vm.ui("click", "button", "Cancel", PREFS, timeout=5)


STEPS = {"setup": set_up, "sync": sync, "build_onnx_asr": build_onnx_asr,
         "build_tuxtalk": build_tuxtalk, "namcap": namcap,
         "first_run": lambda flow: first_run(flow, "tuxtalk", "plain `tuxtalk`"),
         "started": lambda flow: started_ok(flow, "system"),
         "dictate": lambda flow: dictate(flow, " (Parakeet through python-onnx-asr)"),
         "update_check": update_check, "uninstall": uninstall, "pacman_rs": pacman_rs,
         "rs_with_helper": rs_with_helper}
