"""Closing Preferences with the X asks before throwing away unapplied changes.

0.15.0 testing: settings changed without Apply were lost without a word when
the window was closed. Now it asks: Apply, Discard or Keep Editing.
"""
from types import SimpleNamespace

import pytest

from tuxtalk.prefs import prefs


def _window(unapplied, answer):
    calls = []
    w = SimpleNamespace(
        _busy=False,
        has_unapplied_changes=lambda: unapplied,
        ask_apply_before_closing=lambda: calls.append("asked") or answer,
        on_ok=lambda button: calls.append("ok"),
        _release=lambda: calls.extend(["stop", "release"]),
    )
    return w, calls


@pytest.fixture(autouse=True)
def _no_main_quit(monkeypatch):
    monkeypatch.setattr(prefs.Gtk, "main_quit", lambda: None)


def test_nothing_changed_closes_without_asking():
    w, calls = _window(unapplied=False, answer=None)
    assert prefs.PreferencesWindow.on_window_close(w, None, None) is False
    assert "asked" not in calls and "release" in calls


def test_apply_saves_through_ok_and_lets_ok_close():
    w, calls = _window(unapplied=True, answer="apply")
    assert prefs.PreferencesWindow.on_window_close(w, None, None) is True
    assert calls == ["asked", "ok"]


def test_discard_closes_as_before():
    w, calls = _window(unapplied=True, answer="discard")
    assert prefs.PreferencesWindow.on_window_close(w, None, None) is False
    assert calls == ["asked", "stop", "release"]


def test_keep_editing_leaves_the_window_open():
    w, calls = _window(unapplied=True, answer="keep")
    assert prefs.PreferencesWindow.on_window_close(w, None, None) is True
    assert calls == ["asked"]


@pytest.mark.parametrize("unapplied, answer, gone", [
    (False, None, True), (True, "discard", True), (True, "keep", False), (True, "apply", False)])
def test_an_uninstalls_close_request_takes_the_window_away(unapplied, answer, gone):
    """GTK destroys a window after delete-event only for a real click: one
    closed on request stayed on screen, frozen, and the uninstall stopped
    with "Preferences is still open". Kept, it stays (Apply closes on its
    own once it has saved)."""
    w, calls = _window(unapplied=unapplied, answer=answer)
    w.on_window_close = lambda widget, event: prefs.PreferencesWindow.on_window_close(
        w, widget, event)
    w.window = SimpleNamespace(destroy=lambda: calls.append("destroyed"))
    prefs.PreferencesWindow.close_on_request(w)
    assert ("destroyed" in calls) is gone


def _changes(config_at_open, config, commands_same=True, owed=()):
    w = SimpleNamespace(
        _config_at_open=config_at_open, config=config, _restart_owed=set(owed),
        words_tab=SimpleNamespace(changed=lambda: not commands_same),
    )
    w._changed_since_open = lambda: prefs.PreferencesWindow._changed_since_open(w)
    return prefs.PreferencesWindow.has_unapplied_changes(w)


def test_unapplied_changes_are_settings_commands_and_a_language_pick():
    opened = {"auto_period": True, "language": "en", "language_mode": "auto"}
    assert not _changes(opened, dict(opened))
    assert _changes(opened, dict(opened, auto_period=False))
    assert _changes(opened, dict(opened), commands_same=False)
    # The Language dropdown writes its pick into the settings straight away.
    assert _changes(opened, dict(opened, language_mode="manual", language="de"))


def test_a_saved_change_whose_restart_failed_isnt_called_lost():
    """Apply saved it; only the restart failed. Closing doesn't lose it."""
    assert _changes({"model": "medium"}, {"model": "medium"}, owed={"model"}) is False
