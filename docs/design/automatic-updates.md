# Automatic updates

Preferences → System → New versions has three choices: install updates
automatically, tell me (the default, and what a saved setting meant before),
or don't check. This note is why the first one works as it does, which
installs have it, and what it trusts. The code is `install/auto_update.py`
(whether, and what was tried), `tray/self_update.py` (the updating),
`service/dictating_mark.py` (when not to), and for the .rpm
`install/dnf_updates.py` and `packaging/dnf-update/`.

## Which installs

| Install | Automatic | How |
|---|---|---|
| AppImage in `~/AppImages` | yes | TuxTalk downloads it, checks it and swaps its own file, as Download & Install does |
| .rpm with dnf (Fedora, RHEL) | yes | dnf, from TuxTalk's signed repository, run by a systemd timer |
| .rpm with zypper (openSUSE) | no | zypper can't read that repository: it ignores the index's `xml:base` and looks for the package on the website |
| .deb | no | there is no apt repository, so nothing root could check a package against |
| AUR, Flatpak, appimg, source | no | their own tools update them |

A package goes in as root. Without a password that is safe only where root
checks it against something the user can't change, and `SHA256SUMS.txt`,
which TuxTalk's own updater goes by, isn't signed. Where automatic updates
can't be had, the choice isn't offered.

## What the AppImage trusts

No root: TuxTalk runs as the user and replaces a file the user owns, so a
program already running as the user gains nothing.

The download is checked against the release's `SHA256SUMS.txt`, and again
after the copy. That catches a damaged or swapped file. It doesn't catch a
release published by someone else, since the checksums come from the same
place: **whoever controls the GitHub account can run their code on every
computer that updates automatically**, at its next start, with nobody asked.
Download & Install trusts the same account, but there somebody clicks first.
Signing `SHA256SUMS.txt` with a key that isn't on GitHub, as the .rpm is
signed, and checking it here would close this for both.

## What the .rpm trusts

The package brings a timer, a service, a repository file and the public key,
all owned by root, and the timer turned off. Turning it on runs
`/usr/bin/systemctl enable --now tuxtalk-update.timer` through pkexec, by its
whole path: pkexec looks a bare name up in the user's own PATH and runs what
it finds there as root. No polkit rule, no root code of ours, and nothing root
reads can be written by the user.

Root then goes by **one thing, the key the packages are signed with**, whose
private half is only on the maintainer's computer:

- `gpgcheck` and `repo_gpgcheck` are on, so the package and the index have to
  be signed with it. The key is the one in the package, not the website's:
  `dnf -y` accepts whatever key the repository file points at.
- Whoever controls the GitHub account controls the website too, as `docs/` is
  tuxtalk.app (`docs/CNAME`), and still gets nothing installed this way. They
  can serve an older signed index, which holds updates back: dnf's upgrade
  never goes to an older version. They could also change the source the next
  release is built from, and signing is no protection against that.
- **Whoever has the private key and can publish on the website is root on these
  computers within hours.** A break-in on the maintainer's computer gives both.
  The key can't be revoked: a new one only reaches them in a package signed
  with the old one. Before this, a stolen key still needed somebody to update.
- dnf reads no repository but this one, not even one written into its own
  `dnf.conf` (`--repo`), and is given one package's name, so it can't change or
  pull in anything else. A release that needs a new system
  package is passed over, and TuxTalk asks about it the next day.

What says it's on is systemd's own link to the timer, not `config.toml`: a
backup loaded from another computer can't turn it on, and every user of the
computer sees the same.

So the release step that pushes `docs/rpm` (RELEASE.md, Step 11) no longer
only publishes. It installs, on every computer that has this on, within an
hour or at its next start, and with nobody there.

## The timer

Two minutes after start-up, then every hour, as a laptop's Wi-Fi often comes
up only after the login. Offline isn't a failure (`skip_if_unavailable`): the
run ends with "Nothing to do" and a dozen lines in the journal, and no failed
service. An index signed by someone else ends the same way: nothing is
installed, and only the journal says why. A package signed by someone else
fails the service.

## When TuxTalk restarts

The AppImage waits as a download and is put in place just before the restart.
A TuxTalk that is quit first stays as it was. The restart comes at the first
look, one every 5 seconds, that finds TuxTalk left alone:

- Nothing recorded, transcribed or typed for two minutes. The service locks a
  file while anything is, so a long dictation still being worked on minutes
  after the key came up counts, and a service that crashed doesn't. What can't
  be told counts as dictating: a file that can't be read, or a service that runs
  and couldn't make one. The service goes on trying, and its log says why.
  Without a private folder for that file no update could go in either, so the
  Update Available window asks instead.
