"""Voice commands in Italian: the app a name opens on an Italian desktop, and
the everyday sentences that stay text."""
import pytest
from language_checks import DEFAULTS, app_for, english_for, is_typed, menu

from tuxtalk.commands import command_phrases, voice_edit_rules
from tuxtalk.command_languages.italian import ITALIAN

MENU = menu(Files="File", Settings="Impostazioni", Calculator="Calcolatrice",
            Calendar="Calendario", Text_Editor="Editor di testo", Terminal="Terminale",
            Camera="Fotocamera", Maps="Mappe", Clocks="Orologi", Contacts="Contatti",
            Music="Musica", Videos="Video", Photos="Foto", Mail="Posta",
            System_Settings="Impostazioni di sistema", Online_Accounts="Account online",
            Save_Session="Salva sessione Plasma", Recent="File recenti",
            Windows="Comportamento delle finestre", Help="Aiuto", Screen="Blocco dello schermo",
            Volume="Controllo del volume", Trash="Cestino", Doors="Porte",
            Network_Connections="Connessioni di rete")


@pytest.mark.parametrize("said, app", [
    ("Apri Firefox.", "Firefox"), ("Apri Chrome, per favore.", "Google Chrome"),
    ("Aprire VS Code", "Visual Studio Code"), ("Apri la calcolatrice.", "Calculator"),
    ("Apri Impostazioni.", "Settings"), ("Apri le impostazioni.", "Settings"),
    ("Apri il browser.", "Firefox"), ("Apri la posta.", "Mail"), ("Apri i file.", "Files"),
    ("Apri l’editor di testo.", "Text Editor"), ("Apri il terminale.", "Konsole"),
    ("Apri un'altra finestra di Firefox.", "Firefox"), ("Avvia Steam", "Steam"),
    ("Apri una nuova finestra di Chrome.", "Google Chrome"), ("Chiudi Firefox.", "Firefox"),
    ("Chiudi Chrome.", "Google Chrome"), ("Passa a Discord.", "Discord"),
    ("Passa al terminale.", "Konsole"), ("Riduci la calcolatrice.", "Calculator"),
    ("Riduci Firefox a icona.", "Firefox"),
    ("Chiudi tutte le finestre di Firefox.", "Firefox"),
    ("Passa ai file.", "Files"), ("Riduci a icona Firefox.", "Firefox"),
])
def test_a_name_finds_its_app_on_an_italian_desktop(said, app):
    assert app_for(said, "it", MENU, DEFAULTS) == app


@pytest.mark.parametrize("sentence", [
    "Apri la porta.", "Apri un file.", "Apri il file.", "Apri un altro file.", "Apri file.",
    "Apri finestra.", "Apri un conto.", "Apri gli occhi.", "Apri quello ancora.",
    "Apri la finestra.", "Apri un'altra bottiglia.", "Aprilo domani.", "Apri il documento Word.",
    "Chiudi la porta.", "Chiudi gli occhi.", "Chiudi il file.", "Chiudi la bocca.",
    "Chiudi tutto.", "Chiudi le finestre.", "Chiudi la sessione.", "Chiudi a chiave.",
    "Avvia la macchina.", "Lancia la palla.", "Passa a domani.", "Passa ad altro.",
    "Passa da me.", "Passa a trovarmi.", "Passa il sale.", "Passa alla cassa.",
    "Cambia argomento.", "Riduci il rischio.", "Riduci il prezzo.", "Ingrandisci la foto.",
    "Ripristina il sistema.", "Clicca.", "Clic.", "Sali.", "Scendi.", "Abbassa la voce.",
    "Sali le scale.", "Alza la mano.", "Vai a casa.", "Vai in fondo al corridoio.",
    "Vai a letto.", "Torna presto.", "Avanti.", "Indietro.", "Seleziona un'opzione.",
    "Seleziona l'ultima opzione.", "Elimina l'ultima riga.", "Cancella la lavagna.",
    "Cancella tutto quello che ho detto.", "Togli la parola dal titolo.", "Correggi questo.",
    "Metti la musica.", "Ferma la musica.", "Pausa.", "Silenzio.", "Successivo.", "Alla fine.",
    "Cinque.", "Sinistra.", "In alto.", "Su.", "Annulla.", "Tutto maiuscolo.", "Fai una lista.",
    "Salva il pianeta.", "Copia.", "Incolla.", "Cerca su internet.", "Pagina successiva.",
    "Mostra il risultato.", "Nascondi il prezzo.", "Blocca quell'utente.", "Ricorda la data.",
    "Sei.", "Tu sei.", "Metti la tavola.", "Fai una foto.", "Vai su.", "Vai avanti.",
    "Cancella tutto?", "«Cancella tutto».", "Chiudi la finestra?", "Vai su Roma. It.",
    "Cerca sul web della banca.", "Cerca sul web il rapporto. Non dirlo.",
    "Vai in fondo.", "Cerca sul web dell’ospedale il mio referto.",
    "Cerca in rete, ma non dirlo a nessuno.", "Modifica questo? Sei sicuro?",
    "Elimina tutto? Per favore.",
    "Apri alcune impostazioni.", "Apri nuove connessioni.", "Apri due file.", "Chiudi due file.",
    "Chiudi questi file.", "Apri dei file.", "Chiudi connessioni.", "Apri queste impostazioni.",
    "Apri il video.", "Avvia il video.", "Chiudi il video.", "Apri la foto.",
    "Cerca sul web il rapporto privato?", "Cerca sul web,  ma non adesso.", "Vai su casa. it.",
    "Mostra i comandi vocali?", "«Cosa posso dire»",
])
def test_an_everyday_sentence_is_typed(sentence):
    assert is_typed(sentence, "it", MENU, DEFAULTS)


