"""TuxTalk never types into a password field.

The words may be the password itself, so in a password field a dictation
(snippets included), Paste Last Dictation and a voice edit type nothing, and
the text stays out of Recent Dictations and notifications. Whether the cursor
is in one comes from the accessibility bus (atspi_helper); whenever that can't
answer, quickly, typing goes ahead as it always did.
"""
import logging
import os
import time
import types

import numpy as np
import pytest
from conftest import FakeClock
from gi.repository import Gio, GLib

from tuxtalk.desktop import atspi_helper, focused_window
from tuxtalk.ui import screen_message
from tuxtalk.service import delivery_notices, history, send_countdown
from tuxtalk.service import recording_state as rs
from tuxtalk.service import live_settings as live
from tuxtalk.output import keyboard_output
from tuxtalk.output import backends as output_backends
from tuxtalk.service import engine
from tuxtalk.service import gtk_loop
from tuxtalk.service import dictation_text
from tuxtalk.service import delivery
from tuxtalk.service import type_at_pause
from tuxtalk.service import pipeline
from tuxtalk.audio.beeps import CANCEL_BEEP
from tuxtalk.hotkeys import hotkeys

ACTIVE = 1 << atspi_helper._STATE_ACTIVE
FOCUSED = 1 << atspi_helper._STATE_FOCUSED
EDITABLE = 1 << atspi_helper._STATE_EDITABLE
SHOWING = 1 << atspi_helper._STATE_SHOWING
PASSWORD = atspi_helper._ROLE_PASSWORD_TEXT
TEXT = 61      # ATSPI_ROLE_TEXT
PAGE_TAB = 37
PUSH_BUTTON, LABEL, LIST_ITEM = 43, 29, 32
# Taken before conftest swaps in a stand-in, which every test gets.
REAL_PROMPT_WAITING = focused_window._polkit_prompt_waiting


# --- the app: nothing typed, nothing kept ------------------------------------------

@pytest.fixture
def desktop(monkeypatch):
    """Everything TuxTalk would do to the desktop, recorded. *password* is
    the answer to "is the focus in a password field?" once *answers* (one
    per question, in order) run out."""
    seen = {"typed": [], "pasted": [], "history": [], "notes": [], "beeps": [], "labels": [],
            "password": False, "answers": []}

    class Keyboard:
        def typeable(self, text):
            return text

        def type_text(self, text):
            seen["typed"].append(text)
            return True

    monkeypatch.setattr(output_backends, "output_backend", lambda: Keyboard())
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("type", "test"))
    monkeypatch.setattr(keyboard_output, "paste_text",
                        lambda text, *a, **k: seen["pasted"].append(text) or True)
    monkeypatch.setattr(history, "add_entry",
                        lambda text, since=None: seen["history"].append(text) or True)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, body: seen["notes"].append(body))
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda on, *tone, **k: on and seen["beeps"].append(tone))
    monkeypatch.setattr(screen_message, "show_over_active_window",
                        lambda text, **k: seen["labels"].append(text))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: None)
    monkeypatch.setattr(live, "usage_stats", False, raising=False)
    monkeypatch.setattr(atspi_helper, "focused_is_password",
                        lambda *a, **k: (seen["answers"].pop(0) if seen["answers"]
                                         else seen["password"]))
    return seen


def dictate(monkeypatch, said="my secret is swordfish", beeps_on=True, chunk_role=None):
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: said)
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=beeps_on,
                               smart_quotes=False, notify_on=True, chunk_role=chunk_role,
                               message=rs.state.current.message)


def test_a_dictation_in_a_password_field_is_not_typed_or_kept(desktop, monkeypatch, caplog):
    desktop["password"] = True
    with caplog.at_level(logging.INFO, logger="tuxtalk.app"):
        dictate(monkeypatch)
    assert desktop["typed"] == [] and desktop["history"] == []
    # Not even in the "Transcribed: …" notification.
    assert not any("swordfish" in n for n in desktop["notes"])
    assert desktop["beeps"] == [CANCEL_BEEP]
    assert desktop["labels"] == [delivery_notices.PASSWORD_FIELD_LABEL]
    assert "password field" in caplog.text and "swordfish" not in caplog.text


@pytest.mark.parametrize("password", [True, False])
@pytest.mark.parametrize("chunk_role", [None, "middle"])
def test_with_transcripts_logged_a_password_said_stays_out_of_the_log(
        desktop, monkeypatch, caplog, password, chunk_role):
    """With transcripts logged (Preferences, a choice with a warning), the
    engine's raw text, and Type at pause's line for each phrase, went in
    before the password check: the password itself, in the log."""
    desktop["password"] = password
    monkeypatch.setattr(live, "log_transcripts", True)
    said = "my secret is swordfish"

    def heard(audio, language):
        engine.logger.info(f"Raw transcription: {live.loggable(said)}")
        return said
    monkeypatch.setattr(engine, "transcribe", heard)
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    with caplog.at_level(logging.INFO):
        pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                                       smart_quotes=False, notify_on=False,
                                       chunk_role=chunk_role, message=rs.state.current.message)
    assert "Raw transcription" in caplog.text
    assert ("swordfish" in caplog.text) is not password


def test_a_dictation_anywhere_else_is_typed_and_kept(desktop, monkeypatch):
    dictate(monkeypatch)
    assert len(desktop["typed"]) == 1 and "swordfish" in desktop["typed"][0]
    assert len(desktop["history"]) == 1
    assert desktop["labels"] == []


def test_beep_and_label_say_it_without_a_notification(desktop, monkeypatch):
    monkeypatch.setattr(gtk_loop, "_thread", object())       # the label can show
    desktop["password"] = True
    dictate(monkeypatch)
    assert desktop["notes"] == []


@pytest.mark.parametrize("beeps_on, label_can_show", [(False, True), (True, False)])
def test_a_notification_says_it_when_beep_or_label_cant(desktop, monkeypatch, beeps_on,
                                                        label_can_show):
    monkeypatch.setattr(gtk_loop, "_thread", object() if label_can_show else None)
    desktop["password"] = True
    dictate(monkeypatch, beeps_on=beeps_on)
    assert desktop["notes"] == [delivery_notices.PASSWORD_FIELD_NOTICE]


def test_type_at_pause_types_nothing_of_its_own_into_a_password_field(desktop, monkeypatch):
    """The mark held back from the phrase before, a held "No wait." and the
    local AI all come before the words; none of them reach the field."""
    ran = []
    monkeypatch.setattr(type_at_pause, "resolve_boundary", lambda *a, **k: ran.append("mark"))
    monkeypatch.setattr(type_at_pause, "flush_boundary", lambda *a, **k: ran.append("mark"))
    monkeypatch.setattr(dictation_text, "prepare_text", lambda *a, **k: ran.append("cleanup") or "x")
    monkeypatch.setattr(rs.state.current.message, "held_mark", {"mark": "."})
    monkeypatch.setattr(rs.state.current.message, "held_cue", "No wait.")
    desktop["password"] = True
    dictate(monkeypatch, chunk_role="middle")
    assert desktop["typed"] == [] and ran == []
    assert rs.state.current.message.held_mark is None and rs.state.current.message.held_cue == ""
    assert desktop["labels"] == [delivery_notices.PASSWORD_FIELD_LABEL]


def test_saying_only_press_enter_still_presses_enter_there(desktop, monkeypatch):
    """Type the password by hand, then say "press enter" to log in."""
    pressed = []
    monkeypatch.setattr(delivery, "press_key_now",
                        lambda key, why, claim=None: pressed.append(why) or True)
    desktop["password"] = True
    dictate(monkeypatch, said="press enter")
    assert pressed and desktop["typed"] == [] and desktop["labels"] == []


