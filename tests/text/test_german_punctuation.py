"""Spoken punctuation in German, with voice commands said in German
(command_language "de"): "Komma", "Punkt", "neue Zeile" and the rest
become marks, while the same words used in an ordinary German sentence
("auf den Punkt", "Punkt 12 Uhr") stay words."""
import functools

import pytest

from tuxtalk.text.normalize import LINE_BREAK, normalize_text
from tuxtalk.text.word_cases import lowercased


@pytest.mark.parametrize("said, typed", [
    ("Hallo Komma wie geht es dir Fragezeichen", "Hallo, wie geht es dir?"),
    ("Das ist gut Punkt", "Das ist gut."),
    # The engine's own period before a spoken one isn't doubled.
    ("Das ist gut. Punkt.", "Das ist gut."),
    ("Hallo Ausrufezeichen", "Hallo!"),
    ("Ja Punkt nein Fragezeichen", "Ja. Nein?"),
    ("Bitte Doppelpunkt alles", "Bitte: alles."),
    ("Erstens Strichpunkt zweitens", "Erstens; zweitens."),
    ("Erstens Semikolon zweitens", "Erstens; zweitens."),
    ("Grüß Gott Beistrich wie geht's", "Grüß Gott, wie geht's."),
    ("Klammer auf siehe oben Klammer zu", "(Siehe oben)."),
    ("Liste eckige Klammer auf eins eckige Klammer zu", "Liste [eins]."),
    ("Max Bindestrich Moritz", "Max-Moritz."),
    ("Punkt Punkt Punkt das war's", "… Das war's."),
    # A capital after a full stop, umlauts included.
    ("gut Punkt über alles", "Gut. Über alles."),
    ("Liebe Anna Komma neue Zeile wie geht es dir", f"Liebe Anna,{LINE_BREAK}Wie geht es dir."),
    ("Erster Teil neuer Absatz zweiter Teil",
     f"Erster Teil.{LINE_BREAK}{LINE_BREAK}Zweiter Teil."),
    # English stays understood.
    ("Hallo comma wie geht es", "Hallo, wie geht es."),
])
def test_german_spoken_marks_become_marks(said, typed):
    assert normalize_text(said, lang="de") == typed


@pytest.mark.parametrize("said, typed", [
    ("In Klammer auf. Fünf Klammer zu sehen Sie ein Beispiel.", "In (Fünf) sehen Sie ein Beispiel."),
    ("In Klammer auf, fünf, Klammer zu, sehen Sie ein Beispiel.",
     "In (fünf), sehen Sie ein Beispiel."),
    ("Liste eckige Klammer auf. eins, eckige Klammer zu", "Liste [eins]."),
    # A full stop said inside the brackets is the user's own: it stays.
    ("Klammer auf siehe oben Punkt Klammer zu", "(Siehe oben.)"),
    # A dot that starts something isn't a pause.
    ("Siehe Klammer auf.5 Klammer zu", "Siehe (.5)."),
    ("Siehe eckige Klammer auf.env eckige Klammer zu", "Siehe [.env]."),
])
def test_the_engines_pause_mark_beside_a_said_bracket_goes(said, typed):
    """A pause after "Klammer auf" is written as a period or comma there,
    which stayed inside the bracket: "In (. Fünf)" (#68)."""
    assert normalize_text(said, lang="de") == typed


@pytest.mark.parametrize("said, typed", [
    # As Parakeet wrote it for the report (#98).
    ("Das ist ein Test, Gedankenstrich. Er läuft, Klammer auf hoffentlich Klammer zu. "
     "Neuer Absatz. Ende.",
     f"Das ist ein Test – er läuft (hoffentlich).{LINE_BREAK}{LINE_BREAK}Ende."),
    ("Das ist ein Test. Gedankenstrich. Er läuft.", "Das ist ein Test – er läuft."),
    ("Das ist ein Test, Geviertstrich. Er läuft.", "Das ist ein Test — er läuft."),
    ("Max, Bindestrich, Moritz", "Max-Moritz."),
    # A noun and a name ("Anna") keep their capital.
    ("Das war knapp, Gedankenstrich. Anna kommt.", "Das war knapp – Anna kommt."),
    ("Drei Dinge, eckige Klammer auf, Brot, eckige Klammer zu", "Drei Dinge [Brot]."),
    ("Warte, Punkt Punkt Punkt. Gut.", "Warte… Gut."),
])
def test_the_engines_pause_marks_around_a_said_dash_or_bracket_go(said, typed):
    """A short pause at a command is written as a comma or period on either
    side of it, which stayed beside the mark: "Test, –. Er läuft, (…)"."""
    german = functools.partial(lowercased, nouns=True, english=False)
    assert normalize_text(said, lang="de", uncapitalise=german) == typed


