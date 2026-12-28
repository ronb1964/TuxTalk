"""Rule-type problems ("select works right after you dictate") open a small
window explaining them, each time they come up, until the user ticks "Don't
explain this again"; then the short label alone. The label made little sense
on its own, and the notification was gone before it could be read."""
import pytest

from tuxtalk.commands import edit_notices
from tuxtalk import explain
from tuxtalk.service import notices

# The real open_window, before the suite's stand-in replaces it (conftest).
REAL_OPEN_WINDOW = explain.open_window


@pytest.fixture
def problems(monkeypatch):
    seen = {"windows": [], "labels": [], "notices": []}

    def open_window(kind):
        seen["windows"].append(kind)
        return True
    monkeypatch.setattr(explain, "open_window", open_window)
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a: None)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, msg: seen["notices"].append(msg))
    from tuxtalk.ui import screen_message
    monkeypatch.setattr(screen_message, "show_over_active_window", seen["labels"].append)
    return seen


def test_the_window_explains_every_time(problems):
    """Someone who makes the same mistake twice is told twice."""
    notices.edit_problem("nothing_said", False)
    notices.edit_problem("nothing_said", False)
    assert problems["windows"] == ["nothing_said", "nothing_said"]
    assert problems["labels"] == [] and problems["notices"] == []


def test_a_window_already_open_is_not_stacked_on(problems, monkeypatch):
    monkeypatch.setattr(explain, "window_open", lambda: True)
    notices.edit_problem("nothing_said", False)
    assert problems["windows"] == []
    assert problems["labels"] == ["Works only right after dictating"] and problems["notices"] == []


def test_dont_explain_again_is_kept(problems):
    explain.never_again("nav_terminal")
    assert not explain.should_explain("nav_terminal")
    notices.edit_problem("nav_terminal", False)
    assert problems["windows"] == [] and problems["labels"] and problems["notices"] == []


def test_a_tick_that_cant_be_saved_keeps_the_earlier_ones(problems, monkeypatch, caplog):
    """The file was emptied before it was written: a disk that failed
    part-way lost every "Don't explain this again" ticked before."""
    import os

    def no_sync(fd):
        raise OSError(28, "No space left on device")
    explain.never_again("nav_terminal")
    monkeypatch.setattr(os, "fsync", no_sync)
    explain.never_again("nothing_said")
    assert not explain.should_explain("nav_terminal") and explain.should_explain("nothing_said")
    assert "Could not save the explained kinds" in caplog.text


def test_a_real_error_keeps_the_notification(problems):
    notices.edit_problem("shortcut_failed", False)
    assert problems["windows"] == [] and problems["notices"]


def test_if_the_window_cannot_open_the_notification_still_says_it(problems, monkeypatch):
    monkeypatch.setattr(explain, "open_window", lambda kind: False)
    notices.edit_problem("terminal", False)
    assert problems["notices"]


def test_every_explanation_has_a_label_and_a_notice():
    for kind in explain.EXPLANATIONS:
        assert kind in edit_notices.NOTICES and kind in edit_notices.LABELS


def test_the_window_has_the_title_text_tickbox_and_got_it():
    dialog, check = explain.build_dialog("nothing_said")
    try:
        assert dialog.get_property("text") == "Select works right after you dictate"
        assert "right after you dictate" in dialog.get_property("secondary-text")
        assert check.get_label() == "Don't explain this again"
    finally:
        dialog.destroy()


def test_a_broken_file_means_explain_again_and_the_log_says_why(tmp_path, monkeypatch, caplog):
    """A tick that didn't stick was logged only below what the log keeps."""
    p = tmp_path / "explained.json"
    p.write_text("{not json")
    monkeypatch.setattr(explain, "_never_path", lambda: str(p))
    assert explain.should_explain("nothing_said")
    assert "Could not read the explained kinds" in caplog.text


@pytest.mark.parametrize("saved", ['{"never": [1]}', '{"never": "nav_terminal"}',
                                   '{"never": [["nav_terminal"]]}'])
def test_a_file_of_the_wrong_shape_is_ticked_again_not_emptied(tmp_path, monkeypatch, caplog,
                                                                 saved):
    """A number among the kinds made the next tick fail after the file was
    already emptied, without a word in the log."""
    p = tmp_path / "explained.json"
    p.write_text(saved)
    monkeypatch.setattr(explain, "_never_path", lambda: str(p))
    explain.never_again("terminal")
    assert "Could not read the explained kinds" in caplog.text
    assert not explain.should_explain("terminal")


def test_a_tick_that_cant_be_saved_is_logged(tmp_path, monkeypatch, caplog):
    locked = tmp_path / "read-only"
    locked.mkdir(mode=0o500)
    monkeypatch.setattr(explain, "_never_path", lambda: str(locked / "explained.json"))
    try:
        explain.never_again("terminal")
    finally:
        locked.chmod(0o700)
    assert "Could not save the explained kinds" in caplog.text
    assert "Could not read" not in caplog.text            # no file yet is no problem


def test_show_tips_again_brings_everything_back(problems):
    explain.never_again("cant_format")
    explain.never_again("terminal")
    assert not explain.should_explain("terminal")
    explain.reset()                            # Preferences' button
    assert explain.should_explain("terminal") and explain.should_explain("cant_format")


def test_the_window_is_centred_over_the_app_and_kept_on_its_monitor():
    from tuxtalk.desktop.window_geometry import Rect
    right_monitor = Rect(2560, 0, 2560, 1440)
    # A window over an app on the right-hand monitor.
    assert explain.position_over((500, 240), (3400, 700), right_monitor) == (3150, 580)
    # An app near the monitor's edge: the window stays on that monitor.
    assert explain.position_over((500, 240), (5100, 100), right_monitor) == (4620, 0)


def test_it_opens_on_xwayland_where_it_may_be_placed(monkeypatch):
    started = []
    monkeypatch.setattr(explain, "_window", None)     # put back after the test
    monkeypatch.setattr(explain.subprocess, "Popen",
                        lambda cmd, env, **k: started.append((cmd, env)) or object())
    monkeypatch.setattr(explain, "_window", None)
    assert REAL_OPEN_WINDOW("terminal") is True
    cmd, env = started[0]
    assert cmd[-2:] == ["tuxtalk.explain", "terminal"]
    assert env["GDK_BACKEND"] == "x11,wayland"
