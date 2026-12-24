"""Break it on purpose (RELEASE.md, Step 4b): dictation while things go wrong
around it. Each passes when no words are lost, the user is told what went
wrong, and the next dictation works without a restart.

The microphone busy or gone, a keyboard plugged in after TuxTalk started (one
that's a mouse too), a remapper holding every keyboard, a slow desktop, and
a window or a password box opening while the words are typed. Each puts the
VM back as it found it.
"""
import ast
import contextlib
import functools
import re
import shlex
import time

from harness import Outcome, check, heard_in
from vmlib import REMOTE, _virsh

SECTION = "Break it on purpose"
LONG = "break_long"         # a sentence long enough to be typed over a second or two
SHORT = "vitamin"
F8 = 66                     # its evdev key code, for the fake keyboard
FIFO = f"/tmp/tt-{REMOTE}-keys"


def written(log):
    """The text TuxTalk made of the last dictation in *log*, as it goes in."""
    found = re.findall(r"Normalized text: (.*)", log)
    if not found:
        return None
    try:
        return ast.literal_eval(found[-1]).rstrip(" ")
    except (SyntaxError, ValueError):
        return found[-1]


def short_works(run, how):
    """Problems with a plain dictation afterwards, *how* naming what went
    before: none when it typed what was heard."""
    run.sink_ready(fresh=True)
    typed, heard, log = run.say(SHORT)
    text = written(log)
    if text is None:
        return [f"the next dictation after {how} made no text"]
    if (typed or "").rstrip(" ") != text:
        return [f"the next dictation after {how} typed {typed!r}, not {text!r}"]
    return []


@contextlib.contextmanager
def logged(run, **settings):
    """Dictated text in the log (log_transcripts), and any other *settings*,
    for the block: what TuxTalk made of a dictation is what must arrive."""
    settings["log_transcripts"] = True
    with run.settings_put_back(*settings):
        run.ensure_config(**settings)
        yield


def break_check(check_id, name):
    """check() for this section, each run with dictated text logged."""
    def register(func):
        @functools.wraps(func)
        def with_text_logged(run):
            with logged(run):
                return func(run)
        return check(SECTION, check_id, name)(with_text_logged)
    return register


def _popup_outcome(run, mode, box):
    """A dictation into a test window that opens a dialog (a password box
    for *mode* "popup-password") once its first words are in."""
    run.vm.ssh(f"rm -f ~/{REMOTE}/popsink.txt.popup*")
    with logged(run, injection_mode="type"):   # typed: a paste can't be interrupted
        run.sink_ready("popsink", "TT Popup Sink", fresh=True, mode=mode)
        typed, heard, log = run.say(LONG, sink="popsink")
        popped = run.vm.read(f"~/{REMOTE}/popsink.txt.popup")
        opened = not run.vm.ssh(f"test -e ~/{REMOTE}/popsink.txt.popup-focus",
                                check=False).returncode
        shot = run.shot(f"break-{mode}")
        run.close_sink("popsink")
    text, typed = written(log), (typed or "").rstrip(" ")
    if not opened:
        return Outcome("error", "the dialog never took the focus: nothing was tested",
                       typed=typed, heard=heard, screenshot=shot)
    problems = []
    if popped:
        problems.append(f"{len(popped)} characters went into the {box}: {popped!r}")
    if typed != text and "Typing stopped partway" not in log:
        problems.append("part of the dictation is missing and the user wasn't told")
    detail = "; ".join(problems) or (
        "Nothing went into the " + box + (", and typing stopped with a notice"
                                          if typed != text else ""))
    return Outcome("fail" if problems else "pass", detail, expected=text, typed=typed,
                   heard=heard, screenshot=shot)


@break_check("break_window_opens", "A window opening while words are typed gets none of them")
def window_opens(run):
    return _popup_outcome(run, "popup", "new window")


@break_check("break_password_opens",
             "A password box opening while words are typed gets none of them")
def password_opens(run):
    return _popup_outcome(run, "popup-password", "password box")


