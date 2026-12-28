"""Break it on purpose (RELEASE.md, Step 4b): dictation while things go wrong
around it. Each passes when no words are lost, the user is told what went
wrong, and the next dictation works without a restart.

The microphone busy or gone, a keyboard plugged in after TuxTalk started (one
that's a mouse too), a remapper holding every keyboard, a slow desktop, a
window or a password box opening while the words are typed, and the clock
set back. Each puts the VM back as it found it, but for Recent Dictations,
which the popup checks empty first.
"""
import ast
import contextlib
import functools
import json
import re
import shlex
import time

from checks_update import restart_tuxtalk
from harness import Outcome, check, heard_in
from vmlib import REMOTE, _virsh

SECTION = "Break it on purpose"
LONG = "break_long"         # a sentence long enough to be typed over a second or two
SHORT = "vitamin"
F8 = 66                     # its evdev key code, for the fake keyboard
FIFO = f"/tmp/tt-{REMOTE}-keys"
# What a window opening mid-line may get before TuxTalk notices: it looks
# every few keys (keyboard_output.WATCH_FOCUS_KEYS), and the desktop tells
# of the new window a moment late: 2 to 7 letters on most desktops, 6 to
# 14 on GNOME and Cinnamon, about 22 on COSMIC, as Help says. A letter that
# kept repeating there is hundreds.
POPUP_LETTERS = {"gnome": 15, "cinnamon": 15, "cosmic": 25}
POPUP_LETTERS_ELSEWHERE = 8
# How long after F8 goes down a card another program holds may take to be
# said: about 2 s, and the 6 s it took before 0.30 must fail, with the
# harness's half-second look at the log and SSH's own time on top.
MIC_HELD_SAID_S = 4.5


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
    for *mode* "popup-password") once its first words are in. COSMIC names a
    window by its app alone, so there a dialog of the same app is the same
    window to TuxTalk, as Help says: the dialog comes from another app."""
    if why := run.window_blind():
        return Outcome("skip", why)
    other_app = "cosmic" in run.vm.spec.tags
    # Recent Dictations emptied: both checks say the same sentence.
    run.vm.ssh(f"rm -f ~/{REMOTE}/popsink.txt.popup* /run/user/$(id -u)/talktype-history.json")
    with logged(run, injection_mode="type"):   # typed: a paste can't be interrupted
        run.sink_ready("popsink", "TT Popup Sink", fresh=True,
                       mode=mode + ("-other-app" if other_app else ""))
        typed, heard, log = run.say(LONG, sink="popsink")
        popped = run.vm.read(f"~/{REMOTE}/popsink.txt.popup")
        opened = not run.vm.ssh(f"test -e ~/{REMOTE}/popsink.txt.popup-focus",
                                check=False).returncode
        shot = run.shot(f"break-{mode}")
        run.close_sink("popsink")
    text, typed = written(log), (typed or "").rstrip(" ")
    if not opened or not text:
        why = "the dialog never took the focus" if text else "TuxTalk made no text"
        return Outcome("error", why + ": nothing was tested",
                       typed=typed, heard=heard, screenshot=shot)
    problems = []
    allowed = max((POPUP_LETTERS.get(tag, POPUP_LETTERS_ELSEWHERE) for tag in run.vm.spec.tags),
                  default=POPUP_LETTERS_ELSEWHERE)
    if len(popped) > allowed:
        problems.append(f"{len(popped)} characters went into the {box}: {popped!r}")
    if typed != text and "Typing stopped partway" not in log:
        problems.append("part of the dictation is missing and the user wasn't told")
    if typed != text and not _in_recent_dictations(run, text):
        problems.append("the whole dictation isn't in Recent Dictations")
    detail = "; ".join(problems) or (
        (f"{len(popped)} letters" if popped else "Nothing") + " went into the " + box
        + (" of another app" if other_app else "")
        + (", and typing stopped with a notice" if typed != text else ""))
    return Outcome("fail" if problems else "pass", detail, expected=text, typed=typed,
                   heard=heard, screenshot=shot)


def _in_recent_dictations(run, text):
    """Whether the newest of Recent Dictations, in the session's runtime
    folder (service/history.py, newest first), is *text* whole."""
    listed = run.vm.ssh("cat /run/user/$(id -u)/talktype-history.json", check=False).stdout
    try:
        entries = json.loads(listed)
    except ValueError:
        return False
    return (isinstance(entries, list) and bool(entries) and isinstance(entries[0], str)
            and entries[0].strip() == text.strip())


@break_check("break_window_opens",
             "A window opening while words are typed gets a few letters at most")
def window_opens(run):
    return _popup_outcome(run, "popup", "new window")


@break_check("break_password_opens",
             "A password box opening while words are typed gets a few letters at most")
def password_opens(run):
    return _popup_outcome(run, "popup-password", "password box")


@break_check("break_slow_desktop", "On a slow desktop every word arrives, in order")
def slow_desktop(run):
    """A quarter of one processor for the whole VM, as an old laptop busy
    with an update, typing key by key as on X11: key events pile up, and
    too fast they overflow."""
    run.sink_ready(fresh=True)
    domain = run.vm.spec.domain
    info = _virsh("schedinfo", domain, "--live").stdout
    was = re.search(r"vcpu_quota\s*:\s*(-?\d+)", info)
    period = re.search(r"vcpu_period\s*:\s*(\d+)", info)
    # The quota is each virtual processor's, a share of its period: shared
    # out, a quarter of one processor for the VM.
    processors = int(re.search(r"CPU\(s\):\s*(\d+)", _virsh("dominfo", domain).stdout)[1])
    quota = (int(period[1]) if period else 100000) // 4 // processors
    _virsh("schedinfo", domain, "--live", "--set", f"vcpu_quota={max(1000, quota)}")
    try:
        with logged(run, injection_mode="type"):
            typed, heard, log = run.say(LONG)
    finally:
        _virsh("schedinfo", domain, "--live", "--set", f"vcpu_quota={was[1] if was else -1}")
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
    """tt_mic, the default source, taken away two and a half seconds into
    the phrase, the dictation key still down; then plugged in again, as a USB microphone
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
        unplug = " && ".join(f"pactl unload-module {i}" for i in ids)
        unplugged = len(ids) == 2 and not run.vm.ssh(unplug, check=False).returncode
        time.sleep(1.5)
    finally:
        run.vm.key_up("f8")
    typed = run.wait_dictation(mark)
    log = run.log_since(mark)
    run.vm.ssh(f"~/{REMOTE}/vmic.sh", check=False)
    problems = [] if unplugged else ["tt_mic wasn't there to unplug, or stayed"]
    if "Traceback" in log:
        problems.append("an error in the log")
    if "didn't stop within" in log:
        problems.append("the microphone's stream didn't stop")
    if not (typed or "").strip():
        problems.append("nothing typed of the 2.5 s said before the unplug")
    problems += short_works(run, "plugging it back in")
    detail = "; ".join(problems) or f"Typed before the unplug: {(typed or '').strip()!r}"
    return Outcome("fail" if problems else "pass", detail, typed=typed, heard=heard_in(log))


