"""The Voice Commands window lists what the code really recognises.

That includes self-corrections ("no wait", "scratch that"), the words
"literal" really works with, and the fact that the commands are English words
whatever language you dictate in, unless Voice commands in is set to another
of its languages, whose words are understood beside the English ones.
"""
import re

import pytest

from tuxtalk.ai import cleanup as ai_cleanup
from tuxtalk.text import normalize, undo
from tuxtalk.help import voice_commands_dialog


@pytest.fixture
def text():
    """Every tab of the Voice Commands window, as one lower-case text."""
    from gtk_text import tree_text
    dialog = voice_commands_dialog.show_voice_commands_dialog()
    try:
        return "\n".join(tree_text(dialog)).lower()
    finally:
        dialog.destroy()


def test_self_corrections_are_listed(text):
    for phrase in ("no wait", "i mean", "make that", "scratch that", "or rather"):
        assert phrase in text, phrase
        assert ai_cleanup._RE_CORRECTION.search(f"at 3, {phrase}, 4"), phrase
    assert "fix self-corrections with ai" in text     # it only works with that on


def test_every_clear_everything_phrase_is_listed(text):
    for phrase in undo.EVERYTHING_PATTERNS:
        assert phrase in text, phrase


def test_alternate_wordings_are_listed_and_work(text):
    for phrase in ("exclamation mark", "paragraph break", "newline"):
        assert phrase in text, phrase
        assert phrase in normalize.LITERAL_REPLACEMENTS
    assert undo.detect_undo_command("remove last word") == ("word", 1)
    assert "remove last" in text


def test_literal_names_words_it_really_covers(text):
    """Not "any punctuation or formatting word": the words it names as
    examples must all work with "literal"."""
    assert "any punctuation" not in text
    assert "the word" in text
    for word in ("period", "comma", "quote", "dash", "new line"):
        assert word in normalize.LITERAL_REPLACEMENTS, word


def test_help_lists_exactly_the_literal_words(help_pages):
    """Help must not say "Works with any punctuation or formatting command",
    or that "literal new line" types "newline" (it types "new line")."""
    commands = next(text for title, text in help_pages.items() if "Commands" in title)
    commands = re.sub(r"<[^>]+>", "", commands)
    listed = re.search(r"It works with: ([^.]*)\.", commands).group(1).split(", ")
    assert sorted(listed) == sorted(normalize.LITERAL_REPLACEMENTS)
    assert 'literal new line\n"new line" (not a line break)' in commands
    assert normalize.normalize_text("literal new line").lower().startswith("new line")


def test_says_commands_are_english_words(text):
    assert "english words" in text


def test_a_settings_error_is_logged_not_shown_as_no_key(monkeypatch, caplog):
    """The window fell back to "set a hotkey" without a word in the log, so a
    real failure looked like a key nobody had set."""
    import logging
    from tuxtalk.help import voice_commands_dialog as vcd

    def broken():
        raise OSError("settings unreadable")
    monkeypatch.setattr("tuxtalk.config.load_config", broken)
    caplog.set_level(logging.INFO)
    assert vcd._hint_markup().startswith("Tip: Set a key for it")
    assert any("settings unreadable" in r.getMessage() for r in caplog.records)


def test_the_tip_names_the_key_that_opens_the_window(monkeypatch):
    import types
    from tuxtalk.help import voice_commands_dialog as vcd
    monkeypatch.setattr("tuxtalk.config.load_config",
                        lambda: types.SimpleNamespace(voice_commands_hotkey="F12"))
    assert vcd._hint_markup() == "Tip: Press <b>F12</b> anytime to open this reference"


def _open_window(monkeypatch):
    """The window, built but never on the desktop."""
    from gi.repository import Gtk
    from tuxtalk.help import voice_commands_dialog as vcd
    monkeypatch.setattr(Gtk.Window, "show_all", lambda self: None)
    monkeypatch.setattr(Gtk.Window, "present", lambda self: None)
    return vcd.show_voice_commands_dialog()


def _key(widget, keyval):
    from gi.repository import Gdk
    event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
    event.keyval = keyval
    return widget.emit("key-press-event", event)


