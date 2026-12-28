# Code health grades

Each release's graded review (RELEASE.md, Step 1b, 7 and 8): the grade an
experienced developer opening the code would give it, why, and what the
new-developer test found. `check-before-build.py X.Y` looks for the
release's line here. The goal is an A; once it's there, an experienced
developer among TuxTalk's users is asked for an honest review of their own.

| Release | Date | Grade | Why | New-developer test | Report |
|---|---|---|---|---|---|
| 0.28 | 2026-12-15 | B | Code inside each function A-minus: small functions, no dead code, the size gate holds. The structure around it C-plus: 275 modules in one folder, a 20-module import tangle, imports hidden in functions, sibling files copied, essay-length docstrings, and 29 CODE_HEALTH rows past their release | Starts with 0.29 | Obsidian "TalkType/2026-12-15 - Code health deep dive" |
| 0.29 | 2026-12-16 | B | Held. The code inside functions improved: every gate count down or flat while the app grew about 4,800 lines, the copied Hyprland/Sway code merged (no copied functions left), old-style headers gone, essay docstrings down a quarter, the 31 new files clean. The structure didn't move: about 300 modules in one folder, 44 in import tangles (a new small one), CODE_HEALTH.md longer, one 89-file commit. All of it is booked for the 0.30 reorganization (rows 183, 187 to 189) | Found the semicolon rule in 3 minutes through the module map; a spoken mark is listed in four places in normalize.py, and the top README has no developer pointer (row 190) | Obsidian "TalkType/2026-12-16 - 0.29 graded code review" |
| 0.30 | 2026-12-23 | A- | Up from B: 0.29's four conditions met. The 300 flat modules are in 21 folders (28 left at the top), import cycles 41 to 0, no model in git, CODE_HEALTH.md 340 KB and 195 rows to 30 KB and 65; pipeline.py down to 966 lines, hidden imports down 132, every other total flat or down while the code grew 3%. Not an A: the text rules (normalize.py at 1,357 lines, six marks modules repeating one shape) are where three review rounds kept finding wrong text, and 778 hidden imports, 345 catch-alls and 11 over-limit functions barely moved | Found SAID in a minute, done in 7; frowned at the hidden ties of a new spoken mark (Voice Commands, German, Help's translations), no written policy on English-only words, CLAUDE.md as the only contributor guide, the pause tests failing unexplained without the voice detector (fixed); row 198 | Obsidian "TalkType/2026-12-23 - 0.30 graded code review" |
