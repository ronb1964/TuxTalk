"""Recent Dictations: the in-memory list of the last few dictations.

It exists so text that landed in the wrong window can be copied again, so the
important properties are that every dictation is recorded before it is typed,
that the list stays short and in RAM-backed storage, and that the tray and the
GNOME extension present it the same way.
"""
import os
import stat
import threading
import time

import numpy as np
import pytest

from tuxtalk.service import history, last_dictation
from tuxtalk.service import recording_state as rs
from tuxtalk.service import engine
from tuxtalk.service import dictation_text
from tuxtalk.service import delivery
from tuxtalk.service import pipeline


# Saved before conftest points every test at a throwaway file: these tests
# check where the real one goes.
_REAL_HISTORY_PATH = history.history_path


@pytest.fixture(autouse=True)
def runtime_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "history_path", _REAL_HISTORY_PATH)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    return tmp_path


def test_newest_first_and_capped():
    for i in range(history.MAX_ENTRIES + 5):
        history.add_entry(f"dictation {i}")
    entries = history.get_entries()
    assert len(entries) == history.MAX_ENTRIES
    assert entries[0] == f"dictation {history.MAX_ENTRIES + 4}"


def test_repeating_a_dictation_moves_it_to_the_top_instead_of_duplicating():
    history.add_entry("one")
    history.add_entry("two")
    history.add_entry("one")
    assert history.get_entries() == ["one", "two"]


def test_one_that_came_back_then_said_again_is_the_newest_as_said(monkeypatch):
    """A recording heard again (A), then A said again, then one kept after
    A's and heard again (B): B went above A, so Paste Last Dictation typed
    B, though A was the last thing said."""
    monkeypatch.setattr(history, "_came_back", {})
    history.add_entry("first")
    assert history.add_older("A", lambda: True, kept_at=200)
    history.add_entry("A")
    assert history.add_older("B", lambda: True, kept_at=300)
    assert history.get_entries()[0] == "A"


def test_what_came_back_is_let_go_once_cleared(monkeypatch):
    monkeypatch.setattr(history, "_came_back", {})
    history.add_entry("first")
    assert history.add_older("A", lambda: True, kept_at=200)
    history.clear()
    history.add_entry("second")
    assert history.add_older("B", lambda: True, kept_at=100)
    assert history._key("A") not in history._came_back


def test_what_came_back_is_let_go_once_pushed_off_the_end(monkeypatch):
    """Its words stayed in the service's memory after they'd left the list."""
    monkeypatch.setattr(history, "_came_back", {})
    history.add_entry("first")
    assert history.add_older("A", lambda: True, kept_at=200)
    for i in range(history.MAX_ENTRIES):
        history.add_entry(f"dictation {i}")
    assert history._came_back == {}


def test_an_entry_can_replace_the_one_it_grew_out_of():
    """Type at pause: a recording's entry grows phrase by phrase."""
    history.add_entry("earlier")
    history.add_entry("We meet")
    history.replace_entry("We meet ", "We meet. The end.")
    assert history.get_entries() == ["We meet. The end.", "earlier"]


def test_spoken_line_breaks_are_stored_as_real_newlines():
    history.add_entry("First line.\xa7SHIFT_ENTER\xa7Second line. ")
    assert history.get_entries() == ["First line.\nSecond line."]


def test_blank_text_is_ignored():
    history.add_entry("   ")
    history.add_entry(None)
    assert history.get_entries() == []


def test_file_lives_in_the_runtime_dir_and_is_private(runtime_dir):
    history.add_entry("secret-ish")
    path = runtime_dir / "talktype-history.json"
    assert path.exists()
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_without_a_private_runtime_folder_nothing_is_kept(runtime_dir, monkeypatch):
    """A misconfigured, shared runtime folder, or none: the locks fall back to
    /tmp, which may be on disk, so dictated text would outlive the session
    there. Recent Dictations keeps nothing instead, never written anywhere."""
    from tuxtalk import single_instance
    shared = runtime_dir / "shared"
    shared.mkdir()
    shared.chmod(0o777)
    monkeypatch.setattr(single_instance, "FALLBACK_ROOT", str(runtime_dir))
    for session in (str(shared), str(runtime_dir / "missing")):
        monkeypatch.setenv("XDG_RUNTIME_DIR", session)
        history.add_entry("secret-ish")
        assert history.get_entries() == []
        history.clear()
    written = [p for p in runtime_dir.rglob("*") if p.is_file()]
    assert written == []


