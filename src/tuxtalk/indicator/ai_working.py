"""When the recording indicator shows the AI working: once a request to the
local AI has taken SHOW_AFTER_S, so a quick self-correction doesn't flash it
up, while a voice edit on a big model, which can take several seconds with
nothing else on screen, says TuxTalk is busy. It comes down KEEP_S after
the last request ends, so requests made one after another (a voice edit
done line by line, several corrections in one dictation) keep it up instead
of flickering. The look itself is the indicator's (show_working).
"""
import threading

from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

SHOW_AFTER_S = 0.3
KEEP_S = 0.25


class AIWorking:
    """Turns the AI server's busy(True) and busy(False), sent around each
    request (ai_server.AIServer's on_busy), into show_working() and
    hide_working() on the indicator *get_indicator* returns, None while
    it's off.

    The indicator's calls only queue work for GTK (on Cinnamon after a
    question to the X server, quick unless it hangs), so they are made
    under the lock: a hide can never reach GTK before the show it follows.
    """

    def __init__(self, get_indicator, show_after=SHOW_AFTER_S, keep=KEEP_S):
        self._get_indicator = get_indicator
        self._show_after = show_after
        self._keep = keep
        self._lock = threading.Lock()
        self._asking = 0        # requests under way
        self._timer = None      # the show or the hide waiting to happen
        self._shown = None      # the indicator showing the AI working

    def busy(self, busy: bool) -> None:
        """A request went out (*busy*) or was answered or failed. Only the
        first going out and the last ending change anything: a second
        request mustn't put off the show the first started."""
        with self._lock:
            was = self._asking
            self._asking = max(0, was + (1 if busy else -1))
            if bool(was) == bool(self._asking):
                return
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            if self._asking and self._shown is None:
                self._timer = self._after(self._show_after, self._show)
            elif not self._asking and self._shown is not None:
                self._timer = self._after(self._keep, self._hide)
                if self._timer is None:     # no wait to be had: down now
                    self._take_down()

    def _after(self, delay, then):
        """*then*(timer) in *delay* seconds, on a timer thread that never
        holds up quitting; None when no thread can be started: the request
        itself goes on."""
        timer = threading.Timer(delay, lambda: then(timer))
        timer.daemon = True
        try:
            timer.start()
        except RuntimeError as e:
            logger.warning(f"The AI working look couldn't be timed: {e}")
            return None
        return timer

    def _show(self, timer):
        with self._lock:
            if self._timer is not timer:
                return              # cancelled after it fired
            self._timer = None
            indicator = self._get_indicator()
            if indicator is not None:
                indicator.show_working()
                self._shown = indicator

    def _hide(self, timer):
        with self._lock:
            if self._timer is timer:
                self._timer = None
                self._take_down()

    def _take_down(self):
        """The look taken down; called under the lock."""
        shown, self._shown = self._shown, None
        shown.hide_working()
