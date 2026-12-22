"""The welcome screen's install buttons: no frozen window, honest results.

Package installs and the pkexec script can take up to five minutes, so they
run off the GTK thread. Fix Typing must not report "Device permissions
configured" and disable itself when the fix failed. Raw installer output is
escaped before it goes into Pango markup.
"""
import threading

import pytest
from gi.repository import Gdk, GLib, Gtk

from tuxtalk.hotkeys import hotkey_helper, secure_input, uinput_helper
from tuxtalk.first_run import welcome_dialog as wd


@pytest.fixture
def dialog(welcome_screen):
    """Permissions needed: the typing section shows."""
    return welcome_screen(typing_ok=False)


def test_a_failed_fix_is_reported_and_can_be_retried(dialog, monkeypatch):
    """Said in a box as success is, so a screen reader reads it out too: a
    changed label alone is never announced."""
    warned = []
    monkeypatch.setattr(wd, "show_message",
                        lambda parent, kind, title, text="", **k: warned.append((kind, text)))
    button = dialog.fix_typing_button
    outcome = {"results": ["❌ Permissions: udevadm not found"], "typing_set_up": False,
               "cancelled": False, "needs_restart": False, "sees_no_keyboard": False}
    dialog._finish_fix_typing(button, outcome)
    assert button.get_sensitive()
    assert "Fix Typing" in button.get_label()
    assert "udevadm not found" in dialog.typing_status_label.get_text()
    assert "permissions configured" not in dialog.typing_status_label.get_text().lower()
    assert [kind for kind, text in warned] == [Gtk.MessageType.WARNING]
    assert "udevadm not found" in warned[0][1]


@pytest.mark.parametrize("helper, title", [(None, "Typing Setup Didn't Work"),
                                           ("1.4", "The Hotkey Helper Wasn't Updated")])
def test_a_fix_that_raised_is_said_in_a_box_named_for_its_button(dialog, monkeypatch, helper,
                                                                 title):
    """Update Helper's failure was titled "Typing Setup Didn't Work"."""
    warned = []
    monkeypatch.setattr(wd, "show_message",
                        lambda parent, kind, title, text="", **k: warned.append((title, text)))
    dialog.outdated_helper = helper
    dialog._finish_fix_typing(dialog.fix_typing_button, RuntimeError("pkexec vanished"))
    [(said_title, text)] = warned
    assert said_title == title and text.startswith("Error: pkexec vanished")


def test_a_cancelled_password_prompt_needs_no_box(dialog, monkeypatch):
    warned = []
    monkeypatch.setattr(wd, "show_message", lambda *a, **k: warned.append(a))
    dialog._finish_fix_typing(dialog.fix_typing_button, {
        "results": ["⚠️ Permissions setup cancelled"], "typing_set_up": False,
        "cancelled": True, "needs_restart": False, "sees_no_keyboard": False})
    assert warned == []


def test_a_failed_portaudio_install_is_said_in_a_box(needs_portaudio, monkeypatch):
    warned = []
    monkeypatch.setattr(wd, "show_message",
                        lambda parent, kind, title, text="", **k: warned.append((kind, text)))
    d = needs_portaudio
    d._finish_install_portaudio(d.install_portaudio_button, (False, "dnf: no such package"))
    d._finish_install_portaudio(d.install_portaudio_button, (False, "Installation cancelled"))
    assert [kind for kind, text in warned] == [Gtk.MessageType.WARNING]
    assert "no such package" in warned[0][1]


def test_a_cancelled_fix_says_so(monkeypatch):
    monkeypatch.setattr(uinput_helper, "fix_permissions",
                        lambda: (False, "Authentication was cancelled.", True))
    result = wd._fix_typing_steps()
    assert not result["typing_set_up"] and not result["needs_restart"]
    assert result["cancelled"] is True
    assert "cancelled" in result["results"][0]


def test_status_text_is_escaped_and_short():
    text = "Installation failed:\n<stdin>: a & b\n" + "\n".join(f"line {i}" for i in range(30))
    markup = wd._status_markup(text, "#f44336")
    assert "&lt;stdin&gt;" in markup and "&amp;" in markup
    assert "line 29" not in markup and "…" in markup
    assert Gtk.Label().set_markup(markup) is None  # valid markup


