"""Lists and paragraphs in a dictation (TuxTalk Labs): which dictations are
laid out, and which are typed as said whatever the AI would say."""
import threading

import time

import pytest
from evdev import ecodes
from typing_rig import dictate, fake_desktop

from tuxtalk.ai import cleanup as ai_cleanup, download as ai_download, layout
from tuxtalk.ai import server as ai_server
from tuxtalk.ai.layout import ITEM, SAME
from tuxtalk.config import Settings
from tuxtalk.desktop import atspi_helper, focused_window
from tuxtalk.output import keyboard_output, virtual_keyboard
from tuxtalk.service import delivery, history, last_dictation, live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.text.normalize import LINE_BREAK

ENTER = ecodes.KEY_ENTER
# Taken before the typing rig keeps Recent Dictations out of the tests that don't look.
ADD_ENTRY, SAVE = history.add_entry, history._save
SAID = "Things for tomorrow. First, call the inspector. Second, order the plywood."
LAID_OUT = (f"Things for tomorrow:{LINE_BREAK}1. Call the inspector.{LINE_BREAK}"
            "2. Order the plywood. ")


class _AI:
    """The local AI: finds a list in every dictation, and rewrites a tone."""

    def __init__(self):
        self.asked = []

    def is_ready(self):
        return True

    def layout_labels(self, pieces):
        self.asked.append("layout")
        return [SAME] + [ITEM] * (len(pieces) - 1)

    def edit(self, text, instruction, keep_lines):
        self.asked.append("tone")
        return "Kindly call the inspector and order the plywood."


