"""Whoever moves through TuxTalk's windows with the keyboard sees where they
are, and which button Enter presses.

KDE's Breeze marks focus and the default button with a border colour, which
prefs_style.css's own borders painted over: a focused button looked like every
other one. Each kind of control is drawn with and without the keyboard on it,
and the pixels are compared, so a later rule can't paint over the ring.
"""
import time

import cairo
import pytest
from gtk_keys import click, press, settle

RING = (0x8a, 0xb4, 0xf8)        # the focus ring, as on a focused Help card
DEFAULT_EDGE = (0xd4, 0xd4, 0xd4)


def _button(*classes, flat=False):
    from gi.repository import Gtk
    button = Gtk.Button(label="Button")
    for name in classes:
        button.get_style_context().add_class(name)
    if flat:
        button.set_relief(Gtk.ReliefStyle.NONE)
    return button


def _notebook():
    from gi.repository import Gtk
    notebook = Gtk.Notebook()
    for name in ("Open tab", "Second", "Third"):
        notebook.append_page(Gtk.Label(label="page"), Gtk.Label(label=name))
    return notebook


def _list():
    from gi.repository import Gtk
    store = Gtk.ListStore(str)
    store.append(["word"])
    tree = Gtk.TreeView(model=store)
    tree.append_column(Gtk.TreeViewColumn("Word", Gtk.CellRendererText(), text=0))
    tree.get_selection().select_path(0)     # a selected row looks the same without the keyboard
    return tree


def _dropdown():
    from gi.repository import Gtk
    combo = Gtk.ComboBoxText()
    combo.append_text("F8")
    combo.set_active(0)
    return combo


def _paragraph():
    from tuxtalk.help import cards
    return cards.paragraph("A paragraph between the cards.")


def _next_frames():
    """Let GTK lay out and draw: it makes room for a new ring, and measures a
    list's rows, a frame or two after the events are handled."""
    end = time.monotonic() + 0.2
    while time.monotonic() < end:
        settle()


def _controls():
    """A maker for each kind of control the stylesheet draws."""
    from gi.repository import Gtk
    return {
        "button": _button,
        "suggested button": lambda: _button("suggested-action"),
        "destructive button": lambda: _button("destructive-action"),
        "flat button": lambda: _button(flat=True),
        "link button": lambda: Gtk.LinkButton.new_with_label("https://tuxtalk.app", "Link"),
        "tickbox": lambda: Gtk.CheckButton(label="Tickbox"),
        "radio button": lambda: Gtk.RadioButton(label="Radio button"),
        "dropdown": _dropdown,
        "number box": lambda: Gtk.SpinButton.new_with_range(0, 10, 1),
        "text box": Gtk.Entry,
        "search box": Gtk.SearchEntry,
        "slider": lambda: Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 10, 1),
        "tabs": _notebook,
        "list": _list,
        "paragraph": _paragraph,
    }


def _takes_keyboard(widget):
    """The widget inside *widget* the keyboard goes to: a dropdown's button."""
    from gi.repository import Gtk
    if not isinstance(widget, Gtk.ComboBox):
        return widget
    inside = []
    widget.forall(inside.append)
    while inside:
        child = inside.pop()
        if isinstance(child, Gtk.ToggleButton):
            return child
        if isinstance(child, Gtk.Container):
            child.forall(inside.append)
    raise AssertionError("the dropdown has no button")


def _places(widget, colour):
    """Where in and just around *widget*, in its window, pixels are *colour*,
    give or take a rounding step."""
    window = widget.get_toplevel()
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, window.get_allocated_width(),
                                 window.get_allocated_height())
    window.draw(cairo.Context(surface))
    surface.flush()
    data, stride = surface.get_data(), surface.get_stride()
    x, y = widget.translate_coordinates(window, 0, 0)
    found = []
    for row in range(y - 4, y + widget.get_allocated_height() + 4):
        for column in range(x - 4, x + widget.get_allocated_width() + 4):
            blue, green, red = data[row * stride + column * 4:row * stride + column * 4 + 3]
            if all(abs(a - b) <= 2 for a, b in zip((red, green, blue), colour, strict=True)):
                found.append((column, row))
    return found


def _pixels(widget, colour):
    return len(_places(widget, colour))


@pytest.fixture
def show():
    """Put widgets in a window with TuxTalk's look, shown and in front."""
    from gi.repository import Gtk
    from tuxtalk.ui import style as ui_style
    windows = []
    # The theme fades a ring in; a picture taken on the way has none.
    settings = Gtk.Settings.get_default()
    animations = settings.props.gtk_enable_animations
    settings.props.gtk_enable_animations = False

    def build(*widgets):
        window = Gtk.Window()
        ui_style.use_tuxtalk_style(window)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=12)
        for widget in widgets:
            widget.set_halign(Gtk.Align.START)
            box.pack_start(widget, False, False, 0)
        window.add(box)
        windows.append(window)
        window.show_all()
        window.present()
        window.get_window().focus(0)
        _next_frames()
        return window

    yield build
    for window in windows:
        window.destroy()
    settings.props.gtk_enable_animations = animations