def test_installs_run_off_the_gtk_thread(dialog, monkeypatch):
    queued = []
    monkeypatch.setattr(wd.GLib, "idle_add", lambda fn, *a: queued.append((fn, a)))
    started = threading.Event()
    release = threading.Event()
    worker = {}

    def work():
        worker["thread"] = threading.current_thread()
        started.set()
        release.wait(2)
        return "done"

    finished = []
    dialog._run_in_background(work, finished.append)
    assert started.wait(2)
    assert worker["thread"] is not threading.main_thread()
    assert not dialog.continue_button.get_sensitive()   # "Set it up" waits
    release.set()
    worker["thread"].join(2)
    fn, args = queued.pop()
    fn(*args)
    assert finished == ["done"]
    assert dialog.continue_button.get_sensitive()


def test_nothing_is_updated_after_the_window_closed(dialog, monkeypatch):
    queued = []
    monkeypatch.setattr(wd.GLib, "idle_add", lambda fn, *a: queued.append((fn, a)))
    finished = []
    done = threading.Event()
    dialog._run_in_background(lambda: done.set() or 1, finished.append)
    assert done.wait(2)
    for _ in range(100):
        if queued:
            break
        threading.Event().wait(0.01)
    dialog._closed = True
    fn, args = queued.pop()
    fn(*args)
    assert finished == []


def test_installs_run_one_at_a_time(dialog, monkeypatch):
    """Started together, Install PortAudio and Fix Typing would put two
    password prompts up at once."""
    monkeypatch.setattr(wd.GLib, "idle_add", lambda fn, *a: None)
    first_running = threading.Event()
    release_first = threading.Event()
    second_started = threading.Event()

    def first():
        first_running.set()
        release_first.wait(2)

    dialog._run_in_background(first, lambda outcome: None)
    assert first_running.wait(2)
    dialog._run_in_background(second_started.set, lambda outcome: None)
    assert not second_started.wait(0.2)      # waits for the first install
    release_first.set()
    assert second_started.wait(2)


# --- "Set it up" runs the typing fix it needs (fedora44-KDE test, 2026-10-13) ---
# The Fix Typing button sat below the window's edge at 1080p; "Set it up"
# finished onboarding without it, and the hotkey and typing never worked.

@pytest.fixture
def needs_typing_setup(welcome_screen, monkeypatch, message_boxes):
    """The typing step to do; its message boxes answer .boxes.answer (OK),
    and .responses keeps how the screen ended."""
    d = welcome_screen(typing_ok=False)
    d.responses = []
    monkeypatch.setattr(d.dialog, "response", d.responses.append)
    d.boxes = message_boxes
    message_boxes.answer = Gtk.ResponseType.OK
    return d


def _fix_outcome(ok):
    return {"results": [] if ok else ["❌ Permissions: cancelled"], "typing_set_up": ok,
            "cancelled": not ok, "needs_restart": False, "sees_no_keyboard": False}


def test_set_it_up_runs_the_typing_fix_first(needs_typing_setup, monkeypatch):
    d = needs_typing_setup
    ran = []
    monkeypatch.setattr(d, "_on_fix_typing_clicked",
                        lambda button: ran.append(1) or d._finish_fix_typing(button, _fix_outcome(True)))
    d.continue_button.clicked()
    assert ran == [1]
    assert d.responses == [Gtk.ResponseType.OK]


def test_a_cancelled_fix_warns_and_can_go_back(needs_typing_setup, monkeypatch):
    d = needs_typing_setup
    d.boxes.answer = Gtk.ResponseType.CANCEL     # "Go back"
    monkeypatch.setattr(d, "_on_fix_typing_clicked",
                        lambda button: d._finish_fix_typing(button, _fix_outcome(False)))
    d.continue_button.clicked()
    assert d.responses == []
    assert any("won't work" in box.title + box.text for box in d.boxes.shown)


def test_a_cancelled_fix_can_still_continue(needs_typing_setup, monkeypatch):
    d = needs_typing_setup
    d.boxes.answer = Gtk.ResponseType.OK         # "Continue anyway"
    monkeypatch.setattr(d, "_on_fix_typing_clicked",
                        lambda button: d._finish_fix_typing(button, _fix_outcome(False)))
    d.continue_button.clicked()
    assert d.responses == [Gtk.ResponseType.OK]


