"""The audio callback feeds only the data the active style needs."""
import numpy as np
from tuxtalk.service import recording


class StubInd:
    def __init__(self, style):
        self.style = style
        self.level = None
        self.waveform = None
        self.spectrum = None

    def set_audio_level(self, v, generation=None):
        self.level, self.level_generation = v, generation

    def set_waveform(self, s, generation=None):
        self.waveform, self.generation = s, generation

    def set_spectrum(self, b, generation=None):
        self.spectrum = b


def _samples():
    return (np.sin(np.linspace(0, 40, 512)) * 8000).astype(np.int16)


def test_orb_gets_level_only(app):
    ind = StubInd("orb")
    recording.feed_indicator(ind, _samples(), None)
    assert ind.level is not None
    assert ind.waveform is None and ind.spectrum is None


def test_waveform_style_gets_samples(app):
    ind = StubInd("waveform")
    recording.feed_indicator(ind, _samples(), None)
    assert ind.waveform is not None
    assert ind.level is not None       # level still drives brightness


def test_radial_style_gets_samples(app):
    ind = StubInd("radial")
    recording.feed_indicator(ind, _samples(), None)
    assert ind.waveform is not None


def test_bars_style_gets_spectrum(app):
    from tuxtalk.audio.indicator_dsp import SpectrumProcessor
    ind = StubInd("bars")
    recording.feed_indicator(ind, _samples(), SpectrumProcessor(bins=20))
    assert ind.spectrum is not None and len(ind.spectrum) == 20


def test_bars_without_a_processor_does_not_crash(app):
    ind = StubInd("bars")
    recording.feed_indicator(ind, _samples(), None)   # no processor available
    assert ind.level is not None                  # still fed the level


def test_each_recordings_sound_says_which_recording_it_is(app, monkeypatch):
    """What lets the indicator drop a block an earlier recording's audio
    thread hands over late, once the next recording has started."""
    from conftest import next_recording
    from tuxtalk.service import recording_state as rs
    ind = StubInd("waveform")
    monkeypatch.setattr(recording, "indicator", ind)
    monkeypatch.setattr(rs.state, "is_recording", True)
    rec = next_recording()
    rec.indicator_generation = 7
    recording._sd_callback(rec, _samples().reshape(-1, 1), 512, None, None)
    assert ind.generation == 7 and ind.level_generation == 7


def test_sound_heard_before_the_indicator_starts_isnt_shown(app, monkeypatch):
    """The microphone opens before the indicator says which recording it
    shows: a block with no generation passed for any recording's, the last
    one's still on screen included."""
    from conftest import next_recording
    from tuxtalk.service import recording_state as rs
    ind = StubInd("waveform")
    monkeypatch.setattr(recording, "indicator", ind)
    monkeypatch.setattr(rs.state, "is_recording", True)
    rec = next_recording()
    assert rec.indicator_generation is None
    recording._sd_callback(rec, _samples().reshape(-1, 1), 512, None, None)
    assert ind.level is None and ind.waveform is None
