# VM release tests

Runs a new TuxTalk AppImage through as much of RELEASE_CHECKLIST.md
(Step 8) as a computer can do on its own, inside the libvirt test VMs, and
writes one report page. Nothing here touches the real desktop, and none of
it goes into the AppImage, .deb or .rpm. pytest doesn't collect these files
either (none are named `test_*.py`), because they need the VMs.

## What it does

1. **Clean start.** Each VM has a libvirt snapshot with no TuxTalk on it,
   `tuxtalk-clean` (Hyprland and Sway have their own, below). A run reverts
   to it, boots, checks the desktop that started is that VM's (its `shell`
   in `vmlib.VMS`), and copies the AppImage in over ssh. This takes the
   place of `scripts/fresh-start-for-testing.sh`.
2. **First run without a person.** `guest/ui.py` reads and presses TuxTalk's
   buttons through AT-SPI, the accessibility interface screen readers use,
   by their labels. F8 and F9 are pressed on the VM's own virtual keyboard
   (QEMU `input-send-event`), so the guest kernel sees real key events.
   GTK apps always show their windows there; Qt apps (KWrite), Firefox and
   COSMIC's only while the session's accessibility switch (`org.a11y.Status`
   IsEnabled) is on, so the open-apps and window checks turn it on for
   themselves and back off afterwards.
3. **The password prompt.** The harness clicks Fix Typing, checks that the
   desktop's password prompt appears exactly once, takes a screenshot and
   cancels it. Nobody ever types a password. Only then does it put
   `guest/pkexec-shim.sh` in `/usr/local/bin/pkexec`, which runs the same root
   script through the test VM's passwordless sudo. Fix Typing runs again and
   the rest of first run carries on. Typing the real password is listed as
   Ron's check.
4. **Dictation without a voice.** `guest/vmic.sh` makes two pretend
   microphones on PipeWire: `tt_mic` hears whatever is played into the
   `tt_voice` sink, and `tt_quiet_mic` hears nothing at all. Phrases from
   `phrases.toml` play into it while F8 is held. TuxTalk types into
   `guest/sink.py`, a plain window that saves every character to a file,
   and the harness compares that with what the checklist expects. Before a
   round, `.venv/bin/python tests/vm/preflight.py --retake` plays every
   phrase through Parakeet Ultra on this computer and makes a computer-voice
   phrase again until it's heard right: a phrase misheard every time tests
   nothing and turns a check yellow in every report.
