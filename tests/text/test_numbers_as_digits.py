"""Write numbers as digits: "twenty-five" becomes "25" (Discussion #11).

Parakeet writes small numbers and dates as words ("three cats", "october
fifteenth"); Whisper mostly writes digits. The option turns spoken numbers into
digits in the finished text, so it works the same with every engine. A second
choice keeps one to nine as words, the way many style guides write them.
"""
import pytest

from tuxtalk import config
from tuxtalk.service import dictation_text
from tuxtalk.service import live_settings as live
from tuxtalk.text.spoken_numbers import SUPPORTED_LANGUAGES, to_digits
from tuxtalk.text.normalize import LINE_BREAK


@pytest.mark.parametrize("text, expected", [
    # A label, at a phrase's end or after a label word.
    ("That's number one.", "That's number 1."),
    ("Run test one, then test two.", "Run test 1, then test 2."),
    ("Read page two of chapter one", "Read page 2 of chapter 1"),
    ("Version one is out", "Version 1 is out"),
    ("We're on step two.", "We're on step 2."),
    ("part two of the series", "part 2 of the series"),
    ("season two episode one", "season 2 episode 1"),
    ("thing one and thing two", "thing 1 and thing 2"),
    ("I like plan two", "I like plan 2"),
    ("the page two", "the page 2"),
    ("page one of two", "page 1 of 2"),
    ("I still use Python two.", "I still use Python 2."),
    # A count before what it counts.
    ("two cats came in", "2 cats came in"),
    ("I have two kids and one dog.", "I have 2 kids and 1 dog."),
    ("one question for you", "1 question for you"),
    ("two or three", "2 or 3"),
    ("my two cats", "my 2 cats"),
    ("one red apple and one bed", "1 red apple and 1 bed"),
    ("Go to room two now", "Go to room 2 now"),
    ("Use plan two today", "Use plan 2 today"),
    ("Use the version two we installed", "Use the version 2 we installed"),
    ("these two cats", "these 2 cats"),
])
def test_one_and_two_as_labels_and_counts_are_digits(text, expected):
    """With digits on, "number one" stayed words while "number four" became
    "number 4"; no fixed list holds every noun people number ("test one")."""
    assert to_digits(text, "en") == expected


@pytest.mark.parametrize("text", [
    "the right one", "this one", "Which one?", "No one came.", "the blue one",
    "the other one", "another one", "he's my number one", "my two cents",
    "the two of us", "between the two", "the first two",
    "one of them", "One day we'll go.", "a two-way street", "one or two people",
    "one by one", "on one hand", "at one point", "one at a time", "one more thing",
    "one small step", "wait one minute", "in one go", "back to square one",
    "I want one.", "I'll take two.", "Give me two.", "We need two.", "I have one",
    "call me at one", "tea for two", "one is enough", "two are coming", "it's one",
    "Pick one.", "one and only", "one", "two",
    # After a verb, at a phrase's end or before what isn't a noun.
    "I tried one", "We sold two", "I ate one", "Grab one", "I needed two", "I wanted one",
    "He scored two", "She turned two", "I prefer one", "please select one",
    "I saw one today", "I'll send two tomorrow", "Pick one up",
    "Not one person", "On one condition", "in one piece", "Buy one get one free",
    "one out of two", "two way street", "the one thing", "no one", "no two are alike",
    # After an everyday noun, the number starts the next part of the sentence.
    "just in case one of them breaks", "every day one of them is late",
    "a question one might ask", "a thing one should know", "the file one of you sent",
    "I took a test one time",
    # "one" as a person or thing doing something.
    "in case one breaks", "if one breaks I have a spare", "one says yes the other says no",
    "one never knows", "whichever one works", "it's two against one", "win one lose one",
    "at one sharp", "the round one", "if one knew", "one thought so", "once one learned it",
    "what one wanted", "one without onions", "around two ish",
])
def test_one_and_two_as_pronouns_and_idioms_stay_words(text):
    assert to_digits(text, "en") == text


