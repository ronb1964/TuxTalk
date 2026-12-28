"""
Shared download helpers: timeouts, cancellation, integrity verification.

Used for the CUDA libraries, the Vulkan engine, models, the GNOME extension
and updates, so every download has a timeout, can be cancelled, and is checked
for truncation (and against a sha256 when one is known).

Every download goes to its own ".tmp" file first and is atomically renamed
into place only after size and (when provided) sha256 checks pass — so an
interrupted download can never be mistaken for a complete file.
"""

import contextlib
import errno
import fnmatch
import glob
import hashlib
import os
import secrets
import shutil
import socket
import tarfile
import tempfile
import time
import urllib.error
import urllib.request

from tuxtalk import single_instance
from tuxtalk.i18n import tr
from tuxtalk.logger import FailureNotes, setup_logger

logger = setup_logger(__name__)
# Damaged downloads, logged once each: the presence checks run on every OK.
_damaged = FailureNotes()

# Read in 64 KiB chunks — large enough for throughput, small enough that
# cancellation and progress updates stay responsive.
_CHUNK_SIZE = 65536

# A temp file nobody has written to for this long belongs to a download the
# process never finished (killed, logged out, rebooted). A live download writes
# every chunk, and a stalled one gives up after its socket timeout.
STALE_PARTIAL_S = 10 * 60
# download_area's names: .<name>.<this many random hex digits>.tar and .d.
_AREA_DIGITS = 8


class DownloadError(Exception):
    """Why a download failed, short enough for a download window's status line."""


# Pauses before the second and third try of a file.
RETRY_WAITS = (2.0, 5.0)
# A connect's errors with no network to reach the server over (_reason).
_OFFLINE = (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN)


def with_retries(fetch, what, cancel_event=None, give_up_on=(), pause=None):
    """fetch() (one file's download), tried again after a short wait if it
    fails: a single slow moment shouldn't sink a 670 MB download. A cancel
    (InterruptedError, or any failure once *cancel_event* is set, during
    the wait too) is never retried, nor an error of the types *give_up_on*;
    after the last try its error is raised. *what* names the file in the
    log. *pause(seconds)* waits, True when cancelled meanwhile; by default
    on *cancel_event*, so a Cancel stops the wait at once."""
    if pause is None:
        pause = cancel_event.wait if cancel_event is not None else time.sleep
    for attempt, wait in enumerate((*RETRY_WAITS, None), start=1):
        try:
            return fetch()
        except InterruptedError:
            raise
        except Exception as e:
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("Download cancelled") from e
            if isinstance(e, give_up_on):
                raise
            tries = len(RETRY_WAITS) + 1
            logger.warning(f"Download of {what} failed (try {attempt} of {tries}): {e}"
                           + ("" if wait is None else "; trying again"))
            if wait is None:
                raise
            if pause(wait):
                raise InterruptedError("Download cancelled") from e


def download_file(
    url: str,
    dest_path: str,
    timeout: int = 60,
    cancel_event=None,
    progress_hook=None,
    expected_sha256: str | None = None,
    user_agent: str = "TuxTalk",
    report=None,
) -> bool:
    """fetch_file() for callers that only need to know whether the file
    landed: True when it did; a failure is logged with its reason, and told
    to *report* (a download window's progress callback) at 0 %, as
    failure_reason reads it. A cancel is only logged."""
    try:
        fetch_file(url, dest_path, timeout=timeout, cancel_event=cancel_event,
                   progress_hook=progress_hook, expected_sha256=expected_sha256,
                   user_agent=user_agent)
        return True
    except InterruptedError:
        logger.info(f"Download cancelled: {url}")
    except DownloadError as e:
        logger.error(f"Download failed for {url}: {e}")
        if report is not None:
            report(tr("Download failed: {error}").format(error=e), 0)
    return False


