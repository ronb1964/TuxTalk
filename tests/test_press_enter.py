"""Ending a dictation with "press enter" sends a real Enter (commands/key_commands.py).

Saying it sends a chat message without reaching for the keyboard. A spoken
"new line" stays Shift+Enter, which never sends a chat message.
"""
import numpy as np
import time
import pytest

from stand_ins import held_timers
from tuxtalk import config, settings_schema
from tuxtalk.desktop import focused_window
from tuxtalk.service import send_countdown
from tuxtalk.commands import key_commands
from tuxtalk.desktop import window_classes
from tuxtalk.hotkeys import hotkeys
from tuxtalk.service import pipeline
from tuxtalk.service import engine
from tuxtalk.output import keyboard_output
from tuxtalk.output import backends as output_backends
from tuxtalk.hotkeys import keyboard_grab
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.commands.key_commands import split_key_command
from tuxtalk.text.normalize import normalize_text
from tuxtalk.service import notices
from tuxtalk.service import dictation_text
from tuxtalk.commands import voice_commands
from tuxtalk.service import delivery
from tuxtalk.service import recording


@pytest.mark.parametrize("raw, expected", [
    ("See you at noon, press enter", ("See you at noon", True)),
    ("See you at noon. Press Enter.", ("See you at noon.", True)),
    ("What time is it? Press enter", ("What time is it?", True)),
    ("Thanks! Press return.", ("Thanks!", True)),
    ("git status press enter", ("git status", True)),
    ("Hit the enter key!", ("", True)),
    ("Press enter.", ("", True)),
    # Only the very end counts.
    ("press enter to continue the install", ("press enter to continue the install", False)),
    ("I like it", ("I like it", False)),
    ("", ("", False)),
    # "literal" types the words, like "literal new line".
    ("Type literal press enter", ("Type press enter", False)),
    # A pause after "literal" is a comma from the engine: still the words,
    # never Enter, which can send a chat message.
    ("Literal, press enter.", ("press enter.", False)),
    ("Type literal, press enter", ("Type press enter", False)),
    # A colon the engine put there asks for the words as surely, while a
    # sentence that ends on "the word" still presses Enter.
    ("Literal: press enter.", ("press enter.", False)),
    ("Say the word: press enter", ("Say the word: press enter", False)),
    ("I can't find the word. Press enter.", ("I can't find the word.", True)),
])
def test_split_press_enter(raw, expected):
    words, said = expected
    assert split_key_command(raw) == (words, "ENTER" if said else "")


@pytest.mark.parametrize("said, lang", [
    ("Press Enter?", "en"), ("Hit the enter key?", "en"), ("Enter drücken?", "de"),
    ("Pulsa intro?", "es"), ("Appuie sur entrée ?", "fr"), ("Premi invio?", "it"),
    ("Aperte enter?", "pt"), ("Натисни ентър?", "bg"), ("Нажми ввод?", "ru"),
])
def test_enter_asked_about_is_typed_and_never_pressed(said, lang):
    """Enter could send a message or run what's in a terminal; one said as a
    question stays words. A question before it is no question about it."""
    assert split_key_command(said, lang) == (said, "")
    assert split_key_command(f"Are you there? {said.rstrip(' ?')}.", lang) == ("Are you there?", "ENTER")


@pytest.mark.parametrize("said, lang", [
    ("Should I press Enter?", "en"), ("Please, press enter?", "en"), ("Hello… Press Enter?", "en"),
    ("Can you call me back, press enter?", "en"),
    ("Soll ich Enter drücken?", "de"), ("Bitte, Enter drücken?", "de"),
    ("Kommst du heute, Enter drücken?", "de"),
    ("Puedes pulsar intro?", "es"), ("¿Por favor, pulsa intro?", "es"),
    ("¿Me llamas luego, pulsa intro?", "es"), ("Hola. Llámame, pulsa intro?", "es"),
    ("Hola, ¿pulsa intro?", "es"), ("ls, ¿pulsa intro", "es"), ("ls, ¿por favor pulsa intro?", "es"),
    ("S’il te, plaît, appuie sur entrée ?", "fr"), ("Tu viens ce soir, appuie sur entrée ?", "fr"),
    ("Bonjour. S’il te plaît, s’il te plaît, s’il te plaît, s’il te plaît, appuie sur entrée ?", "fr"),
    ("Devo premere invio?", "it"), ("Mi richiami, premi invio?", "it"),
    ("Você quer que eu aperte enter?", "pt"), ("Faz favor, pressione enter?", "pt"),
    ("Моля, те, натисни ентър?", "bg"), ("Пожалуйста, нажми ввод?", "ru"),
])
def test_a_question_with_enter_in_it_is_typed(said, lang):
    """A "?" after Enter, or a Spanish "¿" still open before it, keeps the
    whole dictation words, whatever was said before it: the "?" may be the
    message's ("Can you call me back, press enter?"), but Enter could send
    one, and isn't pressed on a guess."""
    assert split_key_command(said, lang) == (said, "")


def test_a_long_run_of_marks_before_enter_stays_quick():
    """A confused engine's marks must not hold up the dictation."""
    start = time.perf_counter()
    spanish = split_key_command("borra todo" + " ," * 10000 + "x, pulsa intro?", "es")
    english = split_key_command("Hello" + "!" * 20000 + "x, press enter")
    not_said = split_key_command("Hello" + ".;" * 4000 + " press enter")
    assert time.perf_counter() - start < 1
    assert spanish == ("borra todo" + " ," * 10000 + "x, pulsa intro?", "")
    assert english == ("Hello" + "!" * 20000 + "x", "ENTER")
    assert not_said[1] == "ENTER"


@pytest.mark.parametrize("lang", ["en", "de", "es", "fr", "it", "pt", "bg", "ru"])
def test_an_english_please_before_enter_asked_is_typed_in_every_language(lang):
    """English commands work beside each language, their "please" with them."""
    assert split_key_command("Please, press enter?", lang) == ("Please, press enter?", "")


@pytest.mark.parametrize("said, lang, sent", [
    ("Press enter!", "en", ""), ("Thanks! Press enter!", "en", "Thanks!"),
    ("¡Qué bien! Pulsa intro.", "es", "¡Qué bien!"),
])
def test_enter_said_with_an_exclamation_is_pressed(said, lang, sent):
    """"Press enter!" is said as an order."""
    assert split_key_command(said, lang) == (sent, "ENTER")


@pytest.mark.parametrize("said", [
    "¡Pulsa intro!", "Hola, ¡pulsa intro!", "¡Qué bien, pulsa intro!", "¡Deja de pulsar intro!",
    "¡Prohibido pulsar intro!", "¡Evita pulsar intro!",
])
def test_enter_after_a_spanish_exclamation_still_open_is_typed(said):
    """A "¡" still open before it may say not to ("¡Deja de pulsar intro!"
    sent "¡Deja de!"), with no "not" word to tell."""
    assert split_key_command(said, "es") == (said, "")


