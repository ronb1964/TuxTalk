"""Voice commands in Spanish: the app a name opens on a Spanish desktop, and
the everyday sentences that stay text."""
import pytest
from language_checks import DEFAULTS, app_for, is_typed, menu

from tuxtalk.commands import command_phrases, voice_edit_rules
from tuxtalk.command_languages.spanish import SPANISH

MENU = menu(Files="Archivos", Settings="Configuración", Calculator="Calculadora",
            Calendar="Calendario", Text_Editor="Editor de textos", Terminal="Terminal",
            Camera="Cámara", Maps="Mapas", Clocks="Relojes", Contacts="Contactos",
            Music="Música", Videos="Vídeos", Photos="Fotos", Mail="Correo",
            System_Settings="Preferencias del sistema", Online_Accounts="Cuentas en línea",
            Save_Session="Guardar sesión de Plasma", Recent="Archivos recientes",
            Windows="Comportamiento de las ventanas", Help="Ayuda", Screen="Bloqueo de pantalla",
            Volume="Control de volumen", Trash="Papelera", Community="Comunidad",
            Network_Connections="Conexiones de red")


@pytest.mark.parametrize("said, app", [
    ("Abre Firefox.", "Firefox"), ("Abre el Chrome.", "Google Chrome"),
    ("Abrir VS Code", "Visual Studio Code"), ("Abre la calculadora.", "Calculator"),
    ("Abre Configuración.", "Settings"), ("Abre el navegador.", "Firefox"),
    ("Abre mi correo, por favor.", "Mail"), ("Abre los archivos.", "Files"),
    ("Abre el gestor de archivos.", "Files"), ("Abre la terminal.", "Konsole"),
    ("Abre otra ventana de Firefox.", "Firefox"), ("Abre Telegram", "Telegram"),
    ("Inicia Steam", "Steam"), ("Cierra Firefox.", "Firefox"), ("Cierra Chrome.", "Google Chrome"),
    ("Cambia a Discord.", "Discord"), ("Minimiza la calculadora.", "Calculator"),
    ("Cierra todas las ventanas de Firefox.", "Firefox"), ("Cambia al navegador.", "Firefox"),
    ("Abre otra ventana del navegador.", "Firefox"), ("Abre el Chrome Flatpak.", "Google Chrome"),
])
def test_a_name_finds_its_app_on_a_spanish_desktop(said, app):
    assert app_for(said, "es", MENU, DEFAULTS) == app


@pytest.mark.parametrize("sentence", [
    "Abre la puerta.", "Abre un archivo.", "Abre el archivo.", "Abre otro archivo.",
    "Abre una cuenta.", "Abrir archivo.", "Abre ventana.",
    "Abre los ojos.", "Abre eso otra vez.", "Abre la ventana.",
    "Abre otra botella.", "Ábrelo mañana.", "Abre el documento de Word.",
    "Cierra la puerta.", "Cierra los ojos.", "Cierra el archivo.", "Cierra eso.", "Cierra todo.",
    "Cierra las ventanas.", "Cierra sesión.", "Abre sesión.", "Inicia sesión.", "Inicia el proceso.",
    "Cambia a mañana.", "Cambia a otra cosa.", "Cambia de tema.", "Cambia el color.",
    "Minimiza el riesgo.", "Maximiza las ganancias.", "Restaura el sistema.",
    "Haz clic.", "Sube.", "Baja.", "Baja la voz.", "Sube las escaleras.", "Sube el archivo.",
    "Ve a casa.", "Ve al final del pasillo.", "Ve al grano.", "Vuelve pronto.", "Avanza.",
    "Selecciona una opción.", "Selecciona la última opción.", "Elimina la última fila.",
    "Borra la pizarra.", "Borra todo lo que dije.", "Quita la palabra del título.",
    "Corrige eso.", "Pon música.", "Para la música.", "Pausa.", "Silencio.", "Siguiente.",
    "Al final.", "Cinco.", "Izquierda.", "Arriba.", "Cancela.", "Clic.", "Todo en mayúsculas.",
    "Haz una lista.", "Guarda silencio.", "Guarda el secreto.", "Copia.", "Pega.",
    "Busca en internet hoteles baratos.", "Busca en la web.", "Página siguiente.",
    "Haz una captura.", "Muestra el resultado.", "Oculta el precio.", "Bloquea a ese usuario.",
    "¿Borra todo?", "«Borrar todo».", "¿Cierra la ventana?", "¿Borra la última frase?",
    "Ve a casa. No.", "Visita Madrid. No.", "Cierra la caja.", "Busca en la web de Ana la foto.",
    "Busca en la web, pero no se lo digas a nadie.", "¿Borra todo?!",
    "Busca en la web, por favor.", "Busca en la web el informe. No lo compartas.",
    "Abre otras conexiones.", "Abre dos archivos.", "Abre 2 archivos.", "Cierra dos archivos.",
    "Cierra otras conexiones.", "Abre conexiones.", "Cierra estos archivos.", "Abre esos archivos.",
    "Cierra este navegador.", "Abre unos archivos.", "Busca en la web el informe privado?",
    "Busca en la web París… No se lo digas a nadie.", "Busca en la web París…No.",
    "Busca en la web París?No se lo digas a nadie.", "Busca en la web París, por favor?",
    "?Borra todo", "Por favor? Borra todo", "Edita eso, … «borra todo»", "Edita eso, ¡«borra todo»!",
    "Busca en la web,  pero no se lo digas.", "Ve a casa. no.", "Muestra los comandos de voz?",
    "«Qué puedo decir»", "Edita eso, delete this?", "Edita eso? Bórralo.",
])
def test_an_everyday_sentence_is_typed(sentence):
    assert is_typed(sentence, "es", MENU, DEFAULTS)


