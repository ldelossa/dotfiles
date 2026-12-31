--
-- bootstrap mini.nvim
--
local path_package = vim.fn.stdpath("data") .. "/site"
local mini_path = path_package .. "/pack/deps/start/mini.nvim"
if not vim.loop.fs_stat(mini_path) then
	vim.cmd('echo "Installing `mini.nvim`" | redraw')
	local clone_cmd = {
		"git",
		"clone",
		"--filter=blob:none",
		-- Uncomment next line to use 'stable' branch
		"--branch",
		"stable",
		"https://github.com/nvim-mini/mini.nvim",
		mini_path,
	}
	vim.fn.system(clone_cmd)
	vim.cmd("packadd mini.nvim | helptags ALL")
end

-- setup mini.deps for package management
require("mini.deps").setup({ path = { package = path_package } })
local add, now, later = MiniDeps.add, MiniDeps.now, MiniDeps.later

-- configure mini.nvim
now(function()
	require("mini.notify").setup()
	vim.notify = require("mini.notify").make_notify()
end)
now(function()
	require("mini.basics").setup()
end)

local minuet_status = {
	active = false,
	completed = 0,
	total = 0,
}

local minuet_status_group = vim.api.nvim_create_augroup("MinuetStatusline", { clear = true })
vim.api.nvim_create_autocmd("User", {
	group = minuet_status_group,
	pattern = "MinuetRequestStartedPre",
	callback = function(args)
		local data = args.data or {}
		minuet_status.active = false
		minuet_status.completed = 0
		minuet_status.total = data.n_requests or 1
	end,
})
vim.api.nvim_create_autocmd("User", {
	group = minuet_status_group,
	pattern = "MinuetRequestStarted",
	callback = function()
		minuet_status.active = true
		vim.cmd("redrawstatus")
	end,
})
vim.api.nvim_create_autocmd("User", {
	group = minuet_status_group,
	pattern = "MinuetRequestFinished",
	callback = function()
		minuet_status.completed = math.min(minuet_status.completed + 1, minuet_status.total)
		minuet_status.active = minuet_status.completed < minuet_status.total
		vim.cmd("redrawstatus")
	end,
})

local minuet_status_text = function()
	if not minuet_status.active then return "" end
	local current = math.min(minuet_status.completed + 1, minuet_status.total)
	return string.format("󰚩 %d/%d", current, minuet_status.total)
end

local content = function()
	local mode, mode_hl = require("mini.statusline").section_mode({ trunc_width = 120 })
	local git           = require("mini.statusline").section_git({ trunc_width = 40 })
	local diff          = require("mini.statusline").section_diff({ trunc_width = 75 })
	local diagnostics   = require("mini.statusline").section_diagnostics({ trunc_width = 75 })
	local lsp           = require("mini.statusline").section_lsp({ trunc_width = 75 })
	local filename      = require("mini.statusline").section_filename({ trunc_width = 140 })
	local fileinfo      = require("mini.statusline").section_fileinfo({ trunc_width = 120 })
	local location      = require("mini.statusline").section_location({ trunc_width = 75 })
	local search        = require("mini.statusline").section_searchcount({ trunc_width = 75 })

	return require("mini.statusline").combine_groups({
		{
			hl = mode_hl,
			strings = { (function()
				if Rsync_Enabled then return '󰲁' else return '' end
			end)() }
		},
		{ hl = mode_hl,                 strings = { mode } },
		{ hl = 'MiniStatuslineDevinfo', strings = { git, diff, diagnostics, lsp, minuet_status_text() } },
		'%<', -- Mark general truncate point
		{ hl = 'MiniStatuslineFilename', strings = { filename } },
		'%=', -- End left alignment
		{ hl = 'MiniStatuslineFileinfo', strings = { fileinfo } },
		{ hl = mode_hl,                  strings = { search, location } },
	})
end


