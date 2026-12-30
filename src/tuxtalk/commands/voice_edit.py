"""Voice editing (TuxTalk Labs): change the selected text as the user
says ("make this more formal", "remove the commas", "make this bold"),
in code where an exact rule covers it (commands/voice_edit_rules.py) and by the
local AI where not, then type the result over the selection. The
clipboard the selection was copied through is put back afterwards."""
import functools
import time
import unicodedata

from tuxtalk.audio import (
    beeps,
    resampling,
    silence,
)
from tuxtalk.service import (
    delivery,
    delivery_notices,
    dictation_text,
    engine,
    history,
    last_dictation,
    notices,
    type_at_pause,
)
from tuxtalk.desktop import focused_window
from tuxtalk.output import (
    keyboard_output,
    backends as output_backends,
    virtual_keyboard,
)
from tuxtalk.commands import (
    voice_commands,
    voice_edit_rules,
)
from tuxtalk.service import live_settings as live
from tuxtalk.service import recording_state as rs
from tuxtalk.audio.beeps import CANCEL_BEEP, READY_BEEP
from tuxtalk.logger import error_without_words, setup_logger
from tuxtalk.text.normalize import LINE_BREAK, PLAIN_LOOKALIKES, swiss_spelling
from tuxtalk.desktop.window_classes import KDE_EDITOR_CLASSES_LOWER, is_word_processor

logger = setup_logger(__name__)

# How long after typing the rewrite the user's clipboard is put back: after
# ClipboardKeeper's own restore (0.5 s) when "Restore clipboard" is on, and
# after the app has read a pasted rewrite.
EDIT_RESTORE_DELAY_S = 1.0


def focus_moved(focused_class, window=None) -> bool:
    """Whether another window has the focus than when the edit started, of
    class *focused_class*: another app, or, by *window* (focused_window.look's
    which-window part, None when not known), another window of the same app
    (two KWrite documents). A window that can't be found now counts as
    moved: it can't be checked."""
    now = focused_window.window_class()
    if now is None and focused_class is not None:
        logger.info("Voice edit: the focused window can't be found now, so it can't be checked")
    # KWin lowercases the class and X11 doesn't, and names some apps with
    # their domain ("org.kde.kate" there, "kate" on X11): one app either way.
    if focused_window.app_name(now or "") != focused_window.app_name(focused_class or ""):
        return True
    return window is not None and focused_window.changed((focused_class, window),
                                                         focused_window.look())


def transcribe_and_edit(frames, rec_sr, beeps_on, language, injection_mode, message, where):
    """Voice editing: the recording, whose *message* it is, is an instruction
    ("make this more formal") for the text selected in the focused app, which
    the AI rewrites and the rewrite replaces. Ctrl+Z in the app undoes it.

    *where* is the window that had the focus when the recording stopped
    (focused_window.look), None when not known. The edit can wait its turn
    behind a dictation still being typed; another window that has the focus
    by then, its own selection perhaps, is left alone."""
    t0 = time.monotonic()
    audio_f32 = resampling.frames_f32(frames)
    if audio_f32.size == 0:
        return
    if rec_sr != engine.SAMPLE_RATE:
        audio_f32 = resampling.resample(audio_f32, rec_sr, engine.SAMPLE_RATE)
    if silence.is_speechless_tap(audio_f32, engine.SAMPLE_RATE):
        # As a dictation with no speech does: a tap that did nothing says so.
        logger.info("Voice edit: no speech in the recording")
        beeps.beep(beeps_on, *CANCEL_BEEP)
        return

    if where is not None and focused_window.changed(where, focused_window.look()):
        notices.edit_problem("focus_moved", beeps_on)
        return
    focused_class = focused_window.window_class()
    if _refused_window(focused_class, beeps_on):
        return
    heard = []

    def instruction():
        if not heard:
            heard.append(engine.transcribe(audio_f32, language))
        return heard[0]
    edit_selection(instruction, beeps_on, injection_mode, focused_class, t0, message,
                   window=where[1] if where is not None else None)


def _refused_window(focused_class, beeps_on) -> bool:
    """Whether a voice edit is refused, with the user told, for being in a
    terminal: it has no selection to replace, and the Ctrl+C that copies one
    would stop the running program there. Where the desktop can't say which
    window has the focus, the accessibility bus is asked; an edit it can't
    tell about either goes ahead, or voice editing would be off wherever
    the window is never known."""
    terminal = focused_window.is_terminal(focused_window.acts_as(focused_class))
    if terminal:
        notices.edit_problem("terminal", beeps_on)
    return terminal


def _only_into(focused_class, window):
    """virtual_keyboard.send's claim for keys that may only go into the
    window the edit started in, made right before the first key goes down.
    The checks before the keys (the password-field question can take a
    quarter of a second) and a wait for a held Right Ctrl leave time to
    switch windows."""
    return functools.partial(focused_window.claim_into, (focused_class, window))


