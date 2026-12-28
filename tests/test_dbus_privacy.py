"""What was said goes out over D-Bus to GNOME Shell only: the GNOME
extension's Recent Dictations menu is the one caller. A program that may
call TuxTalk on the session bus but can't read its files (a Flatpak with the
bus open) mustn't get it there, clear it, or say which window has the focus."""
import dbus.exceptions
import pytest

from tuxtalk.service import history
from tuxtalk.tray.dbus_service import TuxTalkDBusService

SHELL, KWIN = ":1.7", ":1.9"


class _Bus:
    def __init__(self, shell, kwin=None):
        self.owners = {"org.gnome.Shell": shell, "org.kde.KWin": kwin}
        self.watchers = {}

    def watch_name_owner(self, name, callback):
        self.watchers[name] = callback

    def give(self, name, owner):
        """*name* changes owner, as the bus tells its watchers."""
        self.owners[name] = owner
        self.watchers[name](owner or "")

    def get_name_owner(self, name):
        if self.owners[name] is None:
            raise dbus.exceptions.DBusException("no owner",
                                                name="org.freedesktop.DBus.Error.NameHasNoOwner")
        return self.owners[name]


def _service(shell=SHELL, kwin=None):
    service = TuxTalkDBusService.__new__(TuxTalkDBusService)     # no real bus
    service.bus = _Bus(shell, kwin)
    service._focus_reporter = None
    service._reporters_watched = set()
    service._unwatchable = set()
    return service


@pytest.fixture
def on_gnome(monkeypatch):
    from tuxtalk.tray import dbus_service
    monkeypatch.setattr(dbus_service.desktop_detect, "get_desktop_environment", lambda: "gnome")


def test_gnome_shell_gets_recent_dictations(monkeypatch, on_gnome):
    monkeypatch.setattr(history, "get_entries", lambda: ["see you at noon"])
    assert _service().GetRecentDictations(sender=SHELL) == ["see you at noon"]
    # Called straight, the sender is ours to give: over the bus dbus-python
    # gives it only when asked to, and without it the menu went empty.
    assert type(_service()).GetRecentDictations._dbus_sender_keyword == "sender"


@pytest.mark.parametrize("shell", [SHELL, None], ids=["another program", "no GNOME Shell"])
def test_any_other_caller_is_refused(monkeypatch, on_gnome, shell):
    monkeypatch.setattr(history, "get_entries", lambda: ["see you at noon"])
    with pytest.raises(dbus.exceptions.DBusException, match="Only GNOME Shell"):
        _service(shell).GetRecentDictations(sender=":1.42")


def test_only_gnome_shell_clears_recent_dictations(monkeypatch, on_gnome):
    cleared = []
    monkeypatch.setattr(history, "clear_in_background", lambda: cleared.append(True))
    with pytest.raises(dbus.exceptions.DBusException, match="Only GNOME Shell"):
        _service().ClearRecentDictations(sender=":1.42")
    assert cleared == []
    _service().ClearRecentDictations(sender=SHELL)
    assert cleared == [True]


def test_off_gnome_whoever_holds_gnome_shells_name_gets_no_dictations(monkeypatch):
    """On KDE no GNOME Shell runs, and any program may take its name."""
    from tuxtalk.tray import dbus_service
    monkeypatch.setattr(dbus_service.desktop_detect, "get_desktop_environment", lambda: "kde")
    monkeypatch.setattr(history, "get_entries", lambda: ["see you at noon"])
    monkeypatch.setattr(history, "clear_in_background", lambda: pytest.fail("cleared"))
    with pytest.raises(dbus.exceptions.DBusException, match="Only GNOME Shell"):
        _service().GetRecentDictations(sender=SHELL)
    with pytest.raises(dbus.exceptions.DBusException, match="Only GNOME Shell"):
        _service().ClearRecentDictations(sender=SHELL)


@pytest.mark.parametrize("desktop, shell, kwin, reporter",
                         [("gnome", SHELL, None, SHELL), ("kde", None, KWIN, KWIN)],
                         ids=["GNOME Shell", "KWin"])
