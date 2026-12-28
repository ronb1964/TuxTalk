"""Preferences' number boxes are named for a screen reader by the words
beside them: the hands-free seconds and Power Saving's minutes were read
with no name at all."""
import gi
import pytest

gi.require_version("Atk", "1.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Atk, Gtk  # noqa: E402

from gtk_text import find  # noqa: E402


def _labelled_by(widget):
    """The text of the label a screen reader names *widget* by, or None."""
    relation = widget.get_accessible().ref_relation_set().get_relation_by_type(
        Atk.RelationType.LABELLED_BY)
    if relation is None:
        return None
    return [target.get_name() for target in relation.get_target()]


@pytest.mark.parametrize("words, heard", [
    ("seconds of silence", "Seconds of silence before hands-free stops"),
    ("minutes without dictating", "minutes without dictating")])
def test_each_number_box_is_named_by_the_words_beside_it(prefs_window, words, heard):
    window = prefs_window()
    label = find(window.window, Gtk.Label, words)
    spin = next(child for child in label.get_parent().get_children()
                if isinstance(child, Gtk.SpinButton))
    assert _labelled_by(spin) == [heard]


def test_each_tab_is_read_by_its_name_without_the_icon(prefs_window):
    """The icon is for the eye: read out, "System" was "hammer and wrench
    System", and the release VMs couldn't find a tab by its name."""
    notebook = prefs_window().notebook
    tabs = [Atk.Object.ref_accessible_child(notebook.get_accessible(), n)
            for n in range(notebook.get_n_pages())]
    assert [tab.get_role() for tab in tabs] == [Atk.Role.PAGE_TAB] * len(tabs)
    assert [tab.get_name() for tab in tabs] == [
        "Dictation", "Sound", "Text", "Words", "Labs", "Stats", "System"]


def test_the_line_saying_what_a_setting_does_is_read_with_it(prefs_window):
    """A screen reader on a dropdown or tickbox hears its name, then the
    dim line under it, as a sighted person reads them together."""
    from gtk_text import widgets
    from tuxtalk.prefs.tab import description
    window = prefs_window()
    named = [w for w in widgets(window.window)
             if w.get_style_context().has_class("setting-name")]
    assert len(named) >= 15
    for widget in named:
        control = widget.get_mnemonic_widget() if isinstance(widget, Gtk.Label) else widget
        line = next((w for w in widget.get_parent().get_children()
                     if w.get_style_context().has_class("setting-description")), None)
        assert description(control or widget) == (line.get_text() if line else "")
