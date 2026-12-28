"""Preferences' tickboxes: 16 px, as Breeze and Adwaita draw theirs, and the
line under each one starts under its words. They stood 24 px once everything
around them got smaller (#84), and the lines under them started at their
own places: some left of the words, some under the box."""
import pytest
from gi.repository import Gdk, Gtk

from gtk_keys import settle
from gtk_text import find, widgets
from tuxtalk.desktop import a11y_switch
from tuxtalk.prefs import wake_words as prefs_wake_words
from tuxtalk.prefs.tab import TICKBOX_INDENT
from tuxtalk.prefs.text import A11Y_DESKTOPS_NOTE, A11Y_SWITCH_LABEL
from tuxtalk.prefs.wake_words import NOT_INSTALLED, SOUND_NOTE
from tuxtalk.ui.style import Fold, use_tuxtalk_style
from tuxtalk.wake import words as wake_words

# A theme that pads and spaces its tickboxes, as adw-gtk3 (COSMIC's) and
# Everforest do; the suite itself always runs under Adwaita.
_PADDING_THEME = b"""
checkbutton { padding: 2px 3px; }
check { margin: 0 6px; padding: 2px; }
checkbutton > label { margin: 0 5px; }
"""


def _text_x(label, window):
    """Where *label*'s letters start, across *window*."""
    x, _ = label.translate_coordinates(window, 0, 0)
    return x + label.get_layout_offsets()[0] - label.get_allocation().x


def _styled(tickbox):
    """*tickbox* shown alone in a window in TuxTalk's look."""
    window = Gtk.Window()
    box = Gtk.Box()
    box.pack_start(tickbox, False, False, 0)
    window.add(box)
    use_tuxtalk_style(window)
    window.show_all()
    settle()
    return window


def test_a_tickboxs_box_is_16_px():
    tickbox = Gtk.CheckButton()
    window = _styled(tickbox)
    try:
        assert tickbox.get_allocated_height() == 16
    finally:
        window.destroy()


def _words_from_leading_edge(tickbox, window):
    """How far from *tickbox*'s leading edge its words' letters start: from
    the left in left-to-right text, from the right in right-to-left."""
    words = tickbox.get_child()
    start, _ = tickbox.translate_coordinates(window, 0, 0)
    left = _text_x(words, window) - start
    if tickbox.get_direction() != Gtk.TextDirection.RTL:
        return left
    return tickbox.get_allocated_width() - left - words.get_layout().get_pixel_extents()[1].width


@pytest.mark.parametrize("direction", [Gtk.TextDirection.LTR, Gtk.TextDirection.RTL],
                         ids=["left to right", "right to left"])
def test_a_themes_own_padding_doesnt_move_a_tickboxs_words(direction):
    """GTK mirrors the window on an Arabic, Hebrew or Persian desktop, so the
    words start past the box on its right there."""
    theme = Gtk.CssProvider()
    theme.load_from_data(_PADDING_THEME)
    screen = Gdk.Screen.get_default()
    was = Gtk.Widget.get_default_direction()
    Gtk.StyleContext.add_provider_for_screen(screen, theme,
                                             Gtk.STYLE_PROVIDER_PRIORITY_SETTINGS)
    Gtk.Widget.set_default_direction(direction)
    window = None
    try:
        tickbox = Gtk.CheckButton(label="Words")
        window = _styled(tickbox)
        assert _words_from_leading_edge(tickbox, window) == TICKBOX_INDENT
    finally:
        Gtk.Widget.set_default_direction(was)
        Gtk.StyleContext.remove_provider_for_screen(screen, theme)
        if window is not None:
            window.destroy()


def _described_by(window, text):
    """The tickbox a screen reader describes with *text*."""
    return next(w for w in widgets(window) if isinstance(w, Gtk.CheckButton)
                and w.get_accessible().get_description() == text)


def _lines_under_tickboxes(prefs):
    """(tickbox, line) for every line Preferences shows under a tickbox:
    each described setting's, and those built beside it by hand."""
    window, dictation = prefs.window, prefs.dictation_tab
    pairs = [(w, w.get_parent().description) for w in widgets(window)
             if isinstance(w, Gtk.CheckButton) and hasattr(w.get_parent(), "description")]
    return pairs + [
        (dictation.timeout_check, dictation.timeout_label),
        (dictation.timeout_check, dictation.timeout_note),
        (_described_by(window, NOT_INSTALLED), find(window, Gtk.Label, NOT_INSTALLED)),
        (_described_by(window, SOUND_NOTE), find(window, Gtk.Label, SOUND_NOTE)),
        (find(window, Gtk.CheckButton, A11Y_SWITCH_LABEL),
         find(window, Gtk.Label, A11Y_DESKTOPS_NOTE)),
    ]


def test_every_line_under_a_tickbox_starts_under_its_words(prefs_window, monkeypatch):
    """On every tab, every fold open, with each line built by hand showing:
    Power Saving's minutes and note, the wake word's (offered, its engine
    missing) and the desktop's accessibility's (held on by the desktop)."""
    monkeypatch.delenv("FLATPAK_ID", raising=False)     # Labs isn't in the Flatpak
    monkeypatch.setattr(wake_words, "OFFERED", True)
    monkeypatch.setattr(prefs_wake_words.wake_spotter, "installed", lambda: False)
    monkeypatch.setattr(a11y_switch, "is_on", lambda: True)
    monkeypatch.setattr(a11y_switch, "turned_on_by_tuxtalk", lambda: False)
    prefs = prefs_window(auto_timeout_enabled=True, wake_words=True)
    window = prefs.window
    window.show_all()
    for widget in widgets(window):
        if isinstance(widget, Fold):
            widget.revealer.set_transition_duration(0)
            widget.set_open(True)
    pairs = _lines_under_tickboxes(prefs)
    notebook = find(window, Gtk.Notebook)
    checked = set()
    for number in range(notebook.get_n_pages()):
        notebook.set_current_page(number)
        settle()
        for tickbox, line in pairs:
            if tickbox.get_mapped() and line.get_mapped():
                assert _text_x(line, window) == _text_x(tickbox.get_child(), window), \
                    f"{line.get_label()[:40]!r} under {tickbox.get_label()[:40]!r}"
                checked.add((tickbox, line))
    assert len(checked) == len(pairs), [t.get_label() for t, line in pairs
                                        if (t, line) not in checked]
