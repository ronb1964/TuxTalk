"""Italian voice commands, a first try no Italian speaker has checked yet:
Discussions on GitHub take corrections. said_commands explains how a phrase
is written. A verb is said to a friend ("apri") or as the infinitive
("aprire").

Left out, as everyday sentences on their own: "correggi questo", "metti la
musica", "ferma la musica", "alla fine", "pagina successiva", and "apri un
altro <app>" without "finestra".
"""
from tuxtalk.command_languages.said_commands import SaidCommands
from tuxtalk.text.italian_marks import ITALIAN as MARKS

_DELETE = "(cancella|cancellare|elimina|eliminare|rimuovi|rimuovere|annulla|annullare)"
_LAST = "(l'ultima |ultima )"
_LAST_N = "[le ](ultime <n>|<n> ultime)"
_SELECT = "(seleziona|selezionare)"
_GO = "(vai|andare)"
_OF_TEXT = "[ del (documento|testo)| della pagina]"
_BACK, _FORWARD = "[vai |torna |andare ]indietro", "[vai |andare ]avanti"
_UP_LINE, _DOWN_LINE = "([vai ]su|sali|salire)", "([vai ]giù|scendi|scendere)"
_OPEN, _CLOSE = "(apri|aprire)", "(chiudi|chiudere)"
_SHOW, _HIDE = "(mostra|mostrare|visualizza)", "(nascondi|nascondere)"
_MOVE = "(sposta|spostare|metti|mettere|manda)"
_WINDOW = "(la |questa |)finestra"
_TAB = "(la |questa |)scheda"
_TO_DESKTOP = "((sul|al|nel) desktop|(sulla|alla) scrivania)"
_CLICK = "([(fai|fare) [un ]]clic|clicca|cliccare)"
_WITH = "(col|con il) (tasto|pulsante)"
_ON = "(sul |sulla |sullo |sull'|sui |sugli |sulle |su )"
_AT = "[ (su|sul) [numero ]<n>| <n>]"
_CONTROLS = {"button": "(sul|su) (pulsante|bottone)", "link": "(sul|su) (link|collegamento)",
             "tab": "(sulla|su) scheda", "menu": "(sul|su) (menu|menù)"}
_UP, _DOWN = "(alza|alzare|aumenta|aumentare)", "(abbassa|abbassare|diminuisci|diminuire)"

_CORNERS = {f"snap {top} {side}": (f"[{_MOVE} la ]finestra in {vertical} a {horizontal}",)
            for top, vertical in (("top", "alto"), ("bottom", "basso"))
            for side, horizontal in (("left", "sinistra"), ("right", "destra"))}

_TARGET = "(questo|tutto|il testo|tutto il testo|questo testo)"
_MAKE = (f"((metti|mettere|scrivi|trasforma|converti|rendi)[ {_TARGET}]"
         "|mettilo|mettila|scrivilo|trasformalo|convertilo|rendilo)")
_TAKE_OUT = ("(togli|togliere|rimuovi|rimuovere|elimina|eliminare|cancella"
             "|cancellare)")
_MARK_NAMES = {
    "commas": "[tutte ]le virgole", "periods": "[tutti ]i punti",
    "semicolons": "[tutti ]i punti e virgola",
    "colons": "[tutti ]i due punti", "question marks": "[tutti ]i punti (interrogativi|di domanda)",
    "exclamation points": "[tutti ]i punti esclamativi", "quotes": "[tutte ]le virgolette",
    "hyphens": "[tutti ]i trattini", "dashes": "[tutte ]le lineette",
    "parentheses": "[tutte ]le parentesi[ tonde]",
    "square brackets": "[tutte ]le parentesi quadre",
    "apostrophes": "[tutti ]gli apostrofi",
    "punctuation": "([tutta ]la punteggiatura|[tutti ]i segni di punteggiatura)",
}
_COLOURS = {"red": "rosso", "blue": "blu", "green": "verde", "yellow": "giallo",
            "orange": "arancione", "purple": "viola", "black": "nero", "white": "bianco",
            "gray": "grigio", "pink": "rosa", "brown": "marrone"}

