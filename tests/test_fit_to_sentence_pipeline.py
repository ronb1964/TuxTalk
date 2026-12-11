"""A whole dictation, transcribed and typed, fitted into the sentence at
the cursor where the app says what's there (pipeline._read_cursor and
_fit_to_cursor), and typed as always where it doesn't."""
import types

import numpy as np
import pytest

from tuxtalk import (atspi_helper, delivery, engine, focused_window, history, keyboard_output,
                     pipeline, screen_message)
from tuxtalk import live_settings as live
from tuxtalk import recording_state as rs
from tuxtalk import word_cases
from tuxtalk.sentence_fit import WINDOW


@pytest.fixture
def desktop(monkeypatch):
    """What's typed, the window class, and the text around the cursor the
    app reports (*around*, None: the app doesn't say); *reads* counts the
    questions."""
    seen = {"typed": [], "around": None, "reads": 0, "class": None}

    class Keyboard:
        def typeable(self, text):
            return text

        def type_text(self, text):
            seen["typed"].append(text)
            return True

        def backspaces(self, count):
            seen["typed"].append(("backspace", count))
            return True

    def read(cancelled=lambda: False):
        seen["reads"] += 1
        seen["cancelled"] = cancelled
        return seen["around"]

    monkeypatch.setattr(keyboard_output, "output_backend", lambda: Keyboard())
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("type", "test"))
    monkeypatch.setattr(history, "add_entry", lambda text, replaces=None: None)
    monkeypatch.setattr("tuxtalk.notify.notify", lambda title, body: None)
    monkeypatch.setattr("tuxtalk.beeps.beep", lambda on, *tone, **k: None)
    monkeypatch.setattr(screen_message, "show_over_active_window", lambda text, **k: None)
    monkeypatch.setattr(focused_window, "window_class", lambda: seen["class"])
    monkeypatch.setattr(focused_window, "text_around_cursor", read)
    monkeypatch.setattr(atspi_helper, "focused_is_password", lambda *a, **k: False)
    monkeypatch.setattr(live, "usage_stats", False, raising=False)
    monkeypatch.setattr(live, "words", [], raising=False)
    monkeypatch.setattr("tuxtalk.recommend.effective_language", lambda cfg: "en")
    return seen


def dictate(monkeypatch, said, language=None, chunk_role=None):
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: said)
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False, language=language,
                                   chunk_role=chunk_role, message=rs.state.current.message)


def test_a_word_said_into_the_middle_of_a_sentence_joins_it(desktop, monkeypatch):
    desktop["around"] = ("the big ", " dog")
    dictate(monkeypatch, "Very.")
    assert desktop["typed"] == ["very"]


def test_where_the_app_doesnt_say_it_is_typed_as_always(desktop, monkeypatch):
    dictate(monkeypatch, "Very.")
    assert desktop["typed"] == ["Very. "]


def test_esc_during_the_read_is_seen_by_it(desktop, monkeypatch):
    """The read waits while a dictation key is held: Esc meanwhile must end
    that wait, so it asks this dictation whether it was cancelled."""
    desktop["around"] = ("", "")
    dictate(monkeypatch, "Very.")
    assert desktop["cancelled"]() is False
    rs.state.current.message.cancelled = True
    assert desktop["cancelled"]() is True


def test_a_terminal_is_never_asked(desktop, monkeypatch):
    desktop["class"] = "org.gnome.Terminal"
    monkeypatch.setattr(live, "adapt_to_app", False, raising=False)
    desktop["around"] = ("the big ", " dog")
    dictate(monkeypatch, "Very.")
    assert desktop["reads"] == 0


def test_german_keeps_its_capital_mid_sentence(desktop, monkeypatch):
    desktop["around"] = ("der große", "")
    dictate(monkeypatch, "Hund.", language="de")
    assert desktop["typed"] == [" Hund. "]


def test_the_screen_not_the_last_dictation_decides_a_new_sentence(desktop, monkeypatch):
    """The last dictation ended on "and", but the user has since written
    "done. " themselves: the next one starts a sentence."""
    rs.state.continue_mid_sentence = True
    desktop["around"] = ("done. ", "")
    dictate(monkeypatch, "Next one.")
    assert desktop["typed"] == ["Next one. "]


