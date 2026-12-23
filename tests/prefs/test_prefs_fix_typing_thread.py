"""Fix Typing Permissions must not freeze Preferences while pkexec waits.

pkexec can wait up to a minute, so it runs off the GTK thread; otherwise the
window freezes while the password prompt is open and its "Setting up..."
label is never drawn. A failure resets the button to the same label the
status check uses.
"""
import threading
from types import SimpleNamespace

import pytest

from stand_ins import ShownWidget
from tuxtalk.prefs import system_check as P
from tuxtalk.hotkeys import uinput_helper
from tuxtalk.prefs.system_check import SystemCheck


@pytest.fixture
def held(monkeypatch, message_boxes):
    """The worker threads System check starts and what they hand back to the
    GTK thread, each held until the test runs it, with every question
    answered yes."""
    work = SimpleNamespace(threads=[], idle=[])
    # Only the System check's threads: the sound thread started at the
    # test's end must stay a real one.
    monkeypatch.setattr(P, "threading", SimpleNamespace(
        Thread=lambda target, daemon=None: work.threads.append(target) or
        SimpleNamespace(start=lambda: None)))
    monkeypatch.setattr(P.GLib, "idle_add", lambda fn, *a: work.idle.append((fn, a)))
    message_boxes.answer = P.Gtk.ResponseType.YES
    return work


def test_pkexec_runs_off_the_gtk_thread_and_a_failure_resets_the_button(monkeypatch, held):
    threads, idle = held.threads, held.idle
    ran_in = []
    from tuxtalk.hotkeys import secure_input
    # The "input" group route; the hotkey helper's goes the same way.
    monkeypatch.setattr(secure_input, "can_install", lambda: (False, "test"))
    monkeypatch.setattr(uinput_helper, "install_udev_rule_with_pkexec",
                        lambda *a: ran_in.append(threading.current_thread()) or
                        (False, "Authentication was cancelled"))

    d = SimpleNamespace(window=None, typing_status_label=SimpleNamespace(set_markup=lambda m: None))
    d._finish_fix_typing = lambda *a: SystemCheck._finish_fix_typing(d, *a)
    button = ShownWidget()
    # Checked again, the state offers the fix again.
    d._check_typing_status = lambda: (button.set_label(P.FIX_TYPING_LABEL),
                                      button.set_sensitive(True))

    SystemCheck._on_fix_typing_clicked(d, button)
    assert ran_in == [], "pkexec ran inside the click handler"
    assert button.label == "Setting up..." and not button.sensitive

    threads[0]()                      # the worker thread
    fn, args = idle[0]
    fn(*args)                         # back on the GTK thread

    assert button.label == P.FIX_TYPING_LABEL and button.sensitive


@pytest.mark.parametrize("in_group", [True, False])
def test_switching_takes_out_of_the_input_group_only_someone_in_it(monkeypatch, held,
                                                                   message_boxes, in_group):
    """With the keyboards reached through permissions given for each device
    (a Steam Deck), the switch said it would take the user out of a group
    they weren't in, then that they had left it (Discussion #80)."""
    from tuxtalk.hotkeys import secure_input
    left = []
    monkeypatch.setattr(secure_input, "can_install", lambda: (True, ""))
    monkeypatch.setattr(secure_input, "install_with_pkexec",
                        lambda leave_group: left.append(leave_group) or (True, ""))
    monkeypatch.setattr(uinput_helper, "check_user_in_input_group", lambda: in_group)
    d = SimpleNamespace(window=None, win=SimpleNamespace(restart_service=lambda: None))
    d._finish_fix_typing = lambda *a: SystemCheck._finish_fix_typing(d, *a)
    d._check_typing_status = lambda: None
    button = ShownWidget()
    button.set_label(P.SWITCH_TO_HELPER_LABEL)

    SystemCheck._on_fix_typing_clicked(d, button)
    held.threads[0]()
    fn, args = held.idle[0]
    fn(*args)

    asked, done = message_boxes.shown
    assert left == [in_group]
    assert ("takes you out of that group" in asked.text) is in_group
    assert ("left the 'input' group" in done.text) is in_group


def test_update_hotkey_helper_leaves_dictation_running(monkeypatch):
    """It restarted dictation afterwards, which threw away a dictation under
    way; the service's helper connection comes back by itself."""
    from tuxtalk.install import update_offers
    titles, restarts, finish = [], [], []
    monkeypatch.setattr(P, "show_message", lambda win, kind, title, text, **k:
                        titles.append(title) or P.Gtk.ResponseType.YES)
    monkeypatch.setattr(update_offers, "update_helper", finish.append)
    d = SimpleNamespace(window=None, win=SimpleNamespace(restart_service=lambda: restarts.append(1)),
                        typing_status_label=SimpleNamespace(set_markup=lambda m: None))
    d._finish_update = lambda *a: SystemCheck._finish_update(d, *a)
    d._finish_fix_typing = lambda *a, **k: SystemCheck._finish_fix_typing(d, *a, **k)
    d._check_typing_status = lambda: None
    button = ShownWidget()
    button.set_label(P.UPDATE_HELPER_LABEL)
    SystemCheck._on_fix_typing_clicked(d, button)
    assert button.label == "Setting up..."
    finish[0](True, "")                             # the update is over
    assert restarts == [] and titles[-1] == "Hotkey helper updated"
