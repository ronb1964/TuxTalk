"""Rule-based dictation cleanup: "um"/"uh" and accidental repeated words.

These rules may only delete hesitation sounds and exact repeats. The cases
below pin down both halves: what must be cleaned, and what must be left alone
because a person meant it.
"""
import pytest

from tuxtalk.text.cleanup import clean_fillers_and_repeats as clean
from tuxtalk.service import live_settings as live
from tuxtalk.service import dictation_text

CLEANED = [
    ("Um, so I think we should, uh, go with the blue one. ", "So I think we should go with the blue one. "),
    ("I was going to the the store yesterday.", "I was going to the store yesterday."),
    ("Uh, can you, um, check the GitHub messages?", "Can you check the GitHub messages?"),
    ("let go of the um the the talk key", "let go of the talk key"),
    ("and I think uh I think that would be nice.", "and I think that would be nice."),
    ("everything will will paste into your chat window.", "everything will paste into your chat window."),
    ("First line.\xa7SHIFT_ENTER\xa7Um, second line.", "First line.\xa7SHIFT_ENTER\xa7Second line."),
    ("The the quick brown fox.", "The quick brown fox."),
    ("Is it it working?", "Is it working?"),
    ("It's done. Um, next we wire it.", "It's done. Next we wire it."),
    ("Okay, um, sounds good.", "Okay, sounds good."),
    ("Yes, uh, that works.", "Yes, that works."),
    ("if nothing is selected, um what you can do", "if nothing is selected, what you can do"),
    ("Ummm, maybe.", "Maybe."),
    ("so I I think so", "so I think so"),
    ("Hello. The the end.", "Hello. The end."),
    # French's "un" is its article too, as German's "ein" is: a stutter.
    ("c'est un un problème", "c'est un problème"),
    ("je veux un café un café", "je veux un café"),
    ("quiero un café un café", "quiero un café"),
    ("Volevo, ehm, andare.", "Volevo andare."),
    ("Я, эм, не знаю.", "Я не знаю."),
    ("Ээ, давай завтра.", "Давай завтра."),
    ("Аз, ъъ, не знам.", "Аз не знам."),
]

LEFT_ALONE = [
    "I know that that is true.",
    "Ik weet dat dat waar is.",
    "Ich weiß nicht, was was kostet.",
    "What it was was a mistake.",
    "She had had enough.",
    "Hmm, not sure about that.",
    "Umbrella sales are up.",
    "Yeah yeah, fine.",
    "I said it again, again.",
    "No, no, no, that's wrong.",
    "You know, I think it's, like, pretty good.",
    "Our humble road van.",
    "First line.\xa7SHIFT_ENTER\xa7\xa7SHIFT_ENTER\xa7Second line.",
    # Numbers read out digit by digit are phone numbers and PINs, not stutters.
    "my number is five five five one two one two",
    "my PIN is 4 4 7 1",
    "call 555 555 1234",
    "it was a 50 50 chance",
    "mon code est cinq cinq sept",
    "mon code est cinq un un sept",
    "mi código es cinco cinco siete",
    # Said three times, an article that's also "one" is a code read out.
    "кодът е едно едно едно",
    "код нуль нуль пять",
    # A capitalized repeat in mid-sentence is a name.
    "We went to Walla Walla.",
    "We flew to Bora Bora today.",
    # A filler sound joined by a hyphen is a real word.
    "uh-huh that works",
    "Uh-oh, we missed it.",
    "She said huh-uh.",
]


@pytest.mark.parametrize("text,want", CLEANED)
def test_cleans(text, want):
    assert clean(text) == want


@pytest.mark.parametrize("text", LEFT_ALONE)
def test_leaves_meant_words_alone(text):
    assert clean(text) == text


def test_empty():
    assert clean("") == ""


def test_literal_command_placeholders_are_never_collapsed():
    """Quoted custom-command replacements are still placeholders when cleanup
    runs; each has its own number, so two can never look like a stutter."""
    text = "Send \xa7CMDLIT_0\xa7 \xa7CMDLIT_1\xa7 now."
    assert clean(text) == text


def test_cleanup_runs_in_prepare_text_only_when_enabled(monkeypatch):
    monkeypatch.setattr(live, "ai_engine", None)
    monkeypatch.setattr(live, "remove_fillers", False)
    assert "um" in dictation_text.prepare_text("um so the the van is ready", False, True, False, settings=live).lower()
    monkeypatch.setattr(live, "remove_fillers", True)
    assert dictation_text.prepare_text("um so the the van is ready", False, True, False, settings=live) == "So the van is ready."


