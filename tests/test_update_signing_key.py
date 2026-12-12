"""Check for Updates on openSUSE: zypper refuses a package signed by a key it
doesn't know, so root adds TuxTalk's own signing key before installing the
.rpm (update_install._key_to_import, _ROOT_INSTALL_SCRIPT), as the README
tells people to do by hand. These run the real root script as this user,
with a stand-in rpm that records what it was asked."""
import hashlib
import os
import subprocess
from pathlib import Path

from tuxtalk import update_install

ROOT = Path(__file__).resolve().parent.parent


def test_the_key_tuxtalk_adds_is_the_one_the_readme_points_to():
    bundled = Path(update_install.RPM_KEY_FILE).read_bytes()
    assert bundled == (ROOT / "docs" / "rpm" / "RPM-GPG-KEY-tuxtalk").read_bytes()


def test_only_zypper_gets_the_key():
    assert update_install._key_to_import(["env", "ZYPP_LOCK_TIMEOUT=120", "zypper",
                                          "--non-interactive", "install"]) \
        == update_install.RPM_KEY_FILE
    assert update_install._key_to_import(["dnf", "install", "-y"]) == "-"
    assert update_install._key_to_import(["apt", "install", "-y"]) == "-"


def _run_root_script(tmp_path, key, key_known, import_works=True):
    """The script with a stand-in rpm (rpm -q answers *key_known*, --import
    *import_works*) and a package manager that records it ran: (exit code,
    rpm's calls, whether the package manager ran)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "rpm-calls"
    (bin_dir / "rpm").write_text(
        f'#!/bin/sh\necho "$@" >> {calls}\n'
        f'[ "$1" = -q ] && exit {0 if key_known else 1}\n'
        f'exit {0 if import_works else 1}\n')
    (bin_dir / "rpm").chmod(0o755)
    installed = tmp_path / "installed"
    package = tmp_path / "tuxtalk.rpm"
    package.write_bytes(b"package")
    sha256 = hashlib.sha256(b"package").hexdigest()
    env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}")
    result = subprocess.run(
        ["/bin/bash", "-s", "--", str(package), sha256, "7", key, "sh", "-c",
         f'touch {installed}', "manager"],
        input=update_install._ROOT_INSTALL_SCRIPT, text=True, env=env,
        capture_output=True, timeout=30)
    said = calls.read_text().split("\n") if calls.exists() else []
    return result.returncode, [line for line in said if line], installed.exists()


def test_root_adds_the_key_when_zypper_doesnt_know_it(tmp_path):
    code, rpm_calls, installed = _run_root_script(tmp_path, update_install.RPM_KEY_FILE,
                                                  key_known=False)
    assert code == 0 and installed
    assert rpm_calls[0] == "-q gpg-pubkey-b5ad1597"
    assert rpm_calls[1].startswith("--import ") and rpm_calls[1].endswith("/key")


def test_root_leaves_a_key_already_there_alone(tmp_path):
    code, rpm_calls, installed = _run_root_script(tmp_path, update_install.RPM_KEY_FILE,
                                                  key_known=True)
    assert code == 0 and installed
    assert rpm_calls == ["-q gpg-pubkey-b5ad1597"]


def test_dnf_and_apt_updates_add_no_key(tmp_path):
    code, rpm_calls, installed = _run_root_script(tmp_path, "-", key_known=False)
    assert code == 0 and installed and rpm_calls == []


def test_a_key_that_wont_import_stops_the_update_before_zypper(tmp_path):
    code, rpm_calls, installed = _run_root_script(tmp_path, update_install.RPM_KEY_FILE,
                                                  key_known=False, import_works=False)
    assert code != 0 and not installed
