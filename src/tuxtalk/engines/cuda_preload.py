"""
Make TuxTalk's downloaded CUDA libraries findable, before any engine loads.

Import this and call preload_cuda_libraries() first. CTranslate2
(faster-whisper) opens libcublas by name, and TuxTalk's own CUDA folder is not
on LD_LIBRARY_PATH, so the libraries are preloaded here with RTLD_GLOBAL. When
no CUDA is usable at all, the GPU is hidden so nothing tries to load it. With
a graphics card picked in Preferences, CUDA is set to count the cards in
graphics_cards' order before it loads, and cuda_index gives the pick's number.
"""

import ctypes
import glob
import os
import subprocess
import warnings
from pathlib import Path

from tuxtalk.engines import graphics_cards
from tuxtalk.config import get_data_dir
from tuxtalk.apps.launch_env import (CUDA_HIDDEN_BY_TUXTALK, CUDA_ORDER_SET_BY_TUXTALK,
                                     USERS_CUDA_DEVICES)
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)


# (name, CUDA number) of the card _order_cards_by_pci_bus found, None when it
# set no order. cuda_index uses it rather than asking
# nvidia-smi again: a second answer that failed or timed out loaded the model
# on the first slot's card, and every wake from Power Saving waited for it.
picked_card = None


def _cuda_lib_dir():
    """Where the CUDA download unpacks to (cuda_helper.get_appdir_cuda_path's
    lib): this copy's data folder, dev or not, the private one in a Flatpak."""
    return Path(get_data_dir()) / "cuda" / "lib"


def _forget_what_tuxtalk_set():
    """Drop the CUDA settings an earlier TuxTalk process set and this one
    inherited (the service starts Preferences, which can start the service
    again), so each process decides them afresh: otherwise Automatic kept an
    old pick's card order, and a graphics card hidden while CUDA wasn't
    downloaded stayed hidden once it was."""
    for marker, variable in ((CUDA_HIDDEN_BY_TUXTALK, "CUDA_VISIBLE_DEVICES"),
                             (CUDA_ORDER_SET_BY_TUXTALK, "CUDA_DEVICE_ORDER")):
        if os.environ.pop(marker, None):
            os.environ.pop(variable, None)
    users = os.environ.pop(USERS_CUDA_DEVICES, None)
    if users is not None:
        os.environ["CUDA_VISIBLE_DEVICES"] = users


def _order_cards_by_pci_bus():
    """With a card picked in Preferences (engines/graphics_cards.py) and in the
    computer, have CUDA number the cards by PCI bus, the order graphics_cards
    lists them in, so the pick means the same card to both. Otherwise CUDA
    keeps its own order, fastest first, the card Automatic has always used.
    Must run before anything loads CUDA. A CUDA_DEVICE_ORDER the user set is
    kept; with one other than PCI_BUS_ID the pick is left out
    (cuda_index)."""
    global picked_card
    if "CUDA_DEVICE_ORDER" in os.environ:
        return
    try:
        from tuxtalk.config import load_config
        settings = load_config()
    except Exception as e:      # a settings file that won't load: CUDA's own order
        logger.info(f"Couldn't read the graphics card setting: {e}")
        return
    picked = settings.graphics_card if settings.device == "cuda" else ""
    if not picked:
        return
    index = graphics_cards.index_for(graphics_cards.cuda_cards(), picked)
    if index is None:
        return                  # taken out: Automatic's fastest card, not the first slot
    os.environ["CUDA_DEVICE_ORDER"] = "PCI_BUS_ID"
    os.environ[CUDA_ORDER_SET_BY_TUXTALK] = "1"
    picked_card = (picked, index)


