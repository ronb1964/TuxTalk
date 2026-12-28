"""Help's pages, filled in for this computer; help/dialog.py shows them,
each topic a card. The words are in help/pages/<page>.txt, one file a page, so
Help can grow without this file growing: Pango markup with marks where
cards begin ("#" the title, "##" a feature, "###" a card; help_outline
reads them) and {placeholders} this module fills in (_values). Lines are
broken by hand at about 85 characters, and flow on to the card's width.

Help is sorted by what you're doing (chatting, writing, in a terminal,
hands-free, fixing mistakes, something wrong), not by feature, so it can be
opened with a situation in mind; Tips gathers the practical advice. Labs
features are explained where they're used, marked as Labs. Each section
starts with what to do, then what's optional, then what to try if it
doesn't work. Keys are named as the
settings have them ({hold}, {toggle}), never a fixed F8.

The text is format-aware: TuxTalk ships as a Flatpak, an AppImage, and
.deb/.rpm/AUR packages, and some instructions differ (hotkeys, typing method,
file paths, updates, troubleshooting). Rather than maintain separate help files,
this branches on how TuxTalk is installed: the same runtime detection
(FLATPAK_ID / get_install_type) that onboarding, Preferences, and the updater
use. Change it once, every format stays correct.
"""
import os

from gi.repository import GLib

from tuxtalk.ai import download as ai_download
from tuxtalk import config
from tuxtalk.help import outline as help_outline
from tuxtalk.hotkeys.dictation_keys import CTRL_SPACE, shown_name, switched_off
from tuxtalk.engines.cuda_download import DOWNLOAD_SIZE_TEXT as CUDA_SIZE_TEXT
from tuxtalk.i18n import help_tr, tr
from tuxtalk.package_files import package_file
from tuxtalk.engines.whisper_vulkan import ENGINE_SIZE_TEXT

# Where the Help window's feedback link goes; the Setup Complete screen
# points to the same page.
FEEDBACK_URL = "https://github.com/ronb1964/TuxTalk/discussions"
ISSUES_URL = "https://github.com/ronb1964/TuxTalk/issues"
# A link in Help that opens Report a Problem instead of a web page.
REPORT_LINK = "tuxtalk:report"
# The section that opens with a Report a Problem button (help_dialog), and
# the button and the line beside it, which Help's search finds too.
PROBLEMS_TITLE = tr("Problems")
REPORT_BUTTON = tr("Report a Problem…")
REPORT_NOTE = tr("Gathers what helps find a problem: your system, your settings and the end of "
                 "TuxTalk's log. You see all of it first, then copy it, save it, or open a "
                 "GitHub issue with it.")
# Help's Commands tab is drawn as cards (commands_cards): its intro here, the
# cards from commands_reference, then filled_page("commands_examples").
COMMANDS_TITLE = tr("Commands")


def install_facts():
    """Format-specific strings the help text interpolates. One place to keep the
    Flatpak vs non-Flatpak differences straight."""
    is_flatpak = bool(os.environ.get("FLATPAK_ID"))
    from tuxtalk.config import APP_ID as app_id
    if is_flatpak:
        cfg_dir = f"~/.var/app/{app_id}/config/tuxtalk/"
        cache_dir = f"~/.var/app/{app_id}/cache/huggingface/"
    else:
        cfg_dir = "~/.config/tuxtalk/"
        cache_dir = "~/.cache/huggingface/"
    return {
        "is_flatpak": is_flatpak,
        "cfg_dir": cfg_dir,
        "cache_dir": cache_dir,
        "log_path": cfg_dir + "tuxtalk.log",
    }


