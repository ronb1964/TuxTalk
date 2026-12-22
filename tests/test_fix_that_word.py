""""fix that word" opens Fix a Word over the app, on the newest dictation:
learning from corrections, the way TuxTalk can, since it can't see a word
retyped by hand."""
import pathlib
import threading
import time

import pytest

from tuxtalk import explain
from tuxtalk.desktop import focused_window
from tuxtalk.commands import voice_commands
from tuxtalk.output import keyboard_output
from tuxtalk.output import backends as output_backends
from tuxtalk.service import recording_state as rs


class _OpenWindow:
    """Fix a Word's process, open until the test ends (the opened fixture
    closes it, so no thread waits on it for the rest of the run)."""
    closed = threading.Event()

    def wait(self):
        self.closed.wait(30)


@pytest.fixture
def opened(monkeypatch):
    started = []
    monkeypatch.setattr(explain, "start_helper_window",
                        lambda module, *a: started.append(module) or _OpenWindow())
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a: None)
    _OpenWindow.closed.clear()
    yield started
    _OpenWindow.closed.set()


@pytest.mark.parametrize("said", ["Fix that word.", "fix that", "Fix a word!", "fix the last word",
                                  "fix this word", "Fix that, please."])
def test_the_phrases_open_fix_a_word(opened, said):
    assert voice_commands.handle_fix_word(said, False) is True
    assert opened == ["tuxtalk.fix_word_dialog"]


@pytest.mark.parametrize("said", ["we need to fix that word in the report", "fix the sink",
                                  "fix", "that word"])
def test_inside_a_sentence_it_is_typed(opened, said):
    assert voice_commands.handle_fix_word(said, False) is False
    assert opened == []


@pytest.mark.parametrize("said", ["Wort korrigieren.", "Korrigiere das Wort", "das letzte Wort korrigieren"])
def test_the_german_phrases_open_fix_a_word_with_german_commands_on(opened, monkeypatch, said):
    from tuxtalk.service import live_settings
    monkeypatch.setattr(live_settings, "command_language", "de")
    assert voice_commands.handle_fix_word(said, False) is True
    assert opened == ["tuxtalk.fix_word_dialog"]


def test_the_german_phrase_is_typed_with_english_commands(opened):
    assert voice_commands.handle_fix_word("Wort korrigieren", False) is False


def test_a_window_that_cannot_start_says_so(monkeypatch):
    notices = []
    monkeypatch.setattr(explain, "start_helper_window",
                        lambda *a: (_ for _ in ()).throw(OSError("no python")))
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a: None)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, msg: notices.append(msg))
    assert voice_commands.handle_fix_word("fix that word", False) is True
    assert notices and "TuxTalk menu" in notices[0]


def test_the_voice_window_shows_only_the_newest_dictation(monkeypatch):
    """No dropdown: it would break on XWayland, where the window is placed."""
    from tuxtalk import fix_word_dialog as fw
    built = {}

    class Dialog:
        def __init__(self, entries, index, copy_text, before_show=None, in_place=False):
            built.update(entries=entries, before_show=before_show, in_place=in_place)
            self.fixed_for_text = None
            self.window = type("W", (), {"connect": lambda *a: None, "present": lambda *a: None})()
    monkeypatch.setattr(fw, "_FixWordDialog", Dialog)
    monkeypatch.setattr(fw, "get_entries", lambda: ["newest one", "older", "oldest"])
    monkeypatch.setattr(fw.Gtk, "main", lambda: None)
    assert fw.main([]) == 0
    assert built["entries"] == ["newest one"] and built["in_place"] is False
    assert built["before_show"] is explain.place_over_active_window


# --- fixing it in the text -------------------------------------------------------------

