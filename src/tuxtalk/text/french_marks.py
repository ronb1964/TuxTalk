"""
French voice commands for normalize (command language "fr"), a first try:
the marks and line breaks, from the words a French speaker listed on
Discussion #75, read as the English words for them (said_marks). The cases
where the word is just a word are held as said: "une virgule", "trois
virgule cinq" (a decimal), "un point de vue", "mettre au point", "on a
deux points d'avance", "une nouvelle ligne de produits".
"""
import re

from tuxtalk.text.said_marks import MarkWords, address_joiner, not_after, phrases

_APOSTROPHE = r"['’]\s*"
# "tiret bas" (or "tiret du 8") is the underscore, in an address; "sans
# tiret" or "avec trait d'union" says how a word is written: left as words.
_FR_UNDERSCORE = r"tiret\s+(?:bas|du\s+(?:bas|8|huit))"
_FR_HYPHEN = (rf"(?<!\bsans )(?<!\bavec )(?:trait\s+d{_APOSTROPHE}union|"
              r"tiret(?!\s+(?:bas|du\s+(?:bas|8|huit))\b))")
_FR_MARK = (rf"point(?:[\s-]+virgule|\s+final|\s+d{_APOSTROPHE}(?:interrogation|exclamation)|"
            r"\s+[àa]\s+la\s+ligne)?|"
            rf"virgule|{_FR_HYPHEN}|deux[\s-]+points|points\s+de\s+suspension|nouveau\s+paragraphe|"
            r"nouvelle\s+ligne|retour\s+[àa]\s+la\s+ligne")
_FR_DETERMINER = (r"un|une|le|la|les|ce|cet|cette|ces|mon|ma|ton|ta|son|sa|notre|votre|leur|"
                  r"du|au|chaque|quel|quelle|aucun|aucune")
# Words that end many a sentence ("C'est tout point", "Quand même point
# d'exclamation"): before a mark word they hold it only after a determiner
# ("un bon point", "le même point").
_FR_ADJECTIVE = (r"tout|dernier|premier|seul|même|bon|mauvais|autre|petit|petite|grand|"
                 r"grande")
_FR_NUMBER = (r"zéro|un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|"
              r"quatorze|quinze|seize|vingt|trente|quarante|cinquante|soixante|cent|mille")
# Every mark phrase "le mot" can type as words, the opening and closing ones too.
_FR_LITERAL_MARK = (_FR_MARK + rf"|[àa]\s+la\s+ligne|{_FR_UNDERSCORE}|"
                    r"(?:ouvr(?:ez|ir|e)|ferm(?:ez|er|e))\s+(?:la\s+parenth[eè]se|"
                    r"les\s+guillemets|parenth[eè]se|guillemets)")
# "mot virgule" or "literal virgule" types the word alone (a French engine
# writes "littéral"); "le mot virgule" keeps "le mot", part of what was
# said. After another determiner or an adjective ("un mot", "le dernier
# mot", "mot à mot") "mot" is just the word, and the mark stays a mark.
_WORDS_BEFORE_A_MOT = (_FR_DETERMINER + "|" + _FR_ADJECTIVE
                       + "|à|a|pour|gros|nouveau|vieux|beau|vrai|dit|simple|deuxième|troisième")
MOT_ALONE = not_after(_WORDS_BEFORE_A_MOT) + r"(?<!-)\bmot"
_RE_FRENCH_LITERAL = re.compile(
    rf"(?:\b(?:literal|littéral),?\s+|{MOT_ALONE}\s+|(\ble\s+mot\s+))"
    rf"({_FR_LITERAL_MARK})\b", re.IGNORECASE)
