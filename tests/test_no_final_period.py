"""Period at the end (Preferences → Advanced → Fine-tuning): Always, As
heard, or Never, one dropdown over auto_period and no_final_period. With
Never a dictation's last full stop is left off (dictation_text
.without_final_period), one said is typed, and a Type at pause recording's
last mark is left off too."""
import pytest

from tuxtalk.dictation_text import without_final_period
from tuxtalk.normalize import LINE_BREAK
from tuxtalk.prefs_advanced import AdvancedTab, period_choice


@pytest.mark.parametrize(("typed", "heard", "left"), [
    ("Send it tomorrow. ", "Send it tomorrow.", "Send it tomorrow "),
    ("prof1. ", "prof1.", "prof1 "),
    ("I'll be there at 5. ", "I'll be there at 5.", "I'll be there at 5 "),
    ("Is it ready? ", "Is it ready?", "Is it ready? "),
    ("Hello. See you soon. ", "Hello. See you soon.", "Hello. See you soon "),
    ("\u201cHello.\u201d ", "Hello.", "\u201cHello\u201d "),
    ("John Smith." + LINE_BREAK, "John Smith. New line.", "John Smith" + LINE_BREAK),
    ("Wait... ", "Wait...", "Wait... "),
    ("We met in the U.S. ", "We met in the U.S.", "We met in the U.S. "),
    ("and so on etc. ", "and so on etc.", "and so on etc. "),
    ("See you tomorrow. ", "see you tomorrow period", "See you tomorrow. "),
    ("Hello. ", "Hello fullstop", "Hello. "),
])
def test_never_leaves_off_the_last_full_stop_only(typed, heard, left):
    """The speech model's full stop goes, inside a closing quote or before
    a line break said last too. Question marks, the full stops between
    sentences, an ellipsis and an abbreviation's dot stay, and so does a
    full stop the user said."""
    assert without_final_period(typed, heard, "en") == left


def test_a_german_full_stop_said_is_kept_and_a_quote_closed_the_german_way_is_reached():
    assert without_final_period("Bis morgen. ", "Bis morgen Punkt.", "de") == "Bis morgen. "
    assert without_final_period("Er sagte \u201eHallo.\u201c ", "Er sagte \u201eHallo.\u201c",
                                "de") == "Er sagte \u201eHallo\u201c "


@pytest.fixture
def never(monkeypatch):
    from tuxtalk import live_settings as live
    monkeypatch.setattr(live, "no_final_period", True)
    monkeypatch.setattr(live, "swiss_spelling", False)
    monkeypatch.setattr(live, "numbers_mode", None)


def test_a_tone_rewrite_of_a_dictation_typed_without_one_gets_no_full_stop(never):
    """Type at pause's "make that formal" rewrites the last phrase, typed
    with Never, after the full stop was left off it: the AI puts one back."""
    from tuxtalk import voice_edit
    assert voice_edit._ending_as_before("The cabinets are delayed.", "cabinets are late") == \
        "The cabinets are delayed"
    assert voice_edit._ending_as_before("It is ready.", "It\u2019s ready.") == "It is ready."
    assert voice_edit._ending_as_before("He said \u201cGo.\u201d", "he said \u201cgo.\u201d") == \
        "He said \u201cGo.\u201d"


def test_an_edit_in_code_keeps_the_full_stop_it_leaves(never):
    """Never is about how a dictation ends, not the user's own text: "remove
    the quotes" on a quoted sentence keeps its full stop."""
    from tuxtalk import voice_edit
    assert voice_edit._rewritten('He said "Go home."', "remove the quotes", False) == \
        "He said Go home."


def test_old_settings_keep_their_meaning_in_the_dropdown():
    """The checkbox was auto_period alone: ticked is Always, unticked As heard."""
    assert period_choice({}) == "always"
    assert period_choice({"auto_period": False}) == "as_heard"
    assert period_choice({"auto_period": False, "no_final_period": True}) == "never"


