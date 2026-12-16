#!/usr/bin/env bash
# Install configuration only. Private keys and HTTPS logins stay machine-local.
set -eu

repo=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
case "$(uname -s)" in
    Linux) platform=linux ;;
    Darwin) platform=macos ;;
    *) printf 'Unsupported operating system.\n' >&2; exit 1 ;;
esac

# Refuse unknown files rather than replacing a user's configuration.
link_config() {
    local source=$1 destination=$2
    if [[ "$source" -ef "$destination" ]]; then
        return
    fi
    if [[ -e "$destination" || -L "$destination" ]]; then
        printf 'Refusing to replace %s; move it aside explicitly first.\n' "$destination" >&2
        return 1
    fi
    ln -s "$source" "$destination"
}

config="$HOME/.ssh/config"
local_config="$HOME/.ssh/config.local"
shared_config="$repo/config/ssh/config"
agent_config="$HOME/.ssh/dotfiles-agent.conf"
platform_config="$repo/config/ssh/$platform.conf"

# Preflight before moving the existing main configuration.
if [[ ! "$shared_config" -ef "$config" ]] && [[ -e "$config" || -L "$config" ]]; then
    if [[ -e "$local_config" || -L "$local_config" ]]; then
        printf 'Both %s and %s exist; merge them explicitly before setup.\n' "$config" "$local_config" >&2
        exit 1
    fi
fi
if [[ -e "$agent_config" || -L "$agent_config" ]] && [[ ! "$platform_config" -ef "$agent_config" ]]; then
    printf 'Refusing to replace %s.\n' "$agent_config" >&2
    exit 1
fi
if [[ "$platform" == linux ]]; then
    command -v systemctl >/dev/null || { printf 'Linux setup requires a systemd user manager.\n' >&2; exit 1; }
    unit="$HOME/.config/systemd/user/ssh-agent.service"
    if [[ -e "$unit" || -L "$unit" ]] && [[ ! "$repo/config/systemd/user/ssh-agent.service" -ef "$unit" ]]; then
        printf 'Refusing to replace %s.\n' "$unit" >&2
        exit 1
    fi
fi

mkdir -p "$HOME/.ssh"
chmod 700 "$HOME/.ssh"
if [[ ! "$shared_config" -ef "$config" ]] && [[ -e "$config" || -L "$config" ]]; then
    mv "$config" "$local_config"
    printf 'Preserved existing hosts in %s\n' "$local_config"
fi
link_config "$shared_config" "$config"
link_config "$platform_config" "$agent_config"

if [[ "$platform" == linux ]]; then
    mkdir -p "$HOME/.config/systemd/user"
    link_config "$repo/config/systemd/user/ssh-agent.service" "$unit"
    systemctl --user daemon-reload
    systemctl --user enable --now ssh-agent.service
fi

# Use Git's configuration interface to preserve independent global settings.
# --path expands an existing ~/ include, so repeated setup does not duplicate it.
if ! git config --global --path --get-all include.path |
    grep -Fx "$repo/config/git/github-auth.conf" >/dev/null; then
    git config --global --add include.path "$repo/config/git/github-auth.conf"
fi

printf 'SSH configuration installed for %s.\n' "$platform"
printf 'In existing zsh blocks: source ~/zsh.d/ssh.sh\n'
printf 'Keys unlock on first SSH use, or explicitly with ssh-unlock.\n'
