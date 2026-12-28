"""A .deb or .rpm update installed the way Download & Install does it
(update_install.install_package_update): root's script copies the package
out of the user's updates folder, checks its SHA256 and size, and installs
that copy with the VM's own package manager. The VM's passwordless sudo
stands in for pkexec's password prompt; the script, its arguments and the
package manager's command are TuxTalk's own. The package is the one built
beside the AppImage, or --package's. Last in a run, since it installs
TuxTalk as a package. RELEASE.md Step 4b.
"""
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from harness import Outcome, check

SRC = Path(__file__).resolve().parents[2] / "src"
# What Download & Install would run, asked of TuxTalk's own code in a process
# of its own with a home of its own: importing the tuxtalk package here would
# run its start-up (moving a TalkType install's folders) on this computer, and
# its log lines would land in the real log.
PLAN = """
import json, sys
import tuxtalk.install.update_install as u
kind, have = sys.argv[1], set(sys.argv[2:])
argv = u.package_install_argv(kind, which=lambda c: c if c in have else None)
print(json.dumps({"argv": argv, "key": u._key_to_import(argv or []),
                  "script": u._ROOT_INSTALL_SCRIPT}))
"""

SECTION = "Package update"
UPDATES = ".local/share/TuxTalk/updates"
# What the guest has, asked once: which install type, and the managers there.
PROBE = ("for c in rpm-ostree apt apt-get dpkg dnf zypper rpm; do "
         "command -v $c >/dev/null && echo $c; done")
LEFT_IN_VAR_TMP = "ls -d /var/tmp/tuxtalk-update.* 2>/dev/null | wc -l"


def project_folders():
    """This checkout and, when it's a git worktree, the main one: the build
    scripts write the packages where they're run."""
    folders = [SRC.parent]
    common = subprocess.run(["git", "-C", str(SRC.parent), "rev-parse", "--git-common-dir"],
                            capture_output=True, text=True, check=False).stdout.strip()
    if common:
        main = (SRC.parent / common).resolve().parent
        if main not in folders:
            folders.append(main)
    return folders


def package_for(run, kind):
    """The .deb or .rpm of the AppImage's version: beside it, or in the
    project folder where scripts/build-deb.sh and scripts/build-rpm.sh write them."""
    found = re.search(r"TuxTalk-v([\d.]+)-", run.appimage.name)
    if not found:
        return None
    version = found.group(1)
    name = (f"tuxtalk_{version}_amd64.deb" if kind == "deb"
            else f"tuxtalk-{version}-1.x86_64.rpm")
    for folder in (run.appimage.parent, *project_folders()):
        if (folder / name).is_file():
            return folder / name
    return None


def guest_kind(run):
    """("deb" or "rpm", the commands the guest has), or (None, why not)."""
    have = set(run.vm.ssh(PROBE, check=False).stdout.split())
    if "rpm-ostree" in have:
        return None, "an immutable system: TuxTalk updates there through the AppImage"
    if have & {"apt", "apt-get", "dpkg"}:
        return "deb", have
    if have & {"dnf", "zypper", "rpm"}:
        return "rpm", have
    return None, "no package manager TuxTalk knows"


def install_plan(kind, have):
    """{"argv": the package manager's command, "key": the signing key root
    adds or "-", "script": root's install script}, from TuxTalk's code
    (PLAN) for a guest with the commands *have*."""
    with tempfile.TemporaryDirectory() as home:
        env = {**os.environ, "HOME": home, "XDG_CONFIG_HOME": f"{home}/.config",
               "XDG_DATA_HOME": f"{home}/.local/share", "TUXTALK_NO_MIGRATE": "1",
               "PYTHONPATH": str(SRC)}
        env.pop("DEV_MODE", None)
        out = subprocess.run([sys.executable, "-c", PLAN, kind, *sorted(have)], env=env,
                             capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def as_root(run, path, sha256, size, plan):
    """Root's install script as Download & Install sends it (*plan*,
    install_plan), through sudo, with TuxTalk's signing key put beside the
    package when zypper needs it: (exit code, what it printed)."""
    key = plan["key"]
    if key != "-":
        run.vm.put(Path(key), f"{UPDATES}/RPM-GPG-KEY-tuxtalk")
        key = f"/home/ron/{UPDATES}/RPM-GPG-KEY-tuxtalk"
    args = " ".join(shlex.quote(a) for a in [path, sha256, str(size), key, *plan["argv"]])
    result = run.vm.ssh(f"sudo /bin/bash -s -- {args}", input=plan["script"],
                        check=False, timeout=900)
    return result.returncode, (result.stdout + result.stderr).strip()


def installed_version(run, kind):
    query = ("dpkg-query -W -f='${Version}' tuxtalk" if kind == "deb"
             else "rpm -q --qf '%{VERSION}' tuxtalk")
    result = run.vm.ssh(f"{query} 2>/dev/null", check=False)
    return result.stdout.strip() if result.returncode == 0 else ""


@check(SECTION, "package_update",
       "A .deb or .rpm update: root installs its own checked copy, and refuses a swapped one")
def package_update(run):
    kind, have = guest_kind(run)
    if kind is None:
        return Outcome("skip", have)
    package = package_for(run, kind)
    if package is None:
        return Outcome("skip", f"no .{kind} of this version beside the AppImage or in the project")
    plan = install_plan(kind, have)
    manager = plan["argv"]
    data = package.read_bytes()
    sha256, size = hashlib.sha256(data).hexdigest(), len(data)
    path = f"/home/ron/{UPDATES}/{package.name}"
    run.vm.ssh(f"mkdir -p ~/{UPDATES}")
    run.vm.put(package, f"{UPDATES}/{package.name}")
    problems = []

    code, said = as_root(run, path, "0" * 64, size, plan)
    if code != 3 or "changed after TuxTalk checked it" not in said:
        problems.append(f"a package that doesn't match its SHA256 wasn't refused "
                        f"({code}: {said[-200:]})")
    if installed_version(run, kind):
        problems.append("the refused package was installed anyway")

    code, said = as_root(run, path, sha256, size, plan)
    version = installed_version(run, kind)
    if code != 0 or not version:
        problems.append(f"{' '.join(manager)} didn't install it ({code}): {said[-400:]}")
    # rpm 4 names the key gpg-pubkey-b5ad1597-<date>, rpm 6 by its whole fingerprint.
    if plan["key"] != "-" and run.vm.ssh(
            "rpm -qa 'gpg-pubkey*' | grep -qi b5ad1597-", check=False).returncode != 0:
        problems.append("TuxTalk's signing key wasn't added for zypper")
    left = run.vm.ssh(LEFT_IN_VAR_TMP, check=False).stdout.strip()
    if left not in ("", "0"):
        problems.append(f"{left} copy folder(s) left in /var/tmp")

    remove = {"deb": "apt-get remove -y tuxtalk", "rpm": "rpm -e tuxtalk"}[kind]
    run.vm.ssh(f"sudo {remove}", check=False, timeout=600)
    detail = "; ".join(problems) or (
        f"{' '.join(manager)}: the swapped package refused, {package.name} installed "
        f"({version}) from root's checked copy, nothing left in /var/tmp")
    return Outcome("fail" if problems else "pass", detail)
