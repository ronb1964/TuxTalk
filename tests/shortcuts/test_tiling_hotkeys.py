"""Hyprland and Sway: TuxTalk's hotkeys become the compositor's own key
bindings while dictation is on, so F8 stops typing "^[[19~" into a terminal
before the words, and Left Ctrl+Space stops typing a stray character.

Each compositor is a stand-in on a real Unix socket (compositor_fakes) that
keeps the bindings as the real one would. That the real ones then keep the
key from the app is checked on the Hyprland and Sway VMs.
"""
import logging
import os
import time

import pytest

from desktop_fakes import hotkey_settings as _cfg
from tuxtalk import service_launcher
from tuxtalk.shortcuts import tiling_hotkeys as th

THE_THREE = [(0, "F8"), (0, "F9"), (12, "v")]      # F8, F9 and Ctrl+Alt+V
SWAY_THREE = ["Ctrl+Mod1+v", "F8", "F9"]


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    """No keys wanted and no reload thread from an earlier test."""
    monkeypatch.setattr(th, "_wanted", None)
    monkeypatch.setattr(th, "_follower", None)
    monkeypatch.setattr(th, "_no_lua", False)


def _soon(condition):
    """Whether *condition*() comes true within a few seconds (the reload
    thread acting on an event)."""
    for _ in range(300):
        if condition():
            return True
        time.sleep(0.01)
    return False


# --- Hyprland ------------------------------------------------------------------------

def test_the_dictation_keys_become_hyprland_binds(hyprland):
    assert th.claim(_cfg()) is True
    assert hyprland.held() == THE_THREE


def test_the_preferences_key_becomes_a_hyprland_bind_too(hyprland):
    th.claim(_cfg(vc="", prefs="Ctrl+Alt+O"))
    assert hyprland.held() == [(0, "F8"), (0, "F9"), (12, "o")]


def test_left_ctrl_space_is_held_on_hyprland(hyprland):
    th.claim(_cfg(hotkey="Left Ctrl+Space", toggle="", vc=""))
    assert hyprland.held() == [(4, "space")]


def test_voice_editing_holds_shift_with_the_key_too_on_hyprland(hyprland):
    th.claim(_cfg(vc="", voice_editing=True))
    assert hyprland.held() == [(0, "F8"), (0, "F9"), (1, "F8"), (1, "F9")]


def test_a_key_the_user_binds_in_hyprland_stays_theirs(hyprland, caplog):
    hyprland.bind("F9", "my screenshot")
    hyprland.bind("SUPER + F8", "my launcher")
    with caplog.at_level(logging.WARNING, logger="tuxtalk"):
        th.claim(_cfg())
    assert hyprland.held() == [(0, "F8"), (12, "v")]
    assert "Hyprland already has F9 in its key bindings" in caplog.text
    assert [b["description"] for b in hyprland.binds[:2]] == ["my screenshot", "my launcher"]


def test_stopping_dictation_gives_the_keys_back_on_hyprland(hyprland):
    """Only TuxTalk's binds go; the user's stay."""
    hyprland.bind("SUPER + Return", "terminal")
    th.claim(_cfg())
    service_launcher.release_desktop_hotkeys()
    assert hyprland.held() == []
    assert [b["key"] for b in hyprland.binds] == ["Return"]


def test_a_changed_hotkey_replaces_the_old_one_on_hyprland(hyprland):
    th.claim(_cfg())
    th.claim(_cfg(hotkey="F7"))
    assert hyprland.held() == [(0, "F7"), (0, "F9"), (12, "v")]


def test_a_hyprland_config_reload_holds_the_keys_again(hyprland):
    """Hyprland reloads by itself whenever its config file is saved, and a
    reload drops every bind made since."""
    th.claim(_cfg())
    assert _soon(lambda: hyprland.events.listeners)
    hyprland.reload()
    assert _soon(lambda: hyprland.held() == THE_THREE)


def test_no_keys_are_held_again_after_dictation_stops_on_hyprland(hyprland):
    th.claim(_cfg())
    assert _soon(lambda: hyprland.events.listeners)
    th.release()
    evals = len(hyprland.evals)
    hyprland.reload()
    time.sleep(0.2)
    assert hyprland.held() == [] and len(hyprland.evals) == evals