- No TuxTalk window open.
- In the tray: no first-run setup, preset, uninstall, restart or update of the
  hotkey helper under way. Root's shell reads the new helper from the tray,
  and would run the half it has.
- Dictation is on, as a new tray would turn it on again, and the service isn't
  loading or downloading its speech model.

A graphics engine being fetched in the background isn't waited for: it starts
over at the engine's next start.

The dictation keys do nothing until the speech model has loaded again. TuxTalk
then starts as it always does, so a question of its own start can come up (a
hotkey helper that needs an update, an AI model). For the update itself there
is only a notification, where the desktop shows them; What's new waits for the
start after that. If dnf updated TuxTalk while it wasn't running, before the
login say, What's new opens as after any update by hand.

The new service knows nothing of the dictation before it: undo, "edit that" and
learning from a correction have nothing to go by until the next one.

**After dnf it can't wait that long.** From the moment dnf is done, the files
under a running TuxTalk are the new version's, and TuxTalk loads some of them
only when first used. Until it restarts it is half old and half new, and a
module the new version moved can fail the next dictation. It notices within
half a minute (`upgrade_watch`), then restarts in the first pause of 15
seconds, by the same rules otherwise. That is a pause somebody makes to read
what they said, so an "undo that" right after it can come too late.

If no pause comes in ten minutes (a window left open, dictation off, somebody
dictating without a break), it asks with the prompt it shows after any package
manager's upgrade, but in the first gap of two seconds and without taking the
keyboard: over a dictation, words would land in it and a space press Later. So
it is mixed for about a minute as a rule, for ten or a little more before it
asks, and after that until somebody answers. Without automatic updates it asks
at once.

## Each version is tried once

`auto_update_tried` names the last version tried, and keeps it when that one
came up. For an AppImage, putting it in place is the try: a download that
failed, or that waited for a restart that never came, is fetched again the next
day. For the .rpm it is the day TuxTalk leaves the version to dnf, whose timer
goes on trying every hour. If the next daily check finds the version tried
still newer than what runs, the Update Available window asks: the new version
didn't arrive or didn't start, or an older copy of TuxTalk was started again
(from a start-up line of the user's own, or put back by hand). Forgotten after
a success, that older copy fetched it, restarted and said so every day.

`auto_update_told` is the version tried whose outcome the user has heard: that
it went in, that it didn't start, or that window. One installed by hand after
that isn't said to have updated by itself.

## An update that doesn't start

The old AppImage is kept beside the new one under a second name, a hard link,
until the new tray is up and removes it. The shell that restarts TuxTalk waits
for the new version to end. If it ends with an error while that very file is
still there, the shell puts it back and starts it, and TuxTalk says so.
Download & Install gets the same.

It covers that one restart. It doesn't cover a new version that hangs instead
of ending, one whose tray comes up and whose dictation service doesn't, one
that fails at a later start, or a disk that can't make hard links.

An .rpm is replaced by dnf, and the repository lists only the newest version:
there is nothing to go back to but the package on the release page, as after
`sudo dnf upgrade`. The timer has to be turned off first, or the newest version
is back within the hour, and that has to work without Preferences, since
TuxTalk may be what doesn't start:

    sudo systemctl disable --now tuxtalk-update.timer

## The hotkey helper

It has its own version, lives outside the AppImage and the package, and is
installed by root from a script of ours, so automatic updates leave it alone. If a new TuxTalk
needs a newer one, it asks after the restart as after any update, with the
password (`install/update_offers.py`); System check offers the rest.

## What the .rpm's leaves behind

Turning it off removes the link in `/etc/systemd/system/timers.target.wants`,
the only thing turning it on adds. Removing the package, with TuxTalk's
Uninstall or with dnf, does the same (`packaging/before-remove.sh`) and takes
the other files. A version from before the timer doesn't know the link: gone
back to with it on, and then removed, it leaves it there, and systemd may run
the timer on until the next start. So a first install turns it off. dnf keeps two things, as it does for any repository: a few
kilobytes in `/var/cache` and TuxTalk's public key among rpm's keys
(`sudo rpmkeys --list`, then `sudo rpmkeys --delete` with its fingerprint).

## A .deb and openSUSE later

Both need a repository their package manager can read, signed with the same
key. For apt that could be the GitHub release itself, as a flat repository: a
`Packages` file and an `InRelease` uploaded beside the .deb, with
`releases/latest/download/` as its address. zypper wants its index in a
`repodata` folder next to the package, which a release can't have. Neither has
been tried.
