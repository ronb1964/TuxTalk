"""Which new dictation keys GNOME or COSMIC already uses for a shortcut of its
own, for Preferences to say after a change.

KDE says so itself when TuxTalk asks it to hold a key back
(kwin_hotkeys.refused_since), and ctrl_space_clashes knows who else takes
Ctrl+Space. On GNOME a key the desktop also binds does both jobs; on COSMIC
it isn't held back from the app either (cosmic_hotkeys.claim skips it). Only
the desktop's own settings can be read: apps' shortcuts can't
(dictation_keys.warning says so).
"""
from dataclasses import dataclass

from tuxtalk.shortcuts import cosmic_hotkeys, gnome_shortcuts
from tuxtalk.desktop import detect as desktop_detect
from tuxtalk.hotkeys.dictation_keys import CTRL_SPACE, shown_name
from tuxtalk.shortcuts.hotkey_claims import qt_key_sequence
from tuxtalk.i18n import tr

# The longest clashes() can take.
LOOKUP_BUDGET_S = gnome_shortcuts.LOOKUP_BUDGET_S


@dataclass(frozen=True)
class ShortcutClash:
    """*desktop* binds dictation *key* to its shortcut *setting* ("" when
    unnamed), which is changed *where*."""
    desktop: str
    key: str
    setting: str
    where: str

    def title(self) -> str:
        """The title of the question Preferences asks."""
        return tr("{desktop} already uses {key}").format(desktop=self.desktop,
                                                         key=shown_name(self.key))

    def paragraph(self) -> str:
        """What Preferences says about it."""
        if self.setting:
            text = tr("{desktop} already uses {key} for one of its shortcuts ({setting}), so "
                      "pressing it may do that as well as dictating. Pick another key, or "
                      "change that shortcut in {where}.")
        else:
            text = tr("{desktop} already uses {key} for one of its shortcuts, so pressing it "
                      "may do that as well as dictating. Pick another key, or change that "
                      "shortcut in {where}.")
        return text.format(desktop=self.desktop, key=shown_name(self.key), setting=self.setting,
                           where=self.where)


def _binding(name: str):
    """(frozenset of modifiers, key in lower case) for dictation key *name*,
    as both desktops spell it, or None for one no desktop can bind."""
    sequence = qt_key_sequence(name)
    if not sequence:
        return None
    mods, key = cosmic_hotkeys.binding(sequence)
    return frozenset(mods), key.lower()


def clashes(names) -> list:
    """A ShortcutClash for each dictation key in *names* this desktop binds."""
    desktop = desktop_detect.get_desktop_environment()
    # On GNOME, ctrl_space_clashes already names GNOME's own Ctrl+Space.
    bindings = {binding: name for binding, name in
                ((_binding(name), name) for name in names
                 if name and (name != CTRL_SPACE or desktop != "gnome"))
                if binding}
    if not bindings:
        return []
    if desktop == "gnome":
        taken = gnome_shortcuts.taken()
        return [ShortcutClash("GNOME", name, taken[binding],
                              tr("Settings, Keyboard, View and Customize Shortcuts"))
                for binding, name in bindings.items() if binding in taken]
    if desktop == "cosmic":
        taken = cosmic_hotkeys.others_bindings()
        return [ShortcutClash("COSMIC", name, "", tr("COSMIC Settings, Keyboard, Shortcuts"))
                for binding, name in bindings.items() if binding in taken]
    return []
