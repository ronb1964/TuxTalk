"""Desktop voice commands on GNOME: "snap left", "centre window", "show
desktop", "switch to desktop two" and the rest ask the extension to place the
focused window or change workspace (desktop_actions in TuxTalk). The extension
runs under Node with stand-ins for GNOME Shell (gnome_extension_js); what it did
to windows and workspaces is read back from the stand-in's record."""
import re

from gnome_extension_js import run

ENABLED = """
const {extension} = await t.enable();
const served = t.shell.exported.find(item =>
    item.path === '/io/github/ronb1964/TuxTalk/Extension');
const ask = (action, number = 0) => served.object.DesktopCommand(action, number);
"""

# KWrite (window 5, 800x600) has the focus; Firefox has two more windows.
FOCUSED = """
    const kwrite = new t.Window('org.kde.kwrite', 5);
    t.shell.workspaceWindows = [kwrite, new t.Window('firefox', 8), new t.Window('firefox', 9)];
    t.focus(kwrite);
"""


def test_the_extension_serves_desktop_command_where_tuxtalk_asks():
    """The method's name and argument types are what TuxTalk's call packs;
    a different shape and every desktop command fails silently."""
    (_path, xml), _logs = run(ENABLED + "t.report([served.path, served.xml]);")
    method = re.search(r'<method name="DesktopCommand">(.*?)</method>', xml, re.S).group(1)
    assert re.findall(r'type="(\w)" direction="(\w+)"', method) == [
        ("s", "in"), ("i", "in"), ("s", "out")]


def test_snap_left_fills_the_left_half_of_the_work_area():
    """The work area is the screen without the top bar."""
    answer, _logs = run(ENABLED + FOCUSED + """
        t.report([ask('snap left'), t.shell.placed]);
    """)
    assert answer == ["done", [[5, 0, 32, 960, 1048]]]


def test_snap_top_right_fills_a_quarter():
    answer, _logs = run(ENABLED + FOCUSED + """
        t.report([ask('snap top right'), t.shell.placed]);
    """)
    assert answer == ["done", [[5, 960, 32, 960, 524]]]


def test_the_right_and_bottom_parts_take_the_odd_pixel():
    """An area of odd size leaves no gap between the two halves."""
    answer, _logs = run(ENABLED + FOCUSED + """
        kwrite.get_work_area_current_monitor = () => ({x: 0, y: 0, width: 1921, height: 1049});
        ask('snap left');
        ask('snap bottom right');
        t.report(t.shell.placed);
    """)
    assert answer == [[5, 0, 0, 960, 1049], [5, 960, 524, 961, 525]]


def test_a_maximized_window_is_unmaximized_before_snapping():
    answer, _logs = run(ENABLED + FOCUSED + """
        t.report([ask('snap right'), t.shell.unmaximized, t.shell.placed]);
    """)
    assert answer == ["done", [[5, 3]], [[5, 960, 32, 960, 1048]]]


def test_a_maximized_window_snapped_is_placed_again_at_its_restored_size():
    """On Wayland the restored size and place came after the snap's move:
    the window ended half wide in the middle (Ubuntu and Silverblue VMs)."""
    answer, _logs = run(ENABLED + FOCUSED + """
        kwrite.frame = {x: 0, y: 32, width: 1920, height: 1048};
        kwrite.maximized = true;
        ask('snap left');
        kwrite.frame = {x: 480, y: 100, width: 960, height: 1048};
        kwrite.emit('size-changed');
        kwrite.frame = {x: 0, y: 32, width: 960, height: 1048};
        kwrite.emit('size-changed');       // where it goes: left alone
        t.report(t.shell.placed);
    """)
    assert answer == [[5, 0, 32, 960, 1048], [5, 0, 32, 960, 1048]]


