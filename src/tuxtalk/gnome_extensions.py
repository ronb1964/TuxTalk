"""GNOME Shell's extensions: where they are installed, whether one is
enabled, and turning one on or forgetting it in GNOME's settings
(org.gnome.shell enabled-extensions and disabled-extensions).

extension_helper installs TuxTalk's own extension through these. Every
write to those lists reads them first and leaves them alone when the read
fails, so the user's other extensions are never switched off.
"""
import ast
import os
import subprocess

from . import gsettings
from .desktop_detect import data_dirs, data_home, is_gnome
from .logger import FailureNotes, setup_logger

logger = setup_logger(__name__)

# The list of extensions is read at every paste on GNOME (clipboard): each
# way a read of a key fails is logged once.
_failures = FailureNotes()


def get_extension_dir() -> str:
    """The folder this user's GNOME Shell extensions are installed in, in
    their data folder ($XDG_DATA_HOME, else ~/.local/share), where GNOME
    Shell looks for them."""
    return _extensions_in(data_home())


def _extensions_in(data_folder: str) -> str:
    return os.path.join(data_folder, 'gnome-shell', 'extensions')


def extension_folder(uuid: str) -> str:
    """Where the extension *uuid* is installed, or would be."""
    return os.path.join(get_extension_dir(), uuid)


def is_extension_installed(uuid: str) -> bool:
    """Whether the extension *uuid* is installed for this user: GNOME Shell
    loads a folder only with its metadata.json."""
    return os.path.isfile(os.path.join(extension_folder(uuid), 'metadata.json'))


def is_installed_anywhere(uuid: str) -> bool:
    """Whether the extension *uuid* is installed for this user or for
    everyone (a distribution's package puts it in /usr/share): wherever
    GNOME Shell looks, the user's own folder (get_extension_dir) first."""
    return any(os.path.isfile(os.path.join(_extensions_in(d), uuid, 'metadata.json'))
               for d in data_dirs())


def is_extension_enabled(uuid: str) -> bool:
    """Whether GNOME Shell has the extension *uuid* enabled. The tool is
    asked in English, since it translates its "State" label ("Status" on a
    German desktop, "État" on a French one): a label not found would read
    as off, and TuxTalk's tray icon would show beside the extension's menu.
    No answer with a State line, the shell is asked instead."""
    try:
        result = subprocess.run(
            ['gnome-extensions', 'info', uuid],
            capture_output=True,
            text=True, errors="replace",
            timeout=5,
            env={**os.environ, "LC_ALL": "C"},
        )
        if result.returncode == 0:
            # Its own line, the last: the description above it may say anything.
            states = [line.split(":", 1)[1].strip() for line in result.stdout.splitlines()
                      if line.strip().startswith("State:")]
            if states:
                return states[-1] in ("ENABLED", "ACTIVE")
    except subprocess.TimeoutExpired:
        if _failures.failed("gnome-extensions info", "timeout"):
            logger.info("gnome-extensions took over 5 s to answer; asking GNOME Shell")
    except OSError:
        pass        # no gnome-extensions here (or not runnable): ask the shell instead

    # The shell itself, over D-Bus, when the tool gave no State: inside a
    # Flatpak the gnome-extensions CLI isn't on PATH and the org.gnome.shell
    # gsettings schema isn't in the runtime, so neither works there. Without
    # this the tray can't tell the extension is active and shows the GTK icon
    # alongside it (a duplicate tray menu).
    return is_enabled_in_shell(uuid)


def is_enabled_in_shell(uuid: str) -> bool:
    """Ask GNOME Shell whether an extension is running, over its D-Bus interface.

    Returns False on any error (not GNOME, shell not running, name not
    reachable), which is the correct "don't hide the tray" default.
    """
    return is_running(extension_info(uuid) or {})


# GNOME Shell's ExtensionState values: running (called ENABLED before GNOME
# 45); not running and not on its way to (DISABLED before 45); and the two
# that say it can't run: it failed to load, or its metadata doesn't name
# this GNOME version.
STATE_ACTIVE, STATE_INACTIVE, STATE_ERROR, STATE_OUT_OF_DATE = 1.0, 2.0, 3.0, 4.0


