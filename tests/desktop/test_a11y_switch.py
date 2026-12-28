"""The desktop's accessibility switch (org.a11y.Status IsEnabled): turned on
only with the user's yes, kept on until they turn it off, and turned off
by TuxTalk only if TuxTalk turned it on (a11y_switch)."""
import types

import pytest
from gi.repository import GLib

from tuxtalk.desktop import a11y_switch
from tuxtalk.tray import startup_notices
from places import ROOT


@pytest.fixture
def desktop(monkeypatch, tmp_path):
    """The switch as the desktop holds it; None: no accessibility bus. What
    TuxTalk remembers goes in a file of its own under *tmp_path*."""
    monkeypatch.setattr(a11y_switch, "state_path", lambda: str(tmp_path / "a11y-switch.json"))
    state = types.SimpleNamespace(on=False, sets=[], screen_reader=False)

    def call(method, args):
        if state.on is None:
            raise GLib.Error("The name org.a11y.Bus was not provided by any .service files")
        if method == "Get":
            return (state.screen_reader if args.unpack()[1] == "ScreenReaderEnabled"
                    else state.on,)
        state.on = args.unpack()[2]
        state.sets.append(state.on)
        return ()
    monkeypatch.setattr(a11y_switch, "_call", call)
    return state


def remembered(answer="", ours=False):
    """What TuxTalk remembers, as if an earlier start had saved it."""
    a11y_switch._save({"answer": answer, "ours": ours})


def test_saying_yes_turns_it_on_and_remembers_it(desktop):
    assert a11y_switch.allow() is True
    assert desktop.on is True
    assert a11y_switch.answer() == "on" and a11y_switch._load()["ours"] is True


def test_saying_yes_when_it_was_already_on_doesnt_make_it_tuxtalks(desktop):
    desktop.on = True
    a11y_switch.allow()
    assert a11y_switch.answer() == "on" and a11y_switch._load()["ours"] is False
    assert desktop.sets == []


def test_it_is_turned_on_again_at_start_after_a_yes(desktop):
    remembered("on", ours=True)
    a11y_switch.keep_on()
    assert desktop.on is True


@pytest.mark.parametrize("answer", ["", "not_now"])
def test_without_a_yes_it_is_never_turned_on(desktop, answer):
    remembered(answer)
    a11y_switch.keep_on()
    assert desktop.sets == []


def test_not_asked_yet_until_the_user_answers(desktop):
    assert a11y_switch.answer() == ""
    a11y_switch.decline()
    assert a11y_switch.answer() == "not_now"


def test_turning_it_off_only_turns_off_what_tuxtalk_turned_on(desktop):
    desktop.on = True
    remembered("on", ours=False)        # a screen reader's, or the user's own
    a11y_switch.decline()
    assert desktop.on is True and a11y_switch.answer() == "not_now"
    remembered("on", ours=True)
    a11y_switch.decline()
    assert desktop.on is False and a11y_switch._load()["ours"] is False


def test_a_damaged_file_counts_as_not_asked(desktop, tmp_path):
    (tmp_path / "a11y-switch.json").write_text("{not json")
    assert a11y_switch.answer() == ""


def test_no_accessibility_bus_is_not_known_and_nothing_breaks(desktop):
    desktop.on = None
    assert a11y_switch.is_on() is None
    assert a11y_switch.allow() is False
    remembered("on", ours=True)
    a11y_switch.keep_on()
    a11y_switch.decline()


def test_a_screen_reader_started_since_keeps_it_on(desktop):
    """TuxTalk turned it on, then a screen reader started: off would cut it out."""
    a11y_switch.allow()
    desktop.screen_reader = True
    a11y_switch.decline()
    assert desktop.on is True
    assert a11y_switch.give_back() is True and desktop.on is True


def test_a_yes_that_cant_be_saved_leaves_the_switch_as_it_was(desktop, monkeypatch):
    """Nothing would remember TuxTalk turned it on, so nothing could turn it off."""
    def full_disk(state):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(a11y_switch, "_save", full_disk)
    assert a11y_switch.allow() is False
    assert desktop.on is False


def test_turning_it_off_says_whether_it_went_off(desktop, monkeypatch):
    a11y_switch.allow()
    monkeypatch.setattr(a11y_switch, "_set", lambda on: False)
    assert not a11y_switch.decline()
    assert a11y_switch._load()["ours"] is True


