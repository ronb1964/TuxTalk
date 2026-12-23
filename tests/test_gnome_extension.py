"""The GNOME extension's panel button and menu, run under Node with stand-ins
for GNOME Shell (gnome_extension_js): what a GNOME user, or a screen reader,
gets from it as TuxTalk starts, changes and quits."""
import json

import pytest

from gnome_extension_js import run

STARTED = """
const {extension, button} = await t.enable();
const tux = t.tuxtalkStarts();
"""


def test_the_menu_matches_the_trays_item_for_item(tray_menu):
    """CLAUDE.md: the two menus keep the same items in the same order. Only
    the on/off switch and the model line read differently, being widgets of
    their own kind."""
    tray = [item.get_label() or "---" for item in tray_menu.get_children()]
    gnome, _logs = run(STARTED + "t.report(t.labels(button.menu));")
    assert gnome[0] == "Dictation on/off" and tray[0] == "Turn Dictation On"
    assert gnome[6] == "Loading the speech model..."
    assert gnome[:6] + gnome[7:] == ["Dictation on/off"] + tray[1:6] + tray[7:]


def test_the_button_tells_a_screen_reader_whether_dictation_is_on():
    """The icon changed with dictation, but a screen reader only ever heard
    "TuxTalk": the panel button's name never said whether it was on."""
    said, _logs = run(STARTED + """
        const said = [button.accessible_name];
        t.status(tux, true);
        said.push(button.accessible_name);
        tux.signal('RecordingStateChanged', true);
        said.push(button.accessible_name);
        tux.signal('ServiceStateChanged', false);
        said.push(button.accessible_name);
        t.report(said);
    """)
    assert said == ["TuxTalk, dictation off", "TuxTalk, dictation on",
                    "TuxTalk, recording", "TuxTalk, dictation off"]


def test_the_wake_word_item_and_icon_follow_what_the_tray_says():
    """Hidden with wake words off; with them on, named for what a click does,
    and a quieter microphone while they wait, as the tray's."""
    shown, _logs = run(STARTED + """
        const wake = t.item(button.menu, 'Pause Wake Word');
        const icon = button.children[0];
        const seen = [[wake.visible, icon.icon_name]];
        t.status(tux, true, {wake: 'listening'});
        seen.push([wake.visible, wake.label.text, icon.icon_name]);
        tux.signal('WakeStateChanged', 'muted');
        seen.push([wake.label.text, icon.icon_name, button.accessible_name]);
        tux.signal('WakeStateChanged', 'off');
        seen.push([wake.visible, icon.icon_name]);
        t.report(seen);
    """)
    assert shown == [
        [False, "microphone-sensitivity-muted-symbolic"],
        [True, "Pause Wake Word (listening)", "audio-input-microphone-symbolic"],
        ["Resume Wake Word (paused)", "microphone-sensitivity-low-symbolic",
         "TuxTalk, dictation on, wake word waiting"],
        [False, "audio-input-microphone-symbolic"]]


def test_a_service_stopped_mid_recording_shows_off_not_recording():
    shown, _logs = run(STARTED + """
        t.status(tux, true);
        tux.signal('RecordingStateChanged', true);
        tux.signal('ServiceStateChanged', false);
        const icon = button.children[0];
        t.report([icon.icon_name, icon.style_class]);
    """)
    assert shown == ["microphone-sensitivity-muted-symbolic", "system-status-icon"]


def test_the_button_appears_only_while_tuxtalk_runs():
    shown, _logs = run("""
        const {button} = await t.enable();
        const shown = [button.visible];
        t.tuxtalkStarts();
        shown.push(button.visible);
        t.tuxtalkQuits();
        shown.push(button.visible);
        t.report(shown);
    """)
    assert shown == [False, True, False]


def test_a_status_update_never_turns_dictation_on_or_off():
    """From GNOME 47, setToggleState emits 'toggled' as a click does: without
    the guard, every status update started or stopped the service."""
    calls, _logs = run(STARTED + """
        t.status(tux, true);
        tux.signal('ServiceStateChanged', false);
        const fromStatus = tux.calls.map(c => c[0]).filter(m => m.endsWith('Service'));
        t.item(button.menu, 'Dictation on/off').toggle();
        t.report([fromStatus, tux.calls.at(-1)[0]]);
    """)
    assert calls == [[], "StartService"]


def test_every_menu_item_calls_a_method_its_interface_declares():
    """Each item asks for a method by a name built at run time: one the
    interface doesn't declare would throw on the click (GJS's proxy has no
    such call). That TuxTalk has each one: test_the_interface_is_tuxtalks."""
    asked, logs = run(STARTED + """
        for (const label of ['Fix a Word...', 'Transcribe a File...', 'Preferences...',
                'Voice Commands...', 'Your Stats...', 'Help...', 'About TuxTalk...',
                'Restart Service', 'Quit TuxTalk'])
            t.item(button.menu, label).activate();
        t.report(tux.calls.map(c => c[0]).slice(2));
    """)
    assert asked == ["FixWordInDictation", "TranscribeFile", "OpenPreferences",
                     "ShowVoiceCommands", "OpenPreferencesStats", "ShowHelp", "ShowAbout",
                     "RestartService", "Quit"]
    assert logs == []