now(function()
	require("mini.statusline").setup({
		content = {
			active = content
		}
	})
end)
later(function()
	require("mini.ai").setup()
end)
later(function()
	require("mini.surround").setup()
end)
later(function()
	require("mini.clue").setup({
		-- Clue window settings
		window = {
			-- Floating window config
			config = {
				width = 40,
			},

			-- Delay before showing clue window
			delay = 100,

			-- Keys to scroll inside the clue window
			scroll_down = "<C-d>",
			scroll_up = "<C-u>",
		},
		triggers = {
			-- Leader triggers
			{ mode = "n", keys = "<Leader>" },
			{ mode = "x", keys = "<Leader>" },

			-- Built-in completion
			{ mode = "i", keys = "<C-x>" },

			-- `g` key
			{ mode = "n", keys = "g" },
			{ mode = "x", keys = "g" },

			-- `a` key
			{ mode = "n", keys = "a" },
			{ mode = "x", keys = "a" },

			-- `i` key
			{ mode = "n", keys = "i" },
			{ mode = "x", keys = "i" },

			-- buffers key
			{ mode = "n", keys = "<C-b>" },

			-- tabs key
			{ mode = "n", keys = "<C-t>" },

			-- Marks
			{ mode = "n", keys = "`" },
			{ mode = "x", keys = "`" },

			-- Registers
			{ mode = "n", keys = '"' },
			{ mode = "x", keys = '"' },
			{ mode = "i", keys = "<C-r>" },
			{ mode = "c", keys = "<C-r>" },

			-- Window commands
			{ mode = "n", keys = "<C-w>" },

			-- `z` key
			{ mode = "n", keys = "z" },
			{ mode = "x", keys = "z" },

			-- LSP namespace
			{ mode = "n", keys = "<C-l>" },

			-- Git namespace
			{ mode = "n", keys = "<C-g>" },
			{ mode = "i", keys = "<C-g>" },
			{ mode = "v", keys = "<C-g>" },
			{ mode = "o", keys = "<C-g>" },

			-- Movements
			{ mode = "n", keys = "[" },
			{ mode = "n", keys = "]" },

			-- Surrounds
			{ mode = "n", keys = "s" },
		},
		clues = {
			-- Enhance this by adding descriptions for <Leader> mapping groups
			require("mini.clue").gen_clues.builtin_completion(),
			require("mini.clue").gen_clues.g(),
			require("mini.clue").gen_clues.marks(),
			require("mini.clue").gen_clues.registers(),
			require("mini.clue").gen_clues.windows(),
			require("mini.clue").gen_clues.z(),
		},
	})
end)

later(function()
	require("mini.icons").setup({})
	require("mini.icons").tweak_lsp_kind()
end)
later(function()
	require("mini.snippets").setup({
		mappings = {
			-- jump_foward is handled in super tab setup in keymaps.lua
			expand = '',
			jump_prev = '<S-Tab>'
		}
	})
end)
later(function()
	require("mini.completion").setup({
		delay = { completion = 10 ^ 7, signature = 10 ^ 7 },
		lsp_completion = {
			source_func = "omnifunc",
		},
	})
end)

later(function()
	require("mini.pick").setup({
		mappings = {
			choose_in_split   = '<C-S-s>',
			choose_in_tabpage = '<C-S-t>',
			choose_in_vsplit  = '<C-S-g>',
		}
	})
	require("git_status_pick").register()
	require("git_commit_pick").register()
	require("lsp_outline_pick").register()
end)
later(function()
	require("mini.bufremove").setup()
end)
later(function()
	require("mini.pairs").setup(
		{
			-- In which modes mappings from this `config` should be created
			modes = { insert = true, command = false, terminal = false },
			-- Global mappings. Each right hand side should be a pair information, a
			-- table with at least these fields (see more in |MiniPairs.map|):
			-- - <action> - one of "open", "close", "closeopen".
			-- - <pair> - two character string for pair to be used.
			-- By default pair is not inserted after `\`, quotes are not recognized by
			-- `<CR>`, `'` does not insert pair after a letter.
			-- Only parts of tables can be tweaked (others will use these defaults).
			-- Supply `false` instead of table to not map particular key.
			mappings = {
				['('] = false,
				['['] = { action = 'open', pair = '[]', neigh_pattern = '[^\\].' },
				['{'] = { action = 'open', pair = '{}', neigh_pattern = '[^\\].' },

				[')'] = false,
				[']'] = { action = 'close', pair = '[]', neigh_pattern = '[^\\].' },
				['}'] = { action = 'close', pair = '{}', neigh_pattern = '[^\\].' },

				['"'] = { action = 'closeopen', pair = '""', neigh_pattern = '[^\\].', register = { cr = false } },
				["'"] = { action = 'closeopen', pair = "''", neigh_pattern = '[^%a\\].', register = { cr = false } },
				['`'] = { action = 'closeopen', pair = '``', neigh_pattern = '[^\\].', register = { cr = false } },
			},
		}
	)
end)
later(function()
	require("mini.align").setup()
end)
later(function()
	require("mini.extra").setup()
end)
later(function()
	require("mini.trailspace").setup()
end)
later(function()
	require("mini.files").setup({
		mappings = {
			close       = 'q',
			go_in       = 'L',
			go_in_plus  = '',
			go_out      = 'H',
			go_out_plus = '',
			reset       = '<BS>',
			reveal_cwd  = '@',
			show_help   = 'g?',
			synchronize = '=',
			trim_left   = '<',
			trim_right  = '>',
		},
	})
end)

