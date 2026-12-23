#!/usr/bin/env bash
# Shared local/remote receiver. Write one canonical ID, never run an editor.
set -eu
umask 077
export LC_ALL=C

# The host resolves aliases. Check the receiving checkout too, since it may
# not yet have a new theme. Each catalog entry has its own "id" field.
catalog=$(dirname "${BASH_SOURCE[0]}")/catalog.json
if [[ $# != 1 || ! ${1:-} =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ]] ||
    ! grep -Eq '"id"[[:space:]]*:[[:space:]]*"'"$1"'"' "$catalog"; then
    printf 'Expected a canonical theme ID from %s\n' "$catalog" >&2
    exit 1
fi

dir=${XDG_STATE_HOME:-$HOME/.local/state}/terminal-themes
mkdir -p "$dir"
target=$dir/nvim
if [[ -L $target || ( -e $target && ! -f $target ) ]]; then
    printf 'Not a regular managed file: %s\n' "$target" >&2
    exit 1
fi

# Same-directory rename means watchers always see a complete selection.
tmp=$(mktemp "$dir/.nvim.XXXXXXXX")
trap 'rm -f "$tmp"' EXIT
printf '%s\n' "$1" > "$tmp"
mv -f "$tmp" "$target"
printf 'Neovim: saved %s.\n' "$1"
