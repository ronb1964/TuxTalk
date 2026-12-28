"""What the tabs of Preferences share: the window they belong to, the amber
of the warnings, and the pieces every tab is built from (pages of cards,
settings with a line saying what they do, folds, dropdowns). The window a
download or install runs in is progress_window.run_with_progress, shared
with the tray."""
import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango

from tuxtalk.ui.style import Fold, forward_combo_scroll

# The keys a closed GTK dropdown answers by picking another entry at once.
_PICKING_KEYS = {getattr(Gdk, f"KEY_{name}") for name in (
    "Up", "Down", "Page_Up", "Page_Down", "Home", "End",
    "KP_Up", "KP_Down", "KP_Page_Up", "KP_Page_Down", "KP_Home", "KP_End")}
# With these held the key is someone else's: Ctrl+Page Down changes tab,
# Alt+Down is GTK's own way to open the list.
_PASSED_ON_MODIFIERS = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK
# Every dropdown is one width, so their left edges line up: this, or the widest
# entry in the window's language, shared through the size group.
DROPDOWN_WIDTH = 300
_ONE_WIDTH = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)


class Page(Gtk.Box):
    """A tab's page: its sections one under another, each a card (a framed
    panel, prefs_style.css's .prefs-card) under its title, so the eye finds
    a section before reading a word of it."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_margin_bottom(12)
        self._titles = {}

    def card(self, title, icon=""):
        """A new card under *title* (*icon* before it), at the end of the
        page; returns the grid to fill: names in column 0, controls in 1."""
        label = section_title(title, icon)
        self.pack_start(label, False, False, 0)
        grid = Gtk.Grid(column_spacing=16, row_spacing=10)
        self._titles[grid] = label
        frame = Gtk.Frame()
        frame.set_shadow_type(Gtk.ShadowType.NONE)
        frame.get_style_context().add_class("prefs-card")
        frame.add(grid)
        self.pack_start(frame, False, False, 0)
        return grid

    def title_of(self, grid):
        """The title over card *grid*: a list's label for a screen reader."""
        return self._titles[grid]


def section_title(text, icon=""):
    """A section's title, large and bright (prefs_style.css), with *icon*
    before it. A screen reader, and Preferences' search, get the title
    alone: an emoji is read out by its name."""
    label = Gtk.Label(label=f"{icon}  {text}" if icon else text, xalign=0)
    label.get_accessible().set_name(text)
    label.get_style_context().add_class("section-title")
    return label


def described(widget, text, control=None):
    """*widget*, a setting's name or its tickbox, with *text* under it in a
    dim line: what the setting does, in view, not behind a hover. A screen
    reader reads *text* with the setting (*control*, or *widget* itself),
    and Preferences' search shows it under the setting's name."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    widget.get_style_context().add_class("setting-name")
    if isinstance(widget, Gtk.CheckButton):
        widget.get_child().set_line_wrap(True)      # a long name must not widen the window
    box.pack_start(widget, False, False, 0)
    _add_line(box, widget)
    say(box, control or widget, text)
    return box


def say(box, control, text):
    """Show *text* in the line under the setting *box* (described), hidden
    for "", and let a screen reader hear it with *control*."""
    box.description.set_text(text)
    box.description.set_visible(bool(text))
    control.get_accessible().set_description(text)


def _add_line(box, widget):
    """The dim line under *widget* in *box*, kept as box.description; say()
    fills it."""
    line = Gtk.Label(xalign=0)
    line.set_line_wrap(True)
    line.set_max_width_chars(58)
    line.get_style_context().add_class("setting-description")
    if isinstance(widget, Gtk.CheckButton):
        under_label(widget, line)
    line.set_no_show_all(True)      # say() shows it once it says something
    box.pack_start(line, False, False, 0)
    box.description = line


def under_label(check, widget):
    """Start *widget* where the words of tickbox *check* start: how far in
    that is depends on the theme's box, so it's read once GTK has placed it."""
    def place(_label, allocation):
        # Both are placed in the same parent's coordinates, as the tickbox
        # draws into its parent's window.
        start = allocation.x - check.get_allocation().x
        if start >= 0 and widget.get_margin_start() != start:
            widget.set_margin_start(start)
    check.get_child().connect("size-allocate", place)


def setting(grid, row, name, text, control=None):
    """One setting on a card or in a fold, at *row* of *grid*: *name* (a
    label, or the tickbox that is the setting) with *text* under it (none
    for "", as in most folds), and *control*, when
    there is one, at the card's right edge, where the eye finds every
    setting's value in one column. Returns the next row."""
    if control is None:
        grid.attach(described(name, text), 0, row, 2, 1)
        return row + 1
    if isinstance(name, Gtk.Label):
        if name.get_mnemonic_widget() is None:
            name.set_mnemonic_widget(control)     # what a screen reader names it by
        # On what the label names: the dropdown in a box with its button.
        shown = described(name, text, name.get_mnemonic_widget())
    else:
        shown = described(name, text)       # a tickbox, and a button beside it
    shown.set_hexpand(True)
    if not text:
        shown.set_valign(Gtk.Align.CENTER)      # a name alone, level with its control
    grid.attach(shown, 0, row, 1, 1)
    control.set_halign(Gtk.Align.END)
    control.set_valign(Gtk.Align.CENTER)
    grid.attach(control, 1, row, 1, 1)
    return row + 1