@pytest.mark.parametrize("text, expected", [
    # What Parakeet really typed in the 2026-10-14 test.
    ("I have three cats and twenty-five chickens.", "I have 3 cats and 25 chickens."),
    ("The meeting is on october fifteenth.", "The meeting is on october 15th."),
    ("It costs one hundred and fifty dollars.", "It costs 150 dollars."),
    ("Ninety-nine bottles", "99 bottles"),
    ("Version two point five is out.", "Version 2.5 is out."),
    # A decimal said from "point", digit by digit (issue: "point 2 6").
    ("Fix it for point two six, please.", "Fix it for .26, please."),
    ("It went up point two five six.", "It went up .256."),
    ("It's point zero six.", "It's .06."),
    # One digit after "point" can be a count, "point" after "that" is a noun,
    # and a phone number is no decimal: those keep "point".
    ("At that point five people left.", "At that point 5 people left."),
    ("At that point two six-year-olds came.", "At that point 2 six-year-olds came."),
    ("At that point two six year olds came.", "At that point 2 6 year olds came."),
    ("The point two three people made was good.", "The point 2 3 people made was good."),
    ("Call me at point five five five one two one two.", "Call me at point 5551212."),
    # A decimal after a word that puts a number after it, or starting a phrase;
    # after any other word "point" stays, as it may be the noun.
    ("Rates rose point two five.", "Rates rose .25."),
    ("It rose point two five percent.", "It rose .25 percent."),
    # The number has to end the phrase: before a count "point" is a noun or a
    # verb, and is kept.
    ("The rate was low. Point two five was enough.", "The rate was low. Point 2 5 was enough."),
    ("We got to point two three people.", "We got to point 2 3 people."),
    ("Please just point two three year olds toward the exit.",
     "Please just point 2 3 year olds toward the exit."),
    ("At a point two six year olds came.", "At a point 2 6 year olds came."),
    ("At that point two five percent of people left.",
     "At that point 2 5 percent of people left."),
    ("We reached a point two three people had raised.",
     "We reached a point 2 3 people had raised."),
    ("It's point zero two six seven eight.", "It's point 02678."),
    ("Give me forty two percent.", "Give me 42 percent."),
    ("the twenty first time", "the 21st time"),
    # Numbers are left alone where they aren't counting anything.
    ("One of them said no one would come, on the one hand.",
     "One of them said no one would come, on the one hand."),
    ("We need a one-off fix.", "We need a one-off fix."),
    ("I'll take the second one.", "I'll take the second one."),
    ("He was the first to call.", "He was the first to call."),
    ("That's one small step.", "That's one small step."),
    # Fractions stay words: "two 3rds" reads wrong.
    ("It's two thirds full.", "It's two thirds full."),
    ("a third of it, one third of it", "a third of it, one third of it"),
    ("three quarters of an hour", "three quarters of an hour"),
    # "a hundred people" stays as said, rather than "a 100 people".
    ("a hundred people, a thousand times", "a hundred people, a thousand times"),
    # Digits read out one at a time join up into one number.
    ("My zip code is zero eight six two zero.", "My zip code is 08620."),
    ("call five five five one two three four", "call 5551234"),
    # A list keeps its commas.
    ("three, four, five", "3, 4, 5"),
    # Years.
    ("It was nineteen eighty four.", "It was 1984."),
    ("back in twenty twenty five", "back in 2025"),
    ("built in nineteen oh five", "built in 1905"),
    # An hour and its minutes, or a price, aren't a year.
    ("the meeting is eleven thirty tomorrow", "the meeting is 11 30 tomorrow"),
    ("it costs twelve fifty", "it costs 12 50"),
    # Times.
    ("the call is at eleven oh five", "the call is at 11:05"),
    ("lunch is twelve oh five pm", "lunch is 12:05 PM"),
    ("back in nineteen oh five at eleven oh five", "back in 1905 at 11:05"),
    ("Meet me at seven thirty.", "Meet me at 7:30."),
    ("at seven fifteen pm", "at 7:15 PM"),
    ("Parakeet wrote at 7 30 by itself", "Parakeet wrote at 7:30 by itself"),
    # Already digits: nothing to do.
    ("It costs $150 and 2,400 units.", "It costs $150 and 2,400 units."),
    ("", ""),
])
def test_english(text, expected):
    assert to_digits(text, "en") == expected


@pytest.mark.parametrize("text, expected", [
    ("I have three cats and twenty-five chickens.", "I have three cats and 25 chickens."),
    ("nine lives, ten lives", "nine lives, 10 lives"),
    ("page eleven", "page 11"),
    ("the third time, the eleventh hour", "the third time, the 11th hour"),
    # Digits read one at a time are a number however small each one is.
    ("zero eight six two zero", "08620"),
    ("Meet me at seven thirty.", "Meet me at 7:30."),
])
def test_one_to_nine_stay_words(text, expected):
    assert to_digits(text, "en", small_as_words=True) == expected


@pytest.mark.parametrize("small_as_words", [False, True])
@pytest.mark.parametrize("text, expected", [
    ("the call is at eleven oh five", "the call is at 11:05"),
    ("the call is at one oh five", "the call is at 1:05"),
    ("call me at eleven oh two", "call me at 11:02"),
    ("lunch is two oh five pm", "lunch is 2:05 PM"),
    ("built in nineteen oh five", "built in 1905"),
])
def test_oh_five_is_a_time_whichever_way_numbers_are_written(text, expected, small_as_words):
    """With "Digits from 10 up" the "five" of "oh five" stayed a word ("at 11
    oh five"), and "one" and "two" always did ("at 1 oh 5", "at 11 oh two")."""
    assert to_digits(text, "en", small_as_words=small_as_words) == expected


@pytest.mark.parametrize("small_as_words", [False, True])
@pytest.mark.parametrize("text, end", [("open from nine to five thirty", "to 5:30"),
                                       ("open from nine to one oh five", "to 1:05"),
                                       ("from one oh five to two oh five", "1:05 to 2:05")])
def test_a_time_after_to_ends_a_range_whichever_way_numbers_are_written(small_as_words, text,
                                                                        end):
    """"from nine to one oh five" came out "from 9 to 1 oh 5" while "go to
    one oh nine", a room, was kept from being 1:09."""
    assert to_digits(text, "en", small_as_words=small_as_words).endswith(end)


@pytest.mark.parametrize("small_as_words", [False, True])
@pytest.mark.parametrize("text, expected", [
    ("Meet me at 7.30 on October 15th.", "Meet me at 7:30 on October 15th."),
    ("Be home by 7.30.", "Be home by 7:30."),
    ("Meet at 7.30 each morning.", "Meet at 7:30 each morning."),
    ("At 7.30 a train leaves.", "At 7:30 a train leaves."),
    ("See you at 7.30pm tomorrow", "See you at 7:30pm tomorrow"),
    ("Wake up at 7.30.", "Wake up at 7:30."),
    ("Meet at\t7.30.", "Meet at\t7:30."),
    ("Let's eat around 7.30.", "Let's eat around 7:30."),
    ("The prices went up. Be home by 7.30.", "The prices went up. Be home by 7:30."),
])
def test_a_time_parakeet_wrote_with_a_dot_gets_its_colon(text, expected, small_as_words):
    """Parakeet writes a spoken "seven thirty" as "7.30"; every VM run's
    numbers check expected 7:30."""
    assert to_digits(text, "en", small_as_words=small_as_words) == expected


