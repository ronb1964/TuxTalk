"""Spanish voice commands, a first try written without a Spanish speaker:
Discussion #60 on GitHub takes corrections. said_commands explains how a
phrase is written. The verbs are said as to a friend ("abre") or as the
infinitive ("abrir"), never as "usted" ("abra"), which is how instructions
for someone else are written ("Haga clic en Guardar").

Left out, as everyday sentences on their own: "corrige eso", "pon música",
"al final", "página anterior", and "abre otro <app>" without "ventana".
"""
from tuxtalk.command_languages.said_commands import SaidCommands
from tuxtalk.text.spanish_marks import SPANISH as MARKS

_DELETE = "(borra|borrar|elimina|eliminar|quita|quitar|deshaz|deshacer)"
_SELECT = "(selecciona|seleccionar)"
_GO = "(ve|vete|ir)"
_END, _START = "(final|fin)", "(principio|inicio|comienzo)"
_OF_TEXT = "[ del (documento|texto)| de la página]"
_OPEN, _CLOSE = "(abre|abrir)", "(cierra|cerrar)"
_SHOW, _HIDE = "(muestra|mostrar)", "(oculta|ocultar|esconde|esconder)"
_MOVE = "(mueve|mover|pon|envía)"
_WINDOW = "(la |esta |)ventana"
_TAB = "(la |esta |)pestaña"
_TAKE = "(haz|hacer|toma|tomar|saca|sacar)"
_CLICK = "(clic|click)"
_AT = "[ en [el ][número ]<n>| <n>]"
_CONTROLS = {"button": "botón", "link": "enlace", "tab": "pestaña", "menu": "menú"}

_CORNERS = {f"snap {top} {side}": (f"[{_MOVE} la ]ventana {arriba} a la {derecha}",)
            for top, arriba in (("top", "arriba"), ("bottom", "abajo"))
            for side, derecha in (("left", "izquierda"), ("right", "derecha"))}

_TARGET = "(esto|eso|todo|el texto|todo el texto|este texto)"
_MAKE = (f"((pon|haz|escribe|pasa|cambia|convierte|transforma)[ {_TARGET}]"
         "|ponlo|hazlo|escríbelo|pásalo|cámbialo|conviértelo)")
_TAKE_OUT = "(quita|quitar|elimina|eliminar|borra|borrar)[ todas| todos]"
_MARK_NAMES = {
    "commas": "las comas", "periods": "los puntos",
    "semicolons": "(los puntos y coma[s]|el punto y coma)",
    "colons": "los dos puntos", "question marks": "los signos de interrogación",
    "exclamation points": "los signos de (exclamación|admiración)",
    "quotes": "las comillas", "hyphens": "los guiones", "dashes": "las rayas",
    "parentheses": "los paréntesis", "square brackets": "los corchetes",
    "apostrophes": "los apóstrofos",
    "punctuation": "(la puntuación|los signos de puntuación)",
}
_COLOURS = {"red": "rojo", "blue": "azul", "green": "verde", "yellow": "amarillo",
            "orange": "naranja", "purple": "morado", "black": "negro", "white": "blanco",
            "gray": "gris", "pink": "rosa", "brown": "marrón"}