def test_only_preferences_has_an_icon():
    """The gear, as in the tray; the other items are plain."""
    with_icons, _logs = run(STARTED + """
        t.report(button.menu.items.filter(i => 'icon' in i).map(i => [i.label.text, i.icon]));
    """)
    assert with_icons == [["Preferences...", "emblem-system-symbolic"]]


def test_a_click_before_tuxtalk_answers_does_nothing():
    """Before the proxy is ready a click must not throw."""
    done, _logs = run("""
        const {button} = await t.enable();
        for (const label of ['Fix a Word...', 'Quit TuxTalk', 'Check for Updates...'])
            t.item(button.menu, label).activate();
        t.item(button.menu, 'Dictation on/off').toggle();
        t.report(t.shell.notifications);
    """)
    assert done == []


def test_the_extension_never_starts_tuxtalk_or_waits_on_it():
    """The proxy is made with a callback, so GNOME Shell isn't blocked on
    D-Bus at every login and unlock, without starting TuxTalk, and without
    asking for properties TuxTalk doesn't have (one more round trip)."""
    asked, _logs = run("""
        await t.enable();
        const setup = t.shell.proxySetups[0];
        const {DO_NOT_AUTO_START, DO_NOT_LOAD_PROPERTIES} = t.Gio.DBusProxyFlags;
        t.report([typeof setup.callback, Boolean(setup.flags & DO_NOT_AUTO_START),
                  Boolean(setup.flags & DO_NOT_LOAD_PROPERTIES)]);
    """)
    assert asked == ["function", True, True]


def test_a_proxy_that_failed_is_made_again_when_tuxtalk_next_starts():
    """Otherwise the menu stayed dead until the next login."""
    shown, logs = run("""
        const {button} = await t.enable();
        t.shell.proxySetups[0].callback(null, t.dbusError('NoReply'));
        t.tuxtalkQuits();
        const tux = t.tuxtalkStarts();
        t.status(tux, true);
        t.report([t.shell.proxySetups.length, button.accessible_name]);
    """)
    assert shown == [2, "TuxTalk, dictation on"]
    assert logs == [["error", "TuxTalk: Failed to connect to D-Bus: GDBus.Error: NoReply"]]


def test_it_listens_to_every_signal_it_declares():
    """A declared signal nothing listens to is left over from a removed feature."""
    signals, _logs = run(STARTED + """
        const listened = [...tux.subscriptions.values()].map(([name]) => name);
        t.report([t.shell.proxySetups[0].signals.sort(), listened.sort()]);
    """)
    declared, listened = signals
    assert declared == listened


def test_turned_off_while_tuxtalk_starts_it_does_nothing_with_the_proxy():
    """The screen lock turns the extension off: a proxy finished afterwards
    must not subscribe the destroyed button to TuxTalk's signals."""
    subscribed, _logs = run("""
        const {extension} = await t.enable();
        const setup = t.shell.proxySetups[0];
        extension.disable();
        const tux = t.tuxtalk(setup.methods);
        setup.callback(tux, null);
        t.report([setup.cancellable.is_cancelled(), tux.subscriptions.size]);
    """)
    assert subscribed == [True, 0]


def test_no_reply_touches_the_extension_after_it_is_turned_off():
    """A GetStatus reply arriving after the screen lock grabbed F8 again,
    with nothing listening, and the others drew on the destroyed menu."""
    after, logs = run(STARTED + """
        t.openMenu(button);                    // asks for Recent Dictations and presets
        extension.disable();
        t.status(tux, true, {hotkeys: ['F8']});
        tux.answer('GetRecentDictations', ['hello']);
        tux.answer('GetPresets', [['light', 'Lightest', 'small']]);
        t.report([t.shell.grabs.size, button.accessible_name,
                  button.menu.items[2].menu.items.length,
                  button.menu.items[7].menu.items.length]);
    """)
    assert after == [0, "TuxTalk, dictation off", 0, 0]
    assert logs == []


def test_recent_dictations_lists_each_entry_once_however_often_the_menu_opens():
    """Reopened before the first reply came, the menu listed every entry twice."""
    shown, _logs = run(STARTED + """
        t.openMenu(button);
        t.openMenu(button);
        tux.answer('GetRecentDictations', ['first', 'second']);
        tux.answer('GetRecentDictations', ['first', 'second']);
        t.report(t.labels(button.menu.items[2].menu));
    """)
    assert shown == ["Click one to copy it, then press Ctrl+V", "first", "second",
                     "---", "Clear History"]