def fetch_file(
    url: str,
    dest_path: str,
    timeout: int = 60,
    cancel_event=None,
    progress_hook=None,
    expected_sha256: str | None = None,
    user_agent: str = "TuxTalk",
) -> None:
    """Download *url* to *dest_path* safely. Raises DownloadError saying why
    when it can't, and InterruptedError when cancelled.

    - *timeout* applies to each socket operation, so a stalled connection
      raises instead of hanging forever.
    - *cancel_event* (threading.Event) is checked between chunks; setting it
      aborts within one chunk read.
    - *progress_hook(downloaded_bytes, total_bytes)* is called per chunk
      (total_bytes is 0 when the server sends no Content-Length).
    - *expected_sha256* is verified before the file lands at dest_path.
    - Truncated transfers are rejected: HTTP read() returns b"" on a
      premature EOF without raising, so the byte count is compared against
      Content-Length explicitly.

    On any failure the partial ".tmp" file is removed and dest_path is left
    untouched.
    """
    tmp_path = None
    try:
        tmp_path = _fetch_to_temp(url, dest_path, timeout, cancel_event, progress_hook,
                                  expected_sha256, user_agent)
        os.chmod(tmp_path, 0o644)  # mkstemp makes it owner-only
        os.replace(tmp_path, dest_path)
    except (InterruptedError, DownloadError):
        _remove_quiet(tmp_path)
        raise
    except Exception as e:
        _remove_quiet(tmp_path)
        raise DownloadError(_reason(e)) from e


def _reason(error) -> str:
    """*error* in words for a download window. urllib's read "<urlopen error
    [Errno -3] Temporary failure in name resolution>": its reason alone is
    what the user can act on, and the usual ones of an internet connection
    that went away are said plainly. An HTTP error keeps its status ("HTTP
    404 Not Found")."""
    if isinstance(error, urllib.error.HTTPError):
        return f"HTTP {error.code} {error.reason}"
    return offline_reason(error) or str(getattr(error, "reason", None) or error)


def offline_reason(error) -> str | None:
    """Why *error* failed, in words, where it's the internet connection, or
    None: from it or what it was raised from, as Hugging Face's own error
    for a model's file wraps the one from the connection, unnamed. An
    error of the system's own (a full disk) has the say, whatever it was
    raised while handling."""
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        reason = getattr(error, "reason", None) or error
        # The download addresses are fixed: a name that can't be looked up
        # is one no server could be asked about.
        if isinstance(reason, socket.gaierror) or getattr(reason, "errno", None) in _OFFLINE:
            return tr("No internet connection")
        if isinstance(reason, TimeoutError):
            return tr("The connection stopped answering")
        if getattr(reason, "errno", None) is not None:
            return None
        error = error.__cause__ or error.__context__
    return None


def _fetch_to_temp(url, dest_path, timeout, cancel_event, progress_hook,
                   expected_sha256, user_agent):
    """fetch_file's transfer: the checked bytes in a temp file beside
    *dest_path*, whose path is returned."""
    sha = hashlib.sha256()
    request = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        total = int(response.headers.get("Content-Length", 0) or 0)
        downloaded = 0
        parent = os.path.dirname(dest_path) or "."
        os.makedirs(parent, exist_ok=True)
        remove_stale_files(parent, glob.escape(os.path.basename(dest_path)) + ".*.tmp",
                           STALE_PARTIAL_S)
        # A temp name of its own: the tray and Preferences can download the
        # same file at once, and a shared name would let one overwrite the
        # bytes the other has already checked.
        fd, tmp_path = tempfile.mkstemp(
            dir=parent, prefix=os.path.basename(dest_path) + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                while True:
                    if cancel_event is not None and cancel_event.is_set():
                        raise InterruptedError("Download cancelled")
                    chunk = response.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    f.write(chunk)
                    sha.update(chunk)
                    downloaded += len(chunk)
                    if progress_hook:
                        progress_hook(downloaded, total)
            if total and downloaded != total:
                raise DownloadError(tr("the download was cut short ({done} of {size} "
                                       "bytes)").format(done=downloaded, size=total))
            if expected_sha256 and sha.hexdigest() != expected_sha256.strip().lower():
                logger.error(f"Checksum mismatch for {url}: expected {expected_sha256}, "
                             f"got {sha.hexdigest()}")
                raise DownloadError(tr("the file didn't match its checksum"))
        except BaseException:
            _remove_quiet(tmp_path)
            raise
    return tmp_path


def file_sha256(path: str, cancel_event=None) -> str:
    """The SHA256 of the file at *path*, in hex. Raises InterruptedError
    once *cancel_event* is set: a model's file takes seconds."""
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(_CHUNK_SIZE), b""):
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("Download cancelled")
            sha.update(chunk)
    return sha.hexdigest()


def _remove_quiet(path: str | None) -> None:
    """Delete *path* if there is one: a download's temp file, after it
    failed. One that can't be deleted is logged, and swept on a later start
    (remove_stale_files)."""
    if not path:
        return
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError as e:
        logger.warning(f"Couldn't delete a download's temp file {path}: {e}")


