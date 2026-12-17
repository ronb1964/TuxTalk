"""Downloading and loading the speech models (Whisper and Parakeet), with progress UI."""
import os
import re

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk
from . import download_utils
from .message_box import show_message
from .hub_pins import SHA256 as _HUB_SHA256, revision as _revision
from .i18n import tr
from .logger import setup_logger
from .recommend import model_title
from .processor_cores import physical_cores
from .parakeet_engine import (
    PARAKEET_MODEL, cached_model_dir as _parakeet_cached_dir,
    is_parakeet, load_parakeet_model,
)

logger = setup_logger(__name__)

# The files faster-whisper actually loads. Everything else in a model repo —
# README.md, .gitattributes, alternative formats — is downloaded for
# completeness but is not needed to run the model, so failing to fetch one
# must not discard an otherwise finished multi-gigabyte download.
ESSENTIAL_MODEL_FILES = ("model.bin", "config.json", "tokenizer.json")
# A Whisper model has one of these (.json for large-v3) and won't load without it.
VOCABULARY_FILES = ("vocabulary.txt", "vocabulary.json")
# Only large-v3 has it, and without it faster-whisper loads that model with
# 80 mel bins where it needs 128, so every dictation fails.
PREPROCESSOR_FILE = "preprocessor_config.json"


def _download_is_usable(failed_files, asked_for, absent=()) -> bool:
    """True if a Whisper model can still be loaded despite *failed_files*,
    of the files *asked_for*: no essential file failed, and of the
    vocabulary files asked for, one came. A model has only one, so asked
    for both by name (no file list), the other one always fails. The
    preprocessor file is essential too, unless the Hub said the model has
    none (it's among *absent*): only large-v3 has one.

    Paths may be nested (list_repo_tree is recursive), so match on the file
    name rather than the whole path.
    """
    failed = {os.path.basename(p) for p in failed_files}
    essential = set(ESSENTIAL_MODEL_FILES)
    if PREPROCESSOR_FILE not in {os.path.basename(p) for p in absent}:
        essential.add(PREPROCESSOR_FILE)
    if failed & essential:
        return False
    vocabulary = {os.path.basename(p) for p in asked_for} & set(VOCABULARY_FILES)
    return not vocabulary or bool(vocabulary - failed)


def _files_to_download(repo_id):
    """(path, size) pairs to fetch: every file in the Hugging Face repo *repo_id*.
    Raises if the file list cannot be fetched (callers fall back)."""
    from huggingface_hub import list_repo_tree
    files_info = list(list_repo_tree(repo_id, recursive=True, revision=_revision(repo_id)))
    return [(f.path, f.size) for f in files_info
            if getattr(f, 'size', None) is not None]


