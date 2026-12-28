"""scripts/fresh-start-for-testing.sh stops TuxTalk's own programs and nothing else.

It force-kills whatever survives its first stop, so a loose pattern would also
kill an editor with a TuxTalk file open or a `tail -f` on the log.
"""
import re

import pytest
from places import ROOT

SCRIPT = ROOT / "scripts/fresh-start-for-testing.sh"
APP_PAT = re.search(r"^APP_PAT='(.*)'$", SCRIPT.read_text(), re.M).group(1)


@pytest.mark.parametrize("cmdline", [
    "/home/u/Projects/TalkType/.venv/bin/python -m tuxtalk.tray",
    "/home/u/Projects/TalkType/.venv/bin/python -m tuxtalk.app",
    "/usr/bin/python3 -m tuxtalk.parakeet_gpu_worker",
    "/opt/talktype/usr/bin/python3 -m tuxtalk.tray tray",
    "./TuxTalk-v0.15.0-x86_64.AppImage",
    "/home/u/AppImages/TalkType.AppImage",
    "/tmp/.mount_TuxTalAb12/usr/bin/ydotoold",
    "/home/u/.local/share/TuxTalk/whisper-vulkan/1.9.4/x/whisper-server --port 9",
    "/home/u/.local/share/TuxTalk-dev/ai/llama-b1/llama-server -m q.gguf",
    "/home/u/.local/share/TuxTalk/venv/bin/python /home/u/.local/share/TuxTalk/venv/bin/tuxtalk",
    "/usr/bin/python3.14 -u -m tuxtalk.app",
])
def test_app_programs_are_stopped(cmdline):
    assert re.search(APP_PAT, cmdline)


@pytest.mark.parametrize("cmdline", [
    "kate /home/u/Projects/TalkType/src/tuxtalk/app.py",
    "tail -f /tmp/tuxtalk-output.log",
    "less /home/u/.config/tuxtalk/tuxtalk.log",
    "bash -c ./scripts/fresh-start-for-testing.sh | tee /tmp/tuxtalk-fresh.log",
    "/usr/bin/python3 -m pytest tests",
    "kate /home/u/Downloads/TuxTalk-v0.30.AppImage.sha256",
    "less -m /home/u/.config/tuxtalk/tuxtalk.log",
    "less -m tuxtalk.log",
    "bash -c python -m tuxtalk.tray",
])
def test_other_programs_are_left_alone(cmdline):
    assert not re.search(APP_PAT, cmdline)


def test_the_check_uses_the_same_pattern():
    text = SCRIPT.read_text()
    assert 'pkill -f "tuxtalk|talktype"' not in text
    assert text.count('pgrep -f -- "$APP_PAT"') == 2


def test_a_source_install_stops_the_cleanup_before_anything_goes(tmp_path):
    """The README installs from source into ~/.local/share/TuxTalk/venv, the
    folder the cleanup deletes. Run up to the first step only, in a home of
    its own: nothing is stopped or deleted whatever the result."""
    import subprocess
    text = SCRIPT.read_text()
    preamble = text[:text.index("# 1. Kill all")]
    (tmp_path / ".local/share/TuxTalk/venv").mkdir(parents=True)
    result = subprocess.run(["bash", "-c", preamble], env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"},
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 1 and "installed from source" in result.stdout
