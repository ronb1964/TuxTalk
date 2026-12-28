"""The Help window offers a feedback link, and never asks for feedback itself.

Nothing in TuxTalk pops up asking for feedback, but a link people can go
looking for in Help is welcome. The link sits under the sections so it's there
whichever section is open.
"""
import pytest

from gi.repository import Gtk

from gtk_keys import press as _press, settle as _settle
from gtk_text import widgets
from tuxtalk.help import dialog as help_dialog


@pytest.fixture
def dialog(monkeypatch):
    shown = []
    # Build the window without putting it on screen.
    monkeypatch.setattr(Gtk.Window, "show_all", lambda self: shown.append(self))
    monkeypatch.setattr(Gtk.Window, "present", lambda self: None)
    help_dialog.show_help_dialog()
    yield shown[0]
    shown[0].destroy()


def test_help_has_a_feedback_link_to_discussions(dialog):
    links = [w for w in widgets(dialog) if isinstance(w, Gtk.LinkButton)]
    assert [l.get_uri() for l in links] == [help_dialog.FEEDBACK_URL]
    assert help_dialog.FEEDBACK_URL == "https://github.com/ronb1964/TuxTalk/discussions"


def test_the_link_is_outside_the_sections_so_every_section_shows_it(dialog):
    link = next(w for w in widgets(dialog) if isinstance(w, Gtk.LinkButton))
    notebook = next(w for w in widgets(dialog) if isinstance(w, Gtk.Notebook))
    assert link not in list(widgets(notebook))


def test_troubleshooting_links_are_links(dialog):
    markup = " ".join(w.get_label() or "" for w in widgets(dialog) if isinstance(w, Gtk.Label))
    assert '<a href="https://github.com/ronb1964/TuxTalk/issues"' in markup
    assert f'<a href="{help_dialog.FEEDBACK_URL}"' in markup


def _help_labels(dialog):
    return [w for w in widgets(dialog) if isinstance(w, Gtk.Label) and w.get_use_markup()]


def test_every_help_tab_is_valid_markup(dialog):
    """A stray & or < leaves a whole tab blank (GTK drops bad markup)."""
    from gi.repository import Pango
    labels = _help_labels(dialog)
    assert labels
    import re
    for label in labels:
        # GTK labels add <a href> links on top of Pango markup.
        markup = re.sub(r"</?a\b[^>]*>", "", label.get_label())
        Pango.parse_markup(markup, -1, "\0")   # raises on bad markup
        assert label.get_text().strip()


def test_help_lists_every_tray_preset(dialog):
    """Help must name each of today's tray presets."""
    from tuxtalk.engines import recommend
    text = "\n".join(l.get_text() for l in _help_labels(dialog))
    for preset in recommend.presets(["en"], recommend.Hardware(None)):
        assert f"{preset.label}:" in text, f"Help doesn't mention the {preset.label} preset"


def _notebook(dialog):
    return next(w for w in widgets(dialog) if isinstance(w, Gtk.Notebook))


def _titles(notebook):
    return [notebook.get_tab_label_text(notebook.get_nth_page(n))
            for n in range(notebook.get_n_pages())]


def _title(notebook):
    return notebook.get_tab_label_text(notebook.get_nth_page(notebook.get_current_page()))


def test_every_section_is_a_tab_in_order_and_opens(dialog):
    """Sections are tabs along the top, as in Preferences: each one, in
    Help's order with Start Here first and open, and choosing it shows its
    page."""
    from tuxtalk.help import text as help_text
    notebook = _notebook(dialog)
    titles = [title for title, _ in help_text.tabs()]
    assert _titles(notebook) == titles and titles[0] == "Start Here"
    assert _title(notebook) == "Start Here"
    for number, title in enumerate(titles):
        notebook.set_current_page(number)
        assert _title(notebook) == title


def test_help_has_the_look_of_preferences(dialog):
    """The two windows match: Help carries the class Preferences' stylesheet
    is scoped to, and has its title above the tabs."""
    from tuxtalk.ui import style as ui_style
    assert dialog.get_style_context().has_class(ui_style.STYLE_CLASS)
    assert any(isinstance(w, Gtk.Label) and w.get_text() == "TuxTalk Help"
               for w in widgets(dialog))


@pytest.fixture
def shown_help(monkeypatch):
    """Help as it opens on the (hidden) test display, on the section asked
    for, ready for key presses."""
    opened = []

    def show(tab=None):
        opened.append(help_dialog.show_help_dialog(tab=tab))
        _settle()
        return opened[-1]
    yield show
    for dialog in opened:
        dialog.destroy()


