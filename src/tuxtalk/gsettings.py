"""Writing one of GNOME's settings through the gsettings command, for the
extension lists (gnome_extensions) and the window keybindings the hotkey
test clears (gnome_keybindings)."""
import subprocess

from .logger import setup_logger

logger = setup_logger(__name__)


def set_value(schema: str, key: str, value: str, timeout: float = 10) -> bool:
    """Write *value*, in GVariant's text form, to *schema*'s *key*. True when
    GNOME took it; a refusal (a key an administrator locked, one this GNOME
    hasn't got) is logged with GNOME's reason."""
    try:
        result = subprocess.run(["gsettings", "set", schema, key, value],
                                capture_output=True, text=True, errors="replace",
                                timeout=timeout)
    except (OSError, subprocess.SubprocessError) as e:
        logger.warning(f"Could not change GNOME's {key}: {e}")
        return False
    if result.returncode != 0:
        logger.warning(f"GNOME didn't take {key}: {result.stderr.strip()}")
    return result.returncode == 0
