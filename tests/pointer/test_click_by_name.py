"""Clicking by name: "click Save", "show numbers" and "click seven".

The window is a fake accessibility bus (what click_targets asks); the
numbers on screen are recorded, never drawn; Enter is pressed on the
recording keyboard. Nothing here clicks or reads anything on the desktop.
"""
import time
from types import SimpleNamespace

import pytest
from gi.repository import Gio, GLib

from tuxtalk.desktop import atspi_helper, focused_window
from tuxtalk.service import gtk_loop, notices
from tuxtalk.output import keyboard_layout, keyboard_output
from tuxtalk.commands import command_phrases, voice_actions
from tuxtalk.pointer import click_by_name, click_match, click_numbers, click_targets
from tuxtalk.output import backends as output_backends
from tuxtalk.service import recording_state as rs
from tuxtalk.pointer.click_phrases import ClickRequest, NumbersRequest

# Where the focus is, as focused_window.look() says it.
KATE = ("kate", ("compositor", 7))
DOLPHIN = ("org.kde.dolphin", ("compositor", 8))

# AtspiRole numbers, as click_targets reads them.
BUTTON, LINK, TAB, CHECK_BOX, LIST_ITEM, TABLE_CELL, MENU = 43, 88, 37, 7, 32, 56, 33
COMBO_BOX, LIST, APPLICATION = 11, 31, 75
TREE_ITEM, TABLE = 91, 55
SELECTED = 1 << 23


# --- which name is meant --------------------------------------------------------------------

def _names(said, *names, kinds=None):
    return [names[i] for i in click_match.matches(said, list(names), kinds)]


def test_a_name_said_whole_wins_over_one_that_starts_with_it():
    assert _names("save", "Save As…", "Save") == ["Save"]
    assert _names("save as", "Save As…", "Save") == ["Save As…"]


def test_the_start_of_a_name_finds_it_when_nothing_is_called_that_whole():
    assert _names("open", "Open File...", "Recent") == ["Open File..."]


def test_names_are_compared_as_people_say_them():
    """A keyboard shortcut in brackets, GNOME Files' ". Folder", a
    mnemonic's underscore and the dots of "..." aren't said."""
    assert _names("open a new tab", "Open a new tab (Ctrl+T)") == ["Open a new tab (Ctrl+T)"]
    assert _names("documents", "Documents. Folder", "Downloads. Folder") == ["Documents. Folder"]
    assert _names("new window", "New _Window") == ["New _Window"]


def test_two_things_with_one_name_are_both_found():
    assert _names("close", "Close", "Minimize", "Close") == ["Close", "Close"]


def test_a_kind_said_after_the_name_narrows_it_down():
    assert click_match.matches("the save button", ["Save", "Save"], ["link", "button"]) == [1]


def test_a_kind_said_finds_the_start_of_a_name_another_kind_has_whole():
    """A link called Save hid the "Save As" button: "click Save button"
    found nothing."""
    assert click_match.matches("save button", ["Save", "Save As…"], ["link", "button"]) == [1]


@pytest.mark.parametrize("said, kind", [("the yes radio button", "radio button"),
                                        ("the yes check box", "check box"),
                                        ("yes toggle button", "button"),
                                        ("yes menu item", "menu item"),
                                        ("yes menu", "menu"), ("yes menu", "menu item")])
def test_a_kind_of_two_words_is_said_after_the_name_too(said, kind):
    """"click the Remember me check box", "click the File menu" (a menu
    bar's menu)."""
    assert click_match.matches(said, ["Yes", "Yes"], ["link", kind]) == [1]


def test_a_kind_word_that_names_no_such_thing_is_part_of_the_name():
    """"click new tab" found nothing beside Chrome's "Open a new tab"
    button, "tab" taken for a kind and no tab called "new". A thing of the
    kind said still comes first."""
    assert click_match.matches("new tab", ["Open a new tab (Ctrl+T)"], ["button"]) == [0]
    assert click_match.matches("save button", ["Save button help", "Save"],
                               ["link", "button"]) == [1]


def test_a_name_that_holds_the_kind_word_is_still_that_name():
    """Firefox's "Close tab" button isn't any tab called Close."""
    assert click_match.matches("close tab", ["Close tab", "Close"], ["button", "tab"]) == [0]


def test_nothing_called_that_finds_nothing():
    assert _names("subscribe", "Save", "Open") == []


# --- what's said ---------------------------------------------------------------------------

def _parse(text, numbers=False, lang="en"):
    return command_phrases.parse(text, navigation=False, actions=True, numbers=numbers,
                                 lang=lang)


@pytest.mark.parametrize("said, name", [("Click Save.", "save"), ("click on Open", "open"),
                                        ("Click the save button.", "the save button")])
def test_click_and_a_name_is_a_click_by_name(said, name):
    assert _parse(said) == ClickRequest(name=name)


def test_numbers_are_shown_and_hidden_by_voice():
    assert _parse("Show numbers.") == NumbersRequest("show")
    assert _parse("Hide numbers.", numbers=True) == NumbersRequest("hide")


def test_a_number_alone_picks_one_only_while_numbers_show():
    assert _parse("Seven.") is None
    assert _parse("Seven.", numbers=True) == ClickRequest(number=7)
    assert _parse("Click number twelve.", numbers=True) == ClickRequest(number=12)


def test_a_sentence_with_click_in_it_is_typed():
    assert _parse("I clicked save.") is None
    assert _parse("Click.") is None


@pytest.mark.parametrize("said", ["Klick auf Speichern.", "Klicke auf Speichern.",
                                  "Auf Speichern klicken."])
def test_german_click_by_name(said):
    assert _parse(said, lang="de") == ClickRequest(name="speichern")


def test_german_numbers():
    assert _parse("Nummern anzeigen.", lang="de") == NumbersRequest("show")
    assert _parse("Sieben.", numbers=True, lang="de") == ClickRequest(number=7)


# --- what's in the window --------------------------------------------------------------------

class FakeWindow:
    """A window's accessible objects as click_targets asks them: each a
    (role, name, actions, box) by its path; *collection* False is an app
    without the Collection interface (Qt 5), so it's walked. *focus_of*,
    when set, gives the window the bus calls active for an app
    (focused_window's focused_app answer), else it's always this one."""

    def __init__(self, collection=True):
        self.nodes, self.calls, self.collection = {}, [], collection
        self.selection, self.focused, self.takes_focus = True, set(), True
        self.toolkit_name, self.name_of_app = "GTK", "kate"
        self.window = (":app", "/window")
        self.app = (":app", "/")
        self.nodes[self.app] = dict(role=APPLICATION, name="", actions=[], box=None,
                                    children=[], showing=True)
        self.nodes[self.window] = dict(role=1, name="", actions=[], box=(0, 0, 800, 600),
                                       children=[], showing=True, parent=self.app)
        self.focus_of = None

    def add(self, role, name, actions=(), box=(10, 20, 80, 30), showing=True, parent=None):
        node = (":app", f"/{len(self.nodes)}")
        parent = parent or self.window
        self.nodes[node] = dict(role=role, name=name, actions=list(actions), box=box,
                                children=[], showing=showing, parent=parent)
        self.nodes[parent]["children"].append(node)
        return node

    def add_window(self, box=(0, 0, 800, 600)):
        """Another window, of this app or another; its path."""
        window = (":app", f"/window{len(self.nodes)}")
        self.nodes[window] = dict(role=1, name="", actions=[], box=box, children=[],
                                  showing=True, parent=self.app)
        return window

    def call(self, node, interface, method, args=None, slow=False):
        self.calls.append((node, method, args.unpack() if args is not None else None))
        n = self.nodes[node]
        if n.get("closed"):
            raise GLib.Error("the widget is gone")
        if method == "GetRelationSet":
            return ([],)
        if method == "GetMatches":
            if not self.collection:
                raise Gio.DBusError.new_for_dbus_error(
                    "org.freedesktop.DBus.Error.UnknownMethod", "No Collection interface")
            return ([c for c in n["children"] if self.nodes[c]["showing"]],)
        if method == "GetRole":
            return (n["role"],)
        if method == "Get":
            asked = args.unpack()[1]
            return (n["parent"],) if asked == "Parent" else (n["name"],)
        if method == "GetIndexInParent":
            return (self.nodes[n["parent"]]["children"].index(node),)
        if method == "SelectChild":
            return (True,)
        if method == "GetExtents":
            return (n["box"],)
        if method == "GetActions":
            return ([(a, "", "") for a in n["actions"]],)
        if method == "DoAction":
            return (True,)
        if method == "GrabFocus":
            if node != self.window:
                raise GLib.Error("an entry doesn't take the focus itself")
            return (self.takes_focus,)
        if method == "GetInterfaces":
            return (["org.a11y.atspi.Accessible", "org.a11y.atspi.Component"]
                    + ["org.a11y.atspi.Selection"] * self.selection,)
        raise AssertionError(method)

    def children(self, node):
        return self.nodes[node]["children"]

    def states(self, node):
        return (1 << 25 if self.nodes[node]["showing"] else 0) | (
            1 << 12 if node in self.focused else 0) | self.nodes[node].get("states", 0)

    def focused_window(self, focused_app):
        return self.window if self.focus_of is None else self.focus_of(focused_app())

    def toolkit(self, node):
        return self.toolkit_name

    def app_name(self, node):
        return self.name_of_app