def test_only_the_desktop_says_which_window_has_the_focus(monkeypatch, desktop, shell, kwin,
                                                          reporter):
    """A focus report names the window Enter and pastes go to, and whether
    it's a terminal: another program could name a harmless one."""
    from tuxtalk.tray import dbus_service
    monkeypatch.setattr(dbus_service, "_focus", dbus_service._focus)
    monkeypatch.setattr(dbus_service.desktop_detect, "get_desktop_environment", lambda: desktop)
    service = _service(shell, kwin)
    service.SetFocusedWindow("org.kde.konsole", "7", "", sender=reporter)
    service.SetFocusedWindow("org.kde.kwrite", "8", "", sender=":1.42")
    service.SetFocusedWindowClass("org.kde.kwrite", sender=":1.42")      # 0.18's extension
    service.SetFocusedWindowGeometry("1,2,3,4|DP-1|0,0,10,10", sender=":1.42")
    assert tuple(dbus_service._focus) == ("org.kde.konsole", "7", "")


def test_a_reporter_is_let_go_once_the_desktop_gives_up_its_name(monkeypatch):
    """GNOME Shell restarted: the connection that had reported the focus
    stayed trusted, though another program could hold the name by then,
    and the window it last named stayed the focused one."""
    from tuxtalk.tray import dbus_service
    monkeypatch.setattr(dbus_service, "_focus", dbus_service._focus)
    monkeypatch.setattr(dbus_service.desktop_detect, "get_desktop_environment", lambda: "gnome")
    service = _service()
    service.SetFocusedWindow("org.kde.konsole", "7", "", sender=SHELL)
    service.bus.give("org.gnome.Shell", ":1.50")
    assert tuple(dbus_service._focus) == ("", "", "")
    service.SetFocusedWindow("org.kde.kwrite", "8", "", sender=SHELL)
    assert tuple(dbus_service._focus) == ("", "", "")


def test_a_reporter_whose_name_couldnt_be_watched_is_asked_about_again(monkeypatch):
    """Trusted unwatched, it stayed trusted after the shell gave the name
    up, and a program taking it could name the window Enter goes to."""
    from tuxtalk.tray import dbus_service
    monkeypatch.setattr(dbus_service, "_focus", dbus_service._focus)
    monkeypatch.setattr(dbus_service.desktop_detect, "get_desktop_environment", lambda: "gnome")
    service = _service()

    tried = []

    def refused(name, callback):
        tried.append(name)
        raise dbus.exceptions.DBusException("match rules full")
    monkeypatch.setattr(service.bus, "watch_name_owner", refused)
    service.SetFocusedWindow("org.kde.kwrite", "8", "", sender=SHELL)
    service.SetFocusedWindow("org.kde.konsole", "7", "", sender=SHELL)
    assert tuple(dbus_service._focus) == ("org.kde.konsole", "7", "")
    service.bus.owners["org.gnome.Shell"] = ":1.50"         # gone, unseen
    service.SetFocusedWindow("org.kde.kwrite", "8", "", sender=SHELL)
    assert tuple(dbus_service._focus) == ("org.kde.konsole", "7", "")
    assert tried == ["org.gnome.Shell"]     # once: each try left a receiver behind


def test_on_gnome_a_program_holding_kwins_name_isnt_the_desktop(monkeypatch):
    from tuxtalk.tray import dbus_service
    monkeypatch.setattr(dbus_service, "_focus", dbus_service._focus)
    monkeypatch.setattr(dbus_service.desktop_detect, "get_desktop_environment", lambda: "gnome")
    service = _service(SHELL, kwin=":1.42")
    service.SetFocusedWindow("org.kde.konsole", "7", "", sender=SHELL)
    service.SetFocusedWindow("org.kde.kwrite", "8", "", sender=":1.42")
    assert tuple(dbus_service._focus) == ("org.kde.konsole", "7", "")


def test_where_neither_desktop_reports_no_one_holding_their_names_does(monkeypatch):
    """On Cinnamon, say, both names are free for any program to take."""
    from tuxtalk.tray import dbus_service
    monkeypatch.setattr(dbus_service, "_focus", dbus_service._focus)
    monkeypatch.setattr(dbus_service.desktop_detect, "get_desktop_environment",
                        lambda: "cinnamon")
    before = tuple(dbus_service._focus)
    service = _service(":1.42", kwin=":1.43")
    service.SetFocusedWindow("org.kde.konsole", "7", "", sender=":1.42")
    service.SetFocusedWindow("org.kde.konsole", "7", "", sender=":1.43")
    assert tuple(dbus_service._focus) == before
