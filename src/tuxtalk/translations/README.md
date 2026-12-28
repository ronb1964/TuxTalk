# TuxTalk's translations

One `.po` file a language (`fr.po`, `de.po`, `es.po`, `it.po`, `pt.po` for
Brazilian Portuguese, `bg.po`, `ru.po`), in the format every
translation tool reads (Poedit, Lokalize, Weblate, a text editor). TuxTalk
reads them as they are (`i18n.py`): save the file, restart TuxTalk, and the
windows show it. They follow the desktop's language, and show English for a
text with no translation, or with one marked `fuzzy`.

Help's pages have files of their own, `help/fr.po` and so on: an entry for
each heading and paragraph of `../help/pages/*.txt`. A paragraph whose English
changes shows in English until it's translated again; the rest of the page
stays translated.

## Bringing them up to date

After texts change in the code, run:

```bash
./packaging/update-translations.sh
```

It adds each new text to every file, Help's too, untranslated. A text whose
English changed counts as new: its old translation moves to the end of the
file, marked obsolete (`#~`), to copy from by hand rather than pass for checked.
`./packaging/update-translations.sh pl` starts a Polish file. It needs
GNU gettext 0.23 or newer (`xgettext`, `msgmerge`, `msginit`), which reads
Python 3: an older one misses some texts and marks their translations
obsolete, so the script stops. Help's part needs Python 3.11.

## Writing a translation

- Keep what's in braces as it is: `{hotkey}` is filled in by TuxTalk
  ("F8 types the newest one again"). The words around it can move.
- Keep the markup: `<b>…</b>` makes bold, and needs both halves.
- A text with a count in it ("{count} pauses so far") has a translation
  for each form your language gives a counted word, `msgstr[0]`,
  `msgstr[1]` and so on, in the order the `Plural-Forms` line at the top
  of the file picks them: Russian's three are for 1 and 21, for 2 to 4,
  and for 5 to 20. Keep `{count}` in each, the first form's too.
- Keep "..." after a menu item that opens a window.
- The voice commands themselves ("new line", "Komma") aren't translated
  here: they're what people say, set by Voice commands in.
- French uses "vous", with a no-break space before `: ; ! ?`; German uses
  "Sie"; Spanish uses "tú"; Italian "tu"; Brazilian Portuguese "você";
  Bulgarian and Russian the polite "вие" and "вы".
- Each language's own quotes: « » in French, Spanish, Italian and Russian,
  „ “ in German and Bulgarian, “ ” in Portuguese.
- In Help, keep the marks that start a line: `###` a card's heading, `•` or
  `1.` a list's item, a tour's `# name:` and `needs: setting |`. Lines can
  break anywhere else; a blank line starts a new paragraph.

`tests/test_translations.py` and `tests/help/test_help_translations.py` check
each file: every translation is of a text TuxTalk still shows, and keeps its
braces, markup and marks.
