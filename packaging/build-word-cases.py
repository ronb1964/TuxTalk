#!/usr/bin/env python3
"""Build src/tuxtalk/words/en-lowercase.txt.gz: common English words that
are never a name, every form of each ("bring", "brings", "bringing").

A spoken comma put back over the speech engine's own period ("See you
tomorrow comma. Bring snacks") leaves the capital the engine gave the next
word (text/normalize.py). The capital goes only when that word is on this list,
so a name must never be on it. A word goes on when all of these hold:

  * it's common: SCOWL size 50 or less (SCOWL sizes words by how common
    they are; 60 is the spell checker's whole dictionary)
  * the spell-check dictionary has it, and only in lowercase: hunspell's
    en_US, expanded as hunspell expands it, gives the forms. A word any
    dictionary or SCOWL entry writes with a capital at any size is out
    ("will" for Will, "mark" for Mark, "hope" for Hope); for one of the
    commonest words (SCOWL size 35) only SCOWL's sure capitals count, and
    not a surname alone: "china" and "more" are out, "can", "best" and
    "small" in
  * it isn't a first name, by the Social Security Administration's US births
    since 1880: 100 or more gave a name, unless the word is one of the
    commonest (SCOWL size 35), where only 5,000 or more do ("sage", "river"
    and "storm" are names; "any", "said" and "beautiful", each a few hundred
    or thousand babies' name, are the word). Among those, a rarer name
    that's also an everyday word ("Ash", "Honey") loses its capital
  * it isn't a family word, an app's name or a brand's or famous person's,
    which the lists below hold ("mom", "fedora", "telegram", "target"):
    neither source surely knows them as names. An
    app named with an everyday word ("code", "wine", "shell") stays on:
    said after a comma it's far more often the word
  * it's longer than one letter, or it's "a": "B is next" names the letter

The list errs towards keeping a capital: a word left off only keeps the
capital it had before. Run it again for newer sources, after downloading
them (ssa.gov refuses scripts, so names.zip comes from a browser):

    python3 packaging/build-word-cases.py \\
        --scowl scowl-pre.txt --scowl-copyright Copyright \\
        --names names.zip \\
        [--dic /usr/share/hunspell/en_US.dic] \\
        [--dic-readme /usr/share/doc/hunspell-en-US/README_en_US.txt]

scowl-pre.txt and Copyright are SCOWL's, from https://github.com/en-wl/wordlist
at the release the dictionary came from; names.zip is
https://www.ssa.gov/oact/babynames/names.zip.
"""
import argparse
import gzip
import pathlib
import re
import sys
import zipfile
from collections import Counter, defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "tuxtalk" / "words" / "en-lowercase.txt.gz"
LICENSE = OUT.with_name("LICENSE")

COMMON_SIZE = 50                # SCOWL's sizes: 35 the most common, 60 the dictionary
COMMONEST_SIZE = 35
NAME_BIRTHS = 100               # a first name given this often in total is a name...
COMMONEST_NAME_BIRTHS = 5000    # ...or this often, for one of the commonest words
# Said to or about a person, and written then with a capital ("Hi, Mom").
FAMILY_WORDS = frozenset({
    "mom", "moms", "mommy", "mum", "mums", "mummy", "mama", "momma", "ma", "dad",
    "dads", "daddy", "papa", "pa", "pop", "pops", "grandma", "grandmas", "grandpa",
    "grandpas", "granny", "gran", "grandmother", "grandfather", "nana", "nan", "auntie",
    "aunt", "aunty", "uncle", "sis", "bro", "cuz", "doc", "coach", "sarge", "captain",
    "chief"
})
# Apps, desktops and services people name in a dictation: words too.
APP_NAMES = frozenset({
    "fedora", "gnome", "plasma", "slack", "zoom", "teams", "signal", "discord", "steam",
    "chrome", "edge", "safari", "outlook", "excel", "word", "office", "windows",
    "apple", "amazon", "dolphin", "spectacle", "konsole", "kate", "discover", "files",
    "photos", "music", "mail", "maps", "notes", "calendar", "weather",
    "telegram", "notion", "proton", "mastodon", "twitch", "yelp", "copilot",
    "perplexity", "opera", "chromium", "vim", "blender", "audacity", "totem",
    "mint", "cosmic", "budgie", "tumbleweed", "android", "arch", "brave", "oracle",
    "python", "twitter", "kindle", "adobe", "unity", "rust"
})

