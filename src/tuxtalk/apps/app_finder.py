"""Open apps by voice (TuxTalk Labs): which installed app a spoken name means.

`find` is pure: it takes the menu's apps as AppEntry values and the user's
default apps, so tests drive it with lists. `installed_apps` and `default_apps`
are the thin readers of the desktop (GLib's app list, KDE's terminal setting,
Xfce's Default Applications).

A weak match (the start of a name's word, a sound-alike, a close spelling)
counts only for a bare name, one said with no article and none of the small
words sentences are made of: "open thunder" opens Thunderbird and "start
console" Konsole, while "Open the file." and "Start over." are typed. A wrong
app opening is worse than the words typed.
"""
import configparser
import difflib
import math
import os
import subprocess
from dataclasses import dataclass

import gi
from gi.repository import Gio, GLib

from tuxtalk.apps import launch_env, launch_match, xfce_helpers
from tuxtalk.apps.launch_match import install_kind, program_name
from tuxtalk.logger import setup_logger
from tuxtalk.text.undo import NUMBER_WORDS
from tuxtalk.text.word_spelling import MIN_SOUND_LETTERS, sound_key
from tuxtalk.commands.voice_navigation import normalize

logger = setup_logger(__name__)
# xdg-mime on KDE asks KDE's service cache, which answers at once when warm.
_XDG_MIME_TIMEOUT_S = 2


def _desktop_app_info():
    """GioUnix's DesktopAppInfo on GLib 2.86 and later, which deprecates
    Gio's. The GLib that runs decides, not the typelibs installed: the
    AppImage's GLib is older, and the system's GioUnix typelib loaded over it
    makes every app's methods want the app passed again (a TypeError, and no
    app ever opens)."""
    if GLib.check_version(2, 86, 0) is None:
        try:
            gi.require_version("GioUnix", "2.0")
            from gi.repository import GioUnix   # only where GLib has it
            return GioUnix.DesktopAppInfo
        except (ValueError, ImportError):   # GLib without its typelibs installed
            pass
    return Gio.DesktopAppInfo


DesktopAppInfo = _desktop_app_info()

# Chosen with tests/apps/test_app_finder.py's respellings ("console" for Konsole and
# "fierfox" for Firefox both score 0.86) against a wrong one that must not open
# anything ("fierfox zz" scores 0.75).
CLOSE_ENOUGH = 0.8
# Below this a fuzzy match is chance ("cat" for "kate"); prefix matching
# needs it too, so "a" or "of" never start an app.
_MIN_SHORT_WORD = 3
_MIN_FUZZY_LETTERS = 4
_NOISE_WORDS = ("the", "app")
# Said before a name ("Close the file."), they make the words a sentence's,
# so a window command never takes them for some words of an app's name.
_DETERMINERS = frozenset({"the", "a", "an", "my", "this", "that", "your"})
# Words that are some of an app's name ("Passwords and Keys") but never name it.
_FUNCTION_WORDS = frozenset({"and", "or", "to", "of", "for", "in", "on", "with", "your", "my"})
# Words that make a short dictation a sentence ("Start over.", "Open it up."),
# never an app's nickname: with one of them, or an article, only a name said
# whole counts.
_SENTENCE_WORDS = _DETERMINERS | _FUNCTION_WORDS | frozenset({
    "some", "any", "every", "all", "our", "his", "her", "their", "it", "them", "me", "us",
    "you", "him", "over", "up", "down", "out", "off", "back", "again", "now", "here",
    "there", "away", "later", "today", "together", "is", "are", "be", "at", "by", "from",
    "other", "others", "more", "few", "many", "several", "both", "these", "those",
})

# What people say for "the app I use for this", mapped to the kind
# `default_apps` reports.
_DEFAULT_WORDS = {
    "browser": "browser", "web browser": "browser", "web": "browser",
    "email": "email", "mail": "email",
    "files": "files", "file manager": "files",
    "text editor": "text editor",
    "terminal": "terminal",
}
# Apps mostly called by a short name that isn't the menu's, for a request that
# takes only whole names (OpenRequest.whole_name).
_SHORT_NAMES = {
    "brave": "brave web browser", "calc": "libreoffice calc", "chrome": "google chrome",
    "chromium": "chromium web browser", "edge": "microsoft edge",
    "gimp": "gnu image manipulation program", "impress": "libreoffice impress",
    "telegram": "telegram desktop", "vs code": "visual studio code",
    "writer": "libreoffice writer", "zoom": "zoom workplace",
}
_KDEGLOBALS = os.path.join("~", ".config", "kdeglobals")
# Beyond Your Words' sound folds: the silent letters a speech engine writes
# differently in an app's name ("K right" for KWrite).
_APP_SOUND_FOLDS = (("wr", "r"), ("igh", "i"), ("kay", "k"))