def _capture_device(run):
    """(its hw: name, how many programs it takes at once) of the VM's first
    sound card input, from arecord -l; None without one, or without arecord."""
    listed = run.vm.ssh("arecord -l 2>/dev/null", check=False).stdout
    found = re.search(r"card (\d+):.*?device (\d+):.*?\n\s*Subdevices: \d+/(\d+)", listed)
    return (f"hw:{found[1]},{found[2]}", int(found[3])) if found else None


def _mic_lines(log):
    """What *log* says about the microphone and recording, on one line."""
    return " / ".join(line.split(" - ")[-1] for line in log.splitlines()
                      if re.search(r"(?i)microphone|recording|device", line))[:600]


class _NotTaken(Exception):
    """The other program didn't take the card: nothing was tested."""


def _dictate_from(run, mic, take, free):
    """TuxTalk set to the microphone *mic*, "" for System Default (the
    service restarts, and lists the card while it's free), then *take*() run,
    another program taking the card (_NotTaken if it couldn't), F8 held 2.5 s,
    *free*() run, F8 held again, and the setting put back: what the log said
    from the restart to the card's freeing, how long it took after F8 went
    down to say whether it could record, and whether the same service
    recorded once the card was free. The card hears none of the phrases (they play into tt_mic),
    so nothing is typed."""
    with run.settings_put_back("mic"):
        mark = run.log_mark()
        if not mic:
            run.set_config(mic="")
            restart_tuxtalk(run)        # set already, it wouldn't restart
        else:
            run.set_config(mic=mic)
            if not re.search(rf"Microphone '{re.escape(mic)}': \[\d+\]", run.log_since(mark)):
                raise _NotTaken(f"TuxTalk didn't list {mic} while it was free "
                                f"({_mic_lines(run.log_since(mark))})")
        run.sink_ready(fresh=True)
        try:
            take()
            run.vm.key_down("f8")
            started = time.monotonic()
            try:
                run.wait_log(mark, "Recording started", "Could not start recording", timeout=20)
                took = time.monotonic() - started
                time.sleep(max(0.0, 2.5 - took))
            finally:
                run.vm.key_up("f8")
            time.sleep(4)
            busy = run.log_since(mark)
        finally:
            free()
        time.sleep(1)
        again = run.log_mark()
        run.vm.tap("f8", hold=1.5)
        recovered = run.wait_log(again, "Recording started", "Could not start recording",
                                 timeout=20)
        time.sleep(4)
        return busy, took, "Recording started" in (recovered or "")


