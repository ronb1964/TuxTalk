"""Which microphone to record from: the one named in Preferences, or the
desktop's default as PipeWire (or PulseAudio) reports it, followed as the
desktop switches it. PortAudio's own
"default" can't be trusted for that: on PipeWire it is a virtual
128-channel device that can record clipped noise instead of the microphone.
"""
import re
from pathlib import Path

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
# The sound server's own devices in PortAudio's list, which record from the
# default source, shared with other programs.
_SOUND_SERVER = ("pipewire", "pulse")
# A sound card's device in PortAudio's ALSA names: "C615: USB Audio (hw:2,0)".
_CARD_DEVICE = re.compile(r"\(hw:(\d+),(\d+)\)")
# The process that has a sound card's stream open, in its /proc/asound status.
_OWNER = re.compile(r"^owner_pid\s*:\s*(\d+)", re.MULTILINE)
_PROC = Path("/proc")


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


def _listed_names(source) -> list[str]:
    """The names PortAudio may list a default_source() answer under."""
    return [value for key, value in source or () if key in _LISTED_NAMES and value]


def _default_source_device(devices, source_names) -> int | None:
    """The microphone PortAudio lists under one of the default source's
    names, trying them in wpctl's order."""
    for source in source_names:
        for i, d in _inputs(devices):
            if _is_microphone(d) and source.lower() in d.get("name", "").lower():
                return i
    return None


def _sound_server_device(devices) -> int | None:
    """PortAudio's "pipewire" or "pulse" device, which records from whatever
    the default source is."""
    return next((i for i, d in _inputs(devices)
                 if d.get("name", "").lower() in _SOUND_SERVER), None)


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
    if devices is None:
        return None
    found = _named_device(devices, mic_substring)
    # PortAudio lists no sound card input another program holds while it
    # starts up, as none that's unplugged.
    if found is None:
        logger.warning(f"No input is named {mic_substring!r} (unplugged, or another program "
                       "has it): recording from the default")
    else:
        logger.info(f"Microphone {mic_substring!r}: [{found}] {devices[found]['name']}")
    return found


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
    names = _listed_names(source)
    found = _default_source_device(devices, names)
    if found is not None:
        logger.info(f"Auto-detected mic: [{found}] {devices[found]['name']}"
                    " (via PipeWire default source)")
    elif names and (found := _sound_server_device(devices)) is not None:
        # PortAudio lists only hardware under its own name, so a virtual
        # default (noise suppression, a remapped source) is reached this way;
        # a raw sound card would bypass it.
        logger.info(f"Auto-detected mic: [{found}] {devices[found]['name']}"
                    f" (the default source {names[0]!r} is not a hardware device)")
    if found is None and source is None:
        found = _pulseaudio_default_device(devices)
    if found is None:
        found = _hardware_mic(devices)
    return found


def shared_route(device_idx) -> int | None:
    """The sound server's device to record microphone *device_idx* by while
    another program has it, or None. A sound card's input that PortAudio
    opens directly (hw:, on Arch, whose PortAudio lists no PipeWire devices)
    takes one program at a time, PipeWire included. PipeWire's own device
    shares it but records the default source, so it stands in for that one
    alone, and only while PipeWire is what has the card: one another program
    has itself PipeWire can't open either, and a stream from its device sends
    nothing and hangs when stopped."""
    devices = _sound_devices()
    # On System Default its own device records just what was asked for,
    # whichever input of a card the default's name picked.
    on_default = _system_default_mic is not None and _system_default_mic[1] == device_idx
    if devices is None or device_idx is None or not (
            on_default or _is_default_source(devices, device_idx, default_source())):
        return None
    if not _pipewire_has(devices[device_idx].get("name", "")):
        return None
    return _sound_server_device(devices)


def _is_default_source(devices, idx, source) -> bool:
    """Whether input *idx* records the default source *source* (a
    default_source() answer): by its sound card and the card's device where
    wpctl names them, as a PortAudio that lists PipeWire's devices too (the
    AppImage's) matches the default's names to PipeWire's device for the
    card first, and one card can have two inputs (a laptop's headset jack
    and its microphones: where wpctl names no device, _named_alone); else
    by name."""
    properties = dict(source or ())
    card, device = properties.get("api.alsa.pcm.card"), properties.get("alsa.device")
    found = _CARD_DEVICE.search(devices[idx].get("name", ""))
    if card is not None and found is not None:
        if device is not None or found[1] != card:
            return (found[1], found[2]) == (card, device)
        return _named_alone(devices, idx, card, _listed_names(source))
    names = _listed_names(source)
    return bool(names) and _default_source_device(devices, names) == idx


def _named_alone(devices, idx, card: str, names) -> bool:
    """Whether input *idx* is sound card *card*'s only input, or the one
    every name of *names* that fits a single input of it fits."""
    card_inputs = [(i, d.get("name", "").lower()) for i, d in _inputs(devices)
                   if (m := _CARD_DEVICE.search(d.get("name", ""))) and m[1] == card]
    if len(card_inputs) == 1:
        return True
    fits = [[i for i, n in card_inputs if name.lower() in n] for name in names]
    return {hit[0] for hit in fits if len(hit) == 1} == {idx}


def _pipewire_has(device_name: str) -> bool:
    """Whether PipeWire has the sound card input named in *device_name*
    ("…(hw:2,0)") open, by the owner the kernel gives each of its streams."""
    card_device = _CARD_DEVICE.search(device_name)
    if card_device is None:
        return False
    streams = _PROC / "asound/card{}/pcm{}c".format(*card_device.groups())
    for status in streams.glob("sub*/status"):
        try:
            owner = _OWNER.search(status.read_text())
            if owner and (_PROC / owner[1] / "comm").read_text().strip() == "pipewire":
                return True
        except OSError as e:        # the stream closed, or its owner quit, meanwhile
            logger.info(f"Could not tell who has {device_name}: {e}")
    return False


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
