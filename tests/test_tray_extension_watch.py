"""On GNOME there is one TuxTalk menu: the extension's, or the tray icon's
when the extension isn't running. The tray looked once, at its start, so a
tray started at login before GNOME Shell had loaded the extension kept its
icon beside the extension's (#66), and turning the extension off in the
Extensions app left no menu at all."""
import types

from gi.repository import GLib

from tuxtalk import gnome_extensions
from tuxtalk.tray import AppIndicator3, DictationTray

UUID = "talktype@ronb1964.github.io"


def _signal(uuid, **info):
    """ExtensionStateChanged's parameters for *uuid* with *info*."""
    return GLib.Variant("(sa{sv})", (uuid, {k: GLib.Variant("d" if k == "state" else "b", v)
                                           for k, v in info.items()}))


def _heard(uuid, **info):
    seen = []
    gnome_extensions.state_handler(UUID, seen.append)(None, "", "", "", "", _signal(uuid, **info),
                                                      None)
    return seen


def test_the_extension_turning_on_or_off_is_heard():
    assert _heard(UUID, state=1.0) == [True]                 # ACTIVE
    assert _heard(UUID, state=2.0) == [False]                # INACTIVE
    assert _heard(UUID, enabled=True, state=8.0) == [True]   # newer shells say it outright


def test_another_extension_changing_is_ignored():
    assert _heard("appindicatorsupport@rgcjonas.gmail.com", state=1.0) == []


def _tray(showing):
    statuses = []
    return types.SimpleNamespace(_should_show_tray=showing,
                                 indicator=types.SimpleNamespace(set_status=statuses.append)), \
        statuses


def test_the_tray_icon_hides_once_the_extension_runs():
    tray, statuses = _tray(showing=True)
    DictationTray._on_extension_state(tray, True)
    assert statuses == [AppIndicator3.IndicatorStatus.PASSIVE] and not tray._should_show_tray


def test_the_tray_icon_comes_back_when_the_extension_is_turned_off():
    tray, statuses = _tray(showing=False)
    DictationTray._on_extension_state(tray, False)
    assert statuses == [AppIndicator3.IndicatorStatus.ACTIVE] and tray._should_show_tray


def test_a_state_it_already_shows_changes_nothing():
    tray, statuses = _tray(showing=False)
    DictationTray._on_extension_state(tray, True)
    assert statuses == []
