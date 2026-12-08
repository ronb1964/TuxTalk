"""Spanish voice commands, a first try (normalize._from_spanish, key_commands):
the marks, line breaks and Enter and Tab, written without a Spanish speaker
yet (Discussion #60). These pin what they type, and the everyday words they
must leave alone: "coma" is also the verb, "punto" a noun in many phrases."""
import pytest

from tuxtalk.key_commands import ends_unfinished, split_key_command
from tuxtalk.normalize import LINE_BREAK, normalize_text


@pytest.mark.parametrize("said, typed", [
    ("Hola coma qué tal", "Hola, qué tal."),
    ("Hola, coma, qué tal.", "Hola, qué tal."),              # the engine's pauses
    ("Nota dos puntos compra pan", "Nota: compra pan."),
    ("uno punto y coma dos", "Uno; dos."),
    ("Hola punto", "Hola."),
    ("Hola. Punto.", "Hola."),
    ("Fin punto final", "Fin."),
    ("abre interrogación qué tal cierra interrogación", "¿Qué tal?"),
    ("Hola. Abre interrogación, qué tal, cierra interrogación.", "Hola. ¿Qué tal?"),
    ("abre exclamación hola cierra exclamación", "¡Hola!"),
    ("Y entonces puntos suspensivos", "Y entonces…"),
    ("José guion Luis", "José-Luis."),
    ("abre paréntesis nota cierra paréntesis", "(Nota)."),
    ("Querida Ana coma nueva línea gracias por todo", "Querida Ana," + LINE_BREAK
     + "Gracias por todo."),
    ("Termino aquí punto y aparte mañana sigo", "Termino aquí." + LINE_BREAK * 2
     + "Mañana sigo."),
    ("Uno salto de línea dos", "Uno." + LINE_BREAK + "Dos."),       # each line ends
    ("Uno nuevo párrafo dos", "Uno." + LINE_BREAK * 2 + "Dos."),
    ("visita google punto com", "Visita google.com."),
])
def test_spanish_marks_and_breaks_are_typed(said, typed):
    assert normalize_text(said, lang="es") == typed


@pytest.mark.parametrize("said", [
    "Quiero que coma más",              # the verb
    "No se lo coma",
    "Está en coma",                     # the medical word
    "Es una coma de más",               # talking about one
    "Llegó a las tres en punto",
    "Desde mi punto de vista",
    "Estaba a punto de salir",
    "Hasta cierto punto",
    "Ganamos por dos puntos",
    "Pon punto final a esto",
    "Leí el guion de la película",
    "Lanzamos una nueva línea de productos",
])
def test_everyday_spanish_keeps_its_words(said):
    assert normalize_text(said, lang="es") == said + "."


def test_la_palabra_types_the_word_itself():
    assert normalize_text("Escribe la palabra coma aquí", lang="es") == "Escribe coma aquí."


def test_spanish_words_are_words_with_english_commands():
    """Only with Voice commands in set to Español."""
    assert normalize_text("Hola coma qué tal", lang="en") == "Hola coma qué tal."


@pytest.mark.parametrize("said, kept, key", [
    ("Nos vemos mañana, pulsa intro", "Nos vemos mañana", "ENTER"),
    ("Nos vemos mañana. Pulsa Enter.", "Nos vemos mañana.", "ENTER"),
    ("Juan, presiona la tecla tabulador", "Juan", "TAB"),
    ("pulsa intro", "", "ENTER"),
    ("Para seguir pulsa intro y espera", "Para seguir pulsa intro y espera", ""),
    ("Escribe la palabra pulsa intro", "Escribe pulsa intro", ""),
    ("See you, press enter", "See you", "ENTER"),       # English still works
])
def test_pulsa_intro_presses_enter_at_the_end(said, kept, key):
    assert split_key_command(said, "es") == (kept, key)


def test_a_spanish_dictation_cut_off_isnt_sent_automatically():
    assert ends_unfinished("Quiero ir y", "es") == "y"
    assert ends_unfinished("Quiero ir", "es") == ""


def test_an_address_said_alone_in_spanish_is_the_address():
    from tuxtalk import live_settings as live
    from tuxtalk.config import Settings
    from tuxtalk.dictation_text import prepare_text
    live.apply(Settings(command_language="es"))
    assert prepare_text("juan arroba gmail punto com", False, True, False, app_kind="",
                        ai=False, settings=live, languages={"es"}) == "juan@gmail.com"
