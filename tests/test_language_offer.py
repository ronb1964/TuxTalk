"""The question about a second language (language_offer.py): TuxTalk hears
a few dictations in another language and asks, once, whether to listen for
both."""
from types import SimpleNamespace

import pytest

from gi.repository import Gtk

from gtk_text import widgets
from tuxtalk import config, language_offer
from tuxtalk import live_settings as live
from tuxtalk import recording_state as rs
from tuxtalk.language_limit import Heard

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
    return SimpleNamespace(shown=shown, said=said,
                           dictate=lambda text: language_offer.notice(text, rs.Message()))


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
    message = rs.Message()
    for _ in range(5):
        language_offer.notice(GERMAN, message)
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


def test_yes_listens_for_both_from_then_on(offer):
    _note()[2]["Yes, use both"].clicked()
    saved = config.load_config()
    assert (saved.language_mode, saved.auto_languages, saved.two_languages_asked) == (
        "auto", "en,de", True)
    assert offer.said == ["Now listening for English and German"]


def test_no_means_it_never_asks_again(offer):
    _note()[2]["No"].clicked()
    saved = config.load_config()
    assert saved.two_languages_asked is True and saved.auto_languages == ""


def test_no_answer_starts_the_count_over(offer):
    """Unseen, or not reachable by someone who can't click: nothing is
    decided, and it can be asked again after three more."""
    for _ in range(language_offer.OFFER_AFTER):
        offer.dictate(GERMAN)
    _note()[1](None)
    assert config.load_config().two_languages_asked is False
    for _ in range(language_offer.OFFER_AFTER - 1):
        offer.dictate(GERMAN)
    assert len(offer.shown) == 1
    offer.dictate(GERMAN)
    assert len(offer.shown) == 2


def test_where_it_cant_float_a_notification_says_where_the_setting_is(offer, monkeypatch):
    told = []
    monkeypatch.setattr(language_offer, "gtk_if_it_floats", lambda: None)
    monkeypatch.setattr(language_offer.notify_module, "notify",
                        lambda title, body: told.append((title, body)))
    language_offer._show_now("en", "de", None)
    assert told == [("Do you dictate in German too?",
                     "To have TuxTalk listen for English and German, pick Two or more "
                     "languages under Language in Preferences → General.")]
    assert config.load_config().two_languages_asked is True


def test_a_full_disk_says_the_languages_werent_saved(offer, monkeypatch):
    def full(**changes):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(config, "save_changes", full)
    _note()[2]["Yes, use both"].clicked()
    assert offer.said == ["Couldn't save your languages"]
