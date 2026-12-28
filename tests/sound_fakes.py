"""Fakes for the tests of TuxTalk's sound handling: pactl's sink inputs with
per-channel volumes, for audio_duck and sound_control, and the media players
on the session bus, for media_pause and music_control."""
import json
import subprocess
import threading


class FakePactl:
    """Sink inputs with per-channel volumes; answers list and set-volume.

    As on real PipeWire, a sink input carries no process id: its client does
    (a stream's own properties had none, so TuxTalk's beeps were taken for
    another app's and turned down until silent)."""

    def __init__(self, streams):
        # index -> {"pid":, "volumes": [...], "mute":, "app":, "role":}
        self.streams = streams
        self.calls = []
        self.failing_sets = 0       # the next this many set-volumes fail (a pactl hiccup)

    def __call__(self, cmd, **kw):
        self.calls.append(cmd[1:])
        args = cmd[1:]
        if args[:4] == ["-f", "json", "list", "sink-inputs"]:
            out = [{"index": i, "mute": s.get("mute", False), "client": str(1000 + i),
                    "corked": s.get("corked", False),
                    "properties": {"application.name": s.get("app", f"app{i}"),
                                   **({"media.role": s["role"]} if "role" in s else {})},
                    "volume": {f"ch{n}": {"value": v} for n, v in enumerate(s["volumes"])}}
                   for i, s in self.streams.items()]
            return subprocess.CompletedProcess(cmd, 0, json.dumps(out), "")
        if args[:4] == ["-f", "json", "list", "clients"]:
            out = [{"index": 1000 + i, "properties": {"application.process.id": str(s["pid"])}}
                   for i, s in self.streams.items()]
            return subprocess.CompletedProcess(cmd, 0, json.dumps(out), "")
        if args[0] == "set-sink-input-volume":
            index = int(args[1])
            if index not in self.streams:
                return subprocess.CompletedProcess(cmd, 1, "", "No such entity")
            if self.failing_sets:
                self.failing_sets -= 1
                return subprocess.CompletedProcess(cmd, 1, "", "Connection failure")
            self.streams[index]["volumes"] = [int(v) for v in args[2:]]
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return subprocess.CompletedProcess(cmd, 1, "", "unknown")


class FakeBus:
    """The session bus as MediaPauser sees it: MPRIS players and their state."""

    def __init__(self, **players):
        self.status = dict(players)   # player name -> "Playing" / "Paused" / "Stopped"
        self.calls = []               # (player, method) in order
        self.hang = set()             # players that never answer
        self.release = threading.Event()
        self.identities = {}          # player name -> its MPRIS Identity

    def players(self):
        return list(self.status)

    def playback_status(self, name):
        if name in self.hang:
            self.release.wait(5)
            raise TimeoutError(name)
        return self.status[name]

    def identity(self, name):
        return self.identities.get(name, "")

    def call(self, name, method):
        self.calls.append((name, method))
        if method in ("Pause", "Play"):
            self.status[name] = {"Pause": "Paused", "Play": "Playing"}[method]
        else:
            assert method in ("Next", "Previous"), method   # a track change keeps the status


def run(pauser, *steps):
    """Do each of *steps*, then wait for the media worker to finish what they
    gave it."""
    for step in steps:
        step()
    assert pauser.jobs.wait_idle(2), "the media worker never finished"