def remove_tree(path: str) -> None:
    """Delete the folder *path* if it is there. A failure is logged, not
    raised: the folder is only taking space."""
    try:
        shutil.rmtree(path)
    except FileNotFoundError:
        pass
    except OSError as e:
        logger.warning(f"Couldn't remove {path}: {e}")


def restore_cut_off_swap(target: str, old: str) -> None:
    """Put *old* back as *target* when a replace_folder was cut off between
    its two renames (killed, a power cut): *target* gone, the only complete
    copy still at *old*. Hold the install's lock."""
    if not os.path.lexists(target) and os.path.lexists(old):
        os.rename(old, target)
        logger.info(f"Put back {target}: replacing it was cut off part-way")


def recover_cut_off_swaps(folder: str, names, lock: str, what: str) -> None:
    """Before a download: each of *names* in *folder* whose replace_folder
    was cut off between its renames, so only the folder .<name>.old is
    left, put back with *lock*, the install's lock, held. The engine then
    works even if the download fails. Never raises: a lock that stays busy
    is another install under way, which puts them back itself."""
    olds = [name for name in names if os.path.isdir(os.path.join(folder, f".{name}.old"))
            and not os.path.islink(os.path.join(folder, f".{name}.old"))]
    if not olds:
        return
    try:
        with install_turn(lock, what):
            for name in olds:
                restore_cut_off_swap(os.path.join(folder, name),
                                     os.path.join(folder, f".{name}.old"))
    except OSError as e:
        logger.warning(f"Couldn't put back {what} after an update cut off part-way: {e}")


def replace_folder(staging: str, target: str, old: str) -> None:
    """*staging* becomes *target*. The copy there waits as *old* until the
    new one is in place, and comes back if it can't be (the rename failed),
    so there is a complete copy at *target* or *old* at every moment. All
    three sit in one folder, so the renames never cross filesystems. Hold
    the install's lock; an earlier replace cut off part-way is the caller's
    to put back first (restore_cut_off_swap), and an *old* left without a
    *target* is removed only once the new copy is in place."""
    if os.path.lexists(target):
        remove_tree(old)        # an earlier replace that couldn't remove it
        os.rename(target, old)
    try:
        os.rename(staging, target)
    except OSError:
        if os.path.lexists(old):
            os.rename(old, target)
        raise
    remove_tree(old)


def remove_stale_files(directory: str, pattern: str, max_age_s: float,
                       folders: bool = False) -> None:
    """Delete the files (with *folders*, the folders instead) in *directory*
    matching the glob *pattern* that have not been modified for *max_age_s*
    seconds. Temp names are random, so a copy cut off by a kill or a reboot
    is never overwritten by the next try; without this sweep each one stays
    on disk for good."""
    cutoff = time.time() - max_age_s
    try:
        entries = list(os.scandir(directory))
    except FileNotFoundError:
        return
    except OSError as e:
        logger.info(f"Couldn't look for leftover downloads in {directory}: {e}")
        return
    for entry in entries:
        try:
            folder = entry.is_dir(follow_symlinks=False)
            if (not fnmatch.fnmatchcase(entry.name, pattern) or folder != folders
                    or entry.stat(follow_symlinks=False).st_mtime >= cutoff):
                continue
            if folder:
                shutil.rmtree(entry.path)
            else:
                os.remove(entry.path)
            logger.info(f"Removed a leftover partial download: {entry.path}")
        except FileNotFoundError:
            pass                # another sweep got there first
        except OSError as e:
            logger.info(f"Couldn't remove the leftover download {entry.path}: {e}")


@contextlib.contextmanager
def download_area(parent: str, name: str, old_names=()):
    """(archive path, folder path) in *parent* for one download of an engine
    to land and unpack in, both removed afterwards whether it worked or not.
    Names of its own each time: the tray and Preferences may fetch the same
    engine at once, and shared names let one unpack into, or delete, the
    other's archive. What a killed process left is swept here next time;
    neither is touched for long once the download ends. *old_names* are the
    fixed archive names older versions used, removed once seen."""
    os.makedirs(parent, exist_ok=True)
    # Only its own names, each as the kind it makes: replace_folder's
    # .<name>.old beside them may be the only complete copy of an engine.
    stem = f".{glob.escape(name)}.{'[0-9a-f]' * _AREA_DIGITS}"
    remove_stale_files(parent, stem + ".tar", STALE_PARTIAL_S)
    # fetch_file's partial download of the archive, which it sweeps only
    # under this try's archive name.
    remove_stale_files(parent, stem + ".tar.*.tmp", STALE_PARTIAL_S)
    remove_stale_files(parent, stem + ".d", STALE_PARTIAL_S, folders=True)
    for old in old_names:
        _remove_quiet(os.path.join(parent, old))
    stem = os.path.join(parent, f".{name}.{secrets.token_hex(_AREA_DIGITS // 2)}")
    archive, folder = stem + ".tar", stem + ".d"
    try:
        yield archive, folder
    finally:
        _remove_quiet(archive)
        remove_tree(folder)


