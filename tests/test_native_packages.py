"""The .deb and the .rpm install the same tree, staged by one shared script
(packaging/stage-from-appimage.sh) from the release AppImage; the .rpm is
signed, and scripts/publish-dnf-repo.sh writes the dnf repository's signed index.

These run the real build scripts on a stand-in AppImage in a copy of the
project, with stand-ins for fpm and rpmbuild that record the tree they were
handed, and for the signing tools, so what each package would install is
checked, not the scripts' text.
"""
import configparser
import hashlib
import itertools
import os
import re
import shutil
import stat
import subprocess

import pytest
from places import ROOT
from shell_stubs import recorders

VERSION = "9.9.9"

# Writes the extracted tree an AppImage leaves in the current folder, with
# its licenses (unless TUXTALK_NO_LICENSES) and a file only its owner can read.
FAKE_APPIMAGE = """#!/bin/sh
[ "$1" = --appimage-extract ] || exit 2
mkdir -p squashfs-root/usr/lib squashfs-root/usr/share/licenses/tuxtalk \
         squashfs-root/usr/share/licenses/wl-clipboard
printf '#!/bin/sh\\n' > squashfs-root/AppRun
chmod 755 squashfs-root/AppRun
echo private > squashfs-root/usr/lib/update_checker.py
chmod 600 squashfs-root/usr/lib/update_checker.py
if [ -z "$TUXTALK_NO_LICENSES" ]; then
    echo "MIT License" > squashfs-root/usr/share/licenses/tuxtalk/LICENSE
    echo "# Third-party" > squashfs-root/usr/share/licenses/tuxtalk/THIRD_PARTY_LICENSES.md
    echo "GPL" > squashfs-root/usr/share/licenses/wl-clipboard/COPYING
fi
"""

# fpm: keeps its arguments, copies the staged tree (-C) and its after-install
# script to $RECORD, and writes the package (-p).
FAKE_FPM = """#!/bin/bash
printf '%s\\0' "$@" > "$RECORD/fpm-args"
while [ $# -gt 0 ]; do
    case "$1" in
        -C) stage="$2"; shift ;;
        -p) out="$2"; shift ;;
        --after-install) post="$2"; shift ;;
    esac
    shift
done
cp -a "$stage" "$RECORD/tree"
cp "$post" "$RECORD/postinst.sh"
echo package > "$out"
"""


# rpmsign: "signs" by appending a line, so the file changes as a real
# signature changes it, and records the key it was asked to sign with.
FAKE_RPMSIGN = """#!/bin/bash
printf '%s\\0' "$@" > "$RECORD/rpmsign-args"
[ -n "$TUXTALK_SIGN_FAILS" ] && exit 1
for last; do :; done
echo signed >> "$last"
"""

# gpg: has the signing key's private half unless TUXTALK_NO_KEY is set, and
# writes what it's asked to (--output): a signature, a dearmored key.
FAKE_GPG = """#!/bin/bash
[ -z "$TUXTALK_NO_KEY" ] || exit 2
while [ $# -gt 0 ]; do
    [ "$1" = --output ] && { echo gpg-made > "$2"; shift; }
    shift
done
exit 0
"""

# rpmkeys: records each call; a package checks out once the stand-in rpmsign
# has signed it, unless TUXTALK_BAD_SIGNATURE says its signature is wrong.
FAKE_RPMKEYS = """#!/bin/bash
echo "$*" >> "$RECORD/rpmkeys-calls"
case " $* " in
    *" --checksig "*) for last; do :; done
                      [ -z "$TUXTALK_BAD_SIGNATURE" ] && grep -q '^signed$' "$last" &&
                          echo "$last: digests signatures OK" ;;
esac
exit 0
"""

# createrepo_c: records its arguments and writes an index into the folder.
FAKE_CREATEREPO = """#!/bin/bash
printf '%s\\0' "$@" > "$RECORD/createrepo-args"
for last; do :; done
mkdir -p "$last/repodata"
echo index > "$last/repodata/repomd.xml"
"""

# gpgv: the index's signature checks out unless TUXTALK_BAD_INDEX_SIGNATURE,
# when it says why on stderr, as the real one does.
FAKE_GPGV = """#!/bin/sh
echo "$*" > "$RECORD/gpgv-args"
[ -z "$TUXTALK_BAD_INDEX_SIGNATURE" ] && exit 0
echo "gpgv: BAD signature from TuxTalk" >&2
exit 1
"""

# The key the .rpm is signed with, as the build scripts name it.
SIGNING_KEY = re.search(r"^RPM_SIGNING_KEY=(\w+)$",
                        (ROOT / "packaging/rpm-signing.sh").read_text(), re.M).group(1)


