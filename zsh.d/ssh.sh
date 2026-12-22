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

# Record only the expanded ControlPath of interactive logins, never SSH argv.
# This does not create a master. Commands, transfers and forwarded sessions
# on the remote side must still have the usual ssh behavior.
_dotfiles_ssh() {
    local -x TERM=xterm-256color
    local record='' dir control line
    local -a login
    login=("$@")
    while (( ${#login} > 1 )); do
        case ${login[1]} in
            -p|-l|-J|-S|-F|-i) shift 2 login ;;
            -4|-6|-A|-a|-X|-Y|-t|-tt|-v|-vv|-vvv) shift login ;;
            *) break ;;
        esac
    done
    if [[ -t 0 && -t 1 && -z ${SSH_CONNECTION:-}${SSH_TTY:-} && ${#login} == 1 && ${login[1]} != -* ]]; then
        for line in "${(@f)$(command ssh -G "$@" 2>/dev/null)}"; do
            if [[ $line == 'controlpath /'* ]]; then
                control=${line#controlpath }
                dir=${XDG_STATE_HOME:-$HOME/.local/state}/terminal-themes/connections
                if command mkdir -p -m 700 "$dir" && record=$(mktemp "$dir/ssh-$$.XXXXXXXX"); then
                    print -r -- "$control" >| "$record"
                fi
                break
            fi
        done
    fi
    {
        command ssh "$@"
    } always {
        [[ -z $record ]] || command rm -f -- "$record"
    }
}

alias ssh='_dotfiles_ssh'
alias s=ssh

function sshu() {
    ssh louis@"${1}"
}
function sshr() {
    ssh root@"${1}"
}
