"""Wake words: when a heard phrase starts a dictation (wake_words.Judge),
when the listener stops listening by itself (wake_pauses), and the listener
handing only speech, with the moment before it, to the phrase spotters."""
import numpy as np
import pytest

from tuxtalk.sound import audio_duck
from tuxtalk.wake import listener as wake_listener, pauses as wake_pauses, words as wake_words
from tuxtalk.sound import microphones
from tuxtalk.wake.words import Judge
from places import ROOT


@pytest.fixture(autouse=True)
def offered(monkeypatch):
    """Tested as the release that offers the wake word will have it."""
    monkeypatch.setattr(wake_words, "OFFERED", True)


def test_until_it_is_offered_a_config_with_it_on_listens_for_nothing(monkeypatch):
    from tuxtalk.shortcuts.hotkey_claims import keys_to_claim
    from tuxtalk.settings_schema import Settings
    monkeypatch.setattr(wake_words, "OFFERED", False)
    monkeypatch.setattr(wake_listener.listener, "ensure_running",
                        lambda: pytest.fail("the listener started"))
    monkeypatch.setattr(wake_listener.listener, "settings", wake_listener._Settings())
    cfg = Settings(hotkey="F8", wake_words=True)
    assert wake_listener.tick(cfg, device=3) is False
    assert not wake_listener.listener.settings.on
    assert "wake-mute" not in [role for role, _what, _key in keys_to_claim(cfg)]


# The Judge.

def test_normal_starts_when_either_spotter_hears_the_phrase():
    assert Judge("normal").hit("pieces", 10.0)
    assert Judge("normal").hit("sounds", 10.0)


def test_the_other_spotter_hearing_the_same_phrase_doesnt_start_a_second_dictation():
    judge = Judge("normal")
    assert judge.hit("sounds", 10.0)
    assert not judge.hit("pieces", 10.4)
    assert judge.hit("pieces", 10.0 + wake_words.QUIET_AFTER_START_S + 0.1)


def test_strict_waits_for_both_spotters_to_agree():
    judge = Judge("strict")
    assert not judge.hit("sounds", 10.0)
    assert judge.hit("pieces", 10.6)


def test_strict_doesnt_join_two_hits_too_far_apart():
    judge = Judge("strict")
    assert not judge.hit("sounds", 10.0)
    assert not judge.hit("pieces", 10.0 + wake_words.AGREE_S + 0.5)


def test_every_phrase_is_spelled_for_both_spotters_and_the_setting_offers_them_all():
    from tuxtalk.settings_schema import Settings, _CHOICES
    for key, phrase in wake_words.PHRASES.items():
        for model in wake_words.SPOTTER_SETTINGS:
            assert getattr(phrase, model).endswith(f"@{key}")
    assert set(_CHOICES["wake_phrase"]) == set(wake_words.PHRASES)
    assert Settings().wake_phrase == wake_words.DEFAULT_PHRASE
    assert not Settings().wake_words


# Pausing.

def _pauses(**answers):
    clock = [0.0]
    asked = []

    def check(what):
        def ask():
            asked.append(what)
            return answers.get(what, False)
        return ask
    checks = {what: check(what) for what in wake_pauses.EVERY_S}
    return wake_pauses.Pauses(own_pid=1, clock=lambda: clock[0], checks=checks), clock, asked


def test_listening_goes_on_when_nothing_stands_in_its_way():
    pauses, _, _ = _pauses()
    assert pauses.reason(muted=False, pause_for_sound=True) is None


@pytest.mark.parametrize("what", [wake_pauses.ON_BATTERY, wake_pauses.LOCKED,
                                  wake_pauses.MIC_IN_USE, wake_pauses.SOUND_PLAYING])
def test_each_reason_pauses_listening(what):
    pauses, _, _ = _pauses(**{what: True})
    assert pauses.reason(muted=False, pause_for_sound=True) == what


def test_sound_playing_doesnt_pause_with_that_setting_off():
    pauses, _, _ = _pauses(**{wake_pauses.SOUND_PLAYING: True})
    assert pauses.reason(muted=False, pause_for_sound=False) is None


def test_muted_asks_nothing_else():
    pauses, _, asked = _pauses()
    assert pauses.reason(muted=True, pause_for_sound=True) == wake_pauses.MUTED
    assert asked == []


