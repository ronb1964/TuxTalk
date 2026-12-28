"""Uninstalling TuxTalk (install/uninstall.py, packaging/before-remove.sh).

Every test works in a made-up home folder; nothing here may touch the
real one, and conftest.py fails any test that reaches pkexec.
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import types

import pytest

from shell_stubs import recorders, stub
from tuxtalk.tray import control
from tuxtalk.hotkeys import secure_input
from tuxtalk.install import uninstall
from places import ROOT



@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home folder with what a TuxTalk AppImage leaves after a while."""
    home = tmp_path / "home"
    data = home / ".local/share/TuxTalk"
    for folder in ("cuda/lib", "whisper-vulkan/1.9.5", "parakeet-ultra", "ai-engine", "kwin"):
        (data / folder).mkdir(parents=True)
        (data / folder / "file").write_text("downloaded")
    (data / ".first_run_done").write_text("")
    (data / "stats.json").write_text("{}")
    (data / "recent-transcripts.json").write_text("[]")
    config = home / ".config/tuxtalk"
    config.mkdir(parents=True)
    (config / "config.toml").write_text("model = 'parakeet-v3'\n")
    (config / "custom_words.txt").write_text("TuxTalk\n")
    hub = home / ".cache/huggingface/hub"
    for repo in ("models--Systran--faster-whisper-small", "models--Qwen--Qwen2.5-1.5B-Instruct-GGUF",
                 ".locks/models--Systran--faster-whisper-small",
                 "models--someone--another-apps-model"):
        (hub / repo).mkdir(parents=True)
    (home / "AppImages").mkdir()
    (home / "AppImages/TuxTalk.AppImage").write_text("program")
    (home / "AppImages/TalkType.AppImage").symlink_to("TuxTalk.AppImage")
    for path in (".config/autostart/tuxtalk.desktop", ".local/share/applications/tuxtalk.desktop",
                 ".local/share/icons/hicolor/256x256/apps/tuxtalk.png"):
        (home / path).parent.mkdir(parents=True, exist_ok=True)
        (home / path).write_text("")
    (home / "Documents").mkdir()
    (home / "Documents/TuxTalk-settings-2026-10-20-0900.zip").write_text("a backup")

    # This machine's own helper, extension folder and groups stay out of it.
    for name in ("UNIT_PATH", "HELPER_PATH", "UINPUT_RULE_PATH"):
        monkeypatch.setattr(secure_input, name, str(tmp_path / f"etc-{name}"))
    monkeypatch.setattr(secure_input, "GROUP_RULE_PATH", str(tmp_path / "etc-99-rule"))
    monkeypatch.setattr(uninstall.gnome_extensions, "get_extension_dir",
                        lambda: str(home / ".local/share/gnome-shell/extensions"))
    return home


def _find(home, install_type="appimage", **kwargs):
    environ = {"XDG_RUNTIME_DIR": str(home.parent / "run")}
    return uninstall.find(home, install_type, environ=environ, **kwargs)


def _left(home):
    return sorted(str(p.relative_to(home)) for p in home.rglob("*"))


HUB = ".cache/huggingface/hub"


def test_downloads_and_launchers_go_and_settings_and_shared_models_stay(home):
    plan = _find(home)
    uninstall.remove_files(plan, delete_personal=False, delete_shared=False)
    assert _left(home) == sorted([
        ".cache", ".cache/huggingface", HUB, f"{HUB}/.locks",
        f"{HUB}/.locks/models--Systran--faster-whisper-small",
        f"{HUB}/models--Qwen--Qwen2.5-1.5B-Instruct-GGUF",
        f"{HUB}/models--Systran--faster-whisper-small",
        f"{HUB}/models--someone--another-apps-model",
        ".config", ".config/autostart", ".config/tuxtalk",
        ".config/tuxtalk/config.toml", ".config/tuxtalk/custom_words.txt",
        ".local", ".local/share", ".local/share/TuxTalk",
        ".local/share/TuxTalk/recent-transcripts.json", ".local/share/TuxTalk/stats.json",
        ".local/share/applications", ".local/share/icons", ".local/share/icons/hicolor",
        ".local/share/icons/hicolor/256x256", ".local/share/icons/hicolor/256x256/apps",
        "Documents", "Documents/TuxTalk-settings-2026-10-20-0900.zip"])


def test_start_at_login_goes_from_a_moved_config_folder_and_from_config(home):
    """With XDG_CONFIG_HOME set, start at login is in its autostart folder;
    older versions wrote ~/.config/autostart whatever it said."""
    entry = home / "dotfiles/autostart/tuxtalk.desktop"
    entry.parent.mkdir(parents=True)
    entry.write_text("[Desktop Entry]\n")
    environ = {"XDG_RUNTIME_DIR": str(home.parent / "run"),
               "XDG_CONFIG_HOME": str(entry.parents[1])}
    plan = uninstall.find(home, "appimage", environ=environ)
    uninstall.remove_files(plan, delete_personal=False, delete_shared=False)
    assert not entry.exists() and not (home / ".config/autostart/tuxtalk.desktop").exists()


def test_the_log_goes_even_when_the_settings_stay(home):
    """With "Log transcribed text" on the log holds what was dictated, and it
    stayed after an uninstall that kept the settings, with nothing said."""
    config = home / ".config/tuxtalk"
    for name in ("tuxtalk.log", "tuxtalk.log.old"):
        (config / name).write_text("2026-12-10 - Transcribed: my dictation")
    uninstall.remove_files(_find(home), delete_personal=False, delete_shared=False)
    assert sorted(p.name for p in config.iterdir()) == ["config.toml", "custom_words.txt"]


def test_the_question_says_the_log_goes_even_when_the_settings_stay(home):
    """The settings tickbox says they stay; the log, which can hold what was
    dictated, goes either way, and the question has to say so."""
    (home / ".config/tuxtalk/tuxtalk.log").write_text("2026-12-10 - Transcribed: my dictation")
    assert "its log, which can hold what you dictated" in uninstall.confirm_text(_find(home), 0)


def test_with_no_log_the_question_doesnt_name_one(home):
    assert "its log" not in uninstall.confirm_text(_find(home), 0)


def test_a_talktype_log_in_the_old_settings_folder_goes_too(home):
    old = home / ".config/talktype"
    old.mkdir()
    (old / "talktype.log").write_text("2026-10-01 - Transcribed: an old dictation")
    (old / "config.toml").write_text("")
    uninstall.remove_files(_find(home), delete_personal=False, delete_shared=False)
    assert [p.name for p in old.iterdir()] == ["config.toml"]


def test_a_log_that_is_a_link_never_deletes_what_it_leads_to(home):
    elsewhere = home / "Documents/notes.txt"
    elsewhere.write_text("someone's notes")
    (home / ".config/tuxtalk/tuxtalk.log").symlink_to(elsewhere)
    uninstall.remove_files(_find(home), delete_personal=False, delete_shared=False)
    assert elsewhere.read_text() == "someone's notes"


