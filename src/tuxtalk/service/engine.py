"""The dictation service's speech model: loading it (build), falling back
to another one when it can't be, resting it for Power Saving and waking it
again, and turning a recording into text (transcribe) on the processor,
CUDA or the graphics card through Vulkan.

Every engine takes 16 kHz mono (SAMPLE_RATE); recordings are resampled to
it."""
import sys
import threading
import time

from tuxtalk.engines import cuda_helper, language_limit, whisper_vulkan
from tuxtalk.service import gtk_loop, tray_link
from tuxtalk.audio import silence
from tuxtalk.text import hallucinations, word_spelling
from tuxtalk.service import live_settings as live
from tuxtalk.ui import notify as notify_module
from tuxtalk.config import Settings, load_config
from tuxtalk.i18n import tr
from tuxtalk.settings_schema import VALID_MODELS
from tuxtalk.logger import is_quiet, setup_logger
# Its is_parakeet asks of a model's name; this module's asks of the model loaded.
from tuxtalk.engines.parakeet_engine import ParakeetModel, keep_to, steer
from tuxtalk.engines.parakeet_name import PARAKEET_MODEL, is_parakeet as selects_parakeet
from tuxtalk.engines.parakeet_gpu import ParakeetGpuModel

logger = setup_logger(__name__)

# --- Runtime state ---
SAMPLE_RATE = 16000

# The loaded speech model, built by main(). None until then, and while Power
# Saving rests it (rest) until the next dictation loads it (wake).
model = None
# The settings main() built it from, after guard_large_v3_without_cuda and
# build_or_exit's fallback changed them: what wake loads again, rather than
# the model the settings file names.
built_from = None
# The last wake failed: only the next recording's start tries again.
_wake_failed = False

_model_lock = threading.Lock()


def _strip_hallucinations(text: str, no_speech_prob: float = 0.0) -> str:
    """hallucinations.strip, logged the way transcripts are (live.loggable)."""
    stripped = hallucinations.strip(text, no_speech_prob)
    if stripped != text.strip():
        logger.info(f"Stripped a hallucination (no_speech_prob={no_speech_prob:.2f}): "
                    f"{live.loggable(text)} -> {live.loggable(stripped)}")
    return stripped


def transcribe(audio_f32, language: str | None) -> str | None:
    """Transcribe audio with the loaded engine (Whisper or Parakeet) and
    filter hallucinations: the raw text, or None if no speech was detected.
    Whisper's says the language it heard (language_limit.Heard)."""
    started = time.monotonic()
    engine = wake()
    if engine is None:
        return None
    words_prompt = word_spelling.prompt(live.words)
    # Parakeet has no language setting; the list only holds its alphabets.
    language, limit_to = language_limit.language_and_limit(language, live.auto_languages)
    if isinstance(engine, whisper_vulkan.VulkanWhisperModel):
        return _transcribe_vulkan(engine, audio_f32, language, limit_to, words_prompt, started)
    if isinstance(engine, (ParakeetModel, ParakeetGpuModel)):
        return _transcribe_parakeet(engine, audio_f32, started,
                                    language_limit.possible_languages(live.settings, language))
    return _transcribe_whisper(engine, audio_f32, language, limit_to, words_prompt, started)


def _transcribe_vulkan(engine, audio_f32, language, limit_to, words_prompt, started):
    """transcribe() on whisper.cpp's Vulkan engine."""
    from tuxtalk.text import word_spelling
    raw = engine.transcribe(audio_f32, language, prompt=words_prompt or None,
                            limit_to=limit_to)
    heard = getattr(raw, "language", None)
    logger.info(f"TIMING: Transcription completed in {time.monotonic() - started:.2f}s "
                "(Vulkan GPU)")
    logger.info(f"Raw transcription (Vulkan GPU): {live.loggable(raw)}")
    # whisper.cpp's no-speech score isn't reliable (0.90 on clear speech,
    # 0.00 on silence, see whisper_vulkan.parse_result), so the voice
    # detector's verdict on the recording stands in for it. With nobody
    # talking, a lone "Thanks for watching!" is invented; said aloud, it is kept.
    if word_spelling.is_echo(raw, live.words):
        logger.info("Whisper read your words back with nothing said; dropped")
        return None
    no_speech = 1.0 if silence.has_no_speech(audio_f32, SAMPLE_RATE) else 0.0
    return _heard(_strip_hallucinations(raw, no_speech_prob=no_speech), heard)


