"""A whole dictation, transcribed and typed, fitted into the sentence at
the cursor where the app says what's there (pipeline._read_cursor and
_fit_to_cursor), and typed as always where it doesn't."""
import re
import types

import pytest
from conftest import FakeClock
from typing_rig import dictate, fake_desktop

from tuxtalk.service import delivery, pipeline
from tuxtalk.desktop import atspi_helper, focused_window
from tuxtalk.output import keyboard_output, backends as output_backends
from tuxtalk.hotkeys import modifier_hotkeys
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.text import cursor_language, word_cases
from tuxtalk.text.normalize import LINE_BREAK
from tuxtalk.text.sentence_fit import WINDOW

# Before typing_rig's fixture puts its own in: the join's read, by budget.
_REAL_TEXT_BEFORE_CURSOR = keyboard_output.text_before_cursor


@pytest.fixture
def desktop(monkeypatch):
    return fake_desktop(monkeypatch)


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


def test_a_dictation_esc_kept_out_leaves_the_carry_on_to_the_next(desktop, monkeypatch):
    """The last one ended on "and"; this one, read for in an app that says,
    was cancelled with nothing typed. The read had cleared the carry-on,
    so the next, in an app that doesn't say, began with a capital."""
    rs.state.continue_mid_sentence = True
    desktop["around"] = ("done and ", "")
    monkeypatch.setattr(pipeline, "_still_wanted", lambda words, job: False)
    dictate(monkeypatch, "Next one.")
    assert desktop["typed"] == [] and rs.state.continue_mid_sentence is True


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
    from tuxtalk.ai import cleanup as ai_cleanup
    from tuxtalk.service import type_at_pause
    monkeypatch.setattr(rs.state, "last_inserted_text", " meet at three. ")
    monkeypatch.setattr(ai_cleanup, "fix_self_corrections", lambda text, engine, keep_um: "Meet at four.")
    monkeypatch.setattr(delivery, "erase_typed", lambda text, what="": delivery.Erased(("gedit", None), True))
    message = types.SimpleNamespace(held_cue="", cancelled=False)
    fixed, taken_back, _ = type_at_pause.correct_across_pause("no wait, four.", message,
                                                              word_cases.lowercased)
    assert (fixed, taken_back) == (" meet at four.", " meet at three. ")


def test_a_corrected_german_noun_keeps_its_capital(monkeypatch):
    from tuxtalk.ai import cleanup as ai_cleanup
    from tuxtalk.service import type_at_pause
    monkeypatch.setattr(rs.state, "last_inserted_text", " drei Katzen ")
    monkeypatch.setattr(ai_cleanup, "fix_self_corrections", lambda text, engine, keep_um: "Hunde")
    monkeypatch.setattr(delivery, "erase_typed", lambda text, what="": delivery.Erased(("gedit", None), True))
    message = types.SimpleNamespace(held_cue="", cancelled=False)
    fixed, _, _ = type_at_pause.correct_across_pause("nein, Hunde", message, None)
    assert fixed == " Hunde"


def test_german_by_the_usual_language_keeps_its_capital(desktop, monkeypatch):
    monkeypatch.setattr("tuxtalk.languages.effective_language", lambda cfg: "de")
    desktop["around"] = ("der große", "")
    dictate(monkeypatch, "Hund.")
    assert desktop["typed"] == [" Hund. "]


def test_a_held_german_cue_doesnt_make_the_noun_after_it_small(monkeypatch):
    """"nein," held from the phrase before, then "Hunde": with the AI
    changing nothing, the noun keeps its capital."""
    from tuxtalk.ai import cleanup as ai_cleanup
    from tuxtalk.service import type_at_pause
    monkeypatch.setattr(rs.state, "last_inserted_text", " drei Katzen ")
    monkeypatch.setattr(ai_cleanup, "fix_self_corrections", lambda text, engine, keep_um: text)
    message = types.SimpleNamespace(held_cue="nein", cancelled=False)
    said, taken_back, _ = type_at_pause.correct_across_pause("Hunde", message, None)
    assert (said, taken_back) == ("nein, Hunde", "")


def cursor_reads(monkeypatch, *texts):
    """The app's text around the cursor at each read, *texts* (before,
    after) cut to the few characters a real read gets."""
    reads = iter([(before[-WINDOW:], after[:WINDOW]) for before, after in texts])
    monkeypatch.setattr(keyboard_output, "text_around_cursor",
                        lambda cancelled, for_dictation=False: next(reads))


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


def test_type_at_pause_phrases_fitted_mid_line_keep_the_space_between_them(desktop, monkeypatch):
    """Punctuation from context off: the first phrase's end was fitted
    before " dog" as a whole dictation's, its space gone, and the next ran
    on: "The big veryold dog"."""
    monkeypatch.setattr(live, "chunk_context_marks", False)
    cursor_reads(monkeypatch, ("The big ", " dog"), ("The big very", " dog"))
    dictate(monkeypatch, "Very.", chunk_role="middle")
    dictate(monkeypatch, "Old.", chunk_role="last")
    assert desktop["typed"] == ["very", " old"]