def test_a_private_runtime_folder_keeps_them(runtime_dir):
    history.add_entry("first")
    history.add_entry("second")
    assert history.get_entries() == ["second", "first"]
    assert (runtime_dir / "talktype-history.json").exists()


def test_clear_and_missing_or_corrupt_file(runtime_dir):
    assert history.get_entries() == []          # no file yet
    history.add_entry("x")
    history.clear()
    assert history.get_entries() == []
    history.clear()                             # clearing twice is fine
    (runtime_dir / "talktype-history.json").write_text("{not json")
    assert history.get_entries() == []


@pytest.mark.parametrize("content", ["null", "123", '"words"', '{"a": "b"}'])
def test_a_list_file_of_another_shape_reads_as_none_and_takes_new_ones(runtime_dir, content):
    """Valid JSON that isn't a list raised, and every dictation failed with
    it: the list is saved before the words are typed."""
    (runtime_dir / "talktype-history.json").write_text(content)
    assert history.get_entries() == []
    history.add_entry("hello")
    assert history.get_entries() == ["hello"]


def test_preview_is_one_short_line():
    assert history.preview("short") == "short"
    long_text = "word " * 40
    p = history.preview("line one\nline two " + long_text)
    assert "\n" not in p
    assert len(p) <= history.PREVIEW_CHARS and p.endswith("…")


def test_dictation_is_recorded_before_it_is_typed(monkeypatch):
    """Even if typing goes to the wrong place or fails, the text is recoverable."""

    order = []
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "hello there")
    monkeypatch.setattr(dictation_text, "prepare_text", lambda raw, *a, **k: "Hello there. ")
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr(delivery, "inject_text",
                        lambda text, mode, **kw: order.append(("typed", history.get_entries())))

    # A full second: a near-silent 0.1 s would be dropped as an accidental tap
    # (silence.is_speechless_tap) before reaching the engine.
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                               smart_quotes=False, notify_on=False,
                               message=rs.state.current.message)

    assert order == [("typed", ["Hello there."])]


def test_the_tray_places_recent_dictations_first(tray_menu):
    """CLAUDE.md menu order: the on/off switch, the wake word's item
    (hidden unless it's on), then Recent Dictations, Fix a Word, Transcribe
    a File. Restart Service sits at the end, with Help and
    Check for Updates (0.16 simplicity review). The GNOME menu matches it
    item for item (test_gnome_extension)."""
    items = [item.get_label() or "---" for item in tray_menu.get_children()]
    assert items[:6] == ["Turn Dictation On", "Pause Wake Word", "Recent Dictations",
                         "Fix a Word...", "Transcribe a File...", "---"]
    # Dictation reads Off until the status comes.
    assert items[-4:] == ["Check for Updates...", "Restart Service", "---", "Quit TuxTalk"]


def test_full_text_lines_wraps_keeps_breaks_and_caps():
    lines = history.full_text_lines("First paragraph here.\n\nSecond " + "word " * 30, width=20)
    assert lines[0] == "First paragraph"
    assert "" not in lines                      # blank lines dropped
    assert all(len(l) <= 20 for l in lines)

    many = history.full_text_lines("word " * 500, width=20, max_lines=10)
    assert len(many) == 10 and many[-1].endswith("…")


def test_each_tray_entry_opens_a_hover_view_with_copy(monkeypatch):
    """KDE drops tooltips from tray menus, so the full text lives in a submenu."""
    import types
    import gi
    gi.require_version("Gtk", "3.0")
    from tuxtalk.tray import menu as tray_menu

    copied, fixing = [], []
    monkeypatch.setattr(tray_menu, "copy_dictation", copied.append)
    menu = types.SimpleNamespace(
        tray=types.SimpleNamespace(show_fix_word_dialog=fixing.append))
    text = "One.\nTwo " + "word " * 30
    submenu = tray_menu.TrayMenu._history_entry_submenu(menu, text, 3)

    items = {c.get_label(): c for c in submenu.get_children()}
    labels = [c.get_label() for c in submenu.get_children()]
    assert labels[0] == "One." and labels[-2:] == ["Copy", "Fix a Word..."]
    items["Copy"].activate()
    assert copied == [text]   # the whole dictation, not the wrapped display
    items["Fix a Word..."].activate()
    assert fixing == [3]      # opens the Fix a Word window on this dictation


