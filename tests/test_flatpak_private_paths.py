"""Inside a Flatpak the app must use its private per-app XDG dirs, not the host's.

Flatpak keeps XDG_CONFIG_HOME / XDG_DATA_HOME pointed at the sandbox-private
~/.var/app/<id>/{config,data} even when the user has granted --filesystem=home
(a common global override for GTK theming). If the app used HOME-based
~/.config / ~/.local/share, that home grant would make it read the HOST install's
config (wrong model, `.first_run_done` already set so onboarding is skipped).
Gating on FLATPAK_ID keeps host/dev behavior byte-for-byte unchanged.
"""

from tuxtalk import config, config_folders


def test_data_home_is_xdg_inside_flatpak(monkeypatch, tmp_path):
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TalkType")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    assert config_folders.app_data_home() == str(tmp_path / "data")


def test_config_home_is_xdg_inside_flatpak(monkeypatch, tmp_path):
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TalkType")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    assert config_folders.app_config_home() == str(tmp_path / "config")


def test_get_data_dir_is_private_inside_flatpak(monkeypatch, tmp_path):
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TalkType")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    # DATA_DIR is "TuxTalk" outside DEV_MODE.
    assert config.get_data_dir() == str(tmp_path / "data" / config.DATA_DIR)


def test_host_paths_ignore_xdg_and_stay_historical(monkeypatch, tmp_path):
    """On host (no FLATPAK_ID) the paths must remain ~/.config and ~/.local/share
    verbatim — even if XDG_*_HOME is set — so existing installs never move."""
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdgcfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdgdata"))
    import os
    assert config_folders.app_config_home() == os.path.expanduser("~/.config")
    assert config_folders.app_data_home() == os.path.expanduser("~/.local/share")
    assert config.get_data_dir() == os.path.expanduser(f"~/.local/share/{config.DATA_DIR}")
