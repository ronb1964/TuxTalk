"""What can be clicked in the window with the focus, for "click Save" and
"show numbers" (click_by_name), asked of the accessibility bus the way a
screen reader asks it (atspi_helper.on_bus).

A target is a button, link, tab, menu item, check box, radio button or
dropdown that says it's on screen and can be pressed by its own action, or
an entry of a list, tree or grid that selects its entries (a folder in a
file manager), which has no action that opens it, and that won't take the
focus itself (Qt, GTK 4):
its list is given the focus and selects it, and the caller presses Enter,
as from the keyboard. Tried in the VMs on Dolphin's Places and GNOME Files'
folders. Nothing here moves the pointer. Where
each one is, in the window's own coordinates, is read to put a number
beside it, and for click_by_name to click an entry on its middle.

Apps say what they hold only with the desktop's accessibility switch on when
they started (a11y_switch); Chromium and Electron build their tree only once
a screen reader seems to ask, which a relation set request makes them do.
"""
from typing import NamedTuple

from gi.repository import Gio, GLib

from . import atspi_helper
from .logger import setup_logger

logger = setup_logger(__name__)

_ACCESSIBLE = "org.a11y.atspi.Accessible"
_ACTION = "org.a11y.atspi.Action"
_COLLECTION = "org.a11y.atspi.Collection"
_COMPONENT = "org.a11y.atspi.Component"
_PROPERTIES = "org.freedesktop.DBus.Properties"
_SELECTION = "org.a11y.atspi.Selection"

# AtspiRole numbers (atspi-constants.h) of what's pressed by its own action,
# and the word a target of that role is shown as.
_PRESSED = {43: "button", 62: "button", 88: "link", 35: "menu item",
            8: "menu item", 45: "menu item", 37: "tab", 7: "check box", 44: "radio button",
            11: "dropdown", 33: "menu"}
# Entries of lists, trees and grids, and icons on a desktop: their only
# action selects or scrolls (Qt's "Toggle", GTK 4's "listitem.scroll-to").
_ENTRIES = {32, 56, 91, 26}
# The names an action that presses has, lower-cased: GTK's "click", Qt's
# "Press", Firefox's "press", "jump" for a link and "switch" for a tab.
_PRESS_ACTIONS = ("click", "press", "activate", "jump", "switch", "open")
# A check box's or a toggle button's one action may be "toggle", which is
# its click; an entry's "Toggle" (Qt) only selects it, so it's not taken there.
_TOGGLE = "toggle"
_TOGGLED = {7, 62}
_STATE_FOCUSED = 12
_STATE_SHOWING = 25
_WINDOW_COORDS = 1          # AtspiCoordType: relative to the window
# More than this many in one window is a web page or a long list: the first
# ones are kept, in the order the app gives them.
MAX_TARGETS = 300


class Target(NamedTuple):
    """One thing that can be clicked: its *name* as the app gives it ("" for
    none), its *kind* ("button", "link", "entry", ...), its accessible
    *node*, the index of the *action* that presses it (None for an entry,
    pressed by the focus and Enter) and its *box*, (x, y, width, height)
    in the window's coordinates, None when not told. *heading* is the
    height of a heading the app counts in an entry's box, drawn above the
    entry's own row and left out of *box* (_without_headings)."""

    name: str
    kind: str
    node: tuple
    action: int | None
    box: tuple | None
    heading: int = 0


def collect(asker, window) -> list[Target]:
    """The targets in *window* that are on screen, in the order the app
    gives them."""
    try:
        # What Orca asks first: Chromium and Electron then build the tree.
        asker.call(window, _ACCESSIBLE, "GetRelationSet")
    except GLib.Error as e:
        logger.debug(f"Click targets: the window's relations weren't told ({e.message})")
    targets, lists = [], {}
    try:
        for node in _candidates(asker, window):
            target = _target(asker, node, lists)
            if target is not None:
                targets.append(target)
                if len(targets) >= MAX_TARGETS:
                    break
    except atspi_helper.OutOfTime:
        # A page too big to read in the time: what was found still works.
        logger.info(f"Click targets: out of time, {len(targets)} found")
    return _without_headings(targets)


