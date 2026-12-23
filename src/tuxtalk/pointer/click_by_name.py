"""Clicking by name: "click Save" presses the thing called that in the
window with the focus, "show numbers" puts a number beside everything that
can be clicked there, and "click seven" (or "seven") presses number seven.
"click Close" with two things called Close numbers just those two.

What's in the window comes from the accessibility bus (click_targets), the
name is matched by click_match, the numbers drawn by click_numbers. It runs
on the dictation worker like every voice command (voice_actions); the
numbers belong to GTK's thread. Where the window doesn't tell what's in it,
the mouse grid is the way, and the notes say so.
"""
import threading
import time
import unicodedata

from gi.repository import GLib

from tuxtalk.desktop import atspi_helper, focused_window
from tuxtalk.service import delivery, gtk_loop, notices
from tuxtalk.output import keyboard_layout, keyboard_output, backends as output_backends
from tuxtalk.commands import window_actions
from tuxtalk.audio import beeps
from tuxtalk.pointer import click_match, click_numbers, click_targets, mouse_grid
from tuxtalk.pointer.click_phrases import NumbersRequest
from tuxtalk.commands.command_notices import say, say_focus_unknown
from tuxtalk.logger import setup_logger
from tuxtalk.pointer.mouse_phrases import MAX_NUMBER

logger = setup_logger(__name__)

# How long a look through the window, or a press, may take: a big web page
# answers in a few tenths of a second.
LOOK_S = 2.0
# How often the window with the focus is asked about while numbers show.
FOCUS_CHECK_S = 0.5
# How long an entry whose name was typed may take to say it's selected.
SELECTED_WITHIN_S = 1.0


def showing() -> bool:
    """Whether numbers are on the screen, so a number alone picks one."""
    return click_numbers.showing()


def hide(reason: str, wait: bool = True) -> None:
    """Take the numbers down; *reason* is for the log. Without *wait* they
    go on GTK's thread's next turn: the hotkey loop must never wait on it."""
    if click_numbers.showing():
        logger.info(f"Click numbers hidden: {reason}")
        if wait:
            gtk_loop.call(click_numbers.hide)
        else:
            GLib.idle_add(click_numbers.hide)


def act(request, beeps_on: bool) -> bool | None:
    """Do *request*, a click_phrases ClickRequest or NumbersRequest. True
    when it was done, with the ready beep; False after a note; None for a
    "click" and a name that names nothing here, so the words are typed, as
    "open the door" is: a dictation can start with "click" too."""
    if isinstance(request, NumbersRequest):
        if request.action == "hide":
            hide("asked")
            beeps.beep(beeps_on, *beeps.READY_BEEP)
            return True
        return _number_all(beeps_on)
    if request.number is not None:
        return _pick(request.number, beeps_on)
    return _click_named(request.name, beeps_on)


def _look(where):
    """(the app's window on the accessibility bus, its box, its targets) of
    *where*'s app, the window it calls active, or None when it has none, or
    doesn't answer. Asked of *where*'s app, not of a fresh look: an Alt+Tab
    and back meanwhile found another app's buttons, then pressed with every
    check of *where* passed."""
    def look(asker):
        window = asker.focused_window(lambda: focused_window.app_of(where))
        if window is None:
            return None
        box = click_targets.window_box(asker, window)
        return window, box, click_targets.collect(asker, window, box)
    return atspi_helper.on_bus("Click by name", LOOK_S, look)


def _click_named(name: str, beeps_on: bool) -> bool | None:
    """"click *name*": press the one thing called that, or number them when
    there are several; None when nothing is, or the window doesn't say."""
    where = focused_window.look()
    if _focus_unknown(where, beeps_on):
        return False
    found = _look(where)
    if found is None:
        logger.info("Click by name: the window doesn't tell what's in it; typed as words")
        return None
    window, box, targets = found
    picked = click_match.matches(name, [t.name for t in targets], [t.kind for t in targets])
    if not picked:
        logger.info(f"Click by name: nothing of {len(targets)} is called that; typed as words")
        return None
    if len(picked) == 1:
        # Numbers left up could press what this click closed or moved.
        hide("a click by name")
        return _press(targets[picked[0]], window, where, box, beeps_on, name)
    logger.info(f"Click by name: {len(picked)} things are called that; numbering them")
    return _put_up([targets[i] for i in picked[:MAX_NUMBER]], window, box, where, beeps_on)


