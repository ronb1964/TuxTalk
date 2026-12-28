"""Blocking D-Bus calls from TuxTalk's worker threads never crash the service.

dbus-python's shared connection runs on GLib's loop, on GTK's thread in the
service; a blocking call made on it from another thread, answered after its
time limit, freed the same timer on both threads and glibc ended the
service (SIGABRT). On KDE that happened when KWin answered the mouse grid's
zoom late. Such calls go on dbus_calls' connection, which has no main loop.
"""
import importlib.util
import os
import pathlib
import subprocess
import sys
import textwrap

import pytest
from places import ROOT

pytest.importorskip("dbus")

SRC = ROOT / "src"

# A service that answers every call 50 ms late, and a client that calls it
# from four threads, each call giving up after 20 ms, while GLib's loop runs
# on a thread of its own as in the service. On dbus-python's shared
# connection this aborted 3 runs in 3.
_LATE_SERVICE = textwrap.dedent("""
    import dbus, dbus.service
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    name = dbus.service.BusName("org.example.Late", bus)
    class Late(dbus.service.Object):
        @dbus.service.method("org.example.Late", in_signature="", out_signature="",
                             async_callbacks=("ok", "err"))
        def Slow(self, ok, err):
            GLib.timeout_add(50, lambda: ok() and False)
    Late(bus, "/late")
    print("ready", flush=True)
    GLib.MainLoop().run()
""")
_CLIENT = textwrap.dedent("""
    import threading
    import dbus, dbus.mainloop.glib
    from gi.repository import GLib
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    dbus.SessionBus()
    from tuxtalk import dbus_calls
    bus = dbus_calls.session()
    GLib.timeout_add(1, lambda: True)
    threading.Thread(target=GLib.MainLoop().run, daemon=True).start()
    def calls():
        for _ in range(300):
            try:
                bus.call_blocking("org.example.Late", "/late", "org.example.Late", "Slow",
                                  "", (), timeout=0.02)
            except dbus.exceptions.DBusException:
                pass
    workers = [threading.Thread(target=calls) for _ in range(4)]
    for w in workers: w.start()
    for w in workers: w.join()
    print("survived")
""")


def _late_answers():
    """Run the client against the late service, on the tests' session bus;
    its exit code."""
    service = subprocess.Popen([sys.executable, "-c", _LATE_SERVICE],
                               stdout=subprocess.PIPE, text=True)
    try:
        assert service.stdout.readline().strip() == "ready"
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(
            [str(SRC), os.environ.get("PYTHONPATH", "")]))
        return subprocess.run([sys.executable, "-c", _CLIENT], env=env,
                              capture_output=True, timeout=120).returncode
    finally:
        service.kill()
        service.wait()


def test_late_answers_to_blocking_calls_from_threads_dont_crash_it():
    assert _late_answers() == 0


# A service that takes 3 s over each call and says when one arrived; the
# client sends one unanswered and says how long the send took.
_SLOW_SERVICE = _LATE_SERVICE.replace("GLib.timeout_add(50,", "print('called', flush=True); "
                                      "GLib.timeout_add(3000,")
_SENDER = textwrap.dedent("""
    import time
    from tuxtalk import dbus_calls
    start = time.monotonic()
    dbus_calls.send("org.example.Late", "/late", "org.example.Late", "Slow", "", ())
    print(f"{time.monotonic() - start:.2f}", flush=True)
""")


def test_a_call_sent_unanswered_goes_out_without_waiting():
    """KDE's zoom steps: a busy KWin let a 1 s wait for its empty answer run
    out on a step it then took, and the zoom was undone."""
    service = subprocess.Popen([sys.executable, "-c", _SLOW_SERVICE],
                               stdout=subprocess.PIPE, text=True)
    try:
        assert service.stdout.readline().strip() == "ready"
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(
            [str(SRC), os.environ.get("PYTHONPATH", "")]))
        sent = subprocess.run([sys.executable, "-c", _SENDER], env=env, capture_output=True,
                              text=True, timeout=30)
        assert float(sent.stdout.strip()) < 1.0
        assert service.stdout.readline().strip() == "called"
    finally:
        service.kill()
        service.wait()


def test_one_connection_serves_every_call():
    from tuxtalk import dbus_calls
    assert dbus_calls.session() is dbus_calls.session()


# Where a blocking call may run off GTK's thread in the service, by dotted
# name: a module's file is found wherever its folder is.
_CALLERS = ("tuxtalk.apps.app_focus", "tuxtalk.apps.app_launcher",
            "tuxtalk.desktop.focused_window", "tuxtalk.output.keyboard_layout",
            "tuxtalk.desktop.kwin_desktop", "tuxtalk.desktop.kwin_focus",
            "tuxtalk.shortcuts.kwin_hotkeys", "tuxtalk.ui.notify",
            "tuxtalk.service.tray_link", "tuxtalk.install.update_ui")


@pytest.mark.parametrize("module", _CALLERS)
def test_blocking_calls_go_on_their_own_connection(module):
    path = pathlib.Path(importlib.util.find_spec(module).origin)
    assert "SessionBus(" not in path.read_text()
