"""The local AI's files: llama.cpp's prebuilt llama-server (the Vulkan build,
which also carries every CPU variant: it uses the graphics card when there
is one and the processor otherwise) and one of two models (Apache 2.0,
Q4_K_M): Qwen3.5-4B, Unsloth's build (Qwen publishes no GGUF of its own),
or the smaller Qwen2.5-1.5B for a computer with little memory. What they
are, where they live, and their downloads, made only when the user turns on
a feature that needs them, so TuxTalk's package does not grow. ai_server
runs them.
"""
import math
import os
from dataclasses import dataclass

from tuxtalk import engine_process
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

LLAMA_TAG = "b11200"
LLAMA_ASSET = f"llama-{LLAMA_TAG}-bin-ubuntu-vulkan-x64.tar.gz"
LLAMA_URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_TAG}/{LLAMA_ASSET}"
# From GitHub's own digest of the release asset; the download is refused if
# it does not match, so a tampered or truncated engine is never run.
LLAMA_SHA256 = "376b003154a33bf1139302f66865fcd3dd0ce19a9b5b956dcc8b52b0962515ea"
LLAMA_SIZE_MB = 30
LLAMA_UNPACKED_MB = 90          # measured: 86 MB once unpacked


def _size_text(mb):
    """*mb* megabytes as people read a download's size: "30 MB", "1.1 GB"."""
    return f"{mb / 1000:.1f} GB" if mb >= 1000 else f"{mb} MB"


@dataclass(frozen=True)
class AiModel:
    """One model the AI can run: where it's downloaded from, its size, and
    the memory llama-server holds with it (4096-token context, on the
    processor; with a graphics card most of it moves there)."""
    repo: str
    file: str
    size_mb: int
    memory_text: str
    name: str

    @property
    def size_text(self):
        return _size_text(self.size_mb)

    @property
    def download_size_text(self):
        """What turning the AI on downloads with this model, its engine included."""
        return _size_text(self.size_mb + LLAMA_SIZE_MB)


# The settings of the features that run on the AI: while any is on, the AI
# is wanted, downloaded and running.
FEATURES = ("ai_corrections", "voice_editing", "lists_and_paragraphs")

LARGE, SMALL = "large", "small"
# Asked to change a sentence's tone, the small model changed what about 8 in
# 100 meant ("I was under a van" became "under the influence"); the large one
# kept nearly all of them. But the large one's 3 GB pushed an 8 GB laptop into
# swap until dictation stalled (#63), and the small one holds 1.4 GB.
MODELS = {
    LARGE: AiModel("unsloth/Qwen3.5-4B-GGUF", "Qwen3.5-4B-Q4_K_M.gguf", 2741, "3 GB",
                   "Qwen3.5-4B"),
    SMALL: AiModel("Qwen/Qwen2.5-1.5B-Instruct-GGUF", "qwen2.5-1.5b-instruct-q4_k_m.gguf", 1117,
                   "1.5 GB", "Qwen2.5-1.5B"),
}
# Below this much memory as computers are sold, "Automatic" picks the small
# model. The kernel reports a little less (an "8 GB" laptop about 7.6, a
# "12 GB" one about 11.5), so its figure is rounded up first.
SMALL_BELOW_GB = 12
# In the config folder once the start-up question offering the chosen model
# to someone with only the other one was asked (startup_notices): asked once
# for each.
OFFERED_FILES = {LARGE: "better-ai-model-offered", SMALL: "smaller-ai-model-offered"}
LLAMA_SIZE_TEXT = _size_text(LLAMA_SIZE_MB)


def total_memory_gb() -> float:
    """This computer's memory in GB, as the kernel counts it."""
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3


def chosen(setting=None) -> str:
    """The model to run, LARGE or SMALL, for the ai_model setting *setting*
    (None: the saved one). "auto" picks by this computer's memory."""
    if setting is None:
        from tuxtalk.config import load_config
        setting = load_config().ai_model
    if setting in MODELS:
        return setting
    return SMALL if math.ceil(total_memory_gb()) < SMALL_BELOW_GB else LARGE


def chosen_model(setting=None):
    """The AiModel chosen() picks: its name, download size and memory."""
    return MODELS[chosen(setting)]


def other(choice):
    """The model that isn't *choice*."""
    return SMALL if choice == LARGE else LARGE


def _cached(choice):
    from tuxtalk.download_utils import cached_hub_file
    model = MODELS[choice]
    return cached_hub_file(model.repo, model.file)


# The folder llama.cpp's archive unpacks to, in _engine_dir().
_SERVER_FOLDER = f"llama-{LLAMA_TAG}"


def _engine_dir():
    from tuxtalk.config import get_data_dir
    return os.path.join(get_data_dir(), "ai-engine", LLAMA_TAG)


def server_binary():
    """Where llama-server is once downloaded."""
    return os.path.join(_engine_dir(), _SERVER_FOLDER, "llama-server")


