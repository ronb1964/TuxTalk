"""Message boxes, and Escape closing a window.

show_message() is the one way to ask or tell the user something in a box;
message_dialog() builds the box in the desktop's own window frame, for the
few that need more than show_message gives. close_on_escape() makes Escape
close a window as it does a dialog. (A search box's keys are search_pane's.)
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk

from tuxtalk.ui.web_links import follow_links


def message_dialog(closable=True, **kwargs):
    """A Gtk.MessageDialog in the desktop's own window frame. Takes the same
    keyword arguments; use it instead of Gtk.MessageDialog everywhere.

    closable=False drops the title bar's close button, for a box that closes
    itself when its work is done ("Checking for Updates...").

    Gtk.MessageDialog installs an empty titlebar of its own, which makes GTK
    draw the frame instead of the desktop. On KDE that frame has square
    corners while every other TuxTalk window gets KDE's rounded one. Without
    the titlebar KDE (and X11 window managers) frame it like any window, and
    GNOME gives it a normal title bar with rounded corners.
    """
    dialog = Gtk.MessageDialog(**kwargs)
    dialog.set_titlebar(None)
    if not dialog.get_title():
        dialog.set_title("TuxTalk")
    # Asked for, not guessed from buttons=NONE: most questions pass NONE and
    # add their own buttons afterwards, and those keep their X.
    if not closable:
        dialog.set_deletable(False)
    return dialog


def close_on_escape(window):
    """Escape closes *window* at once, as it does a dialog."""
    def on_key(_window, event):
        if event.keyval != Gdk.KEY_Escape:
            return False
        window.destroy()
        return True
    window.connect("key-press-event", on_key)


def show_message(parent, kind, title, text="", buttons=Gtk.ButtonsType.OK,
                 keep_above=False, *, default=None, destructive=None, markup=False,
                 wait=True, take_focus=True):
    """Show a message box over *parent*: *title* in bold, *text* under it
    (Pango markup with *markup*). Waits for an answer and returns the button
    pressed (a Gtk.ResponseType); with wait=False it returns at once and the
    box closes itself when answered.

    *buttons* is a Gtk.ButtonsType, or (label, response) pairs, left to
    right. *default* is the response Enter gives; *destructive* the one whose
    button is drawn as a warning (deleting, rebooting). keep_above keeps it
    over other windows, for a box shown with no parent of its own (from the
    tray) that would otherwise open behind them. A box with no parent opens
    in the middle of the screen. take_focus False leaves the keyboard where
    it is, for a box that may come up while the user dictates: the typed
    words would go into it, and a space would press its default button.
    """
    pairs = () if isinstance(buttons, Gtk.ButtonsType) else buttons
    # Only a box that waits holds the windows behind it: one that doesn't
    # comes from the tray, whose other windows must keep working.
    dialog = message_dialog(transient_for=parent, modal=wait, message_type=kind,
                            buttons=Gtk.ButtonsType.NONE if pairs else buttons, text=title)
    for label, response in pairs:
        button = dialog.add_button(label, response)
        if response == destructive:
            button.get_style_context().add_class("destructive-action")
    if text and markup:
        dialog.format_secondary_markup(text)
        for label in dialog.get_message_area().get_children():
            follow_links(label)
    elif text:
        dialog.format_secondary_text(text)
    if default is not None:
        dialog.set_default_response(default)
    if parent is None:
        dialog.set_position(Gtk.WindowPosition.CENTER)
    if keep_above:
        dialog.set_keep_above(True)
    dialog.set_focus_on_map(take_focus)
    if not wait:
        dialog.connect("response", lambda box, _response: box.destroy())
        dialog.show_all()
        if take_focus:              # present() asks for the keyboard, whatever was said
            dialog.present()
        return None
    response = dialog.run()
    dialog.destroy()
    return response
