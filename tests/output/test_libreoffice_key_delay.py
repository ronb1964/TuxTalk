"""LibreOffice reorders typed keys that arrive faster than it handles them
(issue #57, tdf#139807): "Text mit einem Libre-Office Dokument aus" came out
"Tein mxt einem LibOrefficeD-okumenta us" on a ThinkPad T440s at 2 ms a key.
Typing into it waits at least 6 ms a key; every other app keeps the setting."""
import pytest

from tuxtalk.desktop import focused_window
from tuxtalk.output import keyboard_layout, keyboard_output


@pytest.fixture
def typed_with(monkeypatch):
    """Type "hello" into an app of window class *wm_class*; returns the
    delay each key event got."""
    def run(wm_class, key_delay=2):
        delays = []
        monkeypatch.setattr(keyboard_output, "key_delay_ms", key_delay)
        monkeypatch.setattr(focused_window, "window_class", lambda: wm_class)
        monkeypatch.setattr(focused_window, "acts_as", lambda c: c)
        monkeypatch.setattr(keyboard_layout, "layout_key_events", lambda text: [("key", text)])
        monkeypatch.setattr(keyboard_output, "send_keys",
                            lambda events, what="", delay_ms=0, **k: delays.append(delay_ms)
                            or True)
        assert keyboard_output.type_text("hello") is True
        return delays
    return run


@pytest.mark.parametrize("wm_class", ["libreoffice-writer", "soffice",
                                      "org.libreoffice.LibreOffice"])
def test_libreoffice_gets_slower_keys(typed_with, wm_class):
    assert typed_with(wm_class) == [keyboard_output.LIBREOFFICE_KEY_DELAY_MS]


@pytest.mark.parametrize("wm_class", ["org.kde.kate", "firefox", None])
def test_every_other_app_keeps_the_setting(typed_with, wm_class):
    assert typed_with(wm_class) == [2]


def test_a_slower_setting_is_kept_in_libreoffice_too(typed_with):
    assert typed_with("libreoffice-writer", key_delay=10) == [10]