@pytest.mark.parametrize("text", [
    "Shares closed at 2.30.", "The price went up by 1.30.", "Sold at 3.15 each.",
    "Bananas at 2.30 a pound.", "It grew at 1.30 percent.", "He finished at 9.45 seconds.",
    "Weight at 1.30 g.", "Tickets are priced at 10.00 at the door.", "Interest at 2.30%.",
    "Multiply it by 1.15 to get the total.", "Divide by 2.45 first.",
    "Scale the image by 1.30.", "The euro is around 1.15 against the dollar.",
    "The stock opened at 2.30.", "Value at 1.30 USD.",
])
def test_an_amount_written_like_a_time_keeps_its_dot(text):
    assert to_digits(text, "en") == text


def test_only_english_gets_the_colon():
    """German writes "um 7.30 Uhr"; the rule reads the dictation's language."""
    assert to_digits("Meet at 7.30.", "de") == "Meet at 7.30."


@pytest.mark.parametrize("text, expected", [
    # Parakeet Ultra writes some small counts as digits itself (Ron's 0.17 test).
    ("I have 3 cats and 25 chickens.", "I have three cats and 25 chickens."),
    ("3 cats came in.", "Three cats came in."),
    ("It took 5 minutes. 2 people left.", "It took five minutes. Two people left."),
    # Where a small digit isn't a count of the next thing, it stays.
    ("I use Python 3 every day.", "I use Python 3 every day."),
    ("Windows 7 machines", "Windows 7 machines"),
    ("Turn to page 3 now, step 4 next.", "Turn to page 3 now, step 4 next."),
    ("Meet at 3 pm or 4 o'clock.", "Meet at 3 PM or four o'clock."),
    ("It holds 3 GB, 2 kg and 5 km.", "It holds 3 GB, 2 kg and 5 km."),
    ("Between 3 and 15 people, 2 to 4 days.", "Between 3 and 15 people, 2 to 4 days."),
    ("Press F8, then B5 at 3:30, 2.5 times, 4%.", "Press F8, then B5 at 3:30, 2.5 times, 4%."),
    # Review of 0.17: a size, a percentage and a name with a small first letter.
    ("Buy 2 x 4 boards and 2 by 6 joists.", "Buy 2 x 4 boards and 2 by 6 joists."),
    ("It was a 3 percent rise.", "It was a 3 percent rise."),
    ("My iPhone 5 died.", "My iPhone 5 died."),
])
def test_small_digits_the_engine_wrote_become_words(text, expected):
    assert to_digits(text, "en", small_as_words=True) == expected


@pytest.mark.parametrize("line_break", ["\n", LINE_BREAK])
def test_a_small_digit_starting_a_new_line_becomes_a_word(line_break):
    """A new line starts a sentence too; the line break isn't a name before
    the digit ("SHIFT_ENTER 3")."""
    text = f"Shopping list:{line_break}3 apples"
    assert to_digits(text, "en", small_as_words=True) == f"Shopping list:{line_break}Three apples"


def test_as_digits_leaves_the_engines_digits_alone():
    assert to_digits("I have 3 cats.", "en") == "I have 3 cats."


