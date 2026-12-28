"""Updates that install themselves (tray/self_update.py), from the daily
check to the restart, and never a restart that gets in somebody's way."""
import gc
import math
from types import SimpleNamespace

import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from tuxtalk import __version__, config  # noqa: E402
from tuxtalk.install import (auto_update, dnf_updates, update_install, update_offers,  # noqa: E402
                             update_ui)
from tuxtalk.tray import self_update, service, startup_notices  # noqa: E402
from tuxtalk.tray.tray import DictationTray  # noqa: E402

FOUND = {"latest_version": "99.0.0", "release": {
    "appimage_url": "https://example.invalid/TuxTalk-v99.0.0-x86_64.AppImage",
    "appimage_name": "TuxTalk-v99.0.0-x86_64.AppImage",
    "checksums_url": "https://example.invalid/SHA256SUMS.txt"}}
QUIET_FOR = self_update.dictating_mark.quiet_for         # the clock fixture replaces it
DOWNLOADED = update_install.Downloaded("/updates/TuxTalk.AppImage", "a" * 64, 7)


class Tray(DictationTray):
    """The tray's automatic updates, with no icon, menu or service: what
    happened, in order, in .did."""

    def __init__(self):
        self._quitting = self._uninstalling = self._restarting = False
        self._applying_preset = self.onboarding_in_progress = False
        self._dictation_on = True
        self.running, self.ready = True, 4242
        self.did = []

    def is_service_running(self, scan=True):
        return self.running

    def _ready_service_pid(self):
        return self.ready

    def _show_update_result_dialog(self, result):
        self.did.append("asks")

    def restart_app(self, _=None):
        self.did.append("restarts")


@pytest.fixture
def clock(monkeypatch):
    """GLib's timers and idle calls, run by hand: clock.look() makes one round.
    Threads run at once. .quiet is how long nothing was dictated."""
    timers = []
    clock = SimpleNamespace(timers=timers, quiet=math.inf, window=False, helper=False, now=0)

    class Now:
        def __init__(self, target, args=(), daemon=None, name=None):
            self._run = lambda: target(*args)

        def start(self):
            self._run()

        def join(self):
            pass

    def look():
        clock.now += self_update.LOOK_S
        for fn in list(timers):
            timers.remove(fn)
            if fn():
                timers.append(fn)
    clock.look = look
    monkeypatch.setattr(self_update, "threading", SimpleNamespace(Thread=Now))
    monkeypatch.setattr(self_update, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(service, "threading", SimpleNamespace(Thread=Now))
    monkeypatch.setattr(self_update.GLib, "idle_add", lambda fn, *args: fn(*args))
    monkeypatch.setattr(self_update.GLib, "timeout_add_seconds",
                        lambda seconds, fn: timers.append(fn))
    monkeypatch.setattr(self_update.dictating_mark, "quiet_for", lambda service_runs: clock.quiet)
    monkeypatch.setattr(self_update, "window_open", lambda: clock.window)
    monkeypatch.setattr(update_offers, "updating_helper", lambda: clock.helper)
    return clock


@pytest.fixture
def tray(monkeypatch, clock):
    """A Tray whose downloads and installs work, on an AppImage with
    automatic updates on."""
    tray = Tray()
    monkeypatch.setattr(auto_update, "possible", lambda: True)
    config.save_changes(auto_install_updates=True)
    monkeypatch.setattr(update_install, "download_update",
                        lambda *a, **k: tray.did.append("downloads") or DOWNLOADED)
    monkeypatch.setattr(update_install, "install_appimage_update",
                        lambda downloaded: tray.did.append("installs") or (True, ""))
    return tray


def test_an_appimage_goes_in_and_restarts_without_a_question(tray, clock):
    tray._daily_check_found(FOUND)
    clock.look()
    clock.look()
    assert tray.did == ["downloads", "installs", "restarts"]
    assert config.load_config().auto_update_tried == "99.0.0"


def test_told_about_updates_it_asks_as_before(tray):
    config.save_changes(auto_install_updates=False)
    tray._daily_check_found(FOUND)
    assert tray.did == ["asks"]


def test_a_version_that_didnt_start_is_asked_about_not_fetched_every_day(tray, clock):
    """TuxTalk went back to the version before: the next daily check finds
    the same update again."""
    config.save_changes(auto_update_tried="99.0.0")
    tray._daily_check_found(FOUND)
    clock.look()
    assert tray.did == ["asks"]


@pytest.fixture
def new_version_starts(monkeypatch):
    """new_version_starts(): the first start of version 99.0.0; what it said
    in notifications and by opening What's new is in .said."""
    said = []
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, body: said.append(title))

    def start():
        with monkeypatch.context() as new:
            new.setattr(startup_notices.whats_new, "show_once",
                        lambda: said.append("What's new") or True)
            new.setattr(auto_update, "__version__", "99.0.0")
            new.setattr(startup_notices, "__version__", "99.0.0")
            startup_notices._show_update_complete_once()
    start.said = said
    return start