@pytest.mark.parametrize("said, lang", [
    ("Don't press enter.", "en"), ("Don’t press enter", "en"), ("You don't need to press enter.", "en"),
    ("Please do not hit enter", "en"), ("Never press the enter key.", "en"),
    ("You shouldnt press enter", "en"), ("Donʼt press enter", "en"),
    ("Bitte nicht Enter drücken.", "de"), ("Du musst kein Enter drücken", "de"),
    ("Don't press enter.", "de"), ("No pulsar intro.", "es"), ("¡No hay que pulsar intro!", "es"),
    ("Ne pas appuyer sur entrée.", "fr"), ("Il ne faut pas appuyer sur entrée", "fr"),
    ("Ne plus appuyer sur Entrée.", "fr"),
    ("Non premere invio.", "it"), ("Não aperte enter.", "pt"), ("Не натиснете ентър.", "bg"),
    ("Не жми ввод.", "ru"),
])
def test_enter_told_not_to_is_typed(said, lang):
    """"Don't press enter" typed "Don't" and sent it: a "not" word before
    the command, with no pause between, keeps it words, in English too
    with another language's commands on."""
    assert split_key_command(said, lang) == (said, "")


@pytest.mark.parametrize("said, lang", [
    ("Don't press tab", "en"), ("No press tab", "en"), ("Bitte nicht Tab drücken.", "de"),
])
def test_tab_told_not_to_is_typed_as_words(said, lang):
    """The "not" rule is Enter's too: what it can't tell from an answer
    ("No. Press tab.") stays words."""
    assert split_key_command(said, lang)[1] == ""


@pytest.mark.parametrize("said, lang, sent", [
    ("Don't worry, press enter.", "en", "Don't worry"), ("No. Press enter.", "en", "No."),
    ("No, pulsa intro.", "es", "No"), ("Kein Problem. Enter drücken.", "de", "Kein Problem."),
    ("Escreva no campo aperte enter", "pt", "Escreva no campo"),
    ("I want to press enter", "en", "I want to"),
    ("N'importe quoi appuie sur entrée", "fr", "N'importe quoi"),
])
def test_enter_after_a_not_and_a_pause_is_pressed(said, lang, sent):
    """The pause ends what the "not" was about, Portuguese "no" is "in the",
    and French "n'" starts "n'importe"; a word that ends in "nt" is no
    "not"."""
    assert split_key_command(said, lang) == (sent, "ENTER")


@pytest.mark.parametrize("raw, expected", [
    ("Bis morgen, Enter drücken.", ("Bis morgen", "ENTER")),
    ("Bis morgen. Enter drücken.", ("Bis morgen.", "ENTER")),
    ("Wie spät ist es? Eingabe drücken", ("Wie spät ist es?", "ENTER")),
    ("Return-Taste drücken", ("", "ENTER")),
    ("Drück Enter.", ("", "ENTER")),
    ("Max Mustermann. Tab drücken.", ("Max Mustermann", "TAB")),
    ("Max Tabulatortaste drücken", ("Max", "TAB")),
    ("drücke die Tab-Taste", ("", "TAB")),
    # English stays understood.
    ("Bis morgen, press enter", ("Bis morgen", "ENTER")),
    # Only the very end counts, and "wörtlich" before it never presses the
    # key: after a pause it types the command's words, in a sentence all of it.
    ("Enter drücken und weiter", ("Enter drücken und weiter", "")),
    ("Schreib, wörtlich Enter drücken", ("Schreib, Enter drücken", "")),
    ("Ich meine das wörtlich Enter drücken", ("Ich meine das wörtlich Enter drücken", "")),
    ("Schreib wörtlich Tab drücken", ("Schreib wörtlich Tab drücken", "")),
    # Either language's literal word keeps either language's command words.
    ("literal Enter drücken", ("Enter drücken", "")),
    ("wörtlich press enter", ("press enter", "")),
    ("Wörtlich, Enter drücken.", ("Enter drücken.", "")),
    ("literal, press enter", ("press enter", "")),
    # A Spanish opening mark doesn't hide a German command from "literal".
    ("¿ Drück Enter?", ("¿ Drück Enter?", "")),
    ("literal ¿ Drück Tab?", ("¿ Drück Tab?", "")),
])
def test_german_press_enter_and_tab_with_german_commands_on(raw, expected):
    assert split_key_command(raw, "de") == expected


@pytest.mark.parametrize("said", ["Return drücken?", "Return-Taste drücken?",
                                  "Hallo. Return drücken?", "Literal Return drücken?"])
def test_return_asked_about_in_german_is_typed_with_no_new_line(said):
    """German says the verb after the key: a "Return" held only at the very
    end still became a line break."""
    kept, key = split_key_command(said, "de")
    assert (normalize_text(kept), key) == (said.removeprefix("Literal "), "")


def test_literal_press_return_types_the_words():
    """Not "Press" and a new line: normalize makes a "return" left at the
    end a line break."""
    kept, key = split_key_command("literal press return")
    assert (normalize_text(kept), key) == ("Press return.", "")


@pytest.mark.parametrize("text, word", [
    ("Ich wollte noch sagen und", "und"),
    ("Das liegt daran, weil", "weil"),
    ("Ich komme, wenn", "wenn"),
    ("Ich weiß das.", ""),
    ("Du kommst morgen, oder?", ""),
    ("Ich lade dich ein.", ""),
    ("Ich will aber!", ""),
    # A separable verb's "an" and "um" end the sentence: not English here.
    ("Ich rufe dich morgen an.", ""),
    ("Ich ziehe nächste Woche um.", ""),
])
def test_a_german_dictation_cut_off_holds_the_automatic_enter(text, word):
    from tuxtalk.commands.key_commands import ends_unfinished
    assert ends_unfinished(text, "de") == word


@pytest.mark.parametrize("text", ["I live in a den.", "See you, Des.", "Ich wollte und"])
def test_with_english_commands_german_words_never_hold_the_enter(text):
    from tuxtalk.commands.key_commands import ends_unfinished
    assert ends_unfinished(text) == ""


def test_german_press_enter_waits_for_german_commands():
    """With the command language English, "Enter drücken" is dictation."""
    assert split_key_command("Bis morgen, Enter drücken.") == ("Bis morgen, Enter drücken.", "")


def _dictate(monkeypatch, raw, prepared=None, outcome="ok", window="brave-browser"):
    """Run one dictation through pipeline.transcribe_and_inject; what was typed and
    whether Enter was pressed, in order."""
    events = []
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: raw)
    if prepared is not None:
        monkeypatch.setattr(dictation_text, "prepare_text", lambda r, *a, **k: prepared(r))
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr(voice_commands, "handle_undo", lambda *a, **k: False)
    monkeypatch.setattr(voice_commands, "handle_navigation", lambda *a, **k: False)
    monkeypatch.setattr(voice_commands, "handle_fix_word", lambda *a, **k: False)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: window)
    monkeypatch.setattr(focused_window, "look", lambda: (window, ("tray", "{window}")))
    monkeypatch.setattr(notices, "report_undelivered", lambda *a, **k: events.append("not delivered"))

    def inject(text, mode, message=None, **_):
        events.append(("typed", text))
        return outcome
    monkeypatch.setattr(delivery, "inject_text", inject)
    monkeypatch.setattr(delivery, "press_key_now",
                        lambda key, why, claim=None: events.append((key.lower(), why)))
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                               smart_quotes=False, notify_on=False,
                               message=rs.state.current.message)
    return events


