"""Voice edits that don't go to the AI (commands/voice_edit_rules.py).

The 1.5B model is unreliable at exact jobs: on two selected lines "Testing one,
two, three, four." / "Testing one, two, three." it wrote "DRYWALL ScreWz" for
all caps, never removed a comma, dropped the second line for "remove the word
testing", and could only say "No change" to "make this bold". So exact jobs
are done in code; formatting is the app's own shortcut, or an honest "can't".
"""
import time

import pytest

from tuxtalk.output import keyboard_layout as kl
from tuxtalk.commands import voice_edit_rules as r

RON = "Testing one, two, three, four.\nTesting one, two, three."


# --- done in code ----------------------------------------------------------------

@pytest.mark.parametrize("said", [
    "Make this all caps.", "Change this to all capital letters.", "All caps",
    "make it uppercase", "Put it in capitals.", "Uppercase this", "Capitalize everything.",
    "Please convert this to upper case.",
])
def test_all_caps_keeps_every_line(said):
    assert r.mechanical_edit(RON, said) == "TESTING ONE, TWO, THREE, FOUR.\nTESTING ONE, TWO, THREE."


@pytest.mark.parametrize("said", ["Make this lowercase.", "all lower case", "Change it to small letters."])
def test_lowercase(said):
    assert r.mechanical_edit("Call GEORGE Monday.", said) == "call george monday."


@pytest.mark.parametrize("said", ["Title case.", "Capitalize each word.", "Capitalize the first letter of every word"])
def test_title_case_leaves_the_rest_of_each_word_alone(said):
    assert r.mechanical_edit("order the iPhone case from NASA", said) == "Order The IPhone Case From NASA"
    assert r.mechanical_edit("don't stop", said) == "Don't Stop"


@pytest.mark.parametrize("said, out", [
    ("Remove the commas.", "Testing one two three four.\nTesting one two three."),
    ("Take out all the periods", "Testing one, two, three, four\nTesting one, two, three"),
    ("get rid of the punctuation", "Testing one two three four\nTesting one two three"),
])
def test_removing_punctuation(said, out):
    assert r.mechanical_edit(RON, said) == out


def test_numbers_keep_their_commas_and_decimal_points():
    assert r.mechanical_edit("It costs 1,250.50, plus tax.", "remove the commas") == "It costs 1,250.50 plus tax."
    assert r.mechanical_edit("Use 3.5 inch screws. Thanks.", "remove the periods") == "Use 3.5 inch screws Thanks"


def test_removing_dashes_takes_list_dashes_too():
    assert r.mechanical_edit("- Buy plywood\n- well-known brand", "remove the dashes") == "Buy plywood\nwell known brand"


@pytest.mark.parametrize("said", ["Remove the word testing.", "delete the word 'testing'", "Take out the word “Testing”"])
def test_removing_a_word_keeps_every_line_and_capitalises_the_new_start(said):
    assert r.mechanical_edit(RON, said) == "One, two, three, four.\nOne, two, three."


def test_removing_a_word_mid_sentence_tidies_the_spaces():
    assert (r.mechanical_edit("We really need the really big van.", "remove the word really")
            == "We need the big van.")
    assert r.mechanical_edit("Wait, so we go.", "remove the word so") == "Wait, we go."


def test_removing_a_phrase():
    assert r.mechanical_edit("Call George, you know, after lunch.", "remove the words you know") == "Call George, after lunch."


@pytest.mark.parametrize("said", ["Remove the bullets.", "take out the bullet points", "remove the numbering"])
def test_removing_bullets_and_numbering(said):
    text = "- Buy plywood\n2. Call George\n  * Order 3.5 inch screws\n• Paint\n10) Sand"
    assert r.mechanical_edit(text, said) == "Buy plywood\nCall George\n  Order 3.5 inch screws\nPaint\nSand"


def test_a_word_that_isnt_there_goes_to_the_ai():
    assert r.mechanical_edit(RON, "remove the word plywood") is None


def test_only_whole_words_are_removed():
    assert r.mechanical_edit("The theme is there.", "remove the word the") == "Theme is there."


@pytest.mark.parametrize("said", [
    "Make this more formal.", "Add an exclamation point.",
    "Remove the word testing and make it formal", "capitalize this sentence", "Shorten this.",
])
def test_everything_else_goes_to_the_ai(said):
    assert r.mechanical_edit(RON, said) is None


