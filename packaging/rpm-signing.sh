#!/bin/bash
# Shared by scripts/build-rpm.sh and scripts/publish-dnf-repo.sh: the key the .rpm and the dnf
# repository's index are signed with, and the checks both make before using it.
# The key is used for nothing else. Its public half is docs/rpm/RPM-GPG-KEY-tuxtalk,
# served at https://tuxtalk.app/rpm/, with its fingerprint in the README.

RPM_SIGNING_KEY=7FC03E3847D0B22A8DA8E46B7ECD85C5B5AD1597

# require_signing_key TOOL...
# Stops the build unless each TOOL is installed and the signing key's private
# half is in this user's keyring: an unsigned package must never reach a release.
require_signing_key() {
    local tool
    for tool in "$@"; do
        if ! command -v "$tool" >/dev/null 2>&1; then
            echo "❌ $tool not found. Install it with:  sudo dnf install rpm-sign createrepo_c" >&2
            exit 1
        fi
    done
    if ! gpg --batch --list-secret-keys "$RPM_SIGNING_KEY" >/dev/null 2>&1; then
        echo "❌ The TuxTalk package-signing key ($RPM_SIGNING_KEY) isn't in this keyring." >&2
        exit 1
    fi
}

# check_rpm_signed FILE PUBLIC_KEY
# Checks FILE's signature against PUBLIC_KEY alone, in a throwaway rpm database,
# so a key the computer happens to trust can't make a bad signature pass.
check_rpm_signed() {
    local db
    db="$(mktemp -d)"
    rpmkeys --dbpath "$db" --import "$2" &&
        rpmkeys --dbpath "$db" --checksig "$1" | grep -q "signatures OK"
    local ok=$?
    rm -rf "$db"
    return $ok
}
