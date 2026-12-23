"""Usage stats: how much you've dictated, kept as daily counts only.

TuxTalk promises dictated text never reaches the disk, so stats store
numbers per day (dictations, words, seconds of speech) and nothing else.
"""
import datetime
import json

import pytest

from stand_ins import tabbed_window
from tuxtalk.service import recording_state as rs
from tuxtalk.service import stats
from tuxtalk.service import live_settings as live
from tuxtalk.service import engine
from tuxtalk.service import dictation_text
from tuxtalk.service import delivery
from tuxtalk.service import pipeline

D = datetime.date


@pytest.fixture
def stats_file(tmp_path, monkeypatch):
    path = tmp_path / "data" / "stats.json"
    path.parent.mkdir()
    monkeypatch.setattr(stats, "stats_path", lambda: str(path))
    run = tmp_path / "run"                  # its lock, not the live service's
    run.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
    return path


# --- counting words ----------------------------------------------------------

@pytest.mark.parametrize("text, n", [
    ("Hello world.", 2),
    ("I'm here, it's fine!", 4),                 # contractions are one word
    ("Order 4 sheets of 3/4 plywood", 7),        # numbers count
    ("  ", 0),
    ("", 0),
    ("line one\xa7SHIFT_ENTER\xa7line two", 4),  # spoken new-line marker isn't a word
    ("smart “quotes” — and dashes", 4),   # the dash is not a word
    ("今日はいい天気", 7),            # Japanese: one per character
    ("我爱你", 3),                                    # Chinese
    ("안녕하세요 세계", 2),           # Korean spaces its words
    ("TalkTypeは速い", 4),                            # 1 English word + 3 characters
])
def test_count_words(text, n):
    assert stats.count_words(text) == n


# --- recording ---------------------------------------------------------------

def test_record_adds_up_per_day_and_stores_no_text(stats_file):
    stats.record(5, 2.0, today=D(2026, 10, 2))
    stats.record(10, 4.5, today=D(2026, 10, 2))
    stats.record(3, 1.0, today=D(2026, 10, 3))

    data = json.loads(stats_file.read_text())
    assert data["days"] == {
        "2026-10-02": {"dictations": 2, "words": 15, "seconds": 6.5},
        "2026-10-03": {"dictations": 1, "words": 3, "seconds": 1.0},
    }
    assert set(data) == {"version", "days"}


def test_record_ignores_empty_dictations(stats_file):
    stats.record(0, 3.0, today=D(2026, 10, 2))
    assert not stats_file.exists()


def test_a_dictation_typed_over_words_counts_only_the_difference(stats_file):
    """A correction across a pause retypes the phrase before: its words take
    the place of those, counted already, and its seconds still count."""
    stats.record(5, 2.0, today=D(2026, 10, 2))
    stats.record(3, 1.0, today=D(2026, 10, 2), taken_back=5)
    assert stats.load() == {"2026-10-02": {"dictations": 2, "words": 3, "seconds": 3.0}}


def test_record_never_raises_and_keeps_a_damaged_file(stats_file):
    stats_file.write_text("{not json")
    stats.record(5, 2.0, today=D(2026, 10, 2))      # must not raise
    assert stats_file.read_text() == "{not json"     # and must not wipe it


def test_load_survives_missing_and_odd_files(stats_file):
    assert stats.load() == {}
    stats_file.write_text('{"version": 1, "days": {"2026-10-02": {"words": "x"}, "bad": 3}}')
    days = stats.load()
    assert days == {"2026-10-02": {"dictations": 0, "words": 0, "seconds": 0.0}}


def test_reset_removes_everything(stats_file):
    stats.record(5, 2.0, today=D(2026, 10, 2))
    stats.reset()
    assert stats.load() == {}


# --- the numbers Preferences shows --------------------------------------------

def test_time_saved_compares_typing_with_speaking():
    # 400 words take 10 minutes to type at 40 wpm; spoken in 3 minutes.
    assert stats.time_saved(400, 180) == 600 - 180
    assert stats.time_saved(10, 60) == 0             # never negative


