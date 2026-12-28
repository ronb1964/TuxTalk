"""Show me tours: a feature taught by doing it, a few steps in a small window
with a practice box that TuxTalk really types into.

A tour's steps are in help/pages/tours.txt, written like Help's pages and filled
in the same way (the user's own keys, never a fixed F8). A step can say what
the practice box should show once it has worked (its "check"): then the
window ticks it off and Next lights up. Next always works, so a step that
doesn't suit someone never blocks the rest. The window opens in the process
that asked for it (Preferences, Help, the tray), like Help does.
"""
import re
from typing import NamedTuple

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from tuxtalk.help import text as help_text  # noqa: E402
from tuxtalk.ui import style as ui_style  # noqa: E402
from tuxtalk.config import load_config  # noqa: E402
from tuxtalk.i18n import tr  # noqa: E402
from tuxtalk.logger import setup_logger  # noqa: E402
from tuxtalk.ui.message_box import close_on_escape  # noqa: E402

logger = setup_logger(__name__)

# How Help links to a tour: <a href="tour:hands_free">.
LINK = "tour:"
# A step's check that passes on any change to the practice box, typed or
# rewritten (a voice edit replaces what's there instead of adding to it).
CHANGED = "changed"


class Step(NamedTuple):
    """One step: its *title*, what to do (*text*, Pango markup) and the
    *check* (a regular expression, CHANGED, or "" for none)."""
    title: str
    text: str
    check: str


class Tour(NamedTuple):
    """A tour: its *name* (what asks for it), *title*, the setting it
    *needs* on (a config name, or "") with *where* that is, and its steps."""
    name: str
    title: str
    needs: str
    where: str
    steps: tuple


def _parse(text):
    """The tours in *text* (tours.txt filled in), by name. "# name: Title"
    starts a tour, "## Title" a step; "needs: setting | where" and
    "check: ..." lines belong to what they follow."""
    tours, tour, step = {}, None, None

    def close_step():
        if step is not None:
            tour["steps"].append(Step(step["title"], " ".join(step["text"]), step["check"]))

    for line in text.splitlines():
        if line.startswith("## "):
            close_step()
            step = {"title": line[3:].strip(), "text": [], "check": ""}
        elif line.startswith("# "):
            close_step()
            step = None
            name, title = line[2:].split(":", 1)
            tour = {"name": name.strip(), "title": title.strip(), "needs": "", "where": "",
                    "steps": []}
            tours[tour["name"]] = tour
        elif line.startswith("needs:") and step is None:
            tour["needs"], tour["where"] = (part.strip() for part in line[6:].split("|", 1))
        elif line.startswith("check:") and step is not None:
            step["check"] = line[6:].strip()
        elif line.strip() and step is not None:
            step["text"].append(line.strip())
    close_step()
    return {name: Tour(t["name"], t["title"], t["needs"], t["where"], tuple(t["steps"]))
            for name, t in tours.items()}


def tours():
    """Every tour, by name, in this user's words (their keys)."""
    return _parse(help_text.filled_page("tours"))


def passed(step, before, now):
    """Whether *step* has worked: the practice box went from *before* to
    *now*. A pattern is looked for in what was added (all of it, when the
    earlier text was changed too)."""
    if not step.check:
        return False
    if step.check == CHANGED:
        return now != before
    added = now[len(before):] if now.startswith(before) else now
    return re.search(step.check, added) is not None


