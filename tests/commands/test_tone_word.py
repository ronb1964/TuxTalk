"""A tone said at the end of a dictation ("..., make that formal") rewrites
the rest before it's typed (TuxTalk Labs, with voice editing on). These pin
which endings count as a tone and what the AI's rewrite must keep."""
import pytest

from tuxtalk.commands.voice_edit_rules import restyle_keeps_facts, tone_at_end


@pytest.mark.parametrize("raw, message, instruction", [
    ("Tell him the cabinets are late, make that formal.", "Tell him the cabinets are late",
     "make this more formal"),
    ("Tell him the cabinets are late. Make that formal.", "Tell him the cabinets are late.",
     "make this more formal"),
    ("see you thursday, make that more professional", "see you thursday",
     "make it sound more professional"),
    ("Thanks for the help, make that sound friendlier.", "Thanks for the help",
     "make it friendlier"),
    ("We start Monday, make that a bit more casual", "We start Monday", "make it more casual"),
    ("Send it back - make that polite", "Send it back", "make this more polite"),
    ("Thanks, MAKE THAT FORMAL!", "Thanks", "make this more formal"),
])
def test_a_tone_at_the_end_is_taken_off_and_names_the_change(raw, message, instruction):
    assert tone_at_end(raw) == (message, instruction)


@pytest.mark.parametrize("raw", [
    # Self-corrections stay corrections: "make that" with a value, not a tone.
    "Meet at three, make that four.",
    "Paint it blue, make that green.",
    # A sentence that says it, with no pause before the phrase.
    "Let's make that formal.",
    "We should make that more casual this year.",
    # Nothing to rewrite.
    "Make that formal.",
    ", make that formal",
    # Not at the end.
    "Make that formal, he said, and left.",
    # Not a tone on the list: shorter is a length, said as "edit that, make it shorter".
    "Thanks, make that spicy.",
    "Thanks for everything you did, make that shorter.",
    # Asked about a tone, not for one: the whole message stays as said.
    "Thanks, make that formal?", "Edit that, make that formal?",
    "",
])
def test_anything_else_is_typed_as_words(raw):
    assert tone_at_end(raw) is None


def test_a_rewrite_that_keeps_every_number_is_used():
    assert restyle_keeps_facts(
        "can you do thursday the 20th at 3:30, it's $1,500",
        "Would Thursday the 20th at 3:30 work for you? The cost is $1500.")


@pytest.mark.parametrize("after", [
    "Would Thursday work for you?",              # the date and time are gone
    "Would Thursday the 21st at 3:30 work? The cost is $1,500.",   # a changed date
    "",
    "   ",
])
def test_a_rewrite_that_loses_a_number_or_says_nothing_is_not(after):
    assert not restyle_keeps_facts("can you do thursday the 20th at 3:30, it's $1,500", after)


LATE = "Please inform him that the cabinets are a week late."


@pytest.mark.parametrize("after", [
    "Could you let him know the cabinets are running a bit late?",   # Ron's test, 0.26
    "Could you let him know the cabinets are a day late?",
    "Could you let him know the cabinets are two weeks late?",
])
def test_a_rewrite_that_changes_an_amount_of_time_is_not_used(after):
    """"a week" has no digit and no number word, so it slipped past the
    number check (CODE_HEALTH 147)."""
    assert not restyle_keeps_facts(LATE, after)


@pytest.mark.parametrize("after", [
    "Could you let him know the cabinets are running a week late?",
    "Could you let him know the cabinets are one week late?",
    "Could you let him know the cabinets will be a week later than planned?",
])
def test_a_rewrite_that_keeps_the_amount_of_time_is_used(after):
    assert restyle_keeps_facts(LATE, after)


def test_a_rewrite_padded_with_made_up_details_is_not_used():
    before = "running late, there in ten"
    padded = ("Dear team, I hope this message finds you well. I wanted to let you know that I "
              "am running slightly behind schedule this morning due to unexpected traffic on "
              "the highway, and I expect to arrive in approximately ten minutes. Best regards.")
    assert not restyle_keeps_facts(before, padded)
    assert restyle_keeps_facts(before, "I am running late and will arrive in ten minutes.")


# --- in a dictation -------------------------------------------------------------------

class _FakeAI:
    """The local AI: ready, answering every edit with *answer*, keeping what it was asked."""

    def __init__(self, answer, ready=True):
        self.answer, self.ready, self.asked = answer, ready, []

    def is_ready(self):
        return self.ready

    def edit(self, text, instruction, keep_lines):
        self.asked.append((text, instruction))
        return self.answer


