# dotfiles

## SSH identities and agents

Run `make all` for the full dotfiles setup; SSH setup runs last, after the existing setup steps succeed, including with parallel Make.
For SSH setup alone, run `make setup-ssh` from this checkout on each Mac or systemd-based Linux machine.
The SSH setup is idempotent and does not copy keys or authenticate to GitHub.
It needs Bash, Git, OpenSSH, and a running systemd user manager on Linux.

- The existing `~/.ssh/config` is preserved verbatim as `~/.ssh/config.local`.
- The shared configuration and platform-specific agent configuration are linked into `~/.ssh`.
- Existing custom host aliases, users, ports, jump hosts, and explicit overrides remain in `config.local`.
- Unknown conflicting files are never overwritten.
- A small Git authentication fragment is included without replacing independent global Git settings.
- Linux enables and starts one `ssh-agent.service` per user, at `$XDG_RUNTIME_DIR/ssh-agent.sock`.
- macOS uses the existing Apple agent and login Keychain, not a shell-spawned agent.

Keep private keys outside this repository, owned by your user and readable only by you.
The default GitHub identity is `~/.ssh/ldelossa_github_id_rsa`.
If a machine uses another key, override `Host github.com` and `IdentityFile` in `~/.ssh/config.local`.
An existing `Host github.com` identity is retained.
`IdentityFile` entries are additive in OpenSSH, so configure only the intended GitHub identities.

### Existing terminal blocks and unlocking

In existing zsh blocks, refresh the local-agent selection once:

```sh
source ~/zsh.d/ssh.sh
```

New shells select the local agent automatically, including shells in Rex.
Shell startup never spawns an agent, prompts for passphrases, or searches arbitrary sockets.
On macOS, SSH logins can discover the desktop agent through its launchd GUI domain.
If no desktop agent exists, direct private-key authentication still works.

The first SSH use of a configured identity unlocks it if necessary and adds it to the agent.
Alternatively, explicitly load the existing default keys:

```sh
ssh-unlock
# Or select only particular keys:
ssh-unlock ~/.ssh/ldelossa_github_id_rsa ~/.ssh/ldelossa-rsa-2.pem
```

The defaults are the GitHub key, `ldelossa-rsa-2.pem`, and `google_compute_engine`, but only when those files exist.
Keys remain in memory until the agent exits or they are removed.
Linux agent restarts and reboots require unlocking again.
No passphrases or tokens are stored in dotfiles.
An unencrypted explicitly configured key can authenticate without an agent.

Linux service enablement starts the agent when the user manager starts.
For availability before login and after the last logout, opt into user lingering separately with `loginctl enable-linger "$USER"`.
Setup does not change lingering, stop older agents, restart Rex, or close sessions.
Old agents can be retired separately once existing sessions no longer use them.

### Git transport policy

- Isovalent repositories always use HTTPS, including legacy SSH remote URLs.
- Other repositories retain the protocol specified in their remote URL.
- SSH configuration does not affect HTTPS credentials.
- Isovalent HTTPS credentials come from the machine-local `gh auth git-credential` helper through PATH.

Authenticate `gh` on each machine that needs Isovalent access, using the organization-approved login and SSO flow.
SSH keys are not a substitute for that HTTPS login.
Do not add a blanket HTTPS-to-SSH URL rewrite.
A checkout can have an Isovalent HTTPS origin while its current branch tracks a public upstream over SSH.

### Checks

```sh
ssh -G github.com
ssh-add -l
ssh -T git@github.com
# Linux only:
systemctl --user status ssh-agent.service
```

GitHub prints a successful authentication message but exits with status 1 because it does not provide shell access.
For read-only repository checks, use `git ls-remote`, not `git pull`.