def load_model(model_name, device="cpu", compute_type="int8", device_index=0):
    """Load an already-downloaded model, Whisper or Parakeet.

    Parakeet loads here only for the processor (on the graphics card it is
    parakeet_gpu's), so *device*, *compute_type* and *device_index* (which
    CUDA card, graphics_cards.cuda_index) only apply to Whisper.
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


# Hugging Face repository for each Whisper model. Parakeet comes from
# TuxTalk's own release instead (parakeet_ultra.py).
MODEL_REPOS = {
    "tiny": "Systran/faster-whisper-tiny",
    "base": "Systran/faster-whisper-base",
    "small": "Systran/faster-whisper-small",
    "medium": "Systran/faster-whisper-medium",
    "large-v3": "Systran/faster-whisper-large-v3",
}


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


def _failure_text(error):
    """A download error as the download window's status line: its first
    line, cut short (the whole error is in the log)."""
    text = str(error).strip()
    first = text.splitlines()[0] if text else type(error).__name__
    return tr("Download failed: {error}").format(
        error=first[:89] + '…' if len(first) > 90 else first)


def _listed_files(repo, model_name, only_files):
    """(path, size) of the files to fetch from *repo*: every file, or just
    *only_files*. Empty when Hugging Face's file list can't be fetched,
    except that files asked for by name are fetched without their sizes."""
    try:
        files = _files_to_download(repo)
    except Exception as e:
        logger.warning(f"Could not list model files: {e}")
        files = []
    if only_files:
        files = [(p, s) for p, s in files if p in only_files] or [(n, 0) for n in only_files]
    total = sum(size for _, size in files)
    logger.info(f"Model {model_name}: {len(files)} files, {total / 1024 / 1024:.1f} MB total")
    return files


def _disk_space_problem(repo, files, force=False, cancel_event=None):
    """Why the files still to fetch won't fit on the cache's disk, or None.
    Checked up front, so a full disk gives a clear message rather than a
    per-file error halfway through. HF_HUB_CACHE follows HF_HOME,
    HF_HUB_CACHE and XDG_CACHE_HOME (set inside the Flatpak), so this
    measures the disk the files land on.

    A download picked up again isn't refused for what it has: files already
    in the cache need no more room, and huggingface_hub before 1.18 resumes
    a file's ".incomplete" part, counted only when the rest wouldn't fit
    without it (finding each part asks the Hub, file by file). From 1.18 a
    cut-off file starts again, and a part an earlier version left is
    deleted for the room (_partial_bytes). *force*
    fetches every file afresh, a whole new copy beside the old one, with no
    part resumed, so then all of them count."""
    from huggingface_hub import try_to_load_from_cache
    from huggingface_hub.constants import HF_HUB_CACHE
    free = download_utils.free_space_bytes(HF_HUB_CACHE)
    if force:
        missing = list(files)
    else:
        missing = [(name, size) for name, size in files
                   if not isinstance(try_to_load_from_cache(repo, name, revision=_revision(repo)),
                                     str)]
    needed = sum(size for _, size in missing) * 1.1
    if not force and free and free < needed:
        needed -= _partial_bytes(repo, missing, cancel_event) * 1.1
    if not (needed and free and free < needed):
        return None
    return tr("Not enough disk space: model needs ~{needed} GB free, only {free} GB "
              "available").format(needed=f"{needed / 1024 ** 3:.1f}",
                                  free=f"{free / 1024 ** 3:.1f}")


def _hub_resumes() -> bool:
    """Whether this huggingface_hub goes on from a cut-off file's part:
    from 1.18 it starts the file again."""
    import huggingface_hub
    try:
        version = tuple(int(n) for n in huggingface_hub.__version__.split(".")[:2])
    except ValueError:                  # not numbers: taken for a new one
        return False
    return version < (1, 18)


# What Hugging Face names a blob: the file's git SHA-1 or its SHA-256.
_BLOB_NAME = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def _partial_bytes(repo, missing, cancel_event=None):
    """The room a cut-off download's parts of the *missing* files ((name,
    size) pairs) make up: each file's own ".incomplete" blob, up to that
    file's size. huggingface_hub before 1.18 goes on from it; a later one,
    which starts the file again, would leave one an earlier version made on
    the disk, so it is deleted here and the room it frees counted. A blob
    is named by the file's current ETag, so a part left from another file,
    another model in the repo or an older version isn't touched; looked up
    only when there are parts at all, and no more once *cancel_event* is set."""
    import stat
    blobs = os.path.join(download_utils.repo_folder(repo), "blobs")
    try:
        if not any(name.endswith(".incomplete") for name in os.listdir(blobs)):
            return 0
    except OSError:
        return 0        # no blobs folder: nothing of this repo downloaded yet
    held, resumes = 0, _hub_resumes()
    for name, size in missing:
        if cancel_event is not None and cancel_event.is_set():
            break
        etag = _current_etag(repo, name)
        try:
            part = os.lstat(os.path.join(blobs, f"{etag}.incomplete")) if etag else None
        except FileNotFoundError:
            continue
        except OSError as e:
            logger.info(f"Couldn't look at the partial download of {name}: {e}")
            continue
        if part is None or not stat.S_ISREG(part.st_mode):
            continue
        if resumes:
            held += min(part.st_size, size)
            continue
        try:
            os.remove(os.path.join(blobs, f"{etag}.incomplete"))
            held += part.st_size
        except OSError as e:
            logger.info(f"Couldn't remove the partial download of {name}: {e}")
    return held


def _current_etag(repo, name):
    """The ETag Hugging Face names *name*'s blob after, or None when it
    can't be had (offline: nothing then counts as resumable) or isn't a
    blob's name, which could take the path made of it out of the cache.
    Asked with the timeout huggingface_hub uses for its own ETag lookups
    (HF_HUB_ETAG_TIMEOUT)."""
    from huggingface_hub import get_hf_file_metadata, hf_hub_url
    from huggingface_hub.constants import HF_HUB_ETAG_TIMEOUT
    try:
        etag = get_hf_file_metadata(hf_hub_url(repo, name, revision=_revision(repo)),
                                    timeout=HF_HUB_ETAG_TIMEOUT).etag
    except Exception as e:
        logger.info(f"Couldn't look up {name} for a partial download: {e}")
        return None
    return etag if etag and _BLOB_NAME.fullmatch(etag) else None


def _fetch_unlisted(repo, model_name, progress_callback, cancel_event, force=False):
    """Without a file list, fetch the files faster-whisper loads by name,
    one at a time like the listed ones, so Cancel stops it; without byte
    progress, since their sizes aren't known. Never through WhisperModel(),
    which would load the model as well: its caller loads it when it needs it."""
    progress_callback(tr("Downloading model files..."), 5)
    names = (*ESSENTIAL_MODEL_FILES, *VOCABULARY_FILES, PREPROCESSOR_FILE)
    return _fetch_files(repo, model_name, [(name, 0) for name in names], False,
                        progress_callback, cancel_event, force)


def _fetch_files(repo, model_name, files, all_needed, progress_callback, cancel_event,
                 force=False):
    """Fetch *files* from *repo* into the cache, with byte progress. True
    when everything needed is there: every file when *all_needed*, else the
    ones faster-whisper loads (see _download_is_usable). *force* fetches
    files the cache has already, for a model whose cached copy won't load."""
    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import RemoteEntryNotFoundError
    import tqdm as tqdm_lib
    total_bytes = sum(size for _, size in files)
    downloaded_bytes = [0]  # across all files

    def report(text):
        if total_bytes > 0:
            progress_callback(text, min(99, int((downloaded_bytes[0] / total_bytes) * 99)))

    class ProgressTqdm(tqdm_lib.tqdm):
        """Tqdm subclass that updates the unified download dialog progress bar."""

        def __init__(self, *args, **kwargs):
            import io
            self._current_file = kwargs.get('desc', 'file')
            # huggingface_hub passes 'name', which tqdm rejects.
            kwargs.pop('name', None)
            # tqdm disables itself without a TTY; this one feeds a
            # progress bar, so keep it on and send its text nowhere.
            kwargs['disable'] = False
            kwargs['file'] = io.StringIO()
            super().__init__(*args, **kwargs)

        def update(self, n=1):
            if cancel_event.is_set():
                raise InterruptedError("Download cancelled")
            super().update(n)
            downloaded_bytes[0] += n
            report(tr("Downloading {file}...").format(file=self._current_file))

    failed_files, absent, first_error = [], [], None
    for filename, file_size in files:
        if cancel_event.is_set():
            return False
        bytes_before = downloaded_bytes[0]

        def fetch(filename=filename, bytes_before=bytes_before):
            # A retried file counts its bytes once.
            downloaded_bytes[0] = bytes_before
            return hf_hub_download(repo_id=repo, filename=filename, tqdm_class=ProgressTqdm,
                                   force_download=force, revision=_revision(repo))

        try:
            _fetch_and_check(repo, filename, fetch, cancel_event, report,
                             arrived=lambda before=bytes_before: downloaded_bytes[0] != before)
            # No progress means the file was already cached; count it anyway.
            if downloaded_bytes[0] == bytes_before:
                downloaded_bytes[0] += file_size
                report(tr("Loaded from cache: {file}").format(file=filename))
        except InterruptedError:
            return False
        except Exception as e:
            # Only the Hub's own "not found": LocalEntryNotFoundError, the
            # network gone and nothing cached, says nothing about the model.
            if isinstance(e, RemoteEntryNotFoundError):
                absent.append(filename)     # asked for by name, and this model hasn't it
            logger.warning(f"Error downloading {filename}: {e}")
            # Keep the progress bar moving, but remember the failure:
            # a model missing essential files must not be reported as
            # downloaded (the service would stall loading it).
            failed_files.append(filename)
            first_error = first_error or e
            downloaded_bytes[0] += file_size

    if failed_files and (all_needed or not _download_is_usable(
            failed_files, [name for name, _ in files], absent)):
        logger.error(f"Model {model_name} download incomplete: "
                     f"{len(failed_files)} file(s) failed: {failed_files[:3]}")
        # At 0 %, so the window shows the reason (download_utils.failure_reason).
        progress_callback(tr("{error} ({count} file(s))").format(
            error=_failure_text(first_error), count=len(failed_files)), 0)
        return False
    if failed_files:
        # Only non-essential files (README, .gitattributes, alternative
        # formats) failed: not worth discarding a finished
        # multi-gigabyte download over.
        logger.warning(f"Model {model_name}: {len(failed_files)} non-essential file(s) "
                       f"could not be downloaded, model is still usable: {failed_files[:3]}")
    progress_callback(tr("All files downloaded!"), 100)
    return True


