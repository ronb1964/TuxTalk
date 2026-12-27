"""Words fitted to the sentence at the cursor go only into the window the
cursor was read in (delivery._KeptTo, focused_window.Held): another window
by the first key gets them as heard, and once some are in, the rest stay
out of any other. A spoken line break stays out of a terminal panel."""
import time

import pytest
from evdev import ecodes
from typing_rig import dictate, fake_desktop

from tuxtalk.desktop import atspi_helper, focused_window
from tuxtalk.output import keyboard_output, virtual_keyboard
from tuxtalk.service import delivery, history, last_dictation, live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.text.normalize import LINE_BREAK

ENTER, BREAK = ecodes.KEY_ENTER, [ecodes.KEY_LEFTSHIFT, ecodes.KEY_ENTER]
# Taken before the typing rig keeps Recent Dictations out of the tests that don't look.
ADD_ENTRY, SAVE = history.add_entry, history._save
# Said into a browser's "I wrote| yesterday.": fitted, and as heard.
SAID = "Call the inspector."
FITTED, HEARD = " call the inspector", "Call the inspector. "
# Three lines, each pasted, with a line break typed between them.
LINES = "Call the inspector new line order the plywood new line sweep up."
FIRST_LINE = " call the inspector."
FITTED_LINES = [FIRST_LINE, "Order the plywood.", "Sweep up"]


@pytest.fixture
def desktop(monkeypatch):
    """A browser focused with text around the cursor, every text option off."""
    seen = fake_desktop(monkeypatch)
    seen.update({"class": "brave-browser", "around": ("I wrote", " yesterday.")})
    for name, value in [("voice_editing", False), ("ai_corrections", False),
                        ("remove_fillers", False), ("swiss_spelling", False),
                        ("numbers_mode", None), ("no_final_period", False),
                        ("press_enter_after", False)]:
        monkeypatch.setattr(live, name, value)
    return seen


def typed(desktop):
    return "".join(map(str, desktop["typed"]))


def pasted(desktop, monkeypatch, readied, then=lambda: None):
    """Pasting on: each paste readies the clipboard (*readied*), then makes
    the delivery's checks right before its key, as the real one does; what
    happens once it's in, *then*."""
    def paste(text, **_):
        readied()
        check = keyboard_output.checks_before_keys()
        if check is not None:
            check()
        desktop["typed"].append(text)
        keyboard_output.this_thread.sends += 1     # its Ctrl+V, as the real paste counts
        then()
        return True
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("paste", "test"))
    monkeypatch.setattr(keyboard_output, "paste_text", paste)


def switched_as_the_words_go_in(desktop, monkeypatch, app):
    inject = delivery.inject_text

    def switch(*args, **kwargs):
        desktop["class"] = app
        return inject(*args, **kwargs)
    monkeypatch.setattr(delivery, "inject_text", switch)


def test_the_window_the_cursor_was_read_in_gets_the_words_fitted(desktop, monkeypatch):
    pasted(desktop, monkeypatch, readied=lambda: None)
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == FITTED_LINES


@pytest.mark.parametrize("app", ["firefox", "code", "libreoffice-calc", "konsole"])
@pytest.mark.parametrize("when", ["as the words go in", "as the clipboard is readied"])
def test_another_window_by_the_first_key_gets_the_words_as_heard(desktop, monkeypatch, app,
                                                                 when):
    """Fitted to a browser's sentence; by the time the first key goes in,
    another browser, a code editor, a spreadsheet or a terminal has the
    keys. On KDE, wl-copy readying the clipboard can hand the focus from the
    desktop to the last window."""
    if when == "as the words go in":
        switched_as_the_words_go_in(desktop, monkeypatch, app)
    else:
        pasted(desktop, monkeypatch, readied=lambda: desktop.update({"class": app}))
    dictate(monkeypatch, SAID)
    assert typed(desktop) == HEARD and rs.state.last_message.edges is None


