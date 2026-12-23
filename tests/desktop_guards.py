"""The guards every test runs with that keep it off the user's desktop:
no send countdown on screen, no password check over the accessibility bus,
no explanation windows, no Hugging Face lookups, no reads of GNOME's
settings, no hotkeys in the real KWin or X server, no commands to the user's TuxTalk or services, no sound,
no browser and no media players. conftest loads this module as a pytest
plugin, so every fixture here runs, a new one too.
"""
import os
import threading

import pytest

from tuxtalk.service import recording_state as rs


@pytest.fixture(autouse=True)
def _no_real_send_countdown(monkeypatch, request):
    """No floating label on the user's screen and no Enter left counting down
    between tests. Sends happen at once, on the test's thread, unless a test
    sets a wait itself.
    test_window_messages tests the label itself, with its own fakes."""
    from tuxtalk.service import live_settings as live
    from tuxtalk.ui import screen_message
    from tuxtalk.service import send_countdown
    if request.module.__name__.rpartition(".")[2] != "test_window_messages":
        monkeypatch.setattr(screen_message, "show_over_active_window", lambda *a, **k: None)
        monkeypatch.setattr(screen_message, "hide", lambda *a, **k: None)
        monkeypatch.setattr(screen_message, "relabel", lambda *a, **k: None)
    monkeypatch.setattr(live, "press_enter_delay", 0.0)
    # "Right away" on the test's own thread, so a test sees the Enter at once.
    monkeypatch.setattr(send_countdown, "_send_right_away", send_countdown._send)
    monkeypatch.setattr(send_countdown, "_pending", None)
    monkeypatch.setattr(send_countdown, "_told_unknown_window", False)
    monkeypatch.setattr(send_countdown, "_owed", None)
    monkeypatch.setattr(send_countdown, "_begun", 0)        # no recording begun since
    monkeypatch.setattr(send_countdown, "_held_for", 0)
    monkeypatch.setattr(send_countdown, "_keys_down", set())
    monkeypatch.setattr(rs.state, "sent", None)
    # A recording of its own for each test, and no last dictation. Where an
    # earlier test's text "landed" must not stop this test's send, nor its
    # held-back mark. A test that fakes the typing has its words in a browser
    # window the desktop named, where an automatic Enter may go.
    from tuxtalk.desktop import focused_window
    monkeypatch.setattr(rs.state, "last_inserted_where", (None, None))
    monkeypatch.setattr(rs.state, "current", rs.Recording(rs.Message(
        focused_window.Destination("test-browser", ("tray", "{test window}")))))
    monkeypatch.setattr(rs.state, "last_message", rs.Message())


@pytest.fixture(autouse=True)
def _no_real_password_check(monkeypatch, request):
    """Typing first asks the accessibility bus whether the cursor is in a
    password field, and whether a polkit password prompt is waiting. On the
    user's desktop the answers depend on what they have open;
    test_password_fields fakes them itself. A recording's start wakes the
    focused app on that bus, on a thread that would ask which window has
    the focus at any moment: never here."""
    from tuxtalk.desktop import atspi_helper, focused_window
    monkeypatch.setattr(focused_window, "_polkit_prompt_waiting", lambda: False)
    monkeypatch.setattr(focused_window, "wake_text_reading", lambda: None)
    # Where the window is unknown, whether it's a terminal can't be told either.
    monkeypatch.setattr(focused_window, "unknown_is_terminal", lambda: None)
    if request.module.__name__.rpartition(".")[2] != "test_password_fields":
        monkeypatch.setattr(atspi_helper, "focused_is_password", lambda *a, **k: False)
        # It asks which window has the focus, which tests script answer by answer.
        monkeypatch.setattr(focused_window, "_password_prompt_has_focus", lambda: False)


@pytest.fixture(autouse=True)
def _no_real_explanation_windows(monkeypatch, tmp_path):
    """Never open an explanation window on the user's desktop, and never read
    or write their "don't explain again" choices. Tests that want the window
    record it through explain.open_window themselves."""
    from tuxtalk import explain
    monkeypatch.setattr(explain, "open_window", lambda kind: False)
    monkeypatch.setattr(explain, "_never_path", lambda: str(tmp_path / "explained.json"))


@pytest.fixture(autouse=True)
def _no_hub_lookups(monkeypatch):
    """Never let a test ask Hugging Face about a file: the disk-space check
    looks up a file's ETag when the user's own cache holds a partial
    download. Tests of that hand it their own answer."""
    import huggingface_hub
    import huggingface_hub.file_download

    def _refuse(url, **kwargs):
        pytest.fail(f"a test asked the Hugging Face Hub about {url}")

    # Both names: hf_hub_download calls file_download's own.
    monkeypatch.setattr(huggingface_hub, "get_hf_file_metadata", _refuse)
    monkeypatch.setattr(huggingface_hub.file_download, "get_hf_file_metadata", _refuse)


