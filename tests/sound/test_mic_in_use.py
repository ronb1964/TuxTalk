"""A microphone another program is recording from (issue #84).

Arch's PortAudio lists no PipeWire devices, so TuxTalk opens the webcam's
sound card itself, which one program can have at a time. With a browser tab
recording from it through PipeWire, every dictation failed with "Device
unavailable" until TuxTalk was restarted. PipeWire's own device shares the
microphone, so the recording goes through it instead.
"""
import sys
import threading
import types

import pytest
import sounddevice as sd

from stand_ins import Microphone
from tuxtalk.service import recording
from tuxtalk.service import recording_state as rs
from tuxtalk.sound import mic_test, mic_volume, microphones

WEBCAM, BUILT_IN, PIPEWIRE = 0, 1, 2
DEVICES = [
    {"name": "HD Webcam C615: USB Audio (hw:2,0)", "max_input_channels": 1},
    {"name": "HDA Intel PCH: ALC892 Analog (hw:0,0)", "max_input_channels": 2},
    {"name": "pipewire", "max_input_channels": 64},
    {"name": "default", "max_input_channels": 64},
]


@pytest.fixture
def arch(monkeypatch, tmp_path):
    """The webcam as the desktop's default microphone, PortAudio listing its
    sound card and PipeWire's device, and the kernel's word on who has the
    webcam's card: set .holder to that program's name, or None."""
    monkeypatch.setitem(sys.modules, "sounddevice",
                        types.SimpleNamespace(query_devices=lambda: DEVICES))
    monkeypatch.setattr(mic_volume.subprocess, "run", lambda cmd, **kw: types.SimpleNamespace(
        returncode=0, stdout=' * node.description = "HD Webcam C615 Mono"\n'
                             ' * node.nick = "HD Webcam C615"\n'
                             ' * node.name = "alsa_input.usb-046d_C615"\n'))
    monkeypatch.setattr(microphones, "_PROC", tmp_path)
    monkeypatch.setattr(microphones, "_system_default_mic", None)
    state = types.SimpleNamespace(holder="pipewire")

    def hold(card_device="card2/pcm0c"):
        status = tmp_path / "asound" / card_device / "sub0" / "status"
        status.parent.mkdir(parents=True, exist_ok=True)
        if state.holder is None:
            status.write_text("closed\n")
            return
        status.write_text("state: RUNNING\nowner_pid   : 4417\ntrigger_time: 52454.6\n")
        (tmp_path / "4417").mkdir(exist_ok=True)
        (tmp_path / "4417" / "comm").write_text(state.holder + "\n")
    state.hold = hold
    return state


def test_a_microphone_pipewire_has_for_another_program_is_shared_through_pipewire(arch):
    arch.hold()
    assert microphones.shared_route(WEBCAM) == PIPEWIRE


def test_not_while_another_program_has_the_sound_card_itself(arch):
    """PipeWire can't open the card then either: its device would record
    nothing, and its stream hang when stopped."""
    arch.holder = "audacity"
    arch.hold()
    assert microphones.shared_route(WEBCAM) is None


def test_not_for_a_microphone_that_isnt_the_desktops_default(arch):
    """PipeWire's device records the default microphone, the webcam: a
    built-in one picked by name would be swapped for another."""
    arch.hold("card0/pcm0c")
    assert microphones.shared_route(BUILT_IN) is None


@pytest.fixture
def appimage(arch, monkeypatch):
    """The AppImage's PortAudio, which lists PipeWire's device for each
    source too, under its description, and wpctl naming the webcam's card."""
    listed = DEVICES + [{"name": "HD Webcam C615 Mono", "max_input_channels": 1}]
    monkeypatch.setitem(sys.modules, "sounddevice",
                        types.SimpleNamespace(query_devices=lambda: listed))
    monkeypatch.setattr(mic_volume.subprocess, "run", lambda cmd, **kw: types.SimpleNamespace(
        returncode=0, stdout=' * node.description = "HD Webcam C615 Mono"\n'
                             ' * node.nick = "HD Webcam C615"\n'
                             '   api.alsa.pcm.card = "2"\n'))
    return arch


def test_the_sound_card_picked_is_shared_where_portaudio_lists_pipewires_devices(appimage):
    """The KDE VM's break it check: the card's hw: entry, picked in the
    AppImage, failed with "Device unavailable", PipeWire's own entry for it
    having matched the default's name first."""
    appimage.hold()
    assert microphones.shared_route(WEBCAM) == PIPEWIRE


