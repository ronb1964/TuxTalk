"""Two dictations, one sentence: the second goes on where the first was let
go (service/sentence_join.py), through the real pipeline into a made-up text
box, with a fake speech engine."""
import types

import numpy as np
import pytest
from conftest import next_recording
from typing_rig import fake_desktop

from tuxtalk.ai import cleanup as ai_cleanup
from tuxtalk.commands import voice_commands
from tuxtalk.desktop import focused_window
from tuxtalk.output import backends, keyboard_output, virtual_keyboard
from tuxtalk.service import engine, history, last_dictation, live_settings as live, pipeline
from tuxtalk.service import recording_state as rs
from tuxtalk.text.normalize import LINE_BREAK

SECOND = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]


class Box:
    """The text box with the focus: what's *text* in it, in window *window*,
    and *heard*, what the engine was given to hear and hasn't said yet."""

    def __init__(self):
        self.text, self.window, self.says, self.heard = "", 1, True, []
        self.asked_too_often = False
        self.as_heard_together = lambda: None

    def read(self, cancelled=lambda: False, for_dictation=False):
        return (self.text[-200:], "") if self.says else None

    def hear(self, audio, language):
        if len(self.heard) == 1 and len(audio) > engine.SAMPLE_RATE:
            self.as_heard_together()        # both dictations' audio, with the gap between
        if not self.heard:
            self.asked_too_often = True     # an error here would be caught and logged
            return ""
        return self.heard.pop(0)

    def say(self, *heard, role=None, message=None):
        """One dictation, or with *role* one Type at pause phrase, heard as
        the first of *heard*, together with the one before as the next, and
        as part of the whole sentence, for its final mark, as the last."""
        self.heard = list(heard)
        message = message or next_recording().message
        pipeline.transcribe_and_inject(SECOND, engine.SAMPLE_RATE, False, False, False,
                                       chunk_role=role, message=message)
        assert self.heard == [], "the engine wasn't asked to hear both"
        assert not self.asked_too_often, "the engine was asked to hear both"
        return message


class Keyboard:
    def __init__(self, box):
        self.box = box

    def typeable(self, text):
        return text

    def type_text(self, text):
        check = keyboard_output.checks_before_keys()
        if check is not None:
            check()
        self.box.text += text.replace(LINE_BREAK, "\n")
        return True

    def backspaces(self, count):
        check = keyboard_output.checks_before_keys()
        if check is not None:
            try:
                check()
            except virtual_keyboard.GaveUp:
                return False        # as keyboard_output.send_backspaces
        self.box.text = self.box.text[:-count]
        return True


@pytest.fixture
def box(monkeypatch):
    """English and German dictated on Parakeet into one text editor's window."""
    seen = fake_desktop(monkeypatch)
    seen["class"], box = "org.gnome.TextEditor", Box()
    monkeypatch.setattr(backends, "output_backend", lambda: Keyboard(box))
    monkeypatch.setattr(focused_window, "look", lambda timeout=None: (
        seen["class"], ("tray", str(box.window))))
    monkeypatch.setattr(focused_window, "has_selection", lambda: seen["selected"])
    monkeypatch.setattr(keyboard_output, "text_around_cursor", box.read)
    monkeypatch.setattr(engine, "is_parakeet", lambda: True)
    monkeypatch.setattr(engine, "transcribe", box.hear)
    monkeypatch.setattr(live, "settings", types.SimpleNamespace(auto_languages="en,de"))
    monkeypatch.setattr(live, "chunk_context_marks", True)
    monkeypatch.setattr(live, "ai_engine", None)
    box.select = lambda: seen.update(selected=True)
    return box


@pytest.mark.parametrize("first, second, together, typed", [
    ("I went to the.", "store and bought milk.", "I went to the store and bought milk.",
     "I went to the store and bought milk. "),
    ("I think the new version", "is better.", "I think the new version is better.",
     "I think the new version is better. "),
    ("When I got home,", "it was already dark.", "When I got home, it was already dark.",
     "When I got home, it was already dark. "),
    ("Ich glaube.", "dass das funktioniert.", "Ich glaube, dass das funktioniert.",
     "Ich glaube, dass das funktioniert. "),
    ("Wir brauchen eine", "neue Tastatur.", "Wir brauchen eine neue Tastatur.",
     "Wir brauchen eine neue Tastatur. "),
    ("Do you think that the", "report is ready?", "Do you think that the report is ready?",
     "Do you think that the report is ready? "),
])
def test_a_dictation_that_goes_on_mid_sentence_joins_the_last_one(box, first, second,
                                                                    together, typed):
    box.say(first)
    assert box.text.endswith(". ")      # whole, until what's said next says otherwise
    box.say(second, together)
    assert box.text == typed


