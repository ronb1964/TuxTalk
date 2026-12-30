"""French voice commands, a first try no French speaker has checked yet:
Discussion #75 on GitHub takes corrections. said_commands explains how a
phrase is written. A verb is said to a friend ("ouvre"), politely ("ouvrez")
or as the infinitive ("ouvrir"), as French's marks take it.

Left out, as everyday sentences on their own: "corrige ça", "mets la
musique", "arrête la musique", "à la fin", "page suivante", and "ouvre un
autre <app>" without "fenêtre".
"""
from tuxtalk.command_languages.said_commands import SaidCommands
from tuxtalk.text.french_marks import FRENCH as MARKS

_DELETE = ("(efface|effacer|effacez|supprime|supprimer|supprimez|enlève|enlever|enlevez"
           "|annule|annuler|annulez)")
_SELECT = "(sélectionne|sélectionner|sélectionnez)"
_GO = "(va|aller|allez)"
_START = "(au début|au commencement)"
_OF_TEXT = "[ du (document|texte)| de la page]"
_BACK, _FORWARD = "(recule|reculer|reculez|reviens)", "(avance|avancer|avancez)"
_A_LETTER = "(d'une lettre|d'un caractère|de 1 lettre|de 1 caractère)"
_OPEN, _CLOSE = "(ouvre|ouvrir|ouvrez)", "(ferme|fermer|fermez)"
_SHOW = "(affiche|afficher|affichez|montre|montrer|montrez)"
_HIDE = "(masque|masquer|masquez|cache|cacher|cachez)"
_MOVE = "(mets|mettre|mettez|déplace|déplacer|déplacez|envoie)"
_WINDOW = "(la |cette |)fenêtre"
_TAB = "(l'|cet |)onglet"
_TAKE = "(fais|faire|faites|prends|prendre|prenez)"
_CLICK = "([(fais|faites|faire) un ]clic|clique|cliquer|cliquez)"
_AT = "[ (sur le|sur|au) [numéro ]<n>| <n>]"
_CONTROLS = {"button": "[le ]bouton", "link": "[le ]lien", "tab": "[l']onglet", "menu": "[le ]menu"}
_UP, _DOWN = "(monte|monter|montez)", "(baisse|baisser|baissez)"

_CORNERS = {f"snap {top} {side}": (f"[{_MOVE} la ]fenêtre {vertical} à {horizontal}",)
            for top, vertical in (("top", "en haut"), ("bottom", "en bas"))
            for side, horizontal in (("left", "gauche"), ("right", "droite"))}

_TARGET = ("(ça|ceci|cela|tout|le texte|tout le texte|ce texte|le|la|les)")
_MAKE = f"(mets|mettre|mettez|écris|écrire|écrivez|passe|passer|transforme|convertis)[ {_TARGET}]"
_TAKE_OUT = ("(enlève|enlever|enlevez|supprime|supprimer|supprimez|retire|retirer|retirez"
             "|efface|effacer|effacez)")
_MARK_NAMES = {
    "commas": "[toutes ]les virgules", "periods": "[tous ]les points",
    "semicolons": "[tous ]les points virgules",
    "colons": "[tous ]les deux points", "question marks": "[tous ]les points d'interrogation",
    "exclamation points": "[tous ]les points d'exclamation", "quotes": "[tous ]les guillemets",
    "hyphens": "[tous ]les traits d'union", "dashes": "[tous ]les tirets",
    "parentheses": "[toutes ]les parenthèses", "square brackets": "[tous ]les crochets",
    "apostrophes": "[toutes ]les apostrophes",
    "punctuation": "([toute ]la ponctuation|[tous ]les signes de ponctuation)",
}
_COLOURS = {"red": "rouge", "blue": "bleu", "green": "vert", "yellow": "jaune",
            "orange": "orange", "purple": "violet", "black": "noir", "white": "blanc",
            "gray": "gris", "pink": "rose", "brown": "marron"}

