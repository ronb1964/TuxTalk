"""Learning from corrections (service/correction_watch.py): a word the user retyped in
their last dictation is noticed, and only a likely mishearing is offered."""
import pytest

from tuxtalk.service import correction_watch as cw

TYPED = "I deployed it with cooper netties yesterday. "


def _found(typed, before, after=""):
    """(heard, meant) of each fix found, in order."""
    return [(fix.heard, fix.meant) for fix in cw.find_corrections(typed, before, after)]


def test_a_retyped_name_is_noticed():
    assert _found(TYPED, "Notes. I deployed it with Kubernetes yesterday. ") == [
        ("cooper netties", "Kubernetes")]


def test_the_cursor_can_be_anywhere_in_the_text():
    assert _found(TYPED, "Notes. I deployed it with Kuber", "netes yesterday. More.") == [
        ("cooper netties", "Kubernetes")]


def test_an_unchanged_dictation_offers_nothing():
    assert _found(TYPED, "Notes. " + TYPED) == []


@pytest.mark.parametrize("now", [
    "I deployed it with big netties yesterday.",           # an everyday word put in
    "I deployed it with cooper netties, yesterday.",       # punctuation only
    "I set it up last week.",                              # rewritten
    "Something else entirely.",                            # gone
])
def test_edits_that_arent_a_misheard_name_offer_nothing(now):
    assert _found(TYPED, now) == []


def test_two_names_fixed_in_one_dictation_are_both_noticed():
    """Only one changed run was a fix: two names misheard in one dictation
    offered neither."""
    assert _found("We use cooper netties and hyper land daily.",
                  "We use Kubernetes and Hyprland daily.") == [
        ("cooper netties", "Kubernetes"), ("hyper land", "Hyprland")]


def test_an_edit_beside_a_fixed_name_leaves_only_the_name():
    assert _found("We use cooper netties on big servers daily.",
                  "We use Kubernetes on large servers daily.") == [("cooper netties", "Kubernetes")]


LONG = ("this morning we tried cooper netties first and then hyper land second and after "
        "that jelly fin third and finally pod man fourth on the old server at work")


def test_up_to_three_fixes_are_noticed_and_four_is_a_rewrite():
    three = LONG.replace("cooper netties", "Kubernetes").replace("hyper land", "Hyprland")
    three = three.replace("jelly fin", "Jellyfin")
    assert [meant for _heard, meant in _found(LONG, three)] == [
        "Kubernetes", "Hyprland", "Jellyfin"]
    assert _found(LONG, three.replace("pod man", "Podman")) == []


def test_a_name_given_its_capital_is_noticed():
    """Parakeet wrote "jellyfin": the capital alone is the fix to remember."""
    assert _found("I set up jellyfin on the server today.",
                  "I set up Jellyfin on the server today.") == [("jellyfin", "Jellyfin")]
    assert _found(TYPED, TYPED.replace("cooper netties", "Cooper Netties")) == [
        ("cooper netties", "Cooper Netties")]


def test_an_everyday_word_given_a_capital_is_no_fix():
    """An app's own sentence capitals, or a capital put in by hand."""
    assert _found("Then it said the build went on.",
                  "Then it said The build went on.") == []


@pytest.mark.parametrize("typed, now", [
    # A sentence split by hand: "Will" would be typed for every "will".
    ("I finished the report will you check it before lunch.",
     "I finished the report. Will you check it before lunch."),
    ("We use docker and jellyfin for the media here.",
     "We use docker. And jellyfin for the media here."),
    # A capital taken away offered the same word twice.
    ("We run Kubernetes on the server here.", "We run kubernetes on the server here."),
    # A sentence that ends in a quote.
    ("We use docker jellyfin for the media here.",
     'We use docker.\u201d Jellyfin for the media here.'),
    # An everyday word edited beside a name: "big" to "large" isn't a fix.
    ("I installed the big Jellyfin server today.",
     "I installed the large Jellyfin server today."),
])
def test_ordinary_edits_near_a_name_or_a_capital_offer_nothing(typed, now):
    assert _found(typed, now) == []


