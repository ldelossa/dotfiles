# One local agent per user. Never spawn agents or unlock keys at shell startup.
_dotfiles_ssh_agent() {
    local agent
    case "$(uname -s)" in
        Linux)
            export SSH_AUTH_SOCK="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/ssh-agent.sock"
            ;;
        Darwin)
            agent=$(launchctl getenv SSH_AUTH_SOCK 2>/dev/null)
            if [[ -z "$agent" ]]; then
                # SSH logins may be outside the desktop's launchd namespace.
                agent=$(launchctl print "gui/$(id -u)" 2>/dev/null |
                    awk '$1 == "SSH_AUTH_SOCK" && $2 == "=>" { print $3; exit }')
            fi
            if [[ -n "$agent" ]]; then
                export SSH_AUTH_SOCK="$agent"
            else
                unset SSH_AUTH_SOCK
            fi
            ;;
    esac
}
_dotfiles_ssh_agent

# Optional eager unlock. Otherwise AddKeysToAgent loads a key on first SSH use.
ssh-unlock() {
    _dotfiles_ssh_agent
    if [[ -z "${SSH_AUTH_SOCK:-}" || ! -S "$SSH_AUTH_SOCK" ]]; then
        printf 'No local SSH agent. On Linux, run make setup-ssh in dotfiles.\n' >&2
        return 1
    fi
    local key
    local -a keys
    keys=("$@")
    if [[ ${#keys[@]} -eq 0 ]]; then
        for key in "$HOME/.ssh/ldelossa_github_id_rsa" \
                   "$HOME/.ssh/ldelossa-rsa-2.pem" \
                   "$HOME/.ssh/google_compute_engine"; do
            [[ -f "$key" ]] && keys+=("$key")
        done
    fi
    if [[ ${#keys[@]} -eq 0 ]]; then
        printf 'No default private keys found; pass key paths to ssh-unlock.\n' >&2
        return 1
    fi
    case "$(uname -s)" in
        Darwin) /usr/bin/ssh-add --apple-use-keychain "${keys[@]}" ;;
        *) command ssh-add "${keys[@]}" ;;
    esac
}

alias ssh="TERM=xterm-256color ssh"
alias s=ssh

function sshu() {
    ssh louis@"${1}"
}
function sshr() {
    ssh root@"${1}"
}