def _page_text(notebook):
    """The open section's first text Tab reaches (its first card's), and
    the page's scrolling."""
    page = notebook.get_nth_page(notebook.get_current_page())
    label = next(w for w in widgets(page) if isinstance(w, Gtk.Label) and w.get_can_focus())
    return label, page.get_vadjustment()


def test_tab_from_the_tabs_goes_into_the_open_sections_text(shown_help):
    """On the tabs the arrows change section; Tab then goes into that
    section's text, and Shift+Tab back to the tabs, on the same section."""
    from gi.repository import Gdk
    dialog = shown_help()
    notebook = _notebook(dialog)
    assert dialog.get_focus() is notebook
    for _tab in range(3):           # past Commands and Chatting
        _press(dialog, Gdk.KEY_Right)
    assert _title(notebook) == "Writing"
    _press(dialog, Gdk.KEY_Tab)
    label, _ = _page_text(notebook)
    assert _title(notebook) == "Writing"
    assert dialog.get_focus() is label
    assert not label.get_selection_bounds()[0], "focusing it selected the whole text"
    _press(dialog, Gdk.KEY_ISO_Left_Tab, Gdk.ModifierType.SHIFT_MASK)
    assert dialog.get_focus() is notebook and _title(notebook) == "Writing"


def test_the_keys_scroll_the_text(shown_help):
    """In the text, Page Down and Down scroll it, End and Home go to either
    end, and the keyboard stays in the text."""
    from gi.repository import Gdk
    dialog = shown_help("writing")
    notebook = _notebook(dialog)
    _press(dialog, Gdk.KEY_Tab)
    label, scroll = _page_text(notebook)
    start = scroll.get_value()
    _press(dialog, Gdk.KEY_Page_Down)
    paged = scroll.get_value()
    assert paged > start
    _press(dialog, Gdk.KEY_Down)
    assert scroll.get_value() > paged
    _press(dialog, Gdk.KEY_End)
    assert scroll.get_value() == pytest.approx(scroll.get_upper() - scroll.get_page_size())
    _press(dialog, Gdk.KEY_Home)
    assert scroll.get_value() == scroll.get_lower()
    assert dialog.get_focus() is label


def test_shift_with_a_scrolling_key_is_left_to_the_text(shown_help):
    """Shift+Down and Shift+End extend a selection in the text: the page
    doesn't scroll instead."""
    from gi.repository import Gdk
    dialog = shown_help("writing")
    notebook = _notebook(dialog)
    _press(dialog, Gdk.KEY_Tab)
    _label, scroll = _page_text(notebook)
    start = scroll.get_value()
    _press(dialog, Gdk.KEY_Page_Down, Gdk.ModifierType.SHIFT_MASK)
    _press(dialog, Gdk.KEY_End, Gdk.ModifierType.SHIFT_MASK)
    assert scroll.get_value() == start


def test_tab_goes_card_by_card_on_the_commands_tab(shown_help):
    """Commands is cards, not one text: Tab reaches the text over them, then
    each card in turn, named for a screen reader, the page scrolling to show
    it; Page Down still scrolls."""
    from gi.repository import Gdk
    dialog = shown_help("commands")
    notebook = _notebook(dialog)
    scroll = notebook.get_nth_page(notebook.get_current_page()).get_vadjustment()
    _press(dialog, Gdk.KEY_Tab)
    intro = dialog.get_focus()
    assert isinstance(intro, Gtk.Label) and "There are two kinds" in intro.get_text()
    start = scroll.get_value()
    _press(dialog, Gdk.KEY_Page_Down)
    assert scroll.get_value() > start + scroll.get_page_size() / 2
    assert dialog.get_focus() is intro
    _press(dialog, Gdk.KEY_Home)
    names = []
    for _card in range(4):
        _press(dialog, Gdk.KEY_Tab)
        names.append(dialog.get_focus().get_accessible().get_name())
    assert names == ["Punctuation", "Brackets", "Formatting", "Literal Words"]
    card, top = dialog.get_focus().get_allocation(), scroll.get_value()
    assert top <= card.y < top + scroll.get_page_size(), "the fourth card wasn't scrolled to"


def test_the_cards_stand_apart(shown_help):
    """Each card takes its margin and border around its rows, so a gap shows
    between one card and the next: with the card's style on a widget that
    drops them, the cards touched."""
    dialog = shown_help("commands")
    cards = [w for w in widgets(dialog) if w.get_style_context().has_class("tt-card")]
    assert cards
    for card in cards:
        rows = sum(child.get_allocated_height() for child in card.get_children())
        assert card.get_allocated_height() - rows >= 12


