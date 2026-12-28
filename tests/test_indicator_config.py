"""The recording indicator's settings: defaults, migration and validation.

These settings drive the selectable indicator styles (waveform, bars, radial)
alongside the orb, plus color and sensitivity. That a change reaches the
running indicator is tested in service/test_live_settings_reload.py.
"""
from tuxtalk import config, settings_schema


def test_new_indicator_fields_have_approved_defaults():
    s = config.Settings()
    assert s.indicator_style == "orb"
    # "Cyan" is not a mode of its own: the out-of-box look is the classic cyan
    # expressed as a custom color, so the orb keeps its classic gradient.
    assert s.indicator_color_mode == "custom"
    assert s.indicator_color == settings_schema.CLASSIC_CYAN_HEX
    assert s.indicator_sensitivity == 1.0


def test_valid_sets_exist():
    assert settings_schema.VALID_INDICATOR_STYLES == {"orb", "crisp_orb", "waveform", "bars",
                                                      "radial"}
    # There are two choices: match the desktop accent, or pick a color.
    assert settings_schema.VALID_COLOR_MODES == {"system", "custom"}


def test_legacy_cyan_mode_migrates_to_custom_classic_cyan():
    """Configs written before the two-mode redesign say color_mode='cyan'.
    They must load as custom + the classic cyan color, so the orb these users
    have always seen is preserved and the dropdown never shows a blank."""
    s = config.Settings()
    s.indicator_color_mode = "cyan"
    s.indicator_color = "#48b7f5"   # the old ignored default
    settings_schema._migrate_settings(s)
    assert s.indicator_color_mode == "custom"
    assert s.indicator_color == settings_schema.CLASSIC_CYAN_HEX


def test_migration_leaves_a_real_custom_color_untouched():
    """A user who chose their own custom color keeps it across the migration."""
    s = config.Settings()
    s.indicator_color_mode = "custom"
    s.indicator_color = "#ff5522"
    settings_schema._migrate_settings(s)
    assert s.indicator_color_mode == "custom"
    assert s.indicator_color == "#ff5522"


def test_invalid_style_is_reported():
    s = config.Settings()
    s.indicator_style = "bogus"
    problems = dict(settings_schema._validation_problems(s))
    assert "indicator_style" in problems


def test_sensitivity_out_of_range_is_reported():
    s = config.Settings()
    s.indicator_sensitivity = 9.0
    problems = dict(settings_schema._validation_problems(s))
    assert "indicator_sensitivity" in problems


def test_float_sensitivity_round_trips_as_a_float(tmp_path, monkeypatch):
    """A float field must survive save/reload as a float, not a string."""
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.toml"))
    config.save_changes(indicator_sensitivity=1.3)
    loaded = config.load_config().indicator_sensitivity
    assert loaded == 1.3 and isinstance(loaded, float)


def test_hand_edited_capitals_load_as_the_values_the_app_compares():
    """Validation accepts "Vulkan" or "Type" in any case, so the rest of the
    app must see them lowercase too: kept as written, the indicator went
    blank and "Type" missed a check for "type"."""
    s = config.Settings()
    s.device, s.injection_mode, s.mode = "Vulkan", "Type", "Hold"
    s.indicator_style, s.indicator_size = "Bars", "Large"
    s = config.repaired(s)
    assert (s.device, s.injection_mode, s.mode) == ("vulkan", "type", "hold")
    assert (s.indicator_style, s.indicator_size) == ("bars", "large")


def test_a_config_with_live_text_and_type_at_pause_both_on_keeps_only_the_box():
    """Preferences offers one or the other; a config from before, or a hand
    edit, with both on would show each phrase and then empty the box as the
    phrase was typed."""
    s = config.Settings()
    s.live_text = s.chunked_dictation = True
    s = config.repaired(s)
    assert (s.live_text, s.chunked_dictation) == (True, False)
