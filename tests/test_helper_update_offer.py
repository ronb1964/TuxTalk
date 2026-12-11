"""A hotkey helper older than the one this TuxTalk needs is offered for
update by itself, at every start until it's updated, not only in System
check, where nobody looks until the keys stop working. So is one that turns
Num Lock off on KDE Plasma. One only older than the helper this TuxTalk
brings, with nothing wrong here, is left to System check."""
import types

import pytest

from tuxtalk import hotkey_helper, secure_input, welcome_dialog
from tuxtalk import update_offers as offers
from tuxtalk.dictation_keys import CTRL_SPACE


@pytest.fixture
def helper(monkeypatch):
    """Helper 1.4 installed and running, dictation up: (what was asked,
    updates run, restarts, the answer to give)."""
    asked, updates, restarts, answer = [], [], [], {"update": True, "result": (True, ""),
                                                    "read_only": []}
    monkeypatch.setattr("tuxtalk.helper_keyboard_access.read_only_keyboards",
                        lambda: answer["read_only"])
    monkeypatch.setattr("tuxtalk.first_run_marker.is_first_run", lambda: False)
    monkeypatch.setattr("tuxtalk.service_launcher.find_service_pids", lambda: [4242])
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(secure_input, "is_installed", lambda: True)
    monkeypatch.setattr(secure_input, "running_version", lambda: "1.4")
    monkeypatch.setattr(offers, "_ask_helper_update",
                        lambda running, reason: asked.append(running) or answer["update"])
    monkeypatch.setattr(secure_input, "install_with_pkexec",
                        lambda: updates.append(1) or answer["result"])


    class Thread:                                   # the update's thread, run at once
        def __init__(self, target, **kwargs):
            self.target = target

        def start(self):
            self.target()
    monkeypatch.setattr(offers, "threading", types.SimpleNamespace(Thread=Thread))
    monkeypatch.setattr(offers, "GLib", types.SimpleNamespace(idle_add=lambda fn, *args: fn(*args)))
    monkeypatch.setattr("tuxtalk.notify.notify", lambda title, body: None)
    parakeet = []
    monkeypatch.setattr(offers, "maybe_offer_parakeet_update", parakeet.append)
    return asked, updates, restarts, answer, parakeet


def test_update_helper_updates_it_without_restarting_dictation(helper):
    """A restart would throw away a dictation under way; the service's
    helper connection comes back by itself and asks for its keys again."""
    asked, updates, restarts, answer, parakeet = helper
    assert offers._offer_in_turn(restarts.append) is False
    assert asked == ["1.4"] and updates == [1] and restarts == []


def test_not_now_asks_again_next_start(helper):
    asked, updates, restarts, answer, parakeet = helper
    answer["update"] = False
    offers._offer_in_turn(restarts.append)
    offers._offer_in_turn(restarts.append)          # the next start
    assert asked == ["1.4", "1.4"] and updates == [] and restarts == []


def test_a_cancelled_password_prompt_restarts_nothing(helper):
    asked, updates, restarts, answer, parakeet = helper
    answer["result"] = (False, "Setup cancelled.")
    offers._offer_in_turn(restarts.append)
    assert updates == [1] and restarts == []


def test_one_offer_a_start(helper):
    """With the helper asked about, Parakeet Ultra waits for the next start:
    two questions at once, and a second restart behind the first."""
    asked, updates, restarts, answer, parakeet = helper
    offers._offer_in_turn(restarts.append)
    assert parakeet == []


@pytest.mark.parametrize("running, installed, flatpak", [
    (hotkey_helper.VERSION, True, False),     # up to date
    (secure_input.NEEDED_HELPER_VERSION, True, False),  # older than this one brings, not needed
    (None, True, False),            # not running: System check says why
    ("1.4", False, False),          # the input group, no helper
    ("1.4", True, True),            # the Flatpak can't install one
])
def test_no_offer_without_an_older_helper_to_update(helper, monkeypatch, running, installed,
                                                    flatpak):
    asked, updates, restarts, answer, parakeet = helper
    monkeypatch.setattr(secure_input, "running_version", lambda: running)
    monkeypatch.setattr(secure_input, "is_installed", lambda: installed)
    if flatpak:
        monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")
    offers._offer_in_turn(restarts.append)
    assert asked == [] and parakeet == [restarts.append]