def _not_pressed(focused_class, window, beeps_on, message) -> None:
    """Tell the user why keys meant for the selection didn't go in: the
    window changed right before them (the claim), or they couldn't be sent.
    Nothing when Esc stopped them (keyboard_output.until_cancelled): it said
    so itself."""
    if message.cancelled:
        return
    moved = focus_moved(focused_class, window)
    notices.edit_problem("focus_moved" if moved else "shortcut_failed", beeps_on)


def _delete_selection(selected, focused_class, window, beeps_on, message) -> bool:
    """"Delete this": Delete on *selected*, still selected in
    *focused_class*. True when it was pressed. Transcribing can take
    seconds, and Delete must not reach a window the user has switched to
    meanwhile, or other text selected there, so it needs a window to
    compare with."""
    if focused_class is None:
        logger.info("Voice edit: the focused window is unknown, so Delete can't be checked")
        notices.edit_problem("cant_check_window", beeps_on)
        return False
    if notices.refuse_password_field(beeps_on):
        return False
    if focus_moved(focused_class, window):
        notices.edit_problem("focus_moved", beeps_on)
        return False
    if not _selection_unchanged(selected, (focused_class, window), beeps_on,
                                lambda: "keys_selection_changed"):
        return False
    pressed = _press_delete(focused_class, window)
    if pressed == "partway":
        notices.edit_problem("delete_partway", beeps_on)
        return False
    if not pressed:
        _not_pressed(focused_class, window, beeps_on, message)
        return False
    logger.info("Voice edit: deleted the selection")
    beeps.beep(beeps_on, *READY_BEEP)
    return True


def _press_delete(focused_class, window):
    """Delete, only into that window: True when it was pressed, "partway"
    when the keyboard failed after its press went out (the selection may be
    gone), else False. Once the press went out, the text undo and "select
    that" count back over may be what went, so it's forgotten; a Delete
    never sent leaves it."""
    try:
        sent = keyboard_output.send_keys([(111, 1), (111, 0)], what="delete",   # KEY_DELETE
                                         raise_if_partial=True,
                                         claim=_only_into(focused_class, window))
    except virtual_keyboard.StoppedPartway:
        delivery.forget_typed()
        return "partway"
    except virtual_keyboard.GaveUp:
        return False
    if sent:
        delivery.forget_typed()
    return sent


def _format_selection(fmt, selected, focused_class, window, beeps_on, message) -> bool:
    """Bold, italic or underline (*fmt*, voice_edit_rules.formatting) with
    the app's own shortcut on *selected*, still selected. True when it
    was pressed."""
    if not is_word_processor(focused_class):
        logger.info("Voice edit: this app has no formatting shortcuts TuxTalk knows")
        notices.edit_problem("no_shortcuts", beeps_on)
        return False
    if notices.refuse_password_field(beeps_on):
        return False
    if focus_moved(focused_class, window):
        notices.edit_problem("focus_moved", beeps_on)
        return False
    if not _selection_unchanged(selected, (focused_class, window), beeps_on,
                                lambda: "keys_selection_changed"):
        return False
    claim = _only_into(focused_class, window)
    if not all(keyboard_output.send_format_shortcut(kind, claim) for kind in fmt):
        _not_pressed(focused_class, window, beeps_on, message)
        return False
    logger.info(f"Voice edit: {', '.join(fmt)} with the app's shortcut")
    beeps.beep(beeps_on, *READY_BEEP)
    return True


def _nothing_selected(get_instruction, spoken: bool, where, beeps_on, message):
    """Nothing is selected. "select the last sentence" needs nothing
    selected: it makes the selection the next edit works on, in *where*,
    the window the edit started in, unless it was quoted («select all»)
    as voice_edit_rules.named_or_asked refuses. Anything else says to
    select some text first. The clipboard is already back (copy_selection
    does that)."""
    if live.voice_navigation and not spoken:
        said = get_instruction()
        # Esc while it was heard: "Cancelled by ESC" was said, and nothing
        # may select after it. Esc a moment before stops the keys at the first.
        if _cancelled(message):
            return
        with keyboard_output.until_cancelled(message):
            if said and not voice_edit_rules.named_or_asked(said, live.command_language) \
                    and voice_commands.handle_navigation(said, beeps_on, where):
                return
    notices.edit_problem("no_selection", beeps_on)


def _put_clipboard_back(put_back, went_in):
    """Put back the clipboard the selection was copied through: at once
    when no rewrite went in (*went_in* empty), else a moment later
    (EDIT_RESTORE_DELAY_S, and on X11 once the app has read a pasted
    rewrite: clipboard.put_back_later) so a paste still under way finishes
    first. The rewrite that went in, whole or in part, may still be on the
    clipboard, whole or (pasted a line at a time) its last line; that may be
    replaced."""
    from tuxtalk.output import clipboard
    if not went_in:
        put_back()
        return
    pasted = went_in[-1]
    also = (pasted, *pasted.split("\n"))
    clipboard.put_back_later(put_back, EDIT_RESTORE_DELAY_S, also)


