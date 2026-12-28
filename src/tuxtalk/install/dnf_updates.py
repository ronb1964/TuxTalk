"""Automatic updates of the .rpm, which dnf installs as root: the package
brings a systemd timer for it, turned off, with TuxTalk's signed repository
and the key to check it against (packaging/dnf-update). Here: whether this
install can have that, whether it's on, and switching it, the only thing
TuxTalk asks root for. The reasons are in docs/design/automatic-updates.md."""
import os

from tuxtalk import pkexec_runner
from tuxtalk.i18n import tr
from tuxtalk.install import installation
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)

TIMER = "tuxtalk-update.timer"
TIMER_UNIT = f"/usr/lib/systemd/system/{TIMER}"
# The link "systemctl enable" makes: what says it's on, to every user.
TIMER_ENABLED = f"/etc/systemd/system/timers.target.wants/{TIMER}"
SYSTEMD_RUNS = "/run/systemd/system"        # there only when it does (sd_booted)
# By its whole path: pkexec looks a bare name up in the user's own PATH, where
# ~/.local/bin comes first on Fedora, and runs what it finds there as root.
SYSTEMCTL = "/usr/bin/systemctl"
# What tuxtalk-update.service wants there, and not there (its conditions): it
# skips every run otherwise, and the choice would say it's on for nothing.
DNF = "/usr/bin/dnf"
OSTREE_BOOTED = "/run/ostree-booted"


def possible() -> bool:
    """Whether dnf can update this TuxTalk by itself."""
    return (installation.get_install_type() == "rpm" and os.path.exists(TIMER_UNIT)
            and os.path.exists(DNF) and not os.path.exists(OSTREE_BOOTED)
            and os.path.isdir(SYSTEMD_RUNS))


def is_on() -> bool:
    """Whether the timer is on, whoever turned it on: it updates TuxTalk for
    everyone here, and settings from another computer's backup don't."""
    return os.path.lexists(TIMER_ENABLED)


def switch(on: bool):
    """Turn the timer on or off, with one password prompt: (whether it's now
    as asked, why not; "" when the prompt was cancelled). Waits for the
    prompt: never on GTK's thread."""
    try:
        outcome = pkexec_runner.run([SYSTEMCTL, "enable" if on else "disable", "--now", TIMER],
                                    pkexec_runner.SCRIPT_TIMEOUT_S)
    except PermissionError as e:
        return False, str(e)
    logger.info(f"Automatic updates by dnf {'on' if on else 'off'}: {outcome.status}")
    if is_on() == on:
        return True, ""
    if outcome.status == pkexec_runner.DECLINED:
        return False, ""
    if outcome.status == pkexec_runner.MISSING:
        return False, tr("pkexec isn't installed, so TuxTalk can't ask for your password.")
    if outcome.status == pkexec_runner.TIMED_OUT:
        return False, tr("That took too long. Please try again.")
    return False, outcome.detail or tr("it failed for an unknown reason")
