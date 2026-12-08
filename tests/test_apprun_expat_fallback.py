"""The AppImage's own libexpat is used only where the system's can't run the
bundled Python.

Ubuntu's security updates make the bundled python3 call a libexpat function
(XML_SetHashSalt16Bytes) that an older system libexpat lacks; on Pop!_OS
24.04 the AppImage then stopped before TuxTalk started. AppRun tries the
bundled Python first, every symbol bound up front, and puts the bundled
libexpat in front only when that fails: it is older than most systems' and
would serve every library loaded after it. These run the real AppRun, taken
from container-build.sh, and the build's check of the bundled copy.
"""
import os
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUILD = (ROOT / "container-build.sh").read_text()
CHECK = ROOT / "packaging" / "check-bundled-expat.sh"

# Behaves like the real python3 on a system libexpat that is OLD_SYSTEM_EXPAT
# or current: with an old one and the bundled folder not first, a start that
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


# --- The build's check of the bundled copy, with nm stood in for -----------

def _check(tmp_path, needed, defined, nm_fails=False):
    """packaging/check-bundled-expat.sh with an nm that reports *needed* as
    the binaries' undefined symbols and *defined* as libexpat's own."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True)
    nm = bin_dir / "nm"
    undefined = "".join(f"                 U {name}\\n" for name in needed)
    own = "".join(f"0000000000001000 T {name}\\n" for name in defined)
    nm.write_text("#!/bin/sh\n" + ("exit 1\n" if nm_fails else "")
                  + f'case "$2" in --undefined-only) printf "{undefined}" ;; '
                  f'*) printf "{own}" ;; esac\n')
    nm.chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    return subprocess.run(["bash", str(CHECK), "libexpat.so.1", "python3"], env=env,
                          capture_output=True, text=True)


def test_the_build_check_passes_a_libexpat_with_every_function(tmp_path):
    result = _check(tmp_path, ["XML_ParserCreate", "XML_SetHashSalt16Bytes"],
                    ["XML_ParserCreate@@EXPAT_2", "XML_SetHashSalt16Bytes", "XML_Other"])
    assert result.returncode == 0, result.stdout + result.stderr


def test_the_build_check_stops_on_a_missing_function(tmp_path):
    result = _check(tmp_path, ["XML_ParserCreate", "XML_SetHashSalt16Bytes"],
                    ["XML_ParserCreate"])
    assert result.returncode != 0 and "XML_SetHashSalt16Bytes" in result.stdout


def test_the_build_check_stops_when_nm_fails_or_finds_nothing(tmp_path):
    assert _check(tmp_path / "a", ["XML_ParserCreate"], ["XML_ParserCreate"],
                  nm_fails=True).returncode != 0
    assert _check(tmp_path / "b", [], ["XML_ParserCreate"]).returncode != 0


def test_the_build_runs_the_check_on_the_bundled_copy():
    assert 'bash packaging/check-bundled-expat.sh "$EXPAT_DIR/libexpat.so.1"' in BUILD