-- ldelossa/auto-session
now(function()
	add({
		source = "ldelossa/auto-session",
	})
	require("auto-session").setup({
		auto_restore_enabled = false,
		auto_save_enabled = true,
		auto_session_use_git_branch = true,
	})
end)

local git_status_items = function()
	local edit_file = function(file)
		vim.cmd("e " .. file)
	end

	local status = vim.fn.systemlist("git status -s")

	local items = {}
	local limit = 15
	for _, line in ipairs(status) do
		if limit == 0 then
			break
		end

		local modifier = ""
		local file = ""
		local parts = vim.split(line, " ")

		if #parts == 2 then
			modifier = parts[1]
			file = parts[2]
		elseif #parts == 3 then
			modifier = parts[2]
			file = parts[3]
		end

		-- no need to display deleted file for opening.
		if modifier == "D" then
			goto continue
		end

		table.insert(items, {
			{
				section = "Git Status (limit 15)",
				name = line,
				action = function()
					edit_file(file)
				end,
			},
		})

		limit = limit - 1
		::continue::
	end

	return items
end

now(function()
	local starter = require("mini.starter")
	starter.setup({
		autoopen = true,
		evaluate_single = true,
		items = {
			starter.sections.builtin_actions(),
			function()
				if require("auto-session").session_exists_for_cwd() then
					return { section = "Sessions", name = "restore last session", action = [[SessionRestore]] }
				end
			end,
			function()
				if require("auto-session").session_exists_for_cwd() then
					return { section = "Sessions", name = "delete last session", action = [[SessionDelete]] }
				end
			end,
			starter.sections.recent_files(20, true),
			git_status_items(),
		},
		content_hooks = {
			starter.gen_hook.adding_bullet(),
			starter.gen_hook.indexing("all", { "Builtin actions" }),
			starter.gen_hook.padding(3, 2),
		},
	})
end)

--
-- Additional plugins
--

-- github theme
now(function()
	add("projekt0n/github-nvim-theme")
	require("github-theme").setup()
end)

-- everforest theme
now(function()
	add("sainnhe/everforest")
	vim.g.everforest_background = "medium"
end)

-- nightfox theme
now(function()
	add("EdenEast/nightfox.nvim")
	require("nightfox").setup()
end)

-- shaunsingh/nord.nvim
now(function()
	add("shaunsingh/nord.nvim")
end)

-- Register all catalog schemes at startup, never install plugins inside an RPC.
for _, spec in ipairs({
	"tanvirtin/monokai.nvim",
	"ellisonleao/gruvbox.nvim",
	{ source = "catppuccin/nvim", name = "catppuccin" },
	"folke/tokyonight.nvim",
	{ source = "rose-pine/neovim", name = "rose-pine" },
	"rebelot/kanagawa.nvim",
	"Mofiqul/dracula.nvim",
	"navarasu/onedark.nvim",
	"maxmx03/solarized.nvim",
	"Shatur/neovim-ayu",
	"nyoom-engineering/oxocarbon.nvim",
	"miikanissi/modus-themes.nvim",
	"savq/melange-nvim",
	"sainnhe/sonokai",
	"sainnhe/gruvbox-material",
	"olivercederborg/poimandres.nvim",
	"vague-theme/vague.nvim",
}) do
	now(function() add(spec) end)
end

-- web-devicons
now(function()
	add("nvim-tree/nvim-web-devicons")
	require("nvim-web-devicons").setup()
end)

-- lspconfig
now(function()
	add({ source = "neovim/nvim-lspconfig" })
end)

