"""Voice commands in Russian: the app a name opens on a Russian desktop, and
the everyday sentences that stay text."""
import pytest
from language_checks import DEFAULTS, app_for, english_for, is_typed, menu

from tuxtalk.commands import command_phrases, voice_edit_rules
from tuxtalk.command_languages.russian import RUSSIAN

MENU = menu(Files="Файлы", Settings="Настройки", Calculator="Калькулятор", Calendar="Календарь",
            Text_Editor="Текстовый редактор", Terminal="Терминал", Camera="Камера", Maps="Карты",
            Clocks="Часы", Contacts="Контакты", Music="Музыка", Videos="Видео", Photos="Фотографии",
            Mail="Почта", System_Settings="Параметры системы", Online_Accounts="Учётные записи",
            Save_Session="Сохранить сеанс Plasma", Recent="Последние файлы",
            Windows="Поведение окон", Help="Справка", Screen="Блокировка экрана",
            Volume="Громкость", Trash="Корзина", Doors="Двери",
            Network_Connections="Сетевые соединения")


@pytest.mark.parametrize("said, app", [
    ("Открой Firefox.", "Firefox"), ("Открой Chrome, пожалуйста.", "Google Chrome"),
    ("Открыть VS Code", "Visual Studio Code"), ("Открой калькулятор.", "Calculator"),
    ("Открой настройки.", "Settings"), ("Открой браузер.", "Firefox"),
    ("Открой файрфокс.", "Firefox"), ("Запусти хром.", "Google Chrome"),
    ("Открой мою почту.", "Mail"), ("Открой файлы.", "Files"),
    ("Открой файловый менеджер.", "Files"), ("Открой текстовый редактор.", "Text Editor"),
    ("Открой терминал.", "Konsole"), ("Открой ещё одно окно Firefox.", "Firefox"),
    ("Запусти Стим", "Steam"), ("Открой новое окно Chrome.", "Google Chrome"),
    ("Закрой Firefox.", "Firefox"), ("Закрой хром.", "Google Chrome"),
    ("Переключись на Discord.", "Discord"), ("Перейди в Firefox.", "Firefox"),
    ("Сверни калькулятор.", "Calculator"), ("Закрой все окна Firefox.", "Firefox"),
    ("Открой новое окно Файрфокса.", "Firefox"), ("Закрой все окна Хрома.", "Google Chrome"),
])
def test_a_name_finds_its_app_on_a_russian_desktop(said, app):
    assert app_for(said, "ru", MENU, DEFAULTS) == app


@pytest.mark.parametrize("sentence", [
    "Открой дверь.", "Открой файл.", "Открой документ.", "Открыть файл.", "Открой глаза.",
    "Открой окно, душно.", "Открой это ещё раз.", "Открой другую бутылку.", "Открой завтра.",
    "Открой мне счёт.", "Откройте дверь.", "Закрой дверь.", "Закрой глаза.", "Закрой рот.",
    "Закрой файл.", "Закрой всё.", "Закрой счёт.", "Закройте окно.", "Запусти процесс.",
    "Запусти его снова.", "Переключись на другую тему.", "Перейди на завтра.",
    "Перейди через дорогу.", "Перейди к делу.", "Иди домой.", "Иди в магазин.", "Иди сюда.",
    "Сверни налево.", "Сверни ковёр.", "Разверни карту на столе.", "Восстанови справедливость.",
    "Назад.", "Вперёд.", "Убери со стола.", "Убери в комнате.", "Удали последнюю строку.",
    "Удали всё, что я сказал.", "Убери слово из названия.", "Выбери один вариант.",
    "Выдели время.", "Выдели главное.", "Исправь это.", "Включи музыку.", "Останови музыку.",
    "Выключи свет.", "Включи телевизор.", "Сделай громче.", "Пауза.", "Дальше.", "В конце.",
    "Пять.", "Влево.", "Вверх.", "Отмена.", "Клик.", "Нажми.", "Всё заглавными буквами.",
    "Сделай список.", "Сохрани секрет.", "Скопируй.", "Вставь.", "Следующая страница.",
    "Покажи результат.", "Скрой цену.", "Заблокируй этого пользователя.",
    "Запомни дату.", "Сделай снимок.", "Удалить всё?", "«Удалить всё»", "Закрыть окно?",
    "Поищи в интернете. Потом расскажи.", "Перейди на Рим. Нет.",
    "Вставь это.", "Нажми на тормоз.", "Снимок окна.", "Измени это, пока не поздно.",
    "Найди в интернете, но никому не говори.", "Удали всё? Пожалуйста.",
    "Открой два файла.", "Открой другие соединения.", "Открой эти файлы.", "Закрой эти файлы.",
    "Закрой два файла.", "Закрой соединения.", "Открой 2 файлы.", "Открой видео.", "Запусти видео.",
    "Закрой видео.", "Открой карты.", "Закрой часы.", "Что мне сказать?", "Что можно сказать?",
    "Найди в интернете секретный отчёт?", "Найди в интернете,  но не сейчас.",
    "Перейди на дачу. ру.", "Покажи команды?", "«Что я могу сказать»",
])
def test_an_everyday_sentence_is_typed(sentence):
    assert is_typed(sentence, "ru", MENU, DEFAULTS)


