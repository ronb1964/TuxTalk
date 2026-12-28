"""
The dialogs for setting up the Vulkan graphics engine (engines/whisper_vulkan.py).

Shared by Preferences (the Device dropdown, the Large-v3 prompt) and the tray
(the Recommended preset on a graphics card), so every route to Vulkan asks the
same questions, downloads the same way, and runs the same speed check.
"""
import functools
import threading

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib
from tuxtalk.ui.message_box import show_message

from tuxtalk.engines import whisper_vulkan as wv
from tuxtalk.download_utils import failure_reason
from tuxtalk.i18n import number, tr
from tuxtalk.engines.cuda_download import DOWNLOAD_SIZE_TEXT as CUDA_SIZE_TEXT
from tuxtalk.logger import setup_logger
from tuxtalk.plain_words import listed
from tuxtalk.engines.recommend import model_title

logger = setup_logger(__name__)

LIGHT, FULL = "vulkan", "cuda"


# These boxes also open from the tray, with no TuxTalk window to stay over.
message = functools.partial(show_message, keep_above=True)


def choose_light_or_full(parent, model):
    """NVIDIA without CUDA: Light (Vulkan) or Full (CUDA) for *model*?
    Returns LIGHT, FULL, or None for Cancel."""
    name, vulkan_size = model_title(model), wv.MODEL_FILES[model][1]
    response = message(
        parent, Gtk.MessageType.QUESTION, tr("{model} needs your graphics card").format(model=name),
        tr("There are two ways to set it up:\n\n"
           "  • Light (Vulkan): a {engine} graphics engine plus\n"
           "    {model} in its format ({size}).\n"
           "    About as fast as CUDA in our tests.\n\n"
           "  • Full (CUDA): NVIDIA's CUDA libraries ({cuda}) plus the model.\n"
           "    TuxTalk's long-standing NVIDIA setup.\n\n"
           "Either is a one-time download.").format(
            engine=wv.ENGINE_SIZE_TEXT, model=name, size=vulkan_size, cuda=CUDA_SIZE_TEXT),
        [(tr("Cancel"), Gtk.ResponseType.CANCEL), (tr("Light (Vulkan)"), Gtk.ResponseType.APPLY),
         (tr("Full (CUDA)"), Gtk.ResponseType.YES)])
    return {Gtk.ResponseType.APPLY: LIGHT, Gtk.ResponseType.YES: FULL}.get(response)


def _missing_files(model):
    """[(DownloadTask, what it is, for the question)] for the engine and
    *model*'s whisper.cpp file, those not downloaded yet."""
    from tuxtalk.ui.download_progress_dialog import DownloadTask
    missing = []
    # Engine build 1 (0.12.0 to 0.13.1) can't run Parakeet, so it's fetched
    # again, as a superset, the first time someone sets Parakeet up.
    if not wv.is_engine_installed(model):
        missing.append((DownloadTask(tr("Graphics engine"), wv.ENGINE_SIZE_TEXT,
                                     wv.make_engine_download_func(model)),
                        tr("the graphics engine ({size})").format(size=wv.ENGINE_SIZE_TEXT)))
    if wv.model_path(model) is None:
        missing.append((DownloadTask(tr("Speech model"), wv.MODEL_FILES[model][1],
                                     wv.make_model_download_func(model)),
                        tr("the {model} model in the format it uses ({size})").format(
                            model=model_title(model), size=wv.MODEL_FILES[model][1])))
    return missing


def _download(parent, tasks, model):
    """Run *tasks* in one download window: (engine and model here now, cancelled)."""
    from tuxtalk.ui.download_progress_dialog import run_downloads
    result = run_downloads(parent, tr("Setting Up Vulkan"),
                           tr("One-time download. Everything runs on this computer."), tasks,
                           arrived=lambda: wv.is_installed(model))
    return bool(result), result is False


def fetch_files(parent, model):
    """Download the engine and *model*'s whisper.cpp file that aren't here
    yet, without asking: (both here now, cancelled)."""
    tasks = [task for task, _what in _missing_files(model)]
    return _download(parent, tasks, model) if tasks else (True, False)


def ensure_files(parent, model, confirm):
    """Make sure the engine and *model*'s whisper.cpp file are downloaded.
    True when both are there."""
    missing = _missing_files(model)
    if not missing:
        return True
    if confirm:
        answer = message(
            parent, Gtk.MessageType.QUESTION, tr("Set up your graphics card with Vulkan?"),
            tr("TuxTalk needs a one-time download: {files}.\n\nAfterwards TuxTalk checks "
               "whether your graphics chip is really faster than your processor, and only uses "
               "it if it is. Everything runs on this computer.").format(
                files=listed([w for _t, w in missing])),
            buttons=Gtk.ButtonsType.OK_CANCEL)
        if answer != Gtk.ResponseType.OK:
            return False
    tasks = [task for task, _what in missing]
    ok, cancelled = _download(parent, tasks, model)
    # A download that said why showed it in its window, which waited for Close.
    explained = any(failure_reason(*task.last_report) for task in tasks)
    if not ok and not cancelled and not explained:
        message(parent, Gtk.MessageType.ERROR, tr("The download did not finish"),
                tr("Check your internet connection and try again."))
    return ok


# How long the speed check runs before the spinner offers a way out. A hung
# graphics driver can keep it going for many minutes (each run has a 5-minute
# timeout), and a modal window with no way to close it traps the user.
_STOP_OFFER_MS = 90_000