def test_help_opens_on_the_section_asked_for_with_the_keyboard_there(shown_help):
    """Opened on a section (Preferences' Labs link opens Writing): it shows,
    and the keyboard (and a screen reader) is on the tabs, not on a link."""
    dialog = shown_help("tips")
    notebook = _notebook(dialog)
    assert _title(notebook) == "Tips"
    assert dialog.get_focus() is notebook


def test_a_screen_reader_hears_the_tabs_named(dialog):
    assert _notebook(dialog).get_accessible().get_name() == "Help sections"


def test_every_tab_shows_on_a_normal_screen(monkeypatch, shown_help):
    """On a screen with room, all the tabs are in view at once: no arrows."""
    from tuxtalk.ui import window_fit
    monkeypatch.setattr(window_fit, "workarea_width", lambda: 1920)
    dialog = shown_help()
    notebook = _notebook(dialog)
    assert not notebook.get_scrollable()
    assert dialog.get_allocated_width() >= notebook.get_preferred_width()[0]


def test_help_fits_a_narrow_screen(monkeypatch, shown_help):
    """With large text or a small screen, Help opens no wider than the
    screen, its lines wrapping and its tabs scrolling, instead of running
    off its edge: the window as shown, not only the size it asked for."""
    from tuxtalk.ui import window_fit
    monkeypatch.setattr(window_fit, "workarea_width", lambda: 640)
    dialog = shown_help()
    assert dialog.get_allocated_width() <= 640 - 40
    assert _notebook(dialog).get_scrollable()


def test_the_screen_width_is_the_narrowest_monitors(monkeypatch):
    """A portrait screen (600 wide, 1600 tall) beside a landscape one: the
    width came from the shortest monitor, the landscape one, and Help could
    open 800 px wide on the 600 px screen."""
    from types import SimpleNamespace as Fake
    from tuxtalk.ui import window_fit

    def monitor(width, height):
        area = Fake(width=width, height=height)
        return Fake(get_workarea=lambda: area, get_geometry=lambda: area)
    monitors = [monitor(1920, 1080), monitor(600, 1600)]
    display = Fake(get_n_monitors=lambda: 2, get_monitor=monitors.__getitem__)
    monkeypatch.setattr(window_fit.Gdk.Display, "get_default", lambda: display)
    assert window_fit.workarea_width() == 600


def test_opening_help_again_brings_the_open_one_forward(dialog, monkeypatch):
    """Each click on Help opened one more Help window. Asked for a section,
    the open one turns to it."""
    from tuxtalk.ui import raise_window
    raised = []
    monkeypatch.setattr(raise_window, "raise_window", raised.append)
    assert help_dialog.show_help_dialog(tab="writing") is dialog
    assert raised == [dialog]
    notebook = next(w for w in widgets(dialog) if isinstance(w, Gtk.Notebook))
    assert "Writing" in notebook.get_tab_label_text(
        notebook.get_nth_page(notebook.get_current_page()))


def test_a_closed_help_opens_anew(dialog):
    dialog.destroy()
    again = help_dialog.show_help_dialog()
    try:
        assert again is not dialog
    finally:
        again.destroy()


def _start_here(dialog):
    notebook = next(w for w in widgets(dialog) if isinstance(w, Gtk.Notebook))
    return " ".join(w.get_text() for w in widgets(notebook.get_nth_page(0))
                    if isinstance(w, Gtk.Label))


def test_help_left_open_names_a_hold_key_changed_meanwhile(dialog, monkeypatch):
    """Help left open, the hold key changed to F6, Help clicked again: the
    window brought forward says F6, on the section it was showing."""
    from tuxtalk import config
    from tuxtalk.ui import raise_window
    monkeypatch.setattr(raise_window, "raise_window", lambda window: None)
    help_dialog.open_section(next(w for w in widgets(dialog) if isinstance(w, Gtk.Notebook)),
                             "writing")
    assert "F6" not in _start_here(dialog)
    monkeypatch.setattr(config, "load_config", lambda: config.Settings(hotkey="F6"))
    assert help_dialog.show_help_dialog() is dialog
    assert "Hold F6" in _start_here(dialog)
    notebook = next(w for w in widgets(dialog) if isinstance(w, Gtk.Notebook))
    assert "Writing" in notebook.get_tab_label_text(
        notebook.get_nth_page(notebook.get_current_page()))
