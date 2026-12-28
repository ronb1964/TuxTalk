"""Show me tours: each is a few steps with a practice box, ticked off when
what's typed there shows the step worked, and opened from the setting it
teaches and from Help."""
import re

import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from gtk_text import tree_text, widgets  # noqa: E402
from tuxtalk import config  # noqa: E402
from tuxtalk.help import text as help_text, tours  # noqa: E402


@pytest.fixture
def tour_window(monkeypatch):
    """A tour's window, built but not shown, from default settings."""
    monkeypatch.setattr(config, "load_config", config.Settings)
    opened = []

    def open_tour(name):
        window = tours.TourWindow(tours.tours()[name])
        opened.append(window)
        return window
    yield open_tour
    for window in opened:
        window.window.destroy()


def _type(window, text):
    buffer = window.practice.get_buffer()
    buffer.insert(buffer.get_end_iter(), text)


@pytest.mark.parametrize("name", sorted(tours.tours()))
def test_every_tour_has_steps_whose_checks_can_run(name):
    tour = tours.tours()[name]
    assert tour.title and tour.steps
    for step in tour.steps:
        assert step.title and step.text
        if step.check and step.check != tours.CHANGED:
            re.compile(step.check)


def test_a_tour_names_the_users_own_keys(monkeypatch):
    """Like Help, never a fixed F8 to someone who picked F6."""
    monkeypatch.setattr(config, "load_config",
                        lambda: config.Settings(hotkey="F6", toggle_hotkey="F7"))
    first = tours.tours()["first_dictation"]
    assert "<b>F6</b>" in first.steps[0].text and "<b>F7</b>" in first.steps[2].text


def test_a_step_is_ticked_off_once_the_practice_box_shows_it_worked(tour_window):
    window = tour_window("first_dictation")
    assert not window.worked.get_visible()
    _type(window, "this is my first dictation")
    assert not window.worked.get_visible()
    _type(window, ".")
    assert window.worked.get_visible()
    assert window.next.get_style_context().has_class("suggested-action")


def test_only_whats_typed_during_a_step_counts_for_it(tour_window):
    """The first step's sentence ends with a period; the second wants a comma
    and a new line of its own."""
    window = tour_window("first_dictation")
    _type(window, "Dear Sam,\nthanks.")
    window.next.clicked()
    assert not window.worked.get_visible()
    _type(window, " Dear Sam,\nthanks.")
    assert window.worked.get_visible()


def test_a_screen_reader_hears_the_step_and_that_it_worked_with_the_box(tour_window):
    """The focus stays in the practice box, so what it says is all Orca reads."""
    window = tour_window("first_dictation")
    described = window.practice.get_accessible().get_description
    assert window.step.title in described() and "worked" not in described()
    _type(window, "this is my first dictation.")
    assert described().endswith("That worked.")


def test_tab_leaves_the_practice_box_for_the_buttons(tour_window):
    assert not tour_window("first_dictation").practice.get_accepts_tab()


def test_a_rewrite_counts_for_a_step_that_changes_the_text():
    """A voice edit replaces the message instead of adding to it."""
    step = tours.Step("Change it", "...", tours.CHANGED)
    assert tours.passed(step, "tell him it's late", "Just a heads-up: it's running late.")
    assert not tours.passed(step, "same", "same")


def test_next_always_works_and_done_closes_on_the_last_step(tour_window):
    window = tour_window("first_dictation")
    closed = []
    window.window.connect("destroy", lambda _w: closed.append(True))
    assert not window.back.get_sensitive()
    for _step in window.tour.steps[:-1]:
        assert window.next.get_label() == "_Next"
        window.next.clicked()
    assert window.back.get_sensitive() and window.next.get_label() == "_Done"
    window.next.clicked()
    assert closed


def test_a_tour_whose_setting_is_off_says_where_to_turn_it_on(tour_window):
    window = tour_window("voice_editing")
    shown = " ".join(w.get_text() for w in widgets(window.window) if isinstance(w, Gtk.Label))
    assert "Turn on Voice editing, in Preferences → Labs first" in shown


def test_every_tour_link_in_help_opens_a_tour():
    links = set()
    for _title, text in help_text.tabs():
        links |= set(re.findall(r'href="tour:(\w+)"', text))
    assert links and links <= set(tours.tours())


def test_help_opens_a_tour_from_its_link(monkeypatch):
    from tuxtalk.help import dialog as help_dialog
    opened = []
    monkeypatch.setattr(tours, "show", opened.append)
    assert help_dialog._on_link(None, "tour:hands_free") is True
    assert opened == ["hands_free"]


@pytest.mark.parametrize("name, tour", [
    ("Show me hands-free", "hands_free"),
    ("Show me voice editing", "voice_editing"),
])
def test_the_setting_a_tour_teaches_has_its_show_me_button(prefs_window, monkeypatch, name, tour):
    opened = []
    monkeypatch.setattr(tours, "show", opened.append)
    window = prefs_window()
    [button] = [w for w in widgets(window.window)
                if isinstance(w, Gtk.Button) and w.get_accessible().get_name() == name]
    button.clicked()
    assert opened == [tour]


