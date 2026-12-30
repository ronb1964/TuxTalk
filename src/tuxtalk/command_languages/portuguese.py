"""Brazilian Portuguese voice commands, a first try no Brazilian has checked
yet: Discussions on GitHub take corrections. said_commands explains how a
phrase is written. A verb is said as Brazil says it, "abre" or "abra", or
as the infinitive ("abrir").

Left out, as everyday sentences on their own: "corrige isso", "coloca
música", "para a música", "no fim", "próxima página", and "abre outro
<app>" without "janela".
"""
from tuxtalk.command_languages.said_commands import SaidCommands
from tuxtalk.text.portuguese_marks import PORTUGUESE as MARKS

_DELETE = ("(apaga|apague|apagar|exclui|exclua|excluir|remove|remova|remover|desfaz|desfaça"
           "|desfazer)")
_ERASE = "(apaga|apague|apagar|exclui|exclua|excluir)"
_LAST_F, _LAST_M = "[as ](últimas <n>|<n> últimas)", "[os ](últimos <n>|<n> últimos)"
_SELECT = "(seleciona|selecione|selecionar)"
_GO = "(vai|vá|ir)"
_TO_END = "(para o|pro|até o|ao) (fim|final)"
_TO_START = "(para o|pro|até o|ao) (começo|início)"
_OF_TEXT = "[ do (documento|texto)| da página]"
_BACK, _FORWARD = "(volta|volte|voltar)", "(avança|avance|avançar)"
_UP_LINE, _DOWN_LINE = "(sobe|suba|subir)", "(desce|desça|descer)"
_OPEN, _CLOSE = "(abre|abra|abrir)", "(fecha|feche|fechar)"
_SHOW, _HIDE = "(mostra|mostre|mostrar)", "(esconde|esconda|esconder|oculta|oculte|ocultar)"
_MOVE = "(move|mova|mover|coloca|coloque|manda)"
_WINDOW = "(a |esta |essa |)janela"
_TAB = "(a |esta |essa |)(aba|guia)"
_TO_DESKTOP = "((para a|na|pra|à) área de trabalho|(para o|no|pro|ao) desktop)"
_NEXT_DESKTOP = "(próxima área de trabalho|área de trabalho seguinte)"
_TAKE = "(tira|tire|tirar|faz|faça|fazer)"
_CLICK = "(clica|clique|clicar)"
_BUTTON_CLICK = "([dá |dê |dar ][um ]clique|clica|clicar)"
_ON = "(no |na |em |nos |nas )"
_AT = "[ (no|em) [número ]<n>| <n>]"
_CONTROLS = {"button": "botão", "link": "link", "tab": "(aba|guia)", "menu": "menu"}
_UP = "(aumenta|aumente|aumentar|sobe|suba)"
_DOWN = "(diminui|diminua|diminuir|abaixa|abaixe|abaixar|baixa|baixe)"

_CORNERS = {f"snap {top} {side}": (
                f"[{_MOVE} a ]janela {vertical} (à|a) {horizontal}a",
                f"[{_MOVE} a ]janela (no|para o|pro) canto {corner} {horizontal}o")
            for top, vertical, corner in (("top", "(em cima|no alto)", "superior"),
                                          ("bottom", "(embaixo|em baixo)", "inferior"))
            for side, horizontal in (("left", "esquerd"), ("right", "direit"))}

_TARGET = "(isso|isto|tudo|o texto|todo o texto|este texto|esse texto)"
_MAKE = ("(coloca|coloque|colocar|põe|bota|deixa|deixe|deixar|escreve|escreva|transforma"
         f"|transforme|converte|converta|passa|passe)[ {_TARGET}]")
