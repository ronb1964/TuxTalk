"""libxcb, the X server's own client library, through ctypes: the few calls
compositor_focus (which window has focus on X11, and its process),
x11_hotkeys (the hotkeys held back on X11), x11_activate (bringing a window
forward) and x11_screenshot (a screenshot's pixels) make. It's on every X11
system (Xlib itself is built on it), so this needs no new dependency. XCB
rather than Xlib: Xlib reports an error through a process-wide handler whose
default exits the program, and replacing it would fight GTK's own, which the
recording indicator runs on X11 in the same process as compositor_focus. XCB
returns errors per request.
"""
import ctypes
from typing import NamedTuple

XCB_ATOM_WM_CLASS = 67          # a predefined atom (xproto)


class Cookie(ctypes.Structure):
    _fields_ = [("sequence", ctypes.c_uint)]


class _ScreenIterator(ctypes.Structure):
    """xcb_screen_iterator_t, and xcb_depth_iterator_t, laid out the same."""
    _fields_ = [("data", ctypes.c_void_p), ("rem", ctypes.c_int), ("index", ctypes.c_int)]


class _VisualType(ctypes.Structure):
    _fields_ = [("visual_id", ctypes.c_uint32), ("klass", ctypes.c_uint8),
                ("bits_per_rgb_value", ctypes.c_uint8), ("colormap_entries", ctypes.c_uint16),
                ("red_mask", ctypes.c_uint32), ("green_mask", ctypes.c_uint32),
                ("blue_mask", ctypes.c_uint32), ("pad0", ctypes.c_uint8 * 4)]


class _VisualIterator(ctypes.Structure):
    _fields_ = [("data", ctypes.POINTER(_VisualType)), ("rem", ctypes.c_int),
                ("index", ctypes.c_int)]


class Image(NamedTuple):
    """A GetImage answer: its depth, whether a pixel's least significant
    byte comes first, its visual's (red, green, blue) masks (None: not
    found), and the pixels."""
    depth: int
    least_first: bool
    masks: tuple | None
    data: bytes


class _AtomReply(ctypes.Structure):
    _fields_ = [("response_type", ctypes.c_uint8), ("pad0", ctypes.c_uint8),
                ("sequence", ctypes.c_uint16), ("length", ctypes.c_uint32),
                ("atom", ctypes.c_uint32)]


class _Error(ctypes.Structure):
    _fields_ = [("response_type", ctypes.c_uint8), ("error_code", ctypes.c_uint8)]


class _GeometryReply(ctypes.Structure):
    _fields_ = [("response_type", ctypes.c_uint8), ("depth", ctypes.c_uint8),
                ("sequence", ctypes.c_uint16), ("length", ctypes.c_uint32),
                ("root", ctypes.c_uint32), ("x", ctypes.c_int16), ("y", ctypes.c_int16),
                ("width", ctypes.c_uint16), ("height", ctypes.c_uint16),
                ("border_width", ctypes.c_uint16)]


class _TranslateReply(ctypes.Structure):
    _fields_ = [("response_type", ctypes.c_uint8), ("same_screen", ctypes.c_uint8),
                ("sequence", ctypes.c_uint16), ("length", ctypes.c_uint32),
                ("child", ctypes.c_uint32), ("dst_x", ctypes.c_int16),
                ("dst_y", ctypes.c_int16)]


class _MonitorInfo(ctypes.Structure):
    """xcb_randr_monitor_info_t, without the outputs that follow it."""
    _fields_ = [("name", ctypes.c_uint32), ("primary", ctypes.c_uint8),
                ("automatic", ctypes.c_uint8), ("n_output", ctypes.c_uint16),
                ("x", ctypes.c_int16), ("y", ctypes.c_int16),
                ("width", ctypes.c_uint16), ("height", ctypes.c_uint16),
                ("width_mm", ctypes.c_uint32), ("height_mm", ctypes.c_uint32)]


