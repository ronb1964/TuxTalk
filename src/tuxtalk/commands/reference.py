"""
The voice commands, in one table that Help's Commands tab and the Voice
Commands window both show, as cards (commands_cards).

Two hand-written lists had drifted apart: each knew phrases the other didn't.
tests/commands/test_commands_reference.py checks every phrase here against the code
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

from tuxtalk.command_languages.languages import SAID_COMMANDS
from tuxtalk.i18n import tr
from tuxtalk.text.normalize import LINE_BREAK, LITERAL_REPLACEMENTS, SAID, SOFT_BREAK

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
    language ("de", "es", "ru"), its Ways there. One with no English ways is only
    for the languages it has ways in. One with no German ways says why it's
    English only in what it does in German or its section's note
    (tests/commands/test_commands_reference.py checks). A first try's phrases
    for anything but marks, breaks and keys are its module's in
    command_languages; what it has no words for shows in English."""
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
# Each group's name as the window's tabs and Help's headings show it.
GROUP_TITLES = {DICTATION: tr("Dictation"), FIXING: tr("Fixing"), EDITING: tr("Editing"),
                APPS: tr("Apps and Windows"), KEYS: tr("Keys and Web"),
                SOUND: tr("Sound and System")}


def _command(said, result, kind, note="", **languages):
    """A Command; each of *languages* (de=..., fr=...) is its Ways in that
    command language, or just the ways to say it there. Those of
    command_languages are listed with that language's commands."""
    for lang, language in SAID_COMMANDS.items():
        if said and (ways := language.listed.get(said[0])):
            languages[lang] = ways
    return Command(said, result, kind, note, MappingProxyType(
        {lang: ways if isinstance(ways, Ways) else Ways(ways)
         for lang, ways in languages.items()}))


def _inline(*said, result, note="", **languages):
    return _command(said, result, "inline", note, **languages)


# What French's ; : ! and ? type: French puts a space before them.
_FRENCH_SPACE = tr("a no-break space and {mark}, as French writes it")


def _literal(word, result, **words):
    """The command that types *word* itself after "literal". Each of *words*
    (de=..., es=...) is the word that language's literal command types, or
    (that word, what its command does instead of *result*) where that
    differs: German's "Tab drücken" presses the Tab key. With that language
    on, the row shows both: the English way still types *word*."""
    languages = {}
    for lang, own in words.items():
        own, instead = own if isinstance(own, tuple) else (own, result)
        literal = "wörtlich" if lang == "de" else "literal"
        languages[lang] = Ways((f"{literal} {own}",),
                               tr('"{own}" (not {instead}); the English ways type "{word}"')
                               .format(own=own, instead=instead, word=word))
    return _command((f"literal {word}",),
                    tr('"{word}" (not {result})').format(word=word, result=result), "literal",
                    **languages)


