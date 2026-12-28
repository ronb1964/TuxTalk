"""The question about a second language (service/language_offer.py): TuxTalk hears
a few dictations in another language and asks, once, whether to listen for
both."""
import itertools
from types import SimpleNamespace

import pytest

from gi.repository import Gtk

from gtk_text import widgets
from tuxtalk import config
from tuxtalk.service import language_offer, remember_note
from tuxtalk.engines import language_limit
from tuxtalk.service.correction_watch import Correction
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.engines.language_limit import Heard

GERMAN = "Ich habe das heute nicht gewusst und bin zu Hause geblieben."
ENGLISH = "I did not know that today and I stayed at home."


@pytest.fixture
def offer(monkeypatch, tmp_path):
    """language_offer for someone set up for English, saving to a file of
    its own, with what it shows recorded instead of shown."""
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.toml"))
    monkeypatch.setattr(live, "settings", config.Settings(dictation_language="en"))
    shown, said = [], []
    monkeypatch.setattr(language_offer.GLib, "idle_add",
                        lambda fn, *args: shown.append(args[:2]))
    monkeypatch.setattr(language_offer.screen_message, "show_over_active_window",
                        lambda text, **k: said.append(text))
    serials = itertools.count(1)

    def dictate(text, held=""):
        """*text* typed in a recording of its own."""
        language_offer.notice(text, rs.Message(serial=next(serials)), held)
    return SimpleNamespace(shown=shown, said=said, dictate=dictate)


@pytest.mark.parametrize("text, heard", [
    (Heard(GERMAN, "de"), "de"),                              # Whisper says
    (Heard("Hola, hoy no lo sabía y estaba en casa.", "es"), "es"),
    (GERMAN, "de"),                                           # Parakeet: the words
    ("Аз съм вкъщи днес и чета книга.", "bg"),                # Parakeet: the letters
    ("Мы были в этом доме вчера вечером.", "ru"),
    ("Ми були в цьому місті минулого тижня.", "uk"),
    ("Είμαστε στο σπίτι σήμερα το απόγευμα.", "el"),
    ("Мама дома, папа на работе сегодня.", None),             # no letter of one alone
    ("Hola, hoy no lo sabía y estaba en casa.", None),        # Parakeet can't tell
])
def test_the_language_a_dictation_was_heard_in(text, heard):
    assert language_offer.heard_language(text, "en") == heard


def test_cyrillic_isnt_taken_for_another_language_by_someone_who_writes_in_it():
    """A Russian sentence with ъ and no ы read as Bulgarian to a Russian."""
    assert language_offer.heard_language("Объявление в подъезде висит давно.", "ru") is None


def test_a_dictation_over_several_lines_is_looked_at_like_any_other():
    """A line break had no letter's name to read: the dictation, typed
    already, was reported as failed."""
    assert language_offer.heard_language("Ich bin\nheute zu Hause.", "en") == "de"


def test_what_parakeet_held_back_tells_the_language_it_wrote_over(offer):
    """Bulgarian from someone set up for English: Parakeet, held from
    Cyrillic, typed Latin letters. The pieces it held back show what it heard."""
    for _ in range(language_offer.OFFER_AFTER):
        offer.dictate("A z s m v k shti dnes", held=" Аз съм вкъщи днес")
    assert offer.shown == [("en", "bg")]


@pytest.mark.parametrize("text, several", [
    ("Danke schön", False),
    ("www.youtube.com", False),
    (GERMAN, True),
    ("今日はとても良い天気ですね", True),          # Japanese has no spaces to count by
])
def test_only_a_dictation_of_several_words_counts(text, several):
    assert language_offer.several_words(text) is several


def test_three_dictations_in_another_language_bring_the_question(offer):
    for _ in range(2):
        offer.dictate(GERMAN)
    offer.dictate(ENGLISH)
    assert offer.shown == []
    offer.dictate(GERMAN)
    assert offer.shown == [("en", "de")]


def test_a_recording_counts_once(offer):
    """Type at pause hands each phrase over on its own: one long German
    recording asked straight away."""
    message = rs.Message(serial=99)
    for _ in range(5):
        language_offer.notice(GERMAN, message)
    offer.dictate(GERMAN)
    assert offer.shown == []
    offer.dictate(GERMAN)
    assert offer.shown == [("en", "de")]


@pytest.mark.parametrize("meanwhile", [{"dictation_language": "fr"},
                                       {"language_mode": "auto", "auto_languages": "en,de"}])
def test_the_count_starts_over_when_the_languages_set_change(offer, monkeypatch, meanwhile):
    """German ticked with English for a while, then untouched again: the
    German dictations from before asked at the first one after."""
    for _ in range(2):
        offer.dictate(GERMAN)
    monkeypatch.setattr(live, "settings", config.Settings(**{"dictation_language": "en",
                                                            **meanwhile}))
    offer.dictate(GERMAN)
    monkeypatch.setattr(live, "settings", config.Settings(dictation_language="en"))
    offer.dictate(GERMAN)
    assert offer.shown == []


def test_a_language_the_pickers_dont_offer_isnt_asked_about(offer, monkeypatch):
    """Welsh from the desktop: the list saved could hold only English, and
    auto-detect would then never pick Welsh."""
    monkeypatch.setattr(live, "settings", config.Settings(dictation_language="cy"))
    for _ in range(language_offer.OFFER_AFTER):
        offer.dictate(language_limit.Heard("Have you seen the new place by the harbour?", "en"))
    assert offer.shown == []


@pytest.mark.parametrize("settings", [{"auto_languages": "en,de"}, {"two_languages_asked": True}])
def test_nothing_is_counted_with_languages_set_or_once_asked(offer, monkeypatch, settings):
    monkeypatch.setattr(live, "settings", config.Settings(dictation_language="en", **settings))
    for _ in range(5):
        offer.dictate(GERMAN)
    assert offer.shown == []