@pytest.fixture
def project(tmp_path):
    """A copy of what the build scripts read, with a stand-in AppImage, fpm,
    rpmbuild and signing tools: (the project folder, its environment, the record)."""
    copy = tmp_path / "project"
    copy.mkdir()
    for name in ("scripts/build-deb.sh", "scripts/build-rpm.sh", "scripts/publish-dnf-repo.sh",
                 "pyproject.toml", "io.github.ronb1964.TuxTalk.desktop", "io.github.ronb1964.TuxTalk.png"):
        (copy / name).parent.mkdir(exist_ok=True)
        shutil.copy2(ROOT / name, copy / name)
    shutil.copytree(ROOT / "packaging", copy / "packaging")
    (copy / "docs/rpm").mkdir(parents=True)
    shutil.copy2(ROOT / "docs/rpm/RPM-GPG-KEY-tuxtalk", copy / "docs/rpm")
    (copy / "icons").mkdir()
    shutil.copy2(ROOT / "icons/OFFICIAL_ICON_DO_NOT_CHANGE.svg", copy / "icons")
    (copy / "pyproject.toml").write_text(f'[tool.poetry]\nversion = "{VERSION}"\n')
    appimage = copy / f"TuxTalk-v{VERSION}-x86_64.AppImage"
    appimage.write_text(FAKE_APPIMAGE)
    appimage.chmod(0o755)
    home_bin = tmp_path / "home" / "bin"
    home_bin.mkdir(parents=True)
    (home_bin / "fpm").write_text(FAKE_FPM)
    (home_bin / "rpmbuild").write_text("#!/bin/sh\n")
    (home_bin / "rpmsign").write_text(FAKE_RPMSIGN)
    (home_bin / "gpg").write_text(FAKE_GPG)
    (home_bin / "rpmkeys").write_text(FAKE_RPMKEYS)
    (home_bin / "createrepo_c").write_text(FAKE_CREATEREPO)
    (home_bin / "gpgv").write_text(FAKE_GPGV)
    for tool in home_bin.iterdir():
        tool.chmod(0o755)
    record = tmp_path / "record"
    record.mkdir()
    # The stand-ins first: no test may reach the real signing tools and key.
    env = {"PATH": f"{home_bin}:/usr/bin:/bin", "HOME": str(tmp_path / "home"),
           "RECORD": str(record)}
    return copy, env, record


def _build(project, script, **extra):
    copy, env, _record = project
    return subprocess.run(["bash", str(copy / script)], cwd=copy, env={**env, **extra},
                          capture_output=True, text=True, timeout=60)


def _fpm_option(project, flag):
    """Every value fpm was given for *flag*, in order."""
    args = (project[2] / "fpm-args").read_text().split("\0")[:-1]
    return [value for option, value in itertools.pairwise(args) if option == flag]


def _desktop_exec_lines(tree):
    entry = tree / "usr/share/applications/io.github.ronb1964.TuxTalk.desktop"
    return [line for line in entry.read_text().splitlines() if line.startswith("Exec=")]


@pytest.mark.parametrize("script", ["scripts/build-deb.sh", "scripts/build-rpm.sh"])
def test_both_packages_install_the_appimage_tree_and_its_launchers(project, script):
    built = _build(project, script)
    assert built.returncode == 0, built.stderr
    tree = project[2] / "tree"
    # The folder keeps its pre-rename name: an upgrade replaces files in
    # place instead of deleting what a running 0.14.x tray imports from.
    assert (tree / "opt/talktype/AppRun").is_file()
    launcher = tree / "usr/bin/tuxtalk"
    assert os.access(launcher, os.X_OK)
    assert 'exec /opt/talktype/AppRun "$@"' in launcher.read_text()   # --toggle reaches the tray
    assert os.readlink(tree / "usr/bin/talktype") == "tuxtalk"         # the pre-rename command
    # Every Exec runs the launcher; the shortcuts keep their own arguments.
    assert _desktop_exec_lines(tree) == [
        "Exec=tuxtalk tray", "Exec=tuxtalk --open preferences", "Exec=tuxtalk --open transcribe",
        "Exec=tuxtalk --open help", "Exec=tuxtalk --quit"]
    assert (tree / "usr/share/icons/hicolor/scalable/apps/io.github.ronb1964.TuxTalk.svg").is_file()
    assert (tree / "usr/share/pixmaps/io.github.ronb1964.TuxTalk.png").is_file()


