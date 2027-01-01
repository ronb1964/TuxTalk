"""Turning an audio or video file into text (Tray → Transcribe a File...).

This is the part with no window in it: reading the file, cutting it into
pieces, running the speech model over each piece, and writing the result as
text or as subtitles. transcribe_window.py is the window around it.

It runs in its own process with its own copy of the model, never inside the
dictation service: a long file takes minutes, and dictation has to keep
working the whole time. The model is the one the user dictates with, on the
same device, so nothing new is downloaded.

Every engine gets the same treatment, so progress, Cancel and the subtitle
timing work alike for all of them:

- The file is decoded with PyAV, which faster-whisper already brings along
  (with FFmpeg's libraries inside it), so MP3, M4A, OGG, FLAC, WAV and the
  sound of MP4, MKV and WebM videos all read without anything installed.
- It is cut into pieces of 16 to 30 seconds, each cut at the quietest moment
  in that stretch, which is nearly always a pause between words. 30 seconds
  is what Whisper reads at once, and it keeps Parakeet's memory use small.
- A piece that is silent, or as good as, is skipped. It saves time, and
  it's where Whisper invents "Thanks for watching!". Only near silence: a
  quiet talk taped from the back of a room still goes to the model, since
  losing real words without a word said is worse than an odd phrase. And
  nothing else is filtered: unlike a dictation, a video's real "like and
  subscribe" should stay.
"""
import re
from dataclasses import dataclass

import numpy as np

from tuxtalk import custom_words
from tuxtalk.engines import language_limit, whisper_vulkan
from tuxtalk.engines.parakeet_name import is_parakeet
from tuxtalk.text import word_spelling
from tuxtalk.audio.pieces import cut_points
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

SAMPLE_RATE = 16000
MIN_PIECE_S = 16
MAX_PIECE_S = 30

# What the file picker offers. PyAV reads far more than this, so the picker
# also has an "All files" choice.
AUDIO_EXTENSIONS = ("mp3", "m4a", "aac", "ogg", "oga", "opus", "flac", "wav", "wma", "amr", "aiff")
VIDEO_EXTENSIONS = ("mp4", "mkv", "webm", "mov", "avi", "m4v", "wmv", "flv", "3gp", "mpeg", "mpg",
                    "ts")


class NotDownloaded(Exception):
    """The model the user dictates with isn't downloaded."""


class NoSound(Exception):
    """The file has no sound TuxTalk can read."""


@dataclass
class Piece:
    """One piece of the file: where it is (seconds) and what was said in it."""
    start: float
    end: float
    text: str


# --- reading and cutting ---------------------------------------------------------------

@dataclass
class Sound:
    """A file's sound as 16 kHz mono float32 (*audio*), and how many damaged
    bits of it were skipped (*damaged*): the transcript then says so."""
    audio: np.ndarray
    damaged: int = 0


def decode(path) -> Sound:
    """The file's sound. Raises NoSound for a file PyAV can't open or one
    with no sound in it."""
    try:
        audio, damaged = _decode_with_av(path)
    except Exception as e:
        raise NoSound(tr("TuxTalk couldn't read the sound in this file ({error})").format(
            error=e)) from e
    if audio is None or len(audio) == 0:
        raise NoSound(tr("This file has no sound in it."))
    if damaged:
        logger.warning(f"Skipped {damaged} damaged bits of the file's sound")
    return Sound(np.asarray(audio, dtype=np.float32), damaged)


def _decode_with_av(path):
    """(the first sound track of *path* as 16 kHz mono float32, read with
    PyAV; how many packets were skipped). Not faster-whisper's decode_audio:
    it passes av.open() an option PyAV 19 removed (metadata_errors), so with
    a current PyAV it can't read any file. A packet that won't decode is
    skipped and counted, and its time kept as silence: dropped, every
    subtitle after it came that much too early."""
    import av
    resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    chunks, damaged = [], 0
    last_end = None         # where the last good frame ended, in seconds
    lost = None             # the damaged packets' length since, in seconds, when known

    def add(frames):
        for frame in frames:
            chunks.append(frame.to_ndarray().reshape(-1))

    with av.open(path, mode="r") as container:
        if not container.streams.audio:
            return np.zeros(0, dtype=np.float32), 0
        # Packet by packet: container.decode() is a generator, and the first
        # frame that won't decode ends it, with the rest of the file unread.
        for packet in container.demux(container.streams.audio[0]):
            try:
                frames = packet.decode()
            except av.error.InvalidDataError:
                damaged += 1
                lost = (lost or 0.0) + _length(packet)
                continue
            for frame in frames:
                if lost is not None:
                    chunks.append(_silence_since(last_end, frame, lost))
                    lost = None
                if frame.time is not None:
                    last_end = frame.time + frame.samples / frame.sample_rate
                add(resampler.resample(frame))
        add(resampler.resample(None))       # what the resampler still holds
    if not chunks:
        return np.zeros(0, dtype=np.float32), damaged
    return np.concatenate(chunks).astype(np.float32) / 32768.0, damaged