def test_snap_works_on_a_shell_that_dropped_the_maximize_flags():
    """GNOME 49 removed Meta.MaximizeFlags; the window is still unmaximized."""
    answer, _logs = run(ENABLED + FOCUSED + """
        delete t.Meta.MaximizeFlags;
        t.report([ask('snap left'), t.shell.unmaximized, t.shell.placed]);
    """)
    assert answer == ["done", [[5, None]], [[5, 0, 32, 960, 1048]]]


def test_centre_keeps_the_size():
    answer, _logs = run(ENABLED + FOCUSED + """
        t.report([ask('center'), t.shell.placed]);
    """)
    assert answer == ["done", [[5, 560, 256]]]


def test_a_maximized_window_is_centred_at_its_restored_size():
    """Mutter ignores a move of a maximized window: "centre window" answered
    done and left it filling the screen (Zorin VM). Unmaximized, it's
    centred again once its restored size arrives."""
    answer, _logs = run(ENABLED + FOCUSED + """
        kwrite.frame = {x: 0, y: 32, width: 1920, height: 1048};
        kwrite.maximized = true;
        const said = ask('center');
        kwrite.frame = {x: 100, y: 100, width: 600, height: 400};
        kwrite.emit('size-changed');
        kwrite.frame = {x: 100, y: 100, width: 300, height: 200};
        kwrite.emit('size-changed');       // a later resize of the person's own
        t.report([said, t.shell.unmaximized, t.shell.placed, t.shell.timeouts.length]);
    """)
    assert answer == ["done", [[5, 3]], [[5, 660, 356]], 0]


def test_a_window_that_wasnt_maximized_is_left_alone_after_the_wait():
    """No new size comes: once the wait is over, a resize doesn't move it."""
    answer, _logs = run(ENABLED + FOCUSED + """
        ask('center');
        t.shell.timeouts.splice(0).forEach(timeout => timeout.callback());
        kwrite.frame = {x: 100, y: 100, width: 300, height: 200};
        kwrite.emit('size-changed');
        t.report(t.shell.placed);
    """)
    assert answer == [[5, 560, 256]]


def test_a_window_centred_at_once_isnt_moved_by_a_resize_right_after():
    """Not maximized, it's in the middle at once: there's nothing to wait
    for, and a resize of the person's own in the next second stays put."""
    answer, _logs = run(ENABLED + FOCUSED + """
        ask('center');
        kwrite.frame = {x: 100, y: 100, width: 300, height: 200};
        kwrite.emit('size-changed');
        t.report([t.shell.placed, t.shell.timeouts.length]);
    """)
    assert answer == [[[5, 560, 256]], 0]


def test_turning_the_extension_off_stops_the_wait():
    answer, _logs = run(ENABLED + FOCUSED + """
        kwrite.maximized = true;
        ask('snap left');
        extension.disable();
        kwrite.emit('size-changed');
        t.report([t.shell.placed.length, t.shell.timeouts.length]);
    """)
    assert answer == [1, 0]


def test_a_window_snapped_that_wasnt_maximized_keeps_a_resize_right_after():
    """Nothing to wait for: a resize of the person's own stays."""
    answer, _logs = run(ENABLED + FOCUSED + """
        ask('snap left');
        kwrite.frame = {x: 0, y: 32, width: 1000, height: 1048};
        kwrite.emit('size-changed');
        t.report([t.shell.placed, t.shell.timeouts.length]);
    """)
    assert answer == [[[5, 0, 32, 960, 1048]], 0]


def test_a_window_restored_already_centred_keeps_a_resize_right_after():
    answer, _logs = run(ENABLED + FOCUSED + """
        kwrite.frame = {x: 0, y: 32, width: 1920, height: 1048};
        kwrite.maximized = true;
        ask('center');
        kwrite.frame = {x: 660, y: 356, width: 600, height: 400};
        kwrite.emit('size-changed');
        kwrite.frame = {x: 660, y: 356, width: 620, height: 400};
        kwrite.emit('size-changed');
        t.report(t.shell.placed);
    """)
    assert answer == []