@pytest.mark.parametrize("said, typed", [
    ("Liste, eckige Klammer auf 1, eckige Klammer auf 2, 3 eckige Klammer zu eckige Klammer zu",
     "Liste [1, [2, 3]]."),
    ("Milch, Klammer auf zwei Klammer zu Eier", "Milch, (zwei) Eier."),
    ("Name Gedankenstrich. Press tab Dann", "Name –\tDann."),
    ("Name press tab neue Zeile Smith", f"Name.\t{LINE_BREAK}Smith."),
    ("Name new line press tab Smith", f"Name.{LINE_BREAK}\tSmith."),
    # Words a said Tab parts stay apart, never one command.
    ("Name Frage press tab Zeichen weiter", "Name Frage\tZeichen weiter."),
    ("Neue press tab Zeile weiter", "Neue\tZeile weiter."),
])
def test_a_list_comma_and_a_said_tab_beside_a_german_bracket_or_dash_stay(said, typed):
    german = functools.partial(lowercased, nouns=True, english=False)
    assert normalize_text(said, lang="de", uncapitalise=german) == typed


@pytest.mark.parametrize("said, typed", [
    ("Name press tab Fragezeichen weiter", "Name\t? Weiter."),
    ("Name. Press tab Ausrufezeichen", "Name.\t!"),
    ("Press tab Fragezeichen", "\t?"),
    ("Name press tab. Fragezeichen", "Name\t?"),
    ("Name new line Fragezeichen weiter", f"Name.{LINE_BREAK}? Weiter."),
    ("Text new paragraph Ausrufezeichen", f"Text.{LINE_BREAK * 2}!"),
    # The engine's own, of a command said like a question, still goes.
    ("Name press tab? Weiter", "Name\tWeiter."),
    ("Name new line? Weiter", f"Name.{LINE_BREAK}Weiter."),
])
def test_a_german_question_or_exclamation_mark_said_after_a_tab_or_new_line_stays(said, typed):
    assert normalize_text(said, lang="de") == typed


def test_a_dash_on_a_line_of_its_own_starts_it():
    assert normalize_text("Erste neue Zeile Gedankenstrich neue Zeile Zweite", lang="de",
                          auto_period=False) == f"Erste{LINE_BREAK}–{LINE_BREAK}Zweite"


@pytest.mark.parametrize("said, typed", [
    ("Das bringt es auf den Punkt.", "Das bringt es auf den Punkt."),
    ("Komm endlich zum Punkt", "Komm endlich zum Punkt."),
    ("Das ist ein wichtiger Punkt", "Das ist ein wichtiger Punkt."),
    ("In diesem Punkt hast du recht", "In diesem Punkt hast du recht."),
    ("Punkt eins der Tagesordnung", "Punkt eins der Tagesordnung."),
    # The engine's small "punkt" gets the capital a German noun has.
    ("Um punkt 12 Uhr bin ich nach Hause gekommen.",
     "Um Punkt 12 Uhr bin ich nach Hause gekommen."),
    ("Wir sehen uns um Punkt zwölf", "Wir sehen uns um Punkt zwölf."),
    ("Wir brauchten drei Komma fünf Tage", "Wir brauchten drei Komma fünf Tage."),
    ("Eine Zahl ohne Komma", "Eine Zahl ohne Komma."),
    ("Da steht ein großes Fragezeichen dahinter", "Da steht ein großes Fragezeichen dahinter."),
    ("Ich brauche einen neuen Absatz im Text", "Ich brauche einen neuen Absatz im Text."),
    ("Punkt, Punkt, Komma, Strich, fertig ist das Mondgesicht.",
     "Punkt, Punkt, Komma, Strich, fertig ist das Mondgesicht."),
    # "wörtlich" after a pause, or "das Wort", types the mark's word itself.
    ("Schreib, wörtlich Komma bitte", "Schreib, Komma bitte."),
    ("Schreib das Wort Fragezeichen", "Schreib das Wort Fragezeichen."),
    # Compound words are never marks.
    ("Der Treffpunkt ist am Bahnhof", "Der Treffpunkt ist am Bahnhof."),
])
def test_german_sentences_keep_mark_words_as_words(said, typed):
    assert normalize_text(said, lang="de") == typed


