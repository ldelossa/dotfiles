configs := $(notdir $(wildcard ./config/*))
user_configs := $(addprefix $(HOME)/.config/, $(configs))

default:
	@echo Usage:
	@echo make link-configs 			- link ./config dirs to home directory
	@echo make link-zsh					- link zshrc and zsh.d directories
	@echo make link-gdb-config			- link .gdbinit to ~/.gdbinit
	@echo make link-lldb-config			- link .lldbinit to ~/.lldbinit
	@echo make link-global-gitignore	- link and configure git with global .gitignore file
	@echo make link-clang-format	    - link global clang-format
	@echo make link-git-config 	    	- link global git config
	@echo make link-electron-flags		- link electron-flags.conf and code-flag.conf
	@echo make setup-ssh			- install SSH identities and the local agent
	@echo resulting config directories: \
		$(user_configs)

all: link-configs link-zsh link-gdb-config link-lldb-config link-global-gitignore \
	link-clang-format link-mail link-docker-config link-git-config link-electron-flags \
	link-claude-code link-pi link-zed
	$(MAKE) setup-ssh

.PHONY: all setup-ssh link-pi link-pi-plan-tools
setup-ssh:
	bash ./scripts/setup-ssh.sh

link-configs: $(user_configs)

$(user_configs):
	-mkdir $(HOME)/.config
	-unlink $@
	ln -s $(subst $(HOME)/.config,$(shell pwd)/config,$@) $@

link-zsh:
	-unlink ~/.zshrc
	-unlink ~/zsh.d
	ln -s $(HOME)/git/dotfiles/zshrc $(HOME)/.zshrc
	ln -s $(HOME)/git/dotfiles/zsh.d $(HOME)/zsh.d

link-gdb-config:
	-unlink $(HOME)/.gdbinit
	ln -s $(HOME)/git/dotfiles/config/gdb/gdbinit $(HOME)/.gdbinit

link-lldb-config:
	-unlink $(HOME)/.lldbinit
	ln -s $(HOME)/git/dotfiles/config/lldb/lldbinit $(HOME)/.lldbinit

link-global-gitignore:
	-unlink ~/.gitignore
	ln -s $(HOME)/git/dotfiles/global_git_ignore $(HOME)/.gitignore
	git config --global core.excludesfile '~/.gitignore'

link-docker-config:
	-unlink ~/.docker/config.json
	ln -s $(HOME)/git/dotfiles/config/.docker/config.json $(HOME)/.docker/config.json

link-clang-format:
	-unlink ~/.clang-format
	ln -s $(HOME)/git/dotfiles/config/clang-format/clang-format $(HOME)/.clang-format

link-mail:
	-unlink ~/.config/mutt
	ln -s ~/Dropbox/Fedora/system_setup/mutt ~/.config/mutt
	-unlink ~/.msmtprc
	ln -s ~/Dropbox/Fedora/system_setup/.msmtprc ~/.msmtprc
	-unlink ~/.mbsyncrc
	ln -s ~/Dropbox/Fedora/system_setup/mbsync/.mbsyncrc ~/.mbsyncrc

link-git-config:
	-unlink ~/.gitconfig
	ln -s $(HOME)/git/dotfiles/config/git/gitconfig $(HOME)/.gitconfig

link-electron-flags:
	-unlink ~/.config/electron-flags.conf
	ln -s $(HOME)/git/dotfiles/config/electron-flags.conf $(HOME)/.config/electron-flags.conf
	-unlink ~/.config/code-flags.conf
	ln -s $(HOME)/git/dotfiles/config/code-flags.conf $(HOME)/.config/code-flags.conf

link-claude-code:
	-unlink ~/.claude/CLAUDE.md
	ln -s $(HOME)/git/dotfiles/config/claude/CLAUDE.md $(HOME)/.claude/CLAUDE.md

link-pi-plan-tools:
	mkdir -p "$(HOME)/.pi/agent/extensions" "$(HOME)/.pi/agent/skills"
	@if [ "$$(readlink "$(HOME)/.pi/agent/extensions/plan-mode")" = "$(CURDIR)/config/pi/extensions/plan-mode" ]; then unlink "$(HOME)/.pi/agent/extensions/plan-mode"; fi
	ln -sfn "$(CURDIR)/config/pi/extensions/plan-tools" "$(HOME)/.pi/agent/extensions/plan-tools"
	ln -sfn "$(CURDIR)/config/pi/skills/visual-prototype" "$(HOME)/.pi/agent/skills/visual-prototype"

link-pi: link-pi-plan-tools
	-unlink ~/.pi/agent/AGENTS.md
	ln -s $(HOME)/git/dotfiles/config/pi/AGENTS.md $(HOME)/.pi/agent/AGENTS.md
	-unlink ~/.pi/agent/settings.json
	ln -s $(HOME)/git/dotfiles/config/pi/settings.json $(HOME)/.pi/agent/settings.json
	-unlink ~/.pi/agent/keybindings.json
	ln -s $(HOME)/git/dotfiles/config/pi/keybindings.json $(HOME)/.pi/agent/keybindings.json
	-unlink ~/.pi/agent/ask-user.json
	ln -s $(HOME)/git/dotfiles/config/pi/ask-user.json $(HOME)/.pi/agent/ask-user.json
	mkdir -p $(HOME)/.pi/agent/extensions
	ln -sf $(HOME)/git/dotfiles/config/pi/extensions/session-branches.ts $(HOME)/.pi/agent/extensions/session-branches.ts
	ln -sf $(HOME)/git/dotfiles/config/pi/extensions/clipboard-osc52.ts $(HOME)/.pi/agent/extensions/clipboard-osc52.ts
	cd $(HOME)/git/dotfiles/config/pi/extensions/edit-last && npm ci --omit=dev --ignore-scripts
	ln -sfn $(HOME)/git/dotfiles/config/pi/extensions/edit-last $(HOME)/.pi/agent/extensions/edit-last

link-zed:
	-unlink ~/.config/zed/settings.json
	-unlink ~/.config/zed/keymap.json
	ln -s $(HOME)/git/dotfiles/config/zed/settings.json $(HOME)/.config/zed/settings.json
	ln -s $(HOME)/git/dotfiles/config/zed/keymap.json $(HOME)/.config/zed/keymap.json