@pytest.mark.parametrize("text, lang, expected", [
    ("Die Straße ist dreiundzwanzig Meter lang", "de", "Die Straße ist 23 Meter lang"),
    ("Tengo veinticinco años y tres gatos", "es", "Tengo 25 años y 3 gatos"),
    # A time after its word gets a colon; two numbers in a row were joined
    # into a "year" ("um 1145") in every language.
    ("Wir treffen uns um elf fünfundvierzig am Bahnhof", "de", "Wir treffen uns um 11:45 am Bahnhof"),
    ("um zwanzig dreißig", "de", "um 20:30"),
    ("Nos vemos a las once cuarenta y cinco", "es", "Nos vemos a las 11:45"),
    ("Er ist zwölf fünfzig Meter gelaufen", "de", "Er ist 12 50 Meter gelaufen"),
    ("rendez-vous à onze quarante-cinq", "fr", "rendez-vous à 11 45"),
    ("J'ai vingt-cinq ans", "fr", "J'ai 25 ans"),
    # A decimal the engine wrote partly in digits, and "per cent" kept.
    ("Il fait trois virgule 25 degrés", "fr", "Il fait 3,25 degrés"),
    ("Sube tres coma 25 por ciento", "es", "Sube 3,25 por ciento"),
    ("cinq pour cent", "fr", "5 pour cent"),
    ("veinticinco por ciento", "es", "25 por ciento"),
    ("veintidós por ciento", "es", "22 por ciento"),
    ("un million pour cent", "fr", "1000000 pour cent"),
    ("zéro pour cent", "fr", "zéro pour cent"),
    ("Fa tre virgola 25 gradi, cinque per cento di sconto", "it",
     "Fa 3,25 gradi, 5 per cento di sconto"),
    ("Subiu três vírgula 25 por cento", "pt", "Subiu 3,25 por cento"),
    # A hundred the engine wrote as digits stays one.
    ("cinq pour 100 euros", "fr", "5 pour 100 euros"),
    ("5 pour 100,50 euros", "fr", "5 pour 100,50 euros"),
    ("5 por 100,50 euros", "es", "5 por 100,50 euros"),
    ("J'en prends 3 pour 100 euros", "fr", "J'en prends 3 pour 100 euros"),
    ("cinco por cien son quinientos", "es", "5 por 100 son 500"),     # "cien" isn't "ciento"
    ("5 pour  100 euros", "fr", "5 pour  100 euros"),
    ("cinq pour\tcent", "fr", "5 pour\t100"),       # the Tab said stays
    ("cinq pour  cent", "fr", "5 pour  cent"),
    ("cinco por  ciento", "es", "5 por  ciento"),
    ("trois VIRGULE 25", "fr", "3,25"),
    # Not after a number, it's "for a hundred".
    ("Un billet pour cent euros", "fr", "Un billet pour 100 euros"),
    ("Une salle pour cent vingt personnes", "fr", "Une salle pour 120 personnes"),
    ("Lo vendió por ciento veinte euros", "es", "Lo vendió por 120 euros"),
    ("Una sala per cento persone", "it", "Una sala per 100 persone"),
    ("Vendeu por cento e vinte reais", "pt", "Vendeu por 120 reais"),
    # Nor after a name with a digit in it, or with more of the number after it.
    ("J'ai vendu ma PS5 pour cent vingt euros", "fr", "J'ai vendu ma PS5 pour 120 euros"),
    ("Vendo un MP3 por ciento veinte euros", "es", "Vendo un MP3 por 120 euros"),
    ("Vendo la PS5 per cento venti euro", "it", "Vendo la PS5 per 120 euro"),
    ("Vendi o PS5 por cento e vinte euros", "pt", "Vendi o PS5 por 120 euros"),
])
def test_other_languages(text, lang, expected):
    assert to_digits(text, lang) == expected


@pytest.mark.parametrize("small_as_words", [False, True])
@pytest.mark.parametrize("text, lang, expected", [
    ("Ho venduto la PlayStation 5 per cento venti euro", "it",
     "Ho venduto la PlayStation 5 per 120 euro"),
    ("Je vends mon iPhone 12 pour cent vingt euros", "fr",
     "Je vends mon iPhone 12 pour 120 euros"),
    ("Vendo mi iPhone 12 por ciento veinte euros", "es", "Vendo mi iPhone 12 por 120 euros"),
    ("Vendo o iPhone 12 por cento e vinte euros", "pt", "Vendo o iPhone 12 por 120 euros"),
    ("Je vends mon iPhone 12 pour cent quatre vingt dix neuf euros", "fr",
     "Je vends mon iPhone 12 pour 199 euros"),
    ("Je vends mon iPhone 12 pour cent vingt et un euros", "fr",
     "Je vends mon iPhone 12 pour 121 euros"),
    ("Vendo mi iPhone 12 por ciento treinta y dos euros", "es",
     "Vendo mi iPhone 12 por 132 euros"),
    ("Vendo o iPhone 12 por cento e noventa e nove reais", "pt",
     "Vendo o iPhone 12 por 199 reais"),
    # In another country's money too.
    ("Je vends mon iPhone 12 pour cent vingt pesos.", "fr",
     "Je vends mon iPhone 12 pour 120 pesos."),
    ("Vendo el iPhone 12 por ciento veinte francos.", "es",
     "Vendo el iPhone 12 por 120 francos."),
    ("Vendo il mio iPhone 12 per cento venti pesos.", "it",
     "Vendo il mio iPhone 12 per 120 pesos."),
    ("Vendo o iPhone 12 por cento e vinte pesos.", "pt", "Vendo o iPhone 12 por 120 pesos."),
    # Whatever the name looks like, and in capitals.
    ("Je vends mon Pixel 7 pour cent vingt euros.", "fr", "Je vends mon Pixel 7 pour 120 euros."),
    ("Vendo mi Pixel 7 por ciento veinte euros.", "es", "Vendo mi Pixel 7 por 120 euros."),
    ("Vendo il mio Pixel 7 per cento venti euro.", "it", "Vendo il mio Pixel 7 per 120 euro."),
    ("Vendo o Pixel 7 por cento e vinte reais.", "pt", "Vendo o Pixel 7 por 120 reais."),
    ("JE VENDS MON IPHONE 12 POUR CENT VINGT EUROS.", "fr",
     "JE VENDS MON IPHONE 12 POUR 120 EUROS."),
    # Bought.
    ("Compré mi iPhone 12 por ciento veinte euros.", "es", "Compré mi iPhone 12 por 120 euros."),
    ("Ho comprato il mio iPhone 12 per cento venti euro.", "it",
     "Ho comprato il mio iPhone 12 per 120 euro."),
    ("Comprei o iPhone 12 por cento e vinte reais.", "pt", "Comprei o iPhone 12 por 120 reais."),
    ("J’achète un Pixel 7 pour cent vingt euros.", "fr", "J’achète un Pixel 7 pour 120 euros."),
    ("Me compran el Pixel 7 por ciento veinte euros.", "es", "Me compran el Pixel 7 por 120 euros."),
    ("Comprano il Pixel 7 per cento venti euro.", "it", "Comprano il Pixel 7 per 120 euro."),
    ("Eles compram o Pixel 7 por cento e vinte reais.", "pt", "Eles compram o Pixel 7 por 120 reais."),
    # A fee said to be none is none, and one named after a comma no fee of it.
    ("Sans frais, je vends mon Pixel 7 pour cent vingt euros.", "fr",
     "Sans frais, je vends mon Pixel 7 pour 120 euros."),
    ("Sin comisión, vendo mi Pixel 7 por ciento veinte euros.", "es",
     "Sin comisión, vendo mi Pixel 7 por 120 euros."),
    ("Senza commissioni, vendo il Pixel 7 per cento venti euro.", "it",
     "Senza commissioni, vendo il Pixel 7 per 120 euro."),
    ("Sem taxas, vendo o Pixel 7 por cento e vinte reais.", "pt",
     "Sem taxas, vendo o Pixel 7 por 120 reais."),
    ("Sans aucun frais, je vends mon Pixel 7 pour cent vingt euros.", "fr",
     "Sans aucun frais, je vends mon Pixel 7 pour 120 euros."),
    ("Sin ninguna comisión, vendo mi Pixel 7 por ciento veinte euros.", "es",
     "Sin ninguna comisión, vendo mi Pixel 7 por 120 euros."),
    ("Senza alcuna commissione, vendo il Pixel 7 per cento venti euro.", "it",
     "Senza alcuna commissione, vendo il Pixel 7 per 120 euro."),
    ("Sem nenhuma taxa, vendo o Pixel 7 por cento e vinte reais.", "pt",
     "Sem nenhuma taxa, vendo o Pixel 7 por 120 reais."),
    ("Je vends mon Pixel 7 pour cent vingt euros, frais de port inclus.", "fr",
     "Je vends mon Pixel 7 pour 120 euros, frais de port inclus."),
    # A hundred right before the money is one, sold or not.
    ("Je vends mon iPhone 12 pour cent euros.", "fr", "Je vends mon iPhone 12 pour 100 euros."),
    ("Il mio Galaxy 7 per cento euro", "it", "Il mio Galaxy 7 per 100 euro"),
])
def test_where_a_sale_is_said_a_hundred_with_a_price_after_it_is_a_hundred(text, lang,
                                                                          expected,
                                                                          small_as_words):
    """A model number said apart from its name came out "5 per cento 20 euro"."""
    assert to_digits(text, lang, small_as_words) == expected


