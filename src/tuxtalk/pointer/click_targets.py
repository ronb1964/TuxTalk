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
folders. Dolphin in Plasma 5 tells neither of those for its folders and
files, but selects one whose name is typed while its grid has the
keyboard: there the caller types it (_TYPED_TO). Nothing here moves the
pointer. Where each one is, in the window's own coordinates, is read to
put a number beside it, and for click_by_name to click an entry on the
middle of its own row (_without_headings).

Apps say what they hold only with the desktop's accessibility switch on when
they started (a11y_switch); Chromium and Electron build their tree only once
a screen reader seems to ask, which a relation set request makes them do.
"""
from typing import NamedTuple

from gi.repository import Gio, GLib

from tuxtalk.desktop import atspi_helper
from tuxtalk.desktop.window_geometry import overlap
from tuxtalk.logger import setup_logger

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
_LIST_ITEM = 32
# An entry this many rows tall, or taller, holds more than its own row: a
# heading is at least half a row, and rows of one list differ by less.
_TALLER_THAN_A_ROW = 1.5
_STATE_EXPANDABLE = 9
_STATE_EXPANDED = 10
_STATE_FOCUSED = 12
_STATE_SHOWING = 25
_STATE_SELECTED = 23
_DROPDOWN = 11
_TABLE = 55
# The apps whose Qt 5 grid of entries is pressed by typing an entry's name:
# Dolphin in Plasma 5 gives its folders and files no Selection interface,
# and screen coordinates for window ones, but selects one whose name is
# typed. In another Qt 5 table a typed letter can start editing a cell.
_TYPED_TO = {"dolphin"}
_WINDOW_COORDS = 1          # AtspiCoordType: relative to the window
# More than this many in one window is a web page or a long list: the first
# ones are kept, in the order the app gives them.
MAX_TARGETS = 300


class Target(NamedTuple):
    """One thing that can be clicked: its *name* as the app gives it ("" for
    none), its *kind* ("button", "link", "entry", ...), its accessible
    *node*, the index of the *action* that presses it (None for an entry,
    pressed by the focus and Enter) and its *box*, (x, y, width, height)
    in the window's coordinates, None when not told. *cut_above* is the
    height cut off the top of an entry's box as told, to leave its own row
    (_without_headings). An entry with *typed_in* is selected by typing its
    name while that widget, the one holding its grid, says it has the
    keyboard (_TYPED_TO); its box is None, as the one told isn't where it is."""

    name: str
    kind: str
    node: tuple
    action: int | None
    box: tuple | None
    cut_above: int = 0
    typed_in: tuple | None = None


def collect(asker, window, frame) -> list[Target]:
    """The targets in *window* that are on screen, in the order the app
    gives them; *frame* is its window_box. Entries outside the window come
    after the rest, as room is left: Dolphin says the files scrolled out of
    sight are showing, and in a big folder they filled MAX_TARGETS before
    Places was reached; a dropdown's options can hang past a small window."""
    try:
        # What Orca asks first: Chromium and Electron then build the tree.
        asker.call(window, _ACCESSIBLE, "GetRelationSet")
    except GLib.Error as e:
        logger.debug(f"Click targets: the window's relations weren't told ({e.message})")
    targets, outside, lists, holders = [], [], {}, {}
    try:
        for node in _candidates(asker, window, holders):
            target = _target(asker, node, lists, holders)
            if target is None:
                continue
            if target.kind == "entry" and _outside(target.box, frame):
                outside.append(target)
                continue
            targets.append(target)
            if len(targets) >= MAX_TARGETS:
                break
    except atspi_helper.OutOfTime:
        # A page too big to read in the time: what was found still works.
        logger.info(f"Click targets: out of time, {len(targets)} found")
        return targets + outside[:MAX_TARGETS - len(targets)]
    targets += outside[:MAX_TARGETS - len(targets)]
    try:
        return _without_headings(asker, frame, targets)
    except (atspi_helper.OutOfTime, GLib.Error) as e:
        # What was found still works, a heading left in a box or not.
        logger.info(f"Click targets: headings not looked for ({type(e).__name__})")
        return targets