SPANISH = SaidCommands(
    lang="es",
    please=("por favor",),
    numbers={"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
             "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10},
    articles={"el": "the", "la": "the", "los": "the", "las": "the", "un": "a", "una": "a",
              "mi": "my", "mis": "my", "tu": "your", "tus": "your", "este": "this",
              "esta": "this", "ese": "that", "esa": "that",
              "del": "the"},
    sentence_words="""eso esto ya ahora luego aquí ahí allí otra otro vez todo todos todas algo
        nada más bien mejor de del al a en con sin por para y o que me te se lo le nos su sus
        nuestro nuestra mañana hoy después también""",
    apps={"navegador": "browser", "navegador web": "browser", "correo": "email",
          "correo electrónico": "email", "archivos": "files", "gestor de archivos": "files",
          "editor de texto": "text editor", "editor de textos": "text editor",
          "calculadora": "calculator",
          # "Cierra la caja" is any box: Caja, MATE's files, goes by its bare name.
          "la caja": None},
    never_apps="""archivo documento carpeta ventana sesión cuenta aplicación programa ubicación
        conexión imagen foto menú marcador enlace mensaje red sistema""",
    marks=MARKS,
    literal=("literal",),
    undo={
        "delete last word": (f"{_DELETE} [la ]última palabra",),
        "delete last {n} words": (f"{_DELETE} [las ](últimas <n>|<n> últimas) palabras",),
        "delete last sentence": (f"{_DELETE} [la ]última (frase|oración)",),
        "delete last {n} sentences": (
            f"{_DELETE} [las ](últimas <n>|<n> últimas) (frases|oraciones)",),
        "delete last paragraph": (f"{_DELETE} [el ]último párrafo",),
        "delete last {n} paragraphs": (f"{_DELETE} [los ](últimos <n>|<n> últimos) párrafos",),
        "delete everything": ("(borra|borrar) todo[ el texto]",),
    },
    select={
        "select that": (f"{_SELECT} (eso|esto|lo que (dije|he dicho)|lo último)",),
        "select the last word": (f"{_SELECT} [la ]última palabra",),
        "select the last {n} words": (f"{_SELECT} [las ](últimas <n>|<n> últimas) palabras",),
        "select the last sentence": (f"{_SELECT} [la ]última (frase|oración)",),
        "select the last {n} sentences": (
            f"{_SELECT} [las ](últimas <n>|<n> últimas) (frases|oraciones)",),
        "select the last paragraph": (f"{_SELECT} [el ]último párrafo",),
        "select the last {n} paragraphs": (
            f"{_SELECT} [los ](últimos <n>|<n> últimos) párrafos",),
        "select all": (f"{_SELECT} todo[ el texto]",),
        "select the line": (f"{_SELECT} [la |esta ]línea",),
        "select the next {n} words": (
            f"{_SELECT} [la ](siguiente|próxima) palabra", f"{_SELECT} la palabra siguiente",
            f"{_SELECT} [las ](siguientes <n>|<n> siguientes|próximas <n>|<n> próximas) palabras",
            f"{_SELECT} [las ]<n> palabras siguientes"),
        "select the previous {n} words": (
            f"{_SELECT} la palabra anterior", f"{_SELECT} [las ]<n> palabras anteriores",
            f"{_SELECT} [las ]anteriores <n> palabras"),
        "select the next {n} lines": (
            f"{_SELECT} [la ](siguiente|próxima) línea", f"{_SELECT} la línea siguiente",
            f"{_SELECT} [las ](siguientes <n>|<n> siguientes|próximas <n>|<n> próximas) líneas",
            f"{_SELECT} [las ]<n> líneas siguientes"),
        "select the previous {n} lines": (
            f"{_SELECT} la línea anterior", f"{_SELECT} [las ]<n> líneas anteriores"),
        "select to the end of the line": (f"{_SELECT} hasta el {_END} de la línea",),
        "select to the start of the line": (f"{_SELECT} hasta el {_START} de la línea",),
        "select to the end": (f"{_SELECT} hasta el {_END}{_OF_TEXT}",),
        "select to the start": (f"{_SELECT} hasta el {_START}{_OF_TEXT}",),
        "go to the end of the line": (f"{_GO} al {_END} de la línea",),
        "go to the start of the line": (f"{_GO} al {_START} de la línea",),
        "go to the end": (f"{_GO} al {_END}{_OF_TEXT}",),
        "go to the start": (f"{_GO} al {_START}{_OF_TEXT}",),
        "go back {n} words": (
            "(retrocede|retroceder|vuelve) <n> palabra[s]", "<n> palabra[s] atrás",
            "palabra anterior"),
        "go forward {n} words": (
            "(avanza|avanzar) <n> palabra[s]", "<n> palabra[s] adelante",
            "siguiente palabra", "palabra siguiente"),
        "go back {n} letters": (
            "(retrocede|retroceder|vuelve) <n> (letra|carácter)[s|es]",
            "(retrocede|retroceder|vuelve) <n> caracteres"),
        "go forward {n} letters": (
            "(avanza|avanzar) <n> (letra|carácter)[s]", "(avanza|avanzar) <n> caracteres"),
        "go up {n} lines": ("(sube|subir) <n> línea[s]", "<n> línea[s] arriba"),
        "go down {n} lines": ("(baja|bajar) <n> línea[s]", "<n> línea[s] abajo"),
        "unselect": ("deselecciona[r][ todo]", "(quita|quitar|anula|anular) la selección"),
    },
    actions={
        "new tab": ("nueva pestaña", "pestaña nueva",
                    f"{_OPEN} (una [nueva ]pestaña|una pestaña nueva|otra pestaña)"),
        "reopen tab": ("(reabre|reabrir) la pestaña[ cerrada]",
                       "(vuelve|volver) a abrir la pestaña[ cerrada]"),
        "close tab": (f"{_CLOSE} {_TAB}",),
        "next tab": ("(siguiente|próxima) pestaña", "pestaña siguiente"),
        "previous tab": ("pestaña anterior",),
        "go back a page": ("(retrocede|retroceder|vuelve) una página", "una página atrás"),
        "go forward a page": ("(avanza|avanzar) una página", "una página adelante"),
        "reload the page": ("(recarga|recargar|actualiza|actualizar) la página",),
        "page up": ("página arriba",),
        "page down": ("página abajo",),
        "go to the top": (f"{_GO} arriba del todo", f"{_GO} al {_START}{_OF_TEXT}"),
        "go to the bottom": (f"{_GO} abajo del todo", f"{_GO} al {_END}{_OF_TEXT}"),
        "scroll down {n}": ("(desplázate|desplazar) hacia abajo[ <n>]",
                            "(baja|bajar) la página[ <n>]"),
        "scroll up {n}": ("(desplázate|desplazar) hacia arriba[ <n>]",
                          "(sube|subir) la página[ <n>]"),
        "find on page": ("(busca|buscar) en (la|esta) página",),
        "save the file": ("(guarda|guardar) el (archivo|documento)",),
        "select all": (f"{_SELECT} todo",),
        "copy the selection": ("(copia|copiar) la selección",),
        "paste it": ("(pega|pegar) (eso|lo copiado|el portapapeles)",),
        "press escape": ("(pulsa|pulsar|presiona|presionar) [la tecla ](escape|esc)",),
        "move window to desktop {n}": (f"[{_MOVE} la ]ventana al escritorio <n>",),
        "move window to the next desktop": (
            f"{_MOVE} la ventana al (siguiente escritorio|escritorio siguiente)",),
        "move window to the previous desktop": (f"{_MOVE} la ventana al escritorio anterior",),
        "move window to the other screen": (f"[{_MOVE} la ]ventana a la otra pantalla",),
        **_CORNERS,
        "snap left": (f"[{_MOVE} la ]ventana a la izquierda",),
        "snap right": (f"[{_MOVE} la ]ventana a la derecha",),
        "snap top": (f"[{_MOVE} la ]ventana arriba",),
        "snap bottom": (f"[{_MOVE} la ]ventana abajo",),
        "center window": (f"(centra|centrar) {_WINDOW}",),
        "minimize window": (f"(minimiza|minimizar) {_WINDOW}",),
        "maximize window": (f"(maximiza|maximizar) {_WINDOW}",),
        "restore window": (f"(restaura|restaurar) {_WINDOW}",),
        "close window": (f"{_CLOSE} {_WINDOW}",),
        "show desktop": (f"{_SHOW} el escritorio",),
        "show all windows": (f"{_SHOW} todas las ventanas",),
        "next desktop": (f"[{_GO} al ](siguiente escritorio|escritorio siguiente)",),
        "previous desktop": (f"[{_GO} al ]escritorio anterior",),
        "switch to desktop {n}": (f"({_GO}|cambia|cambiar) al escritorio <n>",),
        "volume up {n}": ("(sube|subir) el volumen[ en <n>| <n>]",),
        "volume down {n}": ("(baja|bajar) el volumen[ en <n>| <n>]",),
        "mute the sound": ("(silencia|silenciar|quita|quitar) el sonido",),
        "unmute the sound": ("(activa|activar|devuelve) el sonido",),
        "pause music": ("(pausa|pausar|detén|detener) la música",),
        "play music": ("(reproduce|reproducir|reanuda|reanudar|continúa) la música",),
        "next track": ("(siguiente|próxima) (canción|pista)", "(canción|pista) siguiente"),
        "previous track": ("(canción|pista) anterior",),
        "lock the screen": (
            "(bloquea|bloquear) (la pantalla|el ordenador|la computadora|el equipo)",),
        "screenshot this window": (
            f"{_TAKE} una captura[ de pantalla] de (la|esta) ventana",),
        "take a screenshot": (f"{_TAKE} una captura de pantalla",),
        "what can i say": ("qué puedo decir", f"{_SHOW} los comandos[ de voz]"),
        "mouse grid": ("(cuadrícula|rejilla) del ratón", f"{_SHOW} la (cuadrícula|rejilla)"),
        "close grid": (f"({_CLOSE}|{_HIDE}) la (cuadrícula|rejilla)",),
        "cancel": ("cancela", "cancelar"),
        "show numbers": (f"{_SHOW} [los ]números",),
        "hide numbers": (f"{_HIDE} [los ]números",),
        "move here": ("[mueve |pon |](el |)(ratón|puntero) aquí", "mueve aquí"),
        "move {n}": ("(mueve|ve) al <n>",),
        "left click {n}": (f"[haz ]{_CLICK} izquierdo{_AT}",),
        "right click {n}": (f"[haz ]{_CLICK} derecho{_AT}",),
        "middle click {n}": (f"[haz ]{_CLICK} central{_AT}",),
        "double click {n}": (f"[haz ]doble {_CLICK}{_AT}",),
        "click {n}": (f"[haz ]{_CLICK}{_AT}",),
        "click {name} button": (
            f"([haz |hacer ]{_CLICK} en|pulsa|pulsar) [el ]botón [de ]<name>",),
        **{f"click {{name}} {kind}": (f"[haz |hacer ]{_CLICK} en [el |la ]{said} [de ]<name>",)
           for kind, said in _CONTROLS.items() if kind != "button"},
        "click {name}": (f"[haz |hacer ]{_CLICK} en [el |la ]<name>",),
        "{n}": ("[número ]<n>",),
        "left {n}": ("[a la ]izquierda[ <n>]",),
        "right {n}": ("[a la ]derecha[ <n>]",),
        "up {n}": ("arriba[ <n>]",),
        "down {n}": ("abajo[ <n>]",),
        "open another {app}": (
            f"{_OPEN} otra ventana [de ]<app>",
            f"{_OPEN} una (nueva ventana|ventana nueva) [de ]<app>"),
        "close all {app}": (f"{_CLOSE} todas las ventanas [de ]<app>",),
        "open {app}": (f"{_OPEN} <app>",),
        "start {app}": ("(inicia|iniciar|lanza|lanzar|arranca|arrancar) <app>",),
        "switch to {the app}": ("(cambia|cambiar) al <app>",),
        "switch to {app}": ("(cambia|cambiar) a <app>",),
        "close {app}": (f"{_CLOSE} <app>",),
        "minimize {app}": ("(minimiza|minimizar) <app>",),
        "maximize {app}": ("(maximiza|maximizar) <app>",),
        "restore {app}": ("(restaura|restaurar) <app>",),
    },
    edits={
        "make this all caps": (f"[{_MAKE} |{_TARGET} ](en|a) mayúsculas",),
        "make this lower case": (f"[{_MAKE} |{_TARGET} ](en|a) minúsculas",),
        "make this title case": (
            f"[{_MAKE} ]cada palabra (con|en) mayúscula",
            f"[{_MAKE} ]la primera letra de cada palabra en mayúscula[s]"),
        **{f"remove the {english}": (f"{_TAKE_OUT} {said}",)
           for english, said in _MARK_NAMES.items()},
        "remove the bullets": (f"{_TAKE_OUT} (las viñetas|la numeración)",),
        "make this a numbered list": (
            f"[{_MAKE} ][en |como ][una ]lista numerada", f"(numera|numerar) {_TARGET}"),
        "make this a bulleted list": (
            f"[{_MAKE} ][en |como ][una ]lista[ con viñetas| de puntos]",),
        "indent this": (f"(sangra|sangrar) {_TARGET}", "(aumenta|añade) [la ]sangría"),
        "unindent this": ("(quita|quitar|reduce|reducir|disminuye) la sangría",),
        "delete this": (f"{_TAKE_OUT} {_TARGET}",
                        "(borra|borrar|elimina|eliminar) la selección"),
        "make this bold and italic": (f"[{_MAKE} ]en (negrita y cursiva|cursiva y negrita)",),
        "make this bold": (f"[{_MAKE} ]en negrita[s]",),
        "make this italic": (f"[{_MAKE} ]en cursiva[s]",),
        "underline this": (f"(subraya|subrayar) {_TARGET}", f"[{_MAKE} ]subrayado"),
        **{f"make this {english}": (f"[{_MAKE} ]en [color ]{said}",)
           for english, said in _COLOURS.items()},
        "make this bigger": ("[pon |haz ]la letra más grande", "(agranda|aumenta) la letra"),
        "make this smaller": ("[pon |haz ]la letra más pequeña", "(reduce|achica) la letra"),
        "change the font": ("(cambia|cambiar) (la fuente|el tipo de letra|el tamaño de [la ]letra"
                            "|el color de[l texto| la letra])",),
        "center this": (f"(centra|centrar) {_TARGET}",),
        "make this strikethrough": (f"(tacha|tachar) {_TARGET}",),
    },
    remove_word=("(quita|quitar|elimina|eliminar|borra|borrar) "
                 "(la palabra|las palabras|la expresión) <name>",),
    fix_word=("(corrige|corregir) (la |esa |esta |la última |)palabra",),
    remember=("recuerda eso", "recuerda (esa palabra|esas palabras)"),
    edit_that=("(edita|editar|modifica|modificar) (eso|esto)",),
    edit_verbs="""haz hazlo hazla cambia cámbialo escribe escríbelo pon ponlo quita
        elimina borra añade agrega reemplaza sustituye acorta acórtalo alarga traduce tradúcelo
        corrige corrígelo reescribe reescríbelo resume resúmelo simplifica simplifícalo ordena
        divide une junta convierte conviértelo pasa mejora numera sangra puedes podrías
        quitar eliminar borrar cambiar corregir traducir acortar resumir""",
    and_word="y",
    then_words="luego|después|también",
    relayout=r"listas?|viñetas|numera\w*|une\w*|junta\w*|combina\w*|una (?:sola )?línea"
             r"|párrafos?|ac[oó]rta\w*|más corto|res[uú]m\w*|correo|carta|divide\w*"
             r"|separa\w*|frases|oraciones|ordena\w*|alfabétic\w*|poema|tabla|esquema",
    go_to=("(ve|ir|entra) a", _OPEN, "visita"),
    dot="punto",
    slash="barra",
    web_search=("(busca|buscar) en la web", "búsqueda web"),
    not_searched="de|del|pero|y|e",
    listed={
        "delete last word": ("borra la última palabra", "deshaz la última palabra"),
        "delete last sentence": ("borra la última frase",),
        "delete last paragraph": ("borra el último párrafo",),
        "delete last 3 words": ("borra las últimas tres palabras",),
        "delete everything": ("borra todo",),
        "fix that word": ("corrige la palabra", "corrige esa palabra"),
        "remember that": ("recuerda eso", "recuerda esa palabra"),
        "make this more formal": ("hazlo más formal", "corrige la gramática", "hazlo más amable"),
        "make this all caps": ("todo en mayúsculas", "todo en minúsculas",
                               "cada palabra con mayúscula", "sangra el texto",
                               "quita la sangría"),
        "make this a bulleted list": ("haz una lista", "haz una lista numerada"),
        "remove the commas": ("quita las comas", "quita la palabra testing", "quita las viñetas",
                              "borra esto"),
        "make this bold": ("pon esto en negrita", "pon esto en cursiva", "subraya esto"),
        "edit that, make it shorter": ("edita eso, hazlo más corto",),
        "select that": ("selecciona eso", "selecciona la última frase",
                        "selecciona las últimas tres palabras", "selecciona el último párrafo"),
        "select all": ("selecciona todo", "selecciona la línea", "selecciona la siguiente palabra",
                       "selecciona las dos palabras anteriores"),
        "select to the end of the line": (
            "selecciona hasta el final de la línea", "selecciona hasta el principio de la línea",
            "selecciona hasta el final", "selecciona hasta el principio"),
        "go to the end of the line": ("ve al final de la línea", "ve al principio de la línea",
                                      "ve al final", "ve al principio"),
        "go back 3 words": ("retrocede tres palabras", "avanza una palabra", "palabra siguiente",
                            "palabra anterior", "retrocede dos letras", "sube dos líneas",
                            "baja una línea"),
        "unselect": ("quita la selección",),
        "open Firefox": ("abre Firefox", "inicia Firefox"),
        "open another Firefox": ("abre otra ventana de Firefox",),
        "open Firefox Flatpak": ("abre Firefox Flatpak", "abre Firefox Snap"),
        "open the browser": ("abre el navegador", "abre el correo", "abre los archivos",
                             "abre el editor de texto", "abre la terminal"),
        "switch to Firefox": ("cambia a Firefox",),
        "close Firefox": ("cierra Firefox", "cierra todas las ventanas de Firefox"),
        "minimize Firefox": ("minimiza Firefox", "maximiza Firefox", "restaura Firefox"),
        "close window": ("cierra la ventana",),
        "minimize window": ("minimiza la ventana", "maximiza la ventana", "restaura la ventana"),
        "snap left": ("ventana a la izquierda", "ventana a la derecha", "ventana arriba",
                      "ventana abajo"),
        "snap top left": ("ventana arriba a la izquierda", "ventana abajo a la derecha"),
        "center window": ("centra la ventana",),
        "move window to the other screen": ("ventana a la otra pantalla",),
        "click Save": ("haz clic en Guardar", "clic en Abrir"),
        "show numbers": ("muestra los números",),
        "two": ("dos", "clic en el dos"),
        "hide numbers": ("oculta los números",),
        "mouse grid": ("cuadrícula del ratón", "muestra la cuadrícula"),
        "five": ("cinco", "número cinco"),
        "click": ("clic", "doble clic", "clic derecho", "clic central"),
        "click five": ("clic en el cinco", "clic derecho en el tres"),
        "move here": ("mueve aquí", "mueve al cinco"),
        "left": ("izquierda", "derecha tres", "arriba", "abajo dos"),
        "cancel": ("cancela", "cierra la cuadrícula"),
        "left click": ("clic izquierdo", "clic derecho", "doble clic", "clic central"),
        "show desktop": ("muestra el escritorio",),
        "show all windows": ("muestra todas las ventanas",),
        "next desktop": ("siguiente escritorio", "escritorio anterior",
                         "cambia al escritorio dos"),
        "move window to desktop two": (
            "ventana al escritorio dos", "mueve la ventana al siguiente escritorio",
            "mueve la ventana al escritorio anterior"),
        "new tab": ("nueva pestaña", "cierra la pestaña", "siguiente pestaña",
                    "pestaña anterior", "reabre la pestaña"),
        "go back a page": ("vuelve una página", "avanza una página", "recarga la página"),
        "page up": ("página arriba", "página abajo", "ve arriba del todo", "ve abajo del todo"),
        "scroll down": ("baja la página", "sube la página", "baja la página cinco"),
        "find on page": ("busca en la página",),
        "save the file": ("guarda el archivo", "selecciona todo", "copia la selección",
                          "pega lo copiado", "pulsa escape"),
        "go to youtube dot com": ("ve a youtube punto com",),
        "web search cheap tires": ("busca en la web neumáticos baratos",),
        "volume up": ("sube el volumen", "baja el volumen", "sube el volumen tres"),
        "mute sound": ("silencia el sonido", "activa el sonido"),
        "pause music": ("pausa la música", "reanuda la música"),
        "next track": ("siguiente canción", "canción anterior"),
        "lock screen": ("bloquea la pantalla",),
        "take a screenshot": ("haz una captura de pantalla",),
        "take a screenshot of this window": ("haz una captura de esta ventana",),
        "what can I say": ("¿qué puedo decir?", "muestra los comandos de voz"),
    },
)
