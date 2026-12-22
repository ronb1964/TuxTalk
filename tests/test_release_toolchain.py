"""The repository must be able to build and release itself from a clean clone.

The scripts build-release.sh calls are the release toolchain, not dev scripts.
If any of them is left untracked (a .gitignore pattern can catch them), a fresh
clone dies immediately with "No such file or directory", and the ability to
ship lives only as untracked files on one machine.
"""

import re
import subprocess

import pytest
from places import ROOT


# Everything the documented release process in RELEASE.md needs in order to run.
REQUIRED_IN_GIT = [
    "build-release.sh",        # step 3
    "scripts/container-build.sh",      # called by build-release.sh
    "scripts/package-extension.sh",    # step 10
    "scripts/build-deb.sh",            # step 10
    "scripts/build-rpm.sh",            # step 10
    "scripts/publish-dnf-repo.sh",     # step 10, pushed in step 11
    "packaging/rpm-signing.sh",  # sourced by scripts/build-rpm.sh and scripts/publish-dnf-repo.sh
    "packaging/checksums.sh",  # sourced by the three step 10 scripts
    "packaging/pinned-download.sh",  # sourced by scripts/container-build.sh
    "packaging/collect-licenses.sh",  # run by scripts/container-build.sh
    "packaging/stage-from-appimage.sh",  # sourced by scripts/build-deb.sh, scripts/build-rpm.sh and
                                         # scripts/publish-dnf-repo.sh
    "packaging/before-remove.sh",  # handed to fpm by scripts/build-deb.sh and scripts/build-rpm.sh
    "scripts/vulkan-engine-container.sh",  # run by scripts/build-vulkan-engine.sh
    "scripts/fresh-start-for-testing.sh",  # step 6
]


def tracked_files():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    return set(out.stdout.split())


@pytest.mark.parametrize("path", REQUIRED_IN_GIT)
def test_release_toolchain_is_tracked(path):
    assert path in tracked_files(), (
        f"{path} is needed to build or release TuxTalk but is not in git. "
        f"A fresh clone cannot ship a release without it."
    )


# A script another one runs: "bash x.sh", "source x.sh" or ". x.sh", with
# /build/ (the project inside the build container), a variable holding the
# project's folder ($PROJECT_DIR/) or ./ in front, and "./x.sh" or
# "./scripts/x.sh" anywhere, all from the project root.
_RUNS = re.compile(r'(?:\bbash|\bsource|^\s*\.)\s+"?(?:\$\{?\w+\}?/|/build/|\./)?'
                   r'([\w./-]+\.(?:sh|py))|(?<![\w/.])\./([\w/-]+\.(?:sh|py))', re.M)

BUILD_SCRIPTS = ["build-release.sh", "scripts/container-build.sh", "scripts/build-deb.sh",
                 "scripts/build-rpm.sh", "scripts/publish-dnf-repo.sh",
                 "scripts/package-extension.sh"]


@pytest.mark.parametrize("script", BUILD_SCRIPTS)
def test_every_file_a_build_script_sources_is_seen(script):
    """A sourced file the pattern can't read goes unchecked by the test below."""
    for line in (ROOT / script).read_text().splitlines():
        if re.match(r'\s*(?:source|\.)\s', line):
            assert _RUNS.search(line), f"{script}: the check can't read {line.strip()!r}"


@pytest.mark.parametrize("script", BUILD_SCRIPTS)
def test_build_script_calls_nothing_that_is_missing_from_git(script):
    """Catches a new dependency being added and left untracked, or not
    added at all."""
    tracked = tracked_files()
    called = {sourced or run for sourced, run in _RUNS.findall((ROOT / script).read_text())}
    missing = sorted(name for name in called if name not in tracked)
    assert not missing, f"{script} runs files that aren't in git: {missing}"
