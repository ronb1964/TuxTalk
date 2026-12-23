"""Voice commands in Italian, Brazilian Portuguese, Bulgarian and Russian,
first tries written without a speaker of each yet (italian_marks,
portuguese_marks, bulgarian_marks, russian_marks, key_commands). These pin
what the marks, line breaks, quotes and Enter and Tab type, and the
everyday words they must leave alone: "punto di vista", "três vírgula
cinco", "гледна точка", "точка зрения"."""
import pytest

from tuxtalk.service import live_settings as live
from tuxtalk.config import Settings
from tuxtalk.service.dictation_text import prepare_text
from tuxtalk.help.text import _TOUR_SENTENCES
from tuxtalk.commands.key_commands import ends_unfinished, split_key_command
from tuxtalk.text.normalize import LINE_BREAK, normalize_text


@pytest.mark.parametrize("lang, said, typed", [
    ("it", "Ciao virgola come stai punto interrogativo", "Ciao, come stai?"),
    ("it", "Ciao, virgola, come stai.", "Ciao, come stai."),    # the engine's pauses
    ("it", "Nota due punti comprare il pane", "Nota: comprare il pane."),
    ("it", "Uno, due punto e virgola tre", "Uno, due; tre."),
    ("it", "Super punto esclamativo", "Super!"),
    ("it", "E allora puntini di sospensione", "E allora…"),
    ("it", "Fine punto e a capo il resto", "Fine." + LINE_BREAK + "Il resto."),
    ("it", "Cara Anna virgola a capo grazie di tutto", "Cara Anna," + LINE_BREAK
     + "Grazie di tutto."),
    ("it", "Fine nuovo paragrafo il resto", "Fine." + LINE_BREAK * 2 + "Il resto."),
    ("it", "apri parentesi nota chiudi parentesi", "(Nota)."),
    ("pt", "Olá vírgula tudo bem ponto de interrogação", "Olá, tudo bem?"),
    ("pt", "Acabou ponto final", "Acabou."),
    ("pt", "Nota dois pontos comprar pão", "Nota: comprar pão."),
    ("pt", "Legal ponto de exclamação", "Legal!"),
    ("pt", "E então reticências", "E então…"),
    ("pt", "Fim ponto parágrafo o resto", "Fim." + LINE_BREAK * 2 + "O resto."),
    ("pt", "Querida Ana vírgula nova linha obrigada", "Querida Ana," + LINE_BREAK
     + "Obrigada."),
    ("pt", "João hífen Pedro", "João-Pedro."),
    ("bg", "Здравей запетая как си въпросителен знак", "Здравей, как си?"),
    ("bg", "Бележка двоеточие да купя хляб", "Бележка: да купя хляб."),
    ("bg", "Едно, две точка и запетая три", "Едно, две; три."),
    ("bg", "Москва тире столица", "Москва — столица."),
    ("bg", "Иван дефис Петров", "Иван-Петров."),
    ("bg", "Скъпа Ана запетая нов ред благодаря", "Скъпа Ана," + LINE_BREAK + "Благодаря."),
    ("bg", "Край нов абзац останалото", "Край." + LINE_BREAK * 2 + "Останалото."),
    ("ru", "Привет запятая как дела вопросительный знак", "Привет, как дела?"),
    ("ru", "Заметка двоеточие купить хлеб", "Заметка: купить хлеб."),
    ("ru", "Супер восклицательный знак", "Супер!"),
    ("ru", "Москва тире столица России", "Москва — столица России."),
    ("ru", "Привет с новой строки пока", "Привет." + LINE_BREAK + "Пока."),
    ("ru", "открой скобку заметка закрой скобку", "(Заметка)."),
    # A pronoun or a word that often ends a sentence, before the command.
    ("ru", "Я сделал это точка", "Я сделал это."),
    ("ru", "Я остался один точка", "Я остался один."),
    ("bg", "Направих това точка", "Направих това."),
    # An English word before the mark is still the mark ("test period" in English).
    ("it", "Ho fatto il test punto", "Ho fatto il test."),
    ("pt", "Fiz o test ponto", "Fiz o test."),
    # "com'è" is a word, not an address's ".com".
    ("it", "Va bene punto com'è andata punto interrogativo", "Va bene. Com'è andata?"),
    # Italian's "i" is "the", not English's "I".
    ("it", "Porta i libri virgola i quaderni", "Porta i libri, i quaderni."),
])
def test_marks_and_breaks_are_typed(lang, said, typed):
    assert normalize_text(said, lang=lang) == typed


