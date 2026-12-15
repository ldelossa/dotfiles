# Use the systemd-managed ssh-agent. Never clobber an existing SSH_AUTH_SOCK
# (e.g. one forwarded over `ssh -A`, or Rex's), so the host's keys can chain
# forward to remotes.
if [[ -z "${SSH_AUTH_SOCK:-}" ]]; then
  export SSH_AUTH_SOCK="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/ssh-agent.sock"
fi

# Load the passphrase-protected keys into the agent. Run once after boot.
function ssh-unlock() {
  ssh-add ~/.ssh/ldelossa_cisco_rsa ~/.ssh/google_compute_engine
}

alias ssh="TERM=xterm-256color ssh"
alias s=ssh

function sshu() {
    ssh louis@"${1}"
}
function sshr() {
    ssh root@"${1}"
}
