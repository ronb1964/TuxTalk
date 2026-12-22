"""Every note for a voice command that wasn't done reaches the user whole:
its label over the window and its sentence in the notification, with the
app, number or players filled in."""
import re

import pytest

from tuxtalk.commands import command_notices
from tuxtalk.service import notices

NAMES = {"app": "Firefox", "number": 3, "players": "Spotify", "seconds": 10,
         "name": "Save"}


@pytest.mark.parametrize("kind", sorted(command_notices.NOTES))
def test_each_note_says_its_sentence_with_the_names_filled_in(monkeypatch, kind):
    shown = []
    monkeypatch.setattr(notices, "command_refused",
                        lambda label, sentence, beeps_on, notify: shown.append(
                            (label, sentence, notify)))
    command_notices.say(kind, False, **NAMES)
    (label, sentence, notify), = shown
    assert (label, sentence) == tuple(text.format(**NAMES)
                                      for text in command_notices.NOTES[kind])
    assert not re.search(r"[{}]", label + sentence)
    assert sentence[:1].isupper() and sentence.rstrip("”\"").endswith((".", "!"))
    # A slip in the mouse grid is said over the window only.
    assert notify is (kind not in command_notices._GRID_SLIPS)
