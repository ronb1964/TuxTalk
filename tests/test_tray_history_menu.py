"""Recent Dictations in the tray menu, after the history changes. KDE draws
the menu from AppIndicator's D-Bus copy of it, and on each change reloads
only the menu's top level: a submenu changed in place stays as it was there,
so its clicks, Clear History's too, go to items that are gone (issue #72)."""

import pytest

from tuxtalk import config, history, tray, tray_menu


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


def test_clear_history_leaves_a_new_item_saying_none(tray_with_history):
    menu, entries = tray_with_history
    old_item = menu.history_item
    entries.clear()
    menu.refresh_history()
    assert menu.history_item is not old_item
    assert _labels(menu.history_item.get_submenu()) == ["No dictations yet"]