class TourWindow:
    """The window going through one tour's steps, the keyboard in the
    practice box so what's dictated lands there."""

    def __init__(self, tour):
        """The window for *tour*, on its first step; shown by show()."""
        self.tour = tour
        self.at = 0
        self.window = Gtk.Window(title=tour.title)
        self.window.set_default_size(520, -1)
        self.window.set_position(Gtk.WindowPosition.CENTER)
        ui_style.use_tuxtalk_style(self.window)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(18)
        self.window.add(box)
        self.count = Gtk.Label(xalign=0)
        self.count.get_style_context().add_class("setting-description")
        self.heading = Gtk.Label(xalign=0)
        self.heading.get_style_context().add_class("section-title")
        self.text = Gtk.Label(xalign=0, wrap=True, max_width_chars=60)
        for widget in (self.count, self.heading, self.text):
            box.pack_start(widget, False, False, 0)
        if tour.needs and not getattr(load_config(), tour.needs, False):
            needs = Gtk.Label(xalign=0, wrap=True, max_width_chars=60)
            needs.set_markup('<span color="#FF9800">' + tr(
                "Turn on <b>{where}</b> first, and click Apply there.").format(where=tour.where)
                + '</span>')
            box.pack_start(needs, False, False, 0)
        self._say_off_keys(box)
        # Tab leaves the box for the buttons, as everywhere else.
        self.practice = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False)
        self.practice.get_accessible().set_name(tr("Practice box"))
        self.practice.get_buffer().connect("changed", self._on_typed)
        scroll = Gtk.ScrolledWindow(min_content_height=110)
        scroll.add(self.practice)
        frame = Gtk.Frame(label=tr("Practice box"))
        frame.add(scroll)
        box.pack_start(frame, True, True, 0)
        self.worked = Gtk.Label(xalign=0)
        self.worked.set_markup('<span color="#4CAF50"><b>' + tr("✓ That worked.") + '</b></span>')
        self.worked.set_no_show_all(True)
        box.pack_start(self.worked, False, False, 0)
        box.pack_start(self._buttons(), False, False, 0)
        close_on_escape(self.window)
        self._show_step()

    def _say_off_keys(self, box):
        """Into *box*: what the tour says about a dictation key that is
        switched off (help_text.off_key_note), if anything."""
        steps = _parse(help_text.page("tours"))[self.tour.name].steps
        note = help_text.off_key_note(" ".join(step.text for step in steps))
        if note:
            label = Gtk.Label(xalign=0, wrap=True, max_width_chars=60)
            label.set_markup(f'<span color="#FF9800">{note}</span>')
            box.pack_start(label, False, False, 0)

    def _buttons(self):
        """Close at the left; Back and Next (Done on the last step) at the right."""
        row = Gtk.Box(spacing=8)
        close = Gtk.Button(label=tr("Close"))
        close.connect("clicked", lambda _b: self.window.destroy())
        row.pack_start(close, False, False, 0)
        # Alt and the first letter press Next and Back, from the box too.
        self.next = Gtk.Button(use_underline=True)
        self.next.connect("clicked", lambda _b: self._move(1))
        row.pack_end(self.next, False, False, 0)
        self.back = Gtk.Button(label="_" + tr("Back"), use_underline=True)
        self.back.connect("clicked", lambda _b: self._move(-1))
        row.pack_end(self.back, False, False, 0)
        return row

    @property
    def step(self):
        """The step shown."""
        return self.tour.steps[self.at]

    def _text(self):
        buffer = self.practice.get_buffer()
        return buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)

    def _show_step(self):
        """Show the step at .at, from what the practice box holds now."""
        steps = len(self.tour.steps)
        self.count.set_text(tr("{tour}, step {number} of {count}").format(
            tour=self.tour.title, number=self.at + 1, count=steps))
        self.heading.set_text(self.step.title)
        self.text.set_markup(self.step.text)
        self.back.set_sensitive(self.at > 0)
        self.next.set_label("_" + (tr("Done") if self.at == steps - 1 else tr("Next")))
        self.next.get_style_context().remove_class("suggested-action")
        self.worked.hide()
        self._describe_box()
        self.before = self._text()
        self.practice.grab_focus()

    def _describe_box(self, worked=False):
        """What a screen reader says with the practice box, which has the
        focus: the step's words, and once done, that it worked."""
        said = f"{self.step.title}. {self.text.get_text()}"
        if worked:
            said += " " + tr("✓ That worked.")
        self.practice.get_accessible().set_description(said)

    def _move(self, by):
        """Go *by* steps on (or back); on from the last step closes."""
        if self.at + by >= len(self.tour.steps):
            self.window.destroy()
            return
        self.at = max(0, self.at + by)
        self._show_step()

    def _on_typed(self, _buffer):
        """Tick the step off once the practice box shows it worked."""
        if passed(self.step, self.before, self._text()):
            self.worked.show()
            self._describe_box(worked=True)
            self.next.get_style_context().add_class("suggested-action")


def show_me(name, what):
    """A Show me button opening the tour *name*, for the setting *what*
    (said to a screen reader with it)."""
    button = Gtk.Button(label=tr("Show me"))
    # A button's height beside a taller number box or line of text.
    button.set_valign(Gtk.Align.CENTER)
    button.set_tooltip_text(tr("A short practice run, with a box to try it in"))
    button.get_accessible().set_name(tr("Show me {what}").format(what=what))
    button.connect("clicked", lambda _b: show(name))
    return button


def show(name):
    """Open the tour called *name* (tours.txt); returns its TourWindow, or
    None when there's no such tour."""
    tour = tours().get(name)
    if tour is None:
        logger.warning(f"No tour called {name!r}")
        return None
    window = TourWindow(tour)
    window.window.show_all()
    window.window.present()
    GLib.idle_add(window.practice.grab_focus)
    return window
