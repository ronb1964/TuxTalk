"""Parakeet held to the alphabets of the user's languages (engines/parakeet_alphabets.py).

Issue #61: "www.youtube.com" said alone came out as "Дабдаблюдаблюдот ютюб
дотком.", English sounded out in Cyrillic, for someone who dictates in
English. Checked on Parakeet Ultra (int8, processor) with 92 synthetic clips
of addresses and short words in eight accents: holding Cyrillic and Greek
back changed none of their text. The real voice that triggered it
wasn't available, so these tests pin the rules with a scripted decoder.
"""
import types

import numpy as np
import pytest

from tuxtalk.service import engine
from tuxtalk.engines import parakeet_alphabets as pa, parakeet_engine
from tuxtalk.service import live_settings as live

# onnx-asr's form: a word start is a plain space.
VOCAB = {0: " w", 1: "ww", 2: " Даб", 3: "даб", 4: " γει", 5: " café", 6: "µs",
         7: "<unk>", 8: "<blk>"}
BLANK = 8


class FakeAsr:
    """onnx-asr's recognizer, cut down: greedy decoding through self._decode
    (looked up at each step, as onnx-asr does), one piece a frame, scores
    from *script* (frame -> {piece: score}), blank 0, everything else -20."""
    _vocab = VOCAB
    _blank_idx = BLANK

    def __init__(self, script):
        self.script = script

    def _decode(self, tokens, state, frame):
        logits = np.full(len(VOCAB), -20.0, dtype=np.float32)
        logits[BLANK] = 0.0
        for pid, score in self.script.get(frame, {}).items():
            logits[pid] = score
        return logits, 1, state

    def recognize(self, audio, sample_rate=16000):
        tokens = []
        for frame in range(len(self.script)):
            logits, _step, _state = self._decode(tokens, None, frame)
            best = int(logits.argmax())
            if best != BLANK:
                tokens.append(best)
        return "".join(VOCAB[t] for t in tokens)


# Speech Parakeet hears as Cyrillic first, with the English pieces close behind.
HEARD_AS_RUSSIAN = {0: {2: 6.0, 0: 5.0}, 1: {3: 6.0, 1: 5.0}}
# A second of it: the fake decoder writes the same whatever the audio.
AUDIO = np.zeros(16000, dtype=np.float32)


def _model(script=HEARD_AS_RUSSIAN):
    model = parakeet_engine.ParakeetModel.__new__(parakeet_engine.ParakeetModel)
    asr = FakeAsr(script)
    model._model = types.SimpleNamespace(asr=asr, recognize=asr.recognize)
    return model


@pytest.mark.parametrize("languages, held", [
    ({"en"}, {"CYRILLIC", "GREEK"}),
    ({"en", "de"}, {"CYRILLIC", "GREEK"}),
    ({"en", "ru"}, {"GREEK"}),
    ({"uk"}, {"GREEK"}),
    ({"el"}, {"CYRILLIC"}),
    ({"bg", "el"}, set()),
])
def test_only_alphabets_none_of_the_languages_use_are_held_back(languages, held):
    assert pa.held_back(languages) == held


@pytest.mark.parametrize("languages", [set(), {"en", "ja"}, {"sr"}])
def test_nothing_is_held_without_languages_or_with_one_parakeet_doesnt_know(languages):
    """Serbian is written in Cyrillic and Latin: holding either back there
    would be a guess."""
    assert pa.held_back(languages) == frozenset()


def test_held_pieces_are_those_with_a_letter_of_the_alphabet():
    """Accented Latin letters and the micro sign (not the Greek mu) stay."""
    assert list(pa.blocked_pieces(VOCAB, {"CYRILLIC"})) == [2, 3]
    assert list(pa.blocked_pieces(VOCAB, {"CYRILLIC", "GREEK"})) == [2, 3, 4]


def test_english_speech_heard_as_russian_comes_out_in_latin_letters():
    model = _model()
    assert model.recognize(AUDIO) == "Дабдаб"
    model.set_languages({"en"})
    assert model.recognize(AUDIO) == "www"


def test_what_it_held_back_is_kept_for_the_languages_question(monkeypatch):
    """Typed in Latin letters, Cyrillic speech left no sign of its language
    for the question about a second one (language_offer)."""
    model = _model()
    model.set_languages({"en"})
    monkeypatch.setattr(engine, "model", model)
    assert model.recognize(AUDIO) == "www" and engine.letters_held_back() == " Дабдаб"
    model._model.asr.script = {0: {0: 6.0, 2: 1.0}, 1: {1: 6.0}}      # English heard as such
    assert model.recognize(AUDIO) == "www" and engine.letters_held_back() == ""


