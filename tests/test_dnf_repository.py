"""TuxTalk's dnf repository (docs/rpm, served at https://tuxtalk.app/rpm/):
dnf must check every package and the index against TuxTalk's key, and the
fingerprint people are told to compare must be that key's."""
import configparser
import os
import re
import shutil
import subprocess

import pytest
from places import ROOT

REPO = ROOT / "docs/rpm"


def _key_fingerprint(gnupg_home):
    """The fingerprint of the published public key, read by gpg in an empty
    home of its own so nothing is imported anywhere."""
    if not shutil.which("gpg"):
        pytest.skip("gpg isn't installed")
    with_colons = subprocess.run(
        ["gpg", "--batch", "--show-keys", "--with-colons", str(REPO / "RPM-GPG-KEY-tuxtalk")],
        capture_output=True, text=True, check=True,
        env={**os.environ, "GNUPGHOME": str(gnupg_home)}).stdout
    return next(line.split(":")[9] for line in with_colons.splitlines()
                if line.startswith("fpr:"))


def _spaced(fingerprint):
    return " ".join(fingerprint[i:i + 4] for i in range(0, len(fingerprint), 4))


def test_dnf_checks_packages_and_index_against_the_published_key():
    repo = configparser.ConfigParser()
    repo.read(REPO / "tuxtalk.repo")
    section = repo["tuxtalk"]
    assert section["baseurl"] == "https://tuxtalk.app/rpm/"
    assert section["gpgcheck"] == "1" and section["repo_gpgcheck"] == "1"
    assert section["gpgkey"] == "https://tuxtalk.app/rpm/RPM-GPG-KEY-tuxtalk"


def test_automatic_updates_check_the_same_repository_with_the_key_already_here():
    """Nobody is there to compare a fingerprint: a key fetched from the
    website would let whoever controls the website install anything as root."""
    repo = configparser.ConfigParser()
    repo.read(ROOT / "packaging/dnf-update/tuxtalk-update.repo")
    section = repo["tuxtalk-update"]
    assert section["baseurl"] == "https://tuxtalk.app/rpm/"
    assert section["gpgcheck"] == "1" and section["repo_gpgcheck"] == "1"
    assert section["gpgkey"].startswith("file:///opt/talktype/")


def test_the_update_service_can_only_update_tuxtalk():
    """One package, from the one repository its folder holds: with the
    system's own read too, or one in dnf.conf, an update could pull in anything."""
    unit = (ROOT / "packaging/dnf-update/tuxtalk-update.service").read_text()
    commands = re.findall(r"^Exec\w+=(.*)$", unit, re.M)
    assert commands == ["/usr/bin/dnf -y --refresh --setopt=reposdir=/opt/talktype/dnf-update "
                        "--repo=tuxtalk-update upgrade tuxtalk"]
    repo = (ROOT / "packaging/dnf-update/tuxtalk-update.repo").read_text()
    assert re.findall(r"^\[(.*)\]$", repo, re.M) == ["tuxtalk-update"]


def test_the_fingerprint_people_compare_is_the_published_keys(tmp_path):
    fingerprint = _key_fingerprint(tmp_path)
    signing = (ROOT / "packaging/rpm-signing.sh").read_text()
    assert re.search(rf"^RPM_SIGNING_KEY={fingerprint}$", signing, re.M)
    for page in ("README.md", "docs/install.html", "CHANGELOG.md"):
        assert _spaced(fingerprint) in (ROOT / page).read_text(), page