@pytest.mark.parametrize("first, second, typed", [
    ("The cat sat down.", "The dog stood up.", "The cat sat down. The dog stood up. "),
    ("Shopping list", "Buy milk.", "Shopping list. Buy milk. "),
    ("Das ist fertig.", "Morgen kommt der Rest.", "Das ist fertig. Morgen kommt der Rest. "),
    ("The report is ready.", "Can you read it?", "The report is ready. Can you read it? "),
    ("That one is mine.", "iPhone cases are here.", "That one is mine. IPhone cases are here. "),
    ("Here is my address.", "ron@example.com", "Here is my address. ron@example.com "),
    # Said, not the engine's: the user ended the sentence.
    ("We went home period", "then we ate.", "We went home. Then we ate. "),
    ("We met in the U.S.", "then we ate.", "We met in the U.S. Then we ate. "),
    # A letter's full stop may be an abbreviation's: it stays, whole.
    ("Dann nehmen wir Plan B.", "der auch gut ist.",
     "Dann nehmen wir Plan B. Der auch gut ist. "),
    ("I need a cable with USB-C.", "and a new charger.",
     "I need a cable with USB-C. And a new charger. "),
    ("Is it ready?", "then we eat.", "Is it ready? Then we eat. "),
    # A mark said on its own joins as it always did.
    ("I went home.", "comma and then he left.", "I went home, and then he left. "),
    ("I went home.", "new line then we ate.", "I went home. \nThen we ate. "),
])
def test_any_other_dictation_is_typed_as_before_and_heard_once(box, first, second, typed):
    box.say(first)
    box.say(second)
    assert box.text == typed


def test_the_full_stop_stays_where_the_engine_hears_two_sentences(box):
    box.say("We went home.")
    box.say("then it rained.", "We went home. Then it rained.")
    assert box.text == "We went home. Then it rained. "


def test_the_full_stop_stays_where_the_two_cant_be_lined_up(box):
    """What was heard together has other words than the dictation: no verdict."""
    box.say("We went home.")
    box.say("then it rained.", "Rent a comb.")
    assert box.text == "We went home. Then it rained. "


def _typed_by_hand(box):
    box.text += "Hello. "


def _sent(box):
    box.text = ""


def _another_window(box):
    box.window, box.text = 2, "I went to the. "


def _the_app_stops_saying(box):
    box.says = False


def _corrected_by_hand(box):
    box.text = "I walked to the. "


@pytest.mark.parametrize("since", [_typed_by_hand, _sent, _another_window,
                                   _the_app_stops_saying, _corrected_by_hand])
def test_nothing_is_taken_back_unless_the_last_dictation_is_still_at_the_cursor(box, since):
    box.say("I went to the.")
    since(box)
    before = box.text
    box.say("store is closed.")
    assert box.text == before + "Store is closed. "


@pytest.mark.parametrize("then", [_typed_by_hand, _the_app_stops_saying, "select"],
                         ids=["typed", "app silent", "selected"])
def test_nor_where_that_changed_while_the_engine_heard_both(box, then):
    box.say("I went to the.")
    box.as_heard_together = lambda: box.select() if then == "select" else then(box)
    box.say("store is closed.", "I went to the store is closed.")
    assert box.text.startswith("I went to the. ") and box.text.endswith("Store is closed. ")


def test_esc_while_the_engine_hears_both_leaves_the_last_dictation_as_it_was(box):
    box.say("I went to the.")
    message = next_recording().message
    box.as_heard_together = lambda: setattr(message, "cancelled", True)
    box.say("store is closed.", "I went to the store is closed.", message=message)
    assert box.text == "I went to the. "


def test_the_words_stay_out_of_a_window_opened_once_the_full_stop_is_gone(box, monkeypatch):
    """They go in only where it was taken back."""
    box.say("I went to the.")

    def erase(self, count):
        box.window, box.text = 2, ""
        return True
    monkeypatch.setattr(Keyboard, "backspaces", erase)
    box.say("store is closed.", "I went to the store is closed.")
    assert box.text == ""


# The questions between the text's last read before the join and the first
# Backspace, in order: up to half a second in all.
QUESTIONS = ["selection", "password field", "password field, right before the keys"]


def _during(monkeypatch, question, then):
    """*then*() happens while *question* is asked. The first asked for a join
    is the selection's."""
    asked = []

    def ask():
        if asked and asked[-1] != "done":
            if QUESTIONS[len(asked) - 1] == question:
                then()
                asked.append("done")
            else:
                asked.append("asked")
        return False

    def selection():
        asked.append("asked")
        return ask()
    monkeypatch.setattr(focused_window, "has_selection", selection)
    monkeypatch.setattr(focused_window, "is_password", lambda **_: ask())