def letters_held_back() -> str:
    """What Parakeet on the processor held back from the last dictation, in
    an alphabet none of the user's languages use, when it wrote other
    letters instead (ParakeetModel.recognize); "" otherwise and from every
    other engine. A sign the speech was in that alphabet's language."""
    return getattr(model, "held_back_text", "")


def _heard(raw, language):
    """*raw* as the Heard text of a Whisper dictation in *language*; None for
    nothing heard."""
    from tuxtalk.engines.language_limit import Heard
    return Heard(raw, language) if raw else None


def _transcribe_parakeet(engine, audio_f32, started, languages):
    """transcribe() on Parakeet, on the processor or the graphics chip.

    Parakeet detects the language itself and has no Whisper-style decoding
    options. It has no no-speech score either, yet it does invent a word in
    silence: an F9 tap with nothing said typed "Mm-hmm." So, as for the
    Vulkan engine, a recording with nobody talking counts as no speech, and
    a filler alone is dropped. Your Words steer its decoder (engines/parakeet_bias.py),
    and *languages*, those the dictation may be in, hold it to their
    alphabets (engines/parakeet_alphabets.py).
    """
    steer(engine, live.words)
    keep_to(engine, languages)
    raw = engine.recognize(audio_f32)
    on_card = isinstance(engine, ParakeetGpuModel) and not engine.on_processor
    where = " on GPU" if on_card else ""
    logger.info(f"TIMING: Transcription completed in {time.monotonic() - started:.2f}s "
                f"(Parakeet{where})")
    logger.info(f"Raw transcription (Parakeet): {live.loggable(raw)}")
    no_speech = 1.0 if raw and silence.has_no_speech(audio_f32, SAMPLE_RATE) else 0.0
    return _strip_hallucinations(raw, no_speech_prob=no_speech) or None


# faster-whisper's decoding options for dictation.
# Whisper can get stuck repeating one phrase many times in a row; blocking
# any run of 5 tokens (a few words) from coming back breaks the loop.
# Transcribe a File uses it too: its 30 s pieces are where the loops happen
# most. No repetition_penalty: at 1.1 it made Whisper end a sentence early,
# so the last words of 1 in 10 English and 1 in 5 German test clips
# (FLEURS, 10-15 s each) were never typed.
REPETITION_GUARD = dict(no_repeat_ngram_size=5)

WHISPER_OPTIONS = dict(
    beam_size=5,
    condition_on_previous_text=True,
    temperature=0.0,
    # Word-level timestamps strengthen Whisper's long-form seek logic,
    # preventing dropped words at pause boundaries.
    word_timestamps=True,
    **REPETITION_GUARD,
    # vad_filter is off: Silero VAD trims speech onsets at segment
    # boundaries (especially the start of recordings and after sentence
    # pauses), causing leading words to vanish from raw Whisper output.
    # See: github.com/SYSTRAN/faster-whisper/issues/925. Push-to-talk
    # dictation has little non-speech audio to filter, so it costs next to
    # nothing. hallucination_silence_threshold stays unset for the same
    # reason: it drops real speech after natural 2+ second pauses. Trailing
    # hallucination phrases are handled by _strip_hallucinations().
    vad_filter=False,
)


