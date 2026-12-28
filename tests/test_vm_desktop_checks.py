"""The VM checks for desktop voice commands read the desktop's own answers
(xprop, wpctl, pactl, the sound server's streams). A misread answer would
pass or fail a check for the wrong reason, so each reading is pinned here.
"""
import contextlib
import re
import types
from collections import namedtuple

import pytest
from conftest import import_vm_tool

from tuxtalk.commands import command_phrases

pytest.importorskip("tomllib", reason="the VM harness needs Python 3.11 or newer")
desktop = import_vm_tool("checks_desktop_commands")
sound = import_vm_tool("checks_sound_commands")
readings = import_vm_tool("desktop_readings")
run = import_vm_tool("run")
tiling = desktop.tiling
voices = import_vm_tool("voices")


def test_a_window_is_found_on_its_desktop_by_its_name():
    """xprop numbers desktops from 0; the checks say desktop two for index 1."""
    text = ('_NET_WM_NAME(UTF8_STRING) = "Files"\n_NET_WM_DESKTOP(CARDINAL) = 0\n'
            '_NET_WM_NAME(UTF8_STRING) = "TT Sink"\n_NET_WM_DESKTOP(CARDINAL) = 1\n')
    assert readings.parse_x11_desktops(text) == {"Files": 1, "TT Sink": 2}


def test_a_window_on_every_desktop_has_no_desktop_of_its_own():
    text = ('_NET_WM_NAME(UTF8_STRING) = "TT Sink"\n'
            '_NET_WM_DESKTOP(CARDINAL) = 4294967295\n')
    assert readings.parse_x11_desktops(text) == {}


@pytest.mark.parametrize("text, expected", [
    ("Volume: 0.45\n", (45, False)),
    ("Volume: 0.55 [MUTED]\n", (55, True)),
    ("nothing\n", None),
])
def test_wpctl_volume_is_read_as_percent_and_mute(text, expected):
    assert readings.parse_output_volume(text) == expected


def test_pactl_volume_and_mute_are_read_together():
    volume = "Volume: front-left: 29491 /  45% / -20.82 dB,   front-right: 29491 /  45%\n"
    assert readings.parse_output_volume(volume, "Mute: no\n") == (45, False)
    assert readings.parse_output_volume(volume, "Mute: yes\n") == (45, True)


def test_a_window_is_half_the_screen_only_within_its_range():
    assert readings.within(960, 1920, 0.4, 0.6)
    assert not readings.within(1920, 1920, 0.4, 0.6)


SCREEN = namedtuple("Spec", "width height")(1280, 800)


@pytest.mark.parametrize("box, fits", [
    (desktop.Box(0, 0, 640, 800), True),
    (desktop.Box(640, 0, 640, 800), False),           # the right half isn't "snap left"
    (desktop.Box(None, None, 640, 800), True),        # where the place can't be read
])
def test_snap_left_is_judged_by_its_place_too(box, fits):
    assert readings.placed_at(box, SCREEN, ((-0.02, 0.1), (-0.02, 0.12))) is fits


@pytest.mark.parametrize("answer, desktop_name, open_", [
    ("(<['blur', 'overview']>,)\n", "kde", True),
    ("(<['blur']>,)\n", "kde", False),
    ("(<true>,)\n", "gnome", True),
    ("(<false>,)\n", "gnome", False),
    ("Error: GDBus.Error:org.freedesktop.DBus.Error.AccessDenied\n", "gnome", None),
])
def test_the_overview_is_judged_by_the_desktops_answer(answer, desktop_name, open_):
    assert readings.overview_open(answer, desktop_name) is open_


SAVED = "Voice command: take a screenshot (saved, with the portal)"


@pytest.mark.parametrize("files, sizes, log, problem", [
    (["a.png"], ["120"], SAVED, None),
    (["a.png", "b.png"], ["120", "120"], SAVED, "2 pictures"),
    ([], [], SAVED, "no new picture"),
    (["a.png"], ["120"], "Voice command not done: screenshot_unconfirmed", "no new picture"),
    (["a.png"], ["0"], SAVED, "empty"),
])
def test_a_screenshot_passes_only_as_one_saved_picture(files, sizes, log, problem):
    found = readings.screenshot_problem(files, sizes, log)
    assert (found is None) if problem is None else (problem in found)