@pytest.fixture(autouse=True)
def _own_hub_cache(monkeypatch, tmp_path):
    """An empty Hugging Face cache for each test: what one test's download
    leaves there (a file, or the mark that its checksum check is owed) must
    not change what the next one finds."""
    import huggingface_hub.constants
    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_CACHE", str(tmp_path / "hf-cache"))


@pytest.fixture(autouse=True)
def _no_real_gsettings_reads(monkeypatch):
    """GNOME's and IBus's settings read as unset: a test reaching the
    Ctrl+Space or shortcut checks would otherwise go by the computer's own
    shortcuts and input methods. Tests that need answers set their own."""
    from tuxtalk.desktop import gsettings
    monkeypatch.setattr(gsettings, "read", lambda *args: "")


@pytest.fixture(autouse=True)
def _no_real_kwin(monkeypatch):
    """Never let a test register or release hotkeys in the user's live KWin.

    service_launcher.stop_dictation_service() releases them, and on a KDE
    machine running the suite would hand the dev service's F8 back to whatever
    app has focus. Tests of kwin_hotkeys pass their own fake bus.
    """
    from tuxtalk.shortcuts import kwin_hotkeys

    def _refuse():
        raise RuntimeError("tests must not talk to the real KWin")

    monkeypatch.setattr(kwin_hotkeys, "session_bus", _refuse)


@pytest.fixture(autouse=True)
def _no_real_x11_grabs(request, monkeypatch):
    """Never let a test grab keys on the user's X display: in an X11 session
    it would take F8 away from them. test_x11_hotkeys runs its own Xvfb."""
    from tuxtalk.shortcuts import x11_hotkeys
    if request.module.__name__.rpartition(".")[2] != "test_x11_hotkeys":
        monkeypatch.setattr(x11_hotkeys, "claim", lambda cfg: False)


@pytest.fixture(autouse=True)
def _no_real_tuxtalk(monkeypatch):
    """Never let a test send commands to the user's running TuxTalk.

    A second tray asks the running one to show its menu window, so a test of
    the single-instance lock opened the menu on the developer's desktop;
    --toggle could even start a recording. Tests of control pass a fake bus.
    """
    from tuxtalk.tray import control

    def _refuse():
        raise RuntimeError("tests must not talk to the running TuxTalk")

    monkeypatch.setattr(control, "_session_bus", _refuse)


# The user's own dictation services, running as the suite starts (a
# developer's own TuxTalk may run all day): never found, never signalled.
from tuxtalk import service_launcher as _launcher
_USERS_SERVICES = frozenset(_launcher.find_service_pids())


def _users_tuxtalk_processes():
    """Every TuxTalk process of the user's running now: tray, service,
    Preferences."""
    pids = set()
    for entry in os.listdir("/proc"):
        target = entry.isdigit() and _launcher.interpreter_target(
            _launcher.read_argv(int(entry)) or [])
        if target and target[0] == "module" and target[1].startswith(("tuxtalk.", "talktype.")):
            pids.add(int(entry))
    return frozenset(pids - {os.getpid()})


_USERS_TUXTALK = _users_tuxtalk_processes() | _USERS_SERVICES


@pytest.fixture(autouse=True)
def _no_real_services(monkeypatch):
    """Quit, Restart Service, Dictation off and uninstall look for every
    dictation service of the user's (uninstall, every TuxTalk process) and
    stop it, waiting up to 43 s: from a test that would be the user's running
    TuxTalk. Tests with their own process table, or their own processes,
    are unaffected."""
    find, send, end = _launcher.find_service_pids, _launcher._signal, _launcher.end_processes

    def refuse(pid, sig):
        if pid in _USERS_SERVICES:
            raise RuntimeError("tests must not signal the user's dictation service")
        send(pid, sig)

    def end_only_the_tests(pids, *args, **kwargs):
        if set(pids) & _USERS_TUXTALK:
            raise RuntimeError("tests must not end the user's TuxTalk")
        return end(pids, *args, **kwargs)
    monkeypatch.setattr(_launcher, "end_processes", end_only_the_tests)
    monkeypatch.setattr(_launcher, "find_service_pids",
                        lambda: [pid for pid in find() if pid not in _USERS_SERVICES])
    monkeypatch.setattr(_launcher, "_signal", refuse)


# Programs that play sound. TuxTalk's audio ducking runs paplay.
_SOUND_PLAYERS = {"paplay", "aplay", "pw-play", "pw-cat", "canberra-gtk-play", "ffplay", "mpv"}
# Programs that open a page or file in the user's own apps.
_OPENERS = {"xdg-open", "gio", "kde-open", "kde-open5", "gnome-open"}