@pytest.mark.parametrize("said, typed", [
    # Parakeet wrote these as two words for a real German speaker.
    ("Hallo, wie geht es dir? Frage Zeichen.", "Hallo, wie geht es dir?"),
    ("Hallo Komma wie geht es dir Frage Zeichen", "Hallo, wie geht es dir?"),
    ("Hallo Ausrufe Zeichen", "Hallo!"),
    ("Bitte Doppel Punkt alles", "Bitte: alles."),
    ("Max Binde Strich Moritz", "Max-Moritz."),
    ("Liebe Anna Komma Zeilen Umbruch wie geht es dir",
     f"Liebe Anna,{LINE_BREAK}Wie geht es dir."),
    ("Anführungs Zeichen unten Hallo Anführungs Zeichen oben", "\u201eHallo\u201c."),
    ("Warte Auslassungs Punkte gut", "Warte… Gut."),
])
def test_german_marks_the_engine_wrote_in_two_words_are_marks(said, typed):
    assert normalize_text(said, lang="de") == typed


@pytest.mark.parametrize("said, typed", [
    # "Doppel Punkt" ending the dictation: doubles, and a full stop.
    ("Wir spielen heute Doppel Punkt", "Wir spielen heute Doppel."),
    # Held as words when two-word too: "wörtlich", after an article, in a run.
    ("Schreib, wörtlich Doppel Punkt", "Schreib, Doppel Punkt."),
    ("wörtlich Punkt Punkt Punkt", "Punkt Punkt Punkt."),          # was "Punkt."
    ("Schreib das Wort Punkt Punkt Punkt", "Schreib das Wort Punkt Punkt Punkt."),
    ("den Doppel Punkt", "Den Doppel Punkt."),
    ("Punkt, Komma, Doppel Punkt", "Punkt, Komma, Doppel Punkt."),
    # Kept as words, both halves are nouns and keep their capitals.
    ("das frage zeichen ist falsch", "Das Frage Zeichen ist falsch."),
    ("Da steht ein großes Frage Zeichen dahinter", "Da steht ein großes Frage Zeichen dahinter."),
    # Only the compounds that aren't ordinary German as two words: a line
    # with a full stop, "high" with a comma, thoughts and a verb.
    ("Mach einen Strich Punkt", "Mach einen Strich."),
    ("Das ist hoch Komma aber gut", "Das ist hoch, aber gut."),
    ("In Gedanken strich sie über das Fell der Katze.",
     "In Gedanken strich sie über das Fell der Katze."),
    ("Diesen Gedanken strich er wieder.", "Diesen Gedanken strich er wieder."),
])
def test_two_words_that_are_ordinary_german_stay_words(said, typed):
    assert normalize_text(said, lang="de") == typed


def test_german_mark_words_wait_for_german_commands():
    """With the command language English, German words are dictation."""
    assert normalize_text("Hallo Komma wie geht es") == "Hallo Komma wie geht es."


@pytest.mark.parametrize("said, cleaned", [
    ("Ich wollte äh morgen kommen.", "Ich wollte morgen kommen."),
    ("Ähm, das passt.", "Das passt."),
    ("Wir öhm sehen uns.", "Wir sehen uns."),
    # German's doubled article is meant, and stays.
    ("Die Frau die die Zeitung liest.", "Die Frau die die Zeitung liest."),
])
def test_german_fillers_go_and_meant_doubles_stay(said, cleaned):
    from tuxtalk.text.cleanup import clean_fillers_and_repeats
    assert clean_fillers_and_repeats(said) == cleaned