def test_the_offer_says_what_the_helper_does_and_what_doesn_t_work_yet():
    text = offers.helper_update_text("1.4", "keys")
    assert "reads your dictation keys" in text and "1.4" in text
    assert "Right Ctrl, Right Alt and Left Ctrl+Space can't be dictation keys" in text
    assert "Right Ctrl" not in offers.helper_update_text("1.5", "keys")
    assert "Left Ctrl+Space can't be a dictation key" in offers.helper_update_text("1.10",
                                                                                   "keys")


def test_not_now_is_the_default_button(monkeypatch):
    """It comes up while people type: an Enter meant for their own window
    mustn't start a password prompt."""
    from tuxtalk import update_offers
    calls = []

    class Dialog:
        def __getattr__(self, name):
            return lambda *a, **k: calls.append((name, a))

        def run(self):
            return update_offers.Gtk.ResponseType.CANCEL
    monkeypatch.setattr("tuxtalk.message_box.message_dialog", lambda **k: Dialog())
    assert update_offers._ask_helper_update("1.4", "keys") is False
    assert ("set_default_response", (update_offers.Gtk.ResponseType.CANCEL,)) in calls
    assert ("add_button", ("Update Helper", update_offers.Gtk.ResponseType.OK)) in calls


def test_the_offer_leaves_the_keyboard_in_the_window_being_dictated_into(message_boxes):
    """It opens by itself about 20 s after start: words dictated as it comes
    up must not land in the box, nor a space press one of its buttons."""
    from tuxtalk import update_offers
    message_boxes.answer = update_offers.Gtk.ResponseType.CANCEL
    update_offers._ask_helper_update("1.4", "keys")
    [box] = message_boxes.shown
    assert box.takes_focus is False


def test_the_update_runs_off_gtk_s_thread_and_answers_on_it(monkeypatch):
    """pkexec waits for the password for up to five minutes: on GTK's thread
    the tray (or Preferences) froze, and the answer must come back there."""
    import threading
    from tuxtalk import secure_input
    started, may_finish, queued, answers = threading.Event(), threading.Event(), [], []

    def install_with_pkexec():
        started.set()
        assert may_finish.wait(5)
        return True, ""
    monkeypatch.setattr(secure_input, "install_with_pkexec", install_with_pkexec)
    monkeypatch.setattr(offers, "GLib", types.SimpleNamespace(idle_add=queued.append))
    offers.update_helper(lambda ok, message: answers.append(ok))
    assert started.wait(5)                  # it returned while the update waits
    may_finish.set()
    for _ in range(500):
        if queued:
            break
        threading.Event().wait(0.01)
    assert answers == [] and len(queued) == 1      # handed to GTK's loop, not run there
    assert queued[0]() is False and answers == [True]


def test_a_helper_too_old_for_a_read_only_keyboard_here_is_asked_about(helper, monkeypatch):
    """1.11 isn't asked about in general: 1.12 mostly adds what System check
    can say. But it skips a keyboard whose node may only be read, without a
    word, and 1.12 reads it: there the update is what makes the keys work."""
    asked, updates, restarts, answer, parakeet = helper
    monkeypatch.setattr(secure_input, "running_version", lambda: "1.11")
    answer["read_only"] = ["/dev/input/event3"]
    answer["update"] = False
    offers._offer_in_turn(restarts.append)
    assert asked == ["1.11"] and parakeet == []
    text = offers.helper_update_text("1.11", "keys")
    assert "keyboard can only be read" in text and "can't use such a keyboard" in text
    monkeypatch.setattr(secure_input, "running_version", lambda: hotkey_helper.VERSION)
    offers._offer_in_turn(restarts.append)
    assert asked == ["1.11"]                    # 1.12 reads it: nothing to ask


