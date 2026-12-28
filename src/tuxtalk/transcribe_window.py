"""The "Transcribe a File" window (Tray → Transcribe a File...).

Pick or drop an audio or video file and its words come up in the window, to
copy, or to save as text or as subtitles (.srt). The work is done by
engines/file_transcribe.py, and service/transcript_history.py keeps the transcripts for next
time; this is only the window around them.

It runs as its own process, like Preferences, with its own copy of the
speech model, so dictation keeps working while a long file is transcribed.
The model stays loaded while the window is open, so a second file starts at
once, and goes away with the window. One window at a time: opening it again
brings the open one to the front.
"""
import datetime
import os
import signal
import stat
import sys
import threading
import time

# Before any engine loads, as in the dictation service: makes TuxTalk's CUDA
# download findable for a Whisper model on CUDA.
from tuxtalk.engines.cuda_preload import preload_cuda_libraries
preload_cuda_libraries()

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from tuxtalk.engines import file_transcribe as ft  # noqa: E402
from tuxtalk.service import transcript_history as history  # noqa: E402
from tuxtalk.engines.language_limit import possible_languages  # noqa: E402
from tuxtalk.desktop import identity as desktop_identity  # noqa: E402
from tuxtalk.ui import style as ui_style  # noqa: E402
from tuxtalk.i18n import ntr, tr  # noqa: E402
from tuxtalk.logger import error_without_words, setup_logger  # noqa: E402
from tuxtalk.plain_words import clock_said, date_said  # noqa: E402

logger = setup_logger(__name__)

# How long closing the window waits for the piece being transcribed: a 30 s
# piece on a slow processor, with room to spare.
CLOSE_WAIT_S = 60

TITLE = tr("Transcribe a File")
FRONT = signal.SIGUSR1
WINDOW_LOCK = "transcribe-window.lock"     # one window (single_instance.claim_window)


def pidfile_path():
    """Where the open window keeps its pid: beside its lock, in the private
    runtime folder or its fallback (single_instance). Raises OSError when
    there's neither."""
    from tuxtalk.single_instance import runtime_dir
    return os.path.join(runtime_dir(), "tuxtalk-transcribe.pid")


def _running_pid():
    """The pid of an open Transcribe a File window, or None. Its command line
    must run the window (service_launcher.interpreter_target, as for
    Preferences): a pidfile left by a crash can name a pid another program
    has since, and FRONT would end it."""
    from tuxtalk.service_launcher import interpreter_target, read_argv
    try:
        with open(pidfile_path()) as f:
            pid = int(f.read().strip())
    except (OSError, ValueError):
        return None
    argv = read_argv(pid) or []
    if pid != os.getpid() and interpreter_target(argv) == ("module", "tuxtalk.transcribe_window"):
        return pid
    return None


def _brought_forward(wait_s):
    """Whether an open window took the signal to come to the front, waiting
    up to *wait_s* seconds for one still starting (single_instance.wait_for_pid)."""
    from tuxtalk.single_instance import wait_for_pid
    other = wait_for_pid(_running_pid, wait_s)
    if other is None:
        return False
    try:
        os.kill(other, FRONT)
        return True
    except OSError:
        return False


_CLEAN_TIP = (
    tr("Takes out um, uh and words said twice, like \u201cthe the\u201d.\n"
       "Where a plain \u201cum\u201d is a word, in German or Portuguese, it stays: with\n"
       "Whisper where it hears one of those, with Parakeet when one is among your\n"
       "dictation languages.\n"
       "Untick it to see it exactly as it was heard. Copy and the saves use what's shown."))


def _languages_now():
    """The languages a transcript may be in, by the settings now
    (language_limit.possible_languages): some keep "um" as a word."""
    from tuxtalk.config import load_config
    cfg = load_config()
    return possible_languages(cfg, cfg.language)


def _saved_file_mode(path):
    """The permissions a saved transcript gets: those of the file it
    replaces, or the user's usual ones for a new file (their umask)."""
    try:
        return stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        return 0o666 & ~_umask()


def _umask():
    """This process's umask, read without changing it: os.umask sets one,
    for a moment, for every thread."""
    try:
        with open("/proc/self/status", encoding="ascii") as f:
            for line in f:
                if line.startswith("Umask:"):
                    return int(line.split()[1], 8)
    except (OSError, ValueError) as e:
        logger.info(f"Couldn't read the umask, keeping new files private: {e}")
    return 0o077