def _keys(is_flatpak):
    """(hold, toggle, paste, preferences) as Help names them: the keys in the
    settings, so Help never says F8 to someone who picked F6. On the Flatpak
    the desktop assigns the two dictation keys and there are no Paste Last
    or Preferences shortcuts. A key left blank (setup closed early) isn't
    listened for, so Help doesn't name F8 or F9 for it. With holding switched
    off, the tap key stands where Help says to hold one, which the note above
    that text explains (hold_off_note)."""
    hold = tr("your Hold-to-talk key")
    if is_flatpak:
        # What the desktop's list of shortcuts calls it: "Toggle dictation".
        return hold, tr("your Toggle key"), "", ""
    toggle = tr("your Tap-to-start key")
    from tuxtalk.config import load_config
    cfg = load_config()
    return (cfg.hotkey or cfg.toggle_hotkey or hold, cfg.toggle_hotkey or toggle,
            cfg.paste_last_hotkey,
            cfg.preferences_hotkey)


def holding_off(hold, toggle) -> bool:
    """Whether holding to talk is switched off beside a tap key. Never on the
    Flatpak, whose keys the desktop holds, whatever the settings say."""
    return not os.environ.get("FLATPAK_ID") and switched_off(hold, toggle)


def hold_off_note(hold, toggle) -> str:
    """What to do where a text says to hold a key, for someone whose hold key
    is switched off beside the tap key *toggle*; "" while it's on. Plain text."""
    if not holding_off(hold, toggle):
        return ""
    return tr("Your Hold-to-talk key is off. Where this says to hold {key} and let go, "
              "tap it, talk, and tap it again.").format(key=shown_name(toggle))


def off_key_note(template: str, says_hold: bool = False) -> str:
    """Markup to show with *template*, a Help page or tour not yet filled in:
    what it says about a dictation key that is switched off. "" when it names
    none, and on the Flatpak, whose keys the desktop holds. *says_hold*: it
    says to hold the key in words, without naming it."""
    if os.environ.get("FLATPAK_ID"):
        return ""
    cfg = config.load_config()
    notes = []
    if says_hold or "{hold}" in template:
        notes.append(hold_off_note(cfg.hotkey, cfg.toggle_hotkey))
    if "{toggle}" in template and switched_off(cfg.toggle_hotkey, cfg.hotkey):
        notes.append(tr("Your Tap-to-start key is off, so tapping it and hands-free by "
                        "double-tap don't work. Preferences → Dictation turns it on."))
    return GLib.markup_escape_text(" ".join(filter(None, notes)))


def _keep_talking(key) -> str:
    """Chatting's line on dictating more while a send counts down, with *key*
    as Help names it. A tap key has its own: its first tap only holds the
    send, and what's said then isn't recorded."""
    cfg = config.load_config()
    if holding_off(cfg.hotkey, cfg.toggle_hotkey):
        return tr("To keep talking, tap <b>{key}</b> during the wait to hold the send, then tap "
                  "it\n    again, talk, and tap once more. It's added after a space, and sent "
                  "when\n    you're done.").format(key=key)
    return tr("Hold <b>{key}</b> during the wait to keep talking. It's added after a space,\n"
              "    and sent when you're done.").format(key=key)


def _one_key_tip(is_flatpak) -> str:
    """Start Here's line on switching a dictation key off; none on the
    Flatpak, where Preferences has no dropdowns for the keys."""
    if is_flatpak:
        return ""
    return tr("Use only one of the two keys? Switch the other off: pick <b>None</b> for it in\n"
              "<b>Preferences → Dictation</b>.")


