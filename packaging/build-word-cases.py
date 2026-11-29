#!/usr/bin/env python3
"""Build src/tuxtalk/words/en-lowercase.txt.gz: the English words that are
only ever written in lowercase, every form of each ("bring", "brings",
"bringing").

A spoken comma put back over the speech engine's own period ("See you
tomorrow comma. Bring snacks") leaves the capital the engine gave the next
word (normalize.py). The capital goes only when that word is on this list:
a word the dictionary also knows with a capital ("John", "Mark", "Will",
"Monday", "Paris") keeps it, and so does one it doesn't know at all, a rare
name most likely.

Made from the English spell-check dictionary distros ship (hunspell's en_US,
from SCOWL), expanding its prefixes and suffixes as hunspell does. Its
licence goes beside the list (words/LICENSE). Run it again to take a
newer dictionary:

    python3 packaging/build-word-cases.py [path/to/en_US.dic]
"""
import gzip
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "tuxtalk" / "words" / "en-lowercase.txt.gz"
LICENSE = OUT.with_name("LICENSE")
DIC = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/usr/share/hunspell/en_US.dic")
README = pathlib.Path("/usr/share/doc/hunspell-en-US/README_en_US.txt")


def read_affixes(aff: pathlib.Path) -> dict:
    """{flag: (kind, cross_product, [(strip, add, condition regex)])} of the
    .aff file's PFX and SFX rules."""
    rules, header = {}, re.compile(r"^(PFX|SFX)\s+(\S)\s+([YN])\s+\d+\s*$")
    for line in aff.read_text(encoding="utf-8").splitlines():
        if m := header.match(line):
            rules[m.group(2)] = (m.group(1), m.group(3) == "Y", [])
            continue
        parts = line.split()
        if len(parts) >= 5 and parts[0] in ("PFX", "SFX") and parts[1] in rules:
            strip = "" if parts[2] == "0" else parts[2]
            add = "" if parts[3] == "0" else parts[3].split("/")[0]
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
    out = {stem}
    suffixed = []
    for flag in flags:
        kind, cross, entries = rules.get(flag, ("", False, []))
        if kind != "SFX":
            continue
        for rule in entries:
            if (made := _apply(stem, kind, rule)) is not None:
                out.add(made)
                suffixed.append((made, cross))
    for flag in flags:
        kind, cross, entries = rules.get(flag, ("", False, []))
        if kind != "PFX":
            continue
        for rule in entries:
            if (made := _apply(stem, kind, rule)) is not None:
                out.add(made)
            if cross:
                for word, sfx_cross in suffixed:
                    if sfx_cross and (made := _apply(word, kind, rule)) is not None:
                        out.add(made)
    return out


def main() -> None:
    rules = read_affixes(DIC.with_suffix(".aff"))
    lower, capital = set(), set()
    for line in DIC.read_text(encoding="utf-8").splitlines()[1:]:
        stem, _, flags = line.strip().partition("/")
        if not stem or not stem.isalpha() and "'" not in stem:
            continue
        made = forms(stem, flags, rules)
        if stem[0].isupper():
            capital |= {w.casefold() for w in made}
        else:
            lower |= {w for w in made if w.islower()}
    words = sorted(lower - capital)
    OUT.parent.mkdir(exist_ok=True)
    # mtime=0: the same words make the same file, so a rebuild changes nothing in git.
    OUT.write_bytes(gzip.compress(("\n".join(words) + "\n").encode(), mtime=0))
    notice = README.read_text(encoding="utf-8").split("COPYRIGHT, SOURCES, and CREDITS:", 1)
    LICENSE.write_text(
        f"en-lowercase.txt.gz is made from {DIC.name} (hunspell's English dictionary, from SCOWL)\n"
        "by packaging/build-word-cases.py. Its terms:\n\n"
        + (notice[1].strip() if len(notice) == 2 else "See https://wordlist.aspell.net") + "\n",
        encoding="utf-8")
    print(f"{len(words)} words, {OUT.stat().st_size // 1024} KB: {OUT}")


if __name__ == "__main__":
    main()
