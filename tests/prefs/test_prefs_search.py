"""Preferences' search box: a setting known by name is found whichever tab
or fold it's in, and picking it opens its tab and folds, puts the keyboard
on it and lights it, so it's plain what was found."""
import time

import cairo
import gi
import numpy as np
import pytest

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from gtk_keys import click, search_for, settle, wheel_down  # noqa: E402
from gtk_text import is_shown, widgets  # noqa: E402
from tuxtalk.prefs import search as prefs_search  # noqa: E402
from tuxtalk.prefs.search_box import count_line  # noqa: E402
from tuxtalk.ui.style import Fold  # noqa: E402

# What a person changes or presses in Preferences.
_CONTROLS = (Gtk.Button, Gtk.ComboBox, Gtk.SpinButton, Gtk.Scale, Gtk.Switch, Gtk.Entry,
             Gtk.TextView, Gtk.TreeView)


def _search(window, text):
    """Type *text* in the box; the matches it shows."""
    window.search.box.set_text(text)
    window.search.box.emit("search-changed")    # GTK waits a moment while typing goes on
    return window.search.matches


def _tab(window):
    notebook = window.notebook
    return notebook.get_menu_label_text(notebook.get_nth_page(notebook.get_current_page()))


def _has_keyboard(window, control):
    """Whether the keyboard is on *control*: a dropdown passes it to its button."""
    focus = window.window.get_focus()
    return focus is not None and (focus == control or focus.is_ancestor(control))


def _key(window, keyval, state=0):
    event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
    event.keyval, event.state, event.window = keyval, state, window.window.get_window()
    return window.window.emit("key-press-event", event)


def _inside_a_control(widget):
    parent = widget.get_parent()
    while parent is not None:
        if isinstance(parent, _CONTROLS):
            return True
        parent = parent.get_parent()
    return False


def _shown_controls(window):
    """Every control on every tab a person can see, every fold open, as
    (tab, control): read with gtk_text's walk, not the search's own."""
    notebook = window.notebook
    for number in range(notebook.get_n_pages()):
        notebook.set_current_page(number)
        page = notebook.get_nth_page(number)
        for fold in [w for w in widgets(page) if isinstance(w, Fold)]:
            fold.set_open(True)
        for widget in widgets(page):
            if (isinstance(widget, _CONTROLS) and is_shown(widget)
                    and not _inside_a_control(widget)):
                yield notebook.get_menu_label_text(page), widget


def _describe(widget):
    words = widget.get_label() if isinstance(widget, Gtk.Button) else ""
    return f"{type(widget).__name__} {words or widget.get_tooltip_text() or ''}"[:80]


@pytest.mark.parametrize("settings", [{}, {"chunked_dictation": True}])
def test_every_setting_preferences_shows_can_be_searched(prefs_window, settings):
    """Each control a person can see, folds opened, is found by searching
    the name the window shows for it. A new one with no words beside it (or
    in a container the search doesn't read) fails here, not in use."""
    window = prefs_window(**settings)
    index = prefs_search.index(window.notebook)
    missing = []
    for tab, control in _shown_controls(window):
        setting = next((s for s in index if s.control == control), None)
        if setting is None:
            missing.append(f"{tab}: {_describe(control)} (no name the search can read)")
        elif not (prefs_search.can_show(setting, window.notebook)
                  and setting in prefs_search.search(index, setting.name)):
            missing.append(f"{tab}: {setting.name} (not found by its name)")
    assert not missing, "Preferences shows settings its search can't find:\n" + "\n".join(
        missing)


def test_a_search_opens_the_tab_and_fold_and_puts_the_keyboard_on_the_setting(prefs_window):
    window = prefs_window()
    found = _search(window, "smart quotes")
    assert found[0].name == "Use smart quotes (“ ”)"
    assert found[0].where == ("Text", "Fine-tuning", "Formatting")

    window.search.buttons[0].clicked()

    control = found[0].control
    assert _tab(window) == "Text"
    assert all(fold.is_open() for fold in found[0].folds)
    assert _has_keyboard(window, control)
    assert control.get_style_context().has_class("prefs-found")
    assert window.search.box.get_text() == ""
    assert window.search.stack.get_visible_child_name() == "tabs"