@pytest.mark.parametrize("log, settled", [
    ("Voice command: take a screenshot (saved, with spectacle)", True),
    ("Voice command: take a screenshot of the window (saved, with gnome-screenshot)", True),
    ("Voice command: take a screenshot of the window (unconfirmed)", False),
    ("Voice command not done: no_screenshot_tool", True),
    ("Text injected", True),
    ("Voice command: take a screenshot (unconfirmed)\n"
     "Voice command not done: screenshot_unconfirmed", False),
    ("", False),
])
def test_an_unconfirmed_screenshot_is_waited_for(log, settled):
    """The portal's request stays open: a picture can still land later."""
    assert readings.screenshot_settled(log) is settled


class ScreenshotFolder:
    """The VM's home folder as the screenshot check's ssh commands see it:
    *old* pictures there before, *touched* ones of them changed while the
    check runs, and "take a screenshot" saving *saved*, with *another* app
    saving a picture of its own meanwhile when it's given."""

    OLD = "/home/ron/Pictures/Screenshot-2026-01-01.png"
    NEW = "/home/ron/Pictures/Screenshots/Screenshot-now.png"
    ANOTHER = "/home/ron/Pictures/Screenshots/Screenshot-from-spectacle.png"

    def __init__(self, another=False):
        self.files, self.touched, self.removed = {self.OLD}, set(), []
        self.saved = {self.NEW} | ({self.ANOTHER} if another else set())

    def ssh(self, command, check=True):
        out = ""
        if command.startswith("find ~"):
            since = self.touched | (self.saved & self.files)
            out = "\n".join(sorted(since if "-newer" in command else self.files))
        elif command.startswith("rm -f /"):
            self.removed.append(command.split()[-1])
            self.files.discard(command.split()[-1])
        elif command.startswith("stat"):
            out = "120"
        return types.SimpleNamespace(stdout=out, returncode=0)

    def say(self, _phrase_id, wait=True):
        self.files |= self.saved
        self.touched.add(self.OLD)
        return "", "", 0


def _pictures(folder):
    run = types.SimpleNamespace(vm=folder, say=folder.say, log_since=lambda _mark: SAVED,
                                shot=lambda name: name)
    return desktop._pictures_from(run, "take_screenshot", "shot")


def test_only_the_picture_the_check_took_is_counted_and_removed(clock):
    """Every screenshot changed since the check began was removed: with
    --as-is, a picture of the VM's own that something touched meanwhile
    went too, and counted as a second screenshot."""
    folder = ScreenshotFolder()
    found = _pictures(folder)
    assert found.files == [folder.NEW] and found.kept == []
    assert folder.removed == [folder.NEW] and folder.OLD in folder.files


def test_another_apps_new_picture_is_kept_and_its_place_said(monkeypatch, clock):
    """A picture another app saved while the check waited was new too, and
    removed with TuxTalk's: the log never says which file is TuxTalk's, so
    with two new both stay, and the report says where."""
    folder = ScreenshotFolder(another=True)
    monkeypatch.setattr(desktop, "_open_apps_on", lambda _run: contextlib.nullcontext())
    monkeypatch.setattr(desktop, "_allow_screenshots", lambda _run: None)
    run = types.SimpleNamespace(vm=folder, say=folder.say, log_since=lambda _mark: SAVED,
                                shot=lambda name: name, sink_ready=lambda **_ready: None)
    outcome = desktop.screenshot_saved(run)
    assert folder.removed == [] and {folder.NEW, folder.ANOTHER} <= folder.files
    assert outcome.status == "fail"
    assert folder.NEW in outcome.detail and folder.ANOTHER in outcome.detail


@pytest.mark.parametrize("answers, status", [
    ([False, False, True], "pass"),
    ([None, None, True], "pass"),
    ([None], "manual"),
    ([False], "fail"),
])
def test_the_overview_passes_only_when_the_desktop_says_it_opened(
        monkeypatch, clock, answers, status):
    """A desktop that couldn't be asked ended the wait at once and the check
    passed, the overview never seen open: now that is the screenshot's to
    show (manual), and an overview opening a moment later still passes."""
    monkeypatch.setattr(desktop, "_overview_state",   # the last answer stays
                        lambda _run: answers.pop(0) if len(answers) > 1 else answers[0])
    monkeypatch.setattr(desktop, "_open_apps_on", lambda _run: contextlib.nullcontext())
    monkeypatch.setattr(desktop, "say_command", lambda *_a: ("Voice command: overview", ""))
    monkeypatch.setattr(desktop, "_not_a_command", lambda *_a: None)
    vm = types.SimpleNamespace(spec=types.SimpleNamespace(tags=("gnome",)),
                               tap=lambda _key: None)
    run = types.SimpleNamespace(vm=vm, window_blind=lambda: None, sink_text=lambda: "",
                                sink_ready=lambda **_k: None, shot=lambda name: name)
    assert desktop.overview(run).status == status