@break_check("break_slow_desktop", "On a slow desktop every word arrives, in order")
def slow_desktop(run):
    """A quarter of one processor for the whole VM, as an old laptop busy
    with an update, typing key by key as on X11: key events pile up, and
    too fast they overflow."""
    run.sink_ready(fresh=True)
    _virsh("schedinfo", run.vm.spec.domain, "--live", "--set", "vcpu_quota=25000")
    try:
        with logged(run, injection_mode="type"):
            typed, heard, log = run.say(LONG)
    finally:
        _virsh("schedinfo", run.vm.spec.domain, "--live", "--set", "vcpu_quota=-1")
    text, typed = written(log), (typed or "").rstrip(" ")
    problems = [] if typed == text else [f"typed {typed!r}, not {text!r}"]
    problems += short_works(run, "the slow spell")
    return Outcome("fail" if problems else "pass", "; ".join(problems) or "All of it, in order",
                   expected=text, typed=typed, heard=heard)


def _module_ids(run, *names):
    """The pactl module numbers of the sinks and sources named *names*."""
    listed = run.vm.ssh("pactl list short modules", check=False).stdout
    return [line.split()[0] for line in listed.splitlines()
            if any(f"_name={name} " in line + " " for name in names)]


@break_check("break_mic_unplugged",
             "The microphone unplugged while talking: what was said goes in, the next one works")
def mic_unplugged(run):
    """tt_mic, the default source, taken away a second into the phrase, the
    dictation key still down; then plugged in again, as a USB microphone
    pulled out and put back."""
    run.sink_ready(fresh=True)
    wav = run.upload(LONG)
    mark = run.log_mark()
    run.vm.key_down("f8")
    try:
        time.sleep(0.4)
        run.vm.ssh(f"setsid -f pw-play --target tt_voice ~/{wav} >/dev/null 2>&1 < /dev/null")
        time.sleep(2.5)
        ids = _module_ids(run, "tt_mic", "tt_voice")
        run.vm.ssh(" && ".join(f"pactl unload-module {i}" for i in ids) or "true", check=False)
        time.sleep(1.5)
    finally:
        run.vm.key_up("f8")
    typed = run.wait_dictation(mark)
    log = run.log_since(mark)
    run.vm.ssh(f"~/{REMOTE}/vmic.sh", check=False)
    problems = [] if ids else ["tt_mic wasn't there to unplug"]
    if "Traceback" in log:
        problems.append("an error in the log")
    if not (typed or "").strip() and not re.search(r"(?i)microphone", log):
        problems.append("nothing typed, and nothing said about the microphone")
    problems += short_works(run, "plugging it back in")
    detail = "; ".join(problems) or f"Typed before the unplug: {(typed or '').strip()!r}"
    return Outcome("fail" if problems else "pass", detail, typed=typed, heard=heard_in(log))


@break_check("break_mic_busy",
             "A microphone another program has open still records, shared")
def mic_busy(run):
    """The sound card's own input as the default source, held open by a
    recording, and TuxTalk set to it by its card name (hw:), as Arch's
    PortAudio, which lists no PipeWire devices, leaves it (issue #84)."""
    sources = run.vm.ssh("pactl list short sources", check=False).stdout
    card = next((line.split()[1] for line in sources.splitlines()
                 if line.split()[1:2] and line.split()[1].startswith("alsa_input.")), None)
    if card is None:
        return Outcome("skip", "This VM has no sound card input")
    run.vm.ssh(f"pactl set-default-source {card} && setsid -f pw-record --target {card} "
               f"/dev/null >/dev/null 2>&1 < /dev/null")
    try:
        with run.settings_put_back("mic"):
            run.set_config(mic="hw:0,0")
            run.sink_ready(fresh=True)
            mark = run.log_mark()
            run.vm.tap("f8", hold=2.5)
            log = run.wait_log(mark, "Recording started", "Could not start recording",
                               timeout=20) or ""
            time.sleep(4)
            log = run.log_since(mark)
    finally:
        run.vm.ssh("pkill -f '[p]w-record --target' ; pactl set-default-source tt_mic",
                   check=False)
    problems = []
    if "in use by another program: recording it through PipeWire" not in log:
        said = [line.split(" - ")[-1] for line in log.splitlines()
                if re.search(r"(?i)microphone|mic\b|recording|device", line)]
        problems.append(f"TuxTalk didn't record it through PipeWire ({' / '.join(said)[:600]})")
    if "Recording started" not in log:
        problems.append("no recording started")
    problems += short_works(run, "the busy microphone")
    detail = "; ".join(problems) or "Recorded through PipeWire, shared, and the next one worked"
    return Outcome("fail" if problems else "pass", detail)


