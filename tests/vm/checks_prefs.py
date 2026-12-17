"""Preferences, read through the accessibility tree: the tabs, the new 0.16
options and their defaults. Nothing here is saved: each check leaves with
Cancel. RELEASE_CHECKLIST.md, the Preferences lines.
"""
import time

from checks_firstrun import FLAGS
from harness import OUT, Abort, Outcome, check

PREFS = "TuxTalk Preferences"
TABS = ["Dictation", "Sound", "Text", "Words", "Labs", "Stats", "System"]


def widgets(run):
    return run.vm.ui("dump", PREFS) or []


def find(run, role, name):
    return run.vm.ui("find", role, name, PREFS, timeout=5)


def states_of(run, role, name, hidden=False):
    found = run.vm.ui("find", role, name, PREFS, timeout=5, hidden=hidden)
    return set(found["states"]) if found else None


def open_fold(run, show_label, window=PREFS):
    """Open a closed fold by its button ("Show fine-tuning"). A fold that
    opened by itself (System check, on a problem) already reads "Hide …"."""
    if run.vm.ui("find", "button", show_label, window, timeout=3) is not None:
        run.vm.ui("click", "button", show_label, window, check=True)
        time.sleep(0.5)    # the slide-down


def verdict(problems, good):
    return Outcome("fail" if problems else "pass", "; ".join(problems) or good)


@check("Preferences", "prefs_tabs", "Preferences opens with a Words tab and no Snippets tab")
def prefs_tabs(run):
    run.dbus("OpenPreferences")
    if run.vm.ui("find", "page tab", "Dictation", PREFS, timeout=30) is None:
        raise Abort("Preferences didn't open")
    tabs = [w["name"] for w in widgets(run) if w["role"] == "page tab"]
    shots = []
    for tab in TABS:
        if tab in tabs:
            run.vm.ui("tab", tab, PREFS)
            time.sleep(0.8)
            shots.append(run.shot(f"prefs-{tab.lower()}"))
    run.vm.ui("tab", "Dictation", PREFS)
    run.prefs_shots = shots
    problems = []
    if tabs != TABS:
        problems.append(f"tabs are {tabs}")
    if "Snippets" in tabs:
        problems.append("there is still a Snippets tab")
    outcome = verdict(problems, "Tabs: " + ", ".join(tabs))
    outcome.screenshot = shots[0] if shots else None
    return outcome


@check("Preferences", "prefs_send",
       "“Send each dictation automatically”: off, choices up to 4 seconds")
def prefs_send(run):
    run.vm.ui("tab", "Text", PREFS)
    box = "Send each dictation automatically (press Enter)"
    problems = []
    before = states_of(run, "check box", box)
    combo_before = states_of(run, "combo box", "After 2 seconds")
    if before is None or combo_before is None:
        return Outcome("fail", "the option or its Send dropdown is missing")
    if "checked" in before:
        problems.append("it's ticked by default")
    if "sensitive" in combo_before:
        problems.append("“Send: After 2 seconds” isn't greyed while unticked")
    items = [i["name"] for i in run.vm.ui("items", "combo box", "After 2 seconds", PREFS) or []]
    wanted = ["Right away", "After 1 second"] + [f"After {n} seconds" for n in (2, 3, 4)]
    if items != wanted:
        problems.append(f"choices are {items}")
    run.vm.ui("click", "check box", box, PREFS)
    time.sleep(0.5)
    if "sensitive" not in (states_of(run, "combo box", "After 2 seconds") or set()):
        problems.append("ticking it doesn't enable the Send dropdown")
    run.vm.ui("click", "check box", box, PREFS)
    return verdict(problems, "Off, Send greyed until ticked, choices Right away to After 4 seconds")


@check("Preferences", "prefs_text_formatting",
       "Text defaults: numbers as written, no Swiss German, plain text in terminals on")
def prefs_text_formatting(run):
    problems = []
    if find(run, "combo box", "As the speech model writes them") is None:
        problems.append("Numbers doesn't read “As the speech model writes them”")
    # Offered only when German is in play; this is an English system.
    if states_of(run, "check box", "Swiss German spelling (ß → ss)", hidden=True) is not None:
        problems.append("Swiss German spelling is offered on an English system")
    plain = states_of(run, "check box", "Plain text in terminals and code editors", hidden=True)
    if plain is None or "checked" not in plain:
        problems.append("plain text in terminals is missing or off")
    return verdict(problems, "Numbers as the speech model writes them, no Swiss German spelling, "
                             "plain text in terminals ticked")


