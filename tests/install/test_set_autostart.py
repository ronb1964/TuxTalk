"""set_autostart writes an autostart .desktop that relaunches via the wrapper.

Onboarding and Preferences both call this. The enabled file must carry the real
launch command (the env-setting wrapper, not bare Python) and be marked as an
enabled autostart entry; disabling must write a Hidden=true stub rather than
leaving a live entry behind.
"""
import os
from pathlib import Path

import pytest

from tuxtalk.install import autostart


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    path = tmp_path / "autostart" / "talktype.desktop"
    monkeypatch.setattr(autostart, "_autostart_desktop_path", lambda: str(path))
    monkeypatch.setattr(autostart, "get_launch_command", lambda *a, **k: "/usr/bin/talktype")
    monkeypatch.setattr(autostart, "get_icon_path", lambda: "/icons/talktype.svg")
    return path


def test_enable_writes_wrapper_launch_command(desktop):
    assert autostart.set_autostart(True) is True
    text = desktop.read_text()
    assert "Exec=/usr/bin/talktype" in text
    assert "X-GNOME-Autostart-enabled=true" in text
    assert "Hidden=true" not in text
    # Must NOT be the bare-Python line that fails at login.
    assert "python3 -m tuxtalk.tray" not in text


def test_disable_writes_hidden_stub(desktop):
    autostart.set_autostart(True)
    assert autostart.set_autostart(False) is True
    text = desktop.read_text()
    assert "Hidden=true" in text
    assert "Exec=/usr/bin/talktype" not in text


def test_enable_creates_missing_directory(desktop):
    # Parent dir does not exist yet; set_autostart must create it.
    assert not desktop.parent.exists()
    assert autostart.set_autostart(True) is True
    assert desktop.exists()


def test_start_at_login_goes_where_the_desktop_looks_for_it(monkeypatch, tmp_path):
    """Desktops start what's in XDG_CONFIG_HOME's autostart folder when it's
    set: an entry in ~/.config/autostart never started TuxTalk at login."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "dotfiles"))
    path = autostart._autostart_desktop_path()
    assert path.startswith(str(tmp_path / "dotfiles" / "autostart") + "/")


def test_a_relative_config_folder_is_ignored_as_the_xdg_rules_say(monkeypatch, tmp_path):
    """XDG_CONFIG_HOME=dotfiles exported in a terminal, and TuxTalk started
    from there, wrote the entry under that terminal's folder."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", "dotfiles")
    path = autostart._autostart_desktop_path()
    assert path.startswith(os.path.expanduser("~/.config/autostart/"))


@pytest.fixture
def moved_config(monkeypatch, tmp_path):
    """A home whose config folder XDG_CONFIG_HOME moved, and the entry an
    older TuxTalk wrote to ~/.config/autostart there, where no desktop
    reads it. Returns (that entry, where the desktop looks)."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "dotfiles"))
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    looked_at = autostart._autostart_desktop_path()
    old = tmp_path / "home/.config/autostart" / looked_at.rsplit("/", 1)[1]
    old.parent.mkdir(parents=True)
    old.write_text("[Desktop Entry]\nExec=/usr/bin/tuxtalk\n")
    return old, Path(looked_at)


def test_an_older_entry_moves_to_where_the_desktop_looks(moved_config):
    """Start at login ticked in an older version, with the config folder
    moved, never started TuxTalk; at the next start its entry is moved."""
    old, looked_at = moved_config
    assert autostart.move_entry_to_config_home() is True
    assert looked_at.read_text() == "[Desktop Entry]\nExec=/usr/bin/tuxtalk\n"
    assert not old.exists()


def test_an_older_entry_that_is_a_relative_link_moves_as_its_words(moved_config, tmp_path):
    """A link's relative target names another file from the new folder:
    the entry it points to is written there instead."""
    old, looked_at = moved_config
    target = tmp_path / "home/.config/launchers/tuxtalk.desktop"
    target.parent.mkdir(parents=True)
    old.rename(target)
    old.symlink_to("../launchers/tuxtalk.desktop")
    assert autostart.move_entry_to_config_home() is True
    assert not looked_at.is_symlink()
    assert looked_at.read_text() == "[Desktop Entry]\nExec=/usr/bin/tuxtalk\n"


def test_a_move_cut_short_leaves_the_older_entry_to_try_again(moved_config, monkeypatch):
    """A full disk, say: nothing half-written where the desktop looks, which
    would stop the next start from moving the entry."""
    old, looked_at = moved_config

    def disk_full(*args, **kwargs):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(autostart.config, "write_text_atomic", disk_full)
    assert autostart.move_entry_to_config_home() is False
    assert not looked_at.exists() and old.exists()


def test_an_entry_already_where_the_desktop_looks_is_kept(moved_config):
    old, looked_at = moved_config
    looked_at.parent.mkdir(parents=True)
    looked_at.write_text("[Desktop Entry]\nHidden=true\n")
    assert autostart.move_entry_to_config_home() is False
    assert looked_at.read_text() == "[Desktop Entry]\nHidden=true\n" and old.exists()


def _icons(monkeypatch, tmp_path, appimage_files):
    """app_icon's list on a computer where the running AppImage's files come
    first, then a system-wide place without the icon, then the one first run
    put in the user's icon folder. Returns that last one."""
    from tuxtalk.ui import app_icon
    user_icon = tmp_path / "home/.local/share/icons/hicolor/256x256/apps/tuxtalk.png"
    user_icon.parent.mkdir(parents=True)
    user_icon.write_bytes(b"png")
    for path in appimage_files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("<svg/>")
    monkeypatch.setattr(app_icon, "icon_files", lambda: [
        *map(str, appimage_files), str(tmp_path / "usr/share/pixmaps/tuxtalk.png"),
        str(user_icon)])
    return str(user_icon)