def test_a_word_that_is_a_number_too_stays_one_before_a_price():
    """"neuf" is new here: only with small numbers as words is it kept."""
    said = "Achat d'un vélo neuf pour cent vingt euros"
    assert to_digits(said, "fr") == "Achat d'un vélo 9 pour 120 euros"
    assert to_digits(said, "fr", small_as_words=True) == "Achat d'un vélo neuf pour 120 euros"


@pytest.mark.parametrize("small_as_words", [False, True])
@pytest.mark.parametrize("text, lang", [
    ("La commission est de cinq pour cent et deux euros de frais fixes.", "fr"),
    ("Une réduction de cinq pour cent et un livre offert.", "fr"),
    ("cinco por ciento y dos dólares", "es"),
    ("cinco por ciento y un peso saludable", "es"),
    ("cinque per cento e due euro", "it"),
    ("cinco por cento e dois reais", "pt"),
    ("A comissão é de cinco por cento e dois reais de taxa", "pt"),
    ("Je prélève cinq pour cent deux euros au minimum.", "fr"),
    ("Cobro el cinco por ciento dos euros como mínimo.", "es"),
    ("Trattengo il cinque per cento due euro al massimo.", "it"),
    ("Cobro do Pedro cinco por cento e dois reais por entrega.", "pt"),
    ("Je prélève neuf pour cent deux euros au minimum.", "fr"),
    ("Je vends sur eBay, qui prélève neuf pour cent deux euros.", "fr"),
    ("Cobro a McDonald 5 por ciento dos euros como mínimo.", "es"),
    ("Trattengo da PayPal 5 per cento due euro al massimo.", "it"),
    ("Cobro pelo PayPal 5 por cento e dois reais de taxa.", "pt"),
    # A price named, or paying, is said of a fee too.
    ("La commission sur le prix est de cinq pour cent deux euros minimum.", "fr"),
    ("La comisión sobre el precio es del cinco por ciento dos euros como mínimo.", "es"),
    ("La commissione sul prezzo è del cinque per cento due euro al minimo.", "it"),
    ("A taxa sobre o preço é de cinco por cento e dois reais por venda.", "pt"),
    ("Je paye cinq pour cent deux euros au minimum.", "fr"),
    ("Pago il cinque per cento due euro al minimo.", "it"),
    # A fee on sales or purchases is a fee, and Friday no sale.
    ("La commission sur les ventes est de cinq pour cent deux euros minimum.", "fr"),
    ("La comisión sobre las ventas es del cinco por ciento dos euros como mínimo.", "es"),
    ("La commissione sugli acquisti è del cinque per cento due euro al minimo.", "it"),
    ("La commissione sulle vendite è del cinque per cento due euro al minimo.", "it"),
    ("A taxa sobre as vendas é de cinco por cento e dois reais por transação.", "pt"),
    ("La commission du vendredi est de cinq pour cent deux euros.", "fr"),
    # Buying named, and the fee after the amount.
    ("Sur chaque article que j’achète je paie cinq pour cent deux euros de frais fixes.", "fr"),
    ("Si me compran algo, pago cinco por ciento dos euros de comisión como mínimo.", "es"),
    ("Se comprano sul sito pago il cinque per cento due euro di commissione al minimo.", "it"),
    ("Quando compram pelo site, pago cinco por cento e dois reais de taxa fixa.", "pt"),
    # Or the least it comes to, or costs, after the amount.
    ("Sur chaque article que j’achète je paie cinq pour cent deux euros minimum.", "fr"),
    ("Si me compran algo pago cinco por ciento dos euros como mínimo.", "es"),
    ("Se comprano sul sito pago il cinque per cento due euro come minimo.", "it"),
    ("Quando compram pelo site pago cinco por cento e dois reais no mínimo.", "pt"),
    ("Si me compran algo pago cinco por ciento dos euros de gastos.", "es"),
    ("Se comprano sul sito pago il cinque per cento due euro di spese.", "it"),
    # "Without" of another word than the fee, before it.
    ("Si je vends sans facture, commission de cinq pour cent deux euros.", "fr"),
    ("Si vendo, sin duda, comisión del cinco por ciento dos euros.", "es"),
    ("Se vendo senza fattura, commissione del cinque per cento due euro.", "it"),
    ("Se vendo sem nota, comissão de cinco por cento e dois reais.", "pt"),
    # Paying after a sale was named, or each sale or more on top after the amount.
    ("Sur chaque article que j’achète je paie cinq pour cent deux euros par transaction.", "fr"),
    ("Si me compran algo pago cinco por ciento dos euros por operación.", "es"),
    ("Se comprano sul sito pago il cinque per cento due euro a transazione.", "it"),
    ("Quando compram pelo site pago cinco por cento e dois reais por transação.", "pt"),
    ("Sur chaque article que j’achète je paie cinq pour cent deux euros.", "fr"),
    ("Se comprano sul sito pago il cinque per cento due euro.", "it"),
    ("Quand je vends, c'est cinq pour cent deux euros de plus.", "fr"),
    ("Cuando vendo, son cinco por ciento dos euros adicionales.", "es"),
    ("Quando vendo, sono cinque per cento due euro in più.", "it"),
    ("Quando vendo, são cinco por cento e dois reais a mais.", "pt"),
])
def test_a_per_cent_and_a_fee_stay_a_per_cent_and_a_fee(text, lang, small_as_words):
    """A commission of five per cent plus two euros came out "5 pour 102
    euros": a hundred of a price is only where selling or buying was named
    and no fee, before the per cent or right after the amount."""
    digit = {"cinq": "5", "cinco": "5", "cinque": "5", "neuf": "9"}
    said = next((word for word in text.split() if word in digit), None)
    expected = text if small_as_words or said is None else text.replace(said, digit[said], 1)
    assert to_digits(text, lang, small_as_words) == expected