@check("Preferences", "prefs_folds", "Folds are buttons with a note beside them, no arrows")
def prefs_folds(run):
    problems = []
    texts = run.vm.ui("texts", PREFS) or []
    if find(run, "button", "Show fine-tuning") is None:
        problems.append("no “Show fine-tuning” button")
    elif "formatting, inserting text, accessibility, privacy, AI" not in texts:
        problems.append("no “formatting, inserting text, accessibility, privacy, AI” beside it")
    else:
        open_fold(run, "Show fine-tuning")
        if find(run, "button", "Hide fine-tuning") is None:
            problems.append("“Show fine-tuning” didn't turn into “Hide fine-tuning”")
        run.vm.ui("click", "button", "Hide fine-tuning", PREFS)
    run.vm.ui("tab", "System", PREFS)
    texts = run.vm.ui("texts", PREFS) or []
    # Closed with "✓ everything is set up", or open by itself on a problem.
    if find(run, "button", "Show system check") is not None:
        if "✓ everything is set up" not in texts:
            problems.append("System check is closed without “✓ everything is set up”")
    elif find(run, "button", "Hide system check") is not None:
        if "⚠ something needs your attention" not in texts:
            problems.append("System check opened by itself without saying why")
    else:
        problems.append("no System check button")
    run.vm.ui("tab", "Dictation", PREFS)
    texts = run.vm.ui("texts", PREFS) or []
    if find(run, "button", "Show more shortcuts") is None:
        problems.append("no “Show more shortcuts” button")
    elif "cheat sheet Ctrl+Alt+V · paste last Ctrl+Alt+P · Preferences Ctrl+Alt+O" not in texts:
        problems.append("the shortcut keys aren't beside “Show more shortcuts”")
    if find(run, "button", "Change model or device") is None:
        problems.append("no “Change model or device” button")
    run.vm.ui("tab", "Sound", PREFS)
    run.vm.ui("click", "button", "Customize the recording indicator", PREFS, check=True)
    indicator = "Recording Indicator"
    if run.vm.ui("find", "button", "Show fine position", indicator, timeout=10) is None:
        problems.append("no “Show fine position” in the Recording Indicator window")
    elif "not moved" not in (run.vm.ui("texts", indicator) or []):
        problems.append("“not moved” isn't beside “Show fine position”")
    follows = run.vm.ui("find", "check box", "Follows the window you’re dictating into",
                        indicator, timeout=5)
    if follows is None or "checked" not in follows["states"]:
        problems.append("“Follows the window you’re dictating into” isn't ticked by default")
    run.vm.ui("click", "button", "Done", indicator)
    run.vm.ui("tab", "Labs", PREFS)
    return verdict(problems, "Show fine-tuning, System check, Show more shortcuts, Change model "
                             "or device and Show fine position: buttons with their notes")


@check("Preferences", "prefs_labs", "Labs tab, everything off")
def prefs_labs(run):
    names = {w["name"]: w for w in widgets(run)}
    wanted_buttons = ["How these work", "Send feedback", "Show tips again"]
    wanted_boxes = ["Voice editing", "Select and move by voice",
                    "Apps, windows, keys and the mouse by voice"]
    problems = [f"no “{b}” button" for b in wanted_buttons if b not in names]
    boxes = [b for b in wanted_boxes if b in names]
    if len(boxes) != 3:
        problems.append(f"Labs options found: {boxes}")
    problems += [f"“{b[:30]}” is on" for b in boxes
                 if "checked" in names.get(b, {}).get("states", [])]
    # The dropdown's name is its choice: "Nothing extra" when it's off.
    talking = run.vm.ui("items", "combo box", "Nothing extra", PREFS, timeout=5)
    if [i["name"] for i in talking or []] != [
            "Nothing extra", "Show the words in a box", "Type each phrase when you pause"]:
        problems.append("“While you talk” doesn't read “Nothing extra” with its three choices")
    return verdict(problems, "Voice editing, Select and move, Apps, windows, keys and the mouse "
                             "off, While you talk on Nothing extra; How these work and "
                             "Send feedback present")


@check("Preferences", "prefs_audio_defaults",
       "Sound: other sound “Pause music and videos”, mic on System Default")
