"""Getting NVIDIA's CUDA libraries into TuxTalk's data folder: download
two pinned wheels from PyPI (each checked against its SHA256), unpack
their libraries into a folder of their own, check that every library is
there, and only then put it in place of the old one. A download that fails
or is cancelled at any point, or a TuxTalk killed part-way, leaves a working
CUDA as it was.

cuda_helper says whether CUDA is there at all; its download window is
download_progress_dialog.show_cuda_download_dialog.
"""
import os
import shutil
import tempfile
from typing import NamedTuple

from tuxtalk.engines import cuda_helper
from tuxtalk import download_utils
from tuxtalk.i18n import ntr, tr
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)


class Wheel(NamedTuple):
    """One of NVIDIA's wheels on PyPI, with the SHA256 and size it has there."""
    name: str
    url: str
    sha256: str
    size: int

    @property
    def filename(self):
        return self.url.rsplit("/", 1)[1]


# Pinned, as whisper_vulkan pins its engine: PyPI's newest could change the
# wheels' layout or the driver they need, and would reach users untested.
# CUDA 12.9 Update 1's runtime and cuBLAS 12.9, the builds TuxTalk is tested
# with. To move on, take a version's URL, SHA256 and size from
# https://pypi.org/pypi/<name>/<version>/json, and dictate with a Whisper
# model on CUDA with it before it ships.
CUDA_WHEELS = (
    Wheel("nvidia-cuda-runtime-cu12",
          "https://files.pythonhosted.org/packages/bc/46/"
          "a92db19b8309581092a3add7e6fceb4c301a3fd233969856a8cbf042cd3c/"
          "nvidia_cuda_runtime_cu12-12.9.79-py3-none-manylinux2014_x86_64."
          "manylinux_2_17_x86_64.whl",
          "25bba2dfb01d48a9b59ca474a1ac43c6ebf7011f1b0b8cc44f54eb6ac48a96c3", 3493179),
    Wheel("nvidia-cublas-cu12",
          "https://files.pythonhosted.org/packages/cb/c0/"
          "0a517bfe63ccd3b92eb254d264e28fca3c7cab75d07daea315250fb1bf73/"
          "nvidia_cublas_cu12-12.9.2.10-py3-none-manylinux_2_27_x86_64.whl",
          "e4f53a8ca8c5d6e8c492d0d0a3d565ecb59a751b19cfdaa4f6da0ab2104c1702", 581240110),
)
# The download's size as Preferences, System check, the setup choices and
# Help give it ("585 MB").
DOWNLOAD_SIZE_TEXT = f"{round(sum(wheel.size for wheel in CUDA_WHEELS) / 1e6)} MB"

# Room kept free beyond what the download or the libraries take.
_SPARE_BYTES = 100 * 1024 * 1024
# The progress bar: the downloads share 0-70 %, unpacking 70-95 %.
_DOWNLOAD_SHARE = 70
_UNPACK_SHARE = 25
# The start of an unpacking folder's name (download_utils.download_area's).
_UNPACKING = ".lib."


class _Stop(Exception):
    """The download ends here; the message, if any, is shown as the reason."""


def _check_cancel(cancel_event, when=""):
    if cancel_event and cancel_event.is_set():
        logger.info(f"Download cancelled by user{when}")
        raise _Stop()


def _check_space(wheels, temp_dir, cuda_path):
    """Room for the download before it starts. The wheels go to *temp_dir*
    (often /tmp, a tmpfs in RAM on Fedora) and the libraries under
    *cuda_path*: often two filesystems, so both are checked, the second for
    at least the wheels' size (the unpacked size is checked once they're
    here, in _extract_wheels)."""
    from tuxtalk.download_utils import free_space_bytes
    total = sum(wheel.size for wheel in wheels)
    need = total + _SPARE_BYTES
    for path, label in ((temp_dir, tr("the download")), (cuda_path, tr("the install"))):
        free = free_space_bytes(path)
        if total and free and free < need:
            msg = tr("Not enough disk space for {what}: need ~{needed} GB free, only {free} GB "
                     "available").format(what=label, needed=f"{need / 1024 ** 3:.1f}",
                                         free=f"{free / 1024 ** 3:.1f}")
            logger.error(f"{msg} (path: {path})")
            raise _Stop(msg)