def test_not_knowing_whether_a_screen_reader_runs_keeps_it_on(desktop, monkeypatch):
    a11y_switch.allow()
    real = a11y_switch._status
    monkeypatch.setattr(a11y_switch, "_status",
                        lambda name: None if name == "ScreenReaderEnabled" else real(name))
    assert not a11y_switch.decline()
    assert desktop.on is True and a11y_switch._load()["ours"] is True


def test_a_no_that_cant_be_saved_turns_it_back_on(desktop, monkeypatch):
    """Else the yes still saved would turn it on again at the next start."""
    a11y_switch.allow()

    def full_disk(state):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(a11y_switch, "_save", full_disk)
    assert not a11y_switch.decline()
    assert desktop.on is True


def test_a_switch_that_wont_turn_on_isnt_remembered_as_tuxtalks(desktop, monkeypatch):
    monkeypatch.setattr(a11y_switch, "_set", lambda on: False)
    assert a11y_switch.allow() is False
    assert a11y_switch._load()["ours"] is False


# --- GNOME: fitting the sentence needs TuxTalk's extension too (issue #66) ----------------

@pytest.fixture
def gnome_notices(monkeypatch, tmp_path):
    """GNOME under Wayland with TuxTalk's extension installed and known to
    GNOME Shell; whether it runs (running) or what Shell says of it
    otherwise (shell_state, and shell_enabled where it says that), whether
    the user has it turned on (enabled, GNOME's enabled-extensions; None:
    unreadable) and all extensions held off (all_off), and whether it is in
    the user's own folder (own) or the distribution's; the messages shown,
    with their text. The look at the extension runs at once, on this
    thread."""
    from tuxtalk import config
    from tuxtalk.desktop import detect as desktop_detect, extension_helper, gnome_extensions
    state = types.SimpleNamespace(running=False, shell_state=2.0, shell_knows=True,
                                  shell_enabled=None, enabled=False, installed=True,
                                  own=True, all_off=False, shown=[], texts=[], desktop="gnome",
                                  a11y=True, shell_version=None)

    def info(uuid):
        if not state.shell_knows:
            return {}
        said = {"state": 1.0 if state.running else state.shell_state}
        return said if state.shell_enabled is None else {**said, "enabled": state.shell_enabled}
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.toml"))
    monkeypatch.setattr(desktop_detect, "is_gnome", lambda: state.desktop == "gnome")
    monkeypatch.setattr(desktop_detect, "is_x11_session", lambda env: False)
    monkeypatch.setattr(gnome_extensions, "extension_info", info)
    monkeypatch.setattr(gnome_extensions, "shell_version", lambda: state.shell_version)
    monkeypatch.setattr(gnome_extensions, "is_installed_anywhere", lambda uuid: state.installed)
    monkeypatch.setattr(gnome_extensions, "is_extension_installed", lambda uuid: state.own)
    monkeypatch.setattr(gnome_extensions, "read_enabled_extensions", lambda timeout=10: (
        None if state.enabled is None
        else [extension_helper.EXTENSION_UUID] if state.enabled else ["other@example.org"]))
    monkeypatch.setattr(gnome_extensions, "user_extensions_disabled",
                        lambda timeout=2: state.all_off)
    monkeypatch.setattr(a11y_switch, "is_on", lambda: state.a11y)
    monkeypatch.setattr(startup_notices, "threading", types.SimpleNamespace(
        Thread=lambda target, **k: types.SimpleNamespace(start=target)))
    monkeypatch.setattr(startup_notices, "GLib", types.SimpleNamespace(
        idle_add=lambda fn, *a: fn(*a)))

    def shown(parent, kind, title, text="", *a, **k):
        state.shown.append(title)
        state.texts.append(text)
    monkeypatch.setattr(startup_notices, "show_message", shown)
    state.notices = startup_notices
    return state


def test_turned_on_on_gnome_says_the_extension_is_needed_too(gnome_notices):
    notices = gnome_notices.notices
    notices.show_a11y_on()
    assert "GNOME extension" in gnome_notices.texts[-1]
    notices._say_extension_needed_once()        # said once, in "Turned on"
    assert gnome_notices.shown == [notices.A11Y_ON_TITLE]
    gnome_notices.running = True
    notices.show_a11y_on()
    gnome_notices.running, gnome_notices.desktop = False, "kde"
    notices.show_a11y_on()
    assert gnome_notices.texts[1:] == [notices.A11Y_ON_BODY, notices.A11Y_ON_BODY]


def test_with_it_already_on_and_the_extension_off_a_start_says_so_once(gnome_notices):
    """Turned on before the "Turned on" message said it, every dictation
    started with a capital and nothing said why."""
    gnome_notices.notices._say_extension_needed_once()
    gnome_notices.notices._say_extension_needed_once()
    assert gnome_notices.shown == [gnome_notices.notices.EXTENSION_NEEDED_TITLE]
    assert "Turn it on in the Extensions app" in gnome_notices.texts[0]


