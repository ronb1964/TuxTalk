"""Open apps by voice (TuxTalk Labs): which installed app a spoken name means."""
import pytest

from tuxtalk.apps.app_commands import OpenRequest, parse
from tuxtalk.apps import app_finder
from tuxtalk.apps.app_finder import AppEntry, find, install_kind, program_name


def entry(app_id, name, generic="", program="", install=""):
    return AppEntry(app_id, name, name, generic, program, install)


@pytest.fixture
def apps():
    return [
        entry("firefox.desktop", "Firefox", "Web Browser", "firefox"),
        entry("org.mozilla.firefox.desktop", "Firefox", "Web Browser", "", "flatpak"),
        entry("org.kde.konsole.desktop", "Konsole", "Terminal", "konsole"),
        entry("kitty.desktop", "kitty", "Terminal", "kitty"),
        entry("org.kde.kwrite.desktop", "KWrite", "Text Editor", "kwrite"),
        entry("org.kde.kate.desktop", "Kate", "Text Editor", "kate"),
        entry("eu.betterbird.Betterbird.desktop", "Betterbird", "Email Client", "betterbird"),
        entry("libreoffice-writer.desktop", "LibreOffice Writer", "Word Processor",
              "libreoffice"),
        entry("libreoffice-calc.desktop", "LibreOffice Calc", "Spreadsheet", "libreoffice"),
        entry("org.kde.kcalc.desktop", "KCalc", "Calculator", "kcalc"),
    ]


def ids(found):
    return [e.app_id for e in found.entries]


def test_exact_and_split_names(apps):
    assert ids(find(parse("open firefox"), apps, {})) == ["firefox.desktop"]
    assert ids(find(parse("open fire fox"), apps, {})) == ["firefox.desktop"]
    assert ids(find(parse("open k write"), apps, {})) == ["org.kde.kwrite.desktop"]


def test_names_that_sound_the_same_find_the_app(apps):
    # Parakeet writes what it hears: "K right" for KWrite.
    assert ids(find(parse("open k right"), apps, {})) == ["org.kde.kwrite.desktop"]
    assert ids(find(parse("open kay rite"), apps, {})) == ["org.kde.kwrite.desktop"]


def test_a_sound_alike_never_beats_a_name_that_was_said():
    contacts = [entry("org.gnome.Contacts.desktop", "Contacts", program="gnome-contacts"),
                entry("org.kde.kontact.desktop", "Kontact", program="kontact"),
                entry("falcond-gui.desktop", "Falcond GUI", program="falcond-gui"),
                entry("org.kde.falkon.desktop", "Falkon", program="falkon")]
    assert ids(find(parse("open contact"), contacts, {})) == ["org.gnome.Contacts.desktop"]
    assert ids(find(parse("open falcon"), contacts, {})) == ["falcond-gui.desktop"]


def test_respellings_close_enough(apps):
    assert ids(find(parse("open console"), apps, {})) == ["org.kde.konsole.desktop"]
    assert ids(find(parse("open better bird"), apps, {})) == [
        "eu.betterbird.Betterbird.desktop"]
    assert ids(find(parse("open fierfox"), apps, {})) == ["firefox.desktop"]


def test_generic_names_and_word_starts(apps):
    assert ids(find(parse("open the calculator"), apps, {})) == ["org.kde.kcalc.desktop"]
    assert ids(find(parse("open libre writer"), apps, {})) == ["libreoffice-writer.desktop"]
    assert ids(find(parse("open calc"), apps, {})) == ["libreoffice-calc.desktop"]


# Apps whose names a short sentence's words start, or come close to.
SENTENCE_MENU = [
    entry("overgrive.desktop", "Overgrive", program="overgrive"),
    entry("rover.desktop", "Rover", program="rover"),
    entry("org.gnome.Nautilus.desktop", "Files", "File Manager", "nautilus"),
    entry("org.gnome.FileRoller.desktop", "File Roller", "Archive Manager", "file-roller"),
    entry("bookworm.desktop", "Bookworm", "eBook Reader", "bookworm"),
    entry("org.gnome.Maps.desktop", "Maps", program="gnome-maps"),
    entry("org.kde.showfoto.desktop", "Showfoto", program="showfoto"),
    entry("us.zoom.Zoom.desktop", "Zoom Workplace", program="zoom"),
    entry("chatgpt.desktop", "ChatGPT", program="chatgpt"),
    entry("org.kde.konsole.desktop", "Konsole", "Terminal", "konsole"),
]


