#!/usr/bin/env bash
# Shared by the Fedora and Rocky Linux server setup scripts.
set -eu

version=v0.5.0
arch=$(uname -m)
case "$arch" in
    x86_64) sha256=f591571e2916a23e4c4b6235d338e4a51b5502fd158c2831cb0dc908cc023f96 ;;
    aarch64) sha256=c5147629950087c186ad5f7f2fe983f9b468d6ba03c7813b15037c32811eeacb ;;
    *) printf 'No rumdl build configured for %s\n' "$arch" >&2; exit 1 ;;
esac

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
archive="rumdl-$version-$arch-unknown-linux-gnu.tar.gz"
curl -fsSL "https://github.com/rvben/rumdl/releases/download/$version/$archive" -o "$tmp/$archive"
printf '%s  %s\n' "$sha256" "$tmp/$archive" | sha256sum --check -
tar -xzf "$tmp/$archive" -C "$tmp" rumdl
install -Dm755 "$tmp/rumdl" "$HOME/.local/bin/rumdl"