@dataclass(frozen=True)
class AppEntry:
    app_id: str          # the .desktop file's id: "org.kde.konsole.desktop"
    name: str            # as the menu shows it (localised)
    english_name: str    # the untranslated Name, so "Files" works on a German desktop
    generic: str         # "Web Browser", "Calculator"
    program: str         # the command it runs: "firefox"
    install: str         # "", "flatpak", "snap" or "appimage"
    wm_class: str = ""   # StartupWMClass: its windows' class, when the entry says
    english_generic: str = ""   # the untranslated GenericName, as english_name


@dataclass(frozen=True)
class Found:
    kind: str            # "one", "tie" or "none"
    entries: tuple       # the app, or each app that fits equally well
    # Found only by some words of the menu name ("close Chrome"), which a
    # window command takes only for an app that's open (window_actions).
    partial: bool = False


_NONE = Found("none", ())


def _clean(text):
    """Normalised words without the filler people add ("the", "app")."""
    return [w for w in normalize(text).split() if w not in _NOISE_WORDS]


class _Indexed:
    """One entry with the spellings it can be matched by, worked out once."""

    def __init__(self, entry):
        self.entry = entry
        names = {" ".join(_clean(n)) for n in (entry.name, entry.english_name)}
        self.names = sorted(n for n in names if n)
        self.program = " ".join(_clean(entry.program))
        # GenericName, not Keywords: Konsole's "script" made "start the script"
        # open a terminal.
        generics = (entry.generic, entry.english_generic)
        self.labels = {" ".join(_clean(g)) for g in generics} - {""}
        self.generic_words = {w for g in generics for w in _clean(g)}
        # Names and program with the spaces taken out ("fire fox" -> "firefox").
        self.letters = {s.replace(" ", "") for s in (*self.names, self.program) if s}
        self.sounds = {_sounds(s) for s in self.letters}

    def has_name_words(self, words):
        """Whether *words* are whole, consecutive words of a name ("chrome"
        of "google chrome"), none of them a word of what the app is ("web"
        of "brave web browser", its generic name "web browser")."""
        if self.generic_words.intersection(words):
            return False
        n = len(words)
        return any(parts[k:k + n] == words for parts in (name.split() for name in self.names)
                   for k in range(len(parts) - n + 1))

    def starts_name(self, words):
        """Whether *words* start the words of a name, in order ("libre writer")."""
        return any(_words_start(words, name.split()) for name in self.names)


def _sounds(letters):
    """*letters* folded so names that sound alike compare equal: Your Words'
    folds, the app ones above, and no silent final e ("kwrite" and "kright"
    both give "krit")."""
    letters = "".join(c for c in letters if c.isalnum())
    for a, b in _APP_SOUND_FOLDS:
        letters = letters.replace(a, b)
    return sound_key(letters).removesuffix("e")


def _words_start(said, name_words):
    """Each said word starts a later word of the name than the one before."""
    position = 0
    for word in said:
        if len(word) < _MIN_SHORT_WORD:
            return False
        while position < len(name_words) and not name_words[position].startswith(word):
            position += 1
        if position == len(name_words):
            return False
        position += 1
    return True


def _fuzzy(letters, indexed):
    """The entries whose spelling is closest to *letters*, if close enough."""
    if len(letters) < _MIN_FUZZY_LETTERS:
        return []
    scored = [(max((difflib.SequenceMatcher(None, letters, s).ratio()
                    for s in item.letters), default=0.0), item) for item in indexed]
    best = max((score for score, _ in scored), default=0.0)
    if best < CLOSE_ENOUGH:
        return []
    return [item for score, item in scored if math.isclose(score, best)]


def _candidates(words, indexed, strict=False, bare=True, whole_words=False):
    """The entries the first matching rule finds, rules in the spec's order.
    *strict*: only the rules that take the name as said, never the start of
    a word, a sound or a close spelling, for a window command, where "Close
    the fire." must not close Firefox: the whole name, its letters (or its
    program's) and the generic name. Not *bare* (_bare): a sound-alike of
    the whole name counts too ("Open the console." for Konsole), never the
    start of a word or a close spelling ("Open the file."). *whole_words*:
    never the start of a word (OpenRequest.whole_words)."""
    said = " ".join(words)
    letters = said.replace(" ", "")
    sounds = _sounds(letters) if len(letters) >= MIN_SOUND_LETTERS else ""
    rules = [
        lambda i: said in i.names,
        lambda i: letters in i.letters,
        lambda i: said in i.labels,
    ]
    if not strict:
        if bare and not whole_words:
            rules.append(lambda i: i.starts_name(words))
        # Sounding alike comes after every rule that matches what was said,
        # so "open contact" stays Contacts and never becomes Kontact.
        rules.append(lambda i: bool(sounds) and sounds in i.sounds)
    for rule in rules:
        hits = [i for i in indexed if rule(i)]
        if hits:
            return hits
    return _fuzzy(letters, indexed) if bare and not strict else []


