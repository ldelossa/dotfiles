-- Run by `rex -S HOST do -s SESSION` on the Mac. The detached block runs
-- on the session's host. No window is created and no existing pane gets input.
local block = assert(rex.call("session.new_block", {
  session_id = rex.session_id,
  flavor = "com.superlogical.terminal.shell",
  options = {
    command = rex.args.command,
    exit = { on_completion = true, quick_exit_threshold_ms = 0 },
  },
}))
local event = assert(rex.wait("terminal.child_exited", { block_id = block.block_id }, 4))
return { exit_code = event.exit_code }
