<p align="center">
  <img src="io.github.ronb1964.TuxTalk.png" alt="TuxTalk" width="110">
</p>

<h1 align="center">TuxTalk</h1>

<p align="center">
  <b>Hold a key, talk, let go. Your words show up wherever your cursor is.</b><br>
  Free voice dictation for Linux. It runs offline, and it works on Wayland.<br>
  <sub>TuxTalk used to be called TalkType. Same app, new name.</sub>
</p>

<p align="center">
  <a href="https://github.com/ronb1964/TuxTalk/releases/latest"><img src="https://img.shields.io/github/v/release/ronb1964/TuxTalk?label=download&color=2ea44f" alt="Download"></a>
  <a href="https://aur.archlinux.org/packages/tuxtalk-appimage"><img src="https://img.shields.io/aur/version/tuxtalk-appimage" alt="AUR version"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <a href="https://github.com/ronb1964/TuxTalk/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/ronb1964/TuxTalk/tests.yml?branch=main&label=tests" alt="Tests"></a>
  <img src="https://img.shields.io/badge/GNOME%20%C2%B7%20KDE%20%C2%B7%20COSMIC%20%C2%B7%20Sway%20%C2%B7%20Hyprland%20%C2%B7%20X11-supported-555" alt="GNOME, KDE, COSMIC, Sway, Hyprland and X11">
</p>

<p align="center">
  <a href="https://tuxtalk.app/"><b>Website</b></a> &nbsp;&bull;&nbsp;
  <a href="#installation">Install</a> &nbsp;&bull;&nbsp;
  <a href="#new-in-030">New in 0.30</a> &nbsp;&bull;&nbsp;
  <a href="#what-it-does">What it does</a> &nbsp;&bull;&nbsp;
  <a href="#all-the-features">All the features</a> &nbsp;&bull;&nbsp;
  <a href="#how-its-made">How it's made</a> &nbsp;&bull;&nbsp;
  <a href="CHANGELOG.md">What's new</a>
</p>

<p align="center">
  <img src="screenshots/demo.gif" alt="Dictating a letter: you hold the key and talk, the waveform shows TuxTalk listening, and the words appear. It fixes a 'no wait' correction and turns 'john at gmail dot com' into an email address." width="600">
</p>

**Want to hear it too?** There's a one-minute video on YouTube, with sound. It fits words into the middle of a sentence, fixes "three, no wait, four", turns a line formal and opens Firefox by voice. The voice is an AI voice, but everything on screen is real.

<p align="center">
  <a href="https://youtu.be/0x7wH3AIciY"><img src="screenshots/demo-video.webp" alt="Watch the one-minute TuxTalk video on YouTube: talk, it types" width="600"></a>
</p>

That works on GNOME, KDE, COSMIC, Sway, Hyprland and X11 with no setup, because TuxTalk's little hotkey helper reads the key straight from the keyboard instead of asking the desktop for it, so there's no shortcut to set up in your desktop's settings. It's the only part that reads the keyboard, so other programs you run can't read your typing (one exception, on some keyboard setups, is under [Why is there a hotkey helper service?](#why-is-there-a-hotkey-helper-service)).

It's free, it runs completely offline, and nothing you say ever leaves your computer.

