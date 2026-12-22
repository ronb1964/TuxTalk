"""A screenshot from the X server (commands/x11_screenshot.py), for X11 desktops with
no screenshot portal or tool (MATE). A fake display hands out the pixels in
most tests; the last ones read a private Xvfb, with the stand-in window
manager of desktop_fakes.py naming the focused window."""
import os
import stat
import threading

import pytest
from gi.repository import GdkPixbuf

from tuxtalk.desktop import x11_activate, x11_desktop
from tuxtalk.commands import x11_screenshot
from tuxtalk.desktop.xcb_ctypes import Image

# Two pixels a row, blue-green-red-unused as the X server sends them: red,
# green on the first row, blue, white on the second.
RED, GREEN, BLUE, WHITE = (b"\x00\x00\xff\x00", b"\x00\xff\x00\x00", b"\xff\x00\x00\x00",
                           b"\xff\xff\xff\x00")
PC_MASKS = (0xFF0000, 0x00FF00, 0x0000FF)


class FakeDisplay:
    """A screen of *size*; image() answers with *image* for any rectangle."""

    root = 1

    def __init__(self, size=(2, 2)):
        self.size = size
        self.image_ = Image(24, True, PC_MASKS, RED + GREEN + BLUE + WHITE)
        self.asked, self.closed = [], False

    def active_window(self):
        return 7

    def geometry(self, window):
        assert window == self.root
        return (0, 0, *self.size)

    def image(self, rect):
        self.asked.append(rect)
        return self.image_

    def close(self):
        self.closed = True


@pytest.fixture
def display(monkeypatch):
    fake = FakeDisplay()
    monkeypatch.setattr(x11_activate, "open_display", lambda: fake)
    return fake


def _frames_are(monkeypatch, *frames):
    """The focused window's frame, each time it is asked, the last one after."""
    left = list(frames)
    monkeypatch.setattr(x11_desktop, "front_window_frame",
                        lambda _display: left.pop(0) if len(left) > 1 else left[0])


def _pixels(path):
    picture = GdkPixbuf.Pixbuf.new_from_file(str(path))
    rows = picture.get_pixels()
    step = 4 if picture.get_has_alpha() else 3
    return picture.get_width(), picture.get_height(), [
        tuple(rows[row * picture.get_rowstride() + step * column:
                   row * picture.get_rowstride() + step * column + 3])
        for row in range(picture.get_height()) for column in range(picture.get_width())]


def test_the_screen_is_saved_with_its_colours(display, tmp_path):
    path = tmp_path / "shot.png"
    assert x11_screenshot.save(str(path), window=False) == x11_screenshot.SAVED
    assert display.asked == [(0, 0, 2, 2)] and display.closed
    assert _pixels(path) == (2, 2, [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)])


def test_only_its_owner_can_read_the_picture(display, tmp_path):
    path = tmp_path / "shot.png"
    x11_screenshot.save(str(path), window=False)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_the_window_is_its_frame_cut_to_the_screen(display, monkeypatch, tmp_path):
    """A window hanging off the left edge: GetImage refuses what's off it."""
    _frames_are(monkeypatch, (-3, 0, 5, 9))
    assert x11_screenshot.save(str(tmp_path / "shot.png"), window=True) == x11_screenshot.SAVED
    assert display.asked == [(0, 0, 2, 2)]


def test_a_window_that_moved_while_read_saves_nothing(display, monkeypatch, tmp_path):
    """Its place may show what was under it: another app's window."""
    display.size = (10, 10)
    _frames_are(monkeypatch, (0, 0, 1, 2), (5, 5, 1, 2))
    path = tmp_path / "shot.png"
    assert x11_screenshot.save(str(path), window=True) == x11_screenshot.FAILED
    assert not path.exists()


def test_a_window_of_the_same_size_taking_the_focus_saves_nothing(display, monkeypatch,
                                                                  tmp_path):
    """Two maximized windows have one frame: the picture would be the other's."""
    _frames_are(monkeypatch, (0, 0, 2, 2))
    focus = iter([7, 8])
    monkeypatch.setattr(display, "active_window", lambda: next(focus), raising=False)
    path = tmp_path / "shot.png"
    assert x11_screenshot.save(str(path), window=True) == x11_screenshot.FAILED
    assert not path.exists()


@pytest.mark.parametrize("frame", [None, (5, 5, 10, 10)])
def test_no_window_in_front_or_none_on_the_screen_saves_nothing(display, monkeypatch, tmp_path,
                                                                 frame):
    _frames_are(monkeypatch, frame)
    path = tmp_path / "shot.png"
    assert x11_screenshot.save(str(path), window=True) == x11_screenshot.NO_WINDOW
    assert display.asked == [] and display.closed and not path.exists()


@pytest.mark.parametrize("change", [{"depth": 16}, {"depth": 30}, {"least_first": False},
                                    {"masks": (0x0000FF, 0x00FF00, 0xFF0000)}, {"masks": None},
                                    {"data": RED * 3}])
def test_pixels_it_cant_read_save_nothing(display, tmp_path, change):
    """16- or 30-bit colour, the other byte order, red and blue swapped, an
    unknown visual, or a short answer: never a picture in wrong colours."""
    display.image_ = display.image_._replace(**change)
    path = tmp_path / "shot.png"
    assert x11_screenshot.save(str(path), window=False) == x11_screenshot.FAILED
    assert not path.exists()


