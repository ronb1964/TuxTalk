"""Type at pause: which mark or space goes between two phrases, and that it
goes in as fast as it can, since the phrase after it waits for it, through
the real pipeline with a fake engine and fake typing (type_at_pause_rig.py)."""
from types import SimpleNamespace

import pytest

from tuxtalk.service import delivery, engine, live_settings as live
from type_at_pause_rig import fake_pipeline, frames_of, speech, type_chunk


@pytest.fixture
def modes(monkeypatch):
    """The fake engine and typing; returns (texts, [(text, mode) delivered])."""
    texts, _typed, _beeps = fake_pipeline(monkeypatch)
    sent = []
    fake_inject = delivery.inject_text

    def recording_inject(text, mode, *args, **kwargs):
        sent.append((text, mode))
        return fake_inject(text, mode, *args, **kwargs)
    monkeypatch.setattr(delivery, "inject_text", recording_inject)
    return texts, sent


@pytest.mark.parametrize(("mode", "input_method", "boundary"), [
    pytest.param("auto", False, "type", id="auto-types-it"),
    pytest.param("auto", True, "auto", id="auto-pastes-it-past-an-input-method"),
    pytest.param("paste", False, "paste", id="paste-chosen"),
    pytest.param("type", False, "type", id="type-chosen"),
])
def test_the_space_between_phrases_is_typed_unless_paste_was_chosen(
        modes, monkeypatch, mode, input_method, boundary):
    """Each paste took 0.3 s on GNOME: pasted in auto mode, the space held the
    last phrase back long enough for the user to press Enter before it arrived.
    Through an input method a typed mark can come out changed, so not there."""
    monkeypatch.setattr("tuxtalk.output.keyboard_layout.input_method_in_use", lambda: input_method)
    texts, sent = modes
    texts.extend(["see you at noon", "bring snacks", "see you at noon bring snacks"])
    type_chunk(frames_of(speech(1.0)), "middle", injection_mode=mode)
    type_chunk(frames_of(speech(1.0)), "middle", injection_mode=mode)
    assert sent == [("See you at noon", mode), (" ", boundary), ("bring snacks", mode)]


@pytest.fixture
def pipeline(monkeypatch):
    """The fake engine and typing, as Parakeet; (texts heard, texts typed, beeps)."""
    monkeypatch.setattr(engine, "is_parakeet", lambda: True)
    return fake_pipeline(monkeypatch)


def test_on_whisper_a_comma_is_typed_at_once_as_before(pipeline, monkeypatch):
    """Its marks at a pause weren't measured: nothing waits, no second pass
    hears both, and what's typed is what it was."""
    monkeypatch.setattr(engine, "is_parakeet", lambda: False)
    monkeypatch.setattr(live, "settings", SimpleNamespace(auto_languages="en,de"))
    texts, typed, _ = pipeline
    texts.extend(["when I got home,", "milk was there.", None])
    for role in ("middle", "middle", "last"):
        type_chunk(frames_of(speech(1.0)), role, auto_period=True)
    assert "".join(typed) == "When I got home, Milk was there. " and texts == []


@pytest.mark.parametrize("second, together, mark, then", [
    ("I called him.", "when I got home, I called him.", ", ", "I called him"),
    ("in the evening.", "when I got home in the evening.", " ", "in the evening"),
    ("Nobody was there.", "When I got home. Nobody was there.", ". ", "Nobody was there"),
])
def test_a_comma_the_engine_ends_a_phrase_with_waits_for_the_next_one(
        pipeline, second, together, mark, then):
    """Parakeet ends one phrase in three with a comma. It was typed at once,
    right or not, and the next phrase began with a capital."""
    texts, typed, _ = pipeline
    texts.extend(["when I got home,", second, together])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == ["When I got home", mark, then]


def test_a_recording_that_ends_on_that_comma_ends_with_a_period(pipeline):
    texts, typed, _ = pipeline
    texts.append("when I got home,")
    type_chunk(frames_of(speech(1.0)), "middle", auto_period=True)
    type_chunk([], "last", auto_period=True)
    assert typed == ["When I got home", ". "]


def test_a_said_comma_is_typed_at_once_and_the_next_phrase_goes_on_small(pipeline):
    texts, typed, _ = pipeline
    texts.extend(["see you at noon comma", "Bring snacks."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == ["See you at noon, ", "bring snacks"]


def test_a_phrase_parakeet_starts_small_stays_small_whatever_the_language(pipeline, monkeypatch):
    """With German possible, whose nouns have capitals, only a word that is
    never a noun lost the capital of a sentence's start: "bought Milk"."""
    monkeypatch.setattr(live, "settings", SimpleNamespace(auto_languages="en,de"))
    texts, typed, _ = pipeline
    texts.extend(["he bought", "milk today.", "he bought milk today."])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed == ["He bought", " ", "milk today"]


@pytest.mark.parametrize("fillers, commands, second, then", [
    (True, {}, "uh, Mozart and Bach.", "Mozart and Bach"),
    (False, {"my street": "Hauptstraße 5"}, "my street", "Hauptstraße 5"),
], ids=["filler", "snippet"])
def test_a_name_typed_first_in_its_place_keeps_its_capital(
        pipeline, monkeypatch, fillers, commands, second, then):
    """Only the word heard small goes small, not the one typed instead."""
    monkeypatch.setattr(live, "remove_fillers", fillers)
    monkeypatch.setattr(live, "commands", commands)
    texts, typed, _ = pipeline
    texts.extend(["I like the sound of", second, f"I like the sound of {second}"])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed[-1].startswith(then)


@pytest.mark.parametrize("parakeet, second, mark", [
    (True, "at three.", " "), (True, "At three.", ". "), (False, "at three.", ". ")])
def test_no_verdict_drops_the_period_only_before_a_small_letter_on_parakeet(
        pipeline, monkeypatch, parakeet, second, mark):
    monkeypatch.setattr(engine, "is_parakeet", lambda: parakeet)
    texts, typed, _ = pipeline
    texts.extend(["we meet.", second, "something else entirely"])
    type_chunk(frames_of(speech(1.0)), "middle")
    type_chunk(frames_of(speech(1.0)), "middle")
    assert typed[1] == mark