def test_press_enter_types_the_words_then_presses_enter(monkeypatch):
    monkeypatch.setattr(live, "press_enter_after", False)
    events = _dictate(monkeypatch, "See you at noon, press enter",
                      prepared=lambda r: r + ". ")
    # No auto-space before Enter: it would be sent with the message.
    assert events == [("typed", "See you at noon."), ("enter", 'said "press enter"')]


def test_press_enter_alone_only_presses_enter(monkeypatch):
    monkeypatch.setattr(live, "press_enter_after", False)
    events = _dictate(monkeypatch, "Press enter.")
    assert events == [("enter", 'said "press enter"')]


def test_no_enter_without_the_command(monkeypatch):
    monkeypatch.setattr(live, "press_enter_after", False)
    events = _dictate(monkeypatch, "Hello there", prepared=lambda r: r + ". ")
    assert events == [("typed", "Hello there. ")]


def test_press_enter_after_each_dictation(monkeypatch):
    monkeypatch.setattr(live, "press_enter_after", True)
    events = _dictate(monkeypatch, "Hello there", prepared=lambda r: r + ". ")
    assert events == [("typed", "Hello there."),
                      ("enter", "Send each dictation automatically is on")]


@pytest.mark.parametrize("commands", ["de", "fr"])
def test_english_heard_with_german_or_french_commands_holds_a_cut_off_send(monkeypatch,
                                                                           commands):
    """German's and French's lists leave out "an" for their own sentences
    ("Ich rufe dich an."), and an English message cut off on it was sent."""
    from tuxtalk.engines.language_limit import Heard
    monkeypatch.setattr(live, "press_enter_after", True)
    monkeypatch.setattr(live, "command_language", commands)
    events = _dictate(monkeypatch, Heard("Please send me an", "en"),
                      prepared=lambda r: r + " ")
    assert not any(e[0] == "enter" for e in events if isinstance(e, tuple))


def test_a_recording_that_lost_audio_is_typed_but_not_sent(monkeypatch):
    """The computer stalled while it recorded and the microphone dropped
    audio: a word may be missing, and a sent message can't be taken back."""
    import types
    from tuxtalk.service import recording
    monkeypatch.setattr(live, "press_enter_after", True)
    monkeypatch.setattr(rs.state, "is_recording", True)
    rec = rs.state.current
    for dropped in (False, True):           # after the stream's first block
        recording._sd_callback(rec, np.zeros((320, 1), np.int16), 320, None,
                               types.SimpleNamespace(input_overflow=dropped))
    monkeypatch.setattr(rs.state, "is_recording", False)
    told = []
    monkeypatch.setattr(send_countdown, "_say_not_sent", lambda why, *a, **k: told.append(why))
    events = _dictate(monkeypatch, "Hello there", prepared=lambda r: r + ". ")
    assert events[0] == ("typed", "Hello there.")
    assert not [e for e in events if e[0] == "enter"]
    assert told == ["lost_audio"]                       # "Not sent: some of the sound was lost"


def _first_block_dropped(monkeypatch, came, opened_in=0.0):
    """A recording whose stream reported a drop with its first block, which
    came *came* seconds after the stream started (None: unknown), the stream
    *opened_in* seconds after the key press."""
    import types
    from tuxtalk.service import recording
    monkeypatch.setattr(live, "press_enter_after", True)
    monkeypatch.setattr(rs.state, "is_recording", True)
    rec = rs.state.current
    rec.stream_started_at = None if came is None else time.monotonic() - came
    rec.press_t0 = time.monotonic() - (came or 0) - opened_in
    recording._sd_callback(rec, np.zeros((320, 1), np.int16), 320, None,
                           types.SimpleNamespace(input_overflow=True))
    monkeypatch.setattr(rs.state, "is_recording", False)
    return rec


def test_a_drop_as_the_stream_starts_doesnt_hold_the_send(monkeypatch):
    """Pausing a video as the recording starts, the sound system reported a
    drop with the microphone's first block, which came 0.03-0.09 s after the
    start: every such message was held. It's still logged."""
    from tuxtalk.service.recording import FIRST_BLOCK_S
    rec = _first_block_dropped(monkeypatch, came=FIRST_BLOCK_S - 0.05)
    assert rec.overflows == [0.0] and not rec.message.lost_audio
    events = _dictate(monkeypatch, "Hello there", prepared=lambda r: r + ". ")
    assert events[-1] == ("enter", "Send each dictation automatically is on")


def test_a_microphone_slow_to_open_doesnt_hold_the_send(monkeypatch):
    """A Bluetooth or USB microphone waking up took longer than the first
    block's window just to open, and the send was held as if the computer
    had stalled."""
    from tuxtalk.service.recording import FIRST_BLOCK_S
    rec = _first_block_dropped(monkeypatch, came=FIRST_BLOCK_S - 0.05, opened_in=0.6)
    assert not rec.message.lost_audio


@pytest.mark.parametrize("late", [0.05, None])
def test_a_first_block_drop_after_a_stall_still_holds(monkeypatch, late):
    """A first block that came after FIRST_BLOCK_S means the computer
    stalled at the start, and a quick first word may be what was lost;
    with no start time to tell, it counts too."""
    from tuxtalk.service.recording import FIRST_BLOCK_S
    came = None if late is None else FIRST_BLOCK_S + late
    assert _first_block_dropped(monkeypatch, came).message.lost_audio