def test_dictation_is_named_for_what_a_click_does(monkeypatch):
    """"Turn Dictation Off" (checkmarked, as it's on) or "Turn Dictation On":
    "Dictation off" read as an action as easily as a state. The words carry
    the state, so a screen reader reads it on every desktop. The tray's
    status poll only changes the words; a click starts or stops dictation."""
    from tuxtalk import config
    from tuxtalk.tray import tray, menu as tray_menu
    monkeypatch.setattr(config, "load_config", config.Settings)
    t = tray.DictationTray.__new__(tray.DictationTray)
    asked = []
    monkeypatch.setattr(t, "start_service", lambda w: asked.append("start"), raising=False)
    monkeypatch.setattr(t, "stop_service", lambda w: asked.append("stop"), raising=False)
    t.dbus_service = None
    t.menu = tray_menu.TrayMenu(t)
    toggle = t.menu.service_toggle
    try:
        for running in (True, False, True):   # the status poll, as it runs
            t.update_menu_display(is_running=running)
            assert toggle.get_label() == ("Turn Dictation Off" if running
                                          else "Turn Dictation On")
        assert asked == []
        toggle.activate()                      # the user clicks it: off
        assert toggle.get_label() == "Turn Dictation On"
        toggle.activate()                      # and on again
        assert asked == ["stop", "start"]
    finally:
        t.menu.widget.destroy()


def test_clear_history_is_not_undone_by_a_dictation_finishing_meanwhile(monkeypatch):
    """A dictation read the list, Clear History ran (the tray or the GNOME
    extension, another process), then the dictation wrote the list back with
    the cleared texts in it. People clear the list for privacy."""
    import threading
    import time
    history.add_entry("something private")
    read_list = history._read_entries
    cleared = threading.Event()

    def read_while_someone_clears():
        entries = read_list()
        clearing = threading.Thread(target=lambda: (history.clear(), cleared.set()))
        clearing.start()
        time.sleep(0.2)             # Clear History, while the dictation is saved
        return entries
    monkeypatch.setattr(history, "_read_entries", read_while_someone_clears)
    history.add_entry("the newest dictation")
    monkeypatch.setattr(history, "_read_entries", read_list)
    assert cleared.wait(5)
    assert "something private" not in history.get_entries()


def test_a_lock_that_fails_does_not_stop_the_dictation_being_typed(monkeypatch):
    """With the runtime folder full, writing the PID in the history lock
    fails. Recent Dictations misses that one, and the words are still typed."""
    from tuxtalk import single_instance

    def full_disk(lock, wait_s=0.0):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(single_instance, "claim", full_disk)
    typed = []
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "hello there")
    monkeypatch.setattr(dictation_text, "prepare_text", lambda raw, *a, **k: "Hello there. ")
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr(delivery, "inject_text", lambda text, mode, **kw: typed.append(text))

    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False,
                                   message=rs.state.current.message)

    assert typed == ["Hello there. "]
    assert history.get_entries() == []


def _list_with(*entries):
    """The list holding *entries*, newest first, written before any lock is
    held by the test."""
    for entry in reversed(entries):
        history.add_entry(entry)


def test_a_dictation_behind_a_change_that_doesnt_end_is_left_out(monkeypatch):
    """A change written beside another is how cleared entries came back, so
    an addition is never written without the lock: behind a stuck one, the
    dictation goes on without its entry."""
    from tuxtalk import single_instance
    _list_with("something earlier")
    held = single_instance.open_lock("history.lock")
    assert single_instance.claim(held)
    monkeypatch.setattr(history, "LOCK_WAIT_S", 0.1)
    try:
        history.add_entry("the newest dictation")
    finally:
        held.close()
    assert history.get_entries() == ["something earlier"]