def _comparable(text: str) -> list:
    """*text*'s words as "edit that" compares a selection with what was
    dictated: an app may have changed how they look, not what they say
    (Writer turns ' into a curly one and capitalises a sentence start, and
    keeps its own line ends and spaces)."""
    return text.translate(PLAIN_LOOKALIKES).casefold().split()


def _refused_selection(selected, expected, get_instruction, where, beeps_on, message) -> bool:
    """True, with the user told, when *selected* isn't text to change:
    nothing is selected, or "edit that" counted back over other words than
    *expected* (typed into by hand, or the cursor moved, since it was
    dictated)."""
    if not selected:
        _nothing_selected(get_instruction, expected is not None, where, beeps_on, message)
        return True
    if expected is not None and _comparable(selected) != _comparable(expected):
        logger.info("Voice edit: the selection isn't the dictation any more")
        notices.edit_problem("not_the_dictation", beeps_on)
        return True
    return False


def _cancelled(message) -> bool:
    """Whether Esc cancelled *message*'s recording: after its key was let go
    (recording.cancel_finishing), or "edit that" in a phrase of a recording
    still going."""
    if message.cancelled:
        logger.info("Voice edit not done: the recording was cancelled")
    return message.cancelled


def _let_go_of_selection(expected, where) -> None:
    """Undo, key for key, the selection "edit that" made of *expected*
    (handle_spoken_edit): Shift+Right for each Shift+Left, then Right for
    each Left it stepped back over the space after the words. The cursor is
    back where the dictation left it, where the next one carries on. A lone
    Right stops at the words' end, before that space, and in LibreOffice
    Writer moves one character on from where the selection starts. Only
    into *where*, the window it was selected in; nothing for a selection
    the user made (*expected* None).

    Only while the dictation is still what's selected (_still_selected):
    the AI can take seconds, and a user who typed on after Esc has replaced
    it already; the keys would then select their own text, for the next key
    typed to replace, and move their cursor on."""
    if expected is None:
        return
    if not _still_selected(expected, where):
        logger.info("Voice edit: the dictation isn't selected any more; nothing let go of")
        return
    from tuxtalk.commands import voice_navigation as nav
    selected_with = nav.chords(nav.parse("select that"), expected) or []
    back = [(mods, "RIGHT") for mods, _key in reversed(selected_with)]
    if back and not output_backends.output_backend().press_keys(back, claim=_only_into(*where)):
        logger.warning("Voice edit: couldn't let go of the selection")


def _still_selected(expected, where) -> bool:
    """Whether *expected* (the words "edit that" selected) is what's
    selected in *where* now, as _comparable sees it."""
    now = _selection_now(where)
    return now is not None and _comparable(now) == _comparable(expected)


def _selection_now(where):
    """What's selected in *where* now, copied again with Ctrl+C there (only
    there): "" when nothing is, None when the clipboard couldn't be used, so
    the notice can say which. What this copy found on the
    clipboard (the edit's own copy) goes back at once, no paste being under
    way; the edit's restore runs after it (edit_selection) and puts back the
    user's clipboard over it."""
    from tuxtalk.output import clipboard
    try:
        selected, put_back = _copy_in(
            where, lambda: keyboard_output.send_copy_keystroke(_only_into(*where)))
    except clipboard.ClipboardUnavailable:
        return None
    if selected is None:
        return ""           # copy_selection put the clipboard back itself
    put_back()
    return selected


def _selection_unchanged(selected, where, beeps_on, changed) -> bool:
    """Whether *selected* is exactly what's selected in *where* now, the
    user told when it isn't, with the notice *changed*() gives then (a
    rewrite's, by whether Recent Dictations still has it: _switched; or
    "keys_selection_changed" for Delete and formatting, which have no
    rewrite to keep). Hearing the instruction and the AI's rewrite take
    seconds, in which other text can be selected: a key or a rewrite would
    then change that, and a case or an indent changed meanwhile would be
    undone by a rewrite."""
    now = _selection_now(where)
    if now == selected:
        return True
    logger.info("Voice edit: the selection changed meanwhile, or couldn't be read again; "
                "left alone")
    notices.edit_problem("no_clipboard" if now is None else changed(), beeps_on)
    return False


# _edit_with_keys's answer for an instruction that needs the text rewritten.
_NOT_A_KEY_EDIT = object()