@pytest.mark.parametrize("question", QUESTIONS)
@pytest.mark.parametrize("now, left", [
    ("I went to the. ok", "I went to the. ok store is closed. "),   # typed by hand
    ("We met at", "We met at store is closed. "),       # clicked into another field
])
def test_what_changes_during_the_questions_before_the_backspaces_stays(
        box, monkeypatch, question, now, left):
    """"ok" typed there was deleted instead of the full stop, and words fitted
    to the place before a click ran on: "We met atStore"."""
    box.say("I went to the.")
    _during(monkeypatch, question, lambda: setattr(box, "text", now))
    box.say("store is closed.", "I went to the store is closed.")
    assert box.text.casefold() == left.casefold()


@pytest.mark.parametrize("question", QUESTIONS)
def test_esc_before_the_backspaces_leaves_the_last_dictation_as_it_was(
        box, monkeypatch, question):
    """The user is told it was cancelled, and the words went in all the same."""
    box.say("I went to the.")
    message = next_recording().message
    _during(monkeypatch, question, lambda: setattr(message, "cancelled", True))
    box.say("store is closed.", "I went to the store is closed.", message=message)
    assert message.cancelled and box.text == "I went to the. "


def test_esc_after_the_backspaces_puts_the_full_stop_back(box, monkeypatch):
    """The user is told it was cancelled: the words stay out, and undo still
    knows the dictation before."""
    box.say("I went to the.")
    message, backspaces = next_recording().message, Keyboard.backspaces

    def then_esc(self, count):
        done = backspaces(self, count)
        message.cancelled = True
        return done
    monkeypatch.setattr(Keyboard, "backspaces", then_esc)
    box.say("store is closed.", "I went to the store is closed.", message=message)
    assert box.text == "I went to the. "
    assert last_dictation.on_screen() == rs.state.last_inserted_text == "I went to the. "


def _once_erased(monkeypatch, then):
    """*then*(box) happens right after the full stop is backspaced."""
    backspaces = Keyboard.backspaces

    def erase(self, count):
        done = backspaces(self, count)
        then(self.box)
        return done
    monkeypatch.setattr(Keyboard, "backspaces", erase)


@pytest.mark.parametrize("esc", [False, True], ids=["", "and Esc"])
def test_a_click_after_the_backspaces_gets_nothing_typed_there(box, monkeypatch, esc):
    """Into another field of the same window, as the clipboard was readied:
    the words went in there. Nor does the full stop Esc puts back."""
    kept, told = [], []
    monkeypatch.setattr(history, "add_entry", lambda text, since=None: kept.append(text) or True)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, body: told.append(title))
    box.say("I went to the.")
    message = next_recording().message

    def click(box):
        box.text, message.cancelled = "We met at", esc
    _once_erased(monkeypatch, click)
    box.say("store is closed.", "I went to the store is closed.", message=message)
    assert box.text == "We met at"
    assert kept[-1].strip() == "store is closed."
    assert len(told) == (0 if esc else 1)       # Esc said so itself


@pytest.mark.parametrize("answers", [["I went to the. "], ["I went to the."], [None]],
                         ids=["all of it yet", "some of it yet", "nothing at first"])
def test_an_app_slow_to_show_the_full_stop_gone_gets_the_words_all_the_same(
        box, monkeypatch, answers):
    """Chrome reports its text a moment late, and may not answer meanwhile."""
    late, read = [], box.read
    monkeypatch.setattr(keyboard_output, "text_around_cursor", lambda *a, **k: (
        (text := late.pop(0)) and (text, "")) if late else read())
    box.say("I went to the.")
    _once_erased(monkeypatch, lambda box: late.extend(answers))
    box.say("store is closed.", "I went to the store is closed.")
    assert late == [] and box.text == "I went to the store is closed. "


def test_backspaces_that_stop_partway_leave_two_sentences(box, monkeypatch):
    box.say("I went to the.")

    def one_of_them(self, count):
        box.text = box.text[:-1]
        raise virtual_keyboard.StoppedPartway("backspaces")
    monkeypatch.setattr(Keyboard, "backspaces", one_of_them)
    box.say("store is closed.", "I went to the store is closed.")
    assert box.text == "I went to the. Store is closed. "


def test_a_said_full_stop_stays_though_the_commands_language_changed_since(box, monkeypatch):
    """"Punkt" said with German voice commands, then English ones picked in
    Preferences: read in English, it was no full stop anyone said."""
    monkeypatch.setattr(live, "command_language", "de")
    box.say("Wir gehen Punkt")
    assert box.text == "Wir gehen. "
    monkeypatch.setattr(live, "command_language", "en")
    box.say("dann essen wir.")
    assert box.text == "Wir gehen. Dann essen wir. "


