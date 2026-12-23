"""
Russian voice commands for normalize (command language "ru"), a first try,
written without a Russian speaker yet: the marks and line breaks, read as
the English words for them (said_marks); "тире" is the dash between words,
"дефис" the hyphen inside one. Russian's cases keep the everyday точка and
запятая apart already ("поставь точку"); held as said are "эта запятая",
"три запятая пять" (a decimal), "точка зрения", "точка доступа", and "и
точка" closing an argument. A mark that doesn't change its ending
("поставить двоеточие", "тире") is a mark, as is "точка" after an adjective
the holds don't know ("торговая точка").
"""
import re

from tuxtalk.text.said_marks import MarkWords, address_joiner, not_after, phrases

_RU_UNDERSCORE = r"(?:нижнее\s+)?подч[её]ркивание"
_RU_HYPHEN = r"дефис"
_RU_MARK = (r"запятая|точка(?:\s+с\s+запятой)?|двоеточие|многоточие|вопросительный\s+знак|"
            rf"восклицательный\s+знак|{_RU_HYPHEN}|тире|новая\s+строка|с\s+новой\s+строки|"
            r"новый\s+абзац")
# Not "это", "один" or "моя", which end many a sentence ("Я сделал это",
# "Я остался один", "Книга моя").
_RU_DETERMINER = r"эта|этот|каждая|каждый|каждое|никакая|никакой|какая|какой|любая|любой"
# Before a mark word only after a determiner: "эта последняя точка".
_RU_ADJECTIVE = r"последняя|первая|важная|главная|слабая|нужная|лишняя"
_RU_NUMBER = (r"ноль|нуль|один|одна|два|две|три|четыре|пять|шесть|семь|восемь|девять|десять|"
              r"двадцать|тридцать|сорок|пятьдесят|сто|тысяча")
_RU_OPEN, _RU_CLOSE = r"откр(?:ыть|ой|ойте)", r"закр(?:ыть|ой|ойте)"
# Every mark phrase "слово" can type as words, the opening and closing ones too.
_RU_LITERAL_MARK = (_RU_MARK + rf"|{_RU_UNDERSCORE}|(?:{_RU_OPEN}|{_RU_CLOSE})\s+"
                    r"(?:скобку|кавычки)|(?:открывающая|закрывающая)\s+скобка")
# "literal запятая" types the word, without "literal" (a Russian engine may
# write "литерал"); "слово запятая" keeps "слово", part of what was said.
# After a word that makes it everyday ("одно слово", "на слово") the mark
# stays a mark.
SLOVO = not_after("одно|это|то|последнее|первое|каждое|новое|другое|своё|свое|моё|мое|"
                   "твоё|твое|честное|ключевое|любое|лишнее|на|в|за|про|через") + r"\bслово"
_RE_RUSSIAN_LITERAL = re.compile(rf"(?:\b(?:literal|литерал),?\s+|({SLOVO}\s+))"
                                 rf"({_RU_LITERAL_MARK})\b", re.IGNORECASE)
_RUSSIAN_HOLD = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    rf"(\b(?:{_RU_DETERMINER})\s+(?:(?:{_RU_ADJECTIVE})\s+)?)({_RU_MARK})\b",
    # A decimal said in words: "три запятая пять"; a whole number word
    # after it, and not in a chain ("один запятая два запятая три"), a list.
    rf"(?<!\bзапятая\s)(\b(?:{_RU_NUMBER})\s+)(запятая)"
    rf"(?=\s+(?:{_RU_NUMBER}|\d+)\b(?!\s+запятая\s+(?:{_RU_NUMBER}|\d+)\b))",
    # A point of something: "точка зрения", "точка доступа"; "точка в точку".
    r"()(точка)(?=\s+(?:зрения|доступа|отсч[её]та|опоры|кипения|замерзания|плавления|росы|"
    r"продаж|невозврата|роста|входа|выхода|сборки|восстановления|пересечения|равновесия|"
    r"в\s+точку)\b)",
    # "Я не пойду, и точка": the end of an argument, a sentence ending on
    # "и" being no sentence.
    r"(\bи\s+)(точка)(?=[\s.!?,]*$)",
    r"()(новая\s+строка|новый\s+абзац)(?=\s+(?:кода|текста|таблицы|меню|программы|файла)\b)",
))
RUSSIAN = MarkWords(
    literal=_RE_RUSSIAN_LITERAL,
    hold=_RUSSIAN_HOLD,
    quotes=phrases(((rf"{_RU_OPEN}\s+кавычки", "open quote"),
                    (rf"{_RU_CLOSE}\s+кавычки", "close quote"))),
    to_english=phrases((
        # A decimal said with digits: "3 запятая 5" is 3,5.
        (r"(?<=\d)\s+запятая\s+(?=\d)", ","),
        (r"точка\s+с\s+запятой", "semicolon"),
        (r"вопросительный\s+знак", "question mark"),
        (r"восклицательный\s+знак", "exclamation mark"),
        (r"многоточие", "ellipsis"), (r"двоеточие", "colon"),
        (rf"{_RU_OPEN}\s+скобку|открывающая\s+скобка", "open parenthesis"),
        (rf"{_RU_CLOSE}\s+скобку|закрывающая\s+скобка", "close parenthesis"),
        (r"новая\s+строка|с\s+новой\s+строки", "new line"), (r"новый\s+абзац", "new paragraph"),
        (r"тире", "em dash"), (_RU_HYPHEN, "hyphen"),
        (r"запятая", "comma"), (r"точка", "full stop"),
    )),
    # "ivan собака mail точка ru": an address, not a full stop.
    join_addresses=address_joiner("(?:собака|собачка)", "точка",
                                  {"-": rf"{_RU_HYPHEN}|тире", "_": _RU_UNDERSCORE},
                                  rf"{_RU_DETERMINER}|literal|литерал",
                                  r"com|ru|org|net|io|info|dev"),
)
