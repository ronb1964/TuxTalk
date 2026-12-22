"""The wall around TuxTalk's portable "brain" (CODE_HEALTH 128).

The brain is the dictation code that turns sound into text and text into
what gets typed: the text rules, the spoken commands, the AI's requests,
the correction check, the microphone, silence and voice detection, the
sounds TuxTalk plays and the thread that transcribes and types in turn. A
Windows or Mac TuxTalk would run it under screens of its own, so it stays
free of GTK, D-Bus, the Linux keyboard and the other modules
that exist only on Linux. A module joins BRAIN once everything it imports,
lazily too, is another brain module, Python's portable library or a
package that runs everywhere; what it needs from the desktop it gets from
its caller.
"""
import ast
import pathlib
import subprocess
import sys

import pytest

from tuxtalk import package_files

SRC = pathlib.Path(package_files.PACKAGE)

BRAIN = frozenset({
    "tuxtalk.ai.cleanup",
    "tuxtalk.ai.correction_safety",
    "tuxtalk.apps.app_commands",
    "tuxtalk.audio.pieces",
    "tuxtalk.audio.windows",
    "tuxtalk.audio.beeps",
    "tuxtalk.text.bulgarian_marks",
    "tuxtalk.audio.chunk_meter",
    "tuxtalk.text.chunk_text",
    "tuxtalk.audio.chunking",
    "tuxtalk.text.cleanup",
    "tuxtalk.command_phrases",
    "tuxtalk.config_folders",
    "tuxtalk.text.custom_commands",
    "tuxtalk.dictation_keys",
    "tuxtalk.dictation_text",
    "tuxtalk.dictation_worker",
    "tuxtalk.text.french_marks",
    "tuxtalk.german_commands",
    "tuxtalk.german_edits",
    "tuxtalk.text.german_marks",
    "tuxtalk.text.hallucinations",
    "tuxtalk.i18n",
    "tuxtalk.audio.indicator_dsp",
    "tuxtalk.text.italian_marks",
    "tuxtalk.key_commands",
    "tuxtalk.language_codes",
    "tuxtalk.logger",
    "tuxtalk.text.marks_heard_as_names",
    "tuxtalk.audio.mic_stream",
    "tuxtalk.text.normalize",
    "tuxtalk.package_files",
    "tuxtalk.parakeet_bias",
    "tuxtalk.pointer.click_match",
    "tuxtalk.pointer.click_phrases",
    "tuxtalk.pointer.mouse_grid_model",
    "tuxtalk.pointer.mouse_phrases",
    "tuxtalk.text.portuguese_marks",
    "tuxtalk.audio.resampling",
    "tuxtalk.text.russian_marks",
    "tuxtalk.text.said_marks",
    "tuxtalk.text.sentence_fit",
    "tuxtalk.settings_schema",
    "tuxtalk.audio.silence",
    "tuxtalk.text.spanish_marks",
    "tuxtalk.text.spoken_numbers",
    "tuxtalk.text.spoken_quotes",
    "tuxtalk.text.language",
    "tuxtalk.text.undo",
    "tuxtalk.audio.voice_detector",
    "tuxtalk.voice_edit_rules",
    "tuxtalk.voice_navigation",
    "tuxtalk.wake.spotter",
    "tuxtalk.wake.words",
    "tuxtalk.text.word_cases",
    "tuxtalk.text.word_spelling",
    "tuxtalk.text.written_numbers",
})

# What only Linux (or Unix) has, or its desktop: GTK and GLib, D-Bus, the
# kernel's input devices, X11, and the Unix-only parts of Python's library.
PLATFORM_ONLY = frozenset({
    "gi", "dbus", "pydbus", "evdev", "Xlib", "pynput", "fcntl", "termios", "pwd", "grp",
    "pty", "resource", "posix",
})


def _file(module: str) -> pathlib.Path:
    """tuxtalk.wake.words -> its file, src/tuxtalk/wake/words.py."""
    return SRC.joinpath(*module.split(".")[1:]).with_suffix(".py")


