#!/usr/bin/env python3
"""Build src/tuxtalk/words/de-lowercase.txt.gz: German words written far
more often with a small letter than a capital inside a sentence ("gut",
"nächste", "einfach"), so a capital the speech engine gave one only for a
sentence start may go (word_cases.lowercased, with German's nouns).

German writes its nouns with capitals, and many words are both: "gut" and
"das Gut", "morgen" and "der Morgen". A word goes on when, counted inside
the sentences of a German text collection (not a sentence's first word, nor
one after a colon, a quote or a bracket, where a capital is anyone's):

  * it's written small at least SMALL_SHARE of the time, so a noun seldom
    ("gut" 98 %, "nächste" 99 %; "morgen" 44 % and "Haus" 0 % stay off;
    most capitals left on such a word are a headline's or a title's)
  * it was seen small at least MIN_SMALL times, so a rare word can't get on
    by chance
  * it's longer than one letter, has no digit ("m2"), and isn't the formal
    "Sie" or one of its forms ("Ihnen", "Ihr"), whose capitals are the
    polite form

A curly apostrophe counts as a straight one ("gibt’s" is "gibt's"), as
word_cases looks words up. The collection's sentences are short, so few
open a clause after a comma: "warum" and "obwohl" are in word_cases' own
list instead.

The list errs towards keeping a capital: a word left off only keeps the
capital it had before. Run it again on a newer collection:

    python3 packaging/build-german-cases.py \\
        --sentences deu_mixed-typical_2011_1M-sentences.txt

The sentences file is one of the Leipzig Corpora Collection's
(https://wortschatz.uni-leipzig.de/en/download, CC BY 4.0): one sentence a
line, after a number and a tab. The collection isn't shipped, only the list.
"""
import argparse
import gzip
import itertools
import pathlib
import re
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "tuxtalk" / "words" / "de-lowercase.txt.gz"
LICENSE = OUT.with_name("LICENSE-de")

SMALL_SHARE = 0.9   # written small at least this often inside a sentence...
MIN_SMALL = 10      # ...and seen small at least this many times
# The formal "you" and its forms: their capitals are the polite form's.
FORMAL = frozenset({"sie", "ihnen", "ihr", "ihre", "ihren", "ihrem", "ihrer", "ihres"})
# A word, or one mark on its own (a mark decides whether the next word may
# carry a capital anyway).
TOKEN = re.compile(r"[^\W\d_][\w'’-]*|[^\w\s]")
# After these, a capital is a sentence's, a quote's or a heading's.
CAPITAL_AFTER = frozenset('.!?:;„"“”»«‚‘’\'()[]–—-…')


def count(sentences: pathlib.Path) -> tuple[Counter, Counter]:
    """How often each word is written small and with a first capital inside
    a sentence, keyed by the word in small letters."""
    small, capital = Counter(), Counter()
    with sentences.open(encoding="utf-8") as lines:
        for line in lines:
            tokens = TOKEN.findall(line.partition("\t")[2])
            for before, word in itertools.pairwise(tokens):
                if before in CAPITAL_AFTER or not word[0].isalpha():
                    continue
                word = word.replace("’", "'")
                if word.islower():
                    small[word] += 1
                elif word[0].isupper() and word[1:].islower():
                    capital[word.lower()] += 1
    return small, capital


def words(small: Counter, capital: Counter) -> list[str]:
    """The words written small often enough to lose a sentence start's capital."""
    return sorted(w for w, n in small.items()
                  if n >= MIN_SMALL and n / (n + capital[w]) >= SMALL_SHARE
                  and len(w) > 1 and not any(c.isdigit() for c in w) and w not in FORMAL)


def main():
    """Count the words of the sentences file given, then write the list and
    the credit Leipzig's licence asks for next to it."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sentences", type=pathlib.Path, required=True,
                        help="a Leipzig Corpora Collection *-sentences.txt file")
    args = parser.parse_args()
    found = words(*count(args.sentences))
    # mtime=0: the same words give the same file, so a rebuild shows no change.
    OUT.write_bytes(gzip.compress(("\n".join(found) + "\n").encode("utf-8"), mtime=0))
    LICENSE.write_text(
        f"de-lowercase.txt.gz is made by packaging/build-german-cases.py from\n"
        f"{args.sentences.name}, of the Leipzig Corpora Collection\n"
        f"(Deutscher Wortschatz, Leipzig University,\n"
        f"https://wortschatz.uni-leipzig.de/en/download), under the Creative\n"
        f"Commons Attribution 4.0 licence (CC BY 4.0,\n"
        f"https://creativecommons.org/licenses/by/4.0/). Only the words and\n"
        f"whether they're written small were taken; no sentence is shipped.\n\n"
        f"D. Goldhahn, T. Eckart and U. Quasthoff: Building Large Monolingual\n"
        f"Dictionaries at the Leipzig Corpora Collection: From 100 to 200\n"
        f"Languages. In: Proceedings of LREC 2012.\n", encoding="utf-8")
    print(f"{len(found)} words written to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