def test_nothing_is_said_with_the_extension_on_or_the_switch_off(gnome_notices):
    gnome_notices.running = True
    gnome_notices.notices._say_extension_needed_once()
    gnome_notices.running, gnome_notices.a11y = False, False
    gnome_notices.notices._say_extension_needed_once()
    assert gnome_notices.shown == []


def test_an_extension_turned_on_but_not_loaded_yet_isnt_called_off(gnome_notices):
    """At login GNOME Shell may not have started its extensions yet, and
    after installing one it waits for the next login: the user has it on,
    so nothing is said, and a later start still looks."""
    gnome_notices.enabled, gnome_notices.shell_knows = True, False
    gnome_notices.notices._say_extension_needed_once()
    gnome_notices.notices.show_a11y_on()
    assert gnome_notices.texts == [gnome_notices.notices.A11Y_ON_BODY]
    gnome_notices.enabled = False
    gnome_notices.notices._say_extension_needed_once()
    assert gnome_notices.shown[-1] == gnome_notices.notices.EXTENSION_NEEDED_TITLE


def test_without_the_extension_installed_it_says_where_to_install_it(gnome_notices):
    """The .deb, .rpm and AUR packages don't install it: the Extensions app
    has nothing to turn on."""
    gnome_notices.installed, gnome_notices.shell_knows = False, False
    gnome_notices.notices._say_extension_needed_once()
    [text] = gnome_notices.texts
    assert "not installed" in text and "Install Extension" in text
    assert "Extensions app" not in text


@pytest.mark.parametrize("version, says_install", [(42, False), (44, False), (45, True),
                                                   (None, True)])
def test_on_a_gnome_too_old_for_it_installing_it_isnt_offered(gnome_notices, version,
                                                               says_install):
    """GNOME 42 to 44 can't run it: "install it" only led to "not made for
    this version of GNOME" after the next login."""
    gnome_notices.installed, gnome_notices.shell_knows = False, False
    gnome_notices.shell_version = version
    gnome_notices.notices._say_extension_needed_once()
    [text] = gnome_notices.texts
    assert ("Install Extension" in text) is says_install
    assert ("needs GNOME 45 or newer" in text) is not says_install


def test_an_extension_installed_for_everyone_isnt_called_not_installed(gnome_notices):
    """A distribution's package puts it in /usr/share, not the user's own
    folder; GNOME Shell knows it from there."""
    gnome_notices.installed = False
    gnome_notices.notices._say_extension_needed_once()
    [text] = gnome_notices.texts
    assert "not installed" not in text and "Turn it on in the Extensions app" in text


@pytest.mark.parametrize("data", ["share", "data-home"])
def test_the_system_extension_folder_counts_as_installed(monkeypatch, tmp_path, data):
    """In a folder of XDG_DATA_DIRS, or of XDG_DATA_HOME, where GNOME Shell
    looks for the user's own."""
    from tuxtalk.desktop import extension_helper, gnome_extensions
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data-home"))
    monkeypatch.setenv("XDG_DATA_DIRS", f"{tmp_path / 'local'}:{tmp_path / 'share'}")
    uuid = extension_helper.EXTENSION_UUID
    assert not gnome_extensions.is_installed_anywhere(uuid)
    folder = tmp_path / data / "gnome-shell" / "extensions" / uuid
    folder.mkdir(parents=True)
    (folder / "metadata.json").write_text("{}")
    assert gnome_extensions.is_installed_anywhere(uuid)


def test_with_xdg_data_home_set_the_extension_is_installed_where_gnome_looks(monkeypatch,
                                                                            tmp_path):
    """GNOME Shell reads the user's extensions from $XDG_DATA_HOME; TuxTalk
    installed into ~/.local/share all the same and then didn't own the
    copy it found, so Install Extension wrote one GNOME never loads."""
    from tuxtalk.desktop import extension_helper, gnome_extensions
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data-home"))
    uuid = extension_helper.EXTENSION_UUID
    folder = tmp_path / "data-home" / "gnome-shell" / "extensions" / uuid
    assert gnome_extensions.extension_folder(uuid) == str(folder)
    folder.mkdir(parents=True)
    (folder / "metadata.json").write_text("{}")
    assert gnome_extensions.is_extension_installed(uuid)


