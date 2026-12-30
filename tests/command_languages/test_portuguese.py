"""Voice commands in Brazilian Portuguese: the app a name opens on a
Brazilian desktop, and the everyday sentences that stay text."""
import pytest
from language_checks import DEFAULTS, app_for, english_for, is_typed, menu

from tuxtalk.commands import command_phrases, voice_edit_rules
from tuxtalk.command_languages.portuguese import PORTUGUESE

MENU = menu(Files="Arquivos", Settings="Configurações", Calculator="Calculadora",
            Calendar="Agenda", Text_Editor="Editor de texto", Terminal="Terminal",
            Camera="Câmera", Maps="Mapas", Clocks="Relógios", Contacts="Contatos",
            Music="Música", Videos="Vídeos", Photos="Fotos", Mail="E-mail",
            System_Settings="Configurações do sistema", Online_Accounts="Contas online",
            Save_Session="Salvar sessão do Plasma", Recent="Arquivos recentes",
            Windows="Comportamento das janelas", Help="Ajuda", Screen="Bloqueio de tela",
            Volume="Controle de volume", Trash="Lixeira", Doors="Portas",
            Network_Connections="Conexões de rede")


@pytest.mark.parametrize("said, app", [
    ("Abre o Firefox.", "Firefox"), ("Abra o Chrome, por favor.", "Google Chrome"),
    ("Abrir VS Code", "Visual Studio Code"), ("Abre a calculadora.", "Calculator"),
    ("Abre Configurações.", "Settings"), ("Abra as configurações.", "Settings"),
    ("Abre o navegador.", "Firefox"), ("Abre meu e-mail.", "Mail"),
    ("Abre os arquivos.", "Files"), ("Abre o gerenciador de arquivos.", "Files"),
    ("Abre o editor de texto.", "Text Editor"), ("Abre o terminal.", "Konsole"),
    ("Abre outra janela do Firefox.", "Firefox"), ("Inicia o Steam", "Steam"),
    ("Abre uma nova janela do Chrome.", "Google Chrome"), ("Fecha o Firefox.", "Firefox"),
    ("Feche o Chrome.", "Google Chrome"), ("Muda para o Discord.", "Discord"),
    ("Mude para Firefox.", "Firefox"), ("Minimiza a calculadora.", "Calculator"),
    ("Fecha todas as janelas do Firefox.", "Firefox"),
    ("Muda para o Chrome.", "Google Chrome"), ("Muda pro VS Code.", "Visual Studio Code"),
])
def test_a_name_finds_its_app_on_a_brazilian_desktop(said, app):
    assert app_for(said, "pt", MENU, DEFAULTS) == app


@pytest.mark.parametrize("sentence", [
    # "de" and "da" are "of", where "dê" and "dá" click.
    "De dois cliques.", "Da um clique direito.",
    "Abre a porta.", "Abra um arquivo.", "Abre o arquivo.", "Abre outro arquivo.",
    "Abrir arquivo.", "Abre janela.", "Abra uma conta.", "Abre os olhos.", "Abre isso de novo.",
    "Abre a janela.", "Abre outra garrafa.", "Abre amanhã.", "Abra o documento do Word.",
    "Fecha a porta.", "Feche os olhos.", "Feche o arquivo.", "Fecha a boca.", "Fecha tudo.",
    "Feche as janelas.", "Fechar a sessão.", "Fecha a conta.", "Inicia o processo.",
    "Muda para amanhã.", "Muda de assunto.", "Mudei para o Rio.", "Muda para outra coisa.",
    "Minimize o risco.", "Maximize os lucros.", "Restaura o sistema.", "Clica.", "Clique.",
    "Sobe.", "Desce.", "Abaixa a voz.", "Sobe a escada.", "Sobe o arquivo.", "Vai para casa.",
    "Vai para o fim do corredor.", "Vai para a cama.", "Volta logo.", "Avança.", "Volta.",
    "Selecione uma opção.", "Selecione a última opção.", "Remova a última linha.",
    "Apaga a luz.", "Apaga tudo o que eu disse.", "Tira a palavra do título.",
    "Corrige isso.", "Coloca música.", "Para a música.", "Pausa.", "Silêncio.", "Próxima.",
    "No fim.", "Cinco.", "Esquerda.", "Para cima.", "Cancela.", "Tudo em maiúsculas.",
    "Faz uma lista.", "Guarda segredo.", "Copia.", "Cola.", "Pesquisa na internet.",
    "Próxima página.", "Mostra o resultado.", "Esconde o preço.", "Bloqueia esse usuário.",
    "Lembra da data.", "Põe a mesa.", "Tira uma foto.", "Liga para mim.", "Desliga o computador.",
    "Apaga tudo?", "“Apagar tudo”.", "Fecha a janela?", "Vai para Roma. Net.",
    "Busca na web do banco o saldo.", "Pesquisa na web o relatório. Não conte.",
    "Cola isso.", "Modifica isso, por favor.", "Pesquisa na internet, mas não conte a ninguém.",
    "Apaga tudo? Por favor.",
    "Abra estas configurações.", "Abra novas configurações.", "Abra duas conexões.",
    "Abra dois arquivos.", "Feche estes arquivos.", "Feche dois arquivos.",
    "Feche estas configurações.", "Abra outras conexões.", "Feche conexões.",
    "Pesquisa na web o relatório privado?", "Pesquisa na web,  mas não agora.",
    "Vai para casa. br.", "Mostra os comandos de voz?", "“O que posso dizer”",
    "Minimize o Firefox?",
])
def test_an_everyday_sentence_is_typed(sentence):
    assert is_typed(sentence, "pt", MENU, DEFAULTS)