def _collect(fake):
    """What a look finds in *fake*'s window, its box as the window told it."""
    return click_targets.collect(fake, fake.window, fake.nodes[fake.window]["box"])


def _found(fake):
    return [(t.name, t.kind, t.action) for t in _collect(fake)]


def test_each_toolkits_press_action_is_found():
    """GTK calls it "click", Qt "Press", Firefox "jump" for a link and
    "switch" for a tab."""
    fake = FakeWindow()
    fake.add(BUTTON, "Save", ["click"])
    fake.add(BUTTON, "Open", ["SetFocus", "Press"])
    fake.add(LINK, "Docs", ["jump"])
    fake.add(TAB, "Downloads", ["switch"])
    fake.add(CHECK_BOX, "Wrap lines", ["toggle"])
    assert _found(fake) == [("Save", "button", 0), ("Open", "button", 1), ("Docs", "link", 0),
                            ("Downloads", "tab", 0), ("Wrap lines", "check box", 0)]
    assert fake.calls[0][1] == "GetRelationSet"     # Chromium builds its tree on that


def test_a_list_entry_is_pressed_by_the_focus_and_enter():
    """A folder in Dolphin or GNOME Files: its own action only selects it
    (Qt's "Toggle") or scrolls to it."""
    fake = FakeWindow()
    fake.add(LIST_ITEM, "Documents", ["Toggle"])
    fake.add(TABLE_CELL, "Music. Folder", ["listitem.scroll-to"])
    assert _found(fake) == [("Documents", "entry", None), ("Music. Folder", "entry", None)]


def test_an_entry_with_a_heading_above_it_is_clicked_on_its_own_row():
    """Dolphin's Places counts its "Places" heading as part of Home: Home's
    middle was the line between them, and "click Home" missed. Home is
    now placed by its own row, also when read again for a number."""
    fake = FakeWindow()
    home = fake.add(LIST_ITEM, "Home", ["Toggle"], box=(5, 42, 163, 60))
    fake.add(LIST_ITEM, "Desktop", ["Toggle"], box=(5, 102, 163, 30))
    fake.add(LIST_ITEM, "Documents", ["Toggle"], box=(5, 132, 163, 30))
    fake.add(LIST_ITEM, "Music", ["Toggle"], box=(180, 60, 600, 30))     # the folder view
    targets = _collect(fake)
    assert [t.box for t in targets] == [(5, 72, 163, 30), (5, 102, 163, 30),
                                        (5, 132, 163, 30), (180, 60, 600, 30)]
    fake.nodes[home]["box"] = (5, 142, 163, 60)              # scrolled 100 down
    assert click_targets.located(fake, targets[0]).box == (5, 172, 163, 30)
    fake.nodes[home]["box"] = (5, 142, 163, 90)              # its heading grew
    assert click_targets.located(fake, targets[0]).box is None


def test_a_closed_dropdowns_options_over_places_dont_keep_its_heading():
    """Dolphin says its closed filter dropdown's options are showing, wider
    than Places and over Home's heading: Home kept it, and "click Home"
    hit the line between the heading and Home."""
    fake = FakeWindow()
    for n, name in enumerate(["Plain Text", "Glob Pattern", "Regular Expression"]):
        fake.add(LIST_ITEM, name, ["Toggle"], box=(0, 30 * n, 640, 30))
    fake.add(LIST_ITEM, "Home", ["Toggle"], box=(5, 42, 163, 60))
    fake.add(LIST_ITEM, "Desktop", ["Toggle"], box=(5, 102, 163, 30))
    fake.add(LIST_ITEM, "Documents", ["Toggle"], box=(5, 132, 163, 30))
    home = [t for t in _collect(fake) if t.name == "Home"]
    assert [t.box for t in home] == [(5, 72, 163, 30)]


@pytest.mark.parametrize("dropdown_states, found", [
    (1 << 9, []),                                   # expandable: closed
    (1 << 9 | 1 << 10, ["Plain Text", "Regular Expression"]),     # expanded: open
    (0, ["Plain Text", "Regular Expression"]),      # says neither: taken as open
])
def test_a_closed_dropdowns_options_are_not_targets(dropdown_states, found):
    """Dolphin says its closed filter dropdown's options are showing, so
    "show numbers" numbered them over its toolbar and "click plain text"
    picked one nobody could see. Qt says only on the dropdown whether it's
    open (checked in the KDE VM)."""
    fake = FakeWindow(collection=False)
    dropdown = fake.add(COMBO_BOX, "Glob Pattern")
    fake.nodes[dropdown]["states"] = dropdown_states
    options = fake.add(LIST, "", parent=dropdown)
    for name in ("Plain Text", "Regular Expression"):
        fake.add(LIST_ITEM, name, ["Toggle"], parent=options)
    assert [t.name for t in _collect(fake) if t.kind == "entry"] == found


def test_a_tall_entry_with_another_starting_inside_it_keeps_its_box():
    """Two entries of a list told overlapping hold no heading between them:
    cut, the first was clicked on the second's row."""
    fake = FakeWindow()
    for inside in [(5, 72, 163, 30), (80, 80, 200, 30), (0, 80, 100, 30)]:
        fake = FakeWindow()
        fake.add(LIST_ITEM, "Home", ["Toggle"], box=(5, 42, 163, 60))
        fake.add(LIST_ITEM, "Desktop", ["Toggle"], box=(5, 102, 163, 30))
        fake.add(LIST_ITEM, "Documents", ["Toggle"], box=(5, 132, 163, 30))
        fake.add(LIST_ITEM, "Music", ["Toggle"], box=inside)
        assert [t.box for t in _collect(fake)][0] == (5, 42, 163, 60), inside


def test_targets_found_are_kept_when_headings_cant_be_looked_for(monkeypatch):
    """The look for headings asks the bus again: out of time, or with an
    entry gone meanwhile, "click Save" found already was typed as words."""
    fake = FakeWindow()
    fake.add(BUTTON, "Save", ["click"])
    home = fake.add(LIST_ITEM, "Home", ["Toggle"], box=(5, 42, 163, 60))
    fake.add(LIST_ITEM, "Desktop", ["Toggle"], box=(5, 102, 163, 30))
    fake.add(LIST_ITEM, "Documents", ["Toggle"], box=(5, 132, 163, 30))

    found = click_targets._target
    calls = []

    def found_then_gone(asker, node, lists, holders):
        target = found(asker, node, lists, holders)
        calls.append(node)
        if len(calls) == 3:     # Home closes before it's asked about its heading
            fake.nodes[home]["closed"] = True
        return target
    monkeypatch.setattr(click_targets, "_target", found_then_gone)
    assert [t.name for t in _collect(fake)] == [
        "Save", "Home", "Desktop", "Documents"]


def test_places_is_reached_past_a_big_folders_files_out_of_sight():
    """Dolphin says every file of a folder is showing, those scrolled out of
    sight too: in a big one they filled the targets' limit, Places came
    after it, and "click Home" typed the words."""
    fake = FakeWindow()
    for n in range(click_targets.MAX_TARGETS + 50):
        fake.add(LIST_ITEM, f"file {n}", ["Toggle"], box=(180, 60 + 30 * n, 600, 30))
    fake.add(LIST_ITEM, "Home", ["Toggle"], box=(5, 72, 163, 30))
    names = [t.name for t in _collect(fake)]
    # The files in the window, the one half in it at its bottom edge too,
    # and Home, then as many of the rest as there's room for.
    in_window = (600 - 60 + 29) // 30
    assert names[:in_window + 1] == [f"file {n}" for n in range(in_window)] + ["Home"]
    assert len(names) == click_targets.MAX_TARGETS


