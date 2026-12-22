"""Running PipeWire's wpctl and PulseAudio's pactl: volumes for the
microphone's (mic_volume) and the output's (sound_control), and the
sources microphones and mic_volume list."""
import re
import subprocess

from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

# wpctl get-volume: "Volume: 0.90", or "Volume: 0.90 [MUTED]".
WPCTL_VOLUME = re.compile(r"Volume:\s*([\d.]+)")
# pactl get-source-volume and get-sink-volume: "Volume: mono: 43423 /  66% / -10.73 dB".
PACTL_PERCENT = re.compile(r"/\s*(\d+)%\s*/")


def run_sound_tool(cmd):
    """*cmd*'s (wpctl's or pactl's) output, or None when it isn't installed,
    fails or takes over two seconds. A failure is logged with why, so a mic
    chosen by a fallback leaves a reason in the log; a tool that isn't
    installed (that sound server isn't running here) isn't."""
    try:
        # errors="replace": a device name in another encoding is still a name.
        result = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=2)
    except FileNotFoundError:
        return None             # not installed here; the other tool may be
    except (OSError, subprocess.SubprocessError) as e:
        logger.warning(f"{' '.join(cmd)} failed: {e}")
        return None
    if result.returncode != 0:
        logger.warning(f"{' '.join(cmd)} failed with exit code {result.returncode}: "
                       f"{result.stderr.strip()[:200]}")
        return None
    return result.stdout


def read_percent(cmd) -> int | None:
    """The volume in percent that *cmd* (wpctl get-volume, or pactl's
    get-sink-volume or get-source-volume) prints; None when it can't tell."""
    out = run_sound_tool(cmd)
    if cmd[0] == "wpctl":
        found = out and WPCTL_VOLUME.search(out)
        return round(float(found.group(1)) * 100) if found else None
    found = out and PACTL_PERCENT.search(out)
    return int(found.group(1)) if found else None


def volume_value(tool: str, percent: int) -> str:
    """*percent* as *tool*'s set-volume takes it: wpctl a fraction, pactl a percentage."""
    return f"{percent / 100:.2f}" if tool == "wpctl" else f"{percent}%"
