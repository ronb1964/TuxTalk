"""French voice commands, a first try (french_marks, key_commands): the
marks, line breaks and Enter and Tab from the list a French speaker gave on
Discussion #75. These pin what they type, the French spacing and quotes,
and the everyday words they must leave alone: "virgule" is also a decimal
comma, "point" a noun in many phrases."""
import pytest

from tuxtalk import live_settings as live
from tuxtalk.config import Settings
from tuxtalk.dictation_text import prepare_text
from tuxtalk.key_commands import ends_unfinished, split_key_command
from tuxtalk.normalize import LINE_BREAK, normalize_text

NBSP = " "


@pytest.mark.parametrize("said, typed", [
    ("Bonjour virgule comment ça va", "Bonjour, comment ça va."),
    ("Bonjour, virgule, comment ça va.", "Bonjour, comment ça va."),    # the engine's pauses
    ("C'est fini point", "C'est fini."),
    ("C'est fini point final", "C'est fini."),
    ("Comment ça va point d'interrogation", f"Comment ça va{NBSP}?"),
    ("Comment ça va point d’interrogation", f"Comment ça va{NBSP}?"),   # the engine's apostrophe
    ("Super point d'exclamation", f"Super{NBSP}!"),
    ("Note deux points acheter du pain", f"Note{NBSP}: acheter du pain."),
    ("Un, deux point-virgule trois", f"Un, deux{NBSP}; trois."),
    ("Et alors points de suspension", "Et alors…"),
    ("Jean trait d'union Pierre", "Jean-Pierre."),
    ("ouvrez la parenthèse note fermez la parenthèse", "(Note)."),
    ("Il a dit ouvrez les guillemets oui fermez les guillemets point",
     f"Il a dit «{NBSP}oui{NBSP}»."),
    ("Chère Anne virgule à la ligne merci pour tout", "Chère Anne," + LINE_BREAK
     + "Merci pour tout."),
    ("Bonjour retour à la ligne au revoir", "Bonjour." + LINE_BREAK + "Au revoir."),
    ("Fin du texte nouveau paragraphe la suite", "Fin du texte." + LINE_BREAK * 2
     + "La suite."),
    ("C'est fini point à la ligne la suite", "C'est fini." + LINE_BREAK + "La suite."),
    ("Visitez google point fr", "Visitez google.fr."),
])
def test_french_marks_and_breaks_are_typed(said, typed):
    assert normalize_text(said, lang="fr") == typed


@pytest.mark.parametrize("said", [
    "De mon point de vue c'est bien",
    "La viande est à point",
    "Il faut mettre au point le plan",
    "C'est un point important",
    "Il faut un retour à la ligne ici",
    "On a deux points d'avance",
    "Il manque une virgule",
    "Il fait trois virgule cinq degrés",          # a decimal said in words
    "Mettez un point final à cette histoire",
    "Une nouvelle ligne de produits",
])
def test_everyday_french_keeps_its_words(said):
    assert normalize_text(said, lang="fr") == said + "."


def test_a_decimal_said_with_digits_takes_the_french_comma():
    assert normalize_text("Il fait 3 virgule 5 degrés", lang="fr") == "Il fait 3,5 degrés."


@pytest.mark.parametrize("said", ["Il est 14:30", "Va sur https://example.com"])
def test_a_time_or_address_gets_no_french_space(said):
    assert normalize_text(said, lang="fr") == said + "."


def test_literal_types_the_word_itself_and_le_mot_keeps_its_words():
    assert normalize_text("Écris littéral virgule ici", lang="fr") == "Écris virgule ici."
    assert normalize_text("Écris le mot virgule ici", lang="fr") == "Écris le mot virgule ici."
    assert normalize_text("Écris le mot point d'interrogation ici", lang="fr") == (
        "Écris le mot point d'interrogation ici.")


def test_french_words_are_words_with_english_commands():
    """Only with Voice commands in set to Français, and English spacing then."""
    assert normalize_text("Bonjour virgule ça va ?", lang="en") == "Bonjour virgule ça va?"


def test_words_in_french_quotes_stay_french():
    assert normalize_text("Il a dit ouvrez les guillemets oui virgule non fermez les "
                          "guillemets", lang="fr") == f"Il a dit «{NBSP}oui virgule non{NBSP}»."


@pytest.mark.parametrize("said, kept, key", [
    ("On se voit demain, appuie sur entrée", "On se voit demain", "ENTER"),
    ("On se voit demain. Appuyez sur Entrée.", "On se voit demain.", "ENTER"),
    ("Jean, appuyez sur la touche tabulation", "Jean", "TAB"),
    ("appuie sur entrée", "", "ENTER"),
    ("Pour continuer appuie sur entrée et attends", "Pour continuer appuie sur entrée et "
     "attends", ""),
    ("Écris le mot appuie sur entrée", "Écris le mot appuie sur entrée", ""),
    ("Écris littéral appuie sur entrée", "Écris appuie sur entrée", ""),
    ("See you, press enter", "See you", "ENTER"),       # English still works
])
def test_appuie_sur_entree_presses_enter_at_the_end(said, kept, key):
    assert split_key_command(said, "fr") == (kept, key)


def test_a_french_dictation_cut_off_isnt_sent_automatically():
    assert ends_unfinished("Je voudrais aller et", "fr") == "et"
    assert ends_unfinished("J'en veux une", "fr") == ""


@pytest.mark.parametrize("said, typed", [
    ("jean arobase gmail point fr", "jean@gmail.fr"),
    ("marie arobase orange point com", "marie@orange.com"),
    ("Nouvelle ligne jean arobase gmail point fr", LINE_BREAK + "jean@gmail.fr"),
])
def test_an_address_said_alone_in_french_is_the_address(said, typed):
    live.apply(Settings(command_language="fr"))
    assert prepare_text(said, False, True, False, app_kind="", ai=False, settings=live,
                        languages={"fr"}) == typed


def test_le_mot_types_every_mark_phrase_the_list_shows():
    """Help says "le mot" before a mark types its words, "le mot" with them."""
    from tuxtalk.commands_reference import SECTIONS
    phrases = [phrase for section in SECTIONS for command in section.commands
               for phrase in command.said_in("fr")
               if not phrase.startswith(("literal", "appuie", "appuyez"))]
    assert phrases
    for phrase in phrases:
        typed = normalize_text(f"Écris le mot {phrase} ici", lang="fr")
        assert typed.lower() == f"écris le mot {phrase} ici.".lower(), phrase
