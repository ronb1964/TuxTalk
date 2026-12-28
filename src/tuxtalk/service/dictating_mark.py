"""The mark that a dictation is under way: a lock file the service holds from
the start of a recording until the last of it is typed. The tray restarts
TuxTalk into an update by itself only while nothing holds it, and a while
after it was let go of (tray/self_update.py). A lock rather than a D-Bus
call: a dictation never waits for the tray, and the kernel lets go of one a
crashed service held."""
import math
import os
import time

from tuxtalk import single_instance
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

NAME = "tuxtalk-dictating.lock"


class DictatingMark:
    """The service's side of the mark, shown or taken away on each pass of
    its loop (tick.tick)."""

    def __init__(self):
        self._shown = False
        self._lock = None

    def show(self, dictating: bool) -> None:
        """Hold the mark while *dictating*. Its file's time is when the last
        dictation ended, for quiet_for()."""
        if dictating == self._shown:
            return
        try:
            if dictating:
                lock = single_instance.open_lock(NAME)
                if not single_instance.claim(lock):
                    # The tray's look (held_elsewhere) has it for a moment.
                    # Not waited for: the next pass of the loop tries again.
                    lock.close()
                    return
                self._lock = lock
            elif self._lock is not None:
                os.utime(self._lock.fileno())
                self._lock.close()
                self._lock = None
        except OSError as e:
            logger.info(f"Couldn't mark that a dictation is under way: {e}")
        self._shown = dictating


def quiet_for() -> float:
    """Seconds since the last dictation ended: 0 while one is under way,
    infinity when there's been none since the login."""
    if single_instance.held_elsewhere(NAME):
        return 0.0
    try:
        ended = os.stat(os.path.join(single_instance.runtime_dir(), NAME)).st_mtime
    except OSError:
        return math.inf
    return max(0.0, time.time() - ended)