def test_an_appimage_entry_gets_tuxtalks_icon_not_a_microphone(tmp_path, monkeypatch):
    """The AppImage's own files vanish when it exits, so an entry naming them
    (or none, the microphone) has no TuxTalk icon at login; first run puts
    TuxTalk's icon in the user's icon folder, which the entry can name."""
    mount = tmp_path / ".mount_TuxTalkAb12"           # the running AppImage's files
    user_icon = _icons(monkeypatch, tmp_path, [mount / "io.github.ronb1964.TuxTalk.png"])
    assert autostart.get_icon_path() == user_icon


def test_an_extracted_appimage_s_own_icon_isnt_named_either(tmp_path, monkeypatch):
    """Run with extract-and-run, the AppImage's files are in a folder that's
    deleted at exit: only /.mount_ was skipped."""
    extracted = tmp_path / "appimage_extracted_ab12" / "squashfs-root"
    user_icon = _icons(monkeypatch, tmp_path, [extracted / "io.github.ronb1964.TuxTalk.png"])
    monkeypatch.setenv("APPDIR", str(extracted))
    monkeypatch.setattr(autostart.installation, "get_running_appimage_path",
                        lambda: str(tmp_path / "TuxTalk.AppImage"))
    assert autostart.get_icon_path() == user_icon


def test_the_flatpaks_own_icon_isnt_named(tmp_path, monkeypatch):
    """/app is inside the Flatpak: the desktop reading the entry can't see it."""
    from tuxtalk.ui import app_icon
    monkeypatch.setattr(app_icon, "icon_files", lambda: ["/app/share/icons/tuxtalk.svg"])
    monkeypatch.setattr(autostart.os.path, "isfile", lambda p: True)
    assert autostart.get_icon_path() == "audio-input-microphone"


def test_the_icon_lookup_only_looks(tmp_path, monkeypatch):
    """Preferences sets start at login on its window's thread; installing the
    icon there refreshes icon caches, which can freeze it for seconds."""
    from tuxtalk.install import desktop_launcher
    monkeypatch.setattr(desktop_launcher, "install_app_icon",
                        lambda: pytest.fail("installed the icon"))
    monkeypatch.setattr(autostart.os.path, "isfile", lambda p: False)
    assert autostart.get_icon_path() == "audio-input-microphone"


def test_a_full_disk_leaves_the_login_entry_as_it_was(desktop, monkeypatch):
    """Written in place, the entry was emptied first, and TuxTalk silently
    stopped starting at login."""
    import builtins
    import os
    autostart.set_autostart(True)
    before = desktop.read_text()

    class Full:
        """A file on a full disk: opening works, writing doesn't."""
        def __init__(self, f):
            self.f = f

        def write(self, _text):
            raise OSError(28, "No space left on device")

        def __getattr__(self, name):
            return getattr(self.f, name)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.f.close()

    def full(opener):
        def opened(*args, **kwargs):
            f = opener(*args, **kwargs)
            return Full(f) if "w" in str(args[1:2] or kwargs.get("mode", "")) else f
        return opened
    monkeypatch.setattr(builtins, "open", full(builtins.open))
    monkeypatch.setattr(os, "fdopen", full(os.fdopen))
    assert autostart.set_autostart(False) is False
    monkeypatch.undo()
    assert desktop.read_text() == before
