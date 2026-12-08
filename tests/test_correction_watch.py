"""Learning from corrections (correction_watch.py): a word the user retyped in
their last dictation is noticed, and only a likely mishearing is offered."""
import pytest

from tuxtalk import correction_watch as cw

TYPED = "I deployed it with cooper netties yesterday. "


def _found(typed, before, after=""):
    found = cw.find_correction(typed, before, after)
    return None if found is None else (found.heard, found.meant)


def test_a_retyped_name_is_noticed():
    assert _found(TYPED, "Notes. I deployed it with Kubernetes yesterday. ") == (
        "cooper netties", "Kubernetes")


def test_the_cursor_can_be_anywhere_in_the_text():
    assert _found(TYPED, "Notes. I deployed it with Kuber", "netes yesterday. More.") == (
        "cooper netties", "Kubernetes")


def test_an_unchanged_dictation_offers_nothing():
    assert _found(TYPED, "Notes. " + TYPED) is None


@pytest.mark.parametrize("now", [
    "I deployed it with big netties yesterday.",           # an everyday word put in
    "I deployed it with cooper netties, yesterday.",       # punctuation only
    "I set it up last week.",                              # rewritten
    "Something else entirely.",                            # gone
])
def test_edits_that_arent_a_misheard_name_offer_nothing(now):
    assert _found(TYPED, now) is None


def test_two_separate_changes_offer_nothing():
    """One run of changed words is a fix; two is editing."""
    assert _found("We use cooper netties and hyper land daily.",
                  "We use Kubernetes and Hyprland daily.") is None


def test_a_name_given_its_capital_is_noticed():
    """Parakeet wrote "jellyfin": the capital alone is the fix to remember."""
    assert _found("I set up jellyfin on the server today.",
                  "I set up Jellyfin on the server today.") == ("jellyfin", "Jellyfin")
    assert _found(TYPED, TYPED.replace("cooper netties", "Cooper Netties")) == (
        "cooper netties", "Cooper Netties")


def test_an_everyday_word_given_a_capital_is_no_fix():
    """An app's own sentence capitals, or a capital put in by hand."""
    assert _found("Then it said the build went on.",
                  "Then it said The build went on.") is None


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
    assert _found(typed, now) is None


@pytest.mark.parametrize("typed, now, fix", [
    # The word after is across a full stop: the one before is taken.
    ("We set up MB. Then it worked fine for us.", "We set up Emby. Then it worked fine for us.",
     ("up mb", "up Emby")),
    # A quote between counts as a mark too: "said mb" never matches 'said "MB"'.
    ('He said "MB" was the one to use.', 'He said "Emby" was the one to use.', None),
    # And a dash: "on box" never matches "on \u2014 box", so "the on" is taken.
    ("I like the on \u2014 box model a lot.", "I like the Onn \u2014 box model a lot.",
     ("the on", "the Onn")),
    # Every word heard means anything: "on the" alone would rewrite every "on the".
    ("I like the on the box model a lot.", "I like the Onn box model a lot.",
     ("on the box", "Onn box")),
])
def test_the_word_taken_into_a_fix_is_joined_to_it(typed, now, fix):
    """A word across a mark ("MB. Then") made a phrase that never matches."""
    assert _found(typed, now) == fix


def test_an_abbreviation_is_offered_with_the_word_after_it():
    """"MB" fixed to "Emby" alone would turn every "500 MB" into "500 Emby"."""
    assert _found("I set up MB on the server today.",
                  "I set up Emby on the server today.") == ("mb on", "Emby on")


def test_a_single_everyday_word_is_offered_with_the_word_beside_it():
    """As a fix, "on" -> "Onn" would rewrite every "on", so nothing was
    offered for the brand: "on box" -> "Onn box" changes only that."""
    assert _found("I tried the on box as an assistant.",
                  "I tried the Onn box as an assistant.") == ("on box", "Onn box")
    assert _found("I deployed it with copper yesterday.",
                  "I deployed it with Kubernetes yesterday.") == (
        "copper yesterday", "Kubernetes yesterday")