def _no_hotkey_tips(is_flatpak, keys_where):
    """What to try when no dictation key works, as Problems lists it. It
    differs completely by format: on the Flatpak the desktop assigns the keys.
    *keys_where* says where the keys are set."""
    if is_flatpak:
        return tr(
            "• On the Flatpak your keys are assigned by the desktop, not by TuxTalk.\n"
            "• Open {keys_where}\n  and make sure a key is set for both "
            "<b>Hold to talk</b> and <b>Toggle dictation</b>.\n"
            "• If the assign prompt never appeared on first run, choose Restart Service in the\n"
            "  TuxTalk menu and it will ask again.").format(keys_where=keys_where)
    return tr(
        "• Open <b>Preferences → System → System check</b>. If Typing setup says something\n"
        "  needs fixing, click its button. You'll be asked for your password once. TuxTalk's\n"
        "  hotkey helper then reads the keyboard and passes on only TuxTalk's keys and\n"
        "  shortcuts, with no restart needed.\n"
        "• On a system without systemd the helper can't be used, and TuxTalk joins you to\n"
        "  the \"input\" group instead. Then the computer needs a restart: logging out is\n"
        "  often not enough. Typing setup says when this applies.\n"
        "• Another app may use the same key: pick another in Preferences → Dictation and try\n"
        "  it with Test Hotkeys.\n"
        "• On many laptops and small keyboards the F-keys work only with Fn held. Hold Fn\n"
        "  with your key, or pick Right Ctrl, Right Alt, Scroll Lock or Left Ctrl+Space in\n"
        "  Preferences → Dictation: where a laptop has them, they need no Fn. Or pick Other key\n"
        "  or combination… there and press the keys you like, such as Alt+D.")


def _uninstall_text(is_flatpak):
    """Problems' Uninstalling card: Preferences' button, what it takes and
    keeps, and the terminal command for this install when TuxTalk won't open.
    The Flatpak is removed by Flatpak itself (install/uninstall.py turns it away)."""
    if is_flatpak:
        return tr("Flatpak removes the Flatpak: run <tt>flatpak uninstall --delete-data\n"
                  "io.github.ronb1964.TuxTalk</tt> in a terminal, or remove TuxTalk in your\n"
                  "software center.")
    from tuxtalk.tray.control import own_command
    command = GLib.markup_escape_text(own_command())
    return tr("<b>Preferences → System → Uninstall TuxTalk…</b> removes TuxTalk and\n"
              "everything it set up: the program, the hotkey helper and the typing permission,\n"
              "its own downloads (the graphics and AI engines, CUDA), start at login, the menu\n"
              "entry and the GNOME extension, and turns the desktop's accessibility off again if\n"
              "TuxTalk turned it on. It may ask for your password once. The speech and\n"
              "AI models sit in a download folder other apps share: they go only if you tick\n"
              "that box too. Your settings and Your Words stay unless you tick theirs, so\n"
              "installing again picks up where you left off. TuxTalk's log goes either way,\n"
              "since it can hold what you dictated.\n"
              "If TuxTalk won't open, <tt>{command} --uninstall</tt>\n"
              "in a terminal does the same.").format(command=command)


def _prefs_open(prefs_key):
    """Start Here's line on the Open Preferences key *prefs_key*, "" with none."""
    return tr(" <b>{key}</b> opens Preferences\n  from any window, the keyboard already "
              "in the box. While dictation is on,\n  apps don't get it (on GNOME that needs "
              "TuxTalk's extension, on Hyprland its\n  Lua config): if one of yours needs it, "
              "pick another in Preferences →\n  Dictation → Show more shortcuts.").format(
                  key=prefs_key) if prefs_key else ""


def _key_choice_tip(is_flatpak, keys_where):
    """The tip on picking a dictation key without Fn, or anywhere on the
    Flatpak, whose keys are set in *keys_where* (the desktop's settings)."""
    if is_flatpak:
        return tr("Pick a dictation key that's easy to reach in\n    {keys_where}.").format(
            keys_where=keys_where)
    return tr("Pick <b>Right Alt</b>, <b>Right Ctrl</b>, <b>Scroll Lock</b> or <b>Left "
              "Ctrl+Space</b> as your key in <b>Preferences →\n    Dictation</b>: on a laptop "
              "they need no Fn, where it has them. Where Right Alt is AltGr,\n    the list "
              "says which characters you'd lose, like @ or €. Or pick <b>Other key or\n    "
              "combination…</b> and press the keys you want, such as <b>Alt+D</b>.")