def _transcribe_whisper(engine, audio_f32, language, limit_to, words_prompt, started):
    """transcribe() on faster-whisper (processor or CUDA). Your Words go in
    as hotwords, which faster-whisper puts in every 30-second window's prompt."""
    options = dict(WHISPER_OPTIONS, hotwords=words_prompt)
    segments, info = language_limit.whisper_held_to(engine.transcribe, audio_f32, language,
                                                    limit_to, **options)
    # A generator: the decoding happens as it is read, so read it before timing.
    seg_list = list(segments)
    transcribe_time = time.monotonic() - started
    logger.info(f"TIMING: Transcription completed in {transcribe_time:.2f}s")
    # Live text's reads (quietly) watch their own time and give up when slow.
    if transcribe_time > 2.0 and not is_quiet():
        logger.warning(f"Transcription took {transcribe_time:.2f}s "
                       "(first run may be slower due to CUDA compilation)")
    raw = " ".join(seg.text for seg in seg_list).strip()
    max_no_speech_prob = max((seg.no_speech_prob for seg in seg_list), default=0.0)
    logger.info(f"Raw transcription (before hallucination filter): {live.loggable(raw)}  "
                f"[no_speech_prob={max_no_speech_prob:.2f}]")
    if word_spelling.is_echo(raw, live.words):
        logger.info("Whisper read your words back with nothing said; dropped")
        return None
    # Strip common Whisper hallucinations like "thank you" from the end
    raw = _strip_hallucinations(raw, no_speech_prob=max_no_speech_prob)
    if raw:
        logger.info(f"Raw transcription (after hallucination filter): {live.loggable(raw)}")
    return _heard(raw, info.language)


def rest(minutes):
    """Power Saving: let go of the speech model, and the processor and
    graphics card time it holds, after *minutes* without dictation. The
    hotkeys keep working; the next dictation loads it again (wake).
    It used to end the service, and F8 then did nothing until dictation was
    turned back on from the menu, which looked like TuxTalk had broken."""
    global model
    with _model_lock:
        resting, model = model, None
    # The Vulkan engine and Parakeet on the graphics card run a helper process.
    close = getattr(resting, "close", None)
    if close is not None:
        close()
    del resting
    import gc
    gc.collect()
    logger.info(f"Power saving: no dictation for {minutes} minute{'s' if minutes != 1 else ''}; "
                "let go of the speech model until the next dictation")


def is_parakeet() -> bool:
    """Whether the speech model loaded is Parakeet, on the processor or the
    graphics card."""
    return isinstance(model, (ParakeetModel, ParakeetGpuModel))


def wake(fresh: bool = False):
    """The speech model, loaded again first if Power Saving let it go, or
    None if it won't load. Called with *fresh* when a recording starts,
    and without before its transcription, which doesn't try again after
    the start's try failed: one dictation, one notice."""
    global model, _wake_failed
    with _model_lock:
        if model is None:
            if _wake_failed and not fresh:
                return None
            logger.info("Power saving: loading the speech model again for this dictation")
            try:
                # Not build_or_exit: its fallback saves another model
                # over the user's choice, which a graphics card that fails
                # once on waking shouldn't do, and its exit would end only
                # this dictation's thread. The next dictation tries again.
                # The model that was running, after the startup checks.
                model = build(built_from or load_config())
            except Exception as e:
                # On a thread of its own when a recording starts: anything
                # not caught here would be lost to the log.
                logger.error(f"Power saving: the speech model wouldn't load again: {e}",
                             exc_info=not isinstance(e, ModelUnavailable))
                _wake_failed = True
                notify_module.notify(tr("The speech model wouldn't load"),
                tr("Choose Restart Service in the TuxTalk menu, or pick a model in Preferences."))
                return None
            _wake_failed = False
            notify_tray()
        return model


class ModelUnavailable(Exception):
    """The speech model is not downloaded and the user cancelled the download,
    or it failed. Nothing to retry: the service cannot run without a model."""


class ModelWontLoad(ModelUnavailable):
    """The speech model is downloaded but won't load. Unlike a missing model,
    choosing it again in Preferences downloads nothing, so the fallback is for
    this run only and the user's choice stays."""


class ModelTooBig(ModelWontLoad):
    """The speech model ran out of memory loading: only a smaller one may fit."""