def test_a_late_reply_never_replaces_the_newer_list():
    """Opened, then opened again after a dictation: the first reply, arriving
    last, put back the list without the newest dictation."""
    shown, _logs = run(STARTED + """
        t.openMenu(button);
        t.openMenu(button);
        tux.waiting.reverse();                 // the second reply comes first
        tux.answer('GetRecentDictations', ['newest', 'older']);
        tux.answer('GetRecentDictations', ['older']);
        t.report(t.labels(button.menu.items[2].menu).slice(1, -2));
    """)
    assert shown == ["newest", "older"]


def test_the_paste_key_reply_after_the_extension_is_turned_off_does_nothing():
    """The screen lock between the two replies: the paste key's line went
    into the destroyed menu ("already disposed" in the journal)."""
    shown, logs = run(STARTED + """
        t.openMenu(button);
        tux.answer('GetRecentDictations', ['see you at noon']);
        const history = button.menu.items[2].menu;
        const before = t.labels(history);
        extension.disable();
        tux.answer('GetPasteLastHotkey', 'Ctrl+Alt+P');
        t.report([before, t.labels(history)]);
    """)
    before, after = shown
    assert after == before
    assert logs == []


def test_a_late_paste_key_reply_never_lands_in_the_newer_list():
    """The menu opened again before the paste key's reply came: the old
    reply added its line to the new list, which then had it twice."""
    shown, _logs = run(STARTED + """
        t.openMenu(button);
        tux.answer('GetRecentDictations', ['older']);
        t.openMenu(button);
        tux.answer('GetRecentDictations', ['newest', 'older']);
        tux.answer('GetPasteLastHotkey', 'Ctrl+Alt+P');     // the first menu's
        tux.answer('GetPasteLastHotkey', 'Ctrl+Alt+P');
        t.report(t.labels(button.menu.items[2].menu));
    """)
    assert shown.count("Ctrl+Alt+P types the newest one again") == 1


def test_a_recent_dictation_is_copied_and_the_paste_key_named():
    shown, _logs = run(STARTED + """
        t.openMenu(button);
        tux.answer('GetRecentDictations', ['see you at noon']);
        tux.answer('GetPasteLastHotkey', 'Ctrl+Alt+P');
        const history = button.menu.items[2].menu;
        t.item(history, 'see you at noon').activate();
        t.item(history, 'Clear History').activate();
        t.report([t.labels(history)[1], t.shell.clipboard, tux.calls.at(-1)[0]]);
    """)
    assert shown == ["Ctrl+Alt+P types the newest one again", "see you at noon",
                     "ClearRecentDictations"]


def test_performance_is_built_from_the_trays_presets_with_custom_last():
    """The tray owns the presets, so the two menus can't drift; Custom opens
    Preferences, where a custom setup is made, and the dot follows what took
    effect."""
    shown, _logs = run(STARTED + """
        t.status(tux, true, {preset: 'light'});
        t.openMenu(button);
        tux.answer('GetPresets', [['recommended', 'Recommended', 'Parakeet'],
                                  ['light', 'Lightest', 'small']]);
        const presets = button.menu.items[7].menu;
        t.item(presets, 'Lightest (small)').activate();
        t.item(presets, 'Custom (opens Preferences)').activate();
        t.report([t.labels(presets), presets.items.map(i => i.ornament),
                  tux.calls.slice(-2)]);
    """)
    labels, dots, calls = shown
    assert labels == ["Recommended (Parakeet)", "Lightest (small)", "---",
                      "Custom (opens Preferences)"]
    assert dots == [0, 1, 0, 0]
    assert calls == [["ApplyPerformancePreset", ["light"]], ["OpenPreferences", []]]


# --- the hotkeys held back from apps ------------------------------------------------

def test_the_hotkeys_are_held_back_only_while_dictation_is_on():
    """With dictation off, F8 must be an ordinary key again."""
    held, _logs = run(STARTED + """
        const held = [];
        const now = () => held.push([...t.shell.grabs.values()]);
        t.status(tux, true, {hotkeys: ['F8', 'F9']});
        now();
        tux.signal('HotkeysChanged', ['F6']);
        now();
        tux.signal('ServiceStateChanged', false);
        now();
        tux.signal('ServiceStateChanged', true);
        now();
        t.tuxtalkQuits();
        now();
        t.report(held);
    """)
    assert held == [["F8", "F9"], ["F6"], [], ["F6"], []]


def test_a_held_hotkey_works_in_the_overview_too():
    modes, _logs = run(STARTED + """
        t.status(tux, true, {hotkeys: ['F8']});
        t.report([...t.shell.keybindings.values()]);
    """)
    assert modes == [0xffff]


