"""Help's pages in French, German and Spanish (translations/help/*.po, a
heading or paragraph an entry): each translation is of something Help still
shows, keeps what Help fills in, its markup and the marks that make cards,
list items and tours, and a page with a paragraph not yet translated shows
that one in English and the rest translated."""
import re
from pathlib import Path

import pytest

from tuxtalk.help import outline as help_outline, text as help_text, tours
from tuxtalk import i18n
from tuxtalk.config import load_toml_file

LANGUAGES = sorted(path.stem for path in Path(i18n.HELP_FOLDER).glob("*.po"))
PAGES = sorted(path.stem for path in Path(help_text._PAGES).glob("*.txt"))


def _shown():
    """Every unit Help's pages and examples' settings have."""
    units = {unit for name in PAGES for unit in help_outline.units(help_text.page(name))}
    examples = load_toml_file(str(Path(help_text._PAGES) / "examples.toml"))
    return units | {example["when"] for example in examples["example"] if example.get("when")}


def test_each_language_of_the_windows_has_help_too():
    assert LANGUAGES == sorted(path.stem for path in Path(i18n.FOLDER).glob("*.po"))


@pytest.mark.parametrize("lang", LANGUAGES)
def test_each_translation_is_of_something_help_still_shows(lang):
    """A paragraph changed in a page leaves its old translation behind:
    packaging/update-translations.sh marks it, and it's translated again."""
    stale = set(i18n.read_po(f"{i18n.HELP_FOLDER}/{lang}.po")) - _shown()
    assert stale == set()


_FILLED = re.compile(r"\{[^{}]*\}")
_TAGS = re.compile(r"</?\w+[^>]*>")
# What a line starts with that makes it a heading (with its Labs mark and a
# tour's name), a list item, or a tour's setting.
_MARK = re.compile(r"#+ (?:🧪 )?(?:[a-z_]+:(?= ))?|\s*(?:[•–]|\d+[.)])(?=\s)|needs: [^|]*\|")


def _marks(text):
    return [match[0].strip() for line in text.split("\n") if (match := _MARK.match(line))]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_translation_keeps_what_help_fills_in_its_markup_and_its_marks(lang):
    """{hold} needs to stay {hold}, a <b> its </b>, a "### " stays a card's
    heading and each "•" an item, or the page shows braces, loses its bold
    or runs two cards together."""
    wrong = [text for text, translated in i18n.read_po(f"{i18n.HELP_FOLDER}/{lang}.po").items()
             if sorted(_FILLED.findall(text)) != sorted(_FILLED.findall(translated))
             or sorted(_TAGS.findall(text)) != sorted(_TAGS.findall(translated))
             or _marks(text) != _marks(translated)]
    assert wrong == []


@pytest.mark.parametrize("lang", LANGUAGES)
def test_help_opens_in_each_language_with_every_page_and_tour(lang):
    try:
        i18n.use(lang)
        for _title, markup in help_text.tabs():
            assert help_outline.parse(markup).parts
        shown = tours.tours()
    finally:
        i18n.use("en")
    assert shown.keys() == tours.tours().keys()
    assert [len(tour.steps) for tour in shown.values()] == [
        len(tour.steps) for tour in tours.tours().values()]


def test_a_paragraph_not_yet_translated_shows_in_english_among_the_translated_ones():
    page = "# Tips\n\n### Names\nAdd them in Words.\n\nOne came out wrong?\ncheck: \\w"
    translations = {"# Tips": "# Astuces", "### Names": "### Noms",
                    "Add them in Words.": "Ajoutez-les dans Mots."}
    assert help_outline.translated(page, lambda text: translations.get(text, text)) == (
        "# Astuces\n\n### Noms\nAjoutez-les dans Mots.\n\nOne came out wrong?\ncheck: \\w")


def test_a_tours_check_is_never_a_unit_to_translate():
    """It's the pattern a step's practice box is checked against (help/tours.py)."""
    assert not [unit for unit in help_outline.units(help_text.page("tours"))
                if "check:" in unit]