def test_snapping_another_window_leaves_the_first_ones_wait():
    """One wait for all windows: the first window's restored size came
    after the second's snap, and it ended in the middle."""
    answer, _logs = run(ENABLED + FOCUSED + """
        const other = t.shell.workspaceWindows[1];
        kwrite.maximized = true;
        ask('snap left');
        t.focus(other);
        ask('snap right');
        kwrite.frame = {x: 480, y: 100, width: 960, height: 1048};
        kwrite.emit('size-changed');
        t.report(t.shell.placed.map(p => p.slice(0, 2)));
    """)
    assert answer == [[5, 0], [8, 960], [5, 0]]


def test_a_snap_said_again_while_waiting_still_waits():
    """The second snap found it unmaximized and didn't wait: the restored
    size then undid it."""
    answer, _logs = run(ENABLED + FOCUSED + """
        kwrite.maximized = true;
        ask('snap left');
        ask('snap right');
        kwrite.frame = {x: 480, y: 100, width: 960, height: 1048};
        kwrite.emit('size-changed');
        t.report(t.shell.placed.map(p => p.slice(0, 2)));
    """)
    assert answer == [[5, 0], [5, 960], [5, 960]]


def test_snap_moves_the_focused_window_and_no_other():
    answer, _logs = run(ENABLED + FOCUSED + """
        ask('snap left');
        ask('center');
        t.report(t.shell.placed.map(p => p[0]));
    """)
    assert answer == [5, 5]


def test_no_focused_app_window_says_so():
    """Nothing in focus, or the desktop's own window: nothing is placed."""
    answers, _logs = run(ENABLED + FOCUSED + """
        t.focus(null);
        const first = ask('snap left');
        const desktop = new t.Window('ding', 3);
        desktop.type = t.Meta.WindowType.DESKTOP;
        t.focus(desktop);
        t.report([first, ask('center'), ask('to desktop', 2), ask('to next screen'),
                  t.shell.placed, t.shell.movedToWorkspace, t.shell.movedToMonitor]);
    """)
    assert answers == ["no_window"] * 4 + [[], [], []]


def test_show_desktop_twice_brings_back_only_what_it_minimized():
    """A window the person minimized themselves stays minimized."""
    answer, _logs = run(ENABLED + FOCUSED + """
        t.shell.workspaceWindows[2].minimized = true;
        const first = ask('show desktop');
        const minimizedFirst = [...t.shell.minimized];
        const second = ask('show desktop');
        t.report([first, minimizedFirst, second, t.shell.unminimized,
                  t.shell.workspaceWindows.map(w => w.minimized)]);
    """)
    assert answer == ["done", [5, 8], "done", [5, 8], [False, False, True]]


def test_show_desktop_twice_gives_the_focus_back_to_the_window_that_had_it():
    """Unminimized, the windows came back with none focused (Ubuntu VM), so
    what the person typed next went nowhere; KDE and Cinnamon give it back."""
    answer, _logs = run(ENABLED + FOCUSED + """
        t.focus(t.shell.workspaceWindows[1]);
        ask('show desktop');
        t.focus(null);
        ask('show desktop');
        t.report(t.shell.activated);
    """)
    assert answer == [8]


def test_show_desktop_twice_leaves_the_focus_where_the_person_put_it_meanwhile():
    """Working in a terminal opened after the desktop was shown, the person
    keeps the keyboard there when the other windows come back."""
    answer, _logs = run(ENABLED + FOCUSED + """
        ask('show desktop');
        const terminal = new t.Window('org.gnome.Ptyxis', 12);
        t.shell.workspaceWindows.push(terminal);
        t.focus(terminal);
        ask('show desktop');
        t.report(t.shell.activated);
    """)
    assert answer == []


def test_show_desktop_twice_doesnt_follow_a_window_moved_to_another_workspace():
    """Focusing it would switch to its workspace, away from the one whose
    windows the person asked back."""
    answer, _logs = run(ENABLED + FOCUSED + """
        ask('show desktop');
        t.focus(null);
        t.shell.workspaceWindows = t.shell.workspaceWindows.filter(w => w !== kwrite);
        t.report([ask('show desktop'), t.shell.activated]);
    """)
    assert answer == ["done", []]


