"""Notice that someone dictates in a second language and ask: "Do you
dictate in English and German?", with No and Yes, use both. Yes saves the
two as Two or more languages (auto-detect's list); No, and it never asks
again; no answer, and the count starts over, twice at most, since the
buttons can't be reached from the keyboard.

Only while one language is set, and one the pickers offer (the list saved
can hold no other): a typed dictation of several words heard in another
counts, once a recording, and OFFER_AFTER of them in the same one bring the
question. Whisper says the language it heard (language_limit.Heard);
Parakeet doesn't, so the letters it wrote, or held back for the user's
alphabets (engine.letters_held_back), tell Ukrainian, Russian, Bulgarian and
Greek apart, and its little words English from German (cursor_language). The
question floats like the Remember note (floating_note), never over it; where
it can't float, a notification says where the setting is, once.
"""
import threading
import unicodedata
from collections import Counter

from gi.repository import GLib

from tuxtalk import config
from tuxtalk.ui import screen_message
from tuxtalk.desktop import window_geometry
from tuxtalk.engines import language_limit
from tuxtalk.text import cursor_language
from tuxtalk.service import live_settings as live
from tuxtalk.ui import notify as notify_module
from tuxtalk.ui.floating_note import FloatingNote, gtk_if_it_floats
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.engines.parakeet_alphabets import ALPHABETS, alphabet_of
from tuxtalk.languages import language_name

logger = setup_logger(__name__)

OFFER_AFTER = 3
UNANSWERED_AT_MOST = 2
SHOWN_S = 10
MIN_WORDS = 4
# Scripts written without spaces between words: a dictation's characters there count.
_UNSPACED = ("CJK", "HIRAGANA", "KATAKANA", "THAI", "LAO", "KHMER", "MYANMAR")
MIN_UNSPACED = 8
# Letters of Ukrainian's and Russian's own among Parakeet's Cyrillic languages.
# Bulgarian writes ъ in most sentences, Russian in a few words, so ъ says
# Bulgarian only without Russian's letters.
_UKRAINIAN, _RUSSIAN = frozenset("іїєґ"), frozenset("ыэё")


class _Watch:
    """The dictations heard in each other language since the service started,
    counted on the dictation worker and started over from GTK's thread."""

    def __init__(self):
        self.lock = threading.Lock()
        self.languages = ()      # the languages set when they were counted
        self.heard = Counter()
        self.counted = None      # the serial of the recording last counted
        self.unanswered = 0


_watch = _Watch()
_note = FloatingNote(SHOWN_S)


def notice(text, message, held: str = "") -> None:
    """Count *text*, a dictation typed for the recording *message*, toward
    the question, and ask it once OFFER_AFTER are in one language. *held* is
    what Parakeet held back from it (engine.letters_held_back). On the
    dictation worker."""
    settings = live.settings
    # None before the service has read the settings: nothing is counted then.
    if getattr(settings, "two_languages_asked", True):
        return
    languages = language_limit.dictated(settings)
    usual = language_limit.offered_code(languages[0]) if len(languages) == 1 else None
    said = held if several_words(held) else text
    heard = heard_language(said, usual) if usual and several_words(said) else None
    with _watch.lock:
        if _watch.languages != languages:
            _watch.languages, _watch.heard = languages, Counter()
        # The limit too: a full disk can keep "don't ask again" from being saved.
        if (heard in (None, usual) or _watch.counted == message.serial
                or _watch.unanswered >= UNANSWERED_AT_MOST):
            return
        _watch.counted = message.serial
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
    if by_letters or usual not in cursor_language.LANGUAGES:
        return by_letters
    return cursor_language.of(text)


def _by_letters(text: str, usual: str) -> str | None:
    """Greek, or the Cyrillic language whose own letters *text* uses, unless
    *usual* is written in that alphabet already."""
    letters = set(text.lower())
    alphabets = {alphabet_of(c) for c in letters}
    if "GREEK" in alphabets and usual not in ALPHABETS["GREEK"]:
        return "el"
    if "CYRILLIC" not in alphabets or usual in ALPHABETS["CYRILLIC"]:
        return None
    if letters & _UKRAINIAN:
        return "uk"
    if letters & _RUSSIAN:
        return "ru"
    return "bg" if "ъ" in letters else None


def question(usual: str, heard: str) -> str:
    """What the note asks."""
    return tr("Do you dictate in {first} and {second}?").format(
        first=language_name(usual), second=language_name(heard))


def answer(usual: str, heard: str, yes: bool | None) -> None:
    """Act on the user's answer: save the two languages, or never ask again;
    None, no answer: asked again after OFFER_AFTER more, unless that was the
    last time (UNANSWERED_AT_MOST). Yes changes nothing when the languages
    were set another way while the note showed: the question no longer fits."""
    if yes is None:
        with _watch.lock:
            _watch.heard.clear()
            _watch.unanswered += 1
            last = _watch.unanswered >= UNANSWERED_AT_MOST
        if last:
            logger.info("The languages question went unanswered again: not asked any more")
            _save(two_languages_asked=True)
        return
    if not yes:
        if not _save(two_languages_asked=True):
            screen_message.show_over_active_window(tr("Couldn't save your answer"), low=True)
        return
    if language_limit.dictated(config.load_config()) != (usual,):
        logger.info("The languages were set while the question showed; left as they are")
        return
    # language too: one set by hand would win over the list (language_and_limit).
    if not _save(language_mode="auto", language="", two_languages_asked=True,
                 auto_languages=language_limit.to_setting([usual, heard])):
        screen_message.show_over_active_window(tr("Couldn't save your languages"), low=True)
        return
    logger.info(f"Dictating in {language_name(usual)} and {language_name(heard)} now")
    screen_message.show_over_active_window(
        tr("Now listening for {first} and {second}").format(
            first=language_name(usual), second=language_name(heard)),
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
    can't float. Not over the Remember note, which is being read: then the
    next dictation in *heard* asks."""
    if _note.another_up():
        with _watch.lock:
            _watch.heard[heard] = max(_watch.heard[heard], OFFER_AFTER - 1)
        return False
    Gtk = gtk_if_it_floats()
    if Gtk is None:
        if notify_module.notify(
                tr("Do you dictate in {language} too?").format(language=language_name(heard)),
                tr("To have TuxTalk listen for {first} and {second}, pick Two or more "
                   "languages under I speak in Preferences → Dictation → Language.").format(
                    first=language_name(usual), second=language_name(heard))):
            _save(two_languages_asked=True)
        return False
    _note.show(*_build(usual, heard, Gtk), report)
    return False


def _build(usual, heard, Gtk):
    """(the note's window, finish), as FloatingNote.build. Its buttons take
    no keyboard focus, which the dictation needs: the last line names
    where the keyboard reaches the same choice."""
    return _note.build(((question(usual, heard), "100%"),
                        (tr("TuxTalk then listens for either one."), "65%"),
                        (tr("Or set it under I speak in Preferences → Dictation → Language."),
                         "65%")),
                       ((tr("No"), False), (tr("Yes, use both"), True)),
                       lambda yes: answer(usual, heard, yes), Gtk)