def test_a_dropdowns_options_past_a_small_windows_edge_are_kept():
    """A Qt dropdown's list hangs below its window, told in the window's
    own coordinates."""
    fake = FakeWindow()
    fake.add(LIST_ITEM, "Monospace", ["Toggle"], box=(20, 590, 200, 30))
    fake.add(LIST_ITEM, "Serif", ["Toggle"], box=(20, 620, 200, 30))
    assert [t.name for t in _collect(fake)] == ["Monospace", "Serif"]


def test_an_open_folder_of_a_tree_keeps_its_box():
    """An open folder's box holds its subfolders below its own row: cut to
    its bottom, "click src" clicked its last subfolder. Some trees (a web
    page's) don't give those as targets, and nothing else tells."""
    fake = FakeWindow()
    fake.add(TREE_ITEM, "src", ["Toggle"], box=(5, 0, 200, 60))
    fake.add(TREE_ITEM, "tests", ["Toggle"], box=(5, 60, 200, 30))
    assert [t.box for t in _collect(fake)] == [
        (5, 0, 200, 60), (5, 60, 200, 30)]


def test_a_row_half_scrolled_off_doesnt_cut_the_rest():
    """A row told as only the part that shows, at the window's bottom edge
    or a list's: taken for the height of a row, it cut every whole one, and
    a click on the one above it went to it."""
    fake = FakeWindow()
    fake.add(LIST_ITEM, "Music", ["Toggle"], box=(5, 540, 163, 30))
    fake.add(LIST_ITEM, "Videos", ["Toggle"], box=(5, 570, 163, 40))
    fake.add(LIST_ITEM, "Pictures", ["Toggle"], box=(300, 100, 163, 30))
    fake.add(LIST_ITEM, "Trash", ["Toggle"], box=(300, 130, 163, 1))
    assert [t.box for t in _collect(fake)] == [
        (5, 540, 163, 30), (5, 570, 163, 40), (300, 100, 163, 30), (300, 130, 163, 1)]


def test_a_web_pages_list_items_and_table_cells_arent_numbered():
    """Every <li> and <td> of a page said it was an entry: they filled the
    numbers, and "click Price" tied with a table cell. A list that selects
    its entries (a file manager's) says so; a page's lists and tables don't."""
    fake = FakeWindow()
    fake.selection = False
    fake.add(LIST_ITEM, "Home")
    fake.add(TABLE_CELL, "Price")
    fake.add(BUTTON, "Price", ["press"])
    assert _found(fake) == [("Price", "button", 0)]
    asked = [node for node, method, _ in fake.calls if method == "GetInterfaces"]
    assert asked == [fake.window]          # each list asked once


def _dolphin_in_plasma_5(fake):
    """*fake* as Dolphin in Plasma 5 (Qt 5): no Selection or Collection
    interface, boxes in screen coordinates, and its grid telling no
    parent; the grid's path. It's in the window, which stands for the
    widget holding it."""
    fake.selection, fake.collection = False, False
    fake.toolkit_name, fake.name_of_app = "Qt", "dolphin"
    fake.add(LIST_ITEM, "Home", ["Toggle"], box=(2, -169, 516, 394))     # Places
    grid = fake.add(TABLE, "", box=(523, 172, 497, 455))
    fake.nodes[grid]["parent"] = fake.app
    return grid


def test_dolphins_folders_in_plasma_5_are_typed_to():
    """Its grid has no Selection interface and tells no folder's place, but
    a folder whose name is typed says it's selected."""
    fake = FakeWindow()
    grid = _dolphin_in_plasma_5(fake)
    fake.add(TABLE_CELL, "Recipes", box=(553, 373, 125, 88), parent=grid)
    assert ([(t.name, t.typed_in, t.box) for t in _collect(fake)]
            == [("Recipes", fake.window, None)])


def test_another_qt_5_apps_table_cells_arent_typed_to():
    """A letter typed in a spreadsheet's table starts editing a cell."""
    fake = FakeWindow()
    grid = _dolphin_in_plasma_5(fake)
    fake.name_of_app = "calligrasheets"
    fake.add(TABLE_CELL, "Total", parent=grid)
    assert _found(fake) == []


def test_what_cant_be_pressed_or_has_no_room_is_left_out():
    fake = FakeWindow()
    fake.add(BUTTON, "Hidden menu item", ["click"], box=(0, 0, 0, 0))
    fake.add(BUTTON, "No action")
    assert _found(fake) == []


def test_a_window_without_the_collection_interface_is_walked():
    fake = FakeWindow(collection=False)
    fake.add(BUTTON, "Save", ["Press"])
    fake.add(BUTTON, "Offscreen", ["Press"], showing=False)
    assert _found(fake) == [("Save", "button", 0)]


def _timed_out():
    return GLib.Error.new_literal(Gio.io_error_quark(), "Timeout was reached",
                                  Gio.IOErrorEnum.TIMED_OUT)


class FakeBus:
    """*fake*, a FakeWindow, behind the D-Bus connection atspi_helper's own
    Asker calls: a question about the whole window (GetMatches) answers in
    *matches_ms*, and times out when given less; *calls* has each method."""

    def __init__(self, fake, matches_ms):
        self.fake, self.matches_ms, self.calls = fake, matches_ms, []

    def call_sync(self, name, path, interface, method, args, reply_type, flags, timeout_ms,
                  cancellable):
        node = (name, path)
        self.calls.append(method)
        if method == "GetMatches" and timeout_ms < self.matches_ms:
            raise _timed_out()
        if method == "GetChildren":
            reply = (self.fake.children(node),)
        elif method == "GetState":
            reply = ([self.fake.states(node), 0],)
        else:
            reply = self.fake.call(node, interface, method, args)
        return SimpleNamespace(unpack=lambda: reply)


def test_a_big_web_page_is_asked_once_with_the_time_left():
    """Asking a whole Firefox or Chrome page what's in it takes a few tenths
    of a second: cut at a tenth, the page was walked instead, the walk ran
    out of time, and "click" and "show numbers" found nothing at all."""
    fake = FakeWindow()
    fake.add(BUTTON, "Save", ["click"])
    bus = FakeBus(fake, matches_ms=400)
    asker = atspi_helper.Asker(bus, time.monotonic() + click_by_name.LOOK_S)
    assert [t.name for t in click_targets.collect(asker, fake.window, None)] == ["Save"]
    assert "GetChildren" not in bus.calls


def test_a_page_that_doesnt_answer_in_time_isnt_walked_too():
    """Walking the same slow page would only take longer."""
    fake = FakeWindow()
    fake.add(BUTTON, "Save", ["click"])
    bus = FakeBus(fake, matches_ms=10_000)
    asker = atspi_helper.Asker(bus, time.monotonic() + 0.05)
    with pytest.raises(GLib.Error):
        click_targets.collect(asker, fake.window, None)
    assert "GetChildren" not in bus.calls


def test_a_page_too_big_to_read_in_time_still_gives_what_was_found(monkeypatch):
    fake = FakeWindow()
    fake.add(BUTTON, "Save", ["click"])
    late = fake.add(BUTTON, "Open", ["click"])
    answer = fake.call

    def out_of_time_at_open(node, interface, method, args=None, slow=False):
        if node == late:
            raise atspi_helper.OutOfTime
        return answer(node, interface, method, args)
    monkeypatch.setattr(fake, "call", out_of_time_at_open)
    assert _found(fake) == [("Save", "button", 0)]


def test_a_widget_closing_while_the_window_is_walked_leaves_out_only_it(monkeypatch):
    fake = FakeWindow(collection=False)
    closing = fake.add(BUTTON, "Gone", ["Press"])
    fake.add(BUTTON, "Save", ["Press"])
    states = fake.states

    def closed(node):
        if node == closing:
            raise GLib.Error("org.freedesktop.DBus.Error.UnknownObject")
        return states(node)
    monkeypatch.setattr(fake, "states", closed)
    assert _found(fake) == [("Save", "button", 0)]


# --- clicking ------------------------------------------------------------------------------

