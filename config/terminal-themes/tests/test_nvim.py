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


class TransportTests(unittest.TestCase):
    def test_only_attached_matching_rex_client_and_one_session(self):
        app = {"connection_state": "connected", "session_ids": ["s1", "s2"],
               "info": {"kind": "app", "platform": "macos", "label": "mac"}}
        for clients in ([], [{**app, "session_ids": []}], [{**app, "connection_state": "disconnected"}],
                        [{**app, "info": {**app["info"], "label": "other"}}]):
            with mock.patch.object(transport, "rex_json", return_value={"clients": clients}) as rex:
                self.assertFalse(transport.send_rex("server", "mac", "carbonfox"))
                self.assertEqual(rex.call_count, 1)
        with mock.patch.object(transport, "rex_json", return_value={"clients": [app, app]}):
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                transport.send_rex("server", "mac", "carbonfox")
        summary = "3/3 editors updated; skipped 7 stale sockets."
        success = {"exit_code": 0, "output": f"banner\nNeovim: {summary}\n"}
        with mock.patch.object(transport, "rex_json", side_effect=[{"clients": [app]}, success]) as rex:
            self.assertEqual(transport.send_rex("server", "mac", "carbonfox"), summary)
            args = rex.call_args.args
            self.assertEqual(args[:5], ("-S", "server", "do", "-s", "s1"))
            command = json.loads(args[-1])["command"]
            self.assertTrue(command[-1].endswith(" _apply-nvim carbonfox"))
            self.assertNotIn("send", args)

        failure = {"exit_code": 1, "output": "Neovim: nvim-42.sock: scheme unavailable\n"}
        with mock.patch.object(transport, "rex_json", side_effect=[{"clients": [app]}, failure]):
            with self.assertRaisesRegex(ValueError, "nvim-42.sock: scheme unavailable"):
                transport.send_rex("server", "mac", "carbonfox")

    def test_timeout_and_missing_scheme_are_not_stale(self):
        for result in [subprocess.TimeoutExpired("nvim", 2),
                       subprocess.CompletedProcess([], 0, stdout="0", stderr="")]:
            with mock.patch.object(theme.subprocess, "run", side_effect=[result]), \
                 mock.patch.object(theme, "stale_socket") as check:
                self.assertIs(theme.reload_editor(Path("nvim-test.sock")), False)
                check.assert_not_called()

    def test_ssh_deduplicates_sockets_and_prevents_fallback_login(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as temp, socket.socket(socket.AF_UNIX) as master:
            state = Path(temp)
            records = state / "connections"
            records.mkdir()
            path = str(state / "control socket")
            master.bind(path)
            for i, value in enumerate((path, path, "/missing", __file__)):
                (records / f"ssh-{os.getpid()}.{i}").write_text(value + "\n")
            with mock.patch.object(transport, "run", return_value="Neovim: 1/1 editors updated.") as run:
                self.assertTrue(transport.relay("nord", state, None))
                run.assert_called_once()
                args = run.call_args.args[0]
                self.assertEqual(args[:5], ["ssh", "-F", "/dev/null", "-S", path])
                self.assertIn("ProxyCommand=/usr/bin/false", args)
                self.assertIn("ControlMaster=no", args)
                self.assertTrue(args[-1].endswith(" _apply-nvim nord"))

    def test_failed_rex_host_does_not_prevent_other_deliveries(self):
        hosts = {"hosts": [{"host": {"label": name}} for name in ("down", "live")]}
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(transport, "rex_json", return_value=hosts), \
             mock.patch.object(transport, "send_rex", side_effect=[OSError("offline"), "synced."]) as send:
            self.assertFalse(transport.relay("nord", Path(temp), "mac"))
            self.assertEqual(send.call_count, 2)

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
        (self.home / ".cache/nvim").mkdir(parents=True)
        self.env = {"HOME": temp.name, "PATH": os.environ["PATH"], "XDG_CONFIG_HOME": str(ROOT.parent),
                    "XDG_STATE_HOME": temp.name + "/state", "PYTHONDONTWRITEBYTECODE": "1"}

    def editor(self, name):
        sock = str(self.home / f".cache/nvim/nvim-{name}.sock")
        cmd = ["nvim", "--headless", "--listen", sock, "-u", "NONE", "-n", "-i", "NONE",
               "--cmd", "set termguicolors rtp^=" + ",".join(map(str, RUNTIME)),
               "+lua require('terminal_theme').reload()", "+startinsert",
               "+lua io.stdout:write('ready\\n'); io.stdout:flush()"]
        proc = subprocess.Popen(cmd, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(self.stop, proc)
        self.assertTrue(select.select([proc.stdout], [], [], 5)[0])
        self.assertEqual(proc.stdout.readline(), b"ready\n")
        return sock

    @staticmethod
    def stop(proc):
        proc.terminate()
        proc.communicate(timeout=5)

    def query(self, sock):
        expr = "g:colors_name . ':' . &background . ':' . mode()"
        result = subprocess.run(["nvim", "--server", sock, "--remote-expr", expr], env=self.env,
                                capture_output=True, text=True, timeout=4, check=True)
        return result.stdout.strip()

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

    def test_stale_sockets_are_skipped_without_deletion(self):
        for i in range(7):
            with socket.socket(socket.AF_UNIX) as stale:
                stale.bind(str(self.home / f".cache/nvim/nvim-old-{i}.sock"))
        for count, expected in [(0, "saved for startup; no live editors"), (3, "3/3 editors updated")]:
            for i in range(count):
                self.editor(i)
            result = subprocess.run([sys.executable, str(ROOT / "theme.py"), "_apply-nvim", "carbonfox"],
                                    env=self.env, capture_output=True, text=True, timeout=8)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertIn(expected + "; skipped 7 stale sockets.", result.stdout)
            self.assertEqual(len(list((self.home / ".cache/nvim").glob("nvim-old-*.sock"))), 7)

    def test_two_editors_live_and_new_editor_startup(self):
        sockets = [self.editor(1), self.editor(2)]
        for name, expected in [("nightfox", "nightfox:dark"), ("carbonfox", "carbonfox:dark"),
                               ("dawnfox", "dawnfox:light"), ("custom-dark", "custom-dark:dark"),
                               ("custom-light", "custom-light:light"), ("everforest", "everforest:dark"),
                               ("everforest-light", "everforest:light")]:
            result = subprocess.run([sys.executable, str(ROOT / "theme.py"), "_apply-nvim", name], env=self.env,
                                    capture_output=True, text=True, timeout=6)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("2/2", result.stdout)
            for sock in sockets:
                self.assertEqual(self.query(sock), expected + ":i")
        self.assertEqual(self.query(self.editor(3)), "everforest:light:i")
        self.assertFalse((self.home / "state/terminal-themes/current").exists())