@pytest.mark.parametrize("answer, absent", [
    ("('done',)\n", False),
    ("Error: GDBus.Error:org.freedesktop.DBus.Error.UnknownMethod: no such method\n", True),
    ("Error: GDBus.Error:org.freedesktop.DBus.Error.NoReply: Timeout was reached\n", False),
    ("Error: GDBus.Error:org.gnome.gjs.JSError.TypeError: x is null\n", False),
])
def test_only_a_missing_extension_lets_the_workspace_reset_go_unchecked(answer, absent):
    assert readings.extension_absent(answer) is absent


def test_every_desktop_command_phrase_has_its_entry():
    """A check names its phrase by id; without an entry the run stops."""
    ids = set(voices.load_phrases())
    used = {c.id for c in run.CHECKS if c.section == desktop.SECTION}
    assert used
    assert set(COMMANDS) | {"minimize_text_editor", "restore_text_editor"} <= ids
    assert {phrase for phrase, _said in sound.SENTENCES} <= ids


# The phrases the checks say as desktop commands, each worded so the
# computer voice is heard right ("Snap left." came out "Snap lift.").
COMMANDS = ("snap_left", "snap_top_right", "centre_window", "show_desktop",
            "go_to_desktop_two", "go_to_desktop_one", "move_to_desktop_two",
            "move_to_desktop_one", "other_screen", "show_all_windows", "volume_down",
            "volume_up_three", "mute_sound", "unmute_sound", "pause_music", "play_music",
            "next_track", "lock_screen", "take_screenshot", "take_window_screenshot",
            "what_can_i_say")


@pytest.mark.parametrize("phrase", COMMANDS)
def test_each_command_the_checks_say_is_one_tuxtalk_takes(phrase):
    """A rewording for the computer voice must still be a command, or the
    check would fail on TuxTalk typing it."""
    said = voices.load_phrases()[phrase]["say"]
    assert command_phrases.parse(said, navigation=False, actions=True) is not None


@pytest.mark.parametrize("phrase", [phrase for phrase, _said in sound.SENTENCES])
def test_each_sentence_the_checks_say_is_typed_as_words(phrase):
    said = voices.load_phrases()[phrase]["say"]
    assert command_phrases.parse(said, navigation=False, actions=True) is None


class _LockedVM:
    """A VM whose lock screen goes down only at the *opens_at*-th unlock."""

    def __init__(self, opens_at, tags=("gnome",)):
        self.vm = self
        self.spec = namedtuple("Spec", "tags")(tags)
        self.opens_at, self.unlocks, self.session_calls = opens_at, 0, []

    def ssh(self, command, check=True):
        if command.startswith("loginctl unlock-session"):
            self.unlocks += 1
        return type("Done", (), {"stdout": "", "returncode": 0})()

    def session(self, *command, check=True):
        self.session_calls.append(command)
        return type("Done", (), {"stdout": ""})()

    def click_centre(self):
        pass

    def unlocked(self):
        return self.unlocks >= self.opens_at


@pytest.fixture
def lock_screen_vm(monkeypatch):
    """_unlock with no waiting, the lock screen as the fake VM has it."""
    monkeypatch.setattr(desktop.time, "sleep", lambda _s: None)
    monkeypatch.setattr(desktop, "_until", lambda _s, test: test())
    monkeypatch.setattr(desktop, "_sink", lambda _run: None)
    monkeypatch.setattr(desktop, "_sink_state", lambda _sink: None)

    def make(opens_at, tags=("gnome",)):
        vm = _LockedVM(opens_at, tags)
        monkeypatch.setattr(desktop, "_locked", lambda run, _s: "no" if run.unlocked() else "yes")
        monkeypatch.setattr(desktop, "_screen_locked", lambda run, _s: not run.unlocked())
        return vm
    return make


def test_a_lock_screen_that_stays_up_once_is_asked_again_before_the_run_stops(lock_screen_vm):
    """One ignored unlock on Zorin stopped the run and skipped 70 checks."""
    vm = lock_screen_vm(opens_at=2)
    assert desktop._unlock(vm, "3") is True
    assert vm.unlocks == 2
    assert desktop.GNOME_UNLOCK in vm.session_calls