@pytest.fixture
def window(monkeypatch):
    """A fake window the focus is in; what was pressed, numbered and said."""
    fake = FakeWindow()
    seen = dict(numbered=[], said=[], keys=[], beeps=[])
    monkeypatch.setattr(atspi_helper, "on_bus", lambda what, budget, work: work(fake))
    monkeypatch.setattr(focused_window, "look", lambda *a: KATE)
    monkeypatch.setattr("tuxtalk.desktop.compositor_focus.window_pid", lambda window_id: None)
    monkeypatch.setattr(gtk_loop, "call", lambda fn, *a: fn(*a))
    monkeypatch.setattr(click_numbers, "show",
                        lambda targets, size, where, found_in: seen["numbered"].append(
                            ([t.name for t in targets], size, where)) or True)
    monkeypatch.setattr(click_by_name, "say", lambda kind, beeps_on, **k: seen["said"].append(kind))
    monkeypatch.setattr(notices, "edit_problem", lambda kind, beeps_on: seen["said"].append(kind))
    monkeypatch.setattr(click_by_name, "_watch_focus", lambda where, shown: None)
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda on, *tone: seen["beeps"].append(tone))

    class Keys:
        def press_keys(self, chords, **k):
            seen["keys"].append(chords)
            return True

        def type_text(self, text):
            seen["keys"].append(text)
            fake.on_typed(text)
            return True
    fake.on_typed = lambda text: None
    monkeypatch.setattr(output_backends, "output_backend", lambda: Keys())
    monkeypatch.setattr(keyboard_output, "send_only_into", lambda where, send: send())
    fake.seen = seen
    return fake


def _pressed(fake):
    return [(node, method, args) for node, method, args in fake.calls
            if method in ("DoAction", "SelectChild")]


def test_click_and_a_name_presses_the_one_called_that(window):
    save = window.add(BUTTON, "Save", ["click"])
    window.add(BUTTON, "Save As…", ["click"])
    assert click_by_name.act(ClickRequest(name="save"), beeps_on=True) is True
    assert _pressed(window) == [(save, "DoAction", (0,))]


def test_firefoxs_toolbar_buttons_are_found_though_it_lists_their_actions_as_semicolons(
        window, monkeypatch):
    """Firefox answers GetActions with ";;" for every name and "press" only
    when asked one at a time: "click new tab" found nothing in its toolbar."""
    new_tab = window.add(BUTTON, "New Tab", ["press"])
    answer = window.call

    def firefox(node, interface, method, args=None, slow=False):
        if method == "GetActions":
            window.calls.append((node, method, None))
            return ([(";;", ";;", ";;") for _ in window.nodes[node]["actions"]],)
        if method == "GetName":
            window.calls.append((node, method, args.unpack()))
            return (window.nodes[node]["actions"][args.unpack()[0]],)
        return answer(node, interface, method, args)
    monkeypatch.setattr(window, "call", firefox)
    assert click_by_name.act(ClickRequest(name="new tab"), beeps_on=True) is True
    assert _pressed(window) == [(new_tab, "DoAction", (0,))]


def test_firefoxs_menu_bar_menus_are_found(window, monkeypatch):
    """Its menus' GetActions name their key binding ("<Alt>F;"): File, Edit
    and the rest got no number."""
    file_menu = window.add(MENU, "File", ["click"])
    answer = window.call

    def firefox(node, interface, method, args=None, slow=False):
        if method == "GetActions":
            return ([("<Alt>F;", "<Alt>F;", "<Alt>F;") for _ in window.nodes[node]["actions"]],)
        if method == "GetName":
            window.calls.append((node, method, args.unpack()))
            return (window.nodes[node]["actions"][args.unpack()[0]],)
        return answer(node, interface, method, args)
    monkeypatch.setattr(window, "call", firefox)
    assert click_by_name.act(ClickRequest(name="file"), beeps_on=True) is True
    assert _pressed(window) == [(file_menu, "DoAction", (0,))]


def test_a_button_that_opens_a_dialog_is_clicked_though_it_answers_late(window, monkeypatch):
    """Kate's Save answers only once its file dialog closes: the dialog was
    open and "couldn't click Save" was said over it."""
    from gi.repository import Gio
    save = window.add(BUTTON, "Save", ["click"])
    answer = window.call

    def busy_with_its_dialog(node, interface, method, args=None, slow=False):
        if method == "DoAction":
            window.calls.append((node, method, args.unpack()))
            raise GLib.Error.new_literal(Gio.io_error_quark(), "Timeout was reached",
                                         Gio.IOErrorEnum.TIMED_OUT)
        return answer(node, interface, method, args)
    monkeypatch.setattr(window, "call", busy_with_its_dialog)
    assert click_by_name.act(ClickRequest(name="save"), beeps_on=True) is True
    assert _pressed(window) == [(save, "DoAction", (0,))] and window.seen["said"] == []


def test_a_button_the_app_refuses_to_press_says_so(window, monkeypatch):
    window.add(BUTTON, "Save", ["click"])
    answer = window.call

    def refused(node, interface, method, args=None, slow=False):
        if method == "DoAction":
            raise GLib.Error("org.a11y.atspi.Error: no such action")
        return answer(node, interface, method, args)
    monkeypatch.setattr(window, "call", refused)
    # As on_bus does: an error from the bus is no answer.
    monkeypatch.setattr(atspi_helper, "on_bus",
                        lambda what, budget, work: _answer_or_none(work, window))
    assert click_by_name.act(ClickRequest(name="save"), beeps_on=True) is False
    assert window.seen["said"] == ["not_clicked"]


def _answer_or_none(work, fake):
    """atspi_helper.on_bus's answer: an error, or no answer in time, is none."""
    try:
        return work(fake)
    except (GLib.Error, atspi_helper.OutOfTime):
        return None


def test_a_folder_is_clicked_on_its_middle_with_the_grids_checked_pointer(window, monkeypatch):
    """Neither Dolphin's nor GNOME Files' entries have an action that opens
    them, nor take the focus themselves."""
    from tuxtalk.pointer import mouse_grid
    clicked = []
    window.add(TABLE_CELL, "Documents. Folder", ["listitem.scroll-to"])
    monkeypatch.setattr(click_numbers, "middle", lambda target, size, where: (300, 200))
    monkeypatch.setattr(mouse_grid, "click_at",
                        lambda spot, beeps_on, wanted: clicked.append(spot) or True)
    assert click_by_name.act(ClickRequest(name="documents"), beeps_on=True) is True
    assert clicked == [(300, 200)] and _pressed(window) == []


def test_where_the_pointer_cant_be_checked_a_folder_is_selected_and_enter_pressed(
        window, monkeypatch):
    """X without compositing: the grid's windows can't be put up to see
    where the pointer lands."""
    from tuxtalk.pointer import mouse_grid
    monkeypatch.setattr(click_numbers, "middle", lambda target, size, where: (300, 200))
    monkeypatch.setattr(mouse_grid, "click_at", lambda spot, beeps_on, wanted: None)
    window.add(TABLE_CELL, "Documents. Folder", ["listitem.scroll-to"])
    assert click_by_name.act(ClickRequest(name="documents"), beeps_on=True) is True
    assert _pressed(window) == [(window.window, "SelectChild", (0,))]
    assert window.seen["keys"] == [[((), "ENTER")]]


def test_where_a_folders_spot_isnt_known_it_is_selected_and_enter_pressed(window, monkeypatch):
    """Where the desktop doesn't say where the window is, or the entry
    doesn't say where it is in it, there's no spot to click: its list,
    given the focus, selects the entry, and Enter opens it."""
    monkeypatch.setattr(click_numbers, "middle", lambda target, size, where: None)
    window.add(TABLE_CELL, "Music. Folder", ["listitem.scroll-to"])
    window.add(TABLE_CELL, "Documents. Folder", ["listitem.scroll-to"])
    assert click_by_name.act(ClickRequest(name="documents"), beeps_on=True) is True
    assert _pressed(window) == [(window.window, "SelectChild", (1,))]
    assert (window.window, "GrabFocus", None) in window.calls
    assert window.seen["keys"] == [[((), "ENTER")]]


@pytest.mark.parametrize("toolkit, has_the_keyboard", [("GTK", True), ("gtk", True),
                                                       ("Qt", False)])
def test_a_qt_entry_saying_its_focused_isnt_taken_for_the_keyboard(window, monkeypatch,
                                                                    toolkit, has_the_keyboard):
    """Qt says its current item is focused whether its list has the
    keyboard or not: Enter went to whatever else had it. GTK 4 says its
    toolkit is "GTK", GTK 3 "gtk": a GTK 3 file manager's folder was never
    opened."""
    monkeypatch.setattr(click_numbers, "middle", lambda target, size, where: None)
    window.takes_focus, window.toolkit_name = False, toolkit
    entry = window.add(TABLE_CELL, "Documents. Folder", ["Toggle"])
    window.focused.add(entry)
    assert click_by_name.act(ClickRequest(name="documents"), beeps_on=True) is has_the_keyboard
    assert window.seen["keys"] == ([[((), "ENTER")]] if has_the_keyboard else [])


