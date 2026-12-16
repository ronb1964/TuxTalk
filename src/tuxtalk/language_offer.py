"""Notice that someone dictates in a second language and ask, once: "Do you
dictate in English and German?", with No and Yes, use both. Yes saves the
two as Two or more languages (auto-detect's list); No, and it never asks
again; no answer, and the count starts over.

Only while one language is set: a dictation of several words heard in
another counts, once a recording, and OFFER_AFTER of them in the same one
bring the question. Whisper says the language it heard (language_limit.Heard);
Parakeet doesn't, so its letters tell Ukrainian, Russian, Bulgarian and Greek
apart, and its little words English from German (text_language). The question
floats like the Remember note (floating_note); where it can't, a notification
says where the setting is, once.
"""
import threading
import unicodedata
from collections import Counter

from gi.repository import GLib

from . import config, language_limit, screen_message, text_language, window_geometry
from . import live_settings as live
from . import notify as notify_module
from .floating_note import FloatingNote, gtk_if_it_floats
from .logger import setup_logger
from .parakeet_alphabets import ALPHABETS
from .recommend import language_name

logger = setup_logger(__name__)

OFFER_AFTER = 3
SHOWN_S = 10
MIN_WORDS = 4
# Scripts written without spaces between words: a dictation's characters there count.
_UNSPACED = ("CJK", "HIRAGANA", "KATAKANA", "THAI", "LAO", "KHMER", "MYANMAR")
MIN_UNSPACED = 8
# Letters only one of the Cyrillic languages Parakeet knows writes; Bulgarian's
# ъ counts only without Russian's, which uses it now and then.
_UKRAINIAN, _RUSSIAN = frozenset("іїєґ"), frozenset("ыэё")


class _Watch:
    """The dictations heard in each other language since the service started,
    counted on the dictation worker and started over from GTK's thread."""

    def __init__(self):
        self.lock = threading.Lock()
        self.heard = Counter()
        self.counted = None      # the recording last counted (recording_state.Message)


_watch = _Watch()
_note = FloatingNote(SHOWN_S)


def notice(text, message) -> None:
    """Count *text*, a dictation typed for the recording *message*, toward
    the question, and ask it once OFFER_AFTER are in one language. On the
    dictation worker."""
    settings = live.settings
    # None before the service has read the settings: nothing is counted then.
    if getattr(settings, "two_languages_asked", True):
        return
    languages = language_limit.dictated(settings)
    if len(languages) != 1:
        return
    usual = languages[0]
    heard = heard_language(text, usual) if several_words(text) else None
    if heard is None or heard == usual:
        return
    with _watch.lock:
        if _watch.counted is message:
            return
        _watch.counted = message
        _watch.heard[heard] += 1
        if _watch.heard[heard] < OFFER_AFTER:
            return
        _watch.heard.clear()
    logger.info(f"{language_name(heard)} heard in {OFFER_AFTER} dictations: asking whether "
                "to add it")
    GLib.idle_add(_show_now, usual, heard, window_geometry.active_window_report())


def several_words(text: str) -> bool:
    """Whether *text* is long enough to tell its language by."""
    unspaced = sum(unicodedata.name(c, "").startswith(_UNSPACED) for c in text)
    return len(text.split()) >= MIN_WORDS or unspaced >= MIN_UNSPACED


def heard_language(text, usual: str) -> str | None:
    """The language *text* was dictated in, where it's plain: the one Whisper
    heard, else (Parakeet) its letters, or English or German by their words
    for someone who dictates in one of them."""
    code = getattr(text, "language", None)
    if code:
        return language_limit.offered_code(code)
    by_letters = _by_letters(text, usual)
    if by_letters or usual not in text_language.LANGUAGES:
        return by_letters
    return text_language.of(text)


def _by_letters(text: str, usual: str) -> str | None:
    """Greek, or the Cyrillic language whose own letters *text* uses, unless
    *usual* is written in that alphabet already."""
    letters = set(text.lower())
    names = {unicodedata.name(c, "").split()[0] for c in letters}
    if "GREEK" in names and usual not in ALPHABETS["GREEK"]:
        return "el"
    if "CYRILLIC" not in names or usual in ALPHABETS["CYRILLIC"]:
        return None
    if letters & _UKRAINIAN:
        return "uk"
    if letters & _RUSSIAN:
        return "ru"
    return "bg" if "ъ" in letters else None


def question(usual: str, heard: str) -> str:
    """What the note asks."""
    return f"Do you dictate in {language_name(usual)} and {language_name(heard)}?"


def answer(usual: str, heard: str, yes: bool | None) -> None:
    """Act on the user's answer: save the two languages, or never ask again;
    None, no answer: the count starts over."""
    if yes is None:
        with _watch.lock:
            _watch.heard.clear()
        return
    if not yes:
        _save(two_languages_asked=True)
        return
    if not _save(language_mode="auto", two_languages_asked=True,
                 auto_languages=language_limit.to_setting([usual, heard])):
        screen_message.show_over_active_window("Couldn't save your languages", low=True)
        return
    logger.info(f"Dictating in {language_name(usual)} and {language_name(heard)} now")
    screen_message.show_over_active_window(
        f"Now listening for {language_name(usual)} and {language_name(heard)}",
        warning=False, low=True)


def _save(**changes) -> bool:
    """config.save_changes(*changes*); whether it could (a full disk, a
    damaged settings file)."""
    try:
        config.save_changes(**changes)
    except (OSError, config.ConfigNotLoadedError) as e:
        logger.warning(f"Couldn't save the languages' answer: {e}")
        return False
    return True


def _show_now(usual, heard, report):
    """GTK-thread half of notice(): the note, or the notification where it
    can't float."""
    Gtk = gtk_if_it_floats()
    if Gtk is None:
        notify_module.notify(
            f"Do you dictate in {language_name(heard)} too?",
            f"To have TuxTalk listen for {language_name(usual)} and {language_name(heard)}, "
            "pick Two or more languages under Language in Preferences → General.")
        _save(two_languages_asked=True)
        return False
    _note.show(*_build(usual, heard, Gtk), report)
    return False


def _build(usual, heard, Gtk):
    """(the note's window, finish), as FloatingNote.build."""
    return _note.build(((question(usual, heard), "100%"),
                        ("TuxTalk then listens for either one.", "65%")),
                       (("No", False), ("Yes, use both", True)),
                       lambda yes: answer(usual, heard, yes), Gtk)
