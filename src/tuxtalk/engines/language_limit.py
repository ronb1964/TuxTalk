"""Auto-detect, limited to the languages the user speaks.

Whisper's auto-detect picks from 99 languages, and on a short or accented
dictation it can pick the wrong one: Spanish heard as French, a one-word
English "Okay" heard as Welsh, and the words then come out in that language.
Someone who only ever speaks English and Spanish can tick those two
(Preferences → Dictation → Language → I speak →
Two or more languages), and the detection is then held to them.

Whisper scores every language before it writes a word, so the limit costs
nothing while it guesses right: the dictation goes ahead as detected. Only
when its first choice is off the list is it run again, told to use the most
likely language that is on it.

Parakeet has no language setting at all (it decides internally, among its 25
languages), so for it the list only holds it to their alphabets
(engines/parakeet_alphabets.py). Preferences says so next to the list.

The setting is stored as text, "en,es", like every other setting in
config.toml; "" means any language.

possible_languages says which languages a dictation may be in, from the
same settings, for the text rules that depend on it (capitals, "um") and
Parakeet's alphabets. Whisper says which one it heard (Heard), and that
is used instead where it does.
"""
from tuxtalk import languages
from tuxtalk.i18n import tr
from tuxtalk.language_codes import locale_language
from tuxtalk.languages import LANGUAGES
from tuxtalk.logger import setup_logger
from tuxtalk.plain_words import listed

logger = setup_logger(__name__)

# The languages the pickers offer, and so the only ones a list may hold.
KNOWN = frozenset(code for code, _name in LANGUAGES)


def parse(setting):
    """The language codes in *setting* ("en, es"), known ones only, in order,
    without repeats. () for "" or a list with nothing usable in it."""
    codes = []
    for part in (setting or "").split(","):
        code = part.strip().lower()
        if code in KNOWN and code not in codes:
            codes.append(code)
    return tuple(codes)


def chosen_languages(cfg, language) -> frozenset[str] | None:
    """The languages ("en", "de") the user said a dictation by *cfg* is in:
    *language*, its own (None or "": auto-detect's), else *cfg*'s auto-detect
    list; None where auto-detect may pick any language."""
    if language:
        return frozenset({locale_language(language)})
    return frozenset(parse(getattr(cfg, "auto_languages", ""))) or None


def dictated(cfg) -> tuple[str, ...]:
    """The languages *cfg* dictates in, for the setup recommended
    (recommend.recommend): a language picked by hand, else those ticked
    under Two or more languages, else the usual one
    (languages.effective_language)."""
    if getattr(cfg, "language_mode", "auto") == "manual" and getattr(cfg, "language", ""):
        return (cfg.language,)
    return parse(getattr(cfg, "auto_languages", "")) or (languages.effective_language(cfg),)


def possible_languages(cfg, language) -> frozenset[str]:
    """The languages ("en", "de") a dictation by *cfg* may be in: *language*,
    its own (None or "": auto-detect's), else *cfg*'s auto-detect list, else
    the usual one (languages.effective_language). The engine may still hear
    another language when nothing limits it (Parakeet, Whisper with no
    list); the usual one is the best guess there, as for the capitals."""
    from tuxtalk.text.sentence_fit import dictation_languages
    return frozenset(dictation_languages(language, parse(getattr(cfg, "auto_languages", "")),
                                         languages.effective_language(cfg)))


class Heard(str):
    """Text an engine heard, with *language*, the language Whisper heard it
    in ("de"): None where the engine doesn't say (Parakeet). A str, so what
    reads only the text needn't know."""
    language: str | None = None

    def __new__(cls, text: str, language: str | None):
        heard = super().__new__(cls, text)
        heard.language = language
        return heard


def offered_code(code) -> str | None:
    """*code*, a language an engine heard, when the pickers offer it; else
    None, for anything else too (a damaged saved list). faster-whisper names
    any of its 99, and a short English "Okay" heard as Welsh would take
    Welsh's rules, its names' capitals lost."""
    return code if isinstance(code, str) and code in KNOWN else None


def heard_in(texts) -> frozenset[str]:
    """The languages Whisper heard *texts* in (Heard): better than
    possible_languages' guess for the text rules, as auto-detect picks for
    each. Empty where none says (Parakeet, or text from elsewhere). Only the
    pickers' languages (offered_code)."""
    return frozenset(code for text in texts
                     if (code := offered_code(getattr(text, "language", None))))


# whisper.cpp names the language it heard in full, in English ("german").
_CODES_BY_NAME = {name.lower(): code for code, name in LANGUAGES}


def code_of_name(name) -> str | None:
    """whisper.cpp's name for a language as its code ("german" -> "de");
    None for one the pickers don't offer."""
    return _CODES_BY_NAME.get((name or "").lower())


def to_setting(codes):
    """The config text for *codes*: "en,es", in the pickers' order."""
    chosen = set(codes)
    return ",".join(code for code, _name in LANGUAGES if code in chosen)


def describe(codes, limit=3):
    """How Preferences shows a list: "Any language", "English and Spanish",
    "English, Spanish and French", or "English, Spanish, French and 2 more"."""
    if not codes:
        return tr("Any language")
    names = [languages.language_name(c) for c in codes]
    if len(names) <= limit:
        return listed(names)
    return tr("{languages} and {count} more").format(languages=", ".join(names[:limit]),
                                                      count=len(names) - limit)


def forced_language(codes):
    """With exactly one language on the list there is nothing to detect:
    that language is used, the same as choosing it by hand. None otherwise."""
    return codes[0] if len(codes) == 1 else None


def best_allowed(probabilities, codes):
    """The language on *codes* that Whisper scored highest, from its
    {code: probability} scores. A language missing from the scores counts
    as 0, so the first one on the list wins a tie at nothing."""
    return max(codes, key=lambda c: (probabilities.get(c, 0.0), -codes.index(c)))


def redirect(detected, probabilities, codes):
    """The language to run Whisper again with, or None to keep its own pick.

    None when there is no list, or when *detected* is on it."""
    if not codes or detected in codes:
        return None
    return best_allowed(probabilities, codes)


def language_and_limit(language, codes):
    """(language, limit_to) for one transcription, dictation or a file: a
    language chosen by hand is used as it is; otherwise a list of one is
    that language, and a longer list holds auto-detect to it."""
    if not language:
        language = forced_language(codes)
    return (language, ()) if language else (None, tuple(codes))


def whisper_held_to(transcribe, audio, language, limit_to, **options):
    """faster-whisper's (segments, info) for *audio*, run again in the
    likeliest language on *limit_to* when it detected one that isn't.
    *transcribe* is the model's transcribe. It detects the language before
    it decodes a word (segments is a generator), so starting again costs
    only that detection, and only when its pick is off the list."""
    segments, info = transcribe(audio, language=language, **options)
    if not limit_to:
        return segments, info
    better = redirect(info.language, dict(info.all_language_probs or ()), limit_to)
    if better:
        logger.info(f"Language: Whisper heard {info.language}, which isn't on your list; "
                    f"using {better}")
        segments, info = transcribe(audio, language=better, **options)
    return segments, info