@pytest.mark.parametrize("said", ["Start over.", "Open the file.", "Launch the file.",
                                  "Open the books.", "Open the map.", "Start the show.",
                                  "Start again.", "Open it up.", "Start work.",
                                  "Start chat.", "Open 2 files.", "Open two files.",
                                  "Open other files.", "Open more files.", "Open other maps.",
                                  "Open these files."])
def test_a_short_sentence_is_never_taken_for_an_app_it_only_starts_like(said):
    """With an article, or a word sentences are made of, only a name said
    whole counts: the start of one or a close spelling doesn't."""
    assert find(parse(said), SENTENCE_MENU, {}).kind == "none"


def test_a_name_that_starts_with_a_number_is_said_whole():
    menu = [*SENTENCE_MENU, entry("7zip.desktop", "7-Zip"), entry("2048.desktop", "2048")]
    assert ids(find(parse("open 7 zip"), menu, {})) == ["7zip.desktop"]
    assert ids(find(parse("open 2048"), menu, {})) == ["2048.desktop"]


@pytest.mark.parametrize("said, app", [
    ("chrome", "Google Chrome"), ("brave", "Brave Web Browser"), ("google chrome", "Google Chrome"),
    ("goggle chrome", None), ("web", None), ("media", None), ("vlc", "VLC media player"),
    ("google", None),
])
def test_asked_for_by_its_whole_name_only_that_or_its_short_name_counts(said, app):
    menu = [entry("chrome", "Google Chrome", program="google-chrome-stable"),
            entry("brave", "Brave Web Browser", program="brave-browser-stable"),
            entry("vlc", "VLC media player", program="vlc")]
    for strict in (False, True):
        found = find(OpenRequest(said, whole_name=True), menu, {}, strict=strict)
        assert [e.name for e in found.entries] == ([app] if app else []), strict


def test_a_sentence_that_says_an_apps_whole_name_still_opens_it():
    assert ids(find(parse("Open the maps."), SENTENCE_MENU, {})) == ["org.gnome.Maps.desktop"]


def test_a_name_said_with_an_article_may_still_sound_like_the_app():
    """Speech models write "console" for Konsole, and people say "the"."""
    assert ids(find(parse("Open the console."), SENTENCE_MENU, {})) == [
        "org.kde.konsole.desktop"]


def test_open_takes_the_start_of_a_name_and_start_does_not():
    """"start" goes with any noun in a sentence ("Start work."); "open" with
    the start of an app's name is the command ("open chat" for ChatGPT)."""
    assert ids(find(parse("open chat"), SENTENCE_MENU, {})) == ["chatgpt.desktop"]
    assert find(parse("start chat"), SENTENCE_MENU, {}).kind == "none"


@pytest.mark.parametrize("said, app", [
    ("open thunder", "org.mozilla.Thunderbird.desktop"),
    ("open prusa", "PrusaSlicer.desktop"),
    ("open orca", "OrcaSlicer.desktop"),
    ("open spot", "spotify.desktop"),
    ("open git", "github-desktop.desktop"),
    ("start console", "org.kde.konsole.desktop"),
    ("start fierfox", "firefox.desktop"),
])
def test_a_bare_name_cut_short_or_misheard_opens_its_app(said, app):
    menu = [entry("org.mozilla.Thunderbird.desktop", "Thunderbird", "Mail Client", "thunderbird"),
            entry("PrusaSlicer.desktop", "PrusaSlicer", program="prusa-slicer"),
            entry("OrcaSlicer.desktop", "OrcaSlicer", program="orca-slicer"),
            entry("spotify.desktop", "Spotify", "Music Player", "spotify"),
            entry("github-desktop.desktop", "GitHub Desktop", program="github-desktop"),
            entry("org.kde.konsole.desktop", "Konsole", "Terminal", "konsole"),
            entry("firefox.desktop", "Firefox", "Web Browser", "firefox")]
    assert ids(find(parse(said), menu, {})) == [app]