def _edit_with_keys(instruction, selected, focused_class, window, beeps_on, message):
    """Deleting and formatting *selected*, which need no AI and press keys
    only: what the edit returned, or _NOT_A_KEY_EDIT for a rewrite. Esc a
    moment before stops the keys at the first (keyboard_output.until_cancelled)."""
    if voice_edit_rules.is_delete(instruction, live.command_language):
        return _delete_selection(selected, focused_class, window, beeps_on, message)
    fmt = voice_edit_rules.formatting(instruction, live.command_language)
    if fmt == voice_edit_rules.CANT_FORMAT:
        notices.edit_problem("cant_format", beeps_on)
        return None
    if fmt:
        return _format_selection(fmt, selected, focused_class, window, beeps_on, message)
    return _NOT_A_KEY_EDIT


def _rewritten(selected, instruction, beeps_on):
    """*selected* changed as *instruction* says, in code or by the AI, ready
    to type; None when there's nothing to type (and the user has been told)."""
    from tuxtalk.ai import cleanup as ai_cleanup
    # Deleting and formatting press keys only, so any length will do; a
    # rewrite is typed back, and the AI's context holds only so much.
    if len(selected) > ai_cleanup.MAX_EDIT_CHARS:
        notices.edit_problem("too_long", beeps_on)
        return None
    # "make it formal and remove the commas" is two changes, made one after
    # the other, each in code or by the AI (split_steps).
    steps = voice_edit_rules.split_steps(instruction, live.command_language)
    if len(steps) > 1:
        logger.info(f"Voice edit: {len(steps)} changes, one at a time")
    text = _apply_steps(selected, steps, beeps_on)
    if text is None:
        return None
    result = text if text != selected else None
    if result and instruction in voice_edit_rules.TONE_INSTRUCTIONS:
        result = _ending_as_before(result, selected)
    # Exact: for an edit done in code, spacing may be the whole change
    # (indenting one line); the AI's spacing-only answers are dropped above.
    if not result or result == selected:
        notices.edit_problem("no_answer", beeps_on)
        return None
    if (instruction in voice_edit_rules.TONE_INSTRUCTIONS
            and not voice_edit_rules.restyle_keeps_facts(selected, result)):
        # A tone said on its own, or at the end of a Type at pause recording:
        # the same check as a tone rewritten before typing (restyle).
        logger.info("Voice edit: the tone rewrite lost a number or a \"not\", or added too much; "
                    "not using it")
        notices.edit_problem("tone_unsafe", beeps_on)
        return None
    return result


def _as_typed(text: str) -> str:
    """The AI's rewrite as TuxTalk types it: Swiss spelling and digits as
    set. Not an edit done in code: the text there is the user's own, and
    "remove the commas" mustn't also turn their "two cats" into "2 cats"."""
    if live.swiss_spelling:
        text = swiss_spelling(text)
    return dictation_text.numbers_to_digits(text, live)


def _ending_as_before(result: str, selected: str) -> str:
    """*result*, a tone rewrite of *selected*: with Period at the end: Never,
    no full stop at its end where *selected*, a dictation typed so, had none
    (Type at pause's "make that formal" after a pause). Other edits keep
    what they make: "remove the quotes" keeps the full stop inside them."""
    if live.no_final_period and not dictation_text.ends_with_full_stop(selected):
        return dictation_text.without_final_period(result, "", live.command_language)
    return result


def _same_words(plain: str, result: str) -> bool:
    """Whether the AI's *result* says what *plain* did: only the spacing
    changed or, with Period at the end: Never, only a full stop at the end,
    which isn't typed."""
    if live.no_final_period:
        plain, result = (dictation_text.without_final_period(text, "", live.command_language)
                         for text in (plain, result))
    return result.split() == plain.split()


def restyle(text: str, instruction: str, beeps_on: bool):
    """*text*, a dictation that ended in a tone ("..., make that formal"),
    rewritten as *instruction* says before it is typed; None to type it as
    spoken, after telling the user. The AI's answer is used only when it
    keeps every number and isn't padded out with made-up details
    (voice_edit_rules.restyle_keeps_facts)."""
    from tuxtalk.ai import cleanup as ai_cleanup
    ai = live.ai_engine
    result, why = None, ""
    # The AI sees real line breaks, never the marker that stands for them.
    plain = text.replace(LINE_BREAK, "\n")
    if len(plain) > ai_cleanup.MAX_EDIT_CHARS:
        why = "too long"
    elif ai is None or not ai.is_ready():
        why = "the AI is off" if ai is None else "the AI is still starting"
    else:
        result = ai.edit(plain, instruction,
                         keep_lines=voice_edit_rules.keeps_lines(instruction,
                                                                 live.command_language))
        if result is not None:
            result = _as_typed(result)
        if result is None or _same_words(plain, result) or "SHIFT_ENTER" in result:
            why, result = "no change", None
        elif not voice_edit_rules.restyle_keeps_facts(plain, result):
            why, result = "the rewrite lost a number or a \"not\", or added too much", None
    if result is None:
        logger.info(f"Tone not changed ({why}); typing the words as spoken")
        notices.edit_problem("tone_not_changed", beeps_on)
        return None
    logger.info("Tone changed before typing")
    return result.replace("\n", LINE_BREAK)