class _MonitorIterator(ctypes.Structure):
    _fields_ = [("data", ctypes.POINTER(_MonitorInfo)), ("rem", ctypes.c_int),
                ("index", ctypes.c_int)]


_xcb = None


def xcb_lib():
    """libxcb with the few signatures TuxTalk uses, loaded once."""
    global _xcb
    if _xcb is None:
        lib = ctypes.CDLL("libxcb.so.1")
        P, U8, U16, U32 = ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint32
        lib.xcb_connect.restype = P
        lib.xcb_connect.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
        lib.xcb_connection_has_error.argtypes = [P]
        lib.xcb_disconnect.argtypes = [P]
        lib.xcb_get_setup.restype = P
        lib.xcb_get_setup.argtypes = [P]
        lib.xcb_setup_roots_iterator.restype = _ScreenIterator
        lib.xcb_setup_roots_iterator.argtypes = [P]
        lib.xcb_screen_next.argtypes = [ctypes.POINTER(_ScreenIterator)]
        lib.xcb_intern_atom.restype = Cookie
        lib.xcb_intern_atom.argtypes = [P, U8, U16, ctypes.c_char_p]
        lib.xcb_intern_atom_reply.restype = ctypes.POINTER(_AtomReply)
        lib.xcb_intern_atom_reply.argtypes = [P, Cookie, ctypes.POINTER(P)]
        lib.xcb_get_property.restype = Cookie
        lib.xcb_get_property.argtypes = [P, U8, U32, U32, U32, U32, U32]
        lib.xcb_get_property_reply.restype = P
        lib.xcb_get_property_reply.argtypes = [P, Cookie, ctypes.POINTER(P)]
        lib.xcb_get_property_value.restype = P
        lib.xcb_get_property_value.argtypes = [P]
        lib.xcb_get_property_value_length.argtypes = [P]
        lib.xcb_grab_key_checked.restype = Cookie
        lib.xcb_grab_key_checked.argtypes = [P, U8, U32, U16, U8, U8, U8]
        lib.xcb_ungrab_key.restype = Cookie
        lib.xcb_ungrab_key.argtypes = [P, U8, U32, U16]
        lib.xcb_ungrab_key_checked.restype = Cookie
        lib.xcb_ungrab_key_checked.argtypes = [P, U8, U32, U16]
        lib.xcb_request_check.restype = ctypes.POINTER(_Error)
        lib.xcb_request_check.argtypes = [P, Cookie]
        lib.xcb_ungrab_keyboard.restype = Cookie
        lib.xcb_ungrab_keyboard.argtypes = [P, U32]
        lib.xcb_wait_for_event.restype = P
        lib.xcb_wait_for_event.argtypes = [P]
        lib.xcb_flush.argtypes = [P]
        lib.xcb_send_event_checked.restype = Cookie
        lib.xcb_send_event_checked.argtypes = [P, U8, U32, U32, ctypes.c_char_p]
        lib.xcb_get_extension_data.restype = P
        lib.xcb_get_extension_data.argtypes = [P, P]
        lib.xcb_get_geometry.restype = Cookie
        lib.xcb_get_geometry.argtypes = [P, U32]
        lib.xcb_get_geometry_reply.restype = ctypes.POINTER(_GeometryReply)
        lib.xcb_get_geometry_reply.argtypes = [P, Cookie, ctypes.POINTER(P)]
        lib.xcb_translate_coordinates.restype = Cookie
        lib.xcb_translate_coordinates.argtypes = [P, U32, U32, ctypes.c_int16, ctypes.c_int16]
        lib.xcb_translate_coordinates_reply.restype = ctypes.POINTER(_TranslateReply)
        lib.xcb_translate_coordinates_reply.argtypes = [P, Cookie, ctypes.POINTER(P)]
        lib.xcb_get_image.restype = Cookie
        lib.xcb_get_image.argtypes = [P, U8, U32, ctypes.c_int16, ctypes.c_int16, U16, U16, U32]
        lib.xcb_get_image_reply.restype = P
        lib.xcb_get_image_reply.argtypes = [P, Cookie, ctypes.POINTER(P)]
        lib.xcb_get_image_data.restype = P
        lib.xcb_get_image_data.argtypes = [P]
        lib.xcb_get_image_data_length.argtypes = [P]
        lib.xcb_screen_allowed_depths_iterator.restype = _ScreenIterator
        lib.xcb_screen_allowed_depths_iterator.argtypes = [P]
        lib.xcb_depth_next.argtypes = [ctypes.POINTER(_ScreenIterator)]
        lib.xcb_depth_visuals_iterator.restype = _VisualIterator
        lib.xcb_depth_visuals_iterator.argtypes = [P]
        lib.xcb_visualtype_next.argtypes = [ctypes.POINTER(_VisualIterator)]
        _xcb = lib
    return _xcb