def _clipboard_privacy(is_flatpak):
    """Privacy's line on the clipboard; none on the Flatpak, which never pastes."""
    if is_flatpak:
        return ""
    return "\n" + tr(
        "Pasting puts a dictation on the clipboard, where it stays unless <b>Put back\n"
        "what I'd copied</b> is on. It's marked so a clipboard history that honours the\n"
        "mark (KDE's Klipper, GPaste, CopyQ, most GNOME clipboard extensions) doesn't keep\n"
        "it, with wl-clipboard 2.3 or newer (the AppImage, .deb and .rpm bring it).\n"
        "Clipboard Indicator, a GNOME extension, keeps it anyway. On GNOME with none of\n"
        "those running, TuxTalk's extension sets it unmarked, so no window flashes.\n"
        "To keep it off the clipboard entirely, pick <b>Keystroke Typing\n"
        "(No Clipboard)</b> in Preferences → Text → Fine-tuning → Text Injection.\n"
        "Voice editing still copies the text you select to read it, then puts your\n"
        "clipboard back.")


def _ctrl_space_line(keys):
    """Terminals' note on what Left Ctrl+Space costs, empty unless the hold or
    toggle key (the first two of *keys*) is that key."""
    if CTRL_SPACE not in keys[:2]:
        return ""
    return "\n" + tr(
        "  • With <b>Left Ctrl+Space</b> as your key, Ctrl+Space (and Right Ctrl+Space)\n"
        "    doesn't reach your apps while dictation is on, so code completion on it waits\n"
        "    until you turn dictation off. On a desktop where TuxTalk can't hold keys back\n"
        "    (anything but KDE, GNOME with the TuxTalk extension, COSMIC, Sway, Hyprland\n"
        "    with a Lua config and X11), the app gets Ctrl+Space as well.")


def tabs():
    """[(title, Pango markup)] for each of Help's sections, in order. For
    Commands it is the text over the cards, which help_dialog adds."""
    values = _values()
    return [(title, _noted(name, _shown(name).format(**values))) for title, name in _TABS]


def _noted(name: str, shown: str) -> str:
    """The filled page *shown* with page <*name*>'s off_key_note under its title."""
    # The Commands tab's intro says "hold your dictation key".
    note = off_key_note(page(name), says_hold=name == "commands_intro")
    if not note:
        return shown
    title, rest = shown.split("\n", 1)
    return f"{title}\n\n<b>{note}</b>\n{rest}"


def _mouse_tip(hold: str, is_flatpak: bool) -> str:
    """Tips' line on the mouse grid, with its line break; none on the
    Flatpak, which has no TuxTalk Labs to turn it on in."""
    if is_flatpak:
        return ""
    return tr("  • No mouse? Hold <b>{hold}</b>, say <b>mouse grid</b>, let go, then say a "
              "number and\n    <b>click</b> (Writing → The mouse).").format(hold=hold) + "\n"


# What the tours ask people to say, in the language voice commands are said
# in, so its "comma" and "period" work: (first dictation, commas and new
# lines, hands-free).
_TOUR_SENTENCES = {
    "en": ("this is my first dictation period",
           "dear Sam comma new line thanks for your help period",
           "I can talk without holding a key period"),
    "de": ("das ist mein erstes Diktat Punkt",
           "liebe Sam Komma neue Zeile danke für deine Hilfe Punkt",
           "ich kann ohne Taste sprechen Punkt"),
    "es": ("este es mi primer dictado punto",
           "querida Sam coma nueva línea gracias por tu ayuda punto",
           "puedo hablar sin mantener una tecla punto"),
    "fr": ("ceci est ma première dictée point",
           "chère Sam virgule à la ligne merci pour ton aide point",
           "je peux parler sans tenir de touche point"),
    "it": ("questa è la mia prima dettatura punto",
           "cara Sam virgola a capo grazie per il tuo aiuto punto",
           "posso parlare senza tenere premuto un tasto punto"),
    "pt": ("este é o meu primeiro ditado ponto",
           "querida Sam vírgula nova linha obrigado pela sua ajuda ponto",
           "posso falar sem segurar uma tecla ponto"),
    "bg": ("това е първата ми диктовка точка",
           "скъпа Сам запетая нов ред благодаря за помощта точка",
           "мога да говоря без да държа клавиш точка"),
    "ru": ("это моя первая диктовка точка",
           "дорогая Сэм запятая новая строка спасибо за помощь точка",
           "я могу говорить не удерживая клавишу точка"),
}