@pytest.mark.parametrize("has_the_keyboard", [True, False])
def test_enter_goes_to_a_selected_folder_only_where_its_list_has_the_keyboard(
        window, monkeypatch, has_the_keyboard):
    """A list that won't take the focus may not have it: Enter would then
    press whatever has it, another window's button even."""
    monkeypatch.setattr(click_numbers, "middle", lambda target, size, where: None)
    window.takes_focus = False
    if has_the_keyboard:
        window.focused.add(window.window)       # GNOME Files: its view has it already
    window.add(TABLE_CELL, "Documents. Folder", ["listitem.scroll-to"])
    assert click_by_name.act(ClickRequest(name="documents"), beeps_on=True) is has_the_keyboard
    assert window.seen["keys"] == ([[((), "ENTER")]] if has_the_keyboard else [])
    assert window.seen["said"] == ([] if has_the_keyboard else ["not_clicked"])


def _recipes_in_dolphin_in_plasma_5(window, monkeypatch, selects=True):
    """Recipes in its grid, which has the keyboard; selected once its name
    is typed where *selects*. Its path."""
    monkeypatch.setattr(click_by_name, "SELECTED_WITHIN_S", 0)
    recipes = window.add(TABLE_CELL, "Recipes", parent=_dolphin_in_plasma_5(window))
    window.focused.add(window.window)
    if selects:
        window.on_typed = lambda text: window.nodes[recipes].update(states=SELECTED)
    return recipes


def test_in_dolphin_in_plasma_5_a_folder_is_typed_to_then_opened(window, monkeypatch):
    _recipes_in_dolphin_in_plasma_5(window, monkeypatch)
    assert click_by_name.act(ClickRequest(name="recipes"), beeps_on=True) is True
    assert window.seen["keys"] == ["Recipes", [((), "ENTER")]]
    assert _pressed(window) == [] and window.seen["said"] == []


def test_a_typed_name_that_selected_nothing_opens_nothing(window, monkeypatch):
    """A name the grid's type-ahead didn't find: Enter would open the
    folder selected before."""
    _recipes_in_dolphin_in_plasma_5(window, monkeypatch, selects=False)
    assert click_by_name.act(ClickRequest(name="recipes"), beeps_on=True) is False
    assert window.seen["keys"] == ["Recipes"] and window.seen["said"] == ["not_clicked"]


def test_no_name_is_typed_while_another_part_of_the_window_has_the_keyboard(window,
                                                                              monkeypatch):
    """The location bar, Places or the terminal panel: the name would go
    there, and Enter open or run it. Recipes saying it's focused and
    selected tells nothing: Qt's entries say so whatever has the keyboard."""
    recipes = _recipes_in_dolphin_in_plasma_5(window, monkeypatch)
    window.focused.discard(window.window)
    window.focused.add(recipes)
    window.nodes[recipes]["states"] = SELECTED
    assert click_by_name.act(ClickRequest(name="recipes"), beeps_on=True) is False
    assert window.seen["keys"] == [] and window.seen["said"] == ["not_clicked"]


def test_a_folder_selected_already_is_opened_without_typing_its_name(window, monkeypatch):
    """A search typed in the grid starts at the entry after the current one:
    "Photos" typed with Photos selected opened "Photos 2024"."""
    recipes = _recipes_in_dolphin_in_plasma_5(window, monkeypatch)
    window.nodes[recipes]["states"] = SELECTED
    assert click_by_name.act(ClickRequest(name="recipes"), beeps_on=True) is True
    assert window.seen["keys"] == [[((), "ENTER")]]


def test_a_folder_selected_with_others_is_left_alone(window, monkeypatch):
    """Enter opens every entry selected, and typing the name would go on to
    the next one that starts the same."""
    recipes = _recipes_in_dolphin_in_plasma_5(window, monkeypatch)
    window.nodes[recipes]["states"] = SELECTED
    photos = window.add(TABLE_CELL, "Photos", parent=window.nodes[recipes]["parent"])
    window.nodes[photos]["states"] = SELECTED
    assert click_by_name.act(ClickRequest(name="recipes"), beeps_on=True) is False
    assert window.seen["keys"] == [] and window.seen["said"] == ["not_clicked"]


def test_a_folder_typed_to_with_another_still_selected_is_left_alone(window, monkeypatch):
    recipes = _recipes_in_dolphin_in_plasma_5(window, monkeypatch)
    photos = window.add(TABLE_CELL, "Photos", parent=window.nodes[recipes]["parent"])
    window.nodes[photos]["states"] = SELECTED
    assert click_by_name.act(ClickRequest(name="recipes"), beeps_on=True) is False
    assert window.seen["keys"] == ["Recipes"] and window.seen["said"] == ["not_clicked"]


def test_a_folder_in_a_list_too_long_to_ask_through_is_left_alone(window, monkeypatch):
    """Whether another entry is selected too can't be told in time."""
    recipes = _recipes_in_dolphin_in_plasma_5(window, monkeypatch)
    window.nodes[recipes]["states"] = SELECTED
    window.add(TABLE_CELL, "Photos", parent=window.nodes[recipes]["parent"])
    monkeypatch.setattr(click_targets, "MAX_TARGETS", 1)
    assert click_by_name.act(ClickRequest(name="recipes"), beeps_on=True) is False
    assert window.seen["keys"] == [] and window.seen["said"] == ["not_clicked"]


def test_no_enter_once_the_folder_typed_to_is_no_longer_selected(window, monkeypatch):
    """A refresh of the folder, say, after it said it was selected: Enter
    would open whatever else the grid has then."""
    _recipes_in_dolphin_in_plasma_5(window, monkeypatch, selects=False)
    monkeypatch.setattr(click_by_name, "_selected_soon", lambda target: True)
    assert click_by_name.act(ClickRequest(name="recipes"), beeps_on=True) is False
    assert window.seen["keys"] == ["Recipes"] and window.seen["said"] == ["not_clicked"]


def test_no_enter_once_the_folder_typed_to_lost_its_selection_while_the_rest_were_asked(
        window, monkeypatch):
    """The entries are asked one by one: Recipes asked first, while the
    rest were asked a refresh could take its selection."""
    recipes = _recipes_in_dolphin_in_plasma_5(window, monkeypatch)
    photos = window.add(TABLE_CELL, "Photos", parent=window.nodes[recipes]["parent"])
    states = window.states

    def refreshed_once_photos_is_asked(node):
        if node == photos and window.seen["keys"]:
            window.nodes[recipes]["states"] = 0
        return states(node)
    monkeypatch.setattr(window, "states", refreshed_once_photos_is_asked)
    assert click_by_name.act(ClickRequest(name="recipes"), beeps_on=True) is False
    assert window.seen["keys"] == ["Recipes"] and window.seen["said"] == ["not_clicked"]


def test_no_enter_once_the_grid_lost_the_keyboard_while_its_name_was_typed(window,
                                                                            monkeypatch):
    """A click into the terminal panel meanwhile: Enter would run what's there."""
    recipes = _recipes_in_dolphin_in_plasma_5(window, monkeypatch)

    def typed_then_clicked_away(text):
        window.nodes[recipes].update(states=SELECTED)
        window.focused.discard(window.window)
    window.on_typed = typed_then_clicked_away
    assert click_by_name.act(ClickRequest(name="recipes"), beeps_on=True) is False
    assert window.seen["keys"] == ["Recipes"] and window.seen["said"] == ["not_clicked"]


@pytest.mark.parametrize("name, said", [("Фото", "фото"), ("Recipes\nold", "recipes old")])
def test_a_name_that_cant_go_in_as_its_own_keys_is_not_typed(window, monkeypatch, name, said):
    """A character with no key on the layout would be pasted, and in the grid
    a paste makes a file of what was copied; a line break in a file's name
    would be Enter."""
    monkeypatch.setattr(keyboard_layout, "active_layout", lambda: keyboard_layout.US)
    monkeypatch.setattr(click_by_name, "SELECTED_WITHIN_S", 0)
    window.add(TABLE_CELL, name, parent=_dolphin_in_plasma_5(window))
    window.focused.add(window.window)
    assert click_by_name.act(ClickRequest(name=said), beeps_on=True) is False
    assert window.seen["keys"] == [] and window.seen["said"] == ["not_clicked"]


def test_two_things_with_the_name_are_numbered_and_one_is_picked(window, monkeypatch):
    window.add(BUTTON, "Close", ["click"])
    second = window.add(BUTTON, "Close", ["click"])
    assert click_by_name.act(ClickRequest(name="close"), beeps_on=True) is True
    assert _pressed(window) == []
    assert window.seen["numbered"] == [(["Close", "Close"], (0, 0, 800, 600), KATE)]
    targets = _collect(window)
    monkeypatch.setattr(click_numbers, "number",
                        lambda n: (targets[n - 1], KATE, (0, 0, 800, 600), window.window))
    monkeypatch.setattr(click_numbers, "showing", lambda: True)
    monkeypatch.setattr(click_numbers, "hide", lambda: None)
    assert click_by_name.act(ClickRequest(number=2), beeps_on=True) is True
    assert _pressed(window)[-1] == (second, "DoAction", (0,))


