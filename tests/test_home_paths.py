"""Paths in TuxTalk's messages, with the home folder as ~, and in commands
the user may paste into a terminal."""
from tuxtalk.home_paths import shell_path, tilde

HOME = "/home/ann"


def test_a_folder_in_the_home_folder_is_shown_from_the_tilde():
    assert tilde("/home/ann/Pictures/Screenshots", HOME) == "~/Pictures/Screenshots"
    assert tilde(HOME, HOME) == "~"


def test_a_folder_beside_the_home_folder_isnt_taken_for_one_in_it():
    assert tilde("/home/ann2/Pictures", HOME) == "/home/ann2/Pictures"


def test_a_path_a_shell_would_split_is_quoted_whole_without_the_tilde():
    assert shell_path("/home/ann/envs/tt/bin/python", HOME) == "~/envs/tt/bin/python"
    assert shell_path("/home/ann/My Apps/venv", HOME) == "'/home/ann/My Apps/venv'"
    assert shell_path("/opt/envs/tt", HOME) == "/opt/envs/tt"
