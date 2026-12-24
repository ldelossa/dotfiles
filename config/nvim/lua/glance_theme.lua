local M = {}

-- Glance initializes before the saved colorscheme. Its default highlights can
-- retain startup RGB values even after ColorScheme, so use live links instead.
local links = {
	GlancePreviewNormal = "Normal",
	GlancePreviewSignColumn = "SignColumn",
	GlancePreviewFoldColumn = "FoldColumn",
	GlancePreviewEndOfBuffer = "EndOfBuffer",
	GlancePreviewMatch = "Search",
	GlanceListNormal = "NormalFloat",
	GlanceListEndOfBuffer = "NormalFloat",
	GlanceWinBarTitle = "WinBar",
	GlanceWinBarFilename = "WinBar",
	GlanceWinBarFilepath = "WinBarNC",
	GlanceFoldIcon = "Comment",
}

local function apply()
	for group, target in pairs(links) do
		vim.api.nvim_set_hl(0, group, { link = target })
	end
end

function M.setup()
	require("glance").setup({
		height = 25,
		theme = { enable = false },
	})
	-- Glance still seeds the header and preview match with theme generation off.
	vim.api.nvim_create_autocmd("ColorScheme", {
		group = vim.api.nvim_create_augroup("DotfilesGlanceTheme", { clear = true }),
		callback = apply,
	})
	apply()
end

return M