def test_show_desktop_twice_leaves_a_focused_dialog_alone():
    """GNOME keeps a dialog out of the taskbar; the person still works in it."""
    answer, _logs = run(ENABLED + FOCUSED + """
        ask('show desktop');
        const dialog = new t.Window('org.gnome.Nautilus', 13);
        dialog.type = t.Meta.WindowType.DIALOG;
        dialog.skip_taskbar = true;
        t.focus(dialog);
        ask('show desktop');
        t.report(t.shell.activated);
    """)
    assert answer == []


def test_show_desktop_twice_focuses_past_the_desktop_icons():
    """Ubuntu's desktop icons are a normal window kept out of the taskbar,
    and it has the focus once the windows are hidden."""
    answer, _logs = run(ENABLED + FOCUSED + """
        ask('show desktop');
        const icons = new t.Window('com.desktop.ding', 14);
        icons.skip_taskbar = true;
        t.focus(icons);
        ask('show desktop');
        t.report(t.shell.activated);
    """)
    assert answer == [5]


def test_show_desktop_twice_focuses_nothing_that_was_closed_meanwhile():
    answer, _logs = run(ENABLED + FOCUSED + """
        ask('show desktop');
        kwrite.managed = false;
        t.report([ask('show desktop'), t.shell.activated]);
    """)
    assert answer == ["done", []]


def test_show_desktop_leaves_splash_screens_and_panels_alone():
    answer, _logs = run(ENABLED + FOCUSED + """
        const splash = new t.Window('firefox', 7);
        splash.skip_taskbar = true;
        const dock = new t.Window('plank', 4);
        dock.type = t.Meta.WindowType.DOCK;
        t.shell.workspaceWindows.push(splash, dock);
        ask('show desktop');
        t.report(t.shell.minimized);
    """)
    assert answer == [5, 8, 9]


def test_a_third_show_desktop_hides_again():
    """After the windows came back, the next one hides them anew."""
    answer, _logs = run(ENABLED + FOCUSED + """
        ask('show desktop'); ask('show desktop'); ask('show desktop');
        t.report(t.shell.minimized);
    """)
    assert answer == [5, 8, 9, 5, 8, 9]


def test_show_desktop_on_another_workspace_hides_that_ones_windows():
    """What was hidden on the first workspace stays for when the user is back there."""
    answer, _logs = run(ENABLED + FOCUSED + """
        const first = t.shell.workspaceWindows;
        ask('show desktop');
        t.shell.activeWorkspace = 1;
        t.shell.workspaceWindows = [new t.Window('org.gnome.Nautilus', 11)];
        ask('show desktop');
        const onSecond = [...t.shell.minimized];
        t.shell.activeWorkspace = 0;
        t.shell.workspaceWindows = first;
        ask('show desktop');
        t.report([onSecond, t.shell.unminimized]);
    """)
    assert answer == [[5, 8, 9, 11], [5, 8, 9]]


def test_a_window_closed_while_the_desktop_shows_is_left_alone():
    """GNOME Shell no longer manages it: bringing it back would act on a
    window that is gone, and an error inside GNOME Shell can end the session."""
    answer, logs = run(ENABLED + FOCUSED + """
        ask('show desktop');
        t.shell.workspaceWindows[1].managed = false;
        t.report([ask('show desktop'), t.shell.unminimized]);
    """)
    assert answer == ["done", [5, 9]]
    assert logs == []


def test_a_window_that_wont_come_back_doesnt_keep_the_others_hidden():
    answer, logs = run(ENABLED + FOCUSED + """
        ask('show desktop');
        t.shell.workspaceWindows[0].unminimize = () => { throw new Error('refused'); };
        t.report([ask('show desktop'), t.shell.unminimized]);
    """)
    assert answer == ["done", [8, 9]]
    assert [level for level, _text in logs] == ["warn"]


