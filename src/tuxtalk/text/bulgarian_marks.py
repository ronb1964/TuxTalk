"""
Bulgarian voice commands for normalize (command language "bg"), a first
try, written without a Bulgarian speaker yet: the marks and line breaks,
read as the English words for them (said_marks); "тире" is the dash
between words, "дефис" the hyphen inside one. The cases where the word is
just a word are held as said: "една запетая", "три запетая пет" (a
decimal), "гледна точка", "точка на кипене", "в точка".
"""
import re

from tuxtalk.text.said_marks import MarkWords, address_joiner, phrases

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
    # "едно запетая две" is a number, left to the decimal rule below.
    rf"(\b(?!(?:едно|един|една)\s+запетая\s+(?:{_BG_NUMBER}|\d+)\b)(?:{_BG_DETERMINER})\s+"
    rf"(?:(?:{_BG_ADJECTIVE})\s+)?)({_BG_MARK})\b",
    # A decimal said in words: "три запетая пет"; a whole number word after
    # it, and not in a chain ("едно запетая две запетая три"), a list.
    rf"(?<!\bзапетая\s)(\b(?:{_BG_NUMBER})\s+)(запетая)"
    rf"(?=\s+(?:{_BG_NUMBER}|\d+)\b(?!\s+запетая\s+(?:{_BG_NUMBER}|\d+)\b))",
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
        # A decimal said with digits: "3 запетая 5" is 3,5.
        (r"(?<=\d)\s+запетая\s+(?=\d)", ","),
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