# Speech models from best quality to fastest. When the chosen model is not
# downloaded, the service falls back to the downloaded model nearest to it here.
_QUALITY_ORDER = ("large-v3", PARAKEET_MODEL, "medium", "small", "base", "tiny")


def guard_large_v3_without_cuda(cfg):
    """large-v3 without CUDA it can use runs as medium.

    Without CUDA, large-v3 would run on the processor, far too slowly to use.
    This keeps the service usable for someone who set up large-v3 with CUDA
    and later lost the libraries (a fresh profile, a cleaned data folder), or
    whose speech library was built without CUDA (a distro's own build). It
    uses the same checks as Preferences' cuda_ready, which accepts a
    system-wide CUDA install, so a model Preferences offers is never swapped
    here. It applies to every device but Vulkan: large-v3 runs there without
    any CUDA library, and Vulkan has its own fallback, which tells the user.
    """
    if cfg.model != "large-v3" or str(cfg.device).lower() == "vulkan":
        return
    try:
        if not cuda_helper.ctranslate2_has_cuda():
            why = ("the speech library has no CUDA",
                   tr("Large-v3 needs CUDA, which the speech library installed here can't "
                      "use. With a graphics card, pick Vulkan as the Device in Preferences → "
                      "Dictation → Change model or device to use Large-v3."))
        elif not cuda_helper.has_cuda_libraries():
            why = ("CUDA libraries not found",
                   tr("Large-v3 needs the CUDA files, which aren't installed. Pick CUDA as "
                      "the Device in Preferences → Dictation → Change model or device to "
                      "download them and use Large-v3 again."))
        else:
            return
        logger.warning(f"large-v3 selected but {why[0]}; falling back to 'medium' "
                       "to prevent a non-functional state.")
        cfg.model = "medium"
        notify_module.notify(tr("Using Medium instead of Large-v3"), why[1])
    except Exception as e:
        # The model's own load reports a real problem with CUDA.
        logger.info(f"Could not check large-v3's CUDA files: {e}")


def _pick_fallback_model(wanted, downloaded, has_cuda, smaller=False):
    """The downloaded model closest in quality to *wanted*, or None.

    Ties go to the faster model. large-v3 is skipped unless it would run on
    CUDA (*has_cuda*): on the processor it is too slow to use. With
    *smaller* (*wanted* ran out of memory), only one below it in the order:
    a bigger one wouldn't fit either.
    """
    rank = {m: i for i, m in enumerate(_QUALITY_ORDER)}
    target = rank.get(wanted, rank["small"])
    options = [m for m in downloaded
               if m in rank and m != wanted and (m != "large-v3" or has_cuda)
               and (not smaller or rank[m] > target)]
    if not options:
        return None
    return min(options, key=lambda m: (abs(rank[m] - target), -rank[m]))


def _large_v3_runs_fast(settings: Settings) -> bool:
    """Whether large-v3 would run on the graphics card for *settings*: on
    Vulkan with its Vulkan download, else on CUDA. CUDA's files alone don't
    do: not when the speech library was built without CUDA (as
    guard_large_v3_without_cuda says), nor on the processor."""
    device = str(settings.device).lower()
    try:
        if device == "vulkan":
            return whisper_vulkan.is_installed("large-v3")
        return (device != "cpu" and cuda_helper.has_cuda_libraries()
                and cuda_helper.ctranslate2_has_cuda())
    except Exception as e:
        logger.info(f"Could not check what large-v3 would run on: {e}")
        return False