def test_a_bare_name_several_apps_start_with_names_them_all():
    """"open libre" and "open calc" give the note naming the apps, not one of them."""
    menu = [entry("libreoffice-writer.desktop", "LibreOffice Writer", program="libreoffice"),
            entry("libreoffice-calc.desktop", "LibreOffice Calc", program="libreoffice"),
            entry("org.gnome.Calculator.desktop", "Calculator", "Calculator", "gnome-calculator")]
    assert find(parse("open libre"), menu, {}).kind == "tie"
    assert ids(find(parse("open calc"), menu, {})) == ["libreoffice-calc.desktop",
                                                       "org.gnome.Calculator.desktop"]


def test_the_name_wins_over_a_program_shared_by_other_apps(apps):
    # Both LibreOffice entries run "libreoffice"; the program name only counts
    # when no app is called that.
    assert find(parse("open libreoffice"), apps, {}).kind == "tie"
    start_center = apps + [entry("libreoffice-startcenter.desktop", "LibreOffice")]
    assert ids(find(parse("open libreoffice"), start_center, {})) == [
        "libreoffice-startcenter.desktop"]


def test_same_app_twice_is_not_a_tie(apps):
    assert ids(find(parse("open firefox"), apps, {})) == ["firefox.desktop"]
    assert ids(find(parse("open firefox flatpak"), apps, {})) == [
        "org.mozilla.firefox.desktop"]


def test_two_installs_named_at_once_open_nothing(apps):
    """"open firefox flatpak snap" asks for two copies: it is typed instead."""
    assert find(parse("open firefox flatpak snap"), apps, {}).kind == "none"


def test_a_missing_copy_falls_back_to_the_app_that_is_there(apps):
    assert ids(find(parse("open firefox snap"), apps, {})) == ["firefox.desktop"]


# Mint's and Ubuntu's own entries are named differently from Flathub's.
MINT_AND_FLATHUB = [
    entry("org.mozilla.firefox.desktop", "Firefox", "Web Browser", "firefox", "flatpak"),
    entry("firefox.desktop", "Firefox Web Browser", "Web Browser", "firefox"),
    entry("org.mozilla.Thunderbird.desktop", "Thunderbird", "Email Client", "thunderbird",
          "flatpak"),
    entry("thunderbird.desktop", "Thunderbird Mail", "Email Client", "thunderbird"),
]


def test_copies_named_differently_still_open_the_distros(apps):
    """Help promises the distro's copy, where the user's profile is."""
    assert ids(find(parse("open firefox"), MINT_AND_FLATHUB, {})) == ["firefox.desktop"]
    assert ids(find(parse("open thunderbird"), MINT_AND_FLATHUB, {})) == ["thunderbird.desktop"]
    assert ids(find(parse("open firefox flatpak"), MINT_AND_FLATHUB, {})) == [
        "org.mozilla.firefox.desktop"]


def test_the_english_generic_name_works_on_another_language_desktop():
    """The command words are English, so on a German desktop "open the
    calculator" must find the Rechner too."""
    kcalc = AppEntry("org.kde.kcalc.desktop", "KCalc", "KCalc", "Rechner", "kcalc", "",
                     english_generic="Calculator")
    assert ids(find(parse("open the calculator"), [kcalc], {})) == ["org.kde.kcalc.desktop"]
    assert ids(find(parse("open rechner"), [kcalc], {})) == ["org.kde.kcalc.desktop"]


def test_different_apps_with_one_name_are_a_tie():
    """GNOME's and elementary's calculators are both called Calculator: no
    guessing which."""
    calculators = [entry("org.gnome.Calculator.desktop", "Calculator", "", "gnome-calculator"),
                   entry("io.elementary.calculator.desktop", "Calculator", "",
                         "io.elementary.calculator")]
    assert find(parse("open calculator"), calculators, {}).kind == "tie"