@pytest.mark.parametrize("said, command", [
    ("Выдели два следующих слова.", "select the next 2 words"),
    ("Выдели две следующие строки.", "select the next 2 lines"),
    ("На букву назад.", "go back letters"), ("На строку вниз.", "go down lines"),
    ("Перейди на второй рабочий стол.", "switch to desktop 2"),
    ("Перемести окно на второй рабочий стол.", "move window to desktop 2"),
    ("Кликни на Сохранить.", "click сохранить"),
    ("Убери всю пунктуацию.", "remove the punctuation"),
    ("Сделай это в виде списка.", "make this a bulleted list"), ("Следующая вкладку.", None),
    ("Убери все пунктуацию.", None),
])
def test_a_natural_way_to_say_it_works_and_a_wrong_ending_does_not(said, command):
    assert english_for(said, "ru") == command


@pytest.mark.parametrize("said, url", [
    ("Перейди на youtube точка com.", "https://youtube.com"),
    ("Открой reddit точка com слэш r слэш linux", "https://reddit.com/r/linux"),
    ("Зайди на https://example.com/ResetToken", "https://example.com/ResetToken"),
    ("Перейди на сайт habr.com, пожалуйста", "https://habr.com"),
])
def test_an_address_is_opened(said, url):
    assert command_phrases.parse(said, navigation=True, actions=True, lang="ru") == (
        command_phrases.AddressRequest(url))


def test_a_web_search_keeps_the_words_as_said():
    assert RUSSIAN.action_command("Найди в интернете: Отели в Сочи.") == (
        "web search Отели в Сочи")


@pytest.mark.parametrize("said, command", [
    ("удали последние двадцать одно слово", "delete last 21 words"),
    ("удали последние 5 слов", "delete last 5 words"),
    ("удали последние двенадцать слов", "delete last 12 words"),
])
def test_a_number_is_read_in_words_or_figures(said, command):
    assert RUSSIAN.undo_command(said) == command


@pytest.mark.parametrize("instruction, steps", [
    ("убери запятые и сделай короче", ["убери запятые", "сделай короче"]),
    ("переведи на английский, потом сократи", ["переведи на английский", "сократи"]),
    ("сделай короче и проще", ["сделай короче и проще"]),
])
def test_two_changes_are_made_one_after_the_other(instruction, steps):
    assert voice_edit_rules.split_steps(instruction, "ru") == steps


@pytest.mark.parametrize("said, instruction", [
    ("Отредактируй это, сделай короче.", "сделай короче."), ("Отредактируй это", ""),
    # The pause heard after the verb instead, by both engines.
    ("Отредактируй. Это сделай короче", "сделай короче"),
    ("Отредактируй. Это переформулируй.", "переформулируй."),
    ("Отредактируй. Это важно.", None), ("Отредактируй. Это сделать невозможно.", None),
    ("Отредактируй. Это, конечно, долго.", None),
    ("отредактируй это переведи на английский", "переведи на английский"),
    ("Измени это на второй странице.", None), ("Измени документ.", None),
])
def test_edit_that_is_told_from_a_sentence(said, instruction):
    assert voice_edit_rules.spoken_edit(said, "ru") == instruction


@pytest.mark.parametrize("instruction, formatting", [
    ("сделай красным", "cant_format"), ("сделай шрифт больше", "cant_format"),
    ("выровняй по центру", "cant_format"), ("сделай жирным курсивом", ["bold", "italic"]),
    ("сделай понятнее", None),
])
def test_how_the_text_looks_is_told_from_its_words(instruction, formatting):
    assert voice_edit_rules.formatting(instruction, "ru") == formatting


def test_a_shorter_text_may_change_its_lines():
    assert not voice_edit_rules.keeps_lines("сделай короче", "ru")
    assert not voice_edit_rules.keeps_lines("сократи", "ru")
    assert voice_edit_rules.keeps_lines("исправь грамматику", "ru")
