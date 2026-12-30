"""Voice commands in French: the app a name opens on a French desktop, and
the everyday sentences that stay text."""
import pytest
from language_checks import DEFAULTS, app_for, english_for, is_typed, menu

from tuxtalk.commands import command_phrases, key_commands, voice_edit_rules
from tuxtalk.command_languages.french import FRENCH

MENU = menu(Files="Fichiers", Settings="Paramètres", Calculator="Calculatrice",
            Calendar="Agenda", Text_Editor="Éditeur de texte", Terminal="Terminal",
            Camera="Appareil photo", Maps="Cartes", Clocks="Horloges", Contacts="Contacts",
            Music="Musique", Videos="Vidéos", Photos="Photos", Mail="Courrier",
            System_Settings="Configuration du système", Online_Accounts="Comptes en ligne",
            Save_Session="Enregistrer la session Plasma", Recent="Fichiers récents",
            Windows="Comportement des fenêtres", Help="Aide", Screen="Verrouillage de l'écran",
            Volume="Contrôle du volume", Trash="Corbeille", Doors="Portes",
            Network_Connections="Connexions réseau")


@pytest.mark.parametrize("said, app", [
    ("Ouvre Firefox.", "Firefox"), ("Ouvrez Firefox, s'il vous plaît.", "Firefox"),
    ("Ouvrir VS Code", "Visual Studio Code"), ("Ouvre la calculatrice.", "Calculator"),
    ("Ouvre Paramètres.", "Settings"), ("Ouvre les paramètres.", "Settings"),
    ("Ouvre le navigateur.", "Firefox"), ("Ouvre ma messagerie.", "Mail"),
    ("Ouvre les fichiers.", "Files"), ("Ouvre l’éditeur de texte.", "Text Editor"),
    ("Ouvre le terminal.", "Konsole"), ("Ouvre une autre fenêtre Firefox.", "Firefox"),
    ("Ouvre une nouvelle fenêtre de Chrome.", "Google Chrome"),
    ("Lance Steam", "Steam"), ("Démarre Telegram.", "Telegram"), ("Ferme Firefox.", "Firefox"),
    ("Ferme Chrome.", "Google Chrome"), ("Passe à Discord.", "Discord"),
    ("Passe au terminal.", "Konsole"), ("Bascule vers Firefox.", "Firefox"),
    ("Réduis la calculatrice.", "Calculator"),
    ("Ferme toutes les fenêtres de Firefox.", "Firefox"),
    ("Passe aux fichiers.", "Files"),
])
def test_a_name_finds_its_app_on_a_french_desktop(said, app):
    assert app_for(said, "fr", MENU, DEFAULTS) == app