def test_an_older_copy_started_every_day_fetches_the_version_once(
        tray, clock, new_version_starts):
    """Started from the user's own start-up line, or put back by hand, it
    downloaded, restarted and said "It updated by itself" every single day."""
    for _day in range(3):
        tray._daily_check_found(FOUND)
        clock.look()
        clock.look()
        new_version_starts()
    assert tray.did == ["downloads", "installs", "restarts", "asks", "asks"]
    assert new_version_starts.said == ["TuxTalk is now version 99.0.0", "What's new", "What's new"]


def test_a_download_that_failed_one_day_is_no_try(tray, clock, monkeypatch, new_version_starts):
    """The window asked that day, and the next day's download went in by
    itself without a word, only What's new."""
    works = update_install.download_update
    monkeypatch.setattr(update_install, "download_update", lambda *a, **k: None)
    tray._daily_check_found(FOUND)
    monkeypatch.setattr(update_install, "download_update", works)
    tray._daily_check_found(FOUND)
    clock.look()
    clock.look()
    new_version_starts()
    assert tray.did == ["asks", "downloads", "installs", "restarts"]
    assert new_version_starts.said == ["TuxTalk is now version 99.0.0"]


def test_one_that_didnt_start_and_was_then_installed_by_hand(
        monkeypatch, message_boxes, new_version_starts):
    """The same day, before a daily check: it was said to have updated by itself."""
    auto_update.note_tried("99.0.0")
    monkeypatch.setattr(update_install, "check_just_updated", lambda: __version__)
    startup_notices._show_update_complete_once()
    assert [box.title for box in message_boxes.shown] == ["The update didn't start"]
    new_version_starts()
    assert new_version_starts.said == ["What's new"]


@pytest.mark.parametrize("broken", ["download_update", "install_appimage_update"])
def test_an_update_that_cant_be_had_is_asked_about(tray, clock, monkeypatch, broken):
    failed = {"download_update": lambda *a, **k: None,
              "install_appimage_update": lambda downloaded: (False, "No space left on device")}
    monkeypatch.setattr(update_install, broken, failed[broken])
    tray._daily_check_found(FOUND)
    clock.look()
    clock.look()
    assert tray.did[-1] == "asks" and "restarts" not in tray.did


def test_a_release_without_an_appimage_is_asked_about(tray):
    tray._daily_check_found({**FOUND, "release": {}})
    assert tray.did == ["asks"]


@pytest.mark.parametrize("busy, over", [
    (("clock", "quiet", 0), 121),                       # dictating, or typing one
    (("clock", "quiet", 30), 121),                      # a pause between two
    (("clock", "window", True), False),
    (("tray", "_dictation_on", False), True),           # a new tray would turn it on
    (("tray", "ready", None), 4242),                    # its model is loading
    (("tray", "onboarding_in_progress", True), False),
    (("tray", "_uninstalling", True), False),
    (("tray", "_restarting", True), False),
    (("tray", "_applying_preset", True), False),        # its downloads
    (("clock", "helper", True), False),                 # root's shell reads it from the tray
])
def test_it_waits_until_tuxtalk_is_left_alone(tray, clock, busy, over):
    what, name, value = busy
    held = {"clock": clock, "tray": tray}[what]
    setattr(held, name, value)
    tray._once_left_alone(tray.restart_app)
    for _ in range(3):
        clock.look()
    assert tray.did == []
    setattr(held, name, over)
    clock.look()
    assert tray.did == ["restarts"]


def test_a_dictation_begun_while_it_was_copied_is_finished_first(tray, clock, monkeypatch):
    def copy(downloaded):
        clock.quiet = 0
        return True, ""
    monkeypatch.setattr(update_install, "install_appimage_update", copy)
    tray._daily_check_found(FOUND)
    clock.look()
    clock.look()
    assert "restarts" not in tray.did
    clock.quiet = 121
    clock.look()
    assert tray.did[-1] == "restarts"