def test_saying_only_press_tab_still_presses_tab_there(desktop, monkeypatch):
    """Move from the password box to the next one by voice."""
    pressed = []
    monkeypatch.setattr(delivery, "press_key_now",
                        lambda key, why, claim=None: pressed.append(key) or True)
    desktop["password"] = True
    dictate(monkeypatch, said="Press tab.")
    assert pressed == ["TAB"] and desktop["typed"] == [] and desktop["labels"] == []


def test_words_before_press_tab_are_not_typed_there(desktop, monkeypatch):
    pressed = []
    monkeypatch.setattr(delivery, "press_key_now",
                        lambda key, why, claim=None: pressed.append(key) or True)
    desktop["password"] = True
    dictate(monkeypatch, said="swordfish press tab")
    assert pressed == [] and desktop["typed"] == [] and desktop["history"] == []
    assert desktop["labels"] == [delivery_notices.PASSWORD_FIELD_LABEL]


def test_paste_last_dictation_types_nothing_in_a_password_field(desktop, monkeypatch):
    monkeypatch.setattr(history, "get_entries", lambda: ["my secret is swordfish"])
    cfg = types.SimpleNamespace(beeps=True, auto_space=True, injection_mode="type")
    desktop["password"] = True
    hotkeys._paste_last_dictation(cfg)
    assert desktop["typed"] == []
    assert desktop["labels"] == [delivery_notices.PASSWORD_FIELD_LABEL]
    desktop["password"] = False
    hotkeys._paste_last_dictation(cfg)
    assert desktop["typed"] == ["my secret is swordfish "]


def _pasted_with_real_keys(desktop):
    """paste_text with the clipboard faked and the paste key really sent
    (the recording keyboard), so the checks right before it are made."""
    def paste(text):
        desktop["pasted"].append(text)
        return keyboard_output.send_paste_keystroke(focused_window.window_class())
    return paste


def _focus_moves_into_a_password_field_after_the_first_line(desktop, monkeypatch):
    """The first wait after the first line (the paste settling, or the
    pause before its line break) is when the user tabs into a password box.
    Only delivery's own waits: one replaced for the whole process let a
    thread left by an earlier test, sleeping meanwhile, move the focus
    before the first line was typed."""
    class Clock:
        """The time module, with a sleep that moves the focus."""
        def __getattr__(self, name):
            return getattr(time, name)

        @staticmethod
        def sleep(seconds):
            desktop["password"] = True
    clock = Clock()
    monkeypatch.setattr(keyboard_output, "time", clock)
    monkeypatch.setattr(delivery, "time", clock)


def test_delivery_stops_when_the_focus_moves_into_a_password_field(desktop, monkeypatch,
                                                                    keyboard):
    """Pasted line by line, the line break went into the password field
    before it was asked about again: in a login form it can submit it."""
    from evdev import ecodes
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("paste", "test"))
    monkeypatch.setattr(keyboard_output, "paste_text", _pasted_with_real_keys(desktop))
    _focus_moves_into_a_password_field_after_the_first_line(desktop, monkeypatch)
    assert delivery.inject_text("first line\nsecond line", "auto") == "password_field"
    assert desktop["pasted"] == ["first line"] and desktop["typed"] == []
    assert ecodes.KEY_ENTER not in keyboard.typed_keys()


def test_a_paste_stopped_there_isnt_finished_by_typing(desktop, monkeypatch, keyboard):
    """Not asked a second time: a slow app whose answer runs out of time says
    "no", and the rest of the dictation was then typed into the field."""
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("paste", "test"))
    monkeypatch.setattr(keyboard_output, "paste_text", _pasted_with_real_keys(desktop))
    monkeypatch.setattr("time.sleep", lambda s: None)
    # Before it, before the first paste key, then before the line break;
    # then "no" to any further question.
    desktop["answers"] = [False, False, True]
    assert delivery.inject_text("first line\nsecond line", "auto") == "password_field"
    assert desktop["pasted"] == ["first line"] and desktop["typed"] == []


def test_typed_line_by_line_it_stops_there_too(desktop, monkeypatch, keyboard):
    """X11 types every dictation, and its Shift+Enter went into the password
    field before the next line was asked about."""
    from evdev import ecodes
    from tuxtalk.output.backends import VirtualKeyboardOutputBackend
    monkeypatch.setattr(output_backends, "output_backend", VirtualKeyboardOutputBackend)
    _focus_moves_into_a_password_field_after_the_first_line(desktop, monkeypatch)
    assert delivery.inject_text("ab\ncd", "auto") == "password_field"
    assert keyboard.typed_keys() == [ecodes.KEY_A, ecodes.KEY_B]
    assert rs.state.last_inserted_text == ""      # undo deletes nothing it can't count


def test_the_first_line_is_refused_when_the_focus_moved_while_it_was_made_ready(
        desktop, monkeypatch, keyboard):
    """Asked before the clipboard and the keys were made ready, then not
    again: the user tabbing into a password box meanwhile got the text."""
    from tuxtalk.output.backends import VirtualKeyboardOutputBackend
    monkeypatch.setattr(output_backends, "output_backend", VirtualKeyboardOutputBackend)
    desktop["answers"], desktop["password"] = [False], True
    assert delivery.inject_text("swordfish", "auto") == "password_field"
    assert keyboard.events == []


def test_a_dictation_refused_at_the_last_moment_leaves_recent_dictations(desktop, monkeypatch):
    """It goes into Recent Dictations before it's typed; refused then, it comes back out."""
    forgotten = []
    monkeypatch.setattr(history, "forget", lambda text, put_back="": forgotten.append(text))
    # As the engine starts, before the AI, before the beep, at delivery.
    desktop["answers"] = [False, False, False, True]
    dictate(monkeypatch)
    assert desktop["typed"] == []
    assert len(forgotten) == 1 and "swordfish" in forgotten[0]


def test_a_password_field_left_while_the_engine_hears_gets_nothing(desktop, monkeypatch):
    """Said into a password field, then the focus moved on before the words
    were ready: the field it went to got the password."""
    message = rs.state.current.message

    def engine_slower_than_the_look(audio, language):
        for look in getattr(message, "password_looks", ()):     # the looks started beside it
            look.join()
        desktop["password"] = False        # the focus moves on meanwhile
        return "my secret is swordfish"
    desktop["password"] = True
    monkeypatch.setattr(engine, "transcribe", engine_slower_than_the_look)
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False, message=message)
    assert desktop["typed"] == [] and desktop["history"] == []


def test_a_password_field_left_before_the_key_comes_up_gets_nothing(desktop, monkeypatch):
    """Said into a password field, then the focus moved on while still
    talking: the look as the engine started found the new field, and the
    password was typed there."""
    message = rs.state.current.message
    desktop["password"] = True
    message.look_for_password()             # as the recording starts
    for look in message.password_looks:
        look.join()
    desktop["password"] = False             # moved on before letting go
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "my secret is swordfish")
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False, message=message)
    assert desktop["typed"] == [] and desktop["history"] == []


def test_live_text_finding_a_password_field_counts_for_the_dictation(desktop, monkeypatch):
    from tuxtalk.service import live_text
    message = rs.state.current.message
    desktop["password"] = True
    monkeypatch.setattr(live_text, "_stop_reading", lambda dictation: None)
    assert live_text._may_show(types.SimpleNamespace(rec=rs.state.current)) is False
    assert message.password_seen


def test_live_text_shows_nothing_of_a_recording_found_private(desktop, monkeypatch):
    """The look as the recording started found a password field, and the
    focus moved to an ordinary one before live text's first read: it
    showed the password there."""
    from tuxtalk.service import live_text
    rs.state.current.message.password_seen = True
    desktop["password"] = False
    monkeypatch.setattr(live_text, "_stop_reading", lambda dictation: None)
    assert live_text._may_show(types.SimpleNamespace(rec=rs.state.current)) is False