def test_an_extension_that_failed_to_load_is_called_not_working(gnome_notices):
    """After a GNOME upgrade it stays on the user's list but doesn't run:
    taken for on, nothing was said and the sentence was never fitted."""
    gnome_notices.enabled, gnome_notices.shell_state = True, 3.0
    gnome_notices.notices._say_extension_needed_once()
    [text] = gnome_notices.texts
    assert "not working" in text and "Install it again" in text
    assert "Preferences → System → Check for Updates" in text


def test_an_extension_not_made_for_this_gnome_isnt_sent_round_in_circles(gnome_notices):
    """On GNOME 42 to 44 no copy of it can run, so "install it again" came
    back after every reinstall."""
    gnome_notices.enabled, gnome_notices.shell_state = True, 4.0
    gnome_notices.notices._say_extension_needed_once()
    [text] = gnome_notices.texts
    assert "not made for this version of GNOME" in text
    assert "before version 45 can't run it" in text and "Check for Updates" in text
    assert "Install it again" not in text


def test_the_gnome_version_the_notice_names_is_the_extensions_first(gnome_notices):
    import json
    metadata = next(ROOT.glob("gnome-extension/*/metadata.json"))
    first = min(int(v) for v in json.loads(metadata.read_text())["shell-version"])
    assert gnome_notices.notices.EXTENSION_FIRST_GNOME == first


@pytest.mark.parametrize("shell_state", [3.0, 4.0], ids=["ERROR", "OUT_OF_DATE"])
@pytest.mark.parametrize("own", [True, False], ids=["own copy", "distribution's"])
def test_the_extension_notice_names_only_buttons_preferences_lets_you_use(gnome_notices,
                                                                          shell_state, own):
    """Uninstall Extension (and Update Extension) work on the user's own
    copy only, greyed out for one the distribution installed."""
    from tuxtalk.desktop import extension_helper
    gnome_notices.enabled, gnome_notices.shell_state, gnome_notices.own = True, shell_state, own
    gnome_notices.notices._say_extension_needed_once()
    [text] = gnome_notices.texts
    assert extension_helper.is_extension_installed() is own     # what greys the button
    assert ("Uninstall Extension" in text) is (own and shell_state == 3.0)
    assert ("distribution" in text) is not own
    if not own:
        assert "Install Extension" in text and "Check for Updates" not in text


def test_an_extension_shell_says_is_off_is_said_without_gnomes_settings(gnome_notices):
    """The Flatpak can't read GNOME's settings (no schema for them), but
    GNOME Shell says the extension is off: nothing was said."""
    gnome_notices.enabled, gnome_notices.shell_enabled = None, False
    gnome_notices.notices._say_extension_needed_once()
    [text] = gnome_notices.texts
    assert "Turn it on in the Extensions app" in text


def test_an_extension_an_older_gnome_shell_says_is_disabled_is_said_off(gnome_notices):
    """GNOME 44 and older send only its state, DISABLED: with GNOME's
    settings unreadable nothing was said."""
    gnome_notices.enabled, gnome_notices.shell_state = None, 2.0
    gnome_notices.notices._say_extension_needed_once()
    [text] = gnome_notices.texts
    assert "Turn it on in the Extensions app" in text


def test_an_extension_an_older_gnome_shell_is_still_loading_isnt_called_off(gnome_notices):
    """INITIALIZED, or ENABLING: on its way to running, the settings say."""
    for state in (6.0, 8.0):
        gnome_notices.enabled, gnome_notices.shell_state = None, state
        gnome_notices.notices._say_extension_needed_once()
    assert gnome_notices.texts == []


def test_an_extension_shell_has_on_but_not_started_yet_isnt_called_off(gnome_notices):
    gnome_notices.enabled, gnome_notices.shell_enabled = False, True
    gnome_notices.notices._say_extension_needed_once()
    assert gnome_notices.texts == []


def test_extensions_switched_off_as_a_whole_are_said(gnome_notices):
    """GNOME's own switch for all extensions holds every one off, whatever
    the list of those turned on says."""
    gnome_notices.enabled, gnome_notices.all_off = True, True
    gnome_notices.notices._say_extension_needed_once()
    [text] = gnome_notices.texts
    assert "like all your extensions" in text