def test_each_drop_is_kept_with_how_far_into_the_recording_it_came(monkeypatch):
    """Where the audio dropped tells a hiccup as the microphone opens from
    one mid-sentence; every drop still holds the automatic send, since a
    sent message can't be taken back. A block arriving once the recording
    has handed its audio over changes nothing."""
    import types
    from tuxtalk.service import recording
    monkeypatch.setattr(rs.state, "is_recording", True)
    rec = rs.state.current
    block = np.zeros((rec.samplerate // 10, 1), np.int16)         # a tenth of a second
    fine, dropped = types.SimpleNamespace(input_overflow=False), types.SimpleNamespace(
        input_overflow=True)
    for status in (fine, fine, fine):
        recording._sd_callback(rec, block, len(block), None, status)
    # A Type at pause cut, the real one: the count goes on across it.
    from tuxtalk.service import dictation_worker, type_at_pause
    monkeypatch.setattr(dictation_worker, "submit", lambda job: None)
    pause = types.SimpleNamespace(cut_from_end=lambda: (0, 0), last_pause=0.5)
    with type_at_pause.chunk_lock:
        type_at_pause.cut_chunk(rec, pause)
    recording._sd_callback(rec, block, len(block), None, dropped)
    assert rec.overflows == [pytest.approx(0.3)] and rec.message.lost_audio

    done = rs.Recording(rs.Message(), captured=True)
    monkeypatch.setattr(rs.state, "current", done)
    recording._sd_callback(done, block, len(block), None, dropped)
    assert (done.overflows, done.samples_heard, done.frames) == ([], 0, [])
    assert not done.message.lost_audio


def test_a_cut_off_dictation_is_typed_but_not_sent(monkeypatch):
    """Letting go of the key after "and" means the sentence wasn't finished;
    sending half a message can't be taken back."""
    monkeypatch.setattr(live, "press_enter_after", True)
    events = _dictate(monkeypatch, "You can go ahead and add that. And",
                      prepared=lambda r: r + ". ")
    # No period after "And" either: the sentence isn't over, and what's said
    # next carries it on in lowercase.
    assert events == [("typed", "You can go ahead and add that. And ")]
    assert rs.state.continue_mid_sentence is True


def test_a_cut_off_dictation_gets_no_period_in_a_text_editor_either(monkeypatch):
    """KWrite got "Meet me at noon and." when the text-editor rule turned the
    send off before the "and" was looked at."""
    monkeypatch.setattr(live, "press_enter_after", True)
    events = _dictate(monkeypatch, "Meet me at noon and", prepared=lambda r: r + ". ",
                      window="org.kde.kwrite")
    assert events == [("typed", "Meet me at noon and ")]
    assert rs.state.continue_mid_sentence is True


@pytest.mark.parametrize("window, typed", [
    ("org.kde.kwrite", "this is where it goes on."),
    ("com.anthropic.Claude", "This is where it goes on."),
    # Plasma X11 with the tray too busy to answer: X11 names the app as
    # it set itself, KWin lowercased. Taken for another app, it started
    # the sentence over in the window the user never left.
    ("org.kde.KWrite", "this is where it goes on."),
])
def test_a_cut_off_sentence_goes_on_in_lowercase_only_in_its_own_window(monkeypatch, window,
                                                                         typed):
    """After "meet me at noon and" in KWrite, a message in another window
    began with a small letter."""
    monkeypatch.setattr(live, "press_enter_after", False)
    monkeypatch.setattr(rs.state, "continue_mid_sentence", True)
    monkeypatch.setattr(rs.state, "last_inserted_window", "org.kde.kwrite")
    events = _dictate(monkeypatch, "This is where it goes on", window=window)
    assert events[0][1].strip() == typed


def test_saying_press_enter_sends_even_after_and(monkeypatch):
    monkeypatch.setattr(live, "press_enter_after", True)
    events = _dictate(monkeypatch, "Bring chips and, press enter",
                      prepared=lambda r: r + ".")
    assert ("enter", 'said "press enter"') in events


@pytest.mark.parametrize("text, word", [
    ("You can add that. And.", "and"),
    ("Grab the", "the"),
    ("Meet me with, um", "um"),
    ("\u201cI said and\u201d", "and"),
])
def test_cut_off_endings(text, word):
    assert key_commands.ends_unfinished(text) == word


@pytest.mark.parametrize("text", [
    "I think so.", "I'd love to.", "I like that.", "See you then.",
    "Sounds good!", "", "Command and conquer is a game.",
    # Sentences can end on these: held back, a finished message looked as
    # if sending were off.
    "I just didn't have that option to play around with.", "What's it made of?",
])
def test_whole_sentences_are_not_cut_off(text):
    assert key_commands.ends_unfinished(text) == ""


def test_no_enter_when_the_text_did_not_arrive(monkeypatch):
    """Enter on a half-typed message would send the wrong thing."""
    monkeypatch.setattr(live, "press_enter_after", False)
    events = _dictate(monkeypatch, "See you at noon, press enter",
                      prepared=lambda r: r + ".", outcome="partial")
    assert ("enter", 'said "press enter"') not in events
    assert "not delivered" in events


def test_press_enter_key_uses_the_output_backend_and_forgets_undo(monkeypatch):
    pressed = []

    class Backend:
        def press_keys(self, chords, claim=None):
            pressed.append(chords)
            return True
    monkeypatch.setattr(output_backends, "output_backend", lambda: Backend())
    monkeypatch.setattr("time.sleep", lambda s: None)
    rs.state.last_inserted_text = "See you at noon."
    assert delivery.press_key("ENTER", "test") is True
    assert pressed == [[((), "ENTER")]]
    # A sent message can't be backspaced away.
    assert rs.state.last_inserted_text == ""


def test_both_typing_paths_know_the_enter_key():
    from tuxtalk.output import libei_ctypes
    assert keyboard_output.nav_keycode("ENTER") == 28
    assert libei_ctypes._CHORD_KEYS["ENTER"] == 28


def test_setting_is_off_by_default_and_applies_live():
    assert config.Settings().press_enter_after is False
    cfg = config.Settings(press_enter_after=True)
    live.apply(cfg)
    try:
        assert live.press_enter_after is True
    finally:
        live.apply(config.Settings())
    assert live.press_enter_after is False


# --- The wait before an automatic send, and holding it ---

TIMERS = []  # the timers the countdown fixtures made, in order
TYPED = []   # what the countdown fixture's _inject_text was given
BRAVE = ("brave-browser", ("tray", "{b4a7}"))   # the countdown fixture's window


def start_send(why="test", space="", mode="type"):
    """An automatic send for a dictation typed into the window focused now."""
    send_countdown.send_automatically(why, rs.Message(focused_window.destination()),
                                      delivery.press_key_now, delivery.type_onto_dictation,
                                      space, mode)


@pytest.fixture
def countdown(monkeypatch):
    global TIMERS
    TIMERS = held_timers(monkeypatch)
    monkeypatch.setattr(live, "press_enter_delay", 2.0)
    pressed, labels = [], []
    press_key = delivery.press_key_now

    def press(key, why, **claim):
        """Pressed on the test keyboard, and noted by why."""
        if press_key(key, why, **claim):
            pressed.append(why)
            return True
        return False
    monkeypatch.setattr(delivery, "press_key_now", press)
    monkeypatch.setattr("time.sleep", lambda s: None)
    from tuxtalk.ui import screen_message
    monkeypatch.setattr(screen_message, "show_over_active_window",
                        lambda text, **kw: labels.append(text))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: "brave-browser")
    monkeypatch.setattr(focused_window, "look", lambda: BRAVE)
    monkeypatch.setattr(rs.state, "last_inserted_window", "brave-browser")
    TYPED.clear()
    monkeypatch.setattr(delivery, "inject_text", lambda text, mode, **kw: TYPED.append(text) or "ok")
    return pressed, labels


def test_a_send_waits_and_says_how_to_hold_it(countdown, monkeypatch):
    pressed, labels = countdown
    monkeypatch.setattr(live, "hotkey_name", "F8")
    start_send("test")
    assert pressed == []
    assert labels == ["Sending in 2 s. Tap F8 to hold it."]
    assert sends()[0].delay == 2.0
    sends()[0].fire()
    assert pressed == ["test"]
    assert send_countdown._pending is None


def test_right_away_sends_at_once(countdown, monkeypatch):
    pressed, labels = countdown
    monkeypatch.setattr(live, "press_enter_delay", 0.0)
    start_send("test")
    assert pressed == ["test"] and labels == [] and TIMERS == []


def test_a_tap_of_the_toggle_key_holds_the_send(countdown):
    pressed, labels = countdown
    start_send("test")
    assert send_countdown.hold(announce=True) is True
    sends()[0].fire()
    assert pressed == []
    assert labels[-1] == send_countdown.HELD_NOTICE


def test_nothing_to_hold_without_a_countdown(countdown):
    assert send_countdown.hold(announce=True) is False


def test_no_enter_into_another_window(countdown, monkeypatch):
    """Enter in whatever the user switched to could send something else."""
    pressed, _ = countdown
    start_send("test")
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: "konsole")
    monkeypatch.setattr(focused_window, "look", lambda: ("konsole", None))
    sends()[0].fire()
    assert pressed == []