def test_a_password_field_found_at_one_phrase_counts_for_the_next(desktop):
    """Type at pause: a phrase refused for the password field it was said
    into, then the focus moved on, and the next phrase was typed there."""
    message = rs.state.current.message
    desktop["password"] = True
    assert message.in_password_field()
    desktop["password"] = False
    assert message.in_password_field()


def test_a_field_found_just_before_typing_counts_for_the_next_phrase(desktop, monkeypatch):
    """Found by the check right before the words were typed, then the focus
    moved on: the recording's next phrase went into the new field."""
    desktop["answers"] = [False, False, True]
    dictate(monkeypatch, said="my secret is")
    dictate(monkeypatch, said="swordfish")
    assert desktop["typed"] == [] and desktop["history"] == []


def test_a_field_the_full_check_at_delivery_found_counts_for_the_next_phrase(desktop,
                                                                             monkeypatch):
    """The full check as the words went out found the field and the focus
    left it at once: taken for the quick check's possible mistake, it was
    asked about again, and the next phrase went into the new field."""
    # As the engine starts, before the AI, before the beep, at delivery.
    desktop["answers"] = [False, False, False, True]
    dictate(monkeypatch, said="my secret is")
    dictate(monkeypatch, said="swordfish")
    assert desktop["typed"] == []
    assert not any("swordfish" in kept for kept in desktop["history"])


def test_a_field_found_as_keys_for_another_window_are_refused_counts_too(desktop,
                                                                          monkeypatch):
    """Type at pause's mark, for the phrase's window only: the focus had
    moved to a login box, so the keys were refused as "moved" and the full
    check's find was dropped with them."""
    message = rs.Message()
    desktop["answers"] = [True]
    monkeypatch.setattr(focused_window, "changed", lambda window, now: True)
    assert delivery.inject_text(".", "auto", into=("brave-browser", "1"),
                                message=message) == "moved"
    assert message.password_seen


def test_the_quick_check_before_a_line_doesnt_refuse_the_next_phrase(desktop, monkeypatch):
    """Its 50 ms can take a background browser's login field for the
    focused one: one line refused made every later phrase refused too."""
    quick = [True]
    monkeypatch.setattr(atspi_helper, "focused_is_password",
                        lambda budget, *a: budget == atspi_helper.RECHECK_BUDGET_S
                        and bool(quick) and quick.pop())
    typing = output_backends.output_backend()

    class CheckedEachLine:
        def typeable(self, text):
            return text

        def type_text(self, text):
            keyboard_output.refuse_password_field()
            return typing.type_text(text)
    monkeypatch.setattr(output_backends, "output_backend", CheckedEachLine)
    dictate(monkeypatch, said="first part")
    dictate(monkeypatch, said="second part")
    assert quick == [] and desktop["typed"] == ["Second part. "]


@pytest.mark.parametrize("answers, counted", [([], 1), ([False, False, False, True], 0)])
def test_only_a_typed_dictation_counts_toward_the_languages_question(desktop, monkeypatch,
                                                                     answers, counted):
    """What a password field refused at the last moment was looked at for
    its language all the same, and could bring the question."""
    from tuxtalk.service import language_offer
    noticed = []
    monkeypatch.setattr(language_offer, "notice", lambda *args: noticed.append(args))
    desktop["answers"] = answers
    dictate(monkeypatch)
    assert len(noticed) == counted


def test_sending_automatically_doesnt_press_enter_in_a_password_field(desktop, monkeypatch,
                                                                     keyboard):
    """Dictate a username, tab into the password box during the wait: Enter
    there would submit the login form."""
    from tuxtalk.output.backends import VirtualKeyboardOutputBackend
    monkeypatch.setattr(output_backends, "output_backend", VirtualKeyboardOutputBackend)
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(focused_window, "look", lambda: ("firefox", ("tray", "{f1}")))
    pending = {"to": focused_window.look(), "message": rs.Message(),
               "why": "sending automatically", "timer": None, "ticks": [],
               "press": delivery.press_key_now}
    monkeypatch.setattr(send_countdown, "_pending", pending)
    desktop["password"] = True
    send_countdown._send(pending)
    assert keyboard.events == [] and desktop["labels"] == [send_countdown.PASSWORD_FIELD_NOT_SENT]
    desktop["password"], desktop["labels"] = False, []
    pending = dict(pending, refused=None)
    send_countdown._pending = pending
    send_countdown._send(pending)
    assert keyboard.typed_keys() == [28]          # KEY_ENTER


def test_no_wait_doesnt_backspace_in_a_password_field(desktop, monkeypatch):
    """The AI behind "no wait" can take seconds after the first check."""
    erased = []
    monkeypatch.setattr(output_backends, "output_backend",
                        lambda: types.SimpleNamespace(backspaces=lambda n: erased.append(n)))
    monkeypatch.setattr(rs.state, "last_inserted_window", None)
    desktop["password"] = True
    assert delivery.erase_typed("Meet at three. ") is False
    assert erased == []


def test_fix_a_word_doesnt_touch_a_password_field(desktop, monkeypatch):
    from tuxtalk import fix_word_dialog
    keys = []
    monkeypatch.setattr(fix_word_dialog, "_REFOCUS_S", 0)
    monkeypatch.setattr(output_backends, "output_backend",
                        lambda: types.SimpleNamespace(press_keys=lambda c: keys.append(c) or True,
                                                      type_text=lambda t: keys.append(t) or True))
    desktop["password"] = True
    assert fix_word_dialog.fix_in_text("I use tax talk ", (6, 14, "TuxTalk"), "kwrite") is False
    assert keys == []


# --- the desktop's own password prompt ----------------------------------------------

@pytest.mark.parametrize("desktop_name, focused, waiting, refused", [
    ("cinnamon", "tt-sink", True, True),      # drawn by the shell, over the app,
    ("cosmic", "tt-sink", True, True),        # and it takes every key
    ("cinnamon", "tt-sink", False, False),    # nothing waits
    ("kde", None, True, False),               # unknown focus isn't a prompt
    ("kde", "org.kde.polkit-kde-authentication-agent-1", True, True),
    ("kde", "org.kde.polkit-kde-authentication-agent-1", None, True),  # /proc hidden
    ("lxqt", "lxqt-policykit-agent", True, True),
    ("kde", "org.kde.kwrite", True, False),   # the prompt waits behind KWrite
])
def test_the_desktops_own_password_prompt_gets_nothing(desktop, monkeypatch, desktop_name,
                                                       focused, waiting, refused):
    from tuxtalk.desktop import detect as desktop_detect
    monkeypatch.setattr(desktop_detect, "get_desktop_environment", lambda: desktop_name)
    monkeypatch.setattr(focused_window, "_polkit_prompt_waiting", lambda: waiting)
    monkeypatch.setattr(focused_window, "window_class", lambda: focused)
    dictate(monkeypatch)
    assert (desktop["typed"] == []) is refused


def test_the_log_says_a_waiting_prompt_refused_the_dictation(monkeypatch, caplog):
    """A dictation refused on Cinnamon said only "the cursor is in a
    password field", which the accessibility bus and a waiting prompt both
    lead to (issue #40)."""
    from tuxtalk.desktop import detect as desktop_detect
    monkeypatch.setattr(desktop_detect, "get_desktop_environment", lambda: "cinnamon")
    monkeypatch.setattr(focused_window, "_polkit_prompt_waiting", lambda: True)
    with caplog.at_level(logging.INFO, logger="tuxtalk.desktop.focused_window"):
        assert focused_window._password_prompt_has_focus() is True
    assert "password prompt is waiting" in caplog.text


def test_with_no_prompt_waiting_the_focused_window_isnt_asked(desktop, monkeypatch):
    """The check runs before every typed line; asking the tray which window
    has the focus each time would slow typing down for nothing."""
    asked = []
    monkeypatch.setattr(focused_window, "_polkit_prompt_waiting", lambda: False)
    monkeypatch.setattr(focused_window, "window_class", lambda: asked.append(1))
    assert focused_window._password_prompt_has_focus() is False
    assert asked == []


