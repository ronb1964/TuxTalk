"""Words in the windows TuxTalk paints dark itself can be read whatever the
desktop's colours. KDE hands GTK its colour scheme, light by default, for
windows that ask for dark too: the download window's heading, its words and
its percentages took that scheme's dark words on TuxTalk's dark grey."""
import os

import pytest
from gi.repository import Gdk, GObject, Gtk

from gtk_text import contrast, find, shown_on, widgets
from tuxtalk.first_run import splash_screen as ss
from tuxtalk.ui.download_progress_dialog import DownloadTask, UnifiedDownloadDialog


@pytest.fixture
def light_desktop():
    """The theme's light colours whatever a window asks for, as on KDE:
    GTK_THEME names the light Adwaita, and wins over the wish for dark.
    Everything as it was after."""
    settings = Gtk.Settings.get_default()
    was = (os.environ.get("GTK_THEME"), settings.props.gtk_theme_name,
           settings.props.gtk_application_prefer_dark_theme)
    os.environ["GTK_THEME"] = "Adwaita"
    settings.props.gtk_theme_name = "Adwaita"     # GTK reads GTK_THEME again on a change
    yield
    if was[0] is None:
        del os.environ["GTK_THEME"]
    else:
        os.environ["GTK_THEME"] = was[0]
    settings.props.gtk_theme_name = was[1]
    settings.props.gtk_application_prefer_dark_theme = was[2]


def _node(widget, name):
    """The look of *widget*'s CSS node *name* (a slider's number, a progress
    bar's percentage), which Python can't reach: a style context there."""
    path = widget.get_path().copy()
    path.append_type(GObject.TYPE_NONE)
    path.iter_set_object_name(-1, name)
    context = Gtk.StyleContext()
    context.set_path(path)
    context.set_parent(widget.get_style_context())
    context.set_screen(Gdk.Screen.get_default())
    return context


def _colour(context):
    return context.get_color(Gtk.StateFlags.NORMAL)


def _readable(colour, background):
    return contrast(colour, background) >= 4.5


def _words(root):
    """The labels *root* shows outside its buttons."""
    inside = {child for button in widgets(root) if isinstance(button, Gtk.Button)
              for child in widgets(button)}
    return [label for label in widgets(root) if isinstance(label, Gtk.Label) and label not in inside]


@pytest.fixture
def download_window():
    window = UnifiedDownloadDialog(title="Downloading", description="The <b>model</b>, 1 GB.")
    window.add_task(DownloadTask("Model", "~1 GB", lambda report, stop: True))
    window._build_dialog()
    window.dialog.show_all()
    yield window.dialog
    window.dialog.destroy()


def test_the_download_window_s_words_can_be_read(light_desktop, download_window):
    words = _words(download_window)
    assert {label.get_text() for label in words} >= {"Downloading", "The model, 1 GB."}
    assert [label.get_text() for label in words
            if not _readable(_colour(label.get_style_context()), shown_on(label))] == []
    bar = find(download_window, Gtk.ProgressBar)
    assert bar.get_show_text() and bar.get_text() == "0%"
    assert _readable(_colour(_node(bar, "text")), shown_on(bar))


def test_the_download_window_s_buttons_keep_the_theme_s_words(light_desktop, download_window):
    """A theme whose buttons take their words' colour from the window would
    draw Cancel light on its light button if the window's own light colour
    reached it. Such a theme's rule goes just under TuxTalk's own sheets."""
    loose = Gtk.CssProvider()
    loose.load_from_data(b"button { color: inherit; }")
    screen = Gdk.Screen.get_default()
    Gtk.StyleContext.add_provider_for_screen(screen, loose,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION - 1)
    plain = Gtk.Window()
    plain.add(Gtk.Button(label="Cancel"))
    try:
        theirs = _colour(find(plain, Gtk.Label, "Cancel").get_style_context())
        assert _colour(find(download_window, Gtk.Label, "Cancel").get_style_context()) == theirs
    finally:
        plain.destroy()
        Gtk.StyleContext.remove_provider_for_screen(screen, loose)


def test_the_splash_s_name_can_be_read(light_desktop, monkeypatch):
    """Where no icon loads, the splash shows TuxTalk's name instead."""
    monkeypatch.setattr(ss, "_icon_image", lambda _path: None)
    splash = ss.SplashScreen()
    try:
        (name,) = _words(splash.window)
        assert name.get_text() == "TuxTalk"
        assert _readable(_colour(name.get_style_context()), shown_on(name))
    finally:
        Gtk.StyleContext.remove_provider_for_screen(splash._screen, splash.css_provider)
        splash.window.destroy()