# --- formatting ----------------------------------------------------------------------

@pytest.mark.parametrize("said, keys", [
    ("Make this bold.", ["bold"]),
    ("Bold this", ["bold"]),
    ("Make this italics.", ["italic"]),
    ("italicize it", ["italic"]),
    ("Underline this.", ["underline"]),
    ("Make it bold and italic", ["bold", "italic"]),
    ("Put this in bold, please.", ["bold"]),
    ("Make the text bold and underlined.", ["bold", "underline"]),
])
def test_bold_italic_underline_are_shortcuts(said, keys):
    assert r.formatting(said) == keys


@pytest.mark.parametrize("said", [
    "Make this text larger.", "Make the font bigger", "Change the color to red.",
    "make it smaller", "Change the font.", "Highlight this", "Strike through this.",
    "Make it size 14", "Center this.",
])
def test_other_formatting_is_an_honest_cant(said):
    assert r.formatting(said) == r.CANT_FORMAT


@pytest.mark.parametrize("said", [
    "Make this sound bold and confident.", "Make this more formal.", "Change red to blue.",
    "Make this bold and more formal", "Make it longer", "Title case.",
])
def test_wording_requests_are_not_formatting(said):
    assert r.formatting(said) is None


@pytest.mark.parametrize("cls, ok", [
    ("libreoffice-writer", True), ("soffice", True), ("org.libreoffice.LibreOffice", True),
    ("ONLYOFFICE-desktopeditors", True), ("abiword", True),
    ("org.kde.kwrite", False), ("firefox", False), ("betterbird", False), (None, False),
])
def test_shortcuts_are_sent_only_to_word_processors(cls, ok):
    from tuxtalk.desktop.window_classes import is_word_processor
    assert is_word_processor(cls) is ok


# --- which instructions may change the lines -----------------------------------------

@pytest.mark.parametrize("said", [
    "Make a bulleted list.", "Make a numbered list", "Join these into one paragraph.",
    "Shorten this.", "Summarize this", "Turn this into an email", "Split this into sentences",
    "Sort these alphabetically",
])
def test_layout_changes_may_change_the_lines(said):
    assert r.keeps_lines(said) is False


@pytest.mark.parametrize("said", [
    "Make this more formal.", "Add an exclamation point.", "Fix the grammar",
    "Translate this to Spanish.", "Remove the bullets",
])
def test_other_edits_keep_the_lines(said):
    assert r.keeps_lines(said) is True


# --- shortcut keys on the active keyboard layout --------------------------------------

def test_shortcut_keys_on_us_qwertz_and_azerty(monkeypatch):
    for layout in [("us", "", ""), ("de", "", ""), ("fr", "", "")]:
        monkeypatch.setattr(kl, "active_layout", lambda layout=layout: layout)
        assert [kl.shortcut_keycode(c) for c in "biu"] == [48, 23, 22]


def test_shortcut_keys_follow_dvorak(monkeypatch):
    """Dvorak's B is where QWERTY has N: the US key there would be Ctrl+X, cut."""
    monkeypatch.setattr(kl, "active_layout", lambda: ("us", "dvorak", ""))
    assert kl.shortcut_keycode("b") == 49


def test_a_layout_without_latin_letters_uses_the_us_keys(monkeypatch):
    monkeypatch.setattr(kl, "active_layout", lambda: ("ru", "", ""))
    assert kl.shortcut_keycode("b") == 48
    monkeypatch.setattr(kl, "active_layout", lambda: None)
    assert kl.shortcut_keycode("u") == 22


# --- lists, indents and deleting -----------------------------------------------------------
# The AI makes "make this a bulleted list" numbered, changes nothing for "add an
# indent", and answers "delete this" with "None.", so these are done in code.

TWO = "Testing one, two, three, four, five.\nTesting one two three four five six."


@pytest.mark.parametrize("said", ["Make this a bulleted list.", "bullet points", "Turn this into a bullet list",
                                  "Add bullets"])
def test_a_bulleted_list_of_lines_is_made_in_code(said):
    assert r.mechanical_edit(TWO, said) == ("- Testing one, two, three, four, five.\n"
                                            "- Testing one two three four five six.")