def _record_through_pipewire(run, card):
    """*card*, a PipeWire source, made the default and recorded by pw-record,
    as a call or a recorder does; _NotTaken unless PipeWire then says the
    card is recording. PipeWire's own device records the default source, so
    TuxTalk shares only that one (microphones.shared_route)."""
    run.vm.ssh(f"pactl set-default-source {card} && setsid -f pw-record --target {card} "
               f"/tmp/tt-busy.wav >/tmp/tt-busy.err 2>&1 < /dev/null")
    time.sleep(2)
    if not re.search(rf"{re.escape(card)}\s.*RUNNING",
                     run.vm.ssh("pactl list short sources", check=False).stdout):
        err = run.vm.ssh("cat /tmp/tt-busy.err", check=False).stdout.strip()
        raise _NotTaken(f"pw-record didn't keep the card recording: {err[:300]!r}")


def _hold_with_arecord(run, hw, programs):
    """arecord opening the card *hw* directly, once for each of the
    *programs* it takes at once, as an audio program that takes the card
    for itself; _NotTaken unless all of them are holding it."""
    run.vm.ssh(" ; ".join([f"setsid -f arecord -q -D {hw} -f S16_LE -r 48000 -c 2 /dev/null "
                           f">/dev/null 2>>/tmp/tt-held.err < /dev/null"] * programs))
    time.sleep(1)
    holding = run.vm.ssh("pgrep -c -x arecord", check=False).stdout.strip()
    if holding != str(programs):
        err = run.vm.ssh("cat /tmp/tt-held.err", check=False).stdout.strip()
        raise _NotTaken(f"{holding or 0} of {programs} arecord held {hw}: {err[:300]!r}")


def _card_source(run):
    """PipeWire's source for the VM's sound card input, or None."""
    sources = run.vm.ssh("pactl list short sources", check=False).stdout
    return next((line.split()[1] for line in sources.splitlines()
                 if line.split()[1:2] and line.split()[1].startswith("alsa_input.")), None)