@pytest.mark.parametrize("typed, now, fix", [
    # The word after is across a full stop: the one before is taken.
    ("We set up MB. Then it worked fine for us.", "We set up Emby. Then it worked fine for us.",
     [("up mb", "up Emby")]),
    # A quote between counts as a mark too: "said mb" never matches 'said "MB"'.
    ('He said "MB" was the one to use.', 'He said "Emby" was the one to use.', []),
    # And a dash: "on box" never matches "on \u2014 box", so "the on" is taken.
    ("I like the on \u2014 box model a lot.", "I like the Onn \u2014 box model a lot.",
     [("the on", "the Onn")]),
    # Every word heard means anything: "on the" alone would rewrite every "on the".
    ("I like the on the box model a lot.", "I like the Onn box model a lot.",
     [("on the box", "Onn box")]),
])
def test_the_word_taken_into_a_fix_is_joined_to_it(typed, now, fix):
    """A word across a mark ("MB. Then") made a phrase that never matches."""
    assert _found(typed, now) == fix


def test_an_abbreviation_is_offered_with_the_word_after_it():
    """"MB" fixed to "Emby" alone would turn every "500 MB" into "500 Emby"."""
    assert _found("I set up MB on the server today.",
                  "I set up Emby on the server today.") == [("mb on", "Emby on")]


def test_a_single_everyday_word_is_offered_with_the_word_beside_it():
    """As a fix, "on" -> "Onn" would rewrite every "on", so nothing was
    offered for the brand: "on box" -> "Onn box" changes only that."""
    assert _found("I tried the on box as an assistant.",
                  "I tried the Onn box as an assistant.") == [("on box", "Onn box")]
    assert _found("I deployed it with copper yesterday.",
                  "I deployed it with Kubernetes yesterday.") == [
        ("copper yesterday", "Kubernetes yesterday")]


def test_one_word_heard_for_a_name_is_noticed():
    assert _found("Open the hyperland settings.", "Open the Hyprland settings.") == [
        ("hyperland", "Hyprland")]


def test_the_punctuation_around_the_words_isnt_part_of_the_fix():
    assert _found("Ask cooper netties.", "Ask Kubernetes.") == []     # too little left
    assert _found("Then ask cooper netties, please.", "Then ask Kubernetes, please.") == [
        ("cooper netties", "Kubernetes")]


# --- a name fixed at either end of the dictation ----------------------------------------
# What was on either side of it when typed (rs.Message.edges, the few
# characters fitting the sentence reads) tells its ends from the text beyond.

END_TYPED = "Send the report to cooper netties."


def _found_at_ends(typed, before, after, edges):
    found = cw.find_corrections(typed, before, after, edges, from_start=True, to_end=True)
    return [(fix.heard, fix.meant) for fix in found]


def test_a_name_fixed_at_the_end_is_noticed_wherever_the_cursor_is():
    """Names often come last; a change at the end was taken for the text after it."""
    fixed = "Notes. Send the report to Kubernetes. Bye."
    for cut in (len("Notes. Send the report to Kubernetes."), len("Notes. Send")):
        assert _found_at_ends(END_TYPED, fixed[:cut], fixed[cut:], ("Notes. ", " Bye.")) == [
            ("cooper netties", "Kubernetes")]


def test_a_name_fixed_at_the_start_is_noticed():
    assert _found_at_ends("Cooper netties is down again.", "Notes. Kubernetes is down again.",
                          "", ("Notes. ", "")) == [("cooper netties", "Kubernetes")]


def test_a_dictation_typed_into_a_longer_text_is_found_by_the_words_beside_it():
    """Read from the middle of the text, its outermost words may be cut."""
    before = "Yesterday the build log says: Kubernetes is down again."
    assert cw.find_corrections("cooper netties is down again.", before, " More to say.",
                               ("g says: ", " More to")) == [
        cw.Correction("cooper netties", "Kubernetes")]


def test_without_the_text_beside_it_an_end_stays_unknown():
    """A dictation typed where the app didn't say what was around the cursor."""
    assert _found_at_ends(END_TYPED, "Notes. Send the report to Kubernetes.", " Bye.",
                          None) == []


def test_the_text_beside_the_dictation_changed_is_no_fix_at_its_end():
    assert _found_at_ends(END_TYPED, "Memo. Send the report to Kubernetes.", " Bye.",
                          ("Notes. ", " Bye.")) == []


