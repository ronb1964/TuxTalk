"""Every dropdown, number box and text box in Preferences and Help is one
height, and every button another, whatever sits beside it. The language
list stood a third taller than the other dropdowns (Arabic's font), the
number boxes taller still, and a button beside one of them stretched to
its height."""
import pytest
from gi.repository import Gtk

from gtk_text import find, is_shown, widgets
from tuxtalk.ui.style import Fold


def _settle():
    while Gtk.events_pending():
        Gtk.main_iteration()


def _inside(widget, kinds):
    parent = widget.get_parent()
    while parent is not None:
        if isinstance(parent, kinds):
            return True
        parent = parent.get_parent()
    return False


def _kind(widget):
    """"box" for a dropdown, number box or text box, "button" for a button
    (not a tickbox, a link, a dropdown's or number box's own parts, or one
    of Help's search results, which are cards)."""
    if isinstance(widget, (Gtk.ComboBox, Gtk.SpinButton)):
        return "box"
    if isinstance(widget, Gtk.Entry):
        return None if _inside(widget, (Gtk.ComboBox, Gtk.SpinButton)) else "box"
    if not isinstance(widget, Gtk.Button) or isinstance(widget, (Gtk.CheckButton, Gtk.LinkButton)):
        return None
    if _inside(widget, (Gtk.ComboBox, Gtk.SpinButton)):
        return None
    look = widget.get_style_context()
    return None if look.has_class("link") or look.has_class("tt-result") else "button"


def _heights(window, found):
    """Add the height of every box and button *window* shows, on each of its
    notebook's tabs with every fold open, to *found*: {kind: {height: names}}."""
    for widget in widgets(window):
        if isinstance(widget, Fold):
            widget.revealer.set_transition_duration(0)
            widget.set_open(True)
    notebook = find(window, Gtk.Notebook)
    for number in range(notebook.get_n_pages()):
        notebook.set_current_page(number)
        _settle()
        for widget in widgets(notebook.get_nth_page(number)):
            kind = _kind(widget)
            if kind is None or not is_shown(widget) or not widget.get_mapped():
                continue
            height = widget.get_allocated_height()
            name = f"{type(widget).__name__} {widget.get_label() if kind == 'button' else ''}"
            found[kind].setdefault(height, []).append(name.strip())
            if kind == "button":
                assert height == widget.get_preferred_height()[1], \
                    f"{name} stretched to {height} px by what's beside it"


@pytest.mark.parametrize("settings", [{}, {"auto_languages": "en,ar"}],
                         ids=["detect", "two languages"])
def test_boxes_share_one_height_and_buttons_another(prefs_window, monkeypatch, settings):
    from tuxtalk import config
    from tuxtalk.help import dialog as help_dialog
    window = prefs_window(**settings).window
    window.show_all()
    found = {"box": {}, "button": {}}
    _heights(window, found)
    monkeypatch.setattr(config, "load_config", config.Settings)
    help_window = help_dialog.show_help_dialog()
    try:
        _settle()
        _heights(help_window, found)
    finally:
        help_window.destroy()
    assert len(found["box"]) == 1, found["box"]
    assert len(found["button"]) == 1, found["button"]
    (box,), (button,) = found["box"], found["button"]
    assert box > button


def test_every_dropdown_is_one_width(prefs_window):
    """Their left edges line up: Preferences' dropdowns came in 14 widths."""
    window = prefs_window(auto_languages="en,ar", hotkey="F5", toggle_hotkey="Right Ctrl").window
    window.show_all()
    widths = {}
    for widget in widgets(window):
        if isinstance(widget, Fold):
            widget.revealer.set_transition_duration(0)
            widget.set_open(True)
    notebook = find(window, Gtk.Notebook)
    for number in range(notebook.get_n_pages()):
        notebook.set_current_page(number)
        _settle()
        for widget in widgets(notebook.get_nth_page(number)):
            if isinstance(widget, Gtk.ComboBox) and widget.get_mapped():
                widths.setdefault(widget.get_allocated_width(), []).append(
                    widget.get_accessible().get_name())
    assert len(widths) == 1, widths


@pytest.mark.parametrize("key, in_list, under", [
    ("F5", "F5 (reloads pages)", "F5 — reloads the page in browsers."),
    ("Right Ctrl", "Right Ctrl (no longer Ctrl)", "Right Ctrl — stops working as Ctrl."),
    ("F8", "F8", None),
])
def test_a_key_names_its_cost_in_the_list_and_in_full_once_picked(prefs_window, key,
                                                                  in_list, under):
    """Nobody picks a key blind: the list says in a few words what else it
    does, the line under the setting all of it."""
    from tuxtalk.prefs.tab import description
    combo = prefs_window(hotkey=key).dictation_tab.hotkey_combo
    assert combo.get_active_text() == in_list
    lines = description(combo).split("\n")
    assert lines[1:] == ([under] if under else [])


