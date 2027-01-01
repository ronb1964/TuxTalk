"""
The helper process that runs Parakeet on the graphics chip or the processor.

Started by engines/parakeet_gpu.py as

    python -m tuxtalk.parakeet_gpu_worker <engine dir> <model> <device> <threads>

<device> is a graphics chip's number, or PROCESSOR. It loads whisper.cpp's
libparakeet (part of the Vulkan engine since whisper.cpp 1.9.4's second
build) through ctypes, keeps the model on that device, and transcribes what
the dictation service sends it. It is a separate process because a failed
check inside the engine (GGML_ASSERT) aborts the whole process: here that
loses the helper, not the dictation service.

Protocol, over stdin and stdout:
  service -> helper: a 4-byte little-endian sample count, then that many
                     float32 samples (16 kHz mono)
  helper -> service: one line of JSON, {"text": ...} or {"error": ...}
  service -> helper: WORDS_REQUEST as the count, a 4-byte length and a JSON
                     list of Your Words (engines/parakeet_bias.py)
  helper -> service: {"words": number of spellings}, or {"words": null} when
                     the engine predates TuxTalk's word-boost patch
  service -> helper: HOLD_REQUEST as the count, a 4-byte length and a JSON
                     list of alphabets to hold back (engines/parakeet_alphabets.py)
  helper -> service: {"held": number of pieces held}, or {"held": null} when
                     the engine predates parakeet_set_held_pieces
Once the model is loaded and warmed up the helper sends {"ready": true}, or
{"error": ...} if it couldn't load.
"""
import ctypes as C
import glob
import json
import os
import struct
import sys

from tuxtalk.engines import parakeet_alphabets
from tuxtalk.engines.parakeet_bias import WordBooster, engine_settings, engine_tables

SAMPLE_RATE = 16000
WORDS_REQUEST = 0xFFFFFFFF        # in the count's place: a word list follows
HOLD_REQUEST = 0xFFFFFFFE         # in the count's place: the alphabets to hold back
WARM_UP_SECONDS = (1, 30, 90)     # silence, covering short, long and very long dictations
PROCESSOR = "cpu"                 # in the device's place


# --- The protocol ------------------------------------------------------------------

def encode_request(samples) -> bytes:
    """A request for float32 *samples* (a numpy array)."""
    return struct.pack("<I", len(samples)) + samples.astype("<f4").tobytes()


def _encode_list(kind, items) -> bytes:
    data = json.dumps(list(items)).encode()
    return struct.pack("<II", kind, len(data)) + data


def encode_words(words) -> bytes:
    """A request that sets Your Words."""
    return _encode_list(WORDS_REQUEST, words)


def encode_hold(alphabets) -> bytes:
    """A request that holds Parakeet back from *alphabets* ("CYRILLIC")."""
    return _encode_list(HOLD_REQUEST, sorted(alphabets))


def _read_exact(stream, n):
    """Exactly *n* bytes from *stream*, or None if it ends first."""
    data = b""
    while len(data) < n:
        chunk = stream.read(n - len(data))
        if not chunk:
            return None
        data += chunk
    return data


_SETTINGS = {WORDS_REQUEST: "words", HOLD_REQUEST: "held"}


def read_request(stream):
    """The raw float32 bytes of the next request; ("words", list) or
    ("held", list) for a setting, named as its reply is; None when the
    service has closed the pipe."""
    head = _read_exact(stream, 4)
    if head is None:
        return None
    (count,) = struct.unpack("<I", head)
    if count in _SETTINGS:
        size = _read_exact(stream, 4)
        if size is None:
            return None
        data = _read_exact(stream, struct.unpack("<I", size)[0])
        if data is None:
            return None
        return _SETTINGS[count], json.loads(data.decode())
    return _read_exact(stream, count * 4) if count else b""


def write_reply(stream, obj):
    """Send *obj* as one line of JSON (json.dumps escapes newlines inside strings)."""
    stream.write((json.dumps(obj) + "\n").encode())
    stream.flush()


def join_segments(texts) -> str:
    """The segments' texts joined by single spaces, empty ones dropped."""
    return " ".join(t.strip() for t in texts if t.strip())


# --- The engine ----------------------------------------------------------------------
# Mirrors include/parakeet.h of whisper.cpp 1.9.5 (unchanged from 1.9.4), the version the engine is
# built from (whisper_vulkan.ENGINE_VERSION). Recheck these when it changes.

class EngineFailed(RuntimeError):
    """The engine answered a request with an error: the message says which,
    and holds no words."""


def request_error(error: Exception) -> str:
    """What the reply to a failed request says: the parent logs it, so
    nothing that could hold a recognised word or one of Your Words, only
    EngineFailed's own message or the error's type."""
    return str(error) if isinstance(error, EngineFailed) else type(error).__name__


class _ContextParams(C.Structure):
    _fields_ = [("use_gpu", C.c_bool), ("gpu_device", C.c_int)]


class _FullParams(C.Structure):
    _fields_ = [("strategy", C.c_int), ("n_threads", C.c_int),
                ("offset_ms", C.c_int), ("duration_ms", C.c_int),
                ("no_context", C.c_bool), ("audio_ctx", C.c_int)] + \
               [(f"callback_{i}", C.c_void_p) for i in range(12)]   # 6 callbacks + user data


