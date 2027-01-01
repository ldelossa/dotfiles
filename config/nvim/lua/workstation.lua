-- Shared by the five Workstation colorschemes. Use the terminal files as the
-- source of truth, including the bright slots for steel blue and ivory.
local M = {}

function M.load(name, palette)
	local c = require("terminal_palette").read(palette)
	vim.g.colors_name = nil
	vim.o.background = "dark"
	vim.cmd("highlight clear")
	require("mini.base16").setup({ palette = {
		base00 = c.background, base01 = c[0], base02 = c["selection-background"], base03 = c[8],
		base04 = c[12], base05 = c.foreground, base06 = c["cursor-color"], base07 = c[15],
		base08 = c[1], base09 = c[3], base0A = c[6], base0B = c[2],
		base0C = c[14], base0D = c[12], base0E = c[4], base0F = c[5],
	} })
	vim.g.colors_name = name
	for i = 0, 15 do vim.g["terminal_color_" .. i] = c[i] end

	local function hi(group, attrs) vim.api.nvim_set_hl(0, group, attrs) end
	hi("Cursor", { fg = c["cursor-text"], bg = c["cursor-color"] })
	hi("Visual", { fg = c["selection-foreground"], bg = c["selection-background"] })
	hi("DiagnosticWarn", { fg = c[11] })
	hi("DiagnosticFloatingWarn", { fg = c[11], bg = c[0] })
	hi("DiagnosticUnderlineWarn", { sp = c[11], undercurl = true })

	-- Blend the gutter into Normal, including signs that supply their own
	-- background. Resolve links locally so diagnostic floats keep their tint.
	for _, group in ipairs({
		"SignColumn", "CursorLineSign", "FoldColumn", "CursorLineFold",
		"LineNr", "LineNrAbove", "LineNrBelow",
		"GitSignsAdd", "GitSignsChange", "GitSignsDelete", "GitSignsUntracked",
		"DiagnosticSignError", "DiagnosticSignWarn", "DiagnosticSignInfo",
		"DiagnosticSignHint", "DiagnosticSignOk",
	}) do
		local attrs = vim.api.nvim_get_hl(0, { name = group, link = false })
		attrs.bg = c.background
		hi(group, attrs)
	end
	hi("CursorLineNr", { fg = c[11], bg = c.background, bold = true })
	hi("PmenuSel", { fg = c.background, bg = c[12] })
	hi("Keyword", { fg = c[4], bold = true })
	hi("Identifier", { fg = c.foreground })
	hi("Special", { fg = c[13] })
	hi("Operator", { fg = c[12] })
	hi("PreProc", { fg = c[5] })

	-- Keep the same roles across Vim syntax, Tree-sitter and semantic tokens.
	-- Avoid coloring ordinary identifiers red: reserve brick for actual errors.
	local function link(target, groups)
		for _, group in ipairs(groups) do hi(group, { link = target }) end
	end
	link("Keyword", {
		"Statement", "Conditional", "Repeat", "Exception", "StorageClass", "Structure",
		"@keyword", "@keyword.return", "@keyword.function", "@keyword.conditional",
		"@keyword.repeat", "@keyword.exception", "@lsp.type.keyword",
	})
	link("Function", {
		"@function", "@function.call", "@function.method", "@function.method.call",
		"@lsp.type.function", "@lsp.type.method",
	})
	link("Type", {
		"Typedef", "@type", "@type.builtin", "@constructor", "@lsp.type.type", "@lsp.type.class",
		"@lsp.type.enum", "@lsp.type.interface", "@lsp.type.struct", "@lsp.type.typeParameter",
	})
	link("Constant", {
		"Number", "Float", "Boolean", "@constant", "@constant.builtin", "@number", "@boolean",
		"@lsp.type.enumMember", "@lsp.typemod.variable.readonly", "@lsp.type.number",
	})
	link("Identifier", { "@variable", "@lsp.type.variable" })
	link("String", { "@string", "@lsp.type.string" })
	link("Special", { "@string.escape", "@attribute", "@lsp.type.decorator" })
	link("PreProc", { "@function.macro", "@keyword.directive", "@lsp.type.macro" })
	hi("@variable.parameter", { fg = c[11] })
	hi("@property", { fg = c[14] })
	link("@variable.parameter", { "@lsp.type.parameter" })
	link("@property", { "@variable.member", "@lsp.type.property" })

	if name ~= "workstation-solaris" then return end

	-- Solaris uses the original blue and greens for syntax, not the pink ANSI slots.
	hi("Comment", { fg = c[8], italic = true })
	link("Comment", { "@comment", "@comment.documentation", "makeComment" })
	link("Keyword", { "PreProc", "Include", "Define", "@keyword.import", "@keyword.directive.define" })
	hi("Operator", { fg = c[4] })
	link("Operator", { "@operator", "@punctuation.special" })
	hi("Delimiter", { fg = c[8] })
	link("Delimiter", { "@punctuation.delimiter", "@punctuation.bracket" })
	hi("Special", { fg = c[14] })
	link("Special", { "@variable.builtin" })
	hi("Character", { fg = c[10], bold = true })
	link("Character", { "SpecialChar", "@character", "@string.escape" })
	link("Type", { "@module", "@lsp.type.namespace" })
	hi("@type.builtin", { fg = c[6], italic = true })
	hi("Macro", { fg = c[2], bold = true })
	link("Macro", { "@function.macro", "@constant.macro", "@lsp.type.macro", "@function.builtin" })

	-- Emphasize definitions without bolding every call site.
	hi("@function", { fg = c[12], bold = true })
	link("@function", { "@function.method", "makeTarget", "makeTargetinDefine", "makeImplicit" })
	link("String", { "makeIdent", "makeConfig" })
	link("Keyword", { "makeStatement", "makePreCondit", "makeSpecTarget", "makeOverride", "makeExport", "makeDefine" })
	hi("makeSpecial", { fg = c[6], bold = true })
	link("makeSpecial", { "makeInclude", "makeNextLine", "makeCmdNextLine" })
	hi("makeDString", { fg = c[10] })
	link("makeDString", { "makeSString" })
end

return M