def test_each_reason_is_asked_again_only_once_its_answer_is_old():
    pauses, clock, asked = _pauses()
    pauses.reason(False, True)
    pauses.reason(False, True)
    assert asked.count(wake_pauses.LOCKED) == 1
    clock[0] = wake_pauses.EVERY_S[wake_pauses.LOCKED]
    pauses.reason(False, True)
    assert asked.count(wake_pauses.LOCKED) == 2
    assert asked.count(wake_pauses.ON_BATTERY) == 1


def test_a_check_that_fails_doesnt_pause_or_stop_listening():
    def broken():
        raise OSError("no pactl")
    checks = {what: (lambda: False) for what in wake_pauses.EVERY_S}
    checks[wake_pauses.MIC_IN_USE] = broken
    pauses = wake_pauses.Pauses(own_pid=1, checks=checks)
    assert pauses.reason(False, True) is None


def test_tuxtalks_own_sound_and_recording_dont_count(monkeypatch):
    monkeypatch.setattr(audio_duck, "list_streams", lambda: [
        {"pid": 42, "corked": False, "muted": False, "role": "", "app": "TuxTalk"},
        {"pid": 7, "corked": True, "muted": False, "role": "", "app": "Firefox"},
        {"pid": 8, "corked": False, "muted": False, "role": "event", "app": "KDE"}])
    monkeypatch.setattr(audio_duck, "list_recorders", lambda: [42])
    assert not wake_pauses.sound_playing(own_pid=42)
    assert not wake_pauses.mic_in_use(own_pid=42)
    monkeypatch.setattr(audio_duck, "list_recorders", lambda: [42, 9])
    assert wake_pauses.mic_in_use(own_pid=42)


def test_the_app_playing_sound_is_named(monkeypatch):
    """A browser can hold its sound open while a page is quiet: the tray
    says which app the wake word waits for."""
    monkeypatch.setattr(audio_duck, "list_streams", lambda: [
        {"pid": 9, "corked": False, "muted": False, "role": "", "app": "Brave"}])
    assert wake_pauses.sound_playing(own_pid=42) == "Brave"
    pauses = wake_pauses.Pauses(own_pid=42)
    monkeypatch.setattr(pauses, "_checks", {
        **{what: (lambda: False) for what in wake_pauses.EVERY_S},
        wake_pauses.SOUND_PLAYING: lambda: "Brave"})
    assert pauses.reason(muted=False, pause_for_sound=True) == "sound is playing in Brave"


def test_a_call_counts_as_the_mic_in_use_but_a_screen_recorder_and_a_volume_meter_dont():
    import json
    import subprocess
    out = json.dumps([
        {"index": 1, "client": "", "corked": False,
         "properties": {"application.process.id": "500", "media.name": "Voice call"}},
        {"index": 2, "client": "", "corked": False,
         "properties": {"application.process.id": "501", "stream.capture.sink": "true"}},
        {"index": 3, "client": "", "corked": False,
         "properties": {"application.process.id": "502", "media.name": "Peak detect"}},
        {"index": 4, "client": "", "corked": True,
         "properties": {"application.process.id": "503"}}])

    def run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")
    assert audio_duck.list_recorders(run=run) == [500]


# The listener: speech, and the moment before it, reaches the spotters.

class _Spotter:
    """A spotter that hears the phrase once it has been fed *after* seconds
    of audio, and keeps what it was fed."""

    def __init__(self, model, after=None):
        self.model, self.after = model, after
        self.fed = 0
        self.forgotten = 0

    def feed(self, samples):
        self.fed += len(samples)
        return self.after is not None and self.fed >= self.after * wake_words.SAMPLE_RATE

    def forget(self):
        self.forgotten += 1
        self.fed = 0


class _Voice:
    """A voice detector that says speech for the blocks it's told to."""

    def __init__(self, speech_blocks):
        self.speech_blocks = set(speech_blocks)
        self.n = -1

    def feed(self, block):
        self.n += 1
        return [(self.n in self.speech_blocks, 0.9)]