def _without_headings(asker, frame, targets: list[Target]) -> list[Target]:
    """*targets*, an entry's box cut down to its own row where the app
    counts a heading above it in it: Dolphin's Places counts "Places" as
    part of Home, so Home's middle, where it's clicked and numbered, was the
    line between the two and a click there missed. That is an entry of a
    list, not of a tree (an open folder's box holds its subfolders, some
    of them not targets) or a grid, at least _TALLER_THAN_A_ROW times as tall as the
    shortest one in its column, and with no other entry starting inside it
    in that column (_row_height)."""
    inside = _inside(frame)
    entries = [t.box for t in targets if t.kind == "entry" and t.box is not None]
    kept = []
    for target in targets:
        box = target.box
        if target.kind == "entry" and box is not None:
            row = _row_height(box, entries, inside)
            if row is not None and _holds_a_heading(box, row, entries) and asker.call(
                    target.node, _ACCESSIBLE, "GetRole")[0] == _LIST_ITEM:
                x, y, width, height = box
                target = target._replace(box=(x, y + height - row, width, row),
                                         cut_above=height - row)
        kept.append(target)
    return kept


def _inside(window):
    """Whether a box lies wholly in *window*, (x, y, width, height); none
    does when the window's place isn't told."""
    def inside(box):
        return window is not None and (
            window[0] <= box[0] and box[0] + box[2] <= window[0] + window[2]
            and window[1] <= box[1] and box[1] + box[3] <= window[1] + window[3])
    return inside


def _outside(box, frame) -> bool:
    """Whether *box* and the window's *frame* are both told and don't
    overlap."""
    return box is not None and frame is not None and overlap(box, frame) is None


def _row_height(box, entries, inside) -> int | None:
    """The height of a row in *box*'s column (the same left edge and width):
    the least that two or more of *entries* wholly in the window have, as a
    row cut off by its list's edge can be told as only the part that shows.
    None when no two have one height."""
    heights = [b[3] for b in entries if b[0] == box[0] and b[2] == box[2] and inside(b)]
    shared = [h for h in set(heights) if heights.count(h) > 1]
    return min(shared) if shared else None


def _holds_a_heading(box, row, entries) -> bool:
    """Whether *box* is a row tall with room for a heading above it, and
    no other entry that overlaps it across starts inside it, an entry wider
    on both sides left aside: Dolphin says a closed filter dropdown's
    options, wider than Places, are showing over it."""
    x, y, width, height = box
    return height >= _TALLER_THAN_A_ROW * row and not any(
        b is not box and b[0] < x + width and x < b[0] + b[2] and y < b[1] < y + height
        and not (b[0] < x and x + width < b[0] + b[2])
        for b in entries)


def _candidates(asker, window, holders: dict):
    """The nodes in *window* that say they're showing, of a target's role:
    found by the window's Collection interface in one call, or walked where
    it has none (Qt 5), there of any role, each one's holder put in
    *holders*."""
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
        return _walk(asker, window, holders)


def _walk(asker, node, holders: dict, depth=0):
    """_candidates by walking: everything showing, of any role (_target
    asks each its role once), down to a depth no real window goes past,
    with the widget each was found in kept in *holders*: Dolphin in Plasma
    5 tells its grid's as none. A widget that doesn't answer, one closing
    meanwhile, is left out with what's inside it."""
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
            holders[child] = node
            yield child
            yield from _walk(asker, child, holders, depth + 1)


