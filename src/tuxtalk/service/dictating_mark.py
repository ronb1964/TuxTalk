"""The mark that a dictation is under way: a file the service keeps open from
its start and locks from the start of a recording until the last of it is
typed. The tray restarts TuxTalk into an update by itself only while nothing
locks it, and a while after that ended (tray/self_update.py). A lock rather
than a D-Bus call: a dictation never waits for the tray, and the kernel lets
go of one a crashed service held.

What can't be told counts as dictating: a restart then would lose words."""
import fcntl
import math
import os
import time

from tuxtalk import single_instance
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

NAME = "tuxtalk-dictating.lock"


def has_a_place() -> bool:
    """Whether there's a private folder for the mark. Without one no
    dictation can be told, and no update could take its turn to go in."""
    try:
        single_instance.runtime_dir()
    except OSError:
        return False
    return True


class DictatingMark:
    """The service's side of the mark, shown or taken away on each pass of
    its loop (tick.tick)."""

    def __init__(self):
        self._shown = False
        self._file = None
        self._failed = False        # and it's in the log

    def show(self, dictating: bool) -> None:
        """Lock the file while *dictating*; its time is when the last
        dictation ended, for quiet_for(). What fails is tried again on the
        next pass. The first call makes the file: opened only as a recording
        started, one that couldn't be opened then left it unmarked."""
        if self._file is not None and dictating == self._shown:
            return
        try:
            if self._file is None:
                self._file = _open()
            if dictating:
                fcntl.flock(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            elif self._shown:
                os.utime(self._file.fileno())
                fcntl.flock(self._file, fcntl.LOCK_UN)
        except BlockingIOError:
            return                  # the tray's look has it for a moment
        except OSError as e:
            if not self._failed:
                logger.warning("Couldn't mark whether a dictation is under way, so automatic "
                               f"updates wait until it can be: {e}")
            self._failed = True
            return
        self._shown, self._failed = dictating, False


def _open():
    """The mark's file, open. A new one is dated long ago: nothing has been
    dictated since the login."""
    new = not os.path.exists(os.path.join(single_instance.runtime_dir(), NAME))
    mark = single_instance.open_lock(NAME)
    if new:
        os.utime(mark.fileno(), (0, 0))
    return mark


def quiet_for(service_runs: bool) -> float:
    """Seconds since the last dictation ended, very many when there's been
    none since the login. 0 while one is under way, and when that can't be
    told: the file can't be read, or a service that runs (*service_runs*)
    has made none."""
    try:
        with open(os.path.join(single_instance.runtime_dir(), NAME), encoding="utf-8") as mark:
            fcntl.flock(mark, fcntl.LOCK_SH | fcntl.LOCK_NB)
            ended = os.fstat(mark.fileno()).st_mtime
    except FileNotFoundError:
        return 0.0 if service_runs else math.inf
    except OSError:                 # locked, or unreadable
        return 0.0
    return max(0.0, time.time() - ended)