@pytest.fixture
def dictate(monkeypatch):
    """Voice editing on; dictate(raw, ai, chunk_role=None) runs one dictation
    (or Type at pause phrase) through pipeline.transcribe_and_inject and
    returns what was typed, pressed and shown, in order."""
    import numpy as np

    from tuxtalk.service import delivery, dictation_text, engine, notices, pipeline
    from tuxtalk.desktop import focused_window
    from tuxtalk.commands import voice_commands, voice_edit
    from tuxtalk.service import live_settings as live
    from tuxtalk.service import recording_state as rs

    events = []
    monkeypatch.setattr(live, "voice_editing", True)
    monkeypatch.setattr(live, "press_enter_after", False)
    monkeypatch.setattr(live, "swiss_spelling", False)
    monkeypatch.setattr(dictation_text, "prepare_text", lambda r, *a, **k: r + " ")
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    for handler in ("handle_undo", "handle_navigation", "handle_fix_word"):
        monkeypatch.setattr(voice_commands, handler, lambda *a, **k: False)
    monkeypatch.setattr(focused_window, "window_class", lambda: "brave-browser")
    monkeypatch.setattr(focused_window, "look", lambda: ("brave-browser", None))
    monkeypatch.setattr(notices, "edit_problem", lambda kind, beeps: events.append(kind))
    monkeypatch.setattr(delivery, "inject_text",
                        lambda text, mode, message=None, **_: events.append(("typed", text)) or "ok")
    monkeypatch.setattr(delivery, "press_key_now",
                        lambda key, why, claim=None: events.append(("pressed", key)))
    monkeypatch.setattr(voice_edit, "edit_last_dictation",
                        lambda instruction, *a: events.append(("edit on screen", instruction)))

    def run(raw, ai, chunk_role=None):
        monkeypatch.setattr(live, "ai_engine", ai)
        monkeypatch.setattr(engine, "transcribe", lambda audio, language: raw)
        frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
        pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                                       smart_quotes=False, notify_on=False,
                                       chunk_role=chunk_role, message=rs.state.current.message)
        return events
    return run


def test_the_message_is_typed_already_rewritten_in_the_tone(dictate):
    ai = _FakeAI("Please let him know the cabinets will arrive a week late.")
    events = dictate("tell him the cabinets are a week late, make that formal", ai)
    assert ai.asked == [("tell him the cabinets are a week late", "make this more formal")]
    assert events == [("typed", "Please let him know the cabinets will arrive a week late. ")]


def test_line_breaks_said_before_a_tone_stay_where_they_were(dictate):
    """Row 154: "new paragraph ..., make that formal" came back from the AI
    without its break, so the sentence went on the line before."""
    from tuxtalk.text.normalize import LINE_BREAK
    ai = _FakeAI("Please let me know if you wish to visit.")
    events = dictate(LINE_BREAK * 2 + "let me know if you want to come, make that formal", ai)
    assert ai.asked == [("let me know if you want to come", "make this more formal")]
    assert events == [("typed", LINE_BREAK * 2 + "Please let me know if you wish to visit. ")]


def test_line_breaks_dont_count_toward_the_length_limit(dictate, monkeypatch):
    """Each line break counted as its marker's length, so a tone after a
    dictation of short lines was refused as too long sooner than the same
    text selected."""
    from tuxtalk.ai import cleanup as ai_cleanup
    from tuxtalk.text.normalize import LINE_BREAK
    monkeypatch.setattr(ai_cleanup, "MAX_EDIT_CHARS", 60)
    lines = LINE_BREAK.join(["see you soon"] * 4)       # 51 characters with real breaks
    ai = _FakeAI("\n".join(["See you soon."] * 4))
    events = dictate(lines + ", make that formal", ai)
    assert "tone_not_changed" not in events and len(ai.asked) == 1


def test_a_rewrite_is_never_sent_automatically(dictate, monkeypatch):
    """The AI can change what a sentence means ("under a van" made formal
    came out "under the influence"): the user reads it before it goes."""
    from tuxtalk.service import live_settings as live
    monkeypatch.setattr(live, "press_enter_after", True)
    events = dictate("see you thursday, make that friendlier",
                     _FakeAI("Looking forward to seeing you Thursday!"))
    assert events == [("typed", "Looking forward to seeing you Thursday! ")]


def test_a_key_said_after_the_tone_is_pressed_after_the_rewrite(dictate):
    events = dictate("see you thursday, make that friendlier, press enter",
                     _FakeAI("Looking forward to seeing you Thursday!"))
    assert events == [("typed", "Looking forward to seeing you Thursday!"), ("pressed", "ENTER")]


