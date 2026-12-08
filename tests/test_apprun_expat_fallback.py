"""The AppImage's own libexpat is used only where the system's can't run the
bundled Python.

Ubuntu's security updates make the bundled python3 call a libexpat function
(XML_SetHashSalt16Bytes) that an older system libexpat lacks; on Pop!_OS
24.04 the AppImage then stopped before TuxTalk started. AppRun tries the
bundled Python first, every symbol bound up front, and puts the bundled
libexpat in front only when that fails: it is older than most systems' and
would serve every library loaded after it. These run the real AppRun, taken
from container-build.sh, and check the build still proves the fallback
with its own libexpat hidden.
"""
import os
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUILD = (ROOT / "container-build.sh").read_text()

# Behaves like a python3 linked without full binding (today's binds every
# function as it loads) on a system libexpat that is OLD_SYSTEM_EXPAT or
# current: with an old one and the bundled folder not first, a start that
# binds every symbol up front (LD_BIND_NOW) fails at once, and one that binds
# lazily gets going and fails later, when the function is first called. A
# start that runs TuxTalk prints the library path it got.
STAND_IN = """#!/bin/sh
case ":$LD_LIBRARY_PATH:" in *"/usr/lib/expat:"*) old= ;; *) old=$OLD_SYSTEM_EXPAT ;; esac
if [ -n "$old" ] && [ -n "$LD_BIND_NOW" ]; then
    echo "symbol lookup error: undefined symbol: XML_SetHashSalt16Bytes" >&2; exit 127
fi
[ "$1" = "-I" ] && exit 0
[ -n "$old" ] && { echo "symbol lookup error: undefined symbol: XML_SetHashSalt16Bytes" >&2; exit 127; }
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


def _start(tmp_path, old_expat):
    """TuxTalk started by AppRun: (exit status, library path it got, root)."""
    root = _apprun(tmp_path)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    if old_expat:
        env["OLD_SYSTEM_EXPAT"] = "1"
    out = subprocess.run([str(root / "AppRun")], env=env, capture_output=True, text=True)
    return out.returncode, out.stdout.strip().split(":"), str(root)


def test_an_old_system_libexpat_gets_the_bundled_one_first(tmp_path):
    status, path, root = _start(tmp_path, old_expat=True)
    assert status == 0, "TuxTalk didn't start on a system with an old libexpat"
    assert path[0] == os.path.join(root, "usr/lib/expat")


def test_a_current_system_libexpat_is_left_to_serve_everything(tmp_path):
    status, path, root = _start(tmp_path, old_expat=False)
    assert status == 0
    assert path == [os.path.join(root, "usr/lib")]


def test_the_build_proves_the_fallback_with_the_system_libexpat_hidden():
    """The build hides its own libexpat, then wants AppRun's trial start to
    fail and the real python3 to parse XML on the bundled copy."""
    assert 'cp -L /usr/lib/x86_64-linux-gnu/libexpat.so.1 "$EXPAT_DIR/"' in BUILD
    assert 'mv "$_SYS_LIBS"/libexpat.so.1* /tmp/hidden-expat/' in BUILD
    trial = re.search(r'if ! (LD_BIND_NOW=1 "\$\{HERE\}/usr/bin/python3" -I -S -c "")', BUILD)
    assert trial, "AppRun's trial start has changed: change the build's proof to match"
    assert 'LD_BIND_NOW=1 LD_LIBRARY_PATH=AppDir/usr/lib AppDir/usr/bin/python3 -I -S -c ""' in BUILD
    assert "Python can't use the bundled libexpat" in BUILD