def _no_players_or_openers():
    """No test may play sound on the user's speakers or open a page in the
    user's apps, for the whole run.

    Installed once, as the suite loads this module, and never undone. A fixture's patch
    is put back when its test ends, while a beep the test asked for can still
    be waiting on the sound thread; it then played on the real output. Every
    sounddevice stream that plays (OutputStream, Stream, the Raw ones, and
    play(), which opens an OutputStream) is refused where they all start, in
    _StreamBase; recording streams still open. Starting a sound player is
    refused too, by the program's name where it comes first; one started
    through a shell or env still finds no sound server (the environment
    conftest.py sets at its top). Programs that open pages in the user's apps
    (_OPENERS) are refused the same way."""
    import subprocess
    import sounddevice
    open_stream = sounddevice._StreamBase.__init__

    def refuse_output(self, kind, *args, **kwargs):
        if kind != "input":
            raise RuntimeError("tests must not play sound")
        open_stream(self, kind, *args, **kwargs)
    sounddevice._StreamBase.__init__ = refuse_output

    start_program = subprocess.Popen.__init__

    def refuse_players(self, args, *rest, **kwargs):
        first = args[0] if isinstance(args, (list, tuple)) and args else str(args).split(" ")[0]
        name = os.path.basename(str(first))
        if name in _SOUND_PLAYERS:
            raise RuntimeError(f"tests must not play sound: {first}")
        if name in _OPENERS:
            raise RuntimeError(f"tests must not open real pages: {first}")
        start_program(self, args, *rest, **kwargs)
    subprocess.Popen.__init__ = refuse_players


_no_players_or_openers()


def _play_to_nobody(samples, rate, device, called_off=None):
    """Stands in for beeps._play: the sound plays at once, and silently."""


def drain_sounds(submit, wait):
    """Whether every sound asked for so far played, and whoever asked for it
    was told, within 5 s each. *wait* (beeps.wait_until_played) waits until
    each is over, which leaves the queue empty, so *submit* (beeps._submit)
    then pushes none of them out of it with a job of its own. The sound
    thread gets to that job only once the callback of the last sound before
    it has returned."""
    if not wait(5):
        return False
    drained = threading.Event()
    submit(drained.set, "the end of a test", threading.Event())
    return drained.wait(5)


@pytest.fixture(autouse=True)
def _no_real_sound(request, monkeypatch, _dictation_state_put_back):
    """Sounds go to a player that plays nothing (test_beeps brings a fake
    sound system of its own), and every sound a test asked for is over, and
    whoever asked told so, before the test's fakes are put back: a beep left
    on the sound thread would otherwise run against whatever the next test
    has. The queue drained is the real one, and waited for with the real
    wait, even where the test faked them. Asking for conftest's
    _dictation_state_put_back sets it up first, so it puts the dictation
    state back only once the last callback has run."""
    from tuxtalk.audio import beeps
    submit, wait = beeps._submit, beeps.wait_until_played
    if request.module.__name__.rpartition(".")[2] != "test_beeps":
        monkeypatch.setattr(beeps, "output_device", lambda samplerate: (None, samplerate))
        monkeypatch.setattr(beeps, "_play", _play_to_nobody)
    yield
    if not drain_sounds(submit, wait):
        pytest.fail("a sound the test asked for was still playing after it")


@pytest.fixture(autouse=True)
def _no_real_browser(monkeypatch):
    """Starting a real app or opening a page through these Python calls
    fails the test (a link handler did both); fake app_launcher.open_uri.
    GTK's own link handler, in C, isn't reached from here: a test that emits
    activate-link connects a last handler of its own (test_web_links)."""
    from gi.repository import Gio, Gtk
    from tuxtalk.apps.app_finder import DesktopAppInfo
    def _refuse(*_args, **_kwargs):
        raise AssertionError("tests must not start real apps or open real pages")
    for owner, name in ((DesktopAppInfo, "launch_uris_as_manager"),
                        (DesktopAppInfo, "launch_uris_as_manager_with_fds"),
                        (Gio.AppInfo, "launch_default_for_uri"), (Gtk, "show_uri_on_window")):
        monkeypatch.setattr(owner, name, _refuse)


@pytest.fixture(autouse=True)
def _no_real_media_players(monkeypatch):
    """Never let a test pause the user's music.

    Tests that run the service's settings reload turn pause_media on, and later
    tests call the real start_recording. Tests of media_pause pass a fake bus.
    """
    from tuxtalk.sound import media_pause

    def _refuse(self):
        raise RuntimeError("tests must not talk to real media players")

    monkeypatch.setattr(media_pause.SessionBus, "_bus", _refuse)