free = ctypes.CDLL(None).free
free.argtypes = [ctypes.c_void_p]


def x11_root(lib, conn, screen_number):
    """The root window of screen *screen_number* (from xcb_connect), or None."""
    screens = lib.xcb_setup_roots_iterator(lib.xcb_get_setup(conn))
    for _ in range(screen_number):
        lib.xcb_screen_next(ctypes.byref(screens))
    if not screens.data:
        return None
    return ctypes.c_uint32.from_address(screens.data).value   # xcb_screen_t starts with root


def intern_atom(lib, conn, name: bytes):
    """The atom the X server has for *name*, or None when it has none yet
    (only_if_exists: a property nobody set can't be on any window)."""
    error = ctypes.c_void_p()
    reply = lib.xcb_intern_atom_reply(conn, lib.xcb_intern_atom(conn, 1, len(name), name),
                                      ctypes.byref(error))
    if error.value:
        free(error)
    if not reply:
        return None
    atom = reply.contents.atom
    free(reply)
    return atom or None


_GET_PROPERTY_TYPE_ANY = 0


def get_property(lib, conn, window, atom):
    """Raw bytes of *atom* on *window*, or None (an error, or not set)."""
    error = ctypes.c_void_p()
    cookie = lib.xcb_get_property(conn, 0, window, atom, _GET_PROPERTY_TYPE_ANY, 0, 1024)
    reply = lib.xcb_get_property_reply(conn, cookie, ctypes.byref(error))
    if error.value:
        free(error)
    if not reply:
        return None
    try:
        length = lib.xcb_get_property_value_length(reply)
        return ctypes.string_at(lib.xcb_get_property_value(reply), length) if length > 0 else None
    finally:
        free(reply)


def geometry(lib, conn, window, root):
    """(x, y, width, height) of *window*, its position in root-window
    coordinates, or None when the X server has no such window."""
    size_error, origin_error = ctypes.c_void_p(), ctypes.c_void_p()
    size = lib.xcb_get_geometry_reply(conn, lib.xcb_get_geometry(conn, window),
                                      ctypes.byref(size_error))
    origin = lib.xcb_translate_coordinates_reply(
        conn, lib.xcb_translate_coordinates(conn, window, root, 0, 0),
        ctypes.byref(origin_error))
    try:
        if not size or not origin:
            return None
        return (origin.contents.dst_x, origin.contents.dst_y,
                size.contents.width, size.contents.height)
    finally:
        for pointer in (size, origin, size_error, origin_error):
            if pointer:
                free(pointer)


# GetImage's format for whole pixels (not one bit-plane at a time), and the
# plane mask that asks for every plane.
_Z_PIXMAP = 2
_ALL_PLANES = 0xFFFFFFFF
# In xcb_setup_t, the byte saying how the server orders a pixel's bytes
# (0: least significant first); in a GetImage reply, the image's depth and
# its visual.
_SETUP_IMAGE_BYTE_ORDER = 30
_REPLY_DEPTH, _REPLY_VISUAL = 1, 8


