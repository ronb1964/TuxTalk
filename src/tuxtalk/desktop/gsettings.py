"""Reading and writing GNOME's settings through the gsettings command: its
shortcuts (gnome_shortcuts) and IBus's, the extension lists
(gnome_extensions), the window keybindings the hotkey test clears
(gnome_keybindings) and the input sources (keyboard_layout)."""
import subprocess

from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

READ_TIMEOUT_S = 2


def output(*args: str, timeout: float = READ_TIMEOUT_S, errors: str = "replace") -> str:
    """What `gsettings` prints for *args*. Raises OSError or SubprocessError
    when it can't say (no gsettings, an unknown schema, too slow: a
    CalledProcessError carries gsettings' reason), and with errors="strict"
    UnicodeDecodeError for a value that couldn't be written back as it was."""
    return subprocess.run(["gsettings", *args], capture_output=True, text=True,
                          errors=errors, timeout=timeout, check=True).stdout


def read(*args: str) -> str:
    """What `gsettings` prints for *args*; "" when it can't say, logged."""
    try:
        return output(*args)
    except (OSError, subprocess.SubprocessError) as e:
        logger.info(f"gsettings {' '.join(args)} gave no answer: {e}")
        return ""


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
