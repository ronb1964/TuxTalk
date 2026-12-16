# TuxTalk's translations

One `.po` file a language (`fr.po`, `de.po`, `es.po`), in the format every
translation tool reads (Poedit, Lokalize, Weblate, a text editor). TuxTalk
reads them as they are (`i18n.py`): save the file, restart TuxTalk, and the
windows show it. They follow the desktop's language, and show English for a
text with no translation, or with one marked `fuzzy`.

## Bringing them up to date

After texts change in the code, run:

```bash
./packaging/update-translations.sh
```

It adds each new text to every file, untranslated, and marks a text whose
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

`tests/test_translations.py` checks each file: every translation is of a
text the code still shows, and keeps its braces and markup.