@pytest.mark.parametrize("said, typed", [
    ("Er sagte Anführungszeichen unten Hallo Anführungszeichen oben und ging",
     "Er sagte „Hallo“ und ging."),
    ("Er sagte, Anführungszeichen auf, Hallo, Anführungszeichen zu.", "Er sagte, „Hallo“."),
    ("Gänsefüßchen auf Test Punkt Gänsefüßchen zu dann weiter", "„Test.“ dann weiter."),
    # Talked about, the word stays.
    ("Setz die Anführungszeichen richtig", "Setz die Anführungszeichen richtig."),
])
def test_german_quotes_are_typed_the_german_way(said, typed):
    assert normalize_text(said, lang="de") == typed


def test_english_quotes_stay_english_with_german_commands_on():
    assert normalize_text("He said open quote hello close quote", lang="de") == "He said “hello.”"


def test_without_smart_quotes_german_quotes_are_plain(monkeypatch):
    from tuxtalk.service import dictation_text, live_settings
    monkeypatch.setattr(live_settings, "command_language", "de")
    text = dictation_text.prepare_text(
        "Er sagte Anführungszeichen unten Hallo Anführungszeichen oben", smart_quotes=False,
        auto_period=True, auto_space=False, ai=False, settings=live_settings)
    assert text == 'Er sagte "Hallo".'


@pytest.mark.parametrize("said, typed", [
    # A mark said after a noun or a pronoun is a mark.
    ("Wie war die Woche Fragezeichen", "Wie war die Woche?"),
    ("Was machst du am Wochenende Fragezeichen", "Was machst du am Wochenende?"),
    ("Ich trinke das Wasser Punkt", "Ich trinke das Wasser."),
    ("Kommst du mit Fragezeichen", "Kommst du mit?"),
    ("Was ist das Fragezeichen", "Was ist das?"),
    ("Das kann nicht wahr sein Punkt", "Das kann nicht wahr sein."),
    # The verb or adverb that ends the clause is no adjective.
    ("Kannst du das machen Fragezeichen", "Kannst du das machen?"),
    ("Hast du das gesehen Fragezeichen", "Hast du das gesehen?"),
    ("Ich muss das noch erledigen Punkt", "Ich muss das noch erledigen."),
    ("Ich will einen haben Punkt", "Ich will einen haben."),
    ("Wir machen das morgen Punkt", "Wir machen das morgen."),
    ("Ich mag das hier Punkt", "Ich mag das hier."),
    ("Er sagt das immer Punkt", "Er sagt das immer."),
    ("Ich weiß das alles Punkt", "Ich weiß das alles."),
    ("Ich finde das super Punkt", "Ich finde das super."),
    ("Ist das ganz sicher Fragezeichen", "Ist das ganz sicher?"),
    ("Der ist super Ausrufezeichen", "Der ist super!"),
    # "ein", "ohne" and "mit" end a clause too.
    ("Fällt dir nichts ein Fragezeichen", "Fällt dir nichts ein?"),
    ("Schalte das Licht ein Punkt", "Schalte das Licht ein."),
    ("Geht das auch ohne Fragezeichen", "Geht das auch ohne?"),
    ("Kommst du mit Komma oder bleibst du", "Kommst du mit, oder bleibst du."),
    # A conjunction after it is no more of a noun.
    ("Es könnte sein Komma dass er kommt", "Es könnte sein, dass er kommt."),
    ("Sag es ihr Komma bitte", "Sag es ihr, bitte."),
    ("Ich mache das gerne Punkt", "Ich mache das gerne."),
    # Two marks with the engine's pause between them are both marks.
    ("Liebe Anna Komma, neue Zeile, wie geht es dir",
     f"Liebe Anna,{LINE_BREAK}Wie geht es dir."),
    ("Max Gedankenstrich Moritz", "Max – Moritz."),
    ("Gänsefüsschen auf Test Gänsefüsschen zu", "„Test“."),
])
def test_more_german_marks_said_as_commands(said, typed):
    assert normalize_text(said, lang="de") == typed


