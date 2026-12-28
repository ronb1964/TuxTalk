"""Automatic updates, Preferences → System's "Install updates automatically":
whether this install can have them, whether they're on, and which version
was tried. The tray does the updating (tray/self_update.py). The reasons are
in docs/design/automatic-updates.md.

Two kinds can: an AppImage, a file of the user's own, which TuxTalk replaces
itself, and an .rpm where dnf updates it (dnf_updates.py). Any other package
goes in as root, with the password each time."""
from tuxtalk import __version__
from tuxtalk.config import ConfigNotLoadedError, load_config, save_changes
from tuxtalk.install import appimg, dnf_updates, installation
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)


def possible() -> bool:
    """Whether this TuxTalk's updates could install by themselves. appimg
    updates the AppImage it installed itself."""
    return dnf_updates.possible() or (installation.get_install_type() == "appimage"
                                      and not appimg.running_entry())


def chosen(auto_check: bool, auto_install: bool) -> bool:
    """Whether the settings *auto_check* and *auto_install* turn them on
    here: a backup from an AppImage doesn't for a .deb. For dnf's the timer
    says so, not the settings."""
    if dnf_updates.possible():
        return dnf_updates.is_on()
    return auto_check and auto_install and possible()


def is_on() -> bool:
    """Whether they're on now, by the saved settings or dnf's timer."""
    config = load_config()
    return chosen(config.auto_check_updates, config.auto_install_updates)


def _note(**change) -> bool:
    """Save a note on an update; False when it couldn't be."""
    try:
        save_changes(**change)
    except (ConfigNotLoadedError, OSError) as e:
        logger.warning(f"Could not note the automatic update: {e}")
        return False
    return True


def note_tried(version: str) -> bool:
    """Remember that *version* was tried by itself, for good: one that
    doesn't arrive or doesn't start, or an older copy of TuxTalk started
    again after it, would otherwise fetch it every day. The next daily check
    asks about it instead."""
    return _note(auto_update_tried=version)


def note_told() -> bool:
    """Remember that the user has heard how the version tried last went, so
    that it isn't said to have gone in by itself later."""
    return _note(auto_update_told=load_config().auto_update_tried)


def just_went_in() -> bool:
    """Whether the TuxTalk running came by an automatic update nobody has
    heard of yet; true once."""
    config = load_config()
    return (config.auto_update_tried == __version__ != config.auto_update_told
            and note_told())