def test_a_failed_dictation_leaves_nothing_held_for_the_next():
    """Cyrillic held back from a dictation whose decoding then failed was
    reported for the next one, English, as if it were Russian."""
    model = _model()
    model.set_languages({"en"})
    decoder = model._held_decoder
    model._model.recognize = lambda audio, sample_rate: decoder([], None, 0) and 1 / 0
    with pytest.raises(ZeroDivisionError):
        model.recognize(AUDIO)
    model._model.recognize = FakeAsr({0: {0: 6.0}, 1: {1: 6.0}}).recognize
    assert model.recognize(AUDIO) == "www" and model.held_back_text == ""


def test_after_falling_back_to_the_processor_what_it_held_back_still_counts(monkeypatch):
    from tuxtalk.engines import parakeet_gpu
    gpu = parakeet_gpu.ParakeetGpuModel.__new__(parakeet_gpu.ParakeetGpuModel)
    monkeypatch.setattr(engine, "model", gpu)
    gpu._cpu = None
    assert engine.letters_held_back() == ""
    gpu._cpu = types.SimpleNamespace(held_back_text=" Дабдаб")
    assert engine.letters_held_back() == " Дабдаб"


def test_someone_who_dictates_russian_too_keeps_cyrillic():
    model = _model()
    model.set_languages({"en"})
    model.set_languages({"en", "ru"})
    assert model.recognize(AUDIO) == "Дабдаб"


def test_speech_already_in_latin_letters_is_unchanged():
    model = _model({0: {0: 6.0, 2: 1.0}, 1: {1: 6.0}})
    model.set_languages({"en"})
    assert model.recognize(AUDIO) == "www"


def test_speech_with_nothing_in_the_users_alphabets_keeps_its_own_letters():
    """Russian from someone set up for English: held back, Parakeet writes
    nothing at all (as the real model does), and its own letters beat an
    empty dictation."""
    model = _model({0: {2: 6.0}, 1: {3: 6.0}})
    model.set_languages({"en"})
    assert model.recognize(AUDIO) == "Дабдаб"
    model._model.asr.script = HEARD_AS_RUSSIAN      # and the next one is held again
    assert model.recognize(AUDIO) == "www"


# Issue #156: Russian from someone set up for English came out held back
# as stray Latin letters and digits, as in Google's FLEURS recordings.
RUSSIAN = "Сегодня хорошая погода, и мы пойдем гулять в парк."


@pytest.mark.parametrize("held_text, seconds", [
    ("12, 10, 70,.", 14.0), ("On, so Wi-Fi.", 5.0), ("", 3.0),
    ("12.", 0.9), ("12.", 1.0),                     # a second or less: no letters is few
])
def test_russian_held_to_a_few_stray_letters_is_written_in_its_own(held_text, seconds):
    assert pa.held_or_own({"CYRILLIC", "GREEK"}, held_text, seconds, lambda: RUSSIAN) == (
        RUSSIAN, True)


@pytest.mark.parametrize("held_text, seconds, unheld", [
    ("www", 3.0, "Дабдаб"),                                         # sounded out, no Russian word
    ("Okay.", 2.0, "Окей."),                                         # a word and its silence
    ("No.", 2.0, "Но."),                                             # a short word alone
    ("3 30.", 1.6, "3 30."),                                         # no letters of theirs
    ("12.", 0.9, "12."),                                             # digits said alone
    # The letters Greek's, the word Russian's: neither reads as its language.
    ("Me.", 3.0, "И αβγδεζηθικλμνξοπρστυ"),
])
def test_english_held_back_keeps_its_latin_letters(held_text, seconds, unheld):
    asked = []
    assert pa.held_or_own({"CYRILLIC", "GREEK"}, held_text, seconds,
                          lambda: asked.append(1) or unheld) == (held_text, False)
    assert asked, "never run again: the case tests nothing"


def test_english_at_its_own_pace_isnt_transcribed_twice():
    def unheld():
        raise AssertionError("run again")
    assert pa.held_or_own({"CYRILLIC"}, "Hello there, how are you?", 3.0, unheld)[1] is False


