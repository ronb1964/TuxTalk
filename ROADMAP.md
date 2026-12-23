# TuxTalk Roadmap

Things I'd like to add or fix, roughly grouped. Nothing here has a date on it. What's already shipped is in the [CHANGELOG](CHANGELOG.md), so this list only holds what's still open.

`[ ]` not started, `[~]` partly done (the note says what's left).

## Coming next

From 0.25 on, each release gets one bigger feature, plus fixes and a few small things. This is the order I'm planning, and it can still change:

German voice commands came in 0.25, the AI styles (the tone word) in 0.26, learning from your corrections with Spanish voice commands in 0.27, and clicking what you see by its name ("click Save", in TuxTalk Labs) in 0.28. 0.29 went to the basics: faster speech on the processor, fewer lost endings, window commands on more desktops, TuxTalk's windows and Help in French, German and Spanish, and French voice commands as a first try. 0.30 brought three dots on the indicator while the AI works, and TuxTalk in Italian, Portuguese, Bulgarian and Russian with their voice commands as a first try. Next:

1. Lists and paragraphs, in TuxTalk Labs: count your points and they come out as a numbered list, and a long dictation gets paragraphs, never in a terminal ([#73](https://github.com/ronb1964/TuxTalk/discussions/73)). It's built, and waits for 0.31 to get more use before it ships.
2. A history you can search, kept on disk, only if you turn it on.
3. Live text out of TuxTalk Labs.

Later: wake words. Say "Hey TuxTalk" (or "Okay Tux") and dictation starts with no key, with TuxTalk's own sound and background noise kept out (see Dictation). It's mostly built and worked well in testing, but it waited so 0.29 could go to the basics first.

Small ones that can ride along with any release: translating what you say into English, and help for quiet or whispered speech.

## Road to 1.0

1.0 means TuxTalk does its main job reliably and won't change under you in
big ways. Roughly in order:

- [x] 0.19, a clean-up release: smaller files, code that's easy to read and
  tested, and the build tools pinned so a release can't change by itself.
- [ ] Decide which TuxTalk Labs features graduate and which stay experimental.
- [ ] Dictation works reliably on the desktops it claims: KDE, GNOME,
  Cinnamon, XFCE, COSMIC, Sway and Hyprland, on Wayland and X11.
- [ ] No big changes left that would disrupt people, like settings that need
  moving or features that work a different way.
- [ ] A release or two in a row with no serious bug reports.
- [ ] Help, the README and the common questions all match what the app does.
- [ ] A new demo video and walkthrough to go out with the 1.0 release.
- [x] 0.30, a second clean-up: the app's files sorted into folders by what
  they do, the files that all import each other untangled, and the tests
  grouped the same way.
- [ ] Once the code gets an A in its own review, ask an experienced developer
  who uses TuxTalk to look it over and tell me honestly what they think.

## Dictation

- [ ] Importable packs of snippets, like a "Linux developer" pack that turns "why do tool" into ydotool and "dee bus" into D-Bus, so people don't have to build their list from scratch. Could grow into a library people send in by pull request.
- [~] Per-app profiles, picked by the window you're typing into: the tone word applied by itself (casual in a chat app, a proper email in a mail app, plain in a terminal), plus cleanup on or off, paste mode, maybe a different model. Changeable or off per app. Window class only. TuxTalk won't read the screen or take screenshots. Started: terminals get no capital or closing period, and code editors no closing period. Full profiles aren't done.
- [~] "Try that again": TuxTalk keeps the sound of the last dictation in memory for a minute or two, and "try that again" hears it again with the bigger model (Whisper Large when you dictate with Parakeet), replacing what it typed. Since 0.29, a dictation the speech engine fails on is kept and heard again once it's back, its words put in Recent Dictations (never typed by themselves, since the window may be gone). Still to add: "try that again" itself.
- [ ] Hooks for developers: a setting that hands each dictation to a program of your choice instead of typing it, a prompt mode for terminals running AI coding tools (full sentences with punctuation, then Enter), and, with history on, a way for an AI assistant to read your recent dictations if you allow it. Start, stop and toggle are already on the command line.
- [ ] Language quick switch in the tray menu. The setting exists, but only in Preferences.
- [ ] Ignore background noise that gets transcribed as a word or two (a confidence threshold).
- [ ] Spoken templates, like "compose email" putting in an email layout.
- [ ] "Make this bold" and the other formatting commands in plain text boxes too, as Markdown (`**word**` in a GitHub comment or a text editor). Today they press the app's own Ctrl+B, which only word processors have ([#52](https://github.com/ronb1964/TuxTalk/discussions/52)).
- [ ] Keep both AI models on disk and switch between them, so trying the bigger one doesn't mean deleting the smaller one first ([#52](https://github.com/ronb1964/TuxTalk/discussions/52)), and delete either one, or both, from Preferences to free the space, with each one's size shown. Today turning the AI off leaves it on disk, and only Uninstall removes it.

- [~] Voice commands in other languages ([#45](https://github.com/ronb1964/TuxTalk/discussions/45), [#46](https://github.com/ronb1964/TuxTalk/discussions/46)). German came in 0.25, with the command language as its own setting. Spanish came in 0.27 as a first try, written without a Spanish speaker yet; Discussion #60 asks for one to check the words. French came in 0.29 as a first try, next to TuxTalk's windows in French ([#75](https://github.com/ronb1964/TuxTalk/discussions/75)), and Italian, Brazilian Portuguese, Bulgarian and Russian in 0.30, the same way.
- [ ] Start and stop dictation with spoken words ("wake up", "go to sleep"), for people who can't press a key ([#45](https://github.com/ronb1964/TuxTalk/discussions/45)). The microphone would stay on, all on your own computer, so it has to never wake up from a TV or other voices and never miss you in noise. Off unless you turn it on, in TuxTalk Labs first.

## Audio

- [ ] A choice of beep sounds, a volume control for them, or your own sound files.
- [ ] Warn when the room is too noisy to dictate well.
- [ ] Pick the best microphone automatically, and switch microphones from the tray.
- [ ] With "Turn other sounds down while dictating" on, a second choice: also mute your microphone for other apps while you dictate, so a Zoom or Discord call doesn't hear you. Off by default. Left off, you mute yourself in the call app. It has to be just as careful as the volume feature that a call is never left muted.
- [~] Live audio level in the GNOME panel. The recording indicator and the Preferences mic test have one, the panel icon doesn't.

## Look and feel

- [~] One spacing pass over every window, so they all feel alike. Andy found Preferences roomy ([#71](https://github.com/ronb1964/TuxTalk/issues/71), the Dictation tab). Preferences, Help and Voice Commands got it in 0.30; first run, Your Stats, Recent Dictations, Fix a Word and the smaller windows are still to do.
- [ ] A custom symbolic icon for the tray and panel.
- [ ] Native Wayland positioning for the recording indicator (gtk-layer-shell). Today it uses XWayland to place itself.
- [~] Voice Commands reference (Ctrl+Alt+V) with a way to try a command and see what it types. The reference is done, the try-it part isn't.

## Safety and context

- [ ] A tray item to pause dictation for a while without stopping the service.
- [ ] Only listen on certain workspaces.

## GNOME extension

- [ ] Native toggle in GNOME's Quick Settings.
- [ ] Search from the Activities overview.
- [ ] Publish the extension on extensions.gnome.org. Right now TuxTalk installs it on first run.
- [~] Put the recording indicator where you're typing. It already shows in the window you're dictating into (on by default). Following the text cursor itself would need help from each app, and most don't offer it.

## First run

- [~] A short practice at the end of setup, and any time from Help. Show me tours came in 0.29 (first dictation, hands-free, editing by voice, each with a practice box). Still to add: "three, no wait, four" and fixing a word. It doubles as the check that text really lands in another window (there's a hotkey test, not a typing one). Skippable, never shown twice.
- [ ] A short summary of the computer at setup: graphics card, processor, memory, free space, and what's recommended for it. TuxTalk shares the computer with a browser and everything else, so a recommendation always leaves room to spare.
- [~] Check free space and memory before the big downloads, and say plainly what won't fit and why. Free space is checked before every download since 0.27; memory isn't checked before a download yet.
- [ ] A "What this computer can do" place in Preferences: each optional feature shows it fits, or why not, with a hint like "with 8 GB of memory you could use the AI".
- [ ] A plain warning, once, when the computer's memory is nearly full while you dictate.
- [ ] Published system requirements, measured on a small computer: one for plain dictation and one for the AI features.

## Hands-free use

For people who can't use their hands or would rather not. Someone helps set it up once, and after that nothing should need a click. Clicking by name came first, in 0.28; nothing else here is promised yet.

- [ ] One choice of how you'll use your computer (keyboard and mouse, mostly voice, voice only) that turns the right things on together, instead of a dozen settings.
- [~] Click by saying what's on the button ("click Save"), and "show numbers" to put a number on every button and link when a name isn't enough. The mouse grid stays for things that aren't buttons. In TuxTalk Labs since 0.28; it comes out of Labs once people have tried it.
- [ ] Voice shortcuts: one phrase that does several steps, built in Preferences from plain steps (open an app, type text, press keys, wait, run a command), like "send it" for Ctrl+Enter or "start my day" opening mail and the calendar. Snippets today only type text.
- [ ] Scrolling that keeps going until you say stop, in the window you're working in.
- [ ] Answer every TuxTalk question by voice ("yes", "not now"), with the buttons still there, no time limit, and nothing done if nobody answers.
- [ ] TuxTalk saying its messages and questions out loud, and "read that back" for your last dictation or the selected text, in a natural voice that runs well on older computers too. Not a screen reader: Orca does that.

## Packaging

- [~] Flatpak, on hold until more people ask for it (vote in [Discussion #6](https://github.com/ronb1964/TuxTalk/discussions/6)). The AppImage already runs on the immutable distros a Flatpak would mostly be for. The manifest is in `packaging/flatpak/` and was updated for the rename, but it hasn't been built since, and nothing is published. Typing inside the Flatpak still only handles plain English letters, so that gets fixed first. Flathub doesn't take apps written with AI, so it would be a `.flatpak` file or a self-hosted Flatpak repo.
- [ ] macOS or Windows. Big jobs, since the hotkeys, typing and tray are all Linux-specific today.

## Decided against

- The Snap Store. It won't connect the keyboard permission TuxTalk types with by itself, so everyone would have to type a command after installing before dictation worked. The AppImage works after setup with no commands. Same for a Fedora COPR build for now: the AppImage bundles libraries Fedora's rules don't allow, and a clean build is days of work. Since 0.28 the .rpm is signed, and TuxTalk has its own dnf repository instead.

## Known limitations

These are accepted for now rather than bugs waiting on a fix.

- After "undo that", carrying on the sentence lowercases its first letter. In English a name keeps its capital ("Ron" stays "Ron"), and "I" and acronyms like NASA are handled. Dictating without English, TuxTalk can't tell a name from an ordinary word, so a name there can lose its capital (German nouns keep theirs either way).