@pytest.fixture
def desktop(monkeypatch):
    """A browser focused, Lists and paragraphs on, every other text option off."""
    seen = fake_desktop(monkeypatch)
    seen["class"] = "brave-browser"
    seen["ai"] = _AI()
    for name, value in [("lists_and_paragraphs", True), ("ai_engine", seen["ai"]),
                        ("voice_editing", False), ("ai_corrections", False),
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


def test_a_counted_dictation_is_typed_as_a_list(desktop, monkeypatch):
    dictate(monkeypatch, SAID)
    assert typed(desktop) == LAID_OUT


def test_in_french_the_colon_before_a_list_is_spaced_as_french_writes_it(desktop,
                                                                          monkeypatch):
    monkeypatch.setattr(live, "command_language", "fr")
    dictate(monkeypatch, "Pour demain. Premièrement, appeler l'inspecteur. "
                         "Deuxièmement, commander le contreplaqué.")
    assert typed(desktop).startswith(f"Pour demain\u00a0:{LINE_BREAK}1. Appeler")


def test_with_the_setting_off_the_ai_is_never_asked(desktop, monkeypatch):
    monkeypatch.setattr(live, "lists_and_paragraphs", False)
    dictate(monkeypatch, SAID)
    assert typed(desktop) == SAID + " " and desktop["ai"].asked == []


def test_a_type_at_pause_phrase_is_typed_as_said(desktop, monkeypatch):
    """Its earlier phrases are on screen already: half a message can't be laid out."""
    dictate(monkeypatch, SAID, chunk_role="last")
    assert desktop["ai"].asked == []


def test_with_type_at_pause_on_a_whole_dictation_is_typed_as_said_too(desktop, monkeypatch):
    """Whether it pauses or not isn't known until it ends: none is laid out."""
    monkeypatch.setattr(live, "chunk_pause_seconds", 1.5)
    dictate(monkeypatch, SAID)
    assert desktop["ai"].asked == []


@pytest.mark.parametrize("app", ["konsole", "code", "libreoffice-calc", "gnumeric",
                                 "plasmashell"])
def test_in_a_terminal_code_editor_or_spreadsheet_the_words_are_typed_as_said(desktop,
                                                                             monkeypatch, app):
    """A line break is typed as Shift+Enter, which a terminal may take for
    Enter and a spreadsheet takes for the end of the cell. KDE's desktop
    hands the keys on to the last window, which may be a terminal."""
    desktop["class"] = app
    dictate(monkeypatch, SAID)
    assert desktop["ai"].asked == []


@pytest.mark.parametrize("terminal", [True, False, None])
def test_where_the_desktop_cant_name_the_window_nothing_is_laid_out(desktop, monkeypatch,
                                                                    terminal):
    """GNOME on Wayland without the extension names no window. A terminal
    may take the Shift+Enter of a line break nobody said for Enter, and run
    the line; the accessibility bus is sure only of a terminal it can see,
    and with kitty in front another app's stale answer says "not one"."""
    desktop["class"] = None
    monkeypatch.setattr(focused_window, "unknown_is_terminal", lambda: terminal)
    dictate(monkeypatch, SAID)
    assert desktop["ai"].asked == []


@pytest.mark.parametrize("app", [None, "code", "libreoffice-calc", "konsole"])
@pytest.mark.parametrize("when", ["while the AI works", "as the words go in",
                                  "as the clipboard is readied"])
def test_a_window_changed_after_the_layout_was_asked_for_gets_the_words_as_said(
        desktop, monkeypatch, app, when):
    """The layout was made for a browser; by the time a key of it goes in, a
    window that can't be named (a terminal the bus can't see, answering "not
    one"), a code editor, a spreadsheet or a terminal has the keys. On KDE,
    wl-copy readying the clipboard can hand the focus from the desktop to
    the last window."""
    monkeypatch.setattr(focused_window, "unknown_is_terminal", lambda: False)
    if when == "while the AI works":
        answer = desktop["ai"].layout_labels

        def switch(pieces):
            desktop["class"] = app
            return answer(pieces)
        monkeypatch.setattr(desktop["ai"], "layout_labels", switch)
    elif when == "as the words go in":
        switched_as_the_words_go_in(desktop, monkeypatch, app)
    else:
        pasted(desktop, monkeypatch, readied=lambda: desktop.update({"class": app}))
    dictate(monkeypatch, SAID)
    assert typed(desktop) == SAID + " "


@pytest.mark.parametrize("app", ["brave-browser", "konsole", "code"])
def test_sent_automatically_the_enter_goes_only_where_the_words_as_said_may_be_sent(
        desktop, monkeypatch, keyboard, app):
    """"Send each dictation automatically" was decided for the browser; on
    KDE readying the clipboard handed the keys to a terminal or a code
    editor, and the words went in there as said. A terminal's Enter runs
    them as a command, and nobody asked for an Enter in a code editor."""
    monkeypatch.setattr(live, "press_enter_after", True)
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], ("tray", desktop["class"])))
    pasted(desktop, monkeypatch, readied=lambda: desktop.update({"class": app}))
    dictate(monkeypatch, SAID)
    # The list's two line breaks are Shift+Enter; the send is Enter alone.
    breaks_then_send = [ecodes.KEY_LEFTSHIFT, ENTER] * 2 + [ENTER]
    assert keyboard.typed_keys() == (breaks_then_send if app == "brave-browser" else [])


def test_a_list_partway_in_goes_on_only_in_the_window_it_went_into(desktop, monkeypatch,
                                                                   keyboard):
    """Its first line went into one browser, then the user clicked into
    another: the rest of the list stays out of the other window, where it
    could land in someone else's chat."""
    pasted(desktop, monkeypatch, readied=lambda: None,
           then=lambda: desktop.update({"class": "firefox"}))
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == ["Things for tomorrow:"] and keyboard.typed_keys() == []


def test_a_list_goes_on_only_in_the_window_the_desktop_named_once_it_could(desktop,
                                                                           monkeypatch,
                                                                           keyboard):
    """As the list began the desktop told only the app, then which window:
    from then on, a click into another window of the same browser stops it."""
    window, ids = [None], iter([None, ("tray", "{1}"), ("tray", "{2}")])
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    pasted(desktop, monkeypatch, lambda: window.__setitem__(0, next(ids, window[0])))
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == ["Things for tomorrow:", "1. Call the inspector."]
    # Each line's break went into the window it was in; the next line didn't.
    assert keyboard.typed_keys() == [ecodes.KEY_LEFTSHIFT, ENTER] * 2


