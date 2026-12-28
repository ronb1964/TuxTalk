"""What a GTK window shows, for tests that check it as the user would read it.

Tests used to look for a label's text in the module's source. That breaks
when the code moves to another file and keeps passing when the label is no
longer shown; reading the built widgets does neither.
"""
import gc
import warnings

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402


def toplevels():
    """Gtk.Window.list_toplevels(), with Python's garbage collector paused
    while PyGObject turns it into Python objects. The list doesn't hold its
    windows, and a collection meanwhile can free one still in it: asking it
    anything then crashed the test run in CI (pygobject#544). Once each has
    its Python object, that object keeps it alive."""
    was_on = gc.isenabled()
    gc.disable()
    try:
        return Gtk.Window.list_toplevels()
    finally:
        if was_on:
            gc.enable()


def contrast(colour, background):
    """WCAG's contrast ratio of a Gdk.RGBA colour, drawn over *background*
    (a see-through one mixed with it, as the eye gets it), to that
    background: 4.5 is what it asks of text."""
    def luminance(channels):
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    under = (background.red, background.green, background.blue)
    seen = [colour.alpha * c + (1 - colour.alpha) * b
            for c, b in zip((colour.red, colour.green, colour.blue), under, strict=True)]
    light, dark = sorted((luminance(seen), luminance(under)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def background(context, state=Gtk.StateFlags.NORMAL):
    """*context*'s background colour in *state*. Ubuntu 22.04's PyGObject
    (3.42) garbles the one get_property gives (junk in red and green); the
    older call, deprecated, reads all four channels right."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        return context.get_background_color(state)


def shown_on(widget):
    """The background *widget*'s text is drawn on: its own, or the nearest
    widget's around it that has one (a see-through one counts as solid;
    a gradient, which GTK keeps as an image, doesn't count)."""
    while widget is not None:
        colour = background(widget.get_style_context())
        if colour.alpha > 0:
            return colour
        widget = widget.get_parent()
    raise AssertionError("nothing under it has a background")


def widgets(root):
    """*root* and every widget inside it, with notebook tabs and submenus."""
    yield root
    if isinstance(root, Gtk.MenuItem) and root.get_submenu() is not None:
        yield from widgets(root.get_submenu())
    if isinstance(root, Gtk.Container):
        for child in root.get_children():
            yield from widgets(child)
            if isinstance(root, Gtk.Notebook):
                yield from widgets(root.get_tab_label(child))


def texts(widget):
    """The text one widget shows: its label, a dropdown's entries, its tooltip."""
    out = []
    if isinstance(widget, Gtk.Label):
        out.append(widget.get_text())
    elif isinstance(widget, (Gtk.Button, Gtk.MenuItem)) and widget.get_label():
        out.append(widget.get_label())
    if isinstance(widget, Gtk.ComboBoxText):
        out += [row[0] for row in widget.get_model()]
    if widget.get_tooltip_text():
        out.append(widget.get_tooltip_text())
    return out


def tree_text(*roots):
    """Every text in *roots*, shown or not: for checking that a window never
    says something, even in a fold that is closed."""
    return [text for root in roots for w in widgets(root) for text in texts(w)]


def is_shown(widget):
    """Whether *widget* is on screen once its window is: it and every
    container above it are visible, no closed fold hides it, and it is on
    the notebook tab that is open. A test reading another tab opens it
    first, as the user would."""
    while widget is not None:
        parent = widget.get_parent()
        if not widget.get_visible():
            return False
        if isinstance(parent, Gtk.Revealer) and not parent.get_reveal_child():
            return False
        if not widget.get_child_visible():
            return False
        widget = parent
    return True


def shown_text(*roots):
    """The text a user can see in *roots*, one string per label, entry or tooltip."""
    return [text for root in roots for w in widgets(root) if is_shown(w) for text in texts(w)]


def find(root, kind, text=None):
    """The first *kind* widget in *root* whose own text is *text* (any, if None)."""
    for w in widgets(root):
        if isinstance(w, kind) and (text is None or text in texts(w)):
            return w
    raise LookupError(f"no {kind.__name__} showing {text!r}")


def combo_ids(combo):
    """A Gtk.ComboBoxText's entry ids, in order."""
    return [row[1] for row in combo.get_model()]


def beside(label):
    """The widget right of *label* in its Gtk.Grid: the control a row names
    (with the line under the label that says what it does, the label sits
    in a box in the grid's cell)."""
    cell = label
    while not isinstance(cell.get_parent(), Gtk.Grid):
        cell = cell.get_parent()
    grid = cell.get_parent()
    row = grid.child_get_property(cell, "top-attach")
    column = grid.child_get_property(cell, "left-attach") + 1
    return grid.get_child_at(column, row)


def on_tab(window, name):
    """Every widget on the Preferences *window*'s tab *name* ("Labs")."""
    notebook = window.notebook
    page = next(notebook.get_nth_page(n) for n in range(notebook.get_n_pages())
                if notebook.get_menu_label_text(notebook.get_nth_page(n)) == name)
    return list(widgets(page))