def test_the_text_beside_the_dictation_changed_still_shows_a_fix_inside_it():
    """The words on both sides of a fix in the middle tell it from an edit."""
    assert _found_at_ends("Send the report to cooper netties today.",
                          "Memo. Send the report to Kubernetes today.", " Bye.",
                          ("Notes. ", " Bye.")) == [("cooper netties", "Kubernetes")]


def test_words_typed_after_a_name_fixed_at_the_end_arent_part_of_the_fix():
    """"remember that" turned every later "cooper netties" into
    "Kubernetes Thanks"."""
    for thanks in (" Thanks", " Thanks."):
        assert cw.find_corrections(END_TYPED, "Hi Bob. Send the report to Kubernetes." + thanks,
                                   "", ("Hi Bob. ", ""), to_end=True) == [
            cw.Correction("cooper netties", "Kubernetes")]


def test_a_whole_sentence_typed_after_a_name_fixed_at_the_end_isnt_part_of_the_fix():
    assert cw.find_corrections(END_TYPED, "Hi Bob. Send the report to Kubernetes. Thanks for "
                               "all your help", "", ("Hi Bob. ", ""), to_end=True) == [
        cw.Correction("cooper netties", "Kubernetes")]


def test_a_fix_at_the_end_that_lost_the_dictations_final_mark_is_no_fix():
    """Words typed on after the name, with no full stop of their own between."""
    assert cw.find_corrections(END_TYPED, "Hi Bob. Send the report to Kubernetes, thanks!", "",
                               ("Hi Bob. ", ""), to_end=True) == []


def test_an_abbreviation_in_a_fix_is_no_sentence_end():
    """"remember that" saved "Dr" for "cooper netties", and refused "J. K.
    Rowling" ending the dictation: the stop after each initial was taken
    for the sentence's end."""
    assert cw.find_corrections(END_TYPED, "Hi Bob. Send the report to Dr. Kubernetes.", "",
                               ("Hi Bob. ", ""), to_end=True) == [
        cw.Correction("cooper netties", "Dr. Kubernetes")]
    assert cw.find_corrections("I read cooper netties.", "Hi Bob. I read J. K. Rowling.",
                               "", ("Hi Bob. ", ""), to_end=True) == [
        cw.Correction("cooper netties", "J. K. Rowling")]


@pytest.mark.parametrize("typed, now, fix", [
    ("I write code in see.", "I write code in C.", ("in see", "in C")),
    ("We went with plan be.", "We went with Plan B.", ("plan be", "Plan B")),
    ("I need more vitamin see.", "I need more vitamin D.", ("vitamin see", "vitamin D")),
    ("Send it to Bob junior.", "Send it to Bob Jr.", ("junior", "Jr")),
])
def test_a_letter_or_an_abbreviation_ending_the_dictation_is_still_a_fix(typed, now, fix):
    """Its stop ends the sentence there, whatever it would mean inside one:
    "in C." fixed at the end of a dictation was no longer offered."""
    assert _found_at_ends(typed, "Hi Bob. " + now, "", ("Hi Bob. ", "")) == [fix]


def test_with_no_final_mark_words_typed_after_a_name_arent_taken_into_it():
    """With "Period at the end" set to Never, nothing marks where the
    dictation ended: "thanks" typed after the name was saved with it."""
    typed = "Send it to cooper netties"
    assert _found_at_ends(typed, "Hi Bob. Send it to Kubernetes thanks", "",
                          ("Hi Bob. ", "")) == []
    assert _found_at_ends(typed, "Hi Bob. Send it to Kubernetes", "", ("Hi Bob. ", "")) == [
        ("cooper netties", "Kubernetes")]


@pytest.mark.parametrize("now, meant", [
    ('We deployed Dr. "Kubernetes" on Monday.', 'Dr. "Kubernetes"'),
    # An opening \u2018 is never an apostrophe, so its partner after the words stays.
    ("We deployed Dr. \u2018Kubernetes\u2019 on Monday.", "Dr. \u2018Kubernetes\u2019"),
    ("We deployed Dr. \u2018O\u2019Kubernetes\u2019 on Monday.",
     "Dr. \u2018O\u2019Kubernetes\u2019"),
    ("We deployed Kubernetes \u2014 Engine on Monday.", "Kubernetes \u2014 Engine"),
    ('We deployed "Kubernetes" on Monday.', "Kubernetes"),
    ("We deployed (Kubernetes) on Monday.", "Kubernetes"),
])
def test_a_fix_is_saved_as_written_its_quotes_whole(now, meant):
    """A quote closed after the name was cut off ('Dr. "Kubernetes'), and a
    dash on its own was joined to the word before ("Kubernetes\u2014 Engine");
    quotes and brackets around the whole name aren't part of it."""
    assert _found("We deployed cooper netties on Monday.", now) == [("cooper netties", meant)]