def _busy_outcome(run, mic, direct):
    """A dictation from *mic* ("" for System Default) while another program
    records the sound card through PipeWire, the card made the desktop's
    default: it must record, and say it shares the card, unless
    *direct*(log, (hw name, programs it takes)) names why it needn't."""
    found, card = _capture_device(run), _card_source(run)
    if card is None or found is None:
        return Outcome("skip", "This VM has no sound card input, or no arecord to find it")
    def free():
        run.vm.ssh("pkill -f '[p]w-record --target' ; rm -f /tmp/tt-busy.wav /tmp/tt-busy.err ; "
                   "pactl set-default-source tt_mic", check=False)
        # PipeWire keeps a card open a while after its last stream ends
        # (WirePlumber's suspend timeout, 5 s): no program opens it until then.
        give_up = time.monotonic() + 10
        while time.monotonic() < give_up and not re.search(
                rf"{re.escape(card)}\s.*SUSPENDED",
                run.vm.ssh("pactl list short sources", check=False).stdout):
            time.sleep(0.5)
    try:
        log, _took, recovered = _dictate_from(
            run, mic, lambda: _record_through_pipewire(run, card), free)
    except _NotTaken as e:
        return Outcome("error", str(e))
    shared = "in use by another program: recording it through PipeWire" in log
    problems = [] if "Recording started" in log else [f"no recording started ({_mic_lines(log)})"]
    if not recovered:
        problems.append("it didn't record again once the card was free")
    how = "recorded through PipeWire, shared" if shared else direct(log, found)
    if how is None:
        problems.append(f"TuxTalk opened the card itself and didn't say it shared it "
                        f"({_mic_lines(log)})")
    if "Traceback" in log:
        problems.append("an error in the log")
    problems += short_works(run, "the busy microphone")
    return Outcome("fail" if problems else "pass", "; ".join(problems) or
                   how[0].upper() + how[1:] + ", and the next dictation worked")


def _takes_two(_log, found):
    """Why a card that takes two programs at once needn't be shared."""
    return (f"the card takes {found[1]} programs at once, so it opened directly"
            if found[1] > 1 else None)


@break_check("break_mic_busy",
             "A microphone another program records through PipeWire still records, shared")
def mic_busy(run):
    """TuxTalk set to the sound card by its hw: name, as Arch's PortAudio,
    which lists no PipeWire devices, leaves it, then the card recorded by
    another program through PipeWire (issue #84): TuxTalk records it through
    PipeWire too. A card that takes two programs at once opens directly."""
    found = _capture_device(run)
    return _busy_outcome(run, found[0] if found else "", _takes_two)


@break_check("break_mic_busy_default",
             "On System Default, a microphone another program records through PipeWire "
             "still records")
def mic_busy_default(run):
    """Issue #84 as sxe had it: System Default, the sound card made the
    desktop's default after TuxTalk started, and recorded by another program
    through PipeWire. Where PortAudio names the card only by its hw: name
    (Arch), TuxTalk follows the default onto the card itself, finds it busy
    and records through PipeWire; where PortAudio lists PipeWire's devices,
    System Default picks the default's, which shares it from the start."""
    def direct(log, found):
        picked = re.findall(r"Auto-detected mic: \[\d+\] (.*?) \((?:via|the default)", log)
        if picked and "(hw:" not in picked[-1]:
            return f"System Default picked “{picked[-1]}”, PipeWire's own, which shares it"
        return _takes_two(log, found)
    return _busy_outcome(run, "", direct)


@break_check("break_mic_held",
             "A microphone another program holds for itself: it says so at once, then works")