FRENCH = SaidCommands(
    lang="fr",
    please=("s'il te plaît", "s'il vous plaît", "s'il te plait", "s'il vous plait"),
    numbers={"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6,
             "sept": 7, "huit": 8, "neuf": 9, "dix": 10},
    articles={"le": "the", "la": "the", "les": "the", "l'": "the", "un": "a", "une": "a",
              "des": "a", "du": "the", "mon": "my", "ma": "my", "mes": "my", "ton": "your",
              "ta": "your", "tes": "your", "votre": "your", "vos": "your", "ce": "this",
              "cet": "this",
              "cette": "this", "ces": "this"},
    sentence_words="""ça cela ceci donc maintenant puis ici là encore autre autres tout tous toute
        toutes quelque chose rien plus bien mieux vite de du des à au aux en avec sans par pour et
        ou que qui moi toi me te se nous vous lui leur son sa ses notre nos demain après aussi y
        sur dans""",
    apps={"navigateur": "browser", "navigateur web": "browser", "courrier": "email",
          "courriel": "email", "courriels": "email", "mail": "email", "mails": "email",
          "e mail": "email", "e mails": "email", "messagerie": "email", "fichiers": "files",
          "gestionnaire de fichiers": "files", "explorateur de fichiers": "files",
          "éditeur de texte": "text editor", "calculatrice": "calculator"},
    never_apps="""fichier document dossier fenêtre session compte application programme
        emplacement connexion image photo menu signet lien message réseau système page paramètre
        séance porte""",
    marks=MARKS,
    literal=("literal", "littéral"),
    undo={
        "delete last word": (f"{_DELETE} [le ]dernier mot",),
        "delete last {n} words": (f"{_DELETE} [les ](<n> derniers|derniers <n>) mots",),
        "delete last sentence": (f"{_DELETE} [la ]dernière phrase",),
        "delete last {n} sentences": (
            f"{_DELETE} [les ](<n> dernières|dernières <n>) phrases",),
        "delete last paragraph": (f"{_DELETE} [le ]dernier paragraphe",),
        "delete last {n} paragraphs": (
            f"{_DELETE} [les ](<n> derniers|derniers <n>) paragraphes",),
        "delete everything": (
            "(efface|effacer|effacez|supprime|supprimer|supprimez) tout[ le texte]",
            "tout (effacer|supprimer)"),
    },
    select={
        "select that": (f"{_SELECT} (ça|ceci|cela|ce que j'ai dit)",),
        "select the last word": (f"{_SELECT} [le ]dernier mot",),
        "select the last {n} words": (f"{_SELECT} [les ](<n> derniers|derniers <n>) mots",),
        "select the last sentence": (f"{_SELECT} [la ]dernière phrase",),
        "select the last {n} sentences": (
            f"{_SELECT} [les ](<n> dernières|dernières <n>) phrases",),
        "select the last paragraph": (f"{_SELECT} [le ]dernier paragraphe",),
        "select the last {n} paragraphs": (
            f"{_SELECT} [les ](<n> derniers|derniers <n>) paragraphes",),
        "select all": (f"{_SELECT} tout[ le texte]", "tout sélectionner"),
        "select the line": (f"{_SELECT} [la |cette ]ligne",),
        "select the next {n} words": (
            f"{_SELECT} [le ](mot suivant|prochain mot)",
            f"{_SELECT} [les ](<n> mots suivants|<n> prochains mots|prochains <n> mots)"),
        "select the previous {n} words": (
            f"{_SELECT} [le ]mot précédent", f"{_SELECT} [les ]<n> mots précédents"),
        "select the next {n} lines": (
            f"{_SELECT} [la ](ligne suivante|prochaine ligne)",
            f"{_SELECT} [les ](<n> lignes suivantes|<n> prochaines lignes)"),
        "select the previous {n} lines": (
            f"{_SELECT} [la ]ligne précédente", f"{_SELECT} [les ]<n> lignes précédentes"),
        "select to the end of the line": (f"{_SELECT} jusqu'à la fin de la ligne",),
        "select to the start of the line": (f"{_SELECT} jusqu'{_START} de la ligne",),
        "select to the end": (f"{_SELECT} jusqu'à la fin{_OF_TEXT}",),
        "select to the start": (f"{_SELECT} jusqu'{_START}{_OF_TEXT}",),
        "go to the end of the line": (f"{_GO} à la fin de la ligne", f"{_GO} en fin de ligne"),
        "go to the start of the line": (f"{_GO} {_START} de la ligne",
                                        f"{_GO} en début de ligne"),
        "go to the end": (f"{_GO} à la fin{_OF_TEXT}",),
        "go to the start": (f"{_GO} {_START}{_OF_TEXT}",),
        "go back a word": (f"{_BACK} (d'un|de 1) mot", "mot précédent"),
        "go back {n} words": (f"{_BACK} de <n> mots", "<n> mots en arrière"),
        "go forward a word": (f"{_FORWARD} (d'un|de 1) mot", "mot suivant"),
        "go forward {n} words": (f"{_FORWARD} de <n> mots", "<n> mots en avant"),
        "go back a letter": (f"{_BACK} {_A_LETTER}",),
        "go back {n} letters": (f"{_BACK} de <n> (lettres|caractères)",),
        "go forward a letter": (f"{_FORWARD} {_A_LETTER}",),
        "go forward {n} letters": (f"{_FORWARD} de <n> (lettres|caractères)",),
        "go up a line": (f"({_UP}|remonte|remonter) (d'une|de 1) ligne",),
        "go up {n} lines": (f"({_UP}|remonte|remonter) de <n> lignes", "<n> lignes plus haut"),
        "go down a line": ("(descends|descendre|descendez) (d'une|de 1) ligne",),
        "go down {n} lines": ("(descends|descendre|descendez) de <n> lignes",
                              "<n> lignes plus bas"),
        "unselect": ("(désélectionne|désélectionner|désélectionnez)[ tout]", "tout désélectionner",
                     "(annule|annuler|annulez|enlève|enlever|enlevez) la sélection"),
    },
    actions={
        "new tab": ("nouvel onglet", f"{_OPEN} un [nouvel |autre ]onglet"),
        "reopen tab": (f"(rouvre|rouvrir|rouvrez) {_TAB}[ fermé]",),
        "close tab": (f"{_CLOSE} {_TAB}",),
        "next tab": ("onglet suivant", "prochain onglet"),
        "previous tab": ("onglet précédent",),
        "go back a page": (f"{_BACK} d'une page", "une page en arrière"),
        "go forward a page": (f"{_FORWARD} d'une page", "une page en avant"),
        "reload the page": (
            "(recharge|recharger|rechargez|actualise|actualiser|actualisez) la page",),
        "page up": ("page [vers le ]haut",),
        "page down": ("page [vers le ]bas",),
        "go to the top": (f"{_GO} tout en haut", f"{_GO} en haut de la page",
                          f"{_GO} {_START}{_OF_TEXT}"),
        "go to the bottom": (f"{_GO} tout en bas", f"{_GO} en bas de la page",
                             f"{_GO} à la fin{_OF_TEXT}"),
        "scroll down {n}": ("(défile|défiler|(fais|faites|faire) défiler) vers le bas"
                            "[ de <n>| <n>]",
                            "(descends|descendre|descendez) la page[ de <n>| <n>]"),
        "scroll up {n}": ("(défile|défiler|(fais|faites|faire) défiler) vers le haut"
                          "[ de <n>| <n>]",
                          "(remonte|remonter|remontez) la page[ de <n>| <n>]"),
        "find on page": ("(cherche|chercher|recherche|rechercher) dans (la|cette) page",),
        "save the file": (
            "(enregistre|enregistrer|enregistrez|sauvegarde|sauvegarder) le (fichier|document)",),
        "select all": (f"{_SELECT} tout", "tout sélectionner"),
        "copy the selection": ("(copie|copier|copiez) la sélection",),
        "paste it": ("(colle|coller|collez) (ça|le presse papiers|le presse papier)",),
        "press escape": ("(appuie|appuyer|appuyez) sur [la touche ](échap|échappe|échappement"
                         "|escape|esc)",),
        "move window to desktop {n}": (f"[{_MOVE} la ]fenêtre (sur le|au) bureau <n>",),
        "move window to the next desktop": (f"{_MOVE} la fenêtre (sur le|au) bureau suivant",),
        "move window to the previous desktop": (
            f"{_MOVE} la fenêtre (sur le|au) bureau précédent",),
        "move window to the other screen": (f"[{_MOVE} la ]fenêtre sur l'autre écran",),
        **_CORNERS,
        "snap left": (f"[{_MOVE} la ]fenêtre à gauche",),
        "snap right": (f"[{_MOVE} la ]fenêtre à droite",),
        "snap top": (f"[{_MOVE} la ]fenêtre en haut",),
        "snap bottom": (f"[{_MOVE} la ]fenêtre en bas",),
        "center window": (f"(centre|centrer|centrez) {_WINDOW}",),
        "minimize window": (f"(réduis|réduire|réduisez|minimise|minimiser) {_WINDOW}",),
        "maximize window": (f"(agrandis|agrandir|agrandissez|maximise|maximiser) {_WINDOW}",),
        "restore window": (f"(restaure|restaurer|restaurez) {_WINDOW}",),
        "close window": (f"{_CLOSE} {_WINDOW}",),
        "show desktop": (f"{_SHOW} le bureau",),
        "show all windows": (f"{_SHOW} toutes les fenêtres",),
        "next desktop": (f"[{_GO} au |passe au ]bureau suivant",),
        "previous desktop": (f"[{_GO} au |passe au ]bureau précédent",),
        "switch to desktop {n}": (f"({_GO}|passe|passer|passez) (au|sur le) bureau <n>",),
        "volume up {n}": (f"({_UP}|augmente|augmenter) le (son|volume)[ de <n>| <n>]",),
        "volume down {n}": (f"({_DOWN}|diminue|diminuer) le (son|volume)[ de <n>| <n>]",),
        "mute the sound": ("(coupe|couper|coupez) le son",),
        "unmute the sound": ("(remets|remettre|remettez|rétablis|rétablir) le son",),
        "pause music": ("(mets|mettre|mettez) la musique en pause", "pause la musique"),
        "play music": ("(reprends|reprendre|reprenez|relance|relancer) la musique",),
        "next track": ("(chanson|piste) suivante", "(morceau|titre) suivant",
                       "prochaine chanson"),
        "previous track": ("(chanson|piste) précédente", "(morceau|titre) précédent"),
        "lock the screen": ("(verrouille|verrouiller|verrouillez) (l'écran|l'ordinateur)",),
        "screenshot this window": (
            f"{_TAKE} une capture[ d'écran] de (la|cette) fenêtre",),
        "take a screenshot": (f"{_TAKE} une capture d'écran",),
        "what can i say": ("qu'est ce que je peux dire", "que puis je dire",
                           f"{_SHOW} les commandes[ vocales]"),
        "mouse grid": ("grille [de la |de ]souris", f"{_SHOW} la grille"),
        "close grid": (f"({_CLOSE}|{_HIDE}) la grille",),
        "cancel": ("annule", "annuler", "annulez"),
        "show numbers": (f"{_SHOW} les (numéros|nombres)",),
        "hide numbers": (f"{_HIDE} les (numéros|nombres)",),
        "move here": ("[(mets|mettez|déplace|déplacez) ](la souris|le pointeur) ici",
                      "(souris|pointeur) ici", "déplace ici"),
        "move {n}": (f"({_GO}|déplace) (au|sur le) [numéro ]<n>",),
        "left click {n}": (f"{_CLICK} (gauche|[avec le |du ]bouton gauche){_AT}",),
        "right click {n}": (f"{_CLICK} (droit|[avec le |du ]bouton droit){_AT}",),
        "middle click {n}": (f"{_CLICK} (du milieu|central){_AT}",),
        "double click {n}": (f"[(fais|faites|faire) un ]double clic{_AT}",
                             f"double (clique|cliquer|cliquez){_AT}",),
        "click {n}": (f"{_CLICK}{_AT}",),
        **{f"click {{name}} {kind}": (f"{_CLICK} sur {said} <name>",)
           for kind, said in _CONTROLS.items()},
        "click {name}": (f"{_CLICK} sur [le |la |les |l']<name>",),
        "{n}": ("[numéro ]<n>",),
        "left {n}": ("[à ]gauche[ de <n>| <n>]",),
        "right {n}": ("[à ]droite[ de <n>| <n>]",),
        "up {n}": ("[en ]haut[ de <n>| <n>]",),
        "down {n}": ("[en ]bas[ de <n>| <n>]",),
        "open another {app}": (f"{_OPEN} une (autre|nouvelle) fenêtre [de |d']<app>",),
        "close all {app}": (f"{_CLOSE} toutes les fenêtres [de |d']<app>",),
        "open {app}": (f"{_OPEN} <app>",),
        "start {app}": ("(lance|lancer|lancez|démarre|démarrer|démarrez) <app>",),
        "switch to {the app}": ("(passe|passer|passez|bascule|basculer) (au|aux) <app>",),
        "switch to {app}": (
            "(passe|passer|passez) (à|sur) <app>", "(bascule|basculer|basculez) (vers|sur) <app>"),
        "close {app}": (f"{_CLOSE} <app>",),
        "minimize {app}": ("(réduis|réduire|réduisez|minimise|minimiser) <app>",),
        "maximize {app}": ("(agrandis|agrandir|agrandissez|maximise|maximiser) <app>",),
        "restore {app}": ("(restaure|restaurer|restaurez) <app>",),
    },
    edits={
        "make this all caps": (f"[{_MAKE} |{_TARGET} ]en majuscule[s]",),
        "make this lower case": (f"[{_MAKE} |{_TARGET} ]en minuscule[s]",),
        "make this title case": (
            f"[{_MAKE} ][une ]majuscule à chaque mot",
            f"[{_MAKE} ]chaque mot (avec une|en) majuscule",
            f"[{_MAKE} ]la première lettre de chaque mot en majuscule"),
        **{f"remove the {english}": (f"{_TAKE_OUT} {said}",)
           for english, said in _MARK_NAMES.items()},
        "remove the bullets": (
            f"{_TAKE_OUT} ([toutes ]les puces|la numérotation|[tous ]les numéros)",),
        "make this a numbered list": (
            f"[({_MAKE}|fais|fais en) ][en |comme ][une ]liste numérotée",
            f"(numérote|numéroter) {_TARGET}"),
        "make this a bulleted list": (
            f"[({_MAKE}|fais|fais en) ][en |comme ][une ]liste[ à puces]",),
        "indent this": ("(indente|indenter) " + _TARGET, "(augmente|ajoute) le retrait"),
        "unindent this": ("(enlève|enlever|supprime|supprimer|réduis|réduire|diminue) le retrait",
                          "(désindente|désindenter) " + _TARGET),
        "delete this": (f"{_TAKE_OUT} {_TARGET}",
                        "(efface|effacer|supprime|supprimer) la sélection"),
        "make this bold and italic": (
            f"[{_MAKE} ]en (gras et [en ]italique|italique et [en ]gras)",),
        "make this bold": (f"[{_MAKE} ]en gras",),
        "make this italic": (f"[{_MAKE} ]en italique[s]",),
        "underline this": (f"(souligne|souligner|soulignez) {_TARGET}", f"[{_MAKE} ]en souligné"),
        **{f"make this {english}": (f"[{_MAKE} ]en {said}",)
           for english, said in _COLOURS.items()},
        "make this bigger": (
            "(agrandis|agrandir|grossis) (la police|les lettres|les caractères)",
            "[mets ](la police|les lettres|les caractères|le texte) en plus (grand|gros)"),
        "make this smaller": (
            "(réduis|réduire|diminue) (la police|les lettres|les caractères)",
            "[mets ](la police|les lettres|les caractères|le texte) en plus petit"),
        "change the font": ("(change|changer|changez) (la|de) police",
                            "(change|changer|changez) la (couleur|taille) (du texte|de la police"
                            "|des lettres)"),
        "center this": (f"(centre|centrer|centrez) {_TARGET}",),
        "make this strikethrough": (f"(barre|barrer|raye|rayer) {_TARGET}",),
    },
    remove_word=(f"{_TAKE_OUT} (le mot|les mots|l'expression) <name>",),
    fix_word=("(corrige|corriger|corrigez) (le |ce |le dernier |)mot",),
    remember=("(retiens|mémorise|souviens toi de) (ça|cela|ce mot|ces mots)",),
    edit_that=("(modifie|modifier|modifiez|édite|éditer) (ça|ceci|cela)",),
    edit_verbs="""fais fait rends mets change remplace écris réécris ajoute enlève supprime retire
        efface raccourcis abrège allonge développe traduis corrige reformule résume simplifie trie
        classe divise sépare fusionne regroupe transforme convertis passe améliore numérote indente
        désindente souligne augmente diminue réduis agrandis barre peux pourrais
        faites rendez mettez changez remplacez ajoutez supprimez traduisez corrigez résumez
        raccourcissez traduire corriger raccourcir résumer simplifier reformuler
        supprimer enlever remplacer ajouter""",
    and_word="et",
    then_words="puis|ensuite|aussi|après",
    relayout=r"listes?|puces|numérot\w*|fusionn\w*|regroup\w*|combin\w*|une (?:seule )?ligne"
             r"|paragraphes?|raccourci\w*|plus court\w*|abrèg\w*|abrég\w*|résum\w*|e ?-?mail"
             r"|courriel|lettre|divis\w*|sépar\w*|phrases|tri[eé]\w*|class\w*|alphabétique"
             r"|poème|tableau|plan",
    go_to=(f"{_GO} (sur|à)", _OPEN, "visite"),
    dot="point",
    slash="(?:slash|barre oblique)",
    web_search=("(cherche|chercher|cherchez|recherche|rechercher) sur (le web|internet)",
                "recherche web"),
    not_searched="de|du|des|d['’]|mais|et",
    listed={
        "delete last word": ("efface le dernier mot", "supprime le dernier mot"),
        "delete last sentence": ("efface la dernière phrase",),
        "delete last paragraph": ("efface le dernier paragraphe",),
        "delete last 3 words": ("efface les trois derniers mots",),
        "delete everything": ("efface tout", "tout effacer"),
        "fix that word": ("corrige le mot", "corrige ce mot"),
        "remember that": ("retiens ça", "retiens ce mot"),
        "make this more formal": ("rends-le plus formel", "corrige la grammaire",
                                  "rends-le plus amical"),
        "make this all caps": ("tout en majuscules", "tout en minuscules",
                               "une majuscule à chaque mot", "indente le texte",
                               "enlève le retrait"),
        "make this a bulleted list": ("fais une liste à puces", "fais une liste numérotée"),
        "remove the commas": ("enlève les virgules", "enlève le mot testing", "enlève les puces",
                              "supprime ça"),
        "make this bold": ("mets ça en gras", "mets ça en italique", "souligne ça"),
        "edit that, make it shorter": ("modifie ça, rends-le plus court",),
        "select that": ("sélectionne ça", "sélectionne la dernière phrase",
                        "sélectionne les trois derniers mots", "sélectionne le dernier paragraphe"),
        "select all": ("sélectionne tout", "sélectionne la ligne", "sélectionne le mot suivant",
                       "sélectionne les deux mots précédents"),
        "select to the end of the line": (
            "sélectionne jusqu'à la fin de la ligne", "sélectionne jusqu'au début de la ligne",
            "sélectionne jusqu'à la fin", "sélectionne jusqu'au début"),
        "go to the end of the line": ("va à la fin de la ligne", "va au début de la ligne",
                                      "va à la fin", "va au début"),
        "go back 3 words": ("recule de trois mots", "avance d'un mot", "mot suivant",
                            "mot précédent", "recule de deux lettres", "monte de deux lignes",
                            "descends d'une ligne"),
        "unselect": ("annule la sélection",),
        "open Firefox": ("ouvre Firefox", "lance Firefox"),
        "open another Firefox": ("ouvre une autre fenêtre Firefox",),
        "open Firefox Flatpak": ("ouvre Firefox Flatpak", "ouvre Firefox Snap"),
        "open the browser": ("ouvre le navigateur", "ouvre la messagerie", "ouvre les fichiers",
                             "ouvre l'éditeur de texte", "ouvre le terminal"),
        "switch to Firefox": ("passe à Firefox", "passe sur Firefox"),
        "close Firefox": ("ferme Firefox", "ferme toutes les fenêtres de Firefox"),
        "minimize Firefox": ("réduis Firefox", "agrandis Firefox", "restaure Firefox"),
        "close window": ("ferme la fenêtre",),
        "minimize window": ("réduis la fenêtre", "agrandis la fenêtre", "restaure la fenêtre"),
        "snap left": ("fenêtre à gauche", "fenêtre à droite", "fenêtre en haut",
                      "fenêtre en bas"),
        "snap top left": ("fenêtre en haut à gauche", "fenêtre en bas à droite"),
        "center window": ("centre la fenêtre",),
        "move window to the other screen": ("fenêtre sur l'autre écran",),
        "click Save": ("clique sur Enregistrer", "clique sur le bouton Ouvrir"),
        "show numbers": ("affiche les numéros",),
        "two": ("deux", "clique sur le deux"),
        "hide numbers": ("masque les numéros",),
        "mouse grid": ("grille de la souris", "affiche la grille"),
        "five": ("cinq", "numéro cinq"),
        "click": ("clic", "double clic", "clic droit", "clic du milieu"),
        "click five": ("clic sur le cinq", "clic droit sur le trois"),
        "move here": ("souris ici", "va au cinq"),
        "left": ("à gauche", "à droite trois", "en haut", "en bas deux"),
        "cancel": ("annule", "ferme la grille"),
        "left click": ("clic gauche", "clic droit", "double clic", "clic du milieu"),
        "show desktop": ("affiche le bureau",),
        "show all windows": ("affiche toutes les fenêtres",),
        "next desktop": ("bureau suivant", "bureau précédent", "passe au bureau deux"),
        "move window to desktop two": (
            "fenêtre sur le bureau deux", "mets la fenêtre sur le bureau suivant",
            "mets la fenêtre sur le bureau précédent"),
        "new tab": ("nouvel onglet", "ferme l'onglet", "onglet suivant", "onglet précédent",
                    "rouvre l'onglet"),
        "go back a page": ("recule d'une page", "avance d'une page", "recharge la page"),
        "page up": ("page vers le haut", "page vers le bas", "va tout en haut", "va tout en bas"),
        "scroll down": ("défile vers le bas", "défile vers le haut", "défile vers le bas de cinq"),
        "find on page": ("cherche dans la page",),
        "save the file": ("enregistre le fichier", "sélectionne tout", "copie la sélection",
                          "colle ça", "appuie sur échap"),
        "go to youtube dot com": ("va sur youtube point com",),
        "web search cheap tires": ("recherche web pneus pas chers",),
        "volume up": ("monte le son", "baisse le son", "monte le son de trois"),
        "mute sound": ("coupe le son", "remets le son"),
        "pause music": ("mets la musique en pause", "reprends la musique"),
        "next track": ("chanson suivante", "chanson précédente"),
        "lock screen": ("verrouille l'écran",),
        "take a screenshot": ("fais une capture d'écran",),
        "take a screenshot of this window": ("fais une capture de cette fenêtre",),
        "what can I say": ("qu'est-ce que je peux dire ?", "affiche les commandes vocales"),
    },
)
