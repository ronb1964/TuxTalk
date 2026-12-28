"""Ask the compositor which window has focus: Sway, i3, Hyprland, niri, COSMIC
and X11.

Paste sends Ctrl+Shift+V to terminals (plain Ctrl+V is readline's
quoted-insert there and shows nothing), and a tab goes in as four spaces in
Claude Desktop, where Tab can send the message half-written
(window_classes.tab_may_send). Both need the focused window's class; typing
that waited, and an automatic send, need to know which window it is too. GNOME's
extension and KDE's KWin script push both to the tray; these compositors
have nothing to push them, but each answers the question over a local
socket, so the dictation service asks them when nobody has reported it
(desktop/focused_window.py).

  Sway / i3   i3 IPC on $SWAYSOCK or $I3SOCK: GET_TREE, then the focused node.
              A native Wayland window has an app_id; an XWayland one has the
              X11 class instead.
  Hyprland    $XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket.sock,
              request "j/activewindow" (as hyprctl sends it).
  niri        $NIRI_SOCKET, one line of JSON each way: "FocusedWindow".
  COSMIC      the Wayland socket itself: the window list and which window is
              "activated" (below).
  X11         XFCE, MATE, Cinnamon, LXQt, Openbox and the rest: the window
              manager names the focused window in the root window's
              _NET_ACTIVE_WINDOW (EWMH), WM_CLASS gives its class and the
              X server its process (window_pid). Only in
              an X11 session: under Wayland the service has a DISPLAY too
              (XWayland, for the recording indicator), but XWayland only knows
              the X11 apps and could name a window that doesn't have focus.
              Asked through XCB (xcb_ctypes), not Xlib, whose error handler
              would exit the program on a vanished window.

The socket questions themselves are in compositor_ipc.

It's a hint for picking the paste shortcut, and for which app's answer
counts in the password check (atspi_helper), so anything going wrong means
"don't know" (None), quickly, and never an error: there, not knowing never
clears a password field.
"""
import contextlib
import ctypes
import os
import socket
import struct
import threading

from tuxtalk.desktop import detect as desktop_detect
from tuxtalk.desktop.compositor_ipc import (I3_GET_TREE, TIMEOUT, hyprland_request, i3_request,
                                            niri_request, session_compositor)
from tuxtalk.logger import FailureNotes, setup_logger
from tuxtalk.single_instance import session_runtime_dir
from tuxtalk.desktop.xcb_ctypes import (XCB_ATOM_WM_CLASS, get_property, intern_atom,
                                        window_owner_pid, x11_root, xcb_lib)

logger = setup_logger(__name__)
_failures = FailureNotes()      # asked before every typed chunk: each failure logged once


# --- Sway and i3 ---------------------------------------------------------------------

def _find_focused(node):
    if node.get("focused"):
        return node
    for child in node.get("nodes", []) + node.get("floating_nodes", []):
        found = _find_focused(child)
        if found:
            return found
    return None


def _focused_i3_node(path):
    """The focused window's node in Sway's or i3's tree, or None when a
    workspace or output has focus, not a window."""
    node = _find_focused(i3_request(path, I3_GET_TREE))
    return node if node and node.get("type") in ("con", "floating_con") else None


def _from_i3(path, x11_ids=False):
    """(class or app_id, id) of the focused window. *x11_ids* on i3: its
    windows are acted on through X11 (x11_windows), by the X window, never
    i3's con id, which is too big for an X11 request."""
    node = _focused_i3_node(path)
    if not node:
        return None, None
    return (node.get("app_id") or (node.get("window_properties") or {}).get("class"),
            node.get("window") if x11_ids else node.get("id"))


# --- Hyprland ------------------------------------------------------------------------

def _from_hyprland(signature):
    window = hyprland_request(signature, b"j/activewindow")
    return window.get("class") or window.get("initialClass"), window.get("address")


# --- niri ----------------------------------------------------------------------------