@pytest.mark.parametrize("lang, said", [
    ("it", "Dal mio punto di vista va bene"),
    ("it", "Bisogna mettere a punto il piano"),
    ("it", "Alle tre in punto"),
    ("it", "Manca una virgola"),
    ("it", "Fa tre virgola cinque gradi"),        # a decimal said in words
    ("it", "È a capo del progetto"),
    ("it", "Abbiamo vinto per due punti"),
    ("it", "C'è un punto info all'ingresso"),
    ("pt", "Do meu ponto de vista está bom"),
    ("pt", "Às três em ponto"),
    ("pt", "Falta uma vírgula"),
    ("pt", "Faz três vírgula cinco graus"),
    ("pt", "Ganhamos por dois pontos"),
    ("pt", "Uma nova linha de produtos"),
    ("bg", "От моята гледна точка е добре"),
    ("bg", "Липсва една запетая"),
    ("bg", "Три запетая пет градуса"),
    ("bg", "Точка на кипене"),
    ("ru", "Это моя точка зрения"),
    ("ru", "Точка доступа не работает"),
    ("ru", "Три запятая пять градусов"),
    ("ru", "Я не пойду и точка"),
    ("bg", "Няма да отида и точка"),
    ("pt", "Não vou e ponto final"),
    ("it", "Non ci vado punto e basta"),
    # An article elided before the adjective: "l'ultimo", "un'altra".
    ("it", "Questo è l'ultimo punto"),
    ("it", "Manca un'altra virgola"),
])
def test_everyday_words_stay_words(lang, said):
    assert normalize_text(said, lang=lang) == said + "."


@pytest.mark.parametrize("lang, said", [("it", "Fa 3 virgola 5 gradi"),
                                        ("pt", "Faz 3 vírgula 5 graus"),
                                        ("bg", "3 запетая 5 градуса"),
                                        ("ru", "3 запятая 5 градусов")])
def test_a_decimal_said_with_digits_takes_the_comma(lang, said):
    assert "3,5" in normalize_text(said, lang=lang)


@pytest.mark.parametrize("lang, said, typed", [
    ("it", "Ha detto apri virgolette sì chiudi virgolette punto", "Ha detto “sì”."),
    ("pt", "Ele disse abre aspas sim fecha aspas ponto", "Ele disse “sim”."),
    ("bg", "Той каза отвори кавички да затвори кавички точка", "Той каза „да“."),
    ("ru", "Он сказал открой кавычки да закрой кавычки точка", "Он сказал «да»."),
    ("ru", "Он сказал quote да quote", "Он сказал «да»."),        # the English way too
    # Quotes the engine wrote itself: a pair kept, and no full stop after one
    # that closes a sentence's mark.
    ("bg", "Той каза „Здравей“ и си тръгна", "Той каза „Здравей“ и си тръгна."),
    ("ru", "Он сказал «да!»", "Он сказал «да!»"),
])
def test_each_language_gets_its_own_quotes_and_the_period_stays_where_it_was_said(
        lang, said, typed):
    assert normalize_text(said, lang=lang) == typed


def test_russian_quotes_are_straight_in_a_terminal():
    live.apply(Settings(command_language="ru"))
    assert prepare_text("echo открой кавычки привет закрой кавычки", True, True, False,
                        app_kind="terminal", ai=False, settings=live,
                        languages={"ru"}) == 'echo "привет"'


@pytest.mark.parametrize("lang, said, typed", [
    ("it", "Scrivi literal virgola qui", "Scrivi virgola qui."),
    ("it", "Scrivi letterale virgola qui", "Scrivi virgola qui."),
    ("it", "Scrivi la parola virgola qui", "Scrivi la parola virgola qui."),
    ("pt", "Escreva literal vírgula aqui", "Escreva vírgula aqui."),
    ("pt", "Escreva a palavra vírgula aqui", "Escreva a palavra vírgula aqui."),
    ("bg", "Пиши литерал запетая тук", "Пиши запетая тук."),
    ("bg", "Пиши думата запетая тук", "Пиши думата запетая тук."),
    ("ru", "Пиши literal запятая тут", "Пиши запятая тут."),
    ("ru", "Пиши слово запятая тут", "Пиши слово запятая тут."),
    # "одно слово" is everyday: the comma is the command.
    ("ru", "Скажи одно слово запятая и всё", "Скажи одно слово, и всё."),
])
def test_literal_types_the_word_and_the_word_keeps_its_words(lang, said, typed):
    assert normalize_text(said, lang=lang) == typed


@pytest.mark.parametrize("lang, said, typed", [
    ("it", "Scrivi a mario chiocciola gmail punto it domani", "Scrivi a mario@gmail.it domani."),
    ("it", "Visita google punto it", "Visita google.it."),
    ("it", "Scrivi a mario chiocciola gmail punto IT", "Scrivi a mario@gmail.it."),
    # "io" is also "I": mid-sentence it's a full stop and a new sentence.
    ("it", "Ho finito punto io vado", "Ho finito. Io vado."),
    ("pt", "Escreva para joao arroba gmail ponto com amanhã",
     "Escreva para joao@gmail.com amanhã."),
    ("pt", "joao arroba uol ponto com ponto br", "joao@uol.com.br."),
    ("pt", "Visite uol ponto com ponto br", "Visite uol.com.br."),
    # "com" is also "with".
    ("pt", "Terminei ponto com ele está tudo bem", "Terminei. Com ele está tudo bem."),
    ("bg", "Пиши на ivan кльомба abv точка bg утре", "Пиши на ivan@abv.bg утре."),
    ("ru", "Пиши на ivan собака mail точка ru завтра", "Пиши на ivan@mail.ru завтра."),
])
def test_a_spoken_address_is_joined(lang, said, typed):
    assert normalize_text(said, lang=lang) == typed