def model_path(setting=None):
    """Local path of the model to run: the chosen one (*setting*, see
    chosen()), else the other while that is all there is, so a change of
    model or an update never turns the AI off; None when neither is."""
    choice = chosen(setting)
    return _cached(choice) or _cached(other(choice))


def chosen_model_waiting(setting=None) -> bool:
    """Whether the AI runs on the other model because the chosen one hasn't
    been downloaded: Preferences and the start-up question offer it."""
    choice = chosen(setting)
    return _cached(choice) is None and _cached(other(choice)) is not None


def remove_unchosen_model(setting=None) -> None:
    """Delete the model not chosen once the chosen one is downloaded, so its
    1.1 or 2.7 GB doesn't stay on the disk. The download cache is shared:
    when its folder holds anything else (another app's file of the same
    repository, or another revision of TuxTalk's), it's all left alone."""
    from tuxtalk.download_utils import cached_repo_files, remove_cached_repo
    choice = chosen(setting)
    if _cached(choice) is None or _cached(other(choice)) is None:
        return
    spare = MODELS[other(choice)]
    if cached_repo_files(spare.repo) != [spare.file]:
        logger.info(f"Kept {spare.name}: its download folder holds other files too")
    elif remove_cached_repo(spare.repo):
        logger.info(f"Removed {spare.name}; {MODELS[choice].name} is downloaded")


def engine_installed() -> bool:
    """llama-server is downloaded. Cheap: a file check."""
    return os.access(server_binary(), os.X_OK)


def is_installed(setting=None) -> bool:
    """Engine and a model are both downloaded: file checks, and the ai_model
    setting *setting* (None: the saved one, read) for which model."""
    return engine_installed() and model_path(setting) is not None


def make_engine_download_func():
    """DownloadTask function: fetch, verify and unpack the llama.cpp engine."""
    def download(progress_callback, cancel_event):
        """Fetch, check and unpack llama.cpp's server into the engine folder,
        reporting progress; True once it's there. Another download finishing
        first is fine."""
        from tuxtalk.download_utils import (download_area, download_file, install_turn,
                                            recover_cut_off_swaps, replace_folder,
                                            restore_cut_off_swap, space_problem, unpack_tar)
        engine_dir = _engine_dir()
        recover_cut_off_swaps(engine_dir, (_SERVER_FOLDER,), "ai-engine", "the AI engine")
        if os.access(server_binary(), os.X_OK):
            progress_callback(tr("Already downloaded"), 100)
            return True
        problem = space_problem(engine_dir, LLAMA_SIZE_MB + LLAMA_UNPACKED_MB,
                                tr("the AI engine"))
        if problem:
            logger.error(problem)
            progress_callback(problem, 0)
            return False

        def hook(done, total):
            if total:
                progress_callback(tr("Downloading AI engine..."),
                                  min(95, int(done * 95 / total)))

        # Inside engine_dir: remove_other_versions clears every other folder
        # beside it, which would take a download under way with it.
        with download_area(engine_dir, LLAMA_TAG, old_names=(LLAMA_ASSET,)) as (archive, folder):
            if not download_file(LLAMA_URL, archive, timeout=60, cancel_event=cancel_event,
                                 progress_hook=hook, expected_sha256=LLAMA_SHA256,
                                 report=progress_callback):
                return False
            try:
                progress_callback(tr("Unpacking..."), 97)
                unpack_tar(archive, folder)
                with install_turn("ai-engine", tr("the AI engine")):
                    # A complete engine at every moment: removed first, a
                    # kill before the move left none.
                    for name in os.listdir(folder):
                        restore_cut_off_swap(os.path.join(engine_dir, name),
                                             os.path.join(engine_dir, f".{name}.old"))
                    if not os.access(server_binary(), os.X_OK):    # or another download did it
                        for name in os.listdir(folder):
                            replace_folder(os.path.join(folder, name),
                                           os.path.join(engine_dir, name),
                                           os.path.join(engine_dir, f".{name}.old"))
                    engine_process.remove_other_versions(os.path.dirname(engine_dir), LLAMA_TAG)
            except Exception as e:
                logger.error(f"Could not unpack the AI engine: {e}")
                progress_callback(tr("Could not unpack the download"), 0)
                return False
        progress_callback(tr("Done"), 100)
        return True
    return download


def make_model_download_func(setting=None):
    """DownloadTask function: fetch the chosen AI model (*setting*, see
    chosen()) into the Hugging Face cache, then delete the other one."""
    from tuxtalk.engines import model_download    # speech engine modules, for this download only
    model = chosen_model(setting)
    fetch = model_download.make_model_download_func("ai-cleanup", repo_id=model.repo,
                                                    only_files=(model.file,))

    def download(progress_callback, cancel_event):
        """Fetch the model; once it's here, the other one goes."""
        done = fetch(progress_callback, cancel_event)
        if done:
            remove_unchosen_model(setting)
        return done
    return download
