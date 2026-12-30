"""The environment of programs TuxTalk starts: no trace of TuxTalk's own."""
import os
import subprocess
import sys

import pytest

from tuxtalk.install import update_checker
from tuxtalk.apps.launch_env import clean


def test_appimage_python_and_libraries_are_gone():
    env = clean({"APPDIR": "/tmp/.mount_X", "PYTHONHOME": "/tmp/.mount_X/usr",
                 "PYTHONPATH": "/x", "GI_TYPELIB_PATH": "/x",
                 "LD_LIBRARY_PATH": "/tmp/.mount_X/usr/lib:/opt/mine/lib",
                 "PATH": "/tmp/.mount_X/usr/bin:/usr/bin", "APPIMAGE": "/a", "ARGV0": "a",
                 "OWD": "/"})
    assert "PYTHONHOME" not in env and "PYTHONPATH" not in env and "APPDIR" not in env
    assert "GI_TYPELIB_PATH" not in env and "APPIMAGE" not in env
    assert "ARGV0" not in env and "OWD" not in env
    assert env["LD_LIBRARY_PATH"] == "/opt/mine/lib" and env["PATH"] == "/usr/bin"


def _package_tree(root):
    """A stand-in for /opt/talktype, where the .deb and .rpm run AppRun
    straight, without the AppImage runtime that sets APPDIR."""
    (root / "usr").mkdir(parents=True)
    (root / "AppRun").write_text("#!/bin/sh\n")
    return str(root)


def test_the_packages_python_and_libraries_are_gone(tmp_path):
    tree = _package_tree(tmp_path / "opt" / "talktype")
    env = clean({"PYTHONHOME": f"{tree}/usr", "LD_LIBRARY_PATH": f"{tree}/usr/lib:/opt/mine/lib",
                 "PATH": f"{tree}/usr/bin:/usr/bin"}, venv="")
    assert "PYTHONHOME" not in env
    assert env["LD_LIBRARY_PATH"] == "/opt/mine/lib" and env["PATH"] == "/usr/bin"


def test_a_pythonhome_of_the_users_own_keeps_their_path(tmp_path):
    """Only AppRun's folder is TuxTalk's: a PYTHONHOME of /usr/local must
    not take /usr/bin off PATH."""
    env = clean({"PYTHONHOME": "/usr/local", "PATH": "/usr/local/bin:/usr/bin"}, venv="")
    assert env["PATH"] == "/usr/local/bin:/usr/bin"


def test_the_users_own_path_entries_keep_their_order():
    env = clean({"APPDIR": "/mnt/x", "PATH": "/b:/mnt/x/usr/bin:/a:/mnt/x/usr/sbin:/c"})
    assert env["PATH"] == "/b:/a:/c"


def test_an_emptied_library_path_is_removed_not_left_blank():
    env = clean({"APPDIR": "/mnt/x", "LD_LIBRARY_PATH": "/mnt/x/usr/lib"})
    assert "LD_LIBRARY_PATH" not in env


def test_library_path_outside_an_appimage_is_untouched():
    assert clean({"LD_LIBRARY_PATH": "/opt/mine/lib"})["LD_LIBRARY_PATH"] == "/opt/mine/lib"


def test_users_gdk_backend_comes_back():
    assert "GDK_BACKEND" not in clean({"GDK_BACKEND": "x11", "TUXTALK_USERS_GDK_BACKEND": ""})
    env = clean({"GDK_BACKEND": "x11", "TUXTALK_USERS_GDK_BACKEND": "wayland"})
    assert env["GDK_BACKEND"] == "wayland"
    assert "TUXTALK_USERS_GDK_BACKEND" not in env


def test_cuda_hidden_by_tuxtalk_only():
    env = clean({"CUDA_VISIBLE_DEVICES": "", "TUXTALK_SET_CUDA_VISIBLE_DEVICES": "1"})
    assert "CUDA_VISIBLE_DEVICES" not in env
    assert "TUXTALK_SET_CUDA_VISIBLE_DEVICES" not in env
    assert clean({"CUDA_VISIBLE_DEVICES": "1"})["CUDA_VISIBLE_DEVICES"] == "1"
    # The user's own value, hidden by TuxTalk with no CUDA it could use.
    hidden = clean({"CUDA_VISIBLE_DEVICES": "", "TUXTALK_SET_CUDA_VISIBLE_DEVICES": "1",
                    "TUXTALK_USERS_CUDA_VISIBLE_DEVICES": "1"})
    assert hidden == {"CUDA_VISIBLE_DEVICES": "1"}