@pytest.mark.parametrize("app", ["brave-browser", "konsole", "code"])
def test_sent_automatically_the_enter_goes_only_where_the_words_as_heard_may_be_sent(
        desktop, monkeypatch, keyboard, app):
    """"Send each dictation automatically" was decided for the browser; on
    KDE readying the clipboard handed the keys to a terminal or a code
    editor, and the words went in there as heard. A terminal's Enter runs
    them as a command, and nobody asked for an Enter in a code editor."""
    monkeypatch.setattr(live, "press_enter_after", True)
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], ("tray", desktop["class"])))
    pasted(desktop, monkeypatch, readied=lambda: desktop.update({"class": app}))
    dictate(monkeypatch, SAID)
    assert keyboard.typed_keys() == ([ENTER] if app == "brave-browser" else [])


def test_words_partway_in_go_on_only_in_the_window_they_went_into(desktop, monkeypatch,
                                                                  keyboard):
    """The first line went into one browser, then the user clicked into
    another: the rest stays out of the other window, where it could land
    in someone else's chat."""
    pasted(desktop, monkeypatch, readied=lambda: None,
           then=lambda: desktop.update({"class": "firefox"}))
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == [FIRST_LINE] and keyboard.typed_keys() == []


def test_the_words_go_on_only_in_the_window_the_desktop_named_once_it_could(desktop,
                                                                            monkeypatch,
                                                                            keyboard):
    """As the words began the desktop told only the app, then which window:
    from then on, a click into another window of the same browser stops them."""
    window, ids = [None], iter([None, ("tray", "{1}"), ("tray", "{2}")])
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    pasted(desktop, monkeypatch, lambda: window.__setitem__(0, next(ids, window[0])))
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == FITTED_LINES[:2]
    # Each line's break went into the window it was in; the next line didn't.
    assert keyboard.typed_keys() == BREAK * 2


def test_the_words_stop_where_their_window_loses_its_name(desktop, monkeypatch, keyboard):
    """Fitted for one browser window; once the first line and break were in,
    the desktop told only the app, as it may of another window of it, then
    named another: the rest stays out of both."""
    window, then = [("tray", "{1}")], iter([None, ("tray", "{2}")])
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    pasted(desktop, monkeypatch,
           lambda: desktop["typed"] and window.__setitem__(0, next(then, window[0])))
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == [FIRST_LINE] and keyboard.typed_keys() == BREAK


def test_the_words_stop_where_another_source_names_a_window_it_cant_confirm(desktop,
                                                                           monkeypatch,
                                                                           keyboard):
    """Plasma's X11 session: fitted for a browser window the tray named, the
    tray then stopped answering, and X11 named a window by its own number.
    Nothing says it's the same window: the words stop there."""
    window = [("tray", "{1}")]
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    pasted(desktop, monkeypatch,
           lambda: desktop["typed"] and window.__setitem__(0, ("compositor", 101)))
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == [FIRST_LINE] and keyboard.typed_keys() == BREAK


def test_a_click_between_the_two_looks_at_a_new_source_stops_the_words(desktop, monkeypatch,
                                                                       keyboard):
    """The quick look named X11's window 101, and the full one asked to
    confirm it window 202: another window was clicked into between them."""
    full, window = focused_window.TRAY_TIMEOUT_S, [("tray", "{1}")]

    def look(timeout=full):
        if window[0] == "X11":
            return desktop["class"], ("compositor", 101 if timeout < full else 202)
        return desktop["class"], window[0]
    monkeypatch.setattr(focused_window, "look", look)
    pasted(desktop, monkeypatch, lambda: desktop["typed"] and window.__setitem__(0, "X11"))
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == [FIRST_LINE] and keyboard.typed_keys() == BREAK