def test_a_big_log_isnt_counted_as_downloaded_engines_and_models(home):
    """The question's "engines, libraries and models it downloaded" line
    appeared, or grew, from the logs alone, which aren't in that folder."""
    data = home / ".local/share/TuxTalk"
    for folder in ("cuda", "whisper-vulkan", "parakeet-ultra", "ai-engine", "kwin"):
        shutil.rmtree(data / folder)
    (home / ".config/tuxtalk/tuxtalk.log").write_bytes(b"x" * 3_000_000)
    plan = _find(home)
    assert "downloaded" not in uninstall.confirm_text(plan, uninstall.disk_size(plan.downloads))
    uninstall.remove_files(plan, delete_personal=False, delete_shared=False)
    assert not (home / ".config/tuxtalk/tuxtalk.log").exists()


def test_logging_stops_before_the_log_goes_when_the_settings_stay(home, monkeypatch):
    """A log line written into the deleted file raised (Python 3.10 reopens
    it outside the handler's own error handling)."""
    log = home / ".config/tuxtalk/tuxtalk.log"
    log.write_text("2026-12-10 - Transcribed: my dictation")
    stopped = []
    monkeypatch.setattr(uninstall, "stop_tuxtalk", lambda plan, shut_down: None)
    monkeypatch.setattr(uninstall, "undo_desktop_changes", lambda plan: [])
    monkeypatch.setattr(uninstall.installation, "get_running_appimage_path", lambda: None)
    plan, found = _find(home), uninstall.find
    environ = {"XDG_RUNTIME_DIR": str(home.parent / "run")}
    monkeypatch.setattr(uninstall, "find", lambda home, kind, appimage=None: found(
        home, kind, environ=environ))
    monkeypatch.setattr(uninstall, "stop_file_logging", lambda: stopped.append(log.exists()))
    monkeypatch.setattr(uninstall, "_wait_for", lambda work: work())
    monkeypatch.setattr(uninstall, "_refresh_menus", lambda: None)
    result = types.SimpleNamespace(not_removed=[])
    uninstall._remove_the_rest(plan, False, False, None, result)
    assert stopped == [True]
    assert not log.exists() and (home / ".config/tuxtalk/config.toml").exists()


def test_shared_models_go_when_asked_but_only_ones_tuxtalk_downloads(home):
    """The Hugging Face cache is shared: a faster-whisper model TuxTalk never
    downloads is another app's (review of 0.17). One an older config could
    still name (small.en) is TuxTalk's."""
    for repo in ("models--Systran--faster-distil-whisper-large-v3",
                 "models--Systran--faster-whisper-small.en"):
        (home / HUB / repo).mkdir()
    uninstall.remove_files(_find(home), delete_personal=False, delete_shared=True)
    assert sorted(p.name for p in (home / HUB).iterdir()) == [
        "models--Systran--faster-distil-whisper-large-v3", "models--someone--another-apps-model"]


def test_a_linked_locks_folder_is_never_deleted_through(home, tmp_path):
    locks = home / HUB / ".locks"
    shutil.rmtree(locks)
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "models--Systran--faster-whisper-small").mkdir(parents=True)
    locks.symlink_to(elsewhere)
    uninstall.remove_files(_find(home), delete_personal=False, delete_shared=True)
    assert (elsewhere / "models--Systran--faster-whisper-small").exists()


def test_the_shared_models_box_says_what_is_there_and_where(home):
    plan = _find(home)
    assert uninstall.shared_label(plan) == ("Also delete speech models and the AI model in the "
                                            "shared download folder (other apps may use them)")
    assert uninstall.shared_text(plan, 600_000_000).startswith(f"600 MB in ~/{HUB}. Otherwise they")
    uninstall.remove_files(plan, delete_personal=False, delete_shared=True)
    assert _find(home).shared == []         # so the question has no box
    kept = uninstall.done_text(plan, delete_personal=False, delete_shared=False,
                               result=uninstall.Result())
    assert f"shared download folder are kept in <tt>~/{HUB}</tt>" in kept


def test_only_the_ai_model_is_named_as_it(home):
    shutil.rmtree(home / HUB / "models--Systran--faster-whisper-small")
    shutil.rmtree(home / HUB / ".locks")
    plan = _find(home)
    assert uninstall.shared_label(plan) == ("Also delete the AI model in the shared download "
                                            "folder (other apps may use it)")
    assert "Otherwise it stays" in uninstall.shared_text(plan, 1)
    kept = uninstall.done_text(plan, delete_personal=False, delete_shared=False,
                               result=uninstall.Result())
    assert "The AI model in the shared download folder is kept" in kept


def test_asked_to_it_leaves_nothing_of_tuxtalk_but_the_saved_backup(home):
    plan = _find(home)
    uninstall.remove_files(plan, delete_personal=True, delete_shared=True)
    left = _left(home)
    assert not [p for p in left if "tuxtalk" in p.lower() and not p.startswith("Documents")]
    assert "Documents/TuxTalk-settings-2026-10-20-0900.zip" in left
    assert ".cache/huggingface/hub/models--someone--another-apps-model" in left


def test_models_moved_to_another_disk_are_deleted_there_too(home, tmp_path):
    data = home / ".local/share/TuxTalk"
    big_disk = tmp_path / "bigdisk/TuxTalk"
    big_disk.parent.mkdir()
    data.rename(big_disk)
    data.symlink_to(big_disk)
    plan = _find(home)
    uninstall.remove_files(plan, delete_personal=False, delete_shared=False)
    assert sorted(p.name for p in big_disk.iterdir()) == ["recent-transcripts.json", "stats.json"]
    uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False)
    assert not os.path.lexists(data) and not big_disk.exists()


def test_a_linked_settings_folder_loses_only_tuxtalks_files(home, tmp_path):
    """Settings kept in a synced folder through a link: the folder holds other
    things too, and only what TuxTalk put there may go (review of 0.17)."""
    config = home / ".config/tuxtalk"
    synced = tmp_path / "Sync/dotfiles"
    synced.mkdir(parents=True)
    for name in ("config.toml", "config.toml.bak", "custom_words.txt", "tuxtalk.log.old"):
        (synced / name).write_text("ours")
    (synced / "backups").mkdir()
    (synced / "backups/settings-20261020-090000.zip").write_text("ours")
    (synced / "backups/last-saved-backup").write_text("ours")
    (synced / "backups.photos").mkdir()
    (synced / "backups.photos/beach.jpg").write_text("someone else's")
    (synced / "notes.md").write_text("someone else's")
    (synced / "zshrc").write_text("someone else's")
    for path in config.iterdir():
        path.unlink()
    config.rmdir()
    config.symlink_to(synced)
    uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False)
    assert not os.path.lexists(config)
    assert sorted(p.name for p in synced.iterdir()) == ["backups.photos", "notes.md", "zshrc"]
    assert (synced / "backups.photos/beach.jpg").exists()


def test_the_old_talktype_folder_behind_the_new_names_link_keeps_what_isnt_tuxtalks(home):
    """When the 0.15.0 rename couldn't move ~/.config/talktype (a mount
    point), the new name is a link to it. Emptied through the link it kept
    the user's other files, and then a second pass by the old name deleted
    them all."""
    config = home / ".config/tuxtalk"
    old = home / ".config/talktype"
    old.mkdir()
    for name in ("config.toml", "custom_words.txt", "talktype.log"):
        (old / name).write_text("ours")
    (old / "backups").mkdir()
    (old / "backups/settings-20261020-090000.zip").write_text("ours")
    (old / "backups/holiday.tar").write_text("someone else's")
    (old / "notes.md").write_text("someone else's")
    shutil.rmtree(config)
    config.symlink_to(old)
    uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False)
    assert not os.path.lexists(config)
    assert sorted(str(p.relative_to(old)) for p in old.rglob("*")) == [
        "backups", "backups/holiday.tar", "notes.md"]