def _wait_dialog(parent, work):
    """Run *work* on a thread behind a modal "Checking Speed" spinner.

    It can't be closed at first, so a stray Escape doesn't cut the check
    short. Once it runs long, a Stop button appears and Escape works too; the
    caller then finds no result and keeps the processor.
    """
    waiting = Gtk.Dialog(title=tr("Checking Speed"), transient_for=parent, modal=True)
    waiting.set_deletable(False)
    waiting.set_keep_above(True)
    box = waiting.get_content_area()
    box.set_spacing(12)
    box.set_border_width(18)
    row = Gtk.Box(spacing=12)
    spinner = Gtk.Spinner()
    spinner.start()
    row.pack_start(spinner, False, False, 0)
    label = Gtk.Label(label=tr("Checking how fast your graphics chip is compared to your\n"
                               "processor. This can take up to a minute."), xalign=0)
    row.pack_start(label, False, False, 0)
    box.add(row)
    waiting.show_all()
    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    state = {"closed": False, "stoppable": False}

    def poll():
        if state["closed"]:
            return False
        if thread.is_alive():
            return True
        waiting.response(Gtk.ResponseType.OK)
        return False

    def offer_stop():
        if not state["closed"] and thread.is_alive():
            state["stoppable"] = True
            label.set_text(tr("This is taking longer than it should. You can stop it\n"
                              "and keep using the processor."))
            waiting.add_button(tr("Stop"), Gtk.ResponseType.CANCEL).show()
        return False

    # set_deletable(False) only hides the title-bar X: Escape and Alt+F4 still
    # send delete-event, which would end run() while the work goes on. It is
    # refused until the work is done or the Stop button has been offered.
    waiting.connect("delete-event", lambda *_: thread.is_alive() and not state["stoppable"])
    GLib.timeout_add(200, poll)
    GLib.timeout_add(_STOP_OFFER_MS, offer_stop)
    waiting.run()
    state["closed"] = True
    waiting.destroy()


def _remember_speed_result(processor_won):
    """Save whether the processor won (vulkan_slower), so engines/recommend.py stops
    proposing a graphics chip that lost."""
    try:
        from tuxtalk.config import load_config, save_changes
        if load_config().vulkan_slower != processor_won:
            save_changes(vulkan_slower=processor_won)
    except Exception as e:
        # Only the advice suffers: the graphics chip may be proposed again.
        logger.warning(f"Couldn't save the speed check's result: {e}")


def run_speed_check(parent, model, card=None):
    """Time the graphics chip against the processor on a short sample, tell
    the user the result, and return True if the graphics chip should be used,
    False if the processor won, or None when nothing was measured (Stop, an
    error, no graphics chip): the processor is kept then too. *card* is the
    graphics card to time (graphics_cards), the saved one when None."""
    if card is None:
        from tuxtalk.config import load_config
        card = load_config().graphics_card
    result = {}
    cancel = threading.Event()

    def work():
        try:
            device = wv.find_device(card)
            if device is None:
                result["error"] = tr("TuxTalk couldn't find a graphics chip it can use.")
            else:
                result["times"] = wv.speed_check(model, device, cancel=cancel)
        except Exception as e:      # shown to the user, who keeps the processor
            logger.warning(f"The speed check didn't work: {e}")
            result["error"] = tr("The speed check didn't work: {error}").format(error=e)

    _wait_dialog(parent, work)
    cancel.set()        # after Stop, ends the run still going in the background

    times = result.get("times")
    if times is None:
        message(parent, Gtk.MessageType.WARNING, tr("Keeping the processor"),
                result.get("error") or tr("The speed check was interrupted."))
        return None
    gpu, cpu = times
    if wv.graphics_is_worth_it(gpu, cpu):
        _remember_speed_result(False)
        message(parent, Gtk.MessageType.INFO, tr("Your graphics chip is faster"),
                tr("It transcribed the test in {gpu} seconds, your processor in {cpu}, about "
                   "{times} times faster. TuxTalk will use your graphics chip.").format(
                    gpu=number(gpu, 1), cpu=number(cpu, 1), times=number(cpu / gpu)))
        return True
    _remember_speed_result(True)
    message(parent, Gtk.MessageType.INFO, tr("Your processor is faster here"),
            tr("Your processor transcribed the test in {cpu} seconds and your graphics chip in "
               "{gpu}. The graphics built into some processors is too small to help, so TuxTalk "
               "will keep using the processor.").format(cpu=number(cpu, 1), gpu=number(gpu, 1)))
    return False


def set_up(parent, model, confirm=True, card=None):
    """Download and speed-check the Vulkan engine for *model* on *card*
    (run_speed_check). True if TuxTalk should use the graphics chip."""
    if not wv.supports_model(model):
        # A model with no file in whisper.cpp's format can't run through Vulkan.
        message(parent, Gtk.MessageType.INFO, tr("Pick another model first"),
                tr("{model} can't run on your graphics chip through Vulkan.\n\nTo use your "
                   "graphics chip, choose Parakeet or a Whisper model (Small, Medium or "
                   "Large-v3) and then choose Vulkan again.").format(model=model_title(model)))
        return False
    if not ensure_files(parent, model, confirm):
        return False
    return run_speed_check(parent, model, card)