@pytest.mark.parametrize("small_as_words", [False, True])
@pytest.mark.parametrize("text, lang, expected", [
    ("Il mio Galaxy 7 per cento venti euro", "it", "Il mio Galaxy 7 per cento venti euro"),
    ("J'ai eu mon iPhone 12 pour cent vingt euros.", "fr",
     "J'ai eu mon iPhone 12 pour cent vingt euros."),
    ("J'ai payé mon iPhone 12 pour cent vingt euros.", "fr",
     "J'ai payé mon iPhone 12 pour cent vingt euros."),
    ("Pagué el iPhone 12 por ciento veinte euros.", "es",
     "Pagué el iPhone 12 por ciento veinte euros."),
    ("Paguei pelo Pixel 7 por cento e vinte reais.", "pt",
     "Paguei pelo Pixel 7 por cento e vinte reais."),
])
def test_with_no_sale_or_fee_said_a_price_or_a_per_cent_stays_as_said(text, lang, expected,
                                                                      small_as_words):
    """A price or a per cent and an amount: written as said, neither joined
    into a sum nobody said nor split into "cent 20 euros", which reads as a
    per cent and twenty euros."""
    assert to_digits(text, lang, small_as_words) == expected


@pytest.mark.parametrize("text, lang, expected", [
    ("Tu sei bravo e hai sei gatti", "it", "Tu sei bravo e hai 6 gatti"),
    ("Sei sicuro? Dove sei? Alle sei di sera", "it", "Sei sicuro? Dove sei? Alle 6 di sera"),
    ("Non sei solo, ci sei", "it", "Non sei solo, ci sei"),
    ("Sei virgola cinque. Sei per cento", "it", "6,5. 6 per cento"),
    ("Tu sei per cento giorni qui", "it", "Tu sei per 100 giorni qui"),
    ("Che sei sicuro? Forse sei stanco", "it", "Che sei sicuro? Forse sei stanco"),
    # After a word that goes with either, a decimal or per cent makes it six.
    ("Direi che sei per cento è troppo", "it", "Direi che 6 per cento è troppo"),
    ("Forse sei virgola cinque", "it", "Forse 6,5"),
    ("Ho detto sette non sei per cento", "it", "Ho detto 7 non 6 per cento"),
    ("Non sei virgola cinque ma sette", "it", "Non 6,5 ma 7"),
    # But not a per cent that counts something: for a hundred days.
    ("So che sei per cento giorni in Italia", "it", "So che sei per 100 giorni in Italia"),
    ("So che sei per cento notti a Roma", "it", "So che sei per 100 notti a Roma"),
    ("So che sei per cento venti giorni a Roma", "it", "So che sei per 120 giorni a Roma"),
    ("Non sei per cento notti a Roma", "it", "Non sei per 100 notti a Roma"),
    ("Tu non sei sicuro", "it", "Tu non sei sicuro"),
    # A hundred counts in the plural: "ora" is now, "anno su anno" year on year.
    ("Sei per cento ora e sette per cento domani", "it",
     "6 per cento ora e 7 per cento domani"),
    ("Sei per cento anno su anno", "it", "6 per cento anno su anno"),
    ("Quoi de neuf ? Il est neuf heures", "fr", "Quoi de neuf ? Il est 9 heures"),
    ("Quantos filhos? Tenho sete", "pt", "Quantos filhos? Tenho 7"),     # thirst is "sede"
    ("Gib acht, es ist acht Uhr", "de", "Gib acht, es ist 8 Uhr"),
])
def test_number_words_that_are_everyday_words_stay_words_there(text, lang, expected):
    """"Tu sei bravo" (you are good) came out "Tu 6 bravo": text2num reads
    every one as a number."""
    assert to_digits(text, lang) == expected


