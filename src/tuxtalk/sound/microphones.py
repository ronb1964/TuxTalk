"""Which microphone to record from: the one named in Preferences, or the
desktop's default as PipeWire (or PulseAudio) reports it, followed as the
desktop switches it. PortAudio's own
"default" can't be trusted for that: on PipeWire it is a virtual
128-channel device that can record clipped noise instead of the microphone.
"""
import re

from tuxtalk.logger import setup_logger
from tuxtalk.sound.mic_volume import list_sources
from tuxtalk.sound.tools import run_sound_tool

logger = setup_logger(__name__)

# The default source's names that PortAudio lists its devices by.
_LISTED_NAMES = ("node.nick", "node.description")
# A device with more inputs than this is a virtual mixer, not a microphone.
_MAX_MIC_CHANNELS = 10
# Not microphones: monitors of outputs, and the sound server's own wrappers.
_NOT_HARDWARE = ("monitor", "default", "pipewire", "sysdefault", "spdif")


def default_source() -> list[tuple[str, str]] | None:
    """The default source's properties as `wpctl inspect` lists them, in its
    order, or None without PipeWire (no wpctl) or when it doesn't answer.
    One call: source_name and default_microphone both read its answer."""
    output = run_sound_tool(["wpctl", "inspect", "@DEFAULT_SOURCE@"])
    if output is None:
        return None
    properties = []
    for line in output.splitlines():
        key, sep, value = line.strip().lstrip("*").partition("=")
        if sep:
            properties.append((key.strip(), value.strip().strip('"').strip()))
    return properties


def source_name(source) -> str | None:
    """PipeWire's unique node name for a default_source() answer, or None.

    Used to notice the desktop switching its default input (GNOME Quick
    Settings, KDE's volume applet). None when wpctl is missing or fails, so a
    system without PipeWire never looks like a switch.
    """
    for key, value in source or ():
        if key == "node.name":
            return value or None
    return None


def _inputs(devices):
    """(index, device) for each device that records, in PortAudio's order."""
    return [(i, d) for i, d in enumerate(devices) if d.get("max_input_channels", 0) > 0]


def _is_microphone(device) -> bool:
    return device.get("max_input_channels", 0) < _MAX_MIC_CHANNELS


def _named_device(devices, name: str) -> int | None:
    """The first input whose name holds *name*, or None (unplugged, say)."""
    name = name.lower()
    return next((i for i, d in _inputs(devices) if name in d.get("name", "").lower()), None)


def _default_source_device(devices, source_names) -> int | None:
    """The microphone PortAudio lists under one of the default source's
    names, trying them in wpctl's order."""
    for source in source_names:
        for i, d in _inputs(devices):
            if _is_microphone(d) and source.lower() in d.get("name", "").lower():
                logger.info(f"Auto-detected mic: [{i}] {d['name']} (via PipeWire default source)")
                return i
    return None


def _sound_server_device(devices, source: str) -> int | None:
    """PortAudio's "pipewire" or "pulse" device, which records from whatever
    the default source is. PortAudio lists only hardware under its own name,
    so a virtual default (noise suppression, a remapped source) is reached
    this way; a raw sound card would bypass it."""
    for i, d in _inputs(devices):
        if d.get("name", "").lower() in ("pipewire", "pulse"):
            logger.info(f"Auto-detected mic: [{i}] {d['name']}"
                        f" (the default source {source!r} is not a hardware device)")
            return i
    return None


def _pulseaudio_default_device(devices) -> int | None:
    """Without PipeWire (PulseAudio: Mint 21, Ubuntu 22.04): the input
    PulseAudio's default source records from, found by the ALSA card and
    device numbers pactl gives it, which PortAudio's name carries ("(hw:0,0)").
    The hardware device itself, never PortAudio's "pulse" device: PortAudio
    through the ALSA pulse plugin broke the beeps on real PulseAudio. None
    when pactl can't say, or the default is no sound card's input (a virtual
    source, or the monitor of an output, which shares its card's numbers)."""
    name = (run_sound_tool(["pactl", "get-default-source"]) or "").strip()
    if not name or name.endswith(".monitor"):
        return None
    source = next((s for s in list_sources() if s.get("name") == name), {})
    properties = source.get("properties", {})
    card = properties.get("alsa.card")
    if card is None or properties.get("device.class") == "monitor":
        return None
    device = properties.get("alsa.device")
    # The whole "(hw:3,1)": "(hw:3,1" alone is also the start of "(hw:3,10)".
    number = re.escape(str(device)) if device is not None else r"\d+"
    tag = re.compile(rf"\(hw:{re.escape(str(card))},{number}\)")
    for i, d in _inputs(devices):
        if tag.search(d.get("name", "")):
            logger.info(f"Auto-detected mic: [{i}] {d['name']} (PulseAudio's default source)")
            return i
    return None