def test_no_enter_into_another_window_of_the_same_app(countdown, monkeypatch):
    """Two Brave windows: the class is the same, the window isn't. The Enter
    would send whatever is in the other one's box."""
    pressed, labels = countdown
    monkeypatch.setattr(focused_window, "look", lambda: ("brave-browser", ("tray", "{3200007}")))
    start_send("test")
    monkeypatch.setattr(focused_window, "look", lambda: ("brave-browser", ("tray", "{3400004}")))
    sends()[0].fire()
    assert pressed == [] and labels[-1] == send_countdown.SWITCHED_WINDOW_NOTICE


def test_a_window_not_known_at_the_send_isnt_sent_into(countdown, monkeypatch):
    """The tray too busy to answer as the Enter is due: nothing says it's
    still the window the words went to."""
    pressed, labels = countdown
    start_send("test")
    monkeypatch.setattr(focused_window, "look", lambda: ("brave-browser", None))
    sends()[0].fire()
    assert pressed == [] and labels[-1] == send_countdown.UNKNOWN_WINDOW_NOTICE


def test_pressing_the_hold_key_holds_the_send_and_records(countdown, monkeypatch):
    """Holding the key dictates more onto the unsent message."""
    pressed, _ = countdown
    start_send("test")
    monkeypatch.setattr(recording, "open_input_stream", lambda rec, idx: None)
    monkeypatch.setattr("tuxtalk.service.type_at_pause.arm_chunker", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.service.recording.pause_media_players", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.service.tray_link.notify_recording_state", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a, **k: None)
    monkeypatch.setattr(recording, "indicator", None)
    try:
        assert recording.start_recording(False, False, 0) is not None
        assert rs.state.current.held_send is True
        sends()[0].fire()
        assert pressed == []
    finally:
        rs.state.is_recording = False
        rs.state.current.stream = None


def test_a_tap_too_short_to_dictate_says_not_sent(countdown, monkeypatch):
    _, labels = countdown
    reasons, cancel = [], recording.cancel_recording
    monkeypatch.setattr(recording, "cancel_recording",
                        lambda rec, beeps, notify, reason="": reasons.append(reason)
                        or cancel(rec, beeps, notify, reason))
    monkeypatch.setattr(recording, "stop_stream_safely", lambda rec: None)
    monkeypatch.setattr(recording, "resume_media_players", lambda: None)
    monkeypatch.setattr(recording, "indicator", None)
    monkeypatch.setattr("tuxtalk.service.tray_link.notify_recording_state", lambda *a, **k: None)
    monkeypatch.setattr(rs.state.current, "held_send", True)
    monkeypatch.setattr(rs.state.current, "silence", None)
    monkeypatch.setattr(rs.state.current, "press_t0", time.monotonic())
    assert recording.finish_capture(rs.state.current, False, False) is None
    assert reasons == [send_countdown.HELD_NOTICE]
    assert labels == [send_countdown.HELD_NOTICE]


def sends():
    """The timers that press Enter, not the countdown's ticks."""
    return [t for t in TIMERS if t.fn is send_countdown._send]


def test_a_new_send_replaces_one_still_counting(countdown):
    pressed, _ = countdown
    start_send("first")
    start_send("second")
    assert sends()[0].cancelled
    sends()[1].fire()
    assert pressed == ["second"]


def test_the_label_counts_down_each_second(countdown, monkeypatch):
    """'Sending in 4 s', then 3, 2, 1."""
    _, labels = countdown
    from tuxtalk.ui import screen_message
    relabels = []
    monkeypatch.setattr(screen_message, "relabel", lambda tag, text: relabels.append(text))
    monkeypatch.setattr(live, "press_enter_delay", 4.0)
    monkeypatch.setattr(live, "hotkey_name", "F8")
    start_send("test")
    ticks = [t for t in TIMERS if t.fn is send_countdown._count_down]
    assert [t.delay for t in ticks] == [1.0, 2.0, 3.0]
    for tick in ticks:
        tick.fire()
    assert labels == ["Sending in 4 s. Tap F8 to hold it."]
    assert relabels == ["Sending in 3 s. Tap F8 to hold it.",
                        "Sending in 2 s. Tap F8 to hold it.",
                        "Sending in 1 s. Tap F8 to hold it."]


def test_a_held_send_stops_counting(countdown, monkeypatch):
    from tuxtalk.ui import screen_message
    relabels = []
    monkeypatch.setattr(screen_message, "relabel", lambda tag, text: relabels.append(text))
    monkeypatch.setattr(live, "press_enter_delay", 3.0)
    start_send("test")
    send_countdown.hold(announce=True)
    assert all(t.cancelled for t in TIMERS)
    for tick in [t for t in TIMERS if t.fn is send_countdown._count_down]:
        tick.fn(*tick.args)          # even a tick already on its way
    assert relabels == []


def test_a_tap_during_a_ticks_focus_check_leaves_no_countdown(countdown, monkeypatch):
    """The tap holds the send while a tick is checking the focus: the label
    says it's held, never "Sending in 1 s" again."""
    from tuxtalk.ui import screen_message
    relabels = []
    monkeypatch.setattr(screen_message, "relabel", lambda tag, text: relabels.append(text))
    monkeypatch.setattr(live, "press_enter_delay", 2.0)
    start_send("test")
    where = focused_window.destination()

    def tapped_meanwhile():
        send_countdown.hold(announce=True)
        return where
    monkeypatch.setattr(focused_window, "destination", tapped_meanwhile)
    tick = next(t for t in TIMERS if t.fn is send_countdown._count_down)
    tick.fn(*tick.args)
    assert relabels == []


def test_saying_press_enter_never_waits(monkeypatch):
    monkeypatch.setattr(live, "press_enter_after", True)
    monkeypatch.setattr(live, "press_enter_delay", 3.0)
    events = _dictate(monkeypatch, "See you at noon, press enter",
                      prepared=lambda r: r + ". ")
    assert events[-1] == ("enter", 'said "press enter"')


def test_a_held_send_types_its_space_once_the_key_is_up(countdown, monkeypatch):
    """A held send, then more talking, gave "delay.All right". The space waits
    for the hotkey to come up: typed while it's down, GNOME without the
    extension swallowed it."""
    monkeypatch.setattr(rs.state, "last_inserted_text", "Testing the delay.")
    monkeypatch.setattr(send_countdown, "_owed", None)
    start_send("test", " ", "type")
    send_countdown.hold(announce=True)
    assert TYPED == []                     # the key is still down
    send_countdown.give_back_space()       # ...and now it's up
    assert TYPED == [" "]
    # Undo still sees the whole dictation, space included.
    assert rs.state.last_inserted_text == "Testing the delay. "
    assert send_countdown._owed is None


def test_a_dictation_added_to_a_held_send_starts_with_its_space(countdown, monkeypatch):
    monkeypatch.setattr(send_countdown, "_owed", None)
    start_send("test", " ", "type")
    send_countdown.hold(announce=False)
    send_countdown.type_owed_space(before="And this part was added. ")
    send_countdown.type_owed_space(before="Next one. ")
    assert TYPED == [" "]                                       # only once