@pytest.mark.parametrize("name, tickbox", [
    ("When to send", lambda w: w.get_label().startswith("Send each dictation")),
])
def test_a_greyed_out_setting_puts_the_keyboard_on_the_tickbox_that_turns_it_on(
        prefs_window, name, tickbox):
    """A greyed-out control can't take the keyboard: it stayed wherever it
    was, and Space then pressed something else."""
    window = prefs_window()
    [setting] = [s for s in prefs_search.index(window.notebook) if s.name == name]
    assert not setting.control.is_sensitive()
    window.search.go_to(setting)
    focus = window.window.get_focus()
    assert isinstance(focus, Gtk.CheckButton) and tickbox(focus)


def test_a_rows_explanation_finds_the_settings_in_it(prefs_window):
    """Hands-free's tooltip is on its row: "talking" found neither its
    tickbox nor its seconds."""
    names = [s.name for s in _search(prefs_window(), "stop talking")]
    assert "Seconds of silence before hands-free stops" in names
    assert any(n.startswith("Double-tap") for n in names)


def test_words_in_any_order_case_and_accents_dont_count(prefs_window):
    window = prefs_window()
    expected = _search(window, "smart quotes")[0]
    assert _search(window, "QUOTES Smart")[0] == expected
    assert _search(window, "quötes smärt")[0] == expected


def test_enter_in_the_box_goes_to_the_first_match(prefs_window):
    window = prefs_window()
    window.search.box.set_text("hold hotkey")
    window.search.box.emit("activate")      # before search-changed: Enter can be quicker
    assert _tab(window) == "Dictation"
    assert _has_keyboard(window, window.dictation_tab.hotkey_combo)
    assert window.dictation_tab.hotkey_label.get_style_context().has_class("prefs-found")


def test_a_fold_is_found_by_its_name_and_opened(prefs_window):
    window = prefs_window()
    found = _search(window, "more shortcuts")
    assert found[0].name == "More shortcuts" and found[0].where == ("Dictation",)
    window.search.go_to(found[0])
    assert window.dictation_tab.shortcuts_fold.is_open()


def test_a_dropdowns_entries_find_it(prefs_window):
    window = prefs_window()
    assert "Numbers" in [s.name for s in _search(window, "digits")]


@pytest.mark.parametrize("query, name", [
    ("quotes", "Use smart quotes (“ ”)"),
    ("clipboard", "Text Injection"),
    ("login", "Launch TuxTalk at login"),
])
def test_the_words_help_suggests_find_their_setting(prefs_window, query, name):
    """Help's Start Here tells people to try these."""
    assert name in [s.name for s in _search(prefs_window(), query)]


def test_the_window_opens_on_the_tabs_and_typing_searches(prefs_window):
    """The box shows its hint only without the keyboard in it; a letter
    typed still goes there."""
    window = prefs_window()
    assert window.window.get_focus() == window.notebook
    _key(window, Gdk.KEY_m)
    assert window.window.get_focus() == window.search.box


def test_a_letter_typed_in_a_list_stays_in_the_list(prefs_window):
    """The Words tab's lists search themselves as you type."""
    window = prefs_window()
    window.select_tab("words")
    window.words_tab.words_tree.grab_focus()
    _key(window, Gdk.KEY_t)
    assert window.window.get_focus() == window.words_tab.words_tree


@pytest.mark.parametrize("query, name", [
    ("filler", "Remove “um”, “uh” and repeated words"),
    ("bilingual", "I speak"),
    ("music", "Other sound while you dictate"),
])
def test_everyday_words_find_their_setting(prefs_window, query, name):
    assert name in [s.name for s in _search(prefs_window(), query)]


def test_a_setting_with_every_word_leaves_out_ones_with_only_some(prefs_window):
    """"two languages" isn't answered by Double-tap's "two quick taps"."""
    assert [s.name for s in _search(prefs_window(), "two languages")] == ["I speak"]