def test_the_look_at_the_extension_doesnt_hold_up_the_start(gnome_notices, monkeypatch):
    """GNOME Shell and GNOME's settings can take seconds to answer, and the
    look is made from GTK's thread: the tray's start and Preferences froze
    meanwhile. It's made on a thread of its own, the notice shown on GTK's."""
    import queue
    import threading
    from tuxtalk.desktop import gnome_extensions
    answer = threading.Event()
    idle = queue.Queue()
    monkeypatch.setattr(startup_notices, "threading", threading)
    monkeypatch.setattr(startup_notices, "GLib", types.SimpleNamespace(
        idle_add=lambda fn, *a: idle.put((fn, a))))
    monkeypatch.setattr(gnome_extensions, "extension_info",
                        lambda uuid: answer.wait(5) and {})
    gnome_notices.installed = False
    shown_on = []
    monkeypatch.setattr(startup_notices, "show_message", lambda *a, **k: shown_on.append(
        threading.current_thread() is threading.main_thread()))
    gnome_notices.notices._say_extension_needed_once()      # returns before Shell answers
    assert shown_on == [] and idle.empty()
    answer.set()
    fn, args = idle.get(timeout=5)
    fn(*args)
    assert shown_on == [True]


def test_turned_on_shown_a_moment_later_leaves_the_keyboard_alone(gnome_notices,
                                                                  monkeypatch):
    """It waits for the look at the extension, and by then the user may
    be dictating: taking the keyboard sent the words into the message."""
    import queue
    idle = queue.Queue()
    monkeypatch.setattr(startup_notices, "GLib", types.SimpleNamespace(
        idle_add=lambda fn, *a: idle.put((fn, a))))
    took_focus = []
    monkeypatch.setattr(startup_notices, "show_message",
                        lambda *a, **k: took_focus.append(k.get("take_focus", True)))
    gnome_notices.notices.show_a11y_on()
    assert took_focus == []
    fn, args = idle.get(timeout=5)
    fn(*args)
    assert took_focus == [False]


def test_turned_on_over_preferences_takes_the_keyboard(gnome_notices, monkeypatch):
    """Modal to Preferences, whose tickbox turned it on: left without the
    keyboard, neither it nor Preferences answered a key."""
    took_focus = []
    monkeypatch.setattr(startup_notices, "show_message",
                        lambda *a, **k: took_focus.append(k.get("take_focus", True)))
    gnome_notices.notices.show_a11y_on(object())
    assert took_focus == [True]


def test_turned_on_from_the_start_up_question_it_is_said_once(gnome_notices, monkeypatch):
    """The "Turned on" message already says the extension is needed: the
    notice of its own isn't shown after it, at this start or the next.
    Each look runs on a thread of its own and either may finish first:
    here the later one is handed to GTK first."""
    from gi.repository import Gtk
    from tuxtalk.first_run import marker as first_run_marker
    idle = []
    monkeypatch.setattr(startup_notices, "GLib", types.SimpleNamespace(
        idle_add=lambda fn, *a: idle.append((fn, a))))
    monkeypatch.setattr(first_run_marker, "is_first_run", lambda: False)
    monkeypatch.setattr(a11y_switch, "keep_on", lambda: None)
    monkeypatch.setattr(a11y_switch, "answer", lambda: "")
    monkeypatch.setattr(a11y_switch, "is_on", lambda: gnome_notices.a11y)
    monkeypatch.setattr(a11y_switch, "allow", lambda: True)
    gnome_notices.a11y = False
    answers = iter([Gtk.ResponseType.OK, None])

    def shown(parent, kind, title, text="", *a, **k):
        gnome_notices.shown.append(title)
        gnome_notices.a11y = True                   # Turn On turned it on
        return next(answers)
    monkeypatch.setattr(gnome_notices.notices, "show_message", shown)
    for name in ("_show_update_complete_once", "_show_rename_notice_once",
                 "_offer_chosen_ai_model_once"):
        monkeypatch.setattr(gnome_notices.notices, name, lambda *a: None)
    for _start in range(2):
        gnome_notices.notices.show_after_start(None)
        while idle:
            fn, args = idle.pop()
            fn(*args)
    notices = gnome_notices.notices
    assert gnome_notices.shown == [notices.A11Y_QUESTION_TITLE, notices.A11Y_ON_TITLE]


def test_a_failed_accessibility_offer_still_gives_the_extension_notice(gnome_notices,
                                                                       monkeypatch):
    def broken():
        raise RuntimeError("no accessibility bus")
    monkeypatch.setattr(gnome_notices.notices, "offer_a11y_switch_at_start", broken)
    for name in ("_show_update_complete_once", "_show_rename_notice_once",
                 "_offer_chosen_ai_model_once"):
        monkeypatch.setattr(gnome_notices.notices, name, lambda *a: None)
    gnome_notices.notices.show_after_start(None)
    assert gnome_notices.shown == [gnome_notices.notices.EXTENSION_NEEDED_TITLE]