def test_one_kde_window_named_by_kwin_then_by_x11_keeps_the_space_between(desktop,
                                                                          monkeypatch):
    """Plasma's X11 session: the tray named Kate at the first phrase and X11
    at the next, one window all the same, and the space it was owed went
    missing: "The big veryold dog"."""
    monkeypatch.setattr(live, "chunk_context_marks", False)
    window = [("org.kde.kate", ("tray", "{1}"))]
    monkeypatch.setattr(focused_window, "look", lambda timeout=None: window[0])
    cursor_reads(monkeypatch, ("The big ", " dog"), ("The big very", " dog"))
    dictate(monkeypatch, "Very.", chunk_role="middle")
    window[0] = ("kate", ("compositor", 0x3200007))
    dictate(monkeypatch, "Old.", chunk_role="last")
    # Not its capital: where the next phrase's words fit, two sources' ids
    # can't confirm one window (focused_window.same_window).
    assert [typed.lower() for typed in desktop["typed"]] == ["very", " old"]


def test_a_phrase_typed_as_said_after_all_is_owed_no_space(desktop, monkeypatch):
    """Punctuation from context off: "very" was fitted for one window, its
    space taken, but a click sent "Very. " as said, space and all, and the
    next phrase went in after two spaces."""
    monkeypatch.setattr(live, "chunk_context_marks", False)
    desktop["class"] = "org.gnome.TextEditor"
    window = [("tray", "{1}")]
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    cursor_reads(monkeypatch, ("The big ", " dog"), ("Very. ", ""))
    keyboard = output_backends.output_backend()
    type_text = keyboard.type_text

    def clicked_then_typed(text):
        if text == "very":
            window[0] = ("tray", "{2}")     # the click, as its keys were readied
        return type_text(text)
    keyboard.type_text = clicked_then_typed
    monkeypatch.setattr(output_backends, "output_backend", lambda: keyboard)
    dictate(monkeypatch, "Very.", chunk_role="middle")
    dictate(monkeypatch, "Old.", chunk_role="last")
    assert desktop["typed"][0] == "Very. "
    assert not desktop["typed"][-1].startswith(" ")


def test_the_space_owed_after_a_phrase_isnt_typed_in_another_window(desktop, monkeypatch):
    """Punctuation from context off: "very" was fitted in one window, its
    space taken; the user clicked into another before the next phrase,
    which got that space in front: " Old" at the start of a line there."""
    monkeypatch.setattr(live, "chunk_context_marks", False)
    desktop["class"] = "org.gnome.TextEditor"
    window = [("tray", "{1}")]
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    cursor_reads(monkeypatch, ("The big ", " dog"), ("", ""))
    dictate(monkeypatch, "Very.", chunk_role="middle")
    window[0] = ("tray", "{2}")
    dictate(monkeypatch, "Old.", chunk_role="last")
    assert desktop["typed"] == ["very", "Old. "]


def test_nor_in_front_of_a_middle_phrase_in_another_window(desktop, monkeypatch):
    """A phrase between two others reads no cursor, so no window: the
    space owed in the first window went to the second all the same."""
    monkeypatch.setattr(live, "chunk_context_marks", False)
    desktop["class"] = "org.gnome.TextEditor"
    window = [("tray", "{1}")]
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    cursor_reads(monkeypatch, ("The big ", " dog"), ("", ""))
    dictate(monkeypatch, "Very.", chunk_role="middle")
    window[0] = ("tray", "{2}")
    dictate(monkeypatch, "Old.", chunk_role="middle")
    assert desktop["typed"][1] == "Old. "


def test_a_correction_of_a_fitted_phrase_starts_where_its_backspaces_left_off(desktop,
                                                                               monkeypatch):
    """Punctuation from context off: "meet at three" was fitted mid-line,
    its space taken; "no wait, four" erases it, and the fixed phrase got
    the space back in front: "at  meet at four"."""
    from tuxtalk.ai import cleanup as ai_cleanup
    monkeypatch.setattr(live, "chunk_context_marks", False)
    monkeypatch.setattr(live, "ai_corrections", True)
    monkeypatch.setattr(live, "ai_engine", object())
    monkeypatch.setattr(ai_cleanup, "fix_self_corrections", lambda text, engine, keep_um:
                        "Meet at four." if "wait" in text else text)
    monkeypatch.setattr(delivery, "erase_typed",
                        lambda text, what="": delivery.Erased((desktop["class"], None), True))
    cursor_reads(monkeypatch, ("We ", " today"))
    dictate(monkeypatch, "Meet at three.", chunk_role="middle")
    dictate(monkeypatch, "No wait, four.", chunk_role="middle")
    assert desktop["typed"][0] == "meet at three"
    assert not desktop["typed"][-1].startswith(" ")