def _tour_values() -> dict:
    """The tours' sentences to say, for the command language set."""
    said = _TOUR_SENTENCES.get(config.load_config().command_language, _TOUR_SENTENCES["en"])
    return dict(zip(("say_first", "say_commas", "say_hands_free"), said, strict=True))


def _values():
    """What the sections' {placeholders} say on this computer."""
    f = install_facts()
    is_flatpak = f["is_flatpak"]
    keys = _keys(is_flatpak)
    hold, toggle, paste_key, prefs_key = (GLib.markup_escape_text(shown_name(k)) for k in keys)

    # --- format-aware phrasing --------------------------------------------------
    keys_where = (tr("your desktop's <b>System Settings → Keyboard → Shortcuts</b> "
                     "(find <b>TuxTalk</b> under Applications)") if is_flatpak
                  else tr("<b>Preferences → Dictation</b>"))

    # A desktop shortcut or script can run the toggle itself (tray/control.py).
    shortcut_line = ""
    if not is_flatpak:
        from tuxtalk.tray.control import shortcut_command
        shortcut_line = "\n\n" + tr(
            "### Your own shortcut\nA desktop shortcut or script can run "
            "<tt>{command}</tt> (or --start, --stop). "
            "It starts TuxTalk if needed and waits until the speech model is loaded.").format(
                command=GLib.markup_escape_text(shortcut_command()))

    no_hotkey_block = _no_hotkey_tips(is_flatpak, keys_where)
    uninstall_text = _uninstall_text(is_flatpak)

    # KDE-on-Flatpak: the per-dictation "remote control" popup.
    kde_notice = ""
    if is_flatpak and "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", ""):
        kde_notice = "\n\n" + tr(
            "### Turning off KDE's per-dictation popup\n"
            "KDE shows a \"Remote control session started\" popup each time TuxTalk "
            "types. To stop it, use the <b>🔔</b> button in <b>Preferences → Dictation</b>, "
            "or: click the sliders icon on that popup → under <b>Started Remote "
            "Desktop</b> uncheck <b>Show a message in a pop-up</b> → Apply.")

    return {"hold": hold, "toggle": toggle, **_key_lines(hold, paste_key, prefs_key, is_flatpak),
            "ctrl_space_line": _ctrl_space_line(keys), "keep_talking": _keep_talking(hold),
            "one_key_tip": _one_key_tip(is_flatpak),
            "key_choice_tip": _key_choice_tip(is_flatpak, keys_where),
            "mouse_tip": _mouse_tip(hold, is_flatpak),
            "shortcut_line": shortcut_line, "typing_para": _typing_para(is_flatpak),
            "clipboard_privacy": _clipboard_privacy(is_flatpak),
            "no_hotkey_block": no_hotkey_block, "kde_notice": kde_notice,
            "update_block": _update_block(is_flatpak), "uninstall_text": uninstall_text,
            "log_path": f["log_path"],
            "cfg_dir": f["cfg_dir"], "cache_dir": f["cache_dir"],
            "FEEDBACK_URL": FEEDBACK_URL, "ISSUES_URL": ISSUES_URL, "REPORT_LINK": REPORT_LINK,
            "ENGINE_SIZE_TEXT": ENGINE_SIZE_TEXT,
            "CUDA_SIZE_TEXT": CUDA_SIZE_TEXT, **_ai_values(), **examples(), **_tour_values()}