def test_words_typed_after_the_dictation_dont_hide_a_name_fixed_inside_it():
    assert cw.find_corrections("Send the report to cooper netties today.",
                               "Hi Bob. Send the report to Kubernetes today. Thanks", "",
                               ("Hi Bob. ", ""), to_end=True) == [
        cw.Correction("cooper netties", "Kubernetes")]


def test_a_fix_never_runs_into_a_sentence_the_dictation_didnt_end():
    """At the start, "Hi." typed before the name isn't part of it."""
    assert _found_at_ends("Cooper netties is down again.", "Notes. Hi. Kubernetes is down again.",
                          "", ("Notes. ", "")) == []


def test_more_than_three_words_changed_is_an_edit():
    assert _found("We met with the one and only cooper netties team today.",
                  "We met with the Kubernetes Platform Infrastructure Engineering team today."
                  ) == []


# --- when a recording starts ---------------------------------------------------------------

@pytest.fixture
def watch(monkeypatch, tmp_path):
    """The last dictation TYPED, still in the focused window, which now reads
    as *text*; returns what was offered, the settings and the text to change."""
    from types import SimpleNamespace

    from tuxtalk.desktop import atspi_helper, focused_window
    from tuxtalk import config
    from tuxtalk.service import last_dictation
    from tuxtalk.service import live_settings as live
    from tuxtalk.service import recording_state as rs
    from tuxtalk import vocabulary
    offered, text = [], {"now": "Notes. I deployed it with Kubernetes yesterday. "}
    settings = SimpleNamespace(offer_to_remember=True, language="", auto_languages="",
                               language_mode="auto", dictation_language="en")
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.toml"))
    monkeypatch.setattr(live, "settings", settings)
    monkeypatch.setattr(rs.state, "last_message", rs.Message())
    monkeypatch.setattr(last_dictation, "on_screen", lambda: TYPED)
    monkeypatch.setattr(focused_window, "look", lambda: ("kate", None))
    monkeypatch.setattr(focused_window, "same_window", lambda a, b: text.get("same", True))
    monkeypatch.setattr(atspi_helper, "text_around_cursor",
                        lambda chars, focused_app=None: (text["now"], ""))
    monkeypatch.setattr(vocabulary, "existing_fix", lambda phrase: None)
    return SimpleNamespace(offered=offered, settings=settings, text=text)


def test_a_corrected_dictation_is_offered_once(watch):
    cw.check_last_dictation(watch.offered.append)
    cw.check_last_dictation(watch.offered.append)
    assert watch.offered == [[cw.Correction("cooper netties", "Kubernetes")]]


def test_nothing_is_offered_with_the_setting_off(watch):
    watch.settings.offer_to_remember = False
    cw.check_last_dictation(watch.offered.append)
    assert watch.offered == []


def test_nothing_is_offered_in_another_window(watch):
    """The fix might be text that only looks like the dictation."""
    watch.text["same"] = None
    cw.check_last_dictation(watch.offered.append)
    assert watch.offered == []


def test_nothing_is_offered_when_dictating_in_german_only(watch):
    """The list that tells a name from an everyday word is English."""
    watch.settings.language, watch.settings.language_mode = "de", "manual"
    cw.check_last_dictation(watch.offered.append)
    assert watch.offered == []


def test_a_name_fixed_at_the_end_with_words_typed_after_it_is_offered_alone(watch,
                                                                            monkeypatch):
    from tuxtalk.service import last_dictation
    from tuxtalk.service import recording_state as rs
    message = rs.Message(shown=END_TYPED, edges=("Hi Bob. ", ""))
    monkeypatch.setattr(rs.state, "last_message", message)
    monkeypatch.setattr(last_dictation, "on_screen", lambda: END_TYPED)
    watch.text["now"] = "Hi Bob. Send the report to Kubernetes. Thanks"
    cw.check_last_dictation(watch.offered.append)
    assert watch.offered == [[cw.Correction("cooper netties", "Kubernetes")]]