def prefs_audio_defaults(run):
    run.vm.ui("tab", "Sound", PREFS)
    problems = []
    sound = run.vm.ui("items", "combo box", "Pause music and videos", PREFS, timeout=5)
    choices = [i["name"] for i in sound or []]
    if not choices:
        problems.append("“Other sound while you dictate” doesn't read “Pause music and videos”")
    elif choices != ["Pause music and videos", "Pause music and videos, turn the rest down",
                     "Turn everything down", "Leave it alone"]:
        problems.append(f"its choices are {choices}")
    if find(run, "combo box", "System Default") is None:
        problems.append("the microphone isn't on System Default")
    return verdict(problems, "Other sound: Pause music and videos (four choices), System Default "
                             "microphone")


@check("Preferences", "prefs_mic_test",
       "Preferences mic test records, and Replay is offered afterwards")
def prefs_mic_test(run):
    run.vm.ui("click", "button", "Start Recording", PREFS, check=True)
    time.sleep(0.5)
    run.play("basic")
    stop = states_of(run, "button", "Stop Recording") or set()
    run.vm.ui("click", "button", "Stop Recording", PREFS)
    time.sleep(1)
    replay = states_of(run, "button", "Replay the test recording") or set()
    shot = run.shot("prefs-mic-test")
    problems = []
    if "sensitive" not in stop:
        problems.append("Stop Recording wasn't available while recording")
    if "sensitive" not in replay:
        problems.append("Replay isn't available after recording")
    outcome = verdict(problems, "Recorded from the pretend mic; Replay became available")
    outcome.screenshot = shot
    return outcome


@check("Preferences", "prefs_languages", "Dictation: one Language dropdown, setup in one line")
def prefs_languages(run):
    run.vm.ui("tab", "Dictation", PREFS)
    problems = []
    language = run.vm.ui("items", "combo box", "Detect automatically", PREFS, timeout=5)
    items = [i["name"] for i in language or []]
    if not items:
        problems.append("the Language dropdown doesn't read “Detect automatically”")
    else:
        languages = [i for i in items if i not in ("Detect automatically", "Two or more languages…")]
        if len(languages) != 35 or "Japanese (日本語)" not in languages:
            problems.append(f"Language lists {len(languages)} languages")
        if "Two or more languages…" not in items:
            problems.append("“Two or more languages…” isn't offered on Parakeet")
        if any(FLAGS.search(i) for i in items):
            problems.append("flags in the language list")
    texts = run.vm.ui("texts", PREFS) or []
    if not any(t.startswith("Parakeet on") and "detects the language" in t for t in texts):
        problems.append("no “Parakeet on … · detects the language” line")
    if not any("recommended setup" in t for t in texts):
        problems.append("no “You're on the recommended setup” line")
    run.vm.ui("click", "button", "Cancel", PREFS)
    return verdict(problems, "Detect automatically, 35 native-name languages and “Several "
                             "languages…” on Parakeet; the setup line and the recommended setup")


@check("Preferences", "prefs_model_switch",
       "Model: Parakeet to small and back, Preferences stays open; Cancel keeps Parakeet")
