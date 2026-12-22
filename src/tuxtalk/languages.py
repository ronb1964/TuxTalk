"""The languages TuxTalk offers, with their names, and the one the user
usually dictates in.

The welcome screen's and Preferences' pickers list LANGUAGES. The model
choice (recommend.py), the language limit (language_limit.py) and the text
rules ask effective_language which language a dictation is usually in.
"""
from .i18n import tr
from .language_codes import display_locale, locale_language

# Each language with its name in the windows' language (i18n), which is set
# for good before this module loads.
LANGUAGES = [
    ("en", tr("English")), ("es", tr("Spanish")), ("fr", tr("French")),
    ("de", tr("German")), ("it", tr("Italian")), ("pt", tr("Portuguese")),
    ("ru", tr("Russian")), ("ja", tr("Japanese")), ("ko", tr("Korean")),
    ("zh", tr("Chinese")), ("ar", tr("Arabic")), ("hi", tr("Hindi")),
    ("nl", tr("Dutch")), ("sv", tr("Swedish")), ("no", tr("Norwegian")),
    ("da", tr("Danish")), ("fi", tr("Finnish")), ("pl", tr("Polish")),
    ("tr", tr("Turkish")), ("he", tr("Hebrew")), ("th", tr("Thai")),
    ("vi", tr("Vietnamese")), ("uk", tr("Ukrainian")), ("cs", tr("Czech")),
    ("hu", tr("Hungarian")), ("ro", tr("Romanian")), ("bg", tr("Bulgarian")),
    ("hr", tr("Croatian")), ("sk", tr("Slovak")), ("sl", tr("Slovenian")),
    ("et", tr("Estonian")), ("lv", tr("Latvian")), ("lt", tr("Lithuanian")),
    ("el", tr("Greek")), ("mt", tr("Maltese")),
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
    return _NAMES.get(code, code)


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
