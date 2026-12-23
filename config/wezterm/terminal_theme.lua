-- Shared host-local selection. Never writes state or changes a remote terminal.
local wezterm = require 'wezterm'
local M = {}

local function env_path(name, fallback)
	local value = os.getenv(name)
	return value and value ~= '' and value or fallback
end

local function read(path)
	local file = io.open(path, 'r')
	if not file then return nil end
	local content = file:read(65537)
	file:close()
	if content and #content > 65536 then error('Theme file is too large: ' .. path) end
	return content or ''
end

local function watch(path)
	-- Config selection can be absent initially. The CLI also touches the main
	-- config after a selection, guaranteeing an already-watched reload target.
	wezterm.add_to_config_reload_watch_list(path)
end

local function contrasting(background, foreground, base)
	local bg = wezterm.color.parse(background)
	local best, contrast = foreground, 0
	for _, candidate in ipairs({ foreground, base, '#000000', '#ffffff' }) do
		local ratio = bg:contrast_ratio(wezterm.color.parse(candidate))
		if ratio > contrast then best, contrast = candidate, ratio end
	end
	return best
end

local function palette_config(entry, scheme)
	local bg = wezterm.color.parse(scheme.background)
	local dark = entry.mode == 'dark'
	local hover = tostring(dark and bg:lighten(0.08) or bg:darken(0.06))
	local border = tostring(dark and bg:lighten(0.16) or bg:darken(0.14))
	local accent = scheme.ansi[5]
	local label = scheme.ansi[4]
	local active_fg = contrasting(accent, scheme.foreground, scheme.background)
	return {
		scheme = entry.wezterm,
		id = entry.id,
		tab = {
			bar_bg = scheme.background,
			bar_fg = scheme.foreground,
			active_bg = accent,
			active_fg = active_fg,
			inactive_bg = scheme.background,
			inactive_fg = scheme.foreground,
			hover_bg = hover,
			hover_fg = scheme.foreground,
			border = border,
		},
		colors = {
			split = border,
			quick_select_label_bg = { Color = label },
			quick_select_label_fg = { Color = contrasting(label, scheme.foreground, scheme.background) },
			quick_select_match_bg = { Color = accent },
			quick_select_match_fg = { Color = active_fg },
		},
	}
end

-- The bundled GitHub schemes share a single palette file with Rex and Ghostty.
-- Only parse the fixed hex-color subset used by these checked-in files.
local function bundled_scheme(root, entry)
	if not entry.ghostty:match('^Dotfiles GitHub [A-Za-z ]+$') then error('Invalid palette name') end
	local path = root .. '/ghostty/themes/' .. entry.ghostty
	watch(path)
	local text = assert(read(path), 'Missing bundled palette: ' .. path)
	local scheme = { ansi = {}, brights = {} }
	local fields = {
		foreground = 'foreground', background = 'background',
		['cursor-color'] = 'cursor_bg', ['cursor-text'] = 'cursor_fg',
		['selection-background'] = 'selection_bg', ['selection-foreground'] = 'selection_fg',
	}
	for line in text:gmatch('[^\r\n]+') do
		local key, color = line:match('^([%a%-]+) = (#%x%x%x%x%x%x)$')
		if fields[key] then scheme[fields[key]] = color end
		local index, slot = line:match('^palette = (%d+)=(#%x%x%x%x%x%x)$')
		if index then
			local i = tonumber(index)
			local bank = i < 8 and scheme.ansi or scheme.brights
			bank[i % 8 + 1] = slot
		end
	end
	for i = 1, 8 do
		assert(scheme.ansi[i] and scheme.brights[i], 'Incomplete bundled palette: ' .. path)
	end
	assert(scheme.foreground and scheme.background, 'Missing foreground/background: ' .. path)
	return scheme
end

function M.resolve(custom_schemes)
	local root = env_path('XDG_CONFIG_HOME', wezterm.home_dir .. '/.config')
	local state_root = env_path('XDG_STATE_HOME', wezterm.home_dir .. '/.local/state')
	local current_path = state_root .. '/terminal-themes/current'
	local catalog_path = root .. '/terminal-themes/catalog.json'
	watch(current_path)
	watch(catalog_path)

	local ok, result = pcall(function()
		local current = read(current_path)
		if not current then return nil end
		current = current:match('^%s*(.-)%s*$')
		if not current:match('^[a-z0-9][a-z0-9%-]*$') then error('Invalid saved theme ID') end
		local catalog_text = read(catalog_path)
		if not catalog_text then error('Theme catalog missing; install ~/.config/terminal-themes') end
		local catalog = wezterm.json_parse(catalog_text)
		if catalog.version ~= 1 or type(catalog.themes) ~= 'table' then
			error('Unsupported theme catalog')
		end
		for _, entry in ipairs(catalog.themes) do
			if entry.id == current then
				if entry.mode ~= 'dark' and entry.mode ~= 'light' then error('Invalid theme mode') end
				if entry.bundled then
					custom_schemes[entry.wezterm] = bundled_scheme(root, entry)
				end
				local scheme = (custom_schemes or {})[entry.wezterm]
					or wezterm.color.get_builtin_schemes()[entry.wezterm]
				if not scheme then error('WezTerm scheme unavailable: ' .. tostring(entry.wezterm)) end
				return palette_config(entry, scheme)
			end
		end
		error('Unknown saved theme: ' .. current)
	end)
	if not ok then
		wezterm.log_warn('theme: ' .. tostring(result) .. '; keeping the existing appearance fallback')
		return nil
	end
	return result
end

return M
