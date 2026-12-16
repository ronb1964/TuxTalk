# TuxTalk's translations

One `.po` file a language (`fr.po`, `de.po`, `es.po`), in the format every
translation tool reads (Poedit, Lokalize, Weblate, a text editor). TuxTalk
reads them as they are (`i18n.py`): save the file, restart TuxTalk, and the
windows show it. They follow the desktop's language, and show English for a
text with no translation, or with one marked `fuzzy`.

Help's pages have files of their own, `help/fr.po` and so on: an entry for
each heading and paragraph of `../help/*.txt`. A paragraph whose English
changes shows in English until it's translated again; the rest of the page
stays translated.

## Bringing them up to date

After texts change in the code, run:

```bash
./packaging/update-translations.sh
```

It adds each new text to every file, Help's too, untranslated, and marks a text whose
English changed as `fuzzy`, with the old translation as a starting point.
`./packaging/update-translations.sh it` starts an Italian file. It needs
GNU gettext (`xgettext`, `msgmerge`, `msginit`).

## Writing a translation

- Keep what's in braces as it is: `{hotkey}` is filled in by TuxTalk
  ("F8 types the newest one again"). The words around it can move.
- Keep the markup: `<b>…</b>` makes bold, and needs both halves.
- Keep "..." after a menu item that opens a window.
- The voice commands themselves ("new line", "Komma") aren't translated
  here: they're what people say, set by Voice commands in.
- French uses "vous", with a no-break space before `: ; ! ?`; German uses
  "Sie"; Spanish uses "tú".

- In Help, keep the marks that start a line: `###` a card's heading, `•` or
  `1.` a list's item, a tour's `# name:` and `needs: setting |`. Lines can
  break anywhere else; a blank line starts a new paragraph.

`tests/test_translations.py` and `tests/test_help_translations.py` check
each file: every translation is of a text TuxTalk still shows, and keeps its
braces, markup and marks.