def _proc(root, *processes, cgroup=None):
    """A /proc holding *processes*, each (pid, comm, real uid); the last
    one's service is *cgroup* when given."""
    (root / "1").mkdir(parents=True)
    for pid, comm, uid in processes:
        (root / str(pid)).mkdir()
        (root / str(pid) / "comm").write_text(comm + "\n")
        (root / str(pid) / "status").write_text(f"Name:\t{comm}\nUid:\t{uid}\t{uid}\t0\t0\n")
    if cgroup is not None:
        (root / str(processes[-1][0]) / "cgroup").write_text(cgroup + "\n")


def _socket_service(client_uid):
    """The cgroup of polkit's helper as systemd starts it for a connection."""
    return ("0::/system.slice/system-polkit\\x2dagent\\x2dhelper.slice/"
            f"polkit-agent-helper@0-49156-4100_1124950-{client_uid}.service")


@pytest.mark.parametrize("helper_uid, client, waiting", [
    ("mine", None, True),
    (0, "mine", True),      # polkit 127 and later: run as root for the user who connected
    (0, 54321, False),      # ... for another user, logged in at the same time
    (0, None, True),        # run as root, whose user can't be read: counts as this one's
    (54321, None, False),   # another user's prompt, set-user-ID
    # No desktop agent: pkexec (pid 4100) connected as root, for its real user.
    (0, ("pkexec", "mine"), True),
    (0, ("pkexec", 54321), False),
])
def test_a_waiting_prompt_is_seen_by_its_helper_process(tmp_path, monkeypatch, helper_uid,
                                                        client, waiting):
    """polkit-agent-helper-1 runs while a prompt waits; the kernel keeps the
    first 15 characters of its name."""
    def user(who):
        return os.getuid() if who == "mine" else who
    pkexec = [(4100, "pkexec", user(client[1]))] if isinstance(client, tuple) else []
    cgroup = None if client is None else _socket_service(0 if pkexec else user(client))
    _proc(tmp_path, (77, "bash", os.getuid()), *pkexec,
          (4242, "polkit-agent-he", user(helper_uid)), cgroup=cgroup)
    monkeypatch.setattr(focused_window, "_PROC", str(tmp_path))
    assert REAL_PROMPT_WAITING() is waiting


def test_a_process_name_cut_inside_a_character_is_read_past(tmp_path, monkeypatch):
    """comm keeps 15 bytes, which can end halfway through a character: read
    as text, it raised, and every dictation failed while that process ran."""
    _proc(tmp_path, (77, "bash", os.getuid()))
    (tmp_path / "77" / "comm").write_bytes("abcdefghijklmn\u00e9".encode()[:15] + b"\n")
    monkeypatch.setattr(focused_window, "_PROC", str(tmp_path))
    assert REAL_PROMPT_WAITING() is False


def test_no_helper_running_is_no_prompt(tmp_path, monkeypatch):
    _proc(tmp_path, (77, "bash", os.getuid()))
    monkeypatch.setattr(focused_window, "_PROC", str(tmp_path))
    assert REAL_PROMPT_WAITING() is False


def test_a_proc_that_hides_other_users_cant_tell(tmp_path, monkeypatch):
    """With hidepid, pid 1 isn't there to see."""
    tmp_path.joinpath("4242").mkdir()
    monkeypatch.setattr(focused_window, "_PROC", str(tmp_path))
    assert REAL_PROMPT_WAITING() is None


# --- the question: which widget has the focus, and is it a password field ----------

class FakeA11yBus:
    """The accessibility bus as call_sync sees it: apps, their windows and
    widgets, each a (bus name, path) pair like the real ones."""

    def __init__(self, clock=None):
        self.nodes, self.calls, self.pids, self.commands = {}, [], {}, {}
        self.apps = self._add(("registry", "root"))["children"]
        self.clock = clock or time

    def _add(self, ref, **node):
        self.nodes[ref] = dict(dict(name="", role=0, states=0, children=[], collection=True,
                                    hang=False), **node)
        return self.nodes[ref]

    def app(self, name, focus_role, active=True, collection=True, hang=False, pid=None,
            toolkit="GTK", asleep=False, connection=None, tab_ahead=False):
        """An app with one window holding a text box and the focused widget,
        of *focus_role*. *collection* False is an app without the Collection
        interface (Qt 5), so it is walked; "slow" times out on it. *hang*: it
        never answers at all. *pid*: its process, as the bus daemon tells it;
        "hang": the daemon takes too long to say. *toolkit*: as it tells the
        bus, "Chromium" for Chrome and Electron apps. *asleep*: a Chromium
        tree not built yet, whose window answers only for its states.
        *connection*: its bus name, when two processes of one app are on the
        bus; ":" and the app's name otherwise. *tab_ahead*: a tab without
        text says it's focused too, ahead of both (Qt's item views)."""
        own = connection or f":{name}"

        def ref(path):
            return (own, path)
        if pid is not None:
            self.pids[own] = pid
        common = dict(collection=collection, hang=hang)
        self._add(ref("/2"), role=focus_role, states=SHOWING | FOCUSED | EDITABLE, **common)
        self._add(ref("/3"), role=TEXT, states=SHOWING, **common)
        ahead = []
        if tab_ahead:
            ahead = [ref("/0")]
            self._add(ref("/0"), role=PAGE_TAB, states=SHOWING | FOCUSED, is_text=False, **common)
        self._add(ref("/1"), states=SHOWING | (ACTIVE if active else 0),
                  children=ahead + [ref("/3"), ref("/2")], asleep=asleep, **common)
        self._add(ref("/root"), name=name, children=[ref("/1")], toolkit=toolkit, **common)
        self.apps.append(ref("/root"))

    def call_sync(self, name, path, interface, method, args, reply_type, flags, timeout_ms,
                  cancellable):
        if (name, path) == (atspi_helper._REGISTRY, atspi_helper._ROOT):
            name, path = "registry", "root"
        elif path == atspi_helper._ROOT:
            path = "/root"      # an app's own object
        if method == "GetConnectionUnixProcessID":
            self.calls.append((name, path, method))
            asked = args.unpack()[0]
            if self.pids.get(asked) == "hang":
                self.clock.sleep(timeout_ms / 1000)
                raise GLib.Error("Timeout was reached")
            if asked not in self.pids:
                raise GLib.Error(f"Could not get PID of name '{asked}'")
            return GLib.Variant("(u)", (self.pids[asked],))
        node = self.nodes[(name, path)]
        self.calls.append((name, path, method))
        if node["hang"]:
            self.clock.sleep(timeout_ms / 1000)
            raise GLib.Error("Timeout was reached")
        if node.get("asleep") and method != "GetState":
            raise Gio.DBusError.new_for_dbus_error(
                "org.freedesktop.DBus.Error.UnknownMethod", f"No such method “{method}”")
        if method == "GetChildren":
            return GLib.Variant("(a(so))", (node["children"],))
        if method == "GetState":
            return GLib.Variant("(au)", ([node["states"] & 0xFFFFFFFF, node["states"] >> 32],))
        if method == "GetRole":
            return GLib.Variant("(u)", (node["role"],))
        if method == "Get":
            asked = args.unpack()
            value = node["toolkit"] if asked == (atspi_helper._APPLICATION, "ToolkitName") \
                else node["name"]
            return GLib.Variant("(v)", (GLib.Variant("s", value),))
        if method == "GetMatches":
            if node["collection"] == "slow":
                self.clock.sleep(timeout_ms / 1000)
                raise GLib.Error("Timeout was reached")
            if not node["collection"]:
                raise Gio.DBusError.new_for_dbus_error(
                    "org.freedesktop.DBus.Error.UnknownMethod",
                    "No such interface “org.a11y.atspi.Collection”")
            found = [c for c in node["children"] if self.nodes[c]["states"] & FOCUSED]
            count = args.unpack()[2]    # as many as the rule asks: 0 is every one
            return GLib.Variant("(a(so))", (found[:count] if count else found,))
        if method == "GetInterfaces":
            if node.get("slow_interfaces"):
                self.clock.sleep(timeout_ms / 1000)
                raise GLib.Error("Timeout was reached")
            text = ["org.a11y.atspi.Text"] if node.get("is_text", True) else []
            return GLib.Variant("(as)", (["org.a11y.atspi.Accessible"] + text,))
        if method == "GetAttributes":
            return GLib.Variant("(a{ss})", ({},))
        raise AssertionError(f"unexpected call {method}")