def test_summary_today_last_7_days_and_all_time(stats_file):
    today = D(2026, 10, 10)
    stats.record(100, 40, today=today)
    stats.record(50, 20, today=today - datetime.timedelta(days=6))   # inside 7 days
    stats.record(30, 10, today=today - datetime.timedelta(days=7))   # outside

    s = stats.summary(stats.load(), today)
    assert (s["today"]["words"], s["today"]["dictations"]) == (100, 1)
    assert s["week"]["words"] == 150
    assert s["all"]["words"] == 180 and s["all"]["dictations"] == 3
    assert s["all"]["seconds"] == 70
    assert s["all"]["saved"] == stats.time_saved(180, 70)
    assert s["wpm"] == round(180 / (70 / 60))
    assert s["first_day"] == today - datetime.timedelta(days=7)


def test_summary_daily_words_cover_the_last_14_days_oldest_first(stats_file):
    today = D(2026, 10, 10)
    stats.record(7, 3, today=today)
    stats.record(4, 2, today=today - datetime.timedelta(days=13))
    stats.record(9, 2, today=today - datetime.timedelta(days=14))     # too old for the chart

    daily = stats.summary(stats.load(), today)["daily"]
    assert len(daily) == 14
    assert daily[0] == (today - datetime.timedelta(days=13), 4)
    assert daily[-1] == (today, 7)
    assert sum(w for _d, w in daily) == 11


def test_streak_counts_days_in_a_row_up_to_today_or_yesterday(stats_file):
    today = D(2026, 10, 10)
    for back in (1, 2, 3, 5):
        stats.record(1, 1, today=today - datetime.timedelta(days=back))
    # Nothing yet today: a streak running through yesterday still counts.
    assert stats.summary(stats.load(), today)["streak"] == 3
    stats.record(1, 1, today=today)
    assert stats.summary(stats.load(), today)["streak"] == 4


def test_empty_summary_is_all_zero(stats_file):
    s = stats.summary({}, D(2026, 10, 10))
    assert s["all"] == {"dictations": 0, "words": 0, "seconds": 0.0, "saved": 0}
    assert s["wpm"] is None and s["streak"] == 0 and s["first_day"] is None


@pytest.mark.parametrize("seconds, text", [
    (0, "0 min"),
    (25, "under a minute"),
    (60, "1 min"),
    (59 * 60, "59 min"),
    (3600, "1 hr"),
    (3600 + 25 * 60, "1 hr 25 min"),
    (50 * 3600, "50 hr"),
])
def test_format_duration(seconds, text):
    assert stats.format_duration(seconds) == text


# --- the dictation service counts each dictation -----------------------------