def _kde_with_helper_1_15(monkeypatch):
    """KDE Plasma with helper 1.15 installed and F8 and F9 saved: keys it
    reports, and the lock lights it turns off (issue #34)."""
    monkeypatch.setattr(secure_input, "is_installed", lambda: True)
    monkeypatch.setattr(secure_input, "helper_hello", lambda: ("1.15", 1))
    monkeypatch.setattr(secure_input, "saved_keys", lambda: ["F8", "F9"])
    monkeypatch.setattr("tuxtalk.desktop.detect.get_desktop_environment", lambda: "kde")
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(wd, "helper_sees_no_keyboard", lambda hello: False)


@pytest.fixture
def lights_only(welcome_screen, monkeypatch, message_boxes):
    """First run on KDE with typing working and helper 1.15 installed: the
    update is only for Num Lock (issue #34)."""
    _kde_with_helper_1_15(monkeypatch)
    d = welcome_screen(typing_ok=True)
    d.responses = []
    monkeypatch.setattr(d.dialog, "response", d.responses.append)
    d.boxes = message_boxes
    return d


def _texts(widget):
    """Every label's text under *widget*."""
    if isinstance(widget, Gtk.Label):
        yield widget.get_text()
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from _texts(child)


def test_first_run_offers_the_num_lock_update_for_what_it_is(lights_only):
    """Not "so your dictation keys work": they do."""
    text = " ".join(_texts(lights_only.dialog))
    assert "so Num Lock stays on" in text and "dictation keys work" not in text
    assert "Recommended" in text and "Required" not in text
    assert "dictation still works" in text and "can't type into other apps" not in text


def test_skipping_the_num_lock_update_warns_about_num_lock_only(lights_only, monkeypatch):
    d = lights_only
    d.boxes.answer = Gtk.ResponseType.CANCEL     # "Go back"
    monkeypatch.setattr(d, "_on_fix_typing_clicked",
                        lambda button: d._finish_fix_typing(button, _fix_outcome(False)))
    d.continue_button.clicked()
    shown = " ".join(box.title + box.text for box in d.boxes.shown)
    assert "Num Lock" in shown and "won't work" not in shown


def test_a_num_lock_update_that_worked_says_the_helper_was_updated(lights_only):
    """Not "Typing Setup Complete!": typing worked before it."""
    d = lights_only
    d._finish_fix_typing(d.fix_typing_button, _fix_outcome(True))
    assert d._typing_step_status.get_text() == "✅ Hotkey helper updated"
    assert "Hotkey helper updated" in d.typing_status_label.get_text()
    [box] = d.boxes.shown
    assert box.title == "Hotkey Helper Updated" and "Num Lock" in box.text


def test_without_typing_the_helper_update_is_asked_for_typing_not_num_lock(welcome_screen,
                                                                          monkeypatch):
    """Helper 1.15 runs on KDE, but TuxTalk can't type yet: the update sets
    that up too, so the step says so, as the note under it does, instead
    of offering it for Num Lock."""
    _kde_with_helper_1_15(monkeypatch)
    d = welcome_screen(typing_ok=False)
    text = " ".join(_texts(d.dialog))
    assert "Hotkey Helper Update Required" in text
    assert "so TuxTalk can type into your apps" in text and "can't type into other apps" in text
    assert "Num Lock stays on" not in text


def test_set_it_up_goes_straight_on_when_nothing_is_needed(dialog, monkeypatch):
    responses = []
    monkeypatch.setattr(dialog.dialog, "response", lambda r: responses.append(r))
    dialog.typing_set_up = True                   # the fixture's only pending step, done
    dialog.continue_button.clicked()
    assert responses == [Gtk.ResponseType.OK]


# --- the extension offer (Ubuntu VM test, 2026-10-13) --------------------------

@pytest.mark.parametrize("active, offered", [(True, False), (False, True)])
def test_the_extension_is_offered_only_when_it_is_not_running(welcome_screen, monkeypatch,
                                                              active, offered):
    monkeypatch.setattr("tuxtalk.desktop.extension_helper.is_extension_enabled", lambda: active)
    d = welcome_screen(gnome=True)
    assert (d.extension_check is not None) is offered


def test_the_welcome_screen_opens_at_the_top_with_set_it_up_focused(dialog):
    """The focus starts on Set it up, outside the scrolling part: left on
    "Change language, model or graphics card" inside it, the window opened
    scrolled down with its title cut off."""
    assert dialog.dialog.get_focus() is dialog.continue_button


# --- the PortAudio step ---------------------------------------------------------

