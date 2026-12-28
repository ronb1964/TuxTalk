"""The languages TuxTalk offers, with their names, and the one the user
usually dictates in.

The welcome screen's and Preferences' pickers list LANGUAGES. The model
choice (engines/recommend.py), the language limit (engines/language_limit.py) and the text
rules ask effective_language which language a dictation is usually in.
"""
from tuxtalk.i18n import N_, tr
from tuxtalk.language_codes import display_locale, locale_language

# Each language with its English name: the windows show it translated
# (language_name), and whisper.cpp names the language it heard by it
# (language_limit.code_of_name).
LANGUAGES = [
    ("en", N_("English")), ("es", N_("Spanish")), ("fr", N_("French")),
    ("de", N_("German")), ("it", N_("Italian")), ("pt", N_("Portuguese")),
    ("ru", N_("Russian")), ("ja", N_("Japanese")), ("ko", N_("Korean")),
    ("zh", N_("Chinese")), ("ar", N_("Arabic")), ("hi", N_("Hindi")),
    ("nl", N_("Dutch")), ("sv", N_("Swedish")), ("no", N_("Norwegian")),
    ("da", N_("Danish")), ("fi", N_("Finnish")), ("pl", N_("Polish")),
    ("tr", N_("Turkish")), ("he", N_("Hebrew")), ("th", N_("Thai")),
    ("vi", N_("Vietnamese")), ("uk", N_("Ukrainian")), ("cs", N_("Czech")),
    ("hu", N_("Hungarian")), ("ro", N_("Romanian")), ("bg", N_("Bulgarian")),
    ("hr", N_("Croatian")), ("sk", N_("Slovak")), ("sl", N_("Slovenian")),
    ("et", N_("Estonian")), ("lv", N_("Latvian")), ("lt", N_("Lithuanian")),
    ("el", N_("Greek")), ("mt", N_("Maltese")),
]
_NAMES = dict(LANGUAGES)

# Each language's name in itself, so someone who doesn't read English can
# still find theirs in the pickers. Spellings checked against Qt's
# QLocale.nativeLanguageName(), capitalised for a list. No flags: a language
# isn't a country, and a flag can turn political.
_NATIVE = {
    "en": "English", "es": "Español", "fr": "Français", "de": "Deutsch", "it": "Italiano",
    "pt": "Português", "ru": "Русский", "ja": "日本語", "ko": "한국어",
    "zh": "中文", "ar": "العربية", "hi": "हिन्दी", "nl": "Nederlands",
    "sv": "Svenska", "no": "Norsk", "da": "Dansk", "fi": "Suomi",
    "pl": "Polski", "tr": "Türkçe", "he": "עברית", "th": "ไทย",
    "vi": "Tiếng Việt", "uk": "Українська", "cs": "Čeština", "hu": "Magyar",
    "ro": "Română", "bg": "Български", "hr": "Hrvatski", "sk": "Slovenčina",
    "sl": "Slovenščina", "et": "Eesti", "lv": "Latviešu", "lt": "Lietuvių",
    "el": "Ελληνικά", "mt": "Malti",
}


def language_name(code):
    """A language code's name in the windows' language, or the code itself
    if unknown."""
    return tr(_NAMES[code]) if code in _NAMES else code


def language_label(code):
    """How the language pickers show *code*: "Spanish (Español)", the name
    in the windows' language first so the list keeps its order, and alone
    when that is the language's own name ("English" in English)."""
    name, native = language_name(code), _NATIVE.get(code)
    return f"{name} ({native})" if native and native != name else name


def system_language(env=None):
    """ISO 639-1 code of the desktop's language, from the locale variables."""
    return locale_language(display_locale(env)) or "en"


def effective_language(cfg):
    """The usual language: a language picked by hand in Preferences (always
    the latest choice: first run never sets one, and it keeps an existing
    Japanese setup off Parakeet), then the first-run choice, then the
    desktop's language. A setup is recommended for every language dictated
    in (language_limit.dictated), this one among them."""
    if getattr(cfg, "language_mode", "auto") == "manual" and getattr(cfg, "language", ""):
        return cfg.language
    return getattr(cfg, "dictation_language", "") or system_language()
