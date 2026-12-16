"""
The voice commands, in one table that Help's Commands tab and the Voice
Commands window both show, as cards (commands_cards).

Two hand-written lists had drifted apart: each knew phrases the other didn't.
tests/test_commands_reference.py checks every phrase here against the code
that recognises it, and the other way round each fixed rule of that code (a
spoken mark, a key or desktop action, a window verb, an exact edit, a
top-level alternative of a fixed phrase) against the phrases here. Another
wording of an action already listed isn't required; counts and app names are
shown by an example each, and what to tell the AI can be worded any way.

Each command is checked by its *kind*: "inline" (normalize_text turns it into
punctuation or formatting mid-sentence), "key" (a closing "press enter",
split_key_command), "undo" (detect_undo_command), "fix" (Fix a Word's
phrases), "remember" ("remember that", voice_commands.handle_remember),
"click" (click_phrases: a click by name, the numbers),
"edit" ("edit that, ..."), "tone" (a tone said at the end of a
dictation, or alone after one), "select" (voice_navigation),
"correction" (a self-correction the AI acts on, found by its pattern),
"instruction" (an example of what to tell the AI; any wording works),
"exact" (an edit done in code, voice_edit_rules), "format" (a word
processor's own shortcut),
"action" (command_phrases.parse: the Labs apps, windows, desktops and sound),
"mouse" (mouse_phrases: while a grid shows, or for the clicks at any time), or
"literal" (normalize_text types the word after "literal").
"""
from types import MappingProxyType
from typing import NamedTuple

from .i18n import tr
from .normalize import LITERAL_REPLACEMENTS

# The TuxTalk Labs tickboxes (Preferences → Labs) that turn commands on.
LABS_EDIT = tr("Voice editing")
LABS_SELECT = tr("Select and move by voice")
LABS_ACTIONS = tr("Apps, windows, keys and the mouse by voice")


class Ways(NamedTuple):
    """A command in a command language besides English: the ways to say it
    there, and what it does then if that differs from what the English row
    says (German's quotes are „…“)."""
    said: tuple = ()
    result: str = ""


_NO_WAYS = Ways()


class Command(NamedTuple):
    """The ways to say one command (plain text), what it does, and a note
    under that (both Pango markup: <b>tab</b>); *languages*, by command
    language ("de", "es", "fr"), its Ways there. One with no English ways is only
    for the languages it has ways in. One with no German ways says why it's
    English only in what it does in German or its section's note
    (tests/test_commands_reference.py checks). Spanish's first try has only
    some of the commands, and so has French's: the rest show in English."""
    said: tuple
    result: str
    kind: str
    note: str = ""
    languages: MappingProxyType = MappingProxyType({})

    def said_in(self, lang: str) -> tuple:
        """The ways to say it in command language *lang*, besides English's."""
        return self.languages.get(lang, _NO_WAYS).said

    def result_in(self, lang: str) -> str:
        """What it does when said in command language *lang*."""
        return self.languages.get(lang, _NO_WAYS).result or self.result


class Section(NamedTuple):
    """A heading's commands, shown in *group* (a tab of the Voice Commands
    window, a run of cards in Help); *labs* names the TuxTalk Labs tickbox
    they need, if any."""
    title: str
    group: str
    commands: tuple
    labs: str = ""
    note: str = ""


# The groups, in the order the window's tabs and Help's cards show them.
DICTATION, FIXING, EDITING = "Dictation", "Fixing", "Editing"
APPS, KEYS, SOUND = "Apps and Windows", "Keys and Web", "Sound and System"
GROUPS = (DICTATION, FIXING, EDITING, APPS, KEYS, SOUND)


def _command(said, result, kind, note="", **languages):
    """A Command; each of *languages* (de=..., fr=...) is its Ways in that
    command language, or just the ways to say it there."""
    return Command(said, result, kind, note, MappingProxyType(
        {lang: ways if isinstance(ways, Ways) else Ways(ways)
         for lang, ways in languages.items()}))


def _inline(*said, result, note="", **languages):
    return _command(said, result, "inline", note, **languages)


# The word said before a mark word to type the word itself, by command language.
_LITERAL = {"en": "literal", "de": "wörtlich", "es": "literal", "fr": "literal"}
# What French's ; : ! and ? type: French puts a space before them.
_FRENCH_SPACE = "a no-break space and {}, as French writes it"