def test_a_hotkey_another_shortcut_has_is_left_to_it_and_logged():
    held, logs = run(STARTED + """
        t.shell.taken.add('F8');
        t.status(tux, true, {hotkeys: ['F8', 'F9']});
        t.report([...t.shell.grabs.values()]);
    """)
    assert held == ["F9"]
    assert logs == [["warn", "TuxTalk: could not hold F8 back from apps (already in use?)"]]


def test_turning_the_extension_off_gives_the_hotkeys_back():
    held, _logs = run(STARTED + """
        t.status(tux, true, {hotkeys: ['F8', 'F9']});
        extension.disable();
        t.report([t.shell.grabs.size, [...t.shell.keybindings.values()]]);
    """)
    assert held == [0, [0, 0]]


# --- the focused window, for the paste keys and the floating messages ------------------------

def test_the_focused_window_is_reported_in_one_call():
    """Sent apart, a look between the calls paired one window's class with
    the next one's id."""
    calls, _logs = run(STARTED + """
        t.focus(new t.Window('org.kde.kwrite', 7));
        t.report(tux.calls.filter(c => c[0].startsWith('SetFocused')));
    """)
    assert calls[-1] == ["SetFocusedWindow", ["org.kde.kwrite", "7", "10,20,800,600||0,0,1920,1080"]]


# Focused before TuxTalk starts, so the window's report is the only one waiting.
KWRITE_FOCUSED = """
const {extension, button} = await t.enable();
t.focus(new t.Window('org.kde.kwrite', 7));
const tux = t.tuxtalkStarts();
"""


def test_a_tuxtalk_without_the_one_call_gets_the_class_and_frame_the_old_way():
    """The extension from the latest release can meet an older TuxTalk."""
    calls, _logs = run(KWRITE_FOCUSED + """
        tux.fail('SetFocusedWindow', t.dbusError(t.Gio.DBusError.UNKNOWN_METHOD));
        t.report(tux.calls.slice(-2));
    """)
    assert calls == [["SetFocusedWindowClass", ["org.kde.kwrite"]],
                     ["SetFocusedWindowGeometry", ["10,20,800,600||0,0,1920,1080"]]]


def test_a_busy_tuxtalk_never_gets_the_old_calls_late():
    """Sent after its time-out, they undid a newer window's report."""
    calls, _logs = run(KWRITE_FOCUSED + """
        tux.fail('SetFocusedWindow', t.dbusError('Timeout'));
        t.report(tux.calls.map(c => c[0]));
    """)
    assert "SetFocusedWindowClass" not in calls


def test_the_old_calls_never_report_a_window_no_longer_focused():
    calls, _logs = run(KWRITE_FOCUSED + """
        t.focus(new t.Window('firefox', 8));
        tux.fail('SetFocusedWindow', t.dbusError(t.Gio.DBusError.UNKNOWN_METHOD));
        t.report(tux.calls.map(c => c[0]));
    """)
    assert "SetFocusedWindowClass" not in calls


def test_a_window_without_a_frame_is_still_reported():
    """A monitor being plugged in or out: the frame threw, and neither the
    class nor the id went out, so paste kept the last window's class."""
    calls, logs = run(STARTED + """
        const window = new t.Window('firefox', 8);
        window.get_frame_rect = () => { throw new Error('no monitor'); };
        t.focus(window);
        t.report(tux.calls.at(-1));
    """)
    assert calls == ["SetFocusedWindow", ["firefox", "8", ""]]
    assert logs == [["error", "TuxTalk: no frame for the focused window: Error: no monitor"]]


def test_a_window_moved_is_reported_again_at_most_every_150_ms():
    calls, _logs = run(STARTED + """
        const window = new t.Window('firefox', 8);
        t.focus(window);
        window.emit('position-changed');
        window.emit('size-changed');
        const waiting = t.shell.timeouts.length;
        t.shell.timeouts.shift().callback();
        t.report([waiting, tux.calls.at(-1)[0]]);
    """)
    assert calls == [1, "SetFocusedWindowGeometry"]


def test_turned_off_it_clears_the_focus_and_stops_following_windows():
    """Disabled or uninstalled, the extension stops reporting; the window it
    reported last must not stay TuxTalk's paste target."""
    after, logs = run(STARTED + """
        const window = new t.Window('firefox', 8);
        t.focus(window);
        window.emit('position-changed');
        extension.disable();
        window.emit('size-changed');
        t.report([tux.calls.slice(-2), window._handlers.size, t.shell.timeouts.length,
                  tux.subscriptions.size]);
    """)
    cleared, handlers, timeouts, subscriptions = after
    assert cleared == [["SetFocusedWindowClass", [""]], ["SetFocusedWindowGeometry", [""]]]
    assert (handlers, timeouts, subscriptions) == (0, 0, 0)
    assert logs == []


