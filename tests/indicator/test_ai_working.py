"""The indicator's AI working look, timed (ai_working): kept off a request
answered at once, put up for one that takes a while, held between requests
made one after another, and taken down once the AI is done."""
import time

from tuxtalk.indicator import ai_working

SHOW_AFTER = 0.05
KEEP = 0.05


class _Indicator:
    def __init__(self):
        self.calls = []

    def show_working(self):
        self.calls.append("show")

    def hide_working(self):
        self.calls.append("hide")


def _working(indicator):
    return ai_working.AIWorking(lambda: indicator, show_after=SHOW_AFTER, keep=KEEP)


def _wait_for(condition, seconds=2.0):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.005)
    return condition()


def test_a_request_answered_at_once_never_shows_it():
    indicator = _Indicator()
    working = _working(indicator)
    working.busy(True)
    working.busy(False)
    time.sleep(SHOW_AFTER * 3)
    assert indicator.calls == []


def test_a_slow_request_shows_it_until_the_answer_comes():
    indicator = _Indicator()
    working = _working(indicator)
    working.busy(True)
    assert _wait_for(lambda: indicator.calls == ["show"])
    working.busy(False)
    assert _wait_for(lambda: indicator.calls == ["show", "hide"])


def test_requests_one_after_another_keep_it_up():
    """A voice edit done line by line asks once a line: the look stays up
    between them rather than flickering."""
    indicator = _Indicator()
    working = _working(indicator)
    working.busy(True)
    assert _wait_for(lambda: indicator.calls == ["show"])
    for _ in range(3):
        working.busy(False)
        working.busy(True)
    time.sleep(KEEP * 3)
    assert indicator.calls == ["show"]
    working.busy(False)
    assert _wait_for(lambda: indicator.calls == ["show", "hide"])


def test_a_second_request_doesnt_put_off_the_look_the_first_started():
    """Self-corrections asked in a row: each restarted the wait, and the
    look came only after the last one had taken a while."""
    indicator = _Indicator()
    working = ai_working.AIWorking(lambda: indicator, show_after=0.3, keep=KEEP)
    started = time.monotonic()
    working.busy(True)
    time.sleep(0.2)
    working.busy(True)
    assert _wait_for(lambda: indicator.calls == ["show"])
    assert time.monotonic() - started < 0.45


def test_no_thread_for_the_look_still_lets_the_request_go(monkeypatch):
    """Out of threads, Timer.start raises: the request went unanswered."""
    def refused(self):
        raise RuntimeError("can't start new thread")
    monkeypatch.setattr(ai_working.threading.Timer, "start", refused)
    indicator = _Indicator()
    working = _working(indicator)
    working.busy(True)
    working.busy(False)
    assert indicator.calls == []


def test_no_thread_for_the_wait_takes_the_look_down_at_once(monkeypatch):
    """It stayed up for good when the short wait before the hide couldn't
    be started."""
    indicator = _Indicator()
    working = _working(indicator)
    working.busy(True)
    assert _wait_for(lambda: indicator.calls == ["show"])

    def refused(self):
        raise RuntimeError("can't start new thread")
    monkeypatch.setattr(ai_working.threading.Timer, "start", refused)
    working.busy(False)
    assert indicator.calls == ["show", "hide"]


def test_with_the_indicator_off_nothing_is_shown(monkeypatch):
    """No error on a timer thread either: nothing was shown, so nothing is hidden."""
    errors = []
    monkeypatch.setattr(ai_working.threading, "excepthook", errors.append)
    working = ai_working.AIWorking(lambda: None, show_after=SHOW_AFTER, keep=KEEP)
    working.busy(True)
    time.sleep(SHOW_AFTER * 3)
    working.busy(False)
    time.sleep(KEEP * 3)
    assert errors == []