def _apply_steps(selected, steps, beeps_on):
    """Make each change of *steps* to *selected* in turn, in code where it
    can be (voice_edit_rules.mechanical_edit) and by the AI where not: the
    changed text, or None when the AI was needed and couldn't help (and the
    user has been told why)."""
    ai = live.ai_engine
    text = selected
    for step in steps:
        done = voice_edit_rules.mechanical_edit(text, step, live.command_language)
        if done is not None:
            logger.info("Voice edit done in code, without the AI"
                        + (f" ({live.loggable(step)})" if len(steps) > 1 else ""))
        elif ai is None:
            notices.edit_problem("not_installed", beeps_on)
            return None
        elif not ai.is_ready():
            notices.edit_problem("not_ready", beeps_on)
            return None
        else:
            done = ai.edit(text, step, keep_lines=voice_edit_rules.keeps_lines(
                step, live.command_language))
            if done and done.split() == text.split():
                # Only spacing changed ("select all" got the line ends
                # trimmed): not an edit anyone asked for.
                done = None
            elif done:
                done = _as_typed(done)
            if done is None and len(steps) > 1:
                # One change the AI had nothing for needn't cost the others.
                logger.info(f"Voice edit: no change for {live.loggable(step)}")
        if done is not None:
            text = done
    return text


def _type_rewrite(result, injection_mode, message, beeps_on, into):
    """Type or paste *result* over the selection, which is still active, in
    one block (see delivery.inject_text), as part of *message*, and only
    into *into* (a look, or None when the window isn't known); its outcome,
    "ok" when it all went in."""
    try:
        # Esc while the rewrite gets ready to go in stops it at the first key,
        # and its paste replaces the selection (keyboard_output.over_selection).
        with keyboard_output.until_cancelled(message), keyboard_output.over_selection():
            outcome = delivery.inject_text(result, injection_mode, one_block=True, into=into,
                                           message=message)
    except Exception as e:
        # The error's text can quote the rewrite, the user's own words.
        logger.error(f"Voice edit: typing the rewrite failed: {error_without_words(e)}")
        outcome = "failed"
        message.add(outcome, None)      # what's in the box isn't known now
    if outcome == "password_field":
        history.forget(result)
    if outcome == "cancelled":
        return outcome      # Esc said so itself; nothing replaced the selection
    if outcome == "moved":
        # The window changed between the last look and the keys: the
        # dictation's notice would blame a Right Ctrl the user may not use.
        notices.edit_problem(_switched("window_changed", result), beeps_on)
    elif outcome in delivery_notices.NOTICES:
        notices.report_undelivered(outcome, beeps_on, result)     # listed, saved now or not
    else:
        beeps.beep(beeps_on, *READY_BEEP)
    return outcome


# _change_selection's answer when nothing in the app changed: the selection
# is as it was.
_UNCHANGED = object()


def edit_selection(get_instruction, beeps_on, injection_mode, focused_class, t0, message,
                   expected=None, window=None):
    """Change the text selected in *focused_class* as the instruction
    *get_instruction()* says (called only once a selection is found), and
    type the result over it, as part of *message*. *expected*: the
    instruction came after "edit that" in a dictation, which selected the
    text itself, counting back this text (the last dictation on screen); a
    selection that holds other words isn't changed. *window* says which of
    the app's windows it is, where the desktop says (focus_moved). True
    when the change went in.

    When nothing changed (Esc, the AI not ready, the window changed), what
    "edit that" selected is let go of: left selected, the next key the user
    types would replace the dictation.

    The user's clipboard, which the selection was copied through, goes back
    last, after the second look at the selection that letting go of it
    takes: in any other order a copy saves the other's text as the user's."""
    where = (focused_class, window)
    restore = []
    try:
        done = _change_selection(get_instruction, beeps_on, injection_mode, where, t0, message,
                                 expected, restore)
        if done is _UNCHANGED:
            _let_go_of_selection(expected, where)
            return False
        return done
    finally:
        for put_back in restore:
            put_back()