def test_a_refused_password_comes_out_though_the_list_is_held_for_seconds():
    """A dictation refused by a password field may be the password: taking
    it back out waits for a change that takes seconds, where a dictation
    would give up and carry on. Gone ahead without the lock, the other
    change would write it back when it ends."""
    from tuxtalk import single_instance
    _list_with("swordfish")
    held = single_instance.open_lock("history.lock")
    assert single_instance.claim(held)

    def the_other_change_ends():
        history._save(["what the other change added", "swordfish"])
        held.close()
    release = threading.Timer(3.0, the_other_change_ends)
    release.start()
    history.forget("swordfish")
    release.join()
    assert history.get_entries() == ["what the other change added"]


def test_a_refused_password_comes_out_though_the_list_stays_held(monkeypatch):
    """Held past the wait (a frozen tray), the password comes out anyway,
    without the lock: kept, it showed in the menus until logout."""
    from tuxtalk import single_instance
    _list_with("swordfish", "something earlier")
    held = single_instance.open_lock("history.lock")
    assert single_instance.claim(held)
    monkeypatch.setattr(history, "REMOVAL_WAIT_S", 0.2)
    try:
        history.forget("swordfish")
    finally:
        held.close()
    assert history.get_entries() == ["something earlier"]


def test_a_refused_phrase_typed_at_a_pause_gives_back_the_entry_before_it():
    history.add_entry("Meet at")
    history.replace_entry("Meet at", "Meet at noon")
    history.forget("Meet at noon", put_back="Meet at")
    assert history.get_entries() == ["Meet at"]


def test_a_phrase_typed_at_a_pause_after_clear_history_leaves_the_cleared_ones_out():
    """Recent Dictations cleared mid-recording: its next phrase starts an
    entry of its own, and refused (a password field), it leaves none."""
    message = rs.Message()
    last_dictation.remember_said("Meet at noon. ", True, message)
    history.clear()
    before = last_dictation.remember_said("Bring the plans.", True, message)
    assert history.get_entries() == ["Bring the plans."]
    last_dictation.unsay(message, before)
    assert history.get_entries() == []


def test_a_phrase_typed_at_a_pause_after_a_failed_save_keeps_the_whole_recording(
        monkeypatch):
    message, save = rs.Message(), history._save
    monkeypatch.setattr(history, "_save", lambda entries: False)
    last_dictation.remember_said("Meet at noon. ", True, message)
    monkeypatch.setattr(history, "_save", save)
    last_dictation.remember_said("Bring the plans.", True, message)
    assert history.get_entries() == ["Meet at noon. Bring the plans."]


def test_a_phrase_typed_at_a_pause_after_a_failed_save_and_a_clear_starts_afresh(
        monkeypatch):
    """The first phrase couldn't be saved, then the tray cleared Recent
    Dictations: the next phrase starts an entry of its own, and the words
    from before the clear stay out."""
    message, save = rs.Message(), history._save
    monkeypatch.setattr(history, "_save", lambda entries: False)
    last_dictation.remember_said("Meet at noon. ", True, message)
    monkeypatch.setattr(history, "_save", save)
    history.clear()
    last_dictation.remember_said("Bring the plans.", True, message)
    assert history.get_entries() == ["Bring the plans."]


def test_a_phrase_that_couldnt_be_saved_mid_recording_goes_in_with_the_next(monkeypatch):
    message, save = rs.Message(), history._save
    last_dictation.remember_said("Meet at noon. ", True, message)
    monkeypatch.setattr(history, "_save", lambda entries: False)
    last_dictation.remember_said("Bring the plans. ", True, message)
    monkeypatch.setattr(history, "_save", save)
    last_dictation.remember_said("And the keys.", True, message)
    assert history.get_entries() == ["Meet at noon. Bring the plans. And the keys."]


def test_a_refused_password_that_cant_be_taken_out_alone_takes_the_list_with_it(
        runtime_dir, monkeypatch):
    """The list couldn't be written without it (a full disk): the password
    stayed the newest entry."""
    history.add_entry("Older one")
    history.add_entry("swordfish")
    monkeypatch.setattr(history, "_save", lambda entries: False)
    history.forget("swordfish")
    assert history.get_entries() == []


def test_clear_history_clears_though_the_list_stays_held(monkeypatch):
    """Clear History returned as if done, with the private entries still
    there."""
    from tuxtalk import single_instance
    _list_with("something private")
    held = single_instance.open_lock("history.lock")
    assert single_instance.claim(held)
    monkeypatch.setattr(history, "REMOVAL_WAIT_S", 0.2)
    try:
        assert history.clear() is True
    finally:
        held.close()
    assert history.get_entries() == []