def _dictate(monkeypatch, seconds=2.0):
    import numpy as np
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "hello there friend")
    monkeypatch.setattr(dictation_text, "prepare_text", lambda raw, *a, **k: "Hello there, friend. ")
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr(delivery, "inject_text", lambda text, mode, **kw: None)
    monkeypatch.setattr("tuxtalk.service.history.add_entry", lambda text, since=None: False)
    frames = [(np.ones(int(engine.SAMPLE_RATE * seconds), dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                               smart_quotes=False, notify_on=False,
                               message=rs.state.current.message)


def test_a_dictation_is_counted_with_its_words_and_speaking_time(stats_file, monkeypatch):
    monkeypatch.setattr(live, "usage_stats", True)
    _dictate(monkeypatch, seconds=2.0)

    today = stats.load()[datetime.date.today().isoformat()]
    assert today == {"dictations": 1, "words": 3, "seconds": 2.0}
    assert "friend" not in stats_file.read_text()        # numbers only, never text


def test_turning_stats_off_stops_counting(stats_file, monkeypatch):
    monkeypatch.setattr(live, "usage_stats", False)
    _dictate(monkeypatch)
    assert not stats_file.exists()


def test_usage_stats_are_on_by_default():
    from tuxtalk import config
    assert config.Settings().usage_stats is True


def test_preferences_finds_tabs_by_name_not_position():
    """A Stats tab sits before System, so --tab=system and bring_to_front
    find tabs by name, not by the icon beside it; a hard-coded position
    would open another tab after a tab is added."""
    from tuxtalk.prefs.prefs import PreferencesWindow
    window = tabbed_window("Dictation", "Sound", "Text", "Words", "Labs", "Stats", "System")
    notebook = window.notebook

    assert PreferencesWindow.select_tab(window, "system") is True
    assert notebook.get_current_page() == 6
    assert PreferencesWindow.select_tab(window, "Stats") is True
    assert notebook.get_current_page() == 5
    assert PreferencesWindow.select_tab(window, "nope") is False


def test_saving_keeps_no_backup_and_reset_clears_an_old_one(stats_file):
    stats.record(5, 2.0, today=D(2026, 10, 2))
    stats.record(5, 2.0, today=D(2026, 10, 2))
    assert not (stats_file.parent / "stats.json.bak").exists()
    assert [p.name for p in stats_file.parent.iterdir()] == ["stats.json"]   # no temp left

    (stats_file.parent / "stats.json.bak").write_text("old counts")   # from an earlier build
    stats.reset()
    assert not stats_file.exists()
    assert not (stats_file.parent / "stats.json.bak").exists()


def test_a_damaged_file_is_reported_not_shown_as_empty(stats_file):
    assert stats.is_damaged() is False                   # no file yet is fine
    stats_file.write_text("{not json")
    assert stats.is_damaged() is True
    stats.reset()
    assert stats.is_damaged() is False


def test_stats_are_saved_after_the_text_is_typed(stats_file, monkeypatch):
    """Saving the counts must never delay the dictated text."""
    import numpy as np
    order = []
    monkeypatch.setattr(live, "usage_stats", True)
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "hello there")
    monkeypatch.setattr(dictation_text, "prepare_text", lambda raw, *a, **k: "Hello there. ")
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.service.history.add_entry", lambda text, since=None: False)
    monkeypatch.setattr(delivery, "inject_text", lambda text, mode, **kw: order.append("typed"))
    monkeypatch.setattr(stats, "record", lambda *a, **k: order.append("counted"))
    # A full second: a near-silent 0.1 s would be dropped as an accidental tap
    # (silence.is_speechless_tap) before reaching the engine.
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                               smart_quotes=False, notify_on=False,
                               message=rs.state.current.message)
    assert order == ["typed", "counted"]


def test_your_stats_sits_between_voice_commands_and_help(tray_menu):
    """CLAUDE.md menu order; the GNOME menu matches it (test_gnome_extension)."""
    items = [item.get_label() for item in tray_menu.get_children()]
    stats = items.index("Your Stats...")
    assert items[stats - 1:stats + 2] == ["Voice Commands...", "Your Stats...", "Help..."]


# --- the user's own typing speed ---------------------------------------------

def test_time_saved_uses_the_users_typing_speed():
    # 600 words: 10 min to type at 60 wpm, 15 min at 40; spoken in 5 min.
    assert stats.time_saved(600, 300, wpm=60) == 600 - 300
    assert stats.time_saved(600, 300, wpm=40) == 900 - 300


@pytest.mark.parametrize("raw, wpm", [
    (55, 55), ("70", 70), (3, 10), (900, 200), ("fast", 40), (None, 40),
])
def test_typing_speed_is_kept_to_a_sensible_whole_number(raw, wpm):
    assert stats.clamp_typing_wpm(raw) == wpm


def test_summary_works_out_time_saved_at_the_chosen_speed(stats_file):
    today = D(2026, 10, 10)
    stats.record(600, 300, today=today)
    assert stats.summary(stats.load(), today, typing_wpm=60)["all"]["saved"] == 300
    assert stats.summary(stats.load(), today)["all"]["saved"] == 600   # default 40


def test_typing_speed_is_40_words_a_minute_by_default():
    from tuxtalk import config
    assert config.Settings().typing_wpm == 40


