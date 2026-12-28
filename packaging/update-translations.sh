#!/bin/bash
# Brings each translation in src/tuxtalk/translations up to date with the
# texts in the code: xgettext finds every tr("..."), N_("...") and the two
# forms of a counted text, ntr("...", "...", count) (i18n.py),
# and msgmerge adds the new texts to each .po file untranslated, which
# TuxTalk shows in English until they're translated. A text whose English changed counts as
# new: no guessing from a similar one, which could pass for checked.
# Help's pages have their own files, translations/help/<lang>.po, a heading
# or paragraph an entry (help-template.py).
# "./packaging/update-translations.sh it" starts an Italian one too.
set -euo pipefail
# An older xgettext reads Python 2: "\u201c" stays six letters and a tr()
# inside an f-string goes unseen, so those texts drop out of the template and
# msgmerge marks their translations obsolete (Ubuntu 24.04 has 0.21). Exit 3
# says so, for the test that runs this script.
# The version follows the program's name: "xgettext (GNU gettext-tools) 0.21".
banner="$(xgettext --version)"
banner="${banner%%$'\n'*}"
if ! [[ $banner =~ \)[[:space:]]+([0-9]+)\.([0-9]+) ]] \
        || (( 10#${BASH_REMATCH[1]} == 0 && 10#${BASH_REMATCH[2]} < 23 )); then
    echo "This needs GNU gettext 0.23 or newer, which reads Python 3; this is: $banner" >&2
    exit 3
fi
# So ./**/*.py reaches the modules in subfolders: a text xgettext misses
# drops out of the template, and msgmerge marks its translations obsolete.
shopt -s globstar
cd "$(dirname "$0")/../src/tuxtalk"
template="$(mktemp --suffix=.pot)"
help_template="$(mktemp --suffix=.pot)"
trap 'rm -f "$template" "$help_template"' EXIT
xgettext --from-code=UTF-8 --language=Python -k --keyword=tr --keyword=N_ --keyword=ntr:1,2 \
    --no-wrap --sort-by-file --add-location=file --package-name=TuxTalk --output="$template" ./**/*.py
sed -i 's/charset=CHARSET/charset=UTF-8/' "$template"
for lang in "$@"; do
    [ -e "translations/$lang.po" ] || msginit --no-translator --no-wrap --locale="$lang" \
        --input="$template" --output-file="translations/$lang.po"
done
for po in translations/*.po; do
    msgmerge --quiet --update --no-fuzzy-matching --no-wrap --add-location=file --backup=none "$po" "$template"
done
python3 ../../packaging/help-template.py "$help_template"
mkdir -p translations/help
for po in translations/*.po; do
    help_po="translations/help/$(basename "$po")"
    [ -e "$help_po" ] || msginit --no-translator --no-wrap --locale="$(basename "$po" .po)" \
        --input="$help_template" --output-file="$help_po"
    msgmerge --quiet --update --no-fuzzy-matching --no-wrap --backup=none "$help_po" "$help_template"
done
