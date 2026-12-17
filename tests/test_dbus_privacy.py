"""What was said goes out over D-Bus to GNOME Shell only: the GNOME
extension's Recent Dictations menu is the one caller. A program that may
call TuxTalk on the session bus but can't read its files (a Flatpak with the
bus open) mustn't get it there, clear it, or say which window has the focus."""
import dbus.exceptions
import pytest

from tuxtalk import history
from tuxtalk.dbus_service import TuxTalkDBusService

SHELL, KWIN = ":1.7", ":1.9"


class _Bus:
    def __init__(self, shell, kwin=None):
        self.owners = {"org.gnome.Shell": shell, "org.kde.KWin": kwin}

    def get_name_owner(self, name):
        if self.owners[name] is None:
            raise dbus.exceptions.DBusException("no owner",
                                                name="org.freedesktop.DBus.Error.NameHasNoOwner")
        return self.owners[name]


def _service(shell=SHELL, kwin=None):
    service = TuxTalkDBusService.__new__(TuxTalkDBusService)     # no real bus
    service.bus = _Bus(shell, kwin)
    service._focus_reporter = None
    return service


def test_gnome_shell_gets_recent_dictations(monkeypatch):
    monkeypatch.setattr(history, "get_entries", lambda: ["see you at noon"])
    assert _service().GetRecentDictations(sender=SHELL) == ["see you at noon"]
    # Called straight, the sender is ours to give: over the bus dbus-python
    # gives it only when asked to, and without it the menu went empty.
    assert type(_service()).GetRecentDictations._dbus_sender_keyword == "sender"


@pytest.mark.parametrize("shell", [SHELL, None], ids=["another program", "no GNOME Shell"])
def test_any_other_caller_is_refused(monkeypatch, shell):
    monkeypatch.setattr(history, "get_entries", lambda: ["see you at noon"])
    with pytest.raises(dbus.exceptions.DBusException, match="Only GNOME Shell"):
        _service(shell).GetRecentDictations(sender=":1.42")


def test_only_gnome_shell_clears_recent_dictations(monkeypatch):
    cleared = []
    monkeypatch.setattr(history, "clear_in_background", lambda: cleared.append(True))
    with pytest.raises(dbus.exceptions.DBusException, match="Only GNOME Shell"):
        _service().ClearRecentDictations(sender=":1.42")
    assert cleared == []
    _service().ClearRecentDictations(sender=SHELL)
    assert cleared == [True]


@pytest.mark.parametrize("shell, kwin, reporter", [(SHELL, None, SHELL), (None, KWIN, KWIN)],
                         ids=["GNOME Shell", "KWin"])
def test_only_the_desktop_says_which_window_has_the_focus(monkeypatch, shell, kwin, reporter):
    """A focus report names the window Enter and pastes go to, and whether
    it's a terminal: another program could name a harmless one."""
    from tuxtalk import dbus_service
    monkeypatch.setattr(dbus_service, "_focus", dbus_service._focus)
    service = _service(shell, kwin)
    service.SetFocusedWindow("org.kde.konsole", "7", "", sender=reporter)
    service.SetFocusedWindow("org.kde.kwrite", "8", "", sender=":1.42")
    service.SetFocusedWindowClass("org.kde.kwrite", sender=":1.42")      # 0.18's extension
    service.SetFocusedWindowGeometry("1,2,3,4|DP-1|0,0,10,10", sender=":1.42")
    assert tuple(dbus_service._focus) == ("org.kde.konsole", "7", "")