_TAKE_OUT = "(tira|tire|tirar|remove|remova|remover|apaga|apague|apagar)"
_MARK_NAMES = {
    "commas": "[todas ]as vírgulas", "periods": "[todos ]os pontos",
    "semicolons": "[todos ]os pontos e vírgula[s]",
    "colons": "[todos ]os dois pontos", "question marks": "[todos ]os pontos de interrogação",
    "exclamation points": "[todos ]os pontos de exclamação", "quotes": "[todas ]as aspas",
    "hyphens": "[todos ]os hífens", "dashes": "[todos ]os travessões",
    "parentheses": "[todos ]os parênteses",
    "square brackets": "[todos ]os colchetes", "apostrophes": "[todos ]os apóstrofos",
    "punctuation": "([toda ]a pontuação|[todos ]os sinais de pontuação)",
}
_COLOURS = {"red": "vermelho", "blue": "azul", "green": "verde", "yellow": "amarelo",
            "orange": "laranja", "purple": "roxo", "black": "preto", "white": "branco",
            "gray": "cinza", "pink": "rosa", "brown": "marrom"}

PORTUGUESE = SaidCommands(
    lang="pt",
    please=("por favor", "por gentileza"),
    numbers={"um": 1, "uma": 1, "dois": 2, "duas": 2, "três": 3, "tres": 3, "quatro": 4,
             "cinco": 5, "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10},
    articles={"o": "the", "a": "the", "os": "the", "as": "the", "do": "the", "da": "the",
              "um": "a", "uma": "a", "meu": "my", "minha": "my", "meus": "my", "minhas": "my",
              "seu": "your", "sua": "your", "seus": "your", "suas": "your", "este": "this",
              "esta": "this", "esse": "that", "essa": "that"},
    sentence_words="""isso isto aquilo então agora depois aqui aí ali lá ainda outro outra outros
        outras tudo todo toda todos todas algo nada mais menos bem melhor logo de do da dos das
        em no na nos nas com sem para pra pro por pelo pela e ou que quem qual me te se nos ele
        ela eles elas dele dela nosso nossa amanhã hoje também sobre até ao à não""",
    apps={"navegador": "browser", "navegador web": "browser", "e mail": "email",
          "email": "email", "emails": "email", "e mails": "email", "correio": "email",
          "os arquivos": "files", "meus arquivos": "files", "os meus arquivos": "files",
          "gerenciador de arquivos": "files", "explorador de arquivos": "files",
          "editor de texto": "text editor", "editor de textos": "text editor",
          "calculadora": "calculator"},
    never_apps="""arquivo documento pasta janela sessão conta aplicativo programa local conexão
        imagem foto menu marcador favorito link mensagem rede sistema página porta caixa
        configuração mapa""",
    marks=MARKS,
    literal=("literal",),
    undo={
        "delete last word": (f"{_DELETE} [a ]última palavra",),
        "delete last {n} words": (f"{_DELETE} {_LAST_F} palavras",),
        "delete last sentence": (f"{_DELETE} [a ]última frase",),
        "delete last {n} sentences": (f"{_DELETE} {_LAST_F} frases",),
        "delete last paragraph": (f"{_DELETE} [o ]último parágrafo",),
        "delete last {n} paragraphs": (f"{_DELETE} {_LAST_M} parágrafos",),
        "delete everything": (f"{_ERASE} tudo", f"{_ERASE} todo o texto"),
    },
    select={
        "select that": (f"{_SELECT} (isso|isto|o que eu (disse|falei))",),
        "select the last word": (f"{_SELECT} [a ]última palavra",),
        "select the last {n} words": (f"{_SELECT} {_LAST_F} palavras",),
        "select the last sentence": (f"{_SELECT} [a ]última frase",),
        "select the last {n} sentences": (f"{_SELECT} {_LAST_F} frases",),
        "select the last paragraph": (f"{_SELECT} [o ]último parágrafo",),
        "select the last {n} paragraphs": (f"{_SELECT} {_LAST_M} parágrafos",),
        "select all": (f"{_SELECT} tudo", f"{_SELECT} todo o texto"),
        "select the line": (f"{_SELECT} [a |esta |essa ]linha",),
        "select the next {n} words": (
            f"{_SELECT} [a ](próxima palavra|palavra seguinte)",
            f"{_SELECT} [as ](próximas <n>|<n> próximas) palavras",
            f"{_SELECT} [as ]<n> palavras seguintes"),
        "select the previous {n} words": (
            f"{_SELECT} [a ]palavra anterior", f"{_SELECT} [as ]<n> palavras anteriores"),
        "select the next {n} lines": (
            f"{_SELECT} [a ](próxima linha|linha seguinte)",
            f"{_SELECT} [as ](próximas <n>|<n> próximas) linhas",
            f"{_SELECT} [as ]<n> linhas seguintes"),
        "select the previous {n} lines": (
            f"{_SELECT} [a ]linha anterior", f"{_SELECT} [as ]<n> linhas anteriores"),
        "select to the end of the line": (f"{_SELECT} até o (fim|final) da linha",),
        "select to the start of the line": (f"{_SELECT} até o (começo|início) da linha",),
        "select to the end": (f"{_SELECT} até o (fim|final){_OF_TEXT}",),
        "select to the start": (f"{_SELECT} até o (começo|início){_OF_TEXT}",),
        "go to the end of the line": (f"{_GO} {_TO_END} da linha",),
        "go to the start of the line": (f"{_GO} {_TO_START} da linha",),
        "go to the end": (f"{_GO} {_TO_END}{_OF_TEXT}",),
        "go to the start": (f"{_GO} {_TO_START}{_OF_TEXT}",),
        "go back {n} words": (f"{_BACK} <n> palavra[s]", "<n> palavra[s] para trás",
                              "palavra anterior"),
        "go forward {n} words": (f"{_FORWARD} <n> palavra[s]", "<n> palavra[s] para frente",
                                 "próxima palavra"),
        "go back {n} letters": (f"{_BACK} <n> (letra[s]|caractere[s])",),
        "go forward {n} letters": (f"{_FORWARD} <n> (letra[s]|caractere[s])",),
        "go up {n} lines": (f"{_UP_LINE} <n> linha[s]", "<n> linha[s] (acima|para cima)"),
        "go down {n} lines": (f"{_DOWN_LINE} <n> linha[s]", "<n> linha[s] (abaixo|para baixo)"),
        "unselect": ("(desseleciona|desselecione|desselecionar|desmarca|desmarque|desmarcar)"
                     " tudo", "(desselecionar|desselecione)",
                     "(tira|tire|tirar|cancela|cancele|cancelar|desfaz) a seleção"),
    },
    actions={
        "new tab": ("(nova aba|nova guia)", f"{_OPEN} (uma nova|uma|outra) (aba|guia)"),
        "reopen tab": (f"(reabre|reabra|reabrir) {_TAB}[ fechada]",),
        "close tab": (f"{_CLOSE} {_TAB}",),
        "next tab": ("próxima (aba|guia)", "(aba|guia) seguinte"),
        "previous tab": ("(aba|guia) anterior",),
        "go back a page": (f"{_BACK} uma página", "uma página para trás"),
        "go forward a page": (f"{_FORWARD} uma página", "uma página para frente"),
        "reload the page": (
            "(recarrega|recarregue|recarregar|atualiza|atualize|atualizar) a página",),
        "page up": ("página (acima|para cima)",),
        "page down": ("página (abaixo|para baixo)",),
        "go to the top": (f"{_GO} (para o|pro|ao) topo[ da página]",
                          f"{_GO} {_TO_START}{_OF_TEXT}"),
        "go to the bottom": (f"{_GO} (para o|pro) (fim|final) da página",
                             f"{_GO} {_TO_END}{_OF_TEXT}"),
        "scroll down {n}": ("(rola|role|rolar)[ a página] para baixo[ <n>]",
                            f"{_DOWN_LINE} a página[ <n>]"),
        "scroll up {n}": ("(rola|role|rolar)[ a página] para cima[ <n>]",
                          f"{_UP_LINE} a página[ <n>]"),
        "find on page": (
            "(procura|procure|procurar|busca|busque|buscar) (na|nesta|nessa) página",),
        "save the file": ("(salva|salve|salvar) o (arquivo|documento)",),
        "select all": (f"{_SELECT} tudo",),
        "copy the selection": ("(copia|copie|copiar) a seleção",),
        "paste it": ("(cola|cole|colar) (o que copiei|o texto copiado)",),
        "press escape": ("(aperta|aperte|apertar|pressiona|pressione) [a tecla |o ](esc|escape)",),
        "move window to desktop {n}": (
            f"[{_MOVE} a ]janela {_TO_DESKTOP} <n>",),
        "move window to the next desktop": (
            f"{_MOVE} a janela ((para a|pra) {_NEXT_DESKTOP}"
            "|(para o|pro) (próximo desktop|desktop seguinte))",),
        "move window to the previous desktop": (
            f"{_MOVE} a janela {_TO_DESKTOP} anterior",),
        "move window to the other screen": (
            f"[{_MOVE} a ]janela (na outra tela|para a outra tela|pra outra tela"
            "|no outro monitor|para o outro monitor)",),
        **_CORNERS,
        "snap left": (f"[{_MOVE} a ]janela (à|a|na|para a) esquerda",),
        "snap right": (f"[{_MOVE} a ]janela (à|a|na|para a) direita",),
        "snap top": (f"[{_MOVE} a ]janela (em|para) cima",),
        "snap bottom": (f"[{_MOVE} a ]janela (embaixo|em baixo|para baixo)",),
        "center window": (f"(centraliza|centralize|centralizar) {_WINDOW}",),
        "minimize window": (f"(minimiza|minimize|minimizar) {_WINDOW}",),
        "maximize window": (f"(maximiza|maximize|maximizar) {_WINDOW}",),
        "restore window": (f"(restaura|restaure|restaurar) {_WINDOW}",),
        "close window": (f"{_CLOSE} {_WINDOW}",),
        "show desktop": (f"{_SHOW} (a área de trabalho|o desktop)",),
        "show all windows": (f"{_SHOW} todas as janelas",),
        "next desktop": (f"[{_GO} (para a|pra) ]{_NEXT_DESKTOP}",
                         f"[{_GO} (para o|pro) ](próximo desktop|desktop seguinte)"),
        "previous desktop": ("(área de trabalho|desktop) anterior",
                             f"{_GO} {_TO_DESKTOP} anterior"),
        "switch to desktop {n}": (
            f"({_GO}|muda|mude|mudar) {_TO_DESKTOP} <n>",),
        "volume up {n}": (f"{_UP} o (volume|som)[ em <n>| <n>]",),
        "volume down {n}": (f"{_DOWN} o (volume|som)[ em <n>| <n>]",),
        "mute the sound": (
            "(tira|tire|tirar|silencia|silencie|silenciar|corta|desliga|desligue) o som",),
        "unmute the sound": ("(liga|ligue|ligar|volta|ativa|ative|ativar) o som",),
        "pause music": ("(pausa|pause|pausar) a música",),
        "play music": ("(continua|continue|continuar|retoma|retome) a música",
                       "(toca|toque|tocar) a música"),
        "next track": ("próxima (música|faixa)", "(música|faixa) seguinte"),
        "previous track": ("(música|faixa) anterior",),
        "lock the screen": ("(bloqueia|bloqueie|bloquear) (a tela|o computador)",),
        "screenshot this window": (
            f"{_TAKE} (um print|uma captura[ de tela]) (da|desta|dessa) janela",),
        "take a screenshot": (f"{_TAKE} (um print|um print da tela|uma captura de tela)",),
        "what can i say": ("o que (eu |)posso (dizer|falar)", f"{_SHOW} os comandos[ de voz]"),
        "mouse grid": ("grade do mouse", f"{_SHOW} a grade"),
        "close grid": (f"({_CLOSE}|{_HIDE}) a grade",),
        "cancel": ("cancela", "cancele", "cancelar"),
        "show numbers": (f"{_SHOW} os números",),
        "hide numbers": (f"{_HIDE} os números",),
        "move here": ("[(move|mova|coloca) o ](mouse|ponteiro) aqui", "move aqui"),
        "move {n}": (f"({_GO}|move|mova) (para o|pro) <n>",),
        "left click {n}": (f"{_BUTTON_CLICK} (esquerdo|com o esquerdo|com o botão esquerdo){_AT}",),
        "right click {n}": (f"{_BUTTON_CLICK} (direito|com o direito|com o botão direito){_AT}",),
        "middle click {n}": (f"{_BUTTON_CLICK} (do meio|com o botão do meio){_AT}",),
        "double click {n}": (f"[dá |dê ][um ](clique duplo|duplo clique){_AT}",
                             f"[dá |dê ]dois cliques{_AT}"),
        "click {n}": (f"{_CLICK}{_AT}",),
        **{f"click {{name}} {kind}": (f"{_CLICK} {_ON}{said} <name>",)
           for kind, said in _CONTROLS.items()},
        "click {name}": (f"{_CLICK} {_ON}<name>",),
        "{n}": ("[número ]<n>",),
        "left {n}": ("[à |para a ]esquerda[ <n>]",),
        "right {n}": ("[à |para a ]direita[ <n>]",),
        "up {n}": ("(acima|para cima)[ <n>]",),
        "down {n}": ("(abaixo|para baixo)[ <n>]",),
        "open another {app}": (f"{_OPEN} (outra|uma nova) janela [de ]<app>",),
        "close all {app}": (f"{_CLOSE} todas as janelas [de ]<app>",),
        "open {app}": (f"{_OPEN} <app>",),
        "start {app}": ("(inicia|inicie|iniciar) <app>",),
        "switch to {the app}": (
            "(muda|mude|mudar|troca|troque|trocar) (pro|pra) <app>",),
        "switch to {app}": ("(muda|mude|mudar|troca|troque|trocar) para <app>",),
        "close {app}": (f"{_CLOSE} <app>",),
        "minimize {app}": ("(minimiza|minimize|minimizar) <app>",),
        "maximize {app}": ("(maximiza|maximize|maximizar) <app>",),
        "restore {app}": ("(restaura|restaure|restaurar) <app>",),
    },
    edits={
        "make this all caps": (f"[{_MAKE} |{_TARGET} ][em ](maiúsculas|maiúsculo|maiúscula)",),
        "make this lower case": (f"[{_MAKE} |{_TARGET} ][em ](minúsculas|minúsculo|minúscula)",),
        "make this title case": (
            f"[{_MAKE} ][com ](iniciais maiúsculas|as iniciais em maiúsculas)",
            f"[{_MAKE} ]cada palavra com [letra ](maiúscula|inicial maiúscula)",
            f"[{_MAKE} ]a primeira letra de cada palavra em maiúscula"),
        **{f"remove the {english}": (f"{_TAKE_OUT} {said}",)
           for english, said in _MARK_NAMES.items()},
        "remove the bullets": (
            f"{_TAKE_OUT} (os marcadores|a numeração|os números da lista)",),
        "make this a numbered list": (
            f"[({_MAKE}|faz|faça) ][em |como ][uma ]lista numerada",
            f"(numera|numere|numerar) {_TARGET}"),
        "make this a bulleted list": (
            f"[({_MAKE}|faz|faça) ][em |como ][uma ]lista[ com marcadores]",),
        "indent this": (f"(recua|recue|recuar|indenta|indente|indentar) {_TARGET}",
                        "(aumenta|aumente|aumentar) o recuo"),
        "unindent this": ("(tira|tire|tirar|remove|remova|remover|diminui|diminua) o recuo",),
        "delete this": (f"{_TAKE_OUT} {_TARGET}", f"{_ERASE} (a seleção|{_TARGET})"),
        "make this bold and italic": (
            f"[{_MAKE} ]em (negrito e [em ]itálico|itálico e [em ]negrito)",),
        "make this bold": (f"[{_MAKE} ]em negrito",),
        "make this italic": (f"[{_MAKE} ]em itálico",),
        "underline this": (f"(sublinha|sublinhe|sublinhar) {_TARGET}", f"[{_MAKE} ]sublinhado"),
        **{f"make this {english}": (f"[{_MAKE} ][em |de ]{said}",)
           for english, said in _COLOURS.items()},
        "make this bigger": ("(aumenta|aumente|aumentar) (a letra|as letras|a fonte)",
                             f"[{_MAKE} ]((a letra|a fonte) maior|as letras maiores)"),
        "make this smaller": ("(diminui|diminua|diminuir) (a letra|as letras|a fonte)",
                              f"[{_MAKE} ]((a letra|a fonte) menor|as letras menores)"),
        "change the font": ("(muda|mude|mudar|troca|troque|trocar) (a fonte|o tipo de letra"
                            "|o tamanho da (letra|fonte)|a cor d(o texto|a letra|a fonte))",),
        "center this": (f"(centraliza|centralize|centralizar) {_TARGET}",),
        "make this strikethrough": (f"(risca|risque|riscar) {_TARGET}", f"[{_MAKE} ]riscado"),
    },
    remove_word=(f"{_TAKE_OUT} (a palavra|as palavras|a expressão) <name>",),
    fix_word=("(corrige|corrija|corrigir) (a |esta |essa |a última |)palavra",),
    remember=("(lembra|lembre|lembre se) (disso|dessa palavra|dessas palavras)",
              "(memoriza|memorize) (isso|essa palavra|essas palavras)"),
    edit_that=("(edita|edite|editar) (isso|isto)",),
    edit_verbs="""faz faça deixa deixe coloca coloque põe bota muda mude troca troque substitui
        substitua escreve escreva reescreve reescreva adiciona adicione acrescenta acrescente tira
        tire remove remova apaga apague exclui exclua encurta encurte resume resuma traduz traduza
        corrige corrija reformula reformule simplifica simplifique ordena ordene divide divida
        separa separe junta junte une una transforma transforme converte converta passa passe
        melhora melhore numera numere recua recue torna torne pode poderia amplia amplie
        desenvolve desenvolva traduzir corrigir encurtar resumir simplificar reescrever tirar
        remover trocar adicionar mudar""",
    and_word="e",
    then_words="depois|então|também",
    relayout=r"listas?|marcadores|numer\w*|junt\w*|combin\w*|un[ae]|uma (?:só |única )?linha"
             r"|parágrafos?|encurt\w*|mais curto|resum\w*|e ?-?mail|carta|divid\w*|separ\w*"
             r"|frases|orden\w*|alfabétic\w*|poema|tabela|esquema|tópicos",
    go_to=(f"{_GO} (para o|para|pro|no|em|ao)", _OPEN, "(acessa|acesse|acessar|visita|visite)"),
    dot="ponto",
    slash="barra",
    web_search=("(pesquisa|pesquise|pesquisar|busca|busque|buscar|procura|procure|procurar)"
                " na (web|internet)",),
    not_searched="de|do|da|dos|das|mas|e",
    listed={
        "delete last word": ("apaga a última palavra", "apague a última palavra"),
        "delete last sentence": ("apaga a última frase",),
        "delete last paragraph": ("apaga o último parágrafo",),
        "delete last 3 words": ("apaga as últimas três palavras",),
        "delete everything": ("apaga tudo",),
        "fix that word": ("corrige a palavra", "corrija essa palavra"),
        "remember that": ("lembra disso", "memoriza essa palavra"),
        "make this more formal": ("deixa mais formal", "corrige a gramática",
                                  "deixa mais simpático"),
        "make this all caps": ("tudo em maiúsculas", "tudo em minúsculas", "iniciais maiúsculas",
                               "recua o texto", "tira o recuo"),
        "make this a bulleted list": ("faz uma lista com marcadores", "faz uma lista numerada"),
        "remove the commas": ("tira as vírgulas", "tira a palavra testing",
                              "tira os marcadores", "apaga isso"),
        "make this bold": ("coloca em negrito", "coloca em itálico", "sublinha isso"),
        "edit that, make it shorter": ("edita isso, deixa mais curto",),
        "select that": ("seleciona isso", "seleciona a última frase",
                        "seleciona as últimas três palavras", "seleciona o último parágrafo"),
        "select all": ("seleciona tudo", "seleciona a linha", "seleciona a próxima palavra",
                       "seleciona as duas palavras anteriores"),
        "select to the end of the line": (
            "seleciona até o fim da linha", "seleciona até o começo da linha",
            "seleciona até o fim", "seleciona até o começo"),
        "go to the end of the line": ("vai para o fim da linha", "vai para o começo da linha",
                                      "vai para o fim", "vai para o começo"),
        "go back 3 words": ("volta três palavras", "avança uma palavra", "próxima palavra",
                            "palavra anterior", "volta duas letras", "sobe duas linhas",
                            "desce uma linha"),
        "unselect": ("tira a seleção", "desmarca tudo"),
        "open Firefox": ("abre o Firefox", "inicia o Firefox"),
        "open another Firefox": ("abre outra janela do Firefox",),
        "open Firefox Flatpak": ("abre o Firefox Flatpak", "abre o Firefox Snap"),
        "open the browser": ("abre o navegador", "abre o e-mail", "abre os arquivos",
                             "abre o editor de texto", "abre o terminal"),
        "switch to Firefox": ("muda para o Firefox",),
        "close Firefox": ("fecha o Firefox", "fecha todas as janelas do Firefox"),
        "minimize Firefox": ("minimiza o Firefox", "maximiza o Firefox", "restaura o Firefox"),
        "close window": ("fecha a janela",),
        "minimize window": ("minimiza a janela", "maximiza a janela", "restaura a janela"),
        "snap left": ("janela à esquerda", "janela à direita", "janela em cima",
                      "janela embaixo"),
        "snap top left": ("janela no canto superior esquerdo",
                          "janela no canto inferior direito"),
        "center window": ("centraliza a janela",),
        "move window to the other screen": ("janela na outra tela",),
        "click Save": ("clica em Salvar", "clica no botão Abrir"),
        "show numbers": ("mostra os números",),
        "two": ("dois", "clica no dois"),
        "hide numbers": ("esconde os números",),
        "mouse grid": ("grade do mouse", "mostra a grade"),
        "five": ("cinco", "número cinco"),
        "click": ("clique", "clique duplo", "clique direito", "clique do meio"),
        "click five": ("clica no cinco", "clique direito no três"),
        "move here": ("mouse aqui", "vai para o cinco"),
        "left": ("à esquerda", "à direita três", "para cima", "para baixo dois"),
        "cancel": ("cancela", "fecha a grade"),
        "left click": ("clique esquerdo", "clique direito", "clique duplo", "clique do meio"),
        "show desktop": ("mostra a área de trabalho",),
        "show all windows": ("mostra todas as janelas",),
        "next desktop": ("próxima área de trabalho", "área de trabalho anterior",
                         "vai para a área de trabalho dois"),
        "move window to desktop two": (
            "janela na área de trabalho dois",
            "move a janela para a próxima área de trabalho",
            "move a janela para a área de trabalho anterior"),
        "new tab": ("nova aba", "fecha a aba", "próxima aba", "aba anterior", "reabre a aba"),
        "go back a page": ("volta uma página", "avança uma página", "recarrega a página"),
        "page up": ("página acima", "página abaixo", "vai para o topo",
                    "vai para o fim da página"),
        "scroll down": ("rola para baixo", "rola para cima", "rola para baixo cinco"),
        "find on page": ("procura na página",),
        "save the file": ("salva o arquivo", "seleciona tudo", "copia a seleção",
                          "cola o que copiei",
                          "aperta esc"),
        "go to youtube dot com": ("vai para youtube ponto com",),
        "web search cheap tires": ("pesquisa na web pneus baratos",),
        "volume up": ("aumenta o volume", "abaixa o volume", "aumenta o volume em três"),
        "mute sound": ("tira o som", "liga o som"),
        "pause music": ("pausa a música", "continua a música"),
        "next track": ("próxima música", "música anterior"),
        "lock screen": ("bloqueia a tela",),
        "take a screenshot": ("tira um print", "tira uma captura de tela"),
        "take a screenshot of this window": ("tira um print desta janela",),
        "what can I say": ("o que eu posso dizer?", "mostra os comandos de voz"),
    },
)