def _hardware_mic(devices) -> int | None:
    """A real microphone when the default can't be found: a USB one (plugged
    in on purpose) before the built-in sound card."""
    mics = [(i, d) for i, d in _inputs(devices)
            if _is_microphone(d)
            and not any(s in d.get("name", "").lower() for s in _NOT_HARDWARE)]
    if not mics:
        return None
    usb = [(i, d) for i, d in mics if "usb" in d.get("name", "").lower()]
    chosen_i, chosen_d = (usb or mics)[0]
    logger.info(f"Auto-detected mic (hardware fallback): [{chosen_i}] {chosen_d['name']}")
    return chosen_i


def find_input_device(mic_substring: str | None) -> int | None:
    """The sounddevice index to record from, or None for sounddevice's own
    default.

    With *mic_substring* set, the first input whose name holds it. Without
    one, the desktop's default microphone (see default_microphone).
    """
    if not mic_substring:
        return default_microphone(default_source())
    devices = _sound_devices()
    return None if devices is None else _named_device(devices, mic_substring)


def default_microphone(source) -> int | None:
    """System Default: the sounddevice index to record from for the default
    source *source* (a default_source() answer, None without PipeWire).

    The default microphone as PipeWire names it, then the sound server's
    device for a virtual default; without PipeWire, the sound card
    PulseAudio's default source is on; then a hardware microphone. None for
    sounddevice's own default: PortAudio can't list its devices, or none
    records.
    """
    devices = _sound_devices()
    if devices is None:
        return None
    names = [value for key, value in source or () if key in _LISTED_NAMES and value]
    found = _default_source_device(devices, names)
    if found is None and names:
        found = _sound_server_device(devices, names[0])
    if found is None and source is None:
        found = _pulseaudio_default_device(devices)
    if found is None:
        found = _hardware_mic(devices)
    return found


def pick_input_device(mic_substring: str | None):
    """The device the service records from (find_input_device), the
    desktop's default kept with its name when no mic is named, so
    follow_system_default can notice the desktop switching it."""
    global _system_default_mic
    if mic_substring:
        _system_default_mic = None      # a mic chosen by name stays put
        return find_input_device(mic_substring)
    return _use_system_default(default_source())


# (PipeWire default source name, device index) while the mic is on System
# Default; None when a mic was chosen by name. See follow_system_default.
_system_default_mic = None


def _use_system_default(source):
    """The device for the default source *source* (one wpctl answer), kept
    with its name so follow_system_default can notice a switch."""
    global _system_default_mic
    idx = default_microphone(source)
    _system_default_mic = (source_name(source), idx)
    return idx


def follow_system_default(input_device_idx):
    """The device to record from, following a switched desktop default.

    The default mic is turned into a device number when it's resolved, so
    switching inputs in GNOME's Quick Settings or KDE's applet used to need a
    restart (issue #14). Asking PipeWire costs about a millisecond, so it's
    done on every recording, and devices are re-resolved only on a change,
    from the same answer. Anything that goes wrong keeps the device already
    in use.
    """
    tracked = _system_default_mic
    if tracked is None:
        return input_device_idx
    source = default_source()
    name = source_name(source)
    if name is None or name == tracked[0]:
        return tracked[1]
    try:
        idx = _use_system_default(source)
    except Exception as e:
        logger.warning(f"Could not follow the new default microphone {name!r}: {e}")
        return tracked[1]
    logger.info(f"The system's default microphone changed to {name!r} (device {idx})")
    return idx


def _sound_devices():
    """PortAudio's devices, or None when it can't list them."""
    try:
        import sounddevice as sd
        return sd.query_devices()
    except Exception as e:      # no PortAudio, or it can't list: sounddevice's default
        logger.warning(f"Could not list the sound devices: {e}")
        return None