# Brands and famous people named with an everyday word, which SCOWL marks
# only as maybe a name ("Target <n/name?>"), as it does "born" and "peace".
BRANDS_AND_PEOPLE = frozenset({
    "trump", "musk", "jobs", "galaxy", "matrix", "target", "visa", "sears", "hallmark",
    "snickers", "nestle", "whirlpool", "paramount", "dodge", "jaguar", "ram", "bronco",
    "wrangler", "challenger", "voyager", "enterprise", "mars", "democrats", "republicans",
    "vogue", "blockbuster"
})


def read_affixes(aff: pathlib.Path) -> dict:
    """{flag: (kind, cross_product, [(strip, add, condition regex)])} of the
    .aff file's PFX and SFX rules. Stops on what it can't expand as hunspell
    would: another flag format or an affix that carries flags of its own."""
    rules, header = {}, re.compile(r"^(PFX|SFX)\s+(\S)\s+([YN])\s+\d+\s*$")
    for line in aff.read_text(encoding="utf-8").splitlines():
        if line.startswith("FLAG "):
            sys.exit(f"{aff}: flag format {line.split()[1]} isn't supported")
        if m := header.match(line):
            rules[m.group(2)] = (m.group(1), m.group(3) == "Y", [])
            continue
        parts = line.split()
        if len(parts) >= 5 and parts[0] in ("PFX", "SFX") and parts[1] in rules:
            if "/" in parts[3]:
                sys.exit(f"{aff}: an affix with flags of its own isn't supported: {line}")
            strip = "" if parts[2] == "0" else parts[2]
            add = "" if parts[3] == "0" else parts[3]
            cond = parts[4]
            pattern = (cond + "$") if parts[0] == "SFX" else ("^" + cond)
            rules[parts[1]][2].append((strip, add, re.compile("" if cond == "." else pattern)))
    return rules


def _apply(word: str, kind: str, rule) -> str | None:
    strip, add, cond = rule
    if not cond.search(word):
        return None
    if kind == "SFX":
        if strip and not word.endswith(strip):
            return None
        return word[:len(word) - len(strip)] + add
    if strip and not word.startswith(strip):
        return None
    return add + word[len(strip):]


def forms(stem: str, flags: str, rules: dict) -> set:
    """*stem* and every word its *flags* make: each suffix, each prefix, and
    a prefix with a suffix where both allow it."""
    out, suffixed = {stem}, []
    for flag in flags:
        kind, cross, entries = rules.get(flag, ("", False, []))
        if kind == "SFX":
            for rule in entries:
                if (made := _apply(stem, kind, rule)) is not None:
                    out.add(made)
                    suffixed.append((made, cross))
    for flag in flags:
        kind, cross, entries = rules.get(flag, ("", False, []))
        if kind == "PFX":
            for rule in entries:
                if (made := _apply(stem, kind, rule)) is not None:
                    out.add(made)
                if cross:
                    out |= {made for word, sfx_cross in suffixed if sfx_cross
                            and (made := _apply(word, kind, rule)) is not None}
    return out


def read_scowl(path: pathlib.Path):
    """(common, commonest, capitalised): the words SCOWL sizes COMMON_SIZE
    (and COMMONEST_SIZE) or less, in lowercase, with the forms an entry
    lists ("can" gives "could"); and {word, folded: its tags} for the words
    it surely writes with a capital at any size ("Hope": {"n/person"}). Not
    an all-capitals one (SO, WHO, an acronym, never the capitalised word),
    a two-letter one (an element, "He"), nor one it marks as only maybe
    capitalised ("Here <n/upper?>")."""
    common, commonest, capitalised = set(), set(), defaultdict(set)
    # "do <v>: (did | @: didst), done, doing, -" and "- <v> {be able}: could".
    entry = re.compile(r"([^\s:][^:<]*?) <([^>]*)>(?:\s*\{[^}]*\})?(?::\s*(.*))?")
    for line in path.read_text(encoding="utf-8").splitlines():
        found = entry.search(line)
        if not found or not line[:2].isdigit():
            continue
        word, tag, listed = found.group(1).strip(), found.group(2), found.group(3) or ""
        if word[:1].isupper():
            if len(word) > 2 and word[1:] == word[1:].lower() and "?" not in tag:
                capitalised[word.casefold()].add(tag)
        elif (size := int(re.match(r"\d+", line).group())) <= COMMON_SIZE:
            made = {word, *re.findall(r"[a-z']+", listed)}
            common |= made
            if size <= COMMONEST_SIZE:
                commonest |= made
    return common, commonest, capitalised


def read_births(path: pathlib.Path) -> Counter:
    """{first name, folded: babies given it} in all the years of the SSA's
    names.zip."""
    births = Counter()
    with zipfile.ZipFile(path) as archive:
        for member in archive.namelist():
            if re.fullmatch(r"yob\d{4}\.txt", member):
                for row in archive.read(member).decode("ascii").splitlines():
                    name, _sex, count = row.split(",")
                    births[name.casefold()] += int(count)
    return births