def test_a_list_stops_where_the_window_it_was_made_for_loses_its_name(desktop, monkeypatch,
                                                                       keyboard):
    """Laid out for one browser window; once its first line and break were
    in, the desktop told only the app, as it may of another window of it,
    then named another: the rest of the list stays out of both."""
    window, then = [("tray", "{1}")], iter([None, ("tray", "{2}")])
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    pasted(desktop, monkeypatch,
           lambda: desktop["typed"] and window.__setitem__(0, next(then, window[0])))
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == ["Things for tomorrow:"]
    assert keyboard.typed_keys() == [ecodes.KEY_LEFTSHIFT, ENTER]


def test_a_list_stops_where_another_source_names_a_window_it_cant_confirm(desktop, monkeypatch,
                                                                         keyboard):
    """Plasma's X11 session: laid out for a browser window the tray named,
    the tray then stopped answering, and X11 named a window by its own
    number. Nothing says it's the same window: the list stops there."""
    window = [("tray", "{1}")]
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    pasted(desktop, monkeypatch,
           lambda: desktop["typed"] and window.__setitem__(0, ("compositor", 101)))
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == ["Things for tomorrow:"]
    assert keyboard.typed_keys() == [ecodes.KEY_LEFTSHIFT, ENTER]


def test_a_click_between_the_two_looks_at_a_new_source_stops_a_list(desktop, monkeypatch,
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
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == ["Things for tomorrow:"]
    assert keyboard.typed_keys() == [ecodes.KEY_LEFTSHIFT, ENTER]


@pytest.mark.parametrize("app, window", [("brave-browser", "{2}"), ("org.kde.konsole", "{3}")])
def test_a_click_into_another_window_during_the_password_question_stops_a_list(
        desktop, monkeypatch, keyboard, app, window):
    """The password field is asked about after the window check, and the
    accessibility bus can take a moment: a click into another window
    meanwhile gets none of the list, not even its line break."""
    focused = [("tray", "{1}")]
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], focused[0]))

    def is_password(*_, **__):
        if desktop["typed"]:
            desktop["class"], focused[0] = app, ("tray", window)
        return False
    monkeypatch.setattr(atspi_helper, "focused_is_password", is_password)
    pasted(desktop, monkeypatch, readied=lambda: None)
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == ["Things for tomorrow:"]
    assert keyboard.typed_keys() == []


def test_a_click_into_a_password_field_while_a_busy_tray_is_waited_for_stops_a_list(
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
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == ["Things for tomorrow:"] and keyboard.typed_keys() == []


def test_a_click_into_a_password_field_during_a_slow_look_after_its_question_stops_a_list(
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
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == ["Things for tomorrow:"] and keyboard.typed_keys() == []


def test_a_list_stops_where_the_window_its_delivery_first_saw_was_another(desktop, monkeypatch,
                                                                         keyboard):
    """The cursor was read where the desktop named only the browser; as the
    delivery began it named one window, and the look to confirm it another:
    the list isn't laid out in the second, whose words go in as said."""
    windows, inject = iter([None]), delivery.inject_text

    def begin(*args, **kwargs):
        nonlocal windows
        windows = iter([("tray", "{1}")])
        return inject(*args, **kwargs)
    monkeypatch.setattr(delivery, "inject_text", begin)
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], next(windows, ("tray", "{2}"))))
    pasted(desktop, monkeypatch, readied=lambda: None)
    dictate(monkeypatch, SAID)
    assert typed(desktop) == SAID + " " and keyboard.typed_keys() == []


