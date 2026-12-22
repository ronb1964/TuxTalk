"""The languages TuxTalk offers. The pickers show each language's own name,
"Spanish (Español)", so someone who doesn't read English finds theirs (no
flags: a language isn't a country), and the usual dictation language follows
the user's choices, then the desktop's."""
import types
import unicodedata

import pytest

from tuxtalk import languages


@pytest.mark.parametrize("code, label", [
    ("en", "English"),
    ("es", "Spanish (Español)"),
    ("ja", "Japanese (日本語)"),
    ("de", "German (Deutsch)"),
    ("ar", "Arabic (العربية)"),
    ("xx", "xx"),                      # unknown: just the code, as before
])
def test_labels(code, label):
    assert languages.language_label(code) == label


def test_every_language_but_english_has_its_own_name():
    missing = [c for c, _ in languages.LANGUAGES if c != "en" and c not in languages._NATIVE]
    assert missing == []


def test_a_label_starts_with_the_name_in_the_windows_language():
    for code, _name in languages.LANGUAGES:
        assert languages.language_label(code).startswith(languages.language_name(code))


def test_no_flags():
    for code, _ in languages.LANGUAGES:
        label = languages.language_label(code)
        assert not any(unicodedata.name(ch, "").startswith("REGIONAL INDICATOR")
                       for ch in label), label


def test_preferences_and_first_run_list_the_same_languages(prefs_window, welcome_window):
    """Preferences had its own flagged list, which also lacked Maltese."""
    every = [languages.language_label(code) for code, _ in languages.LANGUAGES]
    preferences = [row[0] for row in prefs_window(model="small").dictation_tab.speech.language.combo.get_model()]
    first_run = [row[0] for row in welcome_window.setup_card.lang_combo.get_model()]
    assert preferences[2:2 + len(every)] == every    # after auto-detect and Two or more languages
    assert first_run == every


@pytest.mark.parametrize("env,code", [
    ({"LANG": "en_US.UTF-8"}, "en"),
    ({"LANG": "uk_UA.UTF-8"}, "uk"),
    ({"LC_ALL": "ja_JP.UTF-8", "LANG": "en_US.UTF-8"}, "ja"),
    ({"LANG": "C.UTF-8"}, "en"),
    ({"LANG": "sr_RS@latin"}, "sr"),
    ({}, "en"),
    # LANGUAGE (the display language) comes first, as in gettext...
    ({"LANG": "en_US.UTF-8", "LANGUAGE": "de"}, "de"),
    ({"LANG": "en_US.UTF-8", "LANGUAGE": "pt_BR:pt:en"}, "pt"),
    ({"LANG": "en_US.UTF-8", "LANGUAGE": ""}, "en"),
    # ...except when the locale is C, where gettext ignores it.
    ({"LC_ALL": "C", "LANGUAGE": "de"}, "en"),
])
def test_system_language(env, code):
    assert languages.system_language(env) == code


def test_effective_language_order(monkeypatch):
    monkeypatch.setattr(languages, "system_language", lambda env=None: "en")
    cfg = types.SimpleNamespace(dictation_language="", language_mode="manual", language="ja")
    assert languages.effective_language(cfg) == "ja"           # an old manual choice counts
    cfg.dictation_language = "es"
    assert languages.effective_language(cfg) == "ja"           # set in Preferences after first run
    cfg.language_mode = "auto"
    assert languages.effective_language(cfg) == "es"           # otherwise the first-run choice
    cfg2 = types.SimpleNamespace(dictation_language="", language_mode="auto", language="")
    assert languages.effective_language(cfg2) == "en"          # the system locale