def description(control):
    """What *control* does, as described() put it; "" for one without."""
    return control.get_accessible().get_description() or ""


def show_all_of(widget):
    """Show *widget* and everything in it, though it is set no-show-all (so
    the window's own show_all leaves it hidden): GTK's show_all does
    nothing at all on such a widget, which left a fold's button hidden."""
    widget.set_no_show_all(False)
    widget.show_all()
    widget.set_no_show_all(True)


def fold(grid, row, show_label, hide_label, title):
    """A closed Fold across *grid* at *row*, for settings most people never
    need, named *title* in search; fill its .content. Opened, it scrolls its
    settings into view."""
    def toggled(opening):
        if opening:
            # After the slide-down, so its full height is known.
            scroll_into_view(folded.revealer, folded.revealer.get_transition_duration() + 60)
    folded = Fold(show_label, hide_label, title, on_toggle=toggled)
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
    combo.set_size_request(DROPDOWN_WIDTH, -1)
    combo.set_halign(Gtk.Align.END)
    _ONE_WIDTH.add_widget(combo)
    combo.set_can_focus(True)
    combo.connect("button-press-event", _focus_on_press)
    combo.connect("key-press-event", _open_on_arrow)
    forward_combo_scroll(combo)
    return combo


def follow_choice(combo, name, more):
    """Under the setting *name* (as setting() took it), after its own line,
    what more(id) says about the entry picked in *combo*: the list's entries
    are short, so what a choice costs is said in full here. A screen reader
    hears it with the dropdown. Search finds the setting by what more() says
    about any entry. Returns the update, for what else changes the line."""
    box = name.get_parent()
    base = box.description.get_text()

    def update(*_args):
        say(box, combo, "\n".join(filter(None, (base, more(combo.get_active_id())))))
        column = combo.get_id_column()
        combo.search_words = " ".join(filter(None, (more(row[column])
                                                    for row in combo.get_model())))
    combo.connect("changed", update)
    combo.get_model().connect("row-changed", update)    # an entry retold
    update()
    return update


def shorten_long_names(combo, name):
    """For a dropdown listing names from outside TuxTalk (microphones,
    graphics cards, languages picked): a long one is cut in its middle, which
    keeps the state at its end ("not plugged in") and what tells two devices
    apart, instead of making every dropdown, and the window, as wide as it
    is. Cut, it's written whole under the setting *name*."""
    for renderer in combo.get_cells():
        renderer.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
        renderer.set_property("max-width-chars", 28)

    def whole(_id):
        text = combo.get_active_text() or ""
        room = combo.get_child().get_allocated_width()
        for renderer in combo.get_cells():
            room -= 2 * renderer.get_padding()[0]
        return text if combo.create_pango_layout(text).get_pixel_size()[0] > room else ""
    update = follow_choice(combo, name, whole)
    widths = [0]

    def placed(_shown, allocation):
        if allocation.width != widths[-1]:      # say() would ask for another allocation
            widths.append(allocation.width)
            update()
    combo.get_child().connect("size-allocate", placed)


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
    """The name of a setting, with *tooltip*: the longer explanation, for
    whoever hovers over it, beside the line under it that everyone reads
    (described)."""
    label = Gtk.Label(label=name, xalign=0)
    label.set_tooltip_text(tooltip)
    return label


def subheading(text):
    """A small heading inside a section or fold, in the accent colour with a
    line under it (prefs_style.css), so the groups in a long fold such as
    Fine-tuning stand apart instead of running together."""
    label = Gtk.Label(label=text, xalign=0)
    label.get_style_context().add_class("subheading")
    label.set_hexpand(True)         # its line runs the width of the fold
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

    def refresh(self):
        """Show what changed while another tab was shown: the service counts
        Stats, and Labs' note follows the Device on the Dictation tab.
        Nothing, for most tabs."""

    def show_keys(self):
        """Follow the dictation keys just picked on the Dictation tab, where
        this tab names them. Nothing, for most tabs."""

    def stop(self, closing=False):
        """Stop what this tab runs that holds the microphone (a test), as
        another tab is shown, the focus goes to another window, or the window
        closes (*closing*). Nothing, for most tabs."""