def test_a_declined_fix_isnt_offered_again(watch):
    cw.decline(cw.Correction("cooper netties", "Kubernetes"))
    cw.check_last_dictation(watch.offered.append)
    assert watch.offered == []


def test_the_declined_file_holds_no_dictated_words(watch, tmp_path):
    cw.decline(cw.Correction("cooper netties", "Kubernetes"))
    kept = (tmp_path / cw.DECLINED_FILE).read_text()
    assert "cooper" not in kept and "Kubernetes" not in kept
    assert cw.was_declined(cw.Correction("cooper netties", "Kubernetes"))
    assert not cw.was_declined(cw.Correction("hyper land", "Hyprland"))


# --- the note ------------------------------------------------------------------------------

@pytest.fixture
def note(monkeypatch, tmp_path):
    """remember_note with saving and the floating label recorded."""
    from types import SimpleNamespace

    from tuxtalk import config, vocabulary
    from tuxtalk.ui import screen_message
    from tuxtalk.service import remember_note
    saved, said = [], []
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.toml"))
    monkeypatch.setattr(vocabulary, "save_fix", lambda phrase, word: saved.append((phrase, word)))
    monkeypatch.setattr(screen_message, "show_over_active_window",
                        lambda text, **k: said.append(text))
    return SimpleNamespace(module=remember_note, saved=saved, said=said)


def test_the_note_asks_in_plain_words(note):
    assert note.module.question([cw.Correction("cooper netties", "Kubernetes")]) == (
        "Remember “Kubernetes” when you say “cooper netties”?")


def test_remember_saves_it_as_fix_a_word_does(note):
    from gi.repository import Gtk
    correction = cw.Correction("cooper netties", "Kubernetes")
    win, finish = note.module._build([correction], Gtk)
    remember = [b for b in _buttons(win) if b.get_label() == "Remember"][0]
    remember.clicked()
    finish(False)               # the timeout after a click changes nothing
    assert note.saved == [("cooper netties", "Kubernetes")]
    assert note.said == ["Remembered: Kubernetes"]
    assert not cw.was_declined(correction)


def test_no_means_never_again(note):
    from gi.repository import Gtk
    correction = cw.Correction("cooper netties", "Kubernetes")
    win, _finish = note.module._build([correction], Gtk)
    [b for b in _buttons(win) if b.get_label() == "No"][0].clicked()
    assert note.saved == [] and cw.was_declined(correction)


def test_no_answer_asks_again_next_time(note):
    """Ten seconds unseen, or a screen reader user who can't reach the
    buttons, declined the word for good."""
    from gi.repository import Gtk
    correction = cw.Correction("cooper netties", "Kubernetes")
    _win, finish = note.module._build([correction], Gtk)
    finish(None)
    assert note.saved == [] and not cw.was_declined(correction)


def test_a_name_keeps_its_own_marks():
    """"C#" was offered as "C": every mark at a word's ends was taken off."""
    assert _found("I wrote the app in see sharp last year.",
                  "I wrote the app in C# last year.") == [("see sharp", "C#")]


def test_the_declined_list_is_this_users_alone(watch, tmp_path):
    cw.decline(cw.Correction("cooper netties", "Kubernetes"))
    assert (tmp_path / cw.DECLINED_FILE).stat().st_mode & 0o077 == 0


def test_an_unreadable_declined_list_offers_nothing_and_says_why(watch, tmp_path, caplog):
    (tmp_path / cw.DECLINED_FILE).write_bytes(b"\xff\xfe not text")
    cw.check_last_dictation(watch.offered.append)
    assert watch.offered == [] and "declined fixes" in caplog.text


def test_a_dictation_typed_while_reading_isnt_taken_for_a_fix(watch, monkeypatch):
    """The text read was the new dictation's, the dictation compared the old."""
    from tuxtalk.desktop import atspi_helper
    from tuxtalk.service import recording_state as rs

    def read_meanwhile(chars, focused_app=None):
        monkeypatch.setattr(rs.state, "last_message", rs.Message())
        return watch.text["now"], ""
    monkeypatch.setattr(atspi_helper, "text_around_cursor", read_meanwhile)
    cw.check_last_dictation(watch.offered.append)
    assert watch.offered == []