def test_separate_old_talktype_folders_lose_only_tuxtalks_files(home):
    """When the 0.15.0 rename found both the old and the new folder, it left
    the old one alone, and the uninstall emptied it whole: a file of the
    user's own in it, or in its backups folder, went too. The new folders
    are emptied by name as well."""
    old_config, old_data = home / ".config/talktype", home / ".local/share/TalkType"
    new_config, new_data = home / ".config/tuxtalk", home / ".local/share/TuxTalk"
    for config in (old_config, new_config):
        (config / "backups").mkdir(parents=True, exist_ok=True)
        for name in ("config.toml", "talktype.log", "notes.md", "backups/holiday.tar",
                     "backups/settings-20261020-090000.zip", "backups/last-saved-backup"):
            (config / name).write_text("")
    (old_data / "cuda").mkdir(parents=True)
    for data in (old_data, new_data):
        for name in ("stats.json", ".show_welcome_on_restart", "my-own-model.gguf"):
            (data / name).write_text("")
    uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False)
    for config in (old_config, new_config):
        assert sorted(str(p.relative_to(config)) for p in config.rglob("*")) == [
            "backups", "backups/holiday.tar", "notes.md"]
    for data in (old_data, new_data):
        assert [p.name for p in data.iterdir()] == ["my-own-model.gguf"]


def test_a_separate_old_talktype_data_folder_loses_its_downloads_too(home):
    """Unticked, the gigabytes of engines in it stayed; its stats stay."""
    old = home / ".local/share/TalkType"
    (old / "whisper-vulkan/1.9.4").mkdir(parents=True)
    (old / "stats.json").write_text("{}")
    plan = _find(home)
    assert old / "whisper-vulkan" in plan.downloads
    uninstall.remove_files(plan, delete_personal=False, delete_shared=False)
    assert [p.name for p in old.iterdir()] == ["stats.json"]


def test_a_file_of_the_users_own_in_the_data_folder_stays_when_downloads_go(home):
    data = home / ".local/share/TuxTalk"
    (data / "my-own-model.gguf").write_text("someone else's")
    uninstall.remove_files(_find(home), delete_personal=False, delete_shared=False)
    assert (data / "my-own-model.gguf").exists()


def test_a_migrated_old_name_is_removed_and_the_folder_keeps_the_users_files(home):
    """The usual rename: the old name is a link to the new folder."""
    config = home / ".config/tuxtalk"
    (home / ".config/talktype").symlink_to("tuxtalk")
    (config / "notes.md").write_text("someone else's")
    uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False)
    assert not os.path.lexists(home / ".config/talktype")
    assert [p.name for p in config.iterdir()] == ["notes.md"]


def test_every_file_tuxtalk_writes_in_its_folders_goes_with_them(home):
    """Its copies and the temp files a save killed part-way leaves too, so
    nothing of TuxTalk's keeps its folder there."""
    config, data = home / ".config/tuxtalk", home / ".local/share/TuxTalk"
    (config / "backups").mkdir()
    for name in (*uninstall.CONFIG_NAMES[1:3], "kde-hotkeys.json", "explained.json",
                 ".launchers-renamed", ".rename-notice-pending", "tuxtalk.log.old",
                 "talktype.log.old", "config.toml.bak", "config.toml.corrupt-20261020-090000",
                 "config.toml.ab12cd_9.tmp", "custom_words.txt.before-words-tab",
                 "backups/settings-20261020-090000.zip", "backups/last-saved-backup",
                 "backups/backup-folder", "backups/restore-pending",
                 "backups/.talktype-backup-x1y2z3w4.tmp", "backups/restore-pending.ab12cd34.tmp",
                 "custom_commands.toml.bak", "custom_words.txt.bak",
                 "custom_commands.toml.a1b2c3d4.tmp", "explained.json.k9m_2p0q.tmp",
                 "config.toml.lock"):
        (config / name).write_text("")
    for name in ("stats.json.bak", ".stats-ab12cd34", "recent-transcripts.json.tmp",
                 "recent-transcripts.json.x1y2z3w4.tmp",
                 "recent-transcripts.json.corrupt-20261111-093000",
                 "recent-transcripts.json.corrupt-20261111-093000-2",
                 "last-transcript.json",
                 ".hotkey_test_mode", "remote_desktop_token", "remote_desktop_token.k3j_9x0a.tmp",
                 "gnome-keybindings-backup.json.0a1b2c3d.tmp", "zoom-to-restore-kde.json",
                 "zoom-to-restore-gnome.json.a1b2c3d4.tmp"):
        (data / name).write_text("")
    (data / "updates").mkdir()
    uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False)
    assert not config.exists() and not data.exists()


def test_a_synced_folders_own_backups_folder_keeps_its_files(home, tmp_path):
    """Settings linked into a dotfiles folder that had a backups folder
    before TuxTalk: only TuxTalk's copies go from it (review of 0.17)."""
    config = home / ".config/tuxtalk"
    dotfiles = tmp_path / "dotfiles"
    (dotfiles / "backups").mkdir(parents=True)
    (dotfiles / "backups/settings-20261020-090000.zip").write_text("ours")
    (dotfiles / "backups/zshrc-2025.tar").write_text("someone else's")
    for path in config.iterdir():
        path.unlink()
    config.rmdir()
    config.symlink_to(dotfiles)
    uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False)
    assert [p.name for p in (dotfiles / "backups").iterdir()] == ["zshrc-2025.tar"]


def test_something_that_wont_go_is_listed_once(home):
    """Through the old TalkType link it was listed two more times."""
    (home / ".local/share/TalkType").symlink_to("TuxTalk")
    stuck = home / ".local/share/TuxTalk/cuda"
    (stuck / "lib").chmod(0o500)
    try:
        failed = uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False)
    finally:
        (stuck / "lib").chmod(0o700)
    assert failed == [stuck]


def test_a_moved_data_folder_keeps_what_isnt_tuxtalks(home, tmp_path):
    data = home / ".local/share/TuxTalk"
    big_disk = tmp_path / "bigdisk/Models"
    big_disk.parent.mkdir()
    data.rename(big_disk)
    data.symlink_to(big_disk)
    (big_disk / "my-own-model.gguf").write_text("someone else's")
    uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False)
    assert not os.path.lexists(data)
    assert [p.name for p in big_disk.iterdir()] == ["my-own-model.gguf"]


def test_a_linked_backups_folder_loses_only_tuxtalks_copies_through_the_link(home, tmp_path):
    """Only the link went, and the automatic copies stayed where it led."""
    elsewhere = tmp_path / "Dropbox/backups"
    elsewhere.mkdir(parents=True)
    (elsewhere / "TuxTalk-settings.zip").write_text("a backup")
    (elsewhere / "settings-20261020-090000.zip").write_text("an automatic copy")
    (elsewhere / "last-saved-backup").write_text("ours")
    (home / ".config/tuxtalk/backups").symlink_to(elsewhere)
    uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False)
    assert not (home / ".config/tuxtalk").exists()
    assert [p.name for p in elsewhere.iterdir()] == ["TuxTalk-settings.zip"]


