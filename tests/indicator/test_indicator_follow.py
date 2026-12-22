"""The recording indicator follows the window you're dictating
into, centred near its bottom edge. Uses the same active-window position as
the floating messages (window_geometry).
"""
import types

import pytest

from tuxtalk import config
from tuxtalk.desktop import window_geometry as wg
from tuxtalk.indicator import recording_indicator as ri
from tuxtalk.desktop.window_geometry import Rect
from tuxtalk.service import tick as service_tick


# --- where the active window is, as a rectangle --------------------------------------

def test_the_rect_maps_like_the_point_on_a_scaled_screen():
    monitors = [("DP-1", Rect(0, 0, 3840, 2160))]
    assert wg.to_screen_rect(Rect(100, 100, 400, 200), "DP-1", Rect(0, 0, 1920, 1080), monitors) \
        == Rect(200, 200, 800, 400)


def test_the_rect_is_one_to_one_without_screen_sizes():
    assert wg.to_screen_rect(Rect(10, 20, 30, 40), "", None, []) == Rect(10, 20, 30, 40)


def test_the_active_window_rect_follows_the_same_sources(monkeypatch):
    monkeypatch.setattr(wg, "screen_monitors", lambda: [("DP-6", Rect(0, 0, 3440, 1440))])
    monkeypatch.setattr(wg, "_reported", lambda: ("100,200,800,600|DP-6|0,0,3440,1440", None))
    assert wg.active_window_rect() == Rect(100, 200, 800, 600)


def test_a_window_bigger_than_its_screen_counts_only_its_part_on_the_screen(monkeypatch):
    # Ubuntu's desktop icons layer keeps the screen's unscaled size at 150 %:
    # 1920x1200 on a 1280x800 logical screen, which GDK sees as 1920x1200.
    monkeypatch.setattr(wg, "screen_monitors", lambda: [("Virtual-1", Rect(0, 0, 1920, 1200))])
    monkeypatch.setattr(wg, "_reported", lambda: ("0,0,1920,1200|Virtual-1|0,0,1280,800", None))
    assert wg.active_window_rect() == Rect(0, 0, 1920, 1200)


def test_a_window_partly_off_the_screen_counts_only_the_part_shown(monkeypatch):
    monkeypatch.setattr(wg, "screen_monitors", lambda: [("DP-1", Rect(0, 0, 1920, 1080))])
    monkeypatch.setattr(wg, "_reported", lambda: ("-400,100,800,600|DP-1|0,0,1920,1080", None))
    assert wg.active_window_rect() == Rect(0, 100, 400, 600)


def test_a_window_mostly_off_the_screen_counts_only_the_part_shown(monkeypatch):
    monkeypatch.setattr(wg, "screen_monitors", lambda: [("DP-1", Rect(0, 0, 1920, 1080))])
    monkeypatch.setattr(wg, "_reported", lambda: ("-500,100,800,600|DP-1|0,0,1920,1080", None))
    assert wg.active_window_rect() == Rect(0, 100, 300, 600)


def test_a_window_across_two_screens_counts_its_part_on_the_one_it_covers_most(monkeypatch):
    monkeypatch.setattr(wg, "screen_monitors", lambda: [
        ("DP-1", Rect(0, 0, 1920, 1080)), ("DP-2", Rect(1920, 0, 1920, 1080))])
    monkeypatch.setattr(wg, "_reported", lambda: ("1800,100,800,600|DP-2|1920,0,1920,1080", None))
    assert wg.active_window_rect() == Rect(1920, 100, 680, 600)


def test_a_window_whose_middle_is_on_no_screen_is_kept_whole(monkeypatch):
    monkeypatch.setattr(wg, "screen_monitors", lambda: [("DP-1", Rect(0, 0, 1920, 1080))])
    monkeypatch.setattr(wg, "_reported", lambda: ("4000,100,800,600|DP-1|0,0,1920,1080", None))
    assert wg.active_window_rect() == Rect(4000, 100, 800, 600)


# --- where the indicator goes ----------------------------------------------------------------

def test_centred_a_fifth_of_the_window_above_its_bottom():
    pos = ri.follow_position(Rect(100, 200, 800, 600), 200, 80, Rect(0, 0, 3440, 1440))
    assert pos == (400, 600)


def test_a_short_window_keeps_the_minimum_gap_at_the_bottom():
    pos = ri.follow_position(Rect(100, 200, 800, 150), 100, 40, Rect(0, 0, 3440, 1440))
    assert pos == (450, 270)


def test_kept_on_the_monitor():
    pos = ri.follow_position(Rect(3300, 1300, 300, 300), 200, 80, Rect(0, 0, 3440, 1440))
    assert pos == (3240, 1360)


def test_a_tiny_window_still_gets_the_indicator_inside_its_monitor():
    pos = ri.follow_position(Rect(0, 0, 50, 30), 200, 80, Rect(0, 0, 1920, 1080))
    assert pos == (0, 0)


class _Ind:
    """Just enough of RecordingIndicator for _follow_target."""
    follow_window = True
    position = "bottom-center"
    _follow_target = ri.RecordingIndicator._follow_target