@pytest.mark.parametrize("said, command", [
    ("Apri una scheda.", "new tab"), ("Apri una scheda nuova.", "new tab"),
    ("Fai un clic.", "click"), ("Fai un doppio clic.", "double click"),
    ("Clicca con il tasto sinistro.", "left click"),
    ("Fai clic con il pulsante destro.", "right click"),
    ("Riduci a icona la finestra.", "minimize window"),
    ("Riduci a icona Firefox.", "minimize firefox"),
    ("Vai sulla scrivania due.", "switch to desktop 2"), ("Passa ai file.", "switch to files"),
    ("Togli tutta la punteggiatura.", "remove the punctuation"), ("Cancellalo.", "delete this"),
    ("Vai avanti di 1 parola.", "go forward a word"), ("Vai alla desktop due.", None),
    ("Togli tutti le virgole.", None), ("Fai una elenco.", None),
    ("Mettilo il testo in grassetto.", None),
])
def test_a_natural_way_to_say_it_works_and_a_wrong_ending_does_not(said, command):
    assert english_for(said, "it") == command


@pytest.mark.parametrize("said, url", [
    ("Vai su youtube punto com.", "https://youtube.com"),
    ("Apri reddit punto com barra r barra linux", "https://reddit.com/r/linux"),
    ("Vai su https://example.com/ResetToken", "https://example.com/ResetToken"),
    ("Vai su corriere.it, per favore", "https://corriere.it"),
])
def test_an_address_is_opened(said, url):
    assert command_phrases.parse(said, navigation=True, actions=True, lang="it") == (
        command_phrases.AddressRequest(url))


def test_things_to_search_for_may_start_with_delle():
    assert ITALIAN.action_command("Cerca su internet delle scarpe economiche.") == (
        "web search delle scarpe economiche")


def test_correggi_heard_as_corregge_still_opens_fix_a_word():
    assert ITALIAN.is_fix_word("Corregge la parola.")


def test_a_web_search_keeps_the_words_as_said():
    assert ITALIAN.action_command("Cerca sul web: Hotel a Napoli.") == (
        "web search Hotel a Napoli")


@pytest.mark.parametrize("instruction, steps", [
    ("togli le virgole e rendilo più corto", ["togli le virgole", "rendilo più corto"]),
    ("traducilo in inglese, poi accorcialo", ["traducilo in inglese", "accorcialo"]),
    ("rendilo più corto e semplice", ["rendilo più corto e semplice"]),
])
def test_two_changes_are_made_one_after_the_other(instruction, steps):
    assert voice_edit_rules.split_steps(instruction, "it") == steps


@pytest.mark.parametrize("said, instruction", [
    ("Modifica questo, rendilo più corto.", "rendilo più corto."), ("Modifica questo", ""),
    ("modifica questo traducilo in inglese", "traducilo in inglese"),
    ("Modifica questo documento.", None), ("Modifica il documento.", None),
])
def test_edit_that_is_told_from_a_sentence(said, instruction):
    assert voice_edit_rules.spoken_edit(said, "it") == instruction


@pytest.mark.parametrize("instruction, formatting", [
    ("mettilo in rosso", "cant_format"), ("metti le lettere più grandi", "cant_format"),
    ("centra il testo", "cant_format"), ("metti questo in grassetto e corsivo", ["bold", "italic"]),
    ("rendilo più chiaro", None),
])
def test_how_the_text_looks_is_told_from_its_words(instruction, formatting):
    assert voice_edit_rules.formatting(instruction, "it") == formatting


def test_a_shorter_text_may_change_its_lines():
    assert not voice_edit_rules.keeps_lines("rendilo più corto", "it")
    assert not voice_edit_rules.keeps_lines("riassumilo", "it")
    assert voice_edit_rules.keeps_lines("correggi la grammatica", "it")