def test_a_hyprland_conf_holds_nothing_and_says_why_once(hyprland, caplog):
    """A hyprland.conf takes no Lua, and Hyprland 0.57 has no other way.
    Said once, at info: it isn't going to change while TuxTalk runs, and
    asking again at every config save and every stop only filled the log."""
    hyprland.lua_config = False
    with caplog.at_level(logging.INFO, logger="tuxtalk"):
        assert th.claim(_cfg()) is False
        assert th.claim(_cfg(hotkey="F7")) is False
        assert th.release() is True
    assert "only supported with the lua config manager" in caplog.text
    assert len(hyprland.evals) == 1 and "WARNING" not in caplog.text
    assert caplog.text.count("Hyprland takes no Lua") == 1
    assert th._follower is None                 # no reloads followed


def test_a_hyprland_conf_seen_first_when_giving_back_is_no_failure(hyprland):
    """The tray gives the keys back after a crashed service: with a
    hyprland.conf none were held."""
    hyprland.lua_config = False
    assert th.release() is True
    assert th.release() is True and len(hyprland.evals) == 1


def test_a_failed_hyprland_lua_still_lets_the_keys_be_given_back(hyprland, caplog):
    """Only "no Lua here" stops TuxTalk asking. A Lua error after some binds
    were made, taken for it, left F8 kept from every app with dictation off."""
    th.claim(_cfg())
    hyprland.lua_error = '[string "eval"]:1: attempt to call a nil value'
    with caplog.at_level(logging.WARNING, logger="tuxtalk"):
        assert th.claim(_cfg(hotkey="F7")) is False
    assert "attempt to call a nil value" in caplog.text
    hyprland.lua_error = None
    assert th.release() is True
    assert hyprland.held() == []


def test_the_flatpak_leaves_hyprland_alone(hyprland, monkeypatch):
    """Its keys come from the desktop's portal."""
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")
    assert th.claim(_cfg()) is False and hyprland.evals == []


# --- Sway ----------------------------------------------------------------------------

def _ours(sway):
    return sorted(combo for combo, command in sway.bindings.items()
                  if command == f"nop {th.DESCRIPTION}")


def test_the_dictation_keys_become_sway_bindings(sway):
    assert th.claim(_cfg()) is True
    assert _ours(sway) == SWAY_THREE


def test_the_preferences_key_becomes_a_sway_binding_too(sway):
    th.claim(_cfg(vc="", prefs="Ctrl+Alt+O"))
    assert _ours(sway) == ["Ctrl+Mod1+o", "F8", "F9"]


def test_left_ctrl_space_is_held_on_sway(sway):
    th.claim(_cfg(hotkey="Left Ctrl+Space", toggle="", vc=""))
    assert _ours(sway) == ["Ctrl+space"]


def test_a_key_the_users_sway_config_binds_stays_theirs(sway, caplog):
    """Read with its $variables: $mod+F8 is Super+F8, not F8."""
    sway.config = ("set $mod Mod4\nset $shot F9\n"
                   "bindsym $mod+F8 exec wofi\nbindsym --release $shot exec grim\n")
    with caplog.at_level(logging.WARNING, logger="tuxtalk"):
        th.claim(_cfg())
    assert _ours(sway) == ["Ctrl+Mod1+v", "F8"]
    assert "Sway already has F9 in its key bindings" in caplog.text