def transcribe_held(run, hold, held, alphabets, raw):
    """*run*(*raw*)'s text with the pieces *held* of *alphabets* held back
    (set by *hold*). Speech in another alphabet (Russian from someone set up
    for English) comes out held as a few stray letters or nothing, so then
    it is run again without (parakeet_alphabets.held_or_own), and *held*
    put back afterwards. Unlike parakeet_engine.ParakeetModel, which runs it
    again only once a held piece was the decoder's pick, the engine can't
    tell, so any text with few letters is: a short recording's second run."""
    text = run(raw)
    if not held:
        return text

    def unheld():
        hold([])
        try:
            return run(raw)
        finally:
            hold(held)
    seconds = len(raw) / 4 / SAMPLE_RATE
    return parakeet_alphabets.held_or_own(alphabets, text, seconds, unheld)[0]


class Engine:
    """The loaded model: transcribe(raw float32 bytes) -> text,
    set_words(words) -> number of spellings and set_hold(alphabets) ->
    number of pieces held, each None from an engine without the patch."""

    def __init__(self, transcribe, set_words, set_hold):
        self.transcribe = transcribe
        self.set_words = set_words
        self.set_hold = set_hold


def _vocabulary(lib, ctx):
    """The engine's pieces, {id: text}; the blank comes right after them."""
    lib.parakeet_n_vocab.argtypes = [C.c_void_p]
    lib.parakeet_token_to_str.restype = C.c_char_p
    lib.parakeet_token_to_str.argtypes = [C.c_void_p, C.c_int]
    return {i: (lib.parakeet_token_to_str(ctx, i) or b"").decode("utf-8", "replace")
            for i in range(lib.parakeet_n_vocab(ctx))}


def _word_booster(lib, ctx, words):
    """parakeet_bias's spellings of *words* in this engine's vocabulary."""
    vocab = _vocabulary(lib, ctx)
    return WordBooster(vocab, words, len(vocab))


def processor_backend(engine_dir):
    """The build of ggml's processor backend in *engine_dir* that suits this
    processor best, by the score each gives itself, as ggml picks it."""
    scores = {}
    for path in glob.glob(os.path.join(engine_dir, "libggml-cpu-*.so")):
        score = C.CDLL(path).ggml_backend_score     # 0: this processor can't run it
        score.restype = C.c_int
        scores[path] = score()
    best = max(scores, key=scores.get, default=None)
    if best is None or scores[best] <= 0:
        raise EngineFailed("the engine has no processor backend for this computer")
    return best


def load_backends(ggml, engine_dir, device):
    """Load the engine's backends for *device*. They are plug-ins
    (GGML_BACKEND_DL) that must be loaded before the model, or the engine
    finds no devices and aborts."""
    if device != PROCESSOR:
        ggml.ggml_backend_load_all_from_path.argtypes = [C.c_char_p]
        ggml.ggml_backend_load_all_from_path(engine_dir.encode())
        return
    # The processor's alone: the Vulkan one opens the graphics driver as it
    # loads, and a full or broken card can take the helper down with it.
    ggml.ggml_backend_load.restype = C.c_void_p
    ggml.ggml_backend_load.argtypes = [C.c_char_p]
    ggml.ggml_backend_load(processor_backend(engine_dir).encode())