def test_each_button_found_says_what_it_works_on(prefs_window):
    """A bare "Remove" or "Change…" in the results couldn't be told apart."""
    names = [s.name for s in _search(prefs_window(), "remove")]
    assert "Remove Word" in names and "Remove Snippet" in names and "Remove" not in names
    assert "Change Folder…" in [s.name for s in _search(prefs_window(), "backup")]


def test_the_results_pass_the_search_on_to_help(prefs_window, monkeypatch):
    from tuxtalk.prefs import search_box as prefs_search_box
    asked = []
    monkeypatch.setattr(prefs_search_box, "show_help_dialog", lambda **kw: asked.append(kw))
    window = prefs_window()
    _search(window, "zebra xylophone")
    window.search.buttons[-1].clicked()
    assert asked == [{"query": "zebra xylophone"}]


def test_nothing_found_says_so(prefs_window):
    window = prefs_window()
    assert _search(window, "zebra xylophone") == []
    shown = [w.get_text() for w in widgets(window.search.stack.get_visible_child())
             if isinstance(w, Gtk.Label)]
    assert count_line([], "zebra xylophone") in shown
    window.search.box.emit("activate")
    assert _tab(window) == "Dictation"


def test_the_wake_word_isnt_in_preferences_until_it_is_offered(prefs_window):
    window = prefs_window(wake_words=True)
    assert not [s.name for s in _search(window, "wake") if "wake" in s.name.lower()]
    assert not any(is_shown(w) for w in widgets(window)
                   if isinstance(w, Gtk.Label) and "wake" in (w.get_text() or "").lower())


def test_a_row_hidden_until_it_applies_isnt_offered(prefs_window):
    """Download & Install shows only once an update is found: going there
    before then would light nothing."""
    window = prefs_window()
    assert "Download & Install" not in [s.name for s in _search(window, "download install")]


def test_a_tab_asked_for_from_the_tray_replaces_the_results_on_show(prefs_window, monkeypatch):
    """Check for Updates with results showing switched the hidden tabs and
    left the old results in front."""
    monkeypatch.setattr("tuxtalk.ui.raise_window.raise_window", lambda window: None)
    window = prefs_window()
    _search(window, "beeps")
    window.bring_to_front("system")
    assert window.search.stack.get_visible_child_name() == "tabs"
    assert _tab(window) == "System"


def test_escape_clears_the_search_and_brings_the_tabs_back(prefs_window):
    window = prefs_window()
    _search(window, "beeps")
    window.search.box.emit("stop-search")       # Esc in the box
    assert window.search.box.get_text() == ""
    assert window.search.stack.get_visible_child_name() == "tabs"


def test_the_arrows_move_through_the_results_and_escape_comes_back(prefs_window):
    window = prefs_window()
    _search(window, "hotkey")
    window.search.box.grab_focus()
    assert _key(window, Gdk.KEY_Down)
    assert window.window.get_focus() == window.search.buttons[0]
    assert _key(window, Gdk.KEY_Escape)
    assert window.window.get_focus() == window.search.box
    assert window.search.stack.get_visible_child_name() == "tabs"


_BLUE = (0x8a, 0xb4, 0xf8)          # the search's blue
_OUTLINE = (*_BLUE, 255)