def test_a_lock_screen_that_never_goes_down_is_reported(lock_screen_vm):
    vm = lock_screen_vm(opens_at=99, tags=("kde",))
    assert desktop._unlock(vm, "3") is False
    assert vm.unlocks == desktop.UNLOCK_TRIES
    assert vm.session_calls == []


class SoundServer:
    """The VM's sound server as the volume checks' ssh commands see it, on
    the fake *clock*: one output at Debian's 40%, whose next *put_back* sets
    go back to 40% 0.3 s later (as when it brought the output back after
    TuxTalk's start), its outputs still changing for the first *changing*
    lists. *programs*: what `command -v` finds."""

    def __init__(self, clock, put_back=0, changing=0, programs=("wpctl", "pactl")):
        self.level, self.muted, self.put_back, self.changing = 40, False, put_back, changing
        self.clock, self.programs, self.sets, self.put_back_at = clock, programs, [], None

    def ssh(self, command, check=True):
        if self.put_back_at is not None and self.clock[0] >= self.put_back_at:
            self.level, self.put_back_at = 40, None
        out, code = "", 0
        if command.startswith("command -v"):
            found = command.split()[-1] in self.programs
            out, code = (f"/usr/bin/{command.split()[-1]}", 0) if found else ("", 1)
        elif command.startswith("wpctl get-volume"):
            out = f"Volume: {self.level / 100:.2f}{' [MUTED]' if self.muted else ''}\n"
        elif command == "pactl get-default-sink":
            out = "alsa_output.pci\n"
        elif command == "pactl list short sinks":
            self.changing -= 1
            ids = "51" if self.changing >= 0 and self.changing % 2 else "52"
            out = f"{ids}\talsa_output.pci\tPipeWire\ts16le 2ch 48000Hz\tSUSPENDED\n"
        elif command.startswith("pactl set-sink-volume"):
            self.sets.append(command)
            self.level = int(re.search(r"(\d+)%", command)[1])
            self.muted = command.endswith(" 1")
            if self.put_back > 0:
                self.put_back -= 1
                self.put_back_at = self.clock[0] + 0.3
        return types.SimpleNamespace(stdout=out, returncode=code)


@pytest.fixture
def clock(monkeypatch):
    """The volume checks' waits pass at once, on a clock of their own: the
    harness's modules get it, never the rest of the process. _until comes
    from checks_voice_actions and waits with that module's time."""
    now = [0.0]
    fake = types.SimpleNamespace(monotonic=lambda: now[0],
                                 sleep=lambda s: now.__setitem__(0, now[0] + s))
    monkeypatch.setattr(sound, "time", fake)
    monkeypatch.setitem(sound._until.__globals__, "time", fake)
    return now


def _volume_setup(server):
    """(why the volume checks can't run or None, the output a second into
    the block, as the checks read it)."""
    run = types.SimpleNamespace(vm=server)
    with sound._output_restored(run) as why_not:
        server.clock[0] += 1
        during = sound._output(run)
    return why_not, during


def test_the_volume_checks_start_at_50_once_the_output_holds_it(clock):
    server = SoundServer(clock, put_back=2, changing=3)
    why_not, during = _volume_setup(server)
    assert why_not is None and during == (50, False)
    assert server.level == 40       # put back afterwards
    # Set by the output's name, once its outputs stopped changing.
    assert all("alsa_output.pci" in command for command in server.sets[:-1])


def test_an_output_that_never_holds_50_says_what_the_sound_server_reports(clock):
    server = SoundServer(clock, put_back=1000)
    with pytest.raises(RuntimeError, match=r"stayed at \(40, False\).*alsa_output\.pci"):
        _volume_setup(server)


def test_without_pactl_the_volume_checks_are_skipped_saying_so(clock):
    """The output is set with pactl alone: without it the 50% set never
    came and the check failed after 15 s, though nothing was wrong."""
    server = SoundServer(clock, programs=("wpctl",))
    why_not, _during = _volume_setup(server)
    assert why_not.startswith("pactl needed") and server.sets == []


SWAY_TREE = {"type": "root", "nodes": [{"type": "output", "nodes": [
    {"type": "workspace", "num": 1, "nodes": [{"type": "con", "name": "Files"}]},
    {"type": "workspace", "num": 2, "nodes": [],
     "floating_nodes": [{"type": "floating_con", "name": "TT Sink",
                         "rect": {"x": 560, "y": 240, "width": 800, "height": 600}}]}]}]}