def test_teardown_errors_are_logged_not_dropped():
    """Each failure while turning off is told in the journal, and the rest of
    the teardown still runs."""
    _value, logs = run(STARTED + """
        const window = new t.Window('firefox', 8);
        t.focus(window);
        window.disconnect = () => { throw new Error('already freed'); };
        tux.disconnectSignal = () => { throw new Error('closing'); };
        tux.SetFocusedWindowClassRemote = () => { throw new Error('quitting'); };
        extension.disable();
        t.report(null);
    """)
    assert logs == [
        ["warn", "TuxTalk: could not stop following a window: Error: already freed"],
        ["warn", "TuxTalk: could not stop following a window: Error: already freed"],
        ["warn", "TuxTalk: could not clear the focused window: Error: quitting"],
    ] + [["warn", "TuxTalk: could not disconnect a D-Bus signal: Error: closing"]] * 6


# --- Check for Updates ----------------------------------------------------------------

def test_check_for_updates_says_so_and_comes_back_if_no_answer_comes():
    shown, _logs = run(STARTED + """
        const updates = t.item(button.menu, 'Check for Updates...');
        updates.activate();
        const during = [updates.label.text, updates.sensitive];
        t.shell.timeouts.shift().callback();
        t.report([during, [updates.label.text, updates.sensitive], t.shell.notifications]);
    """)
    assert shown == [["Checking...", False], ["Check for Updates...", True],
                     [["Checking for TuxTalk updates", "The result shows in a moment."]]]


def test_a_failed_update_check_says_what_failed():
    """The title says what happened, never just "TuxTalk" (gnome.mjs refuses one)."""
    shown, _logs = run(STARTED + """
        tux.signal('UpdateCheckComplete', false, '', '', false, -1, -1, false, '', 'No internet');
        t.report(t.shell.notifications);
    """)
    assert shown == [["TuxTalk update check failed", "No internet"]]


def test_an_extension_update_opens_the_system_tab():
    shown, _logs = run(STARTED + """
        t.item(button.menu, 'Check for Updates...').activate();
        tux.signal('UpdateCheckComplete', true, '0.19.0', '0.19.0', false, 29, 30, true, '', '');
        t.report([t.shell.timeouts.length, tux.calls.at(-1)[0], t.shell.notifications.at(-1)]);
    """)
    assert shown == [0, "OpenPreferencesUpdates",
                     ["TuxTalk extension update available",
                      "Opening Preferences → System: click Check for Updates, then Update "
                      "Extension."]]


def test_an_extension_update_found_with_an_app_update_is_still_pointed_to():
    """The app's Update Available window offers only the app: the extension
    update is named in a notice for afterwards, not opened as a second window."""
    shown, _logs = run(STARTED + """
        t.item(button.menu, 'Check for Updates...').activate();
        const before = tux.calls.length;
        tux.signal('UpdateCheckComplete', true, '0.18.2', '0.19.0', true, 25, 30, true, '', '');
        t.report([tux.calls.slice(before).map(c => c[0]), t.shell.notifications.at(-1)]);
    """)
    assert shown == [[], ["TuxTalk extension update available",
                          "After updating TuxTalk, open Preferences → System, click Check "
                          "for Updates, then Update Extension, and log out and back in."]]


# --- the stand-ins hold the extension to what GNOME Shell and TuxTalk accept ---------

def test_an_import_of_a_module_without_a_stand_in_fails(tmp_path):
    """A wrong path, and GNOME Shell doesn't load the extension at all: it
    fails here too, as any module the stand-ins don't have does."""
    from gnome_extension_js import STAND_INS
    extension = STAND_INS.parent.parent / "gnome-extension" / "talktype@ronb1964.github.io"
    source = (extension / "extension.js").read_text()
    broken = tmp_path / "extension.js"
    broken.write_text(source.replace("ui/panelMenu.js", "ui/panelMenus.js"))
    (tmp_path / "shellIndicator.js").write_bytes((extension / "shellIndicator.js").read_bytes())
    loaded, _logs = run(f"""
        try {{
            await t.enable({json.dumps(broken.as_uri())});
            t.report('loaded');
        }} catch (e) {{
            t.report(String(e));
        }}
    """)
    assert "No such module" in loaded and "panelMenus.js" in loaded


def test_a_call_with_the_wrong_arguments_is_refused():
    """GJS packs the arguments by the interface's types: one too few, or a
    number for a string, throws in GNOME Shell, so it throws here too."""
    refused, _logs = run(STARTED + """
        const refused = [];
        for (const call of [() => tux.SetFocusedWindowRemote('firefox', () => {}),
                            () => tux.ApplyPerformancePresetRemote(3)]) {
            try {
                call();
            } catch (e) {
                refused.push(e.message);
            }
        }
        t.report(refused);
    """)
    assert refused == ["SetFocusedWindowRemote takes 3 argument(s) (sss), got 1",
                       "ApplyPerformancePresetRemote: argument 1 must be a s, got 3"]