SECTIONS = (
    Section(tr("Punctuation"), DICTATION, commands=(
        _inline(*SAID[","], result=",", de=("Komma", "Beistrich"), es=("coma",), fr=("virgule",),
                it=("virgola",), pt=("vírgula",), bg=("запетая",), ru=("запятая",)),
        _inline(*SAID["."], result=".", de=("Punkt",),
                es=("punto", "punto y seguido", "punto final"), fr=("point", "point final"),
                it=("punto",), pt=("ponto", "ponto final"), bg=("точка",), ru=("точка",),
                note=tr('Said on its own it goes on the end of what\'s there: "Is it ready?" '
                        'then a period said alone makes "Is it ready."; an exclamation '
                        'mark after a question mark makes "?!"')),
        _inline(*SAID["?"], result="?", de=("Fragezeichen",),
                es=("signo de interrogación", "cierra interrogación"),
                fr=Ways(("point d'interrogation",), _FRENCH_SPACE.format(mark="?")),
                it=("punto interrogativo", "punto di domanda"), pt=("ponto de interrogação",),
                bg=("въпросителен знак",), ru=("вопросительный знак",)),
        _inline(result="¿", es=("abre interrogación",)),
        _inline(*SAID["!"], result="!",
                de=("Ausrufezeichen",),
                es=("signo de exclamación", "cierra exclamación"),
                fr=Ways(("point d'exclamation",), _FRENCH_SPACE.format(mark="!")),
                it=("punto esclamativo",), pt=("ponto de exclamação",),
                bg=("удивителен знак",), ru=("восклицательный знак",)),
        _inline(result="¡", es=("abre exclamación",)),
        _inline(*SAID[";"], result=";", de=("Semikolon", "Strichpunkt"),
                es=("punto y coma",),
                fr=Ways(("point-virgule",), _FRENCH_SPACE.format(mark=";")),
                it=("punto e virgola",), pt=("ponto e vírgula",), bg=("точка и запетая",),
                ru=("точка с запятой",)),
        _inline(*SAID[":"], result=":", de=("Doppelpunkt",), es=("dos puntos",),
                fr=Ways(("deux points",), _FRENCH_SPACE.format(mark=":")),
                it=("due punti",), pt=("dois pontos",), bg=("двоеточие",), ru=("двоеточие",)),
        _inline(*SAID["'"], result="'", de=("Apostroph", "Hochkomma")),
        _inline("quote", result=tr("quotes around what's between: quote hi quote → “hi”"),
                note=tr('Said as a word ("a quote for the job", "to quote him") it stays '
                        'the word; a lone one otherwise is a plain "'),
                de=Ways(result=tr("quotes around what's between, in English only: in German, "
                                  "<b>Anführungszeichen auf</b> … <b>Anführungszeichen zu</b>")),
                fr=Ways(result=tr("« and » around what's between, with a no-break space "
                                  "inside, as French writes it: quote hi quote → « hi »")),
                bg=Ways(result=tr("„ and “ around what's between, as Bulgarian writes them: "
                                  "quote hi quote → „hi“")),
                ru=Ways(result=tr("« and » around what's between, as Russian writes them: "
                                  "quote hi quote → «hi»"))),
        _inline("open quote", "begin quote", result="“",
                de=Ways(("Anführungszeichen unten", "Anführungszeichen auf"),
                        tr("„ (“ when said in English)")), es=("abre comillas",),
                fr=Ways(("ouvrez les guillemets", "ouvrir les guillemets"),
                        tr("« and a no-break space, as French writes it")),
                it=("apri virgolette",), pt=("abre aspas",), bg=Ways(("отвори кавички",), "„"),
                ru=Ways(("открой кавычки", "открыть кавычки"), "«")),
        _inline("close quote", "end quote", "unquote", result="”",
                note=tr('"unquote" and "end quote" with no quote open stay the words '
                        '("the end quote")'),
                de=Ways(("Anführungszeichen oben", "Anführungszeichen zu"),
                        tr("“ (German's closing quote; ” when said in English)")),
                es=("cierra comillas",),
                fr=Ways(("fermez les guillemets", "fermer les guillemets"),
                        tr("a no-break space and »")),
                it=("chiudi virgolette",), pt=("fecha aspas",), bg=Ways(("затвори кавички",), "“"),
                ru=Ways(("закрой кавычки", "закрыть кавычки"), "»")),
        _inline("quote unquote", result=tr("“next word”"),
                note=tr("Just the next word: a quote unquote expert"),
                de=Ways(result=tr("“next word”, in English only: German says „in "
                                  "Anführungszeichen“ in everyday speech, so say "
                                  "<b>Anführungszeichen auf</b> … <b>Anführungszeichen zu</b>")),
                fr=Ways(result=tr("« next word », as French writes it")),
                bg=Ways(result=tr("„next word“, as Bulgarian writes it")),
                ru=Ways(result=tr("«next word», as Russian writes it"))),
        _inline(*SAID["-"], result="-", de=("Bindestrich",), es=("guion",),
                fr=("trait d'union", "tiret"), it=("trattino",), pt=("hífen",), bg=("дефис",),
                ru=("дефис",)),
        _inline(*SAID["—"], result="—", de=("Geviertstrich",), bg=("тире",), ru=("тире",)),
        _inline(result=tr("– (a space each side)"), de=("Gedankenstrich",)),
        _inline(*SAID["…"], result="…",
                de=("Punkt Punkt Punkt", "Auslassungspunkte"),
                es=("puntos suspensivos",), fr=("points de suspension",),
                it=("puntini di sospensione", "punti di sospensione"), pt=("reticências",),
                bg=("многоточие",), ru=("многоточие",)),
    )),
    Section(tr("Brackets"), DICTATION, commands=(
        _inline(*SAID["("], result="(", de=("Klammer auf",),
                es=("abre paréntesis",), fr=("ouvrez la parenthèse", "ouvrir la parenthèse"),
                it=("apri parentesi",), pt=("abre parênteses",), bg=("отвори скоба",),
                ru=("открой скобку", "открывающая скобка")),
        _inline(*SAID[")"], result=")", de=("Klammer zu",),
                es=("cierra paréntesis",), fr=("fermez la parenthèse", "fermer la parenthèse"),
                it=("chiudi parentesi",), pt=("fecha parênteses",), bg=("затвори скоба",),
                ru=("закрой скобку", "закрывающая скобка")),
        _inline(*SAID["["], result="[", de=("eckige Klammer auf",)),
        _inline(*SAID["]"], result="]", de=("eckige Klammer zu",)),
        _inline(*SAID["{"], result="{", de=("geschweifte Klammer auf",)),
        _inline(*SAID["}"], result="}", de=("geschweifte Klammer zu",)),
    )),
    Section(tr("Formatting"), DICTATION, commands=(
        _inline(*SAID[LINE_BREAK], result=tr("line break"),
                note=tr("a space in a terminal, where a line break would run the line"),
                de=("neue Zeile", "Zeilenumbruch", "weicher Zeilenumbruch"),
                es=("nueva línea", "salto de línea"),
                fr=("à la ligne", "retour à la ligne", "nouvelle ligne"),
                it=("a capo", "nuova riga"), pt=("nova linha",), bg=("нов ред",),
                ru=("новая строка", "с новой строки")),
        _inline(*SAID[LINE_BREAK * 2], result=tr("double line break"),
                note=tr("a space in a terminal"), de=("neuer Absatz",),
                es=("nuevo párrafo",), fr=("nouveau paragraphe",), it=("nuovo paragrafo",),
                pt=("novo parágrafo",), bg=("нов абзац",), ru=("новый абзац",)),
        _inline(result=tr("period, then a double line break"), es=("punto y aparte",),
                pt=("ponto parágrafo",)),
        _inline(result=tr("period, then a line break"), fr=("point à la ligne",),
                it=("punto a capo", "punto e a capo")),
        _inline(*SAID["\t"], result=tr("tab character (just <b>tab</b> is the word)"),
                de=Ways(result=tr("tab character, in English only: mid-sentence „Tab drücken“ "
                                  "is everyday German („du könntest Tab drücken, um ...“)"))),
        _command(("press tab", "press the tab key"),
                 tr("at the end: presses the Tab key, to the next box in a form (in Claude "
                    "Desktop, four spaces)"), "key",
                 tr("Help → Writing → Filling in a form has the steps"),
                 de=("Tab drücken", "Tab-Taste drücken"),
                 es=("pulsa tabulador", "presiona tabulador"),
                 fr=("appuie sur tabulation", "appuyez sur la touche tabulation"),
                 it=("premi tab", "premi il tasto tab"), pt=("aperte tab", "pressione a tecla tab"),
                 bg=("натисни таб", "натиснете клавиша таб"),
                 ru=("нажми таб", "нажмите клавишу таб")),
        _inline(*SAID[SOFT_BREAK], result=tr("three spaces"),
                de=Ways(result=tr("three spaces, in English only: German's „weicher "
                                  "Zeilenumbruch“ is a line break here, as in a word processor"))),
        _command(("press enter", "hit enter"), tr("at the end: types it, then presses Enter"),
                 "key", tr("It sends a chat message or runs a command. <b>literal press enter</b> "
                           "types the words"), de=("Enter drücken", "Eingabe drücken"),
                 es=("pulsa intro", "presiona intro", "pulsa enter"),
                 fr=("appuie sur entrée", "appuyez sur entrée"), it=("premi invio",),
                 pt=("aperte enter",), bg=("натисни ентър",), ru=("нажми ввод", "нажми энтер")),
    )),
    Section(tr("Literal Words"), DICTATION,
            note=tr("Say <b>literal</b> before a punctuation or line-break word to type the "
                 "word itself: <b>literal comma</b> types \"comma\". It works with: "
                 "{words}. Said with <b>the word</b> "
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
                 "types \"la palabra coma\"; in French, <b>mot virgule</b> types "
                 "\"virgule\" (so does <b>literal virgule</b>), and <b>le mot virgule</b> "
                 "types \"le mot virgule\". In Italian, Portuguese, Bulgarian and Russian, "
                 "<b>literal</b> works the same, and <b>la parola</b>, <b>a palavra</b>, "
                 "<b>думата</b> and <b>слово</b> are typed with the mark word, as Spanish's "
                 "<b>la palabra</b> is.")
            .format(words=", ".join(LITERAL_REPLACEMENTS)),
            commands=(
                _literal("period", ".", de="Punkt", es="punto", fr="point", it="punto",
                         pt="ponto", bg="точка", ru="точка"),
                _literal("comma", ",", de="Komma", es="coma", fr="virgule", it="virgola",
                         pt="vírgula", bg="запетая", ru="запятая"),
                _literal("press tab", tr("a tab character"), de=("Tab drücken", tr("the Tab key"))),
                _literal("new line", tr("a line break"), de="neue Zeile", es="nueva línea",
                         fr="à la ligne", it="a capo", pt="nova linha", bg="нов ред",
                         ru="новая строка"),
                _literal("question mark", "?", de="Fragezeichen", es="signo de interrogación",
                         fr="point d'interrogation", it="punto interrogativo",
                         pt="ponto de interrogação", bg="въпросителен знак",
                         ru="вопросительный знак"),
                _literal("exclamation point", "!", de="Ausrufezeichen",
                         es="signo de exclamación", fr="point d'exclamation",
                         it="punto esclamativo", pt="ponto de exclamação", bg="удивителен знак",
                         ru="восклицательный знак"),
            )),
    Section(tr("Undo"), FIXING, commands=(
        _command(("delete last word", "undo last word", "remove last word"),
                 tr("delete the last word you dictated"), "undo",
                 de=("das letzte Wort löschen", "letztes Wort löschen")),
        _command(("delete last sentence", "undo last sentence"),
                 tr("delete back to the previous sentence"), "undo",
                 de=("den letzten Satz löschen",)),
        _command(("delete last paragraph", "undo last paragraph"),
                 tr("delete back to the last line break"), "undo",
                 de=("den letzten Absatz löschen",)),
        _command(("delete last 3 words", "undo last two sentences"),
                 tr("counted undo (1 to 10, in words or digits)"), "undo",
                 de=("die letzten drei Wörter löschen",)),
    )),
    Section(tr("Clear the Whole Box"), FIXING, commands=(
        _command(("delete everything", "delete all", "clear everything", "clear all",
                  "undo everything", "undo all"),
                 tr("empty the whole box, including text TuxTalk didn't type; in a terminal, "
                    "the line you're typing"), "undo",
                 tr("It presses Ctrl+A then Backspace; in a terminal, Ctrl+E then Ctrl+U"),
                 de=("alles löschen",)),
    )),
    Section(tr("Fixing a Word"), FIXING, commands=(
        _command(("fix that word", "fix that", "fix a word", "fix the word", "fix this word",
                  "fix the last word"),
                 tr("open Fix a Word on what you just said, to teach TuxTalk the right spelling "
                    "for next time"), "fix", de=("Wort korrigieren", "korrigiere das Wort")),
        _command(("remember that", "remember those", "remember that word"),
                 tr("remember the names you fixed by hand in your last dictation, as Fix a Word "
                    "would"), "remember",
                 tr("Say it on its own, in the same window, after retyping the word there. It "
                    "works where TuxTalk can read the text around the cursor, as fitting a "
                    "dictation into the sentence does, and for now only with English among the "
                    "languages you dictate in"), de=("merk dir das", "merke dir das")),
    )),
    Section(tr("Changing Your Mind"), FIXING,
            note=tr("Needs <b>Fix self-corrections with AI</b> turned on in Preferences → "
                    "Text (a one-time download of about {ai_size}). English only, even "
                    "with voice commands in another language"),
            commands=(
        _command(("no wait", "I mean", "make that", "scratch that", "or rather"),
                 tr('correct yourself mid-sentence: "meet at 3, no wait, 4" → "meet at 4"'),
                 "correction"),
    )),
    Section(tr("Editing by Voice"), EDITING, labs=LABS_EDIT, commands=(
        _command(("make this more formal", "fix the grammar", "make it friendlier"),
                 tr("the AI rewrites the selected text: hold Shift, then your dictation key, "
                    "as you say it"), "instruction", tr("Help → Writing has the details"),
                 de=("mach es förmlicher", "korrigiere die Grammatik", "mach es freundlicher")),
        _command(("make this all caps", "make this lower case", "make this title case",
                  "indent this", "unindent this"), tr("the same way, done exactly, without the AI"),
                 "exact", de=("alles in Großbuchstaben", "alles in Kleinbuchstaben",
                              "jedes Wort großschreiben", "das einrücken",
                              "Einzug verkleinern")),
        _command(("make this a bulleted list", "make this a numbered list"),
                 tr("each line a point, without the AI"), "exact",
                 tr("One paragraph goes to the AI, which decides where the points are"),
                 de=("als Aufzählung", "als nummerierte Liste")),
        _command(("remove the commas", "remove the word testing", "remove the bullets",
                  "delete this"), tr("takes out just that, or the whole selection"), "exact",
                 de=("die Kommas entfernen", "das Wort Test entfernen",
                     "die Aufzählungszeichen entfernen", "das löschen")),
        _command(("make this bold", "make this italic", "underline this"),
                 tr("presses the app's own shortcut, in LibreOffice and other word processors"),
                 "format", tr("Font, size and color can't be changed by voice"),
                 de=("fett machen", "kursiv machen", "unterstreichen")),
        _command(("edit that, make it shorter",), tr("right after dictating, no keys: changes it"),
                 "edit", de=("bearbeite das, mach es kürzer",)),
        _command(("see you then, make that formal", "make that friendlier"),
                 tr("at the end: typed already in that tone; alone: changes what was just typed"),
                 "tone", tr("Also professional, casual and polite. Never sent automatically: "
                    "read it first"),
                 de=Ways(result=tr("at the end: typed already in that tone; alone: changes what "
                                   "was just typed. In English only for now: there are no German "
                                   "tone words yet, and the English ones work with German on"))),
    )),
    Section(tr("Select and Move"), EDITING, labs=LABS_SELECT, commands=(
        _command(("select that", "select the last sentence", "select the last 3 words",
                  "select the last paragraph"), tr("select what you just said"), "select",
                 de=("das markieren", "den letzten Satz markieren",
                     "die letzten drei Wörter markieren", "den letzten Absatz markieren")),
        _command(("select all", "select the line", "select the next word",
                  "select the previous 2 words", "select the next line",
                  "select the previous line"), tr("select on the screen"), "select",
                 de=("alles markieren", "die Zeile markieren",
                     "die nächsten zwei Wörter markieren")),
        _command(("select to the end of the line", "select to the start of the line",
                  "select to the end", "select to the top"),
                 tr("select from the cursor to there"), "select",
                 de=("bis zum Zeilenende markieren", "bis zum Ende markieren")),
        _command(("go to the end of the line", "go to the start of the line",
                  "go to the end", "go to the start"), tr("move the cursor there"), "select",
                 de=("geh zum Zeilenende", "geh zum Zeilenanfang", "geh zum Ende",
                     "nach ganz oben")),
        _command(("go back 3 words", "go forward a word", "next word", "previous word",
                  "go back 2 letters", "go forward 4 characters", "go up 2 lines",
                  "go down a line"), tr("move the cursor"), "select",
                 de=("drei Wörter zurück", "ein Wort vor", "zwei Zeilen nach oben")),
        _command(("unselect", "clear the selection"), tr("drop the selection"), "select",
                 de=("Markierung aufheben",)),
    )),
    Section(tr("Apps"), APPS, labs=LABS_ACTIONS, commands=(
        _command(("open Firefox", "launch Firefox", "start Firefox"),
                 tr("opens it, or brings its window to the front"), "action",
                 de=("Firefox öffnen", "öffne Firefox", "Firefox starten")),
        _command(("open another Firefox", "open new Firefox"), tr("starts a second one"), "action",
                 de=("weiteren Firefox öffnen",)),
        _command(("open Firefox Flatpak", "open Firefox Snap", "open Firefox AppImage"),
                 tr("that copy of it, when you have more than one"), "action",
                 de=("Firefox Flatpak öffnen", "Firefox Snap öffnen")),
        _command(("open the browser", "open email", "open files", "open the text editor",
                  "open the terminal"), tr("the app your desktop uses for that"), "action",
                 de=("den Browser öffnen", "E-Mail öffnen", "Dateien öffnen")),
        _command(("switch to Firefox",), tr("brings its window to the front"), "action",
                 de=("zu Firefox wechseln",)),
        _command(("close Firefox", "close all Firefox"),
                 tr("closes its window (all of them); an app with unsaved work asks to save "
                    "first"), "action", de=("Firefox schließen", "alle Firefox schließen")),
        _command(("minimize Firefox", "maximize Firefox", "restore Firefox"),
                 tr("its window, by name"), "action",
                 de=("Firefox minimieren", "Firefox maximieren")),
    ), note=tr("Any app on the computer, by the name in its menu entry. On GNOME, bringing a "
               "window forward, closing, minimizing, maximizing and restoring need TuxTalk's "
               "GNOME extension. Hyprland and Sway have no minimize, and on Sway maximize is "
               "full screen. On COSMIC, open starts the app again instead of bringing its "
               "window forward, and the others say they can't be done there.")),
    Section(tr("The Window You're In"), APPS, labs=LABS_ACTIONS, commands=(
        _command(("close window", "close this window"),
                 tr("closes it; an app with unsaved work asks to save first"), "action",
                 de=("Fenster schließen",)),
        _command(("minimize window", "maximize window", "restore window"),
                 tr("hides it, fills the screen, or puts it back"), "action",
                 de=("Fenster minimieren", "Fenster maximieren", "Fenster wiederherstellen")),
        _command(("snap left", "snap right", "snap top", "snap bottom",
                  "move window to the left"), tr("fills that half of the screen"), "action",
                 de=("Fenster nach links", "Fenster nach rechts")),
        _command(("snap top left", "snap top right", "snap bottom left", "snap bottom right"),
                 tr("fills that quarter"), "action", de=("Fenster nach oben links",)),
        _command(("center window", "centre window", "move window to the center"),
                 tr("moves it to the middle"), "action", de=("Fenster zentrieren",)),
        _command(("move window to the other screen",),
                 tr("moves it to your other screen (with two or more)"), "action",
                 de=("Fenster auf den anderen Bildschirm",)),
    ), note=tr("On GNOME these need TuxTalk's GNOME extension. Hyprland and Sway have no "
               "minimize or snapping; maximize fills the screen (on Sway, full screen), and "
               "center needs a floating window. COSMIC says they can't be done there.")),
    Section(tr("Clicking by Name"), APPS, labs=LABS_ACTIONS, commands=(
        _command(("click Save", "click on Open", "click the save button"),
                 tr("presses the button, link, tab, menu item, list entry, file or folder "
                    "called that in the window you're in"), "click",
                 de=("klick auf Speichern", "auf Speichern klicken")),
        _command(("show numbers",), tr("puts a number beside everything that can be clicked"),
                 "click", de=("Nummern anzeigen",)),
        _command(("two", "click two"), tr("presses the thing with that number, while numbers "
                    "show"), "click", de=("zwei", "klick zwei")),
        _command(("hide numbers",), tr("takes the numbers down"), "click",
                 de=("Nummern ausblenden",)),
    ), note=tr("Two things with the same name each get a number: say the one you want. "
               "It works where apps tell the desktop's accessibility system what's in them "
               "(KDE and GNOME apps, Firefox, Chrome), with Preferences → Text → "
               "Fine-tuning → Turn on the desktop's accessibility; apps like Claude Desktop, "
               "VS Code and Discord show almost nothing, so use the mouse grid there. On GNOME "
               "it needs TuxTalk's GNOME extension, and on Wayland the numbers need XWayland "
               "(without it, \"click\" and a name still work). If nothing is called what you "
               "said, the words are typed.")),
    Section(tr("The Mouse"), APPS, labs=LABS_ACTIONS, commands=(
        _command(("mouse grid", "show grid"),
                 tr("numbers each part of the screen (a second screen carries on from 10)"),
                 "mouse", de=("Mausraster",)),
        _command(("five", "number five"), tr("zooms into that part, with a new grid inside it"),
                 "mouse", de=("fünf", "Nummer fünf")),
        _command(("click", "double click", "right click", "middle click"),
                 tr("clicks the middle of what the grid shows"), "mouse",
                 de=("Klick", "Doppelklick", "Rechtsklick", "Mittelklick")),
        _command(("click five", "right click 3"), tr("clicks that part straight away"), "mouse",
                 de=("Klick fünf", "Rechtsklick drei")),
        _command(("move here", "move five"), tr("puts the pointer there without clicking"),
                 "mouse", de=("Maus hierhin", "hierhin bewegen")),
        _command(("left", "right 3", "up", "down two"),
                 tr("moves the click dot a little (a number moves it more)"), "mouse",
                 de=("links", "rechts drei", "hoch", "runter zwei")),
        _command(("cancel", "close grid", "hide grid"), tr("closes the grid"), "mouse",
                 de=("abbrechen", "Raster schließen")),
        _command(("left click", "right click", "double click", "middle click"),
                 tr("with no grid: clicks where the pointer is"), "mouse",
                 de=("Linksklick", "Rechtsklick", "Doppelklick")),
    ), note=tr("Where the desktop's own zoom can be used (KDE, GNOME, Cinnamon) it zooms "
               "in about three times on the part you say, and goes back after the click. "
               "The pointer hides while the grid shows; a dot marks the spot. "
               "With no grid or click numbers showing, a bare number or <b>click</b> is typed "
               "as a word. "
               "The grid closes by itself after a minute, a click, Esc, or anything else "
               "you dictate. If the pointer can't be put exactly there, nothing is clicked.")),
    Section(tr("Desktops"), APPS, labs=LABS_ACTIONS, commands=(
        _command(("show desktop",), tr("hides the windows; say it again to bring them back"),
                 "action", de=("Desktop anzeigen",)),
        _command(("show all windows",), tr("every window at once, to pick one"), "action",
                 de=("alle Fenster anzeigen",)),
        _command(("next desktop", "previous desktop", "switch to desktop two",
                  "go to desktop three"), tr("changes the desktop (one to nine)"), "action",
                 de=("nächster Desktop", "zu Desktop zwei wechseln")),
        _command(("move window to desktop two", "move window to the next desktop",
                  "move window to the previous desktop"),
                 tr("sends the window you're in there"), "action",
                 de=("Fenster auf Desktop zwei",)),
    ), note=tr("On GNOME these need TuxTalk's GNOME extension. X11 desktops have all but show "
               "all windows. On Hyprland and Sway a desktop is a numbered workspace, and there's "
               "no show desktop or show all windows. COSMIC says they can't be done there.")),
    Section(tr("Tabs and Pages"), KEYS, labs=LABS_ACTIONS, commands=(
        _command(("new tab", "close tab", "next tab", "previous tab", "reopen tab"),
                 tr("in a browser or any app with tabs"), "action",
                 de=("neuer Tab", "Tab schließen", "nächster Tab", "Tab wieder öffnen")),
        _command(("go back a page", "go forward a page", "reload the page", "refresh the page"),
                 tr("back, forward, reload"), "action",
                 de=("eine Seite zurück", "eine Seite vor", "Seite neu laden")),
        _command(("page up", "page down", "go to the top", "go to the bottom"),
                 tr("a screen at a time, or all the way"), "action",
                 de=("Bild hoch", "Bild runter", "nach ganz oben", "nach ganz unten")),
        _command(("scroll down", "scroll up", "scroll down 5"),
                 tr("scrolls what's under the mouse pointer; a number scrolls more"), "action",
                 de=("nach unten scrollen", "fünf nach unten scrollen")),
        _command(("find on page",), tr("opens the page's search"), "action",
                 de=("auf der Seite suchen",)),
    )),
    Section(tr("Everyday Keys"), KEYS, labs=LABS_ACTIONS, commands=(
        _command(("save the file", "select all", "copy the selection", "paste it",
                  "press escape"), tr("presses the key in the window you're in"), "action",
                 de=("Datei speichern", "alles markieren", "Auswahl kopieren",
                     "Escape drücken")),
    ), note=tr("One word alone (copy, paste, save) is typed: people say those as answers.")),
    Section(tr("Addresses and Search"), KEYS, labs=LABS_ACTIONS, commands=(
        _command(("go to youtube dot com",), tr("opens the address; in a browser, in that tab"),
                 "action", de=("geh zu youtube Punkt com",)),
        _command(("web search cheap tires",), tr("your browser's own search, in a new tab"),
                 "action", de=("Websuche günstige Reifen",)),
    )),
    Section(tr("Sound and Music"), SOUND, labs=LABS_ACTIONS, commands=(
        _command(("volume up", "volume down", "volume up 3", "turn down the volume"),
                 tr("louder or quieter; a number for more steps"), "action",
                 de=("Lautstärke hoch", "Lautstärke runter", "Lautstärke hoch drei")),
        _command(("mute sound", "unmute sound"), tr("turns the sound off or on"), "action",
                 de=("Ton aus", "Ton an")),
        _command(("pause music", "play music", "resume the music"),
                 tr("the player that's playing, or the paused one"), "action",
                 de=("Musik pausieren", "Musik abspielen")),
        _command(("next track", "previous track", "next song"), tr("in that player"), "action",
                 de=("nächster Titel", "vorheriger Titel")),
    )),
    Section(tr("Lock, Screenshots and Help"), SOUND, labs=LABS_ACTIONS, commands=(
        _command(("lock screen", "lock the computer"),
                 tr("your desktop's own lock; the ready beep means it's locked"), "action",
                 de=("Bildschirm sperren",)),
        _command(("take a screenshot",), tr("the whole screen, saved to your screenshots folder"),
                 "action", de=("Bildschirmfoto machen",)),
        _command(("take a screenshot of this window", "screenshot this window",
                  "screenshot the window", "take a window screenshot"),
                 tr("just the window you're in (GNOME and COSMIC: pick it in the screenshot "
                    "tool; not on Hyprland or Sway)"), "action",
                 de=("Bildschirmfoto von diesem Fenster",)),
        _command(("what can I say", "show the voice commands"), tr("opens this list"), "action",
                 de=("was kann ich sagen",)),
    )),
)


def section_note(section):
    """*section*'s note, with the size of this computer's AI download filled in."""
    from tuxtalk.ai import download as ai_download
    return section.note.format(ai_size=ai_download.chosen_model().download_size_text)