def _fetch_and_check(repo, filename, fetch, cancel_event, report, arrived):
    """*fetch*() *filename* from *repo*, with retries, then check its SHA256
    (_check_download) if hub_pins names one, unless it was in the commit's
    snapshot already with no check owed, and no bytes *arrived*(): such a
    file is trusted, as is_model_cached_fast trusts it. One the Hub links
    from a blob already in the cache (an earlier try cut short, another
    program's download) without fetching it is checked. Until the check
    passes the file is marked owed one (download_utils.check_owed), so it
    isn't loaded.
    Raises what the fetch or the check raised."""
    from huggingface_hub.errors import RemoteEntryNotFoundError
    pinned = (repo, filename) in _HUB_SHA256
    trusted = pinned and not download_utils.check_owed(repo, filename) and os.path.isfile(
        os.path.join(download_utils.repo_folder(repo), "snapshots", _revision(repo), filename))
    if pinned:
        download_utils.set_check_owed(repo, filename, True)
    path = download_utils.with_retries(fetch, filename, cancel_event,
                                       give_up_on=(RemoteEntryNotFoundError,))
    if pinned and (arrived() or not trusted):
        report(tr("Checking {file}...").format(file=filename))
        _check_download(repo, filename, path, cancel_event)
    if pinned:
        download_utils.set_check_owed(repo, filename, False)