def test_the_last_dictation_still_decides_where_the_app_doesnt_say(desktop, monkeypatch):
    rs.state.continue_mid_sentence = True
    dictate(monkeypatch, "Next one.")
    assert desktop["typed"] == ["next one. "]


def test_a_type_at_pause_phrase_after_one_it_typed_isnt_read_again(desktop, monkeypatch):
    """The keys just typed may not have reached the app yet; carrying on
    from its own phrase is known exactly (continue_mid_sentence)."""
    rs.state.current.message.has_words = True
    desktop["around"] = ("the big ", "")
    monkeypatch.setattr(pipeline.type_at_pause, "resolve_boundary", lambda *a, **k: None,
                        raising=False)
    dictate(monkeypatch, "Very.", chunk_role="middle")
    assert desktop["reads"] == 0


def test_a_correction_takes_the_fitted_start_of_the_phrase_it_replaces(monkeypatch):
    """" meet at three" was fitted into "the big|"; "no wait, four" erases
    it, space and all, so the fixed phrase starts the way it did."""
    from tuxtalk import ai_cleanup, type_at_pause
    monkeypatch.setattr(rs.state, "last_inserted_text", " meet at three. ")
    monkeypatch.setattr(ai_cleanup, "fix_self_corrections", lambda text, engine, keep_um: "Meet at four.")
    monkeypatch.setattr(delivery, "erase_typed", lambda text, what="": True)
    message = types.SimpleNamespace(held_cue="", cancelled=False)
    fixed, taken_back = type_at_pause.correct_across_pause("no wait, four.", message,
                                                           word_cases.lowercased)
    assert (fixed, taken_back) == (" meet at four.", " meet at three. ")


def test_a_corrected_german_noun_keeps_its_capital(monkeypatch):
    from tuxtalk import ai_cleanup, type_at_pause
    monkeypatch.setattr(rs.state, "last_inserted_text", " drei Katzen ")
    monkeypatch.setattr(ai_cleanup, "fix_self_corrections", lambda text, engine, keep_um: "Hunde")
    monkeypatch.setattr(delivery, "erase_typed", lambda text, what="": True)
    message = types.SimpleNamespace(held_cue="", cancelled=False)
    fixed, _ = type_at_pause.correct_across_pause("nein, Hunde", message, None)
    assert fixed == " Hunde"


def test_german_by_the_usual_language_keeps_its_capital(desktop, monkeypatch):
    monkeypatch.setattr("tuxtalk.recommend.effective_language", lambda cfg: "de")
    desktop["around"] = ("der große", "")
    dictate(monkeypatch, "Hund.")
    assert desktop["typed"] == [" Hund. "]


def test_a_held_german_cue_doesnt_make_the_noun_after_it_small(monkeypatch):
    """"nein," held from the phrase before, then "Hunde": with the AI
    changing nothing, the noun keeps its capital."""
    from tuxtalk import ai_cleanup, type_at_pause
    monkeypatch.setattr(rs.state, "last_inserted_text", " drei Katzen ")
    monkeypatch.setattr(ai_cleanup, "fix_self_corrections", lambda text, engine, keep_um: text)
    message = types.SimpleNamespace(held_cue="nein", cancelled=False)
    said, taken_back = type_at_pause.correct_across_pause("Hunde", message, None)
    assert (said, taken_back) == ("nein, Hunde", "")


def cursor_reads(monkeypatch, *texts):
    """The app's text around the cursor at each read, *texts* (before,
    after) cut to the few characters a real read gets."""
    reads = iter([(before[-WINDOW:], after[:WINDOW]) for before, after in texts])
    monkeypatch.setattr(focused_window, "text_around_cursor", lambda cancelled: next(reads))


@pytest.mark.parametrize("after, end", [
    (" dog", []),                   # mid-line: no period, no second space
    ("", [". "]),                   # the end of the line: as always
    (" Then we left.", ["."]),      # before a capital: the period stays
], ids=["mid-line", "end of line", "before a capital"])
def test_type_at_pause_ending_in_a_pause_fits_the_text_after_the_cursor(
        desktop, monkeypatch, after, end):
    """A recording ended in a pause types the mark held back after its last
    phrase. Mid-line it left "the big very.  dog"; the cursor is read once
    more for it."""
    cursor_reads(monkeypatch, ("the big ", after), ("the big very", after))
    dictate(monkeypatch, "Very.", chunk_role="middle")
    dictate(monkeypatch, "", chunk_role="last")
    assert desktop["typed"] == ["very"] + end


