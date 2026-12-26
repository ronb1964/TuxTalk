"""Which window has the focus (desktop/focused_window.py): one look says what the
window is and which one, so typing that waited and an automatic send can
tell the window the text went to from any other."""
import pytest

from tuxtalk.desktop import atspi_helper, compositor_focus, focused_window
from tuxtalk import dbus_calls
from tuxtalk.output import keyboard_output

FRAME = "0,0,800,600|DP-1|0,0,1920,1080"


def test_the_compositors_window_id_says_which_window_it_is(monkeypatch):
    """On X11, Sway or Hyprland the id stays the same when the window moves or
    is re-tiled. Where it is doesn't stand in for one: that changes as it
    moves, and two maximized windows share it."""
    monkeypatch.setattr(focused_window, "reported", lambda timeout=None: ("", "", FRAME))
    monkeypatch.setattr(compositor_focus, "focused_window", lambda: ("XTerm", 0x2a00003))
    assert focused_window.look() == ("XTerm", ("compositor", 0x2a00003))
    monkeypatch.setattr(compositor_focus, "focused_window", lambda: (None, None))
    assert focused_window.look() == (None, None)


def test_the_tray_is_asked_with_a_time_limit(monkeypatch):
    """Paste asks between the hotkey's release and the text appearing, from
    the thread that types: neither the bus daemon nor a busy tray may hold
    the text up for dbus-python's 25 seconds. A proxy for the tray's name
    would look its owner up again without one."""
    calls = []

    class Bus:
        def get_unique_name(self):
            return ":1.9"

        def call_blocking(self, bus_name, path, interface, method, signature, args, timeout=-1):
            calls.append((bus_name, method, timeout))
            return ":1.7" if method == "GetNameOwner" else ("org.kde.konsole", "", "")

        def get_object(self, *a, **kw):
            raise AssertionError("a proxy asks the bus for the owner with no time limit")
    monkeypatch.setattr(dbus_calls, "session", Bus)
    assert focused_window.reported() == ("org.kde.konsole", "", "")
    assert [(name, method) for name, method, _ in calls] == [
        ("org.freedesktop.DBus", "GetNameOwner"), (":1.7", "GetFocusedWindow")]
    assert all(0 < timeout <= 5 for _, _, timeout in calls)


# --- KDE and GNOME: the window's own id, through the tray -----------------------------

KWRITE_MAXIMIZED = "0,0,1920,1050|DP-1|0,0,1920,1080"


def _tray_reports(monkeypatch):
    """The tray's real focus cache, reported to the way the KWin script and
    the GNOME extension do (the class, the id and the frame in one call; with
    no id, as the extension of 0.18 did: the class, then the frame), and
    asked the way the dictation service asks it."""
    from tuxtalk.tray import dbus_service
    monkeypatch.setattr(dbus_service, "_focus", dbus_service.FocusReport())
    monkeypatch.setattr(dbus_service, "_clipboard_tool_focused", False)
    service = object.__new__(dbus_service.TuxTalkDBusService)
    monkeypatch.setattr(
        focused_window, "reported",
        lambda timeout=None: dbus_service.TuxTalkDBusService.GetFocusedWindow(service))
    monkeypatch.setattr(compositor_focus, "focused_window", lambda: (None, None))

    def report(window_id, wm_class, frame):
        if window_id is None:
            dbus_service.TuxTalkDBusService.SetFocusedWindowClass(service, wm_class)
            dbus_service.TuxTalkDBusService.SetFocusedWindowGeometry(service, frame)
        else:
            dbus_service.TuxTalkDBusService.SetFocusedWindow(service, wm_class, window_id, frame)
    return report


def test_two_maximized_windows_of_one_app_are_told_apart(monkeypatch):
    """Two KWrite windows maximized on one screen: same class, same frame.
    An automatic send set up for one went into the other."""
    report = _tray_reports(monkeypatch)
    report("{5c1d0e2a}", "org.kde.kwrite", KWRITE_MAXIMIZED)
    first = focused_window.look()
    report("{9f04b7c3}", "org.kde.kwrite", KWRITE_MAXIMIZED)
    assert focused_window.changed(first, focused_window.look())


def test_a_window_moved_or_resized_is_still_the_same_window(monkeypatch):
    report = _tray_reports(monkeypatch)
    report("4183", "kwrite", KWRITE_MAXIMIZED)
    first = focused_window.look()
    report("4183", "kwrite", "200,100,900,700|DP-1|0,0,1920,1080")
    assert not focused_window.changed(first, focused_window.look())