def _keyboard_on(window, widget):
    """Move the keyboard to *widget* (None: to nothing), as Tab does."""
    from gi.repository import Gtk
    window.set_focus(None)
    if widget is not None:
        widget.child_focus(Gtk.DirectionType.TAB_FORWARD)
    window.set_focus_visible(True)
    _next_frames()


@pytest.mark.parametrize("kind", [
    "button", "suggested button", "destructive button", "flat button", "link button",
    "tickbox", "radio button", "dropdown", "number box", "text box", "search box",
    "slider", "tabs", "list", "paragraph"])
def test_the_keyboard_is_ringed_and_nothing_moves(show, kind):
    widget = _controls()[kind]()
    widget.set_size_request(160, -1)
    window = show(widget)
    target = _takes_keyboard(widget)
    _keyboard_on(window, None)
    before = _pixels(widget, RING), widget.get_allocation()
    _keyboard_on(window, target)
    assert target.has_focus()
    after = widget.get_allocation()
    assert _pixels(widget, RING) >= before[0] + 50
    assert (after.x, after.y, after.width, after.height) == (
        before[1].x, before[1].y, before[1].width, before[1].height)


def test_only_the_open_tab_is_ringed(show):
    notebook = _notebook()
    window = show(notebook)
    _keyboard_on(window, notebook)
    second = notebook.get_tab_label(notebook.get_nth_page(1))
    next_tab = second.translate_coordinates(window, 0, 0)[0]
    ringed = _places(notebook, RING)
    assert len(ringed) >= 50 and max(x for x, _y in ringed) < next_tab


def test_a_link_in_a_text_is_ringed_when_tab_reaches_it(show):
    from gi.repository import Gtk
    from tuxtalk.ui import style as ui_style
    text = Gtk.Label()
    text.set_markup('Words and <a href="https://tuxtalk.app">a link</a>')
    ui_style.selectable_text(text)
    window = show(text)
    _keyboard_on(window, text)      # Tab stops on the text first
    before = _pixels(text, RING)
    window.child_focus(Gtk.DirectionType.TAB_FORWARD)
    _next_frames()
    assert text.get_current_uri() == "https://tuxtalk.app"
    assert _pixels(text, RING) >= before + 50


def test_the_default_button_is_marked_and_a_focused_one_looks_different(show):
    ok, other = _button(), _button()
    ok.set_can_default(True)
    window = show(ok, other)
    ok.grab_default()
    _keyboard_on(window, None)
    assert _pixels(ok, DEFAULT_EDGE) >= _pixels(other, DEFAULT_EDGE) + 50
    assert _pixels(ok, RING) == 0
    # With the keyboard on another button Enter presses that one: it has the
    # ring, and OK gives up its mark.
    _keyboard_on(window, other)
    assert _pixels(other, RING) >= 50
    assert _pixels(ok, DEFAULT_EDGE) < 50


def _page_of_buttons():
    """A scrolling page, as a tab of Preferences or Help is, taller than the
    window it's in."""
    from gi.repository import Gtk
    column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    buttons = [_button() for _ in range(20)]
    for button in buttons:
        column.pack_start(button, False, False, 0)
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_size_request(200, 300)
    scrolled.add(column)
    return scrolled, buttons


@pytest.mark.parametrize("window_scrolls_too", [False, True],
                         ids=["a page", "a page in a window too tall for its screen"])
def test_tab_keeps_the_keyboard_clear_of_the_more_below_fade(show, window_scrolls_too):
    from gi.repository import Gdk, Gtk
    scrolled, buttons = _page_of_buttons()
    content = scrolled
    if window_scrolls_too:      # as ui/window_fit.py wraps a window's content
        content = Gtk.ScrolledWindow()
        content.set_size_request(220, 320)
        content.add(scrolled)
    window = show(content)
    page = scrolled.get_vadjustment()
    buttons[0].grab_focus()
    for button in buttons[1:]:
        press(window, Gdk.KEY_Tab)
        assert button.has_focus()
        bottom = button.translate_coordinates(scrolled, 0, button.get_allocated_height())[1]
        at_the_end = page.get_value() >= page.get_upper() - page.get_page_size() - 1
        assert bottom <= page.get_page_size() - 70 or at_the_end


def test_a_click_under_the_fade_leaves_the_page_where_it_is(show):
    scrolled, buttons = _page_of_buttons()
    show(scrolled)
    page = scrolled.get_vadjustment()
    under = next(b for b in buttons if b.translate_coordinates(
        scrolled, 0, b.get_allocated_height())[1] > page.get_page_size() - 40)
    click(under)
    assert under.has_focus() and page.get_value() == 0