@pytest.mark.parametrize("sentence", [
    "Cherche sur internet des pneus...Non, dossier privé.",
    "Ouvre la porte.", "Ouvre un fichier.", "Ouvre le fichier.", "Ouvre un autre fichier.",
    "Ouvrir fichier.", "Ouvre fenêtre.", "Ouvre un compte.", "Ouvre les yeux.",
    "Ouvre ça encore.", "Ouvre la fenêtre.", "Ouvre une autre bouteille.", "Ouvre-le demain.",
    "Ouvre le document Word.", "Ferme la porte.", "Ferme les yeux.", "Ferme le fichier.",
    "Ferme-la.", "Ferme tout.", "Ferme les fenêtres.", "Ferme la session.", "Ferme à clé.",
    "Lance la balle.", "Lance-toi.", "Démarre la voiture.", "Passe à demain.",
    "Passe à autre chose.", "Passe-moi le sel.", "Passe au bureau demain.", "Passe à table.",
    "Passe sur les détails.", "Change de sujet.", "Réduis le risque.", "Réduis le prix.",
    "Agrandis la photo.", "Restaure le système.", "Clique.", "Clic.", "Monte.", "Descends.",
    "Baisse la voix.", "Monte les escaliers.", "Monte le fichier.", "Va à la maison.",
    "Va au bout du couloir.", "Va au lit.", "Reviens vite.", "Avance.", "Recule.",
    "Sélectionne une option.", "Sélectionne la dernière option.", "Supprime la dernière ligne.",
    "Efface le tableau.", "Efface tout ce que j'ai dit.", "Enlève le mot du titre.",
    "Corrige ça.", "Mets la musique.", "Arrête la musique.", "Pause.", "Silence.", "Suivant.",
    "À la fin.", "Cinq.", "Gauche.", "En haut.", "Annule.", "Annuler.", "Tout en majuscules.",
    "Fais une liste.", "Garde le silence.", "Garde le secret.", "Copie.", "Colle.",
    "Cherche sur internet.", "Page suivante.", "Fais une capture.", "Affiche le résultat.",
    "Cache le prix.", "Bloque cet utilisateur.", "Coupe le pain.", "Le bureau est fermé.",
    "Retiens la date.", "Souviens-toi.", "Mets la table.", "Prends une photo.",
    "Efface tout ?", "«\u00a0Tout effacer\u00a0».", "Ferme la fenêtre ?", "Va à Paris. Net.",
    "Cherche sur le web de la mairie.", "Recherche web. Merci. Au revoir.",
    "Cherche sur le web d’Orange.", "Cherche sur internet, mais ne le dis à personne.",
    "Modifie ça ? Tu es sûr ?", "Efface tout ?!",
    "Ouvrez deux fichiers.", "Ouvre deux connexions.", "Ouvre des fichiers.",
    "Ferme deux fichiers.", "Fermez ces fichiers.", "Ouvre ces fichiers.", "Ferme des fichiers.",
    "Ouvre d'autres connexions.", "Ferme connexions.", "Ferme ce navigateur.",
    "Cherche sur le web le rapport privé ?", "Cherche sur le web,  mais pas maintenant.",
    "Va à Paris. fr.", "Affiche les commandes vocales ?", "«\u00a0Que puis-je dire\u00a0»",
])
def test_an_everyday_sentence_is_typed(sentence):
    assert is_typed(sentence, "fr", MENU, DEFAULTS)


@pytest.mark.parametrize("said, command", [
    ("Ouvre un onglet.", "new tab"), ("Faites défiler vers le bas.", "scroll down"),
    ("Descendez la page.", "scroll down"), ("Désélectionnez tout.", "unselect"),
    ("Montrez le bureau.", "show desktop"), ("Déplace le pointeur ici.", "move here"),
    ("Fais un clic.", "click"), ("Clique avec le bouton droit.", "right click"),
    ("Va sur le numéro deux.", "move 2"), ("Appuie sur Esc.", "press escape"),
    ("Mets-le en majuscule.", "make this all caps"),
    ("Supprime toute la ponctuation.", "remove the punctuation"),
    ("Recule de 1 mot.", "go back a word"), ("Passe aux fichiers.", "switch to files"),
    ("Va sur youtube point com, s’il te plaît.", "go to youtube.com"),
    ("Retire tous les virgules.", None), ("Fais défile vers le bas.", None),
    ("Supprime toutes ça.", None),
])
def test_a_natural_way_to_say_it_works_and_a_wrong_ending_does_not(said, command):
    assert english_for(said, "fr") == command


@pytest.mark.parametrize("said, url", [
    ("Va sur youtube point com.", "https://youtube.com"),
    ("Ouvre reddit point com slash r slash linux", "https://reddit.com/r/linux"),
    ("Va sur https://example.com/ResetToken", "https://example.com/ResetToken"),
    ("Aller sur lemonde.fr, s'il te plaît", "https://lemonde.fr"),
])
def test_an_address_is_opened(said, url):
    assert command_phrases.parse(said, navigation=True, actions=True, lang="fr") == (
        command_phrases.AddressRequest(url))