def test_a_correction_whose_backspaces_stopped_at_a_click_goes_into_no_other_window(
        desktop, monkeypatch):
    """The backspaces of "no wait, four" stopped as the user clicked into
    another window: "No wait, four." went in there, and the first window
    kept part of its phrase. The notice says to check that text."""
    from tuxtalk.ai import cleanup as ai_cleanup
    from tuxtalk.output import virtual_keyboard
    monkeypatch.setattr(live, "chunk_context_marks", False)
    monkeypatch.setattr(live, "ai_corrections", True)
    monkeypatch.setattr(live, "ai_engine", object())
    monkeypatch.setattr(ai_cleanup, "fix_self_corrections", lambda text, engine, keep_um:
                        "Meet at four." if "wait" in text else text)
    desktop["class"] = "org.gnome.TextEditor"
    window = [("tray", "{1}")]
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    keyboard = output_backends.output_backend()

    def clicked_away(count):
        window[0] = ("tray", "{2}")
        raise virtual_keyboard.StoppedPartway("backspaces", "moved")
    keyboard.backspaces = clicked_away
    monkeypatch.setattr(output_backends, "output_backend", lambda: keyboard)
    dictate(monkeypatch, "Meet at three.", chunk_role="middle")
    dictate(monkeypatch, "No wait, four.", chunk_role="middle")
    assert len(desktop["typed"]) == 1 and "three" in desktop["typed"][0]


def test_a_last_phrase_fitted_for_one_window_goes_as_said_into_another(desktop, monkeypatch):
    """A click into another window as the last phrase's keys were readied:
    it got "Old" without its period, fitted to the first window's text."""
    desktop["class"] = "org.gnome.TextEditor"
    window = [("tray", "{1}")]
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    cursor_reads(monkeypatch, ("the big ", " dog"), ("the big very", " dog"))
    dictate(monkeypatch, "Very.", chunk_role="middle")
    keyboard = output_backends.output_backend()
    type_text = keyboard.type_text

    def clicked_then_typed(text):
        if text.strip(". ") == "Old":
            window[0] = ("tray", "{2}")     # the click, as its keys were readied
        return type_text(text)
    keyboard.type_text = clicked_then_typed
    monkeypatch.setattr(output_backends, "output_backend", lambda: keyboard)
    dictate(monkeypatch, "Old.", chunk_role="last")
    assert desktop["typed"][-1].startswith("Old.")
    assert rs.state.current.message.said.startswith("very. Old.")    # the first phrase kept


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


def test_a_mark_waits_for_a_slow_box_as_long_as_a_dictation_does(desktop, monkeypatch):
    """"period" said after a dictation with Period at the end on Never: a web
    page's box that answers a dictation's read, given longer, but not a
    quick look left the space before it, "the last word ." (#84)."""
    monkeypatch.setattr(live, "no_final_period", True)
    monkeypatch.setattr(rs.state, "last_inserted_text", "the last word ")
    monkeypatch.setattr(keyboard_output, "text_before_cursor", _REAL_TEXT_BEFORE_CURSOR)
    monkeypatch.setattr(modifier_hotkeys, "wait_until_let_go", lambda cancelled: None)
    monkeypatch.setattr(atspi_helper, "text_before_cursor",
                        lambda chars, budget, focused_app:
                        "the last word "[-chars:] if budget >= atspi_helper.FIT_BUDGET_S else None)
    dictate(monkeypatch, "Period.", auto_period=False)
    assert desktop["typed"] == [("backspace", 1), ". "]


def test_a_mark_said_after_a_long_run_of_spaces_takes_none_of_them(desktop, monkeypatch):
    """Spaces lining up a table or code are the user's, not a dictation's:
    only the few right before the cursor count, so none are taken back."""
    desktop["around"] = ("total" + " " * 20, "")
    dictate(monkeypatch, "Period.")
    assert desktop["typed"] == [". "]


@pytest.mark.parametrize("typed, corrected, fixed", [
    (" will go today. ", "Will go tomorrow.", " will go tomorrow."),   # the same word: as typed
    (" will go today. ", "Willow goes today.", " Willow goes today."),  # another word: a name
    (" will go today. ", "WILL GO tomorrow.", " WILL GO tomorrow."),    # more than a capital
    (" iPhone today. ", "IPhone tomorrow.", " iPhone tomorrow."),       # a capital only
    (" ßeta today. ", "SSeta tomorrow.", " ßeta tomorrow."),           # a longer capital
])
def test_a_correction_keeps_a_verb_small_after_the_pronoun_before_it(monkeypatch, typed,
                                                                     corrected, fixed):
    """" will go today" went in small after "so I"; corrected to "Will go
    tomorrow", the same first word stays as it was typed."""
    from tuxtalk.ai import cleanup as ai_cleanup
    from tuxtalk.service import type_at_pause
    monkeypatch.setattr(rs.state, "last_inserted_text", typed)
    monkeypatch.setattr(ai_cleanup, "fix_self_corrections",
                        lambda text, engine, keep_um: corrected)
    monkeypatch.setattr(delivery, "erase_typed",
                        lambda text, what="": delivery.Erased(("gedit", None), True))
    message = types.SimpleNamespace(held_cue="", cancelled=False)
    assert type_at_pause.correct_across_pause("no, tomorrow.", message,
                                              word_cases.lowercased)[0] == fixed