@pytest.fixture
def typed(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(rs.state, "last_inserted_text", " Mary had a lamb whose fleece was white. ")
    monkeypatch.setattr(rs.state, "last_inserted_window", "org.kde.kwrite")
    return tmp_path


def test_right_after_a_dictation_it_can_fix_the_text(opened, typed, monkeypatch):
    calls = []
    monkeypatch.setattr(explain, "start_helper_window",
                        lambda module, *a: calls.append(a) or _OpenWindow())
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: "org.kde.kwrite")
    voice_commands.handle_fix_word("fix that word", False)
    flag, path = calls[0]
    import json, os, stat
    assert flag == "--in-place"
    assert json.loads(pathlib.Path(path).read_text()) == {
        "text": " Mary had a lamb whose fleece was white. ",
        "window": "org.kde.kwrite", "where": None}
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600          # only this user
    assert rs.state.last_inserted_text == ""                     # undo can't trust it now


def test_without_a_private_runtime_folder_the_dictation_is_never_written(typed, monkeypatch):
    """The locks' /tmp fallback may be on disk: the dictation isn't handed
    over through it, and Fix a Word just doesn't fix it in the text."""
    from tuxtalk import single_instance
    shared = typed / "shared"
    shared.mkdir()
    shared.chmod(0o777)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(shared))
    monkeypatch.setattr(single_instance, "FALLBACK_ROOT", str(typed))
    assert voice_commands._hand_over(" Mary had a lamb. ", ("org.kde.kwrite", None)) is None
    assert [p for p in typed.rglob("*") if p.is_file()] == []


def test_a_window_that_cannot_start_leaves_no_copy_of_the_dictation(typed, monkeypatch):
    """The dictation was written for the window to read and delete; with no
    window, it would sit in the runtime folder until logout."""
    monkeypatch.setattr(explain, "start_helper_window",
                        lambda *a: (_ for _ in ()).throw(OSError("no python")))
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a: None)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, msg: None)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: "org.kde.kwrite")
    assert voice_commands.handle_fix_word("fix that word", False) is True
    assert list(typed.glob("tuxtalk-fix-word*")) == []


def test_a_window_that_dies_before_reading_leaves_no_copy(typed, monkeypatch):
    """Started, but gone before it read the file (GTK failing to load)."""
    class Gone:
        def wait(self):
            return 1
    monkeypatch.setattr(explain, "start_helper_window", lambda module, *a: Gone())
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a: None)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: "org.kde.kwrite")
    voice_commands.handle_fix_word("fix that word", False)
    for _ in range(100):
        if not list(typed.glob("tuxtalk-fix-word*")):
            break
        time.sleep(0.01)
    assert list(typed.glob("tuxtalk-fix-word*")) == []


def test_fix_a_word_gets_the_window_the_dictation_went_to(opened, typed, monkeypatch):
    import json
    from tuxtalk import fix_word_dialog as fw
    calls, fixed = [], []
    monkeypatch.setattr(rs.state, "last_inserted_where", ("org.kde.kwrite", ("tray", "{first}")))
    monkeypatch.setattr(explain, "start_helper_window",
                        lambda module, *a: calls.append(a) or _OpenWindow())
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: "org.kde.kwrite")
    voice_commands.handle_fix_word("fix that word", False)
    assert json.loads(pathlib.Path(calls[0][1]).read_text())["where"] == ["tray", "{first}"]

    class Dialog:
        def __init__(self, *a, **k):
            self.fixed_for_text = (0, 4, "Marie")
            self.window = type("W", (), {"connect": lambda *a: None, "present": lambda *a: None})()
    monkeypatch.setattr(fw, "_FixWordDialog", Dialog)
    monkeypatch.setattr(fw.Gtk, "main", lambda: None)
    monkeypatch.setattr(fw, "fix_in_text", lambda *a: fixed.append(a) or False)
    fw.main(list(calls[0]))
    assert fixed[0][2:] == ("org.kde.kwrite", ("tray", "{first}"))     # tuples, as looked


def test_in_another_window_it_only_saves_the_fix(opened, typed, monkeypatch):
    calls = []
    monkeypatch.setattr(explain, "start_helper_window",
                        lambda module, *a: calls.append(a) or _OpenWindow())
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: "libreoffice-writer")
    voice_commands.handle_fix_word("fix that word", False)
    assert calls == [()]