def focus_on(wm_class, pid=None):
    """A focused_app for focused_is_password: the desktop says the window
    of class *wm_class* has the focus, its process *pid* (None: not told).
    No class: the desktop can't say."""
    return lambda: None if wm_class is None else (wm_class, pid)


@pytest.fixture
def bus(monkeypatch):
    """The accessibility bus, on a clock of its own: a call that hangs
    moves it on by the call's timeout, so a time limit is checked exactly,
    however busy the computer running the tests is."""
    clock = FakeClock()
    monkeypatch.setattr(atspi_helper, "time", clock)
    fake = FakeA11yBus(clock)
    monkeypatch.setattr(atspi_helper, "_a11y_bus", lambda deadline: fake)
    monkeypatch.setattr(atspi_helper, "_toolkits", {})
    monkeypatch.setattr(atspi_helper, "_command_of", fake.commands.get)
    return fake


def test_a_focused_password_field_is_found(bus):
    bus.app("gedit", PASSWORD)
    assert atspi_helper.focused_is_password() is True


def test_a_focused_text_box_is_not_a_password_field(bus):
    bus.app("gedit", TEXT)
    assert atspi_helper.focused_is_password() is False


def test_apps_without_the_collection_interface_are_walked(bus):
    bus.app("kwrite", PASSWORD, collection=False)
    assert atspi_helper.focused_is_password() is True


def test_a_password_field_in_a_window_in_the_background_doesnt_count(bus):
    bus.app("seahorse", PASSWORD, active=False)
    assert atspi_helper.focused_is_password() is False


def test_no_accessibility_bus_means_typing_as_usual(monkeypatch):
    monkeypatch.setattr(atspi_helper, "_a11y_bus", lambda deadline: None)
    assert atspi_helper.focused_is_password() is False


def test_a_bus_that_errors_means_typing_as_usual(monkeypatch):
    def broken(deadline):
        raise GLib.Error("The name org.a11y.Bus was not provided by any .service files")
    monkeypatch.setattr(atspi_helper, "_a11y_bus", broken)
    assert atspi_helper.focused_is_password() is False


def test_an_answer_in_an_unexpected_shape_means_typing_as_usual(bus, monkeypatch):
    bus.app("gedit", PASSWORD)
    monkeypatch.setattr(atspi_helper, "_states", lambda *a: "not a number")
    assert atspi_helper.focused_is_password() is False


def test_a_hung_app_is_skipped_in_time(bus):
    """An app that never answers costs one call's timeout, then the next
    app is asked."""
    bus.app("frozen", TEXT, hang=True)
    bus.app("gedit", PASSWORD)
    started = bus.clock.now
    assert atspi_helper.focused_is_password() is True
    assert bus.clock.now - started < atspi_helper.BUDGET_S


def test_hung_apps_after_the_password_field_dont_hide_it(bus):
    """Every app was listed before any focus was looked at, so three apps
    that never answer used up the time, and the dictation was typed into
    the password field found first."""
    bus.app("seahorse", PASSWORD)
    for n in range(3):
        bus.app(f"frozen{n}", TEXT, hang=True)
    assert atspi_helper.focused_is_password() is True


def test_a_bus_where_everything_hangs_gives_up_within_the_budget(bus, monkeypatch):
    for n in range(5):
        bus.app(f"frozen{n}", PASSWORD, hang=True)
    started = bus.clock.now
    assert atspi_helper.focused_is_password() is False
    assert bus.clock.now - started <= atspi_helper.BUDGET_S


def test_a_dictations_check_before_each_line_gives_up_sooner(bus, monkeypatch):
    """Asked again before every line, line break and paste key, a bus that
    hangs held each of them up by the whole quarter second: 20 lines of a
    dictation took 10 s more."""
    for n in range(5):
        bus.app(f"frozen{n}", PASSWORD, hang=True)
    monkeypatch.setattr(focused_window, "focused_app", focus_on("org.kde.kwrite"))
    started = time.monotonic()
    keyboard_output.refuse_password_field()          # no answer in time: typing as usual
    took = time.monotonic() - started
    assert took < atspi_helper.RECHECK_BUDGET_S + atspi_helper.CALL_TIMEOUT_MS / 1000
    assert atspi_helper.RECHECK_BUDGET_S <= atspi_helper.BUDGET_S / 4


def test_a_password_field_left_in_a_background_app_doesnt_refuse_the_dictation(bus):
    """A browser behind KWrite still said its window was active, with its
    login box focused: every dictation into KWrite was refused."""
    bus.app("Firefox", PASSWORD)
    bus.app("kwrite", TEXT)
    assert atspi_helper.focused_is_password(focused_app=focus_on("org.kde.kwrite")) is False


def test_gnome_text_editors_no_clears_a_background_browsers_password_field(bus):
    """GNOME Text Editor is "gnome-text-editor" on the bus and
    org.gnome.TextEditor as a window: its own no counts, so a login box
    left focused in a browser behind it doesn't refuse the dictation."""
    bus.app("Firefox", PASSWORD)
    bus.app("gnome-text-editor", TEXT)
    focused = focus_on("org.gnome.TextEditor")
    assert atspi_helper.focused_is_password(focused_app=focused) is False


def test_a_longer_app_id_ending_like_gnomes_isnt_gnomes_text_editor(bus):
    """io.github.<user>.TextEditor from a user called gnome is another app:
    the real editor's no behind it doesn't clear the password field of the
    app in front, which goes by another name on the bus."""
    bus.app("gnome-text-editor", TEXT)
    bus.app("other-editor", PASSWORD)
    focused = focus_on("io.github.gnome.TextEditor")
    assert atspi_helper.focused_is_password(focused_app=focused) is True


def test_the_focused_apps_own_password_field_still_counts(bus):
    bus.app("kwrite", TEXT)
    bus.app("Firefox", PASSWORD)
    assert atspi_helper.focused_is_password(focused_app=focus_on("firefox")) is True


@pytest.mark.parametrize("focused", [
    "com.brave.Browser",    # the Flatpak, on the bus as "Brave": it may be the one
    None,                   # the desktop can't say which window has the focus
])
def test_a_password_field_counts_where_the_focused_app_cant_be_told_apart(bus, focused):
    bus.app("Brave", PASSWORD)
    bus.app("kwrite", TEXT)
    assert atspi_helper.focused_is_password(focused_app=focus_on(focused)) is True


@pytest.mark.parametrize("budget", [atspi_helper.BUDGET_S, atspi_helper.RECHECK_BUDGET_S])
def test_a_password_field_found_still_counts_when_later_apps_use_up_the_time(bus, budget):
    """Brave's login box had the focus, and apps that hang after it used up
    the time: the password field already found was forgotten, and the
    dictation typed into it. Before the first line and before each line."""
    bus.app("Chromium", PASSWORD)
    for n in range(5):
        bus.app(f"frozen{n}", TEXT, hang=True)
    assert atspi_helper.focused_is_password(budget, focus_on("org.kde.kwrite")) is True