@pytest.mark.parametrize("lang, said, kept, key", [
    ("it", "Ci vediamo domani, premi invio", "Ci vediamo domani", "ENTER"),
    ("it", "Mario, premi il tasto tab", "Mario", "TAB"),
    ("it", "Scrivi la parola premi invio", "Scrivi la parola premi invio", ""),
    ("pt", "Até amanhã, aperte enter", "Até amanhã", "ENTER"),
    ("pt", "João, pressione a tecla tab", "João", "TAB"),
    ("bg", "До утре, натисни ентър", "До утре", "ENTER"),
    ("bg", "Иван, натиснете клавиша таб", "Иван", "TAB"),
    ("ru", "До завтра, нажми ввод", "До завтра", "ENTER"),
    ("ru", "Иван, нажмите клавишу таб", "Иван", "TAB"),
    ("ru", "Пиши literal нажми ввод", "Пиши нажми ввод", ""),
    # The engine's colon after "literal" or "the word" types the words too.
    ("it", "Mario, letterale: premi invio", "Mario, premi invio", ""),
    ("pt", "literal: aperte enter", "aperte enter", ""),
    ("bg", "литерал: натисни ентър", "натисни ентър", ""),
    ("ru", "слово: нажми ввод", "слово: нажми ввод", ""),
    ("ru", "See you, press enter", "See you", "ENTER"),       # English still works
])
def test_enter_and_tab_are_pressed_at_the_end(lang, said, kept, key):
    assert split_key_command(said, lang) == (kept, key)


@pytest.mark.parametrize("lang, cut_off, whole", [
    ("it", "Volevo andare e", "Ne voglio una"),
    ("pt", "Eu queria ir e", "Esse é meu"),
    ("bg", "Отивам и", "Аз съм за"),
    ("ru", "Я хочу и", "А что?"),
    ("ru", "«Я хочу и»", "«А что?»"),           # inside the quotes they're written with
])
def test_a_dictation_cut_off_isnt_sent_automatically(lang, cut_off, whole):
    assert ends_unfinished(cut_off, lang) == cut_off.split()[-1].strip("«»")
    assert ends_unfinished(whole, lang) == ""


@pytest.mark.parametrize("lang", ["it", "pt", "bg", "ru"])
def test_the_words_are_words_with_english_commands(lang):
    """Only with Voice commands in set to that language."""
    said = {"it": "Ciao virgola", "pt": "Olá vírgula", "bg": "Здравей запетая",
            "ru": "Привет запятая"}[lang]
    assert normalize_text(said, lang="en") == said + "."


@pytest.mark.parametrize("lang, greeting, thanks", [
    ("it", "Cara Sam", "Grazie per il tuo aiuto"),
    ("pt", "Querida Sam", "Obrigado pela sua ajuda"),
    ("bg", "Скъпа Сам", "Благодаря за помощта"),
    ("ru", "Дорогая Сэм", "Спасибо за помощь"),
])
def test_the_tour_sentences_type_what_the_tour_expects(lang, greeting, thanks):
    """The tours ask people to say these: each types a sentence with its
    full stop, the second a greeting, its comma and a line break."""
    said = _TOUR_SENTENCES[lang]
    first, commas, hands_free = (normalize_text(s, False, lang) for s in said)
    for sentence, typed in ((said[0], first), (said[2], hands_free)):
        words = sentence.rsplit(" ", 1)[0]
        assert typed == words[0].upper() + words[1:] + "."
    assert commas == f"{greeting},{LINE_BREAK}{thanks}."


@pytest.mark.parametrize("lang, said, typed", [
    ("it", "Nuova riga mario chiocciola gmail punto com", "mario@gmail.com"),
    ("pt", "Nova linha joao arroba gmail ponto com", "joao@gmail.com"),
    ("bg", "Нов ред ivan кльомба abv точка bg", "ivan@abv.bg"),
    ("ru", "Новая строка ivan собака mail точка ru", "ivan@mail.ru"),
])
def test_an_address_said_alone_after_a_line_break_gets_no_full_stop(lang, said, typed):
    live.apply(Settings(command_language=lang))
    assert prepare_text(said, False, True, False, app_kind="", ai=False, settings=live,
                        languages={lang}) == LINE_BREAK + typed


@pytest.mark.parametrize("lang", ["bg", "ru"])
def test_english_said_with_cyrillic_commands_keeps_a_mark_talked_about(lang):
    """Their languages have no "a", "an" or "no" of their own to tell apart."""
    assert normalize_text("It ended with a question mark", lang=lang) == (
        "It ended with a question mark.")