# Ordinary German sentences: every mark word in them is a word.
@pytest.mark.parametrize("said", [
    "Das Fragezeichen ist falsch.",
    "Das sind unsere Fragezeichen.",
    "Seine Fragezeichen sind berechtigt.",
    "Ein ganz wichtiger Punkt.",
    "Punkt für Punkt gehen wir vor.",
    "Ohne Auslassungspunkte geht es auch.",
    "Um Punkt zwanzig Uhr gehen wir.",
    "Punkt dreizehn Uhr treffen wir uns.",
    "Wir brauchten 12 Komma 5 Liter.",
    "Er setzte einen Doppelpunkt und machte weiter.",
    "Hier fehlt ein Bindestrich zwischen den Wörtern.",
    "Ich mag die neue Zeile im Gedicht.",
    "Setz einen neuen Absatz nach dem Titel.",
    "Mit diesem Semikolon bin ich nicht einverstanden.",
    "Das ist ein wichtiger Punkt.",
    "Da steht ein großes Fragezeichen.",
    "Der Komma-Fehler ist ärgerlich.",
    "Punkt-Abzug gibt es.",
    "Das schreibt man mit Bindestrich.",
    "In null Komma nichts war er da.",
    "Das ist der springende Punkt bei der Sache.",
    "Wir treffen uns um Punkt halb acht.",
    "Eine Zahl ohne Komma.",
    "Kein Komma hier.",
    "Punkt, Komma, Strich.",
])
def test_ordinary_german_sentences_stay_text(said):
    assert normalize_text(said, lang="de") == said


def test_a_german_quote_the_engine_wrote_keeps_the_space_after_it():
    assert normalize_text("Er sagte „Hallo“ und ging") == "Er sagte „Hallo“ und ging."


@pytest.mark.parametrize("said, cleaned", [
    ("ob sie sie kennt", "ob sie sie kennt"),
    ("Die Nummer ist zwei zwei fünf fünf", "Die Nummer ist zwei zwei fünf fünf"),
    ("Die Zahlen sind dreizehn dreizehn.", "Die Zahlen sind dreizehn dreizehn."),
    ("Die Zahlen sind zwanzig zwanzig.", "Die Zahlen sind zwanzig zwanzig."),
    ("Die Zahlen sind dreiundzwanzig dreiundzwanzig.",
     "Die Zahlen sind dreiundzwanzig dreiundzwanzig."),
])
def test_german_words_meant_twice_stay(said, cleaned):
    from tuxtalk.text.cleanup import clean_fillers_and_repeats
    assert clean_fillers_and_repeats(said) == cleaned


# From the release review: clauses that end in a verb, and mark words joined by
# "und", come out the same way every time.
@pytest.mark.parametrize("said, typed", [
    ("ob ich das schaffe Fragezeichen", "Ob ich das schaffe?"),
    ("dass ich das mache Punkt", "Dass ich das mache."),
    ("ob ich die nehme Fragezeichen", "Ob ich die nehme?"),
    ("Ich sage es ihr später Punkt", "Ich sage es ihr später."),
    ("Wenn Sie das brauchen Komma melden Sie sich", "Wenn Sie das brauchen, melden Sie sich."),
    ("Wenn wir das machen Komma dann klappt es", "Wenn wir das machen, dann klappt es."),
    ("Das ist gut Punkt ein Freund kommt", "Das ist gut. Ein Freund kommt."),
    ("Ich komme mit Punkt", "Ich komme mit."),
])
def test_a_clause_ending_in_a_verb_takes_the_mark(said, typed):
    assert normalize_text(said, lang="de") == typed


@pytest.mark.parametrize("said", [
    "Ich habe ein Fragezeichen und ein Ausrufezeichen gesehen.",
    "Eine Zahl ohne Komma und ohne Punkt.",
    "Schreib das mit Bindestrich und ohne Leerzeichen.",
    "Das ist die richtige neue Zeile für dich.",
    "Punkt eins der Tagesordnung.",
    "Er hat den letzten Punkt vergessen.",
    "Ich habe einen wichtigen Punkt vergessen.",
    "Zum letzten Punkt komme ich gleich.",
    "Mit dem neuen Komma ist es besser.",
    "Sein letzter Punkt war gut.",
    "Ihr letzter Punkt war gut.",
    "Ich bin um Punkt ein Uhr da.",
])
def test_mark_words_as_nouns_mid_sentence_stay_words(said):
    assert normalize_text(said, lang="de") == said


def test_a_mark_word_ending_the_dictation_is_the_mark():
    """What rules can't tell from a command: the command wins, and
    "wörtlich" types the word."""
    assert normalize_text("Das ist der letzte Punkt", lang="de") == "Das ist der letzte."
    assert normalize_text("Das ist der letzte, wörtlich Punkt", lang="de") == (
        "Das ist der letzte, Punkt.")