def test_in_a_terminal_the_rewrite_is_plain_text_like_the_words(dictate, monkeypatch):
    """"Plain text in terminals": "Run the backup." isn't a command there."""
    from tuxtalk.desktop import focused_window
    from tuxtalk.service import live_settings as live
    monkeypatch.setattr(live, "adapt_to_app", True)
    monkeypatch.setattr(focused_window, "window_class", lambda: "org.kde.konsole")
    monkeypatch.setattr(focused_window, "look", lambda: ("org.kde.konsole", None))
    events = dictate("run the backup tonight, make that formal",
                     _FakeAI("Please run the backup tonight."))
    assert events == [("typed", "please run the backup tonight ")]


@pytest.mark.parametrize("ai", [
    None,                                               # the AI is off
    _FakeAI("Anything.", ready=False),                  # still starting
    _FakeAI(None),                                      # no answer
    _FakeAI("We can install it next week."),            # the date is gone
])
def test_when_the_ai_cant_the_words_are_typed_as_spoken_and_the_user_told(dictate, ai):
    events = dictate("can we install it on the 20th, make that formal", ai)
    assert events == ["tone_not_changed", ("typed", "can we install it on the 20th ")]


def test_with_no_full_stop_at_the_end_one_added_is_no_change(dictate, monkeypatch):
    """With Period at the end: Never, the full stop an AI adds isn't typed,
    so a rewrite that only adds one changes nothing, and the user is told."""
    from tuxtalk.service import live_settings as live
    monkeypatch.setattr(live, "no_final_period", True)
    events = dictate("can we install it on the 20th, make that formal",
                     _FakeAI("can we install it on the 20th."))
    assert events == ["tone_not_changed", ("typed", "can we install it on the 20th ")]


def test_with_voice_editing_off_the_phrase_is_words(dictate, monkeypatch):
    from tuxtalk.service import live_settings as live
    monkeypatch.setattr(live, "voice_editing", False)
    ai = _FakeAI("Should not be asked.")
    events = dictate("see you there, make that formal", ai)
    assert ai.asked == []
    assert events == [("typed", "see you there, make that formal ")]


def test_a_self_correction_is_not_a_tone(dictate):
    ai = _FakeAI("Should not be asked.")
    events = dictate("meet at three, make that four", ai)
    assert ai.asked == []
    assert events == [("typed", "meet at three, make that four ")]


def test_type_at_pause_changes_the_recording_on_screen_and_doesnt_send_it(dictate, monkeypatch):
    """The earlier phrases are on screen already: the last one goes in, then
    all of it is changed as "edit that" would, and the automatic Enter waits."""
    from tuxtalk.service import live_settings as live
    monkeypatch.setattr(live, "press_enter_after", True)
    ai = _FakeAI("Should not be asked here.")
    events = dictate("and the paint is ready, make that formal", ai, chunk_role="last")
    assert ai.asked == []
    assert events == [("typed", "and the paint is ready "),
                      ("edit on screen", "make this more formal")]


@pytest.mark.parametrize("changed, pressed", [(True, [("pressed", "ENTER")]), (False, [])])
def test_type_at_pause_presses_a_key_said_after_the_tone_once_it_is_changed(
        dictate, monkeypatch, changed, pressed):
    """"..., make that formal, press enter": the Enter was dropped without a
    word. It's the user's own, so it goes once the recording is changed."""
    from tuxtalk.commands import voice_edit
    edits = []
    monkeypatch.setattr(voice_edit, "edit_last_dictation",
                        lambda instruction, *a: edits.append(instruction) or changed)
    events = dictate("and the paint is ready, make that formal, press enter", _FakeAI("x"),
                     chunk_role="last")
    assert edits == ["make this more formal"]
    assert events == [("typed", "and the paint is ready ")] + pressed


def test_mid_recording_the_phrase_is_words(dictate):
    events = dictate("we can do it then, make that formal", _FakeAI("x"), chunk_role="middle")
    assert [(what, text.strip()) for what, text in events] == [
        ("typed", "we can do it then, make that formal")]


# --- rewrites that change what was said ------------------------------------------------

@pytest.mark.parametrize("before, after", [
    ("Pay $1.50.", "Please pay $50.1."),                  # a price's decimals moved
    ("Set it to -5.", "Please set it to 5."),             # its sign dropped
    ("Order 2 red and 2 blue.", "Please order 2 red."),   # one of two 2s dropped
    ("Arrive in ten minutes.", "Please arrive soon."),    # a number said as a word
    ("Pay 1,50 euros.", "Please pay 50,1 euros."),        # a decimal comma's parts swapped
    ("Pay 3, 40 euros each.", "Please pay 3,40 euros."),  # two amounts made one
    ("I dont think we should use it.", "We should use it."),   # the "not" dropped
    ("Pay $50.", "Please pay $50 plus $500."),            # an amount added
    ("Wait a week.", "Please wait one week and pay $1."),  # added, like a time's
    ("Wait a week.", "Please wait a week and pay $1."),
    ("Wait a week.", "Please wait one week and then one week more."),
    ("See you next week.", "See you next week, in two days."),  # a time added
])
def test_a_rewrite_that_changes_a_number_or_the_meaning_is_not_used(before, after):
    assert not restyle_keeps_facts(before, after)


