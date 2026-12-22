"""Preferences says when GNOME or COSMIC already uses a new dictation key
for a shortcut of its own (CODE_HEALTH 105): only KDE's verdict and the
Ctrl+Space list were said, so Alt+D picked on GNOME did both jobs unsaid."""
import pytest

from tuxtalk.shortcuts import cosmic_hotkeys, gnome_shortcuts
from tuxtalk.desktop import detect as desktop_detect
from tuxtalk.shortcuts import desktop_shortcut_clashes as dsc

LISTING = """org.gnome.desktop.wm.keybindings panel-run-dialog ['<Alt>F2']
org.gnome.desktop.wm.keybindings switch-input-source ['<Super>space', 'XF86Keyboard']
org.gnome.settings-daemon.plugins.media-keys terminal ['<Primary><Alt>t']
org.gnome.shell.keybindings toggle-message-tray ['<Super>v', '<Super>m']
org.gnome.desktop.wm.keybindings minimize @as []"""


def test_gnomes_accelerators_are_read_as_modifiers_and_a_key():
    found = gnome_shortcuts.bindings(LISTING)
    assert found[(frozenset({"Ctrl", "Alt"}), "t")] == "terminal"
    assert found[(frozenset({"Super"}), "m")] == "toggle-message-tray"
    assert found[(frozenset({"Alt"}), "f2")] == "panel-run-dialog"
    assert (frozenset({"Super"}), "e") in gnome_shortcuts.bindings("x home ['<Mod4>e']")


@pytest.fixture
def on(monkeypatch):
    def desktop(name):
        monkeypatch.setattr(desktop_detect, "get_desktop_environment", lambda: name)
    return desktop


def test_a_key_gnome_binds_is_named_with_its_setting(on, monkeypatch):
    on("gnome")
    monkeypatch.setattr(gnome_shortcuts.gsettings, "read",
                        lambda *args: LISTING if args[0] == "list-recursively" else "@as []")
    found = dsc.clashes(["Ctrl+Alt+T", "Alt+D"])
    assert [(c.key, c.setting) for c in found] == [("Ctrl+Alt+T", "terminal")]
    assert "GNOME already uses Ctrl+Alt+T" in found[0].paragraph()


def test_a_key_cosmic_binds_is_named(on, monkeypatch):
    on("cosmic")
    monkeypatch.setattr(cosmic_hotkeys, "others_bindings",
                        lambda: {(frozenset({"Super"}), "d")})
    assert [c.title() for c in dsc.clashes(["Super+D", "F8"])] == ["COSMIC already uses Super+D"]


def test_elsewhere_nothing_is_looked_up(on, monkeypatch):
    on("kde")
    monkeypatch.setattr(gnome_shortcuts.gsettings, "read", lambda *args: pytest.fail("asked gsettings"))
    assert dsc.clashes(["Alt+D"]) == []


def test_a_shortcut_made_in_gnome_settings_is_found_by_its_name(on, monkeypatch):
    """They live in a schema of their own per shortcut, which the lists of
    GNOME's built-in shortcuts don't show."""
    on("gnome")
    custom = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom0/"
    answers = {
        ("get", "org.gnome.settings-daemon.plugins.media-keys", "custom-keybindings"):
            f"['{custom}']",
        ("list-recursively",
         f"org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:{custom}"):
            "x binding '<Alt>d'\nx command 'firefox'\nx name 'Browser'",
    }
    monkeypatch.setattr(gnome_shortcuts.gsettings, "read", lambda *args: answers.get(args, ""))
    assert [(c.key, c.setting) for c in dsc.clashes(["Alt+D"])] == [("Alt+D", "Browser")]


@pytest.mark.parametrize("listing", ["'not a list'", "[1, 2]", "['unclosed"])
def test_an_unreadable_custom_list_leaves_gnomes_own_shortcuts_checked(
        on, monkeypatch, caplog, listing):
    """A changed or broken custom-keybindings value said nothing, or a
    number in it stopped the whole check with a TypeError."""
    on("gnome")
    answers = {
        ("get", "org.gnome.settings-daemon.plugins.media-keys", "custom-keybindings"): listing,
        ("list-recursively", "org.gnome.desktop.wm.keybindings"):
            "org.gnome.desktop.wm.keybindings close ['<Alt>F4']",
    }
    monkeypatch.setattr(gnome_shortcuts.gsettings, "read", lambda *args: answers.get(args, ""))
    with caplog.at_level("WARNING"):
        assert [(c.key, c.setting) for c in dsc.clashes(["Alt+F4"])] == [("Alt+F4", "close")]
    assert "custom shortcuts couldn't be read" in caplog.text


def test_left_ctrl_space_is_left_to_its_own_list(on, monkeypatch):
    """ctrl_space_clashes already names GNOME's Ctrl+Space: said twice before."""
    on("gnome")
    monkeypatch.setattr(gnome_shortcuts.gsettings, "read", lambda *args: pytest.fail("asked gsettings"))
    assert dsc.clashes(["Left Ctrl+Space"]) == []


def test_left_ctrl_space_cosmic_binds_is_named(on, monkeypatch):
    """Nothing else looks at COSMIC's shortcuts: TuxTalk left it to the
    other action and never said why."""
    on("cosmic")
    monkeypatch.setattr(cosmic_hotkeys, "others_bindings",
                        lambda: {(frozenset({"Ctrl"}), "space")})
    assert [c.title() for c in dsc.clashes(["Left Ctrl+Space"])] == [
        "COSMIC already uses Left Ctrl+Space"]