def test_type_at_pause_let_go_mid_phrase_fits_the_last_phrases_end(desktop, monkeypatch):
    """The key let go while still talking: the last phrase has words, and its
    end goes before the text after the cursor as a whole dictation's does."""
    cursor_reads(monkeypatch, ("the big ", " dog"), ("the big very", " dog"))
    dictate(monkeypatch, "Very.", chunk_role="middle")
    dictate(monkeypatch, "Old.", chunk_role="last")
    assert desktop["typed"] == ["very", ". ", "Old"]


def test_type_at_pause_never_reads_a_terminal_at_the_end(desktop, monkeypatch):
    """Not even with "Adapt to the app" off: a terminal's text is its prompt."""
    monkeypatch.setattr(live, "adapt_to_app", False)
    desktop["class"] = "org.gnome.Terminal"
    monkeypatch.setattr(focused_window, "look", lambda: ("org.gnome.Terminal", None))
    dictate(monkeypatch, "Very.", chunk_role="middle")
    dictate(monkeypatch, "", chunk_role="last")
    assert desktop["reads"] == 0


@pytest.mark.parametrize(("before", "typed"), [
    ("Is it ready. ", [("backspace", 2), "? "]),
    ("Is it ready ", [("backspace", 1), "? "]),
    ("Is it ready", ["? "]),
    ("In the U.S. ", [("backspace", 1), "? "]),
])
def test_a_mark_said_on_its_own_joins_the_text_before(desktop, monkeypatch, before, typed):
    """"question mark" said after "Is it ready" was dictated: the full stop
    and space after it make way, or it came out "Is it ready. ?"; a full
    stop that isn't a sentence's own stays."""
    desktop["around"] = (before, "")
    dictate(monkeypatch, "Question mark.")
    assert desktop["typed"] == typed


def test_where_the_app_doesnt_say_a_mark_takes_nothing_back(desktop, monkeypatch):
    """The last dictation's text isn't enough: the user may have typed or
    clicked since, and backspaces there would delete their text."""
    monkeypatch.setattr(keyboard_output, "not_where_typed", lambda *a: False)
    monkeypatch.setattr(rs.state, "last_inserted_text", "Is it ready. ")
    dictate(monkeypatch, "Comma.")
    assert desktop["typed"] == [", "]


def test_a_mark_takes_nothing_back_once_the_focus_moved(desktop, monkeypatch):
    """Read in one window or field, the text before isn't the one in front
    of the cursor now."""
    desktop["around"] = ("Is it ready. ", "")
    monkeypatch.setattr(focused_window, "changed", lambda before, after: True)
    dictate(monkeypatch, "Question mark.")
    assert desktop["typed"] == ["? "]


def test_esc_while_the_text_before_is_read_erases_nothing(desktop, monkeypatch):
    """Cancelled then, the mark isn't typed: the full stop before it must
    stay too."""
    reads = []

    def read_then_cancel(cancelled=lambda: False):
        reads.append(True)
        if len(reads) > 1:              # the join's own read, after the fit's
            rs.state.current.message.cancelled = True
        return ("Is it ready. ", "")
    monkeypatch.setattr(focused_window, "text_around_cursor", read_then_cancel)
    dictate(monkeypatch, "Question mark.")
    assert all(not isinstance(key, tuple) for key in desktop["typed"])


@pytest.mark.parametrize(("heard", "typed"), [
    ("Send it tomorrow.", "Send it tomorrow "),
    ("Send it tomorrow period", "Send it tomorrow. "),
    ("Is it ready?", "Is it ready? "),
    ("We met in the U.S.", "We met in the U.S. "),
    ("Period.", ". "),
    ("Neither do I.", "Neither do I "),
])
def test_with_period_at_the_end_never_a_dictation_ends_without_one(desktop, monkeypatch,
                                                                    heard, typed):
    """A full stop said is still typed, and a question mark stays."""
    monkeypatch.setattr(live, "no_final_period", True)
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: heard)
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False, auto_period=False,
                                   message=rs.state.current.message)
    assert desktop["typed"] == [typed]


