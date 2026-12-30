# TuxTalk Project Rules for Claude

**The app was renamed from TalkType to TuxTalk in 0.15.0** ("TALKTYPE" is
another company's registered trademark for dictation software). Some names
deliberately stay TalkType because changing them would hurt users:
- the GNOME extension UUID `talktype@ronb1964.github.io` and its schema (a new
  UUID is a new extension: a logout and enabling it again);
- the D-Bus name, path and interface `io.github.ronb1964.TalkType` (an old,
  still-loaded extension calls them until the next logout);
- the runtime lock files (an old TalkType and TuxTalk must never run at once);
- the Vulkan engine's `talktype-whisper-vulkan-*` release files (already published);
- the compatibility copies in every release: `TalkType-vX.X.X-x86_64.AppImage.zsync`
  and `talktype-gnome-extension.zip` (0.14.x installs look for those names).
Old folders, launchers and KDE shortcuts are moved or cleaned on start by
`src/tuxtalk/install/rename_migration.py`.

The project folder has been `/home/ron/Projects/TuxTalk` since 2026-11-01.
`/home/ron/Projects/TalkType` beside it is a link to it, so older sessions,
worktrees and notes that name it still work; don't delete the link.

## WHERE THINGS ARE

- `src/tuxtalk/`: the app, a folder a job (its own README.md maps the folders)
- `src/tuxtalk/help/pages/`: Help's words, a plain text file a page (help/text.py
  fills in the keys and install-specific parts); a new page is a new file.
  `examples.toml` holds Help's "you say → you get" examples, each one run
  through the real text path by tests/help/test_help_examples.py: a new feature
  gets an example there, in the group its page shows. Everything Help shows
  must be findable by its search (Ron, 2026-11-25: "an important feature of
  the entire help menu"): tests/help/test_help_search.py's
  `test_everything_help_shows_can_be_searched_where_it_is` fails for any line it can't
  reach, so text added outside a card needs a search entry with it
- `tests/`: the suite; `tests/vm/` is the VM release harness
- `gnome-extension/`: the GNOME Shell extension
- `packaging/`: deb, rpm, flatpak, licenses, the emoji font script
- `aur/`: the AUR package sources, in git
- `aur-repo-tuxtalk/` and `aur-publish/`: the AUR publishing clones (gitignored)
- `scripts/`: the build, release and check scripts (RELEASE.md runs them);
  `run-dev.sh` stays at the top, since the dev launcher and autostart run it
- `vulkan-engine-patches/`: patches `scripts/build-vulkan-engine.sh` applies
  to whisper.cpp
- `docs/`: the tuxtalk.app website; `docs/superpowers/` holds specs and plans,
  `docs/design/` design notes too long for a docstring,
  `docs/code-health-done.md` the CODE_HEALTH rows already closed, and
  `docs/code-health-details.md` each open row's full words
- `screenshots/`: the README's images
- `CODE_HEALTH.md`, `CHANGELOG.md`, `ROADMAP.md`, `DEV_SETUP.md`
- `CODE_HEALTH_GRADES.md`: each release's code-health grade
- `RELEASE.md`: the release process, Steps 1 to 12
- `RELEASE_CHECKLIST.md`: Ron's checks at Step 8
- `PUBLISHING.md`: Step 12, engine uploads, and public posts

**READ THIS ENTIRE FILE BEFORE DOING ANYTHING. THESE RULES ARE MANDATORY.**
Before any release step (the freeze, the reviews, a version bump, a build,
the VM run, a fresh start, a tag or a release), read RELEASE.md in full too.

---

## NEVER WITHOUT RON'S OK

- Edit files in `.claude/worktrees/`: Ron's dev version runs from the main project.
- Commit with `--no-verify`.
- Raise a number in the code health gate's baseline, or loosen a limit or a
  check ("Exceptions" below).
- Move a CODE_HEALTH row to a later release than it names.
- Ask "Ready to build?" before `./scripts/check-before-build.py X.Y` says
  READY, or run `./scripts/build-release.sh` without asking (RELEASE.md,
  Step 2).
- Create a GitHub release before Ron has tested and approved, or without
  every file Step 11 lists.
- Push to GitHub, or post or send anything public (PUBLISHING.md).
- Restart TuxTalk, dev or AppImage, while Ron may be using it: if the newest
  line of `~/.config/tuxtalk-dev/tuxtalk.log` (the AppImage's:
  `~/.config/tuxtalk/tuxtalk.log`) is under five minutes old, wait until
  he's idle.
- Set GDK_BACKEND globally, or damage `.venv/`, `src/tuxtalk/`, the dev
  launcher or Ron's config files ("RON'S DAILY SETUP").

## DESTRUCTIVE COMMANDS — ALWAYS ASK FIRST

**BEFORE running ANY of these, ASK and WAIT for permission:**
- `./fresh-start-dev.sh` — Deletes all dev config, data, models
- `./scripts/fresh-start-for-testing.sh` — Deletes AppImage config/data
- Any `rm -rf` commands
- `gsettings set` — Modifying GNOME settings
- Any script that deletes user files, configs, or data

**Format:** "I need to run [COMMAND] which will [EXPLAIN WHAT IT DELETES]. Is that okay?"

**Exception:** Ron explicitly requested it in his current message.

**PRESERVE USER DATA ABOVE ALL ELSE.**

---

## CODE A HUMAN REVIEWER WOULD RESPECT — EVERY CHANGE

TuxTalk is written by Claude and says so publicly. Ron's standard (2026-10-18):
an experienced developer who opens any file should be impressed, not shaking
their head at "more AI slop". Working code is not enough. Before every commit,
check the change against this list:

- **No dead code.** Delete unused functions, imports, branches, settings and
  files in the same change that made them unused. Never leave code commented
  out "just in case"; git keeps history.
- **No duplicates.** Search for an existing helper before writing one. Two
  functions doing the same job is the clearest sign nobody read the codebase.
  A module for another desktop or backend never starts as a copy of its
  sibling's: what they share is written once, and each keeps only what
  differs. The gate counts functions in different files that are 85% alike.
- **Small files and functions.** A module does one job, and a function one
  thing. New code stays within 1,500 lines a file, 100 lines and 15
  decision points a function; old code over that only shrinks (the gate in
  RELEASE.md, Step 1b, measures it). Past 1,400 lines a file is split
  before new code goes in, never squeezed to fit. A diff can't show this,
  since it shows the lines added and never how long the file has grown:
  the 2026-10-12 audit noted three huge files, and by 0.18 app.py was
  5,900 lines and prefs.py 7,100.
- **Folders for groups.** Modules about one thing (the hotkeys, window
  control, Preferences) live in a folder of src/tuxtalk named for the job,
  one level deep, their tests in the matching folder under tests/
  (src/tuxtalk/README.md maps them). A new module goes in its group's
  folder, or starts one when eight or so share a job no folder has. Only
  the programs started by name and the base every folder uses stay at the
  top.
- **Imports at the top, state in objects.** An import inside a function (one
  loaded only when needed, or one that breaks a cycle) says why on its
  line. No new `global` statements: keep state in an object, or pass it.
  An import cycle is untangled, not hidden inside a function. The gate
  counts all three over src/tuxtalk, and each total may only go down.
- **Comments say why, not what.** No comment that restates the next line. Do
  explain the non-obvious: the desktop quirk, the bug it prevents, the issue
  number. Keep comments true when the code changes. Every module, and every
  function or class of 15 lines or more, has a docstring saying what it's
  for (more than its name says: never filler). A
  comment gives the reason, not the story: no names or dates in code ("Ron,
  2026-10-18: …"); who asked and when go in the commit message. Write for
  a programmer: a docstring is a few lines on what the code does and why
  (at most 12 for a function, 30 for a module). A longer design story goes
  in `docs/design/`, and the docstring names it.
- **No speculative structure.** No classes, options, layers or parameters for
  a future that isn't here. The simplest code that handles the real cases.
- **Fit the file.** Match the surrounding names, style and idioms. A change
  should look like the rest of the file was written by the same person.
  A file in an older style (a shebang line on a module, `Args:` and
  `Returns:` docstrings, a logger set up its own way) is brought up to the
  current style in a commit of its own before the change.
- **Tests that test something.** Each test pins a behaviour a user would
  notice, named in plain words. No tests that only re-run the code's own
  logic, and no mocking so heavy the test can't fail.
- **No AI tells in code or commits.** No emoji in comments, log messages or
  commit messages (icons in the app's own screens are a design choice), no
  "This function does X" docstrings that add nothing, no "Enhanced"/"Robust"/
  "Comprehensive" wording, no apologetic or chatty comments.
- **Errors handled where they can happen, not everywhere.** No blanket
  try/except that hides bugs; a caught error is logged with what went wrong.
  Catch the errors that can happen there, by name: the gate counts every
  catch-all (`except Exception`), and the total may only go down.
- **Every change updates what users read in the same commit**: Help
  (`src/tuxtalk/help/pages/*.txt`, a file a page), the Voice Commands list
  (`commands/reference.py`, in English and German), tooltips, the README, the website (`docs/*.html`)
  and CHANGELOG's [Unreleased]. The commit message names them in a line
  `Docs: CHANGELOG.md, writing.txt, ...`, or says `Docs: none, <why>` for
  a change no user can notice. `.githooks/docs_in_commit.py` refuses the
  commit otherwise, and checks the files named are really in it. It runs
  on every commit from this clone and its worktrees (`git config
  core.hooksPath .githooks`). Never commit with `--no-verify` without
  Ron's OK. Ron, 2026-11-25, the fourth time he asked: "You need to ensure
  this never happens again." 0.23 needed a rebuild for 12 stale texts; 0.25
  shipped 20 Voice Commands rows with no German; 0.26's tone word and new
  model were committed with the About window, Help and README out of date.
- **Short bookkeeping.** A CHANGELOG entry is one to three sentences on what
  the user notices; the how goes in the commit. A CODE_HEALTH row is a line
  or two (RELEASE.md, Step 1b, 4).
- **Small, focused commits** with a message that says what changed for the
  user and why. A feature lands as a series of commits, each a step that
  passes the tests, none over about 20 files. A commit that only moves
  files may pass that, marked with a line `Moves-only: yes`:
  `.githooks/commit_size.py` warns past 20 files and checks that a marked
  commit holds nothing but the moves and the lines naming the moved files.
- **No models in git.** A speech, wake-word or AI model is never committed:
  it downloads on first use, as the speech models do. Git keeps every
  version of every file forever, so one model in the history makes every
  clone bigger for good. Other binaries (the website's videos, the README's
  images) are kept as small as they can be.

**Exceptions.** If a change can't meet this (a rushed hotfix, say), it needs
Ron's OK first, the shortfall goes in `CODE_HEALTH.md` with the release that
fixes it, and the commit message says so. The same goes for raising a number
in the gate's baseline or loosening a limit.

## FIX THE WHOLE PROBLEM — EVERY REPORTED BUG

Before fixing a reported bug, list every situation it could also happen in,
and try each one: a whole dictation, a phrase after a pause, a second
dictation, a correction, a voice edit; one language, several, or Detect
automatically; an app that says what's around the cursor and one that
doesn't; each desktop. Each situation gets a test, or Ron is told it isn't
covered and why. If the same complaint comes back, start over from the list.
Don't add another exception.

## THE REVIEW PROMPT

Both reviewers get this, word for word, plus what to review and the files:

> You are reviewing TuxTalk as a senior Python developer deciding whether this
> code is something its authors could be proud of. Read every file the change
> touches in full, not only the changed lines. Read CLAUDE.md's "CODE A HUMAN
> REVIEWER WOULD RESPECT" first and hold the code to it. Report, each with
> file:line, a concrete failing scenario or the exact problem, and the
> smallest fix: (1) bugs and regressions, including desktop- and
> distro-specific ones; (2) design: a module doing more than one job, a
> function doing more than one thing, logic in the wrong layer, state shared
> where it needn't be; (3) duplicates, here or anywhere else in src/, and a
> module that copies a sibling's code; (4) dead code, unused parameters,
> speculative options; (5) error handling: an
> error caught where it can't happen, or swallowed without a log; (6)
> comments: missing where the code isn't obvious, restating the code, out of
> date, telling history instead of the reason; (7) names that mislead; (8)
> tests that can't fail or don't pin what a user would notice; (9) security
> and privacy, wherever the code runs with rights the user lacks (the
> hotkey helper, which reads every keyboard), runs a
> program, downloads or unpacks a file, checks an update, listens on D-Bus or
> a socket, writes a file other users could read, or could log dictated text
> or audio; (10) threads: GTK touched only from its main thread, shared state
> guarded; (11) in windows, keyboard-only use, focus order and labels a
> screen reader can read; (12) settings and desktops in combination: for each
> rule that protects one group (German nouns keep their capitals, say), name
> who it makes things worse for and in what setup (English written with German
> also ticked), and check the code on the setups users have, not only the
> default (several languages, digits on, Caps Lock on, the GNOME extension
> off, KDE, GNOME, X11, Sway, Hyprland, COSMIC). For each
> touched file give its length and its three longest functions. Verify each
> claim before reporting it (grep before calling something unused). Rank by
> harm to users first (lost text, a crash, a security or privacy hole), then
> by what an experienced developer opening the file would notice. Say
> plainly when a category is clean. Read-only: no edits.

---

## PUBLISHING: ENGINE UPLOADS AND PUBLIC POSTS

Before uploading Parakeet or Vulkan engine files, telling people about a
release, or posting anywhere public, read PUBLISHING.md first. It holds Step 12
(Tell People), how the Parakeet Ultra and Vulkan engine files are hosted and
updated, and how to say how TuxTalk is made.

---

## TYPING — TUXTALK'S OWN VIRTUAL KEYBOARD

Since 0.18 every key TuxTalk presses (typed text, Enter, Ctrl+V, backspaces,
select and move) goes through one uinput keyboard the dictation service makes
when it starts (`src/tuxtalk/output/virtual_keyboard.py`). There is no
ydotool or ydotoold any more; `output/keyboard_layout.py` works out the keys
for the active layout, US included. TuxTalk's hotkey reader and the installed hotkey helper
skip it by its name (`virtual_keyboard.NAME`, the helper's
`OWN_KEYBOARD_NAME`), so neither grabs or listens to it; since 1.13 they read
keyboards shaped like a pointer too (Logitech's, issue #26). Access to
/dev/uinput comes from the hotkey helper's udev rule
(`hotkeys/secure_input.py`) or the older input-group rule.

Timing (`settings_schema.KEY_DELAY_MS`, setting `key_delay`, default 2 ms after each key
event) was measured in the VMs: 1 ms is clean in every app class tested, 0 ms
overflows the kernel's buffer, and the delay also sets how long a frozen
desktop survives (about 64 key events' worth). LibreOffice gets at least
6 ms (`keyboard_output.LIBREOFFICE_KEY_DELAY_MS`, issue #57): it reorders
keys that arrive faster than it handles them on a slow computer. Never lower it without the
same VM measurements (`kbbench`, notes in Obsidian "TalkType/2026-10-20 - own
virtual keyboard"). Tests get a recording keyboard from `tests/conftest.py`;
never make a real one in a test, it types into Ron's focused window.

---

## EMOJI — TUXTALK CARRIES ITS OWN

Every emoji TuxTalk's windows show comes from its own small font,
`src/tuxtalk/fonts/tuxtalk-emoji.ttf` (Google's Noto Color Emoji cut down to
what TuxTalk uses), loaded in every process by `prepare_windows()` in
`ui/style.py`.
Without it, a computer with no emoji font showed boxes with the character's
code in them (issue #19, Mint).

**Adding or removing an emoji anywhere in `src/tuxtalk`: run
`python3 packaging/build-emoji-font.py` and commit the font and its `.txt`
list with the change.** `tests/ui/test_emoji_font.py` fails until you do, here
and on GitHub. A plain text symbol that every font has (like ✓ or →) goes in
the script's `TEXT_SYMBOLS` instead. Ron asked (2026-10-22) that this never
slip: a missing emoji is a box on someone's screen.

---

## VULKAN GRAPHICS ENGINE

Built and hosted separately, not part of the AppImage. How to update and
upload it (and the `ENGINE_*` values in `engines/whisper_vulkan.py`) is in PUBLISHING.md.

---

## RON'S DAILY SETUP — DO NOT CHANGE

**Ron uses the DEVELOPMENT VERSION day-to-day, NOT the AppImage.**

### Development Version:
- **Desktop launcher**: "TuxTalk (Dev)" in `~/.local/share/applications/tuxtalk-dev.desktop`
- **Autostart**: Launches the dev version, NOT the AppImage
- **DEV_MODE=1**: Shows BOTH tray icons (GTK tray + GNOME extension)
- **Source code**: `/home/ron/Projects/TuxTalk/src/tuxtalk/`

### Autostart Configuration:
```
Exec=/home/ron/Projects/TuxTalk/run-dev.sh
```

### NEVER set GDK_BACKEND when launching the tray

Do not add `GDK_BACKEND=x11` to the launcher, the autostart file, `run-dev.sh`,
the AppImage's AppRun, or a test command — it was there for years and had to be
removed in v0.6.0.

Under XWayland a GTK3 combo popup does not stay open on a plain click; it only
responds to press-drag-release. That made **every dropdown in the app unusable**,
including the model picker on the first-run setup screen.

The recording indicator genuinely does need XWayland (`gtk_window_move()` is
honoured there and ignored on native Wayland, which centres the window). The
tray therefore sets it for the dictation service **alone**, in `tray/service.py`'s
`_launch_service()`. `tests/test_gdk_backend_scope.py` fails if it is ever set
globally again.

### AppImage is ONLY for:
- Testing before release
- Distribution to other users
- NEVER for Ron's daily use

### NEVER damage or delete:
- The `.venv/` directory
- The `src/tuxtalk/` directory
- The development desktop launcher
- Ron's config files without explicit permission

---

## GTK TRAY AND GNOME EXTENSION — KEEP IN SYNC

TuxTalk has TWO user interfaces that must stay synchronized:

1. **GTK Tray Icon** (`src/tuxtalk/tray/`, its menu in `tray/menu.py`) — For all Linux desktops
2. **GNOME Shell Extension** (`gnome-extension/talktype@ronb1964.github.io/extension.js`) — For GNOME users

**When adding/modifying menu items or features:**
- Add to BOTH the GTK tray menu AND the GNOME extension menu
- Keep menu order identical between both
- If adding a D-Bus method, update:
  1. `src/tuxtalk/tray/dbus_service.py` — Add the D-Bus method
  2. `src/tuxtalk/tray/dbus_app.py` — Add method to `TrayAppInstance` class
  3. `gnome-extension/.../extension.js` — Add to D-Bus interface AND menu

**Menu order (must match in both):**
```
Dictation on/off (toggle)
Pause Wake Word              (only while the wake word is on)
Recent Dictations ▸
Fix a Word...
Transcribe a File...
─────────────────────
[model] on [where it runs]   (one read-only line)
Performance ▸
─────────────────────
Preferences...
Voice Commands...
Your Stats...
Help...
About TuxTalk...
Check for Updates...
Restart Service
─────────────────────
Quit TuxTalk
```

---

## WORKING STYLE

Explain what code does in plain language. Always:
- Provide exact copy/paste commands (include `cd` commands)
- Be direct and honest
- Never assume the reader will debug code themselves

---

## EVERY DESKTOP, NAMED BEFORE BUILDING

Ron, 2026-12-10, after Hyprland window commands turned out missing (#60) and
fitting failed on GNOME without the extension and with German ticked (#66):
"should we be building with the other window managers in mind?" Yes. Before
a feature is built, its plan says what it does on KDE, GNOME (with and without
the TuxTalk extension), X11 desktops (Cinnamon, Xfce, MATE), Sway, Hyprland
and COSMIC: built for each, or Help says plainly where it doesn't work and
what to use instead. The VM runs (Step 4b) cover each desktop TuxTalk claims;
a claim with no VM behind it isn't made. Smaller window managers (niri,
river, labwc) aren't claimed unless asked for.

## KEEP IT SIMPLE — EVERY NEW FEATURE

Ron's worry (2026-10-18): features piling up into a steep learning curve. The
default experience is three steps, hold F8, talk, let go, and nothing a new
user sees may make it look harder. The 0.16 simplicity review cut what
Preferences shows from 51 settings to about 26; keep it there:

- **No visible setting unless the feature can't work without one.** Prefer
  behaviour that adapts by itself: no automatic Enter in text editors, plain
  text in terminals, Power Saving on only with a battery.
- **A niche setting goes in a closed fold** (Preferences → Advanced →
  Fine-tuning, General → More shortcuts), never in the main flow.
- **Every fold is a button, never GTK's small expander arrow** (Ron,
  2026-10-18: the arrow is too easy to miss). A real button that names what
  it opens ("Show more shortcuts", "Adjust Settings"), turning into "Hide …"
  when open, with a short dim summary beside it of what's inside or how it's
  set, and the settings sliding open right below. Build it with
  `Fold` in `ui/style.py` (Preferences: `fold()` in `prefs/tab.py`), never
  by hand; `tests/ui/test_fold.py` fails on any Gtk.Expander. This holds for every new fold, in Preferences and
  in any other window.
- **An experiment goes in TuxTalk Labs**, off, until it's earned a place.
- **Several controls that answer one question become one dropdown** over the
  existing settings (the language, other sound and numbers dropdowns), so old
  configs and backups keep their meaning.
- **Status shows only when it needs action** (System check opens itself on a
  problem).
- **Help is by situation** (Start Here, Chatting, Writing, Terminals,
  Hands-free, Mistakes, Problems): a new feature goes where people would
  use it, and Help names keys from the settings, never hard-coded F8.

## SAYING HOW TUXTALK IS MADE

Where and how to say it: PUBLISHING.md.
