-- Resolve the catalog symlink so editor-only hosts can use the checkout's
-- palettes even without a ~/.config/ghostty link.
local M = {}

function M.read(name)
	assert(name:match("^Dotfiles [%w %-]+$"), "Invalid bundled palette name")
	local config = vim.env.XDG_CONFIG_HOME
	if not config or config == "" then config = vim.env.HOME .. "/.config" end
	local catalog = vim.fn.resolve(config .. "/terminal-themes/catalog.json")
	local root = vim.fs.dirname(vim.fs.dirname(catalog))
	local colors = {}
	for _, line in ipairs(vim.fn.readfile(root .. "/ghostty/themes/" .. name)) do
		local key, value = line:match("^palette%s*=%s*(%d+)%s*=%s*(#%x+)")
		if not key then key, value = line:match("^([%a%-]+)%s*=%s*(#%x+)") end
		if key then colors[tonumber(key) or key] = value end
	end
	return colors
end

return M
