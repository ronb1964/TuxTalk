"""Sound and music voice commands (TuxTalk Labs): "volume down", "volume up
three", "mute sound", "unmute sound", "pause music", "play music" and
"next track". Each check judges what the sound server or the pretend
player says changed: the output's volume and mute, a stream's own volume,
the player's calls. Split from checks_desktop_commands, whose section
they share.
"""
import contextlib
import json
import re
import shlex
import time

from checks_send import PLAYER_LOG
from checks_type_at_pause import PAUSE_S
from desktop_readings import parse_numbers, parse_output_volume, say_command
from checks_voice_actions import _not_a_command, _open_apps_on, _until
from harness import Outcome, check, heard_in, session_output
from vmlib import REMOTE

from checks_desktop_commands import SECTION


def _has(run, program):
    """Whether *program* is installed on the VM."""
    return not run.vm.ssh(f"command -v {program}", check=False).returncode


def _output(run):
    """(percent, muted) of the default output, read as TuxTalk reads it (wpctl,
    else pactl), None when neither can say."""
    if _has(run, "wpctl"):
        return parse_output_volume(
            run.vm.ssh("wpctl get-volume @DEFAULT_AUDIO_SINK@", check=False).stdout)
    return _pactl_output(run, "@DEFAULT_SINK@")


def _pactl_output(run, sink):
    """(percent, muted) of *sink* as pactl reads it, None when it can't."""
    return parse_output_volume(
        run.vm.ssh(f"pactl get-sink-volume {shlex.quote(sink)}", check=False).stdout,
        run.vm.ssh(f"pactl get-sink-mute {shlex.quote(sink)}", check=False).stdout)


def _sinks(run):
    """(the default output's name, the outputs there are by id and name), as
    pactl says; their states (running, suspended) left out, which change
    with every sound."""
    default = run.vm.ssh("pactl get-default-sink", check=False).stdout.strip()
    listed = run.vm.ssh("pactl list short sinks", check=False).stdout.splitlines()
    return default, tuple(" ".join(line.split()[:2]) for line in listed)


def _settled_sink(run):
    """The default output's name once the sound server has stopped changing
    its outputs (the same at two reads a second or two apart), "" when it
    never did in 15 s. On Debian a 50% set right after TuxTalk's service
    restarted often didn't stick for 10 s: most likely the service's start,
    which asks the sound card for its devices, has the sound server bring
    the output back, at the volume it last recorded for it."""
    seen = []

    def steady():
        time.sleep(1)
        seen.append(_sinks(run))
        return len(seen) > 1 and seen[-1] == seen[-2] and seen[-1][0]
    return _until(15, steady) or ""


def _set_output(run, percent, muted, sink="@DEFAULT_SINK@"):
    """Set an output's volume and mute through pactl: the sound server's own
    record of the output, which it restores it from, where wpctl's set
    was put back on Debian."""
    sink = shlex.quote(sink)
    run.vm.ssh(f"pactl set-sink-volume {sink} {percent}% && "
               f"pactl set-sink-mute {sink} {int(muted)}", check=False)


def _holds(run, percent, muted, reads=3):
    """Whether the default output reads *percent* and *muted* each time,
    half a second apart: a set put back a moment later isn't one."""
    for read in range(reads):
        if read:
            time.sleep(0.5)
        if not _close_to(run, percent, muted):
            return False
    return True


@contextlib.contextmanager
def _output_restored(run):
    """The default output at 50 percent and not muted for the block, as it was
    afterwards. Yields None, or why that can't be done: its volume can't be
    read, or there's no pactl to set it with."""
    start = _output(run)
    if start is None:
        yield "neither wpctl nor pactl can read the output's volume here"
        return
    if not _has(run, "pactl"):
        yield "pactl needed: the check sets the output's volume with it"
        return
    try:
        sink = _settled_sink(run)
        if not sink or not _until(10, lambda: _set_output(run, 50, False, sink)
                                  or _holds(run, 50, False)):
            raise RuntimeError(
                f"the output stayed at {_output(run)} (pactl: {_pactl_output(run, sink)}), "
                f"not the 50% the check needs; the default output is {sink or 'unsettled'}, "
                f"the outputs {'; '.join(_sinks(run)[1])}")
        yield None
    finally:
        _set_output(run, *start)


