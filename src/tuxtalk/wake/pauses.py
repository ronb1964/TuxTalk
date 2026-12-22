"""Why wake words aren't listening right now, if they shouldn't be: muted
(the mute key or the tray), a laptop running on its battery, the screen
locked, another app playing sound (with that setting on: a video's speech
could start a dictation) or recording the microphone (a call). Each is
asked at its own pace, cached in between: the listener asks every pass,
and asking the sound server or logind each time would cost more than
listening does."""
import os
import time

from tuxtalk.sound import audio_duck
from tuxtalk.commands import system_actions
from tuxtalk.config import has_battery
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

MUTED = "muted"
ON_BATTERY = tr("on battery")
LOCKED = tr("the screen is locked")
SOUND_PLAYING = tr("sound is playing")
MIC_IN_USE = tr("another app is using the microphone")

# Seconds between asks: a plug pulled can wait, a call starting can't.
EVERY_S = {ON_BATTERY: 10.0, LOCKED: 3.0, SOUND_PLAYING: 1.0, MIC_IN_USE: 1.0}


def sound_playing(own_pid: int) -> str:
    """The name of an app that plays sound now (not paused, not muted, and
    not a short system sound), or "" when none does. Named, as a browser
    can hold its sound open while a page stays quiet: the tray then says
    which app to look at."""
    for s in audio_duck.list_streams():
        if s["pid"] != own_pid and not s["corked"] and not s["muted"] and s["role"] != "event":
            return s["app"] or tr("an app")
    return ""


def mic_in_use(own_pid: int) -> bool:
    """Whether another app records the microphone now."""
    return any(pid != own_pid for pid in audio_duck.list_recorders())


class Pauses:
    """Asks the reasons to pause, each no more often than EVERY_S says.
    reason() runs on the listener's thread alone."""

    def __init__(self, own_pid=None, clock=time.monotonic, checks=None):
        own = os.getpid() if own_pid is None else own_pid
        self._clock = clock
        self._checks = checks or {
            ON_BATTERY: lambda: has_battery(discharging=True),
            LOCKED: system_actions.screen_locked,
            SOUND_PLAYING: lambda: sound_playing(own),
            MIC_IN_USE: lambda: mic_in_use(own),
        }
        self._answers = {}          # reason: (when asked, the answer)

    def _now(self, what: str):
        """The answer for *what*, asked again once it's EVERY_S old: true
        to pause, and for sound playing the app's name."""
        asked = self._answers.get(what)
        now = self._clock()
        if asked is None or now - asked[0] >= EVERY_S[what]:
            try:
                answer = self._checks[what]()
            except Exception as e:      # a check that fails mustn't stop the listener
                logger.info(f"Wake words couldn't tell whether {what}: {e}")
                answer = False
            asked = self._answers[what] = (now, answer)
        return asked[1]

    def reason(self, muted: bool, pause_for_sound: bool) -> str | None:
        """Why not to listen now, or None to listen. Muting needs no asking,
        so the others aren't asked while it holds."""
        if muted:
            return MUTED
        for what in (ON_BATTERY, LOCKED, MIC_IN_USE):
            if self._now(what):
                return what
        app = pause_for_sound and self._now(SOUND_PLAYING)
        if app:
            return (tr("sound is playing in {app}").format(app=app) if isinstance(app, str)
                    else SOUND_PLAYING)
        return None
