"""Closing the download window must stop the downloads it started.

Each task carries a threading.Event that the download loop checks between
chunks. The per-task Cancel button sets it, and closing the window must too;
otherwise multi-gigabyte downloads carry on in background threads writing to
disk, invisible, uncancellable, and reported to the caller as failures.
"""
import pytest
from gi.repository import Gtk

from tuxtalk.ui.download_progress_dialog import DownloadTask, UnifiedDownloadDialog


def _task(name="CUDA Libraries"):
    return DownloadTask(name=name, size_text="~1.4GB",
                        download_func=lambda cb, ev: True)


def test_closing_the_window_cancels_unfinished_tasks():
    dlg = UnifiedDownloadDialog.__new__(UnifiedDownloadDialog)
    running, done = _task("CUDA Libraries"), _task("large-v3 AI Model")
    done.completed = True
    dlg.tasks = [running, done]

    dlg._cancel_unfinished_tasks()

    assert running.cancel_event.is_set(), "download kept running after the window closed"


def test_closing_the_window_leaves_finished_tasks_alone():
    """A completed download must not be marked cancelled on the way out."""
    dlg = UnifiedDownloadDialog.__new__(UnifiedDownloadDialog)
    done = _task()
    done.completed = True
    done.success = True
    dlg.tasks = [done]

    dlg._cancel_unfinished_tasks()

    assert not done.cancelled
    assert done.success is True


class _Accessible:
    def set_name(self, name):
        pass


class _Widget:
    def __init__(self):
        self.markup = []
        self.labels = []

    def set_markup(self, text):
        self.markup.append(text)

    def set_label(self, text):
        self.labels.append(text)

    def set_sensitive(self, value):
        pass

    def set_tooltip_text(self, text):
        pass

    def get_accessible(self):
        return _Accessible()

    def set_fraction(self, value):
        pass

    def set_text(self, value):
        pass

    def show(self):
        pass

    def grab_focus(self):
        pass


def _dialog_with_widgets(monkeypatch, task):
    import tuxtalk.ui.download_progress_dialog as dpd
    monkeypatch.setattr(dpd.GLib, "idle_add", lambda fn, *a: fn(*a))
    monkeypatch.setattr(dpd.GLib, "timeout_add", lambda ms, fn, *a: None)
    dlg = UnifiedDownloadDialog.__new__(UnifiedDownloadDialog)
    dlg.tasks = [task]
    dlg.all_completed = False
    dlg.dialog = None
    dlg.task_widgets = {task: {"status": _Widget(), "cancel_btn": _Widget(),
                               "progress": _Widget()}}
    return dlg


def test_a_cancelled_task_is_not_relabelled_failed(monkeypatch):
    task = _task()
    dlg = _dialog_with_widgets(monkeypatch, task)

    dlg._cancel_task(task)
    dlg._mark_task_complete(task, False)

    widgets = dlg.task_widgets[task]
    assert "Cancelled" in widgets["status"].markup[-1]
    assert widgets["cancel_btn"].labels[-1] == "Cancelled"


def test_progress_reported_after_cancel_doesnt_bring_back_downloading(monkeypatch):
    """The download notices Cancel only between chunks, and reports once
    more meanwhile; the status mustn't flip back to "Downloading..."."""
    task = _task()
    dlg = _dialog_with_widgets(monkeypatch, task)

    dlg._cancel_task(task)
    dlg._update_task_progress(task, "Downloading...", 40)

    assert "Cancelled" in dlg.task_widgets[task]["status"].markup[-1]


def test_progress_text_is_escaped(monkeypatch):
    """An error like '<urlopen error ...>' is not valid Pango markup."""
    task = _task()
    dlg = _dialog_with_widgets(monkeypatch, task)

    dlg._update_task_progress(task, "Failed: <urlopen error> & more", 0)

    assert "&lt;urlopen error&gt; &amp; more" in dlg.task_widgets[task]["status"].markup[-1]


def test_a_failed_download_shows_why(monkeypatch):
    """CUDA's "Not enough disk space" was replaced at once by "Failed"."""
    task = _task()
    dlg = _dialog_with_widgets(monkeypatch, task)
    dlg._update_task_progress(task, "Downloading cublas... 40%", 40)
    dlg._update_task_progress(task, "Not enough disk space to install: need ~2.9 GB", 0)

    dlg._mark_task_complete(task, False)

    assert "❌ Not enough disk space to install" in dlg.task_widgets[task]["status"].markup[-1]


def test_a_failure_with_no_reason_just_says_failed(monkeypatch):
    task = _task()
    dlg = _dialog_with_widgets(monkeypatch, task)
    dlg._update_task_progress(task, "Downloading cublas... 40%", 40)

    dlg._mark_task_complete(task, False)

    assert "❌ Failed" in dlg.task_widgets[task]["status"].markup[-1]