@pytest.mark.parametrize("app, window", [("brave-browser", "{2}"), ("org.kde.konsole", "{3}")])
def test_a_click_into_another_window_during_the_password_question_stops_the_words(
        desktop, monkeypatch, keyboard, app, window):
    """The password field is asked about after the window check, and the
    accessibility bus can take a moment: a click into another window
    meanwhile gets none of the rest, not even its line break."""
    focused = [("tray", "{1}")]
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], focused[0]))

    def is_password(*_, **__):
        if desktop["typed"]:
            desktop["class"], focused[0] = app, ("tray", window)
        return False
    monkeypatch.setattr(atspi_helper, "focused_is_password", is_password)
    pasted(desktop, monkeypatch, readied=lambda: None)
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == [FIRST_LINE] and keyboard.typed_keys() == []


def test_a_window_opening_during_the_first_password_question_gets_nothing(
        desktop, monkeypatch, keyboard):
    """The window was checked right before the question: one that opens
    while it's asked isn't where the words were going, and would get them
    all, as heard."""
    focused, refuse = [("tray", "{1}")], keyboard_output.refuse_password_field
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], focused[0]))

    def popup_opens():
        refuse()
        desktop["class"], focused[0] = "konsole", ("tray", "{2}")
    monkeypatch.setattr(keyboard_output, "refuse_password_field", popup_opens)
    pasted(desktop, monkeypatch, readied=lambda: None)
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == [] and keyboard.typed_keys() == []


@pytest.mark.parametrize("then, gets", [("{1}", FITTED), ("{2}", "")])
def test_a_window_only_x11_named_after_the_password_question_is_told_by_a_full_look(
        desktop, monkeypatch, keyboard, then, gets):
    """Plasma's X11 session: the tray slow for the quick look after the
    question, X11 answered with its own number. The same window gets the
    fitted words; another Firefox window clicked into meanwhile, nothing:
    words typed as heard went into it."""
    x11, refuse = [False], keyboard_output.refuse_password_field
    window = [("tray", "{1}")]

    def look(timeout=None):
        if x11[0] and timeout is not None:
            x11[0] = False
            return desktop["class"], ("compositor", 7)
        return desktop["class"], window[0]

    def asked():
        refuse()
        x11[0], window[0] = True, ("tray", then)
    monkeypatch.setattr(focused_window, "look", look)
    monkeypatch.setattr(keyboard_output, "refuse_password_field", asked)
    dictate(monkeypatch, SAID)
    assert typed(desktop) == gets and keyboard.typed_keys() == []


def test_a_click_into_a_password_field_while_a_busy_tray_is_waited_for_stops_the_words(
        desktop, monkeypatch, keyboard):
    """After the password field question the window is looked at once
    more. Where the tray is too busy for the quick look, the full one is
    waited for, and a click into a password field of the same window
    meanwhile is caught: the field is asked about again."""
    state = {"busy": False, "field": False}

    def look(timeout=focused_window.TRAY_TIMEOUT_S):
        if state["busy"] and timeout < focused_window.TRAY_TIMEOUT_S:
            return None, None
        state["field"] = state["busy"]      # clicked into while the tray was waited for
        return desktop["class"], ("tray", "{1}")

    def is_password(*_, **__):
        state["busy"] = bool(desktop["typed"])
        return state["field"]
    monkeypatch.setattr(focused_window, "look", look)
    monkeypatch.setattr(atspi_helper, "focused_is_password", is_password)
    pasted(desktop, monkeypatch, readied=lambda: None)
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == [FIRST_LINE] and keyboard.typed_keys() == []