def _close_to(run, percent, muted):
    """Whether the default output is at *percent* (one off is rounding)
    and muted or not as *muted* says."""
    now = _output(run)
    return now is not None and abs(now[0] - percent) <= 1 and now[1] == muted


@check(SECTION, "volume_commands",
       "“volume down”, “volume up three”, “mute sound” and “unmute sound” change the output")
def volume_commands(run):
    with _open_apps_on(run), _output_restored(run) as why_not:
        if why_not:
            return Outcome("skip", why_not)
        run.sink_ready(fresh=True)
        seen = []
        for phrase_id, line, percent, muted in (
                ("volume_down", "volume down", 45, False),
                ("volume_up_three", "volume up", 60, False),
                ("mute_sound", "mute", 60, True),
                ("unmute_sound", "unmute", 60, False)):
            # A volume change's log line names the new level, "Voice
            # command: volume down (45%)"; mute's and unmute's don't.
            marker = f"Voice command: {line}" + (" (" if line.startswith("volume") else "")
            log, heard = say_command(run, phrase_id, marker)
            if bad := _not_a_command(run, phrase_id, log, heard):
                return bad
            reached = _until(5, lambda p=percent, m=muted: _close_to(run, p, m))
            typed = run.sink_text().strip()
            if marker not in log or typed or not reached:
                return Outcome("fail", f"“{line}”: the output is {_output(run)}, expected "
                               f"{(percent, muted)}; typed {typed[:40]!r}", typed=typed,
                               screenshot=run.shot(phrase_id.replace("_", "-")))
            seen.append(f"{line} -> {percent}%{' muted' if muted else ''}")
        return Outcome("pass", "; ".join(seen) + "; the volume was put back afterwards")


def _sink_inputs(run):
    """The playback streams pactl lists, as its JSON gives them; [] when it
    can't (pactl before 16 has no JSON output)."""
    out = run.vm.ssh("pactl -f json list sink-inputs", check=False).stdout
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return []


def _stream_percent(stream):
    """A playback stream's volume in percent, None when it reports none."""
    channels = list((stream.get("volume") or {}).values())
    return parse_numbers(channels[0]["value_percent"], r"(\d+)") if channels else None


def _tone_stream(run):
    """(index, percent) of the tone's playback stream, None when not found."""
    for stream in _sink_inputs(run):
        if any("pw-play" in str(value) for value in stream.get("properties", {}).values()):
            return stream["index"], _stream_percent(stream)
    return None


def _stream_now(run, index):
    """The volume in percent of the playback stream *index* now, None when
    it has ended."""
    stream = next((s for s in _sink_inputs(run) if s["index"] == index), None)
    return None if stream is None else _stream_percent(stream)


@check(SECTION, "volume_kept_after_sounds_come_back",
       "“volume down” sticks when the other sounds come back up")
