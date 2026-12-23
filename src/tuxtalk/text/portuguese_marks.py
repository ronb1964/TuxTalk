"""
Brazilian Portuguese voice commands for normalize (command language "pt"),
a first try, written without a Portuguese speaker yet: the marks and line
breaks, read as the English words for them (said_marks). The cases where
the word is just a word are held as said: "uma vírgula", "três vírgula
cinco" (a decimal), "ponto de vista", "às três em ponto", "a ponto de
sair", "ganhamos por dois pontos", "uma nova linha de produtos".
"""
import re

from tuxtalk.text.said_marks import MarkWords, address_joiner, phrases

_PT_UNDERSCORE = r"underline|sublinhado"
_PT_HYPHEN = r"h[ií]fen"
_PT_QUESTION = r"interroga[çc][ãa]o"
_PT_EXCLAIM = r"exclama[çc][ãa]o"
_PT_MARK = (r"v[ií]rgula|ponto(?:\s+e\s+v[ií]rgula|\s+final|"
            rf"\s+de\s+(?:{_PT_QUESTION}|{_PT_EXCLAIM})|\s+par[áa]grafo)?|dois\s+pontos|"
            rf"retic[êe]ncias|{_PT_HYPHEN}|nova\s+linha|novo\s+par[áa]grafo")
_PT_DETERMINER = (r"o|a|os|as|um|uma|esse|essa|este|esta|aquele|aquela|cada|outro|outra|"
                  r"nenhum|nenhuma|algum|alguma|meu|minha|seu|sua|nosso|nossa|do|da|no|na|ao|"
                  r"pelo|pela|num|numa|sem|com")
# Words that end many a sentence ("É o mesmo ponto"): before a mark word
# they hold it only after a determiner ("um bom ponto", "o último ponto").
_PT_ADJECTIVE = r"bom|mesmo|mesma|último|última|primeiro|primeira|único|única|certo|grande"
_PT_NUMBER = (r"zero|um|uma|dois|duas|tr[êe]s|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|"
              r"vinte|trinta|quarenta|cinquenta|sessenta|setenta|oitenta|noventa|cem|cento|mil")
# Every mark phrase "a palavra" can type as words, the opening and closing ones too.
_PT_LITERAL_MARK = (_PT_MARK + rf"|{_PT_UNDERSCORE}|(?:abre|fecha)\s+(?:aspas|par[êe]nteses?)")
# "literal vírgula" types the word, without "literal"; "a palavra vírgula"
# keeps "a palavra", which is part of what was said.
_RE_PORTUGUESE_LITERAL = re.compile(rf"(?:\bliteral,?\s+|(\ba\s+palavra\s+))"
                                    rf"({_PT_LITERAL_MARK})\b", re.IGNORECASE)
_PORTUGUESE_HOLD = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    # "um vírgula dois" is a number, left to the decimal rule below.
    rf"(\b(?!(?:um|uma)\s+v[ií]rgula\s+(?:{_PT_NUMBER}|\d+)\b)(?:{_PT_DETERMINER})\s+"
    rf"(?:(?:{_PT_ADJECTIVE})\s+)?)({_PT_MARK})\b",
    # A decimal said in words: "três vírgula cinco"; a whole number word
    # after it, and not in a chain ("um vírgula dois vírgula três"), a list.
    rf"(?<!\bv[ií]rgula\s)(\b(?:{_PT_NUMBER})\s+)(v[ií]rgula)"
    rf"(?=\s+(?:{_PT_NUMBER}|\d+)\b(?!\s+v[ií]rgula\s+(?:{_PT_NUMBER}|\d+)\b))",
    r"(\b(?:em|de)\s+)(ponto)\b",
    rf"()(ponto(?:\s+final)?)(?=\s+(?:de(?!\s+(?:{_PT_QUESTION}|{_PT_EXCLAIM})\b)|do|da|dos|das|"
    r"por|em\s+comum)\b)",
    r"(\b(?:por|de|com|sem|em|e|ou|tem|têm|fez|marcou|ganhou|perdeu|que)\s+)(dois\s+pontos)\b",
    r"()(dois\s+pontos)(?=\s+(?:de|a\s+mais|a\s+menos|na|no)\b)",
    r"()(nova\s+linha|novo\s+par[áa]grafo|h[ií]fen)(?=\s+(?:de|do|da)\b)",
    # "Não vou e ponto final": the end of an argument, a sentence ending on
    # "e" being no sentence.
    r"(\be\s+)(ponto(?:\s+final)?)(?=[\s.!?,]*$)",
))
# Brazil's addresses end ".com.br": "uol ponto com ponto br".
_RE_COM_BR = re.compile(r"\bcom\s+ponto\s+br\b", re.IGNORECASE)
# "joao arroba gmail ponto com": an address, not a full stop. "com" is also
# "with", so without "arroba" it ends an address only at the end.
_join = address_joiner("arroba", "ponto", {"-": _PT_HYPHEN, "_": _PT_UNDERSCORE},
                       rf"{_PT_DETERMINER}|literal",
                       r"com\.br|com|br|org|net|io|edu|gov|info|dev", r"com(?!\.br)")
PORTUGUESE = MarkWords(
    literal=_RE_PORTUGUESE_LITERAL,
    hold=_PORTUGUESE_HOLD,
    quotes=phrases(((r"abre\s+aspas", "open quote"), (r"fecha\s+aspas", "close quote"))),
    to_english=phrases((
        # A decimal said with digits: "3 vírgula 5" is 3,5.
        (r"(?<=\d)\s+v[ií]rgula\s+(?=\d)", ","),
        (r"ponto\s+par[áa]grafo", "full stop new paragraph"),
        (r"ponto\s+e\s+v[ií]rgula", "semicolon"),
        (rf"ponto\s+de\s+{_PT_QUESTION}", "question mark"),
        (rf"ponto\s+de\s+{_PT_EXCLAIM}", "exclamation mark"),
        (r"retic[êe]ncias", "ellipsis"), (r"dois\s+pontos", "colon"),
        (r"ponto\s+final", "full stop"),
        (r"abre\s+par[êe]nteses?", "open parenthesis"),
        (r"fecha\s+par[êe]nteses?", "close parenthesis"),
        (r"nova\s+linha", "new line"), (r"novo\s+par[áa]grafo", "new paragraph"),
        (_PT_HYPHEN, "hyphen"), (r"v[ií]rgula", "comma"), (r"ponto", "full stop"),
    )),
    join_addresses=lambda text: _join(_RE_COM_BR.sub("com.br", text)),
)