def test_a_clear_from_the_menu_that_fails_says_so(monkeypatch):
    said, done = [], threading.Event()
    monkeypatch.setattr(history, "clear", lambda: False)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, body: said.append(title))
    history.clear_in_background(then=done.set)
    assert done.wait(5)
    assert said == ["Recent Dictations not cleared"]


def test_clear_history_from_the_tray_waits_off_gtks_thread(monkeypatch):
    """Clearing may wait seconds for the list: on GTK's thread the tray's
    menu froze meanwhile."""
    from types import SimpleNamespace
    from tuxtalk.tray.menu import TrayMenu
    ran_on = []
    monkeypatch.setattr(history, "clear",
                        lambda: ran_on.append(threading.current_thread()) or True)
    TrayMenu._clear_history(SimpleNamespace(refresh_history_soon=lambda: None))
    assert _until(lambda: ran_on) and ran_on[0] is not threading.main_thread()


def _until(check, timeout=5):
    deadline = time.monotonic() + timeout
    while not check() and time.monotonic() < deadline:
        time.sleep(0.02)
    return check()


def test_a_lone_surrogate_in_the_file_doesnt_stop_dictation(monkeypatch):
    """JSON reads "\\ud800" as a string Python can't encode: adding the next
    dictation raised, before it was typed, and the menu and D-Bus can't
    carry it either."""
    monkeypatch.setattr(history, "_came_back", {})
    with open(history.history_path(), "w") as f:
        f.write('["\\ud800", "a\\u0000b", "kept"]')
    history.add_entry("hello there")
    assert history.get_entries() == ["hello there", "kept"]


def test_text_the_list_cant_carry_is_left_out_of_a_new_entry(monkeypatch):
    """An AI's JSON answer can hold "\\ud800": saved, its digest then raised."""
    monkeypatch.setattr(history, "_came_back", {})
    history.add_entry("hello\ud800 there\0")
    history.add_older("older\ud800 one", lambda: True, 0)
    assert history.get_entries() == ["hello there", "older one"]


def test_a_list_nested_too_deep_to_read_is_started_afresh():
    with open(history.history_path(), "w") as f:
        f.write("[" * 100000 + "]" * 100000)
    history.add_entry("hello there")
    assert history.get_entries() == ["hello there"]


def _unreadable(monkeypatch):
    """Reading the list fails as a disk error would; writing still works."""
    real_open = open

    def opened(path, *a, **k):
        if str(path) == history.history_path() and not a:
            raise PermissionError(13, "Permission denied")
        return real_open(path, *a, **k)
    monkeypatch.setattr("builtins.open", opened)


def test_a_list_that_cant_be_read_isnt_written_over(monkeypatch):
    """A read that failed (not a missing file) looked like an empty list,
    and the next dictation saved over all the others."""
    history.add_entry("first")
    with monkeypatch.context() as m:
        _unreadable(m)
        history.add_entry("second")
    assert history.get_entries() == ["first"]


def test_a_refused_dictation_in_a_list_that_cant_be_read_takes_it_all(monkeypatch):
    """forget() read it as empty, so the password said there was 'not in it'."""
    history.add_entry("swordfish")
    with monkeypatch.context() as m:
        _unreadable(m)
        history.forget("swordfish")
    assert history.get_entries() == []


# --- when Recent Dictations was cleared (history.cleared_at) ------------------------------

def test_words_kept_before_the_clear_time_became_unreadable_stay_out():
    """The time of the last clear can't be read now: a Clear History may
    have come since the words were kept, so they don't go in."""
    since = history.cleared_at()
    with open(history._cleared_path(), "w", encoding="ascii") as f:
        f.write("damaged")
    assert history.add_entry("something private", since=since) is None
    assert history.get_entries() == []


def test_with_the_clear_time_unreadable_all_along_dictations_are_still_kept():
    with open(history._cleared_path(), "w", encoding="ascii") as f:
        f.write("damaged")
    since = history.cleared_at()
    assert history.add_entry("Meet at noon.", since=since) is True


def test_a_clear_whose_time_cant_be_written_says_it_failed():
    """Without its time, words a recording kept from before it could still
    go in: the menu says to try again."""
    os.mkdir(history._cleared_path())
    history.add_entry("something private")
    assert history.clear() is False
    assert history.get_entries() == []