def get_image(lib, conn, window, rect):
    """The pixels of *rect* (x, y, width, height) of *window* as an Image, or
    None when the X server refuses (a rectangle off the window, say)."""
    x, y, width, height = rect
    error = ctypes.c_void_p()
    reply = lib.xcb_get_image_reply(
        conn, lib.xcb_get_image(conn, _Z_PIXMAP, window, x, y, width, height, _ALL_PLANES),
        ctypes.byref(error))
    if error.value:
        free(error)
    if not reply:
        return None
    try:
        length = lib.xcb_get_image_data_length(reply)
        if length <= 0:
            return None
        depth = ctypes.c_uint8.from_address(reply + _REPLY_DEPTH).value
        visual = ctypes.c_uint32.from_address(reply + _REPLY_VISUAL).value
        data = ctypes.string_at(lib.xcb_get_image_data(reply), length)
    finally:
        free(reply)
    order = ctypes.c_uint8.from_address(lib.xcb_get_setup(conn) + _SETUP_IMAGE_BYTE_ORDER).value
    return Image(depth, order == 0, _visual_masks(lib, conn, visual), data)


def _visual_masks(lib, conn, visual_id):
    """The (red, green, blue) masks of the visual *visual_id*, or None."""
    screens = lib.xcb_setup_roots_iterator(lib.xcb_get_setup(conn))
    while screens.rem:
        depths = lib.xcb_screen_allowed_depths_iterator(screens.data)
        while depths.rem:
            visuals = lib.xcb_depth_visuals_iterator(depths.data)
            while visuals.rem:
                visual = visuals.data.contents
                if visual.visual_id == visual_id:
                    return visual.red_mask, visual.green_mask, visual.blue_mask
                lib.xcb_visualtype_next(ctypes.byref(visuals))
            lib.xcb_depth_next(ctypes.byref(depths))
        lib.xcb_screen_next(ctypes.byref(screens))
    return None


_randr = None   # False once it's known not to be installed


def _randr_lib():
    """libxcb-randr with the monitor calls' signatures, loaded once; None
    when it isn't installed, which is looked for once too."""
    global _randr
    if _randr is None:
        try:
            lib = ctypes.CDLL("libxcb-randr.so.0")
        except OSError:
            _randr = False
            return None
        P, U32 = ctypes.c_void_p, ctypes.c_uint32
        lib.xcb_randr_get_monitors.restype = Cookie
        lib.xcb_randr_get_monitors.argtypes = [P, U32, ctypes.c_uint8]
        lib.xcb_randr_get_monitors_reply.restype = P
        lib.xcb_randr_get_monitors_reply.argtypes = [P, Cookie, ctypes.POINTER(P)]
        lib.xcb_randr_get_monitors_monitors_iterator.restype = _MonitorIterator
        lib.xcb_randr_get_monitors_monitors_iterator.argtypes = [P]
        lib.xcb_randr_monitor_info_next.argtypes = [ctypes.POINTER(_MonitorIterator)]
        _randr = lib
    return _randr or None


def _has_extension(ext_lib, conn, id_name) -> bool:
    """Whether the X server has the extension *ext_lib* (libxcb-randr,
    libxcb-res) is for, by its *id_name* symbol. Asked first: libxcb shuts
    the whole connection down when a request names an extension the server
    lacks."""
    extension = ctypes.addressof(ctypes.c_char.in_dll(ext_lib, id_name))
    reply = xcb_lib().xcb_get_extension_data(conn, extension)
    return bool(reply and ctypes.c_uint8.from_address(reply + 8).value)   # .present