def test_the_note_never_takes_the_keyboard(note):
    from gi.repository import Gtk
    win, _finish = note.module._build([cw.Correction("cooper netties", "Kubernetes")], Gtk)
    assert win.get_accept_focus() is False
    assert not any(b.get_can_focus() for b in _buttons(win))


def _buttons(win):
    from gi.repository import Gtk
    from gtk_text import widgets
    return [w for w in widgets(win) if isinstance(w, Gtk.Button)]


def test_the_note_shows_its_question(note):
    """A colour Pango can't read blanked the whole label once."""
    from gi.repository import Gtk
    from gtk_text import widgets
    win, _finish = note.module._build([cw.Correction("cooper netties", "Kubernetes")], Gtk)
    label = next(w for w in widgets(win) if isinstance(w, Gtk.Label) and w.get_text()
                 and "Remember “" in w.get_text())
    assert "cooper netties" in label.get_text()


def test_the_note_stays_while_dictating_and_goes_ten_seconds_after(note, monkeypatch):
    """It shows as the next dictation starts: on a timer from then, a long
    paragraph outlasted it, and it went while still being read. Each
    dictation ends with its full ten seconds."""
    from gi.repository import Gtk
    from tuxtalk.service import recording_state as rs
    win, finish = note.module._build([cw.Correction("cooper netties", "Kubernetes")], Gtk)
    monkeypatch.setattr(note.module._note, "current", finish)
    left = [note.module.SHOWN_S]
    monkeypatch.setattr(rs.state, "is_recording", True)
    for _second in range(60):                               # a minute of talking
        assert note.module._note.count_down(finish, left) is True
    monkeypatch.setattr(rs.state, "is_recording", False)
    for _second in range(9):                                # nearly gone, then talk again
        note.module._note.count_down(finish, left)
    monkeypatch.setattr(rs.state, "is_recording", True)
    note.module._note.count_down(finish, left)
    monkeypatch.setattr(rs.state, "is_recording", False)
    ticks = 1
    while note.module._note.count_down(finish, left):
        ticks += 1
    assert ticks == note.module.SHOWN_S
    assert note.saved == [] and not cw.was_declined(cw.Correction("cooper netties", "Kubernetes"))


def _gtk_gets_to_it_after(monkeypatch, meanwhile):
    """gtk_loop.call as GTK's thread runs it: queued, and *meanwhile*()
    happens on that thread before the call is reached."""
    from tuxtalk.service import gtk_loop

    def call(fn, *args, **_wait):
        meanwhile()
        return fn(*args)
    monkeypatch.setattr(gtk_loop, "call", call)


@pytest.mark.parametrize("newer", [False, True])
def test_remember_that_answers_the_note_on_screen_when_gtk_gets_to_it(note, monkeypatch,
                                                                       newer):
    """The answer was queued for GTK's thread while the note could time out,
    or a newer note take its place, first: "remember that" then gave the
    ready beep with nothing saved, or answered the note that had gone."""
    from gi.repository import Gtk
    first = cw.Correction("cooper netties", "Kubernetes")
    _win, finish = note.module._build([first], Gtk)
    monkeypatch.setattr(note.module._note, "current", finish)

    def meanwhile():
        finish(None)                                        # timed out
        if newer:
            _later, later = note.module._build([cw.Correction("hyper land", "Hyprland")], Gtk)
            monkeypatch.setattr(note.module._note, "current", later)
    _gtk_gets_to_it_after(monkeypatch, meanwhile)
    assert note.module.answer_shown() is (True if newer else None)
    assert note.saved == ([("hyper land", "Hyprland")] if newer else [])


def test_remember_that_answers_the_note_and_says_so(note, monkeypatch):
    from gi.repository import Gtk
    _win, finish = note.module._build([cw.Correction("cooper netties", "Kubernetes")], Gtk)
    monkeypatch.setattr(note.module._note, "current", finish)
    assert note.module.answer_shown() is True
    assert note.saved == [("cooper netties", "Kubernetes")]
    assert note.module.answer_shown() is None               # answered once