def _number_all(beeps_on: bool) -> bool:
    """"show numbers": a number beside everything that can be clicked."""
    where = focused_window.look()
    if _focus_unknown(where, beeps_on):
        return False
    found = _look(where)
    if found is None:
        say("cant_see_buttons", beeps_on)
        return False
    window, box, targets = found
    if not targets:
        say("nothing_to_number", beeps_on)
        return False
    return _put_up(targets[:MAX_NUMBER], window, box, where, beeps_on)


def _focus_unknown(where, beeps_on: bool) -> bool:
    """Whether the desktop didn't say which app has the focus (GNOME
    without TuxTalk's extension), the look *where* has no class: said so,
    as blaming the window, or typing "click Save" as words, would be wrong."""
    if where[0] is not None or focused_window.is_own(where):
        return False
    say_focus_unknown(beeps_on)
    return True


def _put_up(targets, window, box, where, beeps_on: bool) -> bool:
    """Show the numbers on *targets*, found in the app's *window*; the ready
    beep says they're up."""
    if not gtk_loop.call(click_numbers.show, targets, box, where, window):
        say("numbers_need_x", beeps_on)
        return False
    threading.Thread(target=_watch_focus, args=(where, click_numbers.shown_count()),
                     name="click-numbers-focus", daemon=True).start()
    beeps.beep(beeps_on, *beeps.READY_BEEP)
    return True


def _watch_focus(where, shown: int) -> None:
    """Take the numbers down once another window has the focus: they're for
    *where*, and a click elsewhere left them over the next app. Ends with
    the numbers, or when they're put up again (*shown* is no longer the
    count of times they were)."""
    while click_numbers.showing() and click_numbers.shown_count() == shown:
        time.sleep(FOCUS_CHECK_S)
        # Two looks at one window can differ in shape (the tray's id or the
        # compositor's), so only a window known to be another one counts.
        if focused_window.same_window(where, focused_window.look()) is False:
            if gtk_loop.call(click_numbers.hide_if_current, shown):
                logger.info("Click numbers hidden: another window has the focus")
            return


def _pick(number: int, beeps_on: bool) -> bool:
    """A number said while numbers show: press that one, and take them down."""
    chosen = click_numbers.number(number)
    now = None if chosen is None else atspi_helper.on_bus(
        "Click", LOOK_S, lambda asker: _again(asker, chosen[0], chosen[2], chosen[3]))
    if now is None:
        say("no_number", beeps_on, number=number)
        return False
    hide("one was picked")
    target, box = now
    return _press(target, chosen[3], chosen[1], box, beeps_on, target.name or str(number))


def _again(asker, target, box, window):
    """(*target*, the *box* of the app's *window* it was found in) as they
    are now, or None when it no longer says it's on screen, or doesn't
    answer: the numbers stay up half a minute, and a real click meanwhile
    can have closed what one is beside. An entry, clicked on its middle, is
    placed afresh, by its own window: a scroll or a resize moves it, and
    the window with the focus for a moment may be another."""
    if not click_targets.showing(asker, target):
        return None
    if target.action is not None:
        return target, box
    return click_targets.located(asker, target), click_targets.window_box(asker, window)