def test_a_click_into_a_password_field_during_a_slow_look_after_its_question_stops_the_words(
        desktop, monkeypatch, keyboard):
    """The look after the password field question answered, but took longer
    than the question may: a click into a password field meanwhile is
    caught, as the field is asked about again."""
    state = {"asked": False, "field": False}

    def look(timeout=None):
        if state["asked"] and not state["field"]:
            time.sleep(0.06)
            state["field"] = True   # clicked into while the look was answered
        return desktop["class"], ("tray", "{1}")

    def is_password(*_, **__):
        state["asked"] = bool(desktop["typed"])
        return state["field"]
    monkeypatch.setattr(focused_window, "look", look)
    monkeypatch.setattr(atspi_helper, "focused_is_password", is_password)
    pasted(desktop, monkeypatch, readied=lambda: None)
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == [FIRST_LINE] and keyboard.typed_keys() == []


def test_the_words_go_in_as_heard_where_the_window_the_delivery_first_saw_was_another(
        desktop, monkeypatch, keyboard):
    """The cursor was read where the desktop named only the browser; as the
    delivery began it named one window, and the look to confirm it another:
    the second gets the words as heard, not fitted to the first one's sentence."""
    windows, inject = iter([None]), delivery.inject_text

    def begin(*args, **kwargs):
        nonlocal windows
        if kwargs.get("fitted_for"):        # the words as heard find the second there
            windows = iter([("tray", "{1}")])
        return inject(*args, **kwargs)
    monkeypatch.setattr(delivery, "inject_text", begin)
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], next(windows, ("tray", "{2}"))))
    pasted(desktop, monkeypatch, readied=lambda: None)
    dictate(monkeypatch, SAID)
    assert typed(desktop) == HEARD and keyboard.typed_keys() == []


def test_the_words_go_in_as_heard_where_another_window_of_the_app_is_clicked_into(
        desktop, monkeypatch, keyboard):
    """The cursor was read where the desktop named only the browser; as the
    delivery began it named the window, and as the clipboard was readied the
    user clicked into another window of it: that one gets the words as heard."""
    window, inject = [None], delivery.inject_text

    def begin(*args, **kwargs):
        if kwargs.get("fitted_for"):        # the words as heard find the second there
            window[0] = ("tray", "{1}")
        return inject(*args, **kwargs)
    monkeypatch.setattr(delivery, "inject_text", begin)
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    pasted(desktop, monkeypatch, readied=lambda: window.__setitem__(0, ("tray", "{2}")))
    dictate(monkeypatch, SAID)
    assert typed(desktop) == HEARD and keyboard.typed_keys() == []


def test_a_click_into_dolphins_terminal_panel_during_the_password_question_stops_the_words(
        desktop, monkeypatch, keyboard):
    """The terminal panel is asked about again after the password field
    question: a click into it meanwhile, in the same Dolphin window, gets
    no line break, which would run what's typed there."""
    desktop["class"] = "org.kde.dolphin"
    panel = []
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], ("tray", "{1}")))
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", lambda **_: bool(panel))

    def is_password(*_, **__):
        if desktop["typed"]:
            panel.append(True)
        return False
    monkeypatch.setattr(atspi_helper, "focused_is_password", is_password)
    pasted(desktop, monkeypatch, readied=lambda: None)
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == [FIRST_LINE] and keyboard.typed_keys() == []


def test_a_line_break_waits_for_the_panel_answer_about_its_own_window(desktop, monkeypatch,
                                                                      keyboard):
    """Fitted for one Dolphin window: before a line break the desktop told
    only the app for a moment, and as the bus answered "not the terminal
    panel" the user clicked into another Dolphin. The answer was about the
    first: no line break goes into the second, whose panel may run it."""
    desktop["class"] = "org.kde.dolphin"
    window, clicking = [("tray", "{1}")], []
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))

    def answer(**_):
        if clicking:
            window[0] = ("tray", "{2}")
        return False
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", answer)

    def only_the_app_then_a_click():
        window[0] = None
        clicking.append(True)
    pasted(desktop, monkeypatch, readied=lambda: None, then=only_the_app_then_a_click)
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == [FIRST_LINE] and keyboard.typed_keys() == []