def cuda_index(key, run=subprocess.run):
    """CUDA's number for the card saved as *key*: 0, CUDA's first, when
    nothing is picked or that card can't be used. The number only means that
    card while CUDA counts by PCI bus: _order_cards_by_pci_bus sets that when
    the process starts, with the card picked then and its number, used here
    as they are.
    A CUDA_DEVICE_ORDER or CUDA_VISIBLE_DEVICES the user set counts another
    way, so then they decide and the pick is left out."""
    if key == graphics_cards.AUTOMATIC:
        return 0
    order = os.environ.get("CUDA_DEVICE_ORDER")
    if os.environ.get("CUDA_VISIBLE_DEVICES") or order not in (None, "PCI_BUS_ID"):
        logger.info("CUDA_VISIBLE_DEVICES or CUDA_DEVICE_ORDER chooses the card here, "
                    "not Preferences")
        return 0
    if order is None:
        # _order_cards_by_pci_bus set no order: the card wasn't there when this process
        # started, or was picked after (a Transcribe a File window left open).
        logger.info(f"The graphics card chosen in Preferences ({key}) wasn't there, or "
                    "not chosen yet, when this TuxTalk process started; using the "
                    "automatic choice")
        return 0
    if picked_card is not None and picked_card[0] == key:
        return picked_card[1]
    picked = graphics_cards.index_for(graphics_cards.cuda_cards(run), key)
    return 0 if picked is None else picked


_forget_what_tuxtalk_set()
_order_cards_by_pci_bus()

# Decide at import time, before anything loads CUDA, whether the GPU stays visible:
#   1. TuxTalk's CUDA download exists: leave it visible.
#   2. Otherwise, if CTranslate2 already sees a GPU (system CUDA, or CUDA in a
#      dev venv on LD_LIBRARY_PATH): leave it visible.
#   3. Otherwise set CUDA_VISIBLE_DEVICES='' for CPU-only mode.
if not _cuda_lib_dir().exists():
    try:
        import ctranslate2 as _ct2
        _has_gpu = _ct2.get_cuda_device_count() > 0
        del _ct2
    except Exception as e:      # a broken CUDA driver: the processor it is
        logger.info(f"CTranslate2 couldn't count the CUDA devices: {e}")
        _has_gpu = False

    if not _has_gpu:
        if "CUDA_VISIBLE_DEVICES" in os.environ:
            os.environ[USERS_CUDA_DEVICES] = os.environ["CUDA_VISIBLE_DEVICES"]
        os.environ['CUDA_VISIBLE_DEVICES'] = ''
        os.environ[CUDA_HIDDEN_BY_TUXTALK] = '1'
        logger.info("No CUDA libraries found - forcing CPU-only mode")

    # Without TuxTalk's CUDA download, missing-CUDA-library warnings are expected noise.
    warnings.filterwarnings('ignore', message='Could not load CUDA library.*')
    warnings.filterwarnings('ignore', message='.*not found in the system path.*')

# Set once preload_cuda_libraries has run, so a second call logs nothing.
_initialized = False


def preload_cuda_libraries():
    """Preload the libraries from TuxTalk's CUDA download, once per process.

    cuda_download unpacks each wheel to cuda/lib/<package>/lib/. Loading them with
    RTLD_GLOBAL lets a later open by name (CTranslate2's) find them.
    """
    global _initialized
    if _initialized:
        return
    _initialized = True
    # With no download nothing matches: the module-level check has already
    # decided between the processor and the system's CUDA.
    lib_path = _cuda_lib_dir()

    # Globs, not one soname each: a library may also come under its full
    # version (libcublas.so.12.4.5.8). Only CUDA 12's are of use, though
    # (cuda_helper.REQUIRED_CUDA_LIBS).
    lib_patterns = [
        ("cuda_runtime", "lib", "libcudart.so.*"),
        ("cublas", "lib", "libcublas.so.*"),
        ("cublas", "lib", "libcublasLt.so.*"),
    ]

    loaded_count = 0
    for lib_folder, lib_subdir, lib_pattern in lib_patterns:
        search_path = lib_path / lib_folder / lib_subdir / lib_pattern
        matches = glob.glob(str(search_path))

        if matches:
            lib_file = matches[0]
            try:
                ctypes.CDLL(lib_file, mode=ctypes.RTLD_GLOBAL)
                loaded_count += 1
            except OSError as e:
                logger.warning(f"Failed to preload {Path(lib_file).name}: {e}")

    if loaded_count > 0:
        logger.info(f"Preloaded {loaded_count} CUDA libraries")