def test_a_backups_folder_that_cant_be_read_is_named_and_the_rest_still_goes(home):
    """Its listing raised, and the uninstall stopped part-way."""
    config, backups = home / ".config/tuxtalk", home / ".config/tuxtalk/backups"
    backups.mkdir()
    backups.chmod(0)
    try:
        failed = uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False)
    finally:
        backups.chmod(0o700)
    assert failed == [backups]
    assert [p.name for p in config.iterdir()] == ["backups"]
    assert not (home / ".local/share/TuxTalk").exists()


def test_the_running_appimage_goes_but_the_aur_packages_copy_is_pacmans(home, tmp_path):
    downloaded = home / "Downloads/TuxTalk-v0.17.0-x86_64.AppImage"
    downloaded.parent.mkdir()
    downloaded.write_text("program")
    assert downloaded in _find(home, appimage=str(downloaded)).leftovers
    assert downloaded not in _find(home, "aur", appimage=str(downloaded)).leftovers


def test_the_downloaded_appimage_in_appimages_goes_after_a_login_start(home):
    """Started at login, TuxTalk runs from the copy setup made, so the file
    the user downloaded into ~/AppImages was left behind (Zorin VM,
    2026-10-20). Other apps' AppImages stay."""
    apps = home / "AppImages"
    for name in ("TuxTalk-v0.17.0-x86_64.AppImage", "TalkType-v0.14.6-x86_64.AppImage",
                 ".TuxTalk.AppImage.previous", "BambuStudio.AppImage"):
        (apps / name).write_text("program")
    plan = _find(home, appimage=str(apps / "TuxTalk.AppImage"))
    # Kept to go back to, maybe: the question says they go.
    assert "the other TuxTalk AppImages in ~/AppImages" in uninstall.confirm_text(plan, 0)
    uninstall.remove_files(plan, delete_personal=False, delete_shared=False)
    assert sorted(p.name for p in apps.iterdir()) == ["BambuStudio.AppImage"]


def test_only_tuxtalks_own_ydotoold_unit_is_removed(home):
    unit = home / ".config/systemd/user/ydotoold.service"
    unit.parent.mkdir(parents=True)
    unit.write_text("[Unit]\nDescription=ydotool daemon (TuxTalk keystroke injection)\n")
    assert _find(home).ydotoold_unit == unit
    unit.write_text("[Unit]\nDescription=Someone's own ydotoold\n")
    assert _find(home).ydotoold_unit is None


def test_every_file_in_the_data_folder_is_sorted_into_personal_or_not():
    """A new file in the data folder has to be put in PERSONAL_DATA (kept
    unless asked) or here (always deleted), so nobody's data is deleted
    by surprise."""
    names = set()
    for source in (ROOT / "src/tuxtalk").rglob("*.py"):
        names |= set(re.findall(r'get_data_dir\(\),\s*"([^"]+)"', source.read_text()))
    assert names, "the pattern no longer finds the data folder's files"
    known = set(uninstall.DOWNLOADED_DATA) | set(uninstall.PERSONAL_DATA)
    assert names <= known, names - known


def test_every_file_in_the_settings_folder_is_known_by_name():
    """A linked settings folder loses only the names in CONFIG_NAMES, so a new
    file TuxTalk writes there has to be added to them."""
    names = set()
    for source in (ROOT / "src/tuxtalk").rglob("*.py"):
        names |= set(re.findall(r'dirname\((?:config\.)?CONFIG_PATH\),\s*"([^"]+)"',
                                source.read_text()))
    assert names, "the pattern no longer finds the settings folder's files"
    assert names <= set(uninstall.CONFIG_NAMES), names - set(uninstall.CONFIG_NAMES)


def test_the_hugging_face_cache_follows_its_own_settings(tmp_path):
    home = tmp_path
    assert uninstall.hf_hub_cache(home, {}) == home / ".cache/huggingface/hub"
    assert uninstall.hf_hub_cache(home, {"XDG_CACHE_HOME": "/c"}) == pathlib.Path("/c/huggingface/hub")
    assert uninstall.hf_hub_cache(home, {"HF_HOME": "/h", "XDG_CACHE_HOME": "/c"}) == pathlib.Path("/h/hub")
    assert uninstall.hf_hub_cache(home, {"HF_HUB_CACHE": "/x", "HF_HOME": "/h"}) == pathlib.Path("/x")
    assert uninstall.hf_hub_cache(home, {"HUGGINGFACE_HUB_CACHE": "/old", "HF_HOME": "/h"}) \
        == pathlib.Path("/old")
    assert uninstall.hf_hub_cache(home, {"HF_HUB_CACHE": "/x", "HUGGINGFACE_HUB_CACHE": "/old"}) \
        == pathlib.Path("/x")
    assert uninstall.hf_hub_cache(home, {"HF_HOME": "~/hf"}) == pathlib.Path.home() / "hf/hub"


@pytest.mark.parametrize("install_type,command", [
    ("deb", "apt-get -o DPkg::Lock::Timeout=120 remove -y tuxtalk"),
    ("rpm", "dnf remove -y tuxtalk"),
    ("rpm", "ZYPP_LOCK_TIMEOUT=120 zypper --non-interactive remove tuxtalk"),
    ("aur", "pacman -R --noconfirm tuxtalk-appimage"),
])
def test_the_root_script_removes_the_package_last(home, install_type, command):
    script = uninstall.root_script(_find(home, install_type), leave_group=False)
    assert subprocess.run(["bash", "-n"], input=script, text=True).returncode == 0
    assert script.index(secure_input.UNIT_PATH) < script.index(command)
    assert "gpasswd" not in script


def test_an_appimage_has_no_package_to_remove_and_leaving_the_group_is_asked_for(home):
    script = uninstall.root_script(_find(home), leave_group=True)
    assert "apt-get" not in script and "pacman" not in script
    assert 'gpasswd -d "$user" input' in script
    assert f"echo {secure_input.STILL_IN_GROUP}" in script
    assert subprocess.run(["bash", "-n"], input=script, text=True).returncode == 0


def test_a_package_manager_that_refuses_is_reported(home, tmp_path):
    fake = tmp_path / "bin"
    fake.mkdir()
    stub(fake, "apt-get", "echo 'E: Could not get lock /var/lib/dpkg/lock'\nexit 100")
    lines = uninstall._package_lines(_find(home, "deb"))
    ran = subprocess.run(["bash", "-c", lines], capture_output=True, text=True,
                         env={"PATH": f"{fake}:/usr/bin:/bin"})
    assert secure_input.PACKAGE_NOT_REMOVED in ran.stdout
    assert "Could not get lock" in ran.stdout


def test_pkexec_passes_the_package_failure_on(monkeypatch):
    class Done:
        returncode, stdout, stderr = 0, secure_input.PACKAGE_NOT_REMOVED + "\nE: busy\n", ""
    monkeypatch.setattr(secure_input.subprocess, "run", lambda *a, **k: Done())
    assert secure_input._pkexec("true", "tested") == (True, secure_input.PACKAGE_NOT_REMOVED)