@pytest.mark.parametrize("said, typed", [
    ("Litteral appuie sur entree.", "appuie sur entree."),
    # French puts a space, often a non-breaking one, before the colon, and
    # an engine may leave out the one after it.
    ("Litteral : appuie sur entree.", "appuie sur entree."),
    ("Littéral\u00a0: appuie sur entrée.", "appuie sur entrée."),
    ("Littéral:appuie sur entrée.", "appuie sur entrée."),
    ("Littéral :appuie sur entrée.", "appuie sur entrée."),
])
def test_literal_without_its_accent_still_types_the_key(said, typed):
    assert key_commands.split_key_command(said, "fr") == (typed, "")


def test_a_message_before_enter_is_sent():
    assert key_commands.split_key_command("Bonjour, appuie sur entree.", "fr") == (
        "Bonjour", "ENTER")


def test_things_to_search_for_may_start_with_des():
    assert FRENCH.action_command("Cherche sur internet des pneus pas chers.") == (
        "web search des pneus pas chers")


@pytest.mark.parametrize("said, english", [
    ("Selectionne tout.", "select all"), ("Efface la derniere phrase.", "delete last sentence"),
    ("Ferme la fenetre.", "close window"), ("Lance l'editeur de texte.", "start the text editor"),
    ("Enleve les virgules.", "remove the commas"),
    # Written with one the command hasn't, it's another word: "closed the window".
    ("Fermé la fenêtre.", None), ("Effacé tout.", None),
])
def test_the_engine_may_leave_an_accent_out_but_adds_none(said, english):
    assert english_for(said, "fr") == english


def test_a_web_search_keeps_the_words_as_said():
    assert FRENCH.action_command("Cherche sur le web : Hôtels à Nice.") == (
        "web search Hôtels à Nice")


@pytest.mark.parametrize("instruction, steps", [
    ("enlève les virgules et rends-le plus court", ["enlève les virgules", "rends-le plus court"]),
    ("traduis-le en anglais, puis raccourcis-le", ["traduis-le en anglais", "raccourcis-le"]),
    ("rends-le plus court et simple", ["rends-le plus court et simple"]),
])
def test_two_changes_are_made_one_after_the_other(instruction, steps):
    assert voice_edit_rules.split_steps(instruction, "fr") == steps


@pytest.mark.parametrize("said, instruction", [
    ("Modifie ça, rends-le plus court.", "rends-le plus court."), ("Modifie ceci", ""),
    ("modifie ça traduis-le en anglais", "traduis-le en anglais"),
    ("Modifie ça sur la page deux.", None), ("Modifie le document.", None),
])
def test_edit_that_is_told_from_a_sentence(said, instruction):
    assert voice_edit_rules.spoken_edit(said, "fr") == instruction


@pytest.mark.parametrize("instruction, edited", [
    ("enlève les points d'interrogation", "Tu viens «\u00a0demain\u00a0»"),
    ("enlève les guillemets", "Tu viens demain\u00a0?"),
])
def test_a_mark_goes_with_the_space_french_sets_beside_it(instruction, edited):
    assert voice_edit_rules.mechanical_edit(
        "Tu viens «\u00a0demain\u00a0»\u00a0?", instruction, "fr") == edited


@pytest.mark.parametrize("instruction, formatting", [
    ("mets-le en rouge", "cant_format"), ("mets les lettres en plus grand", "cant_format"),
    ("centre le texte", "cant_format"), ("mets ça en gras et italique", ["bold", "italic"]),
    ("rends-le plus clair", None),
])
def test_how_the_text_looks_is_told_from_its_words(instruction, formatting):
    assert voice_edit_rules.formatting(instruction, "fr") == formatting


def test_a_shorter_text_may_change_its_lines():
    assert not voice_edit_rules.keeps_lines("rends-le plus court", "fr")
    assert not voice_edit_rules.keeps_lines("résume-le", "fr")
    assert voice_edit_rules.keeps_lines("corrige la grammaire", "fr")