def test_the_focused_apps_no_still_clears_a_background_one_when_the_time_runs_out(bus):
    bus.app("Firefox", PASSWORD)
    bus.app("kwrite", TEXT)
    for n in range(5):
        bus.app(f"frozen{n}", TEXT, hang=True)
    assert atspi_helper.focused_is_password(focused_app=focus_on("org.kde.kwrite")) is False


def test_a_focused_app_that_doesnt_answer_hasnt_said_no(bus):
    """Only an answer clears another app's password field."""
    bus.app("Firefox", PASSWORD)
    bus.app("kwrite", TEXT, collection="slow")
    assert atspi_helper.focused_is_password(focused_app=focus_on("org.kde.kwrite")) is True


def test_a_slow_tray_doesnt_hold_up_the_check_before_each_line(bus):
    """Which app has the focus comes from the tray, which has 1.5 s when
    its loop is busy: the 50 ms check before each line took that long."""
    import threading
    answered = threading.Event()

    def slow_tray():
        answered.wait(1.5)
        return "org.kde.kwrite", None
    bus.app("Firefox", PASSWORD)
    started = time.monotonic()
    try:
        # Not told in time: the password field may be in the focused app.
        assert atspi_helper.focused_is_password(atspi_helper.RECHECK_BUDGET_S, slow_tray) is True
        assert time.monotonic() - started < 0.5
    finally:
        answered.set()
        _wait_for_the_look_to_end()


def _wait_for_the_look_to_end():
    """For the next test's look, which an earlier one still running makes None."""
    for _ in range(200):
        if not atspi_helper._looking:
            return
        time.sleep(0.01)
    raise AssertionError("the focused-app look never ended")


def test_a_look_that_never_answers_doesnt_hold_up_quitting():
    """A look at the focused app that hangs (an X server that stopped
    answering) kept TuxTalk from quitting: Python waited for its thread."""
    import subprocess
    import sys
    code = ("import threading, time\n"
            "import tuxtalk.desktop.atspi_helper as atspi_helper\n"
            "never = threading.Event()\n"
            "assert atspi_helper._in_time(never.wait, time.monotonic() + 0.05) is None\n"
            "print('unknown', flush=True)\n")
    child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    try:
        out, _ = child.communicate(timeout=10)
        assert child.returncode == 0 and out.strip() == "unknown"
    finally:
        child.kill()
        child.wait()


def test_a_password_field_counts_when_asking_for_the_focused_app_fails(bus):
    def broken():
        raise RuntimeError("an odd answer from the desktop")
    bus.app("Firefox", PASSWORD)
    assert atspi_helper.focused_is_password(focused_app=broken) is True


@pytest.mark.parametrize("background_first", [True, False])
def test_code_behind_code_oss_doesnt_refuse_the_dictation(bus, background_first):
    """Code's stale login box counted as Code - OSS's own, since "Code" is
    the first word of the class code-oss: dictation into Code - OSS was refused."""
    apps = [("Code", PASSWORD), ("Code OSS", TEXT)]
    for name, role in apps if background_first else apps[::-1]:
        bus.app(name, role)
    assert atspi_helper.focused_is_password(focused_app=focus_on("code-oss")) is False


def test_an_app_named_like_the_classs_first_word_cant_clear_a_password_field(bus):
    bus.app("Firefox", PASSWORD)
    bus.app("Code", TEXT)
    assert atspi_helper.focused_is_password(focused_app=focus_on("code-oss")) is True


@pytest.mark.parametrize("bus_name, wm_class, focused_pid", [
    ("gnome-terminal-server", "Gnome-terminal", None),     # X11, by name
    ("gnome-terminal-server", "org.gnome.Terminal", None),  # Wayland
    ("soffice", "libreoffice-writer", None),
    ("java", "jetbrains-idea", 4003),       # no known pair: X11's process tells
])
def test_a_background_browsers_password_field_doesnt_refuse_an_app_named_otherwise(
        bus, bus_name, wm_class, focused_pid):
    """Chromium behind gnome-terminal and LibreOffice on Cinnamon still said
    its window was active, with its login box focused, and their names on
    the bus aren't their window classes: every dictation into them was
    refused (issue #40). The focused window's own app said no."""
    bus.app("Chromium", PASSWORD, pid=3643)
    bus.app(bus_name, TEXT, pid=4003)
    focused = focus_on(wm_class, focused_pid)
    assert atspi_helper.focused_is_password(focused_app=focused) is False


@pytest.mark.parametrize("budget", [atspi_helper.BUDGET_S, atspi_helper.RECHECK_BUDGET_S])
def test_the_focused_processs_no_counts_when_later_apps_use_up_the_time(bus, budget):
    """Its process was asked only after every app had answered, by when
    hung apps had used up the time: the browser's field counted again."""
    bus.app("Chromium", PASSWORD, pid=3643)
    bus.app("java", TEXT, pid=4003)
    for n in range(5):
        bus.app(f"frozen{n}", TEXT, hang=True)
    focused = focus_on("jetbrains-idea", 4003)
    assert atspi_helper.focused_is_password(budget, focused) is False


@pytest.mark.parametrize("collection", [True, False])
def test_a_qt_apps_password_field_behind_a_focused_tab_still_refuses(bus, collection):
    """Qt's item views say their current tab or list item is focused,
    whether they have the keyboard or not, ahead of the box that has it:
    asked (Qt 6) or walked (Qt 5), they're passed by for the password
    field."""
    bus.app("keepassxc", PASSWORD, collection=collection, tab_ahead=True, toolkit="Qt")
    assert atspi_helper.focused_is_password() is True


def test_a_password_field_found_first_counts_however_slow_its_other_answers(bus):
    """The focused widget's role is all the check needs: a slow answer to
    another question about it can't hide the password field."""
    bus.app("gedit", PASSWORD)
    bus.nodes[(":gedit", "/2")]["slow_interfaces"] = True
    assert atspi_helper.focused_is_password() is True


@pytest.mark.parametrize("focused", [PUSH_BUTTON, LIST_ITEM])
def test_a_focused_button_or_list_row_ends_the_walk_at_once(bus, focused):
    """GTK 4 has no Collection interface, so its windows are walked: a
    focused button or list row (a role Qt's item views share) ends the
    walk there, and the rest of a big window isn't asked, which would use
    up the time the check before each line has."""
    bus.app("gnome-calculator", focused, collection=False)
    button = bus.nodes[(":gnome-calculator", "/2")]
    button["is_text"] = False
    window = bus.nodes[(":gnome-calculator", "/1")]
    for i in range(200):
        label = (":gnome-calculator", f"/label{i}")
        bus._add(label, role=LABEL, states=SHOWING, collection=False, hang=False)
        window["children"].append(label)
    assert atspi_helper.focused_is_password() is False
    assert not any(path.startswith("/label") for _, path, _ in bus.calls)


def test_a_second_process_of_the_focused_app_with_a_password_field_doesnt_refuse(bus):
    """Two Firefox profiles: the one in the background left its login box
    focused, the one in front has a text box. By name both are the focused
    app; the process tells them apart, and the words are typed."""
    bus.app("Firefox", PASSWORD, pid=1200, connection=":1.20")
    bus.app("Firefox", TEXT, pid=3400, connection=":1.34")
    assert atspi_helper.focused_is_password(focused_app=focus_on("firefox", 3400)) is False


def test_the_focused_process_with_the_password_field_still_refuses(bus):
    bus.app("Firefox", TEXT, pid=1200, connection=":1.20")
    bus.app("Firefox", PASSWORD, pid=3400, connection=":1.34")
    assert atspi_helper.focused_is_password(focused_app=focus_on("firefox", 3400)) is True


