# Palette-relative Pure and fast-syntax-highlighting colors.
# Source after Slimzsh/plugin initialization. No per-theme state or cache writes.
() {
	emulate -L zsh
	local role color
	local -A prompt_roles=(
		path blue
		prompt:success green
		prompt:error red
		prompt:continuation default
		git:branch green
		git:branch:cached yellow
		git:arrow cyan
		git:stash cyan
		git:dirty magenta
		git:action yellow
		execution_time yellow
		host default
		user default
		user:root default
		virtualenv default
		suspended_jobs red
		custom:prefix default
		custom:suffix default
		node_version green
	)
	for role color in "${(@kv)prompt_roles}"; do
		zstyle ":prompt:pure:$role" color "$color"
	done

	# Pure reads these styles on its next render. Keep its layout and symbols.
	(( ${+functions[prompt_pure_set_colors]} )) && prompt_pure_set_colors

	if (( ${+parameters[FAST_HIGHLIGHT_STYLES]} )); then
		local key style
		local -A styles=(
			default none
			unknown-token fg=red,bold
			reserved-word fg=yellow
			subcommand fg=yellow
			alias fg=green
			suffix-alias fg=green
			global-alias fg=green,bold
			builtin fg=green
			function fg=green
			command fg=green
			precommand fg=green
			commandseparator none
			hashed-command fg=green
			path fg=magenta
			path-to-dir fg=magenta,underline
			path_pathseparator none
			globbing fg=blue,bold
			globbing-ext fg=blue,bold
			history-expansion fg=blue,bold
			single-hyphen-option fg=cyan
			double-hyphen-option fg=cyan
			back-quoted-argument none
			single-quoted-argument fg=yellow
			double-quoted-argument fg=yellow
			dollar-quoted-argument fg=yellow
			back-or-dollar-double-quoted-argument fg=cyan
			back-dollar-quoted-argument fg=cyan
			assign none
			redirection none
			comment fg=default,italic
			variable fg=cyan
			mathvar fg=blue,bold
			mathnum fg=magenta
			matherr fg=red
			assign-array-bracket fg=green
			for-loop-variable none
			for-loop-operator fg=yellow
			for-loop-number fg=magenta
			for-loop-separator fg=yellow,bold
			exec-descriptor fg=yellow,bold
			here-string-tri fg=yellow
			here-string-text fg=yellow
			here-string-var fg=cyan
			case-input fg=green
			case-parentheses fg=yellow
			case-condition fg=cyan,bold
			paired-bracket standout
			bracket-level-1 fg=green,bold
			bracket-level-2 fg=yellow,bold
			bracket-level-3 fg=cyan,bold
			single-sq-bracket fg=green
			double-sq-bracket fg=green
			double-paren fg=yellow
			correct-subtle fg=blue
			incorrect-subtle fg=red
			subtle-separator fg=green
			subtle-bg standout
			recursive-base none
			secondary dotfiles
		)
		# A dedicated in-memory prefix prevents cached primary/secondary themes
		# from restoring fixed indexed colors in nested command substitutions.
		for key style in "${(@kv)styles}"; do
			FAST_HIGHLIGHT_STYLES[dotfiles$key]=$style
		done
		typeset -g FAST_THEME_NAME=dotfiles
		zstyle :plugin:fast-syntax-highlighting theme dotfiles
	fi
}
