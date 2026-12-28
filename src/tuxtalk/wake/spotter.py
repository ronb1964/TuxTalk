"""The two phrase spotters wake words listen with (wake/words.py says why
two), run by sherpa-onnx (Apache-2.0, an optional dependency: without it
wake words say they can't listen). Each takes 16 kHz audio as it arrives and
says when it heard the phrase; together they use about 2% of one processor
core, measured on an hour of TV audio.

The models are downloaded the first time the wake word is turned on
(wake/models.py says from where)."""
import ctypes
import importlib.metadata
import importlib.util
import os
import tempfile

import numpy as np

from tuxtalk.logger import setup_logger
from tuxtalk.wake.words import PHRASES, SAMPLE_RATE, SPOTTER_SETTINGS

logger = setup_logger(__name__)

FILES = ("tokens.txt", "encoder.int8.onnx", "decoder.onnx", "joiner.int8.onnx")


class Unavailable(RuntimeError):
    """sherpa-onnx isn't installed, or a model wouldn't load."""


class NotDownloaded(Unavailable):
    """The models aren't downloaded yet: worth asking again later."""


def installed() -> bool:
    """Whether sherpa-onnx is there to load, without loading it."""
    return importlib.util.find_spec("sherpa_onnx") is not None


def _sherpa_onnx():
    """The sherpa_onnx module. Its compiled part looks for the onnxruntime
    library beside itself, but sherpa-onnx-core installs it as a pure
    package: in a venv that keeps compiled packages apart (lib64, as Fedora
    and openSUSE make them) the library lands in lib and isn't found. Loaded
    by its path first, it is. Raises Unavailable."""
    try:
        core = importlib.metadata.distribution("sherpa-onnx-core")
        library = core.locate_file("sherpa_onnx/lib/libonnxruntime.so")
        if os.path.exists(library):
            ctypes.CDLL(str(library))
    except (importlib.metadata.PackageNotFoundError, OSError) as e:
        logger.debug(f"sherpa-onnx's onnxruntime wasn't loaded ahead: {e}")
    try:
        import sherpa_onnx
    except ImportError as e:
        raise Unavailable(f"sherpa-onnx isn't installed ({e})") from e
    return sherpa_onnx


class Spotter:
    """One model listening for one phrase."""

    def __init__(self, model: str, phrase: str, where: str):
        """Load *model* ("sounds" or "pieces"), its FILES in the folder
        *where*, listening for *phrase* (a key of PHRASES). Raises
        Unavailable, NotDownloaded while a file isn't there."""
        if not all(os.path.isfile(os.path.join(where, f)) for f in FILES):
            raise NotDownloaded(f"the {model} model isn't downloaded")
        sherpa_onnx = _sherpa_onnx()
        score, threshold = SPOTTER_SETTINGS[model]
        keywords = getattr(PHRASES[phrase], model)
        # sherpa-onnx reads keywords only from a file; it's read once, here.
        with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8") as f:
            f.write(keywords + "\n")
            f.flush()
            try:
                self._kws = sherpa_onnx.KeywordSpotter(
                    tokens=os.path.join(where, "tokens.txt"),
                    encoder=os.path.join(where, "encoder.int8.onnx"),
                    decoder=os.path.join(where, "decoder.onnx"),
                    joiner=os.path.join(where, "joiner.int8.onnx"),
                    keywords_file=f.name, num_threads=1,
                    keywords_score=score, keywords_threshold=threshold)
            except (RuntimeError, ValueError, AssertionError) as e:
                raise Unavailable(f"the {model} model wouldn't load: {e}") from e
        self.model = model
        self._stream = self._kws.create_stream()

    def feed(self, samples) -> bool:
        """Add 16 kHz float32 samples; whether the phrase was heard in them.
        After a hit it listens afresh, so one saying counts once."""
        self._stream.accept_waveform(SAMPLE_RATE, np.asarray(samples, dtype=np.float32))
        heard = False
        while self._kws.is_ready(self._stream):
            self._kws.decode_stream(self._stream)
            if self._kws.get_result(self._stream):
                heard = True
                self._kws.reset_stream(self._stream)
        return heard

    def forget(self) -> None:
        """Start listening afresh: what it heard so far (before a pause, say)
        can't join up with what comes next."""
        self._stream = self._kws.create_stream()


def both(phrase: str, folders: dict) -> list:
    """Both spotters for *phrase*, each model's files in *folders*[model].
    Raises Unavailable."""
    return [Spotter(model, phrase, folders[model]) for model in SPOTTER_SETTINGS]
