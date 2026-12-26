"""A line break has to be delivered differently in a terminal than in a chat app.

"new line" becomes a marker that paste mode delivers by splitting the text and
sending Shift+Enter between the chunks. That is exactly right for Claude Desktop
and other chat inputs, where a literal newline would SUBMIT the message rather
than break the line.

It is inert in a terminal. Terminals bind no soft-newline key — Enter means "run
this" — so Konsole simply ignores the keystroke and everything lands on one
line, even though "Sending Shift+Enter after part 1" is logged.

A newline inside pasted text is held as text only by programs that ask for
bracketed paste (modern bash and zsh); dash, an older shell over ssh or Python's
prompt runs the half-dictated command at it. So in a terminal every line break
becomes a space, pasted or typed. KDE's editors, where Shift+Enter is Insert
Smart Newline, get one paste with real newlines. Everywhere else the
chunk-and-keystroke path is untouched.

This relies on knowing the focused window (on KDE the KWin script reports it);
without that a terminal is indistinguishable from anything else.
"""

import pytest

from tuxtalk.desktop import focused_window
from tuxtalk.service import delivery
from tuxtalk.output import keyboard_output


class TestDeliveryPlan:
    """The decision, isolated from the injection machinery."""

    def test_a_kde_editor_gets_one_paste_with_a_real_newline(self):
        plan = delivery.plan_line_breaks("first\xa7SHIFT_ENTER\xa7second", one_paste=True)
        assert plan == ["first\nsecond"]

    def test_a_chat_app_gets_chunks_split_for_keystrokes(self):
        plan = delivery.plan_line_breaks("first\xa7SHIFT_ENTER\xa7second", one_paste=False)
        assert plan == ["first", "second"]

    def test_a_blank_line_survives_in_one_paste(self):
        """"new paragraph" is two markers in a row."""
        text = "a\xa7SHIFT_ENTER\xa7\xa7SHIFT_ENTER\xa7b"
        assert delivery.plan_line_breaks(text, one_paste=True) == ["a\n\nb"]

    def test_a_blank_line_still_becomes_two_keystrokes_elsewhere(self):
        text = "a\xa7SHIFT_ENTER\xa7\xa7SHIFT_ENTER\xa7b"
        assert delivery.plan_line_breaks(text, one_paste=False) == ["a", "", "b"]

    def test_plain_text_is_one_paste_either_way(self):
        assert delivery.plan_line_breaks("hello", one_paste=True) == ["hello"]
        assert delivery.plan_line_breaks("hello", one_paste=False) == ["hello"]

    def test_an_existing_newline_is_kept_in_one_paste(self):
        assert delivery.plan_line_breaks("a\nb", one_paste=True) == ["a\nb"]

    def test_an_existing_newline_still_splits_for_a_chat_app(self):
        assert delivery.plan_line_breaks("a\nb", one_paste=False) == ["a", "b"]


@pytest.mark.parametrize("window, pasted_as", [
    ("org.kde.kwrite", "$45.\n$25. "), ("org.kde.kate", "$45.\n$25. "),
    ("kdevelop", "$45.\n$25. "),                # KDevelop on X11
    ("org.kde.konsole", "$45. $25. "), ("kitty", "$45. $25. "),
    # KDE's desktop: the keys land in the last real window, maybe a terminal.
    ("org.kde.plasmashell", "$45. $25. ")])
def test_new_line_in_kwrite_is_pasted_and_in_a_terminal_is_a_space(window, pasted_as,
                                                                    monkeypatch):
    """KWrite and Kate take Shift+Enter as Insert Smart Newline, which copies
    the symbols the line above starts with: "$45", new line, "$25" came out
    as "$$25"; a newline inside the paste is a plain one. In a terminal a
    pasted newline runs the line where the program there doesn't ask for
    bracketed paste, so it's a space."""
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: ("paste", "test"))
    monkeypatch.setattr(focused_window, "look", lambda *_timeout: (window, None))
    pasted, keys = [], []
    monkeypatch.setattr(keyboard_output, "paste_text", lambda t: pasted.append(t) or True)
    monkeypatch.setattr(keyboard_output, "send_shift_enter", lambda: keys.append("shift+enter") or True)

    assert delivery.inject_text("$45.\xa7SHIFT_ENTER\xa7$25. ", "auto") == "ok"
    assert pasted == [pasted_as]
    assert keys == []


