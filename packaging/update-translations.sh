#!/bin/bash
# Brings each translation in src/tuxtalk/translations up to date with the
# texts in the code: xgettext finds every tr("...") (i18n.py), and msgmerge
# adds the new texts to each .po file untranslated, which TuxTalk shows in
# English until they're translated. A text whose English changed counts as
# new: no guessing from a similar one, which could pass for checked.
# "./packaging/update-translations.sh it" starts an Italian one too.
set -euo pipefail
cd "$(dirname "$0")/../src/tuxtalk"
template="$(mktemp --suffix=.pot)"
trap 'rm -f "$template"' EXIT
xgettext --from-code=UTF-8 --language=Python -k --keyword=tr \
    --no-wrap --sort-by-file --add-location=file --package-name=TuxTalk --output="$template" ./*.py
sed -i 's/charset=CHARSET/charset=UTF-8/' "$template"
for lang in "$@"; do
    [ -e "translations/$lang.po" ] || msginit --no-translator --no-wrap --locale="$lang" \
        --input="$template" --output-file="translations/$lang.po"
done
for po in translations/*.po; do
    msgmerge --quiet --update --no-fuzzy-matching --no-wrap --add-location=file --backup=none "$po" "$template"
done