def _typing_para(is_flatpak):
    """Problems' tip for an app that still gets no text: the Flatpak types
    through the portal and has nothing to choose."""
    if is_flatpak:
        return tr(
            "TuxTalk types straight into the focused app through your desktop's secure\n"
            "    input portal (libei): there's no typing setup to configure, and clipboard\n"
            "    paste isn't used.")
    return tr(
        "Still nothing in one particular app? <b>Preferences → Text → Fine-tuning →\n"
        "    Text Injection</b>: Auto pastes (it types on X11); try\n"
        "    <b>Keystroke Typing</b> or <b>Clipboard Paste</b> there. <b>Keystroke Typing\n"
        "    (No Clipboard)</b> keeps your dictation off the clipboard: a character your\n"
        "    keyboard layout can't type (an emoji) then stops that line, and Recent\n"
        "    Dictations has the whole dictation.")


def _update_block(is_flatpak):
    """How this install updates, for Help's update section."""
    if is_flatpak:
        return tr(
            "TuxTalk updates through Flatpak. Run <tt>flatpak update\n"
            "    io.github.ronb1964.TuxTalk</tt>, or use your software center: the built-in\n"
            "    \"Check for Updates\" points you at the same command.")
    return tr(
        "Updating matches how you installed TuxTalk:\n"
        "   – <b>.deb / .rpm:</b> click \"Download &amp; Install\". It downloads the new\n"
        "     package and installs it through your system package manager (you'll be\n"
        "     asked for your password once), then offers to restart.\n"
        "   – <b>Fedora / RHEL with TuxTalk's dnf repository:</b> <tt>sudo dnf upgrade</tt>\n"
        "     brings it with your other updates; \"Download &amp; Install\" works too.\n"
        "   – <b>AppImage:</b> click \"Download &amp; Install\". It swaps in the new version\n"
        "     and restarts automatically. One installed with appimg updates through\n"
        "     appimg instead: Check for Updates shows the command.\n"
        "   – <b>From source:</b> in a venv as the README sets up, Check for Updates\n"
        "     shows the command that installs the new version; installed with pip\n"
        "     outside a venv, update it the way you installed it.\n"
        "   – <b>Arch (AUR):</b> update with your AUR helper, e.g.\n"
        "     <tt>yay -S tuxtalk-appimage</tt> or <tt>yay -S tuxtalk</tt>.") + "\n" + tr(
        "   – <b>While TuxTalk runs:</b> when apt, dnf or pacman updates the .deb, .rpm or\n"
        "     <tt>tuxtalk</tt> AUR package, TuxTalk offers to restart into the new version.")


def _key_lines(hold, paste_key, prefs_key, is_flatpak):
    """The lines that name a key of the user's, or are left out without it:
    Paste Last's and the Preferences shortcut's, and Esc's (the Flatpak's
    shortcuts portal never hears Esc). The keys come markup-escaped."""
    esc_tip = "" if is_flatpak else tr(
        "### Changed your mind as you let go\n"
        "Press <b>Esc</b> right after you let go of <b>{hold}</b>: nothing more is typed,\n"
        "and nothing is sent after it. Esc can only stop what hasn't happened yet: on a\n"
        "fast graphics card a short dictation is usually in before you can reach it.\n"
        "A line already going in finishes, and with Type at pause the phrases typed\n"
        "before stay where they are. To take back the last one, hold <b>{hold}</b>, say\n"
        "<b>delete last sentence</b>, let go (after a line cut short, your app's own\n"
        "Ctrl+Z).").format(hold=hold) + "\n\n"
    return {
        "paste_tip": (tr("Press <b>{key}</b> in the right window and your last dictation "
                         "is typed again.").format(key=paste_key) + " " if paste_key else ""),
        "paste_line": (tr("<b>{key}</b> types your last dictation again, and").format(
            key=paste_key) + "\n    " if paste_key else ""),
        "prefs_open": _prefs_open(prefs_key),
        "esc_tip": esc_tip}