# The longest damaged stretch filled with silence where the packets don't
# say how long they were: a time past it is the damage itself (a day's jump
# asked for gigabytes of silence).
MAX_DAMAGED_S = 600.0


def _length(packet) -> float:
    """How long *packet* plays, in seconds; MAX_DAMAGED_S where it doesn't say."""
    duration, time_base = getattr(packet, "duration", None), getattr(packet, "time_base", None)
    return float(duration * time_base) if duration and time_base else MAX_DAMAGED_S


def _silence_since(last_end, frame, lost: float):
    """The silence that stands in for the damaged sound between *last_end*
    (seconds) and *frame*'s start, as 16 kHz samples; none where the file
    gives no times, or a gap longer than the damaged packets, *lost*
    seconds of them, could have been (a second's margin)."""
    if last_end is None or frame.time is None or frame.time <= last_end:
        return np.zeros(0, dtype=np.int16)
    gap = frame.time - last_end
    if gap > min(lost, MAX_DAMAGED_S) + 1:
        logger.warning(f"A damaged bit of the file says it skips {gap:.0f} s; none added")
        return np.zeros(0, dtype=np.int16)
    return np.zeros(int(round(gap * SAMPLE_RATE)), dtype=np.int16)


# --- the engine ---------------------------------------------------------------------------

class FileEngine:
    """The user's model, loaded for a file: .text(audio) -> what was said.

    *describe* is what the window shows, like "Parakeet on the graphics card";
    *on_processor* what it shows instead while a model that can move between
    the two is on the processor (ParakeetGpuModel)."""

    def __init__(self, model, kind, describe, language=None, limit_to=(), words=(),
                 languages=(), on_processor=None):
        self.model, self.kind = model, kind
        self._describe, self._on_processor = describe, on_processor
        self._steer(language, limit_to, words, languages)

    @property
    def describe(self):
        """What the window shows the model runs as, now."""
        if self._on_processor and self.model.on_processor:
            return self._on_processor
        return self._describe

    def _steer(self, language, limit_to, words, languages):
        self.language, self.limit_to, self.words = language, tuple(limit_to), list(words)
        self.languages = tuple(languages)      # those the file may be in (Parakeet's alphabets)

    def text(self, audio):
        """The text of one piece of the file, from whichever engine is loaded,
        with the user's words steered and spelled as dictation does; from
        Whisper, Heard (language_limit), with the language it heard."""
        heard = None
        if self.kind == "parakeet":
            from tuxtalk.engines.parakeet_engine import keep_to, steer
            steer(self.model, self.words)       # as dictation does (engine._transcribe_parakeet)
            keep_to(self.model, self.languages)
            text = self.model.recognize(audio)
        elif self.kind == "vulkan":
            text = self.model.transcribe(audio, self.language, timeout=600,
                                         prompt=word_spelling.prompt(self.words) or None,
                                         limit_to=self.limit_to)
            heard = text.language
        else:
            from tuxtalk.service.engine import REPETITION_GUARD
            options = dict(beam_size=5, vad_filter=False, **REPETITION_GUARD,
                           hotwords=word_spelling.prompt(self.words))
            segments, info = language_limit.whisper_held_to(
                self.model.transcribe, audio, self.language, self.limit_to, **options)
            text, heard = " ".join(s.text.strip() for s in segments), info.language
        text = " ".join((text or "").split())
        if self.words:
            text = word_spelling.fix_spelling(text, self.words)
        return language_limit.Heard(text, heard) if heard else text

    def follow(self, cfg):
        """The languages and Your Words as *cfg* has them now: they can change
        between two files, and neither needs the model loaded again."""
        self._steer(**_steering(cfg))

    def close(self):
        close = getattr(self.model, "close", None)
        if close:
            try:
                close()
            except Exception as e:      # closing is the last thing it does: nothing to undo
                logger.info(f"Couldn't close the file engine cleanly: {e}")


def engine_settings(cfg):
    """The settings load_engine loads a model by; when any of them changes,
    the engine has to be loaded again. What only steers it is followed
    without that (FileEngine.follow)."""
    return cfg.model, (cfg.device or "cpu").lower(), cfg.graphics_card


def _steering(cfg):
    """What steers a loaded engine by *cfg*: the language picked, the
    auto-detect list, the languages a file may be in, which follow the
    usual language too (language_limit.possible_languages; Parakeet holds
    back other alphabets), and Your Words."""
    language, limit_to = language_limit.language_and_limit(
        cfg.language, language_limit.parse(getattr(cfg, "auto_languages", "")))
    return dict(language=language, limit_to=limit_to, words=custom_words.load(),
                languages=language_limit.possible_languages(cfg, cfg.language))