def randr_monitors(conn, root):
    """(x, y, width, height) of each active monitor, as RandR 1.5 lists
    them; [] when libxcb-randr or the extension isn't there."""
    randr = _randr_lib()
    if randr is None or not _has_extension(randr, conn, "xcb_randr_id"):
        return []
    error = ctypes.c_void_p()
    reply = randr.xcb_randr_get_monitors_reply(
        conn, randr.xcb_randr_get_monitors(conn, root, 1), ctypes.byref(error))
    if error.value:
        free(error)
    if not reply:
        return []
    try:
        found = []
        monitors = randr.xcb_randr_get_monitors_monitors_iterator(reply)
        while monitors.rem:
            info = monitors.data.contents
            found.append((info.x, info.y, info.width, info.height))
            randr.xcb_randr_monitor_info_next(ctypes.byref(monitors))
        return found
    finally:
        free(reply)


# --- X-Resource: which process owns a window --------------------------------------

_LOCAL_CLIENT_PID = 2       # XCB_RES_CLIENT_ID_MASK_LOCAL_CLIENT_PID


class _ClientIdSpec(ctypes.Structure):
    _fields_ = [("client", ctypes.c_uint32), ("mask", ctypes.c_uint32)]


class _ClientIdValue(ctypes.Structure):
    """xcb_res_client_id_value_t; its values follow it, *length* bytes."""
    _fields_ = [("spec", _ClientIdSpec), ("length", ctypes.c_uint32)]


class _ClientIdIterator(ctypes.Structure):
    _fields_ = [("data", ctypes.POINTER(_ClientIdValue)), ("rem", ctypes.c_int),
                ("index", ctypes.c_int)]


_res = None     # False once it's known not to be installed


def _res_lib():
    """libxcb-res with the client id calls' signatures, loaded once; None
    when it isn't installed, which is looked for once too: the password
    check asks for it whenever it finds a password field."""
    global _res
    if _res is None:
        try:
            lib = ctypes.CDLL("libxcb-res.so.0")
        except OSError:
            _res = False
            return None
        P = ctypes.c_void_p
        lib.xcb_res_query_client_ids.restype = Cookie
        lib.xcb_res_query_client_ids.argtypes = [P, ctypes.c_uint32,
                                                 ctypes.POINTER(_ClientIdSpec)]
        lib.xcb_res_query_client_ids_reply.restype = P
        lib.xcb_res_query_client_ids_reply.argtypes = [P, Cookie, ctypes.POINTER(P)]
        lib.xcb_res_query_client_ids_ids_iterator.restype = _ClientIdIterator
        lib.xcb_res_query_client_ids_ids_iterator.argtypes = [P]
        lib.xcb_res_client_id_value_value.restype = ctypes.POINTER(ctypes.c_uint32)
        lib.xcb_res_client_id_value_value.argtypes = [ctypes.POINTER(_ClientIdValue)]
        lib.xcb_res_client_id_value_next.argtypes = [ctypes.POINTER(_ClientIdIterator)]
        lib.xcb_res_client_id_value_next.restype = None
        _res = lib
    return _res or None


def window_owner_pid(conn, window):
    """The process of the client that made X11 *window*, as the X server
    knows it from the client's socket (X-Resource 1.2). Not _NET_WM_PID,
    which any app sets as it likes and an app in a Flatpak counts in its
    sandbox's own numbers. None when libxcb-res or the extension isn't
    there, or the server can't tell (a client over the network)."""
    res = _res_lib()
    if res is None or not _has_extension(res, conn, "xcb_res_id"):
        return None
    spec = _ClientIdSpec(window, _LOCAL_CLIENT_PID)
    error = ctypes.c_void_p()
    reply = res.xcb_res_query_client_ids_reply(
        conn, res.xcb_res_query_client_ids(conn, 1, ctypes.byref(spec)), ctypes.byref(error))
    if error.value:
        free(error)
    if not reply:
        return None
    try:
        ids = res.xcb_res_query_client_ids_ids_iterator(reply)
        while ids.rem:
            if ids.data.contents.spec.mask & _LOCAL_CLIENT_PID and ids.data.contents.length >= 4:
                return res.xcb_res_client_id_value_value(ids.data)[0]
            res.xcb_res_client_id_value_next(ctypes.byref(ids))
        return None
    finally:
        free(reply)