def test_certificate_list_set_by_tuxtalk_only():
    env = clean({"SSL_CERT_FILE": "/etc/ssl/cert.pem", "TUXTALK_SET_SSL_CERT_FILE": "1"})
    assert "SSL_CERT_FILE" not in env
    assert "TUXTALK_SET_SSL_CERT_FILE" not in env
    assert clean({"SSL_CERT_FILE": "/mine.pem"})["SSL_CERT_FILE"] == "/mine.pem"


@pytest.mark.parametrize("users", [None, "0", "1", "true"])
def test_an_app_gets_the_users_own_onnxruntime_reporting_switch(users):
    """Also from a TuxTalk process another one started, as the service is."""
    names = ("ORT_DISABLE_TELEMETRY", "TUXTALK_USERS_ORT_DISABLE_TELEMETRY")
    env = {k: v for k, v in os.environ.items() if k not in names}
    if users is not None:
        env["ORT_DISABLE_TELEMETRY"] = users
    app = ("import os, tuxtalk; from tuxtalk.apps.launch_env import clean;"
           " print(clean(os.environ).get('ORT_DISABLE_TELEMETRY'))")
    service = ("import subprocess, sys, tuxtalk;"
               f" subprocess.run([sys.executable, '-c', {app!r}], check=True)")
    for code in (app, service):
        out = subprocess.run([sys.executable, "-c", code], env=env,
                             capture_output=True, text=True, timeout=60)
        assert out.returncode == 0 and out.stdout.strip() == str(users), out.stderr


def test_tuxtalks_own_variables_go():
    env = clean({"HF_HUB_DISABLE_XET": "1", "DEV_MODE": "1", "TUXTALK_LOG_DIR": "/x",
                 "HOME": "/home/u"})
    assert env == {"HOME": "/home/u"}


def test_dev_venv_libraries_and_variables_are_gone():
    venv = "/home/u/TuxTalk/.venv"
    env = clean({"VIRTUAL_ENV": venv, "VIRTUAL_ENV_PROMPT": "(.venv) ",
                 "LD_LIBRARY_PATH": f"{venv}/lib64/python3.14/site-packages/ctranslate2.libs"
                                    ":/opt/mine/lib",
                 "PATH": f"{venv}/bin:/usr/bin:/home/u/.venv-other/bin"}, venv=venv)
    assert "VIRTUAL_ENV" not in env and "VIRTUAL_ENV_PROMPT" not in env
    assert env["LD_LIBRARY_PATH"] == "/opt/mine/lib"
    assert env["PATH"] == "/usr/bin:/home/u/.venv-other/bin"


def test_outside_a_venv_nothing_extra_is_removed():
    env = clean({"LD_LIBRARY_PATH": "/home/u/TuxTalk/.venv/lib:/opt/mine/lib",
                 "PATH": "/home/u/TuxTalk/.venv/bin:/usr/bin"}, venv="")
    assert env["LD_LIBRARY_PATH"] == "/home/u/TuxTalk/.venv/lib:/opt/mine/lib"
    assert env["PATH"] == "/home/u/TuxTalk/.venv/bin:/usr/bin"


def test_the_callers_environment_is_not_changed():
    original = {"PYTHONPATH": "/x", "HOME": "/home/u"}
    clean(original)
    assert original == {"PYTHONPATH": "/x", "HOME": "/home/u"}


def test_the_release_page_opens_as_tuxtalk_starts_apps(monkeypatch):
    """app_launcher.open_uri, which starts the browser with this clean
    environment, as every other link in TuxTalk's windows."""
    from tuxtalk.apps import app_launcher
    opened = []
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(app_launcher, "open_uri", lambda uri: opened.append(uri) or True)
    update_checker.open_release_page("https://example.org/r")
    assert opened == ["https://example.org/r"]


def test_every_tuxtalk_process_turns_off_huggingfaces_xet_downloads():
    """XET skips the progress callback, so a model's download window would
    sit at 0 % to the end. Set on the package's import, so it's there before
    huggingface_hub reads it, in the tray, the service and Preferences alike."""
    env = {k: v for k, v in os.environ.items() if k != "HF_HUB_DISABLE_XET"}
    out = subprocess.run(
        [sys.executable, "-c", "import tuxtalk, huggingface_hub.constants as c;"
                               " print(c.HF_HUB_DISABLE_XET)"],
        env=env, capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "True", out.stderr


def test_a_path_of_only_tuxtalks_folders_is_left_unset():
    """Empty, it would search only the current folder for the app."""
    env = clean({"APPDIR": "/tmp/.mount_TuxTa1", "PATH": "/tmp/.mount_TuxTa1/usr/bin"}, venv="")
    assert "PATH" not in env