class ChecksumMismatch(Exception):
    """A downloaded file isn't the one its SHA256 in hub_pins names."""


def _check_download(repo, filename, path, cancel_event):
    """Raise ChecksumMismatch when *path*, *filename* fetched from *repo*,
    isn't the file hub_pins' SHA256 names, after taking it out of the cache
    where that is the cache's own, so that it is never loaded: the next try
    checks whatever it finds again (_fetch_and_check). A check
    cut short (InterruptedError, OSError) leaves the file and its owed mark
    (download_utils.set_check_owed), so it isn't loaded either."""
    if download_utils.file_sha256(path, cancel_event) == _HUB_SHA256[(repo, filename)]:
        return
    # The snapshot's link and the cache's blob it leads to; the same path
    # twice without symlinks (HF_HUB_DISABLE_SYMLINKS). Only the cache's
    # own files go: a blob in this repo's blobs folder, and the snapshot's
    # entry when it's a link or in the repo's folder (neither of them a
    # link elsewhere, whose files aren't the cache's).
    target = os.path.realpath(path)
    folder = download_utils.repo_folder(repo)
    blobs = os.path.join(folder, "blobs")
    real_folder = os.path.realpath(folder)
    in_place = (not os.path.islink(folder) and os.path.realpath(os.path.dirname(path))
                .startswith(os.path.join(real_folder, "snapshots") + os.sep))
    own = (not os.path.islink(folder) and not os.path.islink(blobs)
           and os.path.dirname(target) == os.path.realpath(blobs)
           and _BLOB_NAME.fullmatch(os.path.basename(target)))
    doomed = ([path] if in_place or os.path.islink(path) else []) + ([target] if own else [])
    if not any(os.path.realpath(p) == target for p in doomed if not os.path.islink(p)):
        logger.warning(f"The damaged {filename} is left where it is, outside the model's "
                       f"own cache folder: {target}")
    for gone in dict.fromkeys(doomed):
        try:
            os.remove(gone)
        except OSError as e:
            logger.warning(f"Couldn't remove the damaged download {gone}: {e}")
    # The owed mark _fetch_and_check set stays until a check passes: a blob
    # left behind is linked again with no new bytes, and checked again then.
    raise ChecksumMismatch(
        tr("{file} arrived damaged (its checksum doesn't match)").format(file=filename))


def make_model_download_func(model_name, repo_id=None, only_files=None, force=False):
    """A download for UnifiedDownloadDialog, (progress_callback, cancel_event)
    -> bool, that fetches *model_name*'s files into the Hugging Face cache
    without loading them. progress_callback takes (text, percent); a
    failure's reason is its last report, at 0 %. *repo_id* is a Hugging Face
    repo to fetch from instead of MODEL_REPOS (the AI cleanup model, not a
    speech model), only *only_files* of it when given, and *model_name* then
    just names it in the log. *force* fetches a Whisper model's files again
    over a cached copy that won't load."""
    if is_parakeet(model_name) and repo_id is None:
        from . import parakeet_ultra
        return parakeet_ultra.make_download_func("cpu")

    def download_func(progress_callback, cancel_event):
        """Download model files to HF cache only. Returns True on success."""
        repo = repo_id or MODEL_REPOS.get(model_name)
        if not repo:
            logger.error(f"Unknown model: {model_name}")
            progress_callback(tr("Unknown model: {model}").format(model=model_name), 0)
            return False
        try:
            from huggingface_hub.utils import disable_progress_bars
            disable_progress_bars()
            progress_callback(tr("Getting file list..."), 1)
            files = _listed_files(repo, model_name, only_files)
            if not files:
                return _fetch_unlisted(repo, model_name, progress_callback, cancel_event,
                                       force)
            problem = _disk_space_problem(repo, files, force, cancel_event)
            if problem:
                logger.error(problem)
                progress_callback(problem, 0)
                return False
            return _fetch_files(repo, model_name, files, bool(only_files),
                                progress_callback, cancel_event, force)
        except Exception as e:
            logger.error(f"Model download failed for {model_name}: {e}")
            progress_callback(_failure_text(e), 0)
            return False

    return download_func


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
    from .parakeet_engine import effective_device
    if not is_parakeet(cfg.model):
        return None
    device = effective_device(cfg.model, cfg.device)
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
    graphics_cards.cuda_index) with *compute_type*, downloaded first behind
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
