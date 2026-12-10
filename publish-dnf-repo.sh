#!/bin/bash
# TuxTalk dnf repository
# ======================
# Writes the index of TuxTalk's dnf repository into docs/rpm/,
# which the website serves at https://tuxtalk.app/rpm/. The index lists only
# this version's signed .rpm and points at its copy on the GitHub release, so
# the website holds a few small files and the package is downloaded from
# GitHub, as before. The index is signed too (repomd.xml.asc), so dnf refuses
# one that was changed on the way. zypper can't use it: it ignores the index's
# xml:base and asks the website for the package itself.
#
# Run it after ./build-rpm.sh, and commit and push docs/rpm only once the
# GitHub release is up: until then the index would point at a missing file.
#
# Requires: createrepo_c, and the signing key (packaging/rpm-signing.sh).

set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

# shellcheck source=packaging/stage-from-appimage.sh
source "$PROJECT_DIR/packaging/stage-from-appimage.sh"
# shellcheck source=packaging/rpm-signing.sh
source "$PROJECT_DIR/packaging/rpm-signing.sh"
require_signing_key createrepo_c rpmkeys

VERSION=$(project_version "$PROJECT_DIR")
RPM_BASENAME="tuxtalk-${VERSION}-1.x86_64.rpm"
REPO="$PROJECT_DIR/docs/rpm"
PUBLIC_KEY="$REPO/RPM-GPG-KEY-tuxtalk"
RELEASE_URL="https://github.com/ronb1964/TuxTalk/releases/download/v${VERSION}/"

if [ ! -f "$RPM_BASENAME" ]; then
    echo "❌ $RPM_BASENAME not found. Run ./build-rpm.sh first." >&2
    exit 1
fi
if ! check_rpm_signed "$RPM_BASENAME" "$PUBLIC_KEY"; then
    echo "❌ $RPM_BASENAME isn't signed with the TuxTalk key. Run ./build-rpm.sh again." >&2
    exit 1
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cp "$RPM_BASENAME" "$WORK/"

# gz rather than createrepo_c's zstd default: older dnf and zypper can't read zstd.
createrepo_c --quiet --general-compress-type=gz --baseurl "$RELEASE_URL" "$WORK"
gpg --batch --yes --local-user "$RPM_SIGNING_KEY" --armor --detach-sign \
    --output "$WORK/repodata/repomd.xml.asc" "$WORK/repodata/repomd.xml"

rm -rf "$REPO/repodata"
mv "$WORK/repodata" "$REPO/repodata"

echo "📚 dnf repository index for $VERSION written to docs/rpm/repodata"
echo "   It points at $RELEASE_URL$RPM_BASENAME"
echo "   Commit and push docs/rpm after the GitHub release is up."