def _from_niri(path):
    reply = niri_request(path, b'"FocusedWindow"')
    window = (reply.get("Ok") or {}).get("FocusedWindow") or {}
    return window.get("app_id"), window.get("id")


# --- COSMIC --------------------------------------------------------------------------
# No IPC socket and no command to ask, but cosmic-comp offers every client the
# window list over Wayland itself: ext_foreign_toplevel_list_v1 names each
# window's app_id, and zcosmic_toplevel_info_v1 (version 2 and up) adds its
# state, "activated" for the focused one. That's what COSMIC's own dock uses.
# The wire format is simple enough to speak directly on the socket, as the other
# compositors' are above, so no Wayland binding is needed. Opcodes are each
# message's position among its interface's requests or events in the protocol
# XML (cosmic-protocols, wayland-protocols).
#
# Unlike the others, this isn't asked afresh each time: cosmic-comp sends the
# states on a later pass, about 0.3 s after they're asked for (the
# cosmic-comp of Pop!_OS 24.04), which every paste would wait for. One connection
# stays open instead and follows focus as it changes.

_WL_DISPLAY = 1
_WL_DISPLAY_SYNC, _WL_DISPLAY_GET_REGISTRY = 0, 1           # requests
_WL_DISPLAY_ERROR = 0                                       # event
_WL_REGISTRY_BIND = 0                                       # request
_WL_REGISTRY_GLOBAL = 0                                     # event
_WL_CALLBACK_DONE = 0                                       # event
_EXT_LIST_TOPLEVEL = 0                                      # event
_EXT_HANDLE_DESTROY = 0                                     # request
_EXT_HANDLE_CLOSED, _EXT_HANDLE_APP_ID = 0, 3               # events
_COSMIC_INFO_GET_COSMIC_TOPLEVEL = 1                        # request, since 2
_COSMIC_INFO_DONE = 2                                       # event, since 2
_COSMIC_HANDLE_DESTROY = 0                                  # request
_COSMIC_HANDLE_STATE = 8                                    # event
_COSMIC_STATE_ACTIVATED = 2
_EXT_LIST = "ext_foreign_toplevel_list_v1"
_COSMIC_INFO = "zcosmic_toplevel_info_v1"

# How long the first question waits for the window states to arrive.
COSMIC_FIRST_ANSWER = 1.0


def _wl_string(text):
    raw = text.encode() + b"\0"
    return struct.pack("<I", len(raw)) + raw + b"\0" * (-len(raw) % 4)


def _wl_read_string(body, offset=0):
    """(the string at *offset*, the offset after it)."""
    length = struct.unpack_from("<I", body, offset)[0]
    text = body[offset + 4:offset + 4 + length - 1].decode("utf-8", "replace")
    return text, offset + 4 + length + (-length % 4)


class _Wayland:
    """A Wayland connection at the wire level: requests out, events in."""

    def __init__(self, sock):
        self.sock = sock
        self.next_id = 2            # 1 is wl_display
        self.unread = b""

    def new_id(self):
        self.next_id += 1
        return self.next_id - 1

    def request(self, obj, opcode, payload=b""):
        self.sock.sendall(struct.pack("<IHH", obj, opcode, 8 + len(payload)) + payload)

    def roundtrip(self, on_event):
        """Call on_event(object, opcode, body) for every event until the
        compositor has answered everything sent so far."""
        callback = self.new_id()
        self.request(_WL_DISPLAY, _WL_DISPLAY_SYNC, struct.pack("<I", callback))
        self.read_until(callback, _WL_CALLBACK_DONE, on_event)

    def read_until(self, obj, opcode, on_event):
        """Call on_event(object, opcode, body) for every event until *obj*
        sends event *opcode* (never, for obj None: until the connection ends)."""
        while True:
            while len(self.unread) < 8 or len(self.unread) < self._size():
                chunk = self.sock.recv(65536)
                if not chunk:
                    raise ConnectionError("the compositor hung up")
                self.unread += chunk
            size = self._size()
            if size < 8:
                raise ConnectionError(f"a message of {size} bytes")   # would never end
            sender, event = struct.unpack_from("<IH", self.unread)
            body, self.unread = self.unread[8:size], self.unread[size:]
            if (sender, event) == (obj, opcode):
                return
            if sender == _WL_DISPLAY and event == _WL_DISPLAY_ERROR:
                raise ConnectionError(f"protocol error: {_wl_read_string(body, 8)[0]}")
            on_event(sender, event, body)

    def _size(self):
        return struct.unpack_from("<H", self.unread, 6)[0]