def test_a_clear_as_a_recordings_entry_begins_keeps_its_first_phrase_out(monkeypatch):
    """Clear History came between the recording's first look at the list and
    its first phrase going in: that phrase, said before the clear, stays out,
    and the next one starts the entry."""
    begin, cleared = last_dictation._begin_entry, []

    def begin_then_clear(message, seen):
        begin(message, seen)
        if not cleared:
            cleared.append(history.clear())
    monkeypatch.setattr(last_dictation, "_begin_entry", begin_then_clear)
    message = rs.Message()
    last_dictation.remember_said("Something private. ", True, message)
    assert history.get_entries() == []
    last_dictation.remember_said("Bring the plans.", True, message)
    assert history.get_entries() == ["Bring the plans."]


def test_a_phrase_after_a_clear_doesnt_join_the_same_words_said_again_since():
    """Cleared mid-recording, then another dictation said what its entry
    held: the recording's next phrase starts an entry of its own and leaves
    that one as said, not joined to the words from before the clear."""
    message = rs.Message()
    last_dictation.remember_said("Meet at noon. ", True, message)
    history.clear()
    history.add_entry("Meet at noon.")
    last_dictation.remember_said("Bring the plans.", True, message)
    assert history.get_entries() == ["Bring the plans.", "Meet at noon."]


def test_a_clear_as_a_later_phrase_is_saved_keeps_that_phrase_out(monkeypatch):
    """Clear History came as a recording's second phrase was being saved:
    said before the clear, the phrase stays out with the first, not saved
    as an entry of its own."""
    message = rs.Message()
    last_dictation.remember_said("Meet at three. ", True, message)
    replace = history.replace_entry

    def clear_then_replace(*args, **kwargs):
        history.clear()
        return replace(*args, **kwargs)
    monkeypatch.setattr(history, "replace_entry", clear_then_replace)
    last_dictation.remember_said("Private.", True, message)
    assert history.get_entries() == []


def test_words_never_saved_while_the_clear_time_was_unreadable_stay_out(monkeypatch):
    """The time of the last clear can't be read, a phrase's save failed,
    then came a Clear History: whether that phrase was said before it
    can't be told, so the next phrase goes in alone."""
    real_open = open

    def opened(path, *args, **kwargs):
        if str(path) == history._cleared_path() and not args and "mode" not in kwargs:
            raise PermissionError(13, "Permission denied")
        return real_open(path, *args, **kwargs)
    monkeypatch.setattr("builtins.open", opened)
    message = rs.Message()
    with monkeypatch.context() as m:
        m.setattr(history, "_save", lambda entries: False)
        last_dictation.remember_said("Private. ", True, message)
    assert history.clear() is True
    last_dictation.remember_said("Bring the plans.", True, message)
    assert history.get_entries() == ["Bring the plans."]


def test_words_typed_as_said_after_all_dont_bring_back_a_failed_save_cleared_since(
        monkeypatch):
    """A layout's words went in as said after its save failed with the
    clear time unreadable and a Clear History meanwhile: they were saved
    then, back in the list just cleared."""
    monkeypatch.setattr(history, "cleared_at", lambda: history.UNKNOWN)
    message = rs.Message()
    with monkeypatch.context() as m:
        m.setattr(history, "_save", lambda entries: False)
        last_dictation.remember_said("- Private.", False, message)
    assert history.clear() is True
    last_dictation.say_instead("Private.", "- Private.", message)
    assert history.get_entries() == []


def test_a_clear_as_a_later_phrase_is_saved_keeps_it_out_with_the_clear_time_unreadable(
        monkeypatch):
    """The time of the last clear couldn't be read, and Clear History came
    as the second phrase was saved: the entry it would have joined was
    gone, and it went in alone, though said before the clear."""
    message = rs.Message()
    last_dictation.remember_said("Meet at three. ", True, message)
    monkeypatch.setattr(history, "cleared_at", lambda: history.UNKNOWN)
    replace = history.replace_entry

    def clear_then_replace(*args, **kwargs):
        history.clear()
        return replace(*args, **kwargs)
    monkeypatch.setattr(history, "replace_entry", clear_then_replace)
    last_dictation.remember_said("Private.", True, message)
    assert history.get_entries() == []