def test_a_flatpak_app_in_front_is_told_by_its_name(bus):
    """A Flatpak app reaches the accessibility bus through xdg-dbus-proxy,
    so the bus names the proxy's process, never the focused window's. Its
    name decides: its text box in front clears a background browser's
    stale login box, and the words are typed."""
    bus.app("Firefox", PASSWORD, pid=1200)
    bus.app("org.gnome.TextEditor", TEXT, pid=4652)
    bus.commands[4652] = "xdg-dbus-proxy"
    focused = focus_on("org.gnome.TextEditor", 4740)
    assert atspi_helper.focused_is_password(focused_app=focused) is False


def test_a_flatpak_chromiums_own_login_box_still_refuses(bus):
    """Flatpak Chromium, its window not marked active (Plasma 6), its login
    box focused: found by its name, and the words aren't typed into it."""
    bus.app("Chromium", PASSWORD, pid=4652, active=False, toolkit="Chromium")
    bus.commands[4652] = "xdg-dbus-proxy"
    focused = focus_on("chromium-browser", 4740)
    assert atspi_helper.focused_is_password(focused_app=focused) is True


@pytest.mark.parametrize("app_pid, focused_pid", [
    (4003, 9999),       # another process: not the focused app
    (None, 4003),       # the bus can't tell (an app gone meanwhile)
    (4003, None),       # the desktop can't (Wayland, a window over the network)
    ("hang", 4003),     # the bus daemon too slow to tell
])
def test_an_app_not_known_to_be_the_focused_process_cant_clear_a_password_field(
        bus, app_pid, focused_pid):
    """An app that isn't the focused window's process, or can't be told to
    be, can't clear another app's password field."""
    bus.app("Chromium", PASSWORD, pid=3643)
    bus.app("java", TEXT, pid=app_pid)
    focused = focus_on("jetbrains-idea", focused_pid)
    assert atspi_helper.focused_is_password(focused_app=focused) is True


@pytest.mark.parametrize("focused, said", [
    (("Xed", 2673), "while Xed has the focus"),
    (None, "while which app has the focus can't be told"),
])
def test_the_log_says_which_apps_password_field_refused_the_dictation(bus, caplog, focused,
                                                                     said):
    bus.app("Chromium", PASSWORD, pid=3643)
    with caplog.at_level(logging.INFO, logger="tuxtalk.desktop.atspi_helper"):
        assert atspi_helper.focused_is_password(focused_app=lambda: focused) is True
    assert f"a password field has the focus in Chromium {said}" in caplog.text


@pytest.mark.parametrize("look, expected", [
    (("Gnome-terminal", ("compositor", 0x5600006)), ("Gnome-terminal", 4003)),  # X11
    (("org.kde.kwrite", ("tray", "{8c1d}")), ("org.kde.kwrite", None)),  # KWin's id
    ((None, ("own", None)), None),             # one of TuxTalk's own: not known
])
def test_the_focused_app_is_told_with_its_process_where_the_compositor_says(
        monkeypatch, look, expected):
    from tuxtalk.desktop import compositor_focus
    monkeypatch.setattr(focused_window, "look", lambda: look)
    monkeypatch.setattr(compositor_focus, "window_pid",
                        lambda window: 4003 if window == 0x5600006 else pytest.fail(window))
    assert focused_window.focused_app() == expected


def test_the_focused_processs_own_password_field_counts_whatever_its_name(bus):
    """LibreOffice's password dialog, behind a window of xed that still
    says it's active: "soffice" on the bus isn't the class
    libreoffice-writer, but it is the focused window's process."""
    bus.app("xed", TEXT, pid=2673)
    bus.app("soffice", PASSWORD, pid=4070)
    assert atspi_helper.focused_is_password(
        focused_app=focus_on("libreoffice-writer", 4070)) is True


def test_brave_on_the_bus_is_the_brave_browser_window(bus):
    bus.app("Brave", TEXT)
    bus.app("Firefox", PASSWORD)
    assert atspi_helper.focused_is_password(focused_app=focus_on("brave-browser")) is False


def test_chromes_password_field_counts_with_no_window_marked_active(bus):
    """Chromium and Electron apps mark a window active only now and then."""
    bus.app("Google Chrome", PASSWORD, active=False, toolkit="Chromium")
    assert atspi_helper.focused_is_password(focused_app=focus_on("google-chrome")) is True


def test_an_unmarked_app_in_the_background_doesnt_refuse_the_dictation(bus):
    bus.app("Google Chrome", PASSWORD, active=False, toolkit="Chromium")
    assert atspi_helper.focused_is_password(focused_app=focus_on("org.kde.kwrite")) is False


def test_chromes_own_no_clears_a_password_field_left_in_a_background_app(bus):
    bus.app("kwrite", PASSWORD)
    bus.app("Google Chrome", TEXT, active=False, toolkit="Chromium")
    assert atspi_helper.focused_is_password(focused_app=focus_on("google-chrome")) is False


def test_the_shells_own_prompt_counts_while_chromes_tree_is_asleep(bus):
    bus.app("Google Chrome", TEXT, active=False, toolkit="Chromium", asleep=True)
    bus.app("gnome-shell", PASSWORD)
    assert atspi_helper.focused_is_password(focused_app=focus_on("google-chrome")) is True


def test_the_focused_window_isnt_asked_for_an_unmarked_app_of_another_toolkit(bus):
    """Only Chromium and Electron apps leave their windows unmarked, and a
    look at the focused window for every check would slow every line."""
    looks = []
    bus.app("gedit", TEXT)
    bus.app("Firefox", TEXT, active=False)
    assert atspi_helper.focused_is_password(focused_app=lambda: looks.append(1)) is False
    assert looks == []


def test_chromes_password_field_counts_after_its_toolkit_was_slow_to_answer(bus, monkeypatch):
    """A first question that ran out of time isn't kept as "not Chrome"."""
    bus.app("Google Chrome", PASSWORD, active=False, toolkit="Chromium")
    real, slow = bus.call_sync, [True]

    def first_toolkit_question_times_out(name, path, interface, method, args, *rest):
        if method == "Get" and args.unpack()[1] == "ToolkitName" and slow:
            slow.clear()
            raise GLib.Error.new_literal(Gio.io_error_quark(), "Timeout was reached",
                                         Gio.IOErrorEnum.TIMED_OUT)
        return real(name, path, interface, method, args, *rest)
    monkeypatch.setattr(bus, "call_sync", first_toolkit_question_times_out)
    assert atspi_helper.focused_is_password(focused_app=focus_on("google-chrome")) is False
    assert atspi_helper.focused_is_password(focused_app=focus_on("google-chrome")) is True


def test_the_shells_own_prompt_counts_while_another_apps_toolkit_hangs(bus, monkeypatch):
    """A background app that never says its toolkit can't use up the time
    of the check before each line before the shell's prompt is asked."""
    bus.app("gnome-shell", PASSWORD)
    bus.app("Slack", TEXT, active=False)
    real = bus.call_sync

    def toolkit_hangs(name, path, interface, method, args, reply_type, flags, timeout_ms, c):
        if name == ":Slack" and method == "Get" and args.unpack()[1] == "ToolkitName":
            bus.clock.sleep(timeout_ms / 1000)
            raise GLib.Error("Timeout was reached")
        return real(name, path, interface, method, args, reply_type, flags, timeout_ms, c)
    monkeypatch.setattr(bus, "call_sync", toolkit_hangs)
    assert atspi_helper.focused_is_password(atspi_helper.RECHECK_BUDGET_S,
                                            focused_app=focus_on("org.gnome.Nautilus")) is True


