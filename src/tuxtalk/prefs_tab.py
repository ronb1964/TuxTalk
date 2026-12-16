"""What the tabs of Preferences share: the window they belong to, the amber
of the warnings, and the pieces every tab is built from (section headings,
folds, dropdowns). The window a download or install runs in is
progress_window.run_with_progress, shared with the tray."""
import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from .ui_style import Fold, forward_combo_scroll

# How far a Labs feature's options sit in under its heading.
LABS_INDENT = 20

# The keys a closed GTK dropdown answers by picking another entry at once.
_PICKING_KEYS = {getattr(Gdk, f"KEY_{name}") for name in (
    "Up", "Down", "Page_Up", "Page_Down", "Home", "End",
    "KP_Up", "KP_Down", "KP_Page_Up", "KP_Page_Down", "KP_Home", "KP_End")}
# With these held the key is someone else's: Ctrl+Page Down changes tab,
# Alt+Down is GTK's own way to open the list.
_PASSED_ON_MODIFIERS = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK


def section_header(grid, row, title):
    """A divider line and a section_title across *grid* at *row*; returns
    the next free row."""
    sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
    sep.set_margin_top(20)
    sep.set_margin_bottom(15)
    grid.attach(sep, 0, row, 2, 1)
    grid.attach(section_title(title), 0, row + 1, 2, 1)
    return row + 2


def section_title(text):
    """A section's title, larger and in the accent colour (prefs_style.css):
    the level above subheading."""
    label = Gtk.Label(label=text, xalign=0)
    label.get_style_context().add_class("section-title")
    label.set_margin_bottom(10)
    return label


def show_all_of(widget):
    """Show *widget* and everything in it, though it is set no-show-all (so
    the window's own show_all leaves it hidden): GTK's show_all does
    nothing at all on such a widget, which left a fold's button hidden."""
    widget.set_no_show_all(False)
    widget.show_all()
    widget.set_no_show_all(True)


def fold(grid, row, show_label, hide_label):
    """A closed Fold across *grid* at *row*, for settings most people never
    need; fill its .content. Opened, it scrolls its settings into view."""
    def toggled(opening):
        if opening:
            # After the slide-down, so its full height is known.
            scroll_into_view(folded.revealer, folded.revealer.get_transition_duration() + 60)
    folded = Fold(show_label, hide_label, on_toggle=toggled)
    folded.set_margin_top(6)
    grid.attach(folded, 0, row, 2, 1)
    return folded


def scroll_into_view(widget, delay_ms=60):
    """Scroll the tab so *widget*, just shown, is in view, once GTK has laid
    it out (after *delay_ms*, longer for a sliding reveal). Ticking a box
    whose settings appear below the window's edge looked like nothing had
    happened."""
    def scroll():
        """Scroll once (a GLib timeout that doesn't repeat)."""
        sw = widget.get_parent()
        while sw is not None and not isinstance(sw, Gtk.ScrolledWindow):
            sw = sw.get_parent()
        if sw is None or not widget.get_mapped():
            return False
        coords = widget.translate_coordinates(sw, 0, 0)
        if coords is None:
            return False
        top = coords[1]
        bottom = top + widget.get_allocated_height()
        adj = sw.get_vadjustment()
        page = adj.get_page_size()
        if bottom > page:
            # Down until its bottom clears the "more below" fade (70 px,
            # prefs_style.css), but never past its top. At a page's end
            # there's no fade: the page just scrolls to the bottom.
            adj.set_value(adj.get_value() + min(bottom - page + 76, max(0, top - 12)))
        elif top < 0:
            adj.set_value(adj.get_value() + top - 12)
        return False
    GLib.timeout_add(delay_ms, scroll)


def dropdown(combo):
    """Set *combo* up as a Preferences dropdown, and return it: a click
    gives it the keyboard focus, the mouse wheel over it scrolls the page
    instead of changing the choice (ui_style.forward_combo_scroll), and the
    arrow keys open its list instead (_open_on_arrow)."""
    combo.set_can_focus(True)
    combo.connect("button-press-event", _focus_on_press)
    combo.connect("key-press-event", _open_on_arrow)
    forward_combo_scroll(combo)
    return combo


def _open_on_arrow(combo, event):
    """An arrow, Page or Home/End key, without Ctrl or Alt, on a closed
    dropdown opens its list. GTK would pick the next entry at once, and
    some entries start a setup or a download the moment they're picked
    (large-v3, CUDA, Two or more languages), each putting the old choice back:
    with the keyboard alone the entries past them couldn't be reached."""
    if (event.keyval not in _PICKING_KEYS or event.state & _PASSED_ON_MODIFIERS
            or combo.get_property("popup-shown")):
        return False
    combo.popup()
    return True


def _focus_on_press(widget, _event):
    """A clicked dropdown takes the keyboard focus, then opens as usual."""
    if not widget.has_focus():
        widget.grab_focus()
    return False


def tip_label(name, tooltip):
    """The name of a setting with the light bulb that says hovering over it
    explains the setting (*tooltip*). A screen reader gets the name without
    the bulb: it read the emoji aloud as "light bulb", in the label and in
    the name of the control the label is for."""
    label = Gtk.Label(label=f"{name} 💡:", xalign=0)
    label.get_accessible().set_name(f"{name}:")
    label.set_tooltip_text(tooltip)
    return label


def subheading(text):
    """A small heading inside a section or fold, in the accent colour with a
    line under it (prefs_style.css), so the groups in a long fold such as
    Fine-tuning stand apart instead of running together."""
    label = Gtk.Label(label=text, xalign=0)
    label.get_style_context().add_class("subheading")
    label.set_margin_top(14)
    label.set_margin_bottom(2)
    return label


class Tab:
    """A tab of Preferences, a section of one, or a window of settings a tab
    opens. It builds its part (build) and handles its own settings, reading
    and changing them through the window (*win*, a prefs.PreferencesWindow),
    which saves and applies them for every tab."""

    def __init__(self, win):
        self.win = win

    @property
    def config(self):
        """The settings as Preferences has them now, applied or not."""
        return self.win.config

    @property
    def window(self):
        """The Preferences window, for the dialogs a tab opens over it."""
        return self.win.window

    def update_config(self, key, value):
        """Change a setting; Apply or OK saves it."""
        self.win.update_config(key, value)

    def stop(self, closing=False):
        """Stop what this tab runs that holds the microphone (a test), as
        another tab is shown, the focus goes to another window, or the window
        closes (*closing*). Nothing, for most tabs."""
