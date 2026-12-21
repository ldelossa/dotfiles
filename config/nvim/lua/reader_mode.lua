local M = {}

local buffers = {}
local windows = {}
local last_window

local reading_options = {
	wrap = true,
	linebreak = true,
	breakindent = true,
	list = false,
	colorcolumn = "",
}

local function restore_window(win)
	local saved = windows[win]
	windows[win] = nil
	if not saved or not vim.api.nvim_win_is_valid(win) then return end
	for name, value in pairs(saved.options) do
		vim.api.nvim_set_option_value(name, value, { win = win, scope = "local" })
	end
end

local function apply_window(win)
	if not vim.api.nvim_win_is_valid(win) then return end
	local buf = vim.api.nvim_win_get_buf(win)
	if windows[win] and windows[win].buf ~= buf then
		restore_window(win)
	end
	if not buffers[buf] then return end
	if not windows[win] then
		local options = {}
		for name in pairs(reading_options) do
			options[name] = vim.api.nvim_get_option_value(name, { win = win, scope = "local" })
		end
		windows[win] = { buf = buf, options = options }
	end
	for name, value in pairs(reading_options) do
		vim.api.nvim_set_option_value(name, value, { win = win, scope = "local" })
	end
end

local function set_navigation(buf)
	local mappings = {}
	vim.api.nvim_buf_call(buf, function()
		for _, key in ipairs({ "j", "k" }) do
			local mapping = vim.fn.maparg(key, "n", false, true)
			if mapping.buffer == 1 then mappings[key] = mapping end
			vim.keymap.set("n", key, function()
				return vim.v.count == 0 and ("g" .. key) or key
			end, {
				buffer = buf,
				expr = true,
				silent = true,
				desc = "ReaderMode: move by displayed line",
			})
		end
	end)
	return mappings
end

local function restore_navigation(buf, mappings)
	if not vim.api.nvim_buf_is_valid(buf) then return end
	vim.api.nvim_buf_call(buf, function()
		for _, key in ipairs({ "j", "k" }) do
			vim.keymap.del("n", key, { buffer = buf })
			if mappings[key] then vim.fn.mapset("n", false, mappings[key]) end
		end
	end)
end

function M.is_enabled(buf)
	return buffers[buf or vim.api.nvim_get_current_buf()] ~= nil
end

function M.enable(buf)
	buf = buf or vim.api.nvim_get_current_buf()
	if vim.bo[buf].filetype ~= "markdown" then
		vim.notify("ReaderMode is only available in Markdown buffers", vim.log.levels.WARN)
		return
	end
	if buffers[buf] then return end
	buffers[buf] = { mappings = set_navigation(buf) }
	vim.b[buf].reader_mode = true
	for _, win in ipairs(vim.fn.win_findbuf(buf)) do apply_window(win) end
	vim.api.nvim_buf_call(buf, function()
		require("render-markdown").buf_enable()
	end)
end

function M.disable(buf)
	buf = buf or vim.api.nvim_get_current_buf()
	local saved = buffers[buf]
	if not saved then return end
	buffers[buf] = nil
	vim.b[buf].reader_mode = nil
	vim.api.nvim_buf_call(buf, function()
		require("render-markdown").buf_disable()
	end)
	restore_navigation(buf, saved.mappings)
	for win, window in pairs(windows) do
		if window.buf == buf then restore_window(win) end
	end
end

function M.toggle()
	if M.is_enabled() then M.disable() else M.enable() end
end

function M.setup()
	vim.api.nvim_create_user_command("ReaderMode", function(args)
		if args.args == "" then
			M.toggle()
		elseif args.args == "enable" then
			M.enable()
		elseif args.args == "disable" then
			M.disable()
		else
			vim.notify("Usage: ReaderMode [enable|disable]", vim.log.levels.ERROR)
		end
	end, {
		nargs = "?",
		desc = "Toggle Markdown reading presentation",
		complete = function(prefix)
			return vim.tbl_filter(function(value)
				return vim.startswith(value, prefix)
			end, { "enable", "disable" })
		end,
	})

	local group = vim.api.nvim_create_augroup("ReaderMode", { clear = true })
	vim.api.nvim_create_autocmd({ "BufEnter", "WinEnter" }, {
		group = group,
		callback = function() apply_window(vim.api.nvim_get_current_win()) end,
	})
	vim.api.nvim_create_autocmd("BufLeave", {
		group = group,
		callback = function(args)
			local win = vim.api.nvim_get_current_win()
			if not windows[win] then return end
			-- Restore before Neovim saves this buffer's window-local options.
			restore_window(win)
			-- A focus change can leave the same buffer visible in the old window.
			vim.schedule(function()
				if vim.api.nvim_win_is_valid(win) and vim.api.nvim_win_get_buf(win) == args.buf then
					apply_window(win)
				end
			end)
		end,
	})
	vim.api.nvim_create_autocmd("WinLeave", {
		group = group,
		callback = function() last_window = vim.api.nvim_get_current_win() end,
	})
	vim.api.nvim_create_autocmd("WinNew", {
		group = group,
		callback = function()
			local win = vim.api.nvim_get_current_win()
			local source = windows[last_window]
			-- Splits inherit reading options; preserve the original editing values.
			if source and vim.api.nvim_win_get_buf(win) == source.buf then
				windows[win] = { buf = source.buf, options = vim.deepcopy(source.options) }
			end
			apply_window(win)
		end,
	})
	vim.api.nvim_create_autocmd("WinClosed", {
		group = group,
		callback = function(args) windows[tonumber(args.match)] = nil end,
	})
	vim.api.nvim_create_autocmd("FileType", {
		group = group,
		callback = function(args)
			if buffers[args.buf] and vim.bo[args.buf].filetype ~= "markdown" then
				M.disable(args.buf)
			end
		end,
	})
	vim.api.nvim_create_autocmd("BufWipeout", {
		group = group,
		callback = function(args)
			buffers[args.buf] = nil
			for win, window in pairs(windows) do
				if window.buf == args.buf then restore_window(win) end
			end
		end,
	})
end

return M