def load_engine(cfg):
    """The model *cfg* dictates with, loaded for files. Graphics first when
    that's the device, the processor when the graphics chip can't be used.
    Raises NotDownloaded when the model isn't on this computer."""
    from tuxtalk.engines.model_helper import is_model_cached_fast, whisper_model
    from tuxtalk.engines.parakeet_engine import load_parakeet_model
    from tuxtalk.engines.recommend import model_title

    name, device = cfg.model, (cfg.device or "cpu").lower()
    parakeet = is_parakeet(name)
    title = model_title(name)
    common = _steering(cfg)

    on_card = tr("{model} on the graphics card").format(model=title)
    on_processor = tr("{model} on the processor").format(model=title)
    gpu_failed = False
    if device == "vulkan" and whisper_vulkan.is_installed(name):
        gpu_failed = True       # until it starts
        try:
            index = whisper_vulkan.find_device(cfg.graphics_card)
            if index is not None:
                if parakeet:
                    from tuxtalk.engines.parakeet_gpu import ParakeetGpuModel
                    model = ParakeetGpuModel(index)
                    return FileEngine(model, "parakeet", on_card, on_processor=on_processor,
                                      **common)
                model = whisper_vulkan.VulkanWhisperModel(name, index)
                return FileEngine(model, "vulkan", on_card, **common)
        except Exception as e:
            logger.warning(f"File transcription: graphics card not used ({e}); using the processor")
    # The graphics copy is there but wouldn't start: say that, not "not downloaded".
    missing = (tr("{model} couldn't start on the graphics card, and its processor copy isn't "
                  "downloaded.") if gpu_failed else tr("{model} isn't downloaded yet.")).format(
        model=title)

    if parakeet:
        try:
            return FileEngine(load_parakeet_model(), "parakeet", on_processor, **common)
        except FileNotFoundError as e:
            raise NotDownloaded(missing) from e

    if not is_model_cached_fast(name):
        raise NotDownloaded(missing)
    if device == "cuda":
        try:
            from tuxtalk.engines.cuda_helper import has_cuda_libraries
            if has_cuda_libraries():
                from tuxtalk.engines.cuda_preload import cuda_index
                model = whisper_model(name, device="cuda", compute_type="float16",
                                      device_index=cuda_index(cfg.graphics_card),
                                      local_files_only=True)
                return FileEngine(model, "whisper", on_card + " (CUDA)", **common)
        except Exception as e:
            logger.warning(f"File transcription: CUDA not used ({e}); using the processor")
    model = whisper_model(name, device="cpu", compute_type="int8", local_files_only=True)
    return FileEngine(model, "whisper", on_processor, **common)


# --- transcribing ---------------------------------------------------------------------------

# Near silence: no 50 ms of the piece louder than about -50 dBFS. A faint
# voice is well above it; a recorder's hiss in a pause is below it.
SILENT_RMS = 0.003


def is_silent(chunk, sample_rate=SAMPLE_RATE):
    """Whether nothing in *chunk* is louder than near silence.

    Not silence.has_no_speech, which is built for dictation: it judges talk
    against the recording's own background, and a quiet lecture 6 dB over
    the room's hum would count as nobody talking."""
    frame = sample_rate // 20
    frames = len(chunk) // frame
    if frames == 0:
        return float(np.sqrt(np.mean(np.square(chunk)))) < SILENT_RMS if len(chunk) else True
    rms = np.sqrt(np.square(chunk[:frames * frame].reshape(frames, frame)).mean(axis=1))
    return float(rms.max()) < SILENT_RMS


class StoppedPartway(Exception):
    """The engine failed on a piece of the file: *pieces*, those done before
    it, are kept for the user, an hour's work perhaps."""

    def __init__(self, error, pieces):
        super().__init__(str(error))
        self.pieces = pieces


def transcribe(audio, engine, progress=None, cancelled=None):
    """The pieces of *audio* with what was said in each; pieces nobody
    talked in are left out. *progress(done_seconds, total_seconds)* is called
    after each piece; *cancelled()* returning True stops early, with the
    pieces done so far. An engine that fails after some pieces raises
    StoppedPartway with them; before any, its own error."""
    total = len(audio) / SAMPLE_RATE
    pieces = []
    for start, end in cut_points(audio, SAMPLE_RATE, MIN_PIECE_S, MAX_PIECE_S):
        if cancelled and cancelled():
            break
        chunk = audio[start:end]
        if not is_silent(chunk):
            try:
                text = engine.text(chunk)
            except Exception as e:
                if not pieces:
                    raise
                raise StoppedPartway(e, pieces) from e
            if text:
                pieces.append(Piece(start / SAMPLE_RATE, end / SAMPLE_RATE, text))
        if progress:
            progress(end / SAMPLE_RATE, total)
    return pieces