def test_one_dolphin_window_named_by_the_tray_and_by_x11_gets_all_the_words(desktop,
                                                                            monkeypatch):
    """Plasma's X11 session: the quick look before each part gets X11's
    number for the window, the full one the tray's: one window all along."""
    desktop["class"] = "org.kde.dolphin"
    full = focused_window.TRAY_TIMEOUT_S
    monkeypatch.setattr(focused_window, "look", lambda timeout=full: (
        desktop["class"], ("compositor", 101) if timeout < full else ("tray", "{1}")))
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", lambda **_: False)
    pasted(desktop, monkeypatch, readied=lambda: None)
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == FITTED_LINES


def test_a_password_field_clicked_while_the_window_is_checked_gets_none_of_it(desktop,
                                                                             monkeypatch):
    """The tray missed its quick answer before the paste, and while it was
    asked again the user clicked into the page's password field: the paste
    is checked for it after, and nothing goes in."""
    full, password = focused_window.TRAY_TIMEOUT_S, []

    def look(timeout=full):
        if timeout < full:
            password.append(False)
            return None, None
        if password:
            password[0] = True
        return desktop["class"], ("tray", "{1}")
    monkeypatch.setattr(focused_window, "look", look)
    monkeypatch.setattr(atspi_helper, "focused_is_password", lambda *a, **k: any(password))
    pasted(desktop, monkeypatch, readied=lambda: None)
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == []


def test_a_tray_slow_to_answer_once_doesnt_cut_the_words_short(desktop, monkeypatch):
    """Before each line the tray gets a quick question; busy for a moment,
    it misses one: it's asked again, given all the time it may take, and
    all the words go in."""
    look, readied, asked = focused_window.look, [], []
    full = focused_window.TRAY_TIMEOUT_S

    def busy(timeout=full):
        missed = len(readied) == 2 and timeout < full and (timeout, None) not in asked
        asked.append((timeout, None if missed else look(timeout)[0]))
        return (None, None) if missed else look(timeout)
    monkeypatch.setattr(focused_window, "look", busy)
    pasted(desktop, monkeypatch, readied=lambda: readied.append(True))
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == FITTED_LINES
    missed = [n for n, (timeout, answer) in enumerate(asked) if timeout < full and answer is None]
    assert missed and asked[missed[0] + 1] == (full, "brave-browser")


def test_words_the_portal_stopped_partway_arent_typed_again_as_heard(desktop, monkeypatch):
    """The Flatpak types through the desktop's portal, whose keys the
    virtual keyboard doesn't count: stopped after the first line, the rest
    isn't typed again from the start, doubling it."""
    def first_line_then_stopped(text, mode, one_block=False, *, where):
        desktop["typed"].append(text.split(LINE_BREAK)[0])
        raise virtual_keyboard.StoppedPartway("type", "moved")
    monkeypatch.setattr(delivery, "deliver_text", first_line_then_stopped)
    dictate(monkeypatch, LINES)
    assert desktop["typed"] == [FIRST_LINE]


def test_typed_as_heard_instead_recent_dictations_and_undo_have_what_went_in(desktop,
                                                                             monkeypatch):
    """Recovered from Recent Dictations, taken back with undo or edited by
    voice, the dictation is what the window got, not the fitted words it
    didn't take: the text read around the cursor was another window's."""
    monkeypatch.setattr(history, "add_entry", ADD_ENTRY)
    history.add_entry("An older dictation.")
    switched_as_the_words_go_in(desktop, monkeypatch, "code")
    dictate(monkeypatch, SAID)
    assert typed(desktop) == HEARD
    assert history.get_entries() == [SAID, "An older dictation."]
    assert rs.state.last_inserted_text == last_dictation.on_screen() == HEARD
    assert rs.state.last_message.edges is None


