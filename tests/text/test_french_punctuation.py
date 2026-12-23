"""French voice commands, a first try (french_marks, key_commands): the
marks, line breaks and Enter and Tab from the list a French speaker gave on
Discussion #75. These pin what they type, the French spacing and quotes,
and the everyday words they must leave alone: "virgule" is also a decimal
comma, "point" a noun in many phrases."""
import pytest

from tuxtalk.service import live_settings as live
from tuxtalk.config import Settings
from tuxtalk.service.dictation_text import prepare_text
from tuxtalk.commands.key_commands import ends_unfinished, split_key_command
from tuxtalk.text.normalize import LINE_BREAK, normalize_text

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
    ("Jean tiret Pierre", "Jean-Pierre."),
    ("Écris à jean tiret pierre arobase gmail point fr demain",
     "Écris à jean-pierre@gmail.fr demain."),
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
    # Words that often end a sentence, before the command.
    ("C'est tout point", "C'est tout."),
    ("Bon virgule on y va", "Bon, on y va."),
    ("Quand même point d'exclamation", f"Quand même{NBSP}!"),
    ("Tu viens avec point d'interrogation", f"Tu viens avec{NBSP}?"),
    ("Merci pour tout point à la ligne la suite", "Merci pour tout." + LINE_BREAK
     + "La suite."),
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
    "Il fait trois virgule 25 degrés",            # its decimals as digits
    "Il fait un virgule deux degrés",
    "Mettez un point final à cette histoire",
    "Une nouvelle ligne de produits",
    "Un bon point pour toi",
    "On revient sur le même point",
    # "a la ligne" is the verb, and "à la ligne" of something isn't a break.
    "Il a la ligne directe du patron",
    "Elle est arrivée à la ligne d'arrivée",
    "Je suis à la ligne trois",
    "Voici le point info du jour",
    "C'est l'autre point",                        # "l'" elided before the adjective
])
def test_everyday_french_keeps_its_words(said):
    assert normalize_text(said, lang="fr") == said + "."


def test_a_decimal_said_with_digits_takes_the_french_comma():
    assert normalize_text("Il fait 3 virgule 5 degrés", lang="fr") == "Il fait 3,5 degrés."


@pytest.mark.parametrize("said, typed", [
    ("Cinq virgule six virgule sept", "Cinq, six, sept."),
    ("Un virgule deux virgule trois", "Un, deux, trois."),
    ("Trois virgule deuxième essai", "Trois, deuxième essai."),
])
def test_number_words_with_virgule_that_arent_a_decimal_get_commas(said, typed):
    """A chain is a list, and a word that only starts like a number
    ("deuxième") isn't one."""
    assert normalize_text(said, lang="fr") == typed


@pytest.mark.parametrize("said", ["Il est 14:30", "Va sur https://example.com"])
def test_a_time_or_address_gets_no_french_space(said):
    assert normalize_text(said, lang="fr") == said + "."


def test_literal_types_the_word_itself_and_le_mot_keeps_its_words():
    assert normalize_text("Écris littéral virgule ici", lang="fr") == "Écris virgule ici."
    assert normalize_text("Écris mot virgule ici", lang="fr") == "Écris virgule ici."
    assert normalize_text("Écris mot tiret ici", lang="fr") == "Écris tiret ici."
    assert normalize_text("Écris le mot virgule ici", lang="fr") == "Écris le mot virgule ici."
    assert normalize_text("Écris le mot point d'interrogation ici", lang="fr") == (
        "Écris le mot point d'interrogation ici.")


@pytest.mark.parametrize("said, typed", [
    ("Il manque un mot virgule puis la suite", "Il manque un mot, puis la suite."),
    ("Il a eu le dernier mot point", "Il a eu le dernier mot."),
    ("Traduire mot à mot virgule puis relire", "Traduire mot à mot, puis relire."),
    ("mot pour mot point", "Mot pour mot."),
    ("Écris sans tiret ici", "Écris sans tiret ici."),
    # A command word inside another word is that word.
    ("Écris à jean tiret paul arobase sanstiret point fr",
     "Écris à jean-paul@sanstiret.fr."),
    # "tiret bas" is the underscore, and "un tiret" before a name a word.
    ("Écris tiret bas ici", "Écris tiret bas ici."),
    ("jean tiret bas dupont arobase gmail point com", "jean_dupont@gmail.com."),
    ("Jean tiret Du arobase exemple point fr", "Jean-Du@exemple.fr."),
    ("al arobase exemple point fr", "al@exemple.fr."),
    ("On dit tiret du bas", "On dit tiret du bas."),
    ("Écris sans tiret bas pierre arobase exemple point fr",
     "Écris sans tiret bas pierre@exemple.fr."),
    ("Ne mettez aucun tiret du bas pierre arobase exemple point fr",
     "Ne mettez aucun tiret du bas pierre@exemple.fr."),
    ("Écris littéral tiret bas ici", "Écris tiret bas ici."),
    ("Écris sans trait d'union ici", "Écris sans trait d'union ici."),
    ("Mettez un trait d'union pierre arobase gmail point fr",
     "Mettez un trait d'union pierre@gmail.fr."),
    ("Traduire mot a mot virgule puis relire", "Traduire mot a mot, puis relire."),
    ("Écris le deuxième mot point", "Écris le deuxième mot."),
    ("Mettez un tiret pierre arobase gmail point fr", "Mettez un tiret pierre@gmail.fr."),
    ("Mettez un tiret entre les deux", "Mettez un tiret entre les deux."),
    ("Écris un petit tiret pierre arobase gmail point fr",
     "Écris un petit tiret pierre@gmail.fr."),
    # Without a determiner, Petit is the name.
    ("petit tiret bas pierre arobase gmail point fr", "petit_pierre@gmail.fr."),
    # Whisper's pieces meet with two spaces between them.
    ("Il manque un  mot virgule puis la suite", "Il manque un mot, puis la suite."),
    ("Écris sans  tiret ici", "Écris sans tiret ici."),
])
def test_mot_or_tiret_in_a_sentence_is_the_word(said, typed):
    """"un mot", "le dernier mot", "un tiret": words, not the commands."""
    assert normalize_text(said, lang="fr") == typed