def test_remember_that_when_gtks_thread_doesnt_get_to_the_note_answers_none(
        note, monkeypatch, caplog):
    """A GTK thread busy past the wait: the call is called off, never to
    answer a note later, and the fix is looked for in the window instead."""
    import logging
    import threading
    from gi.repository import GLib, Gtk
    from tuxtalk.service import gtk_loop
    _win, finish = note.module._build([cw.Correction("cooper netties", "Kubernetes")], Gtk)
    monkeypatch.setattr(note.module._note, "current", finish)
    monkeypatch.setattr(gtk_loop, "_thread", threading.Thread(target=lambda: None))
    queued = []
    monkeypatch.setattr(GLib, "idle_add", queued.append)
    monkeypatch.setattr(note.module, "ANSWER_WAIT_S", 0.01)
    with caplog.at_level(logging.INFO, logger="tuxtalk"):
        assert note.module.answer_shown() is None
    assert "didn't answer in time" in caplog.text
    for callback in queued:                 # GTK's thread gets to it after all
        callback()
    assert note.saved == [] and note.module._note.current is finish     # still unanswered


TWO = [cw.Correction("cooper netties", "Kubernetes"), cw.Correction("hyper land", "Hyprland")]


def test_the_note_asks_about_every_fix_at_once(note):
    assert note.module.question(TWO) == (
        "Remember “Kubernetes” for “cooper netties” and “Hyprland” for “hyper land”?")


def test_remember_saves_every_fix_and_no_declines_them_all(note):
    from gi.repository import Gtk
    win, _finish = note.module._build(TWO, Gtk)
    [b for b in _buttons(win) if b.get_label() == "Remember"][0].clicked()
    assert note.saved == [("cooper netties", "Kubernetes"), ("hyper land", "Hyprland")]
    assert note.said == ["Remembered: Kubernetes and Hyprland"]
    win, _finish = note.module._build(TWO, Gtk)
    [b for b in _buttons(win) if b.get_label() == "No"][0].clicked()
    assert all(cw.was_declined(fix) for fix in TWO)


def test_the_note_says_it_can_be_answered_by_voice(note, monkeypatch):
    from gi.repository import Gtk
    from gtk_text import widgets
    from tuxtalk.service import live_settings as live
    monkeypatch.setattr(live, "command_language", "en")
    win, _finish = note.module._build(TWO, Gtk)
    assert any(isinstance(w, Gtk.Label) and w.get_text() == "or say “remember that”"
               for w in widgets(win))
    monkeypatch.setattr(live, "command_language", "de")
    assert note.module.voice_answer() == "or say „merk dir das“"
    monkeypatch.setattr(live, "command_language", "es")
    assert note.module.voice_answer() == "or say “recuerda eso”"


# --- "remember that" --------------------------------------------------------------------------

@pytest.fixture
def said(watch, note, monkeypatch):
    """voice_commands.handle_remember on what was said, with the last
    dictation (watch) fixed in the window and no note on screen."""
    from tuxtalk.service import live_settings as live
    from tuxtalk.commands import voice_commands
    monkeypatch.setattr(live, "command_language", "en")
    monkeypatch.setattr(note.module._note, "current", None)
    return lambda words: voice_commands.handle_remember(words, beeps_on=False)


def test_remember_that_remembers_a_fix_made_after_the_last_dictation(said, note):
    """Done dictating, then a fixed name: no later dictation brings the note."""
    assert said("Remember that.") is True
    assert note.saved == [("cooper netties", "Kubernetes")]
    assert note.said == ["Remembered: Kubernetes"]


def test_remember_that_answers_the_note_on_screen(said, note, monkeypatch):
    answered = []
    monkeypatch.setattr(note.module, "answer_shown", lambda: answered.append(True) or True)
    assert said("remember that") is True
    assert answered == [True] and note.saved == []


def test_remember_that_with_nothing_fixed_is_typed(said, note, watch):
    """"Remember that?" alone can be a chat message: it was eaten with "No
    word changed in your last dictation"."""
    watch.text["now"] = "Notes. " + TYPED
    assert said("Remember that?") is False
    assert note.saved == [] and note.said == []