def _press(target, window, where, box, beeps_on: bool, said: str) -> bool:
    """Press *target*, found in the app's *window*, in the window *where*
    (its box *box*, as click_targets.window_box), once *window* is known to
    be *where*'s (_found_in_focus): by its own action, or, for an entry of a list
    or grid, a click on its middle with the mouse grid's checked pointer
    (_click_entry); where that can't be done, it's selected in its list and
    Enter pressed, which opens it where the list has the keyboard (GNOME
    Files). Nothing is pressed once Esc has cancelled the dictation or
    another window has the focus, asked first and again right before the
    press: the look, the pointer's checks and the bus can each take seconds."""
    if not _found_in_focus(window, where, beeps_on):
        return False
    if target.typed_in:
        return _type_to(target, where, beeps_on, said)
    clicked = _click_entry(target, where, box, beeps_on) if target.action is None else None
    if clicked is not None:
        if clicked:
            logger.info("Clicked by name: an entry, with the pointer")
            beeps.beep(beeps_on, *beeps.READY_BEEP)
        return clicked

    def wanted():
        return window_actions.still_wanted("click by name", where, True, beeps_on)
    if not wanted():
        return False
    # A press can put the cursor in other text (another tab's page), so
    # "delete the last sentence" must not erase from it.
    delivery.forget_typed()
    pressed = atspi_helper.on_bus(
        "Click", LOOK_S,
        lambda asker: click_targets.press(asker, target) if wanted() else "cancelled")
    if pressed is True and target.action is None:
        pressed = keyboard_output.send_only_into(
            where, lambda: output_backends.output_backend().press_keys([((), "ENTER")]))
    if pressed is not True:
        _not_done(pressed, beeps_on, said)
        return False
    # What it's called isn't logged: on a web page it can be anything.
    logger.info(f"Clicked by name: a {target.kind}")
    beeps.beep(beeps_on, *beeps.READY_BEEP)
    return True


def _type_to(target, where, beeps_on: bool, said: str) -> bool:
    """Open the entry *target* of Dolphin's Plasma 5 grid (click_targets._TYPED_TO)
    as from the keyboard: its name typed, which selects it, then Enter once
    it says it's selected; Enter alone when it's selected already, as a
    search typed starts at the entry after the current one ("Photos 2024"
    after "Photos"), and nothing unless it's the one entry selected right
    before Enter, which opens every entry selected. Only while the grid has
    the keyboard, asked again right before Enter: the name would go into
    the location bar, Places or the terminal panel, and Enter open or run
    what's there."""
    if not window_actions.still_wanted("click by name", where, True, beeps_on):
        return False
    if not _typed_as_is(target.name):
        logger.info("Click by name not done: its name can't be typed as keys alone")
        say("not_clicked", beeps_on, name=said)
        return False
    if not _grid_has_keyboard(target, beeps_on, said):
        return False
    delivery.forget_typed()
    backend = output_backends.output_backend()
    done = True
    if not _is_selected(target, LOOK_S):
        done = keyboard_output.send_only_into(where, lambda: backend.type_text(target.name))
        if done is True and not _selected_soon(target):
            logger.info("Click by name not done: typing its name didn't select it")
            say("not_clicked", beeps_on, name=said)
            return False
    if done is True and atspi_helper.on_bus("Click", LOOK_S, lambda asker: (
            click_targets.selected_alone(asker, target))) is not True:
        logger.info("Click by name not done: it isn't the one entry selected, or that "
                    "couldn't be told")
        say("not_clicked", beeps_on, name=said)
        return False
    if done is True and not _grid_has_keyboard(target, beeps_on, said):
        return False
    if done is True:
        done = keyboard_output.send_only_into(
            where, lambda: backend.press_keys([((), "ENTER")]))
    if done is not True:
        _not_done(done, beeps_on, said)
        return False
    logger.info("Clicked by name: an entry, by typing its name")
    beeps.beep(beeps_on, *beeps.READY_BEEP)
    return True


def _typed_as_is(name: str) -> bool:
    """Whether *name* goes in as its own characters' keys: none that is a
    key of its own (a line break, Tab, Esc), and none the keyboard layout
    has no key for, which typing would paste: in Dolphin's grid a paste
    makes a file of what was copied."""
    if any(unicodedata.category(c) in ("Cc", "Zl", "Zp") for c in name):
        return False
    try:
        keyboard_layout.layout_key_events(name)
    except keyboard_layout.UntypableText:
        return False
    except OSError:
        pass                            # no libxkbcommon: typed by wtype's keys
    return True


