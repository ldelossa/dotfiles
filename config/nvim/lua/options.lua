local opt = vim.opt

-- update diffopt depending on term column count
-- this makes vim diff vertical if the terminal is narrow
local function update_diffopt()
	local columns = vim.api.nvim_get_option("columns")
	if columns < 120 then
		opt.diffopt:remove("vertical")
		opt.diffopt:append("horizontal")
	else
		opt.diffopt:remove("horizontal")
		opt.diffopt:append("vertical")
	end
end

update_diffopt()
opt.relativenumber = false
vim.opt.signcolumn = "yes"
opt.expandtab = false
opt.shiftwidth = 4
opt.tabstop = 4
opt.colorcolumn = "80"
vim.o.termguicolors = true
vim.opt.clipboard = "unnamedplus"
vim.o.cmdheight = 1 -- cmdheight=0 leaves blank lines under the statusline in some terminals (ssh/Rex)
vim.o.scrolloff = 5
vim.o.wrap = false
vim.o.foldlevel = 99
vim.o.updatetime = 300
vim.o.list = true
vim.opt.listchars = { tab = '▸ ', trail = '~', extends = '>', precedes = '<', nbsp = "+" }
opt.number = false

-- treesitter based folding
vim.opt.foldmethod = 'expr'
vim.opt.foldexpr = 'v:lua.vim.treesitter.foldexpr()'

-- Open man pages in the current window instead of creating a split.
local man = require('man')
local open_man_page = man.open_page
man.open_page = function(count, mods, args)
	mods.hide = true
	return open_man_page(count, mods, args)
end

-- set c fileype for headers, not cpp
vim.g.c_syntax_for_h = 1

-- add commands to assist copying file and line numbers
vim.cmd('command! CopyDir let @+ = expand("%:p:h")')
vim.cmd('command! CopyPath let @+ = expand("%:p")')
vim.cmd('command! CopyPathLine let @+ = expand("%:p") . ":" . line(".")')
vim.cmd('command! CopyRel let @+ = expand("%")')
vim.cmd('command! CopyRelLine let @+ = expand("%"). ":" . line(".")')

-- set theme based on gnome's color-scheme settings
function set_dark_theme()
	vim.cmd("colorscheme nightfox")
end

function set_light_theme()
	vim.cmd("colorscheme dawnfox")
end

local function is_prefer_light_theme()
	local platform = vim.uv.os_uname().sysname

	if platform == "Darwin" then
		-- AppleInterfaceStyle is set to "Dark" in dark mode and absent in light mode.
		local handle = io.popen("defaults read -g AppleInterfaceStyle 2>/dev/null")
		if not handle then
			return nil
		end
		local result = handle:read("*a")
		handle:close()
		return string.lower(string.gsub(result, "^%s*(.-)%s*$", "%1")) ~= "dark"
	elseif platform ~= "Linux" then
		return nil
	end

	-- Run the dconf command and capture the output
	local handle = io.popen("dconf read /org/gnome/desktop/interface/color-scheme")
	if not handle then
		return nil
	end
	local result = handle:read("*a")
	handle:close()

	-- Trim any whitespace from the result
	result = string.gsub(result, "^%s*(.-)%s*$", "%1")

	-- Check the result and return true for 'prefer-light', false for 'prefer-dark'
	if result == "'prefer-light'" then
		return true
	elseif result == "'prefer-dark'" then
		return false
	else
		return nil
	end
end

if is_prefer_light_theme() then
	set_light_theme()
else
	set_dark_theme()
end

-- This forces the use of OSC 52 which allows Neovim to 'forward' copy and paste
-- commands via the terminal.
--
-- What this means is, whether you're in Neovim on a remote server,
-- copy and paste commands will be driven thru your terminal emulator
-- and thus, into your host system's clipboard.
local function is_running_in_ssh()
	return os.getenv("SSH_CONNECTION") ~= nil
end

if is_running_in_ssh() then
	vim.o.clipboard = "unnamedplus"

	local osc52 = require("vim.ui.clipboard.osc52")
	vim.g.clipboard = {
		name = "OSC 52 read/write",
		copy = {
			["+"] = osc52.copy("+"),
			["*"] = osc52.copy("*"),
		},
		paste = {
			["+"] = osc52.paste("+"),
			["*"] = osc52.paste("*"),
		},
	}
end


-- If we  are running inside ssh AND we are in a tmux sesssion, OSC 52 won't
-- work, instead we can use tmux's native copy/paste functionality.
local function is_running_in_tmux()
	return os.getenv("TMUX") ~= nil
end

if is_running_in_tmux() and is_running_in_ssh() then
	vim.g.clipboard = {
		name = "TmuxClipboard",
		copy = {
			["+"] = "tmux load-buffer -w -",
			["*"] = "tmux load-buffer -w -",
		},
		paste = {
			["+"] = "tmux save-buffer -",
			["*"] = "tmux save-buffer -",
		},
		cache_enabled = 0,
	}
	vim.opt.clipboard = "unnamedplus" -- allows neovim to access the system clipboard
end

-- A shell launched by a remote Rex server can have REX_BLOCK but no SSH_CONNECTION.
-- If there is no native provider, send ordinary yanks to Rex without querying its clipboard on p.
if vim.env.REX_BLOCK and not is_running_in_ssh() and not is_running_in_tmux()
	and vim.fn["provider#clipboard#Executable"]() == "" then
	vim.opt.clipboard:remove("unnamedplus")
	local copy = require("vim.ui.clipboard.osc52").copy("+")
	vim.api.nvim_create_autocmd("TextYankPost", {
		group = vim.api.nvim_create_augroup("DotfilesRexClipboard", { clear = true }),
		desc = "Copy unnamed yanks to the Rex client's clipboard",
		callback = function()
			local event = vim.v.event
			if event.operator == "y" and event.regname == "" then
				copy(event.regcontents)
			end
		end,
	})
end

-- Creating a new comment string after 'o' is annoying, enforce it never happens
-- but ensure it does happen on new lines (r option).
vim.api.nvim_create_autocmd("BufEnter", {
	pattern = "*",
	command = "set formatoptions-=o"
})
vim.api.nvim_create_autocmd("BufEnter", {
	pattern = "*",
	command = "set formatoptions+=r"
})