def _change_selection(get_instruction, beeps_on, injection_mode, where, t0, message, expected,
                      restore):
    """edit_selection's work: True when the change went in, _UNCHANGED when
    nothing in the app changed, False when something did (part of a
    rewrite, a select or move command). Once it has copied a selection,
    *restore* gets what puts the user's clipboard back, for edit_selection
    to run last."""
    focused_class, window = where
    # Before copying the selection or hearing the instruction; checked
    # again before the rewrite replaces it.
    if _cancelled(message) or notices.refuse_password_field(beeps_on):
        return _UNCHANGED
    # The selection first, so "select some text first" comes up even when
    # nothing was said.
    # After "edit that" TuxTalk made the selection itself: KDE's editors
    # aren't asked about it (_copy_in).
    copied = _copy_selection(where, beeps_on, message, ask=expected is None)
    if copied is None:
        return _UNCHANGED
    selected, put_back = copied
    went_in = []        # the rewrite, once it went in (_rewrite_over_selection)
    if selected:
        restore.append(lambda: _put_clipboard_back(put_back, went_in))
    if _refused_selection(selected, expected, get_instruction, where, beeps_on, message):
        return _UNCHANGED
    instruction = get_instruction()
    # Esc while it was heard: "Cancelled by ESC" was said, and nothing
    # may change the selection after it.
    if _cancelled(message):
        return _UNCHANGED
    if _refused_instruction(instruction, beeps_on):
        return _UNCHANGED
    # Esc a moment before stops their keys at the first.
    with keyboard_output.until_cancelled(message):
        moved = voice_commands.navigate(instruction, beeps_on, where)
        if moved is not None:
            return False if moved else _UNCHANGED
        logger.info(f"Voice edit: {live.loggable(instruction)} ({len(selected)} characters)")
        keys = _edit_with_keys(instruction, selected, focused_class, window, beeps_on, message)
    if keys is not _NOT_A_KEY_EDIT:
        return True if keys else _UNCHANGED
    result = _rewritten(selected, instruction, beeps_on)
    # Esc while the AI rewrote it: nothing replaces the selection.
    if result is None or _cancelled(message) or notices.refuse_password_field(beeps_on):
        return _UNCHANGED
    logger.info(f"Voice edit result: {live.loggable(result)} "
                f"(took {time.monotonic() - t0:.2f}s)")
    return _rewrite_over_selection(result, selected, injection_mode, message, beeps_on, where,
                                   went_in)


def _refused_instruction(instruction, beeps_on) -> bool:
    """Whether *instruction* is taken as none, the user told: nothing heard,
    or a change named or a deletion asked about rather than asked for
    (voice_edit_rules.named_or_asked)."""
    if instruction and voice_edit_rules.named_or_asked(instruction, live.command_language):
        logger.info("Voice edit: a quote or a question, not taken as an instruction")
    elif instruction:
        return False
    notices.edit_problem("no_instruction", beeps_on)
    return True


def _copy_selection(where, beeps_on, message, ask=True):
    """(the text selected in *where*, or None, and what puts the user's
    clipboard back), copied with Ctrl+C there only: Ctrl+C in a terminal
    switched to during the password check would stop the program running
    there. None, with the user told, when it couldn't be copied."""
    from tuxtalk.output import clipboard
    copy_sent = []

    def send_copy():
        copy_sent.append(keyboard_output.send_copy_keystroke(_only_into(*where)))
        return copy_sent[-1]
    try:
        copied = _copy_in(where, send_copy, message, ask)
    except clipboard.ClipboardBusy:
        notices.edit_problem("clipboard_busy", beeps_on)
        return None
    except clipboard.ClipboardUnavailable:
        notices.edit_problem("no_clipboard", beeps_on)
        return None
    if copy_sent == [False]:
        _not_pressed(*where, beeps_on, message)
        return None
    return copied


def _copy_in(where, send_copy, message=None, ask=True):
    """clipboard.copy_selection in *where*, with what KDE's editors (KWrite,
    Kate) do differently: a Ctrl+C with nothing selected copies the line and
    moves the cursor to its start. So they're asked first, on the
    accessibility bus (unless *ask* is False: TuxTalk's own keys just made
    the selection, and the question could arrive before them), and no Ctrl+C
    goes when nothing is selected. When they can't be asked, every selection
    they make being on the primary selection tells a selection from a copied
    line, and the cursor is put back where it can be (_put_cursor_back).
    Esc on *message* stops the cursor going back."""
    from tuxtalk.output import clipboard
    if (where[0] or "").lower() not in KDE_EDITOR_CLASSES_LOWER:
        return clipboard.copy_selection(send_copy)
    selected = focused_window.has_selection() if ask else None
    if selected is False:
        logger.info("Voice edit: nothing selected in KDE's editor, so no Ctrl+C")
        _remember_as_saved(where, message)
        return None, lambda also=(): None
    if selected:
        # Known to be a selection: a whole line with its line break, which
        # looks like a copied line, is the user's.
        return clipboard.copy_selection(send_copy)
    return clipboard.copy_selection(
        send_copy, selections_on_primary=True,
        on_line_copied=lambda line: _put_cursor_back(line, where, message))