@pytest.mark.parametrize("said, lang, typed", [
    ("Il y a un an virgule on est partis", "fr", "Il y a un an, on est partis."),
    ("Il a virgule je crois", "fr", "Il a, je crois."),
    ("Il a point d'interrogation", "fr", f"Il a{NBSP}?"),
    ("A tiret B", "fr", "A-B."),
    ("Lui a virgola dice", "it", "Lui a, dice."),
])
def test_a_and_an_are_the_languages_own_words_before_a_mark(said, lang, typed):
    """Read as English's article, they made the mark one talked about, and
    the English word came out: "Il y a un an comma on est partis"."""
    assert normalize_text(said, lang=lang) == typed


@pytest.mark.parametrize("lang", ["es", "fr", "it", "pt"])
@pytest.mark.parametrize("said, typed", [
    ("Please add a comma here", "Please add a comma here."),
    ("It ended with a question mark", "It ended with a question mark."),
])
def test_english_said_with_their_commands_keeps_a_mark_talked_about(said, typed, lang):
    """Their "a" before a mark is their own word, and English said with
    their commands lost the article rule with it: "Please add a, here"."""
    assert normalize_text(said, lang=lang) == typed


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
    ("Écris mot appuie sur entrée", "Écris appuie sur entrée", ""),
    ("Il manque un mot appuie sur entrée", "Il manque un mot", "ENTER"),
    ("See you, press enter", "See you", "ENTER"),       # English still works
])
def test_appuie_sur_entree_presses_enter_at_the_end(said, kept, key):
    assert split_key_command(said, "fr") == (kept, key)


def test_a_french_dictation_cut_off_isnt_sent_automatically():
    assert ends_unfinished("Je voudrais aller et", "fr") == "et"
    assert ends_unfinished("J'en veux une", "fr") == ""
    assert ends_unfinished("Il y en a.", "fr") == ""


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
    from tuxtalk.commands.reference import SECTIONS
    phrases = [phrase for section in SECTIONS for command in section.commands
               for phrase in command.said_in("fr")
               if not phrase.startswith(("literal", "appuie", "appuyez"))]
    assert phrases
    for phrase in phrases:
        typed = normalize_text(f"Écris le mot {phrase} ici", lang="fr")
        assert typed.lower() == f"écris le mot {phrase} ici.".lower(), phrase


@pytest.mark.parametrize("said, typed", [
    ("What is the point of this", "What is the point of this."),
    ("Let me point out the issue", "Let me point out the issue."),
    ("Is it ready question mark", "Is it ready?"),
])
def test_english_whisper_heard_is_read_with_english_commands(said, typed):
    """Voice commands in Français while dictating in English, as the setting
    invites: French words like "point" rewrote English sentences."""
    live.apply(Settings(command_language="fr"))
    assert prepare_text(said, True, True, False, ai=False, settings=live,
                        languages={"en"}, heard={"en"}) == typed


@pytest.mark.parametrize("kind, said, typed", [
    ("terminal", "git add point-virgule git commit", "git add; git commit"),
    ("terminal", "echo ouvrez les guillemets bonjour fermez les guillemets",
     'echo "bonjour"'),
    ("code", "def main deux points", "Def main:"),
])
def test_a_terminal_or_code_editor_gets_no_french_spaces_or_quotes(kind, said, typed):
    """The no-break space is invisible, and bash and Python read it as no
    space at all: "git add ;" ran "add " as git's command."""
    live.apply(Settings(command_language="fr"))
    assert prepare_text(said, True, True, False, app_kind=kind, ai=False, settings=live,
                        languages={"fr"}) == typed


def test_french_quotes_are_straight_with_smart_quotes_off():
    live.apply(Settings(command_language="fr"))
    assert prepare_text("Il a dit ouvrez les guillemets oui fermez les guillemets", False, True,
                        False, ai=False, settings=live, languages={"fr"}) == 'Il a dit "oui".'


@pytest.mark.parametrize("said, typed", [("Point d'interrogation", "?"),
                                         ("Point d'exclamation", "!"), ("deux points", ":")])
def test_a_french_mark_said_on_its_own_types_the_mark(said, typed):
    """French puts a no-break space before these: said alone, they typed nothing."""
    live.apply(Settings(command_language="fr"))
    assert prepare_text(said, True, True, False, ai=False, settings=live,
                        languages={"fr"}).strip() == typed


@pytest.mark.parametrize("kind, typed", [("terminal", "echo; a !"), ("code", "Echo; a !")])
def test_a_snippets_no_break_space_stays_a_space(kind, typed, monkeypatch):
    """Plain text took out every no-break space, a literal snippet's too,
    even before a mark: "a !" was typed "a!". Only those French typography
    put in go; a snippet's is an ordinary space."""
    live.apply(Settings(command_language="fr"))
    monkeypatch.setattr(live, "commands", {"mon test": '"a\u00a0!"'})
    assert prepare_text("echo point-virgule mon test", True, True, False, app_kind=kind,
                        ai=False, settings=live, languages={"fr"}) == typed