def _numbers_up(window, monkeypatch):
    """The numbers as "show numbers" put them up in *window*."""
    targets = _collect(window)
    monkeypatch.setattr(click_numbers, "number",
                        lambda n: (targets[n - 1], KATE, (0, 0, 800, 600), window.window))
    monkeypatch.setattr(click_numbers, "showing", lambda: True)
    monkeypatch.setattr(click_numbers, "hide", lambda: None)


@pytest.mark.parametrize("request_", [ClickRequest(name="save"), ClickRequest(number=1)])
def test_a_click_by_name_forgets_the_last_dictation_for_undo(window, monkeypatch, request_):
    """Dictated in one browser tab, "click" another tab: "delete last
    sentence" then erased in the other tab's document."""
    window.add(BUTTON, "Save", ["click"])
    _numbers_up(window, monkeypatch)
    monkeypatch.setattr(rs.state, "last_inserted_text", "Hello there.")
    assert click_by_name.act(request_, beeps_on=True) is True
    assert rs.state.last_inserted_text == ""


@pytest.mark.parametrize("request_, looks", [(ClickRequest(name="save"), [KATE, DOLPHIN]),
                                             (ClickRequest(number=1), [DOLPHIN])])
def test_nothing_is_pressed_once_another_window_has_the_focus(window, monkeypatch, request_,
                                                              looks):
    """The look can take two seconds; a switch to another app meanwhile
    (or since the numbers went up) must not press anything there."""
    window.add(BUTTON, "Save", ["click"])
    _numbers_up(window, monkeypatch)
    looks = iter(looks)
    monkeypatch.setattr(focused_window, "look", lambda *a: next(looks, DOLPHIN))
    assert click_by_name.act(request_, beeps_on=True) is False
    assert _pressed(window) == [] and window.seen["said"] == ["focus_moved"]


def test_nothing_is_pressed_when_the_focus_moves_while_the_bus_is_asked(window, monkeypatch):
    """The focus is asked about again right before the button is pressed:
    the bus can take seconds after the first check."""
    window.add(BUTTON, "Save", ["click"])
    looks = iter([KATE, KATE])
    monkeypatch.setattr(focused_window, "look", lambda *a: next(looks, DOLPHIN))
    assert click_by_name.act(ClickRequest(name="save"), beeps_on=True) is False
    assert _pressed(window) == [] and window.seen["said"] == ["focus_moved"]
    assert window.seen["beeps"] == []


def _entry_clicked_with_the_pointer(window, monkeypatch, while_placing):
    """A folder clicked on its middle, *while_placing*() run as the spot is
    worked out; what the pointer clicked, as mouse_grid.click_at does: only
    where *wanted*() still says so right before the press."""
    from tuxtalk.pointer import mouse_grid
    clicked = []

    def middle(target, size, where):
        while_placing()
        return (300, 200)

    def click_at(spot, beeps_on, wanted):
        if not wanted():
            return False
        clicked.append(spot)
        return True
    window.add(TABLE_CELL, "Documents. Folder", ["listitem.scroll-to"])
    monkeypatch.setattr(click_numbers, "middle", middle)
    monkeypatch.setattr(mouse_grid, "click_at", click_at)
    return clicked


def test_a_folder_isnt_clicked_when_the_focus_moves_while_its_spot_is_worked_out(
        window, monkeypatch):
    """Its spot comes from the window with the focus: an Alt+Tab then
    clicked the same place in another app."""
    clicked = _entry_clicked_with_the_pointer(
        window, monkeypatch,
        lambda: monkeypatch.setattr(focused_window, "look", lambda *a: DOLPHIN))
    assert click_by_name.act(ClickRequest(name="documents"), beeps_on=True) is False
    assert clicked == [] and window.seen["said"] == ["focus_moved"]


def _numbered_folder_moved(window, monkeypatch, box):
    """A folder numbered, then scrolled to *box* and its window resized
    (the app counting half the screen's pixels); what the pointer clicked."""
    from tuxtalk.pointer import mouse_grid
    from tuxtalk.desktop import window_geometry
    clicked = []
    folder = window.add(TABLE_CELL, "Documents. Folder", ["listitem.scroll-to"])
    monkeypatch.setattr(mouse_grid, "click_at",
                        lambda spot, beeps_on, wanted: clicked.append(spot) or True)
    monkeypatch.setattr(window_geometry, "frame_of",
                        lambda where: window_geometry.Rect(0, 0, 800, 600))
    _numbers_up(window, monkeypatch)
    window.nodes[folder]["box"] = box
    window.nodes[window.window]["box"] = (0, 0, 400, 300)
    return clicked


def test_a_numbered_folder_is_clicked_where_it_is_now(window, monkeypatch):
    """The numbers stay up half a minute: after a scroll the folder was
    clicked where it had been, and after a resize at the old scale."""
    clicked = _numbered_folder_moved(window, monkeypatch, (10, 120, 80, 30))
    assert click_by_name.act(ClickRequest(number=1), beeps_on=True) is True
    assert clicked == [(100, 270)]


def test_a_folder_whose_middle_is_outside_its_window_is_selected_not_clicked(window,
                                                                              monkeypatch):
    """Scrolled half off the window, or read just before it shrank: its
    middle is over whatever is past the window's edge, and the pointer
    clicked that."""
    clicked = _numbered_folder_moved(window, monkeypatch, (10, 290, 80, 30))
    assert click_by_name.act(ClickRequest(number=1), beeps_on=True) is True
    assert clicked == []
    assert _pressed(window) == [(window.window, "SelectChild", (0,))]
    assert window.seen["keys"] == [[((), "ENTER")]]


def test_a_folder_isnt_clicked_when_the_focus_cant_be_told_right_before_the_click(
        window, monkeypatch):
    """The last look timed out (the tray slow to answer): that isn't "the
    same window", as another window under the pointer would get the click."""
    looks = iter([KATE, KATE, KATE])
    monkeypatch.setattr(focused_window, "look", lambda *a: next(looks, (None, None)))
    monkeypatch.setattr(click_by_name, "say_focus_unknown",
                        lambda beeps_on: window.seen["said"].append("focus_unknown"))
    clicked = _entry_clicked_with_the_pointer(window, monkeypatch, lambda: None)
    assert click_by_name.act(ClickRequest(name="documents"), beeps_on=True) is False
    assert clicked == [] and window.seen["said"] == ["focus_unknown"]


def test_a_folder_isnt_clicked_when_another_window_had_the_focus_as_its_frame_was_read(
        window, monkeypatch):
    """An Alt+Tab and back while the spot was worked out: the frame read was
    the other window's, and the focus back by the check before the click."""
    from tuxtalk.pointer import mouse_grid
    focus = [KATE]
    monkeypatch.setattr(focused_window, "look", lambda *a: focus[0])
    _entry_clicked_with_the_pointer(window, monkeypatch, lambda: focus.__setitem__(0, DOLPHIN))
    clicked = []

    def click_at(spot, beeps_on, wanted):
        focus[0] = KATE                     # back by the time the pointer is placed
        if wanted():
            clicked.append(spot)
        return bool(clicked)
    monkeypatch.setattr(mouse_grid, "click_at", click_at)
    assert click_by_name.act(ClickRequest(name="documents"), beeps_on=True) is False
    assert clicked == [] and window.seen["said"] == ["focus_moved"]


# Kate's second window, as the compositor tells it.
KATE_2 = ("kate", ("compositor", 9))


def _focus_away_while_looking(window, monkeypatch, away, away_window):
    """An Alt+Tab to *away* (a look; its window on the bus *away_window*)
    right after the first look, and back to Kate once a window has been
    looked through. The bus calls an app's window active only while it's
    that app's turn."""
    focus = [KATE]

    def look(*a):
        now = focus[0]
        if now == KATE and not looks:
            focus[0] = away
        looks.append(now)
        return now
    looks = []
    monkeypatch.setattr(focused_window, "look", look)

    def active(app):
        if app is None or app[0] != focus[0][0]:
            return None
        return window.window if focus[0] == KATE else away_window
    window.focus_of = active
    collect = click_targets.collect

    def collect_then_back(asker, found_in, frame):
        found = collect(asker, found_in, frame)
        focus[0] = KATE
        return found
    monkeypatch.setattr(click_targets, "collect", collect_then_back)