def test_a_click_into_dolphins_terminal_panel_during_the_password_question_stops_a_list(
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
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == ["Things for tomorrow:"] and keyboard.typed_keys() == []


def test_a_list_goes_only_into_the_window_its_delivery_first_saw(desktop, monkeypatch,
                                                                keyboard):
    """The cursor was read where the desktop named only the browser; as the
    delivery began it named the window, and as the clipboard was readied the
    user clicked into another window of it: that one gets the words as
    said, with no line breaks."""
    window, inject = [None], delivery.inject_text

    def begin(*args, **kwargs):
        window[0] = ("tray", "{1}")
        return inject(*args, **kwargs)
    monkeypatch.setattr(delivery, "inject_text", begin)
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))
    pasted(desktop, monkeypatch, readied=lambda: window.__setitem__(0, ("tray", "{2}")))
    dictate(monkeypatch, SAID)
    assert typed(desktop) == SAID + " " and keyboard.typed_keys() == []


def test_a_list_break_waits_for_the_panel_answer_about_its_own_window(desktop, monkeypatch,
                                                                      keyboard):
    """Laid out for one Dolphin window: before a line break the desktop told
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
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == ["Things for tomorrow:"] and keyboard.typed_keys() == []


def test_one_dolphin_window_named_by_the_tray_and_by_x11_gets_the_whole_list(desktop,
                                                                             monkeypatch):
    """Plasma's X11 session: the quick look before each part gets X11's
    number for the window, the full one the tray's: one window all along."""
    desktop["class"] = "org.kde.dolphin"
    full = focused_window.TRAY_TIMEOUT_S
    monkeypatch.setattr(focused_window, "look", lambda timeout=full: (
        desktop["class"], ("compositor", 101) if timeout < full else ("tray", "{1}")))
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", lambda **_: False)
    pasted(desktop, monkeypatch, readied=lambda: None)
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == ["Things for tomorrow:", "1. Call the inspector.",
                                "2. Order the plywood. "]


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


def test_a_tray_slow_to_answer_once_doesnt_cut_a_list_short(desktop, monkeypatch):
    """Before each line the tray gets a quick question; busy for a moment,
    it misses one: it's asked again, given all the time it may take, and
    the whole list goes in."""
    look, readied, asked = focused_window.look, [], []
    full = focused_window.TRAY_TIMEOUT_S

    def busy(timeout=full):
        missed = len(readied) == 2 and timeout < full and (timeout, None) not in asked
        asked.append((timeout, None if missed else look(timeout)[0]))
        return (None, None) if missed else look(timeout)
    monkeypatch.setattr(focused_window, "look", busy)
    pasted(desktop, monkeypatch, readied=lambda: readied.append(True))
    dictate(monkeypatch, SAID)
    # Each line pasted; the breaks between them are keys.
    assert desktop["typed"] == ["Things for tomorrow:", "1. Call the inspector.",
                                "2. Order the plywood. "]
    missed = [n for n, (timeout, answer) in enumerate(asked) if timeout < full and answer is None]
    assert missed and asked[missed[0] + 1] == (full, "brave-browser")


def test_a_list_the_portal_stopped_partway_isnt_typed_again_as_said(desktop, monkeypatch):
    """The Flatpak types through the desktop's portal, whose keys the
    virtual keyboard doesn't count: stopped after its first line, the rest
    isn't typed again from the start, doubling it."""
    def first_line_then_stopped(text, mode, one_block=False, *, where):
        desktop["typed"].append(text.split(LINE_BREAK)[0])
        raise virtual_keyboard.StoppedPartway("type", "layout")
    monkeypatch.setattr(delivery, "deliver_text", first_line_then_stopped)
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == ["Things for tomorrow:"]


def test_typed_as_said_instead_recent_dictations_and_undo_have_what_went_in(desktop,
                                                                             monkeypatch):
    """Recovered from Recent Dictations, taken back with undo or edited by
    voice, the dictation is what the window got: not the layout it didn't
    take. The text read around the cursor was another window's."""
    monkeypatch.setattr(history, "add_entry", ADD_ENTRY)
    history.add_entry("An older dictation.")
    desktop["around"] = ("I wrote", " yesterday.")
    switched_as_the_words_go_in(desktop, monkeypatch, "code")
    dictate(monkeypatch, SAID)
    assert typed(desktop) == SAID + " "
    assert history.get_entries() == [SAID, "An older dictation."]
    assert rs.state.last_inserted_text == last_dictation.on_screen() == SAID + " "
    assert rs.state.last_message.edges is None


