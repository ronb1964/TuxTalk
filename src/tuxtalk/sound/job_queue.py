"""One worker thread that runs jobs in the order they come: how turning
other sounds down and pausing the media players talk to the sound server
and the players without ever making the dictation service wait."""
import queue
import threading

from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)


class JobQueue:
    """Jobs run one at a time on a thread of their own, started by the first.
    One that fails is logged after *failed* and the next one runs."""

    def __init__(self, name: str, failed: str):
        self._name, self._failed = name, failed
        self._jobs = queue.Queue()
        self._worker = None
        # A recording's start or end and a command on the dictation worker can
        # be the first to submit: without it each could start a worker, and
        # two would no longer keep the jobs in order.
        self._start_lock = threading.Lock()

    def submit(self, job):
        """Queue *job*; never blocks."""
        with self._start_lock:
            if self._worker is None:
                self._worker = threading.Thread(target=self._run, name=self._name, daemon=True)
                self._worker.start()
        self._jobs.put(job)

    def run_and_wait(self, job, timeout) -> bool:
        """Queue *job* and wait for it, at most *timeout* seconds: True if it
        ran in time. For exit, which can't wait for long."""
        done = threading.Event()

        def run():
            try:
                job()
            finally:
                done.set()
        self.submit(run)
        return done.wait(timeout)

    def wait_idle(self, timeout) -> bool:
        """Wait for the jobs queued so far to finish; True if they did. The
        tests wait on the worker this way."""
        return self.run_and_wait(lambda: None, timeout)

    def _run(self):
        while True:
            job = self._jobs.get()
            try:
                job()
            except Exception as e:      # one failed job mustn't end the worker
                logger.info(f"{self._failed}: {e}")
