"""What a dictation's words go through before they're typed: the snippets
and Your Words (text/custom_commands.py), the spoken-command rules, filler words,
numbers as digits, punctuation, plain text for terminals and code editors,
and the AI's self-corrections when they're on.

What the user's settings say comes in as *settings*: anything with
live_settings' names (commands, words, numbers_mode, numbers_language,
command_language, remove_fillers, ai_corrections, ai_engine, swiss_spelling,
no_final_period, loggable), and
live_settings itself in the service. Whether the dictation carries on the
last sentence is the caller's to say, since that depends on the window."""
import re
from collections.abc import Callable

from tuxtalk.text import custom_commands, word_cases
from tuxtalk.logger import setup_logger
from tuxtalk.text.normalize import (
    LINE_BREAK,
    SAID_MARKS,
    address_alone,
    append_auto_punct,
    leading_line_breaks,
    normalize_text,
    plain_for_app,
    straight_quotes,
    swiss_spelling,
    without_french_spaces,
)
from tuxtalk.text.sentence_fit import MARKS, is_abbreviation_stop

logger = setup_logger(__name__)


def has_quoted_snippet(text: str, settings) -> bool:
    """Whether *text* says a custom command whose snippet is in quotes, typed
    exactly as written (custom_commands.apply)."""
    return bool(custom_commands.apply(text, settings.commands, settings.words)[1])


def apply_custom_commands(text: str, settings) -> tuple[str, dict[str, str]]:
    """The user's custom voice commands applied to the transcribed *text*
    (custom_commands.apply), with Your Words."""
    result, protected = custom_commands.apply(text, settings.commands, settings.words)
    if result != text:
        logger.info(f"Custom commands applied: {settings.loggable(text)} -> "
                    f"{settings.loggable(result)}")
    return result, protected


def numbers_to_digits(text: str, settings, languages=frozenset()) -> str:
    """*text* with spoken numbers as digits, when that option is on, read in
    the usual language, or in the one language the dictation can be in
    (*languages*, as clean_up's) when that's another: Whisper heard German
    though English is usual, and "um 14 30" isn't one number."""
    if not settings.numbers_mode:
        return text
    from tuxtalk.language_codes import locale_language
    from tuxtalk.text.spoken_numbers import to_digits
    language = settings.numbers_language
    if len(languages) == 1 and locale_language(language) not in languages:
        (language,) = languages
    return to_digits(text, language, small_as_words=settings.numbers_mode == "small_as_words")


# A made-up word put before a dictation to see whether it starts with a
# mark said aloud: the normalizer drops the marks a line starts with (the
# engine's strays), and after a word it keeps them.
_PROBE = "Zqxv"


# The mark the engine often writes after a word said on its own ("Comma.").
_ENGINE_END = re.compile(rf"(?<=\w)[{re.escape(MARKS)}]\s*$")


def _mark_alone(text: str, lang: str) -> str | None:
    """The mark a dictation of nothing else says ("question mark", "Comma."),
    or None. As said: a comma that ends a dictation is a full stop
    otherwise, and an auto period isn't put after it."""
    said = _ENGINE_END.sub("", text.strip())
    if not said[:1].isalpha():
        return None
    probed = normalize_text(f"{_PROBE} {said}", auto_period=False, lang=lang)
    mark = _after_probe(probed)
    return mark if probed.startswith(_PROBE) and len(mark) == 1 and mark in MARKS else None