@pytest.mark.parametrize("said, typed", [
    ("Max Geviertstrich Moritz", "Max — Moritz."),
    ("Max Geviert Strich Moritz", "Max — Moritz."),
    # A word processor's soft line break is Shift+Enter: TuxTalk's line break.
    ("Erste Zeile weicher Zeilenumbruch zweite Zeile", f"Erste Zeile.{LINE_BREAK}Zweite Zeile."),
    # "wörtlich" types the words themselves, the verb small as German writes it.
    ("Schreib, wörtlich Tab drücken bitte", "Schreib, Tab drücken bitte."),
    ("Schreib. Wörtlich Geviertstrich", "Schreib. Geviertstrich."),
    # After a full stop, a sentence's first word gets its capital.
    ("Fertig. Wörtlich neue Zeile ist ein Befehl", "Fertig. Neue Zeile ist ein Befehl."),
    ("Schreib das Wort neue Zeile", "Schreib das Wort neue Zeile."),
    # English's words for it too, as at the end of a dictation (key_commands).
    ("Schreib literal Tab drücken bitte", "Schreib Tab drücken bitte."),
])
def test_german_dash_and_line_break_said_as_commands(said, typed):
    assert normalize_text(said, lang="de") == typed


@pytest.mark.parametrize("said", [
    # Said about the key, as "press the tab key" is in English.
    "Du musst die Tab-Taste drücken, um weiterzukommen.",
    "Ein Geviertstrich ist länger als ein Bindestrich.",
    "Du musst Tab drücken, um weiterzukommen.",
    "Man kann einfach Tab drücken.",
    "Mit Alt Tab drücken wechselst du das Fenster.",
    "Du könntest Tab drücken, um weiterzukommen.",
    "Wenn du Tab drücken willst, geht es weiter.",
    "Er wollte einen weichen Zeilenumbruch.",
    "Hier wäre weicher Umbruch sinnvoll.",
    "Er wollte einen weichen Umbruch.",
])
def test_german_sentences_about_dashes_tabs_and_breaks_stay_text(said):
    assert normalize_text(said, lang="de") == said


def test_tab_and_dash_words_wait_for_german_commands():
    assert normalize_text("Name Geviertstrich") == "Name Geviertstrich."


def test_die_woerter_in_a_sentence_stays():
    """Only "wörtlich", "das Wort" and "literal" type the mark's word; "die
    Wörter" is no such command, and isn't lost."""
    assert normalize_text("Ich kenne die Wörter Punkt und Komma", lang="de").startswith(
        "Ich kenne die Wörter")


@pytest.mark.parametrize("said, typed", [
    ("Liebe Anna Komma. Neue Zeile. Wie geht es dir", f"Liebe Anna,{LINE_BREAK}Wie geht es dir."),
    ("Hinweis Doppelpunkt. Snacks mitbringen", "Hinweis: Snacks mitbringen."),
    ("Liebe Anna Komma.", "Liebe Anna."),
])
def test_a_spoken_mark_isnt_lost_to_the_engine_s_period_after_it(said, typed):
    """CODE_HEALTH 138: the period the engine writes for a pause after "Komma"
    ate the comma ("Liebe Anna.")."""
    assert normalize_text(said, lang="de") == typed


@pytest.mark.parametrize("said, typed", [
    ("Liebe Anna, neue Zeile, danke für das Angebot.", f"Liebe Anna,{LINE_BREAK}Danke für das Angebot."),
    ("Sehr geehrte Frau Weber, neue Zeile, vielen Dank.",
     f"Sehr geehrte Frau Weber,{LINE_BREAK}Vielen Dank."),
    ("Bring Snacks mit, neue Zeile, und Getränke.", f"Bring Snacks mit.{LINE_BREAK}Und Getränke."),
])
def test_a_greeting_keeps_its_comma_before_a_new_line(said, typed):
    assert normalize_text(said, lang="de") == typed


def test_a_spoken_komma_before_german_quotes_isnt_lost():
    assert normalize_text("Liebe Anna Komma. „Wie geht es?“", lang="de").startswith("Liebe Anna, „")