def test_a_key_bound_in_a_file_the_sway_config_includes_stays_theirs(sway, tmp_path,
                                                                    monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    os.makedirs(tmp_path / "sway" / "config.d")
    (tmp_path / "sway" / "config.d" / "keys").write_text("bindsym Mod1+Ctrl+v exec clipman\n")
    sway.config = "include config.d/*\n"
    th.claim(_cfg())
    assert _ours(sway) == ["F8", "F9"]


def test_a_file_included_from_an_included_file_is_found_beside_it(sway, tmp_path,
                                                                 monkeypatch):
    """Sway finds a relative include from the folder of the file naming it."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    keys = tmp_path / "sway" / "config.d" / "keys"
    keys.mkdir(parents=True)
    (tmp_path / "sway" / "config.d" / "main").write_text("include keys/*\n")
    (keys / "screenshots").write_text("bindsym F9 exec grim\n")
    sway.config = "include config.d/main\n"
    th.claim(_cfg())
    assert _ours(sway) == ["Ctrl+Mod1+v", "F8"]


def test_a_key_bound_in_the_second_file_of_one_sway_include_stays_theirs(sway, tmp_path,
                                                                        monkeypatch):
    """include keys/common keys/local names two files, read in that order;
    read as one path, neither was found and the user's F8 was taken, then
    removed when dictation stopped."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    keys = tmp_path / "sway" / "keys"
    keys.mkdir(parents=True)
    (keys / "common").write_text("bindsym Mod4+Return exec foot\n")
    (keys / "local").write_text("bindsym F8 exec mpc toggle\n")
    sway.config = "include keys/common 'keys/local'\n"
    sway.bindings["F8"] = "exec mpc toggle"
    th.claim(_cfg())
    assert _ours(sway) == ["Ctrl+Mod1+v", "F9"]
    th.release()
    assert sway.bindings == {"F8": "exec mpc toggle"}


def test_a_key_in_an_included_file_that_cant_be_read_stays_theirs(sway, tmp_path,
                                                                  monkeypatch):
    """Read as empty, the file's F8 was taken from the user, then unbound
    when dictation stopped: nothing is held instead."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    (tmp_path / "sway").mkdir()
    (tmp_path / "sway" / "keys").write_bytes(b"# caf\xe9\nbindsym F8 exec mpc toggle\n")
    sway.config = "include keys\n"
    sway.bindings["F8"] = "exec mpc toggle"
    assert th.claim(_cfg()) is False
    assert _ours(sway) == []
    th.release()
    assert sway.bindings == {"F8": "exec mpc toggle"}


def _sway_keys_file(tmp_path, monkeypatch, sway, text):
    """An included file "keys" in the user's Sway folder, holding *text*."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    (tmp_path / "sway").mkdir(exist_ok=True)
    (tmp_path / "sway" / "keys").write_text(text)
    sway.config = "include keys\n"
    return tmp_path / "sway" / "keys"


def test_quitting_gives_the_keys_back_after_an_include_became_unreadable(sway, tmp_path,
                                                                         monkeypatch):
    """The config read failed before anything was unbound, and TuxTalk's F8
    stayed a Sway binding that did nothing after it quit."""
    keys = _sway_keys_file(tmp_path, monkeypatch, sway, "bindsym Mod4+Return exec foot\n")
    th.claim(_cfg())
    keys.write_bytes(b"# caf\xe9\n")
    assert th.release() is True
    assert sway.bindings == {}


def test_a_hotkey_change_gives_the_old_keys_back_after_an_include_became_unreadable(
        sway, tmp_path, monkeypatch):
    keys = _sway_keys_file(tmp_path, monkeypatch, sway, "bindsym Mod4+Return exec foot\n")
    th.claim(_cfg())
    keys.write_bytes(b"# caf\xe9\n")
    assert th.claim(_cfg(hotkey="F7")) is False
    assert sway.bindings == {}


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any folder")
def test_a_key_in_an_include_folder_that_cant_be_read_stays_theirs(sway, tmp_path,
                                                                  monkeypatch):
    """glob() finds nothing in a folder it can't list, as in one that isn't
    there: the F8 bound inside was taken from the user."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    folder = tmp_path / "sway" / "config.d"
    folder.mkdir(parents=True)
    (folder / "keys").write_text("bindsym F8 exec mpc toggle\n")
    sway.config = "include config.d/*\n"
    sway.bindings["F8"] = "exec mpc toggle"
    folder.chmod(0)
    try:
        assert th.claim(_cfg()) is False
    finally:
        folder.chmod(0o700)
    assert sway.bindings == {"F8": "exec mpc toggle"}


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any folder")
def test_a_key_in_a_folder_deep_in_an_include_glob_that_cant_be_read_stays_theirs(
        sway, tmp_path, monkeypatch):
    """"profiles/*/*.conf" with profiles/ readable and profiles/work/ not:
    glob() skipped work/ and the F8 bound in it was taken."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    work = tmp_path / "sway" / "profiles" / "work"
    work.mkdir(parents=True)
    (work / "keys.conf").write_text("bindsym F8 exec mpc toggle\n")
    sway.config = "include profiles/*/*.conf\n"
    sway.bindings["F8"] = "exec mpc toggle"
    work.chmod(0)
    try:
        assert th.claim(_cfg()) is False
    finally:
        work.chmod(0o700)
    assert sway.bindings == {"F8": "exec mpc toggle"}


def test_a_dangling_link_in_an_include_folder_still_holds_the_keys(sway, tmp_path,
                                                                    monkeypatch):
    """A link to a file that's gone (dotfiles, a removed package's) is one
    Sway skips; it stopped TuxTalk holding the keys at all."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    folder = tmp_path / "sway" / "config.d"
    folder.mkdir(parents=True)
    (folder / "old").symlink_to(tmp_path / "gone")
    sway.config = "include config.d/*\n"
    assert th.claim(_cfg()) is True


def test_an_include_folder_that_isnt_there_holds_the_keys(sway, tmp_path, monkeypatch):
    """Sway reads nothing from it either."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    sway.config = "include config.d/*\n"
    assert th.claim(_cfg()) is True


def test_an_included_file_gone_before_it_is_read_holds_nothing(sway, tmp_path, monkeypatch):
    """Found by the include's glob and deleted before it was opened: it may
    have bound F8."""
    from tuxtalk.desktop import sway_config
    keys = _sway_keys_file(tmp_path, monkeypatch, sway, "")
    keys.unlink()
    monkeypatch.setattr(sway_config.glob, "glob", lambda pattern: [str(keys)])
    assert th.claim(_cfg()) is False
    assert _ours(sway) == []


def test_an_unreadable_include_is_logged_once_not_at_every_typed_chunk(sway, tmp_path,
                                                                     monkeypatch, caplog):
    from tuxtalk.desktop import sway_config
    keys = _sway_keys_file(tmp_path, monkeypatch, sway, "")
    keys.write_bytes(b"# caf\xe9\n")
    with caplog.at_level(logging.INFO, logger="tuxtalk"):
        for _ in range(3):
            sway_config.read(os.environ["SWAYSOCK"])
    assert caplog.text.count(f"Could not read {keys}") == 1


def test_sway_keys_are_held_with_fifty_included_files_and_none_past_that(sway, tmp_path,
                                                                        monkeypatch, caplog):
    """Past the files read, a key bound in one not read would be taken:
    nothing is held then, and the log says why."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    parts = tmp_path / "sway" / "parts"
    parts.mkdir(parents=True)
    for n in range(50):
        (parts / f"{n:02}").write_text(f"bindsym Mod4+{n} workspace {n}\n")
    sway.config = "include parts/*\n"
    assert th.claim(_cfg()) is True
    th.release()
    (parts / "50").write_text("bindsym F8 exec mpc toggle\n")
    with caplog.at_level(logging.WARNING, logger="tuxtalk"):
        assert th.claim(_cfg()) is False
    assert _ours(sway) == []
    assert "includes more than 50 files" in caplog.text


def test_sway_is_asked_once_which_config_it_started_with(sway, monkeypatch):
    """The config is read before every typed chunk, for the keyboard's
    options; which file Sway started with never changes while it runs."""
    from tuxtalk.desktop import sway_config
    asked = []
    real = sway_config.i3_request
    monkeypatch.setattr(sway_config, "i3_request",
                        lambda path, kind: asked.append(kind) or real(path, kind))
    for _ in range(3):
        sway_config.read(os.environ["SWAYSOCK"])
    assert asked.count(sway_config.I3_GET_VERSION) == 1
    assert asked.count(sway_config.I3_GET_CONFIG) == 3


def test_a_sway_variable_set_again_later_leaves_the_key_bound_before_it(sway):
    """set $key F8; bindsym $key ...; set $key F9: the user binds F8, which
    stays theirs through dictation on and off."""
    sway.config = "set $key F8\nbindsym $key exec mpc toggle\nset $key F9\n"
    sway.bindings["F8"] = "exec mpc toggle"
    th.claim(_cfg())
    assert "F8" not in _ours(sway)
    th.release()
    assert sway.bindings == {"F8": "exec mpc toggle"}


def test_sways_includes_are_found_beside_the_config_it_started_with(sway, tmp_path,
                                                                    monkeypatch):
    """sway -c /elsewhere/config, or ~/.sway/config: its relative includes
    are beside it, not in $XDG_CONFIG_HOME/sway."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "unused"))
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "keys").write_text("bindsym F9 exec grim\n")
    sway.config_file = str(tmp_path / "elsewhere" / "config")
    sway.config = "include keys\n"
    th.claim(_cfg())
    assert _ours(sway) == ["Ctrl+Mod1+v", "F8"]


def test_the_keys_go_to_sways_default_mode_whatever_mode_is_on(sway):
    """Bound while the user is in Sway's resize mode, they would be bound
    there, and F8 would type into the app again once back in the default
    mode; giving them back from there would fail and leave them held."""
    sway.modes["resize"] = {}
    sway.mode = "resize"
    th.claim(_cfg())
    assert _ours(sway) == SWAY_THREE and sway.modes["resize"] == {}
    th.release()
    assert sway.bindings == {}


def test_stopping_dictation_gives_the_keys_back_on_sway(sway):
    sway.bindings["Mod4+Return"] = "exec foot"
    th.claim(_cfg())
    service_launcher.release_desktop_hotkeys()
    assert sway.bindings == {"Mod4+Return": "exec foot"}


def test_a_crashed_services_keys_are_given_back_on_sway(sway, monkeypatch):
    """Another process (the tray) gives them back: the keys held are noted
    for it, since Sway can't list its bindings."""
    th.claim(_cfg())
    monkeypatch.setattr(th, "_wanted", None)    # what a fresh process knows
    assert th.release() is True
    assert sway.bindings == {}


def test_a_changed_hotkey_replaces_the_old_one_on_sway(sway):
    th.claim(_cfg())
    th.claim(_cfg(hotkey="F7"))
    assert _ours(sway) == ["Ctrl+Mod1+v", "F7", "F9"]


def test_a_sway_reload_holds_the_keys_again(sway, caplog):
    """Without asking Sway to give back the keys the reload already took,
    each of which only logged a failure."""
    th.claim(_cfg())
    assert _soon(lambda: sway.listeners)
    with caplog.at_level(logging.INFO, logger="tuxtalk"):
        sway.reload()
        assert _soon(lambda: _ours(sway) == SWAY_THREE)
    assert "Could not give" not in caplog.text


def test_a_sway_reload_holds_the_keys_claimed_not_settings_changed_since(sway):
    """Settings reloaded while TuxTalk runs change one at a time, and are
    claimed again once all are in: a config reload in between held a mix."""
    cfg = _cfg()
    th.claim(cfg)
    assert _soon(lambda: sway.listeners)
    cfg.hotkey = "F7"
    sway.reload()
    assert _soon(lambda: len(_ours(sway)) == 3)
    assert _ours(sway) == SWAY_THREE


def test_giving_back_never_removes_a_binding_the_user_has_since_made_on_sway(sway):
    """F8 bound in the config and reloaded: Sway's F8 is theirs now."""
    th.claim(_cfg())
    assert _soon(lambda: sway.listeners)
    sway.config = "bindsym F8 exec mine\n"
    sway.reload()
    assert _soon(lambda: _ours(sway) == ["Ctrl+Mod1+v", "F9"])
    assert sway.bindings["F8"] == "exec mine"
    th.release()
    assert sway.bindings == {"F8": "exec mine"}


def test_other_desktops_get_no_bindings(monkeypatch):
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    monkeypatch.delenv("SWAYSOCK", raising=False)
    assert th.claim(_cfg()) is False and th.release() is True
