"""A box that comes up while somebody writes leaves the keyboard where it
is (message_box's take_focus): dictated words must not land in it, nor a
space press its button. Real windows, on the tests' hidden screen."""
import gi
import pytest

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from gtk_keys import settle  # noqa: E402
from gtk_text import toplevels  # noqa: E402
from tuxtalk.ui.message_box import show_message  # noqa: E402


def _settle():
    """Until the display has answered, so a focus on its way has arrived."""
    Gdk.Display.get_default().sync()
    settle()


@pytest.fixture
def writing():
    """The window somebody writes in, with the keyboard."""
    window = Gtk.Window(title="A letter")
    window.add(Gtk.Entry())
    window.show_all()
    window.present()
    _settle()
    assert window.is_active()
    yield window
    window.destroy()


@pytest.mark.parametrize("take_focus", [True, False])
def test_a_box_nobody_waits_for_takes_the_keyboard_only_when_told_to(writing, take_focus):
    """"The update didn't start" took it, though it was told not to."""
    others = toplevels()                    # some other tests leave theirs open
    show_message(None, Gtk.MessageType.INFO, "The update didn't start", wait=False,
                 take_focus=take_focus)
    _settle()
    # Of the new ones, not GTK's own hidden tooltip window.
    [box] = [window for window in toplevels()
             if window not in others and isinstance(window, Gtk.MessageDialog)]
    try:
        assert box.get_visible()
        assert (box.is_active(), writing.is_active()) == (take_focus, not take_focus)
    finally:
        box.destroy()