def test_another_card_than_the_defaults_isnt_shared_there_either(appimage):
    appimage.hold("card0/pcm0c")
    assert microphones.shared_route(BUILT_IN) is None


def _laptop(appimage, monkeypatch, wpctl: str):
    """A laptop's card with its headset jack (hw:0,0) and its microphones
    (hw:0,6), both busy through PipeWire, and wpctl's answer *wpctl* for
    the default source."""
    devices = [{"name": "sof-hda-dsp: - (hw:0,0)", "max_input_channels": 2},
               {"name": "sof-hda-dsp: - (hw:0,6)", "max_input_channels": 4},
               {"name": "pipewire", "max_input_channels": 64}]
    monkeypatch.setitem(sys.modules, "sounddevice",
                        types.SimpleNamespace(query_devices=lambda: devices))
    monkeypatch.setattr(mic_volume.subprocess, "run", lambda cmd, **kw: types.SimpleNamespace(
        returncode=0, stdout=wpctl))
    appimage.hold("card0/pcm0c")
    appimage.hold("card0/pcm6c")


def test_another_input_of_the_defaults_card_isnt_shared(appimage, monkeypatch):
    """The microphones are the default: the headset picked and busy would be
    swapped for them, with no word of it."""
    _laptop(appimage, monkeypatch, '    alsa.device = "6"\n    api.alsa.pcm.card = "0"\n')
    assert microphones.shared_route(0) is None
    assert microphones.shared_route(1) == 2


def test_neither_input_is_shared_where_wpctl_names_only_the_card(appimage, monkeypatch):
    """wpctl naming the default's card and not its device: either input
    could be the default, and the other would be swapped in."""
    _laptop(appimage, monkeypatch, '    api.alsa.pcm.card = "0"\n')
    assert microphones.shared_route(0) is None
    assert microphones.shared_route(1) is None


def test_system_defaults_own_input_is_shared_on_a_card_with_two(arch, monkeypatch):
    """A desktop sound card's analog input and its Alt Analog one, wpctl
    naming the default's card and nick, not its device: System Default's
    input, picked by that name, is shared (issue #84); the other isn't."""
    desktop = [{"name": "HDA Intel PCH: ALC892 Analog (hw:0,0)", "max_input_channels": 2},
               {"name": "HDA Intel PCH: ALC892 Alt Analog (hw:0,2)", "max_input_channels": 2},
               {"name": "pipewire", "max_input_channels": 64}]
    monkeypatch.setitem(sys.modules, "sounddevice",
                        types.SimpleNamespace(query_devices=lambda: desktop))
    monkeypatch.setattr(mic_volume.subprocess, "run", lambda cmd, **kw: types.SimpleNamespace(
        returncode=0, stdout=' * node.nick = "ALC892 Analog"\n'
                             '   api.alsa.pcm.card = "0"\n'))
    arch.hold("card0/pcm0c")
    arch.hold("card0/pcm2c")
    assert microphones.shared_route(0) == 2
    assert microphones.shared_route(1) is None


def test_neither_input_is_shared_where_the_defaults_name_fits_both(appimage, monkeypatch):
    """wpctl naming the card and a nick both inputs carry: the headset picked
    would record the built-in microphones."""
    _laptop(appimage, monkeypatch, ' * node.nick = "sof-hda-dsp"\n   api.alsa.pcm.card = "0"\n')
    assert microphones.shared_route(0) is None
    assert microphones.shared_route(1) is None


def test_neither_input_is_shared_where_the_defaults_names_fit_one_each(appimage, monkeypatch):
    """A renamed default whose nick fits one input and description the
    other: one of them would record the other's sound."""
    _laptop(appimage, monkeypatch, ' * node.nick = "(hw:0,0)"\n'
                                   ' * node.description = "(hw:0,6)"\n   api.alsa.pcm.card = "0"\n')
    assert microphones.shared_route(0) is None
    assert microphones.shared_route(1) is None


def test_system_default_is_shared_whichever_input_of_the_card_its_name_picked(
        appimage, monkeypatch):
    """On System Default PipeWire's device records just what was asked for:
    a nick both inputs carry picked the first, and dictation, refused the
    share, opened that busy input again and failed."""
    _laptop(appimage, monkeypatch, ' * node.nick = "sof-hda-dsp"\n   api.alsa.pcm.card = "0"\n')
    assert microphones.pick_input_device(None) == 0
    assert microphones.shared_route(0) == 2