def volume_kept_after_sounds_come_back(run):
    """Said in a Type at pause recording, so it's acted on while the other
    sounds are still turned down; with the hold key alone they come back at
    key-up, before the words are read, and the check couldn't fail."""
    with _open_apps_on(run), run.settings_put_back("duck_audio", "chunked_dictation"), \
            _output_restored(run) as why_not:
        if why_not:
            return Outcome("skip", why_not)
        run.set_config(duck_audio=True, chunked_dictation=True)
        run.sink_ready(fresh=True)
        run.vm.ssh(f"setsid -f timeout 25 pw-play ~/{REMOTE}/tone.wav "
                   "> /dev/null 2>&1 < /dev/null")
        time.sleep(1.5)
        try:
            stream = _tone_stream(run)
            if stream is None:
                return Outcome("skip", "the playing tone's stream couldn't be read (pactl's "
                               "JSON output)")
            index, start = stream
            mark = run.log_mark()
            run.vm.key_down("f8")
            try:
                time.sleep(0.4)
                run.play("volume_down")
                run.wait_log(mark, "Voice command: volume down", "Voice command not done",
                             timeout=15)
            finally:
                run.vm.key_up("f8")
            run.wait_log(mark, "sound(s) back", timeout=30)
            time.sleep(2)
            log = run.log_since(mark)
            output, back = _output(run), _stream_now(run, index)
        finally:
            run.vm.ssh("pkill -x pw-play", check=False)
    if bad := _not_a_command(run, "volume_down", log, heard_in(log)):
        return bad
    problems = []
    if not (parse_numbers(log, r"Turned (\d+) other sound") or 0) >= 1:
        problems.append("the playing sound was never turned down")
    if "Voice command: volume down" not in log:
        problems.append("no “Voice command: volume down” in the log")
    if output is None or abs(output[0] - 45) > 1:
        problems.append(f"the output is {output}, expected 45% (it was put back up)")
    if back is None or abs(back - start) > 2:
        problems.append(f"the stream's own volume is {back}%, it started at {start}%")
    if problems:
        return Outcome("fail", "; ".join(problems))
    return Outcome("pass", f"The output stayed at {output[0]}% and the stream is back at "
                   f"{back}% (it started at {start}%)")


PLAYER_BUS = ("gdbus", "call", "--session", "--dest", "org.mpris.MediaPlayer2.ttplayer",
              "--object-path", "/org/mpris/MediaPlayer2", "--method")


@contextlib.contextmanager
def _fake_player(run, status):
    """The pretend player (guest/fake_player.py) on the session bus in *status*
    for the block, its calls in PLAYER_LOG; ended afterwards."""
    run.vm.ssh(f"rm -f {PLAYER_LOG}")
    run.vm.session_background("player", "python3", f"{run.vm.home}/{REMOTE}/fake_player.py",
                              f"{run.vm.home}/{REMOTE}/player.txt", status)
    time.sleep(2)
    try:
        yield
    finally:
        run.vm.ssh("kill $(pgrep -f '[f]ake_player.py')", check=False)


def _player_status(run):
    """"Playing" or "Paused", as the pretend player says."""
    out = session_output(run, *PLAYER_BUS, "org.freedesktop.DBus.Properties.Get",
                         "org.mpris.MediaPlayer2.Player", "PlaybackStatus")
    found = re.search(r"'(\w+)'", out)
    return found[1] if found else None


def _player_calls(run):
    """Every call the pretend player has had so far."""
    return run.vm.read(PLAYER_LOG).split()


def _music_step(run, phrase_id, line, judge):
    """Say a music command and judge it by the calls the player had since
    (*judge*(calls, status) -> a problem str or None), after the 3 seconds
    TuxTalk would take to undo it. (Outcome that stops the check or None,
    what it saw)."""
    before = len(_player_calls(run))
    run.sink_ready(fresh=True)
    log, heard = say_command(run, phrase_id, f"Voice command: {line}")
    if bad := _not_a_command(run, phrase_id, log, heard):
        return bad, None
    time.sleep(3)
    calls, status = _player_calls(run)[before:], _player_status(run)
    problem = judge(calls, status) or (
        None if f"Voice command: {line}" in log else "no line for it in the log")
    if problem:
        return Outcome("fail", f"“{line}”: {problem} (calls {calls}, status {status})",
                       screenshot=run.shot(phrase_id.replace("_", "-"))), None
    return None, f"{line}: {calls}, {status}"


def _pause_problem(calls, status):
    """What is wrong with the player's calls after "pause music": it must
    end Paused with at most the hold key's Pause, Play, Pause."""
    if calls not in (["Pause"], ["Pause", "Play", "Pause"]) or status != "Paused":
        return "it should end Paused after one Pause (or Pause, Play, Pause)"
    return None