class _CosmicWindows(threading.Thread):
    """Follows COSMIC's windows on its own connection: their app_ids, and
    which one is activated."""

    def __init__(self, path):
        super().__init__(daemon=True, name="tt-cosmic-focus")
        self.path = path
        self.app_ids = {}           # each window's ext handle -> its app_id
        self.windows = {}           # cosmic handle -> ext handle
        self.active = None          # the activated window's ext handle
        self.ready = threading.Event()  # the first states are in
        self.not_offered = False    # this cosmic-comp has no window list to follow

    def focused(self):
        return self.app_ids.get(self.active)

    def run(self):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(TIMEOUT)
                sock.connect(self.path)
                self._follow(_Wayland(sock))
        except Exception as e:      # whatever ends it, the focus is unknown from here on
            logger.info(f"Stopped following COSMIC's windows: {e}")
        finally:
            self.active = None
            self.ready.set()        # nobody waits for an answer that won't come

    def _follow(self, wl):
        """Bind cosmic-comp's window list on *wl*, take in the windows open
        now, then follow their changes until the connection ends. Raises
        ConnectionError when the list isn't offered."""
        registry = wl.new_id()
        wl.request(_WL_DISPLAY, _WL_DISPLAY_GET_REGISTRY, struct.pack("<I", registry))
        offered = {}                # interface -> (global name, version)

        def on_global(obj, opcode, body):
            if obj == registry and opcode == _WL_REGISTRY_GLOBAL:
                interface, end = _wl_read_string(body, 4)
                offered[interface] = (struct.unpack_from("<I", body)[0],
                                      struct.unpack_from("<I", body, end)[0])
        wl.roundtrip(on_global)
        if _EXT_LIST not in offered or offered.get(_COSMIC_INFO, (0, 0))[1] < 2:
            self.not_offered = True
            raise ConnectionError("cosmic-comp doesn't offer its window list")

        def bind(interface, version):
            new = wl.new_id()
            wl.request(registry, _WL_REGISTRY_BIND, struct.pack("<I", offered[interface][0])
                       + _wl_string(interface) + struct.pack("<II", version, new))
            return new
        self.toplevel_list, self.info = bind(_EXT_LIST, 1), bind(_COSMIC_INFO, 2)
        self.wl = wl
        wl.roundtrip(self._on_event)
        if not self.app_ids:
            self.ready.set()        # no windows, so no states will come
        wl.sock.settimeout(None)    # from here on it waits for changes
        wl.read_until(None, None, self._on_event)

    def _on_event(self, obj, opcode, body):
        """Keep the app ids and the active window up to date from one Wayland
        event: a window opening, naming its app, closing or changing state."""
        if obj == self.toplevel_list and opcode == _EXT_LIST_TOPLEVEL:
            handle = struct.unpack_from("<I", body)[0]
            self.app_ids[handle] = None
            window = self.wl.new_id()
            self.windows[window] = handle
            self.wl.request(self.info, _COSMIC_INFO_GET_COSMIC_TOPLEVEL,
                            struct.pack("<II", window, handle))
        elif obj in self.app_ids and opcode == _EXT_HANDLE_APP_ID:
            self.app_ids[obj] = _wl_read_string(body)[0]
        elif obj in self.app_ids and opcode == _EXT_HANDLE_CLOSED:
            self._closed(obj)
        elif obj in self.windows and opcode == _COSMIC_HANDLE_STATE:
            self._state_changed(obj, body)
        elif obj == self.info and opcode == _COSMIC_INFO_DONE:
            self.ready.set()

    def _closed(self, handle):
        """Forget the window *handle* that closed, and let go of its objects."""
        window = next(w for w, h in self.windows.items() if h == handle)
        self.wl.request(window, _COSMIC_HANDLE_DESTROY)
        self.wl.request(handle, _EXT_HANDLE_DESTROY)
        del self.windows[window], self.app_ids[handle]
        if self.active == handle:
            self.active = None

    def _state_changed(self, window, body):
        """Note whether *window* is now the active one, from its new states."""
        length = struct.unpack_from("<I", body)[0]
        states = struct.unpack_from(f"={length // 4}I", body, 4)   # native byte order
        if _COSMIC_STATE_ACTIVATED in states:
            self.active = self.windows[window]
        elif self.active == self.windows[window]:
            self.active = None


