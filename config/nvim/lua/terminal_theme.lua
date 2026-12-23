-- Follow the account-wide selection, independent of how the editor was launched.
local M = {}
local function xdg(name, default)
	local value = vim.env[name]
	return value and value ~= "" and value or vim.env.HOME .. default
end

local state = xdg("XDG_STATE_HOME", "/.local/state") .. "/terminal-themes/"
local config = xdg("XDG_CONFIG_HOME", "/.config")
local catalog = config .. "/terminal-themes/catalog.json"

local applied_id
local function selection(changed_only)
	-- Also honor choices saved before the Neovim adapter was installed.
	for _, file in ipairs({ "nvim", "current" }) do
		if vim.fn.filereadable(state .. file) == 1 then
			local id = vim.fn.readfile(state .. file, "", 1)[1]
			if changed_only and id and id == applied_id then return nil end
			local data = vim.json.decode(table.concat(vim.fn.readfile(catalog), "\n"))
			for _, entry in ipairs(data.themes) do
				if entry.id == id then return entry end
			end
			error("Unknown saved theme: " .. tostring(id))
		end
	end
end

local function custom(entry)
	-- Generate UI shades, but use the original six syntax accents verbatim.
	local colors = {}
	local root = vim.fs.dirname(vim.fs.dirname(vim.fn.resolve(catalog)))
	for _, line in ipairs(vim.fn.readfile(root .. "/ghostty/themes/" .. entry.ghostty)) do
		local key, value = line:match("^palette%s*=%s*(%d+)%s*=%s*(#%x+)")
		if not key then key, value = line:match("^(%a+)%s*=%s*(#%x+)") end
		if key then colors[key] = value end
	end
	local base16 = require("mini.base16")
	local palette = base16.mini_palette(colors.background, colors.foreground)
	for index, role in ipairs({ "base08", "base0B", "base0A", "base0D", "base0E", "base0C" }) do
		palette[role] = colors[tostring(index)]
	end
	vim.cmd("highlight clear")
	base16.setup({ palette = palette })
	vim.g.colors_name = entry.nvim
	vim.api.nvim_exec_autocmds("ColorScheme", { pattern = entry.nvim })
end

local function apply(entry)
	-- Otherwise changing 'background' can reload the *previous* colorscheme.
	if vim.o.background ~= entry.mode then
		vim.g.colors_name = nil
		vim.o.background = entry.mode
	end
	if entry.nvim == "sonokai" then
		-- All six variants share a colorscheme file. Reset when returning to default.
		vim.g.sonokai_style = entry.sonokai_style or "default"
	end
	if entry.custom then
		custom(entry)
	else
		vim.cmd.colorscheme(entry.nvim)
	end
end

local function fallback(mode)
	apply({ mode = mode, nvim = mode == "light" and "dawnfox" or "nightfox" })
end

function M.reload(changed_only)
	local ok, entry = pcall(selection, changed_only)
	if ok and not entry then return nil end
	local err = entry
	if ok then ok, err = pcall(apply, entry) end
	applied_id = ok and entry.id or nil
	if not ok then
		vim.notify("Neovim theme: " .. tostring(err), vim.log.levels.WARN)
		local mode = type(entry) == "table" and entry.mode or vim.o.background
		fallback(mode)
	end
	return ok
end

local watcher
local function stop()
	if watcher then
		watcher:close()
		watcher = nil
	end
end

function M.setup(prefer_light)
	stop()
	local group = vim.api.nvim_create_augroup("DotfilesTerminalTheme", { clear = true })
	local function reconcile() M.reload(true) end
	-- Allow plugin ColorScheme hooks to run when catching up inside an autocmd.
	vim.api.nvim_create_autocmd({ "FocusGained", "VimResume" }, {
		group = group, callback = reconcile, nested = true,
	})
	vim.api.nvim_create_autocmd("VimLeavePre", { group = group, callback = stop })

	-- Subscribe before reading. Atomic replacement changes the file's inode,
	-- so watch its directory and coalesce rename/change events on the main loop.
	local ok, err = pcall(function()
		vim.fn.mkdir(state, "p", 448) -- 0700
		local handle = assert(vim.uv.new_fs_event())
		watcher = handle
		local pending = false
		assert(handle:start(state, {}, vim.schedule_wrap(function(failure, name)
			if watcher ~= handle then return end
			if failure then
				stop()
				vim.notify("Neovim theme watcher: " .. failure, vim.log.levels.WARN)
				return
			end
			if pending or (name and name ~= "" and vim.fs.basename(name) ~= "nvim") then return end
			pending = true
			vim.defer_fn(function()
				pending = false
				if watcher == handle then reconcile() end
			end, 40)
		end)))
	end)
	if not ok then
		stop()
		vim.notify("Neovim theme watcher: " .. tostring(err), vim.log.levels.WARN)
	end
	if M.reload() == nil then fallback(prefer_light() and "light" or "dark") end
end

return M
