"""The AppImage's own libexpat is used only where the system's can't run the
bundled Python.

Ubuntu's security updates make the bundled python3 call a libexpat function
(XML_SetHashSalt16Bytes) that an older system libexpat lacks; on Pop!_OS
24.04 the AppImage then stopped before TuxTalk started. AppRun tries the
bundled Python first and puts the bundled libexpat in front only when that
fails: it is older than most systems' and would serve every library loaded
after it. These run the real AppRun, taken from container-build.sh, with a
stand-in python3 that behaves like the real one on an old or a current
system libexpat.
"""
import os
import pathlib
import re
import subprocess

BUILD = (pathlib.Path(__file__).resolve().parent.parent / "container-build.sh").read_text()

# Fails the AppRun's test start (python3 -I ...) the way a symbol lookup
# error does, unless the bundled libexpat folder is on the library path;
# the real start prints the library path TuxTalk gets.
STAND_IN = """#!/bin/sh
if [ "$1" = "-I" ]; then
    case ":$LD_LIBRARY_PATH:" in *"/usr/lib/expat:"*) exit 0 ;; esac
    [ -n "$OLD_SYSTEM_EXPAT" ] && exit 127
    exit 0
fi
printf '%s\\n' "$LD_LIBRARY_PATH"
"""


def _apprun(tmp_path):
    """The AppRun container-build.sh writes, in a tree with the stand-in python3."""
    script = re.search(r"cat > AppDir/AppRun << 'EOF'\n(.*?)\nEOF\n", BUILD, re.S).group(1)
    root = tmp_path / "AppDir"
    (root / "usr" / "bin").mkdir(parents=True)
    python = root / "usr" / "bin" / "python3"
    python.write_text(STAND_IN)
    python.chmod(0o755)
    apprun = root / "AppRun"
    apprun.write_text(script + "\n")
    apprun.chmod(0o755)
    return root


def _library_path(tmp_path, old_expat):
    root = _apprun(tmp_path)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    if old_expat:
        env["OLD_SYSTEM_EXPAT"] = "1"
    out = subprocess.run([str(root / "AppRun")], env=env, capture_output=True, text=True,
                         check=True)
    return out.stdout.strip().split(":"), str(root)


def test_an_old_system_libexpat_gets_the_bundled_one_first(tmp_path):
    path, root = _library_path(tmp_path, old_expat=True)
    assert path[0] == os.path.join(root, "usr/lib/expat")


def test_a_current_system_libexpat_is_left_to_serve_everything(tmp_path):
    path, root = _library_path(tmp_path, old_expat=False)
    assert os.path.join(root, "usr/lib/expat") not in path
    assert path == [os.path.join(root, "usr/lib")]


def test_the_build_bundles_libexpat_and_checks_it_has_what_python_calls():
    assert "EXPAT_DIR=AppDir/usr/lib/expat" in BUILD
    assert 'cp -L /usr/lib/x86_64-linux-gnu/libexpat.so.1 "$EXPAT_DIR/"' in BUILD
    assert "the bundled libexpat lacks what the bundled Python calls" in BUILD