def prefs_model_switch(run):
    """Switching the model and back must keep Preferences open (a model
    change once crashed it) and keep "Two or more languages…" in the Language
    list, which every model offers."""
    # Preferences is its own process: an uncaught error in a GTK handler goes
    # to the tray's output, not always into the log.
    out_mark, mark = run.log_mark(OUT), run.log_mark()
    # prefs_languages' Cancel lets go of the pidfile a moment before that
    # Preferences exits, and opening one in between brings nothing up.
    run.vm.ssh("timeout 10 sh -c 'while pgrep -f [t]uxtalk.prefs >/dev/null; do sleep 0.3; done'",
               check=False)
    run.dbus("OpenPreferences")
    if run.vm.ui("find", "page tab", "Dictation", PREFS, timeout=30) is None:
        return Outcome("fail", "Preferences didn't open")
    problems, closed, shot = [], False, None
    try:
        run.vm.ui("tab", "Dictation", PREFS)
        open_fold(run, "Change model or device")
        # The Model dropdown is named by the id of its model (its first
        # column), its entries by what they show. Small is picked again at
        # the end, so Cancel has a change to throw away.
        small = ("small", "~small — good balance")
        back = ("small", "parakeet-v3", "~Parakeet — recommended")
        steps = [("parakeet-v3",) + small, back, ("parakeet-v3",) + small]
        for current, model, entry in steps:
            if run.vm.ui("pick", "combo box", current, entry, PREFS, timeout=5) is None:
                problems.append(f"couldn't pick {model} in the Model dropdown")
                break
            time.sleep(1.5)     # the loop happened at once, so 1.5 s is enough
            if run.vm.ui("find", "page tab", "Dictation", PREFS, timeout=10) is None:
                problems.append(f"Preferences closed after picking {model}")
                closed = True
                break
            if find(run, "combo box", model) is None:
                problems.append(f"the Model dropdown doesn't read {model}")
                break
            languages = [i["name"] for i in run.vm.ui("items", "combo box", "Detect automatically",
                                                      PREFS, timeout=5) or []]
            if not languages:
                problems.append(f"no Language dropdown after picking {model}")
            elif "Two or more languages…" not in languages:
                problems.append(f"no “Two or more languages…” after picking {model}")
        shot = run.shot("prefs-model-switch")
    finally:
        cancelled = not closed and run.vm.ui("click", "button", "Cancel", PREFS, timeout=5)
    if not closed:
        time.sleep(1)
        if not cancelled:
            problems.append("couldn't press Cancel")
        elif run.vm.ui("find", "page tab", "Dictation", PREFS, timeout=1) is not None:
            problems.append("Preferences stayed open after Cancel")
    model = run.config().get("model", "").strip('"')
    if model != "parakeet-v3":
        problems.append(f"Cancel left the model at {model}")
    lines = (run.log_since(mark) + run.log_since(out_mark, OUT)).splitlines()
    errors = ([line for line in lines if "RecursionError" in line]
              or [line for line in lines if "Traceback" in line])
    if errors:
        problems.append(f"in the log: “{errors[0].strip()[:120]}”")
    outcome = verdict(problems, "Parakeet to small and back: Preferences stayed open and the "
                                "Language list kept “Two or more languages…”; small again, then "
                                "Cancel kept Parakeet")
    outcome.screenshot = shot
    return outcome


@check("Preferences", "prefs_key",
       "Ctrl+Alt+O opens Preferences, typing goes into its search box, and brings it forward")
def prefs_key(run):
    """Pressed in the test window, the key opens Preferences and types
    nothing there, and a letter typed next goes into the search box (the
    keyboard starts on the tabs, so the box shows its hint); pressed again
    with the test window clicked in front, it brings Preferences back in
    front, the keyboard in the search box. The tray says which it did in
    the log."""
    def search_box():
        return run.vm.ui("find", "text|entry", "Search Preferences", PREFS, timeout=3)

    def search_focused():
        found = search_box()
        return found is not None and "focused" in found["states"]

    def prefs_in_front():
        return any(w["title"] == PREFS and "active" in w["states"]
                   for w in run.vm.ui("windows") or [])

    # The last check's Cancel lets go of the pidfile a moment before its
    # Preferences exits (prefs_model_switch).
    run.vm.ssh("timeout 10 sh -c 'while pgrep -f [t]uxtalk.prefs >/dev/null; do sleep 0.3; done'",
               check=False)
    run.sink_ready(fresh=True)
    mark = run.log_mark()
    run.vm.tap("ctrl", "alt", "o")
    if run.vm.ui("find", "page tab", "Dictation", PREFS, timeout=30) is None:
        return Outcome("fail", "Ctrl+Alt+O didn't open Preferences",
                       screenshot=run.shot("prefs-key"))
    problems = []
    try:
        time.sleep(1)
        run.vm.tap("w")
        time.sleep(0.5)
        if (search_box() or {}).get("text") != "w":
            problems.append("opened, a letter typed didn't go into the search box")
        # Read before sink_ready, which empties the test window.
        if typed := run.sink_text():
            problems.append(f"the first press typed {typed!r} into the test window")
        run.sink_ready()                      # the test window clicked in front
        run.vm.tap("ctrl", "alt", "o")
        if run.wait_log(mark, "Preferences already open; brought it to the front",
                        timeout=10) is None:
            problems.append("the tray never said it brought Preferences to the front")
        time.sleep(1.5)
        if not prefs_in_front():
            problems.append("pressed again, Preferences didn't come to the front")
        elif not search_focused():
            problems.append("brought forward, the keyboard wasn't in the search box")
        shot = run.shot("prefs-key")
    finally:
        run.vm.ui("click", "button", "Cancel", PREFS, timeout=5)
    if typed := run.sink_text():
        problems.append(f"the second press typed {typed!r} into the test window")
    outcome = verdict(problems, "Ctrl+Alt+O opened Preferences, a letter typed went into the "
                                "search box; pressed again it came back in front, the keyboard "
                                "in the box; nothing typed into the test window")
    outcome.screenshot = shot
    return outcome
