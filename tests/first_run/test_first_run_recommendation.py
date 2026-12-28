"""First run recommends one complete setup instead of asking about CUDA.

One card says what will be set up, model and graphics card included (AMD and
Intel too), and Other options change it with every choice explained.
"""
import pytest

import gi
from gi.repository import Gtk

from gtk_text import find, widgets
from tuxtalk.engines import recommend as r
from tuxtalk.first_run import welcome_dialog as wd


@pytest.fixture
def dialog(welcome_window):
    return welcome_window


@pytest.fixture
def card(welcome_window):
    return welcome_window.setup_card


def test_card_shows_the_recommendation(card):
    s = card.setup()
    assert (s.model, s.device) == ("parakeet-v3", "vulkan")
    assert "Parakeet on your NVIDIA GeForce RTX 4070 SUPER" in card.title.get_text()
    assert card.for_languages.get_text() == "For English."


def test_changing_the_language_updates_the_card(card):
    card.lang_combo.set_active_id("ja")
    s = card.setup()
    assert s.model == "large-v3" and "Whisper Large-v3" in card.title.get_text()
    assert not card.model_radios["parakeet-v3"].get_sensitive()


def test_unticking_the_graphics_card_uses_the_processor(card):
    card.gpu_check.set_active(False)
    assert card.setup().device == "cpu"
    assert "processor" in card.title.get_text()


def test_run_result_carries_the_setup(dialog, monkeypatch):
    monkeypatch.setattr(dialog.dialog, "run", lambda: Gtk.ResponseType.OK)
    monkeypatch.setattr(wd, "fade_in", lambda window: None)
    result = dialog.run()
    assert (result["model"], result["device"], result["dictation_language"],
            result["auto_languages"]) == ("parakeet-v3", "vulkan", "en", "")
    assert "download_cuda" not in result and "use_vulkan" not in result


def _button(card, label):
    return find(card, Gtk.Button, label)


def test_a_second_language_is_asked_for_on_the_card(card):
    """Nobody found Several languages in Preferences (#71, #77): the card
    asks, without opening anything, and the setup fits both languages."""
    another = _button(card, "Speak another language too?")
    assert another.get_mapped() and not card.options_fold.is_open()
    another.clicked()
    assert not another.get_visible() and _button(card, "Add another").get_visible()
    assert card.for_languages.get_text() == "For English."       # nothing picked yet
    card.more[0].set_active_id("bg")
    assert card.for_languages.get_text() == "For English and Bulgarian."
    assert card.result()["auto_languages"] == "en,bg"
    assert card.setup().model == "parakeet-v3"
    _button(card, "Add another").clicked()
    card.more[1].set_active_id("ja")
    assert card.setup().model == "large-v3"
    assert "Parakeet doesn't understand Japanese" in card.explanation.get_text()
    assert not card.model_radios["parakeet-v3"].get_sensitive()


def test_removing_the_last_extra_language_asks_again(card):
    _button(card, "Speak another language too?").clicked()
    card.more[0].set_active_id("de")
    _button(card, "Remove").clicked()
    assert card.languages() == ("en",) and card.result()["auto_languages"] == ""
    assert _button(card, "Speak another language too?").get_visible()
    assert not _button(card, "Add another").get_visible()


def test_the_language_dictated_in_isnt_counted_twice(card):
    _button(card, "Speak another language too?").clicked()
    card.more[0].set_active_id("en")
    assert card.languages() == ("en",)
    assert card.for_languages.get_text() == "For English."


def test_the_extra_language_dropdowns_have_a_name_a_screen_reader_reads(card):
    _button(card, "Speak another language too?").clicked()
    assert card.more[0].get_accessible().get_name() == "Another language you dictate in"


def test_each_remove_button_names_its_language_to_a_screen_reader(card):
    """Listed together, every one said "Remove this language"."""
    _button(card, "Speak another language too?").clicked()
    _button(card, "Add another").clicked()
    card.more[0].set_active_id("de")
    card.more[1].set_active_id("ja")
    names = sorted(w.get_accessible().get_name() for w in widgets(card)
                   if isinstance(w, Gtk.Button) and w.get_label() == "Remove")
    assert names == ["Remove German", "Remove Japanese"]


def test_first_run_never_mentions_cuda(dialog):
    from gtk_text import tree_text
    assert not [text for text in tree_text(dialog.dialog) if "CUDA" in text]