def test_a_screen_too_big_to_hold_is_not_read(display, tmp_path):
    display.size = (16384, 8192)
    assert x11_screenshot.save(str(tmp_path / "shot.png"), window=False) == x11_screenshot.FAILED
    assert display.asked == []


def test_a_refused_image_saves_nothing(display, monkeypatch, tmp_path):
    monkeypatch.setattr(display, "image", lambda _rect: None)
    assert x11_screenshot.save(str(tmp_path / "shot.png"), window=False) == x11_screenshot.FAILED


@pytest.mark.parametrize("no_server", [lambda: None, lambda: (_ for _ in ()).throw(OSError())])
def test_without_an_x_server_nothing_is_saved(monkeypatch, tmp_path, no_server):
    """No $DISPLAY, or no libxcb to load."""
    monkeypatch.setattr(x11_activate, "open_display", no_server)
    assert x11_screenshot.save(str(tmp_path / "shot.png"), window=False) == x11_screenshot.FAILED


def test_a_file_already_there_is_left_alone(display, tmp_path):
    path = tmp_path / "shot.png"
    path.write_bytes(b"someone else's")
    assert x11_screenshot.save(str(path), window=False) == x11_screenshot.FAILED
    assert path.read_bytes() == b"someone else's"


def test_a_link_in_its_place_is_not_followed(display, tmp_path):
    """A link planted where the picture goes would write it elsewhere."""
    path = tmp_path / "shot.png"
    path.symlink_to(tmp_path / "elsewhere.png")
    assert x11_screenshot.save(str(path), window=False) == x11_screenshot.FAILED
    assert not (tmp_path / "elsewhere.png").exists()


def test_a_picture_that_cant_be_written_leaves_no_half_file(display, monkeypatch, tmp_path):
    """A full disk, say: part of it written, then an error."""
    real_write = os.write

    def disk_fills(fd, data):
        real_write(fd, bytes(data[:10]))
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(x11_screenshot.os, "write", disk_fills)
    path = tmp_path / "shot.png"
    assert x11_screenshot.save(str(path), window=False) == x11_screenshot.FAILED
    assert not path.exists()


def test_an_error_while_reading_is_logged(display, monkeypatch, tmp_path, caplog):
    """It happens on a thread of its own, whose errors reach only stderr."""
    monkeypatch.setattr(display, "image", lambda _rect: (_ for _ in ()).throw(ValueError()))
    assert x11_screenshot.save(str(tmp_path / "shot.png"), window=False) == x11_screenshot.FAILED
    assert "Screenshot from X11 failed: ValueError" in caplog.text


def test_a_stuck_x_server_holds_nothing_up_and_saves_nothing_later(display, monkeypatch,
                                                                     tmp_path):
    """The dictation worker waits GRAB_WAIT_S at most; the next screenshot
    while the first is still stuck is refused, not stacked up."""
    release = threading.Event()
    real_image = display.image
    monkeypatch.setattr(display, "image", lambda rect: (release.wait(5), real_image(rect))[1])
    monkeypatch.setattr(x11_screenshot, "GRAB_WAIT_S", 0.2)
    first, second = tmp_path / "first.png", tmp_path / "second.png"
    assert x11_screenshot.save(str(first), window=False) == x11_screenshot.FAILED
    assert x11_screenshot.save(str(second), window=False) == x11_screenshot.FAILED
    release.set()
    x11_screenshot._reader._thread.join(5)
    assert not first.exists() and not second.exists()
    assert x11_screenshot.save(str(second), window=False) == x11_screenshot.SAVED


# The real X server, Xvfb, with a white root window (-wr).

@pytest.mark.parametrize("x11_flags", [("-wr",)])
def test_the_x_server_gives_the_whole_screen_as_it_shows(x11, tmp_path):
    display = x11_activate.open_display()
    try:
        screen = display.geometry(display.root)
    finally:
        display.close()
    path = tmp_path / "shot.png"
    assert x11_screenshot.save(str(path), window=False) == x11_screenshot.SAVED
    width, height, pixels = _pixels(path)
    assert (width, height) == screen[2:]
    assert set(pixels[::997]) == {(255, 255, 255)}


def _focused(wm, rect, **cardinals):
    window = wm.window("disks", "Gnome-disks")
    wm.stack([window])
    wm.move(window, *rect)
    for name, values in cardinals.items():
        wm.set_cardinals(window, name.encode(), values)
    wm.set_active(window)
    return window


@pytest.mark.parametrize("x11_flags", [("-wr",)])
def test_a_window_drawing_its_own_title_bar_is_taken_without_its_shadow(window_manager,
                                                                         tmp_path):
    """GTK's shadow is inside its X window: left in, the picture would show
    a band of whatever is around the window."""
    _focused(window_manager, (100, 50, 400, 300), _GTK_FRAME_EXTENTS=(20, 20, 15, 25))
    path = tmp_path / "shot.png"
    assert x11_screenshot.save(str(path), window=True) == x11_screenshot.SAVED
    assert _pixels(path)[:2] == (360, 260)


@pytest.mark.parametrize("extents", [(5, 5), (1, 2, 3, 4, 5)])
def test_frame_extents_of_the_wrong_length_are_taken_as_none(window_manager, extents):
    _focused(window_manager, (100, 50, 400, 300), _NET_FRAME_EXTENTS=extents)
    display = x11_activate.open_display()
    try:
        assert x11_desktop.front_window_frame(display) == (100, 50, 400, 300)
    finally:
        display.close()