def mic_held(run):
    """TuxTalk set to the sound card, then every input of it opened by
    arecord, as an audio program that takes the card for itself: TuxTalk
    can't record and must say so in seconds instead of hanging; back on its
    usual microphone, the next dictation works."""
    found = _capture_device(run)
    if found is None:
        return Outcome("skip", "This VM has no sound card input, or no arecord to hold it")
    hw, programs = found
    try:
        log, took, recovered = _dictate_from(
            run, hw, lambda: _hold_with_arecord(run, hw, programs),
            lambda: run.vm.ssh("pkill -x arecord ; rm -f /tmp/tt-held.err", check=False))
    except _NotTaken as e:
        return Outcome("error", str(e))
    problems = []
    if "Could not start recording" not in log:
        problems.append(f"it didn't say it couldn't record ({_mic_lines(log)})")
    elif took > MIC_HELD_SAID_S:
        problems.append(f"it took {took:.1f} s to say so")
    if not recovered:
        problems.append("it didn't record again once the card was free")
    problems += short_works(run, "the card was free again")
    return Outcome("fail" if problems else "pass", "; ".join(problems) or
                   f"“Could not start recording” {took:.1f} s after F8 went down, it "
                   "recorded again once the card was free, and the next dictation worked")


def _fake_keyboard(run, *args):
    """guest/fake_keyboard.py started as root with *args*: its "ready" line
    once it says it, else None."""
    line = " ".join(shlex.quote(a) for a in args)
    run.vm.ssh(f"sudo -n setsid -f python3 ~/{REMOTE}/fake_keyboard.py {line} "
               f"> ~/{REMOTE}/fake_keyboard.out 2>&1 < /dev/null")
    for _ in range(20):
        said = run.vm.read(f"~/{REMOTE}/fake_keyboard.out")
        if "ready" in said:
            return said
        time.sleep(0.5)
    return None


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
    ready = _fake_keyboard(run, "remap", "TT remapped keyboard")
    if not ready or "took 0 " in ready:
        _unplug_fake_keyboard(run)
        return Outcome("error", "the remapper didn't start" if not ready else
                       "the remapper took no keyboard: F8 would come straight from QEMU's")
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


@break_check("break_german_desktop",
             "On a desktop in German, the windows are German and English dictation types right")
def german_desktop(run):
    """TuxTalk started again with the desktop's language German, as a German
    session sets it, dictation still in English as its settings say: then
    started again as it was."""
    restart_tuxtalk(run, "LANG=de_DE.UTF-8", "LANGUAGE=de")
    try:
        mark = run.log_mark()
        run.dbus("OpenPreferences")
        german = run.vm.ui("find", "page tab", "Diktat", "TuxTalk-Einstellungen", timeout=30)
        shot = run.shot("break-german")
        run.vm.ui("click", "button", "Abbrechen", "TuxTalk-Einstellungen")
        problems = [] if german else ["Preferences didn't open in German"]
        problems += short_works(run, "the German desktop")
        if "Traceback" in run.log_since(mark):
            problems.append("an error in the log")
    finally:
        restart_tuxtalk(run)
    return Outcome("fail" if problems else "pass", "; ".join(problems) or
                   "Preferences in German, and English dictation typed right", screenshot=shot)


@break_check("break_clock_set_back",
             "The clock set back an hour, as at a login after Windows, leaves the hotkeys working")
def clock_set_back(run):
    """The clock set an hour back, as a computer that also runs Windows has
    it set right just after login: the hotkey loop, timing its waits by the
    wall clock, slept the hour away and F8 did nothing. The steps are
    relative, so the clock ends where it would have been."""
    ntp = run.vm.ssh("timedatectl show -p NTP --value", check=False).stdout.strip()
    back = False
    try:
        run.vm.ssh("sudo -n timedatectl set-ntp false", check=False)
        run.vm.ssh("sudo -n date -s '-1 hour' >/dev/null")
        back = True
        time.sleep(3)
        problems = short_works(run, "the clock went back an hour")
    finally:
        if back:
            run.vm.ssh("sudo -n date -s '+1 hour' >/dev/null", check=False)
        if ntp == "yes":
            run.vm.ssh("sudo -n timedatectl set-ntp true", check=False)
    return Outcome("fail" if problems else "pass", "; ".join(problems) or
                   "F8 dictated with the clock an hour back")