def _when(stamp):
    """"Oct 15, 2026 at 7:40 PM" for a time.time() stamp; "earlier" without one."""
    if not stamp:
        return tr("earlier")
    when = datetime.datetime.fromtimestamp(stamp)
    return tr("{date} at {clock}").format(date=date_said(when.date(), short=True),
                                          clock=clock_said(when))


def _duration(seconds):
    """3:20, or 1:02:05."""
    return ft.clock(seconds)


class TranscribeWindow:
    """The Transcribe a File window: a file chosen or dropped is decoded and
    transcribed on a thread of its own, shown in paragraphs, and can be
    copied or saved as text or subtitles. The engine stays loaded for the
    next file."""
    def __init__(self):
        """Build and show the window, empty, with its buttons and the text
        area, which takes a dropped file as the window does."""
        self.engine = None            # loaded on the first file, kept for the next
        self.engine_key = None        # the settings it was loaded by (engine_settings)
        self.pieces = []
        self.languages = frozenset()  # the transcript's languages (_on_done), for cleanup
        self.path = None
        self.busy = False
        # The text was saved to a file, so closing or a new file loses
        # nothing. A copy doesn't count: the next copy replaces it.
        self.kept = False
        self.copied = False
        # The transcript is kept under Earlier transcripts (transcript_history.
        # remember), so another file or closing the window loses nothing.
        self.remembered = False
        self._cancel = threading.Event()

        self.window = Gtk.Window(title=TITLE)
        self.window.set_default_size(680, 560)
        self.window.connect("delete-event", self._on_close)
        self.window.connect("key-press-event", self._on_key)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for side in ("start", "end", "top", "bottom"):
            getattr(box, f"set_margin_{side}")(16)
        self.window.add(box)

        box.pack_start(self._top_row(), False, False, 0)

        self.file_label = Gtk.Label(xalign=0)
        self.file_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        box.pack_start(self.file_label, False, False, 0)

        progress_row = Gtk.Box(spacing=10)
        self.progress = Gtk.ProgressBar()
        self.progress.set_valign(Gtk.Align.CENTER)
        progress_row.pack_start(self.progress, True, True, 0)
        self.cancel_btn = Gtk.Button(label=tr("Stop"))
        self.cancel_btn.connect("clicked", lambda _b: self._cancel.set())
        progress_row.pack_end(self.cancel_btn, False, False, 0)
        box.pack_start(progress_row, False, False, 0)
        self.status = Gtk.Label(xalign=0)
        self.status.set_line_wrap(True)
        box.pack_start(self.status, False, False, 0)

        box.pack_start(self._text_area(), True, True, 0)

        bottom = Gtk.Box(spacing=8)
        self.times_check = Gtk.CheckButton(label=tr("Show times"))
        self.times_check.set_tooltip_text(
            tr("Start each paragraph with where it is in the file, like [1:05]"))
        self.times_check.connect("toggled", lambda _c: self._show_text())
        bottom.pack_start(self.times_check, False, False, 0)
        self.clean_check = Gtk.CheckButton(label=tr("Remove ums and repeats"))
        self.clean_check.set_tooltip_text(_CLEAN_TIP)
        self.clean_check.connect("toggled", lambda _c: self._show_text())
        bottom.pack_start(self.clean_check, False, False, 0)
        self.srt_btn = Gtk.Button(label=tr("Save as Subtitles…"))
        self.srt_btn.set_tooltip_text(
            tr("Captions for a video: the words show up on screen while it plays.\n"
               "Saved as an .srt file next to the video; players like VLC pick it up."))
        self.srt_btn.connect("clicked", lambda _b: self._save("srt"))
        bottom.pack_end(self.srt_btn, False, False, 0)
        self.txt_btn = Gtk.Button(label=tr("Save as Text…"))
        self.txt_btn.connect("clicked", lambda _b: self._save("txt"))
        bottom.pack_end(self.txt_btn, False, False, 0)
        self.copy_btn = Gtk.Button(label=tr("Copy All"))
        self.copy_btn.connect("clicked", self._on_copy)
        bottom.pack_end(self.copy_btn, False, False, 0)
        box.pack_start(bottom, False, False, 0)

        # Dropping a file from the file manager starts it too.
        self.window.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
        self.window.drag_dest_add_uri_targets()
        self.window.connect("drag-data-received", self._on_drop)

        self.window.show_all()
        self._set_busy(False)
        self._refresh_earlier()
        self.progress.hide()
        self.cancel_btn.hide()

    def _top_row(self):
        """What the window is for, with Earlier Transcripts (self.earlier_btn,
        its menu self.earlier_menu) and Choose a File… beside it."""
        top = Gtk.Box(spacing=12)
        intro = Gtk.Label(xalign=0)
        intro.set_line_wrap(True)
        intro.set_markup(tr("Turn a recording or a video into text. Choose a file, or drop one "
                            "here. <small>It stays on this computer.</small>"))
        top.pack_start(intro, True, True, 0)
        self.choose_btn = Gtk.Button(label=tr("Choose a File…"))
        self.choose_btn.connect("clicked", self._on_choose)
        self.earlier_btn = Gtk.MenuButton()
        self.earlier_btn.set_label(tr("Earlier Transcripts"))
        self.earlier_btn.set_tooltip_text(
            ntr("Your last {count} transcript, to open again and save another way",
                "Your last {count} transcripts, to open again and save another way",
                history.MAX_RECENT).format(count=history.MAX_RECENT))
        self.earlier_menu = Gtk.Menu()
        self.earlier_btn.set_popup(self.earlier_menu)
        for button in (self.choose_btn, self.earlier_btn):
            button.set_valign(Gtk.Align.CENTER)     # a button's height, not the two lines'
            top.pack_end(button, False, False, 0)
        return top

    def _text_area(self):
        """The transcript's text (self.view) in a scroller, with the drop hint
        (self.drop_hint) over it while there's nothing to show.

        Read-only: the subtitles are built from what was heard, so an edit
        here wouldn't reach them. Copy or save it and edit it anywhere."""
        self.view = Gtk.TextView()
        self.view.set_editable(False)
        self.view.get_accessible().set_name(tr("Transcript"))
        self.view.set_cursor_visible(False)
        self.view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        for side in ("left", "right", "top", "bottom"):
            getattr(self.view, f"set_{side}_margin")(8)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_shadow_type(Gtk.ShadowType.IN)
        scrolled.add(self.view)
        # A read-only text view turns down every drop, and it's most of the
        # window, so it takes files itself (_on_view_drag_motion).
        self.view.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
        self.view.drag_dest_add_uri_targets()
        self.view.connect("drag-motion", self._on_view_drag_motion)
        self.view.connect("drag-leave", lambda w, *_a: w.drag_unhighlight())
        self.view.connect("drag-drop", self._on_view_drag_drop)
        self.view.connect("drag-data-received", self._on_view_drop)
        # Where to drop, while there's nothing to show yet.
        self.drop_hint = Gtk.Label(justify=Gtk.Justification.CENTER)
        self.drop_hint.set_markup(
            tr("<span size='large'>Drop an audio or video file here</span>\n"
               "<small>or use Choose a File…</small>"))
        self.drop_hint.set_opacity(0.6)
        self.drop_hint.set_halign(Gtk.Align.CENTER)
        self.drop_hint.set_valign(Gtk.Align.CENTER)
        overlay = Gtk.Overlay()
        overlay.add(scrolled)
        overlay.add_overlay(self.drop_hint)
        overlay.set_overlay_pass_through(self.drop_hint, True)
        return overlay

    # --- states -----------------------------------------------------------------------

    def _set_busy(self, busy):
        self.busy = busy
        self.choose_btn.set_sensitive(not busy)
        self.earlier_btn.set_sensitive(not busy and bool(self.earlier_menu.get_children()))
        have = bool(self.pieces) and not busy
        for widget in (self.copy_btn, self.txt_btn, self.srt_btn, self.times_check,
                       self.clean_check):
            widget.set_sensitive(have)
        self.cancel_btn.set_visible(busy)
        self.progress.set_visible(busy)
        self.drop_hint.set_visible(not self.pieces and not busy)

    def _shown(self):
        """The pieces as they're shown: cleaned up when that's ticked, for the
        languages taken when they came in (German's "um" stays), so the
        screen, Copy and the saves all agree."""
        if not self.clean_check.get_active():
            return self.pieces
        return ft.cleaned(self.pieces, self.languages)

    def _show_text(self):
        times = self.times_check.get_active()
        self.view.get_buffer().set_text(ft.to_text(self._shown(), times=times))

    def present(self):
        self.window.present()
        return True

    # --- choosing a file -----------------------------------------------------------------

    def _on_choose(self, _button):
        """Choose a File: ask about unsaved text first, then open the desktop's
        file dialog on audio and video and transcribe what's picked."""
        if not self._may_discard("new"):
            return
        chooser = Gtk.FileChooserNative.new(tr("Choose a recording or video"), self.window,
                                            Gtk.FileChooserAction.OPEN, None, None)
        media = Gtk.FileFilter()
        media.set_name(tr("Audio and video"))
        for ext in ft.AUDIO_EXTENSIONS + ft.VIDEO_EXTENSIONS:
            media.add_pattern(f"*.{ext}")
            media.add_pattern(f"*.{ext.upper()}")
        chooser.add_filter(media)
        anything = Gtk.FileFilter()
        anything.set_name(tr("All files"))
        anything.add_pattern("*")
        chooser.add_filter(anything)
        if self.path:
            chooser.set_current_folder(os.path.dirname(self.path))
        path = chooser.get_filename() if chooser.run() == Gtk.ResponseType.ACCEPT else None
        chooser.destroy()
        if path:
            self.start(path)

    def _on_view_drag_motion(self, view, context, _x, _y, time_):
        """Take a file anywhere over the text, as over the rest of the
        window; not while a file is running."""
        if self.busy:
            Gdk.drag_status(context, 0, time_)
            view.drag_unhighlight()
        else:
            Gdk.drag_status(context, Gdk.DragAction.COPY, time_)
            view.drag_highlight()
        return True

    def _on_view_drag_drop(self, _view, _context, _x, _y, _time):
        """GTK already asks for the file's address (Gtk.DestDefaults.DROP);
        handled here so the text view doesn't ask a second time."""
        return True

    def _on_view_drop(self, view, context, x, y, data, info, time_):
        view.drag_unhighlight()
        # The text view's own handler would only turn the file down.
        view.stop_emission_by_name("drag-data-received")
        self._on_drop(view, context, x, y, data, info, time_)

    def _on_drop(self, _widget, _context, _x, _y, data, _info, _time):
        uris = data.get_uris() or []
        if not uris or self.busy:
            return
        try:
            path, _host = GLib.filename_from_uri(uris[0])
        except GLib.Error:      # a web address, dragged from a browser
            self.status.set_text(tr("Only a file on this computer can be transcribed."))
            return
        if self._may_discard("new"):
            self.start(path)

    # --- the work, on its own thread ---------------------------------------------------------

    def start(self, path):
        if self.busy:
            return
        self.path = path
        self.pieces = []
        self.view.get_buffer().set_text("")
        self.file_label.set_markup(f"<b>{GLib.markup_escape_text(os.path.basename(path))}</b>")
        self._cancel.clear()
        self._set_busy(True)
        self.status.set_text(tr("Reading the file…"))
        self.progress.set_fraction(0.0)
        self._worker = threading.Thread(target=self._work, args=(path,), daemon=True)
        self._worker.start()

    def _work(self, path):
        """Decode and transcribe *path* on the worker thread, loading the
        engine for the current settings when they changed, and report
        progress, the result or the failure back on GTK's thread."""
        started = time.monotonic()
        try:
            sound = ft.decode(path)
            audio = sound.audio
            total = len(audio) / ft.SAMPLE_RATE
            if self._cancel.is_set():
                GLib.idle_add(self._on_done, [], total, time.monotonic() - started, True)
                return
            # Settings are read for every file: a model changed in Preferences
            # since the last one loads afresh, a language is followed by the
            # one loaded.
            from tuxtalk.config import load_config
            cfg = load_config()
            if self.engine is None or self.engine_key != ft.engine_settings(cfg):
                if self.engine is not None:
                    self.engine.close()
                    self.engine = None
                GLib.idle_add(self.status.set_text, tr("Loading the speech model…"))
                self.engine = ft.load_engine(cfg)
                self.engine_key = ft.engine_settings(cfg)
            self.engine.follow(cfg)
            if self._cancel.is_set():
                GLib.idle_add(self._on_done, [], total, time.monotonic() - started, True)
                return
            engine = self.engine
            GLib.idle_add(self.status.set_text, tr("Transcribing {length} with {engine}…").format(
                length=_duration(total), engine=engine.describe))

            def progress(done, whole):
                # Asked each time: Parakeet can leave the graphics card partway.
                GLib.idle_add(self._on_progress, done, whole, engine.describe)

            problem = None
            try:
                pieces = ft.transcribe(audio, self.engine, progress, self._cancel.is_set)
            except ft.StoppedPartway as e:
                # The error can quote what was heard: only on screen, never in the log.
                logger.error("File transcription failed partway: "
                             f"{error_without_words(e.__cause__ or e)}")
                pieces, problem = e.pieces, tr("Something went wrong: {error}").format(error=e)
            GLib.idle_add(self._on_done, pieces, total, time.monotonic() - started,
                          self._cancel.is_set() or problem is not None,
                          possible_languages(cfg, cfg.language), sound.damaged, problem)
        except (ft.NotDownloaded, ft.NoSound) as e:
            GLib.idle_add(self._on_failed, str(e) + (" " + tr(
                "Choose a model in Preferences → Dictation, or dictate once, and it downloads.")
                if isinstance(e, ft.NotDownloaded) else ""))
        except Exception as e:
            # The error can quote what was heard: only on screen, never in the log.
            logger.error(f"File transcription failed: {error_without_words(e)}")
            GLib.idle_add(self._on_failed, tr("Something went wrong: {error}").format(error=e))

    def _on_progress(self, done, whole, describe):
        self.progress.set_fraction(min(1.0, done / whole) if whole else 1.0)
        self.status.set_text(tr("Transcribing with {engine}: {done} of {length}").format(
            engine=describe, done=_duration(done), length=_duration(whole)))
        return False

    def _on_done(self, pieces, total, seconds, stopped, languages=None, damaged=0,
                 problem=None):
        """Show the finished (or stopped) transcript and say how it went,
        keeping it under Earlier Transcripts. On GTK's thread. *languages*:
        those it may be in by the settings it was transcribed with, for the
        cleanup of a piece Whisper didn't say the language of;
        *damaged*: how many bits of the file's sound couldn't be read;
        *problem*: what stopped the engine partway, said with what it did."""
        self.pieces = pieces
        self.languages = _languages_now() if languages is None else languages
        self.kept = self.copied = False
        # A re-run stopped early doesn't replace the copy kept of a run that
        # got further: a whole transcript isn't lost to a second try.
        longer = history.further_kept(self.path, pieces) if stopped else None
        self.remembered = (bool(pieces) and longer is None
                           and history.remember(self.path, pieces, total,
                                                self.languages) is not None)
        self._refresh_earlier()
        self._set_busy(False)
        self._show_text()
        logger.info(f"Transcribed a file: {total:.0f} s of sound in {seconds:.1f} s"
                    f"{' (stopped)' if stopped else ''}, {len(pieces)} pieces with speech")
        if stopped and not pieces:
            self.status.set_text(tr("Stopped."))
        elif stopped:
            self.status.set_text((f"{problem}. " if problem else "")
                                 + tr("Stopped at about {time}. What was done so far is "
                                      "below.").format(time=_duration(pieces[-1].end))
                                 + (" " + tr("The longer transcript from before is still "
                                             "under Earlier Transcripts.") if longer else ""))
        elif not pieces:
            self.status.set_text(tr("Nobody seems to talk in this file."))
        else:
            self.status.set_text(tr("Done: {length} of sound in {time}.").format(
                length=_duration(total), time=_duration(seconds))
                + (" " + tr("Some of the file's sound was damaged and is missing from the "
                            "transcript.") if damaged else "")
                + (" " + tr("It's kept under Earlier Transcripts.") if self.remembered else ""))
        return False

    def recall(self):
        """On opening: show the newest transcript kept, with every button."""
        self._refresh_earlier()
        entries = history.recent()
        if entries:
            self.show_kept(entries[0])

    def show_kept(self, entry):
        """Show a kept transcript as it was, ready to save another way."""
        if self.busy:
            return
        # One kept before its languages were saved is cleaned by today's settings.
        self.path, self.pieces = entry.path, entry.pieces
        self.languages = entry.languages or _languages_now()
        self.kept = self.copied = False
        self.remembered = True
        self.file_label.set_markup(f"<b>{GLib.markup_escape_text(entry.name)}</b>")
        said = (tr("Transcribed {when}.").format(when=_when(entry.when)) if entry.when
                else tr("Transcribed earlier."))
        self.status.set_text(said + " " + tr("It's kept under Earlier Transcripts."))
        self._set_busy(False)
        self._show_text()

    def _open_kept(self, entry):
        """Earlier Transcripts: *entry* in place of the text shown, asking
        first if that one would be lost (it couldn't be kept in the list)."""
        if self._may_discard("new"):
            self.show_kept(entry)

    def _refresh_earlier(self):
        """The Earlier Transcripts menu, as the list is now."""
        menu = self.earlier_menu
        for child in menu.get_children():
            menu.remove(child)
        entries = history.recent()
        for entry in entries:
            item = Gtk.MenuItem(label=f"{entry.name}  ·  {_when(entry.when)}")
            item.connect("activate", lambda _i, e=entry: self._open_kept(e))
            menu.append(item)
        # A list that can't be read still holds private text: it can be cleared.
        kept = bool(entries) or history.anything_kept()
        if entries:
            menu.append(Gtk.SeparatorMenuItem())
        if kept:
            clear = Gtk.MenuItem(label=tr("Clear This List…"))
            clear.connect("activate", lambda _i: self._on_clear_earlier())
            menu.append(clear)
        menu.show_all()
        self.earlier_btn.set_sensitive(not self.busy and kept)

    def _on_clear_earlier(self):
        """Clear earlier transcripts: asks first, deletes the kept copies (never
        the files saved from them), and says if any couldn't be deleted."""
        if self._ask(tr("Clear earlier transcripts?"),
                     ntr("The last {count} transcript kept here is deleted. Files you saved "
                         "aren't touched.",
                         "The last {count} transcripts kept here are deleted. Files you saved "
                         "aren't touched.", history.MAX_RECENT).format(count=history.MAX_RECENT),
                     [(tr("Cancel"), Gtk.ResponseType.CANCEL),
                      (tr("Clear"), Gtk.ResponseType.ACCEPT)]) != Gtk.ResponseType.ACCEPT:
            return
        if history.forget_all():
            self.remembered = False     # what's shown is now only here
            self.status.set_text(tr("Earlier transcripts cleared."))
        else:
            self.status.set_text(tr("Couldn't clear all the earlier transcripts. "
                                    "TuxTalk's log says why."))
        self._refresh_earlier()

    def _on_failed(self, message):
        self._set_busy(False)
        self.status.set_text(message)
        return False

    # --- copy and save --------------------------------------------------------------------

    def _on_copy(self, _button):
        # output/clipboard.py's copy outlives this window, which is a process of
        # its own: GTK's alone went with it where no clipboard manager runs.
        from tuxtalk.output.clipboard import copy_text
        buf = self.view.get_buffer()
        if not copy_text(buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)):
            self.status.set_text(tr("Couldn't copy it. Save it as text instead."))
            return
        self.copied = True
        self.status.set_text(tr("Copied. Paste it wherever you like."))

    def _save(self, kind):
        """Save what's shown as text (*kind* "txt") or subtitles ("srt"),
        asking where with the file's own folder and name offered."""
        shown = self._shown()
        content = (ft.to_srt(shown) if kind == "srt"
                   else ft.to_text(shown, times=self.times_check.get_active()) + "\n")
        title = tr("Save as subtitles") if kind == "srt" else tr("Save as text")
        chooser = Gtk.FileChooserNative.new(title, self.window, Gtk.FileChooserAction.SAVE,
                                            None, None)
        stem = os.path.splitext(os.path.basename(self.path or "transcript"))[0]
        chooser.set_current_name(f"{stem}.{kind}")
        if self.path:
            chooser.set_current_folder(os.path.dirname(self.path))
        chooser.set_do_overwrite_confirmation(True)
        target = chooser.get_filename() if chooser.run() == Gtk.ResponseType.ACCEPT else None
        chooser.destroy()
        if not target:
            return
        try:
            # A full disk mustn't cost the file being replaced.
            from tuxtalk.config import write_text_atomic
            write_text_atomic(target, content, keep_backup=False, mode=_saved_file_mode(target))
            self.kept = True
            self.status.set_text(tr("Saved {file}.").format(file=os.path.basename(target)))
        except OSError as e:
            self.status.set_text(tr("Couldn't save it: {error}").format(error=e))

    # --- closing -------------------------------------------------------------------------------

    def _ask(self, title, text, buttons):
        """A question over the window; the response of the button clicked.
        *buttons*: (label, response) pairs, the last one the default."""
        from tuxtalk.ui.message_box import show_message
        return show_message(self.window, Gtk.MessageType.QUESTION, title, text, buttons,
                            default=buttons[-1][1])

    def _may_discard(self, why):
        """Whether the text shown may go, asking first when it would be lost:
        *why* is "close" (the window is closing) or "new" (another file)."""
        if self.busy:
            if why != "close":
                return False
            return self._ask(
                tr("Stop transcribing?"),
                tr("The file isn't finished yet. Closing now loses what's been done so far."),
                [(tr("Keep Going"), Gtk.ResponseType.CANCEL),
                 (tr("Stop and Close"), Gtk.ResponseType.ACCEPT)]) == Gtk.ResponseType.ACCEPT
        # Closing asks even when the text is kept, as insurance against a
        # slip, and says it's kept, so it isn't a scare. Another file
        # loses nothing then: the text stays under Earlier Transcripts.
        if not self.pieces or self.kept or (why == "new" and self.remembered):
            return True
        if self.remembered:
            loses = tr("It's kept under Earlier Transcripts, so you can open it again.")
        elif why == "close":
            loses = tr("Closing the window loses it.")
        else:
            loses = tr("Opening another file replaces it.")
        where = (tr("You copied it, but it isn't saved to a file.") if self.copied
                 else tr("It isn't saved or copied anywhere yet."))
        answer = self._ask(
            tr("Save the text first?"),
            f"{where} {loses}",
            [(tr("Cancel"), Gtk.ResponseType.CANCEL),
             (tr("Don't Save"), Gtk.ResponseType.REJECT),
             (tr("Save as Text…"), Gtk.ResponseType.ACCEPT)])
        if answer == Gtk.ResponseType.ACCEPT:
            self._save("txt")
            return self.kept            # not if the save was cancelled or failed
        return answer == Gtk.ResponseType.REJECT

    def _on_key(self, _window, event):
        """Escape closes the window as its X does, asking first about text
        that isn't saved."""
        if event.keyval != Gdk.KEY_Escape:
            return False
        self._on_close()
        return True

    def _on_close(self, *_args):
        """Stop and quit at once, once nothing unsaved would be lost. The
        engine is closed in main() after the window is gone: closing it here
        could wait for the piece being transcribed, with the window frozen
        meanwhile."""
        if not self._may_discard("close"):
            return True                 # the window stays open
        self._cancel.set()
        self.window.hide()
        Gtk.main_quit()
        return False

    def close_engine(self):
        """Close the engine once the worker is done with it: closed mid-file,
        it finishes the piece under way (at most CLOSE_WAIT_S) and stops."""
        worker = getattr(self, "_worker", None)
        if worker is not None:
            worker.join(CLOSE_WAIT_S)
            if worker.is_alive():
                logger.info("The transcription is still busy; its engine goes when "
                            "this window's process ends")
                return
        if self.engine is not None:
            self.engine.close()


