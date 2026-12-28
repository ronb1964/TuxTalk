#!/usr/bin/env python3
"""Writes the .pot file Help's translations are brought up to date with
(update-translations.sh): an entry for each heading and paragraph of the
.txt pages under src/tuxtalk/help/pages, subfolders included, as
help_outline.units() splits them, and for the settings examples.toml's
"when" names. Usage: help-template.py OUTPUT.pot
"""
import importlib.util
import pathlib
import sys
import tomllib

SRC = pathlib.Path(__file__).resolve().parent.parent / "src" / "tuxtalk"
HELP = SRC / "help" / "pages"


def _help_outline():
    """help/outline.py loaded on its own: importing the tuxtalk package would
    run its start-up (rename_migration)."""
    spec = importlib.util.spec_from_file_location("help_outline", SRC / "help/outline.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _quoted(text):
    """*text* as a .po string, a line of it a line of the file."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t")
    lines = escaped.split("\n")
    if len(lines) == 1:
        return f'"{escaped}"'
    parts = [line + "\\n" for line in lines[:-1]] + ([lines[-1]] if lines[-1] else [])
    return '""\n' + "\n".join(f'"{part}"' for part in parts)


def main(output):
    outline = _help_outline()
    found = {}
    for page in sorted(HELP.rglob("*.txt")):
        text = page.read_text(encoding="utf-8").removesuffix("\n")
        for unit in outline.units(text):
            found.setdefault(unit, []).append(page.relative_to(SRC).as_posix())
    examples = tomllib.loads((HELP / "examples.toml").read_text(encoding="utf-8"))["example"]
    for example in examples:
        if example.get("when"):
            found.setdefault(example["when"], []).append("help/pages/examples.toml")
    entries = ['msgid ""\nmsgstr ""\n"Project-Id-Version: TuxTalk Help\\n"\n'
               '"Content-Type: text/plain; charset=UTF-8\\n"\n']
    for unit, places in found.items():
        entries.append(f"#: {' '.join(dict.fromkeys(places))}\n"
                       f"msgid {_quoted(unit)}\nmsgstr \"\"\n")
    pathlib.Path(output).write_text("\n".join(entries), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