def test_an_extension_that_sends_no_id_tells_only_the_app(monkeypatch):
    """The extension still loaded from before an update sends only the class
    and the frame: the id the last window had mustn't stick to the next one."""
    report = _tray_reports(monkeypatch)
    report("4183", "kwrite", KWRITE_MAXIMIZED)
    report(None, "firefox", "0,0,800,600|DP-1|0,0,1920,1080")
    assert focused_window.look() == ("firefox", None)


def test_a_class_from_the_tray_and_an_id_from_the_compositor_make_one_look(monkeypatch):
    """An extension of 0.18 or older names the class only, and the
    compositor an X11 window without WM_CLASS by its id alone."""
    report = _tray_reports(monkeypatch)
    report(None, "firefox", FRAME)
    monkeypatch.setattr(compositor_focus, "focused_window", lambda: (None, 0x2a00003))
    assert focused_window.look() == ("firefox", ("compositor", 0x2a00003))


def test_wl_copys_brief_window_takes_no_id(monkeypatch):
    report = _tray_reports(monkeypatch)
    report("4183", "kwrite", KWRITE_MAXIMIZED)
    report("4190", "io.github.bugaevc.wl-clipboard", "0,0,1,1|DP-1|0,0,1920,1080")
    assert focused_window.look() == ("kwrite", ("tray", "4183"))


def test_with_the_id_known_the_compositor_isnt_asked(monkeypatch):
    """KDE on X11: the tray knows it all, so no X11 connection per look."""
    report = _tray_reports(monkeypatch)
    report("4183", "kwrite", KWRITE_MAXIMIZED)
    monkeypatch.setattr(compositor_focus, "focused_window",
                        lambda: (_ for _ in ()).throw(AssertionError("asked the compositor")))
    assert focused_window.look() == ("kwrite", ("tray", "4183"))


def test_the_extension_of_0_18_never_pairs_a_class_with_the_last_windows_frame(monkeypatch):
    """Still loaded until the user logs out, it sends the class, then the
    frame. A look in between got the new class with the old window's frame."""
    report = _tray_reports(monkeypatch)
    report("4183", "kwrite", KWRITE_MAXIMIZED)
    from tuxtalk.tray import dbus_service
    service = object.__new__(dbus_service.TuxTalkDBusService)
    dbus_service.TuxTalkDBusService.SetFocusedWindowClass(service, "firefox")
    monkeypatch.setattr(compositor_focus, "focused_frame", lambda: None)
    assert focused_window.look() == ("firefox", None)


def test_a_tray_id_is_never_compared_with_an_x11_id(monkeypatch):
    """Plasma X11 or GNOME on Xorg: a tray too busy to answer leaves the look
    to X11, whose number for the same KWrite window isn't KWin's id. Taken as
    another window, the countdown said "you switched windows" in the window
    the user never left."""
    report = _tray_reports(monkeypatch)
    report("{5c1d0e2a}", "kwrite", KWRITE_MAXIMIZED)
    first = focused_window.look()
    monkeypatch.setattr(focused_window, "reported", lambda timeout=None: None)
    monkeypatch.setattr(compositor_focus, "focused_window", lambda: ("kwrite", 0x3200007))
    now = focused_window.look()
    assert not focused_window.changed(first, now)
    assert focused_window.same_window(first, now) is None


def test_one_window_named_by_kwin_and_by_x11_is_still_one_app(monkeypatch):
    """Plasma X11 with the tray busy: KWin's class is lowercased, X11's is as
    Chrome set it. Taken for another app, a send said "you switched
    windows" in the window the user never left."""
    report = _tray_reports(monkeypatch)
    report("{5c1d0e2a}", "google-chrome", KWRITE_MAXIMIZED)
    first = focused_window.look()
    monkeypatch.setattr(focused_window, "reported", lambda timeout=None: None)
    monkeypatch.setattr(compositor_focus, "focused_window", lambda: ("Google-chrome", 0x3200007))
    assert not focused_window.changed(first, focused_window.look())