def _listener(speech_blocks, after=None, sensitivity="normal"):
    clock = [0.0]
    listener = wake_listener.Listener(pauses=object(), clock=lambda: clock[0])
    listener.settings = wake_listener._Settings(True, "hey_tuxtalk", sensitivity, True, None)
    listener._spotters = [_Spotter("sounds", after), _Spotter("pieces")]
    listener._spotting = ("hey_tuxtalk", sensitivity)
    listener._judge = Judge(sensitivity)
    listener._start_hearing(wake_words.SAMPLE_RATE)
    listener._voice = _Voice(speech_blocks)
    return listener, clock


def _play(listener, clock, blocks):
    block = np.zeros(int(wake_words.SAMPLE_RATE * wake_listener.BLOCK_S), np.int16).tobytes()
    for n in range(blocks):
        clock[0] = n * wake_listener.BLOCK_S
        listener._hear(block)


def test_a_quiet_room_never_reaches_the_spotters():
    listener, clock = _listener(speech_blocks=[])
    _play(listener, clock, 50)
    assert all(s.fed == 0 for s in listener._spotters)


def test_speech_reaches_the_spotters_with_the_moment_before_it():
    listener, clock = _listener(speech_blocks=[20])
    _play(listener, clock, 21)
    pre_roll = int(wake_listener.PRE_ROLL_S * wake_words.SAMPLE_RATE)
    assert listener._spotters[0].fed == pre_roll


def test_after_speech_ends_the_spotters_start_afresh():
    listener, clock = _listener(speech_blocks=[5])
    _play(listener, clock, 5 + int(wake_listener.HANG_S / wake_listener.BLOCK_S) + 3)
    assert all(s.forgotten >= 2 for s in listener._spotters)      # the start, then the end
    assert all(s.fed == 0 for s in listener._spotters)


class _Stream:
    """The listener's microphone stream: whether it was closed."""
    closed = False


def test_the_phrase_heard_asks_for_a_dictation_once_and_lets_go_of_the_microphone(
        monkeypatch):
    monkeypatch.setattr(wake_listener.mic_stream, "close",
                        lambda stream: setattr(stream, "closed", True))
    listener, clock = _listener(speech_blocks=range(10, 30), after=1.0)
    listener._stream = stream = _Stream()
    listener._mic_closed.clear()
    _play(listener, clock, 30)
    assert stream.closed and listener._mic_closed.is_set()
    assert listener.take_start()
    assert not listener.take_start()


def test_a_dictation_waits_for_the_listener_to_close_its_microphone():
    """Some microphones open for one stream at a time: a key pressed while
    the listener listens must not find its stream still open."""
    import threading
    import time
    listener, _clock = _listener(speech_blocks=[])
    listener._thread = object()             # running
    listener._mic_closed.clear()
    closed_at = []

    def close_soon():
        time.sleep(0.2)
        closed_at.append(time.monotonic())
        listener._mic_closed.set()
    threading.Thread(target=close_soon).start()
    listener.make_way()
    assert closed_at and time.monotonic() >= closed_at[0]


def test_a_microphone_that_wont_open_is_tried_again_later_and_shown(monkeypatch):
    listener, clock = _listener(speech_blocks=[])
    monkeypatch.setattr(listener, "_why_not", lambda: None)
    monkeypatch.setattr(wake_listener.time, "sleep", lambda s: None)
    monkeypatch.setattr(wake_listener.mic_stream, "input_samplerate", lambda d, r: r)
    opened = []

    def refuse(**kwargs):
        opened.append(kwargs)
        raise OSError("Device unavailable")
    monkeypatch.setattr(wake_listener.sd, "InputStream", refuse)
    listener._pass()
    listener._pass()
    assert len(opened) == 1                 # not again until RETRY_OPEN_S
    assert listener.paused_for == wake_listener.NO_MICROPHONE
    clock[0] += wake_listener.RETRY_OPEN_S
    listener._pass()
    assert len(opened) == 2


def test_a_phrase_heard_just_before_a_pause_starts_nothing(monkeypatch):
    from tuxtalk.settings_schema import Settings
    _told(monkeypatch)
    monkeypatch.setattr(wake_listener.listener, "_start_asked_at",
                        wake_listener.listener._clock())
    monkeypatch.setattr(wake_listener.listener, "muted", True)
    assert not wake_listener.tick(Settings(wake_words=True), device=None)
    assert not wake_listener.listener.take_start()      # dropped, not kept for later


