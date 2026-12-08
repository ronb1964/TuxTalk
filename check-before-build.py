#!/usr/bin/env python3
"""The gate before asking Ron to build a release (CLAUDE.md, Step 2).

    ./check-before-build.py 0.27            everything, the full test suite included
    ./check-before-build.py 0.27 --quick    everything but the test run

Prints each check as PASS or FAIL and ends with READY or NOT READY (exit 1).
"Ready to build?" is asked only after a READY from the full run, with the
checks it can't make (listed at the end) done and said in the same message:
Ron relies on the gate, not on remembering to stop and look.

What it reads: git, CODE_HEALTH.md (the rows, the monthly sweep's next date,
and the "Release X.Y checked through" line Step 1b and 1c fill in) and
CHANGELOG.md's [Unreleased] section.
"""
import datetime
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
# The files a review (Step 1b) or the text check (Step 1c) has to have seen:
# any change to them after the recorded commit needs that step again.
CHECKED_PATHS = ["src", "tests", "docs", "packaging", "gnome-extension", "aur",
                 "README.md", "CHANGELOG.md", "io.github.ronb1964.TuxTalk.appdata.xml",
                 "pyproject.toml", "poetry.lock", "vulkan-engine-patches", "*.sh"]
NOT_CHECKABLE = [
    "Ron has tried this release's new features in his dev copy (CLAUDE.md, "
    "feedback: try in dev first), and said how they went.",
    "TuxTalk's email and GitHub (issues, discussions) were read for new "
    "reports since the last look; anything new is fixed or Ron said why not.",
    "Every item on the owed list printed at session start was raised with Ron.",
    "Every finding the reviewers' fix checks raised is fixed, or in "
    "CODE_HEALTH.md with Ron told.",
]


def _read(name):
    """The text of the repository's file *name*."""
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def run(*cmd, check=False):
    """*cmd*'s output (stdout), run in the repository."""
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=check).stdout


def tree_is_clean():
    """Everything committed: the build is made from what was reviewed."""
    dirty = run("git", "status", "--porcelain").strip()
    return not dirty, "everything committed" if not dirty else f"uncommitted:\n{dirty}"


def nothing_left_open(version):
    """No CODE_HEALTH row still says it lands in this release."""
    text = _read("CODE_HEALTH.md")
    rows = [line.split("|")[1].strip() for line in text.splitlines()
            if line.startswith("| ") and re.search(rf"open,? {re.escape(version)}\b", line)]
    return not rows, ("no row open for " + version if not rows
                      else f"rows still open for {version}: {', '.join(rows)}")


def something_paid_down(version):
    """Every release closes at least one CODE_HEALTH task (Step 1b, 5)."""
    text = _read("CODE_HEALTH.md")
    done = re.search(rf"done {re.escape(version)}\b|fixed {re.escape(version)}\b", text)
    return bool(done), ("a CODE_HEALTH task closed in " + version if done
                        else f"no CODE_HEALTH task says done {version}")


def sweep_not_due():
    """The monthly full sweep isn't overdue (Step 1b, 6)."""
    text = _read("CODE_HEALTH.md")
    m = re.search(r"Next: (\d{4}-\d\d-\d\d)", text)
    if not m:
        return False, "CODE_HEALTH.md gives no next sweep date"
    due = datetime.date.fromisoformat(m.group(1))
    ok = datetime.date.today() < due
    return ok, f"monthly sweep due {due}" + ("" if ok else ": run it first")


def checked_through(version, step):
    """Step 1b's reviews or Step 1c's text check (*step*: "reviews" or
    "texts") cover HEAD: CODE_HEALTH.md's "Release X.Y checked through"
    line names the commit, and nothing they read changed after it."""
    text = _read("CODE_HEALTH.md")
    m = re.search(rf"Release {re.escape(version)} checked through: reviews ([0-9a-f]{{7,40}})"
                  rf", texts ([0-9a-f]{{7,40}})", text)
    if not m:
        return False, f"no 'Release {version} checked through' line in CODE_HEALTH.md"
    commit = m.group(1 if step == "reviews" else 2)
    changed = run("git", "diff", "--name-only", commit, "HEAD", "--", *CHECKED_PATHS).split()
    if changed:
        return False, (f"{step} checked through {commit}, but these changed since: "
                       + ", ".join(changed[:12]) + (" ..." if len(changed) > 12 else ""))
    return True, f"{step} checked through {commit}, nothing they cover changed since"


def changelog_has_the_release():
    """CHANGELOG.md's [Unreleased] says what this release changes."""
    text = _read("CHANGELOG.md")
    m = re.search(r"## \[Unreleased\]\n(.*?)\n## ", text, re.DOTALL)
    entries = m.group(1).count("\n- ") if m else 0
    return entries > 0, f"[Unreleased] has {entries} entries"


def tests_pass():
    """The full suite, ruff and shellcheck, as CI runs them (DEV_SETUP.md)."""
    py = f"{sys.version_info.major}.{sys.version_info.minor}"
    env = dict(os.environ, PYTHONPATH=f"{ROOT}/src:/usr/lib64/python{py}/site-packages:"
                                       f"/usr/lib/python{py}/site-packages")
    suite = subprocess.run(
        ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=12G", "timeout", "1800",
         "xvfb-run", "-a", "dbus-run-session", "--config-file=tests/dbus-session.conf", "--",
         ".venv/bin/python", "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"],
        cwd=ROOT, env=env, capture_output=True, text=True)
    last = (suite.stdout.strip().splitlines() or ["(no output)"])[-1]
    if suite.returncode:
        return False, f"test suite: {last}"
    ruff = subprocess.run([".venv/bin/ruff", "check", "src/tuxtalk", "tests"], cwd=ROOT,
                          capture_output=True, text=True)
    if ruff.returncode:
        return False, "ruff: " + ruff.stdout.strip().splitlines()[-1]
    scripts = run("git", "ls-files", "*.sh").split()
    shell = subprocess.run(["uvx", "--from", "shellcheck-py==0.11.0.1", "shellcheck",
                            "-S", "warning", *scripts], cwd=ROOT, capture_output=True, text=True)
    if shell.returncode:
        return False, "shellcheck: " + (shell.stdout.strip().splitlines() or ["failed"])[0]
    return True, f"test suite ({last}), ruff and shellcheck pass"


def main(argv):
    if not argv or not re.fullmatch(r"\d+\.\d+", argv[0]):
        print(__doc__)
        return 2
    version, quick = argv[0], "--quick" in argv
    checks = [tree_is_clean(), nothing_left_open(version), something_paid_down(version),
              sweep_not_due(), checked_through(version, "reviews"),
              checked_through(version, "texts"), changelog_has_the_release()]
    if not quick:
        checks.append(tests_pass())
    for ok, said in checks:
        print(("PASS  " if ok else "FAIL  ") + said)
    print("\nNot checked here, say each in the message that asks to build:")
    for item in NOT_CHECKABLE:
        print("  - " + item)
    ready = all(ok for ok, _ in checks) and not quick
    print("\n" + ("READY" if ready else "NOT READY" + (" (--quick never is)" if quick else "")))
    return 0 if ready else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