def test_per_cent_after_a_small_number_kept_as_a_word_stays_words():
    assert to_digits("cinq pour cent", "fr", small_as_words=True) == "cinq pour cent"
    assert to_digits("cinco por ciento", "es", small_as_words=True) == "cinco por ciento"


@pytest.mark.parametrize("small_as_words", [False, True])
@pytest.mark.parametrize("text, lang, expected, small_expected", [
    ("Sette per cento e nove per cento", "it", "7 per cento e 9 per cento",
     "Sette per cento e nove per cento"),
    ("Sete por cento e nove por cento", "pt", "7 por cento e 9 por cento",
     "Sete por cento e nove por cento"),
    ("cinque per cento e due per cento", "it", "5 per cento e due per cento",
     "cinque per cento e due per cento"),
    ("Direi che sei per cento e due per cento", "it", "Direi che 6 per cento e due per cento",
     "Direi che sei per cento e due per cento"),
    ("(5 per cento e due per cento)", "it", "(5 per cento e due per cento)",
     "(5 per cento e due per cento)"),
    ("(5 pour cent et deux pour cent)", "fr", "(5 pour cent et deux pour cent)",
     "(5 pour cent et deux pour cent)"),
    ("(5 por ciento y dos por ciento)", "es", "(5 por ciento y dos por ciento)",
     "(5 por ciento y dos por ciento)"),
    ("(5 por cento e dois por cento)", "pt", "(5 por cento e dois por cento)",
     "(5 por cento e dois por cento)"),
    ("-5 per cento e due per cento", "it", "-5 per cento e due per cento",
     "-5 per cento e due per cento"),
    ("+5 pour cent et deux pour cent", "fr", "+5 pour cent et deux pour cent",
     "+5 pour cent et deux pour cent"),
    ("−5 por ciento y dos por ciento", "es", "−5 por ciento y dos por ciento",
     "−5 por ciento y dos por ciento"),
    ("vingt neuf pour cent deux fois", "fr", "29 pour cent deux fois",
     "29 pour cent deux fois"),
])
def test_two_per_cents_in_a_row_stay_two(text, lang, expected, small_expected, small_as_words):
    """Text2num read the first "cento" as a hundred and joined the next
    number to it: "5 per 102 per cento"."""
    assert to_digits(text, lang, small_as_words) == (small_expected if small_as_words
                                                     else expected)


@pytest.mark.parametrize("small_as_words", [False, True])
@pytest.mark.parametrize("text, lang, expected, small_expected", [
    ("Il cinque per cento una volta al mese", "it", "Il 5 per cento una volta al mese",
     "Il cinque per cento una volta al mese"),
    ("cinq pour cent deux fois par an", "fr", "5 pour cent deux fois par an",
     "cinq pour cent deux fois par an"),
    ("cinco por ciento dos veces al año", "es", "5 por ciento dos veces al año",
     "cinco por ciento dos veces al año"),
    ("cinco por cento duas vezes por ano", "pt", "5 por cento duas vezes por ano",
     "cinco por cento duas vezes por ano"),
    ("il sei per cento sei mesi dopo", "it", "il 6 per cento 6 mesi dopo",
     "il sei per cento sei mesi dopo"),
])
def test_a_number_after_a_per_cent_isnt_joined_to_it(text, lang, expected, small_expected,
                                                     small_as_words):
    """"Il cinque per cento una volta al mese" came out "per 101 volta"."""
    assert to_digits(text, lang, small_as_words) == (small_expected if small_as_words
                                                     else expected)


@pytest.mark.parametrize("small_as_words", [False, True])
@pytest.mark.parametrize("text, lang, expected", [
    ("Sei virgola 25", "it", "6,25"),
    ("Tre virgola 25", "it", "3,25"),
    ("Três vírgula 25", "pt", "3,25"),
    ("Il fait trois virgule 25 degrés", "fr", "Il fait 3,25 degrés"),
])
def test_a_decimal_is_digits_whatever_its_whole_number(text, lang, expected, small_as_words):
    """With small numbers as words, a whole number below 10 stayed a word
    beside the digits the engine wrote: "Tre virgola 25"."""
    assert to_digits(text, lang, small_as_words) == expected