def test_full_stop_said_after_a_question_takes_its_place(desktop, monkeypatch):
    desktop["around"] = ("Is it ready? ", "")
    dictate(monkeypatch, "Full stop.")
    assert desktop["typed"] == [("backspace", 2), ". "]


def test_the_text_on_either_side_is_kept_with_the_dictation(desktop, monkeypatch):
    """Where it starts and ends, so a name fixed at either end of it can be
    told from the text beyond (correction_watch)."""
    desktop["around"] = ("Notes. ", " Bye.")
    dictate(monkeypatch, "Send it to cooper netties.")
    assert rs.state.current.message.edges == ("Notes. ", " Bye.")


@pytest.fixture
def english_or_german(desktop, monkeypatch):
    """Auto-detect held to English and German, "um" taken out: by the
    settings alone, a dictation may be German, so "um" is a word and a
    capital may be a noun's."""
    monkeypatch.setattr(pipeline, "_languages", lambda language: frozenset({"en", "de"}))
    monkeypatch.setattr(live, "remove_fillers", True)
    monkeypatch.setattr(live, "ai_engine", None)
    return desktop


def test_english_whisper_heard_loses_its_um_with_german_on_the_list(english_or_german,
                                                                    monkeypatch):
    from tuxtalk.language_limit import Heard
    dictate(monkeypatch, Heard("So, um, we should go.", "en"))
    assert english_or_german["typed"] == ["So, we should go. "]


def test_german_whisper_heard_keeps_its_um(english_or_german, monkeypatch):
    from tuxtalk.language_limit import Heard
    dictate(monkeypatch, Heard("Wir treffen uns um 14 Uhr.", "de"))
    assert english_or_german["typed"] == ["Wir treffen uns um 14 Uhr. "]


def test_numbers_follow_the_language_whisper_heard(english_or_german, monkeypatch):
    """English is usual, so numbers were read as English: "um 14 30" became
    "um 1430"."""
    from tuxtalk.language_limit import Heard
    monkeypatch.setattr(live, "numbers_mode", "all")
    monkeypatch.setattr(live, "numbers_language", "en")
    dictate(monkeypatch, Heard("Wir treffen uns um vierzehn Uhr dreißig mit drei Leuten.", "de"))
    assert english_or_german["typed"] == ["Wir treffen uns um 14 Uhr 30 mit 3 Leuten. "]
    english_or_german["typed"].clear()
    dictate(monkeypatch, Heard("Wir treffen uns um 14 30.", "de"))
    assert english_or_german["typed"] == ["Wir treffen uns um 14:30. "]


def test_a_language_off_the_pickers_heard_keeps_the_settings_rules(desktop, monkeypatch):
    """Whisper hears a short English word as Welsh now and then; Welsh's
    rules took a name's capital in the middle of a sentence."""
    from tuxtalk.language_limit import Heard
    monkeypatch.setattr(pipeline, "_languages", lambda language: frozenset({"en"}))
    desktop["around"] = ("I met ", " today")
    dictate(monkeypatch, Heard("Sarah.", "cy"))
    assert desktop["typed"] == ["Sarah"]


def test_an_engine_that_doesnt_say_keeps_the_settings_guess(english_or_german, monkeypatch):
    """Parakeet doesn't say what it heard: "um" may be German's word."""
    dictate(monkeypatch, "Wir treffen uns um 14 Uhr.")
    assert english_or_german["typed"] == ["Wir treffen uns um 14 Uhr. "]


def test_english_whisper_heard_takes_englishs_capitals(english_or_german, monkeypatch):
    """With German possible a capital is left alone (it may be a noun's);
    heard as English, "Hand" in the middle of a sentence goes small."""
    from tuxtalk.language_limit import Heard
    english_or_german["around"] = ("give me a ", " now")
    dictate(monkeypatch, "Hand.")
    assert english_or_german["typed"] == ["Hand"]
    english_or_german["typed"].clear()
    dictate(monkeypatch, Heard("Hand.", "en"))
    assert english_or_german["typed"] == ["hand"]
