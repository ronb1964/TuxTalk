"""Wake words (TuxTalk Labs): the phrases that start a hands-free dictation
when said, how each of the two phrase spotters writes them, and the rule
that turns what the spotters heard into a start.

Two small keyword-spotting models listen side by side (wake_spotter.py):
"sounds", which hears words as their sounds (k2-fsa's zipformer zh-en 3M),
and "pieces", which hears them as pieces of spelling (its GigaSpeech 3.3M).
A wake phrase is plain text to both, so no phrase needed training. They
were tried on 1.4 hours of TV news, a talk show and a podcast, six
natural-sounding computer voices and a real speaker at a desk microphone: neither
ever started on the TV, alone or together; together they stopped all but
one of 702 phrases that sound close ("hey touch talk", "hey Tucker").
With a TV playing in the room, though, both together missed a third of
the speaker's phrases that either alone caught (20 of 21, TV 10 dB under),
so either one starts dictation unless Strict asks both to agree.

"Okay Tux" is short, and "okay, tucks" is the same sound: it started that
way 34 times in 54. "Hey TuxTalk" is the default for that reason.
"""
import os
from typing import NamedTuple

SAMPLE_RATE = 16000

# Not offered yet: no Labs tickbox, pause key or tray item, and a config
# that has it on is taken as off. The code and its tests stay for the
# release that offers it, which also brings back its sherpa-onnx
# dependency, its models in the packages and its Help.
OFFERED = False


def offered() -> bool:
    """Whether this TuxTalk offers the wake word: not yet, and never in the
    Flatpak, whose portal input has no place for it."""
    return OFFERED and not os.environ.get("FLATPAK_ID")


class Phrase(NamedTuple):
    """A wake phrase: what it's called, and how each model spells it (one
    line of its keywords file: tokens, then @ and the phrase's key)."""
    name: str
    sounds: str
    pieces: str


# The sounds model's tokens are ARPAbet phones (CMUdict's, stress marked);
# the pieces model's are its BPE pieces, as its own bpe.model splits the
# words. Written out here, so neither the dictionary nor sentencepiece is
# needed to listen.
PHRASES = {
    "hey_tuxtalk": Phrase("Hey TuxTalk",
                          "HH EY1 T AH1 K S T AO1 K @hey_tuxtalk",
                          "▁HE Y ▁T U X ▁TALK @hey_tuxtalk"),
    "okay_tux": Phrase("Okay Tux",
                       "OW1 K EY1 T AH1 K S @okay_tux",
                       "▁OKAY ▁T U X @okay_tux"),
}
DEFAULT_PHRASE = "hey_tuxtalk"

# How far each model leans toward a phrase (its keywords_score) and how sure
# it must be (keywords_threshold), the settings tried: lower ones only let
# through more of the close-sounding phrases, higher ones missed real ones.
SPOTTER_SETTINGS = {"sounds": (2.0, 0.1), "pieces": (3.0, 0.05)}

NORMAL = "normal"
STRICT = "strict"
SENSITIVITIES = (NORMAL, STRICT)

# Strict: the two models' hits of one phrase said once come apart by the
# time each takes to be sure; in the trial, under a second.
AGREE_S = 1.5
# After a start, hits of the same phrase are its echo in the other model
# (Normal) or a repeat: not another start.
QUIET_AFTER_START_S = 3.0


class Judge:
    """Turns the two spotters' hits into starts. Feed it each hit as it
    comes, with the model that heard it and when (seconds, any clock that
    only goes forward); hit() says whether to start dictation now."""

    def __init__(self, sensitivity: str = NORMAL):
        self.strict = sensitivity == STRICT
        self._last = {}             # model: when it last heard the phrase
        self._started_at = None

    def hit(self, model: str, t: float) -> bool:
        """*model* ("sounds" or "pieces") heard the phrase at *t*."""
        if self._started_at is not None and t - self._started_at < QUIET_AFTER_START_S:
            return False
        self._last[model] = t
        if self.strict:
            other = self._last.get("pieces" if model == "sounds" else "sounds")
            if other is None or t - other > AGREE_S:
                return False
        self._started_at = t
        self._last.clear()
        return True