def test_a_service_that_never_starts_doesnt_hold_back_the_fix(tray, clock):
    """An update whose dictation service crashes is what the next one mends."""
    tray.running, tray.ready = False, None
    tray._once_left_alone(tray.restart_app)
    clock.look()
    assert tray.did == ["restarts"]


def test_afterwards_one_notification_says_so_and_whats_new_waits(monkeypatch, message_boxes):
    """Nobody is waiting for it, and somebody may be writing: no box to
    click away, no window over their work."""
    said, news = [], []
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, body: said.append(title))
    monkeypatch.setattr(startup_notices.whats_new, "show_once", lambda: news.append(1) or True)
    config.save_changes(auto_update_tried=__version__)
    startup_notices._show_update_complete_once()
    assert said == [f"TuxTalk is now version {__version__}"]
    assert news == message_boxes.shown == []
    startup_notices._show_update_complete_once()    # the next start
    assert len(said) == 1 and news


def test_one_turned_off_while_it_waited_stays_out(tray, clock, monkeypatch, tmp_path):
    """It waits for Preferences to close, where the choice is. The 300 MB
    go with it."""
    fetched = tmp_path / "TuxTalk.AppImage"
    fetched.write_bytes(b"new version")
    monkeypatch.setattr(update_install, "download_update", lambda *a, **k: tray.did.append(
        "downloads") or DOWNLOADED._replace(path=str(fetched)))
    clock.window = True
    tray._daily_check_found(FOUND)
    clock.look()
    config.save_changes(auto_install_updates=False)
    clock.window = False
    clock.look()
    clock.look()
    assert tray.did == ["downloads"] and not fetched.exists()
    assert config.load_config().auto_update_tried == ""     # tomorrow's check tells


@pytest.fixture
def dnf(tray, monkeypatch):
    """The tray of an .rpm whose timer is on. dnf puts version 99.0.0 in
    with dnf()."""
    monkeypatch.setattr(dnf_updates, "possible", lambda: True)
    monkeypatch.setattr(dnf_updates, "is_on", lambda: True)
    monkeypatch.setattr(update_ui, "installed_restart_prompt",
                        lambda restart, take_focus=True: tray.did.append(
                            "offers a restart" if take_focus else "asks, off the keyboard"))
    seen = ["99.0.0"]
    tray._upgrade_watch = SimpleNamespace(newly_installed=lambda: seen.pop() if seen else None)
    return tray._offer_restart_after_upgrade


def test_dnfs_update_is_left_to_its_timer_and_asked_about_a_day_later(tray, clock, dnf):
    """A release that needs a new system package is one dnf passes over."""
    tray._daily_check_found(FOUND)
    assert tray.did == [] and clock.timers == []
    tray._daily_check_found(FOUND)
    assert tray.did == ["asks"]


def test_what_dnf_installed_is_restarted_into_in_the_next_pause(tray, clock, dnf):
    """Until then TuxTalk runs half old and half new: two minutes were long."""
    clock.quiet = 5
    dnf()
    clock.look()
    assert tray.did == []
    clock.quiet = 15
    clock.look()
    assert tray.did == ["restarts"] and clock.timers == []


@pytest.mark.parametrize("busy", [("clock", "quiet", 5), ("clock", "window", True),
                                  ("tray", "_dictation_on", False)])
