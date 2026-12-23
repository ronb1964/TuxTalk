"""A screenshot straight from the X server, for an X11 desktop with no
screenshot portal and none of the tools commands/screenshot.py runs (Ubuntu MATE:
mate-screenshot saves only through its own dialog). The whole screen, or
the part of it the focused window covers, is read with GetImage through XCB
(x11_activate.Display) and written as a PNG by GdkPixbuf: no program runs
and nothing new is installed. Like the tools' window shots, a window's is
cut from the screen, so whatever is on top of it shows too; if the focus
moves while it is read, nothing is saved.

Only 24-bit colour, red-green-blue masks as PCs have them, sent least
significant byte first, is read; anything else saves nothing, and the
caller says so. The X server is asked on a thread of its own, waited for
at most GRAB_WAIT_S, so a stuck server can't hold up the dictation worker;
one that answers later saves nothing. The file is made new (never one
already there, nor through a link) and readable by its owner only. GTK is
never touched: XCB has its own connection and GdkPixbuf draws no window."""
import os
import threading

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib  # noqa: E402  (needs the version above)

from tuxtalk.desktop import x11_activate, x11_desktop  # noqa: E402
from tuxtalk.logger import setup_logger  # noqa: E402
from tuxtalk.desktop.window_geometry import overlap  # noqa: E402

logger = setup_logger(__name__)

GRAB_WAIT_S = 10.0
# What save() did.
SAVED, NO_WINDOW, FAILED = "saved", "no_window", "failed"
# 24-bit colour arrives padded to 4 bytes a pixel: blue, green, red, unused.
_DEPTH = 24
_MASKS = (0xFF0000, 0x00FF00, 0x0000FF)
_BYTES_PER_PIXEL = 4
# Three 4K screens side by side fit, 8K does: about ten bytes a pixel are
# held while it is made a PNG, near 400 MB for 8K, so no bigger.
_MOST_PIXELS = 7680 * 4320
# The fastest PNG compression: the picture is saved while dictation waits.
_COMPRESSION = "1"


class _Reader:
    """Reads the picture on a thread of its own, one at a time, waiting for
    it at most GRAB_WAIT_S: a picture that comes later is dropped."""

    def __init__(self):
        self._thread = None
        self._lock = threading.Lock()

    def png(self, window: bool):
        """_png(window), or None when it's late or the last one still runs."""
        answer = {}
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                logger.info("Screenshot from X11: the last one is still being read")
                return None
            self._thread = threading.Thread(target=_logged, args=(window, answer),
                                            name="x11-screenshot", daemon=True)
            self._thread.start()
            thread = self._thread
        thread.join(GRAB_WAIT_S)
        if thread.is_alive():
            logger.warning(f"Screenshot from X11: no answer in {GRAB_WAIT_S:.0f} s")
            return None
        return answer.get("png")


_reader = _Reader()


def _logged(window: bool, answer: dict):
    """_png(window) into *answer*["png"]; an error is logged here, at the
    thread's end, or it would reach only stderr."""
    try:
        answer["png"] = _png(window)
    except (OSError, ValueError, GLib.Error) as e:
        logger.warning(f"Screenshot from X11 failed: {type(e).__name__}")


def save(path: str, window: bool) -> str:
    """Write the screen, or with *window* the focused window's part of it,
    to *path*, a new file, as a PNG: SAVED, NO_WINDOW when no app window is
    in front (or none of it on the screen), or FAILED, with no file: no X
    server, or pixels TuxTalk can't read."""
    png = _reader.png(window)
    if png is None or png == NO_WINDOW:
        return png or FAILED
    return SAVED if _write_new(path, png) else FAILED


def _png(window: bool):
    """The PNG's bytes, NO_WINDOW, or None."""
    try:
        display = x11_activate.open_display()
    except OSError as e:
        logger.info(f"No X server for a screenshot: {type(e).__name__}")
        return None
    if display is None:
        return None
    try:
        focused = display.active_window() if window else None
        rect = _area(display, window)
        if rect is None:
            return NO_WINDOW if window else None
        if rect[2] * rect[3] > _MOST_PIXELS:
            logger.info(f"Screenshot from X11: {rect[2]}x{rect[3]} is too big")
            return None
        image = display.image(rect)
        # The window may have moved, or another of the same size (two
        # maximized) taken the focus: the picture would be of the wrong one.
        if window and (display.active_window() != focused or _area(display, True) != rect):
            logger.info("Screenshot from X11: the window moved or lost the focus")
            return None
    finally:
        display.close()
    return _encoded(image, rect[2], rect[3]) if image else None


def _area(display, window: bool):
    """The screen's rectangle, or the focused window's part of it."""
    screen = display.geometry(display.root)
    if not window or screen is None:
        return screen
    frame = x11_desktop.front_window_frame(display)
    shown = overlap(frame, screen) if frame else None
    return tuple(shown) if shown else None


def _encoded(image, width: int, height: int):
    """*image* (xcb_ctypes.Image) as a PNG's bytes, or None for pixels laid
    out otherwise than _DEPTH bits in _MASKS, least significant byte first."""
    if (image.depth != _DEPTH or not image.least_first or image.masks != _MASKS
            or len(image.data) != width * height * _BYTES_PER_PIXEL):
        logger.info(f"Screenshot from X11: can't read depth {image.depth}, "
                    f"{'least' if image.least_first else 'most'} significant byte first, "
                    f"masks {image.masks}, {len(image.data)} bytes for {width}x{height}")
        return None
    rgb = bytearray(width * height * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = image.data[2::4], image.data[1::4], image.data[0::4]
    try:
        picture = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(rgb), GdkPixbuf.Colorspace.RGB,
                                                  False, 8, width, height, width * 3)
        return picture.save_to_bufferv("png", ["compression"], [_COMPRESSION])[1]
    except GLib.Error as e:
        logger.warning(f"Screenshot from X11 not made into a PNG: {type(e).__name__}")
        return None


def _write_new(path: str, png: bytes) -> bool:
    """*png* written to *path*, made here: never a file already there, nor
    one a link points at. A file left half-written is removed."""
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                     0o600)
    except OSError as e:
        logger.warning(f"Screenshot file not made: {type(e).__name__}")
        return False
    try:
        try:
            left = memoryview(png)
            while left:
                left = left[os.write(fd, left):]
        finally:
            os.close(fd)
        return True
    except OSError as e:
        logger.warning(f"Screenshot file not written: {type(e).__name__}")
        try:
            os.remove(path)
        except OSError as gone:
            logger.warning(f"Half-written screenshot not removed: {type(gone).__name__}")
        return False