# --- writing it out -------------------------------------------------------------------------

def clock(seconds, srt=False):
    """1:05, 1:02:05, or SRT's 00:01:05,000."""
    ms = int(round(seconds * 1000))
    h, rest = divmod(ms, 3_600_000)
    m, rest = divmod(rest, 60_000)
    s, ms = divmod(rest, 1000)
    if srt:
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


_SENTENCE_END = re.compile(r"[.!?…。！？]['\")\]]*$")


def cleaned(pieces, languages=frozenset()):
    """The pieces with um, uh and repeated words taken out (text/cleanup.py's
    rules, no AI), for "Remove ums and repeats"; in a language where "um" is
    a word, a plain "um" stays. Each piece is cleaned in the language
    Whisper heard it in, else in *languages*: one German piece in an English
    file keeps its "um", and the English ones lose theirs. The pieces
    themselves stay as heard. A piece that's left empty is dropped.

    The cleanup capitalizes what it leaves at the start ("uh, the" ->
    "The"); in a piece that carries on a sentence from the one before, the
    word keeps the case it was heard with."""
    from tuxtalk.text.cleanup import clean_fillers_and_repeats
    from tuxtalk.engines.language_limit import heard_in
    out, carries = [], False
    for piece in pieces:
        text = clean_fillers_and_repeats(piece.text, heard_in([piece.text]) or languages)
        if text and carries:
            first = re.match(r"\w+", text)
            heard = first and re.search(rf"\b{re.escape(first.group())}\b", piece.text, re.I)
            if heard:
                text = heard.group() + text[first.end():]
        carries = not _SENTENCE_END.search(piece.text)
        if text:
            out.append(Piece(piece.start, piece.end, text))
    return out


def to_text(pieces, times=False):
    """The pieces as paragraphs. A piece that ends a sentence ends its
    paragraph; one cut mid-sentence carries on into the next. *times* starts
    each paragraph with where it is in the file, "[1:05]"."""
    paragraphs, current, began = [], [], 0.0
    for piece in pieces:
        if not current:
            began = piece.start
        current.append(piece.text)
        if _SENTENCE_END.search(piece.text):
            paragraphs.append((began, " ".join(current)))
            current = []
    if current:
        paragraphs.append((began, " ".join(current)))
    return "\n\n".join(f"[{clock(t)}] {p}" if times else p for t, p in paragraphs)


MAX_CUE_CHARS = 84      # two subtitle lines of 42, the usual limit
# Chinese and Japanese have no spaces and carry more in each character: two
# lines of 16 is the common limit there.
MAX_CUE_CHARS_UNSPACED = 32


def _cue_texts(text):
    """*text* in subtitle-sized parts: by sentence, and a long sentence in
    even parts, each cut at the comma or space nearest its share, so no
    single word is left on its own. Text written without spaces (Chinese,
    Japanese) is cut after its own commas, or anywhere near the share."""
    parts = []
    for sentence in re.split(r"(?<=[.!?…])\s+|(?<=[。！？])\s*", text):
        sentence = sentence.strip()
        spaced = " " in sentence
        limit = MAX_CUE_CHARS if spaced else MAX_CUE_CHARS_UNSPACED
        count = -(-len(sentence) // limit)
        while count > 1:
            target = len(sentence) // count
            # Once the last space is used up (an English word in Chinese
            # text), the rest is cut like unspaced text.
            places = [i for i, ch in enumerate(sentence) if ch == " "] if spaced else []
            places = places or list(range(1, len(sentence)))
            if not places:          # one character left: nothing to cut
                break
            # A comma close to the share is the better place to cut.
            cut = min(places, key=lambda i: abs(i - target)
                      - (8 if sentence[i - 1] in ",;、，；" else 0))
            parts.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
            count -= 1
        if sentence:
            parts.append(sentence)
    return parts


def to_srt(pieces):
    """The pieces as SRT subtitles. Each piece's time is shared among its
    sentences by their length: the engines don't time single words, so a
    cue can be off by a second or two, but never strays outside its piece."""
    cues = []
    for piece in pieces:
        parts = _cue_texts(piece.text)
        weights = [len(p) + 10 for p in parts]
        at, span = piece.start, piece.end - piece.start
        for part, weight in zip(parts, weights):
            length = span * weight / sum(weights)
            cues.append((at, at + length, part))
            at += length
    return "".join(f"{i}\n{clock(a, srt=True)} --> {clock(b, srt=True)}\n{t}\n\n"
                   for i, (a, b, t) in enumerate(cues, 1))
