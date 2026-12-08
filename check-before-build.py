#!/usr/bin/env python3
"""The gate before asking Ron to build a release (CLAUDE.md, Step 2).

    ./check-before-build.py 0.27            everything, the full test suite included
    ./check-before-build.py 0.27 --quick    everything but the test run

Prints each check as PASS or FAIL and ends with READY or NOT READY (exit 1).
"Ready to build?" is asked only after a READY from the full run, with the
checks it can't make (listed at the end) done and said in the same message,
so a build is never asked for with something still left to do.

What it reads: git, CODE_HEALTH.md (the rows, the monthly sweep's next date,
and the "Release X.Y checked through" line Step 1b and 1c fill in) and
CHANGELOG.md's section for the release: [Unreleased], or [X.Y.Z] once the
version bump has named it (a rebuild after the bump is gated too).
"""
import datetime
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
# What a review (Step 1b) or the text check (Step 1c) needn't have seen:
# the bookkeeping that records them. Any other file changed after the
# recorded commit needs that step again.
BOOKKEEPING = {"CODE_HEALTH.md", "CLAUDE.md"}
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


class Failed(Exception):
    """A command the gate needs didn't work; its message says why."""


def run(*cmd, env=None):
    """*cmd*'s output (stdout), run in the repository; Failed, with what it
    said, when it can't start or exits with an error."""
    try:
        done = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    except OSError as e:
        raise Failed(f"{cmd[0]} couldn't run: {e}") from e
    if done.returncode:
        # Its own last word (pytest's "3 failed, ..."), else what it said on stderr.
        said = done.stdout.strip().splitlines() or done.stderr.strip().splitlines()
        raise Failed(f"{cmd[0]} exited with {done.returncode}: "
                     + (said[-1] if said else "no output"))
    return done.stdout


def tree_is_clean():
    """Everything committed: the build is made from what was reviewed."""
    dirty = run("git", "status", "--porcelain").rstrip()
    return not dirty, "everything committed" if not dirty else f"uncommitted:\n{dirty}"


def nothing_left_open(version):
    """No CODE_HEALTH row's status (its last column) still says it lands in
    this release, open or in progress."""
    text = _read("CODE_HEALTH.md")
    rows = [line.split("|")[1].strip() for line in text.splitlines()
            if line.startswith("| ") and line.count("|") > 3
            and re.search(rf"(?:open|in progress),? \(?{re.escape(version)}\b",
                          line.rstrip(" |").rsplit("|", 1)[-1])]
    return not rows, ("no row open for " + version if not rows
                      else f"rows still open for {version}: {', '.join(rows)}")


def something_paid_down(version):
    """Every release closes at least one CODE_HEALTH task (Step 1b, 5)."""
    text = _read("CODE_HEALTH.md")
    done = re.search(rf"(?:done|fixed) {re.escape(version)}(?!\w|\.\d)", text)
    return bool(done), ("a CODE_HEALTH task closed in " + version if done
                        else f"no CODE_HEALTH task says done {version}")


def sweep_not_due():
    """The monthly full sweep isn't overdue (Step 1b, 6)."""
    text = _read("CODE_HEALTH.md")
    m = re.search(r"Next: (\d{4}-\d\d-\d\d)", text)
    if not m:
        return False, "CODE_HEALTH.md gives no next sweep date"
    try:
        due = datetime.date.fromisoformat(m.group(1))
    except ValueError:
        return False, f"CODE_HEALTH.md's next sweep date {m.group(1)} isn't a date"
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
    run("git", "cat-file", "-e", f"{commit}^{{commit}}")      # Failed for a wrong hash
    changed = [name for name in run("git", "diff", "--name-only", commit, "HEAD").split()
               if name not in BOOKKEEPING]
    if changed:
        return False, (f"{step} checked through {commit}, but these changed since: "
                       + ", ".join(changed[:12]) + (" ..." if len(changed) > 12 else ""))
    return True, f"{step} checked through {commit}, nothing they cover changed since"


def changelog_has_the_release(version):
    """CHANGELOG.md's section for *version* says what this release changes:
    [Unreleased], or the one the version bump named ([0.27.0] for "0.27").
    Passes when either has an entry, so an empty [Unreleased] opened above
    the bumped section doesn't stop a rebuild."""
    text = _read("CHANGELOG.md")
    named = re.escape(version) + (r"\.0" if version.count(".") == 1 else "")
    sections = re.finditer(rf"^## \[(Unreleased|{named})\][^\n]*\n(.*?)(?=^## |\Z)", text,
                           re.DOTALL | re.MULTILINE)
    counted = [(name, len(re.findall(r"^- +\S", body, re.MULTILINE))) for name, body in
               (m.groups() for m in sections)]
    if not counted:
        return False, f"CHANGELOG.md has no [Unreleased] or [{version}] section"
    name, entries = max(counted, key=lambda pair: pair[1])
    return entries > 0, f"[{name}] has {entries} entries"


def tests_pass():
    """The full suite, ruff (on the gate too) and shellcheck, as CI runs them
    (DEV_SETUP.md)."""
    py = f"{sys.version_info.major}.{sys.version_info.minor}"
    env = dict(os.environ, PYTHONPATH=f"{ROOT}/src:/usr/lib64/python{py}/site-packages:"
                                       f"/usr/lib/python{py}/site-packages")
    suite = run("systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=12G",
                "timeout", "1800", "xvfb-run", "-a", "dbus-run-session",
                "--config-file=tests/dbus-session.conf", "--", ".venv/bin/python", "-m",
                "pytest", "tests", "-q", "-p", "no:cacheprovider", env=env)
    run(".venv/bin/ruff", "check", "src/tuxtalk", "tests", os.path.basename(__file__))
    run("uvx", "--from", "shellcheck-py==0.11.0.1", "shellcheck", "-S", "warning",
        *run("git", "ls-files", "*.sh").split())
    last = (suite.strip().splitlines() or ["(no output)"])[-1]
    return True, f"test suite ({last}), ruff and shellcheck pass"


def _checked(check, *args):
    """(ok, what it found) of *check*(*args*), a FAIL with the reason when a
    command it needs fails."""
    try:
        return check(*args)
    except Failed as e:
        return False, f"{check.__name__}: {e}"


def main(argv):
    """Run every check for the release named in *argv* ("0.27", "0.27.1"),
    the test run left out with --quick; 0 only for READY."""
    if not argv or not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", argv[0]):
        print(__doc__)
        return 2
    version, quick = argv[0], "--quick" in argv
    checks = [_checked(tree_is_clean), _checked(nothing_left_open, version),
              _checked(something_paid_down, version), _checked(sweep_not_due),
              _checked(checked_through, version, "reviews"),
              _checked(checked_through, version, "texts"),
              _checked(changelog_has_the_release, version)]
    if not quick:
        checks.append(_checked(tests_pass))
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
