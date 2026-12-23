"""Open apps by voice (TuxTalk Labs): starting the app the way the menu would.

Gio's launcher handles what a plain subprocess would miss: field codes in the
Exec line, Terminal=true and D-Bus-activatable apps. The app gets the
environment the user's desktop would have given it (launch_env), and then its
own systemd scope, as GNOME Shell and KDE do, so it neither dies with TuxTalk's
service nor counts as part of it.
"""
import os
import re

from gi.repository import Gio, GLib

from tuxtalk.apps import launch_env
from tuxtalk.apps.app_finder import AppEntry, DesktopAppInfo, default_for_scheme
from tuxtalk.desktop.kwin_focus import DBUS_TIMEOUT_S
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

_SYSTEMD = "org.freedesktop.systemd1"
_SYSTEMD_PATH = "/org/freedesktop/systemd1"
_SYSTEMD_MANAGER = "org.freedesktop.systemd1.Manager"
# StartTransientUnit(name, mode, properties a(sv), aux a(sa(sv)))
_START_UNIT_SIGNATURE = "ssa(sv)a(sa(sv))"
# Unit names allow only these characters; the rest are written as \xNN, a
# byte of their UTF-8 each, as systemd-escape does.
_NOT_ALLOWED_IN_UNIT_NAME = re.compile(r"[^A-Za-z0-9_.:]")


def _app_info(app_id: str):
    """The menu entry for a .desktop id, or None when it is gone."""
    return DesktopAppInfo.new(app_id)


class _Systemd:
    """The user's systemd, reached over the session bus."""

    def __init__(self, bus):
        self._bus = bus

    def start_scope(self, name: str, pids: list) -> None:
        """Move already running processes into a new scope under app.slice."""
        import dbus
        properties = [("PIDs", dbus.Array([dbus.UInt32(p) for p in pids], signature="u")),
                      ("Slice", "app.slice")]
        self._bus.call_blocking(_SYSTEMD, _SYSTEMD_PATH, _SYSTEMD_MANAGER, "StartTransientUnit",
                                _START_UNIT_SIGNATURE, (name, "fail", properties, []),
                                timeout=DBUS_TIMEOUT_S)


def _systemd():
    """The user's systemd, or None on a desktop without it."""
    from tuxtalk import dbus_calls
    bus = dbus_calls.session()
    if not bus.name_has_owner(_SYSTEMD):
        return None
    return _Systemd(bus)


def _unit_name(pid: int, app_id: str) -> str:
    """app-tuxtalk-<escaped app id>-<pid>.scope, the pid keeping two copies
    apart; the id without ".desktop", as desktops name their apps' scopes."""
    escaped = _NOT_ALLOWED_IN_UNIT_NAME.sub(
        lambda m: "".join(f"\\x{b:02x}" for b in m.group().encode()),
        app_id.removesuffix(".desktop"))
    return f"app-tuxtalk-{escaped}-{pid}.scope"


def own_scope(pid: int, app_id: str) -> None:
    """Put a started app into a systemd scope of its own.

    Without systemd, or when it refuses, the app simply stays where it is: it
    is running either way, so this only logs.
    """
    try:
        systemd = _systemd()
        if systemd is None:
            logger.info("No systemd on this desktop; %s stays in TuxTalk's group", app_id)
            return
        systemd.start_scope(_unit_name(pid, app_id), [pid])
    except Exception as exc:  # D-Bus errors come in many classes; the app is running anyway
        logger.info("Couldn't give %s its own scope: %s", app_id, exc)


def launch_context() -> Gio.AppLaunchContext:
    """A launch context whose environment is launch_env.clean of this process's."""
    context = Gio.AppLaunchContext()
    current = dict(os.environ)
    cleaned = launch_env.clean(current)
    for name in current.keys() - cleaned.keys():
        context.unsetenv(name)
    for name, value in cleaned.items():
        if current.get(name) != value:
            context.setenv(name, value)
    return context


def _start(info, app_id: str, uris: list) -> None:
    """Start the app of *info* (a DesktopAppInfo) with *uris*, in the
    desktop's environment and a scope of its own, its output thrown away:
    the service's own output is TuxTalk's log, not the app's. Raises
    GLib.Error."""
    def got_pid(_info, pid, _data):
        own_scope(pid, app_id)

    null = os.open(os.devnull, os.O_WRONLY)
    try:
        info.launch_uris_as_manager_with_fds(uris, launch_context(),
                                             GLib.SpawnFlags.SEARCH_PATH, None, None,
                                             got_pid, None, -1, null, null)
    finally:
        os.close(null)


def launch(entry: AppEntry) -> bool:
    """Start the app of a menu entry. True when Gio reported it started."""
    info = _app_info(entry.app_id)
    if info is None:
        logger.info("Couldn't open %s: it is no longer in the menu", entry.app_id)
        return False
    try:
        _start(info, entry.app_id, [])
    except GLib.Error as exc:
        logger.info("Couldn't open %s: %s", entry.app_id, exc.message)
        return False
    logger.info("Opened %s", entry.app_id)
    return True


def open_uri(url: str) -> bool:
    """Hand *url* to the default app for its scheme (the user's browser, for
    a web address), started as launch() starts apps if it isn't running.
    True when Gio handed it over. Neither the address nor Gio's message,
    which can quote it, is logged: it is what the user said."""
    scheme = GLib.Uri.peek_scheme(url)
    info = default_for_scheme(scheme) if scheme else None
    if info is None:
        logger.info("Couldn't open the address: no app is set up for %s addresses", scheme)
        return False
    app_id = info.get_id() or scheme
    try:
        _start(info, app_id, [url])
    except GLib.Error as exc:
        logger.info("Couldn't open the address with %s: %s error %d", app_id, exc.domain, exc.code)
        return False
    logger.info("Handed the address to %s", app_id)
    return True