def test_without_a_pause_it_asks_after_ten_minutes(tray, clock, dnf, busy):
    """Somebody dictating all day got neither a restart nor a word."""
    what, name, value = busy
    setattr({"clock": clock, "tray": tray}[what], name, value)
    dnf()
    for _ in range(10 * 60 // self_update.LOOK_S - 1):
        clock.look()
    assert tray.did == []
    clock.look()
    clock.look()
    assert tray.did == ["asks, off the keyboard"] and clock.timers == []
    assert config.load_config().auto_update_told == "99.0.0"    # no notice on top


def test_the_question_never_comes_up_over_a_dictation(tray, clock, dnf):
    """After ten minutes without a pause somebody is most likely dictating:
    it opened over the text, and a dictated space pressed Later."""
    clock.quiet = 0
    dnf()
    for _ in range(3 * 60 * 60 // self_update.LOOK_S):          # dictating for three hours
        clock.look()
    assert tray.did == []
    clock.quiet = 1                                             # between two sentences
    clock.look()
    assert tray.did == []
    clock.quiet = 2
    clock.look()
    assert tray.did == ["asks, off the keyboard"] and clock.timers == []


def test_where_no_dictation_can_be_told_it_asks_all_the_same(tray, clock, dnf, monkeypatch):
    """TuxTalk would have stayed half old and half new without a word."""
    monkeypatch.setattr(self_update.dictating_mark, "has_a_place", lambda: False)
    clock.quiet = 0
    dnf()
    for _ in range(10 * 60 // self_update.LOOK_S + 1):
        clock.look()
    assert tray.did == ["asks, off the keyboard"]


def test_quit_ends_the_wait_for_a_gap(tray, clock, dnf):
    clock.quiet = 0
    dnf()
    for _ in range(10 * 60 // self_update.LOOK_S + 1):
        clock.look()
    tray._quitting = True
    clock.quiet = 60
    clock.look()
    assert tray.did == [] and clock.timers == []


def test_with_the_timer_off_an_upgrade_is_only_offered(tray, clock, dnf, monkeypatch):
    monkeypatch.setattr(dnf_updates, "is_on", lambda: False)
    dnf()
    assert tray.did == ["offers a restart"] and clock.timers == []


def test_without_a_place_for_the_mark_it_asks(tray, monkeypatch):
    """No dictation could be told there, so it would have waited for good,
    after downloading 300 MB at every start."""
    monkeypatch.setattr(self_update.dictating_mark, "has_a_place", lambda: False)
    tray._daily_check_found(FOUND)
    assert tray.did == ["asks"]


def test_a_missing_mark_holds_it_back_only_while_a_service_runs(tray, clock, monkeypatch):
    monkeypatch.setattr(self_update.dictating_mark, "quiet_for", QUIET_FOR)
    tray._once_left_alone(tray.restart_app)
    clock.look()
    assert tray.did == []                   # it can't mark a dictation: maybe one is under way
    tray.running, tray.ready = False, None
    clock.look()
    assert tray.did == ["restarts"]


def test_quit_ends_the_waiting(tray, clock):
    tray._daily_check_found(FOUND)
    tray._quitting = True
    clock.look()
    assert tray.did == ["downloads"] and clock.timers == []


@pytest.fixture
def no_windows():
    """No window on screen that another test left there."""
    for window in Gtk.Window.list_toplevels():
        window.hide()


def test_the_trays_own_menu_and_icon_arent_windows(tray_menu, no_windows, monkeypatch):
    """On a desktop with the old kind of tray, GTK shows the icon in a
    window that never closes: no update would ever have gone in there."""
    monkeypatch.setattr(self_update, "own_pids", lambda: [])
    icon = Gtk.StatusIcon.new_from_icon_name("microphone-sensitivity-high")
    assert any(window.get_visible() for window in Gtk.Window.list_toplevels())
    assert not self_update.window_open()
    icon.set_visible(False)


def test_the_look_at_the_windows_pauses_the_garbage_collector(no_windows, monkeypatch):
    """It runs every few seconds while an update waits: a window collected in
    the middle of it crashed the test run (pygobject#544)."""
    collecting = []
    monkeypatch.setattr(self_update, "own_pids", lambda: [])
    monkeypatch.setattr(self_update.Gtk.Window, "list_toplevels",
                        lambda: collecting.append(gc.isenabled()) or [])
    assert not self_update.window_open()
    assert collecting == [False] and gc.isenabled()


def test_a_window_of_the_trays_or_of_another_program_of_tuxtalks_counts(
        no_windows, monkeypatch):
    argv = {1: ["/usr/bin/python3", "-m", "tuxtalk.app"],
            2: ["/usr/bin/python3", "-m", "tuxtalk.tray"], 3: ["vim", "tuxtalk.prefs"]}
    monkeypatch.setattr(self_update, "own_pids", lambda: list(argv))
    monkeypatch.setattr(self_update, "read_argv", argv.get)
    assert not self_update.window_open()
    window = Gtk.Window()
    window.show()
    assert self_update.window_open()
    window.destroy()
    argv[4] = ["/usr/bin/python3", "-m", "tuxtalk.prefs", "--tab=system"]
    assert self_update.window_open()