def test_tab_goes_into_each_tab_and_the_keys_scroll_it():
    """From the tabs, Tab goes into the page shown, and Page Down and the
    arrows scroll it, as in Help. Before, only Close could be focused and a keyboard user
    saw the first third."""
    from gi.repository import Gdk, Gtk
    from gtk_keys import press, settle
    from gtk_text import widgets
    dialog = voice_commands_dialog.show_voice_commands_dialog()
    settle()
    try:
        tabs = next(w for w in widgets(dialog) if isinstance(w, Gtk.Notebook))
        for number in range(tabs.get_n_pages()):
            tabs.set_current_page(number)
            tabs.grab_focus()
            press(dialog, Gdk.KEY_Tab)
            page = tabs.get_nth_page(number)
            assert dialog.get_focus() in list(widgets(page)), number
        tabs.set_current_page(0)
        tabs.grab_focus()
        press(dialog, Gdk.KEY_Tab)
        scroll = tabs.get_nth_page(0).get_vadjustment()
        start, card = scroll.get_value(), dialog.get_focus()
        press(dialog, Gdk.KEY_Page_Down)
        paged = scroll.get_value()
        assert paged > start + scroll.get_page_size() / 2
        press(dialog, Gdk.KEY_Down)
        assert scroll.get_value() > paged and dialog.get_focus() is card
    finally:
        dialog.destroy()


def test_the_window_opens_with_the_keyboard_on_the_tabs(monkeypatch):
    """As Help does: Left and Right change group straight away."""
    from gi.repository import Gtk
    dialog = _open_window(monkeypatch)
    try:
        assert isinstance(dialog.get_focus(), Gtk.Notebook)
    finally:
        dialog.destroy()


def test_the_tabs_are_the_groups_of_commands(monkeypatch):
    from gi.repository import Gtk
    from gtk_text import widgets
    from tuxtalk.commands import reference as commands_reference
    dialog = _open_window(monkeypatch)
    try:
        tabs = next(w for w in widgets(dialog) if isinstance(w, Gtk.Notebook))
        titles = [tabs.get_tab_label_text(tabs.get_nth_page(n)) for n in range(tabs.get_n_pages())]
        assert titles == list(commands_reference.GROUPS)
    finally:
        dialog.destroy()


def test_escape_and_close_shut_the_window(monkeypatch):
    from gi.repository import Gdk, Gtk
    dialog = _open_window(monkeypatch)
    destroyed = []
    dialog.connect("destroy", lambda _d: destroyed.append(True))
    _key(dialog, Gdk.KEY_Escape)
    assert destroyed == [True]
    dialog = _open_window(monkeypatch)
    destroyed.clear()
    dialog.connect("destroy", lambda _d: destroyed.append(True))
    dialog.get_widget_for_response(Gtk.ResponseType.CLOSE).clicked()
    assert destroyed == [True]


def test_opened_again_it_shows_the_commands_in_the_language_set_now(monkeypatch):
    """Voice commands in changed while the window was open: asking for it
    again shows the German words, on the tab that was shown."""
    from gi.repository import Gtk
    from gtk_text import tree_text, widgets
    from tuxtalk import config
    monkeypatch.setattr(config, "load_config", config.Settings)
    dialog = _open_window(monkeypatch)
    try:
        tabs = next(w for w in widgets(dialog) if isinstance(w, Gtk.Notebook))
        tabs.set_current_page(2)
        assert "Beistrich" not in " ".join(tree_text(dialog))
        monkeypatch.setattr(config, "load_config",
                            lambda: config.Settings(command_language="de"))
        monkeypatch.setattr("tuxtalk.ui.raise_window.raise_window", lambda window: None)
        assert voice_commands_dialog.show_voice_commands_dialog() is None
        assert "Beistrich" in " ".join(tree_text(dialog))
        assert voice_commands_dialog.INTRO_GERMAN in " ".join(tree_text(dialog))
        tabs = next(w for w in widgets(dialog) if isinstance(w, Gtk.Notebook))
        assert tabs.get_current_page() == 2
    finally:
        dialog.destroy()


def test_an_open_window_follows_the_command_language_when_it_is_saved(monkeypatch):
    """Changed in Preferences while the window was open, the commands stayed
    in English until it was opened again."""
    import os
    import time
    from gi.repository import GLib
    from gtk_text import tree_text
    from tuxtalk import config
    os.makedirs(os.path.dirname(config.CONFIG_PATH), exist_ok=True)
    monkeypatch.setattr(config, "load_config", config.Settings)
    dialog = _open_window(monkeypatch)
    try:
        monkeypatch.setattr(config, "load_config",
                            lambda: config.Settings(command_language="de"))
        with open(config.CONFIG_PATH, "a") as settings:     # Preferences saving
            settings.write("\n")
        deadline = time.monotonic() + 15    # GLib looks every 4 s where it can't watch
        while "Beistrich" not in " ".join(tree_text(dialog)) and time.monotonic() < deadline:
            GLib.MainContext.default().iteration(False)
            time.sleep(0.01)
        assert voice_commands_dialog.INTRO_GERMAN in " ".join(tree_text(dialog))
    finally:
        dialog.destroy()