def test_a_mark_said_with_text_selected_takes_nothing_back(desktop, monkeypatch):
    """"Ready. [next]" with "next" selected: the first Backspace would take
    the selection, the second the space, leaving "Ready.?"."""
    desktop["around"], desktop["selected"] = ("Ready. ", ""), True
    dictate(monkeypatch, "Question mark.")
    assert desktop["typed"] == ["? "]


def test_where_the_app_doesnt_say_a_mark_takes_nothing_back(desktop, monkeypatch):
    """The last dictation's text isn't enough: the user may have typed or
    clicked since, and backspaces there would delete their text."""
    monkeypatch.setattr(keyboard_output, "not_where_typed", lambda *a: False)
    monkeypatch.setattr(rs.state, "last_inserted_text", "Is it ready. ")
    dictate(monkeypatch, "Comma.")
    assert desktop["typed"] == [", "]


def test_a_mark_goes_only_into_the_window_its_text_was_taken_back_in(desktop, monkeypatch):
    """The full stop and space were backspaced in one window, then the user
    clicked into another: the mark isn't typed there, away from the text
    it ends."""
    desktop["around"], desktop["class"] = ("Is it ready. ", ""), "org.gnome.TextEditor"
    window = [("tray", "{1}")]
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    keyboard = output_backends.output_backend()
    erase = keyboard.backspaces

    def backspaces(count):
        erased = erase(count)
        window[0] = ("tray", "{2}")     # the click, once they're out
        return erased
    keyboard.backspaces = backspaces
    monkeypatch.setattr(output_backends, "output_backend", lambda: keyboard)
    dictate(monkeypatch, "Question mark.")
    assert desktop["typed"] == [("backspace", 2)]


def test_a_mark_takes_nothing_back_once_the_focus_moved(desktop, monkeypatch):
    """Read in one window or field, the text before isn't the one in front
    of the cursor now."""
    desktop["around"] = ("Is it ready. ", "")
    monkeypatch.setattr(focused_window, "changed", lambda before, after: True)
    dictate(monkeypatch, "Question mark.")
    assert desktop["typed"] == ["? "]


def _reported_late(monkeypatch, late_reads, late, now):
    """The app reports *late* for the first *late_reads* reads (the fit's
    and the join's own count), then *now*: Chromium and Electron show
    the text a moment after it lands. The join reads the last few
    characters. Returns the reads, made so far."""
    reads = []

    def before(cancelled=lambda: False):
        reads.append(True)
        return late if len(reads) <= late_reads else now
    monkeypatch.setattr(keyboard_output, "text_around_cursor",
                        lambda cancelled=lambda: False, for_dictation=False:
                        (before(cancelled), ""))
    monkeypatch.setattr(keyboard_output, "text_before_cursor",
                        lambda cancelled=lambda: False: before(cancelled)[-WINDOW:])
    return reads


def test_a_mark_waits_for_the_app_to_show_the_dictation_just_typed(desktop, monkeypatch):
    """"Is it ready" dictated in Claude Desktop, then "question mark" at
    once: read before the app had the first, the mark took nothing back and
    came out "Is it ready.?"."""
    monkeypatch.setattr(rs.state, "last_inserted_text", "Is it ready. ")
    _reported_late(monkeypatch, 2, "Earlier ", "Is it ready. ")
    dictate(monkeypatch, "Question mark.")
    assert desktop["typed"] == [("backspace", 2), "? "]


@pytest.mark.parametrize("typed, late, now, keys", [
    (" New example", "Past example ", "Past example New example", ["? "]),
    (" New example ", "Past example  ", "Past example New example ", [("backspace", 1), "? "]),
    (" Ready." + LINE_BREAK, " Ready.", " Ready.\n", ["? "]),    # not the line break
])
def test_a_mark_waits_for_a_dictation_that_ends_like_the_text_before_it(desktop, monkeypatch,
                                                                       typed, late, now, keys):
    """"Past example " then "New example" with no space after, or one where
    there were two: the box still showing the first ends in the same
    letters, and the Backspaces for its spaces would take the last "e"."""
    monkeypatch.setattr(rs.state, "last_inserted_text", typed)
    _reported_late(monkeypatch, 2, late, now)
    dictate(monkeypatch, "Question mark.")
    assert desktop["typed"] == keys


def test_a_mark_takes_back_a_web_page_s_no_break_space(desktop, monkeypatch):
    """Chrome and Firefox give a box's last space as U+00A0: "Is it
    ready.\u00a0" is the dictation just typed, and its space goes."""
    monkeypatch.setattr(rs.state, "last_inserted_text", "Is it ready. ")
    _reported_late(monkeypatch, 0, "", "Is it ready.\u00a0")
    dictate(monkeypatch, "Question mark.")
    assert desktop["typed"] == [("backspace", 2), "? "]


