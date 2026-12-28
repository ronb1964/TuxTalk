"""Finding a setting in Preferences by the words a person knows.

Tabs with folds inside them leave a setting known by name hard to find: it
could be on Dictation, or under Text's Fine-tuning. The index is read
from the window as built, never from a list kept by hand, so a setting added
later is found without anyone remembering to list it. It holds every
control a person can change or press, named by the words the window shows
for it (a tickbox's or button's own words, or the label tied to the control
with set_mnemonic_widget, which is also what a screen reader names it by),
under the headings it sits below (its tab, section title, folds and
subheading), with what explains it: its tooltip, its label's and those
of the boxes around it, a dropdown's entries, a fold's summary.
prefs_search_box shows the matches and goes to the one picked.
"""
from typing import NamedTuple

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from tuxtalk.help import word_search
from tuxtalk.prefs.tab import description
from tuxtalk.ui.style import Fold

# What a person changes or presses. Their insides (a dropdown's button, a
# tickbox's label) aren't settings of their own.
_CONTROLS = (Gtk.Button, Gtk.ComboBox, Gtk.SpinButton, Gtk.Scale, Gtk.Switch, Gtk.Entry,
             Gtk.TextView, Gtk.TreeView)


class Setting(NamedTuple):
    """One control the search can go to: its *name* as the window shows it,
    *where* it is (its tab, then the headings and folds over it), the other
    words it's found by, the notebook *page* it's on, the *folds* to open to
    show it (outermost first), and what to highlight once there (*lit*)."""
    name: str
    where: tuple
    words: str
    control: Gtk.Widget
    page: int
    folds: tuple
    lit: tuple


class _Place(NamedTuple):
    """Where the walk through a tab is: what a control met now sits under."""
    tab: str
    page: int
    section: str = ""
    folds: tuple = ()
    subheading: str = ""

    def where(self):
        """The place as a result shows it: the folds a setting is inside
        name it, else its section, then the subheading over it."""
        middle = tuple(fold.title for fold in self.folds) or (self.section,)
        return tuple(part for part in (self.tab, *middle, self.subheading) if part)

    def headings(self):
        """Every heading over a control, for matching."""
        return " ".join((self.tab, self.section, *(f.title for f in self.folds), self.subheading))


def _in_order(container):
    """*container*'s children top to bottom, as they're seen: a grid lists
    its children last attached first."""
    children = container.get_children()
    if isinstance(container, Gtk.Grid):
        def cell(child):
            return (container.child_get_property(child, "top-attach"),
                    container.child_get_property(child, "left-attach"))
        children.sort(key=cell)
    return children


def _all(widget):
    """*widget* and every widget inside it."""
    yield widget
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from _all(child)


def _heading(widget, style_class):
    """Whether *widget* is a heading of *style_class* (prefs_tab's
    section_title or subheading)."""
    return isinstance(widget, Gtk.Label) and widget.get_style_context().has_class(style_class)


def _name(control, label):
    """What the window calls *control*: its *label*'s words (without the tip's
    light bulb or the colon), or a button's own; "" when it has none."""
    if label is not None:
        text = label.get_accessible().get_name() or label.get_text()
    elif isinstance(control, Gtk.Button):
        text = control.get_accessible().get_name() or control.get_label() or ""
    else:
        text = ""
    return " ".join(text.split()).rstrip(":").strip()


def _around(widget):
    """*widget* and the boxes around it, up to its tab."""
    while widget is not None and not isinstance(widget, Gtk.Notebook):
        yield widget
        widget = widget.get_parent()


def _words(control, label):
    """The words that explain *control*: the line under it, its tooltip and
    its label's, a box's around it (one tooltip on a row explains all of it,
    as Hands-free's does), and a dropdown's entries ("digits" finds Numbers)."""
    words = [description(control)]
    words += [w.get_tooltip_text() or "" for w in (*_around(control), label) if w is not None]
    # What each entry of a dropdown costs, in full (tab.follow_choice).
    words.append(getattr(control, "search_words", ""))
    if isinstance(control, Gtk.ComboBoxText):
        words += [row[0] or "" for row in control.get_model()]
    return " ".join(words)


def _setting(control, place, labels):
    """*control*'s Setting at *place*, or None when the window gives it no name."""
    label = labels.get(control)
    name = _name(control, label)
    if not name:
        return None
    lit = (control,) if label is None else (label, control)
    return Setting(name, place.where(), f"{place.headings()} {_words(control, label)}",
                   control, place.page, place.folds, lit)


def _fold_setting(fold, place):
    """The Setting that opens *fold*: named as it is (Fine-tuning), found by its
    button and summary too, its place only the tab and the folds around it."""
    where = place._replace(section="", subheading="").where()
    words = f"{place.headings()} {fold.button.get_label()} {fold.summary.get_text()}"
    return Setting(fold.title, where, words, fold.button, place.page, (*place.folds, fold),
                   (fold.header,))


def _read(container, place, labels, found):
    """Add the Settings inside *container*, met at *place*, to *found*. A
    heading names what follows it inside the same container, up to a
    dividing line: a fold's subheadings end with the fold."""
    for child in _in_order(container):
        if _heading(child, "section-title"):
            # The title's words without its icon (prefs_tab.section_title).
            place = place._replace(section=child.get_accessible().get_name(), subheading="")
        elif _heading(child, "subheading"):
            place = place._replace(subheading=child.get_text())
        elif isinstance(child, Gtk.Separator):
            # A line ends the headings above it: Uninstall isn't part of Backup.
            place = place._replace(section="", subheading="")
        elif child.get_style_context().has_class("prefs-card"):
            # A card ends its title's section: what follows it on the page
            # (Labs' Send feedback) isn't part of the last card.
            _read(child, place, labels, found)
            place = place._replace(section="", subheading="")
        elif isinstance(child, Fold):
            found.append(_fold_setting(child, place))
            _read(child.content, place._replace(folds=(*place.folds, child), subheading=""),
                  labels, found)
        elif isinstance(child, _CONTROLS):
            setting = _setting(child, place, labels)
            if setting is not None:
                found.append(setting)
        elif isinstance(child, Gtk.Container):
            _read(child, place, labels, found)


def index(notebook):
    """Every Setting on *notebook*'s tabs, in the order the window shows them,
    shown now or not (can_show says)."""
    found = []
    for number in range(notebook.get_n_pages()):
        page = notebook.get_nth_page(number)
        labels = {w.get_mnemonic_widget(): w for w in _all(page)
                  if isinstance(w, Gtk.Label) and w.get_mnemonic_widget() is not None}
        _read(page, _Place(notebook.get_menu_label_text(page), number), labels, found)
    return found


def can_show(setting, notebook):
    """Whether going to *setting* can show it: it and everything around it
    on its tab are visible, or hidden only by a fold, which opens. A row
    hidden until it applies (Use Recommended, an update's buttons) can't."""
    page = notebook.get_nth_page(setting.page)
    widget = setting.control
    while widget is not None and widget != page:
        parent = widget.get_parent()
        if not widget.get_visible():
            return False
        if (isinstance(parent, Gtk.Revealer) and not parent.get_reveal_child()
                and not isinstance(parent.get_parent(), Fold)):
            return False
        widget = parent
    return widget is not None


def search(settings, query):
    """The *settings* answering *query*, best first (word_search.rank, a
    setting's name as its heading), each rank in the window's order."""
    return word_search.search(settings, query, lambda setting, parsed: word_search.rank(
        setting.name, setting.words, parsed))