def test_one_word_heard_for_a_name_is_noticed():
    assert _found("Open the hyperland settings.", "Open the Hyprland settings.") == (
        "hyperland", "Hyprland")


def test_the_punctuation_around_the_words_isnt_part_of_the_fix():
    assert _found("Ask cooper netties.", "Ask Kubernetes.") is None     # too little left
    assert _found("Then ask cooper netties, please.", "Then ask Kubernetes, please.") == (
        "cooper netties", "Kubernetes")


def test_more_than_three_words_changed_is_an_edit():
    assert _found("We met with the one and only cooper netties team today.",
                  "We met with the Kubernetes Platform Infrastructure Engineering team today."
                  ) is None


# --- when a recording starts ---------------------------------------------------------------

@pytest.fixture
def watch(monkeypatch, tmp_path):
    """The last dictation TYPED, still in the focused window, which now reads
    as *text*; returns what was offered, the settings and the text to change."""
    from types import SimpleNamespace

    from tuxtalk import atspi_helper, config, focused_window, last_dictation, remember_note
    from tuxtalk import live_settings as live
    from tuxtalk import recording_state as rs
    from tuxtalk import vocabulary
    offered, text = [], {"now": "Notes. I deployed it with Kubernetes yesterday. "}
    settings = SimpleNamespace(offer_to_remember=True, language="", auto_languages="",
                               language_mode="auto", dictation_language="en")
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.toml"))
    monkeypatch.setattr(live, "settings", settings)
    monkeypatch.setattr(rs.state, "last_message", object())
    monkeypatch.setattr(last_dictation, "on_screen", lambda: TYPED)
    monkeypatch.setattr(focused_window, "look", lambda: ("kate", None))
    monkeypatch.setattr(focused_window, "same_window", lambda a, b: text.get("same", True))
    monkeypatch.setattr(atspi_helper, "text_around_cursor",
                        lambda chars, focused_app=None: (text["now"], ""))
    monkeypatch.setattr(vocabulary, "existing_fix", lambda phrase: None)
    monkeypatch.setattr(remember_note, "offer", offered.append)
    return SimpleNamespace(offered=offered, settings=settings, text=text)


def test_a_corrected_dictation_is_offered_once(watch):
    cw.check_last_dictation()
    cw.check_last_dictation()
    assert watch.offered == [cw.Correction("cooper netties", "Kubernetes")]


def test_nothing_is_offered_with_the_setting_off(watch):
    watch.settings.offer_to_remember = False
    cw.check_last_dictation()
    assert watch.offered == []


def test_nothing_is_offered_in_another_window(watch):
    """The fix might be text that only looks like the dictation."""
    watch.text["same"] = None
    cw.check_last_dictation()
    assert watch.offered == []


def test_nothing_is_offered_when_dictating_in_german_only(watch):
    """The list that tells a name from an everyday word is English."""
    watch.settings.language, watch.settings.language_mode = "de", "manual"
    cw.check_last_dictation()
    assert watch.offered == []


def test_a_declined_fix_isnt_offered_again(watch):
    cw.decline(cw.Correction("cooper netties", "Kubernetes"))
    cw.check_last_dictation()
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

    from tuxtalk import config, remember_note, screen_message, vocabulary
    saved, said = [], []
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.toml"))
    monkeypatch.setattr(vocabulary, "save_fix", lambda phrase, word: saved.append((phrase, word)))
    monkeypatch.setattr(screen_message, "show_over_active_window",
                        lambda text, **k: said.append(text))
    return SimpleNamespace(module=remember_note, saved=saved, said=said)


def test_the_note_asks_in_plain_words(note):
    assert note.module.question(cw.Correction("cooper netties", "Kubernetes")) == (
        "Remember “Kubernetes” when you say “cooper netties”?")


def test_remember_saves_it_as_fix_a_word_does(note):
    from gi.repository import Gtk
    correction = cw.Correction("cooper netties", "Kubernetes")
    win, finish = note.module._build(correction, Gtk)
    remember = [b for b in _buttons(win) if b.get_label() == "Remember"][0]
    remember.clicked()
    finish(False)               # the timeout after a click changes nothing
    assert note.saved == [("cooper netties", "Kubernetes")]
    assert note.said == ["Remembered: Kubernetes"]
    assert not cw.was_declined(correction)