def test_a_parser_error_on_a_decimal_word_leaves_the_numbers_already_written(monkeypatch):
    """The whole number of a split decimal is asked about on its own after
    the dictation was read: an error there must cost nothing either."""
    import text_to_num
    read = text_to_num.alpha2digit

    def fails_on_the_word_alone(text, lang, **kwargs):
        if text == "tre":
            raise ValueError("tre")
        return read(text, lang, **kwargs)

    monkeypatch.setattr(text_to_num, "alpha2digit", fails_on_the_word_alone)
    assert to_digits("Fa tre virgola 25 gradi e dodici gatti", "it", small_as_words=True) == (
        "Fa tre virgola 25 gradi e 12 gatti")


def test_an_unsupported_language_is_left_alone():
    assert "ja" not in SUPPORTED_LANGUAGES
    assert to_digits("three cats", "ja") == "three cats"
    assert to_digits("three cats", "") == "three cats"


def test_a_region_code_still_counts():
    """"en_US" or "pt-BR" from a locale is English or Portuguese."""
    assert to_digits("three cats", "en_US") == "3 cats"
    assert to_digits("três gatos", "pt-BR") == "3 gatos"


def test_off_by_default():
    assert config.Settings().numbers_as_digits is False
    assert config.Settings().numbers_small_as_words is False


def _prepare(monkeypatch, mode, raw="i have three cats and twenty five chickens"):
    monkeypatch.setattr(live, "numbers_mode", mode)
    monkeypatch.setattr(live, "numbers_language", "en")
    monkeypatch.setattr(live, "words", [])
    monkeypatch.setattr(live, "remove_fillers", False)
    monkeypatch.setattr(live, "ai_corrections", False)
    monkeypatch.setattr(live, "swiss_spelling", False)
    return dictation_text.prepare_text(raw, smart_quotes=True, auto_period=True, auto_space=False, settings=live)


def test_dictation_uses_digits_when_on(monkeypatch):
    assert _prepare(monkeypatch, "all") == "I have 3 cats and 25 chickens."


def test_dictation_keeps_small_numbers_as_words_when_asked(monkeypatch):
    assert _prepare(monkeypatch, "small_as_words") == "I have three cats and 25 chickens."


@pytest.mark.parametrize("raw, typed", [
    ("Open parenthesis nine close parenthesis milk, open parenthesis ten close parenthesis eggs",
     "(9) milk, (10) eggs."),
    ("Milk, open parenthesis ten close parenthesis eggs", "Milk, (10) eggs."),
    ("Open parenthesis twenty close parenthesis milk, open parenthesis twenty-one close "
     "parenthesis eggs", "(20) milk, (21) eggs."),
])
def test_a_list_numbered_in_words_keeps_its_commas_as_digits(monkeypatch, raw, typed):
    assert _prepare(monkeypatch, "all", raw) == typed


@pytest.mark.parametrize("mode, raw, typed", [
    ("all", "twenty press tab three", "20\t3."),
    ("small_as_words", "twenty press tab three", "20\tthree."),
    ("all", "one hundred press tab press tab twenty", "100\t\t20."),
    ("small_as_words", "one hundred press tab press tab twenty", "100\t\t20."),
])
def test_numbers_either_side_of_a_said_tab_stay_apart(monkeypatch, mode, raw, typed):
    """Two columns, never one number: "twenty", a Tab, "three" isn't 23."""
    assert _prepare(monkeypatch, mode, raw) == typed


def test_dictation_is_unchanged_when_off(monkeypatch):
    assert "three" in _prepare(monkeypatch, None)


def test_settings_pick_the_mode_and_language(monkeypatch):
    # Put back whatever the other tests expect once this one is done.
    monkeypatch.setattr(live, "numbers_mode", None)
    monkeypatch.setattr(live, "numbers_language", "en")
    monkeypatch.setattr(live, "ai_engine", None)
    cfg = config.Settings()
    cfg.numbers_as_digits = True
    cfg.dictation_language = "de"
    live.apply(cfg)
    assert live.numbers_mode == "all"
    assert live.numbers_language == "de"
    cfg.numbers_small_as_words = True
    live.apply(cfg)
    assert live.numbers_mode == "small_as_words"
    cfg.numbers_as_digits = False
    live.apply(cfg)
    assert live.numbers_mode is None


def test_preferences_has_one_numbers_dropdown_over_both_settings():
    """The tickbox with two choices under it became one dropdown (0.16
    simplicity review); the two settings keep their meaning."""
    from tuxtalk.prefs.text import NUMBER_CHOICES, TextTab, number_choice
    assert number_choice({}) == "written"
    assert number_choice({"numbers_as_digits": True}) == "digits"
    assert number_choice({"numbers_as_digits": True, "numbers_small_as_words": True}) == "from-ten"
    # Off with one-to-nine remembered: shown as off, and the choice is kept for later.
    assert number_choice({"numbers_as_digits": False, "numbers_small_as_words": True}) == "written"
    assert NUMBER_CHOICES["written"][2] is None

    changes = []

    class Stub:
        config = {"numbers_as_digits": False, "numbers_small_as_words": True}

        def update_config(self, key, value):
            changes.append((key, value))

    from gi.repository import Gtk
    grid = Gtk.Grid()
    assert TextTab._numbers_option(Stub(), grid, 0) == 1
    combo = grid.get_child_at(1, 0)
    assert combo.get_active_id() == "written"
    combo.set_active_id("digits")
    assert changes == [("numbers_as_digits", True), ("numbers_small_as_words", False)]
    changes.clear()
    combo.set_active_id("written")
    assert changes == [("numbers_as_digits", False)]
