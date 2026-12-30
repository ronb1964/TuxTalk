"""The VM harness tells "the computer voice was misheard" apart from
"TuxTalk typed it wrong", and preflight.py finds the misheard phrases
before a round.

Parakeet writes "twenty five" as 25 and "seven thirty" as 7:30: counted as
misheard, the numbers checks were yellow in all 37 runs since 2026-12-11
and hid what TuxTalk typed.
"""
import pytest
from conftest import import_vm_tool

pytest.importorskip("tomllib", reason="the VM harness needs Python 3.11 or newer")
voices = import_vm_tool("voices")
harness = import_vm_tool("harness")
preflight = import_vm_tool("preflight")
checks_dictation = import_vm_tool("checks_dictation")


@pytest.mark.parametrize("phrase_id, heard, right", [
    ("go_to_desktop_one", "Go to desktop 1.", True),
    ("go_to_desktop_two", "Go to desktop too.", False),
    ("numbers", "I have 3 cats and 25 chickens, meet me at 7.30, on October 15th.", True),
    ("numbers", "I have three cats and 25 chickens, meet me at 7:30 on October 15.", False),
    ("letters", "Let go of their fate, then go to B5, a seven or five minute walk.", False),
    ("mouse_right_four", "Write for.", True),
])
def test_parakeets_own_way_of_writing_the_words_is_not_misheard(phrase_id, heard, right):
    assert voices.heard_as_played(phrase_id, heard) is right


def test_a_phrase_heard_right_but_typed_wrong_is_tuxtalks_fail(tmp_path):
    run = harness.Run(None, tmp_path, tmp_path / "TuxTalk.AppImage")
    heard = "I have three cats and 25 chickens, meet me at 7.30 on October 15th."
    outcome = run.expect_typed("numbers", "7:30", heard, heard, exact=False)
    assert outcome.status == "fail"
    misheard = run.expect_typed("numbers", "7:30", "fifteen", "October fifteen", exact=False)
    assert misheard.status == "misheard"


def test_a_misheard_computer_voice_take_is_made_again(monkeypatch, tmp_path):
    """Piper reads a little differently each time: the take Parakeet
    misheard goes, and the next one heard right is kept."""
    takes = iter(["Go to desktop too.", "Go to desktop two."])
    made = []

    def wav_for(phrase_id):
        path = tmp_path / f"{phrase_id}-{len(made)}.wav"
        path.write_bytes(b"")
        made.append(path)
        return path, "piper"
    monkeypatch.setattr(preflight.voices, "wav_for", wav_for)
    monkeypatch.setattr(preflight, "hear", lambda _model, _path: next(takes))
    assert preflight.check_phrase(None, "go_to_desktop_two", retake=True) is None
    assert [path.exists() for path in made] == [False, True]


def test_the_voice_models_take_is_played_and_never_made_again(monkeypatch, tmp_path):
    """Parakeet mishears espeak-ng in Spanish and Russian nearly always: the
    take voice_model.py made for the phrase's text is played instead, and
    a misheard one is named, never swapped for an espeak-ng take."""
    monkeypatch.setattr(preflight.voices, "VOICED_DIR", tmp_path)
    _lang, _text, stamp = preflight.voices.spoken(preflight.voices.load_phrases()["es_asked"])
    take = tmp_path / f"es_asked-{stamp}.wav"
    take.write_bytes(b"")
    assert preflight.voices.wav_for("es_asked") == (take, "voice model")
    monkeypatch.setattr(preflight, "hear", lambda _model, _path: "Ahora todo.")
    assert preflight.check_phrase(None, "es_asked", retake=True) == "Ahora todo."
    assert take.exists()


def test_without_retake_a_misheard_phrase_is_named_and_kept(monkeypatch, tmp_path):
    path = tmp_path / "take.wav"
    path.write_bytes(b"")
    monkeypatch.setattr(preflight.voices, "wav_for", lambda _phrase_id: (path, "piper"))
    monkeypatch.setattr(preflight, "hear", lambda _model, _path: "Go to desktop too.")
    assert preflight.check_phrase(None, "go_to_desktop_two", retake=False) == "Go to desktop too."
    assert path.exists()


def test_every_heard_form_is_a_list_of_sentences():
    """A bare string would be read letter by letter, each letter a form."""
    for phrase_id, phrase in voices.load_phrases().items():
        assert isinstance(phrase.get("heard", []), list), phrase_id


@pytest.mark.parametrize("typed, problems", [
    ("Let go of F8, then go to B5 A7, a five minute walk.", []),
    ("Let go of F8, then go to B5 A7, a 5-minute walk.", []),
    ("Let go of F8, then go to B5 A7, A5 minute walk.",
     ["missing “a five minute walk” or “a 5-minute walk”"]),
])
def test_a_piece_with_two_wordings_passes_on_either(typed, problems):
    wanted = ["F8", "B5 A7", ("a five minute walk", "a 5-minute walk")]
    assert checks_dictation.contains_all(typed, wanted)[0] == problems
