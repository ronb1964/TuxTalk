"""Loading the speech models (Whisper and Parakeet), and the windows that
download one first (the fetching itself is model_download's)."""
import os

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk
from . import download_utils
from .message_box import show_message
from .hub_pins import revision as _revision
from .i18n import tr
from .logger import setup_logger
from .model_download import (
    ESSENTIAL_MODEL_FILES, MODEL_REPOS, PREPROCESSOR_FILE, VOCABULARY_FILES,
    make_model_download_func,
)
from . import recommend
from .recommend import model_title
from .processor_cores import physical_cores
from .parakeet_engine import (
    PARAKEET_MODEL, cached_model_dir as _parakeet_cached_dir,
    is_parakeet, load_parakeet_model,
)

logger = setup_logger(__name__)

def load_model(model_name, device="cpu", compute_type="int8", device_index=0):
    """Load an already-downloaded model, Whisper or Parakeet.

    Parakeet loads here only for the processor (on the graphics card it is
    parakeet_gpu's), so *device*, *compute_type* and *device_index* (which
    CUDA card, cuda_preload.cuda_index) only apply to Whisper.
    """
    if is_parakeet(model_name):
        return load_parakeet_model()
    return whisper_model(model_name, device=device, compute_type=compute_type,
                         device_index=device_index)


def whisper_model(model_name, **options):
    """faster-whisper's WhisperModel for *model_name*, from the commit
    TuxTalk downloads it at (hub_pins), with *options*. On the processor it
    runs a thread per core (processor_cores)."""
    from faster_whisper import WhisperModel
    options.setdefault("cpu_threads", physical_cores())
    return WhisperModel(model_name, revision=_revision(MODEL_REPOS.get(model_name)), **options)


# What each model really downloads for the processor (and CUDA), in decimal
# MB as Hugging Face lists it, not its parameter count (tests/test_model_sizes.py).
MODEL_DISPLAY_SIZES = {
    "tiny": "78 MB",
    "base": "148 MB",
    "small": "486 MB",
    "medium": "1.5 GB",
    "large-v3": "3.1 GB",
    PARAKEET_MODEL: "670 MB",
}


def out_of_memory(error) -> bool:
    """Whether a model's load failed for want of memory (the 3.1 GB of
    Large-v3 on a busy 8 GB computer), as the speech library says it on
    the processor and the graphics card."""
    text = str(error).lower()
    return isinstance(error, MemoryError) or any(
        sign in text for sign in ("out of memory", "bad_alloc", "cannot allocate"))


def _files_are_sound(model_name, error):
    """After a cached Whisper model failed to load with *error*: whether its
    files are fine, so downloading them again can't help. They are when the
    load ran out of memory, or when they load on the processor (a device or
    driver problem)."""
    if out_of_memory(error):
        return True
    try:
        model = whisper_model(model_name, device="cpu", compute_type="int8",
                              local_files_only=True)
        del model
        return True
    except Exception as e:      # any failure here means it doesn't load
        logger.info(f"{model_name} doesn't load on the processor either: {e}")
        return out_of_memory(e)


def is_model_cached_fast(model_name):
    """Whether a model is downloaded, judged from its files alone: loading it
    to find out takes seconds and gigabytes for large-v3. A download that was
    cancelled partway reports False. Safe to call on every Apply/OK click."""
    if is_parakeet(model_name):
        return _parakeet_cached_dir() is not None
    repo_id = MODEL_REPOS.get(model_name)
    snapshot_path = download_utils.cached_hub_snapshot(repo_id) if repo_id else None
    if snapshot_path is None:
        return False
    # Offline, snapshot_download does not check completeness: it returns a
    # snapshot holding only config.json just as happily. hf_hub_download
    # links a file into the snapshot only once it has fully downloaded, so
    # the presence of the files faster-whisper loads means they are complete,
    # unless the check of their checksum is still owed.
    def has(name):
        return (os.path.isfile(os.path.join(snapshot_path, name))
                and not download_utils.check_owed(repo_id, name))
    return (all(map(has, ESSENTIAL_MODEL_FILES)) and any(map(has, VOCABULARY_FILES))
            and (model_name != "large-v3" or has(PREPROCESSOR_FILE)))


