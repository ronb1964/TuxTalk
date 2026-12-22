"""Web links in TuxTalk's windows open in the user's browser the way TuxTalk
starts apps (app_launcher.open_uri, with launch_env's clean environment).

GTK's own opening handed a browser that wasn't running yet TuxTalk's
PYTHONHOME, GI_TYPELIB_PATH and AppImage library folders. The browser is
never really started here: app_launcher.open_uri is replaced, and it says
the page opened. A link no handler of TuxTalk's takes would reach GTK's own
handler, written in C where no Python stand-in reaches, and open the real
browser: every link emitted here gets a last handler that stops it, and
the test fails if that one ran.
"""
import re

import pytest
from gi.repository import Gtk

from gtk_text import widgets
from tuxtalk.apps import app_launcher
from tuxtalk.ui import message_box, web_links

PAGE = "https://github.com/ronb1964/TuxTalk/discussions"


@pytest.fixture
def opened(monkeypatch):
    """The addresses handed to the browser."""
    handed = []
    monkeypatch.setattr(app_launcher, "open_uri", lambda url: handed.append(url) or True)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    return handed


def _follow(widget, *args):
    """Emit *widget*'s activate-link; True when a handler of TuxTalk's took
    it. A last handler, connected after theirs, stops GTK's own."""
    fell_through = []
    widget.connect("activate-link", lambda _w, *_a: fell_through.append(True) or True)
    taken = widget.emit("activate-link", *args)
    return taken and not fell_through


def test_a_link_in_a_labels_text_opens_through_tuxtalks_launcher(opened):
    label = Gtk.Label()
    label.set_markup(f'Leave a note on <a href="{PAGE}">Discussions</a>.')
    web_links.follow_links(label)
    assert _follow(label, PAGE)
    assert opened == [PAGE]


def test_a_link_button_opens_through_tuxtalks_launcher(opened):
    button = Gtk.LinkButton.new_with_label(PAGE, "Send feedback")
    web_links.follow_links(button)
    assert _follow(button)
    assert opened == [PAGE]


@pytest.mark.parametrize("uri", ["mailto:someone@example.com", "file:///tmp/notes.txt"])
def test_anything_but_a_web_page_is_left_to_gtk(opened, uri):
    assert web_links.open_web_page(uri) is False
    assert opened == []


def test_the_flatpak_leaves_links_to_its_portal(opened, monkeypatch):
    """The portal opens links outside the sandbox, with the desktop's own
    environment."""
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")
    assert web_links.open_web_page(PAGE) is False
    assert opened == []


def _web_links(window):
    """(widget, address) for every web link in *window*."""
    for widget in widgets(window):
        if isinstance(widget, Gtk.LinkButton):
            yield widget, widget.get_uri()
        elif isinstance(widget, Gtk.Label) and widget.get_use_markup():
            for address in re.findall(r'<a href="(https?://[^"]+)"', widget.get_label()):
                yield widget, address


def _follow_every_link(window, opened):
    links = list(_web_links(window))
    assert links
    for widget, address in links:
        args = () if isinstance(widget, Gtk.LinkButton) else (address,)
        assert _follow(widget, *args), address
    assert opened == [address for _widget, address in links]


def test_every_link_in_help_opens_through_tuxtalks_launcher(opened, monkeypatch):
    from tuxtalk.help import dialog as help_dialog
    shown = []
    monkeypatch.setattr(Gtk.Window, "show_all", lambda self: shown.append(self))
    monkeypatch.setattr(Gtk.Window, "present", lambda self: None)
    help_dialog.show_help_dialog()
    try:
        _follow_every_link(shown[0], opened)
    finally:
        shown[0].destroy()


def test_every_link_in_about_opens_through_tuxtalks_launcher(opened, about_window):
    _follow_every_link(about_window, opened)


def test_a_message_with_a_link_opens_it_through_tuxtalks_launcher(opened, monkeypatch):
    """Uninstall's last message asks for feedback with a link."""
    shown = []

    def run(dialog):        # the links are followed while the box is up
        _follow_every_link(dialog, opened)
        shown.append(dialog)
        return Gtk.ResponseType.OK
    monkeypatch.setattr(Gtk.Dialog, "run", run)
    message_box.show_message(None, Gtk.MessageType.INFO, "TuxTalk is uninstalled",
                          f'If TuxTalk didn\'t work out for you, <a href="{PAGE}">tell us '
                          "why</a>.", markup=True)
    assert shown
