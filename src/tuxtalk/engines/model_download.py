"""Fetching a model's files into the Hugging Face cache, for the download
window: a Whisper model's (MODEL_REPOS), or any repo's files asked for by
name (the AI cleanup model, the Vulkan engine's models). The disk's room is
checked first, the files come one at a time with byte progress, and a file
with a pinned checksum (hub_pins) is checked as it arrives. Parakeet comes
from TuxTalk's own release instead (parakeet_ultra). Loading a model, and
the windows that download one, are model_helper's.
"""
import io
import os
import re

from tuxtalk import download_utils
from tuxtalk.engines import parakeet_ultra
from tuxtalk.engines.hub_pins import SHA256 as _HUB_SHA256, revision as _revision
from tuxtalk.i18n import ntr, tr
from tuxtalk.logger import setup_logger
from tuxtalk.engines.parakeet_name import PARAKEET_MODEL, is_parakeet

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


# Hugging Face repository for each Whisper model. Parakeet comes from
# TuxTalk's own release instead (engines/parakeet_ultra.py).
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
    PARAKEET_MODEL: f"{round(sum(size for size, _ in parakeet_ultra.CPU_FILES.values()) / 1e6)} MB",
}


def _failure_text(error):
    """A download error as the download window's status line: the
    connection's trouble in words, else its first line, cut short (the
    whole error is in the log)."""
    text = download_utils.offline_reason(error) or str(error).strip()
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
    except FileNotFoundError:
        return 0        # nothing of this repo downloaded yet
    except OSError as e:
        logger.info(f"Couldn't look for partial downloads in {blobs}: {e}")
        return 0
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


class _ByteProgress:
    """A download's progress across its files, in bytes (*done* of
    *total*): report() gives the bar its percent, held under 100 until
    every file is in and checked."""

    def __init__(self, files, progress_callback):
        self.total = sum(size for _, size in files)
        self.done = 0
        self._callback = progress_callback

    def report(self, text):
        if self.total > 0:
            self._callback(text, min(99, int(self.done / self.total * 99)))


def _progress_tqdm(progress, cancel_event):
    """The tqdm class huggingface_hub feeds as a file arrives: it adds the
    bytes to *progress*, and a cancel stops the file there."""
    import tqdm as tqdm_lib     # loaded with huggingface_hub, only when a download runs

    class ProgressTqdm(tqdm_lib.tqdm):
        """A tqdm that moves the download window's bar instead of a terminal's."""

        def __init__(self, *args, **kwargs):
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
            progress.done += n
            progress.report(tr("Downloading {file}...").format(file=self._current_file))
    return ProgressTqdm


def _fetch_files(repo, model_name, files, all_needed, progress_callback, cancel_event,
                 force=False):
    """Fetch *files* from *repo* into the cache, with byte progress. True
    when everything needed is there: every file when *all_needed*, else the
    ones faster-whisper loads (see _download_is_usable). *force* fetches
    files the cache has already, for a model whose cached copy won't load."""
    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import RemoteEntryNotFoundError
    progress = _ByteProgress(files, progress_callback)
    tqdm_class = _progress_tqdm(progress, cancel_event)
    failed_files, absent, errors = [], [], {}
    for filename, file_size in files:
        if cancel_event.is_set():
            return False
        bytes_before = progress.done

        def fetch(filename=filename, bytes_before=bytes_before):
            # A retried file counts its bytes once.
            progress.done = bytes_before
            return hf_hub_download(repo_id=repo, filename=filename, tqdm_class=tqdm_class,
                                   force_download=force, revision=_revision(repo))

        try:
            _fetch_and_check(repo, filename, fetch, cancel_event, progress.report,
                             arrived=lambda before=bytes_before: progress.done != before,
                             force=force)
            # No progress means the file was already cached; count it anyway.
            if progress.done == bytes_before:
                progress.done += file_size
                progress.report(tr("Loaded from cache: {file}").format(file=filename))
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
            errors[filename] = e
            progress.done = bytes_before + file_size     # the part that came counts once
    return _fetched(model_name, [name for name, _ in files], all_needed, failed_files, absent,
                    errors, progress_callback)


def _fetched(model_name, names, all_needed, failed_files, absent, errors, progress_callback):
    """_fetch_files' answer once every file was tried, said to the window:
    the reason at 0 % when a file it needs failed, else 100 %."""
    if failed_files and (all_needed or not _download_is_usable(failed_files, names, absent)):
        logger.error(f"Model {model_name} download incomplete: "
                     f"{len(failed_files)} file(s) failed: {failed_files[:3]}")
        # At 0 %, so the window shows the reason (download_utils.failure_reason).
        progress_callback(_failure_message(failed_files, absent, errors), 0)
        return False
    if failed_files:
        # Only non-essential files (README, .gitattributes, alternative
        # formats) failed: not worth discarding a finished
        # multi-gigabyte download over.
        logger.warning(f"Model {model_name}: {len(failed_files)} non-essential file(s) "
                       f"could not be downloaded, model is still usable: {failed_files[:3]}")
    progress_callback(tr("All files downloaded!"), 100)
    return True


def _failure_message(failed_files: list, absent: list, errors: dict) -> str:
    """Why a download failed and how many files did: a file the model lacks
    (the other vocabulary file) didn't cause it and isn't counted, unless
    nothing else failed."""
    failed = [name for name in failed_files if name not in absent] or failed_files
    return ntr("{error} ({count} file)", "{error} ({count} files)", len(failed)).format(
        error=_failure_text(errors[failed[0]]), count=len(failed))


def _fetch_and_check(repo, filename, fetch, cancel_event, report, arrived, force=False):
    """*fetch*() *filename* from *repo*, with retries, then check its SHA256
    (_check_download) if hub_pins names one, unless it was in the commit's
    snapshot already with no check owed, and no bytes *arrived*(): such a
    file is trusted, as is_model_cached_fast trusts it, but never one
    fetched again over a copy that won't load (*force*). One the Hub links
    from a blob already in the cache (an earlier try cut short, another
    program's download) without fetching it is checked. Until the check
    passes the file is marked owed one (download_utils.check_owed), so it
    isn't loaded, and another window fetching it waits its turn
    (download_utils.fetch_turn). Raises what the fetch or the check raised."""
    from huggingface_hub.errors import RemoteEntryNotFoundError
    with download_utils.fetch_turn(repo, filename, cancel_event, waiting=lambda: report(
            tr("Waiting while another TuxTalk window downloads {file}...").format(
                file=filename))):
        pinned = (repo, filename) in _HUB_SHA256
        snapshot = os.path.join(download_utils.repo_folder(repo), "snapshots", _revision(repo),
                                filename)
        trusted = (pinned and not force and not download_utils.check_owed(repo, filename)
                   and os.path.isfile(snapshot))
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