def test_the_tabs_former_names_still_open_them():
    """--tab=updates or --tab=advanced from an older launcher or script
    lands on the tab that holds those settings now."""
    from tuxtalk.prefs.prefs import PreferencesWindow
    window = tabbed_window("Dictation", "Sound", "Text", "Words", "Labs", "Stats", "System")
    for asked, tab in (("general", 0), ("audio", 1), ("advanced", 2), ("Updates", 6),
                       ("backup", 6)):
        window.notebook.set_current_page(3)
        assert PreferencesWindow.select_tab(window, asked) is True
        assert window.notebook.get_current_page() == tab


def _change_under_way():
    """The stats lock, held as by a change in another process."""
    from tuxtalk import single_instance
    held = single_instance.open_lock("stats.lock")
    assert single_instance.claim(held)
    return held


def test_a_dictation_counted_during_a_reset_waits_for_it(stats_file):
    """The service counts a dictation while Preferences resets the stats (or
    restores a backup's): one waits for the other, so the count is neither
    lost nor brought back after the reset."""
    import threading
    held = _change_under_way()
    counting = threading.Thread(target=stats.record, args=(5, 2.0))
    counting.start()
    counting.join(0.3)
    assert counting.is_alive() and not stats_file.exists()

    held.close()
    counting.join(2)
    assert stats.load()[datetime.date.today().isoformat()]["words"] == 5


@pytest.mark.parametrize("change", [stats.reset, lambda: stats.merge_days({"2026-10-01": {}})],
                         ids=["reset", "restore"])
def test_a_reset_or_restore_waits_for_a_count_under_way(stats_file, change):
    import threading
    stats.record(5, 2.0)
    held = _change_under_way()
    changing = threading.Thread(target=change)
    changing.start()
    changing.join(0.3)
    assert changing.is_alive()

    held.close()
    changing.join(2)
    assert not changing.is_alive()


def test_a_change_that_never_ends_holds_nothing_up_and_is_not_undone(stats_file, monkeypatch):
    """Going ahead after the wait could bring back counts a reset deleted:
    the dictation's count is skipped, and a reset or restore says it failed."""
    monkeypatch.setattr(stats, "LOCK_WAIT_S", 0.2)
    stats.record(5, 2.0)
    held = _change_under_way()
    stats.record(7, 2.0)                                     # skipped, after 0.2 s
    assert stats.load()[datetime.date.today().isoformat()]["words"] == 5
    assert stats.reset() is False and stats_file.exists()
    with pytest.raises(OSError):
        stats.merge_days({"2026-10-01": {"words": 3}})
    held.close()


@pytest.mark.parametrize("lang", ["fr", "de", "es"])
def test_a_translated_preferences_opens_the_tab_asked_for(prefs_window, lang):
    """Your Stats…, Check for Updates and What's new ask for a tab by its
    English name; compared with the translated ones, every one opened the
    first tab instead."""
    from tuxtalk import i18n
    i18n.use(lang)
    try:
        window = prefs_window()
        for asked in ("stats", "system", "words"):
            window.notebook.set_current_page(0)
            assert window.select_tab(asked) is True
            page = window.notebook.get_nth_page(window.notebook.get_current_page())
            assert window._tab_pages[asked] is page
        assert window.notebook.get_menu_label_text(page) != "Words"     # really translated
    finally:
        i18n.use("en")


def test_a_translated_stats_tab_writes_times_and_numbers_its_own_way():
    """The durations were English in every language, and 1,234 read as
    one point two in German."""
    from tuxtalk import i18n
    try:
        i18n.use("de")
        assert i18n.number(1234) == "1.234" and i18n.number(2.5, 1) == "2,5"
        assert stats.format_duration(3600 * 1234 + 300) == i18n.tr("{hours} hr {minutes} min") \
            .format(hours="1.234", minutes=5) != "1234 hr 5 min"
        i18n.use("fr")
        assert i18n.number(1234) == "1 234"
    finally:
        i18n.use("en")
    assert i18n.number(1234) == "1,234"