def test_fix_in_text_swaps_only_the_word(monkeypatch):
    """It retyped the whole dictation; only the word should change."""
    from tuxtalk import fix_word_dialog as fw
    pressed, typed_text = [], []

    class Backend:
        def press_keys(self, chords):
            pressed.append(chords)
            return True

        def type_text(self, text):
            typed_text.append(text)
            # Over a selection: a paste of it leaves the primary selection alone.
            assert keyboard_output.this_thread.over_selection
            return True
    monkeypatch.setattr(fw, "_REFOCUS_S", 0)
    monkeypatch.setattr(output_backends, "output_backend", lambda: Backend())
    monkeypatch.setattr(focused_window, "look", lambda: ("org.kde.kwrite", None))
    monkeypatch.setattr(focused_window, "is_password", lambda **k: False)
    monkeypatch.setattr(fw, "_read_primary_selection", lambda: "fleas")
    old = " Whose fleas was white. "                  # as typed, outer spaces and all
    core = old.strip()
    start = core.index("fleas")
    assert fw.fix_in_text(old, (start, start + 5, "fleece"), "org.kde.kwrite") is True
    after = len(" was white.") + 1                     # the rest, plus the trailing space
    S = ("SHIFT",)
    assert pressed[0] == [((), "LEFT")] * after + [(S, "LEFT")] * 5
    assert typed_text == ["fleece"]                    # just the word
    assert pressed[1] == [((), "RIGHT")] * after       # back to the end


@pytest.fixture
def selection(monkeypatch):
    """fix_in_text's keys, and what the app's primary selection reads as."""
    from tuxtalk import fix_word_dialog as fw
    pressed, typed_text, reads = [], [], {"text": "fleas"}

    class Backend:
        def press_keys(self, chords):
            pressed.append(chords)
            return True

        def type_text(self, text):
            typed_text.append(text)
            return True
    monkeypatch.setattr(fw, "_REFOCUS_S", 0)
    monkeypatch.setattr(fw, "SELECTION_WAIT_S", 0)
    monkeypatch.setattr(output_backends, "output_backend", lambda: Backend())
    monkeypatch.setattr(focused_window, "look", lambda: ("org.kde.kwrite", None))
    monkeypatch.setattr(focused_window, "is_password", lambda **k: False)
    monkeypatch.setattr(fw, "_read_primary_selection", lambda: reads["text"])
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda t, m: reads.setdefault("notice", m))
    return pressed, typed_text, reads


OLD = " Whose fleas was white. "
START = OLD.strip().index("fleas")
AFTER = len(" was white.") + 1


def test_a_cursor_moved_since_the_dictation_changes_nothing(selection):
    """A click or the arrow keys after dictating: counting back from where
    the dictation ended selected other words, and the fix replaced them."""
    from tuxtalk import fix_word_dialog as fw
    pressed, typed_text, reads = selection
    reads["text"] = "was w"                            # what those keys selected now
    assert fw.fix_in_text(OLD, (START, START + 5, "fleece"), "org.kde.kwrite") is False
    assert typed_text == [] and pressed[1] == [((), "RIGHT")] * (AFTER + 1)   # put back
    assert "wasn't where the dictation ended" in reads["notice"]


def test_a_selection_that_cant_be_read_changes_nothing(selection):
    """On X11, or without wl-paste, it went ahead unchecked."""
    from tuxtalk import fix_word_dialog as fw
    pressed, typed_text, reads = selection
    reads["text"] = None
    assert fw.fix_in_text(OLD, (START, START + 5, "fleece"), "org.kde.kwrite") is False
    assert typed_text == [] and "couldn't check" in reads["notice"]