def _following(monkeypatch):
    """The refresh the window asks for each time the settings are saved."""
    from tuxtalk.help import commands_cards
    refreshes = []
    monkeypatch.setattr(commands_cards, "follow_settings",
                        lambda window, refresh: refreshes.append(refresh))
    return refreshes


def test_a_refresh_queued_as_the_window_closed_leaves_the_next_one_whole(monkeypatch):
    """Settings saved just before the window closed: the late refresh built
    tabs for the closed window, and the next one opened empty."""
    from gi.repository import Gtk
    from gtk_text import widgets
    refreshes = _following(monkeypatch)
    dialog = _open_window(monkeypatch)
    dialog.destroy()
    refreshes[0]()
    dialog = _open_window(monkeypatch)
    try:
        assert any(isinstance(w, Gtk.Notebook) for w in widgets(dialog))
    finally:
        dialog.destroy()


def test_the_keyboard_stays_on_the_tabs_when_the_language_changes(monkeypatch):
    """The tabs built again in German took the keyboard focus with the old
    ones: Left and Right did nothing until a click."""
    from gi.repository import Gtk
    from tuxtalk import config
    refreshes = _following(monkeypatch)
    monkeypatch.setattr(config, "load_config", config.Settings)
    dialog = _open_window(monkeypatch)
    try:
        old = dialog.get_focus()
        monkeypatch.setattr(config, "load_config",
                            lambda: config.Settings(command_language="de"))
        refreshes[0]()
        focus = dialog.get_focus()
        assert isinstance(focus, Gtk.Notebook) and focus is not old
    finally:
        dialog.destroy()


def test_an_open_window_shows_the_ai_model_picked_since(monkeypatch):
    """Its "Changing your mind" note gives the AI's download size: with the
    window open, picking the other model left the old size in it."""
    from gi.repository import Gtk
    from gtk_text import widgets
    from tuxtalk.ai import download as ai_download
    from tuxtalk.help import voice_commands_dialog as vcd
    monkeypatch.setattr("tuxtalk.ui.raise_window.raise_window", lambda window: None)
    monkeypatch.setattr(ai_download, "chosen", lambda setting=None: "large")
    dialog = _open_window(monkeypatch)
    try:
        def text():
            return " ".join(w.get_text() for w in widgets(dialog) if isinstance(w, Gtk.Label))
        assert ai_download.MODELS["large"].download_size_text in text()
        monkeypatch.setattr(ai_download, "chosen", lambda setting=None: "small")
        assert vcd.show_voice_commands_dialog() is None        # brought forward
        assert ai_download.MODELS["small"].download_size_text in text()
        assert isinstance(dialog.get_focus(), Gtk.Notebook)    # the new tabs have the keys
    finally:
        dialog.destroy()


def test_an_open_window_shows_the_key_set_for_it_since(monkeypatch):
    """With the window open, setting its key in Preferences left the old tip."""
    from gtk_text import tree_text
    from tuxtalk import config
    refreshes = _following(monkeypatch)
    monkeypatch.setattr(config, "load_config", config.Settings)
    dialog = _open_window(monkeypatch)
    try:
        monkeypatch.setattr(config, "load_config",
                            lambda: config.Settings(voice_commands_hotkey="F7"))
        refreshes[0]()
        assert any("F7" in text for text in tree_text(dialog))
    finally:
        dialog.destroy()


def test_the_flatpak_names_no_shortcut_it_cant_register(monkeypatch):
    """The portal binds the two dictation keys alone: the tip named a saved
    Ctrl+Alt+V that did nothing, or a fold Preferences doesn't show there,
    and Recent Dictations a Ctrl+Alt+P."""
    import types
    from tuxtalk.help import voice_commands_dialog as vcd
    from tuxtalk.desktop.detect import more_shortcut
    saved = types.SimpleNamespace(voice_commands_hotkey="Ctrl+Alt+V",
                                  paste_last_hotkey="Ctrl+Alt+P")
    monkeypatch.setattr("tuxtalk.config.load_config", lambda: saved)
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")
    assert vcd._hint_markup() == ""
    assert more_shortcut(saved, "paste_last_hotkey") == ""
    monkeypatch.delenv("FLATPAK_ID")
    assert more_shortcut(saved, "paste_last_hotkey") == "Ctrl+Alt+P"