def test_remember_that_in_another_window_is_typed(said, note, watch):
    watch.text["same"] = None
    assert said("Remember that.") is False
    assert note.saved == [] and note.said == []


def test_remember_that_for_a_fix_already_remembered_says_so(said, note, monkeypatch):
    """It said "No word changed in your last dictation", which wasn't true."""
    from tuxtalk import vocabulary
    monkeypatch.setattr(vocabulary, "existing_fix",
                        lambda heard: {"cooper netties": "Kubernetes"}.get(heard))
    assert said("Remember that.") is True
    assert note.saved == [] and note.said == ["Already remembered"]


@pytest.mark.parametrize("language, auto_languages", [("de", ""), ("", "de,fr")])
def test_remember_that_without_english_among_the_languages_is_typed(said, note, watch,
                                                                     language, auto_languages):
    """Fixes aren't looked for there: "Remember that?" in a German chat was
    eaten with a note that it works in English only."""
    watch.settings.language, watch.settings.auto_languages = language, auto_languages
    if language:
        watch.settings.language_mode = "manual"
    assert said("Remember that?") is False
    assert note.saved == [] and note.said == []


@pytest.fixture
def beeped(monkeypatch):
    """The tones "remember that" ended with."""
    tones = []
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda on, *tone: tones.append(tone))
    return tones


@pytest.mark.parametrize("note_up", [False, True])
def test_remember_that_whose_save_fails_ends_with_the_cancel_beep(said, note, monkeypatch,
                                                                   beeped, note_up):
    """A full disk: the note said "Couldn't remember that word" and the
    ready beep said it was done."""
    from gi.repository import Gtk
    from tuxtalk.audio import beeps
    from tuxtalk import vocabulary

    def full_disk(phrase, word):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(vocabulary, "save_fix", full_disk)
    if note_up:
        _win, finish = note.module._build([cw.Correction("cooper netties", "Kubernetes")], Gtk)
        monkeypatch.setattr(note.module._note, "current", finish)
    assert said("Remember that.") is True
    assert note.said == ["Couldn't remember that word"] and beeped == [beeps.CANCEL_BEEP]


def test_remember_that_overrides_an_earlier_no(said, note):
    """Said, it's the user's own ask: a pair declined on the note is saved."""
    cw.decline(cw.Correction("cooper netties", "Kubernetes"))
    said("Remember that.")
    assert note.saved == [("cooper netties", "Kubernetes")]


@pytest.mark.parametrize("words", ["I hope you remember that.", "Remember that I'm away.",
                                   "merk dir das", "Remember this."])
def test_remember_that_is_a_command_only_said_on_its_own(said, note, words):
    """A sentence ending in the words is typed: people say it all the time.
    The German words count only with voice commands in German."""
    assert said(words) is False and note.saved == []


def test_merk_dir_das_with_voice_commands_in_german(said, note, monkeypatch):
    from tuxtalk.service import live_settings as live
    monkeypatch.setattr(live, "command_language", "de")
    assert said("Merk dir das.") is True
    assert note.saved == [("cooper netties", "Kubernetes")]


def test_the_note_doesnt_ask_about_a_word_remembered_on_its_way(note, monkeypatch):
    """"remember that" said as the note was about to show saved the word."""
    from tuxtalk import vocabulary
    monkeypatch.setattr(note.module._note, "current", None)
    monkeypatch.setattr(vocabulary, "existing_fix",
                        lambda heard: {"cooper netties": "Kubernetes"}.get(heard))
    note.module._show_now(TWO[:1], None)
    assert note.module._note.current is None


def test_the_text_beside_a_dictation_is_used_only_for_all_of_it(monkeypatch):
    """With Type at pause the edges are its first phrase's: when only the
    last phrase is known on screen, they'd anchor the wrong words."""
    from tuxtalk.service import last_dictation
    from tuxtalk.service import recording_state as rs
    message = rs.Message(shown="First phrase. Second phrase.", edges=("Notes. ", ""))
    monkeypatch.setattr(rs.state, "last_message", message)
    monkeypatch.setattr(rs.state, "last_inserted_text", "Second phrase.")
    assert last_dictation.edges() == ("Notes. ", "")
    message.shown = None                      # the screen copy can't be trusted
    assert last_dictation.edges() is None
