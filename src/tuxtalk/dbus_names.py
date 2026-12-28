"""The names TuxTalk's D-Bus service (tray/dbus_service.py) is reached by: one
copy for the tray that exports it and for everything that calls it (the
dictation service, the command line, the KWin focus script, Preferences,
the updater), so that knowing the names loads none of the service's code.

They keep the TalkType name: a GNOME extension from before the rename,
still loaded until the user logs out, calls them."""

DBUS_NAME = "io.github.ronb1964.TalkType"
DBUS_PATH = "/io/github/ronb1964/TalkType"
DBUS_INTERFACE = "io.github.ronb1964.TalkType"