def test_the_dropdown_sets_both_settings():
    changes = []

    class Stub:
        config = {"auto_period": True}
        _period_changed = AdvancedTab._period_changed

        def update_config(self, key, value):
            changes.append((key, value))

    row = AdvancedTab._period_row(Stub())
    label, combo = row.get_children()
    assert combo.get_active_id() == "always"
    combo.set_active_id("never")
    assert changes == [("auto_period", False), ("no_final_period", True)]
    changes.clear()
    combo.set_active_id("as_heard")
    assert changes == [("auto_period", False), ("no_final_period", False)]


SIGN_OFF = {"sign off": '"Thanks."', "best wishes": "Best wishes", "aside": '"(Thanks.)"'}


@pytest.mark.parametrize(("typed", "heard", "left"), [
    ("See you then. Thanks. ", "See you then. Sign off.", "See you then. Thanks. "),
    ("See you then. Thanks. ", "See you then sign off", "See you then. Thanks. "),
    ("See you then. Best wishes. ", "See you then. Best wishes.", "See you then. Best wishes "),
    ("Sign off is at five. ", "Sign off is at five.", "Sign off is at five "),
    ("See you then. (Thanks.) ", "See you then. Aside.", "See you then. (Thanks.) "),
])
def test_never_keeps_the_full_stop_of_a_snippet_typed_as_written(typed, heard, left):
    """A snippet in quotes is typed exactly as written, its own full stop
    too; one without quotes ends like any dictation."""
    assert without_final_period(typed, heard, "en", SIGN_OFF) == left


def _dictated(monkeypatch, heard):
    """What a whole dictation of *heard* types, with Period at the end:
    Never, nothing around the cursor read and typing recorded."""
    import numpy as np
    from tuxtalk import (atspi_helper, delivery, engine, focused_window, history,
                         keyboard_output, pipeline, screen_message)
    from tuxtalk import live_settings as live
    from tuxtalk import recording_state as rs
    typed = []
    keyboard = type("Keyboard", (), {"typeable": lambda self, t: t,
                                     "type_text": lambda self, t: typed.append(t) or True})()
    monkeypatch.setattr(keyboard_output, "output_backend", lambda: keyboard)
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("type", "test"))
    monkeypatch.setattr(history, "add_entry", lambda text, replaces=None: None)
    monkeypatch.setattr("tuxtalk.notify.notify", lambda title, body: None)
    monkeypatch.setattr("tuxtalk.beeps.beep", lambda on, *tone, **k: None)
    monkeypatch.setattr(screen_message, "show_over_active_window", lambda text, **k: None)
    monkeypatch.setattr(focused_window, "window_class", lambda: None)
    monkeypatch.setattr(focused_window, "text_around_cursor", lambda cancelled=None: None)
    monkeypatch.setattr(atspi_helper, "focused_is_password", lambda *a, **k: False)
    monkeypatch.setattr(live, "usage_stats", False, raising=False)
    monkeypatch.setattr(live, "words", [], raising=False)
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: heard)
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False, auto_period=True,
                                   message=rs.state.current.message)
    return typed


def test_a_dictation_ending_in_a_literal_snippet_keeps_its_full_stop(never, monkeypatch):
    from tuxtalk import live_settings as live
    monkeypatch.setattr(live, "commands", SIGN_OFF)
    assert _dictated(monkeypatch, "See you then. Sign off.") == ["See you then. Thanks. "]


def test_a_tone_rewrite_said_at_the_end_is_typed_without_the_ais_full_stop(never, monkeypatch):
    """The words were shaped without one; the AI's rewrite in the tone adds it back."""
    from tuxtalk import live_settings as live
    from tuxtalk import voice_edit
    monkeypatch.setattr(live, "voice_editing", True)
    monkeypatch.setattr(voice_edit, "restyle", lambda text, tone, beeps: "Thank you for your help.")
    assert _dictated(monkeypatch, "Thanks for the help, make that formal.") == [
        "Thank you for your help "]