def test_not_for_a_free_microphone(arch):
    arch.holder = None
    arch.hold()
    assert microphones.shared_route(WEBCAM) is None


def test_not_without_pipewires_device_in_portaudios_list(arch, monkeypatch):
    """Arch without pipewire-alsa: there's nothing to share it through."""
    monkeypatch.setitem(sys.modules, "sounddevice",
                        types.SimpleNamespace(query_devices=lambda: DEVICES[:2]))
    arch.hold()
    assert microphones.shared_route(WEBCAM) is None


def test_not_without_pipewire_to_name_the_default(arch, monkeypatch):
    """PulseAudio (Mint 21): no wpctl to say the webcam is the default."""
    def missing(cmd, **kw):
        raise FileNotFoundError("wpctl")
    monkeypatch.setattr(mic_volume.subprocess, "run", missing)
    arch.hold()
    assert microphones.shared_route(WEBCAM) is None


def test_not_where_the_cards_owner_cant_be_told(arch, tmp_path):
    """In a Flatpak the owner's process is outside the sandbox."""
    arch.hold()
    (tmp_path / "4417" / "comm").unlink()
    assert microphones.shared_route(WEBCAM) is None


@pytest.mark.parametrize("mic", ["", "C615"], ids=["System Default", "picked by name"])
def test_dictation_records_a_busy_default_microphone_through_pipewire(arch, monkeypatch, mic):
    """Where the second try opened the webcam's card again, failed as before
    and said "Microphone unavailable", it goes through PipeWire, saying nothing
    since it's the same microphone, picked by name or as the default."""
    arch.hold()
    opened, switched = [], []

    def open_stream(rec, idx):
        opened.append(idx)
        if idx == WEBCAM:
            raise sd.PortAudioError("Error opening InputStream: Device unavailable",
                                    sd._lib.paDeviceUnavailable)
    monkeypatch.setattr(recording, "open_input_stream", open_stream)
    monkeypatch.setattr(recording.notices, "warn_mic_switched", lambda *a: switched.append(a))
    monkeypatch.setattr(recording, "load_config", lambda: types.SimpleNamespace(mic=mic))
    monkeypatch.setattr("tuxtalk.service.type_at_pause.arm_chunker", lambda *a, **k: None)
    monkeypatch.setattr(recording, "pause_media_players", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.service.tray_link.notify_recording_state", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a, **k: None)
    monkeypatch.setattr(recording, "indicator", None)
    try:
        assert recording.start_recording(False, False, WEBCAM) is not None
    finally:
        rs.state.is_recording = False
        rs.state.current.stream = None
    assert opened == [WEBCAM, PIPEWIRE]
    assert switched == []


@pytest.fixture
def busy_webcam(arch, monkeypatch):
    """The webcam's card held by PipeWire for another program: opening it
    raises "Device unavailable" at once, PipeWire's device opens at 48000 Hz."""
    arch.hold()

    def samplerate(device, preferred):
        if device == WEBCAM:
            raise sd.PortAudioError("Error querying device", sd._lib.paDeviceUnavailable)
        return 48000
    monkeypatch.setattr(mic_test.mic_stream, "input_samplerate", samplerate)


def test_preferences_tests_a_busy_default_microphone_through_pipewire(busy_webcam):
    """The mic test and Type at pause's test said "Device unavailable" where
    dictation now records it."""
    assert mic_test.device_and_rate(WEBCAM, 16000) == (PIPEWIRE, 48000)


def test_preferences_still_says_a_microphone_nobody_can_share_is_unavailable(busy_webcam, arch):
    arch.holder = "audacity"
    arch.hold()
    with pytest.raises(sd.PortAudioError):
        mic_test.device_and_rate(WEBCAM, 16000)


def test_the_microphone_test_records_the_busy_webcam_through_pipewire(busy_webcam, monkeypatch):
    opened, shown = [], []
    release = threading.Event()
    release.set()
    monkeypatch.setattr(mic_test.GLib, "idle_add", lambda fn, *args: None)
    monkeypatch.setattr(mic_test.sd, "InputStream",
                        lambda **settings: opened.append(settings) or Microphone([], release,
                                                                              **settings))
    test = mic_test.MicTest(lambda: WEBCAM, lambda title, text: shown.append(title))
    test.start()
    assert shown == []
    assert opened[0]["device"] == PIPEWIRE and opened[0]["samplerate"] == 48000
    test.stop()