@pytest.mark.parametrize("options, offered", [
    ({}, True),
    ({"needs_restart": True}, False),      # no dictating until the restart
    ({"model_ready": False}, False),       # nor without a speech model
])
def test_setup_complete_offers_a_first_dictation_ticked(setup_complete, options, offered):
    from tuxtalk.first_run import setup_complete_dialog
    shown = setup_complete(**options)
    assert ("Next, try a first dictation in a practice box" in shown) == offered
    assert setup_complete_dialog.show_setup_complete_dialog(**options) == offered


def test_after_setup_the_first_dictation_opens_once_dictation_is_on(monkeypatch):
    """Once the service says it's ready, which listens for the keys: on a
    timer, a slow computer's model was still loading and the practice
    key did nothing. And setup marks this release's What's new seen, so a
    new user isn't shown it."""
    import types
    from tuxtalk.tray import control, startup_notices, tray
    from tuxtalk.install import menu_cache
    from tuxtalk.help import whats_new
    from tuxtalk.first_run import marker as first_run_marker
    timers, happened = [], []

    def timeout_add(ms, fn, *args):
        timers.append((ms, len(timers), fn, args))
    fake_tray = types.SimpleNamespace(
        onboarding_in_progress=True, refresh_menu=lambda: None,
        show_menu_window_if_no_tray=lambda: False,
        _auto_start_service=lambda delay: timeout_add(delay, lambda: happened.append("service")))
    monkeypatch.setattr(first_run_marker, "mark_first_run_complete", lambda: None)
    monkeypatch.setattr(menu_cache, "refresh_menu_cache", lambda: None)
    monkeypatch.setattr(tray.GLib, "timeout_add", timeout_add)
    monkeypatch.setattr(startup_notices, "offer_a11y_switch", lambda parent=None: None)
    monkeypatch.setattr(whats_new, "mark_seen", lambda: happened.append("seen"))
    monkeypatch.setattr(tours, "show", lambda name: happened.append(name))
    tray._finish_first_run(fake_tray, {"continue": True, "practice": True})
    for _ms, _n, fn, args in sorted(timers):
        fn(*args)
    assert happened == ["seen", "service"]
    vars(fake_tray).update(_check_pid_is_service=lambda pid: True,
                           _waiting_start=control.WaitingStart())
    for _ in range(2):          # a service restarted later doesn't bring it again
        tray.DictationTray.service_ready(fake_tray, 4242)
    assert happened == ["seen", "service", "first_dictation"]


def test_the_first_dictation_tour_asks_for_the_command_languages_words(monkeypatch):
    """With voice commands in German, the tour asked for "comma" and
    "period", which a German speaker may not say: it asks for Komma, neue
    Zeile and Punkt."""
    from tuxtalk import config
    from tuxtalk.help import text as help_text
    monkeypatch.setattr(config, "load_config", lambda: config.Settings(command_language="de"))
    page = help_text.filled_page("tours")
    assert "liebe Sam Komma neue Zeile danke für deine Hilfe Punkt" in page
    assert "comma" not in page.split("# hands_free")[0]


def test_with_holding_off_help_and_the_tours_name_the_tap_key_and_say_so(monkeypatch):
    monkeypatch.setattr(config, "load_config",
                        lambda: config.Settings(hotkey="", toggle_hotkey="F7"))
    note = "Where this says to hold F7 and let go, tap it"
    assert "<b>F7</b>" in tours.tours()["first_dictation"].steps[0].text
    assert "F8" not in str(tours.tours()) + str(help_text.tabs())
    assert note in dict(help_text.tabs())["Start Here"]
    window = tours.TourWindow(tours.tours()["first_dictation"])
    try:
        assert note in " ".join(tree_text(window.window))
    finally:
        window.window.destroy()


def test_with_tapping_off_help_says_tapping_and_hands_free_need_the_key(monkeypatch):
    monkeypatch.setattr(config, "load_config",
                        lambda: config.Settings(hotkey="F6", toggle_hotkey=""))
    assert "Tap-to-start key is off" in dict(help_text.tabs())["Start Here"]
    assert "F9" not in str(tours.tours()) + str(help_text.tabs())


def test_the_note_on_an_off_key_is_found_by_helps_search(monkeypatch):
    from tuxtalk.help import search
    monkeypatch.setattr(config, "load_config",
                        lambda: config.Settings(hotkey="", toggle_hotkey="F7"))
    assert any("Hold-to-talk key is off" in entry.text for entry in search.index(help_text.tabs()))


def test_commands_say_how_to_dictate_them_with_holding_off(monkeypatch):
    """The Commands tab and the Voice Commands window ask to hold the key."""
    from tuxtalk.help import voice_commands_dialog
    monkeypatch.setattr(config, "load_config",
                        lambda: config.Settings(hotkey="", toggle_hotkey="F9"))
    note = "Where this says to hold F9 and let go, tap it"
    assert note in next(page for title, page in help_text.tabs() if title.startswith("Commands"))
    window = voice_commands_dialog.show_voice_commands_dialog()
    try:
        assert note in " ".join(tree_text(window))
    finally:
        window.destroy()


def test_on_the_flatpak_help_sends_nobody_to_dropdowns_that_are_hidden(monkeypatch):
    """The desktop holds the keys there, and calls the tap one Toggle."""
    said = "Switch the other off"
    assert said in dict(help_text.tabs())["Start Here"]
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")
    pages = dict(help_text.tabs())
    assert said not in pages["Start Here"] and "{one_key_tip}" not in pages["Start Here"]
    assert "your Toggle key" in pages["Start Here"]
    assert "your Tap-to-start key" not in str(pages)