-- nvim-treesitter (main branch — full rewrite; requires Neovim 0.12+)
now(function()
	add({
		source = "nvim-treesitter/nvim-treesitter",
		checkout = "main",
		monitor = "main",
		hooks = {
			post_checkout = function()
				vim.cmd("TSUpdate")
			end,
		},
	})

	require("nvim-treesitter").setup({
		install_dir = vim.fn.stdpath("data") .. "/site",
	})

	local ensure_installed = {
		"bash",
		"c",
		"cpp",
		"go",
		"gomod",
		"gosum",
		"gowork",
		"lua",
		"python",
		"rust",
		"zig",
		"javascript",
		"typescript",
		"tsx",
		"json",
		"yaml",
		"toml",
		"markdown",
		"markdown_inline",
		"vim",
		"vimdoc",
		"query",
		"diff",
		"gitcommit",
		"gitignore",
	}
	require("nvim-treesitter").install(ensure_installed)

	vim.api.nvim_create_autocmd("FileType", {
		pattern = ensure_installed,
		callback = function(ev)
			pcall(vim.treesitter.start, ev.buf)
			vim.wo[0][0].foldexpr = "v:lua.vim.treesitter.foldexpr()"
			vim.wo[0][0].foldmethod = "expr"
			-- The built-in Zig indenter handles unfinished enums and comments better.
			if ev.match ~= "c" and ev.match ~= "cpp" and ev.match ~= "zig" then
				vim.bo[ev.buf].indentexpr = "v:lua.require'nvim-treesitter'.indentexpr()"
			end
		end,
	})
end)

-- nvim-treesitter-textobjects (main branch — new API)
now(function()
	add({
		source = "nvim-treesitter/nvim-treesitter-textobjects",
		checkout = "main",
		monitor = "main",
	})

	require("nvim-treesitter-textobjects").setup({
		select = {
			lookahead = true,
			include_surrounding_whitespace = false,
		},
		move = {
			set_jumps = true,
		},
	})

	local select = function(query)
		return function()
			require("nvim-treesitter-textobjects.select").select_textobject(query, "textobjects")
		end
	end
	local select_maps = {
		["af"] = "@function.outer",
		["if"] = "@function.inner",
		["ac"] = "@class.outer",
		["ic"] = "@class.inner",
		["ai"] = "@call.outer",
		["ii"] = "@call.inner",
		["aa"] = "@parameter.outer",
		["ia"] = "@parameter.inner",
		["al"] = "@loop.outer",
		["il"] = "@loop.inner",
		["at"] = "@conditional.outer",
		["it"] = "@conditional.inner",
		["a/"] = "@comment.outer",
	}
	for lhs, query in pairs(select_maps) do
		vim.keymap.set({ "x", "o" }, lhs, select(query))
	end

	local move = function(fn, query)
		return function()
			require("nvim-treesitter-textobjects.move")[fn](query, "textobjects")
		end
	end
	local move_maps = {
		goto_next_start = {
			["]f"] = "@function.outer",
			["]s"] = "@class.outer",
			["]A"] = "@parameter.outer",
			["]i"] = "@call.outer",
			["]b"] = "@block.outer",
			["]t"] = "@conditional.outer",
			["]l"] = "@loop.outer",
		},
		goto_next_end = {
			["]F"] = "@function.outer",
			["]S"] = "@class.outer",
			["]a"] = "@parameter.outer",
			["]B"] = "@block.outer",
			["]I"] = "@call.outer",
			["]T"] = "@conditional.outer",
			["]L"] = "@loop.outer",
		},
		goto_previous_start = {
			["[f"] = "@function.outer",
			["[s"] = "@class.outer",
			["[A"] = "@parameter.outer",
			["[i"] = "@call.outer",
			["[b"] = "@block.outer",
			["[t"] = "@conditional.outer",
			["[l"] = "@loop.outer",
		},
		goto_previous_end = {
			["[F"] = "@function.outer",
			["[S"] = "@class.outer",
			["[a"] = "@parameter.outer",
			["[I"] = "@call.outer",
			["[B"] = "@block.outer",
			["[T"] = "@conditional.outer",
			["[L"] = "@loop.outer",
		},
	}
	for fn, maps in pairs(move_maps) do
		for lhs, query in pairs(maps) do
			vim.keymap.set({ "n", "x", "o" }, lhs, move(fn, query))
		end
	end
end)