def test_a_mark_starts_no_read_past_its_wait_on_a_busy_computer(desktop, monkeypatch):
    """Woken late from its pause, the join doesn't ask the app again: the
    wait is all the mark is held up."""
    clock = FakeClock()
    clock.sleep = lambda seconds: setattr(clock, "now", clock.now + seconds * 3)
    monkeypatch.setattr(pipeline, "time", clock)
    monkeypatch.setattr(pipeline, "CATCH_UP_S", 0.25)
    monkeypatch.setattr(rs.state, "last_inserted_text", "Is it ready. ")
    reads = _reported_late(monkeypatch, 99, "Old one. ", "")
    dictate(monkeypatch, "Question mark.")
    assert desktop["typed"] == [("backspace", 2), "? "] and len(reads) == 2


def test_a_mark_after_the_cursor_moved_waits_only_a_moment(desktop, monkeypatch):
    """Clicked after another sentence since, the text before never ends as
    the last dictation did: the mark joins what's there once the short
    wait is over."""
    monkeypatch.setattr(pipeline, "CATCH_UP_S", 0.25)
    monkeypatch.setattr(rs.state, "last_inserted_text", "Is it ready. ")
    reads = _reported_late(monkeypatch, 99, "Old one. ", "")
    dictate(monkeypatch, "Question mark.")
    assert desktop["typed"] == [("backspace", 2), "? "] and len(reads) > 2


def test_a_mark_in_another_window_doesnt_wait_for_the_last_dictation(desktop, monkeypatch):
    monkeypatch.setattr(rs.state, "last_inserted_text", "Is it ready. ")
    monkeypatch.setattr(rs.state, "last_inserted_window", "kate")
    monkeypatch.setattr(rs.state, "last_inserted_where", ("kate", ("tray", "1")))
    monkeypatch.setattr(focused_window, "look", lambda *a, **k: ("firefox", ("tray", "2")))
    reads = _reported_late(monkeypatch, 99, "Old one. ", "")
    dictate(monkeypatch, "Question mark.")
    assert desktop["typed"] == [("backspace", 2), "? "] and len(reads) == 2


def test_esc_while_the_text_before_is_read_erases_nothing(desktop, monkeypatch):
    """Cancelled then, the mark isn't typed: the full stop before it must
    stay too."""
    reads = []

    def read_then_cancel(cancelled=lambda: False):
        reads.append(True)
        if len(reads) > 1:              # the join's own read, after the fit's
            rs.state.current.message.cancelled = True
        return "Is it ready. "
    monkeypatch.setattr(keyboard_output, "text_around_cursor",
                        lambda cancelled=lambda: False, for_dictation=False:
                        (read_then_cancel(cancelled), ""))
    monkeypatch.setattr(keyboard_output, "text_before_cursor", read_then_cancel)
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
    dictate(monkeypatch, heard, auto_period=False)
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


def test_type_at_pause_keeps_the_text_beside_its_first_phrase(desktop, monkeypatch):
    """The dictation starts where its first phrase went: the text beside a
    later one is the dictation's own."""
    cursor_reads(monkeypatch, ("Notes. ", " Bye."), ("Notes. Send it", " Bye."),
                 ("Notes. Send it to cooper netties", " Bye."))
    dictate(monkeypatch, "Send it.", chunk_role="middle")
    dictate(monkeypatch, "To cooper netties.", chunk_role="last")
    assert rs.state.current.message.edges == ("Notes. ", " Bye.")


@pytest.fixture
def english_or_german(desktop, monkeypatch):
    """Auto-detect held to English and German, "um" taken out: by the
    settings alone, a dictation may be German, so "um" is a word and a
    capital may be a noun's."""
    monkeypatch.setattr(live, "settings", types.SimpleNamespace(auto_languages="en,de"))
    monkeypatch.setattr(live, "remove_fillers", True)
    monkeypatch.setattr(live, "ai_engine", None)
    return desktop


def test_english_whisper_heard_loses_its_um_with_german_on_the_list(english_or_german,
                                                                    monkeypatch):
    from tuxtalk.engines.language_limit import Heard
    dictate(monkeypatch, Heard("So, um, we should go.", "en"))
    assert english_or_german["typed"] == ["So, we should go. "]


def test_german_whisper_heard_keeps_its_um(english_or_german, monkeypatch):
    from tuxtalk.engines.language_limit import Heard
    dictate(monkeypatch, Heard("Wir treffen uns um 14 Uhr.", "de"))
    assert english_or_german["typed"] == ["Wir treffen uns um 14 Uhr. "]


def test_numbers_follow_the_language_whisper_heard(english_or_german, monkeypatch):
    """English is usual, so numbers were read as English: "um 14 30" became
    "um 1430"."""
    from tuxtalk.engines.language_limit import Heard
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
    from tuxtalk.engines.language_limit import Heard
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
    from tuxtalk.engines.language_limit import Heard
    english_or_german["around"] = ("give me a ", " now")
    dictate(monkeypatch, "Hand.")
    assert english_or_german["typed"] == ["Hand"]
    english_or_german["typed"].clear()
    dictate(monkeypatch, Heard("Hand.", "en"))
    assert english_or_german["typed"] == ["hand"]