def _ai_values():
    """The AI's facts Help gives, from ai_download, so a new model or memory
    line can't leave Help saying the old one: this computer's download and
    memory, and both models' names and memory."""
    chosen = ai_download.chosen_model()
    large, small = ai_download.MODELS[ai_download.LARGE], ai_download.MODELS[ai_download.SMALL]
    return {"AI_SIZE_TEXT": chosen.download_size_text, "AI_MEMORY_TEXT": chosen.memory_text,
            "AI_LARGE": large.name, "AI_LARGE_MEMORY": large.memory_text,
            "AI_SMALL": small.name, "AI_SMALL_MEMORY": small.memory_text,
            "AI_SMALL_BELOW_GB": ai_download.SMALL_BELOW_GB}


# The pages (see the module's docstring); a brace meant as one is doubled.
_PAGES = package_file("help", "pages")


def page(name: str) -> str:
    """The text of help/pages/<*name*>.txt, its placeholders not yet filled in."""
    with open(os.path.join(_PAGES, f"{name}.txt"), encoding="utf-8") as f:
        return f.read().removesuffix("\n")


def _shown(name: str) -> str:
    """help/pages/<*name*>.txt in the desktop's language, unit by unit
    (help_outline.translated)."""
    return help_outline.translated(page(name), help_tr)


def filled_page(name: str) -> str:
    """help/pages/<*name*>.txt as this computer shows it, its placeholders filled
    in: the Commands tab's examples (help_dialog), the tours (help/tours.py)."""
    return _shown(name).format(**_values())


def examples() -> dict:
    """{"examples_<group>": its lines} from help/pages/examples.toml, for the pages:
    a line an example, what's said and what's typed, each of them checked by
    tests/help/test_help_examples.py against what TuxTalk really types."""
    from tuxtalk.config import load_toml_file
    groups = {}
    for example in load_toml_file(os.path.join(_PAGES, "examples.toml"))["example"]:
        groups.setdefault(f"examples_{example['group']}", []).append(_example_line(example))
    return {name: "\n".join(lines) for name, lines in groups.items()}


def _example_line(example: dict) -> str:
    """One example as a list item: “what you say” → what's typed, with the
    setting it needs, "something like" for the AI's and the key pressed."""
    typed = _typed(example["get"])
    if example.get("ai"):
        typed = tr("something like {typed}").format(typed=typed)
    if example.get("press"):
        typed = tr("{typed}, then {key}").format(
            typed=typed, key=GLib.markup_escape_text(example["press"]))
    when = tr("With {setting}: ").format(setting=GLib.markup_escape_text(
        help_tr(example["when"]))) if example.get("when") else ""
    said = GLib.markup_escape_text(example["say"])
    return "  • " + tr("{when}\u201c<i>{said}</i>\u201d → {typed}").format(
        when=when, said=said, typed=typed)


def _typed(text: str) -> str:
    """What's typed, in a typewriter font, its line breaks named."""
    def lines(paragraph):
        return f" <i>{tr('(new line)')}</i> ".join(f"<tt>{GLib.markup_escape_text(line)}</tt>"
                                          for line in paragraph.split("\n"))
    return f" <i>{tr('(new paragraph)')}</i> ".join(lines(p) for p in text.split("\n\n"))


# Commands right after Start Here: once someone can dictate, "what can I
# say?" comes next. Problems last.
_TABS = [
    (tr("Start Here"), "start_here"),
    (COMMANDS_TITLE, "commands_intro"),
    (tr("Chatting"), "chatting"),
    (tr("Writing"), "writing"),
    (tr("Terminals"), "terminals"),
    (tr("Hands-free"), "hands_free"),
    (tr("Mistakes"), "mistakes"),
    (tr("Tips"), "tips"),
    (PROBLEMS_TITLE, "problems"),
]