def test_nothing_is_pressed_that_was_found_while_another_app_had_the_focus(window, monkeypatch):
    """Dolphin's Save was found, and pressed with the focus back in Kate,
    where every check looked."""
    window.add(BUTTON, "Save", ["click"])
    dolphin = window.add_window()
    dolphins_save = window.add(BUTTON, "Save", ["click"], parent=dolphin)
    _focus_away_while_looking(window, monkeypatch, DOLPHIN, dolphin)
    click_by_name.act(ClickRequest(name="save"), beeps_on=True)
    assert dolphins_save not in [node for node, _method, _args in _pressed(window)]


def test_nothing_is_pressed_that_was_found_in_another_window_of_the_app(window, monkeypatch):
    """Kate's second window had the focus a moment while the window was
    looked through: its Save was pressed, in a window nobody was in."""
    window.add(BUTTON, "Save", ["click"])
    second = window.add_window()
    window.add(BUTTON, "Save", ["click"], parent=second)
    _focus_away_while_looking(window, monkeypatch, KATE_2, second)
    assert click_by_name.act(ClickRequest(name="save"), beeps_on=True) is False
    assert _pressed(window) == [] and window.seen["said"] == ["focus_moved"]


def test_a_numbered_folder_is_placed_by_its_own_window_with_the_focus_away_a_moment(
        window, monkeypatch):
    """The box was read from the window with the focus as the number was
    said: Dolphin's for a moment, and the folder in Kate was clicked at
    Dolphin's scale."""
    clicked = _numbered_folder_moved(window, monkeypatch, (10, 120, 80, 30))
    dolphin = window.add_window(box=(0, 0, 800, 600))
    focus = [KATE]
    window.focus_of = lambda app: window.window if focus[0] == KATE else dolphin
    showing, located = click_targets.showing, click_targets.located
    monkeypatch.setattr(click_targets, "showing",
                        lambda asker, t: focus.__setitem__(0, DOLPHIN) or showing(asker, t))
    monkeypatch.setattr(click_targets, "located",
                        lambda asker, t: focus.__setitem__(0, KATE) or located(asker, t))
    assert click_by_name.act(ClickRequest(number=1), beeps_on=True) is True
    assert clicked == [(100, 270)]


def test_where_windows_cant_be_told_apart_a_folder_is_selected_not_clicked(window,
                                                                          monkeypatch):
    """COSMIC names only the app: nothing could say the pointer's click
    still goes into the window the folder was found in."""
    cosmic_files = ("com.system76.CosmicFiles", None)
    monkeypatch.setattr(focused_window, "look", lambda *a: cosmic_files)
    clicked = _entry_clicked_with_the_pointer(window, monkeypatch, lambda: None)
    assert click_by_name.act(ClickRequest(name="documents"), beeps_on=True) is True
    assert clicked == [] and _pressed(window) == [(window.window, "SelectChild", (0,))]


def test_a_number_whose_target_doesnt_answer_presses_nothing(window, monkeypatch):
    """No answer in time isn't "still there": it was pressed all the same."""
    save = window.add(BUTTON, "Save", ["click"])
    _numbers_up(window, monkeypatch)
    states = window.states

    def save_too_slow(node):
        if node == save:
            raise atspi_helper.OutOfTime
        return states(node)
    monkeypatch.setattr(window, "states", save_too_slow)
    monkeypatch.setattr(atspi_helper, "on_bus",
                        lambda what, budget, work: _answer_or_none(work, window))
    assert click_by_name.act(ClickRequest(number=1), beeps_on=True) is False
    assert _pressed(window) == [] and window.seen["said"] == ["no_number"]


def test_nothing_is_pressed_after_esc(window, monkeypatch):
    window.add(BUTTON, "Save", ["click"])
    monkeypatch.setattr(keyboard_output, "esc_cancelled", lambda: True)
    assert click_by_name.act(ClickRequest(name="save"), beeps_on=True) is False
    assert _pressed(window) == [] and window.seen["said"] == []


@pytest.mark.parametrize("sent, done, said", [(True, True, []), (False, False, ["not_clicked"]),
                                              ("moved", False, ["focus_moved"]),
                                              ("cancelled", False, [])])
def test_enter_on_a_selected_folder_counts_only_when_it_went_in(window, monkeypatch,
                                                                 sent, done, said):
    """Enter refused because the focus moved, or stopped by Esc, isn't a
    click: no ready beep, and a Type at pause recording goes on."""
    monkeypatch.setattr(click_numbers, "middle", lambda target, size, where: None)
    monkeypatch.setattr(keyboard_output, "send_only_into", lambda where, send: sent)
    window.add(TABLE_CELL, "Documents. Folder", ["listitem.scroll-to"])
    assert click_by_name.act(ClickRequest(name="documents"), beeps_on=True) is done
    assert window.seen["said"] == said
    assert bool(window.seen["beeps"]) is done


def test_a_name_that_names_nothing_here_is_typed_as_words(window):
    """"Click here to subscribe." can be dictation too, as "open the door" is."""
    window.add(BUTTON, "Save", ["click"])
    assert click_by_name.act(ClickRequest(name="here to subscribe"), beeps_on=True) is None
    assert _pressed(window) == [] and window.seen["said"] == []


def test_a_window_that_doesnt_say_whats_in_it_types_the_words(window, monkeypatch):
    monkeypatch.setattr(atspi_helper, "on_bus", lambda what, budget, work: None)
    assert click_by_name.act(ClickRequest(name="save"), beeps_on=True) is None


@pytest.mark.parametrize("request_", [ClickRequest(name="save"), NumbersRequest("show")])
def test_where_the_desktop_doesnt_say_which_app_has_the_focus_it_says_so(window, monkeypatch,
                                                                          request_):
    """GNOME without TuxTalk's extension: "click Save" was typed as words,
    and "show numbers" blamed the app for not telling what's in it."""
    told = []
    window.add(BUTTON, "Save", ["click"])
    monkeypatch.setattr(focused_window, "look", lambda *a: (None, None))
    monkeypatch.setattr(click_by_name, "say_focus_unknown", told.append)
    assert click_by_name.act(request_, beeps_on=True) is False
    assert told == [True] and _pressed(window) == [] and window.seen["said"] == []


def test_show_numbers_numbers_everything_that_can_be_clicked(window):
    window.add(BUTTON, "", ["click"])           # no name: a number still reaches it
    window.add(LINK, "Docs", ["jump"])
    assert click_by_name.act(NumbersRequest("show"), beeps_on=True) is True
    assert window.seen["numbered"][0][0] == ["", "Docs"]


def test_show_numbers_with_nothing_to_click_says_so(window):
    assert click_by_name.act(NumbersRequest("show"), beeps_on=True) is False
    assert window.seen["said"] == ["nothing_to_number"]


def test_a_number_not_on_screen_says_so(window, monkeypatch):
    monkeypatch.setattr(click_numbers, "number", lambda n: None)
    assert click_by_name.act(ClickRequest(number=40), beeps_on=True) is False
    assert window.seen["said"] == ["no_number"]


def test_another_dictation_takes_the_numbers_down(monkeypatch):
    from tuxtalk.service import live_settings as live
    from tuxtalk.pointer import mouse_grid
    monkeypatch.setattr(live, "open_apps", True)
    monkeypatch.setattr(live, "voice_navigation", False)
    monkeypatch.setattr(mouse_grid, "showing", lambda: False)
    hidden = []
    monkeypatch.setattr(click_by_name, "showing", lambda: True)
    monkeypatch.setattr(click_by_name, "hide", hidden.append)
    voice_actions.close_pickers_unless_for_them("Thanks for the update.")
    assert hidden == ["another dictation"]
    hidden.clear()
    voice_actions.close_pickers_unless_for_them("Seven.")
    assert hidden == []


def test_literal_and_a_number_types_the_number_while_numbers_show(monkeypatch):
    """As "literal five" does with the mouse grid up: "literal seven" was
    typed as "literal seven"."""
    from tuxtalk.service import live_settings as live
    from tuxtalk.pointer import mouse_grid
    monkeypatch.setattr(live, "open_apps", True)
    monkeypatch.setattr(live, "voice_navigation", False)
    monkeypatch.setattr(mouse_grid, "showing", lambda: False)
    monkeypatch.setattr(click_by_name, "showing", lambda: True)
    assert voice_actions.typed_as_words("Literal seven.") == "seven."


# --- where the numbers go ---------------------------------------------------------------------