def _interface(xml):
    """{name: signature} for the methods (in-args, then '->' and out-args)
    and signals of a D-Bus interface's XML."""
    import xml.etree.ElementTree as ET
    found = {}
    for element in ET.fromstring(xml).iter():
        args = element.findall("arg")
        if element.tag == "method":
            # A method's arg without a direction is an in-arg, as D-Bus says.
            found[element.get("name")] = (
                "".join(a.get("type") for a in args if a.get("direction", "in") == "in")
                + "->"
                + "".join(a.get("type") for a in args if a.get("direction") == "out"))
        elif element.tag == "signal":
            found[element.get("name")] = "".join(a.get("type") for a in args)
    return found


def test_the_interface_is_tuxtalks():
    """Every method and signal the extension declares, TuxTalk has, with the
    same arguments: one TuxTalk dropped (task 8 dropped four) would fail on
    GNOME and pass every test that runs the extension."""
    import re
    from gnome_extension_js import STAND_INS
    from tuxtalk.tray.dbus_service import TuxTalkDBusService
    source = (STAND_INS.parent.parent / "gnome-extension" / "talktype@ronb1964.github.io"
              / "extension.js").read_text()
    declared = _interface(re.search(r"const TuxTalkIface = `(.*?)`;", source, re.S)[1])
    tuxtalk = {}
    for name in dir(TuxTalkDBusService):
        member = getattr(TuxTalkDBusService, name)
        if getattr(member, "_dbus_is_method", False):
            tuxtalk[name] = ((member._dbus_in_signature or "") + "->"
                             + (member._dbus_out_signature or ""))
        elif getattr(member, "_dbus_is_signal", False):
            tuxtalk[name] = member._dbus_signature or ""
    assert {name: tuxtalk.get(name) for name in declared} == declared


INTERFACE_IN_ANY_ORDER = """<node><interface name="io.example.Test">
  <method name="Mixed">
    <arg direction="in" type="s" name="first"/>
    <arg type="u" name="no_direction"/>
    <arg name="answer" type="b" direction="out"/>
  </method>
</interface></node>"""


def test_args_are_read_in_any_attribute_order_and_default_to_in():
    """D-Bus allows the attributes in any order, and a method's arg without
    a direction is an in-arg: both readers of the interface agree."""
    assert _interface(INTERFACE_IN_ANY_ORDER) == {"Mixed": "su->b"}
    types, _logs = run(f"""
        const Wrapper = t.Gio.DBusProxy.makeProxyWrapper({json.dumps(INTERFACE_IN_ANY_ORDER)});
        new Wrapper(null, '', '', () => {{}}, null, 0);
        t.report(t.shell.proxySetups.at(-1).methods.Mixed);
    """)
    assert types == ["s", "u"]


def test_turning_the_extension_off_takes_its_indicator_off_the_bus():
    """A disabled extension must remove the indicator object from Shell's bus."""
    held, _logs = run("""
        const {extension} = await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator');
        const held = [indicator.path, t.shell.uiGroup.length];
        extension.disable();
        held.push(indicator.path, t.shell.uiGroup.length);
        t.report(held);
    """)
    assert held == ["/io/github/ronb1964/TuxTalk/Indicator", 1, None, 0]


def test_shell_indicator_follows_the_focused_window():
    shown, _logs = run("""
        await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        const area = t.shell.uiGroup[0];
        indicator.Show({position: t.variant('bottom-center'), follow: t.variant(true)});
        const fixed = area.position;
        t.focus(new t.Window('Firefox', 1));
        t.report([area.visible, area.size, fixed, area.position]);
    """)
    assert shown == [True, [200, 180], [860, 880], [310, 320]]


def test_shell_indicator_fixed_position_uses_the_primary_monitor():
    position, _logs = run("""
        await t.enable();
        t.shell.monitors = 2;
        t.shell.monitorGeometries.push({x: 1920, y: 0, width: 1920, height: 1080});
        const window = new t.Window('Firefox', 1);
        window.get_monitor = () => 1;
        t.focus(window);
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        indicator.Show({position: t.variant('bottom-center')});
        t.report(t.shell.uiGroup[0].position);
    """)
    assert position == [860, 880]


def test_shell_indicator_hides_and_stops_updates():
    shown, _logs = run("""
        await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        const area = t.shell.uiGroup[0];
        indicator.Show({});
        indicator.SetRecording(true);
        indicator.Update(0.5, [0.25, 0.75]);
        const before = [indicator._recording, indicator._level, indicator._values,
            t.shell.timeouts.length];
        indicator.Hide();
        t.report([before, area.visible, indicator._values, t.shell.timeouts.length]);
    """)
    assert shown == [[True, 0.5, [0.25, 0.75], 1], False, [], 0]