def _pause_music_at_a_pause(run):
    """Hold F8 and say a sentence, then "pause music", each followed by a
    pause, and let go only once "pause music" was acted on: (typed, log).
    A phrase said right before the key comes up is the recording's last,
    read after the music came back with the key, and then paused again (the
    hold key's accepted blip); one cut at a pause is acted on during the
    recording, where TuxTalk must forget it was going to resume the player."""
    run.sink_ready(fresh=True)
    mark = run.log_mark()
    run.vm.key_down("f8")
    try:
        time.sleep(0.4)
        run.play("basic")
        time.sleep(PAUSE_S)
        run.play("pause_music")
        run.wait_log(mark, "Voice command: pause music", "Voice command not done", timeout=15)
    finally:
        run.vm.key_up("f8")
    typed = run.wait_dictation(mark)
    return typed or "", run.log_since(mark)


@check(SECTION, "music_commands", "“pause music”, “play music” and “next track” reach the player")
def music_commands(run):
    names = session_output(run, "gdbus", "call", "--session", "--dest", "org.freedesktop.DBus",
                           "--object-path", "/org/freedesktop/DBus", "--method",
                           "org.freedesktop.DBus.ListNames")
    if others := sorted(set(re.findall(r"org\.mpris\.MediaPlayer2\.[\w.-]+", names))):
        return Outcome("skip", f"another media player is on the bus ({', '.join(others)}); "
                       "TuxTalk would pause it too")
    with _open_apps_on(run):
        with _fake_player(run, "Playing"):
            seen = []
            for phrase_id, line, judge in (
                    ("pause_music", "pause music", _pause_problem),
                    ("play_music", "play music",
                     lambda calls, status: None if status == "Playing" and "Play" in calls
                     else "it should be Playing after a Play"),
                    ("next_track", "next music",
                     lambda calls, _status: None if "Next" in calls else "no Next call")):
                bad, saw = _music_step(run, phrase_id, line, judge)
                if bad:
                    return bad
                seen.append(saw)
        with _fake_player(run, "Playing"), run.settings_put_back("chunked_dictation"):
            run.set_config(chunked_dictation=True)
            typed, log = _pause_music_at_a_pause(run)
            time.sleep(3)
            status = _player_status(run)
        if "Voice command: pause music" not in log:
            return Outcome("fail", "as a phrase of a Type at pause recording “pause music” "
                           "was not taken as a command", typed=typed)
        if status != "Paused" or "Resumed" in log:
            return Outcome("fail", f"after the Type at pause recording the player is {status}"
                           f"{', and TuxTalk resumed it' if 'Resumed' in log else ''}")
        seen.append("pause music in a Type at pause recording: Paused, never resumed")
        return Outcome("pass", "; ".join(seen))


# --- words that only sound like commands --------------------------------------


SENTENCES = (("bare_pause", "Pause."), ("bare_next", "Next."), ("bare_mute", "Mute."),
             ("bare_copy", "Copy."), ("sentence_lock_it", "Lock it."),
             ("sentence_show_me_desktop", "Show me the desktop."),
             ("sentence_volume_loud", "Volume is too loud."))


@check(SECTION, "bare_words_and_sentences_typed",
       "One word or a sentence that only sounds like a command is typed")
def bare_words_and_sentences_typed(run):
    with _open_apps_on(run):
        start = _output(run)
        for phrase_id, expected in SENTENCES:
            run.sink_ready(fresh=True)
            typed, heard, log = run.say(phrase_id)
            outcome = run.expect_typed(phrase_id, expected, typed, heard)
            if outcome.status != "pass":
                outcome.detail = outcome.detail or f"“{expected}” was not typed as said"
                outcome.screenshot = run.shot(f"words-{phrase_id}")
                return outcome
            if "Voice command" in log:
                return Outcome("fail", f"“{expected}” was taken as a command", typed=typed)
        if start is not None and _output(run) != start:
            return Outcome("fail", f"the volume changed from {start} to {_output(run)}")
        return Outcome("pass", f"All {len(SENTENCES)} were typed as said; no command ran and "
                       "the volume stayed as it was")


# Last in the section: a lock that goes wrong must not hold up another check.
