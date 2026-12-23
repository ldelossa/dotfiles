-- Run by `rex -S HOST do -s SESSION` on the Mac. The detached block runs
-- on the session's host. No window is created and no existing pane gets input.
local block = assert(rex.call("session.new_block", {
  session_id = rex.session_id,
  flavor = "com.superlogical.terminal.shell",
  options = {
    command = rex.args.command,
    -- Keep the transcript until we can read the helper's summary and errors.
    exit = { on_completion = false },
  },
}))
local ok, result = pcall(function()
  local event, err = rex.wait("terminal.child_exited", { block_id = block.block_id }, 6)
  local output = assert(rex.call("com.superlogical.terminal.format", {
    session_id = rex.session_id,
    block_id = block.block_id,
    args = { format = "text", unwrap = true, trim = true, max_bytes = 8192 },
  }))
  return {
    exit_code = event and event.exit_code or -1,
    error = not event and err or nil,
    output = output.content,
  }
end)

-- Close only our own detached block, including on timeout or capture failure.
assert(rex.call("block.close", { session_id = rex.session_id, block_id = block.block_id }))
if not ok then error(result, 0) end
return result