def test_shell_indicator_tracks_window_moves_and_resizes():
    positions, _logs = run("""
        await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        const area = t.shell.uiGroup[0];
        const window = new t.Window('Firefox', 1);
        t.focus(window);
        indicator.Show({position: t.variant('bottom-center'), follow: t.variant(true)});
        const positions = [area.position];
        window.frame.x += 100;
        window.emit('position-changed');
        positions.push(area.position);
        window.frame.height += 100;
        window.emit('size-changed');
        positions.push(area.position);
        const {lastSignal} = t.shell.exported.find(item => item.object === indicator);
        t.report([positions, lastSignal]);
    """)
    assert positions == [[[310, 320], [410, 320], [410, 400]], [
        "GeometryChanged", "((iiii)(iiii))", [[410, 400, 200, 180], [0, 0, 1920, 1080]],
    ]]


def test_shell_indicator_centres_on_the_screen_over_a_window_bigger_than_it():
    # Ubuntu's desktop icons layer keeps the screen's unscaled size at 150 %.
    position, _logs = run("""
        await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        const window = new t.Window('Desktop Icons', 1);
        window.frame = {x: 0, y: 0, width: 2880, height: 1620};
        t.focus(window);
        indicator.Show({position: t.variant('center'), follow: t.variant(true)});
        t.report(t.shell.uiGroup[0].position);
    """)
    assert position == [860, 450]


def test_shell_indicator_centres_on_the_part_of_a_window_on_the_screen():
    position, _logs = run("""
        await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        const window = new t.Window('Firefox', 1);
        window.frame = {x: -400, y: 100, width: 800, height: 600};
        t.focus(window);
        indicator.Show({position: t.variant('center'), follow: t.variant(true)});
        t.report(t.shell.uiGroup[0].position);
    """)
    assert position == [100, 310]


def test_shell_indicator_rejects_unbounded_dbus_values():
    result, _logs = run("""
        await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        const area = t.shell.uiGroup[0];
        const rejected = [];
        for (const settings of [{scale: t.variant(1e100)}, {rgb: t.variant([1, 2, 3])},
                {position: t.variant(123)}, {crisp: t.variant('yes')}]) {
            try { indicator.Show(settings); } catch { rejected.push(true); }
        }
        indicator.Show({});
        for (const values of [new Array(257).fill(0), [NaN]]) {
            try { indicator.Update(0.5, values); } catch { rejected.push(true); }
        }
        t.report([rejected, area.visible, indicator._values]);
    """)
    assert result == [[True] * 6, True, []]


def test_shell_indicator_hides_after_updates_stop():
    result, _logs = run("""
        await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        const area = t.shell.uiGroup[0];
        let now = 0;
        t.GLib.get_monotonic_time = () => now;
        indicator.Show({});
        indicator.Update(0.5, []);
        now = 3_000_001;
        const tick = t.shell.timeouts[0].callback();
        const hidden = [tick, area.visible, t.shell.timeouts.length];
        indicator.Update(0.25, []);
        t.report([hidden, area.visible, t.shell.timeouts.length]);
    """)
    assert result == [[False, False, 0], True, 1]


@pytest.mark.parametrize(("style", "command", "expected"), [
    ("orb", "showText", ["0:00"]),
    ("bars", "rectangle", [48, 126 - 18, 50, 18]),
    ("waveform", "lineTo", [40, 90 - 0.25 * (180 * 0.46 / 2) * 0.9]),
    ("radial", "lineTo", pytest.approx([100, 47.286])),
])
def test_shell_repaints_the_recording_style(style, command, expected):
    result, _logs = run(f"""
        await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        indicator.Show({{style: t.variant({json.dumps(style)})}});
        indicator.SetRecording(true);
        indicator.Update(0.5, [0.25, 0.75]);
        t.shell.timeouts.at(-1).callback();
        const area = t.shell.uiGroup[0];
        t.report([area.accessible_name, area.commands.find(([op]) =>
            op === {json.dumps(command)}).slice(1), area.commands.at(-1)]);
    """)
    assert result == ["TuxTalk Recording", expected, ["$dispose"]]


@pytest.mark.parametrize("look, crisp", [
    ("orb", False), ("orb", True), ("bars", False), ("waveform", False), ("radial", False)])
def test_shell_draws_the_ai_working_in_each_look(look, crisp):
    """The three dots in the look of the style the user chose, faded in:
    the drawing these Shows start had no test, and an error in it would
    leave the indicator blank while the AI works."""
    commands, logs = run(f"""
        await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        indicator.Show({{style: t.variant('working'), look: t.variant({json.dumps(look)}),
                         crisp: t.variant({json.dumps(crisp)})}});
        indicator.Update(0, []);
        t.shell.timeouts.at(-1).callback();
        const area = t.shell.uiGroup[0];
        t.report([area.accessible_name, ...area.commands.map(([op]) => op)]);
    """)
    name, *commands = commands
    assert name == "TuxTalk Working"
    assert "pushGroup" in commands and "paintWithAlpha" in commands
    assert commands.count("arc") >= 3       # the dots
    assert commands[-1] == "$dispose" and not logs