def test_a_dictation_that_brings_its_own_space_drops_the_owed_one(countdown, monkeypatch):
    monkeypatch.setattr(send_countdown, "_owed", None)
    start_send("test", " ", "type")
    send_countdown.hold(announce=False)
    send_countdown.type_owed_space(before=" and more. ")
    assert TYPED == [] and not send_countdown.owes_space()


def test_a_short_tap_types_the_space_when_released(countdown, monkeypatch):
    reasons = []
    monkeypatch.setattr(recording, "cancel_recording",
                        lambda rec, beeps, notify, reason="": reasons.append(reason))
    monkeypatch.setattr(send_countdown, "_owed", None)
    start_send("test", " ", "type")
    monkeypatch.setattr(rs.state.current, "held_send", send_countdown.hold(announce=False))
    monkeypatch.setattr(rs.state.current, "silence", None)
    monkeypatch.setattr(rs.state.current, "chunks_submitted", 0)
    monkeypatch.setattr(rs.state.current, "press_t0", time.monotonic())
    assert recording.finish_capture(rs.state.current, False, False) is None
    assert TYPED == [" "] and reasons == [send_countdown.HELD_NOTICE]


def test_typing_the_space_doesnt_turn_a_tap_into_a_dictation(countdown, monkeypatch):
    """A 150 ms tap plus the 100 ms typing the space took came to over
    MIN_HOLD_MS, so the held send got no "Not sent" notice. How long the key
    was down is what counts, so the hold is measured before the space."""
    clock = _Clock()
    monkeypatch.setattr(recording, "time", clock)
    reasons = []
    monkeypatch.setattr(recording, "cancel_recording",
                        lambda rec, beeps, notify, reason="": reasons.append(reason))
    monkeypatch.setattr(delivery, "inject_text",
                        lambda text, mode, **kw: clock.sleep(0.1) or TYPED.append(text) or "ok")
    monkeypatch.setattr(send_countdown, "_owed", None)
    start_send("test", " ", "type")
    monkeypatch.setattr(rs.state.current, "held_send", send_countdown.hold(announce=False))
    monkeypatch.setattr(rs.state.current, "silence", None)
    monkeypatch.setattr(rs.state.current, "chunks_submitted", 0)
    monkeypatch.setattr(rs.state.current, "press_t0", clock.now - 0.15)
    assert recording.finish_capture(rs.state.current, False, False) is None
    assert TYPED == [" "] and reasons == [send_countdown.HELD_NOTICE]


class _Keyboard:
    """A keyboard for _handle_key_event that says which keys are down."""
    name, path = "Keyboard", "/dev/input/event3"

    def __init__(self, down):
        self.down = down

    def capabilities(self, absinfo=True):
        from evdev import ecodes
        return {ecodes.EV_KEY: [ecodes.KEY_A, ecodes.KEY_M, ecodes.KEY_Z]}

    def active_keys(self):
        return list(self.down)

    def write(self, *event):
        pass

    def grab(self):
        pass

    def ungrab(self):
        pass


class _Clock:
    """app's time module, with a clock that only moves when told to."""

    def __init__(self):
        import time
        self._time, self.now = time, 1000.0

    def time(self):
        return self.now

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def __getattr__(self, name):
        return getattr(self._time, name)


@pytest.mark.parametrize("start_s, still_down, outcome", [
    (0.25, False, "held"),          # a quick tap, a slow start
    (0.45, False, "dictated"),      # too slow to tell: the hold time decides
    (0.25, True, "dictated"),       # still down: dictating more onto it
])
def test_a_quick_tap_holds_the_send_even_when_recording_starts_slowly(
        countdown, monkeypatch, start_s, still_down, outcome):
    """When starting the recording took about 0.2 s (seen on Pop!_OS), a
    0.08 s tap of F8 was read as a 0.2 s hold and recorded instead of holding
    the send. A key already up after a start that quick was a tap; after a
    slower start, or still down, it's a dictation added to the message."""
    from types import SimpleNamespace
    from evdev import ecodes
    F8, F9 = ecodes.KEY_F8, ecodes.KEY_F9
    clock = _Clock()
    monkeypatch.setattr(recording, "time", clock)
    monkeypatch.setattr(hotkeys, "time", clock)
    reasons, dictated = [], []
    monkeypatch.setattr(recording, "cancel_recording",
                        lambda rec, beeps, notify, reason="": reasons.append(reason))
    monkeypatch.setattr(pipeline, "transcribe_and_inject", lambda *a, **k: dictated.append(1))
    monkeypatch.setattr(recording, "open_input_stream", lambda rec, idx: clock.sleep(start_s))
    monkeypatch.setattr("tuxtalk.service.type_at_pause.arm_chunker", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.service.recording.pause_media_players", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.service.recording.resume_media_players", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.service.recording.stop_stream_safely", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.service.tray_link.notify_recording_state", lambda *a, **k: None)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda *a, **k: None)
    monkeypatch.setattr(recording, "indicator", None)
    monkeypatch.setattr(send_countdown, "_owed", None)
    monkeypatch.setattr(rs.state.current, "silence", None)
    monkeypatch.setattr(rs.state.current, "chunks_submitted", 0)
    monkeypatch.setattr(rs.state.current, "frames", [])
    cfg = SimpleNamespace(beeps=False, notify=False, smart_quotes=False, language=None,
                          auto_space=True, auto_period=True, injection_mode="type")
    keyboard = _Keyboard([F8] if still_down else [])
    start_send("test", " ", "type")
    try:
        for value in (1, 0):        # the release was waiting while recording started
            hotkeys._handle_key_event(SimpleNamespace(type=ecodes.EV_KEY, code=F8, value=value),
                                  F8, F9, None, set(), [keyboard], cfg, 0)
    finally:
        keyboard_grab.release_all()
        rs.state.is_recording = False
        rs.state.current.stream = None
    if outcome == "held":
        assert reasons == [send_countdown.HELD_NOTICE] and dictated == []
    else:
        assert reasons == [] and dictated == [1]


def test_a_sent_message_never_gets_the_space(countdown):
    pressed, _ = countdown
    start_send("test", " ", "type")
    sends()[0].fire()
    assert pressed == ["test"] and TYPED == []


def test_no_space_into_another_window(countdown, monkeypatch):
    monkeypatch.setattr(send_countdown, "_owed", None)
    start_send("test", " ", "type")
    send_countdown.hold(announce=True)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: "konsole")
    monkeypatch.setattr(focused_window, "look", lambda: ("konsole", None))
    send_countdown.give_back_space()
    assert TYPED == []



def test_the_owed_space_keeps_to_the_window_after_the_last_look(countdown, monkeypatch):
    """The key came up just as the user clicked into a terminal: the look
    that still found the chat came before the click, the space after it."""
    monkeypatch.setattr(send_countdown, "_owed", None)
    start_send("test", " ", "type")
    send_countdown.hold(announce=True)

    def inject(text, mode, into=None, **kw):
        """Typed unless *into* is set and the terminal has the focus now."""
        if into is not None and focused_window.changed(into, ("konsole", None)):
            return "moved"
        TYPED.append(text)
        return "ok"
    monkeypatch.setattr(delivery, "inject_text", inject)
    send_countdown.give_back_space()
    assert TYPED == []

