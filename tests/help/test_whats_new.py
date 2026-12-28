"""What's new: once after an update to a release with news, never to a new
user, and each item's button opens what it names."""
import os

import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from gtk_text import widgets  # noqa: E402
from tuxtalk.first_run import marker as first_run_marker  # noqa: E402
from tuxtalk.help import tours, whats_new  # noqa: E402


@pytest.fixture
def updated(monkeypatch):
    """Someone set up long ago, now on 0.29.1, last shown 0.28's news; no
    window is really shown."""
    monkeypatch.setattr(whats_new, "__version__", "0.29.1")
    monkeypatch.setattr(first_run_marker, "is_first_run", lambda: False)
    shown = []
    monkeypatch.setattr(Gtk.Window, "show_all", lambda window: shown.append(window))
    os.makedirs(os.path.dirname(whats_new._seen_path()), exist_ok=True)
    with open(whats_new._seen_path(), "w") as f:
        f.write("0.28")
    yield shown
    for window in shown:
        window.destroy()


def test_its_shown_once_after_an_update(updated):
    assert whats_new.show_once() is True
    assert whats_new.show_once() is False
    assert len(updated) == 1


def test_someone_upgrading_from_before_it_existed_sees_it(updated):
    os.remove(whats_new._seen_path())
    assert whats_new.due() == whats_new.NEWS["0.29"]


def test_a_new_user_doesnt_see_it(updated, monkeypatch):
    """Setup marks the release seen: a first day is hold the key, talk, let go."""
    whats_new.mark_seen()
    assert whats_new.show_once() is False
    monkeypatch.setattr(first_run_marker, "is_first_run", lambda: True)
    os.remove(whats_new._seen_path())
    assert whats_new.show_once() is False


def test_a_release_with_no_news_shows_nothing(updated, monkeypatch):
    monkeypatch.setattr(whats_new, "__version__", "9.0.0")
    assert whats_new.show_once() is False


def test_it_doesnt_take_the_keyboard_from_a_dictation(updated):
    whats_new.show_once()
    assert not updated[0].get_focus_on_map()


def test_escape_closes_it(updated):
    whats_new.show_once()
    closed = []
    updated[0].connect("destroy", lambda _w: closed.append(True))
    event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
    event.keyval = Gdk.KEY_Escape
    updated[0].emit("key-press-event", event)
    assert closed


@pytest.mark.parametrize("item", [i for news in whats_new.NEWS.values() for i in news],
                         ids=lambda item: item.title)
def test_each_items_button_opens_what_it_names(item, monkeypatch, prefs_window):
    opened = []
    monkeypatch.setattr(tours, "show", lambda name: opened.append(("tour", name)))
    monkeypatch.setattr(whats_new, "launch_preferences",
                        lambda tab: opened.append(("preferences", tab)))
    window = whats_new.window((item,))
    [button] = [w for w in widgets(window) if isinstance(w, Gtk.Button)
                and w.get_label() == item.button]
    # A screen reader going button to button hears more than "Go there".
    assert button.get_accessible().get_description() == item.title
    button.clicked()
    window.destroy()
    assert opened == [item.opens]
    kind, name = item.opens
    if kind == "tour":
        assert name in tours.tours()
    else:
        assert prefs_window().select_tab(name)