def test_a_number_goes_at_its_button_below_the_title_bar(monkeypatch):
    """The desktop gives the window's frame, title bar included; the app
    its own window without it, here at half the scale of the screen."""
    from tuxtalk.desktop import window_geometry
    frame = window_geometry.Rect(100, 50, 1600, 1260)
    monkeypatch.setattr(window_geometry, "frame_of", lambda where: frame)
    save = click_targets.Target("Save", "button", (":a", "/1"), 0, (10, 20, 80, 30))
    unknown = click_targets.Target("Open", "button", (":a", "/2"), 0, None)
    assert click_numbers._spots([save, unknown], (0, 0, 800, 600), KATE) == [
        (120, 50 + 60 + 40), None]
    assert click_numbers.middle(save, (0, 0, 800, 600), KATE) == (100 + 50 * 2, 50 + 60 + 35 * 2)
    assert click_numbers.middle(unknown, (0, 0, 800, 600), KATE) is None


@pytest.fixture
def frame_told(monkeypatch):
    """The tray tells nothing; the compositor's one answer tells the
    focused window's frame and id, set by the test; GDK lists one monitor."""
    from tuxtalk.desktop import compositor_focus, window_geometry
    told = {}
    monkeypatch.setattr(window_geometry, "_reported", lambda: None)
    monkeypatch.setattr(compositor_focus, "focused_frame", lambda: told.get("frame"))
    monkeypatch.setattr(window_geometry, "_x11_active_frame", lambda: None)
    monkeypatch.setattr(window_geometry, "screen_monitors", lambda: [])
    return told


def test_a_spot_is_only_worked_out_from_a_frame_told_as_the_windows_own(frame_told):
    """An Alt+Tab to Dolphin and back while the spot was worked out: the
    frame read was Dolphin's, the focus back in Kate by every check, and
    the folder in Kate was clicked at Dolphin's place."""
    from tuxtalk.desktop import window_geometry
    frame_told["frame"] = (window_geometry.Rect(100, 50, 800, 600), 8)     # Dolphin's
    assert click_numbers.middle(SAVE, (0, 0, 800, 600), KATE) is None
    frame_told["frame"] = (window_geometry.Rect(100, 50, 800, 600), 7)     # Kate's
    assert click_numbers.middle(SAVE, (0, 0, 800, 600), KATE) == (150, 85)


def test_numbers_go_up_only_by_the_windows_own_frame(frame_told):
    """A quick switch to Dolphin as the labels were placed put them by
    Dolphin's frame, beside other controls than their numbers'."""
    from tuxtalk.desktop import window_geometry
    frame_told["frame"] = (window_geometry.Rect(100, 50, 800, 600), 8)     # Dolphin's
    assert click_numbers._spots([SAVE], (0, 0, 800, 600), KATE) == [None]
    frame_told["frame"] = (window_geometry.Rect(100, 50, 800, 600), 7)     # Kate's
    assert click_numbers._spots([SAVE], (0, 0, 800, 600), KATE) != [None]


def test_a_folder_isnt_clicked_by_another_windows_frame_with_the_focus_back(
        window, monkeypatch, frame_told):
    """Every look says Kate; the one frame told while the spot was worked
    out was Dolphin's: the folder is selected and opened with Enter instead."""
    from tuxtalk.pointer import mouse_grid
    from tuxtalk.desktop import window_geometry
    clicked = []
    window.add(TABLE_CELL, "Documents. Folder", ["listitem.scroll-to"])
    monkeypatch.setattr(focused_window, "look", lambda *a: KATE)
    monkeypatch.setattr(mouse_grid, "click_at",
                        lambda spot, beeps_on, wanted: clicked.append(spot) or True)
    frame_told["frame"] = (window_geometry.Rect(0, 0, 800, 600), 8)
    assert click_by_name.act(ClickRequest(name="documents"), beeps_on=True) is True
    assert clicked == [] and _pressed(window) == [(window.window, "SelectChild", (0,))]


def test_a_number_goes_at_its_button_when_the_app_counts_from_inside_its_window(monkeypatch):
    """Firefox on Wayland says its window starts 45 pixels in, past its
    shadow, and its widgets with it: the "2" went 45 pixels below "New Tab"."""
    from tuxtalk.desktop import window_geometry
    monkeypatch.setattr(window_geometry, "frame_of",
                        lambda where: window_geometry.Rect(45, 45, 1988, 1394))
    new_tab = click_targets.Target("New Tab", "button", (":a", "/1"), 0, (54, 185, 155, 32))
    assert click_numbers._spots([new_tab], (45, 45, 1988, 1394), KATE) == [(54, 185)]


FIREFOX = ("firefox", ("compositor", 1))
SAVE = click_targets.Target("Save", "button", (":a", "/1"), 0, (10, 20, 80, 30))


@pytest.fixture
def numbers_up(monkeypatch):
    """Numbers up once in Firefox, as show() leaves them, with none drawn;
    the focus watch asks every time without waiting."""
    monkeypatch.setattr(click_numbers, "_up", ([SAVE], FIREFOX, (0, 0, 800, 600), None))
    monkeypatch.setattr(click_numbers, "_shown", 1)
    monkeypatch.setattr(click_by_name, "FOCUS_CHECK_S", 0)
    monkeypatch.setattr(gtk_loop, "call", lambda fn, *a: fn(*a))


def test_numbers_go_when_another_window_takes_the_focus(numbers_up, monkeypatch):
    """A click into another app left them over it until 30 seconds passed."""
    looks = iter([FIREFOX, FIREFOX, DOLPHIN])
    monkeypatch.setattr(focused_window, "look", lambda *a: next(looks))
    click_by_name._watch_focus(FIREFOX, 1)
    assert not click_numbers.showing()


def test_numbers_stay_when_the_same_window_is_told_another_way(numbers_up, monkeypatch):
    """The tray names a window by its own id, the compositor by another,
    and the class's case can differ: a slow tray took the numbers down."""
    looks = iter([("Firefox", ("tray", "{1}")), FIREFOX])

    def look(*a):
        found = next(looks, None)
        if found is None:       # the numbers put up again: the watch ends
            monkeypatch.setattr(click_numbers, "_shown", 2)
            return FIREFOX
        return found
    monkeypatch.setattr(focused_window, "look", look)
    click_by_name._watch_focus(FIREFOX, 1)
    assert click_numbers.showing()


def test_a_slow_watch_leaves_numbers_put_up_meanwhile(numbers_up, monkeypatch):
    """Numbers put up again in Dolphin while the old watch waited for its
    answer were taken down by it."""
    def look(*a):
        monkeypatch.setattr(click_numbers, "_up", ([SAVE], DOLPHIN, (0, 0, 800, 600), None))
        monkeypatch.setattr(click_numbers, "_shown", 2)
        return DOLPHIN
    monkeypatch.setattr(focused_window, "look", look)
    click_by_name._watch_focus(FIREFOX, 1)
    assert click_numbers.showing()


def test_a_number_beside_something_gone_since_presses_nothing(window, monkeypatch):
    """A real click closed the menu its number was beside."""
    save = window.add(BUTTON, "Save", ["click"])
    _numbers_up(window, monkeypatch)
    window.nodes[save]["showing"] = False
    assert click_by_name.act(ClickRequest(number=1), beeps_on=True) is False
    assert _pressed(window) == [] and window.seen["said"] == ["no_number"]


def test_a_click_by_name_takes_the_numbers_down(window, monkeypatch):
    """They'd be left beside what the click closed or moved."""
    window.add(BUTTON, "Save", ["click"])
    hidden = []
    monkeypatch.setattr(click_numbers, "showing", lambda: not hidden)
    monkeypatch.setattr(click_numbers, "hide", lambda: hidden.append(1))
    assert click_by_name.act(ClickRequest(name="save"), beeps_on=True) is True
    assert hidden == [1]


def test_esc_takes_the_numbers_down_when_nothing_is_recording(monkeypatch):
    from tuxtalk.hotkeys import hotkeys
    from tuxtalk.pointer import mouse_grid
    from tuxtalk.service import recording_state as rs
    hidden = []
    monkeypatch.setattr(rs.state, "is_recording", False, raising=False)
    monkeypatch.setattr(rs.state.current.message, "finishing", False, raising=False)
    monkeypatch.setattr(mouse_grid, "close", lambda why: None)
    monkeypatch.setattr(click_by_name, "hide",
                        lambda reason, wait=True: hidden.append((reason, wait)))
    hotkeys._on_esc(None)
    assert hidden == [("Esc", False)]       # the hotkey loop never waits on GTK