@pytest.mark.parametrize("before, after, same", [
    (("kwrite", ("tray", "{a}")), ("kwrite", ("tray", "{a}")), True),
    (("kwrite", ("tray", "{a}")), ("kwrite", ("tray", "{b}")), False),
    (("kwrite", ("tray", "{a}")), ("konsole", ("tray", "{a}")), False),
    # Kate by its app id and by its name: undo and voice moves refused it.
    (("org.kde.kate", ("tray", "{a}")), ("kate", ("tray", "{a}")), True),
    (("org.kde.kate", ("tray", "{a}")), ("kate", ("tray", "{b}")), False),
    (("org.kde.kate", ("compositor", 7)), ("kate", ("tray", "7")), False),
    (("kwrite", None), ("kwrite", None), None),                       # COSMIC: only the app
    ((None, None), ("kwrite", ("tray", "{a}")), None),                # a look that timed out
    (("kwrite", ("tray", "{a}")), (None, ("own", ("tray", "{t}"))), False),   # Preferences
    (("cosmic-term", None), (None, ("own", None)), False),            # COSMIC: Preferences
    ((None, ("own", None)), (None, ("own", None)), None),             # which of TuxTalk's?
    ((None, None), (None, ("own", None)), None),                      # a look that timed out
])
def test_which_looks_are_one_window(before, after, same):
    assert focused_window.same_window(before, after) is same
    assert focused_window.changed(before, after) is (same is False)


def test_going_into_a_password_field_changes_where_the_keys_go():
    before = focused_window.Destination("firefox", ("tray", "{a}"), False)
    assert focused_window.changed(before, before._replace(password=True))


KATE = ("org.kde.kate", ("tray", "{9b1c}"))


@pytest.mark.parametrize("panel, shift", [(True, True), (False, False), (None, False)])
def test_kates_terminal_panel_gets_a_terminals_paste_keys(monkeypatch, keyboard, panel, shift):
    """Kate's terminal panel (Konsole's part, Dolphin's and KDevelop's too)
    has Kate's window class: the accessibility bus tells it, and it gets
    Shift+Ctrl+V, where Ctrl+V showed ^V. Kate's editor, or no answer
    (accessibility off), keeps Ctrl+V."""
    monkeypatch.setattr(focused_window, "look", lambda: KATE)
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", lambda **_: panel)
    assert keyboard_output.send_paste_keystroke(
        focused_window.acts_as(focused_window.window_class()))
    assert ((42, 1) in keyboard.events) is shift      # KEY_LEFTSHIFT


def test_moving_between_kates_editor_and_its_panel_is_seen_at_once(monkeypatch):
    """One window, the focus moved from the editor into the panel: the next
    ask goes by where the focus is now, not by an earlier answer."""
    in_panel = iter([False, True])
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", lambda **_: next(in_panel))
    monkeypatch.setattr(focused_window, "look", lambda timeout=None: ("org.kde.kate", None))
    assert focused_window.acts_as("org.kde.kate") == "org.kde.kate"
    assert focused_window.acts_as("org.kde.kate") == "org.kde.konsole"


def test_apps_without_a_terminal_panel_are_never_asked(monkeypatch):
    monkeypatch.setattr(atspi_helper, "focused_is_terminal",
                        lambda **_: pytest.fail("asked the accessibility bus"))
    assert focused_window.acts_as("org.kde.kwrite") == "org.kde.kwrite"
    assert focused_window.acts_as(None) is None


@pytest.mark.parametrize("app", ["org.kde.konsole", "org.kde.kate", "code"])
def test_a_terminal_the_compositor_names_goes_by_its_own_class(monkeypatch, app):
    """An older GNOME extension tells the tray only a class, which may be a
    window behind: where the compositor names by its id a terminal, or an
    app with a terminal of its own, that's the window, with its rules, not
    the browser's id-less class."""
    monkeypatch.setattr(focused_window, "reported", lambda timeout=None: ("firefox", "", ""))
    monkeypatch.setattr(compositor_focus, "focused_window", lambda: (app, 202))
    assert focused_window.look() == (app, ("compositor", 202))


@pytest.mark.parametrize("tray, compositor, wins", [
    ("code", "org.kde.konsole", "org.kde.konsole"),
    ("org.kde.dolphin", "org.kde.konsole", "org.kde.konsole"),
    ("org.kde.dolphin", "code", "code"),
    ("org.kde.konsole", "firefox", "org.kde.konsole"),
    ("org.kde.konsole", "org.kde.kate", "org.kde.konsole"),
    ("firefox", "libreoffice-calc", "libreoffice-calc"),
], ids=["Code then Konsole", "Dolphin then Konsole", "Dolphin then Code",
        "Konsole then a browser", "Konsole then Kate", "a browser then Calc"])