def test_recent_dictations_that_cant_be_saved_keep_what_they_had(desktop, monkeypatch):
    """A full runtime folder as the words as said take the layout's place:
    the list stays as it was, never cleared as a refused password is."""
    monkeypatch.setattr(history, "add_entry", ADD_ENTRY)
    history.add_entry("An older dictation.")
    saves = []

    def save(entries):
        saves.append(entries)
        return len(saves) != 2 and SAVE(entries)    # the second: the words as said
    monkeypatch.setattr(history, "_save", save)
    switched_as_the_words_go_in(desktop, monkeypatch, "code")
    dictate(monkeypatch, SAID)
    assert history.get_entries() == [LAID_OUT.replace(LINE_BREAK, "\n").strip(),
                                     "An older dictation."]


def test_a_layout_then_the_words_as_said_refused_leave_neither_in_recent_dictations(
        desktop, monkeypatch):
    """Refused for a password field after the layout was: either may hold the
    password, and neither stays, even where saving the words as said in the
    layout's place fails."""
    monkeypatch.setattr(history, "add_entry", ADD_ENTRY)
    history.add_entry("An older dictation.")
    monkeypatch.setattr(history, "_save",
                        lambda entries: not entries[0].startswith(SAID[:20]) and SAVE(entries))
    inject, tries = delivery.inject_text, []

    def switch(*args, **kwargs):
        desktop["class"] = "code"
        tries.append(args[0])
        if len(tries) == 2:     # by the words as said, a login box has the focus
            monkeypatch.setattr(atspi_helper, "focused_is_password", lambda *a, **k: True)
        return inject(*args, **kwargs)
    monkeypatch.setattr(delivery, "inject_text", switch)
    dictate(monkeypatch, SAID)
    assert tries == [LAID_OUT, SAID + " "]
    assert typed(desktop) == "" and history.get_entries() == ["An older dictation."]


def test_a_layout_that_couldnt_be_saved_leaves_its_words_as_said_once_saving_works(
        desktop, monkeypatch):
    """The layout's save failed (a full runtime folder for a moment): the
    words as said, typed instead, are kept once they can be."""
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
def test_recent_dictations_after_the_words_as_said_are_what_happened_meanwhile(
        desktop, monkeypatch, meanwhile):
    """Recent Dictations cleared from the tray as the words as said go in
    stays cleared; and typing that fails with an error still leaves the
    words as said there to paste, not the layout the window refused."""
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


def test_a_switch_right_after_the_cursor_was_read_gets_the_words_unfitted(desktop,
                                                                          monkeypatch):
    """Read in a browser ("I wrote| yesterday."), then Kate got the focus,
    whose terminal panel the bus can't rule out as the words go in: the
    words as said aren't fitted to the browser's sentence."""
    desktop.update({"around": ("I wrote", " yesterday.")})
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], ("tray", desktop["class"])))
    read, panel = keyboard_output.text_around_cursor, [False]

    def read_then_switch(*args, **kwargs):
        desktop["class"] = "org.kde.kate"
        return read(*args, **kwargs)
    monkeypatch.setattr(keyboard_output, "text_around_cursor", read_then_switch)
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", lambda **_: panel[0])
    inject = delivery.inject_text

    def unsure(*args, **kwargs):
        panel[0] = None
        return inject(*args, **kwargs)
    monkeypatch.setattr(delivery, "inject_text", unsure)
    dictate(monkeypatch, SAID)
    assert typed(desktop) == SAID + " " and rs.state.last_message.edges is None