_cosmic = None
_cosmic_lock = threading.Lock()


def _from_cosmic(path):
    """The activated window's app_id, from the connection that follows them,
    made the first time (and again if cosmic-comp went away). A cosmic-comp
    without the window list is asked once, not again at every paste."""
    global _cosmic
    with _cosmic_lock:
        if _cosmic is None or not (_cosmic.is_alive() or _cosmic.not_offered):
            _cosmic = _CosmicWindows(path)
            _cosmic.start()
        windows = _cosmic
    if not windows.ready.wait(COSMIC_FIRST_ANSWER):
        windows.ready.set()         # waited once; later questions take what's known
    return windows.focused()


def _wayland_socket(env):
    name = env.get("WAYLAND_DISPLAY") or "wayland-0"
    return os.path.join(session_runtime_dir(env), name)


# --- X11 ----------------------------------------------------------------------------

def parse_wm_class(raw):
    """WM_CLASS holds the instance and class names, each ending in a NUL byte.
    Returns the class part, or the instance if that's all there is."""
    parts = [p.decode("utf-8", "replace") for p in raw.split(b"\0") if p]
    return parts[-1] if parts else None


@contextlib.contextmanager
def _x11_display():
    """(XCB library, connection, root window) of $DISPLAY, or None when it
    can't be reached; disconnected afterwards."""
    lib = xcb_lib()
    screen_number = ctypes.c_int(0)
    conn = lib.xcb_connect(None, ctypes.byref(screen_number))   # $DISPLAY
    try:
        root = (x11_root(lib, conn, screen_number.value)
                if conn and not lib.xcb_connection_has_error(conn) else None)
        yield (lib, conn, root) if root else None
    finally:
        if conn:
            lib.xcb_disconnect(conn)


def _from_x11():
    """(class, window) of the window named in _NET_ACTIVE_WINDOW, through
    XCB; None for what isn't known."""
    with _x11_display() as display:
        if display is None:
            return None, None
        lib, conn, root = display
        active_atom = intern_atom(lib, conn, b"_NET_ACTIVE_WINDOW")
        if not active_atom:
            return None, None       # no EWMH window manager running

        raw = get_property(lib, conn, root, active_atom)
        if not raw or len(raw) < 4:
            return None, None
        window = struct.unpack("=I", raw[:4])[0]
        if not window:
            return None, None       # nothing has focus (the desktop itself)
        wm_class = get_property(lib, conn, window, XCB_ATOM_WM_CLASS)
        return (parse_wm_class(wm_class) if wm_class else None), window


def _x11_pid(window):
    """The process that owns X11 *window*, as the X server knows it
    (xcb_ctypes.window_owner_pid); None when it can't tell."""
    with _x11_display() as display:
        return None if display is None else window_owner_pid(display[1], window)


