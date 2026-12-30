"""Voice commands in Bulgarian: the app a name opens on a Bulgarian desktop,
and the everyday sentences that stay text."""
import pytest
from language_checks import DEFAULTS, app_for, english_for, is_typed, menu

from tuxtalk.commands import command_phrases, voice_edit_rules
from tuxtalk.command_languages.bulgarian import BULGARIAN

MENU = menu(Files="Файлове", Settings="Настройки", Calculator="Калкулатор", Calendar="Календар",
            Text_Editor="Текстов редактор", Terminal="Терминал", Camera="Камера", Maps="Карти",
            Clocks="Часовници", Contacts="Контакти", Music="Музика", Videos="Видео",
            Photos="Снимки", Mail="Поща", System_Settings="Системни настройки",
            Online_Accounts="Онлайн акаунти", Save_Session="Запазване на сесията",
            Recent="Последни файлове", Windows="Поведение на прозорците", Help="Помощ",
            Screen="Заключване на екрана", Volume="Сила на звука", Trash="Кошче", Doors="Врати",
            Network_Connections="Мрежови връзки")


@pytest.mark.parametrize("said, app", [
    ("Отвори Firefox.", "Firefox"), ("Отвори Chrome, моля.", "Google Chrome"),
    ("Отвори VS Code", "Visual Studio Code"), ("Отвори калкулатора.", "Calculator"),
    ("Отвори настройки.", "Settings"), ("Отвори браузъра.", "Firefox"),
    ("Отвори файърфокс.", "Firefox"), ("Стартирай хром.", "Google Chrome"),
    ("Отвори моята поща.", "Mail"), ("Отвори файловете.", "Files"),
    ("Отвори файловия мениджър.", "Files"), ("Отвори текстовия редактор.", "Text Editor"),
    ("Отвори терминала.", "Konsole"), ("Отвори друг прозорец на Firefox.", "Firefox"),
    ("Стартирай Steam", "Steam"), ("Отвори нов прозорец на Chrome.", "Google Chrome"),
    ("Затвори Firefox.", "Firefox"), ("Затвори хром.", "Google Chrome"),
    ("Премини към Discord.", "Discord"), ("Превключи на Firefox.", "Firefox"),
    ("Минимизирай калкулатора.", "Calculator"),
    ("Затвори всички прозорци на Firefox.", "Firefox"),
    ("Отвори настройките.", "Settings"),
])
def test_a_name_finds_its_app_on_a_bulgarian_desktop(said, app):
    assert app_for(said, "bg", MENU, DEFAULTS) == app


@pytest.mark.parametrize("sentence", [
    "Отвори вратата.", "Отвори файла.", "Отвори файл.", "Отвори документа.", "Отвори очи.",
    "Отвори прозореца, задушно е.", "Отвори го пак.", "Отвори друга бутилка.", "Отвори утре.",
    "Отвори ми сметка.", "Отворете вратата.", "Затвори вратата.", "Затвори очи.",
    "Затвори файла.", "Затвори всичко.", "Затвори си устата.", "Затворете прозореца.",
    "Пусни котката.", "Пусни ме.", "Стартирай процеса.", "Премини към друга тема.",
    "Премини на другата страна.", "Отиди в магазина.", "Отиди вкъщи.", "Иди си.",
    "Смали порцията.", "Увеличи заплатата.", "Възстанови реда.", "Назад.", "Напред.",
    "Махни се.", "Махни чинията.", "Изтрий последния ред.", "Изтрий всичко, което казах.",
    "Махни думата от заглавието.", "Избери един вариант.", "Избери цвят.", "Поправи това.",
    "Поправи колата.", "Пусни музика.", "Спри музиката.", "Изключи лампата.",
    "Включи телевизора.", "Пауза.", "Нататък.", "Накрая.", "Пет.", "Наляво.", "Нагоре.",
    "Отказ.", "Клик.", "Кликни.", "Всичко с главни букви.", "Направи списък.", "Запази тайна.",
    "Копирай.", "Постави.", "Следваща страница.", "Покажи резултата.", "Скрий цената.",
    "Заключи вратата.", "Запомни датата.", "Направи снимка.", "Изтрий всичко?",
    "„Изтрий всичко“", "Затвори прозореца?", "Търси в интернет на Иван сайта.",
    "Отиди на Рим. Не.", "Потърси в интернет. После ми кажи.",
    "Снимка на прозореца.", "Промени това, утре ще е късно.",
    "Потърси в интернет, но не казвай на никого.", "Изтрий всичко?!",
    "Отвори два файла.", "Отвори други връзки.", "Отвори тези файлове.", "Затвори тези файлове.",
    "Затвори два файла.", "Затвори връзки.", "Отвори 2 файлове.", "Отвори видео.",
    "Стартирай видео.", "Затвори видеото.", "Търси в интернет тайния доклад?",
    "Търси в интернет,  но не сега.", "Отиди на село. бг.", "Покажи командите?",
    "„Какво мога да кажа“",
])
def test_an_everyday_sentence_is_typed(sentence):
    assert is_typed(sentence, "bg", MENU, DEFAULTS)


