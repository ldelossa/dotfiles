-- Report Neovim's session to Rex so it can resume after a restart (OSC 7577).
-- Resume via auto-session's SessionRestore command, which restores the session
-- for the current working directory. This avoids embedding the %-encoded
-- session path, which nvim -S and Rex's rule matcher treat incompatibly.

local token = vim.env.OSC7577_TOKEN
vim.env.OSC7577_TOKEN = nil

local function emit()
  if not token then
    return
  end
  local argv = { "nvim", "-c", "SessionRestore" }
  for i, arg in ipairs(argv) do
    argv[i] = vim.base64.encode(arg)
  end
  -- The terminal sees Neovim's TUI (our parent), not this server process.
  local body = ("pid=%d:time=%d:argv=%s"):format(
    vim.uv.os_getppid(), os.time(), table.concat(argv, ","))
  local mac = vim.fn.sha256(body .. ":" .. token)
  io.stderr:write("\27]7577;", body, ":mac=", mac, "\27\\")
end

-- Emit once when Neovim is up, and again after a session is loaded, so the
-- record stays fresh for the next restart.
vim.api.nvim_create_autocmd({ "VimEnter", "SessionLoadPost" }, { callback = emit })

-- Periodically save the session (via auto-session) so a crash doesn't leave a
-- stale resume point.
local SAVE_INTERVAL_MS = 120000

local function periodic_save()
  pcall(vim.cmd, "silent SessionSave")
  vim.defer_fn(periodic_save, SAVE_INTERVAL_MS)
end

vim.defer_fn(periodic_save, SAVE_INTERVAL_MS)
