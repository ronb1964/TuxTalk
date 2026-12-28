"""Spanish voice commands (normalize's SAID_MARKS, key_commands): the marks,
line breaks and Enter and Tab, with Spanish's opening marks. These pin what
they type, and the everyday words they must leave alone: "coma" is also the
verb, "punto" a noun in many phrases."""
import pytest

from tuxtalk.commands.key_commands import ends_unfinished, split_key_command
from tuxtalk.text.normalize import LINE_BREAK, normalize_text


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
    ("Es lo mismo punto", "Es lo mismo."),
    ("3 coma 5 grados", "3,5 grados."),       # a decimal said with digits
    # A chain of them is a list, not a decimal.
    ("Uno coma dos coma tres", "Uno, dos, tres."),
    ("Los números son cinco coma seis coma siete", "Los números son cinco, seis, siete."),
    ("Tres coma dosis distintas", "Tres, dosis distintas."),   # not a number word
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
    "Hace tres coma cinco grados",      # a decimal said in words
    "Sube tres coma 25 por ciento",     # its decimals as digits
    "Volvemos al mismo punto",
])
def test_everyday_spanish_keeps_its_words(said):
    assert normalize_text(said, lang="es") == said + "."


def test_literal_types_the_word_itself_and_la_palabra_keeps_its_words():
    assert normalize_text("Escribe literal coma aquí", lang="es") == "Escribe coma aquí."
    assert normalize_text("Escribe la palabra coma aquí", lang="es") == (
        "Escribe la palabra coma aquí.")


def test_spanish_words_are_words_with_english_commands():
    """Only with Voice commands in set to Español."""
    assert normalize_text("Hola coma qué tal", lang="en") == "Hola coma qué tal."


@pytest.mark.parametrize("said, kept, key", [
    ("Nos vemos mañana, pulsa intro", "Nos vemos mañana", "ENTER"),
    ("Nos vemos mañana. Pulsa Enter.", "Nos vemos mañana.", "ENTER"),
    ("Juan, presiona la tecla tabulador", "Juan", "TAB"),
    ("pulsa intro", "", "ENTER"),
    ("Para seguir pulsa intro y espera", "Para seguir pulsa intro y espera", ""),
    ("Escribe la palabra pulsa intro", "Escribe la palabra pulsa intro", ""),
    ("Escribe literal pulsa intro", "Escribe pulsa intro", ""),
    ("Literal, pulsa intro.", "pulsa intro.", ""),
    ("See you, press enter", "See you", "ENTER"),       # English still works
    ("¿Vienes? Pulsa intro.", "¿Vienes?", "ENTER"),     # after the question
])
def test_pulsa_intro_presses_enter_at_the_end(said, kept, key):
    assert split_key_command(said, "es") == (kept, key)


@pytest.mark.parametrize("said, kept, key", [
    ("¿Press tab?", "", "TAB"),
    ("Juan ¿Press tab?", "Juan", "TAB"),
    ("¡Pulsa tabulador!", "", "TAB"),
])
def test_a_tab_said_with_spanish_opening_marks_moves_on(said, kept, key):
    assert split_key_command(said, "es") == (kept, key)


@pytest.mark.parametrize("said, typed", [
    ("¿Pulsa intro?", "¿Pulsa intro?"),
    ("¿ Pulsa intro?", "¿Pulsa intro?"),
    ("¿Puedes pulsar intro?", "¿Puedes pulsar intro?"),
    ("¿Con la versión 3.5 puedes pulsar intro?", "¿Con la versión 3.5 puedes pulsar intro?"),
    ("¿El Sr. García pulsa intro?", "¿El Sr. García pulsa intro?"),
    ("¡ Press enter!", "¡Press enter!"),
    ("¿ Press return?", "¿Press return?"),
    ("literal ¿Press tab?", "¿Press tab?"),
    ("la palabra ¿Pulsa tabulador?", "La palabra ¿Pulsa tabulador?"),
    ("¿¡Pulsa tabulador!?", "¿¡Pulsa tabulador! ?"),
])
def test_no_key_is_pressed_for_enter_asked_or_the_words_asked_for(said, typed):
    """Enter in a question may be said to someone, and could send a message;
    "literal" and "la palabra" ask for the words."""
    kept, key = split_key_command(said, "es")
    assert (normalize_text(kept, lang="es"), key) == (typed, "")


def test_a_spanish_dictation_cut_off_isnt_sent_automatically():
    assert ends_unfinished("Quiero ir y", "es") == "y"
    assert ends_unfinished("Quiero ir", "es") == ""


def test_an_address_said_alone_in_spanish_is_the_address():
    from tuxtalk.service import live_settings as live
    from tuxtalk.config import Settings
    from tuxtalk.service.dictation_text import prepare_text
    live.apply(Settings(command_language="es"))
    assert prepare_text("juan arroba gmail punto com", False, True, False, app_kind="",
                        ai=False, settings=live, languages={"es"}) == "juan@gmail.com"


@pytest.mark.parametrize("said, typed", [
    ("juan arroba gmail punto info", "juan@gmail.info"),
    ("ana arroba correo punto ar", "ana@correo.ar"),
    ("juan arroba gmail punto dev", "juan@gmail.dev"),
    ("juan guion perez arroba gmail punto com", "juan-perez@gmail.com"),
    ("juan guion bajo perez arroba gmail punto com", "juan_perez@gmail.com"),
    ("palabra guion bajo clave arroba ejemplo punto es", "palabra_clave@ejemplo.es"),
    # After a spoken line break, still the address on its own, no full stop.
    ("Nueva línea juan arroba gmail punto com", LINE_BREAK + "juan@gmail.com"),
])
def test_each_spanish_address_ending_is_kept_whole(said, typed):
    """"punto info" was joined, then taken apart again by the English rules,
    which didn't know the ending: "Juan@gmail. Info."."""
    from tuxtalk.service import live_settings as live
    from tuxtalk.config import Settings
    from tuxtalk.service.dictation_text import prepare_text
    live.apply(Settings(command_language="es"))
    assert prepare_text(said, False, True, False, app_kind="", ai=False, settings=live,
                        languages={"es"}) == typed


@pytest.mark.parametrize("said, typed", [
    ("Ya terminé punto es hora de irnos", "Ya terminé. Es hora de irnos."),
    ("Todo bien punto es que no pude", "Todo bien. Es que no pude."),
    ("Visita google punto es", "Visita google.es."),
])
def test_a_sentence_starting_with_es_after_punto_is_no_address(said, typed):
    """"Es" starts many a Spanish sentence; it was read as the ".es" ending."""
    assert normalize_text(said, lang="es") == typed


def test_words_in_spanish_quotes_stay_spanish():
    """They were turned into the English command words first: "hola comma adiós"."""
    assert normalize_text("Dijo abre comillas hola coma adiós cierra comillas",
                          lang="es") == "Dijo “hola coma adiós.”"


def test_la_palabra_types_every_mark_phrase_the_list_shows():
    """Help says "la palabra" before a mark types its words, "la palabra"
    with them; before ¿, (, " and the other opening and closing marks it
    typed the mark."""
    from tuxtalk.commands.reference import SECTIONS
    phrases = [phrase for section in SECTIONS for command in section.commands
               for phrase in command.said_in("es")
               if not phrase.startswith(("literal", "pulsa", "presiona"))]
    assert phrases
    for phrase in phrases:
        typed = normalize_text(f"Escribe la palabra {phrase} aquí", lang="es")
        assert typed.lower() == f"escribe la palabra {phrase} aquí.".lower(), phrase
