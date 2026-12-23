"""Lists and paragraphs in a dictation (TuxTalk Labs): which dictations are
laid out, and which are typed as said whatever the AI would say."""
import threading

import pytest
from typing_rig import dictate, fake_desktop

from tuxtalk.ai import cleanup as ai_cleanup, download as ai_download, layout
from tuxtalk.ai import server as ai_server
from tuxtalk.ai.layout import ITEM, SAME
from tuxtalk.config import Settings
from tuxtalk.desktop import atspi_helper, focused_window
from tuxtalk.output import keyboard_output
from tuxtalk.service import delivery, history, last_dictation, live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.text.normalize import LINE_BREAK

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


def pasted(desktop, monkeypatch, readied):
    """Pasting on: each paste readies the clipboard (*readied*), then makes
    the delivery's checks right before its key, as the real one does."""
    def paste(text, **_):
        readied()
        check = keyboard_output.checks_before_keys()
        if check is not None:
            check()
        desktop["typed"].append(text)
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


def test_typed_as_said_instead_recent_dictations_and_undo_have_what_went_in(desktop,
                                                                             monkeypatch):
    """Recovered from Recent Dictations, taken back with undo or edited by
    voice, the dictation is what the window got: not the layout it didn't take."""
    entries = []
    monkeypatch.setattr(history, "add_entry", lambda text, replaces=None: entries.append(text))
    monkeypatch.setattr(history, "forget", lambda text, put_back="": entries.remove(text))
    switched_as_the_words_go_in(desktop, monkeypatch, "code")
    dictate(monkeypatch, SAID)
    assert entries == [SAID + " "]
    assert rs.state.last_inserted_text == last_dictation.on_screen() == SAID + " "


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
