"""The dictation service's one GTK main loop, on a thread of its own (the
hotkey loop has the service's main thread), and the way to run GTK code on it.

GTK must be used from a single thread. What the service makes with it, the
recording indicator, the stand-in D-Bus service and the windows of a model
download at startup, is made on the loop's thread (call); everything else
hands GTK work to it with GLib.idle_add.
"""
import threading
import time

from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

_thread = None


def start() -> None:
    """Start the loop for the life of the process; returns once it runs."""
    global _thread
    from gi.repository import GLib, Gtk
    running = threading.Event()

    def run():
        GLib.idle_add(running.set)
        Gtk.main()

    _thread = threading.Thread(target=run, daemon=True, name="tt-gtk")
    _thread.start()
    # A loop that dies before it runs (GTK failing to start) would leave
    # this waiting for good, and the service hung at start.
    while not running.wait(0.1):
        if not _thread.is_alive():
            _thread = None          # not running: running() and here() say so
            raise RuntimeError("GTK's main loop ended before it started")


def running() -> bool:
    """Whether the loop runs, so a label or a window can be shown at all."""
    return _thread is not None


def here() -> bool:
    """Whether this thread may use GTK: it is the loop's, or none runs yet."""
    return _thread is None or threading.current_thread() is _thread


def call(fn, *args, timeout=None, finish_within=None):
    """fn(*args) on the loop's thread, waited for: what it returns, or what
    it raises (SystemExit too, so a download that gives up still ends the
    service). With *timeout*, a call the loop hasn't started within that
    many seconds is called off, never to run, and raises TimeoutError.

    With *finish_within*, the caller waits that many seconds at most in
    all: a call not finished by then raises TimeoutError too, but one the
    loop has started (or, without *timeout*, will start) runs on to its end
    there, what it returns dropped. Once started a callback can take any
    time, one that asks a slow X server for instance."""
    if here():
        return fn(*args)
    from gi.repository import GLib
    done, result, lock = threading.Event(), {}, threading.Lock()
    give_up_at = None if finish_within is None else time.monotonic() + finish_within

    def run():
        with lock:
            if result.get("called_off"):
                return False
            result["started"] = True
        try:
            result["value"] = fn(*args)
        except BaseException as e:
            logger.info(f"Handing {e!r} from GTK's thread back to its caller")
            result["error"] = e
        finally:
            done.set()
        return False

    GLib.idle_add(run)
    first_wait = min((t for t in (timeout, finish_within) if t is not None), default=None)
    if not done.wait(first_wait):
        with lock:
            started = result.get("started")
            if not started and timeout is not None:
                result["called_off"] = True
        if not started:
            raise TimeoutError(f"GTK's thread didn't get to {fn.__name__}")
        if not done.wait(None if give_up_at is None else max(0.0, give_up_at - time.monotonic())):
            raise TimeoutError(f"GTK's thread didn't finish {fn.__name__} in time")
    if "error" in result:
        raise result["error"]
    return result.get("value")