@contextlib.contextmanager
def install_turn(name: str, what: str, wait_s: float = 120.0):
    """Hold *name*'s install lock while a downloaded engine is put in place:
    the tray and Preferences may finish the same download together, and one
    removing the engine folder while the other moved its copy in failed
    both. Whoever comes second should check whether it is there already.
    Raises OSError, naming *what* for the window that shows it, when the
    turn doesn't come within *wait_s*."""
    with single_instance.open_lock(f"{name}-install.lock") as lock:
        if not single_instance.claim(lock, wait_s=wait_s):
            raise OSError(tr("another install of {what} didn't finish").format(what=what))
        yield


@contextlib.contextmanager
def fetch_turn(repo: str, filename: str, cancel_event, waiting=lambda: None):
    """Hold the lock on fetching *filename* from *repo* while it is fetched
    and checked: the tray and Preferences may download one model together,
    and the first to finish cleared the check mark the other still owed
    (set_check_owed). The second waits, calling *waiting*() once, for as
    long as the other takes, then finds the file there and checked; a
    cancel meanwhile raises InterruptedError. A lock that can't be opened
    or taken (a home on a network share may refuse locks) doesn't stop the
    download."""
    try:
        lock = single_instance.open_lock(f"fetch-{repo}-{filename}.lock".replace("/", "%"))
    except OSError as e:
        logger.warning(f"Fetching {filename} without its lock: {e}")
        lock = None
    if lock is None:
        yield
        return
    with lock:
        try:
            free = single_instance.claim(lock)
        except OSError as e:
            logger.warning(f"Fetching {filename} without its lock: {e}")
            free = True
        if not free:
            logger.info(f"Waiting for another download of {filename}")
            waiting()
            while not single_instance.claim(lock, wait_s=0.5):
                if cancel_event.is_set():
                    raise InterruptedError("Download cancelled")
        yield


def unpack_tar(archive: str, folder: str) -> None:
    """Unpack the tar *archive* into *folder*. Where Python has the data
    filter (3.12, and back-ports), it refuses paths that would land outside
    the folder, links to them and device files."""
    with tarfile.open(archive) as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(folder, filter="data")
        else:
            tar.extractall(folder)


def fetch_sha256sums(url: str, user_agent: str = "TuxTalk") -> dict:
    """The release's SHA256SUMS.txt at *url*, as parse_sha256sums reads it.
    Raises what the fetch or the decoding raised: what a missing checksum
    means differs by caller."""
    request = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(request, timeout=10) as response:
        return parse_sha256sums(response.read().decode("utf-8"))


def parse_sha256sums(text: str) -> dict:
    """Parse `sha256sum` output ("<hash>  <filename>") into {filename: hash}.

    Handles the optional '*' binary-mode marker before the filename and
    skips blank/comment lines.
    """
    sums = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        digest, filename = parts
        sums[filename.lstrip("*").strip()] = digest
    return sums


def failure_reason(message, percent):
    """What a download that failed said went wrong, from the last report it
    gave its progress callback: each reports its reason last, at 0 %. None
    when that last word was only progress."""
    return message if percent == 0 and message else None


def _cached(lookup, what):
    """*lookup*()'s answer from the Hugging Face cache, or None when *what*
    isn't downloaded or its cache entry is damaged."""
    try:
        found = lookup()
    except OSError:     # not downloaded: LocalEntryNotFoundError is a FileNotFoundError
        found = None
    except ValueError as e:
        if _damaged.failed(what, e):
            logger.warning(f"The download of {what} is damaged; counted as missing: {e}")
        return None
    if _damaged.worked(what):
        logger.info(f"The download of {what} is no longer damaged")
    return found


