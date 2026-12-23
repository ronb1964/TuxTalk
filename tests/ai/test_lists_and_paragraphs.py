"""Lists and paragraphs in a dictation (TuxTalk Labs): which dictations are
laid out, and which are typed as said whatever the AI would say."""
import pytest
from typing_rig import dictate, fake_desktop

from tuxtalk.ai import cleanup as ai_cleanup, download as ai_download, layout
from tuxtalk.ai.layout import ITEM, SAME
from tuxtalk.config import Settings
from tuxtalk.service import live_settings as live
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


@pytest.mark.parametrize("app", ["konsole", "code"])
def test_in_a_terminal_or_code_editor_the_words_are_typed_as_said(desktop, monkeypatch, app):
    """A line break is typed as Shift+Enter, which a terminal may take for Enter."""
    desktop["class"] = app
    dictate(monkeypatch, SAID)
    assert desktop["ai"].asked == []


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


def test_the_labs_tab_turns_it_on(prefs_window, monkeypatch):
    from gtk_text import on_tab
    monkeypatch.setattr(ai_download, "is_installed", lambda setting=None: True)
    window = prefs_window()
    switch = window.ai.checks["lists_and_paragraphs"]
    assert switch in on_tab(window, "Labs")
    switch.set_active(True)
    assert window.config["lists_and_paragraphs"] is True
