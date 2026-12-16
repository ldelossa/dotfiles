-- WezTerm-first shortcuts. Keep Rex's cmd+k session picker.
-- No local key modes or prefixes: ctrl+b reaches the terminal directly.

-- Resume an existing Pi-Bolt conversation after a Rex server restart.
rex.set("resume.trust.pi-bolt", {
  command = { "pi-bolt", "--session", rex.match.uuid },
  dir = "~/git",
})

-- Resume a Neovim session after a Rex server restart.
rex.set("resume.trust.nvim", {
  command = { "nvim", "-c", "SessionRestore" },
})

-- Re-run stateless TUIs after a restart. These don't report their own state,
-- so Rex detects the foreground command and re-runs it as typed.
rex.set("resume.trust.k9s", {
  command = { "k9s" },
  flags = {
    ["-n"] = { "keep", values = 1 },
    ["-A"] = "keep",
    ["--all-namespaces"] = "keep",
    ["-c"] = { "keep", values = 1 },
    ["-C"] = { "keep", values = 1 },
  },
  detect = true,
})

rex.set("resume.trust.btop", {
  command = { "btop" },
  detect = true,
})

rex.set("resume.trust.htop", {
  command = { "htop" },
  detect = true,
})

rex.set("resume.trust.lazygit", {
  command = { "lazygit" },
  detect = true,
})

-- Rex stores client preferences per app. Run this once on a fresh Mac from the command palette.
rex.action{
  name = "dotfiles_apply_preferences",
  title = "Apply Dotfiles Preferences",
  run = function()
    rex.client.queue("client.setting.terminal.selection.copy_on_select", { value = true })
    rex.client.queue("client.setting.interface.pane_padding.vertical", { value = 0.5 })
    rex.client.queue("client.setting.developer.experimental.terminal_anchor", { value = "bottom" })
  end,
}

rex.action{
  name = "wezterm_zoom_and_scroll",
  title = "Toggle pane zoom and scroll down",
  run = function(ctx, args)
    rex.client.queue("pane.zoom", {})
    rex.client.queue("client.scroll.pages", { count = 999 })
  end,
}

-- Tabs
rex.bind("ctrl+alt+t", "client.tab.new")
rex.bind("alt+shift+t", "client.tab.new")
rex.bind("ctrl+alt+n", "client.tab.next")
rex.bind("ctrl+alt+p", "client.tab.previous")
rex.bind("ctrl+alt+w", "client.tab.close")
rex.bind("ctrl+alt+,", "client.tab.rename")
rex.bind("ctrl+alt+o", "client.tab.move", { direction = "forward" })
rex.bind("ctrl+alt+i", "client.tab.move", { direction = "backward" })
rex.bind("ctrl+alt+shift+h", "client.tab.previous")
rex.bind("ctrl+alt+shift+l", "client.tab.next")

-- Windows and splits
rex.bind("alt+shift+enter", "client.window.new")
rex.bind("ctrl+alt+enter", "client.window.new")
rex.bind("ctrl+alt+q", "pane.close")
rex.bind("ctrl+alt+s", "pane.split", { direction = "down" })
rex.bind("ctrl+alt+v", "pane.split", { direction = "right" })
rex.bind("alt+shift+s", "pane.split", { direction = "down" })
rex.bind("alt+shift+v", "pane.split", { direction = "right" })
rex.bind("ctrl+alt+z", "wezterm_zoom_and_scroll")
rex.bind("alt+shift+z", "wezterm_zoom_and_scroll")

-- Pane focus and sizing
rex.bind("ctrl+alt+h", "pane.focus", { direction = "left" })
rex.bind("ctrl+alt+j", "pane.focus", { direction = "down" })
rex.bind("ctrl+alt+k", "pane.focus", { direction = "up" })
rex.bind("ctrl+alt+l", "pane.focus", { direction = "right" })
rex.bind("alt+shift+h", "pane.focus", { direction = "left" })
rex.bind("alt+shift+j", "pane.focus", { direction = "down" })
rex.bind("alt+shift+k", "pane.focus", { direction = "up" })
rex.bind("alt+shift+l", "pane.focus", { direction = "right" })
rex.bind("ctrl+alt+left", "pane.resize", { direction = "left", amount = 5 })
rex.bind("ctrl+alt+right", "pane.resize", { direction = "right", amount = 5 })
rex.bind("ctrl+alt+up", "pane.resize", { direction = "up", amount = 5 })
rex.bind("ctrl+alt+down", "pane.resize", { direction = "down", amount = 5 })

-- Scrollback and shell prompts
rex.bind("ctrl+alt+u", "client.scroll.pages", { count = -1 })
rex.bind("ctrl+alt+d", "client.scroll.pages", { count = 1 })
rex.bind("alt+shift+p", "client.prompt.previous")
rex.bind("alt+shift+n", "client.prompt.next")
rex.bind("ctrl+alt+shift+p", "client.prompt.previous")
rex.bind("ctrl+alt+shift+n", "client.prompt.next")

-- Nonconflicting kitty shortcuts
rex.bind("ctrl+alt+shift+k", "pane.move", { direction = "right" })
rex.bind("ctrl+alt+shift+j", "pane.move", { direction = "down" })
rex.bind("ctrl+[", "pane.send_key", { key = "esc" })