def test_a_german_word_put_into_german_text_goes_small_set_up_in_english(desktop, monkeypatch):
    """Issue #71: Parakeet doesn't say what it heard and the settings say
    English, whose rules kept "Ganz"; the German sentence it went into says
    German."""
    desktop["around"] = ("Okay, das hat ja schon ", " gut funktioniert. Hier also der nächste")
    dictate(monkeypatch, "Ganz.")
    assert desktop["typed"] == ["ganz"]


def test_an_english_word_put_into_english_text_goes_small_set_up_in_german(desktop, monkeypatch):
    """Issue #71: a German desktop, auto-detect, and "very" put into an
    English sentence kept German's capital."""
    monkeypatch.setattr("tuxtalk.languages.effective_language", lambda cfg: "de")
    desktop["around"] = ("Thank you ", " much for your support.")
    dictate(monkeypatch, "Very.")
    assert desktop["typed"] == ["very"]


def test_one_word_whisper_heard_wrong_follows_the_text_it_goes_into(desktop, monkeypatch):
    """With English and German ticked, a lone "ganz" heard as English took
    English's rules and kept its capital."""
    from tuxtalk.engines.language_limit import Heard
    monkeypatch.setattr(live, "settings", types.SimpleNamespace(auto_languages="en,de"))
    desktop["around"] = ("Okay, das hat ja schon ", " gut funktioniert.")
    dictate(monkeypatch, Heard("Ganz.", "en"))
    assert desktop["typed"] == ["ganz"]


def test_any_english_word_goes_small_in_english_text_with_german_ticked(desktop, monkeypatch):
    """With German possible only a short list of English words went small:
    "Happy" kept its capital in an English sentence."""
    monkeypatch.setattr(live, "settings", types.SimpleNamespace(auto_languages="en,de"))
    desktop["around"] = ("I am really ", " with the results that we got.")
    dictate(monkeypatch, "Happy.")
    assert desktop["typed"] == ["happy"]


def test_a_german_noun_in_german_text_keeps_its_capital_with_english_ticked(desktop, monkeypatch):
    monkeypatch.setattr(live, "settings", types.SimpleNamespace(auto_languages="en,de"))
    desktop["around"] = ("Ich habe mir die ", " verletzt, aber das ist nicht schlimm.")
    dictate(monkeypatch, "Hand.")
    assert desktop["typed"] == ["Hand"]


def test_an_english_word_in_german_text_goes_small_with_both_ticked(desktop, monkeypatch):
    """German text took German's rules alone, which keep any word's capital
    that might be a noun: "Really cool" kept its capital, where 0.28 gave
    "really"."""
    monkeypatch.setattr(live, "settings", types.SimpleNamespace(auto_languages="en,de"))
    desktop["around"] = ("Ich finde das Konzert wirklich ", " und laut.")
    dictate(monkeypatch, "Really cool.")
    assert desktop["typed"] == ["really cool"]


def test_the_text_picks_only_a_language_the_user_dictates_in(desktop, monkeypatch):
    """German picked alone: English text around the cursor doesn't bring
    English's rules, so a word that may be a German noun keeps its capital."""
    desktop["around"] = ("Thank you ", " much for your support.")
    dictate(monkeypatch, "Hund.", language="de")
    assert desktop["typed"] == ["Hund"]


def test_only_the_few_characters_beside_the_dictation_are_kept_for_corrections(desktop,
                                                                             monkeypatch):
    """The longer read the language needs isn't what correction_watch finds
    the dictation's ends by."""
    desktop["around"] = ("We went to the shop and then ", " home again after that.")
    dictate(monkeypatch, "Walked.")
    assert rs.state.current.message.edges == ("nd then ", " home ag")


ANDYS_GERMAN = ("Okay, das hat ja schon ganz gut funktioniert. Hier also der nächste Text. "
                "Etwas länger und wieder sehr unförmlich.")
ANDYS_ENGLISH = "I am really happy with how this turned out, and it works well for me."


def said_again(sentence, word):
    """The text either side of *word* in *sentence* once it's selected, as
    the app reads it: what's typed replaces the selection."""
    at = re.search(rf"(?<= ){word}\b", sentence).start()
    return sentence[:at], sentence[at + len(word):]


@pytest.mark.parametrize("sentence, word", [
    *[(ANDYS_GERMAN, w) for w in ("schon", "ganz", "gut", "funktioniert", "also", "nächste",
                                  "länger", "wieder", "sehr", "unförmlich")],
    *[(ANDYS_ENGLISH, w) for w in ("really", "happy", "with", "how", "turned", "works", "well")],
])
def test_a_word_selected_and_said_again_fits_with_english_and_german_ticked(desktop, monkeypatch,
                                                                         sentence, word):
    """Issue #71's setup: Parakeet, which doesn't say what it heard, with
    English and German both ticked. Each word, selected and said again,
    comes back small, with no period and no extra space."""
    monkeypatch.setattr(live, "settings", types.SimpleNamespace(auto_languages="en,de"))
    desktop["around"] = said_again(sentence, word)
    dictate(monkeypatch, word.capitalize() + ".")
    assert desktop["typed"] == [word]


