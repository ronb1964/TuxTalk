"""Windows TuxTalk paints dark itself show light words whatever the
desktop's theme. On a light one (Breeze, Adwaita) the download window's
heading, its words and its progress bars' percentages took the theme's
dark text, on a dark grey nobody could read."""
import pytest
from gi.repository import Gdk, GObject, Gtk

from gtk_text import widgets
from tuxtalk.first_run import splash_screen as ss
from tuxtalk.ui.download_progress_dialog import DownloadTask, UnifiedDownloadDialog


@pytest.fixture
def light_theme():
    """GTK's own light theme for one test, the desktop's after."""
    settings = Gtk.Settings.get_default()
    settings.props.gtk_theme_name = "Adwaita"
    settings.props.gtk_application_prefer_dark_theme = False
    yield
    settings.reset_property("gtk-theme-name")
    settings.reset_property("gtk-application-prefer-dark-theme")


def _light(context):
    colour = context.get_color(Gtk.StateFlags.NORMAL)
    return 0.2126 * colour.red + 0.7152 * colour.green + 0.0722 * colour.blue > 0.6


def _percentage(bar):
    """The look of *bar*'s percentage, a CSS node of its own Python can't
    reach: a style context at the same place."""
    path = bar.get_path().copy()
    path.append_type(GObject.TYPE_NONE)
    path.iter_set_object_name(-1, "text")
    context = Gtk.StyleContext()
    context.set_path(path)
    context.set_parent(bar.get_style_context())
    context.set_screen(Gdk.Screen.get_default())
    return context


def _words(root):
    """The labels *root* shows outside its buttons, which have a theme's own
    background behind their words."""
    inside = {child for button in widgets(root) if isinstance(button, Gtk.Button)
              for child in widgets(button)}
    return [label for label in widgets(root) if isinstance(label, Gtk.Label) and label not in inside]


def test_the_download_window_s_words_are_light_on_its_dark_grey(light_theme):
    window = UnifiedDownloadDialog(title="Downloading", description="The <b>model</b>, 1 GB.")
    window.add_task(DownloadTask("Model", "~1 GB", lambda report, stop: True))
    window._build_dialog()
    window.dialog.show_all()
    try:
        words = _words(window.dialog)
        assert {label.get_text() for label in words} >= {"Downloading", "The model, 1 GB."}
        assert [label.get_text() for label in words if not _light(label.get_style_context())] == []
        bar = next(bar for bar in widgets(window.dialog) if isinstance(bar, Gtk.ProgressBar))
        assert _light(_percentage(bar))
    finally:
        window.dialog.destroy()


def test_the_splash_s_name_is_light_on_its_dark_box(light_theme, monkeypatch):
    """Where no icon loads, the splash shows TuxTalk's name instead."""
    monkeypatch.setattr(ss, "_icon_image", lambda _path: None)
    splash = ss.SplashScreen()
    try:
        (name,) = _words(splash.window)
        assert name.get_text() == "TuxTalk" and _light(name.get_style_context())
    finally:
        Gtk.StyleContext.remove_provider_for_screen(splash._screen, splash.css_provider)
        splash.window.destroy()