def _normalized(text: str, auto_period: bool, lang: str, whole: bool,
                uncapitalise=None, quote_open: bool = False) -> str:
    """normalize_text of *text*, keeping a mark said at its start ("question
    mark", "comma and then he left"), which normalize_text alone drops with
    the engine's stray ones. Only a whole dictation's: a Type at pause
    phrase's marks are type_at_pause's to decide."""
    text_alone = normalize_text(text, auto_period=auto_period, lang=lang,
                                uncapitalise=uncapitalise, quote_open=quote_open)
    if not whole or not text.lstrip()[:1].isalpha():
        return text_alone       # an engine's stray mark comes as the mark itself
    # Asked with no auto-period: that would end the made-up word's line with
    # a full stop of its own where a line break is said first ("new line, ...").
    probed = normalize_text(f"{_PROBE} {text}", auto_period=False, lang=lang)
    # A tuple, so an empty rest isn't "in" it as "" is in a string.
    if probed.startswith(_PROBE) and _after_probe(probed)[:1] in tuple(MARKS):
        return _after_probe(normalize_text(f"{_PROBE} {text}", auto_period=auto_period,
                                           lang=lang, uncapitalise=uncapitalise))
    return text_alone


def _after_probe(probed: str) -> str:
    """What normalize_text made of the words after _PROBE, without the
    no-break space French puts before ? ! : and ;, which was the made-up
    word's: "point d'interrogation" said alone typed nothing."""
    return probed[len(_PROBE):].lstrip("\u00a0")


# What can close a sentence after its full stop: quotes (German and
# Bulgarian close with “, Russian with ») and brackets.
_CLOSING = "\"'\u201c\u201d\u2018\u2019\u00bb)]}"
# The full stop a dictation ends with: before the auto-space, what closes
# it, and a line break said last; not one of an ellipsis.
_FINAL_STOP = re.compile(rf"(?<![.\s])\.(?=[{re.escape(_CLOSING)}]*"
                         rf"(?:\s|{re.escape(LINE_BREAK)})*\Z)")
_LAST_WORD = re.compile(r"[\w.]*\Z")
# A full stop the engine wrote itself, after a word (not inside "U.S.").
_ENGINE_STOPS = re.compile(rf"(?<=\w)\.(?=[\s{re.escape(_CLOSING)}]|\Z)")


def ends_with_full_stop(text: str) -> bool:
    """Whether *text* ends with a full stop, what closes it aside."""
    return _FINAL_STOP.search(text) is not None


def _said_last_stop(heard: str, lang: str) -> bool:
    """Whether *heard*, the dictation as the engine wrote it, ends with a
    full stop said ("... period", "full stop", "Punkt"), as the normalizer
    reads it: the engine's own full stops taken off, does one still end it?"""
    said = _ENGINE_STOPS.sub("", heard)
    # _normalized, not normalize_text alone: that drops a mark a line starts
    # with, and with it a "period" said on its own.
    text = _normalized(said, False, lang, True).replace(LINE_BREAK, " ")
    return text.rstrip().rstrip(_CLOSING).endswith(".")


def _snippet_last_stop(heard: str, snippets, words) -> bool:
    """Whether *heard* ends with a snippet (*snippets*, Your Words *words*)
    typed exactly as written whose text ends with a full stop of its own
    ("Thanks.", "(Thanks.)"): the user's, not the speech model's."""
    if not snippets:
        return False
    replaced, protected = custom_commands.apply(heard, snippets, words)
    end = replaced.rstrip().rstrip(".!?,").rstrip()
    return any(end.endswith(placeholder) and ends_with_full_stop(literal)
               for placeholder, literal in protected.items())


def without_final_period(text: str, heard: str, lang: str, snippets=None, words=()) -> str:
    """*text*, ready to type, without the full stop it ends with (Period at
    the end: Never): not an abbreviation's (sentence_fit.is_abbreviation_stop),
    nor one said (_said_last_stop, *heard* in command language *lang*), nor
    a snippet's typed as written (_snippet_last_stop)."""
    found = _FINAL_STOP.search(text)
    if found is None:
        return text
    if is_abbreviation_stop(_LAST_WORD.search(text[:found.start()]).group()) \
            or _said_last_stop(heard, lang) or _snippet_last_stop(heard, snippets, words):
        return text
    return text[:found.start()] + text[found.end():]