ITALIAN = SaidCommands(
    lang="it",
    please=("per favore", "per piacere", "per cortesia"),
    numbers={"un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5,
             "sei": 6, "sette": 7, "otto": 8, "nove": 9, "dieci": 10},
    articles={"il": "the", "lo": "the", "la": "the", "l'": "the", "i": "the", "gli": "the",
              "le": "the", "un": "a", "uno": "a", "una": "a", "un'": "a", "dei": "a",
              "delle": "a", "degli": "a", "del": "the", "dello": "the", "della": "the",
              "dell'": "the", "mio": "my", "mia": "my", "miei": "my", "mie": "my",
              "tuo": "your", "tua": "your", "tuoi": "your", "tue": "your", "questo": "this",
              "questa": "this", "questi": "this", "queste": "this"},
    sentence_words="""ciò quello quella quelli quelle quindi ora adesso poi qui qua lì là ancora
        altro altra altri altre tutto tutta tutti tutte qualcosa niente nulla più meno bene meglio
        presto subito di del dello della dell dei degli delle a al allo alla all ai agli alle in
        nel nella con senza da dal dalla per e ed o che chi me te se ci vi mi ti lui lei loro suo
        sua suoi sue nostro nostra domani dopo anche su sul sulla così bocca casa""",
    apps={"browser": "browser", "navigatore": "browser", "browser web": "browser",
          "posta": "email", "posta elettronica": "email", "mail": "email", "e mail": "email",
          "email": "email", "i file": "files", "i miei file": "files",
          "gestore file": "files", "gestore di file": "files",
          "gestore dei file": "files", "esplora file": "files", "editor di testo": "text editor",
          "calcolatrice": "calculator", "terminale": "terminal"},
    never_apps="""file documento cartella finestra sessione conto account applicazione programma
        posizione connessione immagine foto menu menù segnalibro collegamento link messaggio rete
        sistema pagina porta impostazione""",
    marks=MARKS,
    literal=("literal", "letterale"),
    undo={
        "delete last word": (f"{_DELETE} {_LAST}parola",),
        "delete last {n} words": (f"{_DELETE} {_LAST_N} parole",),
        "delete last sentence": (f"{_DELETE} {_LAST}frase",),
        "delete last {n} sentences": (f"{_DELETE} {_LAST_N} frasi",),
        "delete last paragraph": (f"{_DELETE} [l']ultimo paragrafo",),
        "delete last {n} paragraphs": (
            f"{_DELETE} [gli ](ultimi <n>|<n> ultimi) paragrafi",),
        "delete everything": (
            "(cancella|cancellare|elimina|eliminare) tutto[ il testo]",),
    },
    select={
        "select that": (f"{_SELECT} (questo|quello|ciò che ho detto|quello che ho detto)",),
        "select the last word": (f"{_SELECT} {_LAST}parola",),
        "select the last {n} words": (f"{_SELECT} {_LAST_N} parole",),
        "select the last sentence": (f"{_SELECT} {_LAST}frase",),
        "select the last {n} sentences": (f"{_SELECT} {_LAST_N} frasi",),
        "select the last paragraph": (f"{_SELECT} [l']ultimo paragrafo",),
        "select the last {n} paragraphs": (
            f"{_SELECT} [gli ](ultimi <n>|<n> ultimi) paragrafi",),
        "select all": (f"{_SELECT} tutto[ il testo]",),
        "select the line": (f"{_SELECT} [la |questa ]riga",),
        "select the next {n} words": (
            f"{_SELECT} [la ](parola successiva|prossima parola)",
            f"{_SELECT} [le ](<n> parole successive|prossime <n> parole)"),
        "select the previous {n} words": (
            f"{_SELECT} [la ]parola precedente", f"{_SELECT} [le ]<n> parole precedenti",
            f"{_SELECT} [le ]precedenti <n> parole"),
        "select the next {n} lines": (
            f"{_SELECT} [la ](riga successiva|prossima riga)",
            f"{_SELECT} [le ](<n> righe successive|prossime <n> righe)"),
        "select the previous {n} lines": (
            f"{_SELECT} [la ]riga precedente", f"{_SELECT} [le ]<n> righe precedenti",
            f"{_SELECT} [le ]precedenti <n> righe"),
        "select to the end of the line": (f"{_SELECT} fino alla fine della riga",),
        "select to the start of the line": (f"{_SELECT} fino all'inizio della riga",),
        "select to the end": (f"{_SELECT} fino alla fine{_OF_TEXT}",),
        "select to the start": (f"{_SELECT} fino all'inizio{_OF_TEXT}",),
        "go to the end of the line": (f"{_GO} (alla fine della|a fine) riga",),
        "go to the start of the line": (f"{_GO} (all'inizio della|a inizio) riga",),
        "go to the end": (f"{_GO} alla fine{_OF_TEXT}",),
        "go to the start": (f"{_GO} all'inizio{_OF_TEXT}",),
        "go back a word": (f"{_BACK} di (una|1) parola", "parola precedente"),
        "go back {n} words": (f"{_BACK} di <n> parole", "<n> parole indietro"),
        "go forward a word": (f"{_FORWARD} di (una|1) parola", "parola successiva"),
        "go forward {n} words": (f"{_FORWARD} di <n> parole", "<n> parole avanti"),
        "go back a letter": (f"{_BACK} di (una lettera|un carattere|1 lettera|1 carattere)",),
        "go back {n} letters": (f"{_BACK} di <n> (lettere|caratteri)",),
        "go forward a letter": (f"{_FORWARD} di (una lettera|un carattere|1 lettera|1 carattere)",),
        "go forward {n} letters": (f"{_FORWARD} di <n> (lettere|caratteri)",),
        "go up a line": (f"{_UP_LINE} di (una|1) riga",),
        "go up {n} lines": (f"{_UP_LINE} di <n> righe", "<n> righe (su|più su|in su)"),
        "go down a line": (f"{_DOWN_LINE} di (una|1) riga",),
        "go down {n} lines": (f"{_DOWN_LINE} di <n> righe", "<n> righe (giù|più giù|in giù)"),
        "unselect": ("(deseleziona|deselezionare)[ tutto]",
                     "(annulla|annullare|togli) la selezione"),
    },
    actions={
        "new tab": ("nuova scheda",
                    f"{_OPEN} (una [nuova ]scheda|una scheda nuova|un'altra scheda)"),
        "reopen tab": (f"(riapri|riaprire) {_TAB}[ chiusa]",),
        "close tab": (f"{_CLOSE} {_TAB}",),
        "next tab": ("scheda successiva", "prossima scheda"),
        "previous tab": ("scheda precedente",),
        "go back a page": (f"{_BACK} di una pagina", "una pagina indietro"),
        "go forward a page": (f"{_FORWARD} di una pagina", "una pagina avanti"),
        "reload the page": ("(ricarica|ricaricare|aggiorna|aggiornare) la pagina",),
        "page up": ("pagina (su|in su)",),
        "page down": ("pagina (giù|in giù)",),
        "go to the top": (f"{_GO} in cima alla pagina", f"{_GO} all'inizio{_OF_TEXT}"),
        "go to the bottom": (f"{_GO} in fondo alla pagina", f"{_GO} alla fine{_OF_TEXT}"),
        "scroll down {n}": (
            "(scorri|scorrere) (verso il basso|in basso|giù|in giù)[ di <n>| <n>]",),
        "scroll up {n}": (
            "(scorri|scorrere) (verso l'alto|in alto|su|in su)[ di <n>| <n>]",),
        "find on page": ("(cerca|cercare|trova) (nella|in questa) pagina",),
        "save the file": ("(salva|salvare) il (file|documento)",),
        "select all": (f"{_SELECT} tutto",),
        "copy the selection": ("(copia|copiare) la selezione",),
        "paste it": ("(incolla|incollare) (questo|gli appunti|il testo copiato)", "incollalo"),
        "press escape": ("(premi|premere) [il tasto ](esc|escape)",),
        "move window to desktop {n}": (f"[{_MOVE} la ]finestra {_TO_DESKTOP} <n>",),
        "move window to the next desktop": (
            f"{_MOVE} la finestra ((sul|al) desktop successivo"
            "|(sulla|alla) scrivania successiva)",),
        "move window to the previous desktop": (f"{_MOVE} la finestra {_TO_DESKTOP} precedente",),
        "move window to the other screen": (
            f"[{_MOVE} la ]finestra sull'altro (schermo|monitor)",),
        **_CORNERS,
        "snap left": (f"[{_MOVE} la ]finestra a sinistra",),
        "snap right": (f"[{_MOVE} la ]finestra a destra",),
        "snap top": (f"[{_MOVE} la ]finestra in alto",),
        "snap bottom": (f"[{_MOVE} la ]finestra in basso",),
        "center window": (f"(centra|centrare) {_WINDOW}",),
        "minimize window": (f"(riduci|ridurre|minimizza|minimizzare) {_WINDOW}[ a icona]",
                            f"(riduci|ridurre) a icona {_WINDOW}"),
        "maximize window": (f"(ingrandisci|ingrandire|massimizza|massimizzare) {_WINDOW}",),
        "restore window": (f"(ripristina|ripristinare) {_WINDOW}",),
        "close window": (f"{_CLOSE} {_WINDOW}",),
        "show desktop": (f"{_SHOW} (il desktop|la scrivania)",),
        "show all windows": (f"{_SHOW} tutte le finestre",),
        "next desktop": ("[(vai|passa) al ]desktop successivo",
                         "[(vai|passa) alla ]scrivania successiva"),
        "previous desktop": ("[(vai|passa) al ]desktop precedente",
                             "[(vai|passa) alla ]scrivania precedente"),
        "switch to desktop {n}": (f"({_GO}|passa|passare) {_TO_DESKTOP} <n>",),
        "volume up {n}": (f"{_UP} (il volume|l'audio)[ di <n>| <n>]",),
        "volume down {n}": (f"{_DOWN} (il volume|l'audio)[ di <n>| <n>]",),
        "mute the sound": (
            "(disattiva|disattivare|silenzia|silenziare|togli) (l'audio|il volume)",),
        "unmute the sound": ("(riattiva|riattivare|rimetti|ripristina) (l'audio|il volume)",),
        "pause music": ("(metti|mettere) (la musica in pausa|in pausa la musica)",),
        "play music": ("(riprendi|riprendere|riproduci|riprodurre) la musica",),
        "next track": ("(canzone|traccia) successiva", "brano successivo",
                       "prossim(a canzone|o brano)"),
        "previous track": ("(canzone|traccia|brano) precedente",),
        "lock the screen": ("(blocca|bloccare) (lo schermo|il computer)",),
        "screenshot this window": (
            "(fai|fare|scatta) uno screenshot (della|di questa) finestra",
            "(cattura|catturare) (la|questa) finestra"),
        "take a screenshot": ("(fai|fare|scatta) uno screenshot", "(cattura|catturare) lo schermo"),
        "what can i say": ("[che ]cosa posso dire", f"{_SHOW} i comandi[ vocali]"),
        "mouse grid": ("griglia [del ]mouse", f"{_SHOW} la griglia"),
        "close grid": (f"({_CLOSE}|{_HIDE}) la griglia",),
        "cancel": ("annulla", "annullare"),
        "show numbers": (f"{_SHOW} i numeri",),
        "hide numbers": (f"{_HIDE} i numeri",),
        "move here": ("[(sposta|metti) il ](mouse|puntatore) qui", "sposta qui"),
        "move {n}": (f"({_GO}|sposta) (al|sul) <n>",),
        "left click {n}": (f"{_CLICK} (sinistro|col sinistro|{_WITH} sinistro){_AT}",),
        "right click {n}": (f"{_CLICK} (destro|col destro|{_WITH} destro){_AT}",),
        "middle click {n}": (f"{_CLICK} (centrale|di mezzo|{_WITH} centrale){_AT}",),
        "double click {n}": (f"[(fai|fare) [un ]]doppio clic{_AT}",),
        "click {n}": (f"{_CLICK}{_AT}",),
        **{f"click {{name}} {kind}": (f"{_CLICK} {said} <name>",)
           for kind, said in _CONTROLS.items()},
        "click {name}": (f"{_CLICK} {_ON}<name>",),
        "{n}": ("[numero ]<n>",),
        "left {n}": ("[a ]sinistra[ di <n>| <n>]",),
        "right {n}": ("[a ]destra[ di <n>| <n>]",),
        "up {n}": ("(su|in alto)[ di <n>| <n>]",),
        "down {n}": ("(giù|in basso)[ di <n>| <n>]",),
        "open another {app}": (f"{_OPEN} (un'altra|una nuova) finestra [di ]<app>",),
        "close all {app}": (f"{_CLOSE} tutte le finestre [di ]<app>",),
        "open {app}": (f"{_OPEN} <app>",),
        "start {app}": ("(avvia|avviare|lancia|lanciare) <app>",),
        "switch to {the app}": ("(passa|passare) (al |alla |allo |all')<app>",),
        "switch to files": ("(passa|passare) ai (file|miei file)",),
        "switch to {app}": ("(passa|passare) a <app>",),
        "close {app}": (f"{_CLOSE} <app>",),
        "minimize {app}": ("(riduci|ridurre) (a icona <app>|<app> a icona)",
                           "(riduci|ridurre|minimizza|minimizzare) <app>"),
        "maximize {app}": ("(ingrandisci|ingrandire|massimizza|massimizzare) <app>",),
        "restore {app}": ("(ripristina|ripristinare) <app>",),
    },
    edits={
        "make this all caps": (f"[{_MAKE} |{_TARGET} ][in ](maiuscolo|maiuscole)",),
        "make this lower case": (f"[{_MAKE} |{_TARGET} ][in ](minuscolo|minuscole)",),
        "make this title case": (
            f"[{_MAKE} ][con le ]iniziali maiuscole",
            f"[{_MAKE} ][una |la ]maiuscola a ogni parola",
            f"[{_MAKE} ]ogni parola con la maiuscola"),
        **{f"remove the {english}": (f"{_TAKE_OUT} {said}",)
           for english, said in _MARK_NAMES.items()},
        "remove the bullets": (
            f"{_TAKE_OUT} (i punti elenco|i pallini|la numerazione|i numeri dell'elenco)",),
        "make this a numbered list": (
            f"[({_MAKE}|fai|fanne|crea) ][in |come ]([un ]elenco numerato"
            "|[una ]lista numerata)",
            f"(numera|numerare) {_TARGET}"),
        "make this a bulleted list": (
            f"[({_MAKE}|fai|fanne|crea) ][in |come ]([un ]elenco[ puntato]"
            "|[una ]lista[ puntata])",),
        "indent this": (f"(rientra|indenta|indentare) {_TARGET}",
                        "(aumenta|aggiungi) (il rientro|un rientro)"),
        "unindent this": ("(togli|togliere|rimuovi|rimuovere|riduci|diminuisci) il rientro",),
        "delete this": (f"{_TAKE_OUT} {_TARGET}",
                        "(cancella|cancellare|elimina|eliminare) la selezione",
                        "(cancellalo|eliminalo|toglilo)"),
        "make this bold and italic": (
            f"[{_MAKE} ]in (grassetto e [in ]corsivo|corsivo e [in ]grassetto)",),
        "make this bold": (f"[{_MAKE} ]in (grassetto|neretto)",),
        "make this italic": (f"[{_MAKE} ]in corsivo",),
        "underline this": (f"(sottolinea|sottolineare) {_TARGET}", "sottolinealo"),
        **{f"make this {english}": (f"[{_MAKE} ][in |di ]{said}",)
           for english, said in _COLOURS.items()},
        "make this bigger": (
            "(ingrandisci|ingrandire) (il carattere|le lettere|i caratteri)",
            "[metti ](il carattere più grande|(le lettere|i caratteri) più grandi)"),
        "make this smaller": (
            "(rimpicciolisci|riduci|ridurre) (il carattere|le lettere|i caratteri)",
            "[metti ](il carattere più piccolo|le lettere più piccole|i caratteri più piccoli)"),
        "change the font": ("(cambia|cambiare) [il ](carattere|font)",
                            "(cambia|cambiare) (il colore|la dimensione) (del testo|del carattere"
                            "|dei caratteri|delle lettere)"),
        "center this": (f"(centra|centrare) {_TARGET}", "centralo"),
        "make this strikethrough": (f"(barra|barrare) {_TARGET}", "[in ]barrato"),
    },
    remove_word=(f"{_TAKE_OUT} (la parola|le parole|l'espressione) <name>",),
    fix_word=("(correggi|correggere) (la |questa |l'ultima |)parola",),
    remember=("(ricorda|ricordati|memorizza) (questo|questa parola|queste parole)",),
    edit_that=("(modifica|modificare) (questo|quello|ciò)",),
    edit_verbs="""fai fallo falla fanne rendi rendilo rendila metti mettilo mettila cambia
        cambialo sostituisci scrivi scrivilo riscrivi riscrivilo aggiungi togli rimuovi elimina
        cancella accorcia accorcialo abbrevia abbrevialo allunga allungalo sviluppa traduci
        traducilo traducila correggi correggilo riformula riformulalo riassumi riassumilo
        semplifica semplificalo ordina ordinalo dividi dividilo separa unisci uniscilo trasforma
        trasformalo converti convertilo migliora miglioralo numera rientra
        indenta sottolinea aumenta riduci ingrandisci barra crea puoi potresti
        tradurre correggere accorciare riassumere semplificare riscrivere togliere rimuovere
        cambiare aggiungere""",
    and_word="e",
    then_words="poi|dopo|inoltre|anche",
    relayout=r"elench\w*|elenco|list[ae]|numera\w*|unisci\w*|combina\w*|una (?:sola )?riga"
             r"|paragraf\w*|accorcia\w*|più (?:corto|breve)|abbrevia\w*|riassu\w*|e ?-?mail|lettera"
             r"|dividi\w*|separa\w*|frasi|ordina\w*|alfabetic\w*|poesia|tabella|schema|scaletta",
    go_to=("(vai|andare) su", _OPEN, "visita"),
    dot="punto",
    slash="(?:slash|barra)",
    web_search=("(cerca|cercare) (sul web|su internet|in internet|in rete)", "ricerca web"),
    not_searched="di|del|dello|della|dell['’]|dei|degli|delle|ma|e|ed",
    listed={
        "delete last word": ("cancella l'ultima parola", "elimina l'ultima parola"),
        "delete last sentence": ("cancella l'ultima frase",),
        "delete last paragraph": ("cancella l'ultimo paragrafo",),
        "delete last 3 words": ("cancella le ultime tre parole",),
        "delete everything": ("cancella tutto",),
        "fix that word": ("correggi la parola", "correggi questa parola"),
        "remember that": ("ricorda questo", "ricorda questa parola"),
        "make this more formal": ("rendilo più formale", "correggi la grammatica",
                                  "rendilo più cordiale"),
        "make this all caps": ("tutto maiuscolo", "tutto minuscolo", "iniziali maiuscole",
                               "rientra il testo", "togli il rientro"),
        "make this a bulleted list": ("fai un elenco puntato", "fai un elenco numerato"),
        "remove the commas": ("togli le virgole", "togli la parola testing",
                              "togli i punti elenco", "elimina questo"),
        "make this bold": ("metti in grassetto", "metti in corsivo", "sottolinea questo"),
        "edit that, make it shorter": ("modifica questo, rendilo più corto",),
        "select that": ("seleziona questo", "seleziona l'ultima frase",
                        "seleziona le ultime tre parole", "seleziona l'ultimo paragrafo"),
        "select all": ("seleziona tutto", "seleziona la riga", "seleziona la parola successiva",
                       "seleziona le due parole precedenti"),
        "select to the end of the line": (
            "seleziona fino alla fine della riga", "seleziona fino all'inizio della riga",
            "seleziona fino alla fine", "seleziona fino all'inizio"),
        "go to the end of the line": ("vai alla fine della riga", "vai all'inizio della riga",
                                      "vai alla fine", "vai all'inizio"),
        "go back 3 words": ("indietro di tre parole", "avanti di una parola", "parola successiva",
                            "parola precedente", "indietro di due lettere", "su di due righe",
                            "giù di una riga"),
        "unselect": ("deseleziona", "annulla la selezione"),
        "open Firefox": ("apri Firefox", "avvia Firefox"),
        "open another Firefox": ("apri un'altra finestra di Firefox",),
        "open Firefox Flatpak": ("apri Firefox Flatpak", "apri Firefox Snap"),
        "open the browser": ("apri il browser", "apri la posta", "apri i file",
                             "apri l'editor di testo", "apri il terminale"),
        "switch to Firefox": ("passa a Firefox",),
        "close Firefox": ("chiudi Firefox", "chiudi tutte le finestre di Firefox"),
        "minimize Firefox": ("riduci Firefox", "ingrandisci Firefox", "ripristina Firefox"),
        "close window": ("chiudi la finestra",),
        "minimize window": ("riduci la finestra", "ingrandisci la finestra",
                            "ripristina la finestra"),
        "snap left": ("finestra a sinistra", "finestra a destra", "finestra in alto",
                      "finestra in basso"),
        "snap top left": ("finestra in alto a sinistra", "finestra in basso a destra"),
        "center window": ("centra la finestra",),
        "move window to the other screen": ("finestra sull'altro schermo",),
        "click Save": ("clicca su Salva", "clicca sul pulsante Apri"),
        "show numbers": ("mostra i numeri",),
        "two": ("due", "clicca sul due"),
        "hide numbers": ("nascondi i numeri",),
        "mouse grid": ("griglia del mouse", "mostra la griglia"),
        "five": ("cinque", "numero cinque"),
        "click": ("clic", "doppio clic", "clic destro", "clic centrale"),
        "click five": ("clic sul cinque", "clic destro sul tre"),
        "move here": ("mouse qui", "vai al cinque"),
        "left": ("a sinistra", "a destra tre", "in alto", "in basso due"),
        "cancel": ("annulla", "chiudi la griglia"),
        "left click": ("clic sinistro", "clic destro", "doppio clic", "clic centrale"),
        "show desktop": ("mostra il desktop",),
        "show all windows": ("mostra tutte le finestre",),
        "next desktop": ("desktop successivo", "desktop precedente", "vai al desktop due"),
        "move window to desktop two": (
            "finestra sul desktop due", "sposta la finestra sul desktop successivo",
            "sposta la finestra sul desktop precedente"),
        "new tab": ("nuova scheda", "chiudi la scheda", "scheda successiva", "scheda precedente",
                    "riapri la scheda"),
        "go back a page": ("indietro di una pagina", "avanti di una pagina", "ricarica la pagina"),
        "page up": ("pagina su", "pagina giù", "vai in cima alla pagina",
                    "vai in fondo alla pagina"),
        "scroll down": ("scorri verso il basso", "scorri verso l'alto",
                        "scorri verso il basso di cinque"),
        "find on page": ("cerca nella pagina",),
        "save the file": ("salva il file", "seleziona tutto", "copia la selezione",
                          "incolla questo", "premi esc"),
        "go to youtube dot com": ("vai su youtube punto com",),
        "web search cheap tires": ("cerca sul web gomme economiche",),
        "volume up": ("alza il volume", "abbassa il volume", "alza il volume di tre"),
        "mute sound": ("disattiva l'audio", "riattiva l'audio"),
        "pause music": ("metti in pausa la musica", "riprendi la musica"),
        "next track": ("canzone successiva", "canzone precedente"),
        "lock screen": ("blocca lo schermo",),
        "take a screenshot": ("fai uno screenshot",),
        "take a screenshot of this window": ("fai uno screenshot di questa finestra",),
        "what can I say": ("cosa posso dire?", "mostra i comandi vocali"),
    },
)