def _target(asker, node, lists: dict, holders: dict) -> Target | None:
    """The Target *node* is, or None when it can't be pressed or has no
    room on the screen (a menu's hidden items say they're showing too).
    *lists* and *holders* are _list_kind's, kept for one look."""
    try:
        role = asker.call(node, _ACCESSIBLE, "GetRole")[0]
        if role not in _PRESSED and role not in _ENTRIES:
            return None
        box = _box(asker, node)
        if box is not None and (box[2] <= 0 or box[3] <= 0):
            return None
        name = asker.call(node, _PROPERTIES, "Get",
                          GLib.Variant("(ss)", (_ACCESSIBLE, "Name")))[0]
        if role in _ENTRIES:
            how = _list_kind(asker, node, lists, holders)
            if how is None:
                return None
            typed_in = None if how == "select" else how
            return Target(name.strip(), "entry", node, None, None if typed_in else box,
                          typed_in=typed_in)
        action = _press_action(asker, node, role)
        return None if action is None else Target(name.strip(), _PRESSED[role], node, action,
                                                  box)
    except GLib.Error as e:
        logger.debug(f"Click targets: a widget didn't answer ({e.message})")
        return None


def _list_kind(asker, node, lists: dict, holders: dict):
    """How the entry *node* is pressed: "select" in a list, tree or grid that
    selects its entries, as _select needs; in a grid of an app of
    _TYPED_TO's that doesn't, by typing, while the widget holding the grid
    (by *holders*), given here, has the keyboard; else None: on a web page
    every list item and table cell is an entry too, which filled the
    numbers and tied "click Price" with a cell. *lists* has each parent's
    answer, so each is asked once."""
    parent = _parent(asker, node)
    if parent not in lists:
        if _SELECTION in asker.call(parent, _ACCESSIBLE, "GetInterfaces")[0]:
            lists[parent] = None if _closed_dropdown_options(asker, parent) else "select"
        else:
            holder = holders.get(parent)
            lists[parent] = holder if holder and _typed_to(asker, parent) else None
    return lists[parent]


def _typed_to(asker, entries) -> bool:
    """Whether the list *entries*, which has no Selection interface, is the
    Qt grid of an app of _TYPED_TO's."""
    return (asker.call(entries, _ACCESSIBLE, "GetRole")[0] == _TABLE
            and asker.toolkit(entries) == "Qt"
            and asker.app_name(entries).casefold() in _TYPED_TO)


def _closed_dropdown_options(asker, entries) -> bool:
    """Whether the list *entries* is a closed dropdown's options: Qt says
    they're showing whether it's open or not (Dolphin's filter dropdown),
    and only the dropdown says which, expandable and not expanded. GTK 4
    and the browsers say so too; GTK 3's options are a menu, not showing
    while it's closed."""
    dropdown = _parent(asker, entries)
    if asker.call(dropdown, _ACCESSIBLE, "GetRole")[0] != _DROPDOWN:
        return False
    states = asker.states(dropdown)
    return bool(states & 1 << _STATE_EXPANDABLE) and not states & 1 << _STATE_EXPANDED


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
    or a resize since it was found moves it. What was cut off its top
    when it was found is cut off again (_without_headings), and where its
    height changed since, its row isn't known (None)."""
    box = _box(asker, target.node)
    if box is not None and target.cut_above:
        x, y, width, height = box
        row = height - target.cut_above
        box = (x, y + target.cut_above, width, row) if row == target.box[3] else None
    return target._replace(box=box)


def grid_has_keyboard(asker, target: Target) -> bool:
    """Whether the grid of *target*, an entry typed to, has the keyboard:
    its holder says it's focused only then, while the entries of Qt's item
    views say so whatever has it."""
    return bool(asker.states(target.typed_in) & 1 << _STATE_FOCUSED)


def selected(asker, target: Target) -> bool:
    """Whether the entry *target* says it's selected."""
    return bool(asker.states(target.node) & 1 << _STATE_SELECTED)


def selected_alone(asker, target: Target) -> bool:
    """Whether the entry *target* is still in its list and selected, and no
    other entry there is: each is asked, as Dolphin's grid in Plasma 5 has
    no Selection interface to count them, *target* last, nearest the key
    that opens it. False for a list of more than MAX_TARGETS, which would
    take too long to ask through."""
    children = asker.children(_parent(asker, target.node))
    if len(children) > MAX_TARGETS or target.node not in children:
        return False
    return (not any(asker.states(child) & 1 << _STATE_SELECTED
                    for child in children if child != target.node)
            and selected(asker, target))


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
