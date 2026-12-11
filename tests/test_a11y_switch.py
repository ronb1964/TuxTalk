"""The desktop's accessibility switch (org.a11y.Status IsEnabled): turned on
only with the user's yes, kept on until they turn it off, and turned off
by TuxTalk only if TuxTalk turned it on (a11y_switch)."""
import types

import pytest
from gi.repository import GLib

from tuxtalk import a11y_switch, startup_notices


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
    otherwise (shell_state), whether the user has it turned on (enabled,
    GNOME's enabled-extensions) and all extensions held off (all_off); the
    messages shown, with their text. The look at the extension runs at
    once, on this thread."""
    from tuxtalk import config, desktop_detect, extension_helper, gnome_extensions
    state = types.SimpleNamespace(running=False, shell_state=2.0, shell_knows=True,
                                  enabled=False, installed=True, all_off=False, shown=[],
                                  texts=[], desktop="gnome", a11y=True)
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.toml"))
    monkeypatch.setattr(desktop_detect, "is_gnome", lambda: state.desktop == "gnome")
    monkeypatch.setattr(desktop_detect, "is_x11_session", lambda env: False)
    monkeypatch.setattr(gnome_extensions, "extension_info", lambda uuid: (
        {"state": 1.0 if state.running else state.shell_state} if state.shell_knows else {}))
    monkeypatch.setattr(gnome_extensions, "is_installed_anywhere", lambda uuid: state.installed)
    monkeypatch.setattr(gnome_extensions, "read_enabled_extensions", lambda timeout=10: (
        [extension_helper.EXTENSION_UUID] if state.enabled else ["other@example.org"]))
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


def test_an_extension_installed_for_everyone_isnt_called_not_installed(gnome_notices):
    """A distribution's package puts it in /usr/share, not the user's own
    folder; GNOME Shell knows it from there."""
    gnome_notices.installed = False
    gnome_notices.notices._say_extension_needed_once()
    [text] = gnome_notices.texts
    assert "not installed" not in text and "Turn it on in the Extensions app" in text


def test_the_system_extension_folder_counts_as_installed(monkeypatch, tmp_path):
    from tuxtalk import extension_helper, gnome_extensions
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_DATA_DIRS", f"{tmp_path / 'local'}:{tmp_path / 'share'}")
    uuid = extension_helper.EXTENSION_UUID
    assert not gnome_extensions.is_installed_anywhere(uuid)
    folder = tmp_path / "share" / "gnome-shell" / "extensions" / uuid
    folder.mkdir(parents=True)
    (folder / "metadata.json").write_text("{}")
    assert gnome_extensions.is_installed_anywhere(uuid)


@pytest.mark.parametrize("shell_state", [3.0, 4.0], ids=["ERROR", "OUT_OF_DATE"])
def test_an_extension_that_cant_run_is_called_not_working(gnome_notices, shell_state):
    """After a GNOME upgrade it stays on the user's list but doesn't run:
    taken for on, nothing was said and the sentence was never fitted."""
    gnome_notices.enabled, gnome_notices.shell_state = True, shell_state
    gnome_notices.notices._say_extension_needed_once()
    [text] = gnome_notices.texts
    assert "not working" in text and "Install it again" in text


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
    from tuxtalk import gnome_extensions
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


def test_turned_on_from_the_start_up_question_it_is_said_once(gnome_notices, monkeypatch):
    """The "Turned on" message already says the extension is needed: the
    notice of its own isn't shown after it, at this start or the next."""
    from gi.repository import Gtk
    from tuxtalk import first_run_marker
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
    gnome_notices.notices.show_after_start(None)
    gnome_notices.notices.show_after_start(None)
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