def _fake_keyboard(run, *args):
    """guest/fake_keyboard.py started as root with *args*; True once ready."""
    line = " ".join(shlex.quote(a) for a in args)
    run.vm.ssh(f"sudo -n setsid -f python3 ~/{REMOTE}/fake_keyboard.py {line} "
               f"> ~/{REMOTE}/fake_keyboard.out 2>&1 < /dev/null")
    for _ in range(20):
        if "ready" in run.vm.read(f"~/{REMOTE}/fake_keyboard.out"):
            return True
        time.sleep(0.5)
    return False


def _unplug_fake_keyboard(run):
    run.vm.ssh("sudo -n pkill -f '[f]ake_keyboard.py'", check=False)
    time.sleep(2)


@break_check("break_keyboard_later",
             "A keyboard plugged in after TuxTalk started, one that's a mouse too, works its hotkey")
def keyboard_later(run):
    """A new keyboard with mouse buttons, as a Logitech receiver plugged in
    later shows (issue #26): its F8 must start a dictation."""
    run.sink_ready(fresh=True)
    if not _fake_keyboard(run, "combo", FIFO):
        _unplug_fake_keyboard(run)
        return Outcome("error", "the fake keyboard didn't start")
    try:
        time.sleep(3)                               # TuxTalk notices new keyboards
        mark = run.log_mark()
        run.vm.ssh(f"echo 'down {F8}' > {FIFO}")
        time.sleep(0.4)
        run.play(SHORT)
        time.sleep(0.3)
        run.vm.ssh(f"echo 'up {F8}' > {FIFO}")
        typed = run.wait_dictation(mark)
        log = run.log_since(mark)
    finally:
        _unplug_fake_keyboard(run)
    text = written(log)
    problems = [] if text and (typed or "").rstrip(" ") == text else [
        "its F8 didn't start a dictation" if "Recording started" not in log
        else f"typed {typed!r}, not {text!r}"]
    problems += short_works(run, "unplugging it")
    return Outcome("fail" if problems else "pass", "; ".join(problems) or
                   "Its F8 dictated, and the built-in keyboard still did after unplugging",
                   expected=text, typed=typed, heard=heard_in(log))


@break_check("break_remapper",
             "With a key remapper holding every keyboard (keyd, kanata), F8 still dictates")
def remapper(run):
    """A remapper grabs each keyboard for itself and sends its keys on from
    a keyboard of its own: TuxTalk has to hear F8 from that one."""
    run.sink_ready(fresh=True)
    if not _fake_keyboard(run, "remap", "TT remapped keyboard"):
        _unplug_fake_keyboard(run)
        return Outcome("error", "the remapper didn't start")
    try:
        time.sleep(3)
        typed, heard, log = run.say(SHORT)
    finally:
        _unplug_fake_keyboard(run)
    text = written(log)
    problems = [] if text and (typed or "").rstrip(" ") == text else [
        "F8 didn't start a dictation" if "Recording started" not in log
        else f"typed {typed!r}, not {text!r}"]
    problems += short_works(run, "the remapper quit")
    return Outcome("fail" if problems else "pass", "; ".join(problems) or
                   "F8 through the remapper dictated, and without it afterwards",
                   expected=text, typed=typed, heard=heard)