@pytest.mark.parametrize("said, command", [
    ("Моля те, отвори нов раздел.", "new tab"),
    ("Махни кръглите скоби.", "remove the parentheses"),
    ("Премести прозореца на следващия работен плот.", "move window to the next desktop"),
    ("Списък с маркери.", "make this a bulleted list"),
    ("Махни маркерите.", "remove the bullets"),
    ("Отвори отново затворения раздел.", "reopen tab"),
     ("Направи буквите по-голям.", None),
])
def test_a_natural_way_to_say_it_works_and_a_wrong_ending_does_not(said, command):
    assert english_for(said, "bg") == command


@pytest.mark.parametrize("said, url", [
    ("Отиди на youtube точка com.", "https://youtube.com"),
    ("Отвори reddit точка com наклонена черта r наклонена черта linux",
     "https://reddit.com/r/linux"),
    ("Влез в https://example.com/ResetToken", "https://example.com/ResetToken"),
    ("Отиди на abv.bg, моля", "https://abv.bg"),
])
def test_an_address_is_opened(said, url):
    assert command_phrases.parse(said, navigation=True, actions=True, lang="bg") == (
        command_phrases.AddressRequest(url))


def test_a_web_search_keeps_the_words_as_said():
    assert BULGARIAN.action_command("Търси в интернет: Хотели в Банско.") == (
        "web search Хотели в Банско")


@pytest.mark.parametrize("said, command", [
    ("изтрий последните двадесет и една думи", "delete last 21 words"),
    ("изтрий последните 5 думи", "delete last 5 words"),
    ("изтрий последните дванайсет думи", "delete last 12 words"),
])
def test_a_number_is_read_in_words_or_figures(said, command):
    assert BULGARIAN.undo_command(said) == command


@pytest.mark.parametrize("instruction, steps", [
    ("махни запетаите и направи го по-кратко", ["махни запетаите", "направи го по-кратко"]),
    ("преведи на английски, после скъси", ["преведи на английски", "скъси"]),
])
def test_two_changes_are_made_one_after_the_other(instruction, steps):
    assert voice_edit_rules.split_steps(instruction, "bg") == steps


@pytest.mark.parametrize("said, instruction", [
    ("Редактирай това, направи го по-кратко.", "направи го по-кратко."),
    ("Редактирай това", ""),
    ("редактирай това преведи на английски", "преведи на английски"),
    ("Промени това на втора страница.", None), ("Редактирай документа.", None),
])
def test_edit_that_is_told_from_a_sentence(said, instruction):
    assert voice_edit_rules.spoken_edit(said, "bg") == instruction


@pytest.mark.parametrize("instruction, formatting", [
    ("направи го червено", "cant_format"), ("увеличи шрифта", "cant_format"),
    ("центрирай текста", "cant_format"), ("направи го удебелен и курсив", ["bold", "italic"]),
    ("направи го по-ясно", None),
])
def test_how_the_text_looks_is_told_from_its_words(instruction, formatting):
    assert voice_edit_rules.formatting(instruction, "bg") == formatting


def test_a_shorter_text_may_change_its_lines():
    assert not voice_edit_rules.keeps_lines("направи го по-кратко", "bg")
    assert not voice_edit_rules.keeps_lines("скъси", "bg")
    assert voice_edit_rules.keeps_lines("поправи граматиката", "bg")
