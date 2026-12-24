# Host-local terminal palette command. Resolve symlinks back into the dotfiles.
typeset -g _DOTFILES_THEME_COMMAND="${${(%):-%N}:A:h:h}/config/terminal-themes/theme.py"

function theme() {
	if ! (( ${+commands[python3]} )); then
		print -u2 -- 'theme: Python 3 is required for the host-side selector.'
		return 1
	fi
	command python3 "$_DOTFILES_THEME_COMMAND" "$@"
}

function _dotfiles_theme() {
	local -a choices
	case $CURRENT in
		2)
			choices=( 'list:List curated palettes' 'current:Show saved selection' 'set:Choose a palette'
				'pick:Preview locally; Enter applies everywhere' 'sync:Resend to editors and remote Rex apps'
				'doctor:Check adapters, Rex host IDs and editor selections' 'hosts:List Rex host labels'
				'exclude:Skip theme delivery over Rex to a host' 'include:Re-enable Rex theme delivery'
				'exclusions:List excluded Rex hosts' )
			_describe 'theme command' choices
			;;
		3)
			if [[ $words[2] == set ]]; then
				choices=( "${(@f)$(theme _complete)}" )
				_describe 'terminal palette' choices
			fi
			;;
	esac
}

if (( ${+functions[compdef]} )); then
	compdef _dotfiles_theme theme
fi