@pytest.fixture
def needs_portaudio(welcome_screen, monkeypatch):
    monkeypatch.setattr(wd, "show_message", lambda *a, **k: None)
    return welcome_screen(portaudio=False)


def test_without_portaudio_the_step_says_what_its_button_does(needs_portaudio):
    from gtk_text import tree_text
    shown = tree_text(needs_portaudio.dialog)
    assert "⚠️ Audio Library Required" in shown
    assert "❌ PortAudio library not found" in shown
    assert 'What "Install PortAudio" does:' in shown
    assert "🎤 Enables microphone recording for speech recognition" in shown
    assert needs_portaudio.install_portaudio_button.get_label() == \
        "📦 Install PortAudio (Recommended)"


def test_an_installed_portaudio_updates_the_step(needs_portaudio):
    d = needs_portaudio
    d._finish_install_portaudio(d.install_portaudio_button, (True, "installed"))
    assert d.portaudio_initial_status.get_text() == "✅ PortAudio library installed"
    assert "PortAudio installed!" in d.portaudio_status_label.get_text()
    assert d.install_portaudio_button.get_label() == "✅ Installed!"
    assert not d.needs_portaudio_install       # "Set it up" doesn't warn any more


def _set_it_up(d, monkeypatch, answer):
    """Press "Set it up"; *answer* is the warning's. Returns (warnings, responses)."""
    warned, responses = [], []
    monkeypatch.setattr(wd, "show_message",
                        lambda parent, kind, title, *a, **k: warned.append(title) or answer)
    monkeypatch.setattr(d.dialog, "response", responses.append)
    d._on_set_it_up(None)
    return warned, responses


def test_set_it_up_without_portaudio_says_recording_wont_work(needs_portaudio, monkeypatch):
    """As it does for typing: before, setup went on with no microphone and no word."""
    warned, responses = _set_it_up(needs_portaudio, monkeypatch, Gtk.ResponseType.CANCEL)
    assert warned == ["Recording isn't set up yet"] and responses == []      # Go Back
    warned, responses = _set_it_up(needs_portaudio, monkeypatch, Gtk.ResponseType.OK)
    assert responses == [Gtk.ResponseType.OK]                                  # Continue Anyway


def test_set_it_up_after_installing_portaudio_goes_straight_on(needs_portaudio, monkeypatch):
    d = needs_portaudio
    d._finish_install_portaudio(d.install_portaudio_button, (True, "installed"))
    warned, responses = _set_it_up(d, monkeypatch, Gtk.ResponseType.CANCEL)
    assert warned == [] and responses == [Gtk.ResponseType.OK]


def test_the_welcome_cant_be_closed_while_an_install_runs(needs_portaudio):
    """Closed mid-install, the password prompt would still come up with
    nothing to explain it, and TuxTalk would quit under it. Escape (the
    dialog's "close") and the title bar's X go nowhere while a job runs;
    once it's done, a close ends the dialog as before."""
    d = needs_portaudio
    seen = []

    def delete():
        event = Gdk.Event.new(Gdk.EventType.DELETE)
        event.window = d.dialog.get_window()
        d.dialog.event(event)

    def after_both():
        seen.append(d.dialog.get_visible())
        d._busy = 0
        d.dialog.emit("close")
    d._busy = 1
    GLib.timeout_add(100, lambda: d.dialog.emit("close") and False)
    GLib.timeout_add(200, lambda: delete() and False)
    GLib.timeout_add(500, lambda: after_both() and False)
    GLib.timeout_add(5000, lambda: d.dialog.response(Gtk.ResponseType.OK) and False)  # no hang
    assert d.dialog.run() == Gtk.ResponseType.DELETE_EVENT
    assert seen == [True]


def test_set_it_up_fixes_typing_then_says_portaudio_is_missing(welcome_screen, monkeypatch):
    """A computer missing both: after the typing fix "Set it up" started,
    the PortAudio warning still comes, and Go Back stays on the screen."""
    d = welcome_screen(typing_ok=False, portaudio=False)
    monkeypatch.setattr(d, "_on_fix_typing_clicked",
                        lambda button: d._finish_fix_typing(button, _fix_outcome(True)))
    warned, responses = _set_it_up(d, monkeypatch, Gtk.ResponseType.CANCEL)
    assert "Recording isn't set up yet" in warned and responses == []


