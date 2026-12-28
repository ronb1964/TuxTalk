# Working on TuxTalk

To use TuxTalk from source rather than work on it, see [From source](README.md#from-source-any-distro) in the README.

This is how to run TuxTalk from the source code and run its tests.

To find your way around the code, [src/tuxtalk/README.md](src/tuxtalk/README.md) maps it by job, one line per folder.

## What you need

TuxTalk is Python with GTK 3. GTK's Python bindings (PyGObject) can't be pip installed into a venv without a pile of build headers, so they come from your system and everything else goes in a venv in the project folder.

On Fedora or Nobara:

```bash
sudo dnf install -y portaudio-devel wl-clipboard \
                    python3-gobject libayatana-appindicator-gtk3 libnotify
```

Other distros have the same packages under similar names. On Debian and Ubuntu it's `python3-gi`, `gir1.2-ayatanaappindicator3-0.1` and `libportaudio2`, among others.

## Setting it up

```bash
git clone https://github.com/ronb1964/TuxTalk.git
cd TuxTalk
python3 -m venv ~/.local/share/poetry-2.5.1
~/.local/share/poetry-2.5.1/bin/pip install poetry==2.5.1
python3 -m venv .venv
VIRTUAL_ENV="$PWD/.venv" POETRY_VIRTUALENVS_CREATE=false \
    ~/.local/share/poetry-2.5.1/bin/poetry install --no-root
bash packaging/fetch-voice-detector.sh src/tuxtalk/models/silero_vad.onnx
```

This is what CI does: the Poetry version it pins, in a venv of its own so Poetry's own packages stay out of the one TuxTalk runs and is tested in, and `poetry install` puts in `.venv` exactly the versions in `poetry.lock`, the dev group's included (pytest, ruff, fontTools for the emoji font and Pillow for the VM tests).

The last line downloads the voice detector's model (1.3 MB), which isn't kept in git; the tests need it, and TuxTalk downloads it on its first start if it isn't there.

Use your system's `python3` for the venv. The PyGObject your distro ships only works with that same Python version.

After a pull that changed `poetry.lock`, run the last command again to bring `.venv` up to it.

## Running it

```bash
./run-dev.sh
```

That starts the tray with `DEV_MODE=1`, which keeps its settings and downloads apart from an installed copy (`~/.config/tuxtalk-dev/` and `~/.local/share/TuxTalk-dev/`) and shows the GTK tray icon even on GNOME, next to the extension's. The script points Python at `src/` and at your system's site-packages, so don't set PYTHONPATH yourself. If you'd rather have a menu entry, make a launcher that runs the same command `run-dev.sh` ends with.

Don't start it with `poetry run`: Poetry's environment can't see the system PyGObject and it stops on `import gi`.

To stop it, use Quit TuxTalk in the tray menu. If that doesn't work because something's stuck, list what's running first:

```bash
pgrep -a -f -- '-m tuxtalk\.(tray|app|prefs)'
```

That prints a process ID and its command line for each match. Read the list, since anything else with that text in its command line shows up too, a shell running one of them for example. Then stop only the stuck one by its number:

```bash
kill 12345
```

If it's still there a few seconds later, `kill -9` with the same number ends it for sure.

The single-instance lock is released when the process ends, so there's no lock file to delete.

## Committing

A change to the app updates what users read in the same commit (Help, the Voice Commands list, the README, the website, CHANGELOG's [Unreleased]) and its message says so in a line like `Docs: CHANGELOG.md, help/text.py`, or `Docs: none, <why>` when no user can notice it. A hook checks that, and that the files named are in the commit. Turn it on once in your clone:

```bash
git config core.hooksPath .githooks
```

## Running the tests

Swap 3.14 for your Python version (`python3 --version` shows it):

```bash
xvfb-run -a dbus-run-session --config-file=tests/dbus-session.conf -- env \
    PYTHONPATH=./src:/usr/lib64/python3.14/site-packages:/usr/lib/python3.14/site-packages \
    .venv/bin/python -m pytest tests -q -p no:cacheprovider \
    -n auto --dist loadfile -p no:warnings
```

The last line spreads the tests over every core with pytest-xdist, about a
minute instead of twelve; leave it off to run a few tests, or to see the
deprecation warnings (xdist can't bring PyGObject's back from its workers).

`xvfb-run` and `dbus-run-session` give the tests a screen and a session bus of
their own, as CI does: some tests open windows, and on your own desktop they
would take the keyboard focus from whatever you're typing in. The bus's
configuration, `tests/dbus-session.conf`, has no services that start when asked
for: with the desktop's, every run started a portal and a secret service that
outlived the bus, and on a KDE desktop they piled up into gigabytes. The tests
refuse to start on a bus that has them.

Plain `.venv/bin/pytest` won't work, for the same PyGObject reason. On Debian and Ubuntu the system folder is `/usr/lib/python3/dist-packages`.

The GNOME extension's tests run its JavaScript under Node (20.6 or newer, no
npm packages), with stand-ins for GNOME Shell in `tests/gnome_shell`. Without
Node they're skipped, and say so.

CI also runs two linters, and they should pass before you push. The shell check covers only the scripts git tracks, so a private script of your own in the folder doesn't trip it:

```bash
.venv/bin/ruff check src/tuxtalk tests
git ls-files -z '*.sh' | xargs -0 uvx --from shellcheck-py==0.11.0.1 shellcheck -S warning
```

Ruff has to be the version in `poetry.lock` (CI's), or its answer and the ruff count `tests/test_ruff_ratchet.py` keeps differ; that test skips with another version. `.venv/bin/ruff --version` shows the one you have. If it isn't the lock's, run the `poetry install` command from "Setting it up" again, or use that version without touching the venv, with the number from `pyproject.toml`'s dev group: `uvx ruff@0.17.0 check src/tuxtalk tests`.

## If the venv gets into a bad state

```bash
rm -rf .venv
python3 -m venv .venv
VIRTUAL_ENV="$PWD/.venv" POETRY_VIRTUALENVS_CREATE=false \
    ~/.local/share/poetry-2.5.1/bin/poetry install --no-root
```
