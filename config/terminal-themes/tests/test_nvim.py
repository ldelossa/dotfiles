import json
import os
from pathlib import Path
import pty
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import theme
import theme_transport as transport


LOCAL_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
PERSONAL_ID = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
OTHER_ID = "cccccccc-cccc-cccc-cccc-cccccccccccc"


class TransportTests(unittest.TestCase):
    def test_only_attached_matching_rex_client_and_one_session(self):
        app = {"connection_state": "connected", "session_ids": ["s1", "s2"],
               "info": {"kind": "app", "platform": "macos", "label": "mac"}}
        for clients in ([], [{**app, "session_ids": []}], [{**app, "connection_state": "disconnected"}],
                        [{**app, "info": {**app["info"], "label": "other"}}]):
            with mock.patch.object(transport, "rex_json", return_value={"clients": clients}) as rex:
                self.assertFalse(transport.send_rex("server", PERSONAL_ID, "mac", "carbonfox"))
                self.assertEqual(rex.call_count, 1)
        with mock.patch.object(transport, "rex_json", return_value={"clients": [app, app]}):
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                transport.send_rex("server", PERSONAL_ID, "mac", "carbonfox")
        summary = "saved carbonfox."
        palette = "imported and selected Carbonfox."
        success = {"exit_code": 0, "output": f"banner\nNeovim: {summary}\nRex: {palette}\n"}
        with mock.patch.object(transport, "rex_json", side_effect=[{"clients": [app]}, success]) as rex:
            self.assertEqual(transport.send_rex("server", PERSONAL_ID, "mac", "carbonfox"), (summary, palette))
            args = rex.call_args.args
            self.assertEqual(args[:5], ("-S", "server", "do", "-s", "s1"))
            payload = json.loads(args[-1])
            self.assertEqual(payload["host_id"], PERSONAL_ID)
            self.assertEqual(payload["command"], ["sh", "-c", transport.REX_HELPER, "theme-sync", "carbonfox"])
            self.assertNotIn("send", args)

        with mock.patch.object(transport, "rex_json", side_effect=[{"clients": [app]}, success]) as rex:
            transport.send_rex("server", PERSONAL_ID, "mac", "carbonfox", diagnose=True)
            self.assertEqual(json.loads(rex.call_args.args[-1])["command"][2], f"exec {transport.HELPER} --status")

        failure = {"exit_code": 1, "output": "Could not write state: permission denied\n"}
        with mock.patch.object(transport, "rex_json", side_effect=[{"clients": [app]}, failure]):
            with self.assertRaisesRegex(ValueError, "permission denied"):
                transport.send_rex("server", PERSONAL_ID, "mac", "carbonfox")

    def test_rex_helper_runs_both_adapters_independently_on_mac_only(self):
        for system, editor_exit, palette_exit in (("Linux", 0, 0), ("Darwin", 1, 0), ("Darwin", 0, 1)):
            with self.subTest(system=system, editor_exit=editor_exit, palette_exit=palette_exit):
                shell = f'''uname() {{ echo {system}; }}
                bash() {{ printf 'editor %s\\n' "$2"; return {editor_exit}; }}
                python3() {{ printf 'palette %s %s\\n' "$2" "$3"; return {palette_exit}; }}
                ''' + transport.REX_HELPER
                result = subprocess.run(["sh", "-c", shell, "theme-sync", "dawnfox"],
                                        text=True, capture_output=True, timeout=2)
                expected = ["editor dawnfox"]
                if system == "Darwin":
                    expected.append("palette _apply-rex dawnfox")
                self.assertEqual(result.stdout.splitlines(), expected)
                self.assertEqual(result.returncode, editor_exit or palette_exit)

    def test_ssh_deduplicates_sockets_and_prevents_fallback_login(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as temp, socket.socket(socket.AF_UNIX) as master:
            state = Path(temp)
            records = state / "connections"
            records.mkdir()
            path = str(state / "control socket")
            master.bind(path)
            for i, value in enumerate((path, path, "/missing", __file__)):
                (records / f"ssh-{os.getpid()}.{i}").write_text(value + "\n")
            with mock.patch.object(transport, "run", return_value="Neovim: saved nord.") as run:
                self.assertTrue(transport.relay("nord", state, None))
                run.assert_called_once()
                args = run.call_args.args[0]
                self.assertEqual(args[:5], ["ssh", "-F", "/dev/null", "-S", path])
                self.assertIn("ProxyCommand=/usr/bin/false", args)
                self.assertIn("ControlMaster=no", args)
                self.assertEqual(args[-1], 'bash "${XDG_CONFIG_HOME:-$HOME/.config}/terminal-themes/write-nvim-theme.sh" nord')

    def test_failed_rex_host_does_not_prevent_other_deliveries(self):
        def identity(host=None):
            if host == "down":
                raise OSError("offline")
            return LOCAL_ID if host is None else PERSONAL_ID
        with tempfile.TemporaryDirectory() as temp, \
             mock.patch.object(transport, "rex_hosts", return_value=["down", "live"]), \
             mock.patch.object(transport, "rex_host_id", side_effect=identity), \
             mock.patch.object(transport, "send_rex", return_value=("synced.", "imported.")) as send:
            self.assertFalse(transport.relay("nord", Path(temp), "mac"))
            send.assert_called_once_with("live", PERSONAL_ID, "mac", "nord", diagnose=False)

    def test_rex_aliases_deliver_once_or_are_all_excluded_without_disabling_ssh(self):
        identities = {None: LOCAL_ID, "self-alias": LOCAL_ID, "Personal": PERSONAL_ID,
                      "personal-mac": PERSONAL_ID, "other": OTHER_ID}
        with tempfile.TemporaryDirectory() as temp, \
             mock.patch.object(transport, "rex_hosts", return_value=list(identities)[1:]), \
             mock.patch.object(transport, "rex_host_id", side_effect=lambda host=None: identities[host]), \
             mock.patch.object(transport, "send_rex", return_value=("synced.", "imported.")) as rex, \
             mock.patch.object(transport, "ssh_sockets", return_value=["socket"]), \
             mock.patch.object(transport, "send_ssh", return_value="synced.") as ssh:
            state = Path(temp)
            self.assertTrue(transport.relay("nord", state, "mac"))
            self.assertEqual({call.args[0] for call in rex.call_args_list}, {"Personal", "other"})
            self.assertEqual(rex.call_count, 2)
            rex.reset_mock()
            (state / "rex-exclusions.json").write_text(json.dumps({PERSONAL_ID: "old-label"}))
            self.assertTrue(transport.relay("nord", state, "mac"))
            rex.assert_called_once_with("other", OTHER_ID, "mac", "nord", diagnose=False)
            self.assertEqual(ssh.call_args_list, [mock.call("socket", "nord")] * 2)

    @unittest.skipUnless(shutil.which("zsh"), "Zsh unavailable")
    def test_interactive_login_record_lifetime_and_status(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            fake = home / "ssh"
            fake.write_text('''#!/bin/sh
if [ "$1" = -G ]; then echo 'controlpath /tmp/with spaces'; exit; fi
printf '%s %s\\n' "$TERM" "$*" >> "$HOME/log"
for f in "$HOME"/state/terminal-themes/connections/ssh-*; do
    if [ -f "$f" ]; then head -1 "$f" >> "$HOME/log"; fi
done
exit 17
''')
            fake.chmod(0o700)
            env = {"PATH": temp + os.pathsep + os.environ["PATH"], "HOME": temp,
                   "XDG_STATE_HOME": temp + "/state"}
            master, slave = pty.openpty()
            try:
                command = '''source "$1"
eval 'ssh example true'
eval 's -p 2222 user@example'
'''
                result = subprocess.run(["zsh", "-f", "-c", command, "test", str(ROOT.parents[1] / "zsh.d/ssh.sh")],
                                        env=env, stdin=slave, stdout=slave, stderr=subprocess.PIPE, timeout=5)
            finally:
                os.close(master)
                os.close(slave)
            self.assertEqual(result.returncode, 17, result.stderr)
            self.assertEqual((home / "log").read_text().splitlines(), ["xterm-256color example true",
                             "xterm-256color -p 2222 user@example", "/tmp/with spaces"])
            self.assertFalse(list((home / "state/terminal-themes/connections").glob("ssh-*")))


SITE = Path.home() / ".local/share/nvim/site/pack/deps"
RUNTIME = [ROOT.parent / "nvim", SITE / "start/mini.nvim", SITE / "opt/nightfox.nvim", SITE / "opt/everforest"]


@unittest.skipUnless(shutil.which("nvim") and all(p.is_dir() for p in RUNTIME),
                     "Needs Neovim and installed mini.nvim, Nightfox and Everforest")
class NeovimTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = {"HOME": temp.name, "PATH": os.environ["PATH"], "XDG_CONFIG_HOME": str(ROOT.parent),
                    "XDG_STATE_HOME": temp.name + "/state", "PYTHONDONTWRITEBYTECODE": "1"}

    def editor(self, expected):
        # No alias or --listen. Observe actual ColorScheme events over stdout.
        init = r'''
require('nightfox').setup()
require('terminal_theme').setup(function() return false end)
local function report()
    io.stdout:write(vim.g.colors_name .. ':' .. vim.o.background .. ':' .. vim.fn.mode() .. '\n')
    io.stdout:flush()
end
vim.api.nvim_create_autocmd('ColorScheme', {
    callback = function() vim.schedule(report) end,
})
vim.defer_fn(report, 50)
'''
        cmd = ["nvim", "--headless", "-u", "NONE", "-n", "-i", "NONE",
               "--cmd", "set termguicolors rtp^=" + ",".join(map(str, RUNTIME)),
               "-c", "lua " + init, "+startinsert"]
        proc = subprocess.Popen(cmd, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        self.addCleanup(self.stop, proc)
        self.expect(proc, expected)
        return proc

    @staticmethod
    def stop(proc):
        proc.terminate()
        proc.communicate(timeout=5)

    def expect(self, proc, expected):
        self.assertTrue(select.select([proc.stdout], [], [], 5)[0], "No event for " + expected)
        self.assertEqual(proc.stdout.readline().decode().strip(), expected + ":i")

    @unittest.skipUnless((SITE / "opt/github-nvim-theme").is_dir(), "GitHub plugin unavailable")
    def test_github_palettes_match_native_editor_and_all_terminal_slots(self):
        script = r'''
require('github-theme').setup()
local state = vim.env.XDG_STATE_HOME .. '/terminal-themes'
vim.fn.mkdir(state, 'p')
local palettes = {}
for _, path in ipairs(vim.api.nvim_get_runtime_file('colors/github_*.vim', true)) do
    local name = vim.fn.fnamemodify(path, ':t:r')
    local id = name:gsub('_', '-')
    vim.fn.writefile({id}, state .. '/nvim')
    assert(require('terminal_theme').reload() and vim.g.colors_name == name, name)
    local normal = vim.api.nvim_get_hl(0, {name = 'Normal', link = false})
    local values = {background = ('#%06x'):format(normal.bg), foreground = ('#%06x'):format(normal.fg)}
    for i = 0, 15 do values['palette = ' .. i] = vim.g['terminal_color_' .. i] end
    palettes[id] = values
end
io.stdout:write(vim.json.encode(palettes))
'''
        runtime = [ROOT.parent / 'nvim', SITE / 'opt/github-nvim-theme']
        cmd = ["nvim", "--headless", "-u", "NONE", "-i", "NONE", "-n", "--cmd",
               "set termguicolors rtp^=" + ",".join(map(str, runtime)), "-c", "lua " + script, "-c", "qa"]
        result = subprocess.run(cmd, env=self.env, capture_output=True, text=True, timeout=10)
        self.assertTrue(result.stdout, result.stderr)
        palettes = json.loads(result.stdout)
        _, lookup = theme.load_catalog()
        self.assertEqual(len(palettes), 11)
        for name, expected in palettes.items():
            lines = theme.rex_palette(lookup[name]).read_text().lower().splitlines()
            self.assertEqual(len(expected), 18)
            for key, value in expected.items():
                sep = "=" if key.startswith("palette") else " = "
                self.assertIn(key + sep + value.lower(), lines, name)

    def test_workstation_syntax_and_terminal_parity(self):
        script = r'''
local state = vim.env.XDG_STATE_HOME .. '/terminal-themes'
vim.fn.mkdir(state, 'p')
local function color(group, attr)
    local hl = vim.api.nvim_get_hl(0, {name = group, link = false})
    return ('#%06x'):format(assert(hl[attr or 'fg'], group))
end
vim.o.background = 'light'
for _, suffix in ipairs({'', '-solaris', '-irix', '-nt', '-ibm'}) do
    local id = 'workstation' .. suffix
    vim.fn.writefile({id}, state .. '/nvim')
    assert(require('terminal_theme').reload() and vim.g.colors_name == id, id)
    assert(vim.o.background == 'dark')
    local name = 'Dotfiles Workstation' .. suffix:gsub('-', ' '):upper()
    if suffix == '-solaris' then name = 'Dotfiles Workstation Solaris' end
    local c = require('terminal_palette').read(name)
    assert(color('Normal') == c.foreground and color('Normal', 'bg') == c.background)
    assert(color('Visual', 'bg') == c['selection-background'])
    assert(color('Cursor', 'bg') == c['cursor-color'])
    for _, group in ipairs({
        'SignColumn', 'CursorLineSign', 'FoldColumn', 'CursorLineFold',
        'LineNr', 'LineNrAbove', 'LineNrBelow', 'CursorLineNr',
        'GitSignsAdd', 'GitSignsChange', 'GitSignsDelete', 'GitSignsUntracked',
        'DiagnosticSignError', 'DiagnosticSignWarn', 'DiagnosticSignInfo',
        'DiagnosticSignHint', 'DiagnosticSignOk',
    }) do assert(color(group, 'bg') == c.background, id .. ': ' .. group) end
    for _, group in ipairs({'ColorColumn', 'CursorLine', 'DiagnosticFloatingError'}) do
        assert(color(group, 'bg') == c[0], id .. ': ' .. group)
    end
    for i = 0, 15 do assert(vim.g['terminal_color_' .. i] == c[i], id .. ' slot ' .. i) end
    if suffix == '-solaris' then
        for group, slot in pairs({
            makeIdent = 2, makeStatement = 4, makePreCondit = 4, makeTarget = 12,
            makeSpecial = 6, makeDString = 10, Operator = 4, Special = 14,
            ['@keyword.import'] = 4, ['@module'] = 6, ['@punctuation.bracket'] = 8,
            ['@function.macro'] = 2, ['@lsp.type.macro'] = 2, ['@string.escape'] = 10,
        }) do assert(color(group) == c[slot], id .. ': ' .. group) end
        for _, group in ipairs({'makeTarget', '@function', '@function.method'}) do
            assert(vim.api.nvim_get_hl(0, {name = group, link = false}).bold, group)
        end
        assert(not vim.api.nvim_get_hl(0, {name = '@function.call', link = false}).bold)
        for _, group in ipairs({'Comment', '@type.builtin'}) do
            assert(vim.api.nvim_get_hl(0, {name = group, link = false}).italic, group)
        end
    else
        assert(color('Operator') == c[12] and color('Special') == c[13], id)
    end
    for group, slot in pairs({
        Comment = 8, Keyword = 4, Function = 12, String = 2, Type = 6, Constant = 3,
        ['@keyword.return'] = 4, ['@function.method.call'] = 12, ['@variable.parameter'] = 11,
        ['@type.builtin'] = 6, ['@string'] = 2, ['@number'] = 3, ['@variable.member'] = 14,
        ['@lsp.type.method'] = 12, ['@lsp.type.struct'] = 6, ['@lsp.type.property'] = 14,
        DiagnosticError = 1, DiagnosticWarn = 11, DiagnosticSignError = 1, DiagnosticSignWarn = 11,
        GitSignsAdd = 2, GitSignsChange = 4, GitSignsDelete = 1, CursorLineNr = 11,
    }) do assert(color(group) == c[slot], id .. ': ' .. group) end
end
io.stdout:write('ok')
'''
        cmd = ["nvim", "--headless", "-u", "NONE", "-i", "NONE", "-n", "--cmd",
               "set termguicolors rtp^=" + ",".join(map(str, RUNTIME)), "-c", "lua " + script, "-c", "qa"]
        result = subprocess.run(cmd, env=self.env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.stdout, "ok", result.stderr)

    @unittest.skipUnless(all((SITE / 'opt' / plugin).is_dir() for plugin in
                             ('github-nvim-theme', 'barbar.nvim', 'nvim-web-devicons')),
                         'Needs GitHub, Barbar and web-devicons')
    def test_barbar_highlights_survive_light_dark_round_trips(self):
        script = r'''
require('github-theme').setup()
require('nightfox').setup()
require('nvim-web-devicons').setup()
require('barbar').setup()
local state = vim.env.XDG_STATE_HOME .. '/terminal-themes'
vim.fn.mkdir(state, 'p')
local theme = require('terminal_theme')
local function select_theme(id)
    vim.fn.writefile({id}, state .. '/nvim')
    assert(theme.reload(true) and vim.g.colors_name == id:gsub('-', '_'), id)
end
-- Nightfox overrides the public Buffer groups. Barbar's internal defaults
-- alone can look correct even while the displayed tabs retain those overrides.
local function tabs()
    local result = {}
    for _, group in ipairs({'BufferCurrent', 'BufferInactive', 'BufferCurrentMod', 'BufferInactiveSign'}) do
        local hl = vim.api.nvim_get_hl(0, {name = group, link = false})
        result[group] = {fg = hl.fg, bg = assert(hl.bg, group)}
    end
    return result
end
for _, pair in ipairs({{'github-light-default', 'nordfox'}, {'github-dark-default', 'dayfox'}}) do
    select_theme(pair[1])
    local expected = tabs()
    select_theme(pair[2])
    assert(not vim.deep_equal(tabs(), expected), pair[2])
    select_theme(pair[1])
    local actual = tabs()
    for group, colors in pairs(expected) do
        assert(vim.deep_equal(actual[group], colors), pair[1] .. ': stale ' .. group)
    end
end
'''
        runtime = RUNTIME + [SITE / 'opt' / name for name in ('github-nvim-theme', 'barbar.nvim', 'nvim-web-devicons')]
        cmd = ['nvim', '--headless', '-u', 'NONE', '-i', 'NONE', '-n', '--cmd',
               'set termguicolors rtp^=' + ','.join(map(str, runtime)), '-l', '-']
        result = subprocess.run(cmd, input=script, env=self.env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless((SITE / "opt/glance.nvim").is_dir(), "Glance plugin unavailable")
    def test_glance_follows_saved_theme_and_live_changes(self):
        script = r'''
vim.o.background = 'light'
require('nightfox').setup()
require('glance_theme').setup()
local state = vim.env.XDG_STATE_HOME .. '/terminal-themes'
vim.fn.mkdir(state, 'p')
local theme = require('terminal_theme')
local function hl(name)
    return vim.api.nvim_get_hl(0, {name = name, link = false})
end
for i, id in ipairs({'nordfox', 'dayfox', 'workstation', 'custom-light', 'nordfox'}) do
    vim.fn.writefile({id}, state .. '/nvim')
    if i == 1 then theme.setup(function() return true end) else assert(theme.reload(true)) end
    assert(vim.g.colors_name == id, id)
    for group, target in pairs({
        GlancePreviewNormal = 'Normal', GlanceListNormal = 'NormalFloat',
        GlanceWinBarTitle = 'WinBar', GlanceWinBarFilename = 'WinBar',
        GlanceWinBarFilepath = 'WinBarNC', GlancePreviewMatch = 'Search',
        GlanceListMatch = 'Search', GlancePreviewCursorLine = 'CursorLine',
    }) do
        assert(vim.deep_equal(hl(group), hl(target)), id .. ': ' .. group)
    end
end
io.stdout:write('ok')
'''
        runtime = RUNTIME + [SITE / "opt/glance.nvim"]
        cmd = ["nvim", "--headless", "-u", "NONE", "-i", "NONE", "-n", "--cmd",
               "set termguicolors rtp^=" + ",".join(map(str, runtime)), "-c", "lua " + script, "-c", "qa"]
        result = subprocess.run(cmd, env=self.env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.stdout, "ok", result.stderr)

    def test_focus_and_resume_reconcile_before_file_events_are_processed(self):
        script = r'''
local theme = require('terminal_theme')
theme.setup(function() return false end)
local state = vim.env.XDG_STATE_HOME .. '/terminal-themes/nvim'
local changes = 0
vim.api.nvim_create_autocmd('ColorScheme', {callback = function() changes = changes + 1 end})
for event, id in pairs({FocusGained = 'carbonfox', VimResume = 'duskfox'}) do
    vim.fn.writefile({id}, state)
    vim.api.nvim_exec_autocmds(event, {group = 'DotfilesTerminalTheme'})
    vim.api.nvim_exec_autocmds(event, {group = 'DotfilesTerminalTheme'})
    assert(vim.g.colors_name == id)
end
assert(changes == 2)
io.stdout:write('ok')
'''
        cmd = ["nvim", "--headless", "-u", "NONE", "-i", "NONE", "-n", "--cmd",
               "set termguicolors rtp^=" + ",".join(map(str, RUNTIME)), "-c", "lua " + script, "-c", "qa"]
        result = subprocess.run(cmd, env=self.env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.stdout, "ok", result.stderr)

    def test_two_editors_live_and_new_editor_startup(self):
        editors = [self.editor("nightfox:dark"), self.editor("nightfox:dark")]
        for name, expected in [("carbonfox", "carbonfox:dark"), ("dawnfox", "dawnfox:light"),
                               ("custom-dark", "custom-dark:dark"), ("custom-light", "custom-light:light"),
                               ("workstation-ibm", "workstation-ibm:dark"), ("workstation", "workstation:dark"),
                               ("everforest", "everforest:dark"), ("everforest-light", "everforest:light")]:
            result = subprocess.run(["bash", str(ROOT / "write-nvim-theme.sh"), name], env=self.env,
                                    capture_output=True, text=True, timeout=6)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("saved " + name, result.stdout)
            for editor in editors:
                self.expect(editor, expected)
        self.editor("everforest:light")
        self.assertFalse((self.home / "state/terminal-themes/current").exists())