def test_a_programs_several_apps_are_not_copies_of_each_other(apps):
    """LibreOffice's apps all run libreoffice: its Writer from Flathub is a
    copy of Writer, not of Calc."""
    flathub = [entry(f"org.libreoffice.LibreOffice.{n.lower()}.desktop", f"LibreOffice {n}", "",
                     "libreoffice", "flatpak") for n in ("Writer", "Calc")]
    both = apps + flathub
    assert ids(find(parse("open libre writer"), both, {})) == ["libreoffice-writer.desktop"]
    assert ids(find(parse("open libre writer flatpak"), both, {})) == [
        "org.libreoffice.LibreOffice.writer.desktop"]
    assert sorted(ids(find(parse("open libreoffice"), both, {}))) == [
        "libreoffice-calc.desktop", "libreoffice-writer.desktop"]


def test_the_default_app_in_the_copy_asked_for(apps):
    defaults = {"browser": "firefox.desktop"}
    assert ids(find(parse("open the browser flatpak"), apps, defaults)) == [
        "org.mozilla.firefox.desktop"]
    assert ids(find(parse("open the browser"), apps, defaults)) == ["firefox.desktop"]


def test_a_default_flatpak_stays_the_default(apps):
    """The user chose it: without an install word it isn't swapped for the
    distro's copy."""
    defaults = {"browser": "org.mozilla.firefox.desktop"}
    assert ids(find(parse("open the browser"), apps, defaults)) == [
        "org.mozilla.firefox.desktop"]


def test_default_words_go_to_the_default(apps):
    assert ids(find(parse("open the browser"), apps, {"browser": "firefox.desktop"})) == [
        "firefox.desktop"]
    assert ids(find(parse("open terminal"), apps, {"terminal": "org.kde.konsole.desktop"})) == [
        "org.kde.konsole.desktop"]
    assert ids(find(parse("open email"), apps, {"email": "eu.betterbird.Betterbird.desktop"})) == [
        "eu.betterbird.Betterbird.desktop"]


@pytest.mark.parametrize("said", ["open my email", "open a browser", "open your browser"])
def test_my_or_a_before_a_default_word_still_names_the_default(apps, said):
    """Only "the" was left out, so "open my email" found no app."""
    defaults = {"email": "eu.betterbird.Betterbird.desktop", "browser": "firefox.desktop"}
    assert find(parse(said), apps, defaults).kind == "one"


def test_a_default_that_is_not_installed_is_ignored(apps):
    found = find(parse("open terminal"), apps, {"terminal": "gone.desktop"})
    assert found.kind == "tie"


def test_two_different_apps_tie_without_a_default(apps):
    found = find(parse("open terminal"), apps, {})
    assert found.kind == "tie"
    assert sorted(ids(found)) == ["kitty.desktop", "org.kde.konsole.desktop"]


def test_a_keyword_alone_never_opens_an_app(tmp_path, monkeypatch):
    """Keywords are too loose: "start the script" opened a terminal."""
    from gi.repository import Gio
    path = tmp_path / "org.kde.konsole.desktop"
    path.write_text("[Desktop Entry]\nType=Application\nName=Konsole\nExec=true\n"
                    "Keywords=terminal;shell;script;\n")
    monkeypatch.setattr(app_finder, "_desktop_apps",
                        lambda: [Gio.DesktopAppInfo.new_from_filename(str(path))])
    menu = app_finder.installed_apps()
    assert find(parse("open shell"), menu, {}).kind == "none"
    assert find(parse("start the script"), menu, {}).kind == "none"


def test_nothing_close_is_none(apps):
    assert find(parse("open fierfox zz"), apps, {}).kind == "none"
    assert find(parse("open the door"), apps, {}).kind == "none"
    assert find(parse("open source is great"), apps, {}).kind == "none"


def test_odd_entries_never_crash_or_win():
    """A nameless entry never matches; one with punctuation in its name is
    still found by its first word."""
    odd = [AppEntry("x.desktop", "", "", "", "", ""),
           AppEntry("y.desktop", "Tool 2.0 & Co", "", "", "tool", "")]
    assert ids(find(parse("open tool"), odd, {})) == ["y.desktop"]
    assert find(parse("open tool"), [], {}).kind == "none"


