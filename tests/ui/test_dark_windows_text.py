"""Words in the windows TuxTalk paints dark itself can be read whatever the
desktop's colours. KDE hands GTK its colour scheme, light by default, for
windows that ask for dark too: the download window's heading, its words and
its percentages, and the number beside Preferences' Input Volume slider,
took that scheme's dark words on TuxTalk's dark grey."""
import pytest
from gi.repository import Gdk, GObject, Gtk

from gtk_text import contrast, find, shown_on, widgets
from tuxtalk import config
from tuxtalk.first_run import splash_screen as ss
from tuxtalk.help import dialog as help_dialog
from tuxtalk.help.dialog import REPORT_BUTTON
from tuxtalk.sound import mic_volume
from tuxtalk.ui.download_progress_dialog import DownloadTask, UnifiedDownloadDialog

# A theme's own sheet is added at the settings priority: one just above it
# stands in for a theme, under TuxTalk's own sheets.
_OVER_THE_THEME = Gtk.STYLE_PROVIDER_PRIORITY_SETTINGS + 1


def _sheet(css):
    """Add *css* over the theme for one test; returns what takes it away."""
    sheet = Gtk.CssProvider()
    sheet.load_from_data(css)
    screen = Gdk.Screen.get_default()
    Gtk.StyleContext.add_provider_for_screen(screen, sheet, _OVER_THE_THEME)
    return lambda: Gtk.StyleContext.remove_provider_for_screen(screen, sheet)


@pytest.fixture
def light_desktop():
    """Breeze's dark words on every node, as a light colour scheme gives."""
    remove = _sheet(b"* { color: #232629; }")
    yield
    remove()


def _node(widget, name):
    """The look of *widget*'s CSS node *name* (a slider's number, a progress
    bar's percentage), which Python can't reach: a style context there."""
    path = widget.get_path().copy()
    path.iter_set_state(-1, widget.get_state_flags())      # a disabled slider's :disabled
    path.append_type(GObject.TYPE_NONE)
    path.iter_set_object_name(-1, name)
    context = Gtk.StyleContext()
    context.set_path(path)
    context.set_parent(widget.get_style_context())
    context.set_screen(Gdk.Screen.get_default())
    return context


def _colour(context):
    return context.get_color(context.get_state())


def _readable(widget, colour=None):
    """Whether *widget*'s words (or *colour*, drawn in it) can be read on
    what they are drawn on, faded as much as it and its parents are."""
    seen = (colour or _colour(widget.get_style_context())).copy()
    above = widget
    while above is not None:
        seen.alpha *= above.get_opacity()
        above = above.get_parent()
    return contrast(seen, shown_on(widget)) >= 4.5


def _labels_outside_buttons(root):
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
    words = _labels_outside_buttons(download_window)
    assert {label.get_text() for label in words} >= {"Downloading", "The model, 1 GB."}
    assert [label.get_text() for label in words if not _readable(label)] == []
    bar = find(download_window, Gtk.ProgressBar)
    assert bar.get_show_text() and bar.get_text() == "0%"
    assert _readable(bar, _colour(_node(bar, "text")))


def test_the_download_window_s_buttons_keep_the_theme_s_words(download_window):
    """A theme whose buttons take their words' colour from the window would
    draw Cancel light on its light button if the window's own light colour
    reached it."""
    remove = _sheet(b"window, dialog { color: #232629; } button, button label { color: inherit; }")
    plain = Gtk.Window()
    plain.add(Gtk.Button(label="Cancel"))
    try:
        theirs = _colour(find(plain, Gtk.Label, "Cancel").get_style_context())
        assert _colour(find(download_window, Gtk.Label, "Cancel").get_style_context()) == theirs
    finally:
        plain.destroy()
        remove()


def test_the_splash_s_name_can_be_read(light_desktop, monkeypatch):
    """Where no icon loads, the splash shows TuxTalk's name instead."""
    monkeypatch.setattr(ss, "_icon_image", lambda _path: None)
    splash = ss.SplashScreen()
    try:
        (name,) = _labels_outside_buttons(splash.window)
        assert name.get_text() == "TuxTalk" and _readable(name)
    finally:
        Gtk.StyleContext.remove_provider_for_screen(splash._screen, splash.css_provider)
        splash.window.destroy()


def test_an_icon_that_wont_load_leaves_the_splash_its_name(tmp_path):
    broken = tmp_path / "tuxtalk.png"
    broken.write_bytes(b"not a picture")
    assert ss._icon_image(str(broken)) is None


def test_the_number_beside_preferences_slider_can_be_read(light_desktop, prefs_window,
                                                          monkeypatch):
    """Disabled (while Preferences is busy), it is dim."""
    monkeypatch.setattr(mic_volume, "get_volume", lambda source: 42)
    window = prefs_window().window
    sliders = [s for s in widgets(window) if isinstance(s, Gtk.Scale) and s.get_draw_value()]
    assert sliders
    assert all(_readable(s, _colour(_node(s, "value"))) for s in sliders)
    sliders[0].set_sensitive(False)
    assert _colour(_node(sliders[0], "value")).to_string() == "rgb(106,106,106)"



def test_words_on_an_accent_button_are_the_desktop_s_words_on_its_accent(light_desktop,
                                                                          monkeypatch):
    """Help's Report a Problem button: its words were Preferences' grey, 1.7:1
    on KDE's default blue. Disabled, an accent button looks disabled (read
    with animations off: the change is a fade)."""
    monkeypatch.setattr(config, "load_config", config.Settings)
    monkeypatch.setattr(Gtk.Settings.get_default().props, "gtk_enable_animations", False)
    help_window = help_dialog.show_help_dialog()
    try:
        button = find(help_window, Gtk.Button, REPORT_BUTTON)
        label = button.get_child()
        found, on_accent = button.get_style_context().lookup_color("theme_selected_fg_color")
        assert found and _colour(label.get_style_context()) == on_accent
        button.set_sensitive(False)
        assert _colour(label.get_style_context()).to_string() == "rgb(106,106,106)"
        background = button.get_style_context().get_property(
            "background-color", button.get_style_context().get_state())
        assert background.to_string() == "rgb(42,42,42)"
    finally:
        help_window.destroy()