def test_recent_dictations_that_cant_be_saved_keep_what_they_had(desktop, monkeypatch):
    """A full runtime folder as the words as heard take the fitted ones'
    place: the list stays as it was, never cleared as a refused password is."""
    monkeypatch.setattr(history, "add_entry", ADD_ENTRY)
    history.add_entry("An older dictation.")
    saves = []

    def save(entries):
        saves.append(entries)
        return len(saves) != 2 and SAVE(entries)    # the second: the words as heard
    monkeypatch.setattr(history, "_save", save)
    switched_as_the_words_go_in(desktop, monkeypatch, "code")
    dictate(monkeypatch, SAID)
    assert history.get_entries() == [FITTED.strip(), "An older dictation."]


def test_fitted_words_then_the_words_as_heard_refused_leave_neither_in_recent_dictations(
        desktop, monkeypatch):
    """Refused for a password field after the fitted words were: either may
    hold the password, and neither stays, even where saving the words as
    heard in the fitted ones' place fails."""
    monkeypatch.setattr(history, "add_entry", ADD_ENTRY)
    history.add_entry("An older dictation.")
    monkeypatch.setattr(history, "_save",
                        lambda entries: entries[0].lower() != SAID.lower() and SAVE(entries))
    inject, tries = delivery.inject_text, []

    def switch(*args, **kwargs):
        desktop["class"] = "code"
        tries.append(args[0])
        if len(tries) == 2:     # by the words as heard, a login box has the focus
            monkeypatch.setattr(atspi_helper, "focused_is_password", lambda *a, **k: True)
        return inject(*args, **kwargs)
    monkeypatch.setattr(delivery, "inject_text", switch)
    dictate(monkeypatch, SAID)
    assert tries == [FITTED, HEARD]
    assert typed(desktop) == "" and history.get_entries() == ["An older dictation."]


def test_fitted_words_that_couldnt_be_saved_leave_the_words_as_heard_once_saving_works(
        desktop, monkeypatch):
    """The fitted words' save failed (a full runtime folder for a moment):
    the words as heard, typed instead, are kept once they can be."""
    monkeypatch.setattr(history, "add_entry", ADD_ENTRY)
    saves = []

    def save(entries):
        saves.append(entries)
        return len(saves) != 1 and SAVE(entries)
    monkeypatch.setattr(history, "_save", save)
    switched_as_the_words_go_in(desktop, monkeypatch, "code")
    dictate(monkeypatch, SAID)
    assert history.get_entries() == [SAID]


@pytest.mark.parametrize("meanwhile", ["cleared", "raised"])
def test_recent_dictations_after_the_words_as_heard_are_what_happened_meanwhile(
        desktop, monkeypatch, meanwhile):
    """Recent Dictations cleared from the tray as the words as heard go in
    stays cleared; and typing that fails with an error still leaves the
    words as heard there to paste, not the fitted ones the window refused."""
    monkeypatch.setattr(history, "add_entry", ADD_ENTRY)
    inject, tries = delivery.inject_text, []

    def switch(*args, **kwargs):
        desktop["class"] = "code"
        tries.append(args[0])
        if len(tries) == 2 and meanwhile == "cleared":
            history.clear()
        elif len(tries) == 2:
            raise RuntimeError("the keyboard went away")
        return inject(*args, **kwargs)
    monkeypatch.setattr(delivery, "inject_text", switch)
    dictate(monkeypatch, SAID)
    assert history.get_entries() == ([] if meanwhile == "cleared" else [SAID])


def test_a_switch_as_the_panel_is_asked_about_gets_the_words_as_heard(desktop, monkeypatch):
    """Read in one Dolphin window ("I wrote| yesterday."), then, as the bus
    was asked about its terminal panel, the user clicked into another: the
    words go in as heard, not fitted to the first one's sentence."""
    desktop["class"] = "org.kde.dolphin"
    window = [("tray", "{1}")]
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))

    def answer(**_):
        window[0] = ("tray", "{2}")
        return False
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", answer)
    dictate(monkeypatch, SAID)
    assert typed(desktop) == HEARD and rs.state.last_message.edges is None