def test_program_name_of_a_menu_entry_command():
    assert program_name("/usr/bin/firefox %u") == "firefox"
    assert program_name("env BAMF_DESKTOP_FILE_HINT=x /snap/bin/firefox %u") == "firefox"
    assert program_name("/usr/bin/flatpak run --branch=stable --command=firefox "
                        "org.mozilla.firefox @@u %u @@") == "firefox"
    assert program_name("") == ""
    assert program_name("'unclosed") == ""


def test_install_kind_from_the_command():
    assert install_kind("flatpak run org.mozilla.firefox") == "flatpak"
    assert install_kind("env X=1 /snap/bin/firefox %u") == "snap"
    assert install_kind("/home/ron/Apps/Tool-1.2.AppImage --no-sandbox") == "appimage"
    assert install_kind("/usr/bin/firefox %u") == ""


class FakeMenuApp:
    def __init__(self, app_id, command, categories=""):
        self.app_id, self.command, self.categories = app_id, command, categories

    def get_id(self):
        return self.app_id

    def get_commandline(self):
        return self.command

    def get_categories(self):
        return self.categories


def test_kde_terminal_setting_is_read(tmp_path, monkeypatch):
    kdeglobals = tmp_path / "kdeglobals"
    kdeglobals.write_text("[General]\nTerminalApplication=kitty\n")
    monkeypatch.setattr(app_finder, "_KDEGLOBALS", str(kdeglobals))
    assert app_finder._kde_terminal() == "kitty"


def test_a_broken_or_missing_kdeglobals_means_no_setting(tmp_path, monkeypatch):
    kdeglobals = tmp_path / "kdeglobals"
    kdeglobals.write_bytes(b"[General]\nTerminalApplication=kon\xffsole\n")
    monkeypatch.setattr(app_finder, "_KDEGLOBALS", str(kdeglobals))
    assert app_finder._kde_terminal().startswith("kon")
    kdeglobals.write_text("no section header\n")
    assert app_finder._kde_terminal() == ""
    monkeypatch.setattr(app_finder, "_KDEGLOBALS", str(tmp_path / "missing"))
    assert app_finder._kde_terminal() == ""


def test_terminal_is_kdes_choice_else_the_only_emulator():
    konsole = FakeMenuApp("konsole.desktop", "konsole", "System;TerminalEmulator;")
    kitty = FakeMenuApp("kitty.desktop", "/usr/bin/kitty", "System;TerminalEmulator;")
    other = FakeMenuApp("kate.desktop", "kate", "Utility;")
    assert app_finder._terminal_id([konsole, kitty, other], "kitty") == "kitty.desktop"
    assert app_finder._terminal_id([konsole, other], "") == "konsole.desktop"
    assert app_finder._terminal_id([konsole, kitty], "") is None


def test_the_class_an_entry_names_for_its_windows_is_read(tmp_path, monkeypatch):
    """StartupWMClass tells a Chrome web app's windows from Chrome's own
    (app_focus.window_names). Exec runs `true`: GLib turns away an entry
    whose program isn't installed."""
    from gi.repository import Gio
    path = tmp_path / "chrome-abc-Default.desktop"
    path.write_text("[Desktop Entry]\nType=Application\nName=YouTube Music\n"
                    "Exec=true --app-id=abc\nStartupWMClass=crx_abc\n")
    plain = tmp_path / "plain.desktop"
    plain.write_text("[Desktop Entry]\nType=Application\nName=Plain\nExec=true\n")
    monkeypatch.setattr(app_finder, "_desktop_apps", lambda: [
        Gio.DesktopAppInfo.new_from_filename(str(path)),
        Gio.DesktopAppInfo.new_from_filename(str(plain))])
    assert [e.wm_class for e in app_finder.installed_apps()] == ["crx_abc", ""]



def test_an_older_glib_than_2_86_uses_gios_own_desktop_entries(monkeypatch):
    """The AppImage runs its own older GLib; the system's GioUnix typelib
    loaded over it broke every "open ..." with a TypeError (Debian 13, Ubuntu).
    The GLib that runs decides, not the typelibs installed."""
    monkeypatch.setattr(app_finder.GLib, "check_version", lambda *v: "GLib version too old")
    assert app_finder._desktop_app_info() is app_finder.Gio.DesktopAppInfo
