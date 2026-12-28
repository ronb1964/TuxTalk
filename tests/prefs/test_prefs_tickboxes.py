"""Preferences' tickboxes: 16 px, as Breeze and Adwaita draw theirs, and the
line under each one starts under its words. They stood 24 px once everything
around them got smaller (#84), and the lines under them started at their
own places: some left of the words, some under the box."""
from gi.repository import Gtk

from gtk_text import find, widgets
from tuxtalk.prefs.tab import TICKBOX_INDENT
from tuxtalk.ui.style import Fold, use_tuxtalk_style


def _settle():
    while Gtk.events_pending():
        Gtk.main_iteration()


def test_a_tickbox_is_16_px_with_its_margins_whatever_the_theme():
    window = Gtk.Window()
    tickbox = Gtk.CheckButton()
    box = Gtk.Box()
    box.pack_start(tickbox, False, False, 0)
    window.add(box)
    use_tuxtalk_style(window)
    try:
        window.show_all()
        _settle()
        assert tickbox.get_allocated_height() == 16
        assert tickbox.get_allocated_width() == TICKBOX_INDENT
    finally:
        window.destroy()


def _text_x(label, window):
    """Where *label*'s letters start, across *window*."""
    x, _ = label.translate_coordinates(window, 0, 0)
    return x + label.get_layout_offsets()[0] - label.get_allocation().x


def _with_label(text, window):
    return next(w for w in widgets(window) if isinstance(w, Gtk.Label) and w.get_label() == text)


def _lines_under_tickboxes(prefs):
    """(tickbox, line) for every line Preferences shows under a tickbox:
    each described setting's, and those built beside it by hand."""
    from tuxtalk.prefs.text import A11Y_DESKTOPS_NOTE, A11Y_SWITCH_LABEL
    from tuxtalk.prefs.wake_words import NOT_INSTALLED, SOUND_NOTE
    window, dictation = prefs.window, prefs.dictation_tab
    pairs = [(w, w.get_parent().description) for w in widgets(window)
             if isinstance(w, Gtk.CheckButton) and hasattr(w.get_parent(), "description")]
    wake = next(w for w in widgets(window) if isinstance(w, Gtk.CheckButton)
                and w.get_label().startswith("Start dictating by saying"))
    sound = next(w for w in widgets(window) if isinstance(w, Gtk.CheckButton)
                 and w.get_label() == "Stop listening while music or videos play")
    a11y = next(w for w in widgets(window) if isinstance(w, Gtk.CheckButton)
                and w.get_label() == A11Y_SWITCH_LABEL)
    return pairs + [
        (dictation.timeout_check, dictation.timeout_label),
        (dictation.timeout_check, dictation.timeout_note),
        (wake, _with_label(NOT_INSTALLED, window)),
        (sound, _with_label(SOUND_NOTE, window)),
        (a11y, _with_label(A11Y_DESKTOPS_NOTE, window)),
    ]


def test_every_line_under_a_tickbox_starts_under_its_words(prefs_window, monkeypatch):
    from tuxtalk.desktop import a11y_switch
    from tuxtalk.prefs import wake_words as prefs_wake_words
    from tuxtalk.wake import words as wake_words
    # Every hand-built line shown: the wake word offered but its engine
    # missing, the desktop's accessibility held on by the desktop.
    monkeypatch.setattr(wake_words, "OFFERED", True)
    monkeypatch.setattr(prefs_wake_words.wake_models, "missing", lambda: ())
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
        _settle()
        for tickbox, line in pairs:
            if tickbox.get_mapped() and line.get_mapped():
                assert _text_x(line, window) == _text_x(tickbox.get_child(), window), \
                    f"{line.get_label()[:40]!r} under {tickbox.get_label()[:40]!r}"
                checked.add((tickbox, line))
    assert len(checked) == len(pairs), [t.get_label() for t, line in pairs
                                        if (t, line) not in checked]
