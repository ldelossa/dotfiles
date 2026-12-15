# Use the systemd-managed ssh-agent. Prefer an already-set agent (ssh -A or
# Rex forwarding) when it actually has keys, but fall back to the systemd agent
# when SSH_AUTH_SOCK is unset, dead, or empty. A dead forwarded socket is common
# after a reboot.
if ! ssh-add -l &>/dev/null; then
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