@pytest.mark.parametrize("before, after", [
    ("We cant do it for less than 2400 dollars.", "We cannot do it for less than $2,400."),
    ("I dont think we should use it.", "I do not think we should use it."),
    ("Meet at 3:30.", "Could we meet at 3:30 PM?"),
    ("We can't make it Friday.", "Unfortunately, we are unable to attend on Friday."),
    ("The part isn't available.", "Unfortunately, the part is unavailable."),
    ("Ich kann morgen nicht kommen.", "Leider kann ich morgen nicht kommen."),
    ("Das geht nicht.", "Das ist leider nicht möglich."),
    ("Je ne peux pas venir demain.", "Malheureusement, je ne peux pas venir demain."),
    ("Ik kan morgen niet komen.", "Helaas kan ik morgen niet komen."),
    # English's "non-" is no "not": the rewrite can drop it.
    ("The non-profit will not pay.", "Unfortunately, the charity will not pay."),
])
def test_a_fair_rewrite_is_still_used(before, after):
    assert restyle_keeps_facts(before, after)


@pytest.mark.parametrize("raw", [
    "The dress code is casual, no wait, make that formal.",
    "The dress code is casual. Actually, make that formal.",
    "The dress code is casual. No, make that formal.",
    "The dress code is casual, wait, make that formal.",
    "The dress code is casual - actually, make that formal.",
    "The dress code is casual. No actually, make that formal.",
    "Set the heat to low, make that warmer.",
    "Keep it relaxed, make that relaxed.",
])
def test_a_correction_or_a_value_is_not_read_as_a_tone(raw):
    """"casual, no wait, make that formal" corrects "casual"; rewritten
    formally it would say the opposite. "warmer" and "relaxed" are values."""
    assert tone_at_end(raw) is None


@pytest.mark.parametrize("raw, message", [
    ("No wait times this week, make that friendlier.", "No wait times this week"),
    ("I mean it, thanks for everything, make that friendlier.",
     "I mean it, thanks for everything"),
    ("Scratch that idea, we'll paint it Friday, make that formal.",
     "Scratch that idea, we'll paint it Friday"),
])
def test_a_correction_phrase_earlier_in_the_message_doesnt_stop_a_tone(raw, message):
    """Only one right before the tone corrects with it; these are words."""
    assert tone_at_end(raw)[0] == message


def test_the_ai_sees_real_line_breaks_and_a_marker_in_its_answer_is_refused(dictate):
    from tuxtalk.text.normalize import LINE_BREAK
    ai = _FakeAI("Hello Anna,\nThank you for the quote.")
    # The text as shaping leaves it (this fixture's prepare_text passes it on).
    events = dictate(f"hello anna,{LINE_BREAK}thanks for the quote, make that formal", ai)
    assert ai.asked[0][0] == "hello anna,\nthanks for the quote"
    assert events == [("typed", f"Hello Anna,{LINE_BREAK}Thank you for the quote. ")]
    events.clear()
    events = dictate("see you there, make that formal", _FakeAI(f"See you{LINE_BREAK}there."))
    assert events[0] == "tone_not_changed"


def test_a_section_sign_in_the_rewrite_is_used(dictate):
    """Only TuxTalk's own line-break marker is refused, not a \u00a7 in the
    text (release re-check, Codex)."""
    events = dictate("refer to \u00a75, make that formal", _FakeAI("Please refer to \u00a75."))
    assert events == [("typed", "Please refer to \u00a75. ")]


def test_the_words_as_said_are_kept_in_recent_dictations(dictate, monkeypatch):
    from tuxtalk.service import history
    kept = []
    monkeypatch.setattr(history, "add_entry", lambda text, since=None: kept.append(text) or True)
    dictate("tell him the van is ready, make that formal", _FakeAI("Please inform him the van is ready."))
    assert kept[0] == "tell him the van is ready"


