-- Report Neovim's session to Rex so it can resume after a restart (OSC 7577).
-- The report is emitted on session load, on session save, and periodically so
-- Rex always holds a fresh resume record without depending on a clean exit.

local token = vim.env.OSC7577_TOKEN
vim.env.OSC7577_TOKEN = nil

local function emit()
  if not token then
    return
  end
  local session = vim.v.this_session
  if session == nil or session == "" then
    return
  end
  local argv = { "nvim", "-S", vim.fn.fnameescape(session) }
  for i, arg in ipairs(argv) do
    argv[i] = vim.base64.encode(arg)
  end
  -- The terminal sees Neovim's TUI (our parent), not this server process.
  local body = ("pid=%d:time=%d:argv=%s"):format(
    vim.uv.os_getppid(), os.time(), table.concat(argv, ","))
  local mac = vim.fn.sha256(body .. ":" .. token)
  io.stderr:write("\27]7577;", body, ":mac=", mac, "\27\\")
end

-- Emit right after a session is loaded (startup resume or manual restore).
vim.api.nvim_create_autocmd({ "SessionLoadPost", "VimEnter" }, { callback = emit })

-- Emit after each session save.
vim.api.nvim_create_autocmd("SessionWritePost", { callback = emit })

-- Periodically refresh the session file so the record tracks current state.
local SAVE_INTERVAL_MS = 120000

local function periodic_save()
  local session = vim.v.this_session
  if session ~= nil and session ~= "" then
    vim.cmd("silent! mksession! " .. vim.fn.fnameescape(session))
  end
  vim.defer_fn(periodic_save, SAVE_INTERVAL_MS)
end

vim.defer_fn(periodic_save, SAVE_INTERVAL_MS)
