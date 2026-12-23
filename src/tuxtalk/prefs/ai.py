"""The tickboxes that turn on Preferences' features running on the local AI:
self-corrections (Text tab), voice editing and lists and paragraphs (Labs).
One download serves them all, so the first box ticked downloads the AI,
after asking, and a box is ticked only while its files are here."""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from tuxtalk.ai import download as ai_download
from tuxtalk.ui.download_progress_dialog import DownloadTask, run_downloads
from tuxtalk.i18n import tr
from tuxtalk.ui.message_box import show_message
from tuxtalk.prefs.tab import Tab


def ai_model(config):
    """The AI model the ai_model setting picks (ai_download.AiModel)."""
    return ai_download.chosen_model(config.get("ai_model", "auto"))


class AiSwitch(Tab):
    """The AI's tickboxes, on whichever tabs they are, made by add()."""

    def __init__(self, win):
        super().__init__(win)
        self.checks = {}        # setting: its tickbox

    def add(self, key, label, question):
        """A tickbox for setting *key* that asks *question* before the AI's
        first download. Shown ticked only if the download is present: with
        the files gone, an unticked box is the truth, and ticking it
        downloads them again."""
        check = Gtk.CheckButton(label=label)
        check.set_active(bool(self.config.get(key, False)) and ai_download.is_installed())
        check.connect("toggled", self.toggled, key, question)
        self.checks[key] = check
        return check

    def toggled(self, check, key, question):
        """Turn an option that needs the local AI on or off.

        Turning it on the first time downloads the engine and model, after the
        user agrees to the size. If they decline, or the download fails or is
        cancelled, the box goes back to unticked so the setting never claims to
        be on while it cannot work.
        """
        if not check.get_active():
            self.update_config(key, False)
            return
        setting = self.config.get("ai_model", "auto")
        # With only the model not chosen here (the larger one, on a computer
        # that's now short of memory for it), the chosen one comes first.
        if ai_download.is_installed() and not ai_download.chosen_model_waiting(setting):
            self.update_config(key, True)
            return
        if not self._agreed(question):
            self._untick(check, key)
            return

        with self.win.busy():           # as the speech models' downloads
            result = run_downloads(
                self.window, tr("Downloading the AI"),
                tr("One-time download. Everything runs on this computer."),
                [DownloadTask(tr("AI engine"), ai_download.LLAMA_SIZE_TEXT,
                              ai_download.make_engine_download_func()),
                 DownloadTask(tr("AI model"), ai_model(self.config).size_text,
                              ai_download.make_model_download_func(setting))],
                arrived=lambda: (ai_download.is_installed()
                                 and not ai_download.chosen_model_waiting(setting)))
        if result:
            self.update_config(key, True)
            # The other option's box showed unticked while the files were
            # missing; the download mustn't turn it on behind that box, even
            # after Cancel (the download stays).
            for other_key, other in self.checks.items():
                if other_key != key and not other.get_active():
                    self.win.save_now({other_key: False})
            return
        self._untick(check, key)
        if result is None:
            show_message(self.window, Gtk.MessageType.ERROR, tr("The AI download did not finish"),
                         tr("Check your internet connection and try turning the option on again."))

    def _agreed(self, question):
        """Whether the user agrees to the download *question* asks about."""
        model = ai_model(self.config)
        if ai_download.engine_installed():
            text = tr("This downloads an AI model ({model}, {size}). It is a one-time download, "
                      "and the AI needs about {memory} of memory while it's on.\n\n"
                      "Everything runs on this computer. Your dictation is never sent anywhere.")
        else:
            text = tr("This downloads an AI model ({model}, {size}) and the llama.cpp engine "
                      "that runs it ({engine_size}). It is a one-time download, and the AI "
                      "needs about {memory} of memory while it's on.\n\n"
                      "Everything runs on this computer. Your dictation is never sent anywhere.")
        return show_message(
            self.window, Gtk.MessageType.QUESTION, question,
            text.format(model=model.name, size=model.size_text, memory=model.memory_text,
                        engine_size=ai_download.LLAMA_SIZE_TEXT),
            [(tr("Cancel"), Gtk.ResponseType.CANCEL), (tr("Download"), Gtk.ResponseType.OK)],
            default=Gtk.ResponseType.OK) == Gtk.ResponseType.OK

    def _untick(self, check, key):
        """Put an AI box back to unticked without turning the AI on or off."""
        check.handler_block_by_func(self.toggled)
        check.set_active(False)
        check.handler_unblock_by_func(self.toggled)
        self.update_config(key, False)