def _without_headings(targets: list[Target]) -> list[Target]:
    """*targets*, each entry's box cut down to its own row where it's taller
    than the other entries in its column and holds no other one: Dolphin's
    Places counts its "Places" heading as part of Home, so Home's middle,
    where it's clicked and numbered, was the line between the two and a
    click there missed. An open folder of a tree holds its subfolders and
    keeps its box; so does a tile of a grid, as tall as the rest."""
    entries = [t.box for t in targets if t.kind == "entry" and t.box is not None]
    kept = []
    for target in targets:
        box = target.box
        if target.kind == "entry" and box is not None:
            x, y, width, height = box
            row = min(b[3] for b in entries if b[0] == x and b[2] == width)
            holds_another = any(y < b[1] < y + height for b in entries)
            if height >= 1.5 * row and not holds_another:
                target = target._replace(box=(x, y + height - row, width, row),
                                         heading=height - row)
        kept.append(target)
    return kept


def _candidates(asker, window):
    """The nodes in *window* that say they're showing, of a target's role:
    found by the window's Collection interface in one call, or walked where
    it has none (Qt 5), there of any role."""
    roles = [0, 0, 0, 0]          # a bit for each role, 32 to a number
    for role in (*_PRESSED, *_ENTRIES):
        roles[role // 32] |= 1 << role % 32
    # Every empty part of the rule is "match all" (1): at-spi2-atk turns any
    # other match type there into "no match". Roles: "match any" (2).
    rule = GLib.Variant("((aiia{ss}iaiiasib)uib)", (
        ([1 << _STATE_SHOWING, 0], 1, {}, 1, roles, 2, [], 1, False), 1, 0, True))
    try:
        return asker.call(window, _COLLECTION, "GetMatches", rule, slow=True)[0]
    except GLib.Error as e:
        if not atspi_helper.no_collection(e):
            raise
        logger.debug(f"Click targets: no Collection interface, walking the window "
                     f"({e.message})")
        return _walk(asker, window)


def _walk(asker, node, depth=0):
    """_candidates by walking: everything showing, of any role (_target
    asks each its role once), down to a depth no real window goes past. A
    widget that doesn't answer, one closing meanwhile, is left out with
    what's inside it."""
    if depth > 40:
        return
    try:
        children = asker.children(node)
    except GLib.Error as e:
        logger.debug(f"Click targets: a widget didn't say what's in it ({e.message})")
        return
    for child in children:
        try:
            showing = asker.states(child) & 1 << _STATE_SHOWING
        except GLib.Error as e:
            logger.debug(f"Click targets: a widget didn't answer ({e.message})")
            continue
        if showing:
            yield child
            yield from _walk(asker, child, depth + 1)


def _target(asker, node, lists: dict) -> Target | None:
    """The Target *node* is, or None when it can't be pressed or has no
    room on the screen (a menu's hidden items say they're showing too).
    *lists* is _in_a_list's, kept for one look."""
    try:
        role = asker.call(node, _ACCESSIBLE, "GetRole")[0]
        if role not in _PRESSED and role not in _ENTRIES:
            return None
        name = asker.call(node, _PROPERTIES, "Get",
                          GLib.Variant("(ss)", (_ACCESSIBLE, "Name")))[0]
        box = _box(asker, node)
        if box is not None and (box[2] <= 0 or box[3] <= 0):
            return None
        if role in _ENTRIES:
            return Target(name.strip(), "entry", node, None, box) if _in_a_list(
                asker, node, lists) else None
        action = _press_action(asker, node, role)
        return None if action is None else Target(name.strip(), _PRESSED[role], node, action,
                                                  box)
    except GLib.Error as e:
        logger.debug(f"Click targets: a widget didn't answer ({e.message})")
        return None


def _in_a_list(asker, node, lists: dict) -> bool:
    """Whether the entry *node* is in a list, tree or grid that selects its
    entries, as _select needs: on a web page every list item and table cell
    is an entry too, which filled the numbers and tied "click Price" with a
    cell. *lists* has each parent's answer, so each is asked once."""
    parent = _parent(asker, node)
    if parent not in lists:
        lists[parent] = _SELECTION in asker.call(parent, _ACCESSIBLE, "GetInterfaces")[0]
    return lists[parent]


def _parent(asker, node) -> tuple:
    return asker.call(node, _PROPERTIES, "Get", GLib.Variant("(ss)", (_ACCESSIBLE, "Parent")))[0]


def _press_action(asker, node, role) -> int | None:
    """The index of *node*'s action that presses it, or None."""
    names = [action[0].lower() for action in asker.call(node, _ACTION, "GetActions")[0]]
    found = _pressing(names, role)
    if found is None and names:
        # Firefox answers GetActions with the key binding in every field
        # (";;", "<Alt>F;"), while asked one at a time it says "press" or
        # "click": its toolbar and menu bar were left out entirely.
        names = [asker.call(node, _ACTION, "GetName", GLib.Variant("(i)", (index,)))[0].lower()
                 for index in range(len(names))]
        found = _pressing(names, role)
    return found


def _pressing(names, role) -> int | None:
    """The index among the action *names* of the one that presses a widget
    of *role*, or None."""
    for index, action in enumerate(names):
        if action in _PRESS_ACTIONS:
            return index
    if role in _TOGGLED and _TOGGLE in names:
        return names.index(_TOGGLE)
    return None


def _box(asker, node) -> tuple | None:
    """*node*'s (x, y, width, height) in its window, or None when not told."""
    try:
        return tuple(asker.call(node, _COMPONENT, "GetExtents",
                                GLib.Variant("(u)", (_WINDOW_COORDS,)))[0])
    except GLib.Error as e:
        logger.debug(f"Click targets: a widget didn't say where it is ({e.message})")
        return None


def window_box(asker, window) -> tuple | None:
    """*window*'s (x, y, width, height) as the app counts it, or None when
    not told. It need not start at 0, 0: Firefox on Wayland puts its window
    45 pixels in, past the shadow its surface holds, and its widgets with it."""
    box = _box(asker, window)
    return None if box is None or box[2] <= 0 or box[3] <= 0 else box


def showing(asker, target: Target) -> bool:
    """Whether *target* still says it's on screen."""
    return bool(asker.states(target.node) & 1 << _STATE_SHOWING)


def located(asker, target: Target) -> Target:
    """*target* with where it is read again (None when not told): a scroll
    or a resize since it was found moves it. A heading left out of its box
    when it was found is left out again."""
    box = _box(asker, target.node)
    if box is not None and 0 < target.heading < box[3]:
        x, y, width, height = box
        box = (x, y + target.heading, width, height - target.heading)
    return target._replace(box=box)


def press(asker, target: Target) -> bool:
    """Press *target* by its own action; an entry is selected in its list,
    and the caller presses Enter. True when the app said it was done."""
    if target.action is None:
        return _select(asker, target.node)
    try:
        return bool(asker.call(target.node, _ACTION, "DoAction",
                               GLib.Variant("(i)", (target.action,)))[0])
    except GLib.Error as e:
        if not e.matches(Gio.io_error_quark(), Gio.IOErrorEnum.TIMED_OUT):
            raise
        # A button that opens a dialog (Kate's Save) answers only once the
        # dialog is closed: the press was made, and "couldn't click" was said
        # over the dialog it opened.
        logger.info("Click: no answer in time, as when the press opened a window; taken as done")
        return True


def _select(asker, node) -> bool:
    """Select the entry *node* in its list, the list given the focus where
    it takes it: GNOME Files' refuses, its view already having it. False,
    so no Enter is pressed, unless the list took the focus, or in a GTK app
    the list or the entry then has the keyboard: Enter would press whatever
    else has it. Qt says its current item, and the frames around it, are
    focused whether the list has the keyboard or not
    (atspi_helper._ITEM_ROLES), so that's no sign there."""
    parent = _parent(asker, node)
    index = asker.call(node, _ACCESSIBLE, "GetIndexInParent")[0]
    try:
        took = bool(asker.call(parent, _COMPONENT, "GrabFocus")[0])
    except GLib.Error as e:
        logger.debug(f"Click targets: the list didn't take the focus ({e.message})")
        took = False
    if not asker.call(parent, _SELECTION, "SelectChild", GLib.Variant("(i)", (index,)))[0]:
        return False
    if took or (asker.toolkit(node).casefold() == "gtk" and any(
            asker.states(n) & 1 << _STATE_FOCUSED for n in (parent, node))):
        return True
    logger.info("Click: the list doesn't have the keyboard, so Enter isn't pressed")
    return False