def _put_cursor_back(line, where, message=None):
    """KDE's editors copy the whole *line* on Ctrl+C with nothing selected,
    and move the cursor to its start (KTextEditor's copy()): "select the last
    sentence" then counted back from there, into the paragraph before, and
    the next dictation landed at the line's start. Where the cursor was
    can't be read, only where the last dictation typed in *where* left it:
    at the end of a line ending with it (a user who clicked inside that line
    since finds the cursor at its end, not its start), or after the indent
    Kate gave the line a dictation ended with a line break."""
    last = rs.state.last_inserted_text
    text, tail = line.removesuffix("\n"), last.split("\n")[-1]
    keys = None
    if last and not keyboard_output.not_where_typed(where[0], where):
        keys = _keys_back_to_dictation_end(text, tail)
    if keys is None:
        logger.info("Voice edit: KDE's editor moved the cursor to the start of the line, "
                    "and where it was before isn't known")
        return
    if not keys:
        return
    remembered = _as_the_line_has_it(last, text)
    # Esc a moment before stops all four (checked right before the first).
    with keyboard_output.until_cancelled(message):
        if output_backends.output_backend().press_keys(keys, claim=_only_into(*where)):
            rs.state.last_inserted_text = remembered
        elif not keyboard_output.esc_cancelled():
            logger.warning("Voice edit: couldn't put the cursor back after KDE's editor moved it")


def _as_the_line_has_it(last, line_end):
    """The last dictation, *last*, as a line ending in *line_end* now has
    it: KWrite takes spaces off a line's end when it saves, and "select
    that" counting the dictation's would select a character off."""
    if line_end.endswith(last.split("\n")[-1]):
        return last
    return last.rstrip() + line_end[len(line_end.rstrip()):]


def _remember_as_saved(where, message):
    """With nothing selected in KDE's editor and its cursor at the end of
    the last dictation there, remember the dictation as the line has it
    (_as_the_line_has_it), read on the accessibility bus. A cursor anywhere
    else leaves it as it was, and so does Esc on *message* during the read."""
    last = rs.state.last_inserted_text
    if not last or keyboard_output.not_where_typed(where[0], where):
        return
    around = keyboard_output.text_around_cursor(
        lambda: message is not None and message.cancelled)
    if around is None:
        return
    line_end = around[0].split("\n")[-1]
    core, shown = last.rstrip(), line_end.rstrip()
    common = min(len(core), len(shown))
    if common and core[-common:] == shown[-common:]:
        rs.state.last_inserted_text = _as_the_line_has_it(last, line_end)


def _keys_back_to_dictation_end(text, tail):
    """The keys that take KTextEditor's cursor from the start of the line
    *text* to where a dictation whose last line was *tail* left it: [] when
    that is the start, None when *text* doesn't show where. In that editor
    (KateViewInternal::moveCursorToLineEnd) End stops first at the end of a
    wrapped line's row, and at the line's end goes back before its trailing
    spaces (Smart End, on by default), such as the one after a dictation.
    End twice reaches one of those, or the line's end; Left moves off them
    all, and End from there goes to the line's end. On a right-to-left line
    that editor's Left moves forward, so it's Right there. KWrite takes the
    spaces off a line's end when it saves: the dictation's are not counted."""
    if not tail:
        # The dictation ended with a line break: the cursor was at this
        # line's start, or after the indent Kate puts on a new line.
        if not text:
            return []
        return [((), "END")] if not text.strip() else None
    if tail.strip() and text.rstrip().endswith(tail.rstrip()):
        back = "RIGHT" if _right_to_left(text) else "LEFT"
        return [((), "END"), ((), "END"), ((), back), ((), "END")]
    return None


# Unicode's directional isolates (LRI, RLI, FSI) and their end (PDI).
_ISOLATES, _END_ISOLATE = {"\u2066", "\u2067", "\u2068"}, "\u2069"


def _right_to_left(text):
    """Whether Qt lays *text* out right to left (QString::isRightToLeft):
    its first letter with a direction, outside any isolate, is Arabic,
    Hebrew or the like."""
    depth = 0
    for char in text:
        if char in _ISOLATES:
            depth += 1
        elif char == _END_ISOLATE:
            depth = max(0, depth - 1)
        elif depth == 0:
            direction = unicodedata.bidirectional(char)
            if direction in ("R", "AL"):
                return True
            if direction == "L":
                return False
    return False


def _switched(kind, result) -> str:
    """The notice *kind* for a rewrite left untyped ("window_changed",
    "selection_changed"), which sends the user to Recent Dictations for it,
    while *result* is there: saved, or listed already, and not cleared
    since. Else, or where the list can't be read, the one that says
    nothing changed."""
    if history.position(result) not in (None, history.UNKNOWN):
        return kind
    return "focus_moved" if kind == "window_changed" else "selection_changed_not_saved"


