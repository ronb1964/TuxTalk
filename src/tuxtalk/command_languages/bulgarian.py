"""Bulgarian voice commands, a first try no Bulgarian speaker has checked
yet: Discussions on GitHub take corrections. said_commands explains how a
phrase is written. A verb is said to a friend ("отвори"), never politely
("отворете"), which is how instructions for someone else are written.

Left out, as everyday sentences on their own: "поправи това", "пусни
музика", "спри музиката", "накрая", "следваща страница", "постави това",
and "отвори друг <app>" without "прозорец". "Пусни" plays
something or turns it on, so it starts no app.
"""
from tuxtalk.command_languages.said_commands import SaidCommands, numbers_to_99
from tuxtalk.text.bulgarian_marks import BULGARIAN as MARKS

_DELETE = "(изтрий|премахни|махни|отмени)"
_LAST = "(последните <n>|<n> последни)"
_WORDS, _LINES = "(дума|думи)", "(ред|реда|редове)"
_LETTERS = "(буква|букви|знак|знака|символ|символа)"
_SELECT = "(маркирай|избери|селектирай)"
_GO = "(отиди|иди)"
_TO_END, _TO_START = "(в|до|към) края", "(в|до|към) началото"
_OF_TEXT = "[ на (документа|текста|страницата)]"
_WINDOW = "(прозореца|този прозорец|прозорец)"
_MOVE = "(премести|мести|сложи)"
_DESKTOP = "(работен плот|работния плот)"
_NEXT, _PREVIOUS = "(следващ|следващия)", "(предишен|предишния|предния)"
_LEFT, _RIGHT = "(наляво|вляво|ляво)", "(надясно|вдясно|дясно)"
_TOP, _BOTTOM = "(горе|нагоре)", "(долу|надолу)"
_CLICK = "(клик|кликни|щракни)"
_AT = "[ (на|върху) [номер ]<n>| <n>]"
_CONTROLS = {"link": "(връзката|линка)", "tab": "раздела",
             "menu": "менюто"}

_CORNERS = {f"snap {top} {side}": (
                f"[{_MOVE} ]{_WINDOW} {vertical} {horizontal}",
                f"[{_MOVE} ]{_WINDOW} в {upper} {left} ъгъл")
            for top, vertical, upper in (("top", _TOP, "горния"), ("bottom", _BOTTOM, "долния"))
            for side, horizontal, left in (("left", _LEFT, "ляв"), ("right", _RIGHT, "десен"))}

_TARGET = "(това|всичко|текста|целия текст|този текст)"
_MAKE = f"(направи|напиши|превърни|промени)[ {_TARGET}| го]"
_TAKE_OUT = "(махни|премахни|изтрий)"
_MARK_NAMES = {
    "commas": "запетаите", "periods": "точките", "semicolons": "точките и запетая",
    "colons": "двоеточията", "question marks": "(въпросителните знаци|въпросителните)",
    "exclamation points": "(удивителните знаци|удивителните)", "quotes": "кавичките",
    "hyphens": "дефисите", "dashes": "тиретата", "parentheses": "(скобите|кръглите скоби)",
    "square brackets": "квадратните скоби", "apostrophes": "апострофите",
    "punctuation": "(пунктуацията|препинателните знаци)",
}
_COLOURS = {"red": "червено", "blue": "синьо", "green": "зелено", "yellow": "жълто",
            "orange": "оранжево", "purple": "лилаво", "black": "черно", "white": "бяло",
            "gray": "сиво", "pink": "розово", "brown": "кафяво"}