def _download_wheels(wheels, temp_dir, report, cancel_event):
    """The wheels' paths in *temp_dir*, each checked against its SHA256."""
    from tuxtalk.download_utils import download_file
    paths = []
    for index, wheel in enumerate(wheels):
        pkg_name, filename = wheel.name, wheel.filename
        _check_cancel(cancel_event)
        report(tr("Downloading {package}...").format(package=pkg_name),
               _DOWNLOAD_SHARE * index // len(wheels))
        logger.info(f"Downloading {pkg_name}...")

        def progress_hook(done, total, _pkg=pkg_name, _index=index):
            if total > 0:
                percent = min(100, done / total * 100)
                report(tr("Downloading {package}... {percent}%").format(package=_pkg,
                                                                       percent=int(percent)),
                       int(_DOWNLOAD_SHARE * (_index + percent / 100) / len(wheels)))

        path = os.path.join(temp_dir, filename)
        if not download_file(wheel.url, path, timeout=60, cancel_event=cancel_event,
                             progress_hook=progress_hook, expected_sha256=wheel.sha256):
            logger.error(f"Failed to download {pkg_name}")
            cancelled = cancel_event and cancel_event.is_set()
            raise _Stop(None if cancelled else tr("Download of {package} failed or was "
                                                  "corrupted").format(package=pkg_name))
        logger.info(f"Downloaded and verified {filename}")
        paths.append(path)
    return sorted(paths)


def _inside(folder, rel_path):
    """*rel_path* under *folder*, or None when it would land anywhere else
    (an absolute path, or ".." in it): a wheel's file names are only data."""
    target = os.path.realpath(os.path.join(folder, rel_path))
    return target if target.startswith(os.path.realpath(folder) + os.sep) else None


def _wheel_libraries(names, lib_path):
    """(member, where it goes) for each shared library under nvidia/ in a
    wheel's *names*, the nvidia/ prefix dropped; one whose name points
    outside *lib_path* is skipped and logged."""
    wanted = []
    for member in names:
        if not member.startswith("nvidia/") or ".so" not in member:
            continue
        target = _inside(lib_path, member[len("nvidia/"):])
        if target is None:
            logger.warning(f"Skipped {member!r}: it points outside {lib_path}")
        else:
            wanted.append((member, target))
    return wanted


def _unpack_wheel(archive, so_files, report, done, of):
    """Copy one wheel's libraries out of its open *archive*, the bar moving
    through its share."""
    wheel_file = os.path.basename(archive.filename)
    logger.info(f"Extracting {wheel_file}...")
    for j, (member, target) in enumerate(so_files):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with archive.open(member) as source, open(target, 'wb') as dest:
            shutil.copyfileobj(source, dest)
        os.chmod(target, 0o755)
        share = (done + (j + 1) / len(so_files)) / of
        report(ntr("Extracting {file}... ({done}/{count} file)",
                   "Extracting {file}... ({done}/{count} files)", len(so_files)).format(
                   file=wheel_file, done=j + 1, count=len(so_files)),
               _DOWNLOAD_SHARE + int(share * _UNPACK_SHARE))
    report(tr("Extracted {file} ({done}/{count})").format(file=wheel_file, done=done + 1,
                                                          count=of),
           _DOWNLOAD_SHARE + int((done + 1) / of * _UNPACK_SHARE))


def _extract_wheels(wheel_paths, lib_path, report, cancel_event):
    """Unpack the shared libraries of each downloaded wheel into *lib_path*,
    each in lib/<package>/lib/. Stops, having said why, when there isn't
    room for them (checked first: the wheels are compressed, so the check on
    their download size passed and a full disk mid-way gave only a generic
    error) or the user cancelled."""
    import contextlib
    import zipfile
    from tuxtalk.download_utils import free_space_bytes
    with contextlib.ExitStack() as stack:
        archives = []
        for path in wheel_paths:
            archive = stack.enter_context(zipfile.ZipFile(path))
            archives.append((archive, _wheel_libraries(archive.namelist(), lib_path)))
        need = sum(archive.getinfo(member).file_size
                   for archive, so_files in archives for member, _target in so_files)
        need += _SPARE_BYTES
        free = free_space_bytes(lib_path)
        if free and free < need:
            msg = tr("Not enough disk space to install: need ~{needed} GB free, only {free} GB "
                     "available").format(needed=f"{need / 1024 ** 3:.1f}",
                                         free=f"{free / 1024 ** 3:.1f}")
            logger.error(f"{msg} (path: {lib_path})")
            raise _Stop(msg)
        report(tr("Extracting CUDA libraries..."), _DOWNLOAD_SHARE)
        for i, (archive, so_files) in enumerate(archives):
            _check_cancel(cancel_event, " during extraction")
            _unpack_wheel(archive, so_files, report, i, len(archives))
    logger.info(f"CUDA libraries installed: {sum(len(f) for _a, f in archives)} "
                f"library files in {lib_path}")


def _remove_leftovers(cuda_path):
    """What an install killed part-way left, with the install lock held, so
    no other install is unpacking now: the libraries put back if the swap
    was cut off between its renames, then the old copy and every unpacking
    folder removed, however recent."""
    lib = os.path.join(cuda_path, "lib")
    download_utils.restore_cut_off_swap(lib, lib + ".old")
    download_utils.remove_tree(lib + ".old")
    try:
        entries = list(os.scandir(cuda_path))
    except FileNotFoundError:
        return
    for entry in entries:
        if entry.name.startswith(_UNPACKING):
            logger.info(f"Removing an unfinished CUDA install: {entry.name}")
            download_utils.remove_tree(entry.path)


def recover_cut_off_install():
    """At start, before anything loads CUDA: _remove_leftovers, unless
    another TuxTalk is installing CUDA now (that one tidies). Never raises."""
    cuda_path = cuda_helper.get_appdir_cuda_path()
    if not os.path.isdir(cuda_path):
        return
    try:
        with download_utils.install_turn("cuda", "CUDA", wait_s=0):
            _remove_leftovers(cuda_path)
    except OSError as e:        # the lock is busy or can't be made: next start
        logger.info(f"CUDA's folder wasn't checked this time: {e}")


def _install(wheel_paths, cuda_path, report, cancel_event):
    """The wheels' libraries in place as *cuda_path*/lib. They are unpacked
    into a folder of their own and moved in only when every library CUDA
    needs is among them, so a failure part-way, or a wheel laid out
    differently upstream, never mixes files into a working install. The
    install lock is held from the unpacking on: another install waits its
    turn instead of taking this one's folder for a leftover."""
    with download_utils.install_turn("cuda", "CUDA"):
        _check_cancel(cancel_event)         # cancelled while it waited its turn
        _remove_leftovers(cuda_path)
        with download_utils.download_area(cuda_path, "lib") as (_archive, staging):
            _extract_wheels(wheel_paths, staging, report, cancel_event)
            if not cuda_helper.holds_required_libs(staging):
                logger.error(f"The CUDA download lacks one of {cuda_helper.REQUIRED_CUDA_LIBS}")
                raise _Stop(tr("The CUDA download didn't hold every library it needs"))
            _check_cancel(cancel_event, " before the libraries went in")
            lib = os.path.join(cuda_path, "lib")
            download_utils.replace_folder(staging, lib, lib + ".old")


def download_cuda_libraries(progress_callback=None, cancel_event=None):
    """Download and install CUDA's libraries; True when they are in place.

    *progress_callback(message, percent)* hears how it goes, a failure as a
    message at 0 % (download_utils.failure_reason); *cancel_event* (a
    threading.Event) stops it. A failure or a cancel removes only this
    attempt's own files: what is installed, by an earlier attempt or one
    running beside it, stays.
    """
    report = progress_callback or (lambda message, percent: None)
    cuda_path = cuda_helper.get_appdir_cuda_path()
    try:
        os.makedirs(cuda_path, exist_ok=True)
        with download_utils.install_turn("cuda", "CUDA"):
            _remove_leftovers(cuda_path)    # a copy cut off last time comes back first
        with tempfile.TemporaryDirectory() as temp_dir:
            _check_space(CUDA_WHEELS, temp_dir, cuda_path)
            wheel_paths = _download_wheels(CUDA_WHEELS, temp_dir, report, cancel_event)
            _install(wheel_paths, cuda_path, report, cancel_event)
    except _Stop as stop:
        if stop.args and stop.args[0]:
            report(stop.args[0], 0)
        return False
    except Exception as e:
        logger.error(f"Error downloading CUDA libraries: {e}", exc_info=True)
        report(tr("Couldn't install CUDA's libraries: {error}").format(error=e), 0)
        return False
    report(tr("CUDA libraries installed successfully!"), 100)
    return True
