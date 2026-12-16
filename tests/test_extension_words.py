"""The GNOME menu in the desktop's language: the tray hands the extension its
words (extension_words, GetStatus 'words'), and the extension shows them."""
import json
import pathlib
import re

from gnome_extension_js import run
from tuxtalk import extension_words, i18n

EXTENSION = (pathlib.Path(__file__).resolve().parents[1] / "gnome-extension"
             / "talktype@ronb1964.github.io" / "extension.js")


def _french_words():
    try:
        i18n.use("fr")
        return extension_words.words()
    finally:
        i18n.use("en")


def test_english_sends_no_words():
    """In English there is nothing to swap, so GetStatus stays as it was."""
    assert extension_words.words() == {}


def test_every_word_the_tray_sends_is_one_the_extension_shows():
    """A text reworded on one side only would stay English on GNOME."""
    source = EXTENSION.read_text(encoding="utf-8")
    # A text the extension splits over two lines is joined back first.
    joined = re.sub(r"'\s*\+\s*'", "", re.sub(r"'\n\s*\+ '", "", source))
    shown = set(re.findall(r"'([^'\n]+)'", joined))
    missing = [english for english in _french_words() if english not in shown]
    assert missing == []


def test_the_menu_comes_in_french_once_the_tray_sends_its_words():
    """The fixed items, the wake word item and the panel button's name for a
    screen reader all change; the model line stays the tray's own."""
    words = _french_words()
    shown, _logs = run(f"""
        const {{button}} = await t.enable();
        const tux = t.tuxtalkStarts();
        t.status(tux, true, {{wake: 'listening', words: {json.dumps(words)}}});
        t.report([t.labels(button.menu), button.accessible_name]);
    """)
    labels, name = shown
    assert labels[0] == words["Dictation on/off"]
    assert labels[1] == words["Pause Wake Word (listening)"]
    assert words["Preferences..."] in labels and words["Quit TuxTalk"] in labels
    assert "Preferences..." not in labels
    assert name == words["TuxTalk, dictation on"]
