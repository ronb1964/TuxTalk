"""Where TuxTalk keeps its settings and data: ~/.config/tuxtalk and
~/.local/share/TuxTalk, with -dev for the dev version. Apart from config.py,
which logs through logger.py, so the log can find the settings folder too.
Not the desktop's own folders (desktop/detect.py config_home and
data_home), which differ inside a Flatpak and follow XDG_CONFIG_HOME."""
import os

# The dev version keeps its own, so the two never mix.
DEV_MODE = os.environ.get("DEV_MODE") == "1"
CONFIG_DIR = "tuxtalk-dev" if DEV_MODE else "tuxtalk"
DATA_DIR = "TuxTalk-dev" if DEV_MODE else "TuxTalk"


def app_config_home():
    """Base config dir. Inside a Flatpak use the private per-app XDG_CONFIG_HOME
    so the app never adopts a HOST install's config when the user has granted
    --filesystem=home (e.g. a global override for GTK theming). Elsewhere it is
    ~/.config."""
    if os.environ.get("FLATPAK_ID"):
        return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.expanduser("~/.config")


def app_data_home():
    """Base data dir. Private per-app XDG_DATA_HOME inside a Flatpak (same reason
    as app_config_home); ~/.local/share elsewhere."""
    if os.environ.get("FLATPAK_ID"):
        return os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.expanduser("~/.local/share")


def settings_folder() -> str:
    """The folder config.toml and the log are in."""
    return os.path.join(app_config_home(), CONFIG_DIR)