def test_a_snippet_keeps_its_own_full_stop(box, monkeypatch):
    monkeypatch.setattr(live, "commands", {"kind regards": '"Kind regards."'})
    box.say("kind regards")
    box.say("from the team.")
    assert box.text == "Kind regards. From the team. "


def test_undo_takes_the_whole_sentence_the_two_became(box, monkeypatch):
    """It left "We went home" without a full stop, and what was said next ran
    on from it."""
    box.say("We are here. We went home.")
    box.say("then it rained.", "We went home, then it rained.")
    assert last_dictation.on_screen() == box.text
    assert voice_commands.handle_undo("delete last sentence", False, False)
    box.say("Nice weather today.")
    assert box.text == "We are here. Nice weather today. "


def test_undo_after_an_edit_early_in_the_sentence_leaves_the_text_before_it_alone(box):
    """Only the end of a long dictation is read before a join. Its start,
    shortened by hand since, was counted as it had been typed, and undo went
    that much too far, into the user's own text."""
    box.text = "My own note. "
    box.say("We met Alexandra " + "and then somebody else " * 9 + "and went to the")
    assert len(box.text) > 220
    box.text = box.text.replace("Alexandra", "Al")
    box.say("store and bought milk.", "and went to the store and bought milk.")
    assert last_dictation.on_screen() in box.text
    assert voice_commands.handle_undo("delete last sentence", False, False)
    assert box.text.startswith("My own note. We met Al and ") and "milk" not in box.text


def test_a_correction_after_a_join_leaves_the_lines_before_it_alone(box, monkeypatch):
    """"no wait, four" takes back what the two dictations became, not the
    line before that the user shortened: "My own note" lost its end. And
    each dictation keeps its own words in Recent Dictations."""
    monkeypatch.setattr(live, "ai_corrections", True)
    monkeypatch.setattr(live, "ai_engine", object())
    monkeypatch.setattr(ai_cleanup, "fix_self_corrections", lambda text, *_: text.replace(
        "three, no wait, four", "four").replace("three. No wait, four", "four"))
    box.text = "My own note\n"
    box.say("Dear Alexandra comma new line we can meet")
    box.text = box.text.replace("Alexandra", "Al")
    message = box.say("at three.", "We can meet at three.", role="middle")
    box.say("No wait, four.", "At three. No wait, four.", role="last", message=message)
    assert box.text == "My own note\nDear Al,\nWe can meet at four. "
    assert message.said.strip() == "at four."


def test_recent_dictations_leaves_out_the_comma_between_the_two(box, monkeypatch):
    kept = []
    monkeypatch.setattr(history, "add_entry", lambda text, since=None: kept.append(text) or True)
    box.say("Ich glaube.")
    box.say("dass das funktioniert.", "Ich glaube, dass das funktioniert.")
    assert [entry.strip() for entry in kept] == ["Ich glaube.", "dass das funktioniert."]


def test_the_audio_kept_for_the_next_dictation_goes_with_it(box):
    first = box.say("The cat sat down.")
    assert first.heard_last is not None
    second = box.say("The dog stood up.")
    assert first.heard_last is None and second.heard_last is not None


def test_clear_history_takes_that_audio_too(box):
    """The tray's process clears it: the service sees it on its next tick."""
    message = box.say("The cat sat down.")
    last_dictation.let_go_once_cleared()
    assert message.heard_last is not None
    history.clear()
    last_dictation.let_go_once_cleared()
    assert message.heard_last is None


def test_one_of_your_words_keeps_its_capital(box, monkeypatch):
    monkeypatch.setattr(live, "words", ["Store"])
    box.say("I went to the.")
    box.say("store and bought milk.", "I went to the store and bought milk.")
    assert box.text == "I went to the Store and bought milk. "


def test_type_at_pause_joins_the_dictations_on_either_side_of_it(box):
    """A recording that ended in a pause, then one with a pause in it."""
    message = box.say("I went to the.", role="middle")
    box.say(None, role="last", message=message)
    assert box.text == "I went to the. "
    message = box.say("store and paid.", "I went to the store and paid.", role="middle")
    box.say("then we left.", *["store and paid, then we left."] * 2, role="last",
            message=message)
    assert box.text == "I went to the store and paid, then we left. "


@pytest.mark.parametrize("since", ["the first", "the second"])
def test_whisper_whose_small_letters_werent_measured_joins_nothing(box, monkeypatch, since):
    """Nor one it hears after a dictation Parakeet heard."""
    if since == "the first":
        monkeypatch.setattr(engine, "is_parakeet", lambda: False)
    box.say("I went to the.")
    monkeypatch.setattr(engine, "is_parakeet", lambda: False)
    box.say("store and bought milk.")
    assert box.text == "I went to the. Store and bought milk. "