@pytest.mark.parametrize("said", ["Make this a numbered list.", "Number these lines", "numbered list"])
def test_a_numbered_list_replaces_bullets(said):
    assert r.mechanical_edit("- Buy plywood\n\n- Call George", said) == "1. Buy plywood\n\n2. Call George"


def test_one_paragraph_into_a_list_needs_the_ai():
    assert r.mechanical_edit("Buy plywood. Call George.", "make this a bulleted list") is None


@pytest.mark.parametrize("said", ["Indent this.", "Add an indent.", "indent these lines"])
def test_indenting(said):
    assert r.mechanical_edit("One\n\n  Two", said) == "    One\n\n      Two"


@pytest.mark.parametrize("said", ["Remove the indent.", "unindent this", "outdent", "remove the indentation"])
def test_removing_the_indent(said):
    assert r.mechanical_edit("    One\n\tTwo", said) == "One\nTwo"


def test_removing_the_indent_takes_off_one_level():
    """Undoes "indent this": nested lines keep their place under the others."""
    assert r.mechanical_edit("        One\n    Two\n  Three\n\t\tFour", "unindent this") == \
        "    One\nTwo\nThree\n\tFour"


@pytest.mark.parametrize("said, yes", [
    ("Delete this.", True), ("remove it", True), ("Erase all of this", True), ("delete everything", True),
    ("Get rid of this.", True), ("Delete the selection", True),
    ("Delete the last sentence.", False), ("Cut this", False), ("Remove the commas", False), ("delete the word testing", False),
])
def test_deleting_the_selection(said, yes):
    assert r.is_delete(said) is yes


@pytest.mark.parametrize("said, lang", [
    ('delete "everything"', "en"), ("Delete everything, «please»", "en"), ("remove `it`", "en"),
    ("make the title say “Hello”", "en"), ("delete everything”", "en"), ("‘Delete it’", "en"),
    ("lösch „alles“", "de"), ("lösch alles“", "de"), ("borra “todo”", "es"),
    ("borra todo, «por favor»", "es"), ("borra«todo»el texto", "es"), ('borra"todo"el texto', "es"),
    ("borra«todo»por favor", "es"), ("borra`todo`el texto", "es"), ("Borra todo»", "es"),
    ("delete “everything”, por favor", "es"), ("borra “todo”?", "es"),
    ("borra «todo»; please", "es"), ("«quita la palabra prueba»", "es"),
    ('remove the word "please" and make it bold', "en"),
])
def test_an_instruction_with_a_quote_in_it_is_no_edit(said, lang):
    """Quoted, a change may be named, not asked for, and a stray quote the
    engine added can't be told from one: "edit that" types the words, and
    the editing key leaves the selection as it is, with no AI to rewrite it.
    Only quotes around the words a removal takes out are no quote."""
    edit = {"en": "Edit that", "de": "Bearbeite das", "es": "Edita eso"}[lang]
    assert r.spoken_edit(f"{edit}, {said}", lang) is None
    assert r.asked_instead(said, lang)
    assert r.named_or_asked(said, lang)


def test_a_quoted_word_to_take_out_is_still_taken_out():
    assert r.spoken_edit("Edit that, remove the word «please»") == "remove the word «please»"
    assert r.mechanical_edit("Say please now", "remove the word «please»") == "Say now"
    assert not r.named_or_asked("remove the word «please»", "en")


@pytest.mark.parametrize("said, lang, refused", [
    ("Delete everything?", "en", True), ("Delete it, please?", "en", True),
    ("¿Borra todo?", "es", True), ("¿Por favor, borra todo?", "es", True),
    ("Alles löschen?", "de", True), ("Удали всё?", "ru", True),
    ("¿Quita la palabra prueba?", "es", True), ("Remove the word «please»?", "en", True),
    ("Can you delete this?", "en", True), ("Please can you delete this?", "en", True),
    ("Can you remove the word please?", "en", True),
    ("Can you make it shorter?", "en", False), ("¿Puedes hacerlo más corto?", "es", False),
    ("Make it shorter?", "en", False), ("Delete everything", "en", False),
    ("Borra todo.", "es", False),
])
def test_the_editing_key_refuses_a_deletion_asked_about(said, lang, refused):
    """Asked, a deletion or a removal may be a question about one, and the
    AI given it could empty the selection, "can you" or not ("Can you
    remove the word please?" read as "remove the word" deleted it all);
    any other question asks for a change."""
    assert r.named_or_asked(said, lang) is refused