Claude, Anthropic's AI, writes the code. I test it and use it every day, and I hold the code to a standard a human developer would respect. [How it's made](#how-its-made) says more.

---

## New in 0.30

**Four more languages, and real voice commands in them.** TuxTalk's windows, menus and Help come in Italian, Brazilian Portuguese, Bulgarian and Russian too, following your desktop's language. Voice commands in Spanish, French and those four now do nearly everything the English ones do, not just punctuation: "borra la última palabra", "ouvre Firefox", "закрой окно". Nobody who speaks them has checked the new commands yet, so they're marked as first tries, and corrections are welcome in [Discussion #102](https://github.com/ronb1964/TuxTalk/discussions/102).

**Another program on the microphone doesn't stop dictation.** On Arch, or with a "(hw:…)" microphone picked in Preferences, TuxTalk records through PipeWire now, which shares the microphone, and where it can't it tells you in two seconds (sxe, [#84](https://github.com/ronb1964/TuxTalk/issues/84)).

**You can see the AI working.** While it works on a self-correction, a tone word or an edit by voice, the recording indicator stays up as three dots taking turns, so a pause doesn't look like nothing's happening (sxe, [#79](https://github.com/ronb1964/TuxTalk/discussions/79)).

**A pop-up doesn't get your words.** If a password prompt or any other window opens while TuxTalk is typing, it stops within a few letters (a couple of words on GNOME, Cinnamon and COSMIC), and the whole dictation is waiting in Recent Dictations. Help's Problems page says where it can't tell.

Plus a tighter Preferences where everything lines up (sxe, [#71](https://github.com/ronb1964/TuxTalk/issues/71)), web addresses with "slash" and "https" come out right with Parakeet (pdchris77, [#61](https://github.com/ronb1964/TuxTalk/issues/61)), German key names like Strg and Umschalt (hmsgde, [#68](https://github.com/ronb1964/TuxTalk/discussions/68)), no stray comma around a said dash or bracket (moklitz, [#98](https://github.com/ronb1964/TuxTalk/issues/98)), hotkeys that keep working when the clock gets set back (Padde86, [#99](https://github.com/ronb1964/TuxTalk/issues/99)), and Parakeet on NVIDIA's open-source driver (vfjr1968, [#100](https://github.com/ronb1964/TuxTalk/issues/100)). Updating the .deb, .rpm or tuxtalk AUR package from 0.29? Quit TuxTalk and open it again right after. The [changelog](CHANGELOG.md) has the rest.

---

## What it does

<p align="center">
  <img src="screenshots/you-say.png" alt="You say: Let's say three o'clock, no wait, make that four o'clock. TuxTalk types: Let's say four o'clock. You say: send the plans to john at gmail dot com. TuxTalk types: Send the plans to john@gmail.com. You say: new paragraph could we meet on Thursday question mark. TuxTalk types a new paragraph with Could we meet on Thursday?" width="760">
</p>

**It fixes it when you change your mind.** Say "no wait", "scratch that" or "actually" and correct yourself, and an AI model on your own computer drops the wrong part. Every fix gets checked, and if the AI changed anything else, your words are typed exactly as you said them. It's optional, and it's off until you turn it on.

**Commands and addresses come out right.** Say "comma", "new paragraph" or "question mark" and you get the punctuation. Say an email or a web address the way you'd say it out loud and it's written the way it should be.

**It fits into the sentence you're in.** Click into the middle of a sentence and dictate, and it carries the sentence on: no capital (a name keeps its own, and so does a German noun), a space where one's missing, and no period stuck in front of the next word. It works in apps that tell TuxTalk the text around the cursor, and TuxTalk asks once before turning on your desktop's accessibility so that KDE apps, Firefox, Chrome and apps built on Chrome (Claude Desktop, for one) do too. It stays on until you turn it off in Preferences, Text, Fine-tuning, and Chrome and apps built on it have to be closed and opened once after it goes on.

<table>
<tr>
<td width="50%"><img src="screenshots/welcome-recommended.png" alt="First run: the recommended setup for this computer"></td>
<td>

### Set up for your computer

First run looks at your graphics card and your language and picks a setup for you. Speak more than one? Add them right on that screen and the setup handles all of them. On my RTX 4070 Super, a sentence shows up about 0.4 seconds after I let go of the key. No graphics card is fine too: the default model is fast on an ordinary processor.

Want something else? One button shows every choice, with what it costs you in download size and speed. Later on, **Use Recommended** in Preferences gets you back to it, and **What works with what?** shows which models run on which hardware.

</td>
</tr>
<tr>
<td>

### Teach it your words

Names, brands, the part numbers you use every day. Put them in **Your Words**, in the Words tab, and they come out spelled your way, with Parakeet or Whisper, even when the model hears them split up, like "tux talk". If one still comes out wrong, say "fix that word" or pick it out of a recent dictation with **Fix a Word**, type it the right way, and it's fixed from then on. Or just retype it in the app and say "remember that", or start your next dictation and TuxTalk asks whether to remember it. Each fix is kept under its word.

Snippets are your own shortcuts, like "my email" for your address.

</td>
<td width="50%"><img src="screenshots/word-dialog.png" alt="One of Your Words: the right spelling, BambuStudio, and the ways TuxTalk tends to hear it, like bamboo studio"></td>
</tr>
<tr>
<td width="50%"><img src="screenshots/tray-performance.png" alt="Tray menu with the Performance presets"></td>
<td>

### Everything from the tray

Start and stop dictation, switch between Recommended, Lightest and Battery saver, or grab one of your last 20 dictations back if the text landed in the wrong window. Those are kept in memory only and gone when you log out.

</td>
</tr>
<tr>
<td>

### See how much typing it saves you

Your Stats shows the words you've dictated today, this week and all time, and how long it would've taken to type them. Only the numbers are kept, never what you said.

</td>
<td width="50%"><img src="screenshots/prefs-stats.png" alt="Preferences, Stats tab"></td>
</tr>
<tr>
<td width="50%"><img src="screenshots/prefs-backup.png" alt="Preferences, System tab: save or load a backup, the backup folder, and earlier settings to go back to"></td>
<td>

### Take your setup with you

Save your settings, voice commands, Fix a Word words and stats to one file, and load it on a new computer or after a reinstall. TuxTalk also keeps your last 10 settings on its own, so if a change or an update goes wrong you can just go back.

</td>
</tr>
<tr>
<td>

### Turn a recording into text

Got a recording or a video? Pick **Transcribe a File** in the tray menu, choose the file or drop it on the window, and you get the text back. MP3, M4A, WAV, MP4, MKV and a bunch more work. It uses the same model you dictate with, so there's nothing new to download, and you can keep dictating while it runs. On my NVIDIA card with Parakeet, three and a half minutes of talking took about nine seconds.

You can copy the text or save it as a text file, or as subtitles for the video. The subtitle timing can be a second or two off, which is fine for most things but I wouldn't use it for a film. **Remove ums and repeats** cleans it up if you want, and your last 10 are kept under Earlier Transcripts.

</td>
<td width="50%"><img src="screenshots/transcribe-file.png" alt="Transcribe a File: shop-meeting.mp3 turned into three paragraphs of text with times, and buttons to copy it or save it as text or subtitles"></td>
</tr>
<tr>
<td width="50%"><img src="screenshots/prefs-labs.png" alt="Preferences, Labs: TuxTalk Labs with voice editing, select and move, apps, windows, keys and the mouse by voice, and the While you talk choice"></td>
<td>

### Try what's coming next

TuxTalk Labs has its own tab in Preferences, Labs. It's for features that work but aren't finished, like Live text (a box that shows what you've said while you're still talking) or Type at pause (each phrase typed when you pause), one or the other, voice editing ("edit that, make it shorter"), and running your apps, windows and mouse by voice. They're off until you turn them on, and there's a link right there to tell me how they're working for you.

</td>
</tr>
</table>

---

## How it's made

I'm Ron, and I don't write code. TuxTalk is written by Claude, Anthropic's AI, and every commit says so. My part is deciding what it should do, testing it and living with it. I dictate almost everything I write with it.

I know what a lot of people think of AI-written apps, and plenty of the time they've earned it. Thing is, I don't want TuxTalk to be one of those. Keeping the code clean matters to me as much as the app working. That means nothing left lying around that isn't used, no two pieces of code doing the same job, comments that explain why something is there, and a [written checklist](CLAUDE.md#code-a-human-reviewer-would-respect--every-change) every change has to meet before it goes in. The goal is that an experienced developer can open any file and think it's well put together, not just that it happens to work.

And it's not only my word. Over 10,000 automated tests run on every change. Before a release it gets tested in virtual machines on Ubuntu, Linux Mint, Fedora Silverblue, Fedora KDE, Zorin, Pop!_OS, openSUSE Tumbleweed, Debian, Kubuntu, Ubuntu MATE and CachyOS (on Hyprland and on Sway), plus Nobara, which I use it on every day. The hotkey helper had a security review from another developer, guelz, who went on to contribute a feature too. If you read the code and something looks off, open an issue. I'd rather hear it.

Want to work on it? [DEV_SETUP.md](DEV_SETUP.md) gets it running from source with its tests, and [src/tuxtalk/README.md](src/tuxtalk/README.md) maps where everything is.

There's more about who's behind TuxTalk on the [About page](https://tuxtalk.app/about.html).

---

## Installation

### Arch Linux (AUR)

```bash
yay -S tuxtalk-appimage
# or
paru -S tuxtalk-appimage
```

That one installs in seconds, and it's the one I'd pick.

If you'd rather have TuxTalk built from source with Arch's own packages, there's `tuxtalk` too:

```bash
yay -S tuxtalk
```

It builds a handful of AUR packages first, and ctranslate2 takes a while to compile (python-tokenizers too on plain Arch). When your helper asks which python-onnxruntime to install, pick `python-onnxruntime-cpu`, because the other choices pull in CUDA or ROCm.

That ctranslate2 is built without CUDA, so TuxTalk won't offer CUDA on this one, but the graphics card still works through Vulkan. The two packages conflict, so pacman asks to remove the other one, and since that takes the hotkey helper with it, run Fix Typing again.

Installed it and it works? A
[vote on the AUR page](https://aur.archlinux.org/packages/tuxtalk-appimage)
helps other Arch users find it — one click if you're logged in.

### Debian / Ubuntu / Linux Mint (.deb)

Download `tuxtalk_*_amd64.deb` from [Releases](https://github.com/ronb1964/TuxTalk/releases):

```bash
sudo apt install ./tuxtalk_*_amd64.deb
```

### Fedora / RHEL (dnf repository)

Add TuxTalk's repository once, and its updates come with your other dnf updates:

```bash
sudo curl -fo /etc/yum.repos.d/tuxtalk.repo https://tuxtalk.app/rpm/tuxtalk.repo
sudo dnf install tuxtalk
```

dnf asks once whether to trust TuxTalk's package-signing key. Say yes if its
fingerprint is `7FC0 3E38 47D0 B22A 8DA8 E46B 7ECD 85C5 B5AD 1597`. From then
on dnf checks that every TuxTalk package and the repository's index were signed
with it. The packages themselves are downloaded from the GitHub release.

### Fedora / RHEL / openSUSE (.rpm)

Or download `tuxtalk-*.x86_64.rpm` from [Releases](https://github.com/ronb1964/TuxTalk/releases):

```bash
sudo dnf install ./tuxtalk-*.x86_64.rpm
```

On openSUSE, import the key first, so zypper can check the package is ours
(the repository above doesn't work with zypper, which can't fetch a package
from another site than its index):

```bash
sudo rpm --import https://tuxtalk.app/rpm/RPM-GPG-KEY-tuxtalk
sudo zypper install ./tuxtalk-*.x86_64.rpm
```

On openSUSE, Check for Updates in TuxTalk 0.27 or earlier stops once with
"public key is not available", whichever version it updates to: that older
updater can't add the key. Run the `rpm --import` line above, then Check for
Updates again. From 0.28 on, TuxTalk adds the key itself.

Both packages install to `/opt/talktype` (the folder kept its old name so
upgrades from TalkType replace files in place), add a `tuxtalk` command and an
Applications menu entry, and pull in the few system libraries they need.

On Fedora Silverblue, Kinoite and other atomic desktops, use the AppImage. The
.rpm layered with `rpm-ostree install` lands in a folder TuxTalk doesn't know,
so it can't update or uninstall itself there.

### AppImage (All Distros)

Download the latest AppImage from [Releases](https://github.com/ronb1964/TuxTalk/releases):

```bash
chmod +x TuxTalk-v*.AppImage
./TuxTalk-v*.AppImage
```

The AppImage includes everything needed - just download and run!

On first run TuxTalk copies itself to `~/AppImages/TuxTalk.AppImage` and adds itself to your Applications menu. Installed with [appimg](https://github.com/MrGilfy/appimg) instead, it stays where appimg put it, keeps appimg's menu entry, and updates with `appimg update tuxtalk` (Check for Updates shows you the command).

> **Note:** The AppImage doesn't need libfuse2 anymore. It does need `fusermount`, which nearly every desktop already has. If it won't start, install the `fuse3` package:
> - **Fedora/RHEL**: `sudo dnf install fuse3`
> - **Ubuntu/Debian**: `sudo apt install fuse3`
> - **Arch/Manjaro**: `sudo pacman -S fuse3`
> - **openSUSE**: `sudo zypper install fuse3`

### From source (any distro)

For a distro without a TuxTalk package, or if you'd just rather. You need Python 3.10 to 3.14 (`python3 --version` tells you). On Python 3.15, Fedora 45's, use the .rpm or the AppImage for now: onnxruntime, which both speech engines need, has no 3.15 build on PyPI yet. The first run sets up the menu entry and start at login, then offers Fix Typing, same as the other installs.

1. Install the system packages. GTK's Python bindings can't come from pip, so your distro supplies those.

   Arch, CachyOS, Manjaro:
   ```bash
   sudo pacman -S --needed python python-gobject python-cairo python-dbus python-evdev gtk3 libayatana-appindicator portaudio wl-clipboard
   ```

   Fedora:
   ```bash
   sudo dnf install python3-gobject python3-dbus python3-evdev gtk3 libayatana-appindicator-gtk3 portaudio wl-clipboard
   ```

   Debian, Ubuntu, Mint:
   ```bash
   sudo apt install python3-venv python3-gi python3-gi-cairo python3-dbus python3-evdev gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1 libportaudio2 wl-clipboard
   ```

   openSUSE Tumbleweed:
   ```bash
   sudo zypper install python3-gobject python3-gobject-Gdk python3-gobject-cairo python3-dbus-python python3-evdev typelib-1_0-Gtk-3_0 typelib-1_0-AyatanaAppIndicator3-0_1 libportaudio2 wl-clipboard
   ```

2. Make the venv. It has to see the system packages from step 1.

   ```bash
   python3 -m venv --system-site-packages ~/.local/share/TuxTalk/venv
   ```

3. Install this release into it. The constraints file pins the libraries to the versions I tested. Two aren't pinned, evdev and typing-extensions. Those are left to your distro, so evdev is whichever evdev package you installed in step 1. Everything pinned has a ready-made wheel, so nothing gets compiled.

   ```bash
   ~/.local/share/TuxTalk/venv/bin/python -m pip install -c https://raw.githubusercontent.com/ronb1964/TuxTalk/v0.30.0/packaging/source-install-constraints.txt https://github.com/ronb1964/TuxTalk/archive/refs/tags/v0.30.0.tar.gz
   ```

4. Link the command and start it once.

   ```bash
   mkdir -p ~/.local/bin && ln -sf ~/.local/share/TuxTalk/venv/bin/tuxtalk ~/.local/bin/tuxtalk
   ~/.local/share/TuxTalk/venv/bin/tuxtalk
   ```

   The first start also downloads the voice detector (1.3 MB), which the packages carry built in.

   Arch and CachyOS don't have `~/.local/bin` on the PATH by default. The menu entry and start at login use the full path, so they work either way.

To update, quit TuxTalk and run step 3 again with the new version. Check for Updates shows you the exact command. Uninstalling is the same as for every other install: Preferences, System, Uninstall TuxTalk…

Want to work on TuxTalk instead of just using it? That's [DEV_SETUP.md](DEV_SETUP.md).

### Flatpak

There's a sandboxed Flatpak build in `packaging/flatpak`, but it isn't published
for download yet, and it hasn't been rebuilt since the rename to TuxTalk.
**Want a Flatpak version?**
👉 **[Vote in the poll](https://github.com/ronb1964/TuxTalk/discussions/6)** —
enough interest and I'll make it happen.

### System Requirements

| Requirement | Details |
|------------|---------|
| **OS** | Linux, on Wayland or X11 (GNOME, KDE, COSMIC, Sway, Hyprland and more) |
| **Dependencies** | None to install by hand. TuxTalk types with its own virtual keyboard, and wl-clipboard ships inside it |
| **Permissions** | First run asks for your admin password once, to set up the hotkey helper and let TuxTalk type into other apps. No restart needed (without systemd it uses the `input` group, and then it does) |
| **Audio** | Working microphone |
| **GPU (optional)** | Any NVIDIA, AMD or Intel graphics chip (Vulkan), or CUDA on NVIDIA |
| **Memory for the AI (optional)** | About 3 GB while it's on, for self-corrections and voice editing (1.5 GB with the smaller model TuxTalk picks on a computer with less than 12 GB) |

### Uninstalling

Open Preferences, go to **System** and click **Uninstall TuxTalk…**
at the bottom. It removes TuxTalk and everything it set up on your computer:
the program itself, the hotkey helper and the typing permission, its own
downloads (the graphics and AI engines and the CUDA libraries), start at login, the
menu entry and the GNOME extension, and it turns your desktop's accessibility off
again if TuxTalk turned it on. It may ask for your password once. The speech
and AI models sit in a download folder other apps can share, so they go only
if you tick that box too. Your settings, word list, stats and Earlier
Transcripts stay unless you tick the box to delete them, so installing again
picks up where you left off. TuxTalk's
log goes either way, since it can hold what you dictated.

If TuxTalk won't open, the same thing runs from a terminal:

```bash
tuxtalk --uninstall                          # .deb, .rpm and AUR
~/AppImages/TuxTalk.AppImage --uninstall     # AppImage (with appimg, the AppImage where appimg keeps it)
```

Removing only the package (`sudo apt remove tuxtalk`, `sudo dnf remove tuxtalk`,
`sudo zypper remove tuxtalk`, `sudo pacman -R tuxtalk-appimage`) takes the hotkey helper with it from 0.17 on,
but leaves your settings and the downloads in your home folder.

<details>
<summary>Removing everything by hand (any version, including before 0.17)</summary>

Quit TuxTalk from its menu first. Then the system parts, which need your password:

```bash
sudo systemctl disable --now tuxtalk-hotkeys.service
sudo rm -f /etc/systemd/system/tuxtalk-hotkeys.service /etc/udev/rules.d/70-tuxtalk-uinput.rules /etc/udev/rules.d/99-talktype-uinput.rules
sudo rm -rf /usr/local/libexec/tuxtalk
sudo systemctl daemon-reload
sudo udevadm control --reload-rules
```

Then remove the package if you installed one (`sudo apt remove tuxtalk`,
`sudo dnf remove tuxtalk`, `sudo zypper remove tuxtalk` or `sudo pacman -R tuxtalk-appimage`), and what's in
your home folder:

```bash
rm -f ~/AppImages/TuxTalk.AppImage ~/AppImages/TalkType.AppImage
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/tuxtalk.desktop" ~/.local/share/applications/tuxtalk.desktop
rm -f ~/.local/share/icons/hicolor/*/apps/tuxtalk.png
rm -rf ~/.local/share/TuxTalk ~/.config/tuxtalk
rm -rf ~/.cache/huggingface/hub/models--Systran--faster-whisper-* ~/.cache/huggingface/hub/models--istupakov--parakeet-tdt-0.6b-v3-onnx ~/.cache/huggingface/hub/models--ggml-org--parakeet-GGUF ~/.cache/huggingface/hub/models--ggerganov--whisper.cpp ~/.cache/huggingface/hub/models--Qwen--Qwen2.5-1.5B-Instruct-GGUF ~/.cache/huggingface/hub/models--unsloth--Qwen3.5-4B-GGUF
gnome-extensions uninstall talktype@ronb1964.github.io
```

The `rm -rf ~/.local/share/TuxTalk ~/.config/tuxtalk` line also deletes your
settings and word list. To keep them, leave out `~/.config/tuxtalk` and delete
just the log, which can hold what you dictated:
`rm -f ~/.config/tuxtalk/tuxtalk.log*`. The last line only matters on GNOME.

Versions before 0.16 may also have set up a typing service and put you in the
`input` group. 0.18 and later remove that service when they start; if it's
still there, check first that `~/.config/systemd/user/ydotoold.service` says
"TuxTalk keystroke injection" (or TalkType), then:

```bash
systemctl --user disable --now ydotoold.service
rm -f ~/.config/systemd/user/ydotoold.service
sudo gpasswd -d $USER input
```

Skip the last line if another program you use needs the `input` group (a key
remapper, for instance). Log out and back in afterwards.

</details>

---

## Quick Start

1. **Launch TuxTalk** - Run the AppImage or use your app launcher
2. **First-run setup** - TuxTalk will guide you through initial configuration
3. **Start dictating** - Press **F8** (hold to record) or **F9** (tap to toggle) — both always active
4. **Speak naturally** - Text appears where your cursor is
5. **Use voice commands** - Say "comma", "period", "new line", etc.

### Hotkeys (Both Always Active)

| Hotkey | How it works |
|--------|--------------|
| **F8** | Hold to record, release to transcribe (hold-to-talk) |
| **F9** | Press once to start, press again to stop (tap-to-toggle) |
| **Ctrl+Alt+P** | Types your last dictation again, wherever your cursor is |
| **Ctrl+Alt+O** | Opens Preferences, or brings it to the front, ready to search. While dictation's on, apps don't get it (on GNOME that needs TuxTalk's extension, on Hyprland its Lua config): if one of yours needs it, like a JetBrains IDE's Optimize Imports, pick another key in Preferences → Dictation → Show more shortcuts |
| **Shift+F8** | Voice editing: hold it and say how to change the selected text (turn it on in TuxTalk Labs first) |

No easy F-keys on your keyboard? Preferences → Dictation also lets you pick Right Ctrl, Right Alt, Scroll Lock or Left Ctrl+Space. Right Ctrl and Right Alt then stop working as Ctrl and Alt, and Left Ctrl+Space keeps Ctrl+Space from your apps while dictation's on (on GNOME that needs TuxTalk's extension, on Hyprland its Lua config). Or pick **Other key or combination…** and press any combination you like, Alt+D or Ctrl+Shift+K. TuxTalk says if the keys can't work (a key that types on its own) and reminds you that apps may use that shortcut too.

Want your own shortcut, or a script? Run `tuxtalk --toggle` (or `--start`, `--stop`). For the AppImage, use the AppImage file, by its full path, e.g. `/home/you/AppImages/TuxTalk.AppImage --toggle` (GNOME runs a shortcut without a shell, so `~` doesn't work there; Help shows yours). It starts TuxTalk if it isn't running and waits for the speech model to load, so the toggle is never lost.

---

## All the features

- **Two hotkeys, both always on.** Hold F8 to talk, or tap F9 to start and tap again to stop. Pick other keys if you like: Right Ctrl, Right Alt, Scroll Lock or Left Ctrl+Space if your F-keys need Fn, another key that types nothing, or a combination like Alt+D or Ctrl+Shift+K.
- **Hands-free if you want it.** Double-tap F9, talk, and it stops by itself when you go quiet. A single tap still works as a plain on/off switch, so a long dictation with thinking pauses never gets cut off. Say nothing for 10 seconds and it stops without typing anything.
- **Your choice of speech model.** NVIDIA's Parakeet is the default: fast on any processor, for English and 24 European languages. OpenAI's Whisper covers 99 languages, from Tiny up to Large-v3. Not sure which? **What works with what?** in Preferences lays it out.
- **Two or more languages.** Tell first run you speak another language too, or pick **Two or more languages** under Language in Preferences, and tick the ones you actually speak. Forgot? After a few dictations in another language, TuxTalk asks whether to listen for both. Whisper's auto-detect sticks to those. Parakeet picks the language by itself, but it keeps to their alphabets, so a web address said on its own no longer comes out in Russian letters for someone who speaks English. Speak Russian, Ukrainian, Bulgarian or Greek as well? Tick it too: without it, a sentence in it is still written in its own letters, but a word said on its own can come out in Latin ones.
- **Any graphics card.** NVIDIA, AMD or Intel through Vulkan, a 22 MB download. On NVIDIA you can use CUDA instead. TuxTalk times your graphics chip against your processor first and only uses it if it's really faster. With more than one card, you pick which one.
- **See the words while you talk (Labs).** A box by the recording indicator shows what you've said so far, on a graphics card. Or pick Type at pause instead, and each phrase is typed as soon as you pause.
- **Corrections.** Say "no wait", "scratch that", "I mean" or "actually" and the optional AI fixes it. A separate setting with no AI drops "um", "uh" and stutters. The AI is Qwen3.5-4B, a one-time 2.8 GB download that needs about 3 GB of memory while it's on. On a computer with less than 12 GB of memory TuxTalk picks the smaller Qwen2.5-1.5B instead (1.1 GB, about 1.5 GB of memory, but it makes more mistakes when it rewrites), and Preferences, Text, Fine-tuning lets you pick either. With only the other model downloaded, TuxTalk offers yours once.
- **Voice commands.** "comma", "period", "new paragraph", "undo last word", "delete last three sentences" and more. See the full list below.
- **Voice commands in German.** Set Voice commands in to Deutsch (Preferences → Dictation → Language) and say "Komma", "neue Zeile", "Enter drücken" or "das letzte Wort löschen", the verb last or first. English commands keep working beside them, and the command language is its own setting, apart from the language you dictate. A new install set up for German starts with them on.
- **Voice commands in Spanish, a first try.** Set Voice commands in to Español (first try) and say "coma", "punto", "dos puntos", "abre interrogación" … "cierra interrogación", "nueva línea", "punto y aparte" or "pulsa intro", and on their own "borra la última palabra", "abre Firefox", "cierra la ventana" or "haz clic en Guardar". It has nearly every command, and it was written without a Spanish speaker yet, so if a word sounds wrong, say so in [Discussion #60](https://github.com/ronb1964/TuxTalk/discussions/60).
- **Voice commands in French, a first try.** Set Voice commands in to Français (first try) and say "virgule", "point d'interrogation", "à la ligne", "ouvrez les guillemets" … "fermez les guillemets" or "appuie sur entrée", with French spacing before ; : ! and ?. On their own, "efface le dernier mot", "ouvre Firefox", "ferme la fenêtre" and nearly every other command work too. The words for the marks are from a French speaker's list and the rest haven't been checked by one yet; if a word sounds wrong, say so in [Discussion #75](https://github.com/ronb1964/TuxTalk/discussions/75).
- **Voice commands in Italian, Portuguese, Bulgarian and Russian, first tries.** Set Voice commands in to your language, marked (first try), and say its words for most punctuation, line breaks, Enter and Tab: "virgola", "a capo" or "premi invio" in Italian, "vírgula", "nova linha" or "aperte enter" in Brazilian Portuguese, "запетая", "нов ред" or "натисни ентър" in Bulgarian, "запятая", "новая строка" or "нажми ввод" in Russian. On their own, nearly every other command works too, like "apri Firefox", "fecha a janela", "отвори Firefox" or "закрой окно". They were written without a speaker of each yet, so if a word sounds wrong, say so in [Discussions](https://github.com/ronb1964/TuxTalk/discussions).
- **Windows in seven languages.** TuxTalk follows your desktop's language: the menu, Preferences, every window and message, the Voice Commands list and Help, in French, German, Spanish, Italian, Portuguese, Bulgarian and Russian. A text with no translation yet shows in English, and the newest four are first tries that welcome corrections. In German, keys go by the names German keyboards print, like Strg rechts and Umschalt.
- **Email and web addresses.** "john at gmail dot com" types john@gmail.com, and "github dot com" types github.com. "slash" in an address types a slash ("github dot com slash ronb1964", in small letters even when the speech engine writes the name with a capital), "localhost colon 8080" types localhost:8080, and "https colon slash slash tuxtalk dot app" types https://tuxtalk.app. Said on its own, an address gets no period after it. Only the word right before "at" is the name; say the marks in a longer one: "john dot doe at gmail dot com" types john.doe@gmail.com, and "underscore" and "no space" work the same way ("john no space doe" is johndoe).
- **Numbers as digits, if you want them.** 25 instead of twenty-five, and 7:30 and 15th too. Works in English and seven other languages.
- **Fits the sentence at the cursor.** Dictating into the middle of a sentence carries it on, with no capital (except a name's, or a German noun's) and the right spaces, where the app says what's around the cursor: GTK apps (on GNOME with the TuxTalk extension), KDE apps, Firefox, Chrome and apps built on Chrome once you let TuxTalk turn on the desktop's accessibility.
- **Plain text in terminals.** No capital at the start and no period at the end when you dictate a command.
- **Voice editing (Labs).** Select text, hold Shift+F8 and say how to change it. Tone and rewrites go to the AI, while caps, lists, commas and removing a word are done exactly in code. Bold, italics and underline work in LibreOffice and other word processors. Or end a dictation with "make that formal" (or friendlier, casual, polite, professional) and it's typed already rewritten, never sent by itself.
- **Select and move by voice (Labs).** Say "select the last sentence" or "go to the end" on its own and TuxTalk does it instead of typing it.
- **Open apps by voice (Labs).** "open Firefox", "open the browser", "open email". If it's already open it comes to the front, except on COSMIC, and on GNOME without TuxTalk's extension, where it starts again. A script of your own opens too once it has a menu entry (Help → Writing says how).
- **Windows, tabs and pages by voice (Labs).** "snap left", "switch to Firefox", "close window", "new tab", "go back a page", "scroll down 5", "go to youtube.com" or "web search cheap tires". On Hyprland and Sway there's no minimizing, snapping or show desktop, and "maximize window" is full screen on Sway; COSMIC can't do the window commands yet and says so.
- **The rest of your desktop by voice (Labs).** "show desktop", "switch to desktop two", "volume down", "pause music", "lock screen", "take a screenshot". Forget one and "what can I say" brings up the list.
- **Click what you see (Labs).** "click Save" presses the button, link, tab, menu item, list entry, file or folder called that, in KDE and GNOME apps, Firefox and Chrome, once TuxTalk has turned on the desktop's accessibility (on GNOME, with TuxTalk's GNOME extension on too). "show numbers" numbers what can be clicked, up to 99, and you say the number. In Dolphin on Plasma 5, as on Kubuntu 24.04, "click" and a folder's or file's name opens it, with nothing else selected. In German, "klick auf Speichern" and "Nummern anzeigen".
- **Mouse by voice (Labs).** "mouse grid", a number or two, then "click". On KDE, GNOME and Cinnamon the desktop zooms in on the part you picked, and "left 3" or "up two" nudges the click a few pixels.
- **Snippets.** Make a phrase type anything you want, like "my email" for your address.
- **Your Words.** The names and terms you use, spelled your way.
- **Fix a Word.** Teach it a name or term it keeps getting wrong. Or just say "fix that word" right after a dictation.
- **Learns from your fixes.** Retype a name it got wrong and say "remember that", or start your next dictation and a small note asks whether to remember it. Nothing is saved unless you say so, and up to three names fixed in one dictation are remembered together. In apps that let TuxTalk read the text around the cursor, with English among the languages you dictate in, for now.
- **Help you can search.** Type in Help, or press Ctrl+F, and every card and voice command that matches shows up with the tab it's on; click one to go there.
- **Preferences you can search.** Type in the box at the top of Preferences, or press Ctrl+F, and every setting that matches shows up with where it is and what it does, like Text → Fine-tuning → Inserting text. Pick one and Preferences opens that tab and the fold it's in, and lights the setting up so you can see it. Everyday words work too ("filler", "bilingual", "music"), and a button passes the search on to Help. Ctrl+Alt+O opens Preferences from any window ready to search: just start typing (pick another key in Preferences → Dictation → Show more shortcuts).
- **Show me tours.** Short practice runs with a box TuxTalk types into: your first dictation (offered at the end of setup, and in Help → Start Here), hands-free and editing by voice, from a Show me button beside the setting or from Help. After an update, What's new shows once with a button to try each new thing.
- **Paste Last Dictation.** Ctrl+Alt+P types your last dictation again, for when it landed in the wrong window.
- **Transcribe a File.** Turns a recording or a video into text or subtitles with the same model you dictate with, and keeps your last 10. If the engine fails partway, what it had done is kept, and it tells you when part of a file's sound was damaged.
- **Pauses your music and videos** while you talk, and starts back up only what it paused.
- **Recent Dictations.** Your last 20, one click to copy. Normally kept in memory only. If the speech engine fails on a dictation, the recording is kept too (up to three), and its words show up here, below your newest, if TuxTalk can hear it on a later try.
- **Your Stats.** Words dictated and typing time saved, at your own typing speed.
- **Settings backup.** Save everything to one file and load it on another computer. TuxTalk also keeps your last 10 settings on its own, so you can roll back a change.
- **A recording indicator you can style.** A glowing or crisp orb, waveform, frequency bars or radial, any color. It shows up in the window you're dictating into, or stays in one spot on the screen if you'd rather, and it reacts to your voice so you know it's listening. While the AI works on your words, it turns into three dots.
- **Swiss German spelling.** Types ss instead of ß, on by itself when your system is set to Swiss German.
- **Tells you why when it can't type.** If a dictation can't be typed into the window, TuxTalk says why and what fixes it.
- **Private.** Everything runs on your computer, and what you dictate is never written to a log unless you turn that on for troubleshooting. Keystroke Typing (No Clipboard) keeps it off the clipboard too.
- **GNOME extension.** A native panel menu on GNOME that also draws the recording indicator, sharp on a scaled screen, and sets the clipboard itself, so pasting doesn't flash a window. A tray icon everywhere else.
- **Updates the right way.** Through your package manager for the .deb and .rpm (dnf's repository on Fedora), in place for the AppImage (or with appimg update if appimg installed it), through your AUR helper on Arch, and with pip for a source install (Check for Updates shows the command). When a package manager updates TuxTalk while it runs, TuxTalk offers to restart into the new version.

---

## More

<details>
<summary><b>More screenshots</b></summary>

<p align="center">
  <img src="screenshots/dictating.png" alt="Dictating a letter in LibreOffice Writer, with TuxTalk's recording indicator showing" width="90%">
</p>
<p align="center"><em>Hold F8 and talk: the indicator shows TuxTalk is listening, and your words land wherever you're typing</em></p>

<p align="center">
  <img src="screenshots/welcome-recommended.png" alt="First run: the recommended setup for this computer" width="40%">
  <img src="screenshots/welcome-other-options.png" alt="First run: changing the language, model or graphics card" width="40%">
</p>
<p align="center"><em>First run recommends a setup &bull; one button shows every choice</em></p>

<p align="center">
  <img src="screenshots/prefs-general.png" alt="Preferences, Dictation" width="45%">
  <img src="screenshots/prefs-advanced.png" alt="Preferences, Text: send each dictation automatically, numbers, remove um, AI self-corrections and fine-tuning" width="45%">
</p>
<p align="center"><em>Model, graphics card and hotkeys &bull; Dictation cleanup and AI self-corrections</em></p>

<p align="center">
  <img src="screenshots/prefs-audio.png" alt="Preferences, Sound: microphone test, beeps, pausing other sound and the recording indicator" width="45%">
  <img src="screenshots/voice-commands.png" alt="The Voice Commands window: a tab for each group of commands, with what to say and what it does" width="45%">
</p>
<p align="center"><em>Microphone test and recording indicator &bull; Every voice command, a tab per group</em></p>

<p align="center">
  <img src="screenshots/prefs-words.png" alt="Preferences, Words: Your Words with the ways each one gets misheard, and Snippets below" width="45%">
  <img src="screenshots/prefs-stats.png" alt="Preferences, Stats" width="45%">
</p>
<p align="center"><em>The Words tab: Your Words and Snippets &bull; Your Stats</em></p>

<p align="center">
  <img src="screenshots/help-getting-started.png" alt="Help, Start Here: dictating in three steps" width="70%">
</p>
<p align="center">
  <img src="screenshots/help-voice-commands.png" alt="Help, Commands: punctuation and brackets, each with what to say" width="45%">
  <img src="screenshots/help-labs.png" alt="Help, Writing: the TuxTalk Labs part, starting with voice editing" width="45%">
</p>
<p align="center"><em>Built-in help, including the TuxTalk Labs part of Writing, starting with voice editing</em></p>

</details>

<details>
<summary><b>Voice commands, the full list</b></summary>

### Punctuation
| Say This | Result |
|----------|--------|
| "comma" | , |
| "period" / "full stop" | . |
| "question mark" | ? |
| "exclamation point" / "exclamation mark" | ! |
| "colon" | : |
| "semicolon" | ; |
| "open quote" / "close quote" | " " (smart quotes) |
| "dot dot dot" / "ellipsis" | … |

Said on its own, a mark goes on the end of what's already there: "Is it ready." then "question mark" gives "Is it ready?" and "period" turns it back (a "period" said on its own goes in mid-sentence too), while "exclamation mark" after the question mark gives "Is it ready?!", in apps that tell TuxTalk the text before the cursor. For no period at the end of a dictation, as for names, short entries and commands, set Preferences → Text → Fine-tuning → Period at the end to Never; a period you say is still typed.

### Formatting
| Say This | Result |
|----------|--------|
| "new line" | Line break (a space in a terminal, where a line break would run the line) |
| "new paragraph" | Double line break |
| "press tab" | Tab character ("tab" on its own is just the word). At the end of a dictation it presses the Tab key, so in a form you go to the next box. In Claude Desktop it types four spaces instead, because there the Tab key jumps to the Send button |

### Editing
| Say This | Result |
|----------|--------|
| "undo last word" | Deletes the last word |
| "undo last sentence" | Deletes to the previous sentence |
| "undo last paragraph" | Deletes the last paragraph |
| "delete last three words" | Deletes several at once — words, sentences or paragraphs |
| "delete last 5 sentences" | Digits work too; counts above what you dictated are clamped |
| "clear everything" | Clears the **entire** input field (see warning below) |

**Undo, delete and remove are interchangeable** — say whichever comes naturally
("delete last word", "remove last two sentences"). Counts accept digits or the
words one through ten.

> ⚠️ **"clear everything" empties the whole field, not just what you dictated.**
> The phrases *undo/delete/clear* + *everything/all* — six in total — all do the
> same thing: select all and delete. That includes text you typed yourself, so
> it is not limited to the current dictation.

### Literal Words
Say **"literal"** before any command to output the word instead:
- "literal comma" → types "comma" (not ,)
- "literal period" → types "period" (not .)
- "I don't like the word comma" → types "I don't like the word comma." ("the word" works too, and is typed with it)

### In German
With **Voice commands in** set to Deutsch, most commands above can be said in German too, the verb last as most people say it ("den letzten Satz löschen") or first ("lösche den letzten Satz"). A few of them:

| Say This | Result |
|----------|--------|
| "Komma" / "Beistrich" | , |
| "Punkt" | . |
| "Fragezeichen" / "Ausrufezeichen" | ? / ! |
| "Anführungszeichen unten" … "Anführungszeichen oben" | „ … “ |
| "Gedankenstrich" / "Geviertstrich" | – (a space each side) / — |
| "neue Zeile" / "neuer Absatz" | Line break / double line break |
| "Enter drücken" / "Tab drücken" (at the end) | Presses the key |
| "das letzte Wort löschen" / "alles löschen" | Undo, as above |
| "Wort korrigieren" | Opens Fix a Word |
| "merk dir das" | Remembers a name you fixed by hand, as "remember that" does |
| "wörtlich Punkt" at the start, after a pause, a line break or a dash | Types the word "Punkt" |
| "das Wort Punkt", anywhere | Types "das Wort Punkt" |
| "alles in Großbuchstaben" / "die Kommas entfernen" (voice editing) | Done exactly, without the AI |
| "klick auf Speichern" / "Nummern anzeigen" (Labs) | Clicks by name, as "click Save" / "show numbers" do |

The same words in an ordinary sentence stay words: "auf den Punkt", "Punkt 12 Uhr", "drei Komma fünf". So does "wörtlich" in the middle of a sentence: "Das meine ich wörtlich Ausrufezeichen" types "Das meine ich wörtlich!". Before "Enter drücken" or "Tab drücken", "wörtlich" anywhere keeps the key from being pressed: the words are typed. The Labs commands work in German too ("den letzten Satz markieren", "Firefox öffnen", "Fenster schließen", "Mausraster"), with their Labs setting on. The Voice Commands window shows the German words first once Deutsch is on. Changing your mind mid-sentence ("no wait") and the tone word ("make that formal") stay English.

### In Spanish (a first try)
With **Voice commands in** set to Español (first try): "coma", "punto" (or "punto y seguido", "punto final"), "punto y coma", "dos puntos", "signo de interrogación" or "cierra interrogación" for ?, "abre interrogación" for ¿ (and the same with "exclamación"), "abre comillas" / "cierra comillas", "abre paréntesis" / "cierra paréntesis", "guion", "puntos suspensivos", "nueva línea" or "salto de línea", "nuevo párrafo", "punto y aparte" (a full stop and a new paragraph), and "pulsa intro" or "pulsa tabulador" at the end. "juan arroba gmail punto com" types juan@gmail.com. The words stay words in an ordinary sentence ("en punto", "punto de vista", "que coma"), "literal coma" types the word "coma", and "la palabra coma" types "la palabra coma".

Said on their own, nearly all the commands above work in Spanish too, with their Labs settings on where English needs them:

| Say | What it does |
|-----|--------------|
| "borra la última palabra" / "borra las últimas tres frases" | Undoes what you dictated |
| "borra todo" | Clears the whole box |
| "corrige la palabra" | Opens Fix a Word |
| "edita eso, hazlo más corto" (voice editing) | Changes what you just dictated |
| "todo en mayúsculas" / "quita las comas" (voice editing) | Done exactly, without the AI |
| "selecciona la última frase" / "ve al final" (Labs) | Selects and moves |
| "abre Firefox" / "cierra la ventana" / "nueva pestaña" (Labs) | Apps, windows and keys |
| "sube el volumen" / "haz una captura de pantalla" (Labs) | Sound and system |
| "haz clic en Guardar" / "cuadrícula del ratón" (Labs) | Clicks by name, and the mouse grid |

The verb comes first, as to a friend ("abre") or as in "abrir". A Spanish command needs an app's whole name, as your menu shows it, its program's name, or what it is ("abre el navegador"); only Chrome, Chromium, Brave, Edge, GIMP, Writer, Calc, Impress, Telegram, VS Code and Zoom go by a short one too, and it's the same in the other languages below. Changing your mind mid-sentence ("no wait") and the tone word ("make that formal") stay English. It was written without a Spanish speaker, so tell us in [Discussion #60](https://github.com/ronb1964/TuxTalk/discussions/60) what sounds wrong.

### In French (a first try)
With **Voice commands in** set to Français (first try): "virgule", "point" (or "point final"), "point-virgule", "deux points", "point d'interrogation", "point d'exclamation", "ouvrez les guillemets" / "fermez les guillemets", "ouvrez la parenthèse" / "fermez la parenthèse", "trait d'union" or "tiret", "points de suspension", "à la ligne" or "retour à la ligne", "nouveau paragraphe", "point à la ligne" (a full stop and a new line), and "appuie sur entrée" or "appuie sur tabulation" at the end. French spacing comes with it: a no-break space before ; : ! and ?, and inside « », but not in a terminal or code editor. English that Whisper hears is read with the English commands. "jean tiret pierre arobase gmail point fr" types jean-pierre@gmail.fr ("tiret bas" is an underscore there), and "3 virgule 5" types 3,5. The words stay words in an ordinary sentence ("un point de vue", "mettre au point", "trois virgule cinq"), "mot virgule" (or "literal virgule") types the word "virgule", and "le mot virgule" types "le mot virgule". Said on their own, nearly all the other commands work in French too, as in the Spanish table above: "efface le dernier mot", "sélectionne la dernière phrase", "ouvre Firefox", "ferme la fenêtre", "nouvel onglet", "monte le son", "clique sur Enregistrer" or "grille de la souris". The words for the marks come from a French speaker's list; the others haven't been checked by one yet, so tell us in [Discussion #75](https://github.com/ronb1964/TuxTalk/discussions/75) what sounds wrong.

### In Italian, Portuguese, Bulgarian and Russian (first tries)
With **Voice commands in** set to one of these, marked (first try), each has its words for the marks, line breaks, Enter and Tab:
- Italian: "virgola", "punto", "punto e virgola", "due punti", "punto interrogativo", "punto esclamativo", "apri virgolette" / "chiudi virgolette", "apri parentesi" / "chiudi parentesi", "trattino", "puntini di sospensione", "a capo" or "nuova riga", "nuovo paragrafo", and "premi invio" or "premi tab" at the end. "mario chiocciola gmail punto it" types mario@gmail.it. On their own: "cancella l'ultima parola", "seleziona l'ultima frase", "apri Firefox", "chiudi la finestra", "nuova scheda", "alza il volume", "clicca su Salva" or "griglia del mouse".
- Brazilian Portuguese: "vírgula", "ponto" (or "ponto final"), "ponto e vírgula", "dois pontos", "ponto de interrogação", "ponto de exclamação", "abre aspas" / "fecha aspas", "abre parênteses" / "fecha parênteses", "hífen", "reticências", "nova linha", "novo parágrafo", "ponto parágrafo", and "aperte enter" or "aperte tab" at the end. "joao arroba uol ponto com ponto br" types joao@uol.com.br. On their own: "apaga a última palavra", "seleciona a última frase", "abra o Firefox", "fecha a janela", "nova aba", "aumenta o volume", "clica em Salvar" or "grade do mouse".
- Bulgarian: "запетая", "точка", "точка и запетая", "двоеточие", "въпросителен знак", "удивителен знак", "отвори кавички" / "затвори кавички", "отвори скоба" / "затвори скоба", "тире" (a dash with a space each side) and "дефис", "многоточие", "нов ред", "нов абзац", and "натисни ентър" or "натисни таб" at the end. "ivan кльомба abv точка bg" types ivan@abv.bg. On their own: "изтрий последната дума", "маркирай последното изречение", "отвори Firefox", "затвори прозореца", "нов раздел", "усили звука", "кликни върху Запази" or "решетка на мишката".
- Russian: "запятая", "точка", "точка с запятой", "двоеточие", "вопросительный знак", "восклицательный знак", "открой кавычки" / "закрой кавычки", "открой скобку" / "закрой скобку", "тире" (a dash with a space each side) and "дефис", "многоточие", "новая строка", "новый абзац", and "нажми ввод" or "нажми таб" at the end. "ivan собака mail точка ru" types ivan@mail.ru. On their own: "удали последнее слово", "выдели последнее предложение", "открой Firefox", "закрой окно", "новая вкладка", "прибавь звук", "кликни на Сохранить" or "сетка мыши".

Each writes its own quotes: „…“ in Bulgarian, «…» in Russian, “…” in Italian and Portuguese. The words stay words in an ordinary sentence ("punto di vista", "às três em ponto", "гледна точка", "точка зрения"), and "3 virgola 5" types 3,5. "literal" before a word types it as a word; "la parola", "a palavra", "думата" or "слово" before it is typed with it. Said on their own, nearly all the other commands work in these too, as in the Spanish table above; changing your mind mid-sentence and the tone word stay English. They were written without a speaker of each, so tell us in [Discussions](https://github.com/ronb1964/TuxTalk/discussions) what sounds wrong.

</details>

<details>
<summary><b>Speech models</b></summary>

Choose the right model for your needs in Preferences → Dictation:

| Model | Size | Speed | Accuracy | Best For |
|-------|------|-------|----------|----------|
| **tiny** | 78 MB | Fastest | Basic | Quick notes |
| **base** | 148 MB | Fast | Good | Casual use |
| **small** | 486 MB | Balanced | Very Good | Any of 99 languages |
| **medium** | 1.5 GB | Slower | Excellent | Professional |
| **large-v3** | 3.1 GB | Slowest | Best | Technical work |
| **Parakeet** | 668 MB | Fast, even without a GPU | Best | **Recommended** for English + 24 European languages |

> **Tip:** First run recommends a setup for your computer and language. **Use Recommended** in Preferences → Dictation, or tray → Performance → **Recommended for this computer**, puts you back on it any time.
> **Parakeet** is the default. It's a different engine that NVIDIA made, and it runs on your processor (or on your graphics card through Vulkan). It doesn't cover Chinese, Japanese, Korean, Arabic and other non-European languages. For those, first run picks Whisper: Small on the processor, or Large-v3 on a graphics card.

</details>

<a name="graphics-cards"></a>
<details>
<summary><b>Graphics cards</b></summary>

A graphics card makes the Whisper models much faster, and with Vulkan it speeds up Parakeet too. There are two ways to use one:

| | Works on | Download | Pick it in |
|---|---|---|---|
| **Vulkan (Light)** | NVIDIA, AMD and Intel | 22 MB | Preferences → Dictation → Change model or device → Device → Vulkan (any GPU) |
| **CUDA (Full)** | NVIDIA only | 585 MB | Preferences → Dictation → Change model or device → Device → CUDA (NVIDIA) |

On an RTX 4070 Super both were equally fast: half a second for 11 seconds of speech with the Large model. First run uses any graphics card through Vulkan. CUDA is set up from Preferences by choosing it as the Device.

Before switching to Vulkan, TuxTalk times your graphics chip against your processor and only switches if the graphics chip is clearly faster. The graphics built into some desktop processors is too small to help, and in that case it tells you and keeps using the processor.

Parakeet doesn't need a graphics card, since it's already fast on the processor. With the device set to Vulkan it runs on the graphics card anyway: on an RTX 4070 Super, a minute of speech took 0.2 seconds instead of 2, with the same accuracy. That needs a second copy of Parakeet in the graphics engine's format (669 MB). If the card can't be used, say because a game is filling its memory, the same copy runs on your processor, the dictation included, and TuxTalk tries the card again by itself. CUDA can't run Parakeet.

With more than one graphics card and Device on CUDA or Vulkan, a **Graphics card** setting shows up under Device, listing each card (on CUDA with how much of its memory is free). Automatic leaves the choice to TuxTalk as before: CUDA takes the card it ranks fastest, Vulkan the first one that isn't built into the processor. The graphics built into a processor isn't listed, since it's no faster than the processor itself. If the card you picked is taken out, TuxTalk goes back to the automatic choice.

</details>

<details>
<summary><b>Settings file</b></summary>

Settings are stored in `~/.config/tuxtalk/config.toml`. To keep a copy, use **Save Backup** in Preferences → System.

```toml
model = "parakeet-v3"     # AI model: parakeet-v3, tiny, base, small, medium, large-v3
device = "cpu"            # "cpu", "vulkan" (any GPU) or "cuda" (NVIDIA)
graphics_card = ""        # With several cards, the one to use by name; "" = automatic
hotkey = "F8"             # Hold-to-talk key (hold to record, release to stop)
toggle_hotkey = "F9"      # Tap-to-toggle key (press once start, press again stop)
# Both hotkeys are always active simultaneously
language_mode = "auto"    # "auto", or "manual" to use the language below
language = ""             # language code for manual mode, e.g. "de"
beeps = true              # Audio feedback sounds
smart_quotes = true       # Use curly quotes " "
auto_space = true         # Auto-space between utterances
auto_period = true        # Add period at end of sentences
no_final_period = false   # Period at the end: Never (leave the last one off)
command_language = "en"   # Voice commands in: "en", "de" for German too, or as first tries
                          # "es", "fr", "it", "pt" (Brazilian), "bg", "ru"
```

</details>

<details>
<summary><b>Troubleshooting</b></summary>

### Text not appearing?
- To keep your dictation off the clipboard entirely, pick **Keystroke Typing
  (No Clipboard)** in Preferences → Text → Fine-tuning → Text Injection.
  A character your keyboard layout can't type (an emoji) then stops that line,
  and the whole dictation is still in **Recent Dictations** in the tray menu.
- With dotool installed, its udev rule (`/usr/lib/udev/rules.d/80-dotool.rules`)
  lets /dev/uinput be written but not read, and TuxTalk needs both. Uninstall
  dotool if you don't use it, or copy that file to `/etc/udev/rules.d/` with sudo,
  change its 0620 to 0660 there, and restart the computer.
- Look in `~/.config/tuxtalk/tuxtalk.log` for "Made TuxTalk's virtual keyboard".
  If it says "Can't make TuxTalk's virtual keyboard" instead, open Preferences →
  System → Show system check and click Fix Typing Permissions
- If some letters go missing on a slow computer, add `key_delay = 6` (or
  higher) to `~/.config/tuxtalk/config.toml` and restart TuxTalk
- "Only part of the dictation was typed": typing stopped partway, most often
  because another window, a question or a password prompt, took the focus.
  The whole dictation is in **Recent Dictations** in the tray menu

### Hotkey not working?
- Another app may be using F8/F9 - try different keys in Preferences
- Ensure TuxTalk service is running (check tray icon)

### No hotkey works at all?
On Wayland a normal program isn't allowed to see keys pressed in other
windows, so TuxTalk needs a little help to notice F8.

- Preferences → System → Show system check → **Fix Typing Permissions**
- On most systems that installs TuxTalk's hotkey helper. It's a small
  background service, and it's the only thing that reads the keyboard. It
  tells TuxTalk about its hotkeys, Right Ctrl or Right Alt going down, and
  Left Ctrl going down and up while Left Ctrl+Space is a dictation key,
  never what you type (with one rare exception, see the next section), and
  no other program you run gets to read your keys.
  No restart needed. Check it with
  `systemctl status tuxtalk-hotkeys`
- On a system without systemd it puts you in the `input` group instead. Then
  restart the computer (logging out often isn't enough) and check with
  `groups`
- System check also names a keyboard TuxTalk isn't allowed to open, like
  the one Steam presses a Steam Deck's back buttons through, and offers the
  hotkey helper where the helper may read it

### Why is there a hotkey helper service?
Older versions put you in the `input` group. That works, but the group lets
every program you run read every key you press, passwords too. The helper
fixes that. It runs as a throwaway system user with no network and no access
to your files, it never reports a letter or a number you type, only F-keys,
Esc, Pause, Scroll Lock, Right Ctrl and Right Alt and shortcuts with Ctrl,
Left Alt or Super, and only to whoever's at the screen.
`systemd-analyze security tuxtalk-hotkeys` rates it 0.6, "SAFE".

A shortcut that isn't an F-key needs Ctrl, Left Alt or Super with it (since
helper 1.17, so a dictation key can be Alt+D; before, two of them), and
while that stays held the helper reports two different keys at most, so a
stuck Ctrl can't turn your typing into "shortcuts". What that costs: a
program you run could ask the helper which shortcuts you press, like Ctrl+C,
but not what you type. There's one exception: if a keyboard option makes Left
Alt, Super or Right Ctrl your AltGr key, for characters like é or €, such a
program could learn which of those characters you typed with it. Right Alt as
AltGr, the usual setup, doesn't count. The check is per user, so two logins
of the same user both count as the person at the screen.

To type, TuxTalk still needs `/dev/uinput`, so whoever's at the screen gets
it, the same rule Steam uses for game controllers. A program can use it to
press keys but not to read them. That's still real power: any program you run
can type into any window, the lock screen included, and so can a Flatpak app
given full device access. It's less than the `input` group gave, which also
let programs read every key.

Some packages give your user access to the keyboard itself. OpenRGB's rule,
for one, does that for every Logitech device. Programs can then read that
keyboard directly, helper or not. Check with
`getfacl /dev/input/event*`: a line naming your user means that device is
open to everything you run.

To take the helper off again:

```bash
sudo systemctl disable --now tuxtalk-hotkeys
```

```bash
sudo rm -r /etc/systemd/system/tuxtalk-hotkeys.service /etc/udev/rules.d/70-tuxtalk-uinput.rules /usr/local/libexec/tuxtalk
```

### Transcription slow?
- Use your graphics card if you have one (see [Graphics cards](#graphics-cards) above)
- Try Parakeet, or a smaller Whisper model (tiny or base)
- Tray menu → Performance → Recommended for this computer

### "Microphone unavailable"?
- Another program has the microphone. Where TuxTalk opens the sound card itself,
  as on Arch, it records your default microphone through PipeWire instead, which
  shares it; a microphone picked in Preferences → Sound that isn't your system's
  default isn't shared, so make it the default and pick System Default there

### Tray icon not visible (GNOME)?
- TuxTalk offers to install its GNOME extension on first run
- Or manually: Preferences → System → Show system check → Install Extension

</details>

---

## License

MIT License. See [LICENSE](LICENSE) for details.

TuxTalk's downloads also include other open-source software, like wl-clipboard, each under its own license. [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) lists them.

<p align="center">
  <a href="https://github.com/ronb1964/TuxTalk/releases/latest">Download</a> &bull;
  <a href="CHANGELOG.md">Changelog</a> &bull;
  <a href="https://github.com/ronb1964/TuxTalk/issues">Report a bug</a> &bull;
  <a href="https://github.com/ronb1964/TuxTalk/discussions">Ideas and questions</a>
</p>
