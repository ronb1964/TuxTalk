#!/bin/bash
# Fail unless LIBEXPAT defines every XML_ function the BINARIES call.
#
#   packaging/check-bundled-expat.sh LIBEXPAT BINARY...
#
# Run by container-build.sh on the AppImage's fallback libexpat and its
# python3 and libpython: a fallback missing one of them would start TuxTalk
# no better than the system's did. An nm that fails, or finds no XML_
# function at all, fails the check too, so it can't pass without checking.
set -euo pipefail

expat="$1"
shift

# nm writes versioned names as XML_x@VERSION or XML_x@@VERSION: compare names.
needed=$(nm -D --undefined-only "$@" | awk '$2 ~ /^XML_/ {sub(/@.*/, "", $2); print $2}' | sort -u)
if [ -z "$needed" ]; then
    echo "❌ no XML_ function found in $*: the libexpat check would prove nothing"
    exit 1
fi
defined=$(nm -D --defined-only "$expat" | awk '{sub(/@.*/, "", $3); print $3}' | sort -u)
missing=$(comm -23 <(printf '%s\n' "$needed") <(printf '%s\n' "$defined"))
if [ -n "$missing" ]; then
    printf '❌ the bundled libexpat lacks what the bundled Python calls:\n%s\n' "$missing"
    exit 1
fi
echo "   ✅ the bundled libexpat has all $(printf '%s\n' "$needed" | wc -l) functions Python calls"
