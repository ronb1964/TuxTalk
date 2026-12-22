"""Recent Dictations in the tray menu, after the history changes. KDE draws
the menu from AppIndicator's D-Bus copy of it, and on each change reloads
only the menu's top level: a submenu changed in place stays as it was there,
so its clicks, Clear History's too, go to items that are gone (issue #72)."""

import pytest

from tuxtalk import config
from tuxtalk.service import history
from tuxtalk.tray import tray, menu as tray_menu


@pytest.fixture
def tray_with_history(monkeypatch):
    """The tray's real menu, over a dictation history the test sets."""
    entries = ["First dictation."]
    monkeypatch.setattr(config, "load_config", config.Settings)
    monkeypatch.setattr(history, "get_entries", lambda: list(entries))
    t = tray.DictationTray.__new__(tray.DictationTray)
    t.menu = tray_menu.TrayMenu(t)
    yield t.menu, entries
    t.menu.widget.destroy()


def _labels(menu):
    return [item.get_label() for item in menu.get_children()]


def test_a_new_dictation_brings_a_new_recent_dictations_item(tray_with_history):
    menu, entries = tray_with_history
    before = menu.widget.get_children()
    old_item = menu.history_item
    entries.insert(0, "Second dictation.")
    menu.refresh_history()

    after = menu.widget.get_children()
    assert menu.history_item is not old_item            # a new item, which KDE loads afresh
    assert old_item not in after
    assert after.index(menu.history_item) == before.index(old_item)
    assert len(after) == len(before)
    assert menu.history_item.get_visible()
    labels = _labels(menu.history_item.get_submenu())
    assert "Second dictation." in labels and "Clear History" in labels


def _drain():
    """Run what's queued for GTK's idle time, as the main loop would."""
    from gi.repository import GLib
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)


def test_clicking_clear_history_leaves_a_new_item_saying_none(tray_with_history, monkeypatch):
    """Clear History stays: a recording the engine failed on, kept to try
    again, has no words in the list and is deleted from here too."""
    menu, entries = tray_with_history

    def clear_now(then):
        entries.clear()
        then()
    monkeypatch.setattr(history, "clear_in_background", clear_now)
    old_item = menu.history_item
    clear = [i for i in old_item.get_submenu().get_children() if i.get_label() == "Clear History"]
    clear[0].activate()
    _drain()
    assert menu.history_item is not old_item
    assert _labels(menu.history_item.get_submenu()) == ["No dictations yet", "", "Clear History"]


def test_one_save_of_the_list_makes_one_new_item(tray_with_history, monkeypatch):
    """A save reaches the file monitor as several events (deleted, created,
    done): an open menu would flicker if each made a new item."""
    menu, entries = tray_with_history
    made = []
    build = menu._history_submenu
    monkeypatch.setattr(menu, "_history_submenu", lambda: made.append(1) or build())
    entries.insert(0, "Second dictation.")
    for _ in range(3):
        menu.refresh_history_soon()
    _drain()
    assert len(made) == 1
    assert "Second dictation." in _labels(menu.history_item.get_submenu())