def _imports(module: str) -> set:
    """Every module *module* imports, at its top or inside a function, by
    its full name: tuxtalk.wake.words for a module of TuxTalk's, imported
    from it or from its folder, and the module's own name for the rest."""
    package = module.rpartition(".")[0].split(".")
    found = set()
    for node in ast.walk(ast.parse(_file(module).read_text())):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = ".".join(package[:len(package) - node.level + 1] + ([base] if base else []))
            found |= {f"{base}.{alias.name}" if f"{base}.{alias.name}".startswith("tuxtalk.")
                      and _file(f"{base}.{alias.name}").exists() else base
                      for alias in node.names}
    return found


@pytest.mark.parametrize("module", sorted(BRAIN))
def test_a_brain_module_imports_only_the_brain_and_what_runs_everywhere(module):
    imported = _imports(module)
    outside = sorted(name for name in imported
                     if name.startswith("tuxtalk.") and name not in BRAIN)
    platform = sorted(name for name in imported if name.split(".")[0] in PLATFORM_ONLY)
    assert outside == [] and platform == [], (
        f"{module} reaches out of the brain: {outside + platform}. Pass what it needs "
        f"in from the caller, or move the Linux part out of it")


# Run in a fresh Python where the Linux-only modules can't be imported, as on
# Windows or a Mac.
_LOAD_WITHOUT_LINUX = """
import importlib, sys

class NotHere:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in sys.argv[1].split(","):
            raise ImportError(f"{name} doesn't exist on this system")

sys.meta_path.insert(0, NotHere())
for module in sys.argv[2:]:
    importlib.import_module(module)
"""


def _load_without_linux(*modules):
    # Not posix: Python's own library is built on it wherever it isn't
    # Windows (which has nt), so only the brain's own imports can be
    # checked for it, by the test above.
    blocked = PLATFORM_ONLY - {"posix"}
    return subprocess.run(
        [sys.executable, "-c", _LOAD_WITHOUT_LINUX, ",".join(blocked), *modules],
        capture_output=True, text=True, timeout=60, cwd=SRC.parent)


def test_the_brain_loads_where_the_linux_modules_dont_exist():
    ran = _load_without_linux(*sorted(BRAIN))
    assert ran.returncode == 0, ran.stderr


def test_a_module_that_needs_linux_doesnt_load_there():
    """The check itself: config takes its file lock with fcntl."""
    ran = _load_without_linux("tuxtalk.config")
    assert ran.returncode != 0 and "fcntl doesn't exist on this system" in ran.stderr


def test_an_absolute_import_of_a_tuxtalk_module_is_seen(tmp_path, monkeypatch):
    """"from tuxtalk import focused_window" was read as "tuxtalk" alone."""
    (tmp_path / "probe.py").write_text("from tuxtalk import lantern\n")
    (tmp_path / "lantern.py").write_text("")
    monkeypatch.setattr(sys.modules[__name__], "SRC", tmp_path)
    assert "tuxtalk.lantern" in _imports("tuxtalk.probe")


def test_a_module_in_a_folder_is_read_and_seen_by_its_full_name(tmp_path, monkeypatch):
    """After the moves into folders: a brain module in wake/ is found, and
    so is what it and others import from that folder."""
    (tmp_path / "wake").mkdir()
    (tmp_path / "wake" / "words.py").write_text("from . import judge\nfrom .. import i18n\n")
    (tmp_path / "wake" / "judge.py").write_text("")
    (tmp_path / "i18n.py").write_text("")
    (tmp_path / "probe.py").write_text("from tuxtalk.wake import words\n")
    monkeypatch.setattr(sys.modules[__name__], "SRC", tmp_path)
    assert _imports("tuxtalk.wake.words") == {"tuxtalk.wake.judge", "tuxtalk.i18n"}
    assert _imports("tuxtalk.probe") == {"tuxtalk.wake.words"}