def build_or_exit(settings: Settings):
    """build, falling back to an already-downloaded model when the chosen
    one is not downloaded (the user cancelled, or the download failed).

    Cancelling usually means "not now", not "turn dictation off", so dictation
    carries on with the nearest model already on disk. The switch is saved, so
    every menu shows the model actually running, and the user is told. Only
    with no model downloaded at all does the service stop.

    A model that is downloaded but won't load (ModelWontLoad) gets the same
    fallback for this run only: saving it would replace the user's choice at
    every start, since choosing the model again downloads nothing.
    """
    try:
        return build(settings)
    except ModelUnavailable as e:
        from tuxtalk.engines.model_helper import is_model_cached_fast
        from tuxtalk.engines.recommend import model_title
        wanted = settings.model
        downloaded = [m for m in VALID_MODELS if is_model_cached_fast(m)]
        fallback = _pick_fallback_model(wanted, downloaded, _large_v3_runs_fast(settings),
                                        smaller=isinstance(e, ModelTooBig))
        if fallback is None:
            logger.warning(f"Dictation service stopping: {e}, and no other model is downloaded")
            print(f"{e}. Choose a model in Preferences to start dictating.", file=sys.stderr)
            sys.exit(1)

        logger.warning(f"{e}; falling back to the downloaded {fallback} model")
        settings.model = fallback      # the D-Bus menus read this same object
        try:
            model = build(settings)
        except ModelUnavailable:
            logger.warning(f"Dictation service stopping: fallback {fallback} could not load either")
            sys.exit(1)
        if isinstance(e, ModelWontLoad):
            notify_module.notify(
                tr("Using {model} for now").format(model=model_title(fallback)),
                tr("{model} is downloaded but wouldn't load. TuxTalk tries it again the next "
                   "time dictation starts.").format(model=model_title(wanted)))
            return model
        try:
            from tuxtalk.config import save_changes
            save_changes(model=fallback)
        except Exception as save_error:
            logger.warning(f"Could not save the fallback model to settings: {save_error}")
        notify_module.notify(
            tr("Using {model} for now").format(model=model_title(fallback)),
            tr("{model} wasn't downloaded. You can choose it again in Preferences.").format(
                model=model_title(wanted)))
        return model


def _build_vulkan_model(settings: Settings):
    """The Vulkan graphics engine for settings.model, or None to use the
    processor instead (with the reason logged and the user told). Never stops
    dictation: anything missing or broken falls back to the CPU."""
    reason, model = None, None
    if not whisper_vulkan.is_installed(settings.model):
        reason = "its download isn't there"
    else:
        try:
            device_index = whisper_vulkan.find_device(settings.graphics_card)
            if device_index is None:
                reason = "no graphics chip was found"
            else:
                model = whisper_vulkan.VulkanWhisperModel(settings.model, device_index)
        except Exception as e:      # any failure here falls back to the processor
            logger.warning(f"The graphics engine failed to start: {e}")
            reason = "the graphics engine failed to start"
    if model is not None:
        logger.info(f"Model loaded: {settings.model} on vulkan device {device_index}")
        _record_engine(settings.model, "vulkan")
        whisper_vulkan.update_in_background()
        return model
    logger.warning(f"Vulkan GPU not used for {settings.model}: {reason}; using the processor")
    notify_module.notify(tr("Couldn't use the graphics card"),
                tr("TuxTalk is using the processor for now. Choose the device again in "
                   "Preferences to set it up."))
    return None