def test_the_focus_moving_while_the_selection_is_read_changes_nothing(selection, monkeypatch):
    """Checked once before the keys, the replacement went into whatever had
    the focus by the time it was typed: another window, a password field."""
    from tuxtalk import fix_word_dialog as fw
    pressed, typed_text, reads = selection
    looks = iter([("org.kde.kwrite", None)])
    monkeypatch.setattr(focused_window, "look", lambda: next(looks, ("firefox", None)))
    assert fw.fix_in_text(OLD, (START, START + 5, "fleece"), "org.kde.kwrite") is False
    assert typed_text == [] and "another window" in reads["notice"]


def test_the_picked_words_still_selected_are_fixed(selection):
    from tuxtalk import fix_word_dialog as fw
    pressed, typed_text, reads = selection
    assert fw.fix_in_text(OLD, (START, START + 5, "fleece"), "org.kde.kwrite") is True
    assert typed_text == ["fleece"]
    assert keyboard_output.this_thread.into is None        # the window lock let go


@pytest.mark.parametrize("keys", ["the way to the word", "the replacement"])
def test_the_focus_moving_before_the_flatpaks_keys_says_why(selection, monkeypatch, keys):
    """The Flatpak's portal holds the keys to the window right before they
    go and gives up when another has the focus: the fix stopped with nothing
    said, the text unchanged."""
    from tuxtalk import fix_word_dialog as fw
    from tuxtalk.output import virtual_keyboard
    pressed, typed_text, reads = selection
    backend = output_backends.output_backend()

    def moved(*a):
        raise virtual_keyboard.GaveUp("moved")
    monkeypatch.setattr(backend, "press_keys" if keys.startswith("the way") else "type_text",
                        moved)
    monkeypatch.setattr(output_backends, "output_backend", lambda: backend)
    assert fw.fix_in_text(OLD, (START, START + 5, "fleece"), "org.kde.kwrite") is False
    assert typed_text == [] and "another window" in reads["notice"]


def test_a_terminal_isnt_changed(selection, monkeypatch):
    """Shift+Left selects nothing there: the replacement went in mid-line."""
    from tuxtalk import fix_word_dialog as fw
    pressed, typed_text, reads = selection
    monkeypatch.setattr(focused_window, "look", lambda: ("org.kde.konsole", None))
    assert fw.fix_in_text(" git stats ", (4, 9, "status"), "org.kde.konsole") is False
    assert pressed == [] and "terminal" in reads["notice"]


def test_the_word_span_leaves_its_punctuation_out():
    from tuxtalk import vocabulary
    text = "I use Bamboo Studio, daily."
    start, end = vocabulary.core_span(text, 2, 3)
    assert text[start:end] == "Bamboo Studio"


def test_fix_in_text_leaves_another_window_alone(monkeypatch):
    from tuxtalk import fix_word_dialog as fw
    notices = []
    monkeypatch.setattr(fw, "_REFOCUS_S", 0)
    monkeypatch.setattr(focused_window, "look", lambda: ("firefox", None))
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda t, m: notices.append(f"{t}\n{m}"))
    monkeypatch.setattr(output_backends, "output_backend",
                        lambda: pytest.fail("typed into the wrong window"))
    assert fw.fix_in_text(" Hello. ", (0, 5, "Hi"), "org.kde.kwrite") is False
    assert notices and "wasn't changed" in notices[0]


def test_fix_in_text_leaves_another_window_of_the_same_app_alone(monkeypatch):
    """Two KWrite documents: "fix that word" after dictating into one, then
    a click into the other while Fix a Word was open, replaced its words."""
    from tuxtalk import fix_word_dialog as fw
    monkeypatch.setattr(fw, "_REFOCUS_S", 0)
    monkeypatch.setattr(focused_window, "window_class", lambda: "org.kde.kwrite")
    monkeypatch.setattr(focused_window, "look", lambda: ("org.kde.kwrite", ("tray", "{second}")))
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda t, m: None)
    monkeypatch.setattr(output_backends, "output_backend",
                        lambda: pytest.fail("typed into the other document"))
    assert fw.fix_in_text(" Hello. ", (0, 5, "Hi"), "org.kde.kwrite", ("tray", "{first}")) is False