def test_of_two_apps_a_line_break_may_harm_the_riskier_has_the_say(monkeypatch, tray,
                                                                 compositor, wins):
    """The tray's id-less class and the compositor's both name apps a line
    break may do harm in: VS Code's rules went into Konsole, and a list's
    line breaks with them; a browser's into Calc, where each ends a cell."""
    monkeypatch.setattr(focused_window, "reported", lambda timeout=None: (tray, "", ""))
    monkeypatch.setattr(compositor_focus, "focused_window", lambda: (compositor, 202))
    assert focused_window.look()[0] == wins


def test_one_window_spelled_two_ways_by_the_tray_and_x11_is_held(monkeypatch):
    """Plasma's X11 session: the tray names Dolphin with its domain, X11
    without. A quick look from X11 stopped a list in the window it was
    typed into, though the full look named it by the tray's id."""
    tray = ("org.kde.dolphin", ("tray", "{a}"))
    monkeypatch.setattr(focused_window, "look", lambda timeout=None: tray)
    held = focused_window.Held(tray)
    assert held.matches(("dolphin", ("compositor", 7))) is True


def test_two_apps_of_one_name_from_two_sources_stop_a_list(monkeypatch):
    tray = ("org.gnome.Terminal", ("tray", "{a}"))
    monkeypatch.setattr(focused_window, "look", lambda timeout=None: tray)
    held = focused_window.Held(tray)
    assert held.matches(("com.example.Terminal", ("compositor", 7))) is False


def test_a_window_held_by_its_app_alone_is_then_held_by_its_id(monkeypatch):
    """The first look named only Dolphin; the next named it with its id, and
    a later one the app without its domain: one window, by the id."""
    monkeypatch.setattr(focused_window, "look", lambda timeout=None: ("org.kde.dolphin",
                                                                      ("tray", "{a}")))
    held = focused_window.Held(("org.kde.dolphin", None))
    assert held.matches(("org.kde.dolphin", ("tray", "{a}"))) is None
    assert held.matches(("dolphin", ("tray", "{a}"))) is True
    assert held.matches(("dolphin", ("tray", "{b}"))) is False


def test_an_app_of_another_domain_and_a_short_name_from_two_sources_stop_a_list(monkeypatch):
    """Only KDE's apps are named with and without their domain by the tray
    and X11: "notes" isn't "org.example.notes" from another source."""
    tray = ("org.example.notes", ("tray", "{a}"))
    monkeypatch.setattr(focused_window, "look", lambda timeout=None: tray)
    held = focused_window.Held(tray)
    assert held.matches(("notes", ("compositor", 7))) is False


def test_a_new_source_without_a_second_look_to_confirm_it_stops_a_list(monkeypatch):
    """The look after the password field question has no second one: X11
    naming a window the tray named another way may be another window."""
    tray = ("firefox", ("tray", "{a}"))
    monkeypatch.setattr(focused_window, "look", lambda timeout=None: tray)
    held = focused_window.Held(tray)
    assert held.matches(("firefox", ("compositor", 202)), confirm=False) is False


def test_once_the_keys_began_a_new_source_isnt_taken_on_the_old_ones_word(monkeypatch):
    """The user switched windows mid-list, and X11 named the new one by its
    own number while the tray, behind, still named the old one: it isn't
    taken for the window held."""
    tray = ("firefox", ("tray", "{a}"))
    monkeypatch.setattr(focused_window, "look", lambda timeout=None: tray)
    held = focused_window.Held(tray)
    held.settle()
    assert held.matches(("firefox", ("compositor", 202))) is False


@pytest.mark.parametrize("now", [("org.kde.kwrite", None), (None, None),
                                 ("org.kde.kwrite", ("compositor", 7))],
                         ids=["the app alone", "nothing", "another source's number"])
def test_text_replacing_what_was_taken_back_goes_only_where_its_window_is_named(now):
    """A correction across a pause takes the place of the phrase it just
    backspaced: where the window that had it was named by its id, a look
    that can't name it so may be another document, whose text it would
    join. Other keys bound to a window stop only for one known to differ."""
    from tuxtalk.output import virtual_keyboard
    document = ("org.kde.kwrite", ("tray", "{a}"))
    focused_window.claim_into(document, now)
    with pytest.raises(virtual_keyboard.GaveUp):
        focused_window.claim_into(document, now, replacing=True)
    focused_window.claim_into(("org.kde.kwrite", None), ("org.kde.kwrite", None), replacing=True)
