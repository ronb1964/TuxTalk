"""A whole dictation run through the pipeline as the service runs it
(pipeline.transcribe_and_inject), with what it types recorded and the text
around the cursor made up, for the tests of how a dictation ends up typed.
A test module makes its fixture of fake_desktop."""
import numpy as np

from tuxtalk.desktop import atspi_helper, focused_window
from tuxtalk.ui import screen_message
from tuxtalk.service import delivery, engine, history, pipeline
from tuxtalk.output import keyboard_output
from tuxtalk.text import cursor_language, sentence_fit
from tuxtalk.service import live_settings as live
from tuxtalk.output import backends as output_backends
from tuxtalk.service import recording_state as rs


def fake_desktop(monkeypatch):
    """What's typed, the window class, and the text around the cursor the
    app reports (*around*, None: the app doesn't say) and whether some is
    selected; *reads* counts the questions. English is the usual language,
    whatever the computer's."""
    seen = {"typed": [], "around": None, "reads": 0, "class": None, "selected": False}

    class Keyboard:
        def typeable(self, text):
            return text

        def type_text(self, text):
            # The delivery's checks right before the keys, as the real keyboard makes.
            check = keyboard_output.checks_before_keys()
            if check is not None:
                check()
            seen["typed"].append(text)
            return True

        def backspaces(self, count):
            seen["typed"].append(("backspace", count))
            return True

        def press_keys(self, chords, claim=None):
            # Enter and Tab on the recording virtual keyboard, as the real backend.
            return keyboard_output.send_chords(chords, claim)

    def read(cancelled=lambda: False, for_dictation=False):
        """As much of seen["around"] as the real read asks for: a dictation's
        read takes enough to tell its language, others a few characters."""
        seen["reads"] += 1
        seen["cancelled"] = cancelled
        if seen["around"] is None:
            return None
        chars = cursor_language.CHARS if for_dictation else sentence_fit.WINDOW
        before, after = seen["around"]
        return before[-chars:], after[:chars]

    monkeypatch.setattr(output_backends, "output_backend", lambda: Keyboard())
    monkeypatch.setattr(delivery, "determine_injection_method", lambda mode: ("type", "test"))
    monkeypatch.setattr(history, "add_entry", lambda text, since=None: False)
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, body: None)
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda on, *tone, **k: None)
    monkeypatch.setattr(screen_message, "show_over_active_window", lambda text, **k: None)
    monkeypatch.setattr(focused_window, "window_class", lambda: seen["class"])
    monkeypatch.setattr(focused_window, "look", lambda timeout=None: (seen["class"], None))
    monkeypatch.setattr(keyboard_output, "text_around_cursor", read)
    monkeypatch.setattr(keyboard_output, "text_before_cursor", lambda cancelled=lambda: False:
                        None if (around := read(cancelled)) is None or seen["selected"]
                        else around[0])
    monkeypatch.setattr(focused_window, "has_selection", lambda: seen["selected"])
    monkeypatch.setattr(atspi_helper, "focused_is_password", lambda *a, **k: False)
    monkeypatch.setattr(live, "usage_stats", False, raising=False)
    monkeypatch.setattr(live, "words", [], raising=False)
    monkeypatch.setattr("tuxtalk.languages.effective_language", lambda cfg: "en")
    return seen


def dictate(monkeypatch, said, language=None, chunk_role=None, auto_period=True):
    """*said*, as the engine heard it, transcribed and typed as one second of
    recording; *auto_period* False for Period at the end: As heard or Never."""
    monkeypatch.setattr(engine, "transcribe", lambda audio, language: said)
    frames = [(np.ones(engine.SAMPLE_RATE, dtype=np.int16) * 1000).tobytes()]
    pipeline.transcribe_and_inject(frames, engine.SAMPLE_RATE, beeps_on=False,
                                   smart_quotes=False, notify_on=False, language=language,
                                   auto_period=auto_period, chunk_role=chunk_role,
                                   message=rs.state.current.message)