def _bare(request) -> bool:
    """Whether *request*'s name was said bare, with no article, no number
    before it ("2 files") and no word a sentence is made of ("thunder",
    "libre writer"): only then may the start of a name or a close spelling
    name the app."""
    words = normalize(request.name).split()
    return not (words[0].isdigit() or words[0] in NUMBER_WORDS
                or _SENTENCE_WORDS.intersection(words))


def _called(words, indexed):
    """The entries *words* name whole, by the menu's name or the short one
    most people use (OpenRequest.whole_name)."""
    short = _SHORT_NAMES.get(" ".join(words))
    return _candidates(words, indexed, strict=True) or (
        _candidates(short.split(), indexed, strict=True) if short else [])


def _some_name_words(request, words, indexed):
    """The entries some whole words of whose name *words* are ("chrome" of
    "Google Chrome"), for a window command, which then takes only the open
    ones. None when the words were said as a sentence's: after "the" or
    another determiner ("Close the file.", "Close the program."), or only
    small words ("and")."""
    said = normalize(request.name).split()
    if said[0] in _DETERMINERS or _FUNCTION_WORDS.issuperset(words):
        return []
    return [i for i in indexed if i.has_name_words(words)]


def _name_key(entry):
    return " ".join(_clean(entry.english_name or entry.name)) or entry.app_id


def _packaged_as(entry, program):
    """Whether *entry* is a Flatpak or Snap of *program*: its id ends with it
    ("org.mozilla.firefox" for firefox)."""
    stem = entry.app_id.removesuffix(".desktop").casefold()
    return entry.install in ("flatpak", "snap") and bool(program) and stem.endswith(
        "." + program)


def _same_program(a, b):
    pa, pb = a.program.casefold(), b.program.casefold()
    return (bool(pa) and pa == pb) or _packaged_as(a, pb) or _packaged_as(b, pa)


def copies(entry, entries):
    """Every copy of *entry*'s app among *entries*, *entry* first: the
    entries that run the same program, as the distro's Firefox, Flathub's
    and the Snap do, whatever each is named ("Firefox Web Browser" on Mint).

    A program behind two entries of one install starts different apps
    (LibreOffice's Writer and Calc, Steam's games): then a copy must have
    *entry*'s name too. Different programs with one name ("Calculator") are
    never copies.
    """
    same = [entry] + [e for e in entries if e != entry and _same_program(entry, e)]
    installs = [e.install for e in same]
    if len(set(installs)) < len(installs):
        name = _name_key(entry)
        same = [e for e in same if _name_key(e) == name]
    return same


def _pick(group, install):
    """The copy *install* names, else the distro's own, else the first."""
    by_install = {c.install: c for c in reversed(group)}
    return by_install.get(install) or by_install.get("") or group[0]


def _one_of_each_app(hits, entries, install):
    """One entry per app among *hits*: the same app installed twice is one
    app, not a tie, and the copy opened is _pick's from all its copies, not
    only the ones that matched."""
    chosen, seen = [], set()
    for item in hits:
        if item.entry.app_id in seen:
            continue
        group = copies(item.entry, entries)
        seen.update(e.app_id for e in group)
        chosen.append(_pick(group, install))
    return tuple(chosen)


def _default_app(request, words, entries, defaults):
    """The entry of the default app *words* name ("browser", "my email"),
    the copy the request asks for if it names one; None when they name
    none, or the default isn't installed."""
    # "open my email", "open a browser": "the" is gone already (_clean).
    if len(words) > 1 and words[0] in _DETERMINERS:
        words = words[1:]
    kind = _DEFAULT_WORDS.get(" ".join(words))
    default_id = defaults.get(kind) if kind else None
    match = [e for e in entries if e.app_id == default_id] if default_id else []
    if not match:
        return None
    # The user's own choice, unless the request names another copy.
    return next((c for c in copies(match[0], entries)
                 if request.install and c.install == request.install), match[0])