@pytest.mark.parametrize("tag, answer", [
    ("sway", SWAY_TREE),
    ("hyprland", [{"title": "Files", "at": [0, 0], "size": [1920, 1080],
                   "workspace": {"id": 1}},
                  {"title": "TT Sink", "at": [560, 240], "size": [800, 600],
                   "workspace": {"id": 2}}]),
])
def test_a_floating_window_is_placed_by_the_tiling_compositors_answer(monkeypatch, tag, answer):
    """The centring check on Hyprland and Sway judges the test window where
    the compositor says it is, a floating window inside a workspace too."""
    run = types.SimpleNamespace(vm=types.SimpleNamespace(spec=types.SimpleNamespace(
        tags=(tag,), width=1920, height=1080)))
    monkeypatch.setattr(tiling, "answer", lambda _run, what: answer)
    box = desktop._tiling_box(run)
    assert box == desktop.Box(560, 240, 800, 600) and desktop._centred(box, run.vm.spec)
    assert tiling.window_desktop(run, "TT Sink") == 2
    assert tiling.window_desktop(run, "Files") == 1


class Hyprland:
    """hyprctl in the session: "ok" to a dispatch in Lua if *lua*, to one in
    the old words (a hyprland.conf before 0.57) if *old_words*; its window
    list holds the test window, tiled."""

    def __init__(self, lua, old_words):
        self.lua, self.old_words, self.sent = lua, old_words, []
        self.spec = types.SimpleNamespace(tags=("hyprland",))

    def session(self, *command, check=True):
        if command[-1] == "clients":
            return types.SimpleNamespace(stdout='[{"title": "TT Sink", "fullscreen": 0}]',
                                         stderr="", returncode=0)
        dispatch = command[-1]
        self.sent.append(dispatch)
        taken = self.lua if dispatch.startswith("hl.dsp.") else self.old_words
        return types.SimpleNamespace(stdout="ok\n" if taken else "Invalid dispatcher\n",
                                     stderr="", returncode=0)


@pytest.fixture
def no_waiting(monkeypatch):
    monkeypatch.setattr(tiling, "time", types.SimpleNamespace(sleep=lambda s: None))


@pytest.mark.parametrize("floating, old_words", [
    (True, ["fullscreenstate 0 0", "fullscreenstate 0 0", "setfloating title:^TT Sink$",
            "resizewindowpixel exact 800 600,title:^TT Sink$",
            "movewindowpixel exact 0 0,title:^TT Sink$"]),
    (False, ["settiled title:^TT Sink$"]),
])
def test_with_a_hyprland_conf_the_window_floats_and_tiles_in_the_old_words(
        no_waiting, floating, old_words):
    """Lua alone was sent: on a hyprland.conf every step was refused, the
    window stayed tiled and the centring check failed for no fault of
    TuxTalk's."""
    vm = Hyprland(lua=False, old_words=True)
    assert tiling.float_window(types.SimpleNamespace(vm=vm), "TT Sink", floating) is None
    assert [sent for sent in vm.sent if not sent.startswith("hl.dsp.")] == old_words


def test_with_lua_the_old_words_are_never_sent(no_waiting):
    vm = Hyprland(lua=True, old_words=False)
    assert tiling.float_window(types.SimpleNamespace(vm=vm), "TT Sink", True) is None
    # Full screen and maximized left first, then float, resize and move.
    assert all(sent.startswith("hl.dsp.") for sent in vm.sent) and len(vm.sent) == 5


def test_a_float_refused_both_ways_says_what_hyprland_answered(no_waiting):
    vm = Hyprland(lua=False, old_words=False)
    refused = tiling.float_window(types.SimpleNamespace(vm=vm), "TT Sink", False)
    assert refused == ("hl.dsp.window.float: Invalid dispatcher / "
                       "settiled: Invalid dispatcher")


@pytest.mark.parametrize("tag", ["hyprland", "sway"])
def test_a_compositor_command_that_fails_silently_says_its_error_and_exit_status(
        no_waiting, tag):
    """hyprctl and swaymsg print why they failed (no compositor to talk to)
    on their error output: the report said only "no answer"."""
    failed = types.SimpleNamespace(stdout="", stderr="Couldn't connect to the socket",
                                   returncode=1)
    vm = types.SimpleNamespace(spec=types.SimpleNamespace(tags=(tag,)),
                               session=lambda *_command, check=True: failed)
    refused = tiling.float_window(types.SimpleNamespace(vm=vm), "TT Sink", False)
    assert "Couldn't connect to the socket (exit status 1)" in refused