def _note(usual="en", heard="de"):
    win, finish = language_offer._build(usual, heard, Gtk)
    buttons = {w.get_label(): w for w in widgets(win) if isinstance(w, Gtk.Button)}
    return win, finish, buttons


def test_the_question_names_both_languages(offer):
    win, _finish, buttons = _note()
    assert any(isinstance(w, Gtk.Label) and w.get_text() == "Do you dictate in English and German?"
               for w in widgets(win))
    assert list(buttons) == ["No", "Yes, use both"]
    assert win.get_accept_focus() is False and not any(b.get_can_focus() for b in buttons.values())
    # Out of the keyboard's reach: it names where the keyboard gets there.
    assert any(isinstance(w, Gtk.Label) and "Preferences → Dictation → Language" in w.get_text()
               for w in widgets(win))


@pytest.mark.parametrize("by_hand", [False, True])
def test_yes_listens_for_both_from_then_on(offer, by_hand):
    """English picked by hand stayed the one Whisper was told, with the
    list saved beside it."""
    if by_hand:
        config.save_changes(language_mode="manual", language="en")
    _note()[2]["Yes, use both"].clicked()
    saved = config.load_config()
    assert (saved.language_mode, saved.auto_languages, saved.two_languages_asked) == (
        "auto", "en,de", True)
    assert language_limit.language_and_limit(saved.language,
                                              language_limit.parse(saved.auto_languages)) == (
        None, ("en", "de"))
    assert offer.said == ["Now listening for English and German"]


def test_yes_leaves_languages_set_meanwhile_alone(offer):
    """English and Japanese ticked in Preferences while the note showed."""
    config.save_changes(language_mode="auto", auto_languages="en,ja")
    _note()[2]["Yes, use both"].clicked()
    assert config.load_config().auto_languages == "en,ja" and offer.said == []


def test_no_means_it_never_asks_again(offer):
    _note()[2]["No"].clicked()
    saved = config.load_config()
    assert saved.two_languages_asked is True and saved.auto_languages == ""


def test_no_answer_asks_again_later_and_once_more_at_most(offer):
    """Unseen, or out of reach of someone who can't click: asked again after
    three more. The buttons can't be reached from the keyboard, so it
    stops there rather than come back every few dictations."""
    for _ in range(language_offer.OFFER_AFTER):
        offer.dictate(GERMAN)
    offer.dictate(GERMAN)                                   # said while the note showed
    _note()[1](None)
    assert config.load_config().two_languages_asked is False
    for _ in range(language_offer.OFFER_AFTER - 1):
        offer.dictate(GERMAN)
    assert len(offer.shown) == 1
    offer.dictate(GERMAN)
    assert len(offer.shown) == 2
    _note()[1](None)
    assert config.load_config().two_languages_asked is True


def test_unanswered_twice_it_stops_even_when_that_cant_be_saved(offer, monkeypatch):
    def full(**changes):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(config, "save_changes", full)
    for _ in range(language_offer.UNANSWERED_AT_MOST):
        language_offer.answer("en", "de", None)
    for _ in range(language_offer.OFFER_AFTER):
        offer.dictate(GERMAN)
    assert offer.shown == []


def test_the_question_waits_while_the_remember_note_is_read(offer, monkeypatch):
    monkeypatch.setattr(remember_note._note, "current", lambda remember: None)
    for _ in range(language_offer.OFFER_AFTER):
        offer.dictate(GERMAN)
    language_offer._show_now(*offer.shown.pop(), None)
    assert language_offer._note.current is None
    monkeypatch.setattr(remember_note._note, "current", None)
    offer.dictate(GERMAN)
    assert offer.shown == [("en", "de")]


def test_a_newer_note_takes_the_place_of_the_question(offer, monkeypatch):
    """Two notes stacked in one spot, the wrong button under the pointer."""
    _win, finish, _buttons = _note()
    monkeypatch.setattr(language_offer._note, "current", finish)
    win, remember = remember_note._build([Correction("cooper netties", "Kubernetes")], Gtk)
    remember_note._note.show(win, remember, None)
    try:
        assert language_offer._note.current is None
    finally:
        remember(None)


def test_where_it_cant_float_a_notification_says_where_the_setting_is(offer, monkeypatch):
    told = []
    monkeypatch.setattr(language_offer, "gtk_if_it_floats", lambda: None)
    monkeypatch.setattr(language_offer.notify_module, "notify",
                        lambda title, body: told.append((title, body)) or True)
    language_offer._show_now("en", "de", None)
    assert told == [("Do you dictate in German too?",
                     "To have TuxTalk listen for English and German, pick Two or more "
                     "languages under I speak in Preferences → Dictation → Language.")]
    assert config.load_config().two_languages_asked is True


def test_with_no_notification_shown_it_isnt_used_up(offer, monkeypatch):
    """Sway with no notification service: asked once, unseen, never again."""
    monkeypatch.setattr(language_offer, "gtk_if_it_floats", lambda: None)
    monkeypatch.setattr(language_offer.notify_module, "notify", lambda title, body: False)
    language_offer._show_now("en", "de", None)
    assert config.load_config().two_languages_asked is False


@pytest.mark.parametrize("button, said", [("Yes, use both", "Couldn't save your languages"),
                                          ("No", "Couldn't save your answer")])
def test_a_full_disk_says_the_answer_wasnt_saved(offer, monkeypatch, button, said):
    def full(**changes):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(config, "save_changes", full)
    _note()[2][button].clicked()
    assert offer.said == [said]
