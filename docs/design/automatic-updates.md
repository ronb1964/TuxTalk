# Automatic updates

Preferences → System → New versions has three choices: install updates
automatically, tell me (the default, and what a saved setting meant before),
or don't check. This note is why the first one works as it does, which
installs have it, and what it trusts. The code is `install/auto_update.py`
(whether, and what was tried), `tray/self_update.py` (the updating) and
`service/dictating_mark.py` (when not to).

## Which installs

An AppImage in `~/AppImages`: a file of the user's own, so TuxTalk downloads
the new one, checks it and swaps it, as Download & Install does.

A .deb or .rpm goes in as root. Without a password that is safe only where
root checks the package against something the user can't change, and TuxTalk's
own updater has nothing like that: `SHA256SUMS.txt` isn't signed. They keep
asking. So do the AUR, the Flatpak, a source install and an AppImage from
appimg, which their own tools update. Where it can't be had, the choice isn't
offered.

## What is trusted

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
start after that.

## Each version is tried once

`auto_update_tried` names the last version tried, and keeps it when that one
came up. Putting it in place is the try: a download that failed, or that waited
for a restart that never came, is fetched again the next day. If the next daily
check finds the version tried still newer than what runs, the Update Available
window asks: the new version didn't arrive or
didn't start, or an older copy of TuxTalk was started again (from a start-up
line of the user's own, or put back by hand). Forgotten after a success, that
older copy fetched it, restarted and said so every day.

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

## The hotkey helper

It has its own version, lives outside the AppImage and is installed by root
from a script of ours, so automatic updates leave it alone. If a new TuxTalk
needs a newer one, it asks after the restart as after any update, with the
password (`install/update_offers.py`); System check offers the rest.