def test_a_switch_as_the_panel_is_asked_about_gets_the_words_unfitted(desktop, monkeypatch):
    """Read in one Dolphin window ("I wrote| yesterday."), then, as the bus
    was asked about its terminal panel, the user clicked into another: the
    words go in as said, not fitted to the first one's sentence."""
    desktop.update({"class": "org.kde.dolphin", "around": ("I wrote", " yesterday.")})
    window = [("tray", "{1}")]
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], window[0]))

    def answer(**_):
        window[0] = ("tray", "{2}")
        return False
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", answer)
    dictate(monkeypatch, SAID)
    assert typed(desktop) == SAID + " " and rs.state.last_message.edges is None


def test_a_list_fitted_in_one_browser_goes_into_another_as_said(desktop, monkeypatch):
    """Read in Brave ("I wrote| yesterday."), then Firefox got the focus as
    the clipboard was readied: the list, fitted to Brave's sentence, stays
    out, and the words go in as said, not fitted to it either."""
    desktop.update({"around": ("I wrote", " yesterday.")})
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], ("tray", desktop["class"])))
    pasted(desktop, monkeypatch, lambda: desktop.update({"class": "firefox"}))
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == [SAID + " "] and rs.state.last_message.edges is None


def test_no_list_into_konsole_clicked_into_as_dolphins_panel_is_asked(desktop, monkeypatch,
                                                                     keyboard):
    """The panel question before a list's first paste takes a moment: a
    click into Konsole meanwhile, and its "not the panel" is about Dolphin's
    file view. No line of the list goes into the terminal, nor a Shift+Enter."""
    desktop["class"], typing = "org.kde.dolphin", []
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], ("tray", desktop["class"])))

    def panel(**_):
        if typing:
            desktop["class"] = "org.kde.konsole"
        return False
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", panel)
    pasted(desktop, monkeypatch, lambda: typing.append(True))
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == [SAID + " "] and keyboard.typed_keys() == []


def test_words_as_said_fitted_in_kate_go_into_firefox_unfitted(desktop, monkeypatch):
    """Kate refused the list (its terminal panel unknown for a moment), and
    as the words as said, fitted to Kate's sentence, were readied, Firefox
    got the focus: they go in there as said, not fitted to Kate's cursor."""
    desktop.update({"class": "org.kde.kate", "around": ("I wrote", " yesterday.")})
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], ("tray", desktop["class"])))
    panel, readied = [False], []
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", lambda **_: panel[0])

    def ready():
        readied.append(True)
        if len(readied) == 1:
            panel[0] = None
        else:
            desktop["class"] = "firefox"
    pasted(desktop, monkeypatch, ready)
    dictate(monkeypatch, SAID)
    assert desktop["typed"] == [SAID + " "] and rs.state.last_message.edges is None


def test_refused_in_the_window_it_was_made_for_the_words_are_fitted_to_the_cursor(
        desktop, monkeypatch):
    """Kate, whose terminal panel the accessibility bus was too slow to rule
    out as the words went in: the words as said go into the sentence at the
    cursor as they would have with the layout off."""
    desktop.update({"class": "org.kde.kate", "around": ("I wrote", " yesterday.")})
    monkeypatch.setattr(focused_window, "look",
                        lambda timeout=None: (desktop["class"], ("tray", "{3e1f}")))
    panel = [False]
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", lambda **_: panel[0])
    monkeypatch.setattr(live, "lists_and_paragraphs", False)
    dictate(monkeypatch, SAID)
    as_said, desktop["typed"] = typed(desktop), []
    monkeypatch.setattr(live, "lists_and_paragraphs", True)
    inject = delivery.inject_text

    def unsure(*args, **kwargs):
        panel[0] = None
        return inject(*args, **kwargs)
    monkeypatch.setattr(delivery, "inject_text", unsure)
    dictate(monkeypatch, SAID)
    assert typed(desktop) == as_said and as_said.startswith(" things for tomorrow")


@pytest.mark.parametrize("panel", [True, None])
def test_in_kate_the_layout_waits_for_the_bus_to_say_the_terminal_panel_isnt_focused(
        desktop, monkeypatch, panel):
    """Kate's terminal panel is Konsole with Kate's window class: only the
    accessibility bus can tell it, and where it can't, no line break goes in."""
    desktop["class"] = "org.kde.kate"
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", lambda **_: panel)
    dictate(monkeypatch, SAID)
    assert desktop["ai"].asked == [] and LINE_BREAK not in typed(desktop)


