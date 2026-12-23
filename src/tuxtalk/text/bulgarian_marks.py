"""
Bulgarian voice commands for normalize (command language "bg"), a first
try, written without a Bulgarian speaker yet: the marks and line breaks,
read as the English words for them (said_marks); "тире" is the dash
between words, "дефис" the hyphen inside one. The cases where the word is
just a word are held as said: "една запетая", "три запетая пет" (a
decimal), "гледна точка", "точка на кипене", "в точка".
"""
import re

from tuxtalk.text.said_marks import (
    MarkWords,
    address_joiner,
    decimal_in_words,
    decimal_with_digits,
    not_a_decimal,
    phrases,
)

_BG_UNDERSCORE = r"долна\s+черта"
_BG_HYPHEN = r"дефис"
_BG_MARK = (r"запетая|точка(?:\s+и\s+запетая)?|двоеточие|многоточие|въпросителен\s+знак|"
            rf"удивителен\s+знак|{_BG_HYPHEN}|тире|нов\s+(?:ред|абзац)")
# Not "това" or "моя", which end many a sentence ("Направих това", "Книгата е моя").
_BG_DETERMINER = (r"една|един|едно|тази|този|всяка|всеки|никаква|никакъв|някаква|друга|"
                  r"моята|твоята|неговата|нейната|нашата|вашата|без|със|с")
# Before a mark word only after a determiner: "една последна точка".
_BG_ADJECTIVE = r"последна|първа|същата|основна|важна|слаба|начална|крайна"
_BG_NUMBER = (r"нула|едно|един|една|две|два|три|четири|пет|шест|седем|осем|девет|десет|"
              r"двадесет|тридесет|сто|хиляда")
_BG_OPEN, _BG_CLOSE = r"отвор(?:и|ете)", r"затвор(?:и|ете)"
# Every mark phrase "думата" can type as words, the opening and closing ones too.
_BG_LITERAL_MARK = (_BG_MARK + rf"|{_BG_UNDERSCORE}|(?:{_BG_OPEN}|{_BG_CLOSE})\s+"
                    r"(?:скоба(?:та)?|кавички(?:те)?)")
# "literal запетая" types the word, without "literal" (a Bulgarian engine
# may write "литерал"); "думата запетая" keeps "думата", part of what was
# said.
_RE_BULGARIAN_LITERAL = re.compile(rf"(?:\b(?:literal|литерал),?\s+|(\bдумата\s+))"
                                   rf"({_BG_LITERAL_MARK})\b", re.IGNORECASE)
_BULGARIAN_HOLD = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    rf"(\b{not_a_decimal('едно|един|една', r'запетая', _BG_NUMBER)}(?:{_BG_DETERMINER})\s+"
    rf"(?:(?:{_BG_ADJECTIVE})\s+)?)({_BG_MARK})\b",
    decimal_in_words(r"запетая", _BG_NUMBER),
    # "гледна точка" is a point of view, "в точка" spot on.
    r"(\b(?:гледна|в)\s+)(точка)\b",
    # A point of something: "точка на кипене", "точка по точка". Not "на"
    # before anything, which often starts the next sentence.
    r"()(точка)(?=\s+(?:на\s+(?:кипене|замръзване|топене|пречупване|опора|отчитане|"
    r"равновесие|достъп|пресичане|контакт)|по\s+точка)\b)",
    # "Няма да отида и точка": the end of an argument, a sentence ending on
    # "и" being no sentence.
    r"(\bи\s+)(точка)(?=[\s.!?,]*$)",
))
BULGARIAN = MarkWords(
    literal=_RE_BULGARIAN_LITERAL,
    hold=_BULGARIAN_HOLD,
    quotes=phrases(((rf"{_BG_OPEN}\s+кавички(?:те)?", "open quote"),
                    (rf"{_BG_CLOSE}\s+кавички(?:те)?", "close quote"))),
    to_english=phrases((
        decimal_with_digits(r"запетая"),
        (r"точка\s+и\s+запетая", "semicolon"),
        (r"въпросителен\s+знак", "question mark"),
        (r"удивителен\s+знак", "exclamation mark"),
        (r"многоточие", "ellipsis"), (r"двоеточие", "colon"),
        (rf"{_BG_OPEN}\s+скоба(?:та)?", "open parenthesis"),
        (rf"{_BG_CLOSE}\s+скоба(?:та)?", "close parenthesis"),
        (r"нов\s+ред", "new line"), (r"нов\s+абзац", "new paragraph"),
        (r"тире", "em dash"), (_BG_HYPHEN, "hyphen"),
        (r"запетая", "comma"), (r"точка", "full stop"),
    )),
    # "ivan кльомба abv точка bg": an address, not a full stop.
    join_addresses=address_joiner("(?:кльомба|маймунка)", "точка",
                                  {"-": rf"{_BG_HYPHEN}|тире", "_": _BG_UNDERSCORE},
                                  rf"{_BG_DETERMINER}|literal|литерал",
                                  r"com|bg|org|net|eu|io|info|dev"),
)
