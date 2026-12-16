#!/bin/bash
# Brings each translation in src/tuxtalk/locale up to date with the texts in
# the code: xgettext finds every tr("...") (i18n.py), and msgmerge adds the
# new texts to each .po file, untranslated, and marks the ones whose English
# changed as fuzzy, which TuxTalk shows in English until they're checked.
# "./packaging/update-translations.sh it" starts an Italian one too.
set -euo pipefail
cd "$(dirname "$0")/../src/tuxtalk"
template="$(mktemp --suffix=.pot)"
trap 'rm -f "$template"' EXIT
xgettext --from-code=UTF-8 --language=Python -k --keyword=tr \
    --no-wrap --sort-by-file --add-location=file --package-name=TuxTalk --output="$template" ./*.py
sed -i 's/charset=CHARSET/charset=UTF-8/' "$template"
for lang in "$@"; do
    [ -e "locale/$lang.po" ] || msginit --no-translator --no-wrap --locale="$lang" \
        --input="$template" --output-file="locale/$lang.po"
done
for po in locale/*.po; do
    msgmerge --quiet --update --no-fuzzy-matching --no-wrap --add-location=file --backup=none "$po" "$template"
done