def clean_up(text, ai, settings, languages=frozenset()):
    """The cleanup options: the rules first ("um", "the the"), then the AI
    for sentences with a self-correction (unless *ai* is False). *languages*:
    those the dictation may be in, some of which have "um" as a word."""
    from tuxtalk.text.cleanup import clean_fillers_and_repeats, um_is_a_word
    if settings.remove_fillers:
        text = clean_fillers_and_repeats(text, languages)
    if ai and settings.ai_corrections and settings.ai_engine is not None:
        from tuxtalk.ai import cleanup as ai_cleanup
        text = ai_cleanup.fix_self_corrections(text, settings.ai_engine,
                                               um_is_a_word(languages))
    return text


def _carry_on_sentence(text, uncapitalise, continues, before=""):
    """*text* carrying on the sentence the last dictation left unfinished,
    *before* where known, when *continues* (asked only now, see
    prepare_text) says it does: its first word's capital gone where
    *uncapitalise* allows (I, NASA, Your Words and, in English, a name keep
    theirs; in German, a word the one before makes a noun: "alles Gute")."""
    if not text or continues is None or not continues():
        return text
    carried = word_cases.first_lowercased(text, uncapitalise, before)
    if carried != text:
        logger.info("Lowercased first letter for mid-sentence continuation")
    return carried


def marks_language(settings, heard) -> str:
    """The language whose spoken commands this dictation's words are read
    with: Voice commands' own, or English where Whisper heard (*heard*) it
    in another: with French commands, an English "the point of this"
    became "the period of this". English commands work in every language."""
    lang = settings.command_language
    return "en" if heard and lang not in heard else lang


def _address_on_its_own(processed: str, protected: dict[str, str], lang: str) -> str | None:
    """The dictation typed as the address it is, when nothing else was said
    but line breaks before it ("New line, John at gmail dot com"); None
    otherwise. After the snippets, so "my email" said alone is an address on
    its own too; a quoted one is typed exactly as written."""
    if marks := SAID_MARKS.get(lang):
        processed = marks.join_addresses(processed)
    breaks, said = "", processed
    if not address_alone(custom_commands.restore_protected(processed, protected)):
        breaks, said = leading_line_breaks(processed, lang)
        # Only where the line-break rules agree ("Return to ..." stays words).
        if not breaks or not normalize_text(processed, lang=lang).startswith(breaks):
            return None
    literal = custom_commands.restore_protected(said, protected)
    address = address_alone(literal)
    if address and literal != said:
        # As written, without the engine's full stop after the snippet.
        address = custom_commands.restore_protected(said.rstrip(" .,!?;:"), protected).strip()
    return breaks + address if address else None


def _said_alone(processed: str, protected: dict[str, str], settings, lang: str) -> str | None:
    """What a whole dictation of only an address or only a mark types, as
    it is, with none of the rules for sentences (*lang*'s spoken marks);
    None for anything else."""
    address = _address_on_its_own(processed, protected, lang)
    if address:
        logger.info(f"Normalized text: {settings.loggable(address)} (an address on its own)")
        return address
    mark = not protected and _mark_alone(processed, lang)
    if mark:
        logger.info(f"Normalized text: {settings.loggable(mark)} (a mark said on its own)")
        return mark
    return None


