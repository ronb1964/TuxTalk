"""Files TuxTalk writes and reads back are UTF-8 whatever the locale's
encoding: under a Latin-1 or ASCII locale, a snippet with "Grüße" or a home
folder with an accent once read back damaged, or failed to save at all."""
import builtins
import os

import pytest

from tuxtalk.install import autostart, desktop_launcher
from tuxtalk import config, settings_backup

WORD = "Grüße"


def ascii_locale(monkeypatch, module):
    """Make *module*'s open() use ASCII when no encoding is given, as Python
    does under an ASCII locale."""
    def open_(file, mode="r", *args, **kwargs):
        if "b" not in mode and "encoding" not in kwargs and len(args) < 2:
            kwargs["encoding"] = "ascii"
        return builtins.open(file, mode, *args, **kwargs)
    monkeypatch.setattr(module, "open", open_, raising=False)


def test_a_snippet_with_an_accent_reads_back_on_the_appimages_python(tmp_path, monkeypatch):
    """Python 3.10 has no tomllib: the toml fallback read the file in the
    locale's encoding, though it was saved in UTF-8."""
    import toml
    monkeypatch.setattr(config, "_USE_TOMLLIB", False)
    monkeypatch.setattr(config, "tomllib", toml)
    ascii_locale(monkeypatch, config)
    path = str(tmp_path / "custom_commands.toml")
    config.write_text_atomic(path, f'[commands]\n"greet" = "{WORD}"\n', keep_backup=False)
    assert config.load_toml_file(path) == {"commands": {"greet": WORD}}


def test_a_backup_folder_with_an_accent_is_remembered(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "cfg" / "config.toml"))
    ascii_locale(monkeypatch, settings_backup)
    folder = tmp_path / WORD
    folder.mkdir()
    settings_backup.set_backup_folder(str(folder))
    assert settings_backup.backup_folder() == str(folder)


def test_a_menu_launcher_in_a_folder_with_an_accent_is_found(tmp_path, monkeypatch):
    path = str(tmp_path / "tuxtalk.desktop")
    monkeypatch.setattr(desktop_launcher, "DESKTOP_FILE_PATH", path)
    ascii_locale(monkeypatch, desktop_launcher)
    config.write_text_atomic(path, f"[Desktop Entry]\nName=TuxTalk\nExec=/home/{WORD}/tuxtalk\n",
                             keep_backup=False)
    assert desktop_launcher.desktop_launcher_exists()


def test_a_login_entry_in_a_folder_with_an_accent_is_seen(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    ascii_locale(monkeypatch, autostart)
    os.makedirs(tmp_path / ".config" / "autostart")
    config.write_text_atomic(autostart._autostart_desktop_path(),
                             f"[Desktop Entry]\nExec=/home/{WORD}/tuxtalk\n", keep_backup=False)
    assert autostart.enabled_entry_exists()


@pytest.mark.parametrize("module", [config, settings_backup, desktop_launcher, autostart])
def test_the_stand_in_locale_really_refuses_an_accent(tmp_path, monkeypatch, module):
    """Without this the tests above would pass on a UTF-8 desktop whatever
    the code did."""
    ascii_locale(monkeypatch, module)
    with pytest.raises(UnicodeEncodeError), module.open(tmp_path / "x", "w") as f:
        f.write(WORD)