def test_the_shells_own_prompt_counts_beside_an_active_app_whose_toolkit_hangs(bus, monkeypatch):
    """An app in the background can still call a window active; its toolkit
    isn't asked before each line, so it can't use up the time either."""
    bus.app("gnome-shell", PASSWORD)
    bus.app("Slack", TEXT)
    real = bus.call_sync

    def toolkit_hangs(name, path, interface, method, args, reply_type, flags, timeout_ms, c):
        if name == ":Slack" and method == "Get" and args.unpack()[1] == "ToolkitName":
            bus.clock.sleep(timeout_ms / 1000)
            raise GLib.Error("Timeout was reached")
        return real(name, path, interface, method, args, reply_type, flags, timeout_ms, c)
    monkeypatch.setattr(bus, "call_sync", toolkit_hangs)
    assert atspi_helper.focused_is_password(atspi_helper.RECHECK_BUDGET_S,
                                            focused_app=focus_on("org.gnome.Nautilus")) is True


def test_a_wake_waiting_on_a_hung_look_isnt_joined_by_another(bus):
    """A look at the focused app can hang (an X server that stopped
    answering): each recording would leave one more thread waiting."""
    import threading
    looks, release = [], threading.Event()

    def hangs():
        looks.append(1)
        release.wait(5)
    first = threading.Thread(target=atspi_helper.wake, args=(hangs,))
    first.start()
    while not looks:
        time.sleep(0.001)
    atspi_helper.wake(hangs)
    release.set()
    first.join()
    assert looks == [1]


def test_a_recording_starts_wake_leaves_the_password_check_its_own_look(bus):
    """The wake runs on a thread of its own; it must not hold the one look
    at the focused app a password check made meanwhile needs."""
    seen = []
    bus.app("Google Chrome", TEXT, active=False, toolkit="Chromium")
    atspi_helper.wake(lambda: seen.append(atspi_helper._looking) or ("google-chrome", None))
    assert seen == [False]


def test_waking_only_the_app_with_the_focus(bus):
    """Chromium and Electron build their tree of widgets only once asked,
    and the wake learns the app's toolkit, which the checks before each
    line don't ask themselves."""
    bus.app("Google Chrome", TEXT, active=False, toolkit="Chromium")
    bus.app("Firefox", TEXT, active=False)
    atspi_helper.wake(focus_on("google-chrome"))
    assert [c for c in bus.calls if c[2] == "GetAttributes"] == [
        (":Google Chrome", "/root", "GetAttributes")]
    assert atspi_helper._toolkits == {":Google Chrome": "Chromium"}


def test_a_wake_with_no_accessibility_bus_does_nothing(monkeypatch):
    monkeypatch.setattr(atspi_helper, "_a11y_bus", lambda deadline: None)
    asked = []
    atspi_helper.wake(lambda: asked.append(1))
    assert asked == []


def test_the_shells_own_password_prompt_counts_over_any_app(bus):
    bus.app("gedit", TEXT)
    bus.app("gnome-shell", PASSWORD)
    assert atspi_helper.focused_is_password(focused_app=focus_on("org.gnome.gedit")) is True


def test_the_focused_window_is_asked_only_once_a_password_field_is_found(bus):
    """A look at it for every check would slow every line down for nothing."""
    looks = []
    bus.app("gedit", TEXT)
    bus.app("kwrite", TEXT)
    assert atspi_helper.focused_is_password(focused_app=lambda: looks.append(1)) is False
    assert looks == []


def test_a_slow_search_isnt_followed_by_a_walk_of_the_same_app(bus):
    bus.app("slowpoke", PASSWORD, collection="slow")
    assert atspi_helper.focused_is_password() is False
    assert ("GetChildren" not in
            [method for name, path, method in bus.calls if path == "/1"])


def test_every_active_window_is_asked(bus, caplog):
    """A desktop shell that calls its own window active too must not hide
    the app the focus is really in."""
    bus.app("cinnamon", TEXT)
    bus.app("gedit", PASSWORD)
    with caplog.at_level(logging.INFO, logger="tuxtalk.desktop.atspi_helper"):
        assert atspi_helper.focused_is_password() is True
    assert "several apps" in caplog.text


def test_gnome_shells_own_password_prompt_counts(bus):
    """The password prompt GNOME shows for pkexec, the keyring or Wi-Fi is
    part of gnome-shell, and TuxTalk typed into it on Ubuntu."""
    bus.app("gedit", TEXT)
    bus.app("gnome-shell", PASSWORD)
    assert atspi_helper.focused_is_password() is True


def test_the_shells_own_prompt_is_logged_without_asking_for_the_focused_app(bus, caplog):
    """It counts wherever the focus is; a look just for the log line would
    wait on the tray for nothing."""
    looks = []
    bus.app("gedit", TEXT)
    bus.app("gnome-shell", PASSWORD)
    with caplog.at_level(logging.INFO, logger="tuxtalk.desktop.atspi_helper"):
        assert atspi_helper.focused_is_password(focused_app=lambda: looks.append(1)) is True
    assert "gnome-shell's own password prompt has the focus" in caplog.text
    assert looks == []


def test_gnome_shell_beside_an_app_is_not_several_apps(bus, caplog):
    """Its stage always says it's active, which says nothing about the focus."""
    bus.app("gnome-shell", TEXT)
    bus.app("gedit", TEXT)
    with caplog.at_level(logging.INFO, logger="tuxtalk.desktop.atspi_helper"):
        assert atspi_helper.focused_is_password() is False
    assert "several apps" not in caplog.text


@pytest.fixture
def no_connection_yet(monkeypatch):
    monkeypatch.setattr(atspi_helper, "_bus", None)
    monkeypatch.setattr(atspi_helper, "_connecting", False)


def test_a_bus_that_never_finishes_connecting_doesnt_hold_up_typing(no_connection_yet,
                                                                     monkeypatch):
    """Opening the connection can hang on D-Bus's 25 s handshake timeout."""
    import threading
    gives_up = threading.Event()
    monkeypatch.setattr(atspi_helper, "_open_bus", lambda: gives_up.wait(10) and None)
    try:
        started = time.monotonic()
        assert atspi_helper.focused_is_password() is False
        assert time.monotonic() - started < atspi_helper.BUDGET_S + 0.5
        # While it's still trying, the next question doesn't wait at all.
        started = time.monotonic()
        assert atspi_helper.focused_is_password() is False
        assert time.monotonic() - started < atspi_helper.BUDGET_S / 2
    finally:
        gives_up.set()
        for thread in threading.enumerate():
            if thread.name == "a11y-bus":
                thread.join(5)


def test_the_first_question_waits_for_a_quick_connection(no_connection_yet, monkeypatch):
    fake = FakeA11yBus()
    fake.app("gedit", PASSWORD)
    fake.is_closed = lambda: False
    monkeypatch.setattr(atspi_helper, "_open_bus", lambda: fake)
    assert atspi_helper.focused_is_password() is True


def test_live_texts_quick_recheck_doesnt_make_the_recording_private(desktop, monkeypatch):
    """Its 50 ms budget can take a background browser's login field for the
    focused one: counted, the whole dictation was dropped."""
    from tuxtalk.service import live_text
    monkeypatch.setattr(atspi_helper, "focused_is_password",
                        lambda budget, *a: budget == atspi_helper.RECHECK_BUDGET_S)
    monkeypatch.setattr(live_text, "_stop_reading", lambda dictation: None)
    rec = rs.state.current
    assert live_text._may_show(types.SimpleNamespace(rec=rec), atspi_helper.RECHECK_BUDGET_S) \
        is False
    assert not rec.message.password_known()


def test_a_password_field_live_texts_quick_recheck_finds_is_looked_at_fully(desktop,
                                                                          monkeypatch):
    """Moved into a password field mid-recording and out again before
    letting go: the quick recheck hid the words but nothing noted the field,
    and the recording was typed and kept."""
    from tuxtalk.service import live_text
    message = rs.state.current.message
    desktop["password"] = True
    monkeypatch.setattr(live_text, "_stop_reading", lambda dictation: None)
    live_text._may_show(types.SimpleNamespace(rec=rs.state.current), 0.05)
    assert message.password_known()
