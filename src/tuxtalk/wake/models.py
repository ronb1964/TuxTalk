"""The wake word's two keyword-spotting models, downloaded the first time the
wake word is turned on: a model is never kept in TuxTalk's git history.

They come from sherpa-onnx's "kws-models" release as k2-fsa published them
(Apache-2.0, confirmed by their makers for every file in sherpa-onnx issue
#3802; the text is in packaging/licenses/sherpa-onnx-kws-models-LICENSE). Each archive holds several
exports; only the four files a spotter loads are taken from it, renamed, and
each is checked against its SHA256 below before it lands, so a file that's
there is whole. "sounds" is their zipformer zh-en 3M and "pieces" their
zipformer GigaSpeech 3.3M (wake/words.py says why two)."""
import functools
import os
import tarfile
import tempfile

from tuxtalk.config import get_data_dir
from tuxtalk.download_utils import (DownloadError, fetch_file, file_sha256, space_problem,
                                    with_retries)
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.wake.spotter import FILES

logger = setup_logger(__name__)

RELEASE_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/"


class Archive:
    """One model's archive: its name, size in bytes, the tag its exports
    carry, and each file's SHA256 by the name TuxTalk gives it."""

    def __init__(self, name, size, tag, sha256):
        self.name = name
        self.size = size
        self.tag = tag
        self.sha256 = sha256

    def member(self, file) -> str:
        """The name *file* ("encoder.int8.onnx") has in the archive."""
        if file == "tokens.txt":
            return file
        part, rest = file.split(".", 1)
        return f"{part}-{self.tag}.{rest}"


ARCHIVES = {
    "sounds": Archive(
        "sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20", 32885699,
        "epoch-13-avg-2-chunk-16-left-64", {
            "tokens.txt": "2d3f32311f9b692b964da3c90e830258d3e78e013cb0c992dbfb15cd5a1a71b0",
            "encoder.int8.onnx": "408bbd740838c42d5bf6d1c5b80b3c88b616c7860b92d980328b5b068c76ae48",
            "decoder.onnx": "63a22dd60f40fff082ac3e09afa507f6787da36df76ded2fbe145fa233e22c21",
            "joiner.int8.onnx": "190d4067b4cc20b72a42a1916e69d92052000fb7051a427ebb1bc72a69207dc1",
        }),
    "pieces": Archive(
        "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01", 17626723,
        "epoch-12-avg-2-chunk-16-left-64", {
            "tokens.txt": "fd2ded4050a55d2b1578870ba8697d02371980217806b7558bd0a5cc60f3ba53",
            "encoder.int8.onnx": "1e721676515bcd42a186979733981213c66c80db680e1cc582dfedf3be76e678",
            "decoder.onnx": "f61ebd3eed3773a44d088d53dfae92dbb6aec4839f4dcaee2d402414741663a3",
            "joiner.int8.onnx": "eae9da0c7e1e6c6a3f4cc42d167899c388f6c6701b94cb96320e4f55df79624c",
        }),
}
DOWNLOAD_MB = -(-sum(a.size for a in ARCHIVES.values()) // 1024 ** 2)


def folder(model: str) -> str:
    """Where *model*'s files are kept."""
    return os.path.join(get_data_dir(), "wake-models", model)


def folders() -> dict:
    """Each model's folder, as wake_spotter.both takes them."""
    return {model: folder(model) for model in ARCHIVES}


def missing() -> tuple:
    """The models not yet downloaded."""
    return tuple(model for model in ARCHIVES
                 if not all(os.path.isfile(os.path.join(folder(model), f)) for f in FILES))


def _take_files(archive_path: str, model: str) -> None:
    """Copy *model*'s four files out of the downloaded archive at
    *archive_path* into its folder, each only once its SHA256 matched.
    Raises DownloadError when one is missing or doesn't match."""
    archive = ARCHIVES[model]
    target = folder(model)
    os.makedirs(target, exist_ok=True)
    with tarfile.open(archive_path, "r:bz2") as tar:
        members = {os.path.basename(m.name): m for m in tar.getmembers() if m.isfile()}
        for file in FILES:
            member = members.get(archive.member(file))
            if member is None:
                raise DownloadError(tr("the download had no {file}").format(file=file))
            fd, tmp = tempfile.mkstemp(dir=target, prefix=file + ".", suffix=".tmp")
            try:
                with os.fdopen(fd, "wb") as out, tar.extractfile(member) as src:
                    for chunk in iter(lambda: src.read(65536), b""):
                        out.write(chunk)
                if file_sha256(tmp) != archive.sha256[file]:
                    raise DownloadError(tr("the file didn't match its checksum"))
                os.chmod(tmp, 0o644)
                os.replace(tmp, os.path.join(target, file))
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)


def make_download_func():
    """DownloadTask function: fetch each model still missing, take its
    files and drop the archive. A failure's reason is its last report, at 0 %."""
    def download(progress_callback, cancel_event):
        """True once both models are in."""
        todo = missing()
        total = sum(ARCHIVES[model].size for model in todo)
        problem = space_problem(folder(todo[0]) if todo else ".", 2 * DOWNLOAD_MB,
                                tr("the wake word"))
        if problem:
            logger.error(problem)
            progress_callback(problem, 0)
            return False
        done = 0
        for model in todo:
            archive = ARCHIVES[model]
            path = os.path.join(os.path.dirname(folder(model)), archive.name + ".tar.bz2")

            def hook(got, _total, before=done):
                progress_callback(tr("Downloading the wake word..."),
                                  min(99, (before + got) * 99 // total))

            try:
                with_retries(functools.partial(
                    fetch_file, RELEASE_URL + archive.name + ".tar.bz2", path, timeout=60,
                    cancel_event=cancel_event, progress_hook=hook), archive.name, cancel_event)
                _take_files(path, model)
            except InterruptedError:
                return False
            except (DownloadError, tarfile.TarError, OSError) as e:
                logger.error(f"Wake word model {model} wasn't downloaded: {e}")
                progress_callback(tr("Download failed: {error}").format(error=e), 0)
                return False
            finally:
                if os.path.exists(path):
                    os.remove(path)
            done += archive.size
        logger.info("Wake word models downloaded")
        progress_callback(tr("Done"), 100)
        return True
    return download