def _build_parakeet_gpu_model(settings: Settings):
    """Parakeet through the Vulkan engine (engines/parakeet_gpu.py): on the
    graphics chip, or in its helper on the processor when the chip can't be
    used now. None to use the processor's own Parakeet instead.

    Without its graphics files that's quiet: a setup with Vulkan as the device
    and Parakeet as the model can predate those files, and shouldn't get a
    warning at every start. Choosing Vulkan again in Preferences sets it up.
    A real failure is reported."""
    from tuxtalk.engines import parakeet_gpu
    if not whisper_vulkan.is_installed(PARAKEET_MODEL):
        logger.info("Parakeet's graphics files aren't downloaded; Parakeet runs on the processor")
        return None
    reason, model = None, None
    try:
        device_index = whisper_vulkan.find_device(settings.graphics_card)
        if device_index is None:
            reason = "no graphics chip was found"
        else:
            model = parakeet_gpu.ParakeetGpuModel(device_index, on_fallback=processor_took_over,
                                                  on_return=card_took_back)
    except Exception as e:          # any failure here falls back to the processor
        logger.warning(f"Parakeet's graphics helper failed to start: {e}")
        reason = "the graphics helper failed to start"
    if model is not None:
        where = "cpu" if model.on_processor else "vulkan"
        logger.info(f"Model loaded: {PARAKEET_MODEL} on {where} (graphics chip {device_index})")
        # Not again when Power Saving loads it for a card that's still full.
        if model.on_processor and running() != (PARAKEET_MODEL, "cpu"):
            _say_processor_for_now()
        _record_engine(PARAKEET_MODEL, where)
        whisper_vulkan.update_in_background()
        return model
    logger.warning(f"Vulkan GPU not used for Parakeet: {reason}; using the processor")
    notify_module.notify(tr("Couldn't run Parakeet on the graphics card"),
                tr("TuxTalk is using the processor for now. Choose the device again in "
                   "Preferences to set it up."))
    return None


# What the service really loaded, as (model, device) with device "cpu", "cuda" or
# "vulkan". It can differ from the settings: Vulkan or CUDA falls back to the
# processor, Parakeet can't use CUDA, a missing model is swapped for one that's
# downloaded. The tray and the GNOME menu show this rather than the settings,
# which could say "GPU (Vulkan)" while the processor does the work.
_running_engine = None

def _record_engine(model, device):
    """Remember what was really loaded (see _running_engine)."""
    global _running_engine
    _running_engine = (str(model), str(device).lower())


def running():
    """What runs, as (model, device), or None before a model was loaded
    (see _running_engine)."""
    return _running_engine


def processor_took_over():
    """The model moved to the processor partway through the session
    (Parakeet after the graphics chip failed twice): the menus and live
    text go by what really runs, and the user is told. That's done on a
    thread of its own: the tray's D-Bus call can take over a second, and the
    dictation that found the fallback is waiting to be typed."""
    if _running_engine is None or _running_engine[1] == "cpu":
        return
    _record_engine(_running_engine[0], "cpu")

    def tell():
        notify_tray()
        _say_processor_for_now()
    threading.Thread(target=tell, name="tell-tray-processor", daemon=True).start()


def card_took_back():
    """Parakeet is on the graphics card again: the menus and live text follow.
    The tray is told on a thread of its own, as a dictation can be the one
    to find the card working."""
    if _running_engine is not None and _running_engine[1] == "cpu":
        _record_engine(_running_engine[0], "vulkan")
        threading.Thread(target=notify_tray, name="tell-tray-card", daemon=True).start()


def _say_processor_for_now():
    notify_module.notify(tr("Couldn't use the graphics card"),
                         tr("TuxTalk is using the processor for now, and tries the graphics "
                            "card again by itself."))


def on_graphics_card() -> bool:
    """Whether a model is loaded, not resting (Power Saving), and runs on a
    graphics card now (see _running_engine)."""
    return model is not None and _running_engine is not None and _running_engine[1] != "cpu"


def notify_tray():
    """Tell the tray what's really running (see _running_engine)."""
    if _running_engine is None:
        return
    tray_link.call("NotifyRunningEngine", *_running_engine,
                   what="tell the tray which engine is running")


