"""What TuxTalk says when a dictation didn't reach the window, by how its
delivery ended (delivery.inject_text's outcome): a title for the notification
and the sentence under it, and the label a password field gets over the
window.
"""
from tuxtalk.i18n import ntr, tr
from tuxtalk.hotkeys.modifier_hotkeys import HELD_LIMIT_S

PASSWORD_FIELD_LABEL = tr("TuxTalk doesn't type into password fields")
PASSWORD_FIELD_TITLE = tr("Not typed into a password field")
PASSWORD_FIELD_NOTICE = tr("TuxTalk doesn't type into password fields, so it stopped there. "
                           "Type the password on the keyboard.")

# The text is in Recent Dictations by then (it's saved before injection
# starts), unless a password field refused it (last_dictation.unsay) or it
# couldn't be saved (NOT_SAVED).
TITLES = {
    "failed": tr("Couldn't type the dictation"),
    "partial": tr("Only part of the dictation was typed"),
    "password_field": PASSWORD_FIELD_TITLE,
    "key_held": tr("Typing stopped: a dictation key stayed down"),
    "moved": tr("Not typed: the window changed while waiting"),
}
NOTICES = {
    "failed": tr("It's saved in Recent Dictations in the TuxTalk menu: click it to copy, "
                 "then paste with Ctrl+V."),
    "partial": tr("The whole text is saved in Recent Dictations in the TuxTalk menu: click "
                  "it to copy, then paste with Ctrl+V."),
    # Said its own way, with a label over the window (notices.password_field_refused).
    "password_field": PASSWORD_FIELD_NOTICE,
    "key_held": ntr("Right Ctrl or Right Alt read as held down for {seconds} second, and the "
                    "text would have gone in as shortcuts. It's saved in Recent Dictations in "
                    "the TuxTalk menu: click it to copy, then paste with Ctrl+V.",
                    "Right Ctrl or Right Alt read as held down for {seconds} seconds, and the "
                    "text would have gone in as shortcuts. It's saved in Recent Dictations in "
                    "the TuxTalk menu: click it to copy, then paste with Ctrl+V.",
                    int(HELD_LIMIT_S)).format(seconds=f"{HELD_LIMIT_S:g}"),
    "moved": tr("Another window or a password field took the focus before the text went in. "
                "It's saved in Recent Dictations in the TuxTalk menu: click it to copy, then "
                "paste with Ctrl+V."),
}
# In place of a NOTICES sentence where the dictation couldn't be saved in
# Recent Dictations either (a full runtime folder): the title says what
# happened, and this that there's no copy to paste.
NOT_SAVED = tr("There isn't a copy in Recent Dictations either: say it again.")
# Where the list couldn't be read to tell: the copy may be there once it can.
NOT_CHECKED = tr("TuxTalk couldn't check Recent Dictations for a copy: if there isn't one, "
                 "say it again.")


def key_not_pressed(key: str) -> tuple[str, str]:
    """(title, sentence) for a said "press enter" or "press tab" whose key a
    dictation key stuck down kept back. The text is in the box."""
    name = key.title()
    return (tr("{key} not pressed: a dictation key stayed down").format(key=name),
            ntr("Right Ctrl or Right Alt read as held down for {seconds} second, and {key} "
                "would have gone in as a shortcut. The text is in the box: press {key} "
                "yourself when you're ready.",
                "Right Ctrl or Right Alt read as held down for {seconds} seconds, and {key} "
                "would have gone in as a shortcut. The text is in the box: press {key} "
                "yourself when you're ready.", int(HELD_LIMIT_S)).format(
                    seconds=f"{HELD_LIMIT_S:g}", key=name))
