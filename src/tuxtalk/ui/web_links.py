"""Web pages opened from TuxTalk's windows: links in labels and link
buttons, the release page and the bug form, all in the user's browser,
started the way TuxTalk starts apps (app_launcher.open_uri). GTK's own
opening started a browser that wasn't running yet with TuxTalk's Python
settings and library folders.
"""
import os

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402


def open_web_page(uri) -> bool:
    """Open *uri* in the user's browser if it's a web page. An
    activate-link handler's answer: False for anything else, or when it
    couldn't open (GTK then opens it its own way), and in the Flatpak, whose
    portal opens links with the desktop's environment."""
    if os.environ.get("FLATPAK_ID") or not uri.startswith(("https://", "http://")):
        return False
    from tuxtalk.apps import app_launcher
    return app_launcher.open_uri(uri)


def show_web_page(uri, parent=None) -> None:
    """Open *uri* from a button or a click: with open_web_page, or GTK's own
    way where that doesn't (the Flatpak's portal). Raises GLib.Error when
    neither could."""
    if not open_web_page(uri):
        Gtk.show_uri_on_window(parent, uri, Gdk.CURRENT_TIME)


def follow_links(widget):
    """Open the web links of *widget*, a Gtk.LinkButton or a Gtk.Label with
    links in its markup, with open_web_page."""
    if isinstance(widget, Gtk.LinkButton):
        widget.connect("activate-link", lambda button: open_web_page(button.get_uri()))
    elif isinstance(widget, Gtk.Label):
        widget.connect("activate-link", lambda _label, uri: open_web_page(uri))