def build(settings: Settings):
    """Load the speech model on the configured device, falling back to the
    processor when the graphics card can't be used."""
    from tuxtalk.engines.model_helper import (BrokenModelFiles, download_model_with_progress,
                                              out_of_memory)

    if settings.device.lower() == "vulkan":
        build_on_gpu = (_build_parakeet_gpu_model if selects_parakeet(settings.model)
                        else _build_vulkan_model)
        vulkan_model = build_on_gpu(settings)
        if vulkan_model is not None:
            return vulkan_model
        # Fall through to the processor for this run only. settings.device is
        # left alone: a missing download or a driver hiccup is fixed from
        # Preferences, and saving "cpu" would quietly undo the user's choice.
        settings = Settings(**{**vars(settings), "device": "cpu"})
    settings = _without_missing_cuda(settings)

    # Parakeet gets here only on the processor (the graphics route returned
    # above), whatever the saved device says.
    on_cuda = settings.device.lower() == "cuda" and not selects_parakeet(settings.model)
    where = "cuda" if on_cuda else "cpu"
    try:
        model = download_model_with_progress(
            settings.model,
            device=where,
            compute_type="float16" if on_cuda else "int8",
            dialogs=gtk_loop.here(),
            device_index=_cuda_card(settings) if on_cuda else 0,
        )
        if model is None:
            raise ModelUnavailable(
                f"The {settings.model} model was not downloaded (cancelled or failed)")
        logger.info(f"Model loaded: {settings.model} on {where}")
        _record_engine(settings.model, where)
        return model
    except BrokenModelFiles as e:
        raise ModelWontLoad(str(e)) from e
    except ModelUnavailable:
        # Never "fall back to CPU" here. That fallback exists for a CUDA load
        # failure; treating a cancel as one would re-run the download without
        # asking and ignore the user's Cancel.
        raise
    except Exception as e:
        if on_cuda:
            return _cpu_fallback_after_cuda(settings, e)
        logger.error(f"Model loading failed: {e}")
        if out_of_memory(e):
            # The files are fine (nothing is downloaded again); a smaller
            # model may fit, for this run (build_or_exit).
            raise ModelTooBig(f"{settings.model} ran out of memory loading: {e}") from e
        raise


def _cuda_card(settings):
    """CUDA's number for the card picked in Preferences (graphics_cards)."""
    from tuxtalk.engines import cuda_preload
    index = cuda_preload.cuda_index(settings.graphics_card)
    if settings.graphics_card:
        logger.info(f"Graphics card picked: {settings.graphics_card}, CUDA card {index}")
    return index


def _without_missing_cuda(settings):
    """*settings*, on the processor for this run when they ask for CUDA but
    its files are missing. The model would load "on cuda" without them, then
    every dictation would fail inside the speech library (libcublas.so.12 not
    found), after the load-time fallback. The setting stays: downloading CUDA
    again in Preferences fixes it. A speech library built without CUDA (a
    distro's own) goes to the processor too, without a word: loading it on
    CUDA would fail and then send the user to a Preferences that lists none."""
    if settings.device.lower() != "cuda" or selects_parakeet(settings.model):
        return settings
    if not cuda_helper.ctranslate2_has_cuda():
        logger.info("Device is CUDA but the speech library here has no CUDA; using the processor")
        return Settings(**{**vars(settings), "device": "cpu"})
    if cuda_helper.has_cuda_libraries():
        return settings
    logger.warning("Device is CUDA but the CUDA libraries are missing; using the processor")
    notify_module.notify(tr("The CUDA files are missing"),
                         tr("TuxTalk is using the processor for now. Pick CUDA as the "
                            "Device in Preferences → Dictation → Change model or device to "
                            "download them again."))
    return Settings(**{**vars(settings), "device": "cpu"})


def _card_tried(settings):
    """The picked card's name when CUDA was really pointed at it at start
    (cuda_preload.picked_card), else "": a saved card that wasn't there, or
    that CUDA can't use, mustn't be named as the one that failed."""
    from tuxtalk.engines import cuda_preload
    tried = cuda_preload.picked_card
    if settings.graphics_card and tried and tried[0] == settings.graphics_card:
        return settings.graphics_card
    return ""


def _card_out_of_memory(error) -> bool:
    """Whether CUDA said the card's memory ran out: "CUDA failed with error
    out of memory", CUDA_ERROR_OUT_OF_MEMORY, cuBLAS's ALLOC_FAILED. Not the
    computer's own memory (MemoryError, std::bad_alloc, "host" or "CPU"
    memory), nor a library that couldn't be loaded ("cannot allocate memory
    in static TLS block"): freeing the card wouldn't help those."""
    text = str(error).lower()
    if isinstance(error, MemoryError) or "host" in text or "cpu" in text:
        return False
    return ("out of memory" in text or "out_of_memory" in text or "alloc_failed" in text
            or ("cuda" in text and "failed to allocate" in text))


