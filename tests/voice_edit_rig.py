"""The world around a voice edit, faked, for the voice editing tests
(commands/test_voice_editing.py, test_spoken_edit.py)."""
from tuxtalk.output import clipboard as cb
from tuxtalk.service import delivery, history
from tuxtalk.service import engine as speech_engine
from tuxtalk.service import live_settings as live


def fake_edit_world(monkeypatch):
    """voice_edit.transcribe_and_edit and edit_selection with every outside
    part faked: the AI (seen["engine"]), the selection (seen["selection"]),
    typing, notices, beeps and Recent Dictations (seen["history"], oldest
    first). Returns what they saw."""
    seen = {"notices": [], "typed": [], "history": [], "put_back": 0, "beeps": []}

    class Engine:
        ready = True
        answer = "We completed the electrical work today."
        asked = []

        def is_ready(self):
            return self.ready

        def edit(self, text, instruction, keep_lines):
            self.asked.append((text, instruction))
            self.kept_lines = keep_lines
            return self.answer

    engine = Engine()
    monkeypatch.setattr(live, "ai_engine", engine)
    monkeypatch.setattr(speech_engine, "transcribe",
                        lambda audio, lang: "make it more professional")
    monkeypatch.setattr("tuxtalk.audio.silence.is_speechless_tap", lambda a, sr: False)
    selection = {"text": "We finished the electrical today."}

    def copy_selection(send_copy, **_):
        def put_back(also=()):
            seen["put_back"] += 1
        # As clipboard.copy_selection says nothing is selected: no text.
        return selection["text"] or None, put_back
    monkeypatch.setattr(cb, "copy_selection", copy_selection)
    monkeypatch.setattr(delivery, "inject_text",
                        lambda text, mode, one_block=False, **kw: seen["typed"].append(text) or "ok")
    monkeypatch.setattr("tuxtalk.ui.notify.notify", lambda title, msg: seen["notices"].append(msg))
    monkeypatch.setattr("tuxtalk.audio.beeps.beep", lambda on, *a: seen["beeps"].append(a))
    monkeypatch.setattr(history, "add_entry",
                        lambda text, since=None: seen["history"].append(text) or True)
    monkeypatch.setattr(history, "position", lambda text: seen["history"][::-1].index(text)
                        if text in seen["history"] else None)
    monkeypatch.setattr(cb, "put_back_later", put_back_at_once)
    monkeypatch.setattr("tuxtalk.desktop.focused_window.window_class", lambda: "org.kde.kwrite")
    seen["engine"], seen["selection"] = engine, selection
    return seen


def put_back_at_once(put_back, delay, also):
    """clipboard.put_back_later without its wait, for tests that check the
    clipboard right after an edit."""
    put_back(also=also)


class FakeBoard:
    """The Wayland clipboard as wl-paste / wl-copy see it, plus an app that
    copies *selected* to it when it gets Ctrl+C (None = nothing selected)."""

    def __init__(self, data=b"what I copied", selected="the selected text"):
        self.data, self.mime = data, "text/plain;charset=utf-8"
        self.selected = selected
        self.sensitive_writes = []

    def install(self, monkeypatch):
        monkeypatch.setattr(cb, "_selection_board", lambda: cb.WaylandSelection)
        monkeypatch.setattr(cb, "_wl_paste_types",
                            lambda *_: [] if self.data is None else [self.mime])
        monkeypatch.setattr(cb, "_wl_paste", lambda mime, *_: self.data)
        monkeypatch.setattr(cb, "_wl_copy_bytes", self.write)
        monkeypatch.setattr(cb, "_wl_clear", lambda: self.write(None, None))
        monkeypatch.setattr(cb, "_wl_copy_sensitive", self.write_sensitive)

    def write(self, data, mime, sensitive=False):
        self.data, self.mime = data, mime or self.mime
        self.written_sensitive = sensitive

    def write_sensitive(self, text):
        self.sensitive_writes.append(text)
        self.data = text.encode()

    def ctrl_c(self):
        if self.selected is not None:
            self.data = self.selected.encode()
        return True