def _literal(word, result, **words):
    """The command that types *word* itself after "literal". Each of *words*
    (de=..., es=...) is the word that language's literal command types, or
    (that word, what its command does instead of *result*) where that
    differs: German's "Tab drücken" presses the Tab key. With that language
    on, the row shows both: the English way still types *word*."""
    languages = {}
    for lang, own in words.items():
        own, instead = own if isinstance(own, tuple) else (own, result)
        languages[lang] = Ways((f"{_LITERAL[lang]} {own}",),
                               f'"{own}" (not {instead}); the English ways type "{word}"')
    return _command((f"{_LITERAL['en']} {word}",), f'"{word}" (not {result})', "literal",
                    **languages)


SECTIONS = (
    Section("Punctuation", DICTATION, commands=(
        _inline("comma", result=",", de=("Komma", "Beistrich"), es=("coma",), fr=("virgule",)),
        _inline("period", "full stop", result=".", de=("Punkt",),
                es=("punto", "punto y seguido", "punto final"), fr=("point", "point final"),
                note='Said on its own it goes on the end of what\'s there: "Is it ready?" '
                     'then a period said alone makes "Is it ready."; an exclamation '
                     'mark after a question mark makes "?!"'),
        _inline("question mark", result="?", de=("Fragezeichen",),
                es=("signo de interrogación", "cierra interrogación"),
                fr=Ways(("point d'interrogation",), _FRENCH_SPACE.format("?"))),
        _inline(result="¿", es=("abre interrogación",)),
        _inline("exclamation point", "exclamation mark", result="!",
                de=("Ausrufezeichen",),
                es=("signo de exclamación", "cierra exclamación"),
                fr=Ways(("point d'exclamation",), _FRENCH_SPACE.format("!"))),
        _inline(result="¡", es=("abre exclamación",)),
        _inline("semicolon", result=";", de=("Semikolon", "Strichpunkt"),
                es=("punto y coma",), fr=Ways(("point-virgule",), _FRENCH_SPACE.format(";"))),
        _inline("colon", result=":", de=("Doppelpunkt",), es=("dos puntos",),
                fr=Ways(("deux points",), _FRENCH_SPACE.format(":"))),
        _inline("apostrophe", result="'", de=("Apostroph", "Hochkomma")),
        _inline("quote", result="quotes around what's between: quote hi quote → “hi”",
                note='Said as a word ("a quote for the job", "to quote him") it stays '
                     'the word; a lone one otherwise is a plain "',
                de=Ways(result="quotes around what's between, in English only: in German, "
                               "<b>Anführungszeichen auf</b> … <b>Anführungszeichen zu</b>")),
        _inline("open quote", "begin quote", result="“",
                de=Ways(("Anführungszeichen unten", "Anführungszeichen auf"),
                        "„ (“ when said in English)"), es=("abre comillas",),
                fr=Ways(("ouvrez les guillemets", "ouvrir les guillemets"),
                        "« and a no-break space, as French writes it")),
        _inline("close quote", "end quote", "unquote", result="”",
                note='"unquote" and "end quote" with no quote open stay the words '
                     '("the end quote")',
                de=Ways(("Anführungszeichen oben", "Anführungszeichen zu"),
                        "“ (German's closing quote; ” when said in English)"),
                es=("cierra comillas",),
                fr=Ways(("fermez les guillemets", "fermer les guillemets"),
                        "a no-break space and »")),
        _inline("quote unquote", result="“next word”",
                note="a quote unquote expert → a “expert”",
                de=Ways(result="“next word”, in English only: German says „in "
                               "Anführungszeichen“ in everyday speech, so say "
                               "<b>Anführungszeichen auf</b> … <b>Anführungszeichen zu</b>")),
        _inline("hyphen", "dash", result="-", de=("Bindestrich",), es=("guion",),
                fr=("trait d'union",)),
        _inline("em dash", result="—", de=("Geviertstrich",)),
        _inline(result="– (a space each side)", de=("Gedankenstrich",)),
        _inline("dot dot dot", "ellipsis", result="…",
                de=("Punkt Punkt Punkt", "Auslassungspunkte"),
                es=("puntos suspensivos",), fr=("points de suspension",)),
    )),
    Section("Brackets", DICTATION, commands=(
        _inline("open parenthesis", result="(", de=("Klammer auf",),
                es=("abre paréntesis",), fr=("ouvrez la parenthèse", "ouvrir la parenthèse")),
        _inline("close parenthesis", result=")", de=("Klammer zu",),
                es=("cierra paréntesis",), fr=("fermez la parenthèse", "fermer la parenthèse")),
        _inline("open bracket", result="[", de=("eckige Klammer auf",)),
        _inline("close bracket", result="]", de=("eckige Klammer zu",)),
        _inline("open brace", result="{", de=("geschweifte Klammer auf",)),
        _inline("close brace", result="}", de=("geschweifte Klammer zu",)),
    )),
    Section("Formatting", DICTATION, commands=(
        _inline("new line", "newline", "return", "line break", result="line break",
                note="a space in a terminal, where a line break would run the line",
                de=("neue Zeile", "Zeilenumbruch", "weicher Zeilenumbruch"),
                es=("nueva línea", "salto de línea"),
                fr=("à la ligne", "retour à la ligne", "nouvelle ligne")),
        _inline("new paragraph", "paragraph break", result="double line break",
                note="a space in a terminal", de=("neuer Absatz",),
                es=("nuevo párrafo",), fr=("nouveau paragraphe",)),
        _inline(result="period, then a double line break", es=("punto y aparte",)),
        _inline(result="period, then a line break", fr=("point à la ligne",)),
        _inline("press tab", result="tab character (just <b>tab</b> is the word)",
                de=Ways(result="tab character, in English only: mid-sentence „Tab drücken“ "
                               "is everyday German („du könntest Tab drücken, um ...“)")),
        _command(("press tab", "press the tab key"),
                 "at the end: presses the Tab key, to the next box in a form (in Claude "
                 "Desktop, four spaces)", "key",
                 "Help → Writing → Filling in a form has the steps",
                 de=("Tab drücken", "Tab-Taste drücken"),
                 es=("pulsa tabulador", "presiona tabulador"),
                 fr=("appuie sur tabulation", "appuyez sur la touche tabulation")),
        _inline("soft break", "soft line", result="three spaces",
                de=Ways(result="three spaces, in English only: German's „weicher "
                               "Zeilenumbruch“ is a line break here, as in a word processor")),
        _command(("press enter", "hit enter"), "at the end: types it, then presses Enter",
                 "key", "It sends a chat message or runs a command. <b>literal press enter</b> "
                        "types the words", de=("Enter drücken", "Eingabe drücken"),
                 es=("pulsa intro", "presiona intro", "pulsa enter"),
                 fr=("appuie sur entrée", "appuyez sur entrée")),
    )),
    Section("Literal Words", DICTATION,
            note="Say <b>literal</b> before a punctuation or line-break word to type the "
                 "word itself: <b>literal comma</b> types \"comma\". It works with: "
                 + ", ".join(LITERAL_REPLACEMENTS) + ". Said with <b>the word</b> "
                 "before it, the mark word is typed with \"the word\", as you said it: "
                 "<b>I don't like the word comma</b> types \"I don't like the word "
                 "comma.\" <b>literal</b> before a command "
                 "from Select and Move, Apps and Windows, Keys and Web or Sound and "
                 "System types its words too (<b>literal open Firefox</b>). With voice "
                 "commands in German, <b>wörtlich</b> does the same at the start, after a "
                 "pause or after a line break "
                 "or dash: in the middle of a "
                 "sentence it's the everyday word, so <b>Das meine ich wörtlich "
                 "Ausrufezeichen</b> types \"Das meine ich wörtlich!\". Before "
                 "<b>Enter drücken</b> or <b>Tab drücken</b> it never presses the key, "
                 "wherever it's said; <b>das Wort Komma</b> types \"das Wort Komma\". In "
                 "Spanish, <b>literal coma</b> types \"coma\", and <b>la palabra coma</b> "
                 "types \"la palabra coma\"; in French, <b>literal virgule</b> types "
                 "\"virgule\", and <b>le mot virgule</b> types \"le mot virgule\".",
            commands=(
                _literal("period", ".", de="Punkt", es="punto", fr="point"),
                _literal("comma", ",", de="Komma", es="coma", fr="virgule"),
                _literal("press tab", "a tab character", de=("Tab drücken", "the Tab key")),
                _literal("new line", "a line break", de="neue Zeile", es="nueva línea",
                         fr="à la ligne"),
                _literal("question mark", "?", de="Fragezeichen", es="signo de interrogación",
                         fr="point d'interrogation"),
                _literal("exclamation point", "!", de="Ausrufezeichen",
                         es="signo de exclamación", fr="point d'exclamation"),
            )),
    Section("Undo", FIXING, commands=(
        _command(("delete last word", "undo last word", "remove last word"),
                 "delete the last word you dictated", "undo",
                 de=("das letzte Wort löschen", "letztes Wort löschen")),
        _command(("delete last sentence", "undo last sentence"),
                 "delete back to the previous sentence", "undo",
                 de=("den letzten Satz löschen",)),
        _command(("delete last paragraph", "undo last paragraph"),
                 "delete back to the last line break", "undo",
                 de=("den letzten Absatz löschen",)),
        _command(("delete last 3 words", "undo last two sentences"),
                 "counted undo (1 to 10, in words or digits)", "undo",
                 de=("die letzten drei Wörter löschen",)),
    )),
    Section("Clear the Whole Box", FIXING, commands=(
        _command(("delete everything", "delete all", "clear everything", "clear all",
                  "undo everything", "undo all"),
                 "empty the whole box, including text TuxTalk didn't type; in a terminal, "
                 "the line you're typing", "undo",
                 "It presses Ctrl+A then Backspace; in a terminal, Ctrl+E then Ctrl+U",
                 de=("alles löschen",)),
    )),
    Section("Fixing a Word", FIXING, commands=(
        _command(("fix that word", "fix that", "fix a word", "fix the word", "fix this word",
                  "fix the last word"),
                 "open Fix a Word on what you just said, to teach TuxTalk the right spelling "
                 "for next time", "fix", de=("Wort korrigieren", "korrigiere das Wort")),
        _command(("remember that", "remember those", "remember that word"),
                 "remember the names you fixed by hand in your last dictation, as Fix a Word "
                 "would", "remember",
                 "Say it on its own, in the same window, after retyping the word there. It "
                 "works where TuxTalk can read the text around the cursor, as fitting a "
                 "dictation into the sentence does, and for now only with English among the "
                 "languages you dictate in", de=("merk dir das", "merke dir das")),
    )),
    Section("Changing Your Mind", FIXING,
            note="Needs <b>Fix self-corrections with AI</b> turned on in Preferences → "
                 "Text (a one-time download of about {ai_size}). English only, even "
                 "with voice commands in another language",
            commands=(
        _command(("no wait", "I mean", "make that", "scratch that", "or rather"),
                 'correct yourself mid-sentence: "meet at 3, no wait, 4" → "meet at 4"',
                 "correction"),
    )),
    Section("Editing by Voice", EDITING, labs=LABS_EDIT, commands=(
        _command(("make this more formal", "fix the grammar", "make it friendlier"),
                 "the AI rewrites the selected text: hold Shift, then your dictation key, "
                 "as you say it", "instruction", "Help → Writing has the details",
                 de=("mach es förmlicher", "korrigiere die Grammatik", "mach es freundlicher")),
        _command(("make this all caps", "make this lower case", "make this title case",
                  "indent this", "unindent this"), "the same way, done exactly, without the AI",
                 "exact", de=("alles in Großbuchstaben", "alles in Kleinbuchstaben",
                              "jedes Wort großschreiben", "das einrücken",
                              "Einzug verkleinern")),
        _command(("make this a bulleted list", "make this a numbered list"),
                 "each line a point, without the AI", "exact",
                 "One paragraph goes to the AI, which decides where the points are",
                 de=("als Aufzählung", "als nummerierte Liste")),
        _command(("remove the commas", "remove the word testing", "remove the bullets",
                  "delete this"), "takes out just that, or the whole selection", "exact",
                 de=("die Kommas entfernen", "das Wort Test entfernen",
                     "die Aufzählungszeichen entfernen", "das löschen")),
        _command(("make this bold", "make this italic", "underline this"),
                 "presses the app's own shortcut, in LibreOffice and other word processors",
                 "format", "Font, size and color can't be changed by voice",
                 de=("fett machen", "kursiv machen", "unterstreichen")),
        _command(("edit that, make it shorter",), "right after dictating, no keys: changes it",
                 "edit", de=("bearbeite das, mach es kürzer",)),
        _command(("see you then, make that formal", "make that friendlier"),
                 "at the end: typed already in that tone; alone: changes what was just typed",
                 "tone", "Also professional, casual and polite. Never sent automatically: "
                 "read it first",
                 de=Ways(result="at the end: typed already in that tone; alone: changes what "
                                "was just typed. In English only for now: there are no German "
                                "tone words yet, and the English ones work with German on")),
    )),
    Section("Select and Move", EDITING, labs=LABS_SELECT, commands=(
        _command(("select that", "select the last sentence", "select the last 3 words",
                  "select the last paragraph"), "select what you just said", "select",
                 de=("das markieren", "den letzten Satz markieren",
                     "die letzten drei Wörter markieren", "den letzten Absatz markieren")),
        _command(("select all", "select the line", "select the next word",
                  "select the previous 2 words", "select the next line",
                  "select the previous line"), "select on the screen", "select",
                 de=("alles markieren", "die Zeile markieren",
                     "die nächsten zwei Wörter markieren")),
        _command(("select to the end of the line", "select to the start of the line",
                  "select to the end", "select to the top"),
                 "select from the cursor to there", "select",
                 de=("bis zum Zeilenende markieren", "bis zum Ende markieren")),
        _command(("go to the end of the line", "go to the start of the line",
                  "go to the end", "go to the start"), "move the cursor there", "select",
                 de=("geh zum Zeilenende", "geh zum Zeilenanfang", "geh zum Ende",
                     "nach ganz oben")),
        _command(("go back 3 words", "go forward a word", "next word", "previous word",
                  "go back 2 letters", "go forward 4 characters", "go up 2 lines",
                  "go down a line"), "move the cursor", "select",
                 de=("drei Wörter zurück", "ein Wort vor", "zwei Zeilen nach oben")),
        _command(("unselect", "clear the selection"), "drop the selection", "select",
                 de=("Markierung aufheben",)),
    )),
    Section("Apps", APPS, labs=LABS_ACTIONS, commands=(
        _command(("open Firefox", "launch Firefox", "start Firefox"),
                 "opens it, or brings its window to the front", "action",
                 de=("Firefox öffnen", "öffne Firefox", "Firefox starten")),
        _command(("open another Firefox", "open new Firefox"), "starts a second one", "action",
                 de=("weiteren Firefox öffnen",)),
        _command(("open Firefox Flatpak", "open Firefox Snap", "open Firefox AppImage"),
                 "that copy of it, when you have more than one", "action",
                 de=("Firefox Flatpak öffnen", "Firefox Snap öffnen")),
        _command(("open the browser", "open email", "open files", "open the text editor",
                  "open the terminal"), "the app your desktop uses for that", "action",
                 de=("den Browser öffnen", "E-Mail öffnen", "Dateien öffnen")),
        _command(("switch to Firefox",), "brings its window to the front", "action",
                 de=("zu Firefox wechseln",)),
        _command(("close Firefox", "close all Firefox"),
                 "closes its window (all of them); an app with unsaved work asks to save "
                 "first", "action", de=("Firefox schließen", "alle Firefox schließen")),
        _command(("minimize Firefox", "maximize Firefox", "restore Firefox"),
                 "its window, by name", "action",
                 de=("Firefox minimieren", "Firefox maximieren")),
    ), note="Any app on the computer, by the name in its menu entry."),
    Section("The Window You're In", APPS, labs=LABS_ACTIONS, commands=(
        _command(("close window", "close this window"),
                 "closes it; an app with unsaved work asks to save first", "action",
                 de=("Fenster schließen",)),
        _command(("minimize window", "maximize window", "restore window"),
                 "hides it, fills the screen, or puts it back", "action",
                 de=("Fenster minimieren", "Fenster maximieren", "Fenster wiederherstellen")),
        _command(("snap left", "snap right", "snap top", "snap bottom",
                  "move window to the left"), "fills that half of the screen", "action",
                 de=("Fenster nach links", "Fenster nach rechts")),
        _command(("snap top left", "snap top right", "snap bottom left", "snap bottom right"),
                 "fills that quarter", "action", de=("Fenster nach oben links",)),
        _command(("center window", "centre window", "move window to the center"),
                 "moves it to the middle", "action", de=("Fenster zentrieren",)),
        _command(("move window to the other screen",),
                 "moves it to your other screen (with two or more)", "action",
                 de=("Fenster auf den anderen Bildschirm",)),
    ), note="On GNOME these need TuxTalk's GNOME extension. Hyprland and Sway have no "
            "minimize or snapping; maximize fills the screen (on Sway, full screen), and "
            "center needs a floating window. COSMIC says they can't be done there."),
    Section("Clicking by Name", APPS, labs=LABS_ACTIONS, commands=(
        _command(("click Save", "click on Open", "click the save button"),
                 "presses the button, link, tab or menu item called that in the window "
                 "you're in", "click", de=("klick auf Speichern", "auf Speichern klicken")),
        _command(("show numbers",), "puts a number beside everything that can be clicked",
                 "click", de=("Nummern anzeigen",)),
        _command(("two", "click two"), "presses the thing with that number, while numbers "
                 "show", "click", de=("zwei", "klick zwei")),
        _command(("hide numbers",), "takes the numbers down", "click",
                 de=("Nummern ausblenden",)),
    ), note="Two things with the same name each get a number: say the one you want. "
            "It works where apps tell the desktop's accessibility system what's in them "
            "(KDE and GNOME apps, Firefox, Chrome), with Preferences → Text → "
            "Fine-tuning → Turn on the desktop's accessibility; apps like Claude Desktop, "
            "VS Code and Discord show almost nothing, so use the mouse grid there. On GNOME "
            "it needs TuxTalk's GNOME extension, and on Wayland the numbers need XWayland "
            "(without it, \"click\" and a name still work). If nothing is called what you "
            "said, the words are typed."),
    Section("The Mouse", APPS, labs=LABS_ACTIONS, commands=(
        _command(("mouse grid", "show grid"),
                 "numbers each part of the screen (a second screen carries on from 10)",
                 "mouse", de=("Mausraster",)),
        _command(("five", "number five"), "zooms into that part, with a new grid inside it",
                 "mouse", de=("fünf", "Nummer fünf")),
        _command(("click", "double click", "right click", "middle click"),
                 "clicks the middle of what the grid shows", "mouse",
                 de=("Klick", "Doppelklick", "Rechtsklick", "Mittelklick")),
        _command(("click five", "right click 3"), "clicks that part straight away", "mouse",
                 de=("Klick fünf", "Rechtsklick drei")),
        _command(("move here", "move five"), "puts the pointer there without clicking",
                 "mouse", de=("Maus hierhin", "hierhin bewegen")),
        _command(("left", "right 3", "up", "down two"),
                 "moves the click dot a little (a number moves it more)", "mouse",
                 de=("links", "rechts drei", "hoch", "runter zwei")),
        _command(("cancel", "close grid", "hide grid"), "closes the grid", "mouse",
                 de=("abbrechen", "Raster schließen")),
        _command(("left click", "right click", "double click", "middle click"),
                 "with no grid: clicks where the pointer is", "mouse",
                 de=("Linksklick", "Rechtsklick", "Doppelklick")),
    ), note="Where the desktop's own zoom can be used (KDE, GNOME, Cinnamon) it zooms "
            "in about three times on the part you say, and goes back after the click. "
            "The pointer hides while the grid shows; a dot marks the spot. "
            "With no grid or click numbers showing, a bare number or <b>click</b> is typed "
            "as a word. "
            "The grid closes by itself after a minute, a click, Esc, or anything else "
            "you dictate. If the pointer can't be put exactly there, nothing is clicked."),
    Section("Desktops", APPS, labs=LABS_ACTIONS, commands=(
        _command(("show desktop",), "hides the windows; say it again to bring them back",
                 "action", de=("Desktop anzeigen",)),
        _command(("show all windows",), "every window at once, to pick one", "action",
                 de=("alle Fenster anzeigen",)),
        _command(("next desktop", "previous desktop", "switch to desktop two",
                  "go to desktop three"), "changes the desktop (one to nine)", "action",
                 de=("nächster Desktop", "zu Desktop zwei wechseln")),
        _command(("move window to desktop two", "move window to the next desktop",
                  "move window to the previous desktop"),
                 "sends the window you're in there", "action",
                 de=("Fenster auf Desktop zwei",)),
    ), note="On GNOME these need TuxTalk's GNOME extension. X11 desktops have all but show "
            "all windows. On Hyprland and Sway a desktop is a numbered workspace, and there's "
            "no show desktop or show all windows. COSMIC says they can't be done there."),
    Section("Tabs and Pages", KEYS, labs=LABS_ACTIONS, commands=(
        _command(("new tab", "close tab", "next tab", "previous tab", "reopen tab"),
                 "in a browser or any app with tabs", "action",
                 de=("neuer Tab", "Tab schließen", "nächster Tab", "Tab wieder öffnen")),
        _command(("go back a page", "go forward a page", "reload the page", "refresh the page"),
                 "back, forward, reload", "action",
                 de=("eine Seite zurück", "eine Seite vor", "Seite neu laden")),
        _command(("page up", "page down", "go to the top", "go to the bottom"),
                 "a screen at a time, or all the way", "action",
                 de=("Bild hoch", "Bild runter", "nach ganz oben", "nach ganz unten")),
        _command(("scroll down", "scroll up", "scroll down 5"),
                 "scrolls what's under the mouse pointer; a number scrolls more", "action",
                 de=("nach unten scrollen", "fünf nach unten scrollen")),
        _command(("find on page",), "opens the page's search", "action",
                 de=("auf der Seite suchen",)),
    )),
    Section("Everyday Keys", KEYS, labs=LABS_ACTIONS, commands=(
        _command(("save the file", "select all", "copy the selection", "paste it",
                  "press escape"), "presses the key in the window you're in", "action",
                 de=("Datei speichern", "alles markieren", "Auswahl kopieren",
                     "Escape drücken")),
    ), note="One word alone (copy, paste, save) is typed: people say those as answers."),
    Section("Addresses and Search", KEYS, labs=LABS_ACTIONS, commands=(
        _command(("go to youtube dot com",), "opens the address; in a browser, in that tab",
                 "action", de=("geh zu youtube Punkt com",)),
        _command(("web search cheap tires",), "your browser's own search, in a new tab",
                 "action", de=("Websuche günstige Reifen",)),
    )),
    Section("Sound and Music", SOUND, labs=LABS_ACTIONS, commands=(
        _command(("volume up", "volume down", "volume up 3", "turn down the volume"),
                 "louder or quieter; a number for more steps", "action",
                 de=("Lautstärke hoch", "Lautstärke runter", "Lautstärke hoch drei")),
        _command(("mute sound", "unmute sound"), "turns the sound off or on", "action",
                 de=("Ton aus", "Ton an")),
        _command(("pause music", "play music", "resume the music"),
                 "the player that's playing, or the paused one", "action",
                 de=("Musik pausieren", "Musik abspielen")),
        _command(("next track", "previous track", "next song"), "in that player", "action",
                 de=("nächster Titel", "vorheriger Titel")),
    )),
    Section("Lock, Screenshots and Help", SOUND, labs=LABS_ACTIONS, commands=(
        _command(("lock screen", "lock the computer"),
                 "your desktop's own lock; the ready beep means it's locked", "action",
                 de=("Bildschirm sperren",)),
        _command(("take a screenshot",), "the whole screen, saved to your screenshots folder",
                 "action", de=("Bildschirmfoto machen",)),
        _command(("take a screenshot of this window", "screenshot this window",
                  "screenshot the window", "take a window screenshot"),
                 "just the window you're in (GNOME and COSMIC: pick it in the screenshot "
                 "tool; not on Hyprland or Sway)", "action",
                 de=("Bildschirmfoto von diesem Fenster",)),
        _command(("what can I say", "show the voice commands"), "opens this list", "action",
                 de=("was kann ich sagen",)),
    )),
)


def section_note(section):
    """*section*'s note, with the size of this computer's AI download filled in."""
    from . import ai_download
    return section.note.format(ai_size=ai_download.chosen_model().download_size_text)