@pytest.mark.parametrize("word", ["schon", "ganz", "funktioniert", "nächste", "wieder"])
def test_a_german_word_said_again_fits_with_german_picked(desktop, monkeypatch, word):
    desktop["around"] = said_again(ANDYS_GERMAN, word)
    dictate(monkeypatch, word.capitalize() + ".", language="de")
    assert desktop["typed"] == [word]


ANDYS_ENGLISH_ABOVE = ("So I tested it by copying English text in the ticket text box here. "
                       "I then selected different words and dictated them again, and it all "
                       "worked.\n\n")


@pytest.mark.parametrize("word", ["schon", "ganz", "funktioniert", "nächste", "wieder"])
def test_a_german_word_said_again_under_an_english_paragraph_fits(desktop, monkeypatch, word):
    """Issue #71: English text above the German paragraph took the German
    word for English, which kept its capital: the sentence the cursor is in
    decides, not the start of the box."""
    monkeypatch.setattr(live, "settings", types.SimpleNamespace(auto_languages="en,de"))
    before, after = said_again(ANDYS_ENGLISH_ABOVE + ANDYS_GERMAN, word)
    chars = cursor_language.CHARS
    desktop["around"] = before[-chars:], after[:chars]
    dictate(monkeypatch, word.capitalize() + ".")
    assert desktop["typed"] == [word]


def test_an_english_word_in_a_short_sentence_goes_by_the_english_one_before_it(desktop,
                                                                              monkeypatch):
    """"So ... today." says nothing; the English sentence before it does,
    not the German one before that, which outweighed it read as a whole."""
    monkeypatch.setattr(live, "settings", types.SimpleNamespace(auto_languages="en,de"))
    desktop["around"] = ("Ich habe das schon sehr oft gemacht und es geht jetzt. "
                         "I am sure that it works for them. So ", " today.")
    dictate(monkeypatch, "Happy.")
    assert desktop["typed"] == ["happy"]


@pytest.mark.parametrize("phrases", [
    ["The bigger models are better in quality, but they take", "Up to ten seconds on my system."],
    ["It would be great to have the fluent", "Voice input."],
    ["It would be nice to have that for the text model", "As well."],
    ["We are ready for the meeting. Please speak", "Up now."],
    ["I am sure that it works. So", "Happy today."],
    ["We are ready to go. Now take", "Up the slack."],
])
def test_english_carried_across_a_pause_goes_small_with_german_ticked(
        english_or_german, monkeypatch, phrases):
    """Type at pause with English and German ticked (Discussion #83): a
    phrase after a pause isn't fitted to the text at the cursor, so the
    rule for a German noun kept "take Up to 10 seconds". The recording's
    own English says it's English: its last sentence, or where that has
    no little word of either language, the text before it."""
    cursor_reads(monkeypatch, ("", ""))
    for phrase in phrases:
        dictate(monkeypatch, phrase, chunk_role="middle")
    first, second = phrases
    assert "".join(english_or_german["typed"]) == (
        first + " " + second[0].lower() + second[1:].rstrip("."))


@pytest.mark.parametrize("languages", ["en", "en,de"])
def test_will_carried_across_a_pause_after_i_goes_small(desktop, monkeypatch, languages):
    """"so I Will be able to say" (#84): the English list keeps Will's
    capital for the name, and since the recording's English went by it
    (#83), so did a phrase with German ticked."""
    monkeypatch.setattr(live, "settings", types.SimpleNamespace(auto_languages=languages))
    cursor_reads(monkeypatch, ("", ""))
    dictate(monkeypatch, "I use TuxTalk all day long, so I", chunk_role="middle")
    dictate(monkeypatch, "Will be able to say pretty quickly.", chunk_role="middle")
    assert "".join(desktop["typed"]) == (
        "I use TuxTalk all day long, so I will be able to say pretty quickly")


def test_will_said_after_i_at_the_cursor_goes_small(desktop, monkeypatch):
    desktop["around"] = ("all day long, so I ", "")
    dictate(monkeypatch, "Will be able to say pretty quickly.")
    assert desktop["typed"] == ["will be able to say pretty quickly. "]


def test_a_german_noun_carried_across_a_pause_keeps_its_capital_with_english_ticked(
        english_or_german, monkeypatch):
    cursor_reads(monkeypatch, ("", ""))
    dictate(monkeypatch, "Ich habe mir gestern die", chunk_role="middle")
    dictate(monkeypatch, "Hand verletzt.", chunk_role="middle")
    assert "".join(english_or_german["typed"]) == "Ich habe mir gestern die Hand verletzt"


@pytest.mark.parametrize("phrases", [
    ["We are here for the meeting. Meine", "Hand tut weh."],
    ["We are here for the meeting. Ich verletzte meine", "Hand beim Sport."],
    ["Meine", "Hand tut weh."],
    ["Mit der", "Hand."],
    ["We are here for the meeting. Mit der", "Hand."],
])
def test_a_german_noun_after_english_in_the_same_recording_keeps_its_capital(
        english_or_german, monkeypatch, phrases):
    """The sentence carried on counts first: a recording can change
    language, and a German sentence too short to tell keeps the rule for
    its nouns."""
    cursor_reads(monkeypatch, ("", ""))
    for phrase in phrases:
        dictate(monkeypatch, phrase, chunk_role="middle")
    assert "".join(english_or_german["typed"]) == " ".join(phrases).rstrip(".")