-- gitsigns
now(function()
	add({
		source = "lewis6991/gitsigns.nvim",
	})
	require("gitsigns").setup()
end)

-- yaml folds
now(function()
	add({
		source = "pedrohdz/vim-yaml-folds",
	})
end)

-- ldelossa/vim-gh-line
now(function()
	add({
		source = "ldelossa/vim-gh-line",
	})
end)

-- Bekaboo/dropbar.nvim
now(function()
	add({
		source = "Bekaboo/dropbar.nvim",
	})
	-- nvim 0.13-dev removed the BufModifiedSet autocmd event; dropbar's
	-- default `bar.update_events.buf` still lists it. Call setup ourselves
	-- with that event stripped — this also sets `vim.g.loaded_dropbar`,
	-- so dropbar's FileType auto-setup bails out. Drop the override once
	-- upstream lands a fix.
	require("dropbar").setup({
		bar = {
			update_events = {
				buf = {
					'FileChangedShellPost',
					'TextChanged',
					'ModeChanged',
					-- BufWritePost partially covers `BufModifiedSet` (gone in
					-- nvim 0.13-dev) — refreshes the modified-state icon
					-- after `:w`. Other modified→unmodified transitions
					-- (e.g. undo to original) won't refresh promptly.
					'BufWritePost',
				},
			},
		},
	})
end)

-- romgrk/barbar.nvim
now(function()
	add({
		source = "romgrk/barbar.nvim",
	})
	require("barbar").setup({
		sort = { ignore_case = true },
		icons = {
			pinned = { button = '', filename = true },
		}
	})
end)
vim.api.nvim_create_autocmd({ 'BufAdd', 'BufDelete' }, {
	callback = vim.schedule_wrap(function()
		vim.cmd.BufferOrderByName()
	end)
})

-- nvim-ide
now(function()
	add({
		source = "ldelossa/nvim-ide",
	})

	require("ide").setup({
		-- The global icon set to use.
		-- values: "nerd", "codicon", "default"
		icon_set = "codicon",
		-- Set the log level for nvim-ide's log. Log can be accessed with
		-- 'Workspace OpenLog'. Values are 'debug', 'warn', 'info', 'error'
		log_level = "error",
		-- Component specific configurations and default config overrides.
		components = {
			-- The global keymap is applied to all Components before construction.
			-- It allows common keymaps such as "hide" to be overridden, without having
			-- to make an override entry for all Components.
			--
			-- If a more specific keymap override is defined for a specific Component
			-- this takes precedence.
			global_keymaps = {
				-- example, change all Component's hide keymap to "h"
				hide = "h",
			},
			-- example, prefer "x" for hide only for Explorer component.
			-- Explorer = {
			--     keymaps = {
			--         hide = "x",
			--     }
			-- }
		},
		-- default panel groups to display on left and right.
		panels = {
			left = "explorer",
			right = "git",
		},
		-- panels defined by groups of components, user is free to redefine the defaults
		-- and/or add additional.
		panel_groups = {
			explorer = {
				require("ide.components.outline").Name,
				require("ide.components.callhierarchy").Name,
			},
			git = {
				require("ide.components.changes").Name,
				require("ide.components.commits").Name,
				require("ide.components.timeline").Name,
			},
		},
		-- workspaces config
		workspaces = {
			-- which panels to open by default, one of: 'left', 'right', 'both', 'none'
			auto_open = "none",
			-- on_quit = "close"
		},
		-- default panel sizes for the different positions
		panel_sizes = {
			left = 30,
			right = 30,
			bottom = 15,
		},
	})
end)

-- DNLHC/glance.nvim
now(function()
	add({
		source = "DNLHC/glance.nvim",
	})
	require("glance_theme").setup()
end)

-- ldelossa/pi-ide.nvim
now(function()
	add({
		source = "ldelossa/pi-ide.nvim",
	})
	require("pi-ide").setup({
		claude_code_compatibility = true,
	})
end)

