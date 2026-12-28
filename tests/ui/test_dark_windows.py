"""TuxTalk's windows are dark, with backgrounds and text colors of their own
picked for that. A desktop theme that stayed light drew its dark text on them:
the download window's heading was black on dark grey. Real GTK, under a theme
made up here."""
import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, GObject, Gtk  # noqa: E402

from tuxtalk.ui import style as ui_style  # noqa: E402
from tuxtalk.ui.download_progress_dialog import DownloadTask, UnifiedDownloadDialog  # noqa: E402

# A light theme whose dark variant comes out light too, which is what Breeze
# does under KDE's light color scheme.
_LIGHT_CSS = """
@define-color theme_bg_color #eff0f1;
@define-color theme_fg_color #232629;
@define-color theme_selected_bg_color #c0267a;
@define-color theme_selected_fg_color #ffffff;
window, dialog { background-color: @theme_bg_color; color: @theme_fg_color; }
"""

# A theme whose colors the desktop can change under a running program, as KDE
# does: dark at the start, light once _LIGHT_COLORS_CSS is loaded over it.
_RECOLORED_CSS = """
@define-color desktop_bg #31363b;
@define-color desktop_fg #eff0f1;
@define-color theme_bg_color @desktop_bg;
@define-color theme_fg_color @desktop_fg;
window, dialog { background-color: @theme_bg_color; color: @theme_fg_color; }
"""
_LIGHT_COLORS_CSS = b"""
@define-color desktop_bg #eff0f1;
@define-color desktop_fg #232629;
"""
# A light theme that names no accent color.
_NO_ACCENT_CSS = """
@define-color theme_bg_color #eff0f1;
window, dialog { background-color: @theme_bg_color; color: #232629; }
"""

# GTK's priority for the user's own gtk.css is 800; KDE's reload goes above it.
_KDE_RELOAD_PRIORITY = 801


def _luminance(rgba):
    channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
                for c in (rgba.red, rgba.green, rgba.blue)]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _contrast(one, other):
    high, low = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _background():
    return Gtk.Label().get_style_context().lookup_color("theme_bg_color")[1]


def _settle():
    """Long enough for a frame: GTK restyles an open window on the next one."""
    loop = GLib.MainLoop()
    GLib.timeout_add(300, loop.quit)
    loop.run()


def _desktop_turns_light():
    provider = Gtk.CssProvider()
    provider.load_from_data(_LIGHT_COLORS_CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                             _KDE_RELOAD_PRIORITY)


def _named(color):
    return Gtk.Label().get_style_context().lookup_color(color)[1].to_string()


@pytest.fixture
def _theme_left_alone():
    """Instead of conftest's: these tests run the real thing."""


@pytest.fixture
def desktop_theme(tmp_path, monkeypatch):
    """Use the theme of the given name, KdeLight, Recolored and NoAccent being
    the ones above. The settings, every stylesheet added and the window watch are
    undone afterwards."""
    for name, css in (("KdeLight", _LIGHT_CSS), ("Recolored", _RECOLORED_CSS),
                      ("NoAccent", _NO_ACCENT_CSS)):
        folder = tmp_path / "share" / "themes" / name / "gtk-3.0"
        folder.mkdir(parents=True)
        for sheet in ("gtk.css", "gtk-dark.css"):
            (folder / sheet).write_text(css)
    monkeypatch.setenv("GTK_DATA_PREFIX", str(tmp_path))
    monkeypatch.delenv("GTK_THEME", raising=False)
    added = []
    add = Gtk.StyleContext.add_provider_for_screen

    def remember(screen, provider, priority):
        added.append(provider)
        add(screen, provider, priority)

    monkeypatch.setattr(Gtk.StyleContext, "add_provider_for_screen", remember)
    monkeypatch.setattr(ui_style, "_sheets_on_screen", set())
    monkeypatch.setattr(ui_style, "_dark", ui_style._Darkening())
    settings = Gtk.Settings.get_default()
    names = ("gtk-theme-name", "gtk-application-prefer-dark-theme")
    before = [settings.get_property(name) for name in names]

    def use(theme):
        settings.set_property("gtk-application-prefer-dark-theme", False)
        settings.set_property("gtk-theme-name", theme)

    yield use
    # A look queued by a window's style change runs now, while what it would
    # change is still undone below, not in a later test's main loop.
    while Gtk.events_pending():
        Gtk.main_iteration()
    if ui_style._dark.hook is not None:
        GObject.remove_emission_hook(Gtk.Widget, "realize", ui_style._dark.hook)
    for provider in added:
        Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(), provider)
    for name, value in zip(names, before, strict=True):
        settings.set_property(name, value)


