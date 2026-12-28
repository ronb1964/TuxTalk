"""Settings backup: a file to move to another computer, and automatic copies
to undo a mistake (settings_backup.py)."""
import contextlib
import datetime
import json
import os
import zipfile

import pytest

from tuxtalk import config, plain_words, settings_backup as sb
from tuxtalk.service import stats


CONFIG_TEXT = '# TalkType config\nhotkey = "F8"\nmodel = "parakeet-v3"\ndevice = "vulkan"\n'
COMMANDS_TEXT = '[commands]\n"my email" = "ron@example.com"\n'


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Settings files in a temporary folder, every graphics device working."""
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "cfg" / "config.toml"))
    monkeypatch.setattr(config, "CUSTOM_COMMANDS_PATH", str(tmp_path / "cfg" / "custom_commands.toml"))
    monkeypatch.setattr(stats, "stats_path", lambda: str(tmp_path / "data" / "stats.json"))
    monkeypatch.setattr(sb, "_lacks", lambda device: None)
    (tmp_path / "cfg").mkdir()
    (tmp_path / "cfg" / "config.toml").write_text(CONFIG_TEXT)
    (tmp_path / "cfg" / "custom_commands.toml").write_text(COMMANDS_TEXT)
    return tmp_path


def read(path):
    with open(path) as f:
        return f.read()


def set_stats(days):
    stats._write(days)


def day(words):
    return {"dictations": 1, "words": words, "seconds": 1.0}


# --- the backup file ---------------------------------------------------------

def test_a_saved_backup_loads_back(home):
    set_stats({"2026-10-01": day(50)})
    dest = home / "TalkType-settings.zip"
    sb.write_backup(str(dest))

    # Everything changes after the backup...
    with open(config.CONFIG_PATH, "w") as f:
        f.write('hotkey = "F9"\n')
    with open(config.CUSTOM_COMMANDS_PATH, "w") as f:
        f.write("[commands]\n")

    backup = sb.read_backup(str(dest))
    assert backup.version
    sb.restore(backup)

    # ...and loading it brings it all back.
    assert read(config.CONFIG_PATH) == CONFIG_TEXT
    assert read(config.CUSTOM_COMMANDS_PATH) == COMMANDS_TEXT


def test_the_backup_is_a_plain_zip_with_the_settings_inside(home):
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    with zipfile.ZipFile(dest) as z:
        names = set(z.namelist())
    assert {"config.toml", "custom_commands.toml", sb.MANIFEST} <= names


def test_a_backup_without_commands_still_works(home):
    os.remove(config.CUSTOM_COMMANDS_PATH)
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    sb.restore(sb.read_backup(str(dest)))
    assert read(config.CONFIG_PATH) == CONFIG_TEXT


@pytest.mark.parametrize("make", [
    lambda p: p.write_text("not a zip at all"),
    lambda p: zipfile.ZipFile(p, "w").writestr("photo.jpg", b"x"),           # someone else's zip
    lambda p: _zip(p, {sb.MANIFEST: json.dumps({"app": "TalkType"})}),      # no settings inside
    lambda p: _zip(p, {sb.MANIFEST: json.dumps({"app": "TalkType"}),
                       "config.toml": 'hotkey = "F8'}),                      # damaged settings
])
def test_a_wrong_or_broken_file_is_turned_away(home, make):
    bad = home / "bad.zip"
    make(bad)
    with pytest.raises(sb.BackupError):
        sb.read_backup(str(bad))
    assert read(config.CONFIG_PATH) == CONFIG_TEXT      # nothing was touched


def _zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)


# --- a different computer ----------------------------------------------------

def test_a_device_this_computer_lacks_keeps_this_computers_device(home, monkeypatch):
    dest = home / "b.zip"
    with open(config.CONFIG_PATH, "w") as f:
        f.write(CONFIG_TEXT.replace('"vulkan"', '"cuda"'))
    sb.write_backup(str(dest))

    # The new computer: no NVIDIA card, currently on the processor.
    with open(config.CONFIG_PATH, "w") as f:
        f.write('hotkey = "F12"\ndevice = "cpu"\n')
    monkeypatch.setattr(sb, "_lacks", lambda device: "{device} is missing; kept {kept}"
                        if device == "cuda" else None)

    notes = sb.restore(sb.read_backup(str(dest)))
    text = read(config.CONFIG_PATH)
    assert 'device = "cpu"' in text and 'hotkey = "F8"' in text
    assert any("CUDA" in n for n in notes)


def test_a_device_that_works_here_comes_across(home):
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    with open(config.CONFIG_PATH, "w") as f:
        f.write('device = "cpu"\n')
    assert sb.restore(sb.read_backup(str(dest))) == []
    assert 'device = "vulkan"' in read(config.CONFIG_PATH)


def test_a_backup_made_while_troubleshooting_leaves_logging_off(home):
    """It turned on saving everything dictated to the log, unwarned."""
    dest = home / "b.zip"
    with open(config.CONFIG_PATH, "w") as f:
        f.write(CONFIG_TEXT + "log_transcripts = true\n")
    sb.write_backup(str(dest))
    with open(config.CONFIG_PATH, "w") as f:
        f.write('hotkey = "F12"\n')

    notes = sb.restore(sb.read_backup(str(dest)))

    text = read(config.CONFIG_PATH)
    assert "log_transcripts = false" in text and 'hotkey = "F8"' in text
    assert any("Log transcribed text" in n for n in notes)


@pytest.mark.parametrize("written", ['log_transcripts = "true"', '  log_transcripts = true'])
def test_logging_written_by_hand_in_a_backup_stays_off_too(home, written):
    """Quoted, or indented, it went through: the loader reads both as on."""
    dest = home / "b.zip"
    _zip(dest, {sb.MANIFEST: json.dumps({"app": "TuxTalk", "version": "0.29.0"}),
                "config.toml": CONFIG_TEXT + written + "\n"})
    with open(config.CONFIG_PATH, "w") as f:
        f.write('hotkey = "F12"\n')
    notes = sb.restore(sb.read_backup(str(dest)))
    assert config.load_config().log_transcripts is False and notes


def test_logging_already_on_here_stays_on_without_a_note(home):
    dest = home / "b.zip"
    with open(config.CONFIG_PATH, "w") as f:
        f.write(CONFIG_TEXT + "log_transcripts = true\n")
    sb.write_backup(str(dest))
    assert sb.restore(sb.read_backup(str(dest))) == []
    assert "log_transcripts = true" in read(config.CONFIG_PATH)


def test_this_computers_logging_is_read_under_the_settings_lock(home, monkeypatch):
    """Read before it, a change made in between (logging turned off in
    Preferences) was undone by the restore."""
    held = []
    read_here = sb._current_settings
    monkeypatch.setattr(sb, "_current_settings",
                        lambda: held.append(getattr(config._held, "depth", 0)) or read_here())
    sb.restore(sb.read_backup(_saved(home)))
    assert held and all(held)


def test_a_restore_with_no_settings_file_here_can_bring_the_snippets_back(home, monkeypatch):
    """No settings file, so no copy was taken, and the snippets beside it
    went for good, though the note said Earlier settings had them."""
    dest = home / "b.zip"
    _zip(dest, {sb.MANIFEST: json.dumps({"app": "TuxTalk", "version": "0.29.0",
                                         "absent": ["custom_commands.toml"]}),
                "config.toml": CONFIG_TEXT})
    os.remove(config.CONFIG_PATH)
    monkeypatch.setattr(config, "has_battery", lambda: True)
    sb.restore(sb.read_backup(str(dest)))
    assert not os.path.exists(config.CUSTOM_COMMANDS_PATH)

    sb.restore(sb.read_backup(sb.list_snapshots()[0].path, own_copy=True))

    assert read(config.CUSTOM_COMMANDS_PATH) == COMMANDS_TEXT
    # This computer's defaults: on a laptop, Power Saving on.
    assert config.load_config().auto_timeout_enabled is True


def test_save_backup_refuses_snippets_load_backup_would(home):
    """Saved as fine, the file was then turned away on the new computer."""
    with open(config.CUSTOM_COMMANDS_PATH, "w") as f:
        f.write('commands = ["x"]\n')
    with pytest.raises(sb.BackupError, match="Your custom_commands.toml can't be read"):
        sb.write_backup(str(home / "b.zip"))


def test_a_copy_of_empty_settings_still_undoes_a_restore(home):
    """Empty settings went in the copy a restore took, and the copy was
    then refused: the snippets beside them were lost."""
    dest = home / "b.zip"
    _zip(dest, {sb.MANIFEST: json.dumps({"app": "TuxTalk", "version": "0.29.0",
                                         "absent": ["custom_commands.toml"]}),
                "config.toml": CONFIG_TEXT})
    with open(config.CONFIG_PATH, "w") as f:
        f.write("# nothing\n")
    sb.restore(sb.read_backup(str(dest)))
    assert not os.path.exists(config.CUSTOM_COMMANDS_PATH)
    sb.restore(sb.read_backup(sb.list_snapshots()[0].path, own_copy=True))
    assert read(config.CUSTOM_COMMANDS_PATH) == COMMANDS_TEXT


@pytest.mark.parametrize("settings", ["# nothing\n", "a = 0x" + "f" * 4000 + "\n",
                                      "[" + ".".join(["a"] * 600) + "]\nb = 1\n"],
                         ids=["empty", "a number too long to write", "nested too deep"])
def test_settings_the_app_cant_use_are_refused_by_load_and_save_backup(home, settings):
    """Empty ones were put back to the defaults by the loader after the
    restore had removed the snippets; the others broke every Preferences
    save."""
    dest = home / "b.zip"
    _zip(dest, {sb.MANIFEST: json.dumps({"app": "TuxTalk", "version": "0.29.0"}),
                "config.toml": settings})
    with pytest.raises(sb.BackupError):
        sb.read_backup(str(dest))
    with open(config.CONFIG_PATH, "w") as f:
        f.write(settings)
    with pytest.raises(sb.BackupError, match="Your config.toml can't be read"):
        sb.write_backup(str(home / "c.zip"))


def test_a_copy_of_settings_too_deep_to_write_still_undoes_a_restore(home):
    """Logging on in them, but off now: fitting them raised, and the copy
    was refused, with the snippets the restore had removed."""
    with open(config.CONFIG_PATH, "w") as f:
        f.write("log_transcripts = true\n[" + ".".join(["a"] * 600) + "]\nb = 1\n")
    dest = home / "b.zip"
    _zip(dest, {sb.MANIFEST: json.dumps({"app": "TuxTalk", "version": "0.29.0",
                                         "absent": ["custom_commands.toml"]}),
                "config.toml": CONFIG_TEXT})
    sb.restore(sb.read_backup(str(dest)))
    sb.restore(sb.read_backup(sb.list_snapshots()[0].path, own_copy=True))
    assert read(config.CUSTOM_COMMANDS_PATH) == COMMANDS_TEXT


def test_save_backup_with_no_settings_file_saves_nothing(home):
    """Not the defaults: the running app may still hold settings of its own."""
    os.remove(config.CONFIG_PATH)
    with pytest.raises(sb.BackupError, match="no settings"):
        sb.write_backup(str(home / "b.zip"))
    assert not os.path.exists(home / "b.zip")


@pytest.mark.parametrize("log", ["false", "true"])
def test_settings_too_deep_to_save_again_are_refused_fitted_or_not(home, log):
    """Restored as they were, the next Preferences save raised
    RecursionError writing them out."""
    dest = home / "b.zip"
    deep = "[" + ".".join(["a"] * 600) + "]\nb = 1\n"
    _zip(dest, {sb.MANIFEST: json.dumps({"app": "TuxTalk", "version": "0.29.0"}),
                "config.toml": f"log_transcripts = {log}\n" + deep})
    with pytest.raises(sb.BackupError):
        sb.restore(sb.read_backup(str(dest)))
    assert read(config.CONFIG_PATH) == CONFIG_TEXT


def test_stats_too_large_to_read_back_are_never_saved(home, monkeypatch):
    monkeypatch.setattr(sb, "_MAX_MEMBER_BYTES", 300)
    set_stats({f"2026-10-{d:02}": day(d) for d in range(1, 29)})
    with pytest.raises(sb.BackupError, match="stats"):
        sb.write_backup(str(home / "b.zip"))


def test_a_backup_with_an_endless_number_in_its_stats_restores(home):
    """JSON's 1e999 is infinite: the restore raised once the settings were
    already in, and Preferences never said it was done."""
    dest = home / "b.zip"
    _zip(dest, {sb.MANIFEST: json.dumps({"app": "TuxTalk", "version": "0.29.0"}),
                "config.toml": CONFIG_TEXT,
                "stats.json": '{"days": {"2026-10-01": {"words": 1e999, "seconds": 1'
                              + "0" * 400 + '}}}'})
    with open(config.CONFIG_PATH, "w") as f:
        f.write('hotkey = "F12"\n')
    sb.restore(sb.read_backup(str(dest)))
    assert 'hotkey = "F8"' in read(config.CONFIG_PATH)


def test_settings_nested_too_deep_to_read_are_damaged_not_a_crash(home):
    dest = home / "b.zip"
    _zip(dest, {sb.MANIFEST: json.dumps({"app": "TuxTalk", "version": "0.29.0"}),
                "config.toml": "a = " + "[" * 100000 + "]" * 100000 + "\n"})
    with pytest.raises(sb.BackupError):
        sb.read_backup(str(dest))


# --- stats -------------------------------------------------------------------

def test_loading_a_backup_merges_stats_and_keeps_the_higher_count(home):
    set_stats({"2026-10-01": day(50), "2026-10-02": day(10)})
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    # Meanwhile this computer dictated more on the 2nd, and on a new day.
    set_stats({"2026-10-02": day(80), "2026-10-03": day(5)})

    sb.restore(sb.read_backup(str(dest)))
    days = stats.load()
    assert days["2026-10-01"]["words"] == 50     # from the backup
    assert days["2026-10-02"]["words"] == 80     # the higher one
    assert days["2026-10-03"]["words"] == 5      # kept


def test_restoring_an_automatic_copy_leaves_stats_alone(home):
    set_stats({"2026-10-01": day(50)})
    sb.snapshot_if_changed()
    set_stats({"2026-10-01": day(70)})
    sb.restore(sb.read_backup(sb.list_snapshots()[0].path))
    assert stats.load()["2026-10-01"]["words"] == 70


# --- automatic copies --------------------------------------------------------

def test_a_copy_is_taken_only_when_the_settings_changed(home):
    assert sb.snapshot_if_changed() is not None
    assert sb.snapshot_if_changed() is None             # same settings
    with open(config.CONFIG_PATH, "a") as f:
        f.write('language = "en"\n')
    assert sb.snapshot_if_changed() is not None
    assert len(sb.list_snapshots()) == 2


def test_only_the_last_ten_copies_are_kept(home, monkeypatch):
    clock = [datetime.datetime(2026, 10, 1, 8, 0, 0)]
    monkeypatch.setattr(sb, "_now", lambda: clock[0])
    for i in range(13):
        with open(config.CONFIG_PATH, "a") as f:
            f.write(f"# change {i}\n")
        sb.snapshot_if_changed()
        clock[0] += datetime.timedelta(minutes=1)
    copies = sb.list_snapshots()
    assert len(copies) == sb.KEEP == 10
    assert copies[0].when > copies[-1].when          # newest first
    assert "# change 12" in sb.read_backup(copies[0].path).files["config.toml"].decode()


def test_a_damaged_snippets_file_is_copied_once_not_at_every_start(home, monkeypatch):
    """The copy of a damaged file is damaged too, so it never counted as
    the same: every start took one, and ten starts pushed out every good
    copy."""
    clock = [datetime.datetime(2026, 10, 1, 8, 0, 0)]
    monkeypatch.setattr(sb, "_now", lambda: clock[0])
    sb.snapshot_if_changed()
    good = sb.list_snapshots()[0].path
    with open(config.CUSTOM_COMMANDS_PATH, "w") as f:
        f.write('[commands]\n"a" = "x"\n[commands.a]\n')     # a hand edit gone wrong
    for _ in range(12):
        clock[0] += datetime.timedelta(minutes=1)
        sb.snapshot_if_changed()
    copies = sb.list_snapshots()
    assert len(copies) == 2 and copies[-1].path == good


def test_the_daily_update_check_alone_takes_no_new_copy(home, monkeypatch):
    """Its time, saved in the settings each day, made every start a change:
    in ten days the copies held only update checks."""
    clock = [datetime.datetime(2026, 10, 1, 8, 0, 0)]
    monkeypatch.setattr(sb, "_now", lambda: clock[0])
    sb.snapshot_if_changed()
    for day in range(1, 4):
        clock[0] += datetime.timedelta(days=1)
        with open(config.CONFIG_PATH, "w") as f:
            f.write(CONFIG_TEXT + f'last_update_check = "2026-10-0{day + 1}T08:00:00"\n'
                    f'auto_update_tried = "0.31.{day}"\nauto_update_told = "0.31.{day}"\n')
        sb.snapshot_if_changed()
    assert len(sb.list_snapshots()) == 1
    with open(config.CONFIG_PATH, "w") as f:
        f.write(CONFIG_TEXT.replace("F8", "F9"))
    assert sb.snapshot_if_changed() is not None


def test_a_file_too_large_to_read_back_is_never_saved(home, monkeypatch):
    """Saved, every copy was refused when read, and none ever matched."""
    monkeypatch.setattr(sb, "_MAX_MEMBER_BYTES", 100)
    with open(config.CUSTOM_COMMANDS_PATH, "w") as f:
        f.write('[commands]\n"a" = "' + "x" * 200 + '"\n')
    with pytest.raises(sb.BackupError, match="custom_commands.toml"):
        sb.write_backup(str(home / "b.zip"))
    assert sb.snapshot_if_changed() is None and sb.list_snapshots() == []


def test_restoring_saves_the_current_settings_first_so_it_can_be_undone(home):
    sb.snapshot_if_changed()
    old = sb.list_snapshots()[0]
    with open(config.CONFIG_PATH, "w") as f:
        f.write('hotkey = "F9"\n')

    sb.restore(sb.read_backup(old.path))

    assert read(config.CONFIG_PATH) == CONFIG_TEXT
    newest = sb.list_snapshots()[0]
    assert sb.read_backup(newest.path).files["config.toml"] == b'hotkey = "F9"\n'


def test_no_settings_yet_means_no_copy(home):
    os.remove(config.CONFIG_PATH)
    assert sb.snapshot_if_changed() is None
    assert sb.list_snapshots() == []


def test_a_broken_copy_in_the_folder_is_skipped_not_fatal(home):
    sb.snapshot_if_changed()
    folder = sb.snapshots_dir()
    with open(os.path.join(folder, "settings-20261001-080000.zip"), "w") as f:
        f.write("junk")
    with open(os.path.join(folder, "notes.txt"), "w") as f:
        f.write("not a copy")
    assert len(sb.list_snapshots()) == 2           # listed by name; read on restore
    with open(config.CONFIG_PATH, "a") as f:
        f.write("# changed\n")
    assert sb.snapshot_if_changed() is not None    # the junk one didn't stop it


def test_copies_are_named_the_way_people_say_dates():
    now = datetime.datetime(2026, 10, 11, 9, 0)
    assert sb.when_label(datetime.datetime(2026, 10, 11, 8, 43), now, twenty_four=False) == "Today 8:43 AM"
    assert sb.when_label(datetime.datetime(2026, 10, 10, 21, 50), now, twenty_four=False) == "Yesterday 9:50 PM"
    assert sb.when_label(datetime.datetime(2026, 10, 2, 7, 5), now, twenty_four=False) == "Oct 2, 2026, 7:05 AM"


def test_last_saved_is_noted_and_doesnt_show_up_as_a_copy(home):
    assert sb.last_saved() is None
    sb.write_backup(str(home / "b.zip"))
    assert sb.last_saved() is not None
    assert sb.list_snapshots() == []


def test_the_backup_folder_is_remembered(home):
    folder = home / "Documents" / "TalkType backups"
    folder.mkdir(parents=True)
    assert sb.backup_folder() is None
    sb.set_backup_folder(str(folder))
    assert sb.backup_folder() == str(folder)
    assert sb.list_snapshots() == []        # not mistaken for a copy


def test_a_backup_folder_that_was_deleted_falls_back_to_none(home):
    folder = home / "gone"
    folder.mkdir()
    sb.set_backup_folder(str(folder))
    folder.rmdir()
    assert sb.backup_folder() is None


# --- one list: automatic copies and the user's own backup files --------------

def _backup_file(folder, name, when, monkeypatch):
    monkeypatch.setattr(sb, "_now", lambda: when)
    sb.write_backup(str(folder / name))


def test_the_list_holds_copies_and_backup_files_newest_first(home, monkeypatch):
    folder = home / "TalkType backups"
    folder.mkdir()
    sb.set_backup_folder(str(folder))
    monkeypatch.setattr(sb, "_now", lambda: datetime.datetime(2026, 10, 11, 8, 58))
    sb.snapshot_if_changed()
    _backup_file(folder, "a.zip", datetime.datetime(2026, 10, 11, 9, 15), monkeypatch)
    _backup_file(folder, "b.zip", datetime.datetime(2026, 10, 10, 20, 0), monkeypatch)
    (folder / "holiday-photos.zip").write_bytes(b"not ours")      # someone else's zip
    (folder / "notes.txt").write_text("hi")

    points = sb.restore_points()
    assert [(p.when.hour, p.kind) for p in points] == [(9, "file"), (8, "auto"), (20, "file")]


def test_a_copy_named_with_an_impossible_date_is_skipped(home):
    """Digits in the right places but no such day: the tab still opens."""
    sb.snapshot_if_changed()
    open(os.path.join(sb.snapshots_dir(), "settings-20261399-250000.zip"), "wb").close()
    assert [p.kind for p in sb.restore_points()] == ["auto"]


def test_a_backup_dated_with_a_time_zone_sorts_beside_the_others(home, monkeypatch):
    """A hand-edited manifest with "+02:00" couldn't be compared with the
    copies' plain local times, and the Earlier settings list failed."""
    folder = home / "f"
    folder.mkdir()
    sb.set_backup_folder(str(folder))
    monkeypatch.setattr(sb, "_now", lambda: datetime.datetime(2026, 10, 11, 8, 58))
    sb.snapshot_if_changed()
    zoned = datetime.datetime(2026, 10, 12, 9, 0, tzinfo=datetime.timezone.utc)
    _backup_file(folder, "zoned.zip", zoned, monkeypatch)
    points = sb.restore_points()
    assert [p.kind for p in points] == ["file", "auto"]
    assert points[0].when == zoned.astimezone().replace(tzinfo=None)