-- milanglacier/minuet-ai.nvim
now(function()
	add({
		source = "milanglacier/minuet-ai.nvim",
	})
	require("minuet").setup({
		provider = "openai_fim_compatible",
		n_completions = 3,
		provider_options = {
			openai_fim_compatible = {
				api_key = "DEEPSEEK_API_KEY",
				model = "deepseek-flash",
				name = "Deepseek",
				optional = {
					max_tokens = 256,
					top_p = 0.9,
				},
			},
		},
		virtualtext = {
			-- Suggestions are requested manually through lua/keymaps.lua.
			auto_trigger_ft = {},
		},
		lsp = {
			completion = { enable = false },
			inline_completion = { enable = false },
		},
	})
end)

-- mmarchini/bpftrace.vim
now(function()
	add({
		source = "mmarchini/bpftrace.vim",
	})
end)

-- nvim-lua/plenary.nvim
now(function()
	add({
		source = "nvim-lua/plenary.nvim",
	})
end)

-- nvim-telescope/telescope
now(function()
	add({
		source = "nvim-telescope/telescope.nvim",
	})
	require("telescope").setup({
	})
end)

-- ldelossa/kbrowse.nvim
now(function()
	add({
		source = "ldelossa/kbrowse.nvim",
	})
	require("kbrowse").setup()
end)

-- sindrets/diffview.nvim
now(function()
	add({
		source = "sindrets/diffview.nvim",
	})
	require("diffview").setup({
		view = {
			-- Configure the layout and behavior of different types of views.
			-- Available layouts:
			--  'diff1_plain'
			--    |'diff2_horizontal'
			--    |'diff2_vertical'
			--    |'diff3_horizontal'
			--    |'diff3_vertical'
			--    |'diff3_mixed'
			--    |'diff4_mixed'
			-- For more info, see |diffview-config-view.x.layout|.
			default = {
				-- Config for changed files, and staged files in diff views.
				-- layout = "diff2_vertical",
				disable_diagnostics = false, -- Temporarily disable diagnostics for diff buffers while in the view.
				winbar_info = false,     -- See |diffview-config-view.x.winbar_info|
			},
			merge_tool = {
				-- Config for conflicted files in diff views during a merge or rebase.
				layout = "diff3_vertical",
				disable_diagnostics = true, -- Temporarily disable diagnostics for diff buffers while in the view.
				winbar_info = true,     -- See |diffview-config-view.x.winbar_info|
			},
			file_history = {
				-- Config for changed files in file history views.
				layout = "diff2_vertical",
				disable_diagnostics = false, -- Temporarily disable diagnostics for diff buffers while in the view.
				winbar_info = false,     -- See |diffview-config-view.x.winbar_info|
			}
		}
	})
end)

-- numToStr/Comment.nvim
now(function()
	add({
		source = "numToStr/Comment.nvim",
	})
	require("Comment").setup({})
end)

-- MeanderingProgrammer/render-markdown.nvim
now(function()
	add({
		source = "MeanderingProgrammer/render-markdown.nvim",
	})
	require("render-markdown").setup({
		-- Raw Markdown by default; ReaderMode renders the buffer in every mode.
		enabled = false,
		render_modes = true,
		anti_conceal = { enabled = false },
		heading = {
			-- position = "inline",
		}
	})
	require("reader_mode").setup()
end)

-- NickvanDyke/opencode.nvim
now(function()
	add({
		source = "NickvanDyke/opencode.nvim",
		depends = { "folke/snacks.nvim" }
	})
	---@type opencode.Opts
	vim.g.opencode_opts = {
		-- Your configuration, if any — see `lua/opencode/config.lua`, or "goto definition".
	}

	-- Required for `opts.events.reload`.
	vim.o.autoread = true
end)

-- Octopunkio/octopunk.nvim
later(function()
	add({
		source = "Octopunkio/octopunk.nvim",
	})
	require("octopunk").setup({
		log = {
			file_level    = vim.log.levels.INFO,
			notify_level  = vim.log.levels.INFO,
			file_path     = nil,
			notify_prefix = "[octopunk] ",
		},
		-- 'auto' detects nvim-web-devicons or mini.icons; true forces on; false forces off.
		icons = "auto",
		-- false / nil off; true uses /tmp/octopunk-debug.log; string is an explicit path.
		debug = false,
		keymaps = {
			-- omnibar_open = "<C-p>",     -- override the <Plug> action with a real lhs
			-- omnibar_open = false,        -- or disable and bind your own below
		},
		review = {
			-- 'in-diff' | 'split-middle' | 'split-below' | 'split-above'
			thread_layout       = "in-diff",
			thread_split_height = 12,
		},
	})
end)