def test_a_start_not_taken_in_time_is_dropped():
    listener, clock = _listener(speech_blocks=range(10, 30), after=1.0)
    _play(listener, clock, 30)
    clock[0] += wake_listener.START_TAKEN_WITHIN_S + 1
    assert not listener.take_start()


def test_strict_doesnt_start_on_one_spotter_alone():
    listener, clock = _listener(speech_blocks=range(10, 30), after=1.0, sensitivity="strict")
    _play(listener, clock, 30)
    assert not listener.take_start()


def test_the_service_tick_hands_over_the_settings_and_leaves_the_flatpak_out(monkeypatch):
    from tuxtalk.settings_schema import Settings
    monkeypatch.setattr(wake_listener.listener, "ensure_running", lambda: None)
    monkeypatch.setattr(wake_listener.listener, "settings", wake_listener._Settings())
    cfg = Settings(wake_words=True, wake_phrase="okay_tux", wake_sensitivity="strict")
    wake_listener.tick(cfg, device=3)
    s = wake_listener.listener.settings
    assert (s.on, s.phrase, s.sensitivity, s.device) == (True, "okay_tux", "strict", 3)
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")
    wake_listener.tick(cfg, device=3)
    assert not wake_listener.listener.settings.on


def _told(monkeypatch):
    """What the tray is told of the wake word, from now on."""
    told = []
    monkeypatch.setattr(wake_listener.tray_link, "call",
                        lambda method, *args, **kw: told.append((method, *args)))
    monkeypatch.setattr(wake_listener.listener, "_state_told", "off")
    monkeypatch.setattr(wake_listener.listener, "ensure_running", lambda: None)
    monkeypatch.setattr(wake_listener.listener, "settings", wake_listener._Settings())
    return told


def test_the_tray_is_told_only_when_what_the_menu_shows_changes(monkeypatch):
    from tuxtalk.settings_schema import Settings
    told = _told(monkeypatch)
    cfg = Settings(wake_words=True)
    for paused_for in (None, None, wake_listener.DICTATING, wake_pauses.ON_BATTERY, None):
        monkeypatch.setattr(wake_listener.listener, "paused_for", paused_for)
        wake_listener.tick(cfg, device=None)
    # A dictation it started is still "listening": the menu doesn't flicker.
    assert told == [("NotifyWakeState", "listening"), ("NotifyWakeState", "on battery"),
                    ("NotifyWakeState", "listening")]


def test_turning_the_wake_word_off_tells_the_tray(monkeypatch):
    """The service loop stops handing the listener its settings once both
    are off, so the tray kept "Pause Wake Word (listening)" until a restart."""
    from tuxtalk.settings_schema import Settings
    told = _told(monkeypatch)
    monkeypatch.setattr(wake_listener.listener, "paused_for", None)
    wake_listener.tick(Settings(wake_words=True), device=None)
    wake_listener.tick(Settings(wake_words=False), device=None)
    assert told == [("NotifyWakeState", "listening"), ("NotifyWakeState", "off")]


def test_the_trays_pause_item_toggles_mute_without_a_notice(monkeypatch):
    from tuxtalk.settings_schema import Settings
    _told(monkeypatch)
    said = []
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: said.append(a))
    monkeypatch.setattr(wake_listener.listener, "muted", False)
    monkeypatch.setattr(wake_listener.listener, "_mutes_seen", 0)
    monkeypatch.setattr(wake_listener.listener, "mutes_asked", 1)
    wake_listener.tick(Settings(wake_words=True), device=None)
    assert wake_listener.listener.muted
    # Two clicks before the service got round to them: no change.
    monkeypatch.setattr(wake_listener.listener, "mutes_asked", 3)
    wake_listener.tick(Settings(wake_words=True), device=None)
    assert wake_listener.listener.muted
    assert said == []


def test_the_pause_key_says_what_it_did(monkeypatch):
    said = []
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a: said.append(a))
    monkeypatch.setattr(wake_listener.listener, "muted", False)
    wake_listener.toggle_mute()
    wake_listener.toggle_mute()
    for thread in [t for t in __import__("threading").enumerate()
                   if t.name == "tt-wake-mute-notice"]:
        thread.join(2)
    assert [title for title, _body in said] == ["Wake word paused", "Wake word on"]
    assert not wake_listener.listener.muted