@pytest.mark.parametrize("said, command", [
    ("Mova a janela para o desktop dois.", "move window to desktop 2"),
    ("Mova a janela para o canto superior esquerdo.", "snap top left"),
    ("Janela embaixo à direita.", "snap bottom right"),
    ("Clique com o botão esquerdo.", "left click"),
    ("Tira toda a pontuação.", "remove the punctuation"),
    ("Muda para o VS Code.", "switch to the vs code"),
    ("Muda pro Chrome.", "switch to chrome"), ("Toca a a música.", None),
    ("Tira todos as vírgulas.", None), ("Vai para a desktop dois.", None),
])
def test_a_natural_way_to_say_it_works_and_a_wrong_ending_does_not(said, command):
    assert english_for(said, "pt") == command


@pytest.mark.parametrize("said, url", [
    ("Vai para youtube ponto com.", "https://youtube.com"),
    ("Abre reddit ponto com barra r barra linux", "https://reddit.com/r/linux"),
    ("Vá para https://example.com/ResetToken", "https://example.com/ResetToken"),
    ("Acessa uol.com.br, por favor", "https://uol.com.br"),
])
def test_an_address_is_opened(said, url):
    assert command_phrases.parse(said, navigation=True, actions=True, lang="pt") == (
        command_phrases.AddressRequest(url))


def test_a_web_search_keeps_the_words_as_said():
    assert PORTUGUESE.action_command("Pesquisa na web: Hotéis em Santos.") == (
        "web search Hotéis em Santos")


@pytest.mark.parametrize("instruction, steps", [
    ("tira as vírgulas e deixa mais curto", ["tira as vírgulas", "deixa mais curto"]),
    ("traduz para o inglês, depois encurta", ["traduz para o inglês", "encurta"]),
    ("deixa mais curto e simples", ["deixa mais curto e simples"]),
])
def test_two_changes_are_made_one_after_the_other(instruction, steps):
    assert voice_edit_rules.split_steps(instruction, "pt") == steps


@pytest.mark.parametrize("said, instruction", [
    ("Edita isso, deixa mais curto.", "deixa mais curto."), ("Edite isso", ""),
    ("edita isso traduz para o inglês", "traduz para o inglês"),
    ("Edita isso na página dois.", None), ("Edita o documento.", None),
])
def test_edit_that_is_told_from_a_sentence(said, instruction):
    assert voice_edit_rules.spoken_edit(said, "pt") == instruction


@pytest.mark.parametrize("instruction, formatting", [
    ("coloca em vermelho", "cant_format"), ("deixa a letra maior", "cant_format"),
    ("centraliza o texto", "cant_format"), ("coloca isso em negrito e itálico", ["bold", "italic"]),
    ("deixa mais claro", None),
])
def test_how_the_text_looks_is_told_from_its_words(instruction, formatting):
    assert voice_edit_rules.formatting(instruction, "pt") == formatting


def test_a_shorter_text_may_change_its_lines():
    assert not voice_edit_rules.keeps_lines("deixa mais curto", "pt")
    assert not voice_edit_rules.keeps_lines("resuma", "pt")
    assert voice_edit_rules.keeps_lines("corrige a gramática", "pt")