BULGARIAN = SaidCommands(
    lang="bg",
    please=("моля те", "моля ви", "моля", "ако обичаш"),
    numbers=numbers_to_99(
        {"един": 1, "една": 1, "едно": 1, "два": 2, "две": 2, "три": 3, "четири": 4, "пет": 5,
         "шест": 6, "седем": 7, "осем": 8, "девет": 9, "десет": 10, "единадесет": 11,
         "единайсет": 11, "дванадесет": 12, "дванайсет": 12, "тринадесет": 13, "тринайсет": 13,
         "четиринадесет": 14, "четиринайсет": 14, "петнадесет": 15, "петнайсет": 15,
         "шестнадесет": 16, "шестнайсет": 16, "седемнадесет": 17, "седемнайсет": 17,
         "осемнадесет": 18, "осемнайсет": 18, "деветнадесет": 19, "деветнайсет": 19},
        {"двадесет": 20, "двайсет": 20, "тридесет": 30, "трийсет": 30, "четиридесет": 40,
         "четирийсет": 40, "петдесет": 50, "шестдесет": 60, "шейсет": 60, "седемдесет": 70,
         "осемдесет": 80, "деветдесет": 90}, " и "),
    articles={"моя": "my", "моят": "my", "моята": "my", "моето": "my", "моите": "my",
              "твоя": "your", "твоята": "your"},
    apps={"браузър": "browser", "браузъра": "browser", "поща": "email", "пощата": "email",
          "имейл": "email", "имейла": "email", "електронната поща": "email", "файлове": "files",
          "файловете": "files", "файловия мениджър": "files", "файлов мениджър": "files",
          "текстов редактор": "text editor", "текстовия редактор": "text editor",
          "терминал": "terminal", "терминала": "terminal", "конзолата": "terminal",
          "калкулатор": "calculator", "калкулатора": "calculator", "файърфокс": "firefox",
          "файерфокс": "firefox", "хром": "google chrome", "гугъл хром": "google chrome",
          "хромиум": "chromium", "телеграм": "telegram", "стийм": "steam", "дискорд": "discord",
          "обс": "obs studio", "либреофис": "libreoffice", "либре офис": "libreoffice",
          "райтър": "libreoffice writer", "спотифай": "spotify", "гимп": "gimp",
          "тъндърбърд": "thunderbird", "зуум": "zoom", "скайп": "skype", "слак": "slack",
          "вайбър": "viber",
          "настройките": "настройки", "календара": "календар", "камерата": "камера",
          # One video, where the app has the same name as many.
          "видео": None, "видеото": None},
    marks=MARKS,
    literal=("literal", "литерал"),
    undo={
        "delete last word": (f"{_DELETE} последната дума",),
        "delete last {n} words": (f"{_DELETE} {_LAST} {_WORDS}",),
        "delete last sentence": (f"{_DELETE} последното изречение",),
        "delete last {n} sentences": (f"{_DELETE} {_LAST} (изречение|изречения)",),
        "delete last paragraph": (f"{_DELETE} последния абзац",),
        "delete last {n} paragraphs": (f"{_DELETE} {_LAST} (абзац|абзаца|абзаци)",),
        "delete everything": ("изтрий (всичко|целия текст)",),
    },
    select={
        "select that": (f"{_SELECT} (това|казаното|каквото казах)",),
        "select the last word": (f"{_SELECT} последната дума",),
        "select the last {n} words": (f"{_SELECT} {_LAST} {_WORDS}",),
        "select the last sentence": (f"{_SELECT} последното изречение",),
        "select the last {n} sentences": (f"{_SELECT} {_LAST} (изречение|изречения)",),
        "select the last paragraph": (f"{_SELECT} последния абзац",),
        "select the last {n} paragraphs": (f"{_SELECT} {_LAST} (абзац|абзаца|абзаци)",),
        "select all": (f"{_SELECT} (всичко|целия текст)",),
        "select the line": (f"{_SELECT} (реда|този ред)",),
        "select the next {n} words": (
            f"{_SELECT} следващата дума", f"{_SELECT} следващите <n> {_WORDS}"),
        "select the previous {n} words": (
            f"{_SELECT} (предишната|предната) дума",
            f"{_SELECT} (предишните|предните) <n> {_WORDS}"),
        "select the next {n} lines": (
            f"{_SELECT} следващия ред", f"{_SELECT} следващите <n> {_LINES}"),
        "select the previous {n} lines": (
            f"{_SELECT} (предишния|предния) ред",
            f"{_SELECT} (предишните|предните) <n> {_LINES}"),
        "select to the end of the line": (f"{_SELECT} до края на реда",),
        "select to the start of the line": (f"{_SELECT} до началото на реда",),
        "select to the end": (f"{_SELECT} до края{_OF_TEXT}",),
        "select to the start": (f"{_SELECT} до началото{_OF_TEXT}",),
        "go to the end of the line": (f"{_GO} {_TO_END} на реда",),
        "go to the start of the line": (f"{_GO} {_TO_START} на реда",),
        "go to the end": (f"{_GO} {_TO_END}{_OF_TEXT}",),
        "go to the start": (f"{_GO} {_TO_START}{_OF_TEXT}",),
        "go back {n} words": (f"назад с <n> {_WORDS}", f"<n> {_WORDS} назад",
                              "(предишна|предната|предишната) дума"),
        "go forward {n} words": (f"напред с <n> {_WORDS}", f"<n> {_WORDS} напред",
                                 "(следваща|следващата) дума"),
        "go back {n} letters": (f"назад с <n> {_LETTERS}", f"<n> {_LETTERS} назад"),
        "go forward {n} letters": (f"напред с <n> {_LETTERS}", f"<n> {_LETTERS} напред"),
        "go up {n} lines": (f"нагоре с <n> {_LINES}", f"<n> {_LINES} нагоре"),
        "go down {n} lines": (f"надолу с <n> {_LINES}", f"<n> {_LINES} надолу"),
        "unselect": ("(махни|премахни|отмени) (маркирането|селекцията|избора)", "размаркирай"),
    },
    actions={
        "new tab": ("нов раздел", "отвори (нов|още един|друг) раздел"),
        "reopen tab": ("отвори отново (раздела|затворения раздел)",
                       "(върни|възстанови) (раздела|затворения раздел)"),
        "close tab": ("затвори (раздела|този раздел)",),
        "next tab": (f"{_NEXT} раздел",),
        "previous tab": (f"{_PREVIOUS} раздел",),
        "go back a page": ("назад с една страница", "една страница назад"),
        "go forward a page": ("напред с една страница", "една страница напред"),
        "reload the page": ("(презареди|обнови|опресни) страницата",),
        "page up": ("страница нагоре",),
        "page down": ("страница надолу",),
        "go to the top": (f"{_GO} най (горе|отгоре)", f"{_GO} {_TO_START}{_OF_TEXT}"),
        "go to the bottom": (f"{_GO} най (долу|отдолу)", f"{_GO} {_TO_END}{_OF_TEXT}"),
        "scroll down {n}": ("(превърти|скролни)[ страницата] надолу[ с <n>| <n>]",),
        "scroll up {n}": ("(превърти|скролни)[ страницата] нагоре[ с <n>| <n>]",),
        "find on page": ("(търси|потърси|намери) в (страницата|тази страница)",),
        "save the file": ("(запази|запиши|съхрани) (файла|документа)",),
        "select all": (f"{_SELECT} всичко",),
        "copy the selection": ("копирай (маркираното|избраното|селекцията|маркирания текст)",),
        "paste it": ("(постави|вмъкни) (копираното|от клипборда)",),
        "press escape": ("натисни [клавиша ](escape|esc|ескейп)",),
        "move window to desktop {n}": (f"[{_MOVE} ]{_WINDOW} на {_DESKTOP} [номер ]<n>",),
        "move window to the next desktop": (f"{_MOVE} {_WINDOW} на {_NEXT} работен плот",),
        "move window to the previous desktop": (
            f"{_MOVE} {_WINDOW} на {_PREVIOUS} работен плот",),
        "move window to the other screen": (
            f"[{_MOVE} ]{_WINDOW} на другия (екран|монитор)",),
        **_CORNERS,
        "snap left": (f"[{_MOVE} ]{_WINDOW} {_LEFT}",),
        "snap right": (f"[{_MOVE} ]{_WINDOW} {_RIGHT}",),
        "snap top": (f"[{_MOVE} ]{_WINDOW} {_TOP}",),
        "snap bottom": (f"[{_MOVE} ]{_WINDOW} {_BOTTOM}",),
        "center window": (f"центрирай {_WINDOW}", f"[{_MOVE} ]{_WINDOW} в центъра"),
        "minimize window": (f"(минимизирай|смали) {_WINDOW}",),
        "maximize window": (f"(максимизирай|увеличи|уголеми) {_WINDOW}",),
        "restore window": (f"възстанови {_WINDOW}",),
        "close window": (f"затвори {_WINDOW}",),
        "show desktop": (f"покажи {_DESKTOP}",),
        "show all windows": ("покажи всички прозорци",),
        "next desktop": (f"[{_GO} на ]{_NEXT} работен плот",),
        "previous desktop": (f"[{_GO} на ]{_PREVIOUS} работен плот",),
        "switch to desktop {n}": (
            f"({_GO}|премини|превключи) (на|към) {_DESKTOP} [номер ]<n>",),
        "volume up {n}": ("(усили|увеличи) (звука|силата на звука)[ с <n>| <n>]",),
        "volume down {n}": ("(намали|понижи) (звука|силата на звука)[ с <n>| <n>]",),
        "mute the sound": ("(изключи|спри|заглуши) звука",),
        "unmute the sound": ("(включи|пусни|върни) звука",),
        "pause music": ("(сложи|постави) музиката на пауза", "паузирай музиката"),
        "play music": ("(продължи|възобнови) музиката",),
        "next track": ("(следваща|следващата) песен",),
        "previous track": ("(предишна|предишната|предната) песен",),
        "lock the screen": ("заключи (екрана|компютъра)",),
        "screenshot this window": (
            "[направи ](екранна снимка|скрийншот) на (прозореца|този прозорец)",),
        "take a screenshot": ("направи (екранна снимка|скрийншот|снимка на екрана)",),
        "what can i say": ("какво мога да кажа",),
        "show voice commands": ("покажи (командите|гласовите команди|гласови команди)",),
        "mouse grid": ("(решетка|решетката) (на|за) мишката", "покажи решетката"),
        "close grid": ("(затвори|скрий|махни) решетката",),
        "cancel": ("отказ", "отмени", "откажи"),
        "show numbers": ("покажи (номерата|числата)",),
        "hide numbers": ("(скрий|махни) (номерата|числата)",),
        "move here": (f"[{_MOVE} ](мишката|курсора) тук",),
        "move {n}": (f"({_GO}|{_MOVE}) на <n>",),
        "left click {n}": (f"ляв клик{_AT}", f"{_CLICK} с левия бутон{_AT}"),
        "right click {n}": (f"десен клик{_AT}", f"{_CLICK} с десния бутон{_AT}"),
        "middle click {n}": (f"среден клик{_AT}", f"{_CLICK} със средния бутон{_AT}"),
        "double click {n}": (f"двоен клик{_AT}", f"{_CLICK} два пъти{_AT}"),
        "click {n}": (f"{_CLICK}{_AT}",),
        "click {name} button": (f"({_CLICK} (на|върху)|натисни) бутона <name>",),
        **{f"click {{name}} {kind}": (f"{_CLICK} (на|върху) {said} <name>",)
           for kind, said in _CONTROLS.items()},
        "click {name}": (f"{_CLICK} (на|върху) <name>",),
        "{n}": ("[номер ]<n>",),
        "left {n}": (f"{_LEFT}[ с <n>| <n>]",),
        "right {n}": (f"{_RIGHT}[ с <n>| <n>]",),
        "up {n}": (f"{_TOP}[ с <n>| <n>]",),
        "down {n}": (f"{_BOTTOM}[ с <n>| <n>]",),
        "open another {app}": ("отвори (друг|още един|нов) прозорец [на ]<app>",),
        "close all {app}": ("затвори всички прозорци [на ]<app>",),
        "open {app}": ("отвори <app>",),
        "start {app}": ("стартирай <app>",),
        "switch to {app}": ("(превключи|премини) (на|към) <app>",),
        "close {app}": ("затвори <app>",),
        "minimize {app}": ("(минимизирай|смали) <app>",),
        "maximize {app}": ("(максимизирай|увеличи|уголеми) <app>",),
        "restore {app}": ("възстанови <app>",),
    },
    edits={
        "make this all caps": (f"[{_MAKE} |{_TARGET} ][с ](главни|големи) букви",),
        "make this lower case": (f"[{_MAKE} |{_TARGET} ][с ](малки|дребни) букви",),
        "make this title case": (
            "[(направи|напиши) ]всяка дума с (главна|голяма)[ буква]",),
        **{f"remove the {english}": (f"{_TAKE_OUT} {said}",)
           for english, said in _MARK_NAMES.items()},
        "remove the bullets": (f"{_TAKE_OUT} (маркерите|точките на списъка|номерацията)",),
        "make this a numbered list": (
            f"[{_MAKE} ][в |на |като ]номериран списък", f"номерирай {_TARGET}"),
        "make this a bulleted list": (
            f"[{_MAKE} ][в |на |като ](списък|списък с маркери|списък с точки)",),
        "indent this": ("(добави|увеличи) (отстъп|отстъпа)",),
        "unindent this": ("(махни|премахни|намали) (отстъпа|отстъп)",),
        "delete this": (f"(махни|премахни|изтрий) {_TARGET}",
                        "изтрий (селекцията|маркираното|избраното|маркирания текст)"),
        "make this bold and italic": (
            f"[{_MAKE} ][с ](удебелен и курсив|удебелено и курсив|получер и курсив"
            "|курсив и удебелено|курсив и получер)",),
        "make this bold": (f"[{_MAKE} ][с ](удебелено|удебелен|удебелен шрифт|получер"
                           "|получер шрифт)", f"удебели {_TARGET}"),
        "make this italic": (f"[{_MAKE} ][с |в ]курсив",),
        "underline this": (f"подчертай {_TARGET}",),
        **{f"make this {english}": (f"[{_MAKE} ][в ]{said}",)
           for english, said in _COLOURS.items()},
        "make this bigger": ("(увеличи|уголеми) (шрифта|буквите)",
                             "направи (шрифта по голям|буквите по големи)"),
        "make this smaller": ("(намали|смали) (шрифта|буквите)",
                              "направи (шрифта по малък|буквите по малки)"),
        "change the font": ("(смени|промени) (шрифта|размера на шрифта|цвета на текста"
                            "|цвета на шрифта|цвета на буквите)",),
        "center this": (f"центрирай {_TARGET}",),
        "make this strikethrough": (f"зачеркни {_TARGET}", f"[{_MAKE} ]зачеркнато"),
    },
    remove_word=(f"{_TAKE_OUT} (думата|думите|фразата|израза) <name>",),
    fix_word=("поправи (думата|тази дума|последната дума)",),
    remember=("запомни (това|тази дума|тези думи)",),
    edit_that=("редактирай това",),
    edit_verbs="""направи напиши пренапиши промени смени замени добави махни премахни изтрий скъси
        съкрати удължи разшири преведи поправи коригирай преформулирай обобщи резюмирай опрости
        подреди сортирай раздели обедини съедини превърни подобри номерирай подчертай центрирай
        увеличи намали удебели""",
    can_you="можеш можете",
    and_word="и",
    then_words="после|след това|също",
    relayout=r"спис\w*|номерира\w*|обедин\w*|съедин\w*|един ред|абзац\w*|скъси\w*|съкрат\w*"
             r"|по-?\s?кратк\w*|по-?\s?къс\w*|резюм\w*|обобщ\w*|писмо\w*|имейл|e ?-?mail"
             r"|раздели\w*|изречения\w*|сортира\w*|подреди\w*|азбуч\w*|стихотворение|таблица"
             r"|план\w*",
    go_to=("(отиди|иди|влез) (на|в)", "отвори"),
    dot="точка",
    slash="(?:наклонена черта|слаш)",
    web_search=("(търси|потърси) в (мрежата|интернет)", "уеб търсене"),
    not_searched="на|но|и",
    listed={
        "delete last word": ("изтрий последната дума", "махни последната дума"),
        "delete last sentence": ("изтрий последното изречение",),
        "delete last paragraph": ("изтрий последния абзац",),
        "delete last 3 words": ("изтрий последните три думи",),
        "delete everything": ("изтрий всичко",),
        "fix that word": ("поправи думата", "поправи тази дума"),
        "remember that": ("запомни това", "запомни тази дума"),
        "make this more formal": ("направи го по-официално", "поправи граматиката",
                                  "направи го по-приятелско"),
        "make this all caps": ("всичко с главни букви", "всичко с малки букви",
                               "всяка дума с главна буква", "добави отстъп", "махни отстъпа"),
        "make this a bulleted list": ("направи списък с маркери", "направи номериран списък"),
        "remove the commas": ("махни запетаите", "махни думата тест", "махни маркерите",
                              "изтрий това"),
        "make this bold": ("направи го удебелено", "направи го курсив", "подчертай това"),
        "edit that, make it shorter": ("редактирай това, направи го по-кратко",),
        "select that": ("маркирай това", "маркирай последното изречение",
                        "маркирай последните три думи", "маркирай последния абзац"),
        "select all": ("маркирай всичко", "маркирай реда", "маркирай следващата дума",
                       "маркирай предишните две думи"),
        "select to the end of the line": (
            "маркирай до края на реда", "маркирай до началото на реда", "маркирай до края",
            "маркирай до началото"),
        "go to the end of the line": ("отиди в края на реда", "отиди в началото на реда",
                                      "отиди в края", "отиди в началото"),
        "go back 3 words": ("назад с три думи", "напред с една дума", "следваща дума",
                            "предишна дума", "назад с две букви", "нагоре с два реда",
                            "надолу с един ред"),
        "unselect": ("махни маркирането",),
        "open Firefox": ("отвори Firefox", "стартирай Firefox"),
        "open another Firefox": ("отвори друг прозорец на Firefox",),
        "open Firefox Flatpak": ("отвори Firefox Flatpak", "отвори Firefox Snap"),
        "open the browser": ("отвори браузъра", "отвори пощата", "отвори файловете",
                             "отвори текстовия редактор", "отвори терминала"),
        "switch to Firefox": ("премини към Firefox", "превключи на Firefox"),
        "close Firefox": ("затвори Firefox", "затвори всички прозорци на Firefox"),
        "minimize Firefox": ("минимизирай Firefox", "максимизирай Firefox",
                             "възстанови Firefox"),
        "close window": ("затвори прозореца",),
        "minimize window": ("минимизирай прозореца", "максимизирай прозореца",
                            "възстанови прозореца"),
        "snap left": ("прозореца наляво", "прозореца надясно", "прозореца нагоре",
                      "прозореца надолу"),
        "snap top left": ("прозореца горе вляво", "прозореца долу вдясно"),
        "center window": ("центрирай прозореца",),
        "move window to the other screen": ("прозореца на другия екран",),
        "click Save": ("кликни върху Запази", "натисни бутона Отвори"),
        "show numbers": ("покажи номерата",),
        "two": ("две", "кликни върху две"),
        "hide numbers": ("скрий номерата",),
        "mouse grid": ("решетка на мишката", "покажи решетката"),
        "five": ("пет", "номер пет"),
        "click": ("клик", "двоен клик", "десен клик", "среден клик"),
        "click five": ("клик върху пет", "десен клик върху три"),
        "move here": ("мишката тук", "отиди на пет"),
        "left": ("наляво", "надясно с три", "нагоре", "надолу с две"),
        "cancel": ("отказ", "затвори решетката"),
        "left click": ("ляв клик", "десен клик", "двоен клик", "среден клик"),
        "show desktop": ("покажи работния плот",),
        "show all windows": ("покажи всички прозорци",),
        "next desktop": ("следващ работен плот", "предишен работен плот",
                         "отиди на работен плот две"),
        "move window to desktop two": (
            "прозореца на работен плот две", "премести прозореца на следващия работен плот",
            "премести прозореца на предишния работен плот"),
        "new tab": ("нов раздел", "затвори раздела", "следващ раздел", "предишен раздел",
                    "отвори отново раздела"),
        "go back a page": ("назад с една страница", "напред с една страница",
                           "презареди страницата"),
        "page up": ("страница нагоре", "страница надолу", "отиди най-горе", "отиди най-долу"),
        "scroll down": ("превърти надолу", "превърти нагоре", "превърти надолу с пет"),
        "find on page": ("търси в страницата",),
        "save the file": ("запази файла", "маркирай всичко", "копирай маркираното",
                          "постави копираното", "натисни esc"),
        "go to youtube dot com": ("отиди на youtube точка com",),
        "web search cheap tires": ("търси в интернет евтини гуми",),
        "volume up": ("усили звука", "намали звука", "усили звука с три"),
        "mute sound": ("изключи звука", "включи звука"),
        "pause music": ("сложи музиката на пауза", "продължи музиката"),
        "next track": ("следваща песен", "предишна песен"),
        "lock screen": ("заключи екрана",),
        "take a screenshot": ("направи екранна снимка", "направи скрийншот"),
        "take a screenshot of this window": ("направи екранна снимка на прозореца",),
        "what can I say": ("какво мога да кажа?", "покажи гласовите команди"),
    },
)
