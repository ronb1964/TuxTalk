"""Noticing a package manager's upgrade under a running TuxTalk.

apt, dnf or pacman replace TuxTalk's files while it runs, and it loads
some of them only when first used: until it restarts, the tray, its windows
and the dictation service mix two versions, and a module the new one moved
fails the next dictation. UpgradeWatch reads the installed version now and
then, and the tray offers a restart once for each new one. Check for
Updates asks about the restart itself after its install, so a version it
installs is left to it (updater_installs). An AppImage and the Flatpak keep
running the files they started from, and a checkout is the developer's:
those aren't watched."""

import contextlib
import os
import re

import tuxtalk
from tuxtalk.logger import setup_logger
from tuxtalk.single_instance import runtime_dir

logger = setup_logger(__name__)

# The install types whose files a package manager replaces in place, and
# that restart_app can start again through /usr/bin/tuxtalk.
WATCHED = frozenset({"deb", "rpm", "package", "system"})
# Seconds between looks. A new version is offered once two looks in a row
# read it, so not while the package manager may still be writing the rest.
CHECK_S = 15
INSTALLED_INIT = os.path.join(os.path.dirname(os.path.abspath(tuxtalk.__file__)), "__init__.py")
# In runtime_dir(): the version Check for Updates is installing. Preferences
# runs it in a process of its own, so the word goes through a file.
UPDATER_FILE = "update-installing"
_VERSION = re.compile(r'^__version__ = "([^"]+)"$', re.MULTILINE)


def installed_version(path=INSTALLED_INIT):
    """The version of the TuxTalk installed at *path* now, or None while it
    can't be read (an upgrade between taking the file away and writing it)."""
    try:
        with open(path, encoding="utf-8") as f:
            found = _VERSION.search(f.read())
    except (OSError, UnicodeDecodeError):
        return None
    return found.group(1) if found else None


def updater_installs(version):
    """Say that Check for Updates is installing *version* and asks about the
    restart itself, or, with None, that its install didn't go in."""
    path = os.path.join(runtime_dir(), UPDATER_FILE)
    try:
        if version is None:
            with contextlib.suppress(FileNotFoundError):
                os.remove(path)
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(version)
    except OSError as e:
        logger.info(f"Couldn't note the update for the restart offer: {e}")


def _updater_version():
    """The version updater_installs last named, or None."""
    try:
        with open(os.path.join(runtime_dir(), UPDATER_FILE), encoding="utf-8") as f:
            return f.read().strip()
    except (OSError, UnicodeDecodeError):
        return None


class UpgradeWatch:
    """The tray's look at the installed version, every CHECK_S seconds."""

    def __init__(self, path=INSTALLED_INIT, running=tuxtalk.__version__):
        self._path = path
        self._running = running
        self._seen = running        # what the last look read
        self._offered = running     # the last version offered, or the running one

    def newly_installed(self):
        """A version installed since TuxTalk started, read the same on two
        looks in a row, that hasn't been offered yet and that Check for
        Updates didn't install; else None."""
        version = installed_version(self._path)
        steady = version is not None and version == self._seen
        self._seen = version
        # Not taken as offered while Check for Updates names it: if its
        # install fails, the package may still go in and be offered here.
        if not steady or version == self._offered or version == _updater_version():
            return None
        self._offered = version
        logger.info(f"TuxTalk {version} was installed under the running {self._running}; "
                    "offering a restart")
        return version