def test_closing_the_window_drops_its_widgets(monkeypatch):
    """Downloads that finish after the window is gone must not touch it."""
    class FakeGtkDialog:
        def show_all(self): pass
        def run(self): return 0
        def destroy(self): pass

    task = _task()
    dlg = UnifiedDownloadDialog(title="t")
    dlg.add_task(task)
    monkeypatch.setattr(dlg, "_build_dialog",
                        lambda: (setattr(dlg, "dialog", FakeGtkDialog()),
                                 dlg.task_widgets.update({task: {}})))
    monkeypatch.setattr(dlg, "_run_task", lambda t: None)

    dlg.run()

    assert dlg.dialog is None
    assert dlg.task_widgets == {}


def test_the_stylesheet_only_reaches_the_download_dialog():
    import re
    import tuxtalk.ui.download_progress_dialog as dpd
    selectors = re.findall(rb"^\s*([^{}\n]+?)\s*\{", dpd._CSS, re.MULTILINE)
    assert selectors
    for selector in selectors:
        assert selector.startswith(b"." + dpd._STYLE_CLASS.encode()), selector


def test_work_that_cant_stop_offers_no_cancel_and_isnt_called_cancelled():
    """The GNOME extension's install ignores Cancel and is a moment long:
    Cancel said "Cancelled" while it went on, and Setup Complete then left
    out "log out and back in"."""
    install = DownloadTask(name="GNOME Extension", size_text="~10KB",
                           download_func=lambda cb, ev: True, can_stop=False)
    dlg = UnifiedDownloadDialog(title="t")
    dlg.add_task(install)
    frame = dlg._create_task_widget(install)
    try:
        button = dlg.task_widgets[install]["cancel_btn"]
        assert not button.get_sensitive() and button.get_label() == "Can't stop"
        assert button.get_tooltip_text()
        dlg._cancel_unfinished_tasks()            # the window closed meanwhile
        assert not install.cancelled and not install.cancel_event.is_set()
    finally:
        frame.destroy()


def test_escape_doesnt_close_the_window_on_work_that_cant_stop(monkeypatch):
    """Escape or the X ended the window while the extension went on
    installing, and its result came back as not done."""
    from gi.repository import Gtk
    install = DownloadTask(name="GNOME Extension", size_text="~10KB",
                           download_func=lambda cb, ev: True, can_stop=False)
    dlg = UnifiedDownloadDialog(title="t")
    dlg.add_task(install)
    answers = []

    class Window:
        def show_all(self):
            pass

        def run(self):
            if not answers:                      # Escape, mid-install
                answers.append("escape")
                return Gtk.ResponseType.DELETE_EVENT
            install.completed = install.success = True   # it finishes...
            answers.append("closed when done")           # ...and the timer closes it
            return Gtk.ResponseType.OK

        def destroy(self):
            pass
    monkeypatch.setattr(dlg, "_build_dialog", lambda: setattr(dlg, "dialog", Window()))
    monkeypatch.setattr(dlg, "_run_task", lambda task: None)
    results = dlg.run()
    assert answers == ["escape", "closed when done"]
    assert results["GNOME Extension"]["success"] is True


class _Window:
    """The Gtk.Dialog under a download window: its answers and buttons."""

    def __init__(self):
        self.responses, self.buttons = [], []

    def response(self, value):
        self.responses.append(value)

    def add_button(self, label, response):
        self.buttons.append((label, response))
        return _Widget()


@pytest.fixture
def window(monkeypatch):
    """A one-task download window: (dialog, its task, the timers it set)."""
    timers = []
    task = _task()
    dlg = _dialog_with_widgets(monkeypatch, task)
    monkeypatch.setattr("tuxtalk.ui.download_progress_dialog.GLib.timeout_add",
                        lambda ms, fn, *a: timers.append(ms))
    dlg.dialog = _Window()
    return dlg, task, timers


def test_cancel_closes_the_window_at_once(window):
    """Not once the download notices: a request or a wait before a retry
    kept the window up after Cancel."""
    from gi.repository import Gtk
    dlg, task, timers = window
    dlg._cancel_task(task)
    assert dlg.dialog.responses == [Gtk.ResponseType.CANCEL]


def test_a_failed_download_keeps_its_window_open_with_a_close_button(window):
    """It closed by itself after 1.5 s, before its reason could be read."""
    from gi.repository import Gtk
    dlg, task, timers = window
    dlg._update_task_progress(task, "Download failed: Connection refused", 0)
    dlg._mark_task_complete(task, False)
    assert timers == [] and dlg.dialog.responses == []
    assert dlg.dialog.buttons == [("Close", Gtk.ResponseType.OK)]


def test_a_finished_download_closes_once_complete_has_shown(window):
    dlg, task, timers = window
    dlg._mark_task_complete(task, True)
    assert timers == [1500] and dlg.dialog.buttons == []


# --- run_downloads: every download window's caller reads the same answer --------