# --- a hotkey helper that reads no keyboard (issue #26) --------------------------

@pytest.fixture
def blind_helper(monkeypatch):
    """A hotkey helper installed and answering that keeps saying it reads no
    keyboard, with typing (/dev/uinput) working."""
    from tuxtalk.hotkeys import uinput_helper
    monkeypatch.setattr(secure_input, "is_installed", lambda: True)
    monkeypatch.setattr(secure_input, "helper_hello", lambda: (hotkey_helper.VERSION, 0))
    monkeypatch.setattr(uinput_helper, "check_uinput_permission", lambda: (True, ""))


def test_a_helper_that_reads_no_keyboard_is_said_not_typing_setup(welcome_screen,
                                                                   blind_helper):
    """The access check fails then, and the screen asked for Typing Setup:
    a password prompt for the same helper, then "Ready!" with the keys
    still dead. Now it says what's wrong, and asks for nothing."""
    from gtk_text import tree_text
    d = welcome_screen(typing_ok=False)
    shown = " ".join(tree_text(d.dialog))
    assert "can't see your keyboard" in shown and "Typing Setup Required" not in shown
    assert not d.needs_typing_setup and d.fix_typing_button is None


def test_fix_typing_that_leaves_the_helper_reading_no_keyboard_isnt_called_ready(
        dialog, blind_helper, monkeypatch, message_boxes):
    """Typing needed the fix (no /dev/uinput), and the helper it installed
    still reads no keyboard: no "Ready!" and no "Typing Setup Complete"."""
    monkeypatch.setattr(uinput_helper, "fix_permissions", lambda: (True, "", False))
    outcome = wd._fix_typing_steps()
    assert outcome["typing_set_up"] and outcome["sees_no_keyboard"]
    dialog._finish_fix_typing(dialog.fix_typing_button, outcome)
    status = dialog.typing_status_label.get_text()
    assert "can't see your keyboard" in status and "Ready" not in status
    # In a box too: "Set it up" goes straight on past the line.
    [box] = message_boxes.shown
    assert "can't see your keyboard" in box.text and "Complete" not in box.title


@pytest.mark.parametrize("read_only, offered", [(["/dev/input/event3"], True), ([], False)])
def test_first_run_offers_an_update_for_a_helper_too_old_for_the_keyboard(
        welcome_screen, monkeypatch, read_only, offered):
    """A 1.11 helper answers, so typing counted as set up, and the update
    it needs waited for the question at the next start, while the hotkey
    test said only "Seen, not active yet". Where a keyboard here may only
    be read, first run offers the update; elsewhere 1.11 stays quiet."""
    from gtk_text import tree_text
    monkeypatch.setattr(secure_input, "is_installed", lambda: True)
    monkeypatch.setattr(secure_input, "helper_hello", lambda: ("1.11", None))
    monkeypatch.setattr("tuxtalk.hotkeys.helper_keyboard_access.read_only_keyboards",
                        lambda: read_only)
    d = welcome_screen(typing_ok=True)
    assert d.needs_typing_setup is offered
    if offered:
        shown = " ".join(tree_text(d.dialog))
        assert "Hotkey Helper Update Required" in shown and "can only be read" in shown
        assert d.fix_typing_button.get_label() == "🔧 Update Helper"


def test_a_setup_step_with_a_long_line_fits_a_small_screen():
    """The hotkey helper's 240-character line made the welcome window 1567
    pixels wide, its close button off a 1280-pixel screen."""
    long_line = "x " * 130
    step = wd._required_step("Typing Setup", "Why", long_line, "Fix Typing",
                             [long_line], "Fix Typing", "tip", lambda *_: None)
    window = Gtk.OffscreenWindow()
    window.add(step.box)
    window.show_all()
    assert step.box.get_preferred_width().natural_width < 800
    window.destroy()


def test_the_welcome_screen_asks_the_hotkey_helper_once(welcome_screen, monkeypatch):
    """It connected to the helper three times on GTK's thread (access, its
    keyboards, its version), each waiting up to half a second, before the
    screen drew."""
    hellos = []
    monkeypatch.setattr(secure_input, "is_installed", lambda: True)
    monkeypatch.setattr(secure_input, "helper_hello",
                        lambda: hellos.append(1) or (hotkey_helper.VERSION, 0))
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    d = welcome_screen(typing_ok=False)
    assert len(hellos) == 1 and d.sees_no_keyboard