def prepare_text(raw: str, smart_quotes: bool, auto_period: bool, auto_space: bool,
                 app_kind: str = "", ai: bool = True, whole: bool = True, *,
                 settings, continues: Callable[[], bool] | None = None,
                 after_comma=None, carry_on=None, carried: str = "",
                 languages=frozenset(), heard=frozenset(), quote_open: bool = False) -> str:
    """Apply voice commands, normalize, handle mid-sentence, add auto-period/space.

    *app_kind* ("terminal", "code" or ""): the focused app wants plain text
    (no closing period, straight quotes; in a terminal, no starting capital
    either).
    *ai* False skips the AI self-corrections: Type at pause asks the AI about
    a phrase together with the one before it instead (type_at_pause.correct_across_pause).
    *whole* False is a Type at pause phrase, which may be part of a sentence:
    only a whole dictation can be an address said on its own (address_alone).
    *continues*: asked, last thing before the capitals are settled (after
    the AI, which can take seconds: the window may change meanwhile),
    whether it carries on the sentence the last dictation left unfinished
    in the same window, so its first letter is small (_carry_on_sentence).
    *after_comma* and *carry_on* (word_cases.lowercased, set up for the
    dictation's language and Your Words; None to keep every capital) answer
    whether the capital the engine gave a word only for a sentence start may
    go: after a said comma, and carrying on an unfinished sentence,
    *carried*, where known.
    *languages*: those the dictation may be in (language_limit.possible_languages),
    so Remove "um" keeps a plain "um" where it's a word ("um 14 Uhr").
    *heard*: the language Whisper said it heard the dictation in, empty
    where it doesn't say; one other than Voice commands' reads the spoken
    commands in English (marks_language).
    *quote_open*: an earlier phrase of the recording left a quotation open.

    Returns the final text string ready for injection.
    """
    if app_kind:
        # A shell or a compiler doesn't read “curly” quotes as quotes.
        auto_period = smart_quotes = False
    # Quoted replacements come back as placeholder tokens in `protected`
    processed, protected = apply_custom_commands(raw, settings)
    # Your Words, first pass: before tidying, a hyphen inside a word can only
    # have come from the engine ("Tux-Talk"), so it may join here.
    if settings.words:
        from tuxtalk.text.word_spelling import fix_spelling
        processed = fix_spelling(processed, settings.words)
    lang = marks_language(settings, heard)
    alone = whole and _said_alone(processed, protected, settings, lang)
    if alone:
        return alone + (" " if auto_space else "")

    # Normalize text (capitalization, punctuation, etc.). auto_period is passed
    # through because this pass otherwise ends every line with a full stop of
    # its own, and append_auto_punct below would never get to decide.
    text = _normalized(
        processed if smart_quotes else processed.replace("\u201c","\"").replace("\u201d","\""),
        auto_period, lang, whole, after_comma, quote_open)
    # A lone "open quote" or "close quote" becomes a curly quote inside
    # normalize_text, so the preference is applied to its output as well.
    if not smart_quotes:
        text = straight_quotes(text)

    # Optional cleanup, while quoted custom-command replacements are still
    # placeholders, so a literal replacement is never "cleaned". Rules first
    # ("um", "the the"), then the AI for sentences with a self-correction.
    text = clean_up(text, ai, settings, languages)

    # Your Words, second pass: "tux talk" -> "TuxTalk" and iPhone's capitals
    # back after a sentence start made it IPhone. After snippets, so a snippet
    # whose phrase contains the split-up word still matches; while quoted
    # snippets are still placeholders, so a literal one is never touched; and
    # with no hyphen joins, since by now a hyphen means the user said "dash".
    if settings.words:
        from tuxtalk.text.word_spelling import fix_spelling
        text = fix_spelling(text, settings.words, hyphens=False)

    # Spoken numbers as digits. Before the quoted snippets come back, so a
    # literal snippet is typed exactly as written.
    text = numbers_to_digits(text, settings, languages)

    text = without_french_spaces(text, app_kind)
    # Restore quoted (literal) custom command replacements before any further
    # processing so that auto-period/space checks see the real final text.
    text = custom_commands.restore_protected(text, protected)

    # Swiss Standard German writes ss where the engines write ß. Last, so it
    # also covers snippets, Your Words and the AI's corrections.
    if settings.swiss_spelling:
        text = swiss_spelling(text)

    text = _carry_on_sentence(text, carry_on, continues, carried)

    # Auto-period and auto-space. When the utterance ends with a line-break
    # command, the period lands BEFORE the break and no trailing space is
    # added, so "hello new line" leaves no orphan ". " on the next line.
    text = append_auto_punct(text, auto_period, auto_space)
    if whole and settings.no_final_period:
        text = without_final_period(text, raw, lang, settings.commands,
                                    settings.words)
    if app_kind:
        text = plain_for_app(text, app_kind)
    logger.info(f"Normalized text: {settings.loggable(text)}")
    return text