@pytest.mark.parametrize("outcomes, arrived, answer", [
    ({"a": (True, False), "b": (True, False)}, True, True),
    ({"a": (True, False), "b": (True, False)}, False, None),   # says done, files not there
    ({"a": (True, False), "b": (False, True)}, True, False),   # one cancelled
    ({"a": (False, False), "b": (True, False)}, True, None),   # one failed
])
def test_run_downloads_tells_done_cancelled_and_failed_apart(monkeypatch, outcomes, arrived,
                                                             answer):
    """True only when the files are really there; a cancel is never told as
    a failure (no error box after the user's own Cancel)."""
    from tuxtalk.ui import download_progress_dialog as dpd

    class Window:
        def __init__(self, parent=None, title=None, description=None):
            self.names = []

        def add_task(self, task):
            self.names.append(task.name)

        def run(self):
            return {n: {"success": outcomes[n][0], "cancelled": outcomes[n][1]}
                    for n in self.names}
    monkeypatch.setattr(dpd, "UnifiedDownloadDialog", Window)
    assert dpd.run_downloads(None, "t", "d", [_task("a"), _task("b")],
                             arrived=lambda: arrived) is answer


def test_the_cuda_download_says_why_it_failed_once(monkeypatch):
    """The shared window shows a failure's reason and waits for Close; the
    same reason in a box after it was said twice. A Cancel shows nothing
    more; a failure with no reason in the window gets the box."""
    from tuxtalk.ui import download_progress_dialog as dpd
    said = []
    monkeypatch.setattr(dpd, "_say_how_the_cuda_download_went",
                        lambda parent, ok, then: said.append(ok))

    def window(answer, last_report):
        def run(parent, title, text, tasks):
            tasks[0].last_report = last_report
            return answer
        monkeypatch.setattr(dpd, "run_downloads", run)
    window(False, ("Downloading...", 40))
    assert dpd.show_cuda_download_dialog() is None and said == []
    window(None, ("Not enough disk space: 1.4 GB needed", 0))
    assert dpd.show_cuda_download_dialog() is False and said == []
    window(None, ("Downloading...", 40))
    assert dpd.show_cuda_download_dialog() is False and said == [False]


def test_a_cuda_failure_the_window_couldnt_explain_says_where_to_try_again(monkeypatch):
    from tuxtalk.ui import download_progress_dialog as dpd, message_box
    said = []
    monkeypatch.setattr(message_box, "show_message",
                        lambda parent, kind, title, text, **k: said.append((title, text)))
    dpd._say_how_the_cuda_download_went(None, False, None)
    assert said[0][0] == "Download Failed"
    assert said[0][1].startswith("Could not download CUDA libraries.")
    assert "Preferences → Dictation" in said[0][1]


def test_a_screen_reader_can_tell_each_downloads_bar_and_cancel_apart():
    """Two downloads in one window read as "Cancel", "Cancel" and two bare
    percentages."""
    dlg = UnifiedDownloadDialog.__new__(UnifiedDownloadDialog)
    dlg.task_widgets = {}
    engine, model = _task("Graphics engine"), _task("Speech model")
    window = Gtk.Box()      # holds them, as the window does
    for task in (engine, model):
        window.add(dlg._create_task_widget(task))
    names = [(dlg.task_widgets[t]["cancel_btn"].get_accessible().get_name(),
              dlg.task_widgets[t]["progress"].get_accessible().get_name())
             for t in (engine, model)]
    assert names == [("Cancel Graphics engine", "Graphics engine"),
                     ("Cancel Speech model", "Speech model")]


def test_a_finished_download_no_longer_reads_as_its_cancel(monkeypatch):
    """The button shows Done or Failed, and a screen reader read "Cancel
    Speech model" still."""
    dlg = UnifiedDownloadDialog.__new__(UnifiedDownloadDialog)
    dlg.task_widgets = {}
    done, failed = _task("Speech model"), _task("Graphics engine")
    for task in (done, failed):
        dlg._create_task_widget(task)
    monkeypatch.setattr(dlg, "_check_all_complete", lambda: None)
    monkeypatch.setattr("tuxtalk.ui.download_progress_dialog.GLib.idle_add", lambda fn: fn())
    dlg._mark_task_complete(done, True)
    dlg._mark_task_complete(failed, False)
    assert [dlg.task_widgets[t]["cancel_btn"].get_accessible().get_name()
            for t in (done, failed)] == ["Speech model done", "Graphics engine failed"]


def test_the_extension_task_shows_why_its_install_failed(monkeypatch):
    """A checksum or turn-on failure read only "Installation failed"."""
    from tuxtalk.ui import download_progress_dialog
    from tuxtalk.desktop import extension_helper
    tasks, said = [], []
    monkeypatch.setattr(UnifiedDownloadDialog, "run", lambda self: tasks.extend(self.tasks))

    def install(report):
        report("Could not verify the extension download", 0)
        return False
    monkeypatch.setattr(extension_helper, "install_extension", install)
    download_progress_dialog.show_unified_download_dialog(extension=True)
    assert tasks[0].download_func(lambda message, percent: said.append(message),
                                  tasks[0].cancel_event) is False
    assert said == ["Could not verify the extension download"]