def _cuda_failed_notice(picked_card, card_full):
    """The title and text saying CUDA wasn't used. With *card_full* (the
    card out of memory) CUDA is tried again the next time the model loads,
    so the way back is to free the card and restart, or a smaller model when
    nothing else uses it; after any other failure the device is chosen
    again. A picked card is named: another card or Automatic may work where
    it didn't."""
    if card_full:
        title = (tr("{card} is out of memory").format(card=picked_card) if picked_card
                 else tr("The NVIDIA graphics card is out of memory"))
        return (title,
                tr("TuxTalk is using the processor for now. Close what else uses the card "
                   "(a game, another AI model), then choose Restart Service in the TuxTalk menu. "
                   "If nothing else uses it, pick a smaller model in Preferences."))
    if not picked_card:
        return (tr("Couldn't use the NVIDIA graphics card"),
                tr("TuxTalk switched to the processor. Choose the device again in "
                   "Preferences to try the graphics card."))
    return (tr("Couldn't use {card}").format(card=picked_card),
            tr("TuxTalk switched to the processor. Choose the device again in Preferences, "
               "with another graphics card or Automatic."))


def _cpu_fallback_after_cuda(settings, error):
    """The model on the processor after loading it on CUDA failed with
    *error*, and the user told why. A card out of memory may be free later
    (a game, another model held it), so the saved device stays and the next
    load tries the card again; any other failure would come back at every
    start, so the processor is saved. Out of memory on the processor too,
    the model won't load at all (ModelTooBig): build_or_exit tries a
    smaller one."""
    from tuxtalk.engines.model_helper import (BrokenModelFiles, download_model_with_progress,
                                              out_of_memory)
    was_running = _running_engine
    logger.error(f"CUDA error: {type(error).__name__}: {error}; falling back to the processor")
    logger.debug("CUDA traceback:", exc_info=error)
    try:
        # No confirmation: the user already chose this model, and a surprise
        # dialog in a background process would block silently and hang the
        # service.
        model = download_model_with_progress(
            settings.model,
            device="cpu",
            compute_type="int8",
            show_confirmation=False,
            dialogs=gtk_loop.here(),
        )
    except BrokenModelFiles as cpu_e:
        raise ModelWontLoad(str(cpu_e)) from cpu_e
    except Exception as cpu_e:
        logger.error(f"CPU fallback failed: {cpu_e}")
        if out_of_memory(cpu_e):
            raise ModelTooBig(f"{settings.model} ran out of memory loading: {cpu_e}") from cpu_e
        raise
    if model is None:
        logger.error("CPU fallback failed: the model was not downloaded")
        raise ModelUnavailable(
            f"The {settings.model} model was not downloaded (cancelled or failed)")
    logger.info("Model loaded on CPU (fallback from CUDA)")
    _record_engine(settings.model, "cpu")
    card_full = _card_out_of_memory(error)
    # Power Saving loads the model again after each rest: a card still full
    # was said already, when the processor took over the last time.
    if not (card_full and was_running == (settings.model, "cpu")):
        notify_module.notify(*_cuda_failed_notice(_card_tried(settings), card_full))
    if card_full:
        logger.info("The graphics card was out of memory; CUDA is tried again at the next load")
    else:
        _save_the_processor()
    return model


def _save_the_processor():
    """Saves device = cpu after a CUDA failure that isn't the card's memory
    running out, so each start doesn't try the card again, fail and say so."""
    try:
        from tuxtalk.config import save_changes
        if load_config().device == "cuda":
            save_changes(device="cpu")
            logger.info("Updated config: device=cpu (CUDA failed to load)")
    except Exception as e:
        logger.warning(f"Could not persist device=cpu after CUDA fallback: {e}")
