-- WezTerm-first shortcuts. Keep Rex's cmd+k session picker.
-- No local key modes or prefixes: ctrl+b reaches the terminal directly.

-- Resume an existing Pi-Bolt conversation after a Rex server restart.
rex.set("resume.trust.pi-bolt", {
  command = { "pi-bolt", "--session", rex.match.uuid },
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

-- Install FiraCode Nerd Font Mono first. Run once from a local Mac session
-- so the server's theme path points to a file on the client.
rex.action{
  name = "dotfiles_apply_preferences",
  title = "Apply Dotfiles Preferences",
  run = function()
    local function set(name, value)
      rex.client.queue("client.setting." .. name, { value = value })
    end

    set("terminal.selection.copy_on_select", true)
    set("terminal.scrolling.smooth", true)
    set("terminal.typography.font", "FiraCode Nerd Font Mono")
    -- Preserve RGB text colors from native editor schemes.
    set("terminal.colors.palette", false)

    set("interface.panes.density", "comfortable")
    set("interface.panes.headers", "hidden")
    set("interface.active_panes.active_border", false)
    set("interface.splits_focus.focus_follows_mouse", false)
    set("interface.pane_padding.vertical", 1)
    set("interface.tab_behavior.fill", false)
    set("interface.tabs.color", "active_tabs")
    set("interface.tabs.count", 5)
    set("interface.tabs.shell_icon_theme", "theme")
    set("interface.app_icon.show_app_icon", "dock_only")

    set("developer.mode.enabled", true)
    set("developer.experimental.terminal_anchor", "bottom")
    set("developer.experimental.new_quick_switcher", true)

    -- Import selects the dark theme without hardcoding its per-Mac ID.
    rex.client.queue("client.theme.import", { path = os.getenv("HOME") .. "/.config/rex/themes/Nord" })
    set("themes.light.palette", "merino-light")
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

-- Recent focus, not tab or session order. No cursor means each press starts
-- from the current focus, so repeated presses toggle between two targets.
local function switch_to_recent_focus(ctx, same_session)
  if not ctx.session_id then return end

  local filter, tabs
  if same_session then
    local view, err = rex.session.view{}
    if not view then error(err, 0) end
    tabs = view.windows or {}
    -- The app can still be showing a different tab from the server's active one.
    local current = view.active_window_id
    for _, tab in ipairs(tabs) do
      if ctx.block_id and tab.focused_block_id == ctx.block_id then
        current = tab.window_id
        break
      end
    end
    if not current then return end
    filter = { session_id = ctx.session_id, not_window_id = current }
  else
    filter = { not_session_id = ctx.session_id }
  end

  local target, err = rex.call("focus_history.reverse", filter)
  if not target then error(err, 0) end
  if not target.reversed then return end

  -- History moves server focus, not necessarily the visible tab. session.view
  -- is in app tab order, so no session ID needs to cross server boundaries.
  if same_session then
    for index, tab in ipairs(tabs) do
      if tab.window_id == target.window_id then
        rex.client.queue("client.tab.goto", { index = index })
        return
      end
    end
    return
  end

  -- Cross-session only. rex.client.queue resolves session IDs against the
  -- app's own local server, which fails for sessions hosted elsewhere. On
  -- newer servers, ask through this server's connection instead, so the ID
  -- is looked up on the right host.
  if type(rex.client.perform) == "function" then
    local _, perform_err = rex.client.perform{
      action = "session.select",
      args = { session_id = target.session_id, window_id = target.window_id },
      origin = ctx.origin,
      timeout_ms = 3000,
    }
    -- session.select returns no result, so only the error tells success apart.
    if perform_err ~= nil then error(perform_err, 0) end
  else
    -- Rex 1.0.1: rex.client.perform does not exist. Queue the select; works
    -- for sessions hosted on the app's local server only.
    rex.client.queue("session.select", {
      session_id = target.session_id,
      window_id = target.window_id,
    })
  end
end

rex.action{
  name = "dotfiles_last_used_tab",
  title = "Last Used Tab",
  run = function(ctx) switch_to_recent_focus(ctx, true) end,
}

rex.action{
  name = "dotfiles_last_used_session",
  title = "Last Used Session",
  run = function(ctx) switch_to_recent_focus(ctx, false) end,
}

-- Tabs
rex.bind("alt+tab", "dotfiles_last_used_tab")
rex.bind("ctrl+alt+tab", "dotfiles_last_used_session")
rex.bind("alt+shift+tab", "dotfiles_last_used_session")
-- Neovim uses Ctrl+Tab for the alternate buffer and Minuet.
rex.unbind("ctrl+tab", "client.tab.next")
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