def test_no_means_never_again(note):
    from gi.repository import Gtk
    correction = cw.Correction("cooper netties", "Kubernetes")
    win, _finish = note.module._build(correction, Gtk)
    [b for b in _buttons(win) if b.get_label() == "No"][0].clicked()
    assert note.saved == [] and cw.was_declined(correction)


def test_no_answer_asks_again_next_time(note):
    """Ten seconds unseen, or a screen reader user who can't reach the
    buttons, declined the word for good."""
    from gi.repository import Gtk
    correction = cw.Correction("cooper netties", "Kubernetes")
    _win, finish = note.module._build(correction, Gtk)
    finish(None)
    assert note.saved == [] and not cw.was_declined(correction)


def test_a_name_keeps_its_own_marks():
    """"C#" was offered as "C": every mark at a word's ends was taken off."""
    assert _found("I wrote the app in see sharp last year.",
                  "I wrote the app in C# last year.") == ("see sharp", "C#")


def test_the_declined_list_is_this_users_alone(watch, tmp_path):
    cw.decline(cw.Correction("cooper netties", "Kubernetes"))
    assert (tmp_path / cw.DECLINED_FILE).stat().st_mode & 0o077 == 0


def test_an_unreadable_declined_list_offers_nothing_and_says_why(watch, tmp_path, caplog):
    (tmp_path / cw.DECLINED_FILE).write_bytes(b"\xff\xfe not text")
    cw.check_last_dictation()
    assert watch.offered == [] and "declined fixes" in caplog.text


def test_a_dictation_typed_while_reading_isnt_taken_for_a_fix(watch, monkeypatch):
    """The text read was the new dictation's, the dictation compared the old."""
    from tuxtalk import atspi_helper
    from tuxtalk import recording_state as rs

    def read_meanwhile(chars, focused_app=None):
        monkeypatch.setattr(rs.state, "last_message", object())
        return watch.text["now"], ""
    monkeypatch.setattr(atspi_helper, "text_around_cursor", read_meanwhile)
    cw.check_last_dictation()
    assert watch.offered == []


def test_the_note_never_takes_the_keyboard(note):
    from gi.repository import Gtk
    win, _finish = note.module._build(cw.Correction("cooper netties", "Kubernetes"), Gtk)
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
    win, _finish = note.module._build(cw.Correction("cooper netties", "Kubernetes"), Gtk)
    label = next(w for w in widgets(win) if isinstance(w, Gtk.Label) and w.get_text()
                 and "Remember “" in w.get_text())
    assert "cooper netties" in label.get_text()


def test_the_note_stays_while_dictating_and_goes_ten_seconds_after(note, monkeypatch):
    """It shows as the next dictation starts: on a timer from then, a long
    paragraph outlasted it, and it went while still being read. Each
    dictation ends with its full ten seconds."""
    from gi.repository import Gtk
    from tuxtalk import recording_state as rs
    win, finish = note.module._build(cw.Correction("cooper netties", "Kubernetes"), Gtk)
    monkeypatch.setattr(note.module, "_current", finish)
    left = [note.module.SHOWN_S]
    monkeypatch.setattr(rs.state, "is_recording", True)
    for _second in range(60):                               # a minute of talking
        assert note.module._count_down(finish, left) is True
    monkeypatch.setattr(rs.state, "is_recording", False)
    for _second in range(9):                                # nearly gone, then talk again
        note.module._count_down(finish, left)
    monkeypatch.setattr(rs.state, "is_recording", True)
    note.module._count_down(finish, left)
    monkeypatch.setattr(rs.state, "is_recording", False)
    ticks = 1
    while note.module._count_down(finish, left):
        ticks += 1
    assert ticks == note.module.SHOWN_S
    assert note.saved == [] and not cw.was_declined(cw.Correction("cooper netties", "Kubernetes"))