def test_options_button_says_what_can_be_changed(dialog):
    """A plain "Other options" expander or a small "change" link on the card
    is easy to miss, so one button names the choices."""
    fold = dialog.setup_card.options_fold
    assert fold.button.get_label() == "Change language, model or graphics card"
    assert "<a href" not in dialog.setup_card.explanation.get_label()
    assert not fold.is_open()
    fold.button.clicked()
    assert fold.is_open()
    assert fold.button.get_label() == "Hide language, model and graphics card"


def test_set_it_up_is_pinned_outside_the_scroll(dialog):
    """Inside the scrolling area, KDE's title bar would leave "Set it up" cut
    off at the window's bottom edge until the user scrolled. Pinned below it,
    the button is always on screen whole."""
    button = find(dialog.dialog, Gtk.Button, "Set it up")
    assert button.get_ancestor(Gtk.ScrolledWindow) is None


@pytest.fixture
def flatpak(monkeypatch):
    monkeypatch.setenv("FLATPAK_ID", "io.github.ronb1964.TuxTalk")


def test_flatpak_footer_no_longer_promises_a_model_choice(flatpak, welcome_window):
    """The model is chosen on this screen; there is no later picker."""
    from gtk_text import shown_text, tree_text
    assert not [text for text in tree_text(welcome_window.dialog) if "choose your speech model" in text]
    assert [text for text in shown_text(welcome_window.dialog)
            if "downloads your speech model, then starts" in text]


def test_no_pulse_timer_without_anything_to_pulse(dialog, monkeypatch):
    """With no extension checkbox and no Flatpak warning there is nothing to
    pulse. A timer that stops itself at once and is then removed again when
    the window closes makes GLib warn "Source ID … was not found"."""
    started, removed = [], []
    monkeypatch.setattr(wd.GLib, "timeout_add", lambda *a: started.append(a) or 7)
    monkeypatch.setattr(wd.GLib, "source_remove", lambda sid: removed.append(sid))
    monkeypatch.setattr(dialog.dialog, "run", lambda: Gtk.ResponseType.OK)
    monkeypatch.setattr(wd, "fade_in", lambda window: None)
    assert dialog._pulse_targets() == []
    dialog.run()
    assert not any(a[1] == dialog._pulse_step for a in started)
    assert removed == []


@pytest.mark.parametrize("animations", [True, False])
def test_the_extension_tickbox_glows_steady_with_animations_off(welcome_screen, monkeypatch,
                                                                 animations):
    """With the desktop's reduced motion on, the tickbox still throbbed 20
    times a second for as long as the window was open."""
    window = welcome_screen(gnome=True)
    assert window.extension_check is not None
    window.extension_check.set_active(False)        # a ticked box doesn't pulse
    started = []
    monkeypatch.setattr(wd, "animations_on", lambda: animations)
    monkeypatch.setattr(wd.GLib, "timeout_add", lambda *a: started.append(a) or 7)
    monkeypatch.setattr(wd.GLib, "source_remove", lambda sid: None)
    monkeypatch.setattr(window.dialog, "run", lambda: Gtk.ResponseType.OK)
    monkeypatch.setattr(wd, "fade_in", lambda window: None)
    window.run()
    pulsing = any(a[1] == window._pulse_step for a in started)
    assert pulsing is animations
    if not animations:
        assert window.extension_check.get_style_context().has_class("pulse-4")


def test_the_card_shows_on_a_computer_with_nothing_to_fix(welcome_screen):
    """KDE, AMD or Intel graphics, typing and audio already working: the card
    must not sit inside a section shown only for GNOME, NVIDIA or something
    to fix, or the user is never asked their language or offered their
    graphics card."""
    d = welcome_screen(card=r.Hardware("AMD Radeon 780M", False), language="de")
    assert d.setup_card is not None and d.setup_card.languages() == ("de",)
    assert d.setup_card.setup().model


def test_the_language_dropdown_is_named_by_its_label(dialog):
    """A screen reader read it as an unnamed dropdown: "I dictate in" sat
    beside it untied."""
    gi.require_version("Atk", "1.0")
    from gi.repository import Atk
    relations = dialog.setup_card.lang_combo.get_accessible().ref_relation_set()
    labelled_by = relations.get_relation_by_type(Atk.RelationType.LABELLED_BY)
    assert labelled_by is not None
    assert [label.get_name() for label in labelled_by.get_target()] == ["I dictate in"]
