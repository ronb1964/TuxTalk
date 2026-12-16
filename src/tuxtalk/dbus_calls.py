"""The session bus for blocking D-Bus calls, safe from any thread.

dbus-python's shared session connection runs on GLib's main loop, which in
the dictation service is GTK's own thread (app._dbus_main_loop_first). A
blocking call made on that connection from another thread puts its time
limit on that loop, and when the answer comes after the limit (KWin busy
with a first zoom, a tray whose loop is busy), both threads free the same
timer and glibc ends the process (SIGABRT), with nothing in TuxTalk's log.
The mouse grid's desktop zoom did that on KDE, in about one test run in
four. This connection has no main loop: libdbus keeps the time limit
itself, and any thread may use it. It only makes calls, to services that
send nothing back but the answer: nothing ever reads its other messages,
so a signal sent to it would wait there for good (notifications go over
Gio for that reason). Whatever exports objects or listens for signals stays
on the shared connection. It keeps dbus-python's calls and errors for the
code that already used them; media_pause, written for Gio, uses Gio's.
"""
import threading

import dbus
import dbus.lowlevel
import dbus.mainloop

_lock = threading.Lock()
_bus = None


def session():
    """The connection for blocking calls, opened on first use and again
    after it closed. Raises dbus-python's DBusException when there's no
    session bus, as dbus.SessionBus() does."""
    global _bus
    with _lock:
        if _bus is None or not _bus.get_is_connected():
            _bus = dbus.SessionBus(private=True, mainloop=dbus.mainloop.NULL_MAIN_LOOP)
        return _bus


def send(service: str, path: str, interface: str, method: str, signature: str,
         args: tuple) -> None:
    """Call *method* without waiting for an answer, for a call whose answer
    says nothing (KWin's invokeShortcut): it has gone out when this
    returns. Raises dbus-python's DBusException when there's no session bus."""
    message = dbus.lowlevel.MethodCallMessage(service, path, interface, method)
    message.append(*args, signature=signature)
    message.set_no_reply(True)
    bus = session()
    bus.send_message(message)
    bus.flush()