def main(argv=None):
    """Open the window, or bring the open one to the front. A file given on
    the command line starts at once."""
    argv = sys.argv[1:] if argv is None else argv
    from tuxtalk.single_instance import claim_window
    go_on, lock = claim_window(WINDOW_LOCK, _brought_forward, TITLE)
    if not go_on:
        return 0
    try:
        desktop_identity.apply()        # TuxTalk's icon on the window
        ui_style.prepare_windows()   # emoji that show, buttons clear of panels and docks
    except Exception as e:
        logger.warning(f"Couldn't set up the window's icon, emoji or size: {e}")
    window = TranscribeWindow()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, FRONT, window.present)
    try:
        with open(pidfile_path(), "w") as f:
            f.write(str(os.getpid()))
    except OSError as e:
        logger.debug(f"Transcribe a File: no pidfile ({e})")
    if argv and os.path.isfile(argv[0]):
        window.start(os.path.abspath(argv[0]))
    else:
        window.recall()
    try:
        Gtk.main()
    finally:
        try:
            if _read_pid() == os.getpid():
                os.remove(pidfile_path())
        except OSError:
            pass
        # The window has gone: the next can open while the model unloads.
        if lock is not None:
            lock.close()
        window.close_engine()
    return 0


def _read_pid():
    try:
        with open(pidfile_path()) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


if __name__ == "__main__":
    sys.exit(main())