def _rewrite_over_selection(result, selected, injection_mode, message, beeps_on, where,
                            went_in):
    """Type *result* over the selection in *where*, the window the edit
    started in, as _change_selection's last step, and answer as it does:
    only while *selected*, the text it rewrites, is still what's selected.
    *went_in* gets *result* once some or all of it went in."""
    history.add_entry(result)
    focused_class, window = where
    into = where
    if focused_class is None:
        # Typed unchecked, as ordinary dictation is: refusing here would
        # turn voice editing off wherever the window can't be found.
        logger.info("Voice edit: the focused window is unknown, so typing goes ahead unchecked")
        into = None
    elif focus_moved(focused_class, window):
        # Typing now would put the rewrite into whatever window has focus.
        notices.edit_problem(_switched("window_changed", result), beeps_on)
        return _UNCHANGED
    if not _selection_unchanged(selected, where, beeps_on,
                                functools.partial(_switched, "selection_changed", result)):
        return _UNCHANGED
    outcome = _type_rewrite(result, injection_mode, message, beeps_on, into)
    if outcome in delivery.GAVE_UP_UNTYPED:
        return _UNCHANGED
    went_in.append(result)
    return outcome == "ok"


def handle_spoken_edit(raw: str, chunk_role, beeps_on: bool, injection_mode: str,
                       message) -> bool:
    """Voice editing by voice alone (TuxTalk Labs): a dictation that starts
    with "edit that" selects what TuxTalk just typed and changes it as the
    rest says, as Shift+F8 does for a selection. True when it was handled
    (done, or refused with a notice); False to type the words as text, which
    is also what happens when nothing was just typed to edit."""
    if not live.voice_editing:
        return False
    waiting, message.edit_waiting = message.edit_waiting, None
    if waiting is not None:
        # "Edit that", a pause, then "Delete it?" asks: it's typed, and nothing edited.
        if voice_edit_rules.asked_instead(raw, live.command_language):
            return False
        instruction, target = raw, waiting
    else:
        instruction = voice_edit_rules.spoken_edit(raw, live.command_language)
        if instruction is None:
            return False
        target = voice_commands.spoken_edit_target()
        if not target:
            return voice_commands.refused_as_sent(beeps_on)
    _edit_target(instruction, target, chunk_role, beeps_on, injection_mode, message)
    return True


def edit_last_dictation(instruction: str, beeps_on: bool, injection_mode: str,
                        message) -> bool:
    """A tone said at the end of a Type at pause recording ("..., make that
    formal"): every phrase of it on screen is changed as "edit that, make it
    more formal" would change it, once its last phrase is typed. True when
    it was."""
    target = voice_commands.spoken_edit_target()
    if not target:
        if not voice_commands.refused_as_sent(beeps_on):
            logger.info("Tone not changed: nothing of the recording on screen to change")
        return False
    return _edit_target(instruction, target, "last", beeps_on, injection_mode, message)


def _edit_target(instruction, target, chunk_role, beeps_on, injection_mode, message):
    """Select *target*, the text TuxTalk just typed, and change it as
    *instruction* says ("edit that, ..."); a notice when it can't be. Not
    changed as asked, the message is marked so no automatic Enter sends it.
    True when it was changed."""
    from tuxtalk.commands import voice_navigation as nav
    logger.info(f"Voice command: edit that ({len(target)} characters)")
    # Taken before selecting: the select keys, Delete or the rewrite go only
    # into this window, and it must be the one the text was typed into. A
    # click into another document (during the pause, or just now) would have
    # as many characters of its text selected and rewritten.
    where = focused_window.look()
    if keyboard_output.not_where_typed(where[0], where):
        notices.edit_problem("focus_moved", beeps_on)
        return False
    focused_class = where[0]
    if _refused_window(focused_class, beeps_on):
        return False
    if not instruction.strip():
        if chunk_role == "middle":
            # "edit that", then a pause: the next phrase says what to change.
            message.edit_waiting = target
            logger.info("Voice edit: waiting for the next phrase to say what to change")
        else:
            notices.edit_problem("edit_that_what", beeps_on)
            message.add("failed", None)     # asked to change it: not sent as it is
        return False
    plan = nav.plan(nav.parse("select that"), target, "")
    claimed = []

    def claim():
        # Made again after a wait for a held key, and may refuse then: only
        # its take means the keys go out.
        take = _only_into(*where)()

        def take_and_note():
            take()
            claimed.append(True)
        return take_and_note
    try:
        selected = plan is not None and output_backends.output_backend().press_keys(
            plan.chords, claim=claim)
    except Exception as e:
        logger.error(f"Voice edit: selecting the text failed: {e}")
        selected = False
    # Keys went to select the text (and then replace it), some or all of
    # them: undo's count and the screen copy no longer match it, and nothing
    # in it reaches the next phrase. With no keys sent (none to select it,
    # or the window changed first), it's on screen as it was.
    if selected or claimed:
        rs.state.last_inserted_text = ""
        type_at_pause.start_afresh(message, ended=False)
        last_dictation.forget_shown()
    if not selected:
        notices.edit_problem("shortcut_failed", beeps_on)
    elif edit_selection(lambda: instruction, beeps_on, injection_mode, focused_class,
                        time.monotonic(), message, expected=target, window=where[1]):
        return True
    # Not changed as asked: no automatic Enter sends it as it was.
    message.add("failed", None)
    return False