@pytest.mark.parametrize("desktop, asks", [("kde", True), ("gnome", False)])
def test_a_helper_that_turns_num_lock_off_is_asked_about_on_kde(helper, monkeypatch,
                                                               desktop, asks):
    """Issue #34: on KDE Plasma every helper before 1.16 turns the lock
    lights off after each dictation, and the desktop can follow them (the
    number pad stops typing numbers). Elsewhere only the light was seen to
    go, so System check offers it without asking."""
    asked, updates, restarts, answer, parakeet = helper
    monkeypatch.setattr(secure_input, "running_version", lambda: "1.15")
    monkeypatch.setattr("tuxtalk.desktop_detect.get_desktop_environment", lambda: desktop)
    _saved(monkeypatch, "F8")
    answer["update"] = False
    offers._offer_in_turn(restarts.append)
    assert asked == (["1.15"] if asks else [])
    assert parakeet == ([] if asks else [restarts.append])     # one offer a start
    if asks:
        for running in ("1.15", "1.13"):    # 1.13 can't report Ctrl+Space, unused here
            assert secure_input.update_reason(running) == "lights"
            text = offers.helper_update_text(running, "lights")
            assert "Num Lock" in text and "number pad" in text and "Ctrl+Space" not in text
    monkeypatch.setattr(secure_input, "running_version", lambda: secure_input.LOCK_LIGHTS_SINCE)
    offers._offer_in_turn(restarts.append)
    assert asked == (["1.15"] if asks else [])  # 1.16 puts the lights back: nothing to ask


def _saved(monkeypatch, hold, toggle="F9"):
    monkeypatch.setattr("tuxtalk.config.load_config",
                        lambda: types.SimpleNamespace(hotkey=hold, toggle_hotkey=toggle))


@pytest.mark.parametrize("hold, asks", [(CTRL_SPACE, True), ("F8", False)])
def test_a_saved_key_the_helper_cant_report_is_asked_about_at_start(helper, monkeypatch,
                                                                    hold, asks):
    """Left Ctrl+Space saved with helper 1.13 running (Not Now when it was
    picked, or a backup loaded): holding it did nothing, and nothing asked."""
    asked, *_ = helper
    monkeypatch.setattr(secure_input, "running_version", lambda: "1.13")
    _saved(monkeypatch, hold)
    assert offers.offer_helper_update() is asks
    assert asked == (["1.13"] if asks else [])


@pytest.mark.parametrize("toggle, outdated", [(CTRL_SPACE, ("1.13", "keys")), ("F9", None)])
def test_the_welcome_screen_offers_the_helper_a_saved_key_needs(helper, monkeypatch,
                                                                toggle, outdated):
    monkeypatch.setattr(secure_input, "running_version", lambda: "1.13")
    _saved(monkeypatch, "F8", toggle)
    assert welcome_dialog.outdated_helper() == outdated


@pytest.mark.parametrize("desktop, offered", [("kde", True), ("gnome", False)])
def test_first_run_on_kde_offers_the_helper_that_keeps_num_lock_on(helper, monkeypatch,
                                                                   desktop, offered):
    """First run asks nothing at start, so its own screen offers the update
    there, saying it's for Num Lock, not for keys that work already."""
    monkeypatch.setattr(secure_input, "running_version", lambda: "1.15")
    monkeypatch.setattr("tuxtalk.desktop_detect.get_desktop_environment", lambda: desktop)
    _saved(monkeypatch, "F8")
    assert welcome_dialog.outdated_helper() == (("1.15", "lights") if offered else None)
    if offered:
        text = welcome_dialog._helper_update_explanation("1.15", "lights", lights_only=True)
        assert "so Num Lock stays on" in text and "dictation keys work" not in text