def _confirm_download(parent, model_name):
    """Ask before downloading *model_name*, naming its size: True to go on."""
    size_str = MODEL_DISPLAY_SIZES.get(model_name, tr("unknown size"))
    response = show_message(
        parent, Gtk.MessageType.QUESTION,
        tr("Download {model} Model?").format(model=model_title(model_name)),
        tr("TuxTalk needs to download the {model} AI model ({size}) for speech "
           "recognition.\n\nThis is a one-time download that will be cached for future "
           "use.\n\nContinue with download?").format(model=model_title(model_name),
                                                     size=size_str),
        Gtk.ButtonsType.OK_CANCEL)
    if response != Gtk.ResponseType.OK:
        logger.info(f"User declined model download: {model_name}")
        return False
    return True


def download_model_files(parent, model, confirm=False):
    """Download *model*'s files for the processor or CUDA in the download
    window: (here now, cancelled). The caller checks is_model_cached_fast
    first. The model isn't loaded; what dictates with it loads it.
    *confirm* asks first. Success is told only once every file is there."""
    from .download_progress_dialog import DownloadTask, run_downloads
    if confirm and not _confirm_download(parent, model):
        return False, True
    logger.info(f"Model {model} not found, downloading...")
    task = DownloadTask(model_title(model), MODEL_DISPLAY_SIZES.get(model, tr("unknown size")),
                        make_model_download_func(model))
    # The downloader's word is trusted only once the cache holds every file.
    result = run_downloads(parent, tr("Downloading the speech model"),
                           tr("This may take a few minutes depending on your connection."),
                           [task], arrived=lambda: is_model_cached_fast(model))
    if result:
        logger.info(f"Model {model} downloaded successfully")
    return bool(result), result is False


def parakeet_update_needed(cfg):
    """Where ("vulkan" or "cpu") *cfg* dictates with the original Parakeet v3
    an earlier TuxTalk downloaded, now that Parakeet Ultra is out; None when
    it doesn't use Parakeet or already has Ultra there."""
    from . import parakeet_ultra, whisper_vulkan
    if not is_parakeet(cfg.model):
        return None
    device = recommend.effective_device(cfg.model, cfg.device)
    if not parakeet_ultra.missing(device):
        return None
    on_disk = whisper_vulkan.model_path(cfg.model) if device == "vulkan" else _parakeet_cached_dir()
    return device if on_disk else None


def parakeet_update_size(device):
    """What updating *device* to Parakeet Ultra downloads, as "669 MB"."""
    from . import parakeet_ultra
    return f"{sum(parakeet_ultra.FILES[n][0] for n in parakeet_ultra.missing(device)) / 1e6:.0f} MB"


def download_parakeet_update(device, parent=None):
    """Download Parakeet Ultra for *device* behind a progress window, for the
    tray's one-time offer and Preferences' Update Parakeet. True when it
    arrived, False when cancelled, None when the download failed."""
    from . import parakeet_ultra
    from .download_progress_dialog import DownloadTask, run_downloads
    return run_downloads(parent, tr("Updating Parakeet"),
                         tr("One-time download. Everything runs on this computer."),
                         [DownloadTask("Parakeet Ultra", parakeet_update_size(device),
                                       parakeet_ultra.make_download_func(device))],
                         arrived=lambda: not parakeet_ultra.missing(device))


class BrokenModelFiles(Exception):
    """A downloaded model won't load, and downloading it again here isn't
    possible (no dialogs on this thread) or wouldn't help (Parakeet)."""


