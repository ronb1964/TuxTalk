"""Switching the model in Preferences, Dictation, must not crash it.

Ron, 2026-10-20 (0.17 test): Parakeet to small crashed Preferences. Going
between Parakeet and Whisper refills the Language dropdown, whose "changed"
came back to the handler that started the refill, over and over; with CUDA
selected, so did the CUDA entry's new label.
"""
from dataclasses import asdict

import pytest

from gi.repository import Gtk

from tuxtalk.prefs import (prefs, language as prefs_language, speech as prefs_speech,
                           words as prefs_words)
from tuxtalk.config import Settings


def _build(monkeypatch, model, device):
    monkeypatch.setattr(prefs.PreferencesWindow, "load_config",
                        lambda self: {**asdict(Settings()), "model": model, "device": device})
    monkeypatch.setattr(prefs.PreferencesWindow, "cuda_files_present", lambda self: True)
    monkeypatch.setattr(prefs_words, "load_custom_commands", lambda: {})
    monkeypatch.setattr(prefs_words.WordsTab, "_watch_custom_commands_file",
                        lambda self: None)
    monkeypatch.setattr(prefs.PreferencesWindow, "_show_window", lambda self: None)
    return prefs.PreferencesWindow()


def _speech(w):
    return w.dictation_tab.speech


def _entry_labels(combo):
    """The dropdown's entries, {id: what it shows}."""
    return {row[1]: row[0] for row in combo.get_model()}


def _pick_model(w, model):
    combo = _speech(w).model_combo
    for i, row in enumerate(combo.get_model()):
        if row[0] == model:
            combo.set_active(i)
            return
    raise AssertionError(f"no {model} in the Model dropdown")


@pytest.mark.parametrize("start, to, device", [
    ("parakeet-v3", "small", "vulkan"),
    ("parakeet-v3", "small", "cuda"),
    ("small", "parakeet-v3", "cuda"),
])
def test_switching_between_parakeet_and_whisper_settles(monkeypatch, start, to, device):
    w = _build(monkeypatch, start, device)
    hints = []      # the calls that do the work, not the ones a refill turns away
    original = prefs_speech.SpeechSection.update_hint

    def counted(self):
        if not self.language.filling:
            hints.append(1)
        if len(hints) < 50:
            original(self)
    monkeypatch.setattr(prefs_speech.SpeechSection, "update_hint", counted)
    _pick_model(w, to)
    assert len(hints) < 10
    w.window.destroy()


@pytest.mark.parametrize("model", ["parakeet-v3", "small"])
def test_several_languages_is_offered_with_every_model(monkeypatch, model):
    """With Parakeet it keeps to the ticked languages' alphabets: someone who
    speaks English and Russian ticks both. It was left out with Parakeet."""
    w = _build(monkeypatch, model, "vulkan")
    combo = _speech(w).language.combo
    assert "several" in [row[1] for row in combo.get_model()]
    w.window.destroy()


def test_several_languages_comes_right_under_detect_automatically(monkeypatch):
    """At the bottom, below 35 languages, someone who dictates in two never
    saw it and thought only one could be picked (issue #71)."""
    w = _build(monkeypatch, "small", "vulkan")
    entries = [row[1] for row in _speech(w).language.combo.get_model()]
    assert entries[:2] == ["auto", "several"]
    w.window.destroy()


def test_a_new_several_languages_label_doesnt_reopen_the_picker(monkeypatch):
    """Relabelling the selected "English and Spanish" entry fires "changed"; while it
    does, the Language handler must see a refill, not a new pick (Codex
    review of 0.17, the same loop as the CUDA label)."""
    w = _build(monkeypatch, "small", "cpu")
    monkeypatch.setitem(w.config, "auto_languages", "en,es")
    monkeypatch.setattr(Gtk.Dialog, "run", lambda self: Gtk.ResponseType.OK)
    seen = []
    language = _speech(w).language
    language.combo.get_model().connect("row-changed", lambda *_: seen.append(language.filling))
    assert language.pick_several() is True
    assert seen and all(seen)
    w.window.destroy()


def test_detect_automatically_stops_the_several_entry_naming_the_old_list(monkeypatch):
    """Back to Detect automatically, the saved list is cleared and the
    Two or more languages entry stops naming it: it kept naming English
    and German until Preferences was opened again."""
    w = _build(monkeypatch, "parakeet-v3", "vulkan")
    language = _speech(w).language
    monkeypatch.setitem(w.config, "auto_languages", "en,de")
    language.choice = prefs_language.SEVERAL_LANGUAGES
    language.fill()
    assert _entry_labels(language.combo)["several"] == "English and German"
    language.combo.set_active_id("auto")
    assert w.config["auto_languages"] == ""
    assert _entry_labels(language.combo)["several"] == "Two or more languages…"
    w.window.destroy()


def test_unticking_every_language_clears_the_several_label_too(monkeypatch):
    w = _build(monkeypatch, "small", "cpu")
    language = _speech(w).language
    monkeypatch.setitem(w.config, "auto_languages", "en,de")
    language.fill()
    monkeypatch.setattr(type(language), "_ask_languages", lambda self, chosen: [])
    assert language.pick_several() is True
    assert _entry_labels(language.combo)["several"] == "Two or more languages…"
    assert language.combo.get_active_id() == "auto"
    w.window.destroy()


def test_ticking_one_language_is_what_the_window_ticks_next_time(monkeypatch):
    """English and German down to Spanish alone picks Spanish, and opening
    the window again ticks Spanish, not English and German."""
    w = _build(monkeypatch, "small", "cpu")
    language = _speech(w).language
    monkeypatch.setitem(w.config, "auto_languages", "en,de")
    language.fill()
    asked = []

    def ask(self, chosen):
        asked.append(chosen)
        return ["es"]
    monkeypatch.setattr(type(language), "_ask_languages", ask)
    assert language.pick_several() is True
    assert language.combo.get_active_id() == "es"
    language.pick_several()
    assert asked[1] == {"es"}
    assert _entry_labels(language.combo)["several"] == "Two or more languages…"
    w.window.destroy()


def test_hovering_the_dropdown_or_change_list_explains_several_languages(monkeypatch):
    w = _build(monkeypatch, "parakeet-v3", "vulkan")
    language = _speech(w).language
    assert "Two or more languages:" in language.combo.get_tooltip_text()
    assert "Tick the languages you dictate in" in language.several_button.get_tooltip_text()
    # "Change…" says what it changes to a screen reader too.
    assert language.several_button.get_accessible().get_name() == "Change the languages"
    w.window.destroy()