def test_a_damaged_or_huge_zip_in_the_backup_folder_is_left_off_the_list(home, monkeypatch):
    """Listing reads only each zip's manifest; one that is far too big, or
    damaged inside, mustn't fill memory or empty the whole list."""
    import zipfile
    folder = home / "f"
    folder.mkdir()
    sb.set_backup_folder(str(folder))
    _backup_file(folder, "good.zip", datetime.datetime(2026, 10, 12, 9, 0), monkeypatch)
    with zipfile.ZipFile(folder / "huge.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(sb.MANIFEST, b" " * (sb._MAX_MEMBER_BYTES + 1))
    damaged = folder / "damaged.zip"
    with zipfile.ZipFile(damaged, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(sb.MANIFEST, b'{"app": "TuxTalk", "created": "2026-10-12T09:00"}' * 50)
    data = bytearray(damaged.read_bytes())
    start = data.index(b"PK\x03\x04") + 30 + len(sb.MANIFEST)
    data[start:start + 20] = b"\xff" * 20                 # the compressed bytes
    damaged.write_bytes(bytes(data))
    assert [os.path.basename(p.path) for p in sb.restore_points() if p.kind == "file"] == \
        ["good.zip"]


def test_without_a_backup_folder_the_list_is_the_copies(home):
    sb.snapshot_if_changed()
    assert [p.kind for p in sb.restore_points()] == ["auto"]


def test_the_list_is_kept_short(home, monkeypatch):
    folder = home / "f"
    folder.mkdir()
    sb.set_backup_folder(str(folder))
    for i in range(20):
        _backup_file(folder, f"{i}.zip", datetime.datetime(2026, 10, 1, 8, i), monkeypatch)
    points = sb.restore_points()
    assert len(points) == sb.LIST_MAX
    assert points[0].when.minute == 19                  # the newest ones


def test_suggested_file_names_differ_within_a_day(monkeypatch):
    monkeypatch.setattr(sb, "_now", lambda: datetime.datetime(2026, 10, 11, 9, 15))
    first = sb.suggested_name()
    monkeypatch.setattr(sb, "_now", lambda: datetime.datetime(2026, 10, 11, 9, 41))
    assert first == "TuxTalk-settings-2026-10-11-0915.zip" != sb.suggested_name()


def test_times_follow_a_24_hour_clock_where_people_use_one():
    now = datetime.datetime(2026, 10, 11, 23, 0)
    when = datetime.datetime(2026, 10, 11, 21, 50)
    assert sb.when_label(when, now, twenty_four=True) == "Today 21:50"
    assert sb.when_label(when, now, twenty_four=False) == "Today 9:50 PM"
    assert sb.when_label(datetime.datetime(2026, 10, 2, 7, 5), now, twenty_four=True) == "Oct 2, 2026, 07:05"


@pytest.mark.parametrize("fmt, expected", [
    ("%r", False),          # en_US
    ("%I:%M:%S %p", False),
    ("%T", True),           # de_DE, en_GB, fr_FR
    ("%H:%M:%S", True),
])
def test_the_clock_is_read_from_the_region_setting(monkeypatch, fmt, expected):
    import locale
    monkeypatch.setattr(locale, "nl_langinfo", lambda item: fmt)
    monkeypatch.setattr(locale, "setlocale", lambda *a: "")
    assert plain_words.uses_24_hour_clock() is expected


# --- backups made before the rename (TalkType, up to 0.14.x) -----------------

def _as_talktype_backup(path):
    """Rewrite a fresh backup's manifest the way TalkType wrote it."""
    with zipfile.ZipFile(path) as z:
        files = {n: z.read(n) for n in z.namelist()}
    manifest = json.loads(files[sb.MANIFEST])
    manifest["app"] = "TalkType"
    files[sb.MANIFEST] = json.dumps(manifest).encode()
    with zipfile.ZipFile(path, "w") as z:
        for n, data in files.items():
            z.writestr(n, data)


def test_a_backup_saved_by_talktype_still_loads(home):
    dest = home / "TalkType-settings-2026-10-11-1200.zip"
    sb.write_backup(str(dest))
    _as_talktype_backup(dest)
    with open(config.CONFIG_PATH, "w") as f:
        f.write('hotkey = "F9"\n')
    sb.restore(sb.read_backup(str(dest)))
    assert read(config.CONFIG_PATH) == CONFIG_TEXT


def test_talktype_backups_are_listed_with_the_others(home, monkeypatch):
    folder = home / "backups"
    folder.mkdir()
    monkeypatch.setattr(sb, "backup_folder", lambda: str(folder))
    dest = folder / "TalkType-settings-2026-10-11-1200.zip"
    sb.write_backup(str(dest))
    _as_talktype_backup(dest)
    assert str(dest) in [p.path for p in sb.restore_points()]


def test_your_words_travel_with_the_backup(home):
    """custom_words.txt (Preferences → Words → Your Words) is in the backup
    and comes back with it. A backup from before Your Words leaves them be."""
    from tuxtalk import custom_words
    custom_words.save(["TuxTalk", "BambuStudio"])
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    custom_words.save(["Other"])
    sb.restore(sb.read_backup(str(dest)))
    assert custom_words.load() == ["TuxTalk", "BambuStudio"]

    _zip(home / "old.zip", {sb.MANIFEST: json.dumps({"app": "TalkType"}),
                            "config.toml": CONFIG_TEXT})
    sb.restore(sb.read_backup(str(home / "old.zip")))
    assert custom_words.load() == ["TuxTalk", "BambuStudio"]


def test_restoring_an_early_copy_takes_away_snippets_and_words_added_since(home):
    """The copy was taken before there were any: "restored" said done, and
    the new snippet and word stayed."""
    from tuxtalk import custom_words
    os.remove(config.CUSTOM_COMMANDS_PATH)
    early = sb._snapshot()
    with open(config.CUSTOM_COMMANDS_PATH, "w") as f:
        f.write(COMMANDS_TEXT)
    custom_words.save(["TuxTalk"])
    sb.restore(sb.read_backup(early))
    assert not os.path.exists(config.CUSTOM_COMMANDS_PATH)
    assert custom_words.load() == []


def test_a_restore_cut_off_between_its_files_is_undone_at_the_next_start(home, monkeypatch):
    """Killed after the settings and before the commands: the mix stayed."""
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    backup = sb.read_backup(str(dest))
    backup.files["config.toml"] = b'hotkey = "F6"\n'
    backup.files["custom_commands.toml"] = b"# the backup's commands\n"
    write = config.write_text_atomic

    def killed_on_the_commands(path, text, **kw):
        if path == config.CUSTOM_COMMANDS_PATH:
            raise SystemExit("killed")
        write(path, text, **kw)
    monkeypatch.setattr(config, "write_text_atomic", killed_on_the_commands)
    with pytest.raises(SystemExit):
        sb.restore(backup)
    monkeypatch.setattr(config, "write_text_atomic", write)
    assert read(config.CONFIG_PATH) == 'hotkey = "F6"\n'        # the mix
    sb.recover_cut_off_restore()
    assert read(config.CONFIG_PATH) == CONFIG_TEXT
    assert read(config.CUSTOM_COMMANDS_PATH) == COMMANDS_TEXT
    assert not os.path.exists(sb._pending_path())


def test_a_cut_off_restore_over_damaged_snippets_is_undone_too(home, monkeypatch):
    """The copy it took held the damaged snippets and was turned away, so
    the next start left the mix of old and new files for good."""
    backup = sb.read_backup(_saved(home))
    damaged = '[commands]\n"a" = "x"\n[commands.a]\n'
    with open(config.CUSTOM_COMMANDS_PATH, "w") as f:
        f.write(damaged)
    backup.files["config.toml"] = b'hotkey = "F6"\n'
    write = config.write_text_atomic

    def killed_on_the_commands(path, text, **kw):
        if path == config.CUSTOM_COMMANDS_PATH:
            raise SystemExit("killed")
        write(path, text, **kw)
    monkeypatch.setattr(config, "write_text_atomic", killed_on_the_commands)
    with pytest.raises(SystemExit):
        sb.restore(backup)
    monkeypatch.setattr(config, "write_text_atomic", write)
    sb.recover_cut_off_restore()
    assert read(config.CONFIG_PATH) == CONFIG_TEXT
    assert read(config.CUSTOM_COMMANDS_PATH) == damaged


def test_a_copy_with_a_wrong_manifest_isnt_taken_for_the_settings(home):
    """Compared unchecked, a newest copy that isn't one of ours matched
    the files, so no real copy was taken and a restore had no way back."""
    sb.snapshot_if_changed()
    newest = sb.list_snapshots()[0].path
    with zipfile.ZipFile(newest) as z:
        files = {n: z.read(n) for n in z.namelist()}
    files[sb.MANIFEST] = json.dumps({"app": "Other"}).encode()
    _zip(newest, files)
    assert sb.snapshot_if_changed() is not None


def test_a_restore_that_couldnt_start_leaves_nothing_for_the_next_start(home, monkeypatch):
    """The settings' lock refused (a full disk): nothing was written, so the
    next start mustn't put back the copy over the settings changed since."""
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    backup = sb.read_backup(str(dest))
    backup.files["config.toml"] = b'hotkey = "F6"\n'

    @contextlib.contextmanager
    def no_lock():
        raise OSError(28, "No space left on device")
        yield
    monkeypatch.setattr(config, "locked", no_lock)
    with pytest.raises(sb.BackupError):
        sb.restore(backup)
    assert not os.path.exists(sb._pending_path())
    assert read(config.CONFIG_PATH) == CONFIG_TEXT


def test_a_cut_off_restore_takes_away_the_file_it_added(home, monkeypatch):
    """No snippets before the restore: the commands it wrote before it was
    killed go again."""
    from tuxtalk import custom_words
    backup = sb.read_backup(_saved(home))
    backup.files["custom_words.txt"] = b"TuxTalk\n"
    os.remove(config.CUSTOM_COMMANDS_PATH)
    write = config.write_text_atomic

    def killed_on_the_words(path, text, **kw):
        if path == custom_words.path():
            raise SystemExit("killed")
        write(path, text, **kw)
    monkeypatch.setattr(config, "write_text_atomic", killed_on_the_words)
    with pytest.raises(SystemExit):
        sb.restore(backup)
    monkeypatch.setattr(config, "write_text_atomic", write)
    assert os.path.exists(config.CUSTOM_COMMANDS_PATH)          # the mix
    sb.recover_cut_off_restore()
    assert not os.path.exists(config.CUSTOM_COMMANDS_PATH)


def _saved(home):
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    return str(dest)


def test_a_backup_without_your_words_says_it_removes_this_computers(home):
    """Loaded from a computer with no Your Words or snippets, it deleted
    this one's and said nothing."""
    from tuxtalk import custom_words
    os.remove(config.CUSTOM_COMMANDS_PATH)
    backup = sb.read_backup(_saved(home))        # a computer with neither
    with open(config.CUSTOM_COMMANDS_PATH, "w") as f:
        f.write(COMMANDS_TEXT)
    custom_words.save(["TuxTalk", "BambuStudio"])
    assert sb.removal_note(backup) == (
        "This backup has no snippets and voice commands or Your Words, so the ones on "
        "this computer are removed. Earlier settings, on the System tab, can "
        "bring them back.")
    notes = sb.restore(backup)
    assert any("so the ones on this computer were removed" in note for note in notes)


def test_a_restore_over_a_damaged_snippets_file_can_be_undone(home):
    """The copy taken first held the damaged file and was turned away, so
    neither the settings nor the snippets from before could come back."""
    backup = sb.read_backup(_saved(home))
    damaged = '[commands]\n"a" = "x"\n[commands.a]\n'
    with open(config.CUSTOM_COMMANDS_PATH, "w") as f:
        f.write(damaged)
    with open(config.CONFIG_PATH, "w") as f:
        f.write('hotkey = "F9"\n')
    sb.restore(backup)
    assert read(config.CUSTOM_COMMANDS_PATH) == COMMANDS_TEXT

    sb.restore(sb.read_backup(sb.list_snapshots()[0].path, own_copy=True))

    assert read(config.CUSTOM_COMMANDS_PATH) == damaged
    assert read(config.CONFIG_PATH) == 'hotkey = "F9"\n'


def test_snippets_that_arent_utf8_come_back_as_they_were(home):
    """Saved in Latin-1 by an older editor: the copy was turned away whole."""
    backup = sb.read_backup(_saved(home))
    latin = '[commands]\n"gruss" = "Grüße"\n'.encode("latin-1")
    with open(config.CUSTOM_COMMANDS_PATH, "wb") as f:
        f.write(latin)
    sb.restore(backup)

    sb.restore(sb.read_backup(sb.list_snapshots()[0].path, own_copy=True))

    with open(config.CUSTOM_COMMANDS_PATH, "rb") as f:
        assert f.read() == latin


def test_a_backup_whose_snippets_arent_a_table_is_turned_away(home):
    """Valid TOML, so it passed, and counted as holding snippets, though
    dictation reads none from it: the working ones went, unwarned."""
    dest = home / "b.zip"
    _zip(dest, {sb.MANIFEST: json.dumps({"app": "TuxTalk", "version": "0.29.0"}),
                "config.toml": CONFIG_TEXT, "custom_commands.toml": 'commands = ["a"]\n'})
    with pytest.raises(sb.BackupError):
        sb.read_backup(str(dest))


def test_restoring_a_copy_with_damaged_snippets_says_the_ones_here_go(home):
    """Its snippets counted as some, so nothing said the working ones go."""
    with open(config.CUSTOM_COMMANDS_PATH, "w") as f:
        f.write('[commands]\n"a" = "x"\n[commands.a]\n')
    sb.snapshot_if_changed()
    copy = sb.read_backup(sb.list_snapshots()[0].path, own_copy=True)
    with open(config.CUSTOM_COMMANDS_PATH, "w") as f:
        f.write(COMMANDS_TEXT)
    assert "snippets" in sb.removal_note(copy)


def test_the_copies_folder_picked_for_backups_lists_each_copy_once(home, monkeypatch):
    sb.snapshot_if_changed()
    monkeypatch.setattr(sb, "backup_folder", sb.snapshots_dir)
    sb.write_backup(os.path.join(sb.snapshots_dir(), "TuxTalk-settings-2026-12-17-1200.zip"))
    points = sb.restore_points()
    assert sorted(p.kind for p in points) == ["auto", "file"]


def test_only_earlier_settings_takes_a_copy_as_one_of_its_own(home):
    """A file named like a copy is still a file when loaded as a backup:
    one put there by hand would write its damaged snippets over good ones."""
    with open(config.CUSTOM_COMMANDS_PATH, "w") as f:
        f.write('[commands]\n"a" = "x"\n[commands.a]\n')
    sb.snapshot_if_changed()
    with pytest.raises(sb.BackupError):
        sb.read_backup(sb.list_snapshots()[0].path)


def test_a_backup_file_with_damaged_snippets_is_still_turned_away(home):
    """Only this computer's own copies go back as they were: a file from
    elsewhere would put damaged snippets over good ones."""
    dest = home / "b.zip"
    _zip(dest, {sb.MANIFEST: json.dumps({"app": "TuxTalk", "version": "0.29.0"}),
                "config.toml": CONFIG_TEXT, "custom_commands.toml": "[commands]\n[commands]\n"})
    with pytest.raises(sb.BackupError):
        sb.read_backup(str(dest))


def test_a_backup_with_your_words_removes_nothing_and_says_nothing(home):
    from tuxtalk import custom_words
    custom_words.save(["TuxTalk"])
    backup = sb.read_backup(_saved(home))
    assert sb.removal_note(backup) == ""
    assert not any("removed" in note for note in sb.restore(backup))


def test_a_backup_saved_with_empty_words_and_snippets_says_it_removes_this_computers(home):
    """Preferences writes Your Words with only its header when there are
    none, so every backup it saves has the file: the words went, and the
    note said nothing."""
    from tuxtalk import custom_words
    custom_words.save([])
    config.save_custom_commands({})
    backup = sb.read_backup(_saved(home))      # a computer with neither, as Preferences saves
    with open(config.CUSTOM_COMMANDS_PATH, "w") as f:
        f.write(COMMANDS_TEXT)
    custom_words.save(["TuxTalk", "BambuStudio"])
    assert sb.removal_note(backup).startswith(
        "This backup has no snippets and voice commands or Your Words, so the ones")
    notes = sb.restore(backup)
    assert any("so the ones on this computer were removed" in note for note in notes)
    assert custom_words.load() == [] and config.load_custom_commands() == {}


def test_nothing_is_said_removed_when_this_computer_has_none(home):
    """Files with only their header here: there was nothing to remove, and
    the note warned all the same."""
    from tuxtalk import custom_words
    os.remove(config.CUSTOM_COMMANDS_PATH)
    backup = sb.read_backup(_saved(home))      # made without either file
    custom_words.save([])
    config.save_custom_commands({})
    assert sb.removal_note(backup) == ""


def test_an_unreadable_restore_note_doesnt_stop_tuxtalk_starting(home):
    """It raised IsADirectoryError, and the tray died at every start."""
    os.makedirs(sb._pending_path())
    sb.recover_cut_off_restore()
    assert read(config.CONFIG_PATH) == CONFIG_TEXT


def test_a_cut_off_restore_goes_back_to_the_copy_it_took_not_a_newer_named_one(home, monkeypatch):
    """Copies are named by local time: in the hour repeated when the clocks
    go back, an older copy sorts newer, and the restore went back to it."""
    backup = sb.read_backup(_saved(home))
    backup.files["config.toml"] = b'hotkey = "F6"\n'
    backup.files["custom_commands.toml"] = b"# the backup's commands\n"
    os.makedirs(sb.snapshots_dir(), exist_ok=True)
    later = datetime.datetime.now() + datetime.timedelta(minutes=30)
    sb._write_zip(os.path.join(sb.snapshots_dir(), f"settings-{later:%Y%m%d-%H%M%S}.zip"),
                  {"config.toml": b'hotkey = "F2"\n'})
    with open(config.CONFIG_PATH, "w") as f:
        f.write('hotkey = "F9"\n')
    write = config.write_text_atomic

    def killed_on_the_commands(path, text, **kw):
        if path == config.CUSTOM_COMMANDS_PATH:
            raise SystemExit("killed")
        write(path, text, **kw)
    monkeypatch.setattr(config, "write_text_atomic", killed_on_the_commands)
    with pytest.raises(SystemExit):
        sb.restore(backup)
    monkeypatch.setattr(config, "write_text_atomic", write)
    sb.recover_cut_off_restore()
    assert read(config.CONFIG_PATH) == 'hotkey = "F9"\n'


def _copies_from_the_future():
    """KEEP automatic copies named after now, as when the clock is set back
    behind them (a flat CMOS battery before the network sets it)."""
    os.makedirs(sb.snapshots_dir(), exist_ok=True)
    ahead = datetime.datetime.now() + datetime.timedelta(hours=1)
    for i in range(sb.KEEP):
        when = ahead + datetime.timedelta(minutes=i)
        sb._write_zip(os.path.join(sb.snapshots_dir(), f"settings-{when:%Y%m%d-%H%M%S}.zip"),
                      {"config.toml": f'hotkey = "F{i}"\n'.encode()})


def test_with_the_clock_behind_the_copies_the_new_copy_is_kept(home):
    """It sorted oldest and was trimmed the moment it was written."""
    _copies_from_the_future()
    path = sb._snapshot()
    assert os.path.exists(path)
    assert len(sb.list_snapshots()) == sb.KEEP


def test_a_cut_off_restore_with_the_clock_behind_the_copies_is_undone(home, monkeypatch):
    """The copy the restore took was trimmed at once, so the next start
    couldn't put the settings back; nor may a copy taken at a start whose
    putting back failed trim it."""
    from tuxtalk import custom_words
    backup = sb.read_backup(_saved(home))
    backup.files["config.toml"] = b'hotkey = "F6"\n'
    backup.files["custom_words.txt"] = b"TuxTalk\n"
    os.remove(config.CUSTOM_COMMANDS_PATH)
    backup.files["custom_commands.toml"] = b"# the backup's commands\n"
    _copies_from_the_future()
    write = config.write_text_atomic

    def killed_on_the_words(path, text, **kw):
        if path == custom_words.path():
            raise SystemExit("killed")
        write(path, text, **kw)
    monkeypatch.setattr(config, "write_text_atomic", killed_on_the_words)
    with pytest.raises(SystemExit):
        sb.restore(backup)
    monkeypatch.setattr(config, "write_text_atomic", write)
    assert sb.snapshot_if_changed() is not None         # the mix, copied at a start
    assert len(sb.list_snapshots()) == sb.KEEP
    sb.recover_cut_off_restore()
    assert read(config.CONFIG_PATH) == CONFIG_TEXT
    assert not os.path.exists(config.CUSTOM_COMMANDS_PATH)
    assert not os.path.exists(custom_words.path())
    assert not os.path.exists(sb._pending_path())


def test_a_finished_restore_leaves_nothing_to_undo_at_start(home):
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    with open(config.CONFIG_PATH, "w") as f:
        f.write('hotkey = "F9"\n')
    sb.restore(sb.read_backup(str(dest)))
    sb.recover_cut_off_restore()
    assert read(config.CONFIG_PATH) == CONFIG_TEXT
    assert sb._PENDING not in os.listdir(sb.snapshots_dir())


# --- damaged files and failed writes -----------------------------------------

def _corrupt_member(path, name):
    """Overwrite the start of *name*'s compressed data with an invalid
    deflate block, which zipfile reports as zlib.error, not BadZipFile."""
    with zipfile.ZipFile(path) as z:
        info = z.getinfo(name)
    with open(path, "r+b") as f:
        f.seek(info.header_offset + 26)
        name_len = int.from_bytes(f.read(2), "little")
        extra_len = int.from_bytes(f.read(2), "little")
        f.seek(info.header_offset + 30 + name_len + extra_len)
        f.write(b"\xff\xff\xff\xff")


def test_damaged_compressed_data_is_turned_away_with_a_message(home):
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    _corrupt_member(dest, "config.toml")
    with pytest.raises(sb.BackupError):
        sb.read_backup(str(dest))


def test_a_huge_member_is_turned_away_before_it_is_read(home, monkeypatch):
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    monkeypatch.setattr(sb, "_MAX_MEMBER_BYTES", 10)
    with pytest.raises(sb.BackupError):
        sb.read_backup(str(dest))


def test_a_damaged_stats_file_is_left_alone_by_a_restore(home):
    """Loading a backup must not replace an unreadable (maybe recoverable)
    stats file with only the backup's days."""
    set_stats({"2026-10-01": day(50)})
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    damaged = "{ not json"
    with open(stats.stats_path(), "w") as f:
        f.write(damaged)

    notes = sb.restore(sb.read_backup(str(dest)))

    assert read(stats.stats_path()) == damaged
    assert any("stats" in n for n in notes)
    assert read(config.CONFIG_PATH) == CONFIG_TEXT      # the settings still came across


def test_a_failed_stats_write_does_not_suggest_resetting_stats(home, monkeypatch):
    """A full disk while saving the merged stats leaves the stats file fine,
    so the note must not tell the user to reset it."""
    set_stats({"2026-10-01": day(50)})
    dest = home / "b.zip"
    sb.write_backup(str(dest))

    def full_disk(theirs):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(stats, "merge_days", full_disk)

    notes = sb.restore(sb.read_backup(str(dest)))

    assert any("couldn't be saved" in n for n in notes)
    assert not any("Reset Stats" in n for n in notes)
    assert read(config.CONFIG_PATH) == CONFIG_TEXT      # the settings still came across


def test_nothing_is_restored_when_the_undo_copy_cannot_be_saved(home, monkeypatch):
    """If the copy that lets a restore be undone can't be saved, the settings
    are not replaced."""
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    backup = sb.read_backup(str(dest))
    with open(config.CONFIG_PATH, "w") as f:
        f.write('hotkey = "F9"\n')

    def full_disk(path, files):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(sb, "_write_zip", full_disk)

    with pytest.raises(sb.BackupError):
        sb.restore(backup)
    assert read(config.CONFIG_PATH) == 'hotkey = "F9"\n'
    assert sb.snapshot_if_changed() is None             # startup copy still never raises



def test_a_restore_that_fails_partway_puts_the_settings_back(home, monkeypatch):
    """A full disk on the second file: the settings were the backup's and the
    commands the old ones, a mix nobody chose."""
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    backup = sb.read_backup(str(dest))
    with open(config.CONFIG_PATH, "w") as f:
        f.write('hotkey = "F9"\n')
    write = config.write_text_atomic

    def full_on_the_commands(path, text, **kw):
        if path == config.CUSTOM_COMMANDS_PATH and text != COMMANDS_TEXT:
            raise OSError(28, "No space left on device")
        write(path, text, **kw)
    monkeypatch.setattr(config, "write_text_atomic", full_on_the_commands)
    backup.files["custom_commands.toml"] = b"# the backup's commands\n"
    with pytest.raises(sb.BackupError, match="as they were"):
        sb.restore(backup)
    assert read(config.CONFIG_PATH) == 'hotkey = "F9"\n'
    assert read(config.CUSTOM_COMMANDS_PATH) == COMMANDS_TEXT


def test_a_file_that_cant_be_put_back_is_said_and_points_at_the_copy(home, monkeypatch):
    """The disk still full, the first file couldn't be put back either: it
    said the settings were as they were."""
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    backup = sb.read_backup(str(dest))
    backup.files["custom_commands.toml"] = b"# the backup's commands\n"
    write = config.write_text_atomic
    full = {"on": False}

    def disk(path, text, **kw):
        if full["on"]:
            raise OSError(28, "No space left on device")
        write(path, text, **kw)
        full["on"] = path == config.CONFIG_PATH     # full from the second file on
    monkeypatch.setattr(config, "write_text_atomic", disk)
    with pytest.raises(sb.BackupError, match="couldn't be put back either.*Earlier settings"):
        sb.restore(backup)


def test_an_original_that_cant_be_read_changes_nothing(home, monkeypatch):
    """Read one by one between the writes, a file that couldn't be read
    skipped putting back the one already written."""
    dest = home / "b.zip"
    sb.write_backup(str(dest))
    backup = sb.read_backup(str(dest))
    with open(config.CONFIG_PATH, "w") as f:
        f.write('hotkey = "F9"\n')
    monkeypatch.setattr(sb, "_snapshot", lambda: None)     # the copy before is made

    def unreadable_commands(path, mode="r", *a, **k):
        if path == config.CUSTOM_COMMANDS_PATH and "w" not in mode:
            raise PermissionError(13, "Permission denied")
        return open(path, mode, *a, **k)
    with monkeypatch.context() as reading:              # settings_backup's open alone
        reading.setattr(sb, "open", unreadable_commands, raising=False)
        with pytest.raises(sb.BackupError, match="nothing was changed"):
            sb.restore(backup)
    assert read(config.CONFIG_PATH) == 'hotkey = "F9"\n'


@pytest.mark.parametrize("problem", [sb.BackupError("This isn't a TuxTalk backup."),
                                     OSError(28, "No space left on device")])
def test_preferences_shows_a_refused_restore_as_a_message(prefs_window, monkeypatch, problem):
    """Preferences stays open and says why; nothing restarts."""
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    from gtk_text import tree_text
    shown = []

    def refuse(path):
        raise problem
    monkeypatch.setattr(sb, "restore", refuse)
    monkeypatch.setattr(Gtk.Dialog, "run", lambda d: shown.append(tree_text(d)))
    window = prefs_window()
    monkeypatch.setattr(window, "restart_service", lambda: pytest.fail("restarted"))
    window.system_tab._restore_backup("/backups/tuxtalk-settings.zip")
    assert len(shown) == 1
    assert "The settings weren't restored" in shown[0] and str(problem) in shown[0]
    assert window.window.get_visible()


def test_saving_a_backup_makes_its_folder_the_backup_folder(home, monkeypatch):
    """The folder a backup is saved to becomes the backup folder, where the
    next one goes and where Earlier settings looks; the Backup folder row can
    still set it outright."""
    from types import SimpleNamespace
    from tuxtalk.prefs.system import SystemTab
    folder = home / "USB stick"
    folder.mkdir()
    shown = []
    monkeypatch.setattr("tuxtalk.prefs.system.show_message", lambda *a, **k: shown.append(a[2]))
    window = SimpleNamespace(
        window=None, _pick_file=lambda title, save_name=None: str(folder / "tuxtalk-backup"),
        _show_last_backup=lambda: None, _fill_restore_list=lambda: None,
        _show_backup_folder=lambda: None)
    SystemTab._on_save_backup_clicked(window, None)
    assert shown == ["Backup saved"]
    assert sb.backup_folder() == str(folder)
    assert [p.kind for p in sb.restore_points()] == ["file"]


def test_the_backup_folder_can_be_chosen_outright(home, monkeypatch):
    """Ron, 2026-10-18: removing the Backup folder row left no way to pick
    the location except by saving a backup there."""
    from types import SimpleNamespace
    from tuxtalk.prefs.system import SystemTab
    folder = home / "Backups"
    folder.mkdir()
    refreshed = []
    monkeypatch.setattr("tuxtalk.prefs.system.show_message", lambda *a, **k: pytest.fail("a message"))
    window = SimpleNamespace(
        _pick_file=lambda title, save_name=None, folder_only=False: str(folder) if folder_only else None,
        window=None,
        _show_backup_folder=lambda: refreshed.append("folder"),
        _fill_restore_list=lambda: refreshed.append("list"))
    SystemTab._on_change_backup_folder_clicked(window, None)
    assert sb.backup_folder() == str(folder)
    assert refreshed == ["folder", "list"]


def test_load_backup_asks_saying_this_computers_words_go(home, prefs_window, monkeypatch):
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    from gtk_text import tree_text
    from tuxtalk import custom_words
    os.remove(config.CUSTOM_COMMANDS_PATH)
    path = _saved(home)
    custom_words.save(["TuxTalk"])
    asked = []
    monkeypatch.setattr(Gtk.Dialog, "run",
                        lambda d: asked.append("\n".join(tree_text(d))) or Gtk.ResponseType.CANCEL)
    window = prefs_window()
    monkeypatch.setattr(window.system_tab, "_pick_file", lambda title: path)
    window.system_tab._on_load_backup_clicked(None)
    assert len(asked) == 1 and "This backup has no Your Words" in asked[0]
    assert custom_words.load() == ["TuxTalk"]          # asked, nothing done


def test_earlier_settings_asks_saying_this_computers_words_go(home, prefs_window, monkeypatch):
    """Going back to a backup file from another computer said only after OK
    that this computer's Your Words were gone."""
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    from gtk_text import tree_text
    from tuxtalk import custom_words
    os.remove(config.CUSTOM_COMMANDS_PATH)
    folder = home / "Backups"
    folder.mkdir()
    sb.write_backup(str(folder / "TuxTalk-settings.zip"))
    sb.set_backup_folder(str(folder))
    custom_words.save(["TuxTalk"])
    asked = []
    monkeypatch.setattr(Gtk.Dialog, "run",
                        lambda d: asked.append("\n".join(tree_text(d))) or Gtk.ResponseType.CANCEL)
    tab = prefs_window().system_tab
    tab.earlier_combo.set_active_id(str(folder / "TuxTalk-settings.zip"))
    tab._on_restore_earlier_clicked(None)
    assert len(asked) == 1 and "This backup has no Your Words" in asked[0]
    assert custom_words.load() == ["TuxTalk"]          # asked, nothing done
