-- Read-only discovery: never capture terminals, send input, or contact editors.
local server = assert(rex.call("server.status", {}))
assert(type(rex.args.host_id) == "string" and rex.args.host_id ~= ""
  and server.host_id == rex.args.host_id, "Rex host identity changed during theme discovery")
-- Subscribe this short-lived CLI connection, not a GUI client. Rex requires
-- this before reading views/processes outside the script's default session.
local listed = assert(rex.call("session.attach_all", { event_scope = "session" }))
local result = { sessions = {}, truncated = false }
local seen_blocks = {}
local block_count = 0

local function is_nvim(value)
  return type(value) == "string" and value:match("([^/]+)$") == "nvim"
end

local function add_editors(session, processes, block_id, window, pane)
  local seen_pids = {}
  local function add(process)
    if type(process) ~= "table" or type(process.pid) ~= "number" then return end
    if not (is_nvim(process.name) or is_nvim(process.path)) then return end
    if seen_pids[process.pid] then return end
    seen_pids[process.pid] = true
    table.insert(session.editors, {
      block_id = block_id, window = window, pane = pane, pid = process.pid,
    })
  end
  add(processes.foreground)
  for _, process in ipairs(processes.ancestors or {}) do add(process) end
  add(processes.child)
end

local function inspect_view(session, view)
  for _, window in ipairs(view.windows or {}) do
    local pane = 0
    for _, layer in ipairs(window.layers or {}) do
      for _, block in ipairs(layer.blocks or {}) do
        if block.creator_name == "com.superlogical.terminal"
          and block.host_id == server.host_id and block.block_id
          and not seen_blocks[block.block_id] then
          if block_count >= 64 then
            result.truncated = true
            return
          end
          seen_blocks[block.block_id] = true
          block_count = block_count + 1
          -- Number unique eligible terminal panes across this window's layers.
          pane = pane + 1
          local available, processes = pcall(rex.call, "com.superlogical.terminal.process", {
            session_id = session.session_id, block_id = block.block_id, args = {},
          })
          if not available or type(processes) ~= "table" then
            session.unavailable = session.unavailable + 1
          else
            add_editors(session, processes, block.block_id, window.label, pane)
          end
        end
      end
    end
  end
end

for index, entry in ipairs(listed.sessions or {}) do
  if index > 16 then
    result.truncated = true
    break
  end
  local session = {
    session_id = entry.session_id, label = entry.label, editors = {}, unavailable = 0,
  }
  table.insert(result.sessions, session)
  local ok, view = pcall(rex.call, "session.view", { session_id = entry.session_id })
  if not ok or type(view) ~= "table" then
    session.unavailable = session.unavailable + 1
  else
    inspect_view(session, view)
  end
end
return result