def test_the_question_lists_only_what_this_computer_has(home):
    plan = _find(home)
    text = uninstall.confirm_text(plan, 2_500_000_000)
    assert "TuxTalk itself (its AppImage)" in text
    assert "(2.5 GB)" in text
    assert "hotkey helper" not in text and "GNOME extension" not in text
    pathlib.Path(secure_input.GROUP_RULE_PATH).write_text("")     # 0.15's rule, no helper
    text = uninstall.confirm_text(_find(home), 1)
    assert "the permission it set up to type" in text and "hotkey helper" not in text
    pathlib.Path(secure_input.UNIT_PATH).write_text("")
    (home / ".local/share/gnome-shell/extensions/talktype@ronb1964.github.io").mkdir(parents=True)
    text = uninstall.confirm_text(_find(home, "deb"), 1)
    assert "the tuxtalk package" in text and "hotkey helper" in text
    assert "starting at login, its menu entry and the GNOME extension" in text
    (home / ".config/autostart/tuxtalk.desktop").unlink()
    assert "•  its menu entry and the GNOME extension" in uninstall.confirm_text(_find(home), 1)


def test_the_settings_line_shows_only_when_the_settings_folder_is_there(home):
    shutil.rmtree(home / ".config/tuxtalk")
    text = uninstall.done_text(_find(home), delete_personal=False, delete_shared=True,
                               result=uninstall.Result())
    assert "Your settings" not in text


@pytest.mark.parametrize("tools, command", [({"dnf", "zypper"}, "sudo dnf remove tuxtalk"),
                                            ({"zypper"}, "sudo zypper remove tuxtalk")])
def test_the_closing_message_says_how_to_finish_a_refused_package(home, monkeypatch,
                                                                    tools, command):
    """openSUSE, which has no dnf, was told to run dnf."""
    monkeypatch.setattr(uninstall.shutil, "which", lambda name: name if name in tools else None)
    result = uninstall.Result(package_failed=True)
    text = uninstall.done_text(_find(home, "rpm"), delete_personal=True, delete_shared=True,
                               result=result)
    assert command in text
    assert "Log out" not in text
    assert uninstall.done_heading(result) == "TuxTalk couldn't remove everything"


def test_what_the_root_script_couldnt_remove_is_named_not_hidden():
    """The closing message said "TuxTalk is uninstalled" whatever the root
    steps did, and "log out to leave the input group" when gpasswd had
    failed (review of 0.17)."""
    report = "\n".join([f"{secure_input.NOT_REMOVED} helper", secure_input.STILL_IN_GROUP])
    result = uninstall.root_result(report, leave_group=True)
    assert result.not_removed == ["the hotkey helper (tuxtalk-hotkeys.service)",
                                  "your place in the 'input' group"]
    assert not result.left_group and not result.complete
    assert uninstall.root_result("", leave_group=True).left_group
    assert uninstall.root_result("", leave_group=True).complete


def test_the_root_script_reports_a_helper_still_there(tmp_path, monkeypatch):
    """Run for real against made-up paths, with an rm that fails."""
    for name in ("UNIT_PATH", "HELPER_PATH", "UINPUT_RULE_PATH"):
        monkeypatch.setattr(secure_input, name, str(tmp_path / name))
        (tmp_path / name).write_text("")
    monkeypatch.setattr(secure_input, "GROUP_RULE_PATH", str(tmp_path / "old-rule"))
    fake = tmp_path / "bin"
    fake.mkdir()
    for name, body in (("systemctl", "exit 3"), ("udevadm", "exit 0"), ("rmdir", "exit 0"),
                       ("rm", "exit 1")):
        stub(fake, name, body)
    env = {"PATH": f"{fake}:/usr/bin:/bin"}
    ran = subprocess.run(["bash", "-c", secure_input.uninstall_lines()], capture_output=True,
                         text=True, env=env)
    assert ran.stdout.split("\n")[:2] == [f"{secure_input.NOT_REMOVED} helper",
                                         f"{secure_input.NOT_REMOVED} rule"]
    (fake / "rm").unlink()
    ran = subprocess.run(["bash", "-c", secure_input.uninstall_lines()], capture_output=True,
                         text=True, env=env)
    assert secure_input.NOT_REMOVED not in ran.stdout


def test_files_that_wont_go_are_listed_in_the_closing_message(home):
    stuck = home / ".local/share/TuxTalk/cuda"
    (stuck / "lib").chmod(0o500)        # its file can't be deleted
    try:
        failed = uninstall.remove_files(_find(home), delete_personal=False, delete_shared=False)
    finally:
        (stuck / "lib").chmod(0o700)
    assert stuck in failed
    result = uninstall.Result(not_removed=[uninstall.tilde(stuck, home)])
    text = uninstall.done_text(_find(home), delete_personal=False, delete_shared=False,
                               result=result)
    assert "These are still there:\n•  ~/.local/share/TuxTalk/cuda" in text
    assert uninstall.done_heading(result) == "TuxTalk couldn't remove everything"


def test_a_file_that_went_on_the_second_try_isnt_reported(home, monkeypatch):
    """A download that wouldn't go at first can go with its folder when the
    settings are deleted too; the closing message must not list it."""
    real, tries = uninstall._remove, []

    def flaky(path):
        if path.name == "cuda" and not tries:
            tries.append(path)
            return False
        return real(path)
    monkeypatch.setattr(uninstall, "_remove", flaky)
    assert uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False) == []
    assert tries


def test_an_extension_that_stays_is_named(home, monkeypatch):
    ext = home / ".local/share/gnome-shell/extensions/talktype@ronb1964.github.io"
    ext.mkdir(parents=True)
    monkeypatch.setattr(uninstall.gnome_keybindings, "restore_left_over", lambda: True)
    monkeypatch.setattr(uninstall.kwin_hotkeys, "forget_our_components", lambda: True)
    monkeypatch.setattr(uninstall.extension_helper, "uninstall_extension", lambda: False)
    assert uninstall.undo_desktop_changes(_find(home)) == [
        "the GNOME extension (~/.local/share/gnome-shell/extensions/talktype@ronb1964.github.io)"]
    monkeypatch.setattr(uninstall.extension_helper, "uninstall_extension",
                        lambda: ext.rmdir() or True)
    assert uninstall.undo_desktop_changes(_find(home)) == []


def test_the_accessibility_switch_tuxtalk_turned_on_goes_back_off(home, monkeypatch):
    """Turned on with the user's yes (a11y_switch); off again on the way out,
    and named when it won't go."""
    monkeypatch.setattr(uninstall.gnome_keybindings, "restore_left_over", lambda: True)
    monkeypatch.setattr(uninstall.kwin_hotkeys, "forget_our_components", lambda: True)
    monkeypatch.setattr(uninstall.desktop_detect, "is_gnome", lambda: False)
    monkeypatch.setattr(uninstall.cosmic_hotkeys, "release", lambda: True)
    given_back = [True]
    monkeypatch.setattr(uninstall.a11y_switch, "give_back", lambda: given_back[0])
    assert uninstall.undo_desktop_changes(_find(home)) == []
    given_back[0] = False
    assert uninstall.undo_desktop_changes(_find(home)) == [
        "the desktop's accessibility switch, which TuxTalk turned on"]