def test_english_carried_across_a_pause_goes_small_after_a_clear_history(english_or_german,
                                                                         monkeypatch):
    """A Clear History empties the recording's entry; what's on screen of
    it still says it's English, more than its last phrase can."""
    cursor_reads(monkeypatch, ("", ""))
    dictate(monkeypatch, "I would like to", chunk_role="middle")
    dictate(monkeypatch, "try the new", chunk_role="middle")
    rs.state.current.message.said = ""      # what a Clear History leaves (last_dictation)
    dictate(monkeypatch, "Voice input.", chunk_role="middle")
    assert "".join(english_or_german["typed"]) == "I would like to try the new voice input"


def test_english_carried_across_a_pause_goes_small_after_a_clear_history_and_a_phrase(
        english_or_german, monkeypatch):
    """After the clear a phrase starts the entry afresh, "try the new", too
    little to tell; the screen copy has the whole sentence."""
    cursor_reads(monkeypatch, ("", ""))
    dictate(monkeypatch, "I would like to", chunk_role="middle")
    rs.state.current.message.said = ""      # what a Clear History leaves (last_dictation)
    dictate(monkeypatch, "try the new", chunk_role="middle")
    dictate(monkeypatch, "Voice input.", chunk_role="middle")
    assert "".join(english_or_german["typed"]) == "I would like to try the new voice input"


def test_a_german_word_made_a_noun_by_the_one_before_a_pause_keeps_its_capital(
        english_or_german, monkeypatch):
    cursor_reads(monkeypatch, ("", ""))
    dictate(monkeypatch, "Ich wünsche dir alles", chunk_role="middle")
    dictate(monkeypatch, "Gute zum Geburtstag.", chunk_role="middle")
    assert "".join(english_or_german["typed"]) == "Ich wünsche dir alles Gute zum Geburtstag"


def test_another_window_by_the_first_key_gets_the_words_unfitted(desktop, monkeypatch):
    """Fitted to a browser's "I wrote | yesterday.", then another browser
    window got the focus as the keys were readied: it gets the words as
    heard, not a small first letter and no period made for that sentence."""
    desktop.update({"around": ("I wrote ", " yesterday."), "class": "firefox"})
    window = [("tray", "{a}")]
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    inject = delivery.inject_text

    def switch_then_inject(*args, **kwargs):
        window[0] = ("tray", "{b}")
        return inject(*args, **kwargs)
    monkeypatch.setattr(delivery, "inject_text", switch_then_inject)
    dictate(monkeypatch, "Very.")
    assert desktop["typed"] == ["Very. "]


def test_a_spoken_line_break_stays_out_of_a_terminal_panel_clicked_into_meanwhile(
        desktop, monkeypatch, keyboard):
    """Fitted into Dolphin's text, "very" then a spoken line break went in
    one at a time, and the user clicked into its terminal panel after the
    first: the line break would run what's typed there."""
    desktop["class"], desktop["around"] = "org.kde.dolphin", ("I wrote ", " yesterday.")
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], ("tray", "{1}")))
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", lambda **_: bool(desktop["typed"]))

    def paste(text, **_):
        keyboard_output.checks_before_keys()()
        desktop["typed"].append(text)
        keyboard_output.this_thread.sends += 1     # its paste keys, as the real paste counts
        return True
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("paste", "test"))
    monkeypatch.setattr(keyboard_output, "paste_text", paste)
    dictate(monkeypatch, "Very new line old.")
    assert desktop["typed"] == ["very."] and keyboard.typed_keys() == []


def test_words_whose_window_changed_after_its_check_are_not_typed(desktop, monkeypatch):
    """Plasma's X11 session: fitted for the browser window the tray named,
    then X11 named it by its number and, asked again after the password
    field question, another number, while the tray, behind, still named the
    first window. Another window came after the check, as a popup does: the
    words aren't typed there, fitted or as said."""
    full, tray = focused_window.TRAY_TIMEOUT_S, ("tray", "{1}")
    desktop["class"], desktop["around"] = "firefox", ("the big ", " dog")
    quick, inject, tries = iter([]), delivery.inject_text, []

    def look(timeout=full):
        return desktop["class"], next(quick, tray) if timeout < full else tray

    def begin(*args, **kwargs):
        nonlocal quick
        if not tries:
            quick = iter([("compositor", 101), ("compositor", 202)])
        tries.append(args[0])
        return inject(*args, **kwargs)
    monkeypatch.setattr(focused_window, "look", look)
    monkeypatch.setattr(delivery, "inject_text", begin)
    dictate(monkeypatch, "Very.")
    assert desktop["typed"] == [] and len(tries) == 1
