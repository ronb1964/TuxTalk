"""What was said goes out over D-Bus to GNOME Shell only: the GNOME
extension's Recent Dictations menu is the one caller. A program that may
call TuxTalk on the session bus but can't read its files (a Flatpak with the
bus open) mustn't get it there."""
import dbus.exceptions
import pytest

from tuxtalk import history
from tuxtalk.dbus_service import TuxTalkDBusService

SHELL = ":1.7"


class _Bus:
    def __init__(self, shell):
        self.shell = shell

    def get_name_owner(self, name):
        assert name == "org.gnome.Shell"
        if self.shell is None:
            raise dbus.exceptions.DBusException("no owner",
                                                name="org.freedesktop.DBus.Error.NameHasNoOwner")
        return self.shell


def _service(shell=SHELL):
    service = TuxTalkDBusService.__new__(TuxTalkDBusService)     # no real bus
    service.bus = _Bus(shell)
    return service


def test_gnome_shell_gets_recent_dictations(monkeypatch):
    monkeypatch.setattr(history, "get_entries", lambda: ["see you at noon"])
    assert _service().GetRecentDictations(sender=SHELL) == ["see you at noon"]


@pytest.mark.parametrize("shell", [SHELL, None], ids=["another program", "no GNOME Shell"])
def test_any_other_caller_is_refused(monkeypatch, shell):
    monkeypatch.setattr(history, "get_entries", lambda: ["see you at noon"])
    with pytest.raises(dbus.exceptions.DBusException, match="Only GNOME Shell"):
        _service(shell).GetRecentDictations(sender=":1.42")