def extension_info(uuid: str):
    """GNOME Shell's org.gnome.Shell.Extensions.GetExtensionInfo for *uuid*:
    a dict whose 'state' says whether it runs (is_running), {} when Shell
    doesn't know the extension, None when Shell can't be asked (not GNOME,
    or not answering within 2 s). Needs --talk-name=org.gnome.Shell in the
    Flatpak manifest."""
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        ret = bus.call_sync(
            "org.gnome.Shell", "/org/gnome/Shell",
            "org.gnome.Shell.Extensions", "GetExtensionInfo",
            GLib.Variant("(s)", (uuid,)),
            GLib.VariantType("(a{sv})"),
            Gio.DBusCallFlags.NONE, 2000, None)
    except GLib.Error as e:     # not GNOME, or its shell isn't answering
        # On GNOME that reads as "no extension": say so once, for the log.
        if is_gnome() and _failures.failed("GetExtensionInfo", e.message):
            logger.info(f"GNOME Shell didn't say how its extensions are: {e.message}")
        return None
    if _failures.worked("GetExtensionInfo"):
        logger.info("GNOME Shell answers about its extensions again")
    return ret.unpack()[0]


def shell_version():
    """GNOME Shell's major version (42 for "42.9"), or None when Shell
    can't be asked or its answer can't be read."""
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        ret = bus.call_sync(
            "org.gnome.Shell", "/org/gnome/Shell",
            "org.freedesktop.DBus.Properties", "Get",
            GLib.Variant("(ss)", ("org.gnome.Shell", "ShellVersion")),
            GLib.VariantType("(v)"), Gio.DBusCallFlags.NONE, 2000, None)
    except GLib.Error as e:     # not GNOME, or its shell isn't answering
        logger.info(f"Could not ask GNOME Shell its version: {e.message}")
        return None
    version = ret.unpack()[0]
    major = version.split(".", 1)[0] if isinstance(version, str) else ""
    return int(major) if major.isdigit() else None


def is_running(info: dict) -> bool:
    """Whether GNOME Shell's info about an extension says it's running:
    state 1 (ENABLED, called ACTIVE since GNOME 45). Its 'enabled' only says
    the extension is on the user's list, which one in ERROR or OUT_OF_DATE
    still is, after a GNOME upgrade say, with no menu of its own."""
    return info.get("state") == STATE_ACTIVE


def user_extensions_disabled(timeout=2):
    """Whether GNOME's own switch for all extensions (org.gnome.shell
    disable-user-extensions) holds every user's extension off, whatever
    enabled-extensions says; None when it can't be read."""
    value = _gsettings_get('disable-user-extensions', timeout)
    return value == 'true' if value in ('true', 'false') else None