def test_new_line_typed_into_kwrite_is_a_pasted_newline_too(monkeypatch):
    """Keystroke Typing (or what's typed after a failed paste) still sent
    Shift+Enter there, so "$45", new line, "$25" came out as "$$25"."""
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(focused_window, "look", lambda *_timeout: ("org.kde.kwrite", None))
    monkeypatch.setattr(keyboard_output, "is_wayland_session", lambda: True)
    sent = []
    monkeypatch.setattr(keyboard_output, "type_text_raw", lambda t: sent.append(t) or True)
    monkeypatch.setattr(keyboard_output, "paste_text", lambda t: sent.append(("paste", t)) or True)
    monkeypatch.setattr(keyboard_output, "send_shift_enter", lambda: sent.append("shift+enter") or True)

    assert delivery.inject_text("$45.\xa7SHIFT_ENTER\xa7$25. ", "type") == "ok"
    assert sent == ["$45.", ("paste", "\n"), "$25. "]


def test_new_line_in_a_chat_app_is_still_shift_enter(monkeypatch):
    """A newline pasted into a chat box like Claude Desktop sends the message."""
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: ("paste", "test"))
    monkeypatch.setattr(focused_window, "look", lambda *_timeout: ("discord", None))
    pasted, keys = [], []
    monkeypatch.setattr(keyboard_output, "paste_text", lambda t: pasted.append(t) or True)
    monkeypatch.setattr(keyboard_output, "send_shift_enter", lambda: keys.append("shift+enter") or True)

    assert delivery.inject_text("one\xa7SHIFT_ENTER\xa7two", "auto") == "ok"
    assert pasted == ["one", "two"]
    assert keys == ["shift+enter"]


def test_a_paste_with_line_breaks_asks_which_window_only_before_and_after(monkeypatch):
    """Each question is a D-Bus call to the tray from the thread that types;
    the one made right before the paste already said it's KWrite."""
    looks = []
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: ("paste", "test"))
    monkeypatch.setattr(focused_window, "look",
                        lambda: looks.append(1) or ("org.kde.kwrite", None))
    monkeypatch.setattr(keyboard_output, "paste_text", lambda t: True)
    assert delivery.inject_text("$45.\xa7SHIFT_ENTER\xa7$25. ", "auto") == "ok"
    assert len(looks) == 2


@pytest.mark.parametrize("text", ["echo first\r\necho second", "echo first\recho second",
                                  "echo first\necho second",
                                  "echo first\xa7SHIFT_ENTER\xa7echo second"])
def test_no_kind_of_line_break_reaches_a_terminal(text, monkeypatch):
    """A snippet saved with Windows line endings kept its carriage return,
    which a terminal without bracketed paste takes as Enter."""
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: ("paste", "test"))
    monkeypatch.setattr(focused_window, "look", lambda *_timeout: ("org.kde.konsole", None))
    pasted = []
    monkeypatch.setattr(keyboard_output, "paste_text", lambda t: pasted.append(t) or True)
    assert delivery.inject_text(text, "auto") == "ok"
    assert pasted == ["echo first echo second"]


def test_kates_terminal_panel_gets_a_space_too(monkeypatch):
    """Kate's terminal panel is Kate's window, told apart only by what has
    the focus inside it (focused_window.acts_as): pasted there, a line break
    runs the line like in any terminal."""
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: ("paste", "test"))
    monkeypatch.setattr(focused_window, "look", lambda *_timeout: ("org.kde.kate", None))
    monkeypatch.setattr(focused_window, "acts_as", lambda window: "org.kde.konsole")
    pasted = []
    monkeypatch.setattr(keyboard_output, "paste_text", lambda t: pasted.append(t) or True)
    assert delivery.inject_text("ls\xa7SHIFT_ENTER\xa7pwd", "auto") == "ok"
    assert pasted == ["ls pwd"]


@pytest.mark.parametrize("terminal, pasted", [(True, ["ls pwd"]), (None, ["ls", "pwd"]),
                                              (False, ["ls", "pwd"])])
def test_a_window_the_desktop_cant_name_is_asked_of_the_accessibility_bus(
        monkeypatch, terminal, pasted):
    """GNOME without TuxTalk's extension can't say which window has the
    focus: a line break there went into a terminal as Enter and ran the
    first half. The accessibility bus knowing it for a terminal is enough;
    not knowing keeps the line break for any other app."""
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda m: ("paste", "test"))
    monkeypatch.setattr(focused_window, "look", lambda *_timeout: (None, None))
    monkeypatch.setattr(focused_window, "window_class", lambda: None)
    monkeypatch.setattr(focused_window, "unknown_is_terminal", lambda: terminal)
    got = []
    monkeypatch.setattr(keyboard_output, "paste_text", lambda t: got.append(t) or True)
    delivery.inject_text("ls\xa7SHIFT_ENTER\xa7pwd", "auto")
    assert got == pasted