@pytest.mark.parametrize("script", ["scripts/build-deb.sh", "scripts/build-rpm.sh"])
def test_nothing_installs_readable_only_by_root(project, script):
    """A 0600 install/update_checker.py once landed as root:root 0600 and broke
    Preferences, About and Check for Updates for the user."""
    assert _build(project, script).returncode == 0
    mode = (project[2] / "tree/opt/talktype/usr/lib/update_checker.py").stat().st_mode
    assert mode & stat.S_IROTH and not mode & stat.S_IXOTH


@pytest.mark.parametrize("script, licenses", [
    ("scripts/build-deb.sh", {"usr/share/doc/tuxtalk/copyright",
                              "usr/share/doc/tuxtalk/THIRD_PARTY_LICENSES.md"}),
    ("scripts/build-rpm.sh", {"usr/share/licenses/tuxtalk/LICENSE",
                              "usr/share/licenses/tuxtalk/THIRD_PARTY_LICENSES.md"}),
])
def test_each_package_files_the_license_where_its_distro_looks(project, script, licenses):
    assert _build(project, script).returncode == 0
    tree = project[2] / "tree"
    for path in licenses:
        assert (tree / path).is_file(), path
    if script == "scripts/build-deb.sh":
        assert (tree / "usr/share/doc/tuxtalk/copyright").read_text().startswith("MIT License")


@pytest.mark.parametrize("script", ["scripts/build-deb.sh", "scripts/build-rpm.sh"])
def test_an_appimage_without_its_licenses_is_refused(project, script):
    built = _build(project, script, TUXTALK_NO_LICENSES="1")
    assert built.returncode != 0
    assert "rebuild it with ./scripts/build-release.sh" in built.stderr
    assert not (project[2] / "tree").exists()


@pytest.mark.parametrize("script", ["scripts/build-deb.sh", "scripts/build-rpm.sh"])
def test_the_after_install_script_never_fails_an_install(project, script):
    assert _build(project, script).returncode == 0
    post = project[2] / "postinst.sh"
    assert subprocess.run(["sh", "-n", str(post)]).returncode == 0
    assert post.read_text().rstrip().endswith("exit 0")


@pytest.mark.parametrize("args, says", [
    (["configure", "0.29.0"], True), (["configure"], False),    # dpkg: upgrade, install
    (["2"], True), (["1"], False)])                              # rpm: upgrade, install
def test_an_upgrade_says_to_restart_tuxtalk(project, args, says):
    """A running TuxTalk loads some files only when first used, so once its
    package is upgraded under it the next of those fails until it restarts."""
    assert _build(project, "scripts/build-deb.sh").returncode == 0
    ran = subprocess.run(["/bin/sh", str(project[2] / "postinst.sh"), *args],
                         env={"PATH": ""}, capture_output=True, text=True, check=False)
    assert ran.returncode == 0 and ("Restart TuxTalk" in ran.stdout) is says


@pytest.mark.parametrize("args, systemctl_fails, runs", [
    (["1"], 0, ["systemctl"]), (["1"], 1, ["systemctl", "rm"]),        # rpm: install
    (["2"], 0, []),                                                    # and upgrade
    (["configure"], 0, []), (["configure", "0.29.0"], 0, [])])         # dpkg has no such timer
def test_a_first_install_starts_with_automatic_updates_off(
        project, tmp_path, args, systemctl_fails, runs):
    """Gone back to a version from before the timer with it still on, and
    that one removed: the link stayed, and the next install updated by
    itself without having asked. The timer may run on too, so it's stopped;
    where systemctl can't, the link still goes. An upgrade keeps the choice."""
    assert _build(project, "scripts/build-rpm.sh").returncode == 0
    fake, ran = tmp_path / "bin", tmp_path / "ran"
    fake.mkdir()
    recorders(fake, ("rm", "systemctl"), ran, {"systemctl": systemctl_fails})
    subprocess.run(["/bin/sh", str(project[2] / "postinst.sh"), *args], check=True,
                   env={"PATH": str(fake)}, capture_output=True)
    (timer,) = (ROOT / "packaging/dnf-update").glob("*.timer")
    said = {"systemctl": f"systemctl disable --now {timer.name}",
            "rm": f"rm -f /etc/systemd/system/timers.target.wants/{timer.name}"}
    assert (ran.read_text().splitlines() if ran.exists() else []) == [said[c] for c in runs]


@pytest.mark.parametrize("script", ["scripts/build-deb.sh", "scripts/build-rpm.sh"])
def test_without_the_appimage_it_says_to_build_it_first(project, script):
    (project[0] / f"TuxTalk-v{VERSION}-x86_64.AppImage").unlink()
    built = _build(project, script)
    assert built.returncode != 0 and "Run ./scripts/build-release.sh first" in built.stderr