def test_a_desktop_change_that_wont_undo_is_named_and_its_backup_kept(home, monkeypatch):
    """A cleared GNOME Alt+F7/Alt+F8 that won't come back keeps its backup,
    so it can be put back later; KDE shortcut entries that stay are named."""
    backup = home / ".local/share/TuxTalk/gnome-keybindings-backup.json"
    backup.write_text("{}")
    monkeypatch.setattr(uninstall.gnome_keybindings, "restore_left_over", lambda: False)
    monkeypatch.setattr(uninstall.kwin_hotkeys, "forget_our_components", lambda: False)
    monkeypatch.setattr(uninstall.desktop_detect, "is_gnome", lambda: False)
    plan = _find(home)
    left = uninstall.undo_desktop_changes(plan)
    assert left[0].startswith("GNOME's Alt+F7 and Alt+F8 shortcuts")
    assert left[1] == "TuxTalk's entries in KDE's Shortcuts settings"
    again = _find(home)
    again.kept = plan.kept
    uninstall.remove_files(again, delete_personal=True, delete_shared=False)
    assert backup.exists()


def test_a_zoom_left_on_is_put_back_or_named_and_its_note_kept(home, monkeypatch):
    """A service stopped while the mouse grid had GNOME's magnifier on: the
    note of how to put it back was deleted unused, and the zoom stayed at
    3x with nothing said."""
    from tuxtalk.pointer import desktop_zoom
    data = home / ".local/share/TuxTalk"
    note = data / "zoom-to-restore-gnome.json"
    note.write_text('{"desktop": "gnome", "enabled": false, "mag_factor": 2.0}')
    monkeypatch.setattr(uninstall.config, "get_data_dir", lambda: str(data))
    monkeypatch.setattr(uninstall.gnome_keybindings, "restore_left_over", lambda: True)
    monkeypatch.setattr(uninstall.kwin_hotkeys, "forget_our_components", lambda: True)
    monkeypatch.setattr(uninstall.desktop_detect, "is_gnome", lambda: False)
    monkeypatch.setattr(uninstall.cosmic_hotkeys, "release", lambda: True)
    monkeypatch.setattr(uninstall.a11y_switch, "give_back", lambda: True)
    monkeypatch.setattr(desktop_zoom, "_has_magnifier", lambda root, keys: True)
    monkeypatch.setattr(desktop_zoom, "_set_magnifier", lambda root, enabled, factor: False)
    plan = _find(home)
    assert uninstall.undo_desktop_changes(plan) == [
        "the GNOME magnifier, which a mouse grid left zoomed in (TuxTalk couldn't put it back)"]
    uninstall.remove_files(plan, delete_personal=True, delete_shared=False)
    assert note.exists()

    put_back = []
    monkeypatch.setattr(desktop_zoom, "_set_magnifier",
                        lambda root, enabled, factor: put_back.append((enabled, factor)) or True)
    plan = _find(home)
    assert uninstall.undo_desktop_changes(plan) == []
    assert put_back == [(False, 2.0)]
    uninstall.remove_files(plan, delete_personal=True, delete_shared=False)
    assert not note.exists()


def test_a_time_out_after_the_password_carries_on_unsure(monkeypatch):
    """After the password the script runs as root and can't be killed, so it
    ran to the end (the package removed too): the rest is uninstalled, with a
    line saying it couldn't be confirmed, not "try again" with the program
    gone (review of 0.17)."""
    def run(*a, **k):
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(secure_input.subprocess, "run", run)
    monkeypatch.setattr(secure_input.pkexec_runner, "SCRIPT_TIMEOUT_S", 0)
    ok, report = secure_input._pkexec("true", "tested")
    assert (ok, report) == (True, secure_input.RAN_TOO_LONG)
    result = uninstall.root_result(report, leave_group=False, package=True)
    assert result.not_removed == ["maybe the hotkey helper and the program's package "
                                  "(removing them took too long to confirm)"]


def test_a_password_prompt_left_open_removes_nothing(home, monkeypatch):
    told = []
    monkeypatch.setattr(uninstall.secure_input, "run_as_root",
                        lambda script, what: (False, secure_input.TIMED_OUT))
    monkeypatch.setattr(uninstall, "_tell", lambda kind, heading, body, **k: told.append(body))
    assert uninstall._remove_as_root(_find(home), leave_group=False) is None
    assert told[0].startswith("Nothing was removed: the password prompt was open too long")


def test_a_linked_folders_copies_are_only_the_ones_tuxtalk_writes(home, tmp_path):
    config = home / ".config/tuxtalk"
    synced = tmp_path / "Sync"
    synced.mkdir()
    for name in ("config.toml.bak", "config.toml.ab1_cd2z.tmp", "config.toml.corrupt-20261020-090000",
                 "custom_words.txt.before-words-tab", "tuxtalk.log.old"):
        (synced / name).write_text("ours")
    theirs = ["config.toml.personal-notes", "config.toml.mine.tmp", "config.toml.tmp",
              "config.toml.before-my-holiday", "config.toml.corrupt-notes",
              "custom_words.txt.old", "kde-hotkeys.json.bak", ".stats-ab12cd34"]
    for name in theirs:
        (synced / name).write_text("someone else's")
    shutil.rmtree(config)
    config.symlink_to(synced)
    uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False)
    assert sorted(p.name for p in synced.iterdir()) == sorted(theirs)


def test_a_folder_named_like_a_tuxtalk_file_is_the_users(home):
    """A folder named config.toml, one in backups named like a copy, or one
    in ~/AppImages named like TuxTalk's (kept unpacked), is no file of
    TuxTalk's, and a file named cuda no download folder."""
    config, data = home / ".config/tuxtalk", home / ".local/share/TuxTalk"
    (config / "config.toml").unlink()
    for folder in (config / "config.toml", config / "backups/settings-20261020-090000.zip",
                   home / "AppImages/TuxTalk-old.AppImage"):
        folder.mkdir(parents=True)
        (folder / "notes.md").write_text("someone else's")
    shutil.rmtree(data / "kwin")
    (data / "kwin").write_text("someone else's")
    uninstall.remove_files(_find(home), delete_personal=True, delete_shared=False)
    assert (config / "config.toml/notes.md").exists()
    assert (config / "backups/settings-20261020-090000.zip/notes.md").exists()
    assert (home / "AppImages/TuxTalk-old.AppImage/notes.md").exists()
    assert (data / "kwin").read_text() == "someone else's"


def test_the_download_size_counts_files_and_never_follows_a_link(tmp_path):
    big = tmp_path / "big.bin"
    big.write_bytes(b"x" * 300_000)
    folder = tmp_path / "models"
    folder.mkdir()
    (folder / "model.bin").write_bytes(b"x" * 200_000)
    link = tmp_path / "link"
    link.symlink_to(folder)
    assert uninstall.disk_size([big]) >= 300_000
    assert uninstall.disk_size([link]) < 10_000
    assert uninstall.disk_size([folder, link]) == uninstall.disk_size([folder])