def test_the_indicator_asks_for_the_window_when_following(monkeypatch):
    monkeypatch.setattr(wg, "active_window_rect", lambda: Rect(100, 200, 800, 600))
    monkeypatch.setattr(ri, "monitor_rect_at", lambda x, y: Rect(0, 0, 3440, 1440))
    assert _Ind()._follow_target(200, 80) == ri.follow_position(Rect(100, 200, 800, 600), 200, 80,
                                                                 Rect(0, 0, 3440, 1440))


def test_no_window_known_falls_back_to_the_usual_position(monkeypatch):
    monkeypatch.setattr(wg, "active_window_rect", lambda: None)
    assert _Ind()._follow_target(200, 80) is None


def test_switched_off_never_asks(monkeypatch):
    monkeypatch.setattr(wg, "active_window_rect", lambda: pytest.fail("asked"))
    ind = _Ind()
    ind.follow_window = False
    assert ind._follow_target(200, 80) is None


# --- the setting ------------------------------------------------------------------------------

def test_a_new_config_has_the_indicator_following_the_window():
    assert config.Settings().indicator_follows_window is True


def test_an_old_config_with_the_labs_setting_off_gets_it_on():
    """The Labs setting had another name, so what an old file says is not read."""
    cfg = config.Settings()
    config.apply_toml(cfg, {"indicator_follow_window": False})
    assert cfg.indicator_follows_window is True


def test_the_service_passes_it_to_the_indicator(service_main):
    started = service_main(recording_indicator=True, indicator_follows_window=True)
    options = next(step[1] for step in started if step[0] == "shows the indicator")
    assert options["follow_window"] is True


def test_a_changed_setting_reaches_the_running_indicator(monkeypatch):
    applied = []
    indicator = types.SimpleNamespace(apply_settings=lambda *a, **k: applied.append(k))
    monkeypatch.setattr(service_tick, "load_config", lambda: config.Settings(indicator_follows_window=True))
    service_tick._reload_live_settings(config.Settings(), indicator)
    assert applied[0]["follow_window"] is True


def _follow_box(window):
    """The tickbox in the Recording Indicator window, and the window's grid."""
    from gi.repository import Gtk
    from gtk_text import find
    grid = window.audio_tab.indicator.grid
    box = find(grid, Gtk.CheckButton, FOLLOW_LABEL)
    return box, grid


FOLLOW_LABEL = "Follows the window you\u2019re dictating into"


def test_the_tickbox_is_in_the_indicator_window_not_labs(prefs_window):
    from gi.repository import Gtk
    from gtk_text import find, on_tab
    window = prefs_window()
    box, grid = _follow_box(window)
    assert box.get_active()
    labs = on_tab(window, "Labs")
    assert not [w for w in labs if isinstance(w, Gtk.CheckButton)
                and w.get_label() == FOLLOW_LABEL]
    with pytest.raises(LookupError):
        find(window.window, Gtk.Label, "Recording indicator")
    box.set_active(False)
    assert window.config["indicator_follows_window"] is False


def test_the_tickbox_sits_under_position_and_goes_grey_with_it(prefs_window, monkeypatch):
    from tuxtalk.indicator import recording_indicator
    monkeypatch.setattr(recording_indicator, "positioning_available", lambda: False)
    box, grid = _follow_box(prefs_window())
    assert not box.get_sensitive()
    monkeypatch.setattr(recording_indicator, "positioning_available", lambda: True)
    box, grid = _follow_box(prefs_window())
    assert box.get_sensitive()
    from gi.repository import Gtk
    from gtk_text import find
    position = find(grid, Gtk.Label, "Position:")
    assert grid.child_get_property(box, "top-attach") == \
        grid.child_get_property(position, "top-attach") + 1


def test_start_here_explains_it_and_where_to_turn_it_off():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    from gtk_text import find, shown_text
    from tuxtalk.help import dialog as help_dialog
    dialog = help_dialog.show_help_dialog(tab="start")
    try:
        notebook = find(dialog, Gtk.Notebook)
        page = notebook.get_nth_page(notebook.get_current_page())
        text = " ".join(shown_text(page))
        assert "Indicator follows your window" in text
        assert "Labs" not in text.split("Indicator follows your window", 1)[1][:600]
    finally:
        dialog.destroy()


# --- the Sound tab's position, inside the window ---------------------------------------------

WIN = Rect(1000, 200, 800, 600)
MON = Rect(0, 0, 3440, 1440)


@pytest.mark.parametrize("position, expected", [
    ("bottom-center", (1300, 600)),
    ("center", (1300, 200 + 260)),
    ("top-left", (1000 + ri.FOLLOW_SIDE, 200 + ri.FOLLOW_TOP)),
    ("top-right", (1000 + 800 - 200 - ri.FOLLOW_SIDE, 200 + ri.FOLLOW_TOP)),
    ("bottom-left", (1020, 600)),
    ("right-center", (1000 + 800 - 200 - ri.FOLLOW_SIDE, 460)),
    ("something-unknown", (1300, 460)),
])
def test_the_audio_tab_position_applies_inside_the_window(position, expected):
    assert ri.follow_position(WIN, 200, 80, MON, position) == expected


def test_the_indicator_uses_its_configured_position_when_following(monkeypatch):
    monkeypatch.setattr(wg, "active_window_rect", lambda: WIN)
    monkeypatch.setattr(ri, "monitor_rect_at", lambda x, y: MON)
    ind = _Ind()
    ind.position = "top-right"
    assert ind._follow_target(200, 80) == ri.follow_position(WIN, 200, 80, MON, "top-right")
