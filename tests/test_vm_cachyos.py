"""The CachyOS flows (tests/vm/cachyos.py) test what this checkout would
release, before its tag exists, with the README's own words.

In the 0.28 round they were one-off scripts with the version, the archive's
checksum and the expected files typed in by hand.
"""
import hashlib
import subprocess

import pytest
from conftest import import_vm_tool

pytest.importorskip("tomllib", reason="the VM harness needs Python 3.11 or newer")
flow = import_vm_tool("cachyos_flow")
source = import_vm_tool("cachyos_source")


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    """prepare() run into a folder of the test's own."""
    for name, path in {"FOLDER": tmp_path, "SERVE": tmp_path / "serve", "AUR": tmp_path / "aur",
                       "DATA_FILES": tmp_path / "data-files.txt"}.items():
        monkeypatch.setattr(flow, name, path)
    flow.prepare()
    return tmp_path


def test_makepkg_gets_this_checkouts_archive_with_its_checksum(prepared):
    archive = prepared / "aur/tuxtalk" / f"tuxtalk-{flow.VERSION}.tar.gz"
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert f"sha256sums=('{digest}')" in (prepared / "aur/tuxtalk/PKGBUILD").read_text()
    listed = subprocess.run(["tar", "tzf", str(archive)], capture_output=True, text=True,
                            check=True).stdout.split()
    assert f"TuxTalk-{flow.VERSION}/pyproject.toml" in listed
    # The repo's own PKGBUILD keeps the published release's checksum.
    assert f"sha256sums=('{digest}')" not in (flow.REPO / "aur/tuxtalk/PKGBUILD").read_text()


def test_a_second_run_the_same_day_gets_the_new_head(prepared):
    """The folder is the day's: a run after a fix tested the morning's code."""
    archive = prepared / f"TuxTalk-{flow.VERSION}.tar.gz"
    archive.write_bytes(b"this morning's")
    flow.prepare()
    assert archive.read_bytes() != b"this morning's"
    assert (prepared / "serve" / f"v{flow.VERSION}.tar.gz").read_bytes() == archive.read_bytes()


def test_the_source_steps_get_the_files_under_githubs_names(prepared):
    served = {path.name for path in (prepared / "serve").iterdir()}
    assert served == {f"v{flow.VERSION}.tar.gz", "source-install-constraints.txt"}


def test_the_data_files_listed_are_the_ones_the_repo_ships(prepared):
    listed = (prepared / "data-files.txt").read_text().split()
    assert "fonts/tuxtalk-emoji.ttf" in listed
    assert not [name for name in listed if name.endswith(".py")]
    # The wake word's models are downloaded on first use (wake_models.py), never shipped.
    assert not [name for name in listed if name.startswith("models/wake/")]


def test_the_readme_steps_run_as_written_but_from_the_vm():
    pacman, venv, pip, link = source.readme_steps()
    assert pacman.startswith("sudo -n pacman -S --noconfirm --needed python ")
    assert venv == "python3 -m venv --system-site-packages ~/.local/share/TuxTalk/venv"
    assert "github" not in pip
    assert pip.startswith("~/.local/share/TuxTalk/venv/bin/python -m pip install -c "
                          f"{source.BASE}/source-install-constraints.txt {source.BASE}/v")
    assert link.startswith("mkdir -p ~/.local/bin && ln -sf ")


def test_a_command_reaches_bash_untouched_by_fish():
    """CachyOS's login shell is fish, which reads quotes, $(...) and
    backslashes its own way."""
    sent = []
    vm = flow.BashVM(flow.CACHY)
    command = "grep -E 'a|b' ~/x && echo \"$(date)\" \\\n 'it''s'"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(flow.VM, "ssh", lambda self, line, **kw: sent.append(line))
        vm.ssh(command)
    encoded = sent[0].split("echo ")[1].split(" |")[0]
    decoded = subprocess.run(["base64", "-d"], input=encoded, capture_output=True, text=True,
                             check=True).stdout
    assert decoded == command
    assert "'" not in sent[0] and "\\" not in sent[0]