def load_engine(engine_dir, model, device, threads):
    """Load *model* onto graphics chip *device*, or for the processor
    (PROCESSOR); returns an Engine."""
    if device == PROCESSOR:
        # ggml's threads wait for each other through libgomp, which spins by
        # default and so slows a dictation badly while a game has the same
        # cores. libgomp reads this once, as it loads, and libggml-base
        # brings it in: it has to be set before the first library is opened.
        os.environ.setdefault("OMP_WAIT_POLICY", "passive")
    # ggml's libraries first, shared, so libparakeet and the backends find them.
    # Opening libggml.so again only returns a handle to the loaded copy.
    for name in ("libggml-base.so", "libggml.so"):
        C.CDLL(os.path.join(engine_dir, name), mode=C.RTLD_GLOBAL)
    ggml = C.CDLL(os.path.join(engine_dir, "libggml.so"), mode=C.RTLD_GLOBAL)
    load_backends(ggml, engine_dir, device)

    lib = C.CDLL(os.path.join(engine_dir, "libparakeet.so"))
    lib.parakeet_init_from_file_with_params.restype = C.c_void_p
    lib.parakeet_init_from_file_with_params.argtypes = [C.c_char_p, _ContextParams]
    lib.parakeet_full_default_params.restype = _FullParams
    lib.parakeet_full_default_params.argtypes = [C.c_int]
    lib.parakeet_full.argtypes = [C.c_void_p, _FullParams, C.POINTER(C.c_float), C.c_int]
    lib.parakeet_full_n_segments.argtypes = [C.c_void_p]
    lib.parakeet_full_get_segment_text.restype = C.c_char_p
    lib.parakeet_full_get_segment_text.argtypes = [C.c_void_p, C.c_int]

    on_card = device != PROCESSOR
    ctx = lib.parakeet_init_from_file_with_params(
        model.encode(), _ContextParams(on_card, device if on_card else 0))
    if not ctx:
        raise RuntimeError(f"the engine could not load {os.path.basename(model)}")
    params = lib.parakeet_full_default_params(0)        # PARAKEET_SAMPLING_GREEDY
    params.n_threads = threads

    held = []           # the pieces held back now (set_hold)
    held_alphabets = set()  # and the alphabets they write

    def run(raw):
        count = len(raw) // 4
        samples = (C.c_float * count).from_buffer_copy(raw)
        result = lib.parakeet_full(ctx, params, samples, count)
        if result != 0:
            raise EngineFailed(f"the engine failed to transcribe (code {result})")
        return join_segments(
            (lib.parakeet_full_get_segment_text(ctx, i) or b"").decode("utf-8", "replace")
            for i in range(lib.parakeet_full_n_segments(ctx)))

    def hold(pieces):
        """Hand the engine *pieces* to never pick; False without the patch."""
        try:
            setter = lib.parakeet_set_held_pieces
        except AttributeError:
            return False
        setter.restype = C.c_int
        setter.argtypes = [C.c_void_p, C.POINTER(C.c_int), C.c_int]
        if setter(ctx, (C.c_int * max(1, len(pieces)))(*pieces), len(pieces)) < 0:
            raise EngineFailed("the engine refused the pieces to hold back")
        return True

    def transcribe(raw):
        return transcribe_held(run, hold, held, held_alphabets, raw)

    def set_hold(alphabets):
        """Hold back the pieces of *alphabets*; how many, or None for an
        engine built without parakeet_set_held_pieces."""
        pieces = [int(p) for p in parakeet_alphabets.blocked_pieces(_vocabulary(lib, ctx),
                                                                    set(alphabets))]
        if not hold(pieces):
            return None
        held[:] = pieces
        held_alphabets.clear()
        held_alphabets.update(alphabets)
        return len(pieces)

    def set_words(words):
        """Hand the engine the user's words as boost tables; the number it
        took, or None for an engine built without TuxTalk's word boost.
        Raises EngineFailed when the engine refuses them."""
        try:
            setter = lib.parakeet_set_word_boost
        except AttributeError:
            return None             # an engine without TuxTalk's patch
        booster = _word_booster(lib, ctx, words)
        targets, positions, pids, nexts = engine_tables(booster)
        settings = engine_settings(booster)
        ints = lambda xs: (C.c_int * max(1, len(xs)))(*xs)
        setter.restype = C.c_int
        setter.argtypes = [C.c_void_p, C.c_int, C.POINTER(C.c_int), C.c_int, C.POINTER(C.c_int),
                           C.c_int, C.POINTER(C.c_int), C.POINTER(C.c_int),
                           C.POINTER(C.c_float), C.c_int]
        n = setter(ctx, len(targets) - 1, ints(targets), len(positions) - 1, ints(positions),
                   len(pids), ints(pids), ints(nexts), (C.c_float * 6)(*settings), 6)
        if n < 0:
            raise EngineFailed("the engine refused the word tables")
        return n

    return Engine(transcribe, set_words, set_hold)


def main(argv):
    """Load the model, report ready, then answer requests until stdin closes."""
    engine_dir, model, threads = argv[0], argv[1], int(argv[3])
    device = argv[2] if argv[2] == PROCESSOR else int(argv[2])
    # On an abort ggml runs gdb or lldb for a backtrace where one is
    # installed, which holds up the restart, and nobody reads it.
    os.environ.setdefault("GGML_NO_BACKTRACE", "1")
    # Replies go out on a private copy of stdout. The real stdout is pointed
    # at stderr, so nothing the engine prints can get mixed into a reply.
    out = os.fdopen(os.dup(1), "wb", buffering=0)
    os.dup2(2, 1)
    inp = sys.stdin.buffer
    try:
        engine = load_engine(engine_dir, model, device, threads)
        transcribe = engine.transcribe
        # The engine sets up its graphics shaders lazily, for each size range
        # of work the first time it meets one: 8 s for the first 1 s clip and
        # 7 s for the first 22 s one on an RTX 4070 Super. The driver keeps
        # them on disk after that, so this costs about 0.3 s on later starts,
        # and nobody's first long dictation stalls for seconds. The processor
        # has no shaders, and a dictation may be waiting for this start.
        for seconds in WARM_UP_SECONDS if device != PROCESSOR else ():
            transcribe(bytes(SAMPLE_RATE * seconds * 4))
    except Exception as e:
        write_reply(out, {"error": str(e)})
        return 1
    write_reply(out, {"ready": True})
    while (raw := read_request(inp)) is not None:
        try:
            if isinstance(raw, tuple):
                kind, items = raw
                setters = {"words": engine.set_words, "held": engine.set_hold}
                write_reply(out, {kind: setters[kind](items)})
            else:
                write_reply(out, {"text": transcribe(raw)})
        except Exception as e:
            write_reply(out, {"error": request_error(e)})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