def test_the_checkbox_says_what_it_does(monkeypatch):
    from gtk_text import widgets
    from tuxtalk import fix_word_dialog as fw
    # Built, never shown: a test must not flash windows on the user's screen.
    monkeypatch.setattr(fw.Gtk.Window, "show_all", lambda self: None)
    voice = fw._FixWordDialog(["whose fleece"], 0, lambda t: None, in_place=True)
    tray = fw._FixWordDialog(["whose fleece"], 0, lambda t: None)
    try:
        assert voice.copy_check.get_label() == "Also fix it in my text"
        assert "whole corrected dictation" in tray.copy_check.get_label()

        def labels(dialog):
            return " ".join(w.get_text() for w in widgets(dialog.window)
                            if isinstance(w, fw.Gtk.Label))
        assert "fix that word" in labels(tray)          # the tray points to the voice command
        assert "fix that word" not in labels(voice)
    finally:
        voice.window.destroy()
        tray.window.destroy()


def test_fixing_in_the_text_uses_the_users_speed_and_waits_for_the_last_keys(monkeypatch, tmp_path):
    """This window types from its own process: the service's speed setting
    isn't there unless it reads it, and its keyboard goes when it ends."""
    import json
    from tuxtalk import config, fix_word_dialog as fw
    path = tmp_path / "fix.json"
    path.write_text(json.dumps({"text": " Mary had a lamb. ", "window": "org.kde.kwrite"}))

    class Dialog:
        def __init__(self, entries, index, copy_text, before_show=None, in_place=False):
            self.fixed_for_text = (5, 8, "Marie")
            self.window = type("W", (), {"connect": lambda *a: None, "present": lambda *a: None})()
    monkeypatch.setattr(fw, "_FixWordDialog", Dialog)
    monkeypatch.setattr(fw.Gtk, "main", lambda: None)
    monkeypatch.setattr(config, "load_config", lambda: config.Settings(key_delay=20))
    monkeypatch.setattr(fw, "fix_in_text", lambda *a: True)
    waits = []
    monkeypatch.setattr(fw.time, "sleep", waits.append)
    assert fw.main(["--in-place", str(path)]) == 0
    assert keyboard_output.key_delay_ms == 20
    assert waits == [fw.LAST_KEYS_S]


def test_the_flatpak_doesnt_offer_to_fix_it_in_the_text(monkeypatch, tmp_path):
    """There the app's selection can't be read back, so a fix in place
    selected words, gave up and said the text wasn't changed: the window
    copies the corrected dictation instead."""
    import json
    from tuxtalk import fix_word_dialog as fw
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")
    path = tmp_path / "fix.json"
    path.write_text(json.dumps({"text": " Mary had a lamb. ", "window": "org.kde.kwrite"}))
    made, typed = [], []

    class Dialog:
        def __init__(self, entries, index, copy_text, before_show=None, in_place=False):
            made.append((entries, in_place))
            self.fixed_for_text = None
            self.window = type("W", (), {"connect": lambda *a: None, "present": lambda *a: None})()
    monkeypatch.setattr(fw, "_FixWordDialog", Dialog)
    monkeypatch.setattr(fw.Gtk, "main", lambda: None)
    monkeypatch.setattr(fw, "fix_in_text", lambda *a: typed.append(a))
    assert fw.main(["--in-place", str(path)]) == 0
    assert made == [(["Mary had a lamb."], False)] and typed == []

def test_a_fix_the_keyboard_dropped_partway_is_not_done(monkeypatch, keyboard):
    from tuxtalk import fix_word_dialog as fw
    monkeypatch.setattr(fw.time, "sleep", lambda s: None)
    monkeypatch.setattr(focused_window, "window_class", lambda: "org.kde.kwrite")
    keyboard.fail_after = 3
    assert fw.fix_in_text(" Hello there. ", (0, 5, "Hi"), "org.kde.kwrite") is False