@pytest.mark.parametrize("script, package", [
    ("scripts/build-deb.sh", f"tuxtalk_{VERSION}_amd64.deb"),
    ("scripts/build-rpm.sh", f"tuxtalk-{VERSION}-1.x86_64.rpm")])
def test_the_package_gets_its_checksum_for_the_updater(project, script, package):
    assert _build(project, script).returncode == 0
    sums = (project[0] / "SHA256SUMS.txt").read_text()
    digest = hashlib.sha256((project[0] / package).read_bytes()).hexdigest()
    assert sums.split() == [digest, package]


def _listing(tree, license_folder):
    """Every path in *tree* with its mode and what it holds (a link's target,
    a file's SHA256), leaving out the package's own license folder, the one
    place the two may differ."""
    listed = {}
    for path in sorted(tree.rglob("*")):
        relative = str(path.relative_to(tree))
        if relative == license_folder or relative.startswith(license_folder + "/"):
            continue
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            held = os.readlink(path)
        elif stat.S_ISREG(mode):
            held = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            held = None
        listed[relative] = (oct(mode), held)
    return listed


# What automatic updates need, which only dnf can do (packaging/dnf-update).
DNF_UPDATE = ("opt/talktype/dnf-update", "usr/lib")


def test_the_deb_and_the_rpm_install_the_same_tree(project):
    """Staged by one script, so nothing drifts between them (the copies
    had begun to: a dependency, a comment, the order of two steps). Only
    the .rpm has what dnf's automatic updates need."""
    record = project[2]
    trees = {}
    for script, licenses in (("scripts/build-deb.sh", "usr/share/doc"),
                             ("scripts/build-rpm.sh", "usr/share/licenses")):
        assert _build(project, script).returncode == 0
        for part in DNF_UPDATE:
            assert (record / "tree" / part).exists() is ("rpm" in script)
            shutil.rmtree(record / "tree" / part, ignore_errors=True)
        trees[script] = _listing(record / "tree", licenses)
        shutil.rmtree(record / "tree")
    assert trees["scripts/build-deb.sh"] == trees["scripts/build-rpm.sh"]
    assert "opt/talktype/AppRun" in trees["scripts/build-deb.sh"]


def test_the_rpm_brings_automatic_updates_turned_off(project):
    """The timer, the service and the repository it reads, with the key the
    packages are signed with. No link in timers.target.wants and nothing in
    the after-install script: turning them on is the user's choice."""
    assert _build(project, "scripts/build-rpm.sh").returncode == 0
    tree = project[2] / "tree"
    units = tree / "usr/lib/systemd/system"
    assert {unit.name for unit in units.iterdir()} == {"tuxtalk-update.service",
                                                       "tuxtalk-update.timer"}
    command = re.search(r"^ExecStart=(.*)$", (units / "tuxtalk-update.service").read_text(), re.M)
    folder = re.search(r"--setopt=reposdir=/(\S+)", command[1])[1]
    repo = configparser.ConfigParser()
    repo.read(next((tree / folder).glob("*.repo")))
    key = tree / repo["tuxtalk-update"]["gpgkey"].removeprefix("file:///")
    assert key.read_bytes() == (ROOT / "docs/rpm/RPM-GPG-KEY-tuxtalk").read_bytes()
    assert stat.S_IMODE(key.stat().st_mode) == 0o644
    assert "enable" not in (project[2] / "postinst.sh").read_text()


@pytest.mark.parametrize("script", ["scripts/build-deb.sh", "scripts/build-rpm.sh"])
def test_both_packages_replace_the_talktype_package(project, script):
    """apt and dnf move a 0.14.x talktype install over to tuxtalk."""
    assert _build(project, script).returncode == 0
    assert _fpm_option(project, "-n") == ["tuxtalk"]
    assert _fpm_option(project, "--replaces") == ["talktype < 0.15.0"]
    assert _fpm_option(project, "--conflicts") == ["talktype < 0.15.0"]
    assert _fpm_option(project, "--provides") == ["talktype"]


@pytest.mark.parametrize("script, pactl", [
    # Zorin OS has no pactl, so "turn other sounds down" did nothing there.
    ("scripts/build-deb.sh", "pulseaudio-utils"),
    # By path, which Fedora (pulseaudio-utils) and openSUSE resolve to their
    # own package: the .rpm had no pactl dependency at all.
    ("scripts/build-rpm.sh", "/usr/bin/pactl"),
])
def test_both_packages_bring_pactl_for_turning_other_sounds_down(project, script, pactl):
    assert _build(project, script).returncode == 0
    assert pactl in _fpm_option(project, "--depends")