# A spoken "press tab" is a real tab character by the time cleanup runs, and
# the tidy-up step must keep it rather than treat it as stray whitespace, and
# leave no space before it where a filler was taken out.
@pytest.mark.parametrize("said, want", [
    ("hello press tab world", "Hello\tworld."),
    ("name press tab press tab age", "Name\t\tage."),
    ("press tab press tab indented", "\t\tIndented."),
    ("first press tab second press tab third", "First\tsecond\tthird."),
    ("total press tab total", "Total\ttotal."),
    ("hello press tab um world", "Hello\tworld."),
    ("hello um press tab world", "Hello\tworld."),
    ("press tab um hello there", "\tHello there."),
])
def test_spoken_tabs_survive_cleanup(said, want):
    from tuxtalk.text.normalize import normalize_text
    assert clean(normalize_text(said)) == want


def test_text_with_nothing_to_remove_is_returned_untouched():
    text = "Spacing  left \t as it was ,"
    assert clean(text) == text


@pytest.mark.parametrize("text, want", [
    ("Wir treffen uns um 14 Uhr.", "Wir treffen uns um 14 Uhr."),
    ("Um 14 Uhr geht es los.", "Um 14 Uhr geht es los."),
    ("Ich gehe, umm, nach Hause.", "Ich gehe nach Hause."),
    ("Das ist, äh, gut.", "Das ist gut."),
    ("Ähm, wir fangen an.", "Wir fangen an."),
])
def test_german_keeps_its_um_and_drops_its_fillers(text, want):
    """Issue #58: "um 14 Uhr" lost its "um", a word in German."""
    assert clean(text, frozenset({"de"})) == want


@pytest.mark.parametrize("language, text", [
    ("pt", "Eu tenho um carro e um livro."),
    ("pt", "O código é um um um."),
    ("is", "Ég hugsa um þig."),
])
def test_um_stays_where_it_is_a_word(language, text):
    """Portuguese's "um" (a) and Icelandic's (about) were lost the same way."""
    assert clean(text, frozenset({language})) == text


@pytest.mark.parametrize("text", [
    "Nous nous sommes vus hier.",
    "Vous vous trompez.",
    "Si si, je viens.",
    "Sí sí, claro.",
    "Sì sì, certo.",
])
def test_french_spanish_and_italian_words_meant_twice_stay(text):
    """French says "nous nous" and "vous vous" with every reflexive verb, and
    "si si" insists; taking one out changes what was said. Whatever the
    languages ticked: Whisper may write French with only English ticked."""
    assert clean(text) == text


@pytest.mark.parametrize("text, language", [
    ("Si si tengo tiempo, voy.", "es"),
    ("SI SI units are standard.", "en"),
])
def test_a_double_meant_in_one_language_stays_in_every_language(text, language):
    """The trade the list makes: a stutter on Spanish's "si" (if), or an
    English "SI", stays as said, since the language can't always be told."""
    assert clean(text, frozenset({language})) == text


def test_without_such_a_language_um_is_still_a_filler():
    assert clean("So, um, we should go.", frozenset({"en", "fr"})) == "So, we should go."


@pytest.mark.parametrize("language, typed", [
    ("de", "Wir treffen uns um 14 Uhr."),
    ("pt", "Wir treffen uns um 14 Uhr."),
    ("en", "Wir treffen uns 14 Uhr."),
])
def test_the_dictation_s_language_decides_whether_um_is_a_word(monkeypatch, language, typed):
    """Through the pipeline, with Remove "um" on."""
    from dictation_jobs import job
    from tuxtalk.service import pipeline
    monkeypatch.setattr(live, "ai_engine", None)
    monkeypatch.setattr(live, "remove_fillers", True)
    assert pipeline._prepared("Wir treffen uns um 14 Uhr.", job(language), True, "",
                              ai=False) == typed


@pytest.mark.parametrize("language, typed", [
    ("de", "Wir treffen uns um 15 Uhr, sorry, um 16 Uhr."),
    ("en", "Wir treffen uns 16 Uhr."),
])
def test_the_ai_may_not_take_out_an_um_that_is_a_word(monkeypatch, language, typed):
    """The AI is told "um" is a filler: in German its answer that took
    the "um" out of "um 16 Uhr" is refused, and the words are typed as said."""
    from dictation_jobs import job
    from tuxtalk.service import pipeline
    engine = type("AI", (), {"correct": lambda self, sentence: "Wir treffen uns 16 Uhr."})()
    monkeypatch.setattr(live, "ai_engine", engine)
    monkeypatch.setattr(live, "ai_corrections", True)
    monkeypatch.setattr(live, "remove_fillers", True)
    assert pipeline._prepared("Wir treffen uns um 15 Uhr, sorry, um 16 Uhr.", job(language),
                              True, "", ai=True) == typed