def find(request, entries, defaults, strict=False):
    """The Found result for *request* among *entries*.

    *defaults* maps "browser", "email", "files", "text editor" and "terminal"
    to app ids; saying one of those words opens the default app. *strict*:
    the name as said only (_candidates), else some whole words of it, then
    Found.partial (_some_name_words). A request that isn't _bare, or says
    "start", is matched by fewer rules (_candidates), and one with
    whole_name by a name said whole alone (_called).
    """
    words = _clean(request.name)
    if not words:
        return _NONE
    default = _default_app(request, words, entries, defaults)
    if default is not None:
        return Found("one", (default,))
    indexed = [_Indexed(e) for e in entries]
    hits = (_called(words, indexed) if request.whole_name else
            _candidates(words, indexed, strict, _bare(request), request.whole_words))
    partial = strict and not hits and not request.whole_name
    if partial:
        hits = _some_name_words(request, words, indexed)
    if not hits:
        return _NONE
    apps = _one_of_each_app(hits, entries, request.install)
    return Found("one" if len(apps) == 1 else "tie", apps, partial)


def _desktop_apps():
    """The menu's own list: shown entries only (not hidden, other desktops', or
    with a missing TryExec), as DesktopAppInfo."""
    return [a for a in Gio.AppInfo.get_all()
            if isinstance(a, DesktopAppInfo) and a.should_show()]


def installed_apps():
    """Every app the desktop's menu shows, as AppEntry values."""
    entries = []
    for app in _desktop_apps():
        command = app.get_commandline() or ""
        entries.append(AppEntry(
            app_id=app.get_id() or "",
            name=app.get_name() or "",
            english_name=app.get_string("Name") or "",
            generic=app.get_generic_name() or "",
            program=program_name(command),
            install=install_kind(command),
            wm_class=app.get_startup_wm_class() or "",
            english_generic=app.get_string("GenericName") or ""))
    return entries


def _terminal_id(apps, preferred):
    """The id of the user's terminal: KDE's setting, else the only emulator."""
    for app in apps:
        if preferred and program_name(app.get_commandline()) == preferred:
            return app.get_id()
    emulators = [a for a in apps if "TerminalEmulator" in (a.get_categories() or "")]
    return emulators[0].get_id() if len(emulators) == 1 else None


def _kde_terminal():
    """KDE's chosen terminal program from kdeglobals, or "" when it isn't set."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        # errors="replace": one bad byte in a file KDE owns must not stop
        # every open command.
        with open(os.path.expanduser(_KDEGLOBALS), encoding="utf-8",
                  errors="replace") as f:
            parser.read_file(f)
    except FileNotFoundError:
        return ""
    except (OSError, configparser.Error) as exc:
        logger.info("Couldn't read kdeglobals for the terminal: %s", exc)
        return ""
    return parser.get("General", "TerminalApplication", fallback="").strip()


def default_apps():
    """App ids for "browser", "email", "files", "text editor" and "terminal"."""
    apps = _desktop_apps()
    found = {kind: _app_behind_xfce_launcher(app_id, apps)
             for kind, app_id in _desktop_defaults().items()}
    terminal = _terminal_id(apps, _kde_terminal())
    if terminal:
        found["terminal"] = terminal
    return found


def _desktop_defaults():
    """The desktop's own default apps' ids, as GLib reads them (mimeapps.list),
    and for addresses as xdg-mime does where GLib finds none (default_for_scheme)."""
    lookups = {
        "browser": default_for_scheme("https"),
        "email": default_for_scheme("mailto"),
        "files": Gio.AppInfo.get_default_for_type("inode/directory", False),
        "text editor": Gio.AppInfo.get_default_for_type("text/plain", False),
    }
    return {kind: app.get_id() for kind, app in lookups.items() if app}


def default_for_scheme(scheme):
    """The app that opens *scheme* addresses: GLib's default, from
    mimeapps.list; else xdg-mime's, which on KDE follows KDE's own choice
    where no list names one, as on a fresh Kubuntu (Firefox). None when
    neither has one."""
    info = Gio.AppInfo.get_default_for_uri_scheme(scheme)
    if info is not None:
        return info
    try:
        app_id = subprocess.run(["xdg-mime", "query", "default", f"x-scheme-handler/{scheme}"],
                                capture_output=True, text=True, errors="replace",
                                timeout=_XDG_MIME_TIMEOUT_S,
                                env=launch_env.clean(os.environ)).stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        logger.info("Couldn't ask xdg-mime for the %s app: %s", scheme, exc)
        return None
    try:
        return DesktopAppInfo.new(app_id) if app_id.endswith(".desktop") else None
    except TypeError:       # no such entry: PyGObject's constructor got NULL
        return None


def _app_behind_xfce_launcher(app_id, apps):
    """The id of the menu entry among *apps* that starts what Xfce's
    stand-in entry *app_id* ("Web Browser") does (xfce_helpers), so its
    windows can be found; else *app_id*, which still starts it."""
    command = xfce_helpers.chosen_command(app_id)
    others = [a for a in apps if a.get_id() not in xfce_helpers.LAUNCHER_CATEGORIES]
    return (command and launch_match.entry_starting(command, others)) or app_id