def test_the_rpm_is_signed_with_the_tuxtalk_key(project):
    assert _build(project, "scripts/build-rpm.sh").returncode == 0
    args = (project[2] / "rpmsign-args").read_text().split("\0")
    assert "--addsign" in args
    assert f"_gpg_name {SIGNING_KEY}" in args
    assert (project[0] / f"tuxtalk-{VERSION}-1.x86_64.rpm").read_text().endswith("signed\n")
    # Checked against the published key alone, in a database of its own.
    import_call, check_call = (project[2] / "rpmkeys-calls").read_text().splitlines()
    assert "--dbpath" in import_call and "--dbpath" in check_call
    assert import_call.endswith("--import " + str(project[0] / "docs/rpm/RPM-GPG-KEY-tuxtalk"))


def test_without_the_signing_key_no_rpm_is_built(project):
    built = _build(project, "scripts/build-rpm.sh", TUXTALK_NO_KEY="1")
    assert built.returncode != 0 and "package-signing key" in built.stderr
    assert not list(project[0].glob("*.rpm"))


@pytest.mark.parametrize("failure", ["TUXTALK_SIGN_FAILS", "TUXTALK_BAD_SIGNATURE"])
def test_an_rpm_that_isnt_signed_right_is_removed_not_left_unsigned(project, failure):
    """Signing that fails, or a signature that doesn't check out against the
    published key: no .rpm is left to upload, and no checksum for one."""
    built = _build(project, "scripts/build-rpm.sh", **{failure: "1"})
    assert built.returncode != 0 and "couldn't be signed" in built.stderr
    assert not list(project[0].glob("*.rpm"))
    assert not (project[0] / "SHA256SUMS.txt").exists()


# --- scripts/publish-dnf-repo.sh: the dnf repository's index ----------------------------

RELEASE = f"https://github.com/ronb1964/TuxTalk/releases/download/v{VERSION}/"


@pytest.fixture
def built_rpm(project):
    """The project with its .rpm built and signed, and an index already
    published for an earlier version (docs/rpm/repodata)."""
    assert _build(project, "scripts/build-rpm.sh").returncode == 0
    old = project[0] / "docs/rpm/repodata"
    old.mkdir()
    (old / "repomd.xml").write_text("the earlier version's index")
    return project


def _index(project):
    return (project[0] / "docs/rpm/repodata/repomd.xml").read_text()


def test_the_index_points_at_the_release_and_is_signed(built_rpm):
    published = _build(built_rpm, "scripts/publish-dnf-repo.sh")
    assert published.returncode == 0, published.stderr
    args = (built_rpm[2] / "createrepo-args").read_text().split("\0")
    assert args[args.index("--baseurl") + 1] == RELEASE
    assert "--general-compress-type=gz" in args     # older dnf and zypper can't read zstd
    assert _index(built_rpm) == "index\n"
    assert (built_rpm[0] / "docs/rpm/repodata/repomd.xml.asc").is_file()
    assert "--keyring" in (built_rpm[2] / "gpgv-args").read_text()


@pytest.mark.parametrize("why, how, said", [
    ("an unsigned rpm", {"TUXTALK_BAD_SIGNATURE": "1"}, "isn't signed with the TuxTalk key"),
    ("an index whose signature doesn't check out", {"TUXTALK_BAD_INDEX_SIGNATURE": "1"},
     "gpgv: BAD signature from TuxTalk"),
])
def test_a_bad_signature_leaves_the_published_index_alone(built_rpm, why, how, said):
    """And says why: for the index, what gpgv found."""
    published = _build(built_rpm, "scripts/publish-dnf-repo.sh", **how)
    assert published.returncode != 0, why
    assert said in published.stderr
    assert _index(built_rpm) == "the earlier version's index"


def test_an_rpm_built_again_since_its_checksum_isnt_indexed(built_rpm):
    """The release uploads the .rpm SHA256SUMS.txt lists: an index made from
    another build names a checksum dnf would refuse."""
    rpm = built_rpm[0] / f"tuxtalk-{VERSION}-1.x86_64.rpm"
    rpm.write_text("rebuilt\n" + rpm.read_text())
    published = _build(built_rpm, "scripts/publish-dnf-repo.sh")
    assert published.returncode != 0 and "SHA256SUMS.txt" in published.stderr
    assert _index(built_rpm) == "the earlier version's index"