def test_in_kate_with_the_focus_in_the_document_the_words_are_laid_out(desktop, monkeypatch):
    desktop["class"] = "org.kde.kate"
    monkeypatch.setattr(atspi_helper, "focused_is_terminal", lambda **_: False)
    dictate(monkeypatch, SAID)
    assert typed(desktop) == LAID_OUT


def test_a_dictation_with_a_quoted_snippet_is_typed_as_written(desktop, monkeypatch):
    """A snippet in quotes goes in exactly as written, so its sentences
    aren't made list points."""
    monkeypatch.setattr(live, "commands", {"my jobs": '"Jobs. First, call. Second, order."'})
    dictate(monkeypatch, "Jobs for today. My jobs. Then sweep up. Then lock the shop.")
    assert desktop["ai"].asked == []
    assert typed(desktop).startswith("Jobs for today. Jobs. First, call. Second, order. Then")


def test_a_dictation_ending_in_a_tone_is_only_rewritten(desktop, monkeypatch):
    monkeypatch.setattr(live, "voice_editing", True)
    dictate(monkeypatch, "Call the inspector. Order the plywood. Sweep up, make that polite.")
    assert desktop["ai"].asked == ["tone"]


def test_turned_on_alone_it_starts_the_ai_warmed_up_on_a_layout(monkeypatch):
    """Without the warm-up, a processor took over 20 s for the first layout,
    and a dictation or two were typed as said."""
    class Engine:
        def __init__(self, server):
            self.server, self.started = server, False

        def start(self):
            self.started = True

    monkeypatch.setattr(ai_cleanup, "CorrectionEngine", Engine)
    monkeypatch.setattr(ai_download, "is_installed", lambda setting=None: True)
    monkeypatch.setattr(live, "ai_engine", None)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    live.apply(Settings(lists_and_paragraphs=True))
    assert live.lists_and_paragraphs and live.ai_engine.started
    assert live.ai_engine.server._warm_up[-1][0]["content"] == layout.SYSTEM


def test_turned_on_with_the_ai_running_its_layout_is_warmed_up_then(monkeypatch):
    """With AI corrections already on, the engine kept running without the
    layout's warm-up, and the first list or two came out as said."""
    sent = []
    server = ai_server.AIServer.__new__(ai_server.AIServer)
    server._lock, server._ready = threading.Lock(), threading.Event()
    server._warm_up = ai_cleanup.warm_up_chats(lists=False)
    server._ready.set()
    monkeypatch.setattr(server, "_post", lambda chat, *a, **k: sent.append(chat))
    monkeypatch.setattr(threading, "Thread", _RunAtOnce)
    engine = ai_cleanup.CorrectionEngine(server)
    monkeypatch.setattr(ai_download, "is_installed", lambda setting=None: True)
    monkeypatch.setattr(live, "ai_engine", engine)
    monkeypatch.setattr(live, "_ai_model_file", ai_download.model_path(Settings().ai_model))
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    live.apply(Settings(ai_corrections=True, lists_and_paragraphs=True))
    live.apply(Settings(ai_corrections=True, lists_and_paragraphs=True))
    assert live.ai_engine is engine
    assert [chat[0]["content"] for chat in sent] == [layout.SYSTEM]


class _RunAtOnce:
    """A thread that runs its target when started, for a test to wait on nothing."""

    def __init__(self, target, args=(), **kwargs):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)


def test_the_labs_tab_turns_it_on(prefs_window, monkeypatch):
    from gtk_text import on_tab
    monkeypatch.setattr(ai_download, "is_installed", lambda setting=None: True)
    window = prefs_window()
    switch = window.ai.checks["lists_and_paragraphs"]
    assert switch in on_tab(window, "Labs")
    switch.set_active(True)
    assert window.config["lists_and_paragraphs"] is True