def test_only_programs_in_tuxtalks_engine_folders_are_stopped(home, tmp_path):
    """The data folder may be a link into a folder other programs run from:
    stopping TuxTalk must not stop them (review of 0.17)."""
    data = home / ".local/share/TuxTalk"
    shared = tmp_path / "disk"
    data.rename(shared)
    data.symlink_to(shared)
    (shared / "other").mkdir()
    started = []
    try:
        for folder in ("whisper-vulkan", "other"):
            copy = shared / folder / "sleep"
            shutil.copy("/bin/sleep", copy)
            started.append(subprocess.Popen([str(copy), "30"]))
        time.sleep(0.3)
        engines = tuple(os.path.realpath(data / name) + os.sep for name in uninstall.ENGINE_FOLDERS)
        pids = uninstall._tuxtalk_pids(engines)
        assert started[0].pid in pids and started[1].pid not in pids
    finally:
        for process in started:
            process.kill()
            process.wait()


def test_an_error_partway_still_ends_with_a_message_and_quits(home, monkeypatch):
    """With the tray's parts already stopped, going back to it would leave a
    half-shut TuxTalk (review of 0.17)."""
    told = []
    monkeypatch.setattr(uninstall.installation, "get_install_type", lambda: "appimage")
    monkeypatch.setattr(uninstall.installation, "get_running_appimage_path", lambda: None)
    plan = _find(home)
    monkeypatch.setattr(uninstall, "find", lambda *a, **k: plan)
    monkeypatch.setattr(uninstall, "_ask", lambda plan: (False, False, False))
    monkeypatch.setattr(uninstall, "_working_window", lambda: types.SimpleNamespace(destroy=lambda: None))
    monkeypatch.setattr(uninstall, "_tell", lambda kind, heading, body, **k: told.append((heading, body)))

    def stop(plan, shut_down):
        shut_down()
        raise RuntimeError("D-Bus went away")
    monkeypatch.setattr(uninstall, "stop_tuxtalk", stop)
    monkeypatch.setattr(uninstall, "_wait_for", lambda work: work())
    monkeypatch.setattr(uninstall, "_end_service", lambda: True)
    stopped = []
    monkeypatch.setattr(uninstall, "_close_preferences", lambda: True)
    assert uninstall.run(uninstall.TrayParts(stop=lambda: None, resume=lambda: None,
                                             shut_down=lambda: stopped.append(1),
                                             preferences_open=lambda: False,
                                             dictation_on=lambda: True)) is True
    assert stopped == [1]
    heading, body = told[0]
    assert heading == "TuxTalk couldn't remove everything"
    assert "stopped partway (D-Bus went away)" in body


def test_tuxtalk_minus_minus_uninstall():
    assert control.parse_open(["--uninstall"]) == "uninstall"
    with pytest.raises(SystemExit):
        control.parse_open(["--open", "uninstall"])


def _run_before_remove(tmp_path, arg):
    """packaging/before-remove.sh with every command it runs recorded, not run."""
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    log = tmp_path / "ran.log"
    recorders(fake, ("rm", "rmdir", "systemctl", "udevadm"), log)
    subprocess.run(["sh", str(ROOT / "packaging/before-remove.sh"), arg], check=True,
                   env={"PATH": f"{fake}:/usr/bin:/bin"})
    return log.read_text() if log.exists() else ""


@pytest.mark.parametrize("arg", ["upgrade", "1", "failed-upgrade"])
def test_a_package_upgrade_keeps_the_hotkey_helper(tmp_path, arg):
    assert _run_before_remove(tmp_path, arg) == ""


@pytest.mark.parametrize("arg", ["remove", "0"])
def test_removing_the_package_removes_the_hotkey_helper_and_rules(tmp_path, arg):
    ran = _run_before_remove(tmp_path, arg)
    assert "systemctl disable --now tuxtalk-hotkeys.service" in ran
    for path in (secure_input.UNIT_PATH, secure_input.HELPER_PATH,
                 secure_input.UINPUT_RULE_PATH, secure_input.GROUP_RULE_PATH):
        assert path in ran


def test_removing_the_package_turns_automatic_updates_off(tmp_path):
    """systemd's link to the timer isn't the package's file: it would stay."""
    (timer,) = (ROOT / "packaging/dnf-update").glob("*.timer")
    assert f"systemctl disable --now {timer.name}" in _run_before_remove(tmp_path, "0")


@pytest.mark.parametrize("script", ["packaging/before-remove.sh",
                                    "aur-repo-tuxtalk/tuxtalk-appimage.install"])
def test_the_package_scripts_name_the_same_files_as_the_app(script):
    path = ROOT / script
    if not path.exists():
        pytest.skip("the AUR clone isn't part of the repository")
    text = path.read_text()
    for name in (secure_input.SERVICE, secure_input.UNIT_PATH, secure_input.HELPER_PATH,
                 secure_input.HELPER_DIR, secure_input.UINPUT_RULE_PATH,
                 secure_input.GROUP_RULE_PATH):
        assert name in text


def test_both_packages_run_the_removal_script():
    for name in ("scripts/build-deb.sh", "scripts/build-rpm.sh"):
        assert '--before-remove "$PROJECT_DIR/packaging/before-remove.sh"' in (ROOT / name).read_text()


def test_a_second_uninstall_request_while_asking_opens_no_second_question(monkeypatch):
    """Clicking Uninstall TuxTalk... again while the question is up (or
    tuxtalk --uninstall beside it) once stacked a second question inside
    the first one's dialog loop, and neither could close."""
    import types
    from tuxtalk.tray import tray as tray_mod
    t = types.SimpleNamespace(_uninstalling=False, _quitting=False, _stop_taking_actions=None,
                              _resume_after_uninstall=None, _shut_down_for_uninstall=None,
                              _preferences_open=None, _leave_main_loop=lambda: None)
    asked = []

    def run(tray):
        asked.append(1)
        tray_mod.DictationTray.uninstall(t)      # the second request, from inside the first
        return False
    monkeypatch.setattr(uninstall, "run", run)
    tray_mod.DictationTray.uninstall(t)
    assert asked == [1]
    assert t._uninstalling is False              # and the next request is asked again


def test_logging_after_the_settings_folder_is_deleted_neither_fails_nor_recreates_it(tmp_path):
    """Uninstalling with the settings deletes the log's folder; the next log
    line crashed the uninstall before its closing message (VM test,
    2026-10-20). Run apart, so this process's own logging is untouched."""
    import sys
    log_dir = tmp_path / "config"
    script = (
        "import logging, shutil\n"
        "from tuxtalk.logger import setup_logger, stop_file_logging\n"
        "log = setup_logger('tuxtalk.anything')\n"
        "log.info('before')\n"
        "stop_file_logging()\n"
        f"shutil.rmtree({str(log_dir)!r})\n"
        "log.info('after')\n"
        "setup_logger('tuxtalk.later').info('a logger set up afterwards')\n"
        "logging.getLogger('tuxtalk').warning('the package logger')\n")
    ran = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                         env={**os.environ, "TUXTALK_LOG_DIR": str(log_dir)})
    assert ran.returncode == 0, ran.stderr
    assert not log_dir.exists()


def test_in_the_development_version_the_button_only_explains(monkeypatch):
    """Ron sees the button in his dev copy too; pressing it there must never
    take away the hotkey helper and models his dev copy runs on."""
    told = []
    monkeypatch.setattr(uninstall.installation, "get_install_type", lambda: "dev")
    monkeypatch.setattr(uninstall, "_tell", lambda *a, **k: told.append(a[1]))
    monkeypatch.setattr(uninstall, "find", lambda *a, **k: pytest.fail("looked for things to remove"))
    assert uninstall.run() is False
    assert told == ["Not for this copy of TuxTalk"]


