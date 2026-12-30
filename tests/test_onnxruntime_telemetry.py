"""onnxruntime's reports to Microsoft are off in every TuxTalk process.

It reads its switch once, as it loads, so each test looks at the switch at
that moment: a stand-in onnxruntime prints what it finds when it's imported.
"""
import os
import subprocess
import sys

import pytest

_STAND_IN = 'import os\nprint("switch:", os.environ.get("ORT_DISABLE_TELEMETRY"))\n'
_SWITCH = ("ORT_DISABLE_TELEMETRY", "TUXTALK_USERS_ORT_DISABLE_TELEMETRY")


def _switch_when_onnxruntime_loads(tmp_path, code, **settings):
    """What onnxruntime finds in its switch in a new Python that runs *code*."""
    (tmp_path / "onnxruntime.py").write_text(_STAND_IN)
    env = {k: v for k, v in os.environ.items() if k not in _SWITCH}
    env["PYTHONPATH"] = os.pathsep.join([str(tmp_path), *filter(None, sys.path)])
    out = subprocess.run([sys.executable, "-c", code], env={**env, **settings},
                         capture_output=True, text=True, timeout=60)
    found = [line for line in out.stdout.splitlines() if line.startswith("switch:")]
    assert out.returncode == 0 and found, out.stderr
    return found[0].removeprefix("switch: ")


@pytest.mark.parametrize("module", [
    "tuxtalk", "tuxtalk.audio.voice_detector", "tuxtalk.engines.parakeet_engine",
    "tuxtalk.app", "tuxtalk.prefs", "tuxtalk.transcribe_window"])
def test_the_reports_are_off_before_onnxruntime_loads(tmp_path, module):
    code = f"import {module}, onnxruntime"
    assert _switch_when_onnxruntime_loads(tmp_path, code) == "1"


def test_a_user_who_left_the_reports_on_still_has_them_off_in_tuxtalk(tmp_path):
    code = "import tuxtalk, onnxruntime"
    assert _switch_when_onnxruntime_loads(tmp_path, code, ORT_DISABLE_TELEMETRY="0") == "1"


def test_a_program_tuxtalk_starts_for_itself_has_them_off_too(tmp_path):
    """The engines and checks run as programs of their own, some without
    importing tuxtalk: they get the switch from TuxTalk's environment."""
    code = ("import tuxtalk, subprocess, sys;"
            " subprocess.run([sys.executable, '-c', 'import onnxruntime'], check=True)")
    assert _switch_when_onnxruntime_loads(tmp_path, code) == "1"