def download_model_with_progress(model_name, device="cpu", compute_type="int8", parent=None,
                                 show_confirmation=True, dialogs=True, device_index=0):
    """The speech model *model_name* (a WhisperModel, or Parakeet's) loaded on
    *device* ("cpu" or "cuda", the card *device_index*:
    cuda_preload.cuda_index) with *compute_type*, downloaded first behind
    a progress window when it isn't downloaded or its copy won't load; None
    when that is cancelled or fails. *show_confirmation* asks before the
    download, over *parent*. *dialogs* False: this thread mustn't open GTK
    windows (another runs Gtk.main()), so a downloaded model that won't load
    raises BrokenModelFiles and one that isn't downloaded gives None. A load
    on CUDA that fails raises its error: the caller loads it on the processor."""
    cached = is_model_cached_fast(model_name)
    logger.info(f"Model cache check: {model_name} cached={cached}")

    if cached:
        logger.info(f"Model {model_name} already cached, loading directly (no download window)")
        try:
            return load_model(model_name, device=device, compute_type=compute_type,
                              device_index=device_index)
        except Exception as e:
            # Broken files are downloaded again; a device problem (the files
            # load on the processor) is the caller's to report. Parakeet's
            # files were hash-checked as they arrived, and a download skips
            # files that are there, so fetching again can't mend them: the
            # caller falls back to another model.
            if out_of_memory(e) or (not is_parakeet(model_name)
                                    and _files_are_sound(model_name, e)):
                raise
            if not dialogs or is_parakeet(model_name):
                raise BrokenModelFiles(
                    tr("{model} looked downloaded but won't load: {error}").format(
                        model=model_name, error=e)) from e
            # Afresh (force_download below): the cache's copy is what won't load.
            logger.warning(f"Model {model_name} looked downloaded but won't load "
                           f"({e}); downloading it again")

    if not dialogs:
        logger.warning(f"Model {model_name} isn't downloaded, and this thread can't show "
                       "the download")
        return None

    logger.info(f"Model {model_name} NOT cached - showing download progress dialog")
    from .ui_style import prefer_dark_theme
    prefer_dark_theme()     # for this window and the ones after it
    if show_confirmation and not _confirm_download(parent, model_name):
        return None
    return _download_and_load(model_name, cached, parent, {
        "device": device, "compute_type": compute_type, "device_index": device_index})


def _download_and_load(model_name, afresh, parent, load_options):
    """*model_name* downloaded (*afresh*: over a cached copy that won't load)
    and loaded with *load_options* in one window over *parent*: the files'
    progress to 95 %, the load the rest. None when cancelled or failed; a
    load on CUDA that fails raises its error once the window is closed."""
    from .download_progress_dialog import DownloadTask, run_downloads
    loaded, load_failed = [], []

    def scaled(report):
        """*report* with the download's percent scaled to 95 %; a reason
        keeps its 0 % and progress never reaches it (failure_reason)."""
        return lambda text, percent: report(text, max(1, int(percent * 0.95)) if percent else 0)

    def download_and_load(report, cancel_event):
        """Fetch the files (afresh when the cached copy won't load), then load
        the model in the same window: the download's progress to 95 %, the
        load for the rest."""
        if not make_model_download_func(model_name, force=afresh)(
                scaled(report), cancel_event):
            return False
        report(tr("Loading model..."), 95)
        try:
            model = load_model(model_name, **load_options)
        except Exception as e:
            logger.error(f"Model {model_name} downloaded but didn't load: {e}")
            report(tr("Couldn't load the model: {error}").format(error=e), 0)
            load_failed.append(e)
            return False
        if not cancel_event.is_set():
            loaded.append(model)
            logger.info(f"Model {model_name} loaded successfully")
        return True

    task = DownloadTask(model_title(model_name),
                        MODEL_DISPLAY_SIZES.get(model_name, tr("unknown size")), download_and_load)
    result = run_downloads(parent,
                           tr("Downloading Model: {model}").format(model=model_title(model_name)),
                           tr("This may take several minutes on first download..."), [task])
    if result is False:
        logger.info(f"User cancelled model download: {model_name}")
        return None
    if result is None:
        if load_failed and (load_options["device"].lower() == "cuda"
                            or out_of_memory(load_failed[0])):
            # The files are in and the card, or the computer's memory,
            # wouldn't hold them: the caller (engine) takes it from here
            # (on the processor; a smaller model for this run), where "not
            # downloaded" would have it save another model in its place.
            raise load_failed[0]
        # The window shows a failure's reason and waits for Close: a box only
        # when all it could say was "Failed".
        if download_utils.failure_reason(*task.last_report) is None:
            show_message(parent, Gtk.MessageType.ERROR, tr("Model Download Failed"),
                         tr("Could not download the {model} model.\n\nCheck your internet "
                            "connection and try again.").format(model=model_title(model_name)))
        return None
    # A Cancel during the load leaves nothing, even if the window counted
    # the download as finished.
    return loaded[0] if loaded else None