def _source(env):
    """Which compositor answers focused_window() in this session: "hyprland",
    "niri", "i3" (Sway too), "cosmic" or "x11"; None when none can."""
    compositor = session_compositor(env)
    if compositor == "hyprland":
        return "hyprland"
    if env.get("NIRI_SOCKET"):
        return "niri"
    if compositor:
        return "i3"
    if desktop_detect.get_desktop_environment() == "cosmic":
        return "cosmic"
    return "x11" if desktop_detect.is_x11_session(env) else None


def _ask_focused_window(env):
    """focused_window()'s answer from this desktop's compositor; raises
    what talking to it raised."""
    source = _source(env)
    if source == "hyprland":
        return _from_hyprland(env["HYPRLAND_INSTANCE_SIGNATURE"])
    if source == "niri":
        return _from_niri(env["NIRI_SOCKET"])
    if source == "i3":
        return _from_i3(env.get("SWAYSOCK") or env.get("I3SOCK"),
                        x11_ids=session_compositor(env) == "i3")
    if source == "cosmic":
        return _from_cosmic(_wayland_socket(env)), None
    return _from_x11() if source == "x11" else (None, None)


def window_pid(window):
    """The process behind *window*, an id from focused_window(), where the
    compositor tells it: the X server knows its windows' owners; None
    anywhere else. The password check tells by it which app on the
    accessibility bus has the focus, where their names differ
    (atspi_helper)."""
    if _source(os.environ) != "x11" and session_compositor(os.environ) != "i3":
        return None
    try:
        return _x11_pid(window)
    except Exception as e:      # a hint like the class: unknown, never an error
        if _failures.failed("pid", e):
            logger.info(f"Could not ask X11 which process a window is: {e}")
        return None


def focused_window():
    """(class or app_id, id) of the focused window, None for what isn't
    known. The id is the compositor's own for the window (X11's window,
    Sway's and i3's con id, Hyprland's address, niri's id): it tells two
    windows of one app apart, and stays the same when the window moves.
    COSMIC names only the class here. Asked before every typed chunk, so a
    failure is logged once (_failures)."""
    try:
        found = _ask_focused_window(os.environ)
    except Exception as e:      # an odd answer mustn't stop the typing that asked
        if _failures.failed("window", e):
            logger.info(f"Could not ask the compositor for the focused window: {e}")
        return None, None
    if _failures.worked("window"):
        logger.info("The compositor answers again about the focused window")
    return found


# --- Where the focused window is (desktop/window_geometry.py) ----------------------------------
# Sway / i3 and Hyprland say where it is too; niri doesn't (its windows scroll),
# and X11 is asked through GDK in window_geometry.

def _frame_from_i3(path):
    node = _focused_i3_node(path)
    if not node:
        return None
    r = node.get("rect") or {}
    if not r.get("width"):
        return None
    return (r["x"], r["y"], r["width"], r["height"]), node.get("id")


def _frame_from_hyprland(signature):
    window = hyprland_request(signature, b"j/activewindow")
    at, size = window.get("at"), window.get("size")
    return ((at[0], at[1], size[0], size[1]), window.get("address")) if at and size else None


def focused_frame():
    """(the focused window's frame, its id) on Sway, i3 or Hyprland, or
    None: the frame (x, y, width, height) in compositor coordinates, the id
    focused_window's, both from one answer. A failure is logged once, as
    focused_window's is."""
    env = os.environ
    source = _source(env)
    try:
        if source == "hyprland":
            frame = _frame_from_hyprland(env["HYPRLAND_INSTANCE_SIGNATURE"])
        elif source == "i3":
            frame = _frame_from_i3(env.get("SWAYSOCK") or env.get("I3SOCK"))
        else:
            frame = None
    except Exception as e:      # an odd answer mustn't stop the window that asked
        if _failures.failed("frame", e):
            logger.info(f"Could not ask the compositor where the focused window is: {e}")
        return None
    if _failures.worked("frame"):
        logger.info("The compositor answers again about where the focused window is")
    return frame
