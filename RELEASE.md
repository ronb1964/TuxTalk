# Releasing TuxTalk

The release process, moved out of CLAUDE.md so the rules every change follows
come first there; those rules hold here too. Read this whole file before any
release step: the freeze, the reviews, the version bump, a build, the VM run,
a fresh start, a tag or a release.

**You MUST follow this exact sequence. No skipping steps. No exceptions.**

## The release rhythm: build, freeze, then only small fixes
Ron, 2026-12-12: there is no release schedule, so a known bug is never left
for the next release just to ship sooner. What keeps the full battery (Steps
1b to 4b) from running again and again is the order of the work:
1. **Building.** Fix and add freely. Each fix gets its own targeted test at
   once (the suite's test for it, and in dev where it shows). Once each
   release, early on, check that Codex is current, since it does half of
   every review (Ron, 2026-12-15: "it's always best to run the latest
   version"): `codex --version` against the newest codex-cli release, and
   the `model` in `~/.codex/config.toml` against the model OpenAI
   recommends for code review, both looked up on the web that day. If
   either is behind, ask Ron on a decision card before updating. After an
   update, a `codex app-server` still running from before it is the old
   version: restart it, or the reviews go on using the old one.
2. **Freeze.** Before the freeze, gather every known item meant for this
   release: CODE_HEALTH rows "open, X.Y", the issues and Discussions read
   for new reports, and each report's every point (ask Ron about any point
   with no release set). Then Ron says the release is ready: nothing new
   goes in, and the full battery runs once.
3. **After the freeze.** A tiny, contained fix (one function, no shared
   path such as delivery, the hotkey loop or the engine) gets its own test,
   both reviews of its touched files read in full and the text check of its words (Step 1b/1c,
   which the gate needs), a rebuild, and a short VM smoke run (one VM per
   package kind: the app starts and dictates) instead of all twelve. A fix in
   a core part runs everything again. A new, non-urgent report that comes
   in after the freeze goes to the next release, as it came in after the
   freeze, never to save time; Ron hears of it, and may still pull it in.
4. **Our miss.** An item that was known before the freeze and should have
   gone in, but was skipped on our side, goes into this release with the
   whole battery again (Ron, 2026-12-12: "if they should be in this
   release, then let's put them in"). 0.28's two #68 points (row 175 b, c)
   were the first.

**New features stop before the reviews.** A new feature is in a release only
if Ron has used it in his daily version for at least three days before the
freeze. The final reviews start after that. A feature that isn't ready waits
for the next release, and Claude doesn't offer to add one once the reviews
are close.

**Slow down, and let users try it first.** Leave at least two weeks between
releases, except for an urgent fix. About a week before a release, offer a
test build to the users who have said they'll test, once Ron OKs the post.
What they find is fixed before the release. The test build carries a test
version, `X.Y.0b1` in both `pyproject.toml` and `src/tuxtalk/__init__.py` for
that build only (never committed), so the updater offers its testers the
release itself. It's the AppImage alone: apt and dnf would sort a .deb or
.rpm of 0.30.0b1 after 0.30.0. It goes up as a GitHub **pre-release** tagged
`vX.Y.0b1`, so it never becomes "latest" and About finds its notes.

## Step 1: Code Changes
- Make and test code changes in `/home/ron/Projects/TuxTalk/src/`
- NEVER edit files in `.claude/worktrees/` — Ron's dev version runs from the main project
- Every change meets CLAUDE.md's "CODE A HUMAN REVIEWER WOULD RESPECT",
  which includes updating what users read in the same commit, named in its
  `Docs:` line. Step 1c still reads everything in full before a build.

## Step 1b: The Code Health Gate, Two Reviews, Then Fix
Ron, 2026-10-23: "When I asked that our app be something a human coder would
be proud of, I meant it." What went wrong before: reviews read only the diff,
so nobody saw app.py reach 5,900 lines; the checklist had no size rule; and an
audit's findings ("three huge files", "restructure after 0.15.0") stayed lines
in a report while three releases went out. This procedure closes each gap.

1. **The machine gate** (`tests/test_code_health.py`, part of the test suite
   here and in CI, so it can't be skipped). It measures all of src/tuxtalk,
   subfolders included: file length, each function's length and decision
   points, broad excepts that neither log (at info or above) nor raise,
   modules without a docstring and functions or classes of 15+ lines
   without one, comments with names or dates, lines over 100, and test
   files' length. Past 1,400 lines a file is split before it grows
   (`hotkeys/hotkey_helper.py`, installed on its own, has its own limit). It also
   counts, over all of src/tuxtalk, catch-all excepts, `global` statements,
   imports inside functions with no reason on their line, function
   docstrings over 12 lines and module docstrings over 30, near copies
   (functions in different files 85% alike) and modules caught in import
   cycles: each total may only go down. New code meets the limits. What
   was over them is listed finding by finding in
   `tests/code_health_baseline.json` and may only go down (a ratchet); code
   moved to another file keeps its entry. After an improvement, lower the
   baseline with the command in the test file's docstring; the suite fails
   until that's done. Raising a number, or loosening a limit or a check,
   needs Ron's OK first (CLAUDE.md, "Exceptions").
2. **Two reviews of every file the change touches, read in full.** Claude and
   Codex (the codex-direct agent), each independently and read-only: before a
   release, everything since the last release tag; before a merge, the whole
   branch. Start from the complete list of changed files, tests, scripts, CI
   and docs included, and untracked ones too:
   `git diff --name-only vX.Y.Z; git status --short`. Each reviewer gets the
   prompt under "THE REVIEW PROMPT" word for word.
3. **Verify, fix, verify the fix.** Check each finding yourself before
   acting on it. Fix what's real in the same round, with a test that fails
   without the fix where it's behaviour. Run the gate and the suite again,
   and have the reviewer who found a high or medium finding check its fix.
   Then record the commit the reviews cover in CODE_HEALTH.md's "Release
   X.Y checked through: reviews <hash>, texts <hash>" line, which the
   pre-build gate (Step 2) reads; a change made after it is reviewed too.
   **Two tries, then a simpler plan.** When a second check finds a new
   problem in a part the last round just fixed, stop patching it. Make it
   simpler, type the words exactly as said, or leave that part out of this
   release. Ask Ron on a card if he would notice the difference. Any rule
   that guesses what someone meant leaves the words as said when it isn't
   sure.
4. **What can't be fixed now goes in `CODE_HEALTH.md`** (the open list in the
   repository: finding, severity, the release it lands in, status, and the
   commit that closed it), and Ron hears about it. Never only a line in a
   report, and never only in memory. A row is a line or two: what's wrong,
   the fix, the release; the reasoning goes in the commit or `docs/design/`.
   The release is a promise: moving a row to a later one needs Ron's OK on
   a decision card, and the pre-build gate (Step 2) fails while any row is
   still open for this release or one already out.
5. **Every release pays some down:** it closes at least one `CODE_HEALTH.md`
   task or takes at least one file or function off the baseline. Raise it
   yourself if a release is about to go out without that; skipping needs
   Ron's OK.
6. **Once a month, a full sweep** of the whole codebase, not a diff: the
   gate's numbers, `ruff check --select B,SIM,C90,ERA src/tuxtalk`, vulture
   (dead code), pylint's duplicate-code check, and both reviewers on the
   largest and the worst-graded files. Raise it yourself when the date in
   `CODE_HEALTH.md` is 30 days old. Its findings go into `CODE_HEALTH.md`
   ranked, and Ron gets them in plain words.
7. **Every release, a graded review**, near the freeze, of the whole
   codebase as an experienced developer opening it would see it: the gate's
   numbers and totals and how they moved since the last release, the
   sweep's tools (6), the largest files, the import tangles, the files that
   look like another author wrote them. It ends in a letter grade with the
   reasons and the worst areas, written up in Obsidian, and a line in
   `CODE_HEALTH_GRADES.md`, which the pre-build gate checks for. Findings
   go in `CODE_HEALTH.md` as rows. A grade lower than the last one says
   what slipped. It counts as that month's sweep.
8. **Every release, a new-developer test.** A fresh subagent that has never
   seen the code or this work gets the repository and a small, real task
   (find where something is handled and change it, in a throwaway copy
   outside the project, never committed), and reports where it got lost,
   what it had to read twice and what made it frown. It stands in for a
   human's first impression. Its findings go in `CODE_HEALTH.md`, and a
   summary in the release's line in `CODE_HEALTH_GRADES.md`.
9. Tell Ron in plain words what was found and fixed, each round, and the
   grade.

Ron, 2026-10-20: "I'm relying on you to ensure that it remains that way ...
periodic code reviews and include Codex in there to catch anything that you
may miss."

## Step 1c: Every Word the User Reads, Checked Against the Code
Ron, 2026-11-12: "make sure that these items are addressed and covered in
future builds. I don't want the things like this to be falling through the
cracks." What went wrong: 0.23 was built, VM-tested and Ron-tested before
anyone read Help and the README against the new code, and a full read found
12 stale or missing texts, four of them inside the AppImage (a rebuild).
Code reviews read code, not prose; this is its own step, BEFORE the build.

1. After Step 1b, before asking to build: a reviewer (a subagent, read-only)
   reads IN FULL every text a user sees and checks each claim against the
   code: Help (`src/tuxtalk/help/pages/*.txt`, every page), the Voice Commands lists
   (`commands/reference.py`), every Preferences and first-run label and
   tooltip the release touched, the README (all of it, not only "New in"),
   the website (`docs/*.html`, comparison and privacy pages included), the
   ROADMAP (what it lists as not done yet must not have shipped), the
   AppStream file, and the CHANGELOG's section for this release. It also
   says what's MISSING: each new feature or setting must be findable in
   Help and the README. Grep the old wording of anything renamed or removed.
   It reads the Voice Commands window in every command language (Deutsch
   too), not only English: a command added in English needs its German row,
   or a reason shown in German (tests/commands/test_commands_reference.py's
   `test_every_command_has_its_german_or_says_why_not` fails without one;
   0.25 shipped 20 rows with no German and no reason).
2. Every finding is fixed before the build, or Ron says why not. A text
   inside src/tuxtalk found after the build means a rebuild: that is the
   cost this step exists to avoid. Then the "texts" commit in
   CODE_HEALTH.md's "Release X.Y checked through" line is this one.
3. A known issue that ships (Ron's call) goes in the release notes and, if
   Help teaches the broken path, Help says the workaround.

## Step 2: The Pre-Build Gate, Then Ask Before Building
Ron, 2026-12-07: "before you suggest building the AppImage, all these checks
need to be checked ... I gotta rely on you to not miss anything because I may
just agree it's time to build when it's not." So "Ready to build?" is never
asked, suggested or offered as a button until the gate says READY:
```bash
cd /home/ron/Projects/TuxTalk
./scripts/check-before-build.py X.Y    # e.g. 0.27; runs the full suite too (~10 min)
```
It checks: everything committed; no CODE_HEALTH row still open for X.Y or
a release already out; at least one task "done X.Y"; the monthly sweep not
overdue; X.Y's line in CODE_HEALTH_GRADES.md (Step 1b, 7 and 8); the
"Release X.Y checked through: reviews <hash>, texts <hash>" line in
CODE_HEALTH.md covering
HEAD (Step 1b and 1c filled it in, and nothing they read changed since: any
later change to code, tests or user text needs those steps again for it);
CHANGELOG's [Unreleased]; the suite, ruff and shellcheck. It prints the
checks it can't make; the message that asks to build says each was done:
Ron tried the new features in dev, TuxTalk mail and GitHub read for new
reports, the owed list raised, every fix-check finding fixed or recorded.
A leftover moved to the next release is Ron's call, asked, never assumed.
If Ron asks to build before the gate is READY, say what's missing first.
- **NEVER run `./scripts/build-release.sh` without asking Ron first**
- Say: "Ready to build the AppImage?" and WAIT for confirmation
- There may be other fixes needed. Don't assume the work is done.
- The version bump (`pyproject.toml`, `src/tuxtalk/__init__.py`) moves, in
  the same commit, the README's install-from-source command and
  `aur/tuxtalk`'s pkgver with its `.SRCINFO` (the archive's `sha256sums`
  entry stays SKIP until the tag; the voice detector's keeps its pin): tests pin all three to pyproject, so the suite passes at the bump.

## Step 3: Build the AppImage
```bash
cd /home/ron/Projects/TuxTalk
./scripts/build-release.sh
```

## Step 4: Copy to ~/AppImages/
```bash
cp TuxTalk-v*.AppImage ~/AppImages/
chmod +x ~/AppImages/TuxTalk-v*.AppImage
```

## Step 4b: The VM Run, BEFORE Ron Is Asked for Anything
Ron, 2026-10-31: the fresh start with him must not begin until everything
Claude can test alone is done. First build the .deb and .rpm from the new
AppImage (`./scripts/build-deb.sh; ./scripts/build-rpm.sh`): the last check of a run
(`package_update`) installs them through Download & Install's root script
with apt, dnf and zypper, and skips without them. Then run the harness on
all twelve VMs, four runs side by side (Ron, 2026-12-13 and 2026-12-16).
Each VM uses 4 cores and 8 GB: four take 32 of the PC's 61 GB, beside the
desktop's own 15 to 20, and the runs wait far more than they compute (two
used about 3 of 16 threads). A VM takes 40 to 50 minutes, so the round is
about 2.5 hours (4.5 with two runs, 3 with three). If the load makes
checks flaky, go back to three: A "kde suse mint debian", B "ubuntu pop
kubuntu mate", C "silverblue zorin hyprland sway".
Hyprland and Sway are two snapshots of the one CachyOS VM, so they go one
after the other in the same run, never in two (run.py refuses a VM another
run holds). Start each run as its own systemd user unit, so it outlives a
Claude Desktop restart, with its log beside the others. First check the
spoken test phrases on this PC (a few seconds): any it still names, give
another `tts` spelling in phrases.toml before the round.
```bash
cd /home/ron/Projects/TuxTalk && .venv/bin/python tests/vm/preflight.py --retake
cd /home/ron/Projects/TuxTalk/tests/vm
AI=~/AppImages/TuxTalk-vX.X.X-x86_64.AppImage
LANES=~/.local/share/talktype-vm-tools/lanes/$(date +%F-%H%M); mkdir -p $LANES
lane() { systemd-run --user --unit=tt-lane-$1 --same-dir --collect \
         sh -c "python3 -u run.py test $2 --appimage $AI > $LANES/lane$1.log 2>&1"; }
lane A "kde suse mint"
lane B "debian ubuntu pop"
lane C "kubuntu mate silverblue"
lane D "zorin hyprland sway"
```
A check that fails in one run but looks like a flake from the load (a
timing or a reading off by a little) is run again alone, once all the
runs are done, after the first-run checks that set TuxTalk up:
`run.py test VM --appimage $AI --only
welcome,language_list,password_prompt,fix_typing,hotkey_test,downloads,setup_complete,ready,defaults,helper_hotkeys,ultra,CHECK`.
It counts as a flake only if it passes three times alone; say so in the report.
- The two ways in without a package file, in the CachyOS VM once Hyprland
  and Sway are done with it (lane D's end): `python3 -u cachyos.py source`,
  then `python3 -u cachyos.py aur` (tests/vm/README.md). The first runs the
  README's From source steps from snapshot tuxtalk-clean, the second
  `makepkg` of `aur/python-onnx-asr` and a test copy of `aur/tuxtalk` from
  snapshot tuxtalk-aur-deps; both use `git archive` of HEAD, as the tag
  doesn't exist yet. About an hour together.
  Then the suite on Arch's current library versions
  (`~/.cache/tuxtalk-arch-venv`, `PYTHONPATH=./src` only; CODE_HEALTH row 82 b).
- Every fail is fixed (back to Step 2) or explained to Ron before Step 5.
  A rebuild for a fix that touches one area reruns first run and that area
  on every VM, not the whole round: the same four lanes with `--sections
  mouse,desktop` (a section name's start), about 15 minutes a VM.
  "Misheard" is the computer voice, not TuxTalk.
- **Break it on purpose.** Every release is also tested with things going
  wrong: the microphone in use by another program, or unplugged while
  talking; a keyboard TuxTalk may not read; the internet dropping during a
  download; the graphics card full; a slow desktop; the window changing, or
  a password box opening, while words are typed; a desktop that isn't in
  English; the clock set back; TuxTalk installed by another app manager. It
  passes when no words are lost, the user is told what's wrong, and it works
  again without a restart. What a test computer can't do is tested on Ron's
  PC. Every bug a user reports adds its situation to this list.
- Then give Ron only what the VMs can't do (the report's last section: the
  graphics card, the real password, his own voice, real apps, the AI features,
  file dialogs, and how it feels), as a short list.

## Step 5: Ask Permission for Fresh Start
- Say: "I need to run `./scripts/fresh-start-for-testing.sh` which will kill all TuxTalk processes, remove AppImage config/data, CUDA libs, cached models, and the GNOME extension. Your dev settings and data stay, but the speech and AI models are shared with dev, so dev downloads them again afterwards. Is that okay?"
- WAIT for explicit "yes" or "go ahead"

## Step 6: Run Fresh Start and Verify
```bash
cd /home/ron/Projects/TuxTalk
./scripts/fresh-start-for-testing.sh
```
- Check that ALL items show "✓ Removed" in the output, including
  "✓ TuxTalk models removed". Since 0.14.2 the script clears Parakeet, the
  Vulkan models and the AI model too, so first run really downloads them
- Show Ron the AppImage file size (must be under 1GB)

## Step 7: Launch the AppImage from a Terminal (Claude runs this)
- **Claude MUST launch the AppImage using the Bash tool** so terminal output is visible
- NEVER give Ron a command to run himself — Claude launches it directly
- **ALWAYS launch to a log file AND monitor it** — this is a hard requirement, not optional
- Launch in background and capture output:
```bash
cd ~/AppImages && env -u GDK_BACKEND ./TuxTalk-vX.X.X-x86_64.AppImage > /tmp/tuxtalk-output.log 2>&1 &
```
- Then read both logs to confirm startup. The terminal output holds only
  crashes and command-line messages; TuxTalk's own progress (the engine
  loading, each dictation) is in its log file:
```bash
sleep 3 && cat /tmp/tuxtalk-output.log && tail -n 40 ~/.config/tuxtalk/tuxtalk.log
```
- Continue monitoring both as Ron tests — check them after each reported issue

## Step 8: Ron Tests — WAIT for Results
Before Ron starts, give him his part as an Artifact page that opens in its
own window and stays put (not a panel in the chat, which scrolls away as he
reports): only what the VM run (Step 4b) can't check, numbered, one feature
per check (never two under one heading: he missed Backup tucked under
Transcribe a File), each with its steps, a note box and Pass / Problem
buttons. Each click is saved in the page's `db` and sent to Claude at once
with the `comments` capability's sendToClaude, so a problem is seen as it
happens and a rebuild can start before the rest of the list. 0.22's page
(https://claude.ai/artifact/7Kv8WRh1R437dPJvveSYwm) is the template:
republish it with the new checks and clear its `results`. Keep it to what
needs him: his graphics card, his password, his voice, file dialogs, feel.
Every hands-on test gets this page, retries and short re-checks after a
rebuild included: a new results key and only the checks to redo, ready
before Ron is told to start, and its link is what he's given. Never steps
in a chat message alone (Ron, 2026-12-22, after build 2's three retries
came as text: "That's the way it always needs to be"). Each check's steps
include turning on any setting it needs; a note reaches Claude with Pass
as well as Problem; and Claude never resolves his comment threads there,
since a resolved thread hides the reply from him.
Ron tests against this checklist. Do NOT proceed until he reports back.
Claude checks every item against the log too
(`~/.config/tuxtalk/tuxtalk.log`), not only Ron's report. In 0.14.1 the
"GPU" test had really run on the processor.

The full list of checks is in RELEASE_CHECKLIST.md. Read it at Step 8 and
build Ron's panel from it.

## Step 8b: Put Ron's Dev Version Back (every time his testing ends)
Ron, 2026-11-13: "This should be standard procedure after testing." Without
asking, as soon as he has finished testing (and before a rebuild replaces the
AppImage he is running):
1. Quit the AppImage's tray (its `python3 -m tuxtalk.tray` under a
   `/tmp/.mount_TuxTal*` folder; the service and helpers go with it).
2. Remove `~/.config/autostart/tuxtalk.desktop`, the start-at-login the
   AppImage's first run makes: with dev's own entry, both start at login and
   Ron gets "TuxTalk is already running".
3. `./scripts/fresh-start-for-testing.sh --restore-dev`, then start dev as in
   "RON'S DAILY SETUP" (`env -u GDK_BACKEND setsid -f ./run-dev.sh`), and check
   its log says the model loaded (the fresh start took the shared models, so
   dev may download them first).

## Step 9: Fix and Rebuild if Needed
If ANY test fails: fix the issue, go back to Step 2, and repeat.

## Step 10: Package the GNOME Extension and the distro packages
```bash
./scripts/package-extension.sh
./scripts/build-deb.sh
./scripts/build-rpm.sh
```

Both `scripts/build-deb.sh` and `scripts/build-rpm.sh` take no arguments — they read the
version from `pyproject.toml` and repackage the **already-built, already-tested**
AppImage, so they must run AFTER Step 3, and again here after Ron approves
in Step 8: Step 4b's are test packages of the same AppImage, and these the
ones that are released.
They need `fpm` installed (`gem install --user-install fpm`); the .rpm also
needs `rpmbuild` and `rpmsign` (`sudo dnf install rpm-build rpm-sign createrepo_c`).
`scripts/build-rpm.sh` signs the .rpm with the package-signing key (GPG, in Ron's
keyring, used for nothing else; `packaging/rpm-signing.sh` names it) and stops
if the key or the signature is missing. Then `./scripts/publish-dnf-repo.sh` writes the
dnf repository's index for this version into `docs/rpm/repodata` (signed too);
it's committed and pushed in Step 11 only AFTER `gh release create`, since the
index points at the release's .rpm.

Order among these three does not matter — each one removes only its OWN line
from `SHA256SUMS.txt` and appends a fresh one. But `./scripts/build-release.sh` DELETES
`SHA256SUMS.txt` and regenerates it from scratch, so re-running it (Step 9)
after this step silently drops the .deb and .rpm checksums. If you go back to
Step 2 for a fix, re-run all of Step 10 afterwards.

## Step 11: Commit, Push, and Create GitHub Release
First rewrite the README's "New in X.Y" section (and its link at the top)
for this version, in plain words, from the CHANGELOG. Then move every
CODE_HEALTH row now wholly done to `docs/code-health-done.md`, newest
release first, so the open list stays short.
```bash
git add <changed files>
git commit -m "..."
git push
git tag -m "TuxTalk X.X.X" vX.X.X     # signed: this repo's tag.gpgSign
git tag -v vX.X.X                       # must say Good "git" signature
git push origin vX.X.X
gh release create vX.X.X --verify-tag \
  TuxTalk-vX.X.X-x86_64.AppImage \
  TuxTalk-vX.X.X-x86_64.AppImage.zsync \
  TalkType-vX.X.X-x86_64.AppImage.zsync \
  tuxtalk_X.X.X_amd64.deb \
  tuxtalk-X.X.X-1.x86_64.rpm \
  tuxtalk-gnome-extension.zip \
  talktype-gnome-extension.zip \
  SHA256SUMS.txt \
  --title "..." --notes "..."
```

Then publish the dnf repository's index, which now points at a file that exists:
```bash
git add docs/rpm/repodata
git commit -m "dnf repository: X.X.X"
git push
```

Note the .deb and .rpm use the bare version (`0.7.2`), NOT the `v` prefix the
tag and AppImage use.

**Every release tag is signed (since 0.25.0).** This repository's git config
signs annotated tags with the SSH key `~/.ssh/tuxtalk_tag_signing` (no
passphrase, used for nothing else; Ron's OK 2026-11-24), checked against
`~/.config/git/tuxtalk_allowed_signers`; its public half is a Signing key on
Ron's GitHub account, so the tag shows Verified. Never let `gh release create`
make the tag itself (it would be unsigned): tag, check, push the tag, then
`--verify-tag`. If `git tag -v` doesn't say Good, stop and fix the signing
before publishing.

**NEVER create a GitHub release without the .deb and .rpm.**
They are how every Debian/Ubuntu/Mint and Fedora/RHEL user installs. Omitting
them ships an AppImage-only release and silently strands those users.

**NEVER create a GitHub release without the AppImage's `.zsync` file.**
`./scripts/build-release.sh` writes it next to the AppImage. The AppImage carries
update information pointing at the `.zsync` in the *latest* release, so a
release without it breaks AppImageUpdate and similar tools for everyone.

**NEVER create a GitHub release without the GNOME extension zip.**
The extension is downloaded from GitHub by users — if you forget it, users get a 404 error on first run.

**ALWAYS include SHA256SUMS.txt in the release** (generated automatically by
`./scripts/build-release.sh` and updated by `./scripts/package-extension.sh`). The in-app
updater checks the AppImage, .deb or .rpm against it before installing, and
refuses an update whose release has no SHA256SUMS.txt or doesn't list the file:
a release without it can't be installed from inside TuxTalk at all.

**NEVER create a GitHub release before Ron has tested and approved.**

**ALWAYS post a release announcement** in Discussions → Announcements after
the release is up: what changed for the user in a few short paragraphs, a link
to the release notes, the ask for ideas and small annoyances (PUBLISHING.md,
Step 12), and the line on how TuxTalk is made. Draft it in Ron's voice
(ron-voice skill) and post only after he approves it. Announcements is also
where "coming next" posts go (first one: #15).

**ALWAYS ask for ideas and small annoyances in the release notes**, just
before the AUR line: what people would like and what bugs them, however
small, and where to say it (PUBLISHING.md, Step 12).

**ALWAYS end the release notes with the AUR vote ask.** The release page is
where people already have installing on their mind, so it converts far better
than the README does. Use this line verbatim:

```
Using TuxTalk on Arch? A [vote on the AUR page](https://aur.archlinux.org/packages/tuxtalk-appimage) helps other Arch users find it.
```

AUR votes only move when asked for — the package sat at zero from December
2025 to at least August 2026 while still being installed regularly.

**ALWAYS carry the openSUSE key line in the release notes, right after the
opening paragraph.** TuxTalk 0.27 and earlier show the release notes in
their update window, and their updater can't add the .rpm signing key (0.28
was the first signed .rpm), so on openSUSE their Download & Install stops
with "public key is not available" whichever version it updates to. No
release can change their old updater; the notes they read before clicking
are the one place to reach them. Use this line verbatim:

```
On openSUSE with TuxTalk 0.27 or earlier? Run `sudo rpm --import https://tuxtalk.app/rpm/RPM-GPG-KEY-tuxtalk` before Download & Install, or it stops with "public key is not available". From 0.28 on, TuxTalk adds the key itself.
```

## Step 12: Tell People (every release, the same day)

Before uploading Parakeet or Vulkan engine files, telling people about a
release, or posting anywhere public, read PUBLISHING.md first.