def test_the_dictation_hands_its_left_off_space_to_the_send(monkeypatch):
    monkeypatch.setattr(live, "press_enter_after", True)
    sends = []
    monkeypatch.setattr(send_countdown, "send_automatically",
                        lambda why, window, press, type_more, space="", mode="type":
                        sends.append(space))
    events = _dictate(monkeypatch, "Hello there", prepared=lambda r: r + ". ")
    assert ("typed", "Hello there.") in events
    assert sends == [" "]


def test_the_wait_goes_up_to_four_seconds():
    def problems(delay):
        settings = settings_schema.Settings(press_enter_delay=delay)
        return [k for k, _ in settings_schema._validation_problems(settings)]
    assert "press_enter_delay" not in problems(4.0)
    assert "press_enter_delay" in problems(5.0)


def test_switching_windows_stops_the_countdown_at_once(countdown, monkeypatch):
    """After a click into another window nothing was sent, but the
    label kept counting down to a send that wasn't going to happen."""
    pressed, _ = countdown
    from tuxtalk.ui import screen_message
    relabels = []
    monkeypatch.setattr(screen_message, "relabel", lambda tag, text: relabels.append(text))
    monkeypatch.setattr(live, "press_enter_delay", 4.0)
    start_send("test")
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: "konsole")
    monkeypatch.setattr(focused_window, "look", lambda: ("konsole", None))
    ticks = [t for t in TIMERS if t.fn is send_countdown._count_down]
    ticks[0].fire()
    assert relabels == [send_countdown.SWITCHED_WINDOW_NOTICE]
    assert send_countdown._pending is None
    assert all(t.cancelled for t in TIMERS)
    sends()[0].fire()
    assert pressed == []


def test_switching_in_the_last_second_says_not_sent(countdown, monkeypatch):
    pressed, labels = countdown
    start_send("test")
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: "konsole")
    monkeypatch.setattr(focused_window, "look", lambda: ("konsole", None))
    sends()[0].fire()
    assert pressed == [] and labels[-1] == send_countdown.SWITCHED_WINDOW_NOTICE


DOLPHIN = ("org.kde.dolphin", ("tray", "{d01f}"))


@pytest.mark.parametrize("panel, notice", [
    (None, send_countdown.UNKNOWN_PANEL_NOTICE),        # the bus can't tell
    (True, send_countdown.TERMINAL_PANEL_NOTICE),       # clicked into it meanwhile
])
def test_no_automatic_enter_where_dolphins_terminal_panel_may_have_the_focus(
        countdown, monkeypatch, panel, notice):
    """Dolphin's terminal panel is Konsole inside Dolphin's window, with
    Dolphin's class: an Enter there runs the words as a command."""
    pressed, labels = countdown
    monkeypatch.setattr(focused_window, "look", lambda: DOLPHIN)
    answer = [False]        # the send decided with the focus in the files
    monkeypatch.setattr("tuxtalk.desktop.atspi_helper.focused_is_terminal",
                        lambda **k: answer[0])
    start_send("test")
    answer[0] = panel
    sends()[0].fire()
    assert pressed == [] and labels[-1] == notice


@pytest.mark.parametrize("clicked_into, sent, notice", [
    (("org.kde.konsole", ("tray", "{c0de}")), [], send_countdown.SWITCHED_WINDOW_NOTICE),
    # Another Dolphin, whose terminal panel may have the focus.
    (("org.kde.dolphin", ("tray", "{d02f}")), [], send_countdown.SWITCHED_WINDOW_NOTICE),
    # The desktop stopped saying which window: it can't be told it's the same.
    (("org.kde.dolphin", None), [], send_countdown.UNKNOWN_PANEL_NOTICE),
    # The same window, named by the app alone (X11).
    (("dolphin", ("tray", "{d01f}")), ["test"], None),
])
def test_the_answer_about_dolphins_panel_holds_only_in_the_window_it_was_about(
        countdown, monkeypatch, clicked_into, sent, notice):
    """The panel question takes a moment: a click into Konsole or another
    Dolphin meanwhile, and its "not the panel" is about the first one's
    file view, not where the keys go now."""
    pressed, labels = countdown
    window = [DOLPHIN]
    monkeypatch.setattr(focused_window, "look", lambda: window[0])
    clicked = [False]

    def asked(**_):
        if clicked[0]:
            window[0] = clicked_into
        return False
    monkeypatch.setattr("tuxtalk.desktop.atspi_helper.focused_is_terminal", asked)
    start_send("test")
    clicked[0] = True
    sends()[0].fire()
    assert pressed == sent and (notice is None or labels[-1] == notice)


def test_no_automatic_enter_into_a_window_the_desktop_names_without_its_app(countdown,
                                                                           monkeypatch):
    """An X11 window with no class, say: its id says it's the same window,
    but not whether it's a terminal."""
    pressed, labels = countdown
    monkeypatch.setattr(focused_window, "look", lambda: (None, ("compositor", 7)))
    monkeypatch.setattr(focused_window, "unknown_is_terminal", lambda: True)
    start_send("test")
    assert pressed == [] and labels[-1] == send_countdown.UNKNOWN_WINDOW_NOTICE


def test_no_automatic_send_in_a_text_editor(monkeypatch):
    """Without this, in KWrite every dictation ended with a new line."""
    monkeypatch.setattr(live, "press_enter_after", True)
    events = _dictate(monkeypatch, "Hello there", prepared=lambda r: r + ". ",
                      window="org.kde.kwrite")
    assert events == [("typed", "Hello there. ")]     # its space kept, no Enter


def test_no_automatic_send_in_a_terminal(monkeypatch):
    """In a terminal the Enter ran whatever was dictated as a command:
    "testing 1, 2, 3" gave "command not found"."""
    monkeypatch.setattr(live, "press_enter_after", True)
    events = _dictate(monkeypatch, "testing 1 2 3", prepared=lambda r: r,
                      window="org.kde.konsole")
    assert events == [("typed", "testing 1 2 3")]


@pytest.mark.parametrize("window", [("org.kde.konsole", ("tray", "{2b7e44c1}")),
                                    ("org.kde.kwrite", ("tray", "{77a0c3d9}"))])
def test_words_that_went_into_a_terminal_after_all_get_no_automatic_enter(
        chat, keyboard, monkeypatch, window):
    """The send was decided for the chat; while the words were readied (the
    AI laying out a list), the focus went to a terminal or a text editor,
    and they went in there. A terminal's Enter runs them as a command."""
    focus, heard, typed, notices = chat
    inject = delivery.inject_text

    def switched(*a, **k):
        focus[:] = window
        return inject(*a, **k)
    monkeypatch.setattr(delivery, "inject_text", switched)
    heard.append("see you at noon")
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False,
                                   message=rs.state.current.message)
    assert typed[0][1] == window[1] and keyboard.typed_keys() == [] and notices == []


def test_a_cut_off_dictation_in_a_terminal_says_nothing_about_a_send(monkeypatch):
    """Nothing would have been sent in a terminal, so "Not sent: it ended on
    'and'" would be about a send that was never coming."""
    from tuxtalk.service import send_countdown
    monkeypatch.setattr(live, "press_enter_after", True)
    held = []
    monkeypatch.setattr(send_countdown, "say_held_back", lambda *a, **k: held.append(a))
    events = _dictate(monkeypatch, "cd projects and", prepared=lambda r: r + " ",
                      window="org.kde.konsole")
    assert events == [("typed", "cd projects and ")]
    assert held == []


