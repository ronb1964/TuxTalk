"""The question after dnf updated TuxTalk under somebody dictating leaves
the keyboard alone (update_ui.installed_restart_prompt). Real windows, on
the tests' hidden screen."""
import gi
import pytest

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from gtk_keys import press, settle  # noqa: E402
from gtk_text import find, toplevels  # noqa: E402
from tuxtalk.install import update_ui  # noqa: E402


def _settle():
    """Until the display has answered, so a focus on its way has arrived."""
    Gdk.Display.get_default().sync()
    settle()


@pytest.fixture
def prompt():
    """prompt(take_focus): the question, over a window somebody writes in."""
    writing = Gtk.Window(title="A letter")
    writing.add(Gtk.Entry())
    writing.show_all()
    writing.present()
    _settle()
    asked = []

    def ask(take_focus):
        others = toplevels()                # some other tests leave theirs open
        update_ui.installed_restart_prompt(None, take_focus)
        _settle()
        # Of the new ones, not GTK's own hidden tooltip window.
        [box] = [window for window in toplevels()
                 if window not in others and isinstance(window, Gtk.Dialog)]
        asked.append(box)
        return writing, box
    yield ask
    for window in (writing, *asked):
        window.destroy()


@pytest.mark.parametrize("take_focus", [True, False])
def test_it_takes_the_keyboard_only_when_told_to(prompt, take_focus):
    writing, box = prompt(take_focus)
    assert box.get_visible()
    assert (box.is_active(), writing.is_active()) == (take_focus, not take_focus)


@pytest.mark.parametrize("key", ["space", "Return"])
def test_a_dictated_space_or_enter_doesnt_answer_it(prompt, key):
    """A desktop that hands a new window the keyboard whatever it says: the
    words' first space pressed Later, and TuxTalk stayed half old, half new."""
    _writing, box = prompt(False)
    box.present()                           # what such a desktop does
    _settle()
    press(box, getattr(Gdk, f"KEY_{key}"))
    _settle()
    assert box.get_visible() and find(box, Gtk.Button, "Later")