def test_names_and_controls_keep_to_one_grid(prefs_window):
    """In a fold as outside it, a control ends at the card's right edge, and
    what stands under a tickbox starts where its name does."""
    prefs = prefs_window(auto_timeout_enabled=True)
    window = prefs.window
    window.show_all()
    for widget in widgets(window):
        if isinstance(widget, Fold):
            widget.revealer.set_transition_duration(0)
            widget.set_open(True)
    notebook = find(window, Gtk.Notebook)
    insets = set()      # from a control's right end to its card's
    for number in range(notebook.get_n_pages()):
        notebook.set_current_page(number)
        _settle()
        for widget in widgets(notebook.get_nth_page(number)):
            if not widget.get_mapped():
                continue
            # System's Earlier settings is a list with its button, not a
            # name with its control.
            card = widget.get_ancestor(Gtk.Frame)
            if widget is not prefs.system_tab.earlier_combo and card is not None and (isinstance(widget, Gtk.ComboBox) or (
                    isinstance(widget, Gtk.Button) and widget.get_label() == "Show me")):
                end = widget.translate_coordinates(card, widget.get_allocated_width(), 0)[0]
                insets.add(card.get_allocated_width() - end)
            if isinstance(widget, Gtk.CheckButton) and widget.get_style_context().has_class(
                    "setting-name"):
                name = widget.get_child().translate_coordinates(widget.get_parent(), 0, 0)[0]
                under = widget.get_parent().get_children()[1:]
                assert [line.get_margin_start() for line in under] == [name] * len(under), widget
    assert len(insets) == 1, insets


@pytest.mark.parametrize("mic, whole", [
    ("Blue Microphones Yeti Stereo Microphone Analog Stereo", True),
    ("USB Mic", False),
])
def test_a_name_cut_in_the_list_is_written_whole_under_it(prefs_window, mic, whole):
    """With its state: the end of a long name is where "not plugged in" is."""
    from tuxtalk.prefs.tab import description
    window = prefs_window(mic=mic)
    window.window.show_all()
    window.notebook.set_current_page(1)
    _settle()
    combo = next(w for w in widgets(window.notebook.get_nth_page(1))
                 if isinstance(w, Gtk.ComboBox))
    assert combo.get_active_text() == f"{mic} (not plugged in)"
    assert (combo.get_active_text() in description(combo)) is whole


def test_search_finds_a_key_list_by_what_a_key_costs_in_full(prefs_window):
    """"reloads the page in browsers" is no longer an entry, only F5's cost."""
    from tuxtalk.prefs import search
    window = prefs_window()
    found = [s.name for s in search.search(search.index(window.notebook), "browsers")]
    assert {"Hold-to-talk key", "Tap-to-start key"} <= set(found), found


@pytest.mark.parametrize("built", ["wake word", "graphics cards", "flatpak", "gnome",
                                   "two languages"])
def test_no_two_rows_share_a_place(prefs_window, monkeypatch, built):
    """Rows built only on some computers, which the other tests never see:
    two in one grid cell are printed over each other."""
    from tuxtalk.desktop import detect
    from tuxtalk.engines.graphics_cards import Card
    from tuxtalk.prefs import graphics_card, prefs as prefs_module
    from tuxtalk.wake import words
    settings = {}
    if built == "wake word":
        monkeypatch.setattr(words, "OFFERED", True)
        settings["wake_words"] = True
    elif built == "graphics cards":
        for name in ("cuda_offered", "vulkan_offered", "has_nvidia"):
            monkeypatch.setattr(prefs_module.PreferencesWindow, name, lambda self: True)
        monkeypatch.setattr(graphics_card, "cards_for",
                            lambda device: [Card(0, "0", "First card"), Card(1, "1", "Second card")])
        monkeypatch.setattr(graphics_card, "in_background",
                            lambda work, done: done(work()))
        settings.update(device="vulkan", model="parakeet-v3")
    elif built == "flatpak":
        monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")
    elif built == "gnome":
        monkeypatch.setattr(detect, "is_gnome", lambda: True)
    else:
        settings["auto_languages"] = "en,de"
    window = prefs_window(**settings)
    grids = [w for root in (window.window, window.audio_tab.indicator.grid)
             for w in widgets(root) if isinstance(w, Gtk.Grid)]
    for grid in grids:
        taken = {}
        for child in grid.get_children():
            left, top, width, height = (grid.child_get_property(child, name) for name in (
                "left-attach", "top-attach", "width", "height"))
            for cell in ((c, r) for c in range(left, left + width)
                         for r in range(top, top + height)):
                assert cell not in taken, (cell, taken[cell], child)
                taken[cell] = child