def test_saying_press_enter_still_runs_a_command_in_a_terminal(monkeypatch):
    monkeypatch.setattr(live, "press_enter_after", True)
    events = _dictate(monkeypatch, "git status press enter", prepared=lambda r: r,
                      window="org.kde.konsole")
    assert events[-1] == ("enter", 'said "press enter"')


def test_saying_press_enter_still_works_in_a_text_editor(monkeypatch):
    monkeypatch.setattr(live, "press_enter_after", True)
    events = _dictate(monkeypatch, "See you at noon, press enter",
                      prepared=lambda r: r + ". ", window="org.kde.kwrite")
    assert events[-1] == ("enter", 'said "press enter"')


@pytest.mark.parametrize("window", sorted(window_classes._WORD_PROCESSOR_CLASSES_LOWER)
                         + ["org.onlyoffice.DesktopEditors", "com.abisource.AbiWord"])
def test_no_automatic_send_in_any_word_processor(monkeypatch, window):
    """OnlyOffice, AbiWord and LibreOffice by its Flatpak id were word
    processors to voice editing but not documents: each dictation there
    ended with a new line."""
    monkeypatch.setattr(live, "press_enter_after", True)
    events = _dictate(monkeypatch, "Hello there", prepared=lambda r: r + ". ", window=window)
    assert events == [("typed", "Hello there. ")]


@pytest.mark.parametrize("window, document", [
    ("org.kde.kwrite", True), ("libreoffice-writer", True), ("obsidian", True),
    ("code", True), ("Gedit", True),
    ("brave-browser", False), ("com.anthropic.Claude", False),
    ("org.kde.konsole", False), (None, False),
])
def test_which_windows_are_documents(window, document):
    assert window_classes.is_document_window(window) is document


@pytest.mark.parametrize("wait", [0.0, 2.0])
def test_a_pause_at_the_end_after_switching_windows_sends_nothing(monkeypatch, keyboard, wait):
    """Type at pause with "Send each dictation automatically": a phrase typed
    into Brave, a click into Konsole, and the recording ends in a pause. The
    Enter went to whichever window had the focus when the send was set up,
    and ran what was on Konsole's command line."""
    from tuxtalk.service import history
    focus = ["brave-browser", ("compositor", 0x3200007)]
    monkeypatch.setattr(focused_window, "look", lambda: tuple(focus))
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: focus[0])
    monkeypatch.setattr(delivery, "deliver_text",
                        lambda text, mode, one_block=False, *, where: "ok")
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "see you at noon")
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr(live, "press_enter_after", True)
    monkeypatch.setattr(live, "usage_stats", False)
    monkeypatch.setattr(history, "add_entry", lambda text, since=None: False)
    monkeypatch.setattr(live, "press_enter_delay", wait)
    timers = held_timers(monkeypatch)
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False, smart_quotes=False,
                               notify_on=False, chunk_role="middle",
                               message=rs.state.current.message)
    focus[:] = ["org.kde.konsole", ("compositor", 0x3400004)]     # the click into Konsole
    pipeline.transcribe_and_inject([], engine.SAMPLE_RATE, beeps_on=False, smart_quotes=False,
                               notify_on=False, chunk_role="last", message=rs.state.current.message)
    for timer in timers:
        timer.fire()
    assert keyboard.events == []


def test_press_enter_said_after_lost_audio_still_presses_it(monkeypatch):
    """The user chose that Enter; only the automatic one is held back."""
    import types
    from tuxtalk.service import recording
    monkeypatch.setattr(live, "press_enter_after", False)
    monkeypatch.setattr(rs.state, "is_recording", True)
    recording._sd_callback(rs.state.current, np.zeros((320, 1), np.int16), 320, None,
                           types.SimpleNamespace(input_overflow=True))
    monkeypatch.setattr(rs.state, "is_recording", False)
    events = _dictate(monkeypatch, "Hello there press enter", prepared=lambda r: r + ".")
    assert [e[0] for e in events] == ["typed", "enter"]


def test_a_type_at_pause_recording_that_lost_audio_sends_nothing(monkeypatch, keyboard):
    """Its last phrase typed, audio dropped, and the recording ends in a
    pause: the Enter went out though a word may be missing."""
    from tuxtalk.service import history
    focus = ("brave-browser", ("compositor", 0x3200007))
    monkeypatch.setattr(focused_window, "look", lambda: focus)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: focus[0])
    monkeypatch.setattr(delivery, "deliver_text",
                        lambda text, mode, one_block=False, *, where: "ok")
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: "see you at noon")
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda *a, **k: None)
    monkeypatch.setattr(live, "press_enter_after", True)
    monkeypatch.setattr(live, "usage_stats", False)
    monkeypatch.setattr(history, "add_entry", lambda text, since=None: False)
    monkeypatch.setattr(live, "press_enter_delay", 0.0)
    timers = held_timers(monkeypatch)
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    message = rs.state.current.message
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False, smart_quotes=False,
                                   notify_on=False, chunk_role="middle", message=message)
    message.lost_audio = True
    pipeline.transcribe_and_inject([], engine.SAMPLE_RATE, beeps_on=False, smart_quotes=False,
                                   notify_on=False, chunk_role="last", message=message)
    for timer in timers:
        timer.fire()
    from evdev import ecodes
    assert (ecodes.KEY_ENTER, 1) not in keyboard.events


def _send_caught_mid_press(monkeypatch, meanwhile):
    """A send whose Enter is under way when *meanwhile* runs, as a key press
    or a countdown tick can, and the Enter then doesn't go: what _send said
    afterwards ([(why, relabel)])."""
    said = []
    pending = {"to": "brave-browser", "why": "sending automatically", "space": "",
               "mode": "type", "timer": None, "ticks": [], "type": lambda *a, **k: None}

    def press(key, why, claim):
        meanwhile(pending)
        return False                    # the claim found the send taken
    pending["press"] = press
    monkeypatch.setattr(send_countdown, "_pending", pending)
    monkeypatch.setattr(send_countdown, "_begun", send_countdown._begun)
    monkeypatch.setattr(send_countdown, "_say_not_sent",
                        lambda why, relabel=False, key="ENTER": said.append((why, relabel)))
    monkeypatch.setattr("tuxtalk.ui.screen_message.hide", lambda tag: None)
    send_countdown._send(pending)
    return said


def test_dictating_more_while_the_enter_goes_says_nothing(monkeypatch):
    """F8 pressed to dictate more as the Enter went: "Not sent: a dictation
    key stayed down" followed, when the user had only meant to go on."""
    said = _send_caught_mid_press(monkeypatch, lambda pending: send_countdown.recording_begins())
    assert said == []


def test_a_countdown_tick_that_stops_the_send_says_so_once(monkeypatch):
    """The last tick, slow to find the window (up to 1.75 s), took the send
    while its Enter was under way: "Not sent: you switched windows." and
    then "a dictation key stayed down" as well."""
    monkeypatch.setattr(send_countdown, "_why_not", lambda to, now, spoken=False: "switched")
    monkeypatch.setattr(focused_window, "destination", lambda: ("konsole", 1))
    said = _send_caught_mid_press(monkeypatch,
                                  lambda pending: send_countdown._count_down(pending, 1))
    assert said == [("switched", True)]