def test_turning_the_extension_off_forgets_what_show_desktop_hid():
    """Else a later enable would bring back windows from an earlier session."""
    answer, _logs = run(ENABLED + FOCUSED + """
        ask('show desktop');
        extension.disable();
        await t.enable();
        const again = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Extension')
            .object.DesktopCommand('show desktop', 0);
        t.report([again, t.shell.unminimized]);
    """)
    assert answer == ["done", []]


def test_switch_to_desktop_two_activates_it():
    answer, _logs = run(ENABLED + FOCUSED + """
        t.report([ask('desktop', 2), t.shell.activatedWorkspace]);
    """)
    assert answer == ["done", [1]]


def test_a_desktop_that_isnt_there_says_so():
    answers, _logs = run(ENABLED + FOCUSED + """
        t.report([ask('desktop', 5), ask('desktop', 0), ask('to desktop', 5),
                  t.shell.activatedWorkspace, t.shell.movedToWorkspace]);
    """)
    assert answers == ["no_desktop", "no_desktop", "no_desktop", [], []]


def test_next_desktop_goes_to_the_neighbour():
    answer, _logs = run(ENABLED + FOCUSED + """
        t.report([ask('next desktop'), t.shell.activatedWorkspace]);
    """)
    assert answer == ["done", [1]]


def test_previous_desktop_at_the_first_says_edge():
    answer, _logs = run(ENABLED + FOCUSED + """
        t.report([ask('previous desktop'), t.shell.activatedWorkspace]);
    """)
    assert answer == ["edge", []]


def test_next_desktop_at_the_last_says_edge():
    answer, _logs = run(ENABLED + FOCUSED + """
        t.shell.activeWorkspace = 1;
        t.report([ask('next desktop'), t.shell.activatedWorkspace]);
    """)
    assert answer == ["edge", []]


def test_one_desktop_has_nowhere_to_go():
    answers, _logs = run(ENABLED + FOCUSED + """
        t.shell.workspaces = 1;
        t.report([ask('next desktop'), ask('to next desktop'), t.shell.activatedWorkspace]);
    """)
    assert answers == ["one_desktop", "one_desktop", []]


def test_move_window_to_desktop_two():
    answer, _logs = run(ENABLED + FOCUSED + """
        t.report([ask('to desktop', 2), t.shell.movedToWorkspace]);
    """)
    assert answer == ["done", [[5, 1]]]


def test_move_window_to_the_next_desktop():
    answer, _logs = run(ENABLED + FOCUSED + """
        t.report([ask('to next desktop'), ask('to previous desktop'), t.shell.movedToWorkspace]);
    """)
    assert answer == ["done", "edge", [[5, 1]]]


def test_one_monitor_moves_nothing():
    answer, _logs = run(ENABLED + FOCUSED + """
        t.report([ask('to next screen'), t.shell.movedToMonitor]);
    """)
    assert answer == ["one_screen", []]


def test_two_monitors_move_the_window():
    answer, _logs = run(ENABLED + FOCUSED + """
        t.shell.monitors = 2;
        t.report([ask('to next screen'), t.shell.movedToMonitor]);
    """)
    assert answer == ["done", [[5, 1]]]


def test_show_all_windows_toggles_the_overview():
    answer, _logs = run(ENABLED + FOCUSED + """
        t.report([ask('overview'), t.shell.overviewToggles]);
    """)
    assert answer == ["done", 1]


def test_an_unknown_action_does_nothing():
    """'constructor' and '__proto__' exist on any object; like 'kill' they are
    refused, not run or thrown on."""
    answer, logs = run(ENABLED + FOCUSED + """
        t.report([ask('constructor'), ask('__proto__'), ask('kill', 5),
                  t.shell.placed, t.shell.minimized, t.shell.closed,
                  t.shell.movedToWorkspace, t.shell.activatedWorkspace]);
    """)
    assert answer == ["unknown"] * 3 + [[]] * 5
    assert logs == []
