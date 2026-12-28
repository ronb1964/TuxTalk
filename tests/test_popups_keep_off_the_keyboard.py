"""TuxTalk's floating labels never take the keyboard from the app being
dictated into, on Sway and Hyprland too.

Those two focus a popup the moment it appears unless its window type is one
that never wants the keyboard (wlroots' wlr_xwayland_or_surface_wants_focus,
Hyprland's CXWaylandSurface::wantsFocus): the "Sending in 2 s" label took the
keys, so every automatic Enter was refused, and the space a held send owes
went into the "Not sent" label instead of the chat box (VM runs on both).
"""
import gi
import pytest

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from tuxtalk.pointer import click_numbers  # noqa: E402
from tuxtalk.service import language_offer, remember_note  # noqa: E402
from tuxtalk.ui import screen_message  # noqa: E402
from tuxtalk.service import send_countdown  # noqa: E402
from tuxtalk.indicator import recording_indicator  # noqa: E402
from tuxtalk.service.correction_watch import Correction  # noqa: E402

# The window types both compositors leave the keyboard alone for; NORMAL,
# GTK's default, isn't one of them.
NEVER_FOCUSED = {Gdk.WindowTypeHint.TOOLTIP, Gdk.WindowTypeHint.NOTIFICATION,
                 Gdk.WindowTypeHint.POPUP_MENU, Gdk.WindowTypeHint.DROPDOWN_MENU,
                 Gdk.WindowTypeHint.MENU, Gdk.WindowTypeHint.COMBO, Gdk.WindowTypeHint.DND,
                 Gdk.WindowTypeHint.SPLASHSCREEN, Gdk.WindowTypeHint.UTILITY}


def _countdown_label():
    """The label the send countdown shows ("Sending in 2 s...")."""
    screen_message._show_now(send_countdown._label(2), (400, 300), seconds=2, warning=False,
                             tag=send_countdown.LABEL_TAG)
    return screen_message._current


def _remember_note():
    win, _finish = remember_note._build([Correction("cooper netties", "Kubernetes")], Gtk)
    return win


def _languages_note():
    win, _finish = language_offer._build("en", "de", Gtk)
    return win


POPUPS = {
    "the send countdown and its Not sent label": _countdown_label,
    "the remember-that note": _remember_note,
    "the second-language question": _languages_note,
    "the click numbers": lambda: click_numbers._label("3"),
    "the recording indicator": recording_indicator.RecordingIndicator,
}


def test_a_real_click_goes_through_a_click_number(monkeypatch):
    """A number sits on its target's top-left corner: a click aimed there
    landed on the number instead of the button."""
    shapes = []
    monkeypatch.setattr(Gtk.Widget, "input_shape_combine_region",
                        lambda widget, region: shapes.append(region))
    win = click_numbers._label("3")
    try:
        win.realize()
        assert len(shapes) == 1 and shapes[0] is not None and shapes[0].is_empty()
    finally:
        win.destroy()


@pytest.mark.parametrize("build", POPUPS.values(), ids=POPUPS.keys())
def test_the_popup_never_takes_the_keyboard(build):
    win = build()
    try:
        assert win.get_type_hint() in NEVER_FOCUSED
        assert win.get_accept_focus() is False
    finally:
        win.destroy()
        screen_message._hide_now(send_countdown.LABEL_TAG)