@pytest.mark.parametrize("said, lang", [
    ("Rendilo un po’ più corto.", "it"), ("Make the players’ names bold", "en"),
    ("Change James' name to John", "en"),
])
def test_an_apostrophe_after_a_word_is_no_quote_for_an_edit(said, lang):
    """Italian's "un po'" and a plural's possessive are words."""
    edit = {"en": "Edit that", "it": "Modifica questo"}[lang]
    assert not r.named_or_asked(said, lang)
    assert r.spoken_edit(f"{edit}, {said}", lang) == said


@pytest.mark.parametrize("said", ["Edit that, can you delete this?",
                                  "Edit that, please can you delete this?"])
def test_a_deletion_asked_for_after_edit_that_is_typed(said):
    """"Edit that" reads a deletion asked about as the editing key does: its
    words are typed, where it selected the text and then refused."""
    assert r.spoken_edit(said) is None


@pytest.mark.parametrize("text, instruction, lang, after", [
    ("Say `ls` now", "remove the word `ls`", "en", "Say now"),
    ("The players’ names", "remove the word players’", "en", "The names"),
    ("Mira «esto» ya", "quita la palabra «esto»", "es", "Mira ya"),
    ("Mira «esto» ya", "quita la palabra esto", "es", "Mira ya"),
    ("«Esto» es todo.", "quita la palabra «esto»", "es", "Es todo."),
    ("Use C++ here", "remove the word C++", "en", "Use here"),
    ("Say hello world now", "Remove the phrase «hello, world»", "en", "Say now"),
    ("Say one two now", "Remove the phrase «one  two»", "en", "Say now"),
])
def test_a_word_taken_out_leaves_no_empty_quotes(text, instruction, lang, after):
    """The quotes around the words to take out ask for nothing more."""
    assert not r.named_or_asked(instruction, lang)
    assert r.mechanical_edit(text, instruction, lang) == after


def test_a_long_run_of_quotes_after_a_word_to_take_out_stays_quick():
    start = time.perf_counter()
    assert r.mechanical_edit("Say a now", "remove the word a" + "«" * 30000 + "b") is None
    assert time.perf_counter() - start < 1


# --- only what was asked about changes ---------------------------------------------------

def test_removing_an_opening_word_capitalises_only_the_word_after_it():
    """Not every lowercase sentence start on the line ("IPhone")."""
    assert (r.mechanical_edit("Testing this. iPhone is great.", "remove the word testing")
            == "This. iPhone is great.")
    assert (r.mechanical_edit("Testing that, e.g. apples work.", "remove the word testing")
            == "That, e.g. apples work.")


@pytest.mark.parametrize("text, said, out", [
    ("Testing 3 times over.", "remove the word testing", "3 times over."),
    ("Um, 2 of them came.", "remove the word um", "2 of them came."),
])
def test_a_number_after_the_removed_word_leaves_the_next_word_alone(text, said, out):
    """Not the first letter after the number ("3 Times over.")."""
    assert r.mechanical_edit(text, said) == out


def test_lines_without_the_word_are_left_exactly_as_they_were():
    assert (r.mechanical_edit("Testing one\nkeep  this , line\n: label here", "remove the word testing")
            == "One\nkeep  this , line\n: label here")


def test_lines_without_the_mark_are_left_exactly_as_they_were():
    assert r.mechanical_edit("a, b\nx  y : z", "remove the commas") == "a b\nx  y : z"


@pytest.mark.parametrize("said", [
    "Make this red.", "make it blue", "Make the text green.", "Make it 14 point.",
    "make this 12pt", "Make it 16-point font.", "Make it red and bold.",
])
def test_a_colour_or_point_size_is_an_honest_cant(said):
    """"Make this red" must not go to the AI, which rewords the selection."""
    assert r.formatting(said) == r.CANT_FORMAT


@pytest.mark.parametrize("said", [
    "Change red to blue.", "Add an exclamation point.", "Make it say red.", "Make this point clearer.",
])
def test_colour_and_point_words_about_the_wording_still_go_to_the_ai(said):
    assert r.formatting(said) is None