@pytest.mark.parametrize("said, typed", [
    ("Das meine ich wörtlich Ausrufezeichen", "Das meine ich wörtlich!"),
    ("Hast du das wörtlich Komma oder nur sinngemäß gemeint",
     "Hast du das wörtlich, oder nur sinngemäß gemeint."),
    ("Ich zitiere wörtlich Doppelpunkt er sagte nein", "Ich zitiere wörtlich: er sagte nein."),
])
def test_woertlich_mid_sentence_is_the_everyday_word(said, typed):
    """"wörtlich" is also "literally": said in a sentence without a pause it
    stays, and the mark after it is the mark."""
    assert normalize_text(said, lang="de") == typed


@pytest.mark.parametrize("said, typed", [
    ("wörtlich Komma", "Komma."),
    ("Gut, wörtlich Komma", "Gut, Komma."),
    ("Gut. Wörtlich Punkt steht da", "Gut. Punkt steht da."),
    # "das Wort" types the word anywhere.
    ("Ich mag das Wort Komma", "Ich mag das Wort Komma."),
    # After a dash, said or written, or the engine's double space for a pause.
    ("Gut Gedankenstrich wörtlich Komma", "Gut \u2013 Komma."),
    ("Gut - wörtlich Komma bitte", "Gut - Komma bitte."),
    ("Gut  wörtlich Komma", "Gut Komma."),
    # The engine's comma for a pause after it, as English "literal, comma".
    ("Schreib, wörtlich, Komma bitte", "Schreib, Komma bitte."),
    ("Schreib literal, Komma bitte", "Schreib Komma bitte."),
    # Brackets too, as the Voice Commands list says.
    ("Gut, wörtlich Klammer auf bitte", "Gut, Klammer auf bitte."),
    ("wörtlich eckige Klammer zu", "Eckige Klammer zu."),
    ("Das Wort geschweifte Klammer auf ist lang", "Das Wort geschweifte Klammer auf ist lang."),
])
def test_woertlich_starting_or_after_a_pause_types_the_word(said, typed):
    assert normalize_text(said, lang="de") == typed


@pytest.mark.parametrize("said, typed", [
    ("Name press tab Gedankenstrich Wert", "Name\t– Wert."),
    ("Name press tab Geviertstrich Wert", "Name\t— Wert."),
    ("Erste neue Zeile Gedankenstrich zweite", "Erste." + LINE_BREAK + "– zweite."),
])
def test_a_dash_after_a_tab_or_line_break_keeps_it(said, typed):
    """The rules that space a dash took a tab or line break beside it,
    joining two fields or two lines."""
    assert normalize_text(said, lang="de") == typed


@pytest.mark.parametrize("said, line", [("neue Zeile", 1), ("neuer Absatz", 2)])
def test_woertlich_after_a_spoken_line_break_types_the_word(said, line):
    """A new line starts as a new dictation does: "wörtlich" there is the
    command, where it was typed as the word and the mark after it as a mark."""
    from tuxtalk.text.normalize import LINE_BREAK
    assert normalize_text(f"Gut {said} wörtlich Punkt reicht", lang="de") == (
        "Gut." + LINE_BREAK * line + "Punkt reicht.")


def test_a_mark_said_with_line_breaks_after_it_is_typed():
    """Three marks with the engine's pauses are the rhyme's words ("Punkt,
    Punkt, Komma, Strich"), but a line break isn't in any rhyme: "Komma, neue
    Zeile, neuer Absatz" types all three, as English does (CODE_HEALTH 140 e)."""
    from tuxtalk.text.normalize import LINE_BREAK
    assert normalize_text("Liebe Anna, Komma, neue Zeile, neuer Absatz.", lang="de") == (
        "Liebe Anna," + LINE_BREAK * 3)


def test_a_spoken_dash_loses_the_engines_pause_commas_in_german():
    assert normalize_text("Hallo, Gedankenstrich, Welt.", lang="de") == "Hallo – Welt."


def test_the_engines_comma_after_a_spoken_punkt_goes():
    """It typed "Ich bin fertig. , es ist Zeit.", as English did."""
    assert normalize_text("Ich bin fertig Punkt, es ist Zeit", lang="de") == (
        "Ich bin fertig. Es ist Zeit.")