@pytest.mark.parametrize("centred", [
    (None, "centred"),
    (desktop.Outcome("fail", "it couldn't be made to float: swaymsg: no"), None),
])
def test_a_window_that_cant_be_tiled_again_stops_the_run(monkeypatch, centred):
    """Left floating, the window may be off the middle of the screen the
    later checks click to reach it, so they stop; and when the centring had
    failed too, both are said: the re-tile's refusal was dropped."""
    monkeypatch.setattr(desktop, "refused_with",
                        lambda *_a: desktop.Outcome("pass", "said so"))
    monkeypatch.setattr(desktop, "_centre_floating", lambda _run: centred)
    monkeypatch.setattr(tiling, "float_window",
                        lambda _run, _title, floating: None if floating else "settiled: no")
    with pytest.raises(desktop.Abort, match="settiled: no") as stopped:
        desktop._tiling_centre(types.SimpleNamespace())
    if centred[0]:
        assert centred[0].detail in str(stopped.value)


@pytest.mark.parametrize("stopped_by, retiled, raised", [
    (KeyboardInterrupt, False, KeyboardInterrupt),
    (RuntimeError("ssh: connection lost"), False, desktop.Abort),
    (RuntimeError("ssh: connection lost"), True, RuntimeError),
])
def test_a_centring_check_stopped_midway_keeps_its_own_error(
        monkeypatch, stopped_by, retiled, raised):
    """The Abort for a window left floating was raised inside a finally and
    replaced whatever had stopped the check, a Ctrl+C too. Now Ctrl+C stays
    Ctrl+C, and a harness error still tiles the window again, the Abort
    saying what stopped the check."""
    tiled = []

    def centre(_run):
        raise stopped_by

    def float_window(_run, _title, floating):
        tiled.append(floating)
        return None if retiled else "settiled: no"
    monkeypatch.setattr(desktop, "refused_with",
                        lambda *_a: desktop.Outcome("pass", "said so"))
    monkeypatch.setattr(desktop, "_centre_floating", centre)
    monkeypatch.setattr(tiling, "float_window", float_window)
    with pytest.raises(raised) as stopped:
        desktop._tiling_centre(types.SimpleNamespace())
    if raised is desktop.Abort:
        assert "connection lost" in str(stopped.value) and tiled == [False]
        assert stopped.value.__cause__ is stopped_by


def test_sway_refusing_workspace_one_stops_the_run_saying_why(no_waiting):
    """swaymsg prints why it failed on its error output and exits non-zero:
    the stop says both, and the workspace still in use."""
    def session(*command, check=True):
        if command[:2] == ("swaymsg", "workspace"):
            return types.SimpleNamespace(stdout="", stderr="Unable to connect to sway",
                                         returncode=1)
        return types.SimpleNamespace(stdout='[{"num": 2, "focused": true}]', stderr="",
                                     returncode=0)
    vm = types.SimpleNamespace(spec=types.SimpleNamespace(tags=("sway",)), session=session)
    with pytest.raises(desktop.Abort) as stopped:
        tiling.first_workspace(types.SimpleNamespace(vm=vm))
    assert "workspace 2 in use" in str(stopped.value)
    assert "Unable to connect to sway (exit status 1)" in str(stopped.value)


@pytest.mark.parametrize("answer, frame", [
    ("('tt-sink', '2147483731', '0,0,640,748|0|0,0,1280,800')\n", (0, 0, 640, 748)),
    ("('org.gnome.Nautilus', '7', '0,0,640,748|0|0,0,1280,800')\n", None),  # not the test window
    ("('tt-sink', '', '')\n", None),                                          # no frame yet
])
def test_on_gnome_the_test_window_is_measured_by_the_extensions_frame(answer, frame):
    """Zorin's client-side shadow hides the window's place from AT-SPI and
    pads its size: a snap that worked failed the check in every run."""
    vm = types.SimpleNamespace(spec=types.SimpleNamespace(tags=("gnome",)))
    fake = types.SimpleNamespace(vm=vm, window_blind=lambda: None,
                                 dbus=lambda method: types.SimpleNamespace(stdout=answer))
    found = desktop._reported_frame(fake)
    assert (tuple(found) if found else None) == frame