def cached_hub_file(repo: str, filename: str):
    """The local path of *filename* from Hugging Face *repo*, or None when it
    isn't fully downloaded or its checksum check is still owed. Asks only
    the cache, never the network, for the commit TuxTalk takes *repo* at
    (hub_pins)."""
    from huggingface_hub import hf_hub_download
    from tuxtalk.engines.hub_pins import revision
    found = _cached(lambda: hf_hub_download(repo, filename, revision=revision(repo),
                                            local_files_only=True),
                    f"{repo}/{filename}")
    return None if found is None or check_owed(repo, filename) else found


def cached_hub_snapshot(repo: str):
    """The local snapshot folder of Hugging Face *repo*, or None when there is
    none. It may hold only some of the files (see is_model_cached_fast).
    The snapshot of the commit TuxTalk takes *repo* at (hub_pins)."""
    from huggingface_hub import snapshot_download
    from tuxtalk.engines.hub_pins import revision
    return _cached(lambda: snapshot_download(repo, revision=revision(repo),
                                             local_files_only=True), repo)


def repo_folder(repo):
    """*repo*'s folder in the Hugging Face cache."""
    from huggingface_hub import constants
    from huggingface_hub.file_download import repo_folder_name
    return os.path.join(constants.HF_HUB_CACHE, repo_folder_name(repo_id=repo, repo_type="model"))


def cached_repo_files(repo: str) -> list:
    """The files of Hugging Face *repo* in the cache, by their names in the
    repository, once per snapshot they're in: what another app may have
    fetched too, another revision of the same file included."""
    snapshots = os.path.join(repo_folder(repo), "snapshots")
    return sorted(os.path.relpath(os.path.join(root, f), snapshots).split(os.sep, 1)[-1]
                  for root, _dirs, files in os.walk(snapshots) for f in files)


def remove_cached_repo(repo: str) -> bool:
    """Delete Hugging Face *repo* from the cache, every file of it: a model
    TuxTalk no longer uses. True when it's gone (or was never there)."""
    folder = repo_folder(repo)
    try:
        shutil.rmtree(folder)
    except FileNotFoundError:
        pass
    except OSError as e:
        logger.warning(f"Could not delete {repo} from the download cache: {e}")
        return False
    return True


# A mark beside a model file whose SHA256 check (model_download) is still owed.
# Hugging Face puts a file in the cache before it can be checked, so the mark
# is made before the file is fetched and removed once it passes: a file whose
# check was cut short (cancelled, a read error, TuxTalk stopped meanwhile)
# then counts as not downloaded, and the next download checks it again.
def _check_mark(repo, filename):
    return os.path.join(repo_folder(repo), "tuxtalk-unchecked", filename.replace("/", "%"))


def set_check_owed(repo: str, filename: str, owed: bool) -> None:
    """Mark *filename* from *repo* as waiting for its check, or as checked."""
    mark = _check_mark(repo, filename)
    if owed:
        os.makedirs(os.path.dirname(mark), exist_ok=True)
        with open(mark, "w"):
            pass
    else:
        with contextlib.suppress(FileNotFoundError):
            os.remove(mark)


def check_owed(repo: str, filename: str) -> bool:
    """Whether *filename* from *repo* arrived without its check finishing."""
    return os.path.exists(_check_mark(repo, filename))


def space_problem(path: str, needed_mb: int, what: str) -> str | None:
    """Why *what* (an engine: archive and unpacked copy together, *needed_mb*
    with a margin) won't fit on the disk holding *path*, or None when it
    fits or the free space can't be told. Checked before a download starts,
    so a full disk gets a plain answer instead of failing partway."""
    free = free_space_bytes(path)
    needed = needed_mb * 1.1 * 1024 ** 2
    if not free or free >= needed:
        return None
    return tr("Not enough disk space: {what} needs about {needed} MB free, only {free} MB "
              "available").format(what=what, needed=f"{needed_mb * 1.1:.0f}",
                                  free=f"{free / 1024 ** 2:.0f}")


def free_space_bytes(path: str) -> int:
    """Free disk space (bytes) on the filesystem holding *path*.

    Walks up to the nearest existing parent so it works for directories
    that haven't been created yet. Returns 0 if nothing can be determined
    (callers should treat 0 as 'unknown', not 'full').
    """
    p = os.path.abspath(path)
    while p and not os.path.exists(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    try:
        return shutil.disk_usage(p).free
    except OSError:     # unreadable, a broken mount: 0 means unknown
        return 0