_FRENCH_HOLD = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    # "un virgule deux" is a number, left to the decimal rule below.
    # With "l'" elided before an adjective's vowel too: "l'autre point".
    rf"(\b(?!un\s+virgule\s+(?:{_FR_NUMBER}|\d+)\b)(?:(?:{_FR_DETERMINER})\s+"
    rf"(?:(?:{_FR_ADJECTIVE})\s+)?|l['’](?:{_FR_ADJECTIVE})\s+))({_FR_MARK})\b",
    # "Il a la ligne directe", "à la ligne d'arrivée", "à la ligne trois"
    # name a line; "à la ligne" before anything else is the line break.
    rf"()(?<!retour )(?<!point )([àa]\s+la\s+ligne)(?=\s+(?:(?:de|du|des|{_FR_NUMBER})\b|"
    rf"\d|d{_APOSTROPHE}))",
    # A decimal said in words: "trois virgule cinq"; a whole number word
    # after it ("deux", not "deuxième"), and not in a chain ("un virgule deux
    # virgule trois"), which is a list.
    rf"(?<!\bvirgule\s)(\b(?:{_FR_NUMBER})\s+)(virgule)"
    rf"(?=\s+(?:{_FR_NUMBER}|\d+)\b(?!\s+virgule\s+(?:{_FR_NUMBER}|\d+)\b))",
    r"(\b(?:à|au|aux|en)\s+)(point)\b",
    rf"()(point(?:\s+final)?)(?=\s+(?:(?:de|du|des|commun|fort|faible|par)\b|"
    rf"d{_APOSTROPHE}(?!interrogation|exclamation)))",
    r"(\b(?:les|des|de|ces|mes|tes|ses|nos|vos|leurs|par|à|en|avec|sans|et|ou|a|ont|"
    r"marqué|gagné|perdu|que)\s+)(deux[\s-]+points)\b",
    rf"()(deux[\s-]+points)(?=\s+(?:(?:de|du|en|sur|par|pour|plus|moins)\b|d{_APOSTROPHE}))",
    rf"()(nouvelle\s+ligne|nouveau\s+paragraphe)(?=\s+(?:(?:de|du|des)\b|d{_APOSTROPHE}))",
))
FRENCH = MarkWords(
    literal=_RE_FRENCH_LITERAL,
    hold=_FRENCH_HOLD,
    quotes=phrases(((r"ouvr(?:ez|ir|e)\s+(?:les\s+)?guillemets", "open quote"),
                    (r"ferm(?:ez|er|e)\s+(?:les\s+)?guillemets", "close quote"))),
    to_english=phrases((
        # A decimal said with digits: "3 virgule 5" is 3,5.
        (r"(?<=\d)\s+virgule\s+(?=\d)", ","),
        (r"point\s+[àa]\s+la\s+ligne", "full stop new line"),
        (r"point[\s-]+virgule", "semicolon"),
        (rf"point\s+d{_APOSTROPHE}interrogation", "question mark"),
        (rf"point\s+d{_APOSTROPHE}exclamation", "exclamation mark"),
        (r"points\s+de\s+suspension", "ellipsis"), (r"deux[\s-]+points", "colon"),
        (r"point\s+final", "full stop"),
        (r"ouvr(?:ez|ir|e)\s+(?:la\s+)?parenth[eè]se", "open parenthesis"),
        (r"ferm(?:ez|er|e)\s+(?:la\s+)?parenth[eè]se", "close parenthesis"),
        (r"nouveau\s+paragraphe", "new paragraph"),
        # "a la ligne" alone is the verb: "Il a la ligne directe du patron".
        (r"retour\s+[àa]\s+la\s+ligne|à\s+la\s+ligne|nouvelle\s+ligne", "new line"),
        (_FR_HYPHEN, "hyphen"),
        (r"virgule", "comma"), (r"point", "full stop"),
    )),
    # "jean arobase gmail point fr": an address, not a full stop. "ca" can be
    # "ça" written without its cedilla, so it ends an address only at the end.
    # An adjective starts no name: "un petit tiret pierre arobase ..." keeps
    # "un petit tiret" as words.
    join_addresses=address_joiner(
        "arr?obase", "point", {"-": _FR_HYPHEN, "_": _FR_UNDERSCORE},
        rf"{_FR_DETERMINER}|{_FR_ADJECTIVE}|sans|avec|literal|littéral|mot",
        r"com|fr|org|net|be|ch|ca|eu|io|edu|info|dev", "ca"),
)