def _grid_has_keyboard(target, beeps_on: bool, said: str) -> bool:
    """Whether *target*'s grid has the keyboard; says not clicked when not."""
    if atspi_helper.on_bus(
            "Click", LOOK_S, lambda asker: click_targets.grid_has_keyboard(asker, target)):
        return True
    logger.info("Click by name not done: the folder view doesn't have the keyboard, or "
                "that couldn't be told")
    say("not_clicked", beeps_on, name=said)
    return False


def _is_selected(target, budget: float) -> bool:
    """Whether *target* says it's selected, asked within *budget* seconds."""
    return bool(atspi_helper.on_bus("Click", budget,
                                    lambda asker: click_targets.selected(asker, target)))


def _selected_soon(target) -> bool:
    """Whether *target* says it's selected within SELECTED_WITHIN_S, a slow
    answer included."""
    deadline = time.monotonic() + SELECTED_WITHIN_S
    while True:
        # Each question gets what's left, but at least long enough for an answer.
        if _is_selected(target, max(deadline - time.monotonic(), 0.2)):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)


def _found_in_focus(window, where, beeps_on: bool) -> bool:
    """Whether the app's *window* the target was found in is still the one
    *where*'s app calls active; says so when not. With the focus on
    another of its windows and back while it was looked through, the
    targets are that one's, and every check of *where* passes."""
    now = atspi_helper.on_bus(
        "Click", LOOK_S, lambda asker: asker.focused_window(lambda: focused_window.app_of(where)))
    if now is not None and now == window:
        return True
    logger.info("Click by name not done: the window it was found in no longer has the focus")
    notices.edit_problem("focus_moved", beeps_on)
    return False


def _click_entry(target, where, box, beeps_on: bool) -> bool | None:
    """Click the entry *target* on its middle with the mouse grid's checked
    pointer: True when clicked, False when not (said why); None, with
    nothing done, where its spot isn't known or isn't inside its window (a
    part scrolled off, a resize meanwhile), the pointer can't be checked
    (X without compositing), or the desktop doesn't tell windows apart, so
    it's selected instead. The spot comes from a frame told as *where*'s
    (click_numbers.middle), and *where* must be known to have the focus
    right before and after it is read, and right before the pointer goes
    onto the spot (_still_in)."""
    if not focused_window.told_apart(where):
        logger.info("Click by name: windows can't be told apart here; the entry is selected")
        return None
    if not _still_in(where, beeps_on):
        return False
    spot = gtk_loop.call(click_numbers.middle, target, box, where)
    if spot is None:
        return None
    if not _still_in(where, beeps_on):
        return False
    return mouse_grid.click_at(spot, beeps_on, lambda: _still_in(where, beeps_on))


def _still_in(where, beeps_on: bool) -> bool:
    """Whether the pointer may still click in the window *where*: no Esc,
    and the window with the focus known to be *where*; says why not. Unlike
    window_actions.still_wanted, a look that can't tell (the tray slow to
    answer) is a no: a click goes to whatever window is under the pointer."""
    if keyboard_output.esc_stopped("done (click by name)"):
        return False
    same = focused_window.same_window(where, focused_window.look())
    if same:
        return True
    if same is False:
        logger.info("Click by name not done: another window has the focus")
        notices.edit_problem("focus_moved", beeps_on)
    else:
        logger.info("Click by name not done: couldn't tell the window still has the focus")
        say_focus_unknown(beeps_on)
    return False


def _not_done(why, beeps_on: bool, said: str) -> None:
    """The note for a press not made: *why* is keyboard_output.send_only_into's
    "moved" (another window has the focus) or "cancelled" (stopped by Esc
    or still_wanted, which said so), else the window didn't take it."""
    if why == "moved":
        notices.edit_problem("focus_moved", beeps_on)
    elif why != "cancelled":
        say("not_clicked", beeps_on, name=said)