@pytest.mark.parametrize("said, url", [
    ("Ve a youtube punto com.", "https://youtube.com"),
    ("Abre reddit punto com barra r barra linux", "https://reddit.com/r/linux"),
    ("Ve a https://example.com/ResetToken", "https://example.com/ResetToken"),
    ("Ir a elpais.com, por favor", "https://elpais.com"),
    ("Ve a www google punto es", "https://www.google.es"),
    ("Ve a example.com/Informe", "https://example.com/Informe"),
    ("Ve a example.com/buscar?q=hola", "https://example.com/buscar?q=hola"),
    ("Ve a example.com/a?-x=1", "https://example.com/a?-x=1"),
])
def test_an_address_is_opened(said, url):
    assert command_phrases.parse(said, navigation=True, actions=True, lang="es") == (
        command_phrases.AddressRequest(url))


def test_a_web_search_keeps_the_words_as_said():
    assert SPANISH.action_command("Busca en la web: Hoteles en Málaga.") == (
        "web search Hoteles en Málaga")
    assert SPANISH.action_command("Por favor, busca en la web trenes.") == "web search trenes"


@pytest.mark.parametrize("instruction, steps", [
    ("quita las comas y hazlo más corto", ["quita las comas", "hazlo más corto"]),
    ("tradúcelo al inglés, luego acórtalo", ["tradúcelo al inglés", "acórtalo"]),
    ("hazlo más corto y sencillo", ["hazlo más corto y sencillo"]),
    ("quita la expresión «ven y quita las comas»", ["quita la expresión «ven y quita las comas»"]),
])
def test_two_changes_are_made_one_after_the_other(instruction, steps):
    assert voice_edit_rules.split_steps(instruction, "es") == steps


@pytest.mark.parametrize("said, instruction", [
    ("Edita eso, hazlo más corto.", "hazlo más corto."), ("Edita esto", ""),
    ("edita eso tradúcelo al inglés", "tradúcelo al inglés"),
    ("Edita eso centra el texto.", "centra el texto."), ("Edita eso, por favor.", ""),
    ("Edita eso, ¿puedes hacerlo más corto?", "¿puedes hacerlo más corto?"),
    ("Edita eso de la página dos.", None), ("Edita el documento.", None),
])
def test_edit_that_is_told_from_a_sentence(said, instruction):
    assert voice_edit_rules.spoken_edit(said, "es") == instruction


def test_an_edit_takes_the_opening_mark_too():
    assert voice_edit_rules.mechanical_edit(
        "¿Vienes? ¡Sí!", "quita los signos de interrogación", "es") == "Vienes ¡Sí!"
    assert voice_edit_rules.mechanical_edit(
        "¿Vienes? ¡Sí!", "quita la puntuación", "es") == "Vienes Sí"


@pytest.mark.parametrize("text, instruction, edited", [
    ("¿Prueba uno? ¡Prueba dos!", "quita la palabra prueba", "¿Uno? ¡Dos!"),
    ("teórico práctico o teórico-práctico", "quita la palabra teórico-práctico",
     "teórico práctico o"),
    ("Ven, por favor, hoy", "quita la expresión «por favor»", "Ven, hoy"),
    ("Ven por favor, ven hoy", "quita la expresión «ven por favor»", "Ven hoy"),
    ("Ven por favor, ven hoy", "quita la palabra «hoy», por favor", "Ven por favor, ven"),
    ("Sí, por favor", "quita la expresión por favor", "Sí,"),
    ("«\u00a0Oui\u00a0!\u00a0» Ça\u00a0?", "quita la puntuación", "Oui Ça"),
    ("A (x) [z]", "quita los paréntesis", "A x [z]"), ("A (x) [z]", "quita los corchetes", "A (x) z"),
])
def test_an_edit_takes_out_what_was_said_and_no_more(text, instruction, edited):
    assert voice_edit_rules.mechanical_edit(text, instruction, "es") == edited


def test_a_control_is_clicked_by_its_kind():
    assert SPANISH.action_command("Haz clic en el botón Guardar.") == "click guardar button"
    assert SPANISH.action_command("Haz clic en la pestaña Inicio.") == "click inicio tab"


@pytest.mark.parametrize("instruction, formatting", [
    ("ponlo en rojo", "cant_format"), ("pon la letra más grande", "cant_format"),
    ("centra el texto", "cant_format"), ("pon esto en negrita y cursiva", ["bold", "italic"]),
    ("hazlo más claro", None),
])
def test_how_the_text_looks_is_told_from_its_words(instruction, formatting):
    assert voice_edit_rules.formatting(instruction, "es") == formatting


def test_a_shorter_text_may_change_its_lines():
    assert not voice_edit_rules.keeps_lines("hazlo más corto", "es")
    assert not voice_edit_rules.keeps_lines("resúmelo", "es")
    assert voice_edit_rules.keeps_lines("corrige la gramática", "es")