@pytest.mark.parametrize("state, label", [
    ("off", None),
    ("listening", "Pause Wake Word (listening)"),
    ("muted", "Resume Wake Word (paused)"),
    ("on battery", "Pause Wake Word (waiting: on battery)"),
])
def test_the_tray_item_says_what_a_click_does_and_what_it_does_now(state, label):
    from tuxtalk.tray.items import wake_item_label
    assert wake_item_label(state) == label


def test_the_extension_words_the_wake_item_as_the_tray_does():
    js = (ROOT / "gnome-extension"
          / "talktype@ronb1964.github.io" / "extension.js").read_text()
    for words in ("Resume Wake Word (paused)", "Pause Wake Word (listening)",
                  "Pause Wake Word (waiting: {state})"):
        assert words in js


def test_the_pause_key_is_kept_from_apps_only_while_wake_words_are_on():
    from tuxtalk.hotkeys import hotkey_keys
    from tuxtalk.shortcuts.hotkey_claims import keys_to_claim
    from tuxtalk.settings_schema import Settings
    off = Settings(hotkey="F8", wake_words=False)
    on = Settings(hotkey="F8", wake_words=True)
    assert "wake-mute" not in [role for role, _what, _key in keys_to_claim(off)]
    assert ("wake-mute", "pause the wake word", "Ctrl+Alt+W") in keys_to_claim(on)
    assert hotkey_keys.Hotkeys.from_settings(off).wake_mute_combo is None
    assert hotkey_keys.Hotkeys.from_settings(on).wake_mute_combo is not None


def test_the_pause_key_pauses_listening_and_doesnt_reach_the_app(monkeypatch):
    from evdev import ecodes

    from tuxtalk.hotkeys import hotkeys, keyboard_grab
    from tuxtalk.hotkeys.hotkey_keys import parse_hotkey_combo
    hidden = []
    monkeypatch.setattr(keyboard_grab, "hidden_briefly", lambda devices, keys: (
        hidden.append(keys), __import__("contextlib").nullcontext())[1])
    toggled = []
    monkeypatch.setattr(wake_listener, "toggle_mute", lambda: toggled.append(True))
    combo = parse_hotkey_combo("Ctrl+Alt+W")
    press = type("E", (), {"code": ecodes.KEY_W, "value": 1})()
    held = {ecodes.KEY_LEFTCTRL, ecodes.KEY_LEFTALT}
    assert hotkeys._on_press_combo(press, hotkeys._press_actions(None, None, combo), held, [])
    assert toggled == [True] and hidden


def test_a_dictation_the_wake_word_starts_counts_a_word_said_before_it_could_listen(
        monkeypatch):
    """A quick reply said while the start ran (the beep, a slow
    notification) is in the recording already: without it, the stop would
    wait for speech that came and went, and drop it as nothing said."""
    from tuxtalk.service import recording
    from tuxtalk.audio import silence
    heard = []

    class Detector:
        def __init__(self, seconds, rate):
            self.seconds = seconds

        def heard_speech(self):
            heard.append(True)
    monkeypatch.setattr(silence, "SilenceDetector", Detector)
    monkeypatch.setattr(silence, "has_a_word", lambda audio, rate: True)
    rec = type("Rec", (), {"frames": [np.zeros((1600, 1), np.int16)], "samplerate": 16000,
                           "silence": None})()
    recording.stop_when_quiet(rec, 1.5)
    assert rec.silence.seconds == 1.5 and heard == [True]


def test_the_wake_word_follows_a_switched_default_microphone(monkeypatch):
    from tuxtalk.service import tick as service_tick
    from tuxtalk.settings_schema import Settings
    cfg = Settings(wake_words=True)
    svc = service_tick.ServiceState(cfg, input_device_idx=3)
    monkeypatch.setattr(wake_listener.listener, "settings", wake_listener._Settings(on=True))
    monkeypatch.setattr(microphones, "follow_system_default", lambda idx: 7)
    handed = []
    monkeypatch.setattr(wake_listener, "tick", lambda cfg, device: handed.append(device))
    service_tick._take_wake(cfg, svc, now=100.0)
    assert handed == [7]