# --- two changes at once (0.15.1) --------------------------------------------------------

@pytest.mark.parametrize("said, steps", [
    ("make it formal and remove the commas", ["make it formal", "remove the commas"]),
    ("Remove the commas, then make it all caps.", ["Remove the commas", "make it all caps"]),
    ("translate it to Spanish and then make it shorter",
     ["translate it to Spanish", "make it shorter"]),
    ("make it formal, remove the commas and add a title",
     ["make it formal", "remove the commas", "add a title"]),
    # One instruction, even with "and" in it: the second part isn't a command.
    ("make it shorter and simpler", ["make it shorter and simpler"]),
    ("remove the commas and periods", ["remove the commas and periods"]),
    ("make it sound friendly and professional", ["make it sound friendly and professional"]),
    ("replace cats and dogs with pets", ["replace cats and dogs with pets"]),
    # Quoted, it's what to take out.
    ('remove the phrase "come and remove the commas"',
     ['remove the phrase "come and remove the commas"']),
    ('remove the word "come" and remove the commas',
     ['remove the word "come"', "remove the commas"]),
    ("make it formal", ["make it formal"]),
    # Keys pressed in the app (bold, Delete) can't follow a rewrite: one step.
    ("make it bold and remove the commas", ["make it bold and remove the commas"]),
    ("remove the commas and delete it", ["remove the commas and delete it"]),
])
def test_split_steps(said, steps):
    from tuxtalk.commands.voice_edit_rules import split_steps
    assert split_steps(said) == steps


def test_french_text_loses_its_no_break_spaces_with_the_marks():
    """Said in English too: what the text holds decides, not the language."""
    assert r.mechanical_edit("«\u00a0Oui\u202f!\u00a0» Ça\u00a0?", "remove the punctuation") == (
        "Oui Ça")


@pytest.mark.parametrize("said, steps", [
    ("die Kommas entfernen und mach es kürzer", ["die Kommas entfernen", "mach es kürzer"]),
    ("Übersetze es ins Englische, dann mach es förmlicher.",
     ["Übersetze es ins Englische", "mach es förmlicher"]),
    ("mach es förmlicher und dann alles in Großbuchstaben schreiben",
     ["mach es förmlicher", "alles in Großbuchstaben schreiben"]),
    # One change, "und" and all: the second part has no verb of its own.
    ("mach es kürzer und freundlicher", ["mach es kürzer und freundlicher"]),
    ("entferne die Kommas und Punkte", ["entferne die Kommas und Punkte"]),
    # Keys pressed in the app (bold, Delete) can't follow a rewrite: one step.
    ("die Kommas entfernen und das fett machen", ["die Kommas entfernen und das fett machen"]),
    ("mach es kürzer und lösche das", ["mach es kürzer und lösche das"]),
])
def test_german_changes_said_together_are_made_one_after_the_other(said, steps):
    """They went to the AI whole, whose German isn't measured, and an exact
    change ("die Kommas entfernen") then wasn't made in code."""
    from tuxtalk.commands.voice_edit_rules import split_steps
    assert split_steps(said, "de") == steps


def test_english_changes_said_together_are_still_split_with_german_commands_on():
    """English is understood in every command language: with German on, an
    English instruction went to the AI whole, the commas with it."""
    from tuxtalk.commands.voice_edit_rules import split_steps
    assert split_steps("make it formal and remove the commas", "de") == [
        "make it formal", "remove the commas"]


def test_at_most_three_steps():
    from tuxtalk.commands.voice_edit_rules import split_steps
    said = "make it formal and remove the commas and add a title and make it all caps"
    assert split_steps(said) == [said]


@pytest.mark.parametrize("text, renumbered", [
    ("4. Milk\n5. Bread", "1. Milk\n2. Bread"),
    ("1. Milk\n1. Bread", "1. Milk\n2. Bread"),
    ("1. Fruit\n   1. Apples\n2. Bread", "1. Fruit\n   2. Apples\n3. Bread"),
])
def test_any_numbered_list_is_renumbered(text, renumbered):
    """Whatever its numbers were: the second half of a list, Markdown's
    all-ones, or nested."""
    assert r.mechanical_edit(text, "make this a numbered list") == renumbered
    assert "4." not in r.mechanical_edit(text, "remove the numbering")