def test_a_tuxtalk_that_cant_uninstall_says_so():
    """The dictation service stands in for a crashed tray but can't
    uninstall: it used to accept the call and do nothing, and Preferences and
    tuxtalk --uninstall took that as done (review of 0.17)."""
    import types
    import dbus
    from tuxtalk.tray.dbus_service import TuxTalkDBusService
    svc = TuxTalkDBusService.__new__(TuxTalkDBusService)
    svc.app = types.SimpleNamespace()
    with pytest.raises(dbus.exceptions.DBusException) as refused:
        svc.Uninstall()
    assert refused.value.get_dbus_name() == "org.freedesktop.DBus.Error.UnknownMethod"


def test_the_command_line_uninstalls_itself_when_the_running_one_cant(monkeypatch, tmp_path):
    from tuxtalk import single_instance
    from tuxtalk.tray import instance as tray_instance
    monkeypatch.setattr(single_instance, "runtime_dir", lambda: str(tmp_path))
    monkeypatch.setattr(control, "open_in_running", lambda name, tray_starting: False)
    ran = []
    monkeypatch.setattr(uninstall, "run", lambda: ran.append(1) or True)
    with pytest.raises(SystemExit) as finished:
        tray_instance.open_from_command_line("uninstall")
    assert ran == [1] and finished.value.code == 0


def test_work_done_while_the_window_waits_gives_back_its_result_or_its_error():
    """The uninstall's slow steps run off GTK's thread: their result comes
    back, and an error they raise reaches the caller rather than vanishing."""
    assert uninstall._wait_for(lambda: 42) == 42

    def fails():
        time.sleep(0.05)
        raise PermissionError("not allowed")
    with pytest.raises(PermissionError):
        uninstall._wait_for(fails)


def test_dictated_text_in_the_runtime_folder_goes_and_the_locks_stay(home, monkeypatch):
    """Fix a Word's hand-over file has a name of its own each time
    (tuxtalk-fix-word-<random>.json): the uninstall looked for one fixed
    name and left it. A lock file is shared with a copy still running."""
    from tuxtalk.commands import voice_commands
    run = home.parent / "run"
    run.mkdir(mode=0o700)
    (run / "talktype-history.json").write_text("[]")
    (run / ".talktype-history-ab12cd_9").write_text("[]")      # a save killed part-way
    (run / "talktype.lock").write_text("")
    # Not TuxTalk's: another program's file and folder with lookalike names.
    (run / ".talktype-history-My-Notes").write_text("mine")
    (run / ".talktype-history-ab12cd_8").mkdir()
    (run / ".talktype-history-ab12cd_8" / "kept.txt").write_text("mine")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    hand_over = voice_commands._hand_over(" some words ", ("org.kde.kwrite", None))
    plan = _find(home)
    assert sorted(p.name for p in plan.runtime) == sorted(
        ["talktype-history.json", ".talktype-history-ab12cd_9", os.path.basename(hand_over)])
    uninstall.remove_files(plan, delete_personal=False, delete_shared=False)
    assert sorted(p.name for p in run.iterdir()) == [
        ".talktype-history-My-Notes", ".talktype-history-ab12cd_8", "talktype.lock"]
    assert (run / ".talktype-history-ab12cd_8" / "kept.txt").exists()


@pytest.mark.parametrize("linked", [False, True], ids=["its folder", "a folder linked there"])
def test_recordings_kept_to_be_heard_again_go_too(home, monkeypatch, linked):
    """What the speech engine failed on, kept for Recent Dictations
    (failed_dictations): what was said, like the list itself. Only those: a
    file of the user's put there stays, and a folder of theirs linked in its
    place isn't looked in, whatever its files are called."""
    from tuxtalk.service import failed_dictations
    run = home.parent / "run"
    run.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    folder = run / failed_dictations.FOLDER_NAME
    if linked:
        (home / "elsewhere").mkdir(mode=0o700)
        folder.symlink_to(home / "elsewhere")
        (folder / "1-0-en.f32").write_bytes(b"\0" * 64)
    else:
        assert failed_dictations.keep(b"\0" * 64, "en")
    (folder / "notes.txt").write_text("mine")
    plan = _find(home)
    assert len(plan.runtime) == (0 if linked else 1)
    uninstall.remove_files(plan, delete_personal=False, delete_shared=False)
    assert sorted(p.name for p in folder.iterdir()) == (
        ["1-0-en.f32", "notes.txt"] if linked else ["notes.txt"])


# Run in a fresh Python: everything after the root step, with every TuxTalk
# module that isn't loaded yet unimportable, as after the package is removed.
_AFTER_THE_PACKAGE_IS_GONE = """
import sys
from pathlib import Path
import tuxtalk.install.uninstall as uninstall

class Gone:
    missed = []
    def find_spec(self, name, path=None, target=None):
        if name.startswith("tuxtalk.") and name not in sys.modules:
            self.missed.append(name)
            raise ImportError(name + " (the package is gone)")

sys.meta_path.insert(0, Gone())
plan = uninstall.find(Path.home(), "system")
uninstall.undo_desktop_changes(plan)
uninstall.stop_file_logging()
uninstall.remove_files(plan, True, False)
uninstall._refresh_menus()
import tuxtalk.apps.app_launcher  # as the closing message's links (web_links.open_web_page)
print(",".join(Gone.missed))
"""


def test_nothing_is_imported_after_the_package_is_removed(tmp_path):
    """A .deb, .rpm or pacman package's files are gone after the root step,
    so the rest of the uninstall must find every module it needs already
    loaded. On KDE it once needed dbus_calls then, and left TuxTalk's
    entries in KDE's Shortcuts settings ("couldn't remove everything")."""
    # The source folder by its full path: the child runs in tmp_path, where
    # the relative PYTHONPATH=src that CI uses would find nothing.
    # A runtime folder of its own: without one it falls back to the
    # session's /run/user/<uid> and deletes the real Recent Dictations.
    runtime = tmp_path / "run"
    runtime.mkdir(mode=0o700)
    env = {"HOME": str(tmp_path), "XDG_RUNTIME_DIR": str(runtime), "PATH": os.environ["PATH"],
           "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), os.environ.get("PYTHONPATH", "")]),
           "XDG_CURRENT_DESKTOP": "KDE", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}
    ran = subprocess.run([sys.executable, "-c", _AFTER_THE_PACKAGE_IS_GONE], env=env,
                         capture_output=True, text=True, timeout=60, cwd=tmp_path)
    assert ran.returncode == 0, ran.stderr
    assert ran.stdout.strip().splitlines()[-1:] in ([], [""]), ran.stdout


def test_the_question_measures_the_downloads_off_the_trays_thread(home, monkeypatch):
    """The tray froze for as long as walking the venv and the models cache
    took, before the question even showed."""
    import threading
    from gi.repository import Gtk
    measured_on = []

    def disk_size(paths):
        measured_on.append(threading.current_thread() is threading.main_thread())
        return 0
    monkeypatch.setattr(uninstall, "disk_size", disk_size)
    monkeypatch.setattr(Gtk.Dialog, "run", lambda dialog: Gtk.ResponseType.CANCEL)
    assert uninstall._ask(_find(home)) is None
    assert measured_on and not any(measured_on)