def _drawn(button, state):
    """A line of pixels down the middle of *button* as GTK draws its
    background in *state*, top to bottom, each (red, green, blue, alpha)
    with the alpha multiplied in. The state is set here, so where the test
    display's pointer rests doesn't count."""
    context = button.get_style_context()
    width, height = 200, 40         # the drawing's size, not the button's: unshown, it has none
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    context.save()
    context.set_state(state)
    Gtk.render_background(context, cairo.Context(surface), 0, 0, width, height)
    context.restore()
    surface.flush()
    # Cairo keeps a pixel as one native 32-bit number, alpha in the top byte.
    pixels = np.frombuffer(surface.get_data(), np.uint32).reshape(height, surface.get_stride() // 4)
    return [(p >> 16 & 255, p >> 8 & 255, p & 255, p >> 24) for p in pixels[:, width // 2].tolist()]


def _tinted(pixel, alpha):
    """Whether *pixel* is the search's blue at *alpha*, give or take
    rounding."""
    wanted = (*(c * alpha for c in _BLUE), 255 * alpha)
    return all(abs(got - want) <= 1 for got, want in zip(pixel, wanted, strict=True))


def _lit_as_chosen(column):
    """Filled with the search's blue and outlined in it, two pixels deep at
    the top and the bottom."""
    return (_tinted(column[len(column) // 2], 0.18)
            and column[:5].count(_OUTLINE) == 2 and column[-5:].count(_OUTLINE) == 2)


def test_the_result_the_arrows_are_on_is_lit(prefs_window):
    """Arrowing down showed nothing on the result Enter would open: a flat
    button's focus doesn't show in most themes."""
    window = prefs_window()
    search_for(window.search.box, "hotkey")
    window.search.box.grab_focus()
    _key(window, Gdk.KEY_Down)
    while Gtk.events_pending():
        Gtk.main_iteration()
    first = window.search.buttons[0]
    assert window.window.get_focus() == first
    assert _lit_as_chosen(_drawn(first, first.get_state_flags()))


@pytest.mark.parametrize("pointer", [False, True])
def test_the_result_enter_opens_is_lit_and_outlined_with_the_pointer_on_it_or_not(
        prefs_window, pointer):
    """The pointer resting on the result the keyboard is on too doesn't dim it."""
    window = prefs_window()
    search_for(window.search.box, "hotkey")
    state = Gtk.StateFlags.FOCUSED | (Gtk.StateFlags.PRELIGHT if pointer else Gtk.StateFlags.NORMAL)
    assert _lit_as_chosen(_drawn(window.search.buttons[0], state))


def test_a_result_under_the_pointer_is_faintly_tinted_and_the_rest_not_at_all(prefs_window):
    """A pointer resting on the list mustn't make a result look chosen."""
    window = prefs_window()
    search_for(window.search.box, "hotkey")
    under_pointer = _drawn(window.search.buttons[0], Gtk.StateFlags.PRELIGHT)
    assert _OUTLINE not in under_pointer
    card, = set(_drawn(window.search.buttons[1], Gtk.StateFlags.NORMAL))
    red, green, blue, alpha = card
    assert red == green == blue and alpha == 255
    tinted = [part + 0.07 * (lit - part) for part, lit in zip(card, _OUTLINE, strict=True)]
    assert under_pointer[len(under_pointer) // 2] == pytest.approx(tinted, abs=1)


def test_ctrl_f_puts_the_keyboard_in_the_box(prefs_window):
    window = prefs_window()
    window.dictation_tab.hotkey_combo.grab_focus()
    assert Gtk.accel_groups_activate(window.window, Gdk.KEY_f, Gdk.ModifierType.CONTROL_MASK)
    assert window.window.get_focus() == window.search.box


def test_the_box_and_each_result_have_a_name_a_screen_reader_says(prefs_window):
    window = prefs_window()
    assert window.search.box.get_accessible().get_name() == "Search Preferences"
    found = _search(window, "smart quotes")
    assert (window.search.buttons[0].get_accessible().get_name()
            == "Use smart quotes (“ ”), Text, Fine-tuning, Formatting")
    assert (window.search.box.get_accessible().get_description()
            == count_line(found, "smart quotes"))


@pytest.mark.parametrize("act", [
    lambda window, found: click(found.folds[0].button),
    lambda window, found: wheel_down(found.control),
], ids=["a click on a fold's button", "the wheel over the tab"])
def test_a_setting_gone_to_stays_lit_until_a_click_or_the_wheel(prefs_window, act):
    """A glance back still finds it. The tab's wheel goes to the page, never
    to a dropdown under the pointer, nor to the window."""
    window = prefs_window()
    window.window.show_all()
    settle()
    found = _search(window, "smart quotes")[0]
    window.search.buttons[0].clicked()
    time.sleep(0.3)      # the folds slide open, and the scroll to it
    settle()
    assert found.control.get_style_context().has_class("prefs-found")
    act(window, found)
    assert not found.control.get_style_context().has_class("prefs-found")