@pytest.mark.parametrize("animations", [True, False])
def test_shell_holds_the_ai_working_still_with_animations_off(animations):
    """GNOME's reduced motion: the arc and the dots held at rest."""
    same, _logs = run(f"""
        await t.enable();
        t.shell.animations = {json.dumps(animations)};
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        indicator.Show({{style: t.variant('working'), look: t.variant('radial')}});
        const frame = () => {{
            indicator.Update(0, []);
            t.shell.timeouts.at(-1).callback();
            return JSON.stringify(t.shell.uiGroup[0].commands);
        }};
        const first = frame();
        await new Promise(resolve => setTimeout(resolve, 150));
        t.report(first === frame());
    """)
    assert same is not animations


@pytest.mark.parametrize("crisp", [True, False])
def test_shell_draws_the_crisp_orb_with_no_gradient(crisp):
    """The crisp orb is solid shapes, sharp on a scaled screen: a gradient
    is the glowing orb's, the one a user who chose Crisp would not get."""
    commands, _logs = run(f"""
        await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        indicator.Show({{style: t.variant('orb'), crisp: t.variant({json.dumps(crisp)})}});
        indicator.SetRecording(true);
        indicator.Update(0.5, []);
        t.shell.timeouts.at(-1).callback();
        t.report(t.shell.uiGroup[0].commands.map(([op]) => op));
    """)
    assert ("setSource" in commands) is not crisp
    assert (commands.count("newSubPath") >= 16) is crisp     # its 16 dots, one path


def test_shell_bars_at_the_small_size_are_real_bars():
    """The Shell's bars had the same fixed 4-pixel gap: at Small, with the
    20 bands the service sends, each bar came out narrower than nothing."""
    widths, _logs = run("""
        await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        indicator.Show({style: t.variant('bars'), scale: t.variant(0.6)});
        indicator.SetRecording(true);
        indicator.Update(0.5, new Array(20).fill(0.5));
        t.shell.timeouts.at(-1).callback();
        const area = t.shell.uiGroup[0];
        t.report(area.commands.filter(([op]) => op === 'rectangle').map(c => c[3]));
    """)
    assert len(widths) == 20 and min(widths) > 0


@pytest.mark.parametrize("missing", ["monitor", "frame", "zero-width", "zero-height"])
def test_shell_recovers_when_display_geometry_returns(missing):
    state, _logs = run(f"""
        await t.enable();
        const window = new t.Window('Firefox', 1);
        t.focus(window);
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        const area = t.shell.uiGroup[0];
        const frame = window.frame;
        const monitors = t.shell.monitorGeometries;
        if ({json.dumps(missing)} === 'frame')
            window.frame = null;
        else if ({json.dumps(missing)} === 'zero-width')
            t.shell.monitorGeometries = [{{x: 0, y: 0, width: 0, height: 1080}}];
        else if ({json.dumps(missing)} === 'zero-height')
            t.shell.monitorGeometries = [{{x: 0, y: 0, width: 1920, height: 0}}];
        else
            t.shell.monitorGeometries = [];
        indicator.Show({{follow: t.variant(true)}});
        const hidden = !area.visible;
        window.frame = frame;
        t.shell.monitorGeometries = monitors;
        t.layoutManager.emit('monitors-changed');
        t.report([hidden, area.visible, area.position, t.shell.timeouts.length]);
    """)
    assert state == [True, True, [310, 230], 1]


CLEARED = [["setOperator", 0], ["paint"], ["setOperator", 2]]


def test_a_repaint_with_nothing_shown_clears_and_disposes_the_context():
    """GNOME can repaint the area before the first Show or after a Hide: the
    settings are gone then, and it must neither throw nor keep the context."""
    commands, _logs = run("""
        await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        const area = t.shell.uiGroup[0];
        area.emit('repaint');
        const before = area.commands.splice(0);
        indicator.Show({});
        indicator.Hide();
        area.commands.length = 0;
        area.emit('repaint');
        t.report([before, area.commands]);
    """)
    assert commands == [CLEARED + [["$dispose"]]] * 2


def test_repaint_failure_disposes_the_context():
    result, _logs = run("""
        await t.enable();
        const indicator = t.shell.exported.find(item =>
            item.path === '/io/github/ronb1964/TuxTalk/Indicator').object;
        indicator.Show({});
        const area = t.shell.uiGroup[0];
        area.get_surface_size = () => { throw new Error('surface unavailable'); };
        let message;
        try {
            area.emit('repaint');
        } catch (error) {
            message = error.message;
        }
        t.report([message, area.commands]);
    """)
    assert result == ["surface unavailable", CLEARED + [["$dispose"]]]