def _gsettings_get(key, timeout):
    """org.gnome.shell *key* as gsettings prints it, or None when it can't
    be read within *timeout* seconds, which is logged the first time it
    fails that way (_failures)."""
    try:
        result = subprocess.run(
            ['gsettings', 'get', 'org.gnome.shell', key],
            capture_output=True, text=True, errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        problem = f"gsettings took over {timeout} s"
    except FileNotFoundError:
        problem = "there is no gsettings here"
    except OSError as e:        # a gsettings that can't be run (PermissionError)
        problem = str(e)
    else:
        if result.returncode == 0:
            if _failures.worked(key):
                logger.info(f"GNOME's {key} can be read again")
            return result.stdout.strip()
        # The Flatpak's runtime has no org.gnome.shell schema.
        problem = result.stderr.strip()
    if _failures.failed(key, problem):
        logger.info(f"Could not read GNOME's {key}: {problem}")
    return None


def state_handler(uuid: str, on_change):
    """The ExtensionStateChanged handler for watch_state: *on_change* gets
    whether *uuid* runs now, for that extension's changes only."""
    def handle(_bus, _sender, _path, _interface, _signal, params, _data):
        changed, info = params.unpack()
        if changed == uuid:
            on_change(is_running(info))
    return handle


def watch_state(uuid: str, on_change):
    """Call *on_change* with whether *uuid* runs whenever GNOME Shell turns
    it on or off, on the calling thread's main loop, for the life of the
    process. Shell loads extensions at login alongside the apps that start
    then, and the user can switch one in the Extensions app at any time: a
    single look at start can be stale."""
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except GLib.Error as e:
        logger.info(f"Not watching the GNOME extension's state: {e.message}")
        return
    bus.signal_subscribe("org.gnome.Shell", "org.gnome.Shell.Extensions",
                         "ExtensionStateChanged", "/org/gnome/Shell", None,
                         Gio.DBusSignalFlags.NONE, state_handler(uuid, on_change), None)


def read_enabled_extensions(timeout=10):
    """The ids of the extensions GNOME has enabled, or None when they can't
    be read within *timeout* seconds."""
    return _read_extension_list("enabled-extensions", timeout)


def _write_enabled_extensions(uuids: list) -> bool:
    return _write_extension_list("enabled-extensions", uuids)


def _read_extension_list(key, timeout=10):
    """Return org.gnome.shell *key* (enabled-extensions or disabled-extensions)
    as a list of UUIDs, or None.

    gsettings prints a GVariant array — either an empty typed array `@as []`
    or a populated `['a@x', 'b@y']`. Both parse cleanly once the `@as` prefix
    is stripped, because GVariant string syntax matches Python literals.

    Returns None (NOT []) when the value can't be read or parsed. That distinction
    matters: the caller read-modify-writes this list, so treating a transient read
    failure as "empty" would overwrite the user's entire enabled-extensions list
    with only TuxTalk — silently disabling every other GNOME extension they have.
    None means "don't touch it".
    """
    raw = _gsettings_get(key, timeout)
    if raw is None:
        return None
    if raw.startswith('@as'):
        raw = raw[len('@as'):].strip()
    try:
        value = ast.literal_eval(raw)
    except (ValueError, SyntaxError):
        value = None
    if isinstance(value, (list, tuple)):
        return list(value)
    logger.info(f"Could not make out GNOME's {key}: {raw!r}")
    return None


def _write_extension_list(key, uuids: list) -> bool:
    """Overwrite org.gnome.shell *key* with *uuids*. repr() of a list of
    UUIDs is a valid GVariant array literal (single-quoted), and UUIDs never
    contain quotes, so no escaping is needed."""
    return gsettings.set_value("org.gnome.shell", key, repr(uuids))


def forget_extension(uuid: str, keys=("disabled-extensions",)) -> bool:
    """Take *uuid* out of org.gnome.shell's extension lists named by *keys*.
    False when it may still be on one: a list couldn't be read, or GNOME
    refused the change.

    `gnome-extensions disable` puts an extension on disabled-extensions,
    which outlasts an uninstall and would keep a later reinstall from
    starting on the next login. Each list is read first and left alone if
    the read fails, so the user's other extensions are never lost."""
    cleared = True
    for key in keys:
        current = _read_extension_list(key)
        if current is None:
            cleared = False
        elif uuid in current:
            cleared &= _write_extension_list(key, [u for u in current if u != uuid])
    return cleared


def enable_extension(uuid: str) -> bool:
    """Enable the extension *uuid* now when the shell can, and for the next
    shell start in any case. True when either worked and disabled-extensions
    doesn't hold it back.

    Two mechanisms, because neither alone is reliable on a fresh install:

      1. `gnome-extensions enable` activates it live — but ONLY if the running
         shell already knows the extension. On Wayland a just-installed
         extension is unknown to the running shell, so this fails until a
         restart, and on its own would leave a fresh install with no tray icon
         after the reboot.

      2. Writing the UUID directly into org.gnome.shell enabled-extensions
         persists regardless. The shell reads that key on its next start — the
         reboot onboarding already prescribes — and activates the extension.

    The gsettings write is what makes a first-run install work; the CLI call is
    the fast path that lights the icon up immediately when the shell can.
    """
    live_enabled = False
    try:
        result = subprocess.run(
            ['gnome-extensions', 'enable', uuid],
            capture_output=True, text=True, errors="replace", timeout=10,
        )
        live_enabled = result.returncode == 0
        if not live_enabled and result.stderr:
            # Expected on Wayland for a freshly-installed extension.
            logger.info(f"gnome-extensions enable deferred to gsettings: {result.stderr.strip()}")
    except (subprocess.TimeoutExpired, OSError) as e:
        logger.info(f"gnome-extensions enable unavailable, using gsettings: {e}")

    # Persist into the enabled list so it survives to the next shell start even
    # when the live enable above could not take effect. Only touch the setting if
    # we could actually READ it — a None means the read failed, and writing then
    # would clobber the user's other enabled extensions with just TuxTalk.
    enabled = read_enabled_extensions()
    if enabled is not None and uuid not in enabled:
        enabled.append(uuid)
        if _write_enabled_extensions(enabled):
            logger.info(f"Added {uuid} to enabled-extensions (activates on next login)")

    # An earlier uninstall's "disable" may have left it on disabled-extensions,
    # where GNOME won't start it, whatever enabled-extensions says; a list
    # that can't be read may hold it too. A live enable that worked has
    # taken it off that list already.
    if not forget_extension(uuid) and not live_enabled:
        return False

    # Success if it is enabled now, or will be on the next shell start.
    final = read_enabled_extensions()
    return live_enabled or (final is not None and uuid in final)