def test_the_processor_writes_russian_held_to_a_stray_letter_in_cyrillic(monkeypatch):
    """Held back, the one Latin piece close behind is all that's left of
    three seconds of speech; run again without, it reads as Russian."""
    monkeypatch.setitem(pa.COMMON_WORDS, "CYRILLIC", frozenset({"дабдаб"}))
    model = _model({0: {2: 6.0}, 1: {3: 6.0}, 2: {2: 6.0, 0: 1.0}})
    model.set_languages({"en"})
    assert model.recognize(np.zeros(3 * 16000, dtype=np.float32)) == "Дабдаб Даб"
    assert model.held_back_text == ""


def test_the_log_says_when_an_alphabet_was_held_back_without_the_words(caplog):
    model = _model()
    model.set_languages({"en"})
    with caplog.at_level("INFO", logger="tuxtalk.engines.parakeet_engine"):
        model.recognize(AUDIO)
        model.recognize(AUDIO)
    said = [r.getMessage() for r in caplog.records if "alphabet your languages" in r.getMessage()]
    assert len(said) == 2
    assert not any("www" in r.getMessage() or "Даб" in r.getMessage() for r in caplog.records)


def test_your_words_are_steered_inside_the_held_alphabets():
    """Both work on the one-step decoder: a word tried on a branch can't
    bring a held-back piece back in."""
    from tuxtalk.engines import parakeet_bias as pb
    asr = FakeAsr(HEARD_AS_RUSSIAN)
    asr.use_low_precision = False
    asr._max_tokens_per_step = 10
    asr._create_state = lambda: ()
    plain = asr._decode
    asr._decode = pa.HeldDecoder(plain, pa.blocked_pieces(VOCAB, {"CYRILLIC", "GREEK"}))

    def decode(tokens, state, enc):
        return asr._decode(tokens, state, int(enc[0]))
    boosted_asr = types.SimpleNamespace(**{k: getattr(asr, k) for k in (
        "use_low_precision", "_max_tokens_per_step", "_create_state", "_blank_idx")},
        _decode=decode)
    booster = pb.WordBooster(VOCAB, ["Дабдаб"], BLANK)
    decoding = pb.boosted_tdt_decoding(boosted_asr, booster)
    enc = np.arange(2, dtype=np.float32).reshape(1, 2, 1)
    tokens, _ts, _lp = next(decoding(enc, np.array([2])))
    assert "".join(VOCAB[t] for t in tokens) == " www"


def test_a_broken_onnx_asr_keeps_the_plain_decoder():
    """A future onnx-asr without a vocabulary must not break dictation."""
    model = parakeet_engine.ParakeetModel.__new__(parakeet_engine.ParakeetModel)
    asr = types.SimpleNamespace(_decode=object())
    plain = asr._decode
    model._model = types.SimpleNamespace(asr=asr)
    model.set_languages({"en"})
    assert asr._decode is plain


def test_dictation_hands_parakeet_its_languages(monkeypatch):
    seen = []

    class Model(parakeet_engine.ParakeetModel):
        def __init__(self):
            pass

        def set_words(self, words):
            pass

        def set_languages(self, languages):
            seen.append(set(languages))

        def recognize(self, audio):
            return "Hallo."
    monkeypatch.setattr(engine, "model", Model(), raising=False)   # set by main() normally
    monkeypatch.setattr(live, "settings", types.SimpleNamespace(
        language_mode="auto", language="", auto_languages="en,de", dictation_language="en"))
    monkeypatch.setattr(live, "auto_languages", ("en", "de"))
    engine.transcribe(np.zeros(16000, dtype=np.float32), None)
    assert seen == [{"en", "de"}]


def test_the_graphics_cards_fallback_is_held_to_the_languages_too():
    from tuxtalk.engines import parakeet_gpu
    got = []
    gpu = parakeet_gpu.ParakeetGpuModel.__new__(parakeet_gpu.ParakeetGpuModel)
    gpu._cpu = None
    gpu.set_languages({"en"})
    gpu._cpu = types.SimpleNamespace(set_languages=lambda langs: got.append(tuple(langs)))
    gpu.set_languages(("en", "ru"))
    assert got == [("en", "ru")]


def test_a_file_is_held_to_the_languages_as_dictation_is():
    from tuxtalk.engines.file_transcribe import FileEngine
    model = _model()
    model.set_words = lambda words: None
    assert FileEngine(model, "parakeet", "Parakeet", languages=("en",)).text(AUDIO) == "www"