def test_a_theme_that_stays_light_gives_way_to_a_dark_one(desktop_theme):
    desktop_theme("KdeLight")
    ui_style.prefer_dark_theme()
    assert _luminance(_background()) < 0.2


def test_a_window_opened_after_the_desktop_turned_light_is_dark(desktop_theme):
    desktop_theme("Recolored")
    ui_style.keep_windows_dark()
    _desktop_turns_light()
    assert _luminance(_background()) > 0.5      # what it would have looked like
    window = Gtk.Window()
    try:
        window.show_all()
        assert _luminance(_background()) < 0.2
    finally:
        window.destroy()


def test_an_open_window_stays_dark_when_the_desktop_turns_light(desktop_theme):
    desktop_theme("Recolored")
    ui_style.keep_windows_dark()
    window = Gtk.Window()
    try:
        window.show_all()
        _settle()
        _desktop_turns_light()
        _settle()
        assert _luminance(_background()) < 0.2
    finally:
        window.destroy()


def test_a_theme_that_cannot_be_swapped_is_tried_once(desktop_theme, monkeypatch):
    """A GTK_THEME set by the user keeps winning."""
    desktop_theme("KdeLight")
    tries = []
    monkeypatch.setattr(ui_style, "_use_gtk_dark_theme", tries.append)
    ui_style.keep_windows_dark()
    for _window in range(2):
        window = Gtk.Window()
        window.show_all()
        _settle()
        window.destroy()
    assert len(tries) == 1


def test_the_recording_indicator_keeps_the_desktop_accent(desktop_theme):
    """Adwaita's dark variant darkens the accent to 2.2:1 on dark."""
    desktop_theme("Adwaita")
    accent = ui_style.desktop_accent_rgb()
    ui_style.prefer_dark_theme()
    assert ui_style.desktop_accent_rgb() == accent


def test_the_desktop_accent_color_survives_the_swap(desktop_theme):
    desktop_theme("KdeLight")
    accent = _named("theme_selected_bg_color")
    ui_style.prefer_dark_theme()
    assert _named("theme_selected_bg_color") == accent


def test_link_buttons_are_readable(desktop_theme):
    """About's links: GTK's own link blue is too dim on its dark grey."""
    desktop_theme("KdeLight")
    ui_style.prefer_dark_theme()
    link = Gtk.LinkButton.new_with_label("https://tuxtalk.app", "Website")
    text = link.get_child().get_style_context()
    background = Gtk.Label().get_style_context().lookup_color("theme_bg_color")[1]
    window = Gtk.Window()
    window.add(link)
    window.show_all()
    try:
        assert _contrast(text.get_color(text.get_state()), background) >= 4.5
    finally:
        window.destroy()


def test_high_contrast_stays_high_contrast(desktop_theme):
    desktop_theme("HighContrast")
    ui_style.prefer_dark_theme()
    assert Gtk.Settings.get_default().get_property("gtk-theme-name") == "HighContrastInverse"


def test_a_theme_without_an_accent_still_gives_the_indicator_one(desktop_theme):
    """The swap to GTK's dark theme brings an accent the desktop never showed."""
    desktop_theme("NoAccent")
    assert ui_style._theme_color("theme_selected_bg_color") is None   # none left over
    ui_style.prefer_dark_theme()
    assert ui_style.desktop_accent_rgb() == ui_style.FALLBACK_ACCENT


def test_preparing_windows_asks_for_dark_ones(monkeypatch):
    done = []
    for name in ("keep_windows_dark", "load_emoji_font"):
        monkeypatch.setattr(ui_style, name, lambda name=name: done.append(name))
    monkeypatch.setattr(ui_style.window_fit, "fit_windows_to_screen", lambda: None)
    ui_style.prepare_windows()
    assert "keep_windows_dark" in done


def test_the_download_window_is_readable_when_the_theme_stays_light(desktop_theme):
    """A GTK_THEME the user set wins over TuxTalk's dark one, so the window
    that paints its own dark background paints its text too."""
    desktop_theme("KdeLight")
    window = UnifiedDownloadDialog(title="Downloading")
    window.add_task(DownloadTask("AI model", "2.7 GB", None))
    window._build_dialog()
    try:
        heading = window.dialog.get_content_area().get_children()[0]
        text = heading.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        background = Gdk.RGBA()
        background.parse("#2b2b2b")
        assert _contrast(text, background) >= 4.5
    finally:
        window.dialog.destroy()