5. **GNOME extension phase.** Without the extension, GNOME can't tell
   TuxTalk which window has the focus or hold F8 back (by design, see
   `shortcuts/gnome_hotkeys.py`), so those checks are skipped at first. On GNOME the run
   then installs the extension from Preferences and reboots, which also checks
   that TuxTalk and the hotkey helper start by themselves, and runs them again
   (`checks_extension.py`'s `AGAIN` lists the voice-command ones).
6. **Updating from 0.16.** Last, the run puts the VM in the state of someone
   who set Parakeet up with 0.16: the original v3 files (copied from this
   computer's Hugging Face cache, so it must hold them) and no Parakeet
   Ultra. TuxTalk starts again and must keep dictating on v3, offer the
   update once, remember Not Now, and update from Preferences
   (`checks_update.py`).
7. **Uninstall.** Last, because it takes everything away: Preferences →
   System → Uninstall TuxTalk… must ask first (Cancel changes
   nothing), then remove the hotkey helper, the AppImage, the downloads, the
   launcher, autostart and the extension with one password prompt while
   keeping the settings. Installing again must start first-run setup, and
   `--uninstall` with "Also delete my settings" ticked must leave nothing
   named TuxTalk or TalkType in the home folder (`checks_uninstall.py`).
8. **Report.** `report.py` writes `report.html` with every check per VM:
   pass, fail, misheard, manual or skipped, with the typed text, the log
   lines and a screenshot. It ends with the checks only a person can do.

"Misheard" means Parakeet heard other words than the ones played (the log has
them, because the run turns on `log_transcripts`). That verdict says nothing
about TuxTalk either way. It disappears as the voice gets better.

## Running it

```bash
cd /home/ron/Projects/TuxTalk/tests/vm
python3 -u run.py test silverblue --appimage ~/AppImages/TuxTalk-v0.17.0-x86_64.AppImage
```

A Silverblue run takes about 10 minutes. Several VMs run one after the
other: `run.py test silverblue ubuntu ...`. A run holds its VMs while it
uses them, and a second run that names one of them is refused at once,
told who holds it. Working on a VM by hand (a session trying a fix), hold it
first so no run reverts it under you: `run.py hold kde --by "who, doing
what"`, left running until you stop it; `run.py held` lists what's held. A
run stopped by Ctrl+C, kill or a closed terminal still powers its VMs off. Runs are kept in
`~/.local/share/talktype-vm-tools/runs/<date-time>/` with `results.json`,
`report.html` and `shots/`. `--keep-running` leaves the VM on afterwards, to
look at what happened.

## Setting up a VM (once)

The VM needs ssh with the shared test key
(`~/.local/share/talktype-vm-tools/vmkey`), auto-login to a desktop, and
passwordless sudo (`/etc/sudoers.d/90-nopasswd-testing`; test VMs only).
Add the key to an older VM by typing it in through QEMU:

```bash
cd ~/.local/share/talktype-vm-tools
VM=ubuntu26.04 python3 vmtype.py "echo '$(cat vmkey.pub)' >> ~/.ssh/authorized_keys\n"
```

Then, with the VM running, take TuxTalk off it and save the snapshot:

```bash
python3 run.py prepare ubuntu
```

Add the VM to `VMS` in `vmlib.py` if it's new: its libvirt name, address,
screen size, tags (`no-tray` for a desktop without a system tray), the
command that opens its terminal and the process that shows its desktop is
up (`plasmashell`, `gnome-shell`, ...). `prepare` refuses a VM running
another desktop, so a snapshot never holds the wrong one. A desktop whose
session process isn't in `guest/session-run.sh`'s list yet goes there too,
or nothing can be started in its session.

### Kubuntu and Ubuntu MATE

`kubuntu` (Kubuntu 24.04, Plasma 5.27 on X11) and `mate` (Ubuntu MATE
24.04) are built from Ubuntu's 24.04 cloud image by cloud-init, without
an installer: the `user-data` in
`~/.local/share/talktype-vm-tools/new-vms/<vm>/` adds the desktop, the
test user with the shared key, passwordless sudo, auto-login, and turns
off automatic updates, the screen lock on idle and the upgrade prompts.
Its seed disc is taken out once the VM has installed and powered off.

### CachyOS: from source and the AUR

`cachyos.py source` and `cachyos.py aur` (the code in `cachyos_source.py`
and `cachyos_aur.py`, what they share in `cachyos_flow.py`) test the two
ways onto Arch without a package file, in the CachyOS VM's Plasma session.
Both build `git archive` of this checkout's HEAD, as the release's tag
isn't published yet: `source` serves it inside the VM under GitHub's
names and runs the README's own From source lines in the login shell
(fish), from snapshot tuxtalk-clean; `aur` puts it beside a copy of
`aur/tuxtalk/PKGBUILD` with its sha256, and builds that and
`aur/python-onnx-asr` with `makepkg -si`, from snapshot tuxtalk-aur-deps
(TuxTalk's Arch dependencies installed). Each then runs first run, a
dictation, and removal; `aur` also namcap, the AUR wording in Check for
Updates, and `pacman -Rs`. Name steps after the flow to run only those
(`cachyos.py aur first_run dictate`). Results and every command's answer
go in `runs/<date>-cachyos-<version>/`.

### Hyprland and Sway

`hyprland` and `sway` are the CachyOS VM booted from a snapshot of its own
each, `tuxtalk-hyprland` and `tuxtalk-sway` (children of `tuxtalk-clean`,
which stays Plasma for the source and AUR installs; `run.py prepare
hyprland` or `sway` saves one again, from that desktop only). Only one of
them can run at a time: name both in one run, one after the other.
What each has over `tuxtalk-clean`:

- the packages up to date, and for Hyprland `hyprland kitty waybar grim
  slurp xdg-desktop-portal-hyprland hyprpolkitagent mako qt5-wayland
  qt6-wayland`, for Sway `sway swaybg swayidle foot grim slurp
  xdg-desktop-portal-wlr polkit-gnome mako qt5-wayland qt6-wayland`;
- 3D graphics, which Hyprland needs (Sway got the same): video `virtio` with
  `<acceleration accel3d='yes'/>`, and SPICE with `<listen type='none'/>` and
  `<gl enable='yes' rendernode='/dev/dri/renderD128'/>` (the AMD graphics of
  this computer). The snapshots keep this setup; reverting `tuxtalk-clean`
  brings back the plain one. QEMU can't take a picture of that screen, so
  `vm.screenshot()` falls back to `grim` inside the session;
- the Plasma Login Manager logging in to `hyprland.desktop` or
  `sway.desktop` (`/etc/plasmalogin.conf`), the test user's shell bash
  instead of fish, as the harness's ssh commands are bash, and KWrite as the
  default text editor (CachyOS's is micro, in a terminal, where the
  open-apps checks see no window);
- Hyprland: `~/.config/hypr/hyprland.lua` (Hyprland 0.57 reads Lua): a 1920 x
  1080 screen, waybar (the tray) and hyprpolkitagent (the password prompt) at
  start, no update-news or donation window (it opened in front and took the
  dictations), and every tiled window opening maximized, so the harness's
  click in the middle of the screen reaches the newest window;
- Sway: `~/.config/sway/config`, Arch's own config (swaybar and its tray,
  foot) plus a 1920 x 1080 screen, the GNOME polkit agent and tabbed
  workspaces, for the same click.

## The voice

Until someone records the phrases, a computer voice reads them: piper when
its venv exists, otherwise espeak-ng, which Parakeet mishears more often.
Set up piper once:

```bash
T=~/.local/share/talktype-vm-tools/tts
python3 -m venv $T && $T/bin/pip install piper-tts
mkdir -p $T/voices && cd $T/voices
for f in en_US-lessac-medium.onnx{,.json}; do curl -sSfLO "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/$f"; done
for f in de_DE-thorsten-medium.onnx{,.json}; do curl -sSfLO "https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/thorsten/medium/$f"; done
```

Spanish and Russian have no piper voice here, and Parakeet mishears
espeak-ng in both, so a voice model already on this computer (Qwen3-TTS
VoiceDesign, in `~/Applications/qwen-tts`) reads those phrases. After adding
or changing one, make its take, then run preflight.py:

```bash
~/Applications/qwen-tts/.venv/bin/python voice_model.py
```

To record them in a real voice (about ten minutes, once):

```bash
python3 record_phrases.py
```

## Adding a check

Checks are plain functions registered with `@check(section, id, name)` in the
`checks_*.py` files. They run in the order of `SECTION_ORDER` in `run.py`,
then in file order. Each returns an `Outcome`; raising `Abort` stops the run
for that VM when TuxTalk is unusable. `ui.py dump "Window title"` prints a
window's widget tree, which is the quickest way to find a label to press.
`ui.py pick "combo box" NAME ITEM` chooses an entry in a dropdown, as
`prefs_model_switch` does with the Model dropdown. A check that changes a
setting for itself does it inside `with run.settings_put_back("key", ...)`,
which puts back what the VM had afterwards: with `--as-is` that may not be
what a fresh VM has.

To try a new check without a whole run, leave a VM on after a run
(`--keep-running`) and run just that check on it as it is:

```bash
python3 -u run.py test silverblue --appimage ~/AppImages/TuxTalk-v0.17.0-x86_64.AppImage --as-is --only send_more
```

## What isn't automated yet

The GPU (no graphics card in a VM), KDE's shortcut questions (F6 and Emoji
Selector), its volume applet and everyday use of Konsole and KWrite (the KDE
VMs run every other check, a dictation into each of those two among them),
the AI's "edit that" and select and move by voice (self-corrections and
voice editing run, with the AI engine and model copied in from this
computer), Transcribe a File and Backup (the desktop's file dialog), the
no-systemd fallback, and real apps (the run pauses a pretend MPRIS player,
`guest/fake_player.py`, and turns down a test tone). The report lists them
under "Still Ron's to check".