def test_a_rewrite_refused_for_a_password_field_keeps_nothing(dictate, monkeypatch):
    """The words as said went into Recent Dictations before the check right
    before typing found a password field: they stayed there."""
    from tuxtalk.service import history, notices
    kept = []
    monkeypatch.setattr(history, "add_entry", lambda text, since=None: kept.append(text) or True)
    monkeypatch.setattr(notices, "refuse_password_field", lambda beeps: True)
    dictate("tell him the van is ready, make that formal",
            _FakeAI("Please inform him the van is ready."))
    assert kept == []


def test_a_rewrite_refused_as_it_was_typed_takes_the_words_as_said_out_again(dictate,
                                                                             monkeypatch):
    """The password field found only by the check as the rewrite went out:
    the words as said were in Recent Dictations already."""
    from tuxtalk.service import delivery, history
    kept, added = [], []
    monkeypatch.setattr(history, "add_entry",
                        lambda text, since=None: kept.append(text) or added.append(text) or True)
    monkeypatch.setattr(history, "forget",
                        lambda text, put_back="": kept.remove(text) if text in kept else None)
    monkeypatch.setattr(delivery, "inject_text", lambda text, mode, message=None, **_: "password_field")
    dictate("tell him the van is ready, make that formal",
            _FakeAI("Please inform him the van is ready."))
    assert added[0] == "tell him the van is ready" and kept == []


@pytest.mark.parametrize("answer, kept", [
    ("Please pay promptly.", False),                # the 1500 is gone
    ("Kindly remit $1500.", True),
])
def test_a_tone_on_text_already_typed_gets_the_same_check(answer, kept, monkeypatch):
    """Type at pause and a tone said alone change the text on screen through
    voice editing's own path, which once took any answer."""
    from tuxtalk.service import live_settings as live
    from tuxtalk.service import notices
    from tuxtalk.commands import voice_edit
    problems = []
    monkeypatch.setattr(live, "ai_engine", _FakeAI(answer))
    monkeypatch.setattr(live, "swiss_spelling", False)
    monkeypatch.setattr(notices, "edit_problem", lambda kind, beeps: problems.append(kind))
    result = voice_edit._rewritten("Pay $1500.", "make this more formal", False)
    assert (result == answer) is kept
    assert problems == ([] if kept else ["tone_unsafe"])


@pytest.mark.parametrize("before, after", [
    ("We can attend.", "We cannot attend."),                       # a "not" added
    ("I can't come and I won't pay the bill.",
     "I'm unable to come, and I will pay the bill."),             # one of two dropped
    ("Do not cancel and do not refund.", "Please cancel and do not refund."),
    # A "don't hesitate" said is a "not" like any other.
    ("Do not hesitate to cancel the order.", "Please hesitate to cancel the order."),
    # Other languages, rewritten with a tone said in English.
    ("Ich kann nicht kommen.", "Ich kann kommen."),
    ("Wir haben keine Zeit.", "Wir haben Zeit."),
    ("Nunca pagaré la factura.", "Pagaré la factura."),
    ("Je ne peux pas venir demain.", "Je peux venir demain."),
    ("Ik kan morgen niet komen.", "Ik kan morgen komen."),
    ("Non posso venire domani.", "Posso venire domani."),
    ("Não posso ir amanhã.", "Posso ir amanhã."),
    ("Er hat keineswegs recht.", "Er hat recht."),
    ("Ik heb niets gezien.", "Ik heb alles gezien."),
    ("Aucun client n'a payé.", "Un client a payé."),
    ("Nessuno è venuto.", "Tutti sono venuti."),
    ("Ninguém veio à reunião.", "Todos vieram à reunião."),
    ("Я не приду завтра.", "Я приду завтра."), ("Няма да дойда, не мога.", "Ще дойда, мога."),
    ("I shouldnt go.", "I should go."), ("I donʼt agree.", "I agree."),
    # Made "feel free", it says the same, but another "not" still counts.
    ("Don't hesitate to call me. Don't pay him.", "Feel free to call me. Pay him."),
])
def test_a_rewrite_that_adds_or_drops_a_not_is_not_used(before, after):
    assert not restyle_keeps_facts(before, after)


@pytest.mark.parametrize("after", [
    "We are unable to make it on Friday.",
    "We cannot make it on Friday. Please don't hesitate to reach out.",
    "We cannot make it on Friday. Please dont hesitate to reach out.",
])
def test_a_rewrite_that_keeps_the_not_is_used(after):
    assert restyle_keeps_facts("we can't make it friday", after)


def test_dont_hesitate_made_feel_free_in_a_friendlier_rewrite_is_used():
    """It says the same, friendlier. It was refused, and typed as spoken."""
    assert restyle_keeps_facts("Don't hesitate to call me if anything comes up.",
                               "Feel free to call me if anything comes up!")