def is_name(form: str, births: Counter, commonest: set) -> bool:
    """Whether *form*, or the word it's the possessive of ("sage's"), is a
    first name (*births*), NAME_BIRTHS times given, or COMMONEST_NAME_BIRTHS
    for one of the *commonest* words."""
    word = form[:-2] if form.endswith("'s") else form
    return births[word] >= (COMMONEST_NAME_BIRTHS if word in commonest else NAME_BIRTHS)


def read_dictionary(dic: pathlib.Path):
    """(lowercase_forms, capital_forms): every form of the dictionary's
    lowercase stems, keyed by the stem; and every form a capitalised stem
    makes, folded. An all-capitals stem (SO, WHO) blocks nothing: its forms
    are never the capitalised word lowercasing would change. Nor does a
    two-letter one, an element or an abbreviation ("He" helium, "It"): a
    two-letter name ("Ed", "Al") is in the SSA's names."""
    rules = read_affixes(dic.with_suffix(".aff"))
    lower, capital = {}, set()
    for line in dic.read_text(encoding="utf-8").splitlines()[1:]:
        stem, _, flags = line.strip().partition("/")
        if not stem:
            continue
        made = forms(stem, flags, rules)
        if stem[0].isupper() and len(stem) > 2:
            capital |= {w.casefold() for w in made if w[1:] == w[1:].lower()}
        else:
            lower[stem] = {w for w in made if w.islower()}
    return lower, capital


def licence_text(dic, readme: pathlib.Path, scowl_copyright: pathlib.Path) -> str:
    """The LICENSE beside the list: what it's made from and the terms of
    each source. Stops when the dictionary's notice can't be found, since the
    list may not go out without it."""
    notice = readme.read_text(encoding="utf-8").split("COPYRIGHT, SOURCES, and CREDITS:", 1)
    if len(notice) != 2:
        sys.exit(f"{readme}: no copyright notice found; the list can't go out without it")
    return (f"en-lowercase.txt.gz is made by packaging/build-word-cases.py from {dic.name}\n"
            "(hunspell's English dictionary, from SCOWL), SCOWL's own database for how\n"
            "common a word is, and the US Social Security Administration's first names\n"
            "(a US government work, in the public domain; used only to leave names off).\n\n"
            "=== SCOWL ===\n\n" + scowl_copyright.read_text(encoding="utf-8").strip()
            + "\n\n=== The hunspell dictionary ===\n\n" + notice[1].strip() + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--scowl", type=pathlib.Path, required=True)
    parser.add_argument("--scowl-copyright", type=pathlib.Path, required=True)
    parser.add_argument("--names", type=pathlib.Path, required=True)
    parser.add_argument("--dic", type=pathlib.Path,
                        default=pathlib.Path("/usr/share/hunspell/en_US.dic"))
    parser.add_argument("--dic-readme", type=pathlib.Path,
                        default=pathlib.Path("/usr/share/doc/hunspell-en-US/README_en_US.txt"))
    args = parser.parse_args()
    licence = licence_text(args.dic, args.dic_readme, args.scowl_copyright)
    common, commonest, scowl_capitals = read_scowl(args.scowl)
    lower, capital = read_dictionary(args.dic)
    births = read_births(args.names)
    # "I" is never small, and too short for the capitals the sources block.
    never = FAMILY_WORDS | APP_NAMES | BRANDS_AND_PEOPLE | {"i"}

    def capitalised(word: str) -> bool:
        if word in commonest:
            return bool(scowl_capitals.get(word, set()) - {"n/surname"})
        return word in capital or word in scowl_capitals

    def kept(form: str) -> bool:
        word = form[:-2] if form.endswith("'s") else form     # "mom's" is Mom's
        return (not {form, word} & never and not capitalised(form) and not capitalised(word)
                and not is_name(form, births, commonest) and (len(form) > 1 or form == "a"))

    # A form is common when it is ("depend", made from "pend" with "de-") or
    # its stem is ("brings").
    words = sorted(form for form in {form for stem, made in lower.items()
                                     for form in made if stem in common or form in common}
                   if kept(form))
    OUT.parent.mkdir(exist_ok=True)
    # mtime=0: the same words make the same file, so a rebuild changes nothing in git.
    OUT.write_bytes(gzip.compress(("\n".join(words) + "\n").encode(), mtime=0))
    LICENSE.write_text(licence, encoding="utf-8")
    print(f"{len(words)} words, {OUT.stat().st_size // 1024} KB: {OUT}")


if __name__ == "__main__":
    main()
