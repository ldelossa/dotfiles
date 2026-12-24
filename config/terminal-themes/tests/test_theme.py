import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import theme


class ThemeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.config = self.home / "xdg-config"
        self.state = self.home / "xdg-state"
        self.env = mock.patch.dict(os.environ, {
            "HOME": str(self.home), "XDG_CONFIG_HOME": str(self.config),
            "XDG_STATE_HOME": str(self.state), "SSH_CONNECTION": "", "SSH_TTY": "",
            "GHOSTTY_RESOURCES_DIR": "",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.themes, self.lookup = theme.load_catalog()

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = theme.main(list(args))
        return status, out.getvalue(), err.getvalue()

    def configure_adapters(self):
        wezterm = self.config / "wezterm/wezterm.lua"
        wezterm.parent.mkdir(parents=True)
        wezterm.write_text("local terminal_theme = require 'terminal_theme'\nreturn {}\n")
        (wezterm.parent / "terminal_theme.lua").write_text("return {}\n")
        ghostty = self.config / "ghostty/config"
        ghostty.parent.mkdir(parents=True)
        ghostty.write_text(f"font-size = 12\n{theme.GHOSTTY_INCLUDE}\n")
        return wezterm, ghostty

    def configure_rex(self):
        (self.config / "rex").mkdir(parents=True)
        (self.config / "rex/init.lua").symlink_to(ROOT.parent / "rex/init.lua")
        for patch in (mock.patch.object(theme, "apply_nvim"),
                      mock.patch.object(theme.sys, "platform", "darwin"),
                      mock.patch.object(theme.shutil, "which", return_value="/bin/rex"),
                      mock.patch.object(theme, "local_rex_process", side_effect=lambda p: p["kind"] == "peer")):
            patch.start()
            self.addCleanup(patch.stop)

    def rex_client_list(self, *principals):
        return subprocess.CompletedProcess([], 0, stdout=json.dumps({"clients": [
            {"client_id": f"client:{i}", "info": {"kind": "app", "platform": "macos"},
             "connection_state": "connected", "principal": {"kind": principal}}
            for i, principal in enumerate(principals)
        ]}))

    def test_rex_import_targets_only_local_app_with_absolute_palette_path(self):
        self.configure_rex()
        palette = self.config / "ghostty/themes/Nord"
        palette.parent.mkdir(parents=True)
        palette.write_text("background = #2e3440\n")
        with mock.patch.dict(os.environ, {"REX_SERVER": "remote", "REX_CLIENT": "other", "REX_BLOCK": "pane"}), \
             mock.patch.object(theme.subprocess, "run", side_effect=[
                 self.rex_client_list("remote", "peer"), subprocess.CompletedProcess([], 0),
                 subprocess.CompletedProcess([], 0),
             ]) as run:
            status, out, err = self.run_cli("set", "nord")
        self.assertEqual((status, err), (0, ""))
        self.assertIn("Rex: imported and selected Nord (dark appearance).", out)
        self.assertNotIn("No local terminal palette was changed", out)
        self.assertEqual(theme.state_path().read_text(), "nord\n")
        commands = [call.args[0] for call in run.call_args_list]
        base = ["/bin/rex", "--autostart=false", "--timeout=3s"]
        self.assertEqual(commands, [base + ["client", "ls", "--json"],
                                    base + ["-C", "client:1", "do", "client.theme.import", f"path={palette.resolve()}"],
                                    base + ["-C", "client:1", "do", "client.setting.interface.appearance.scheme", "value=dark"]])
        for call in run.call_args_list:
            self.assertFalse(any(key.startswith("REX_") for key in call.kwargs["env"]))

    def test_rex_skips_unmanaged_config_and_ambiguous_or_missing_app(self):
        self.configure_rex()
        link = self.config / "rex/init.lua"
        link.unlink()
        link.write_text("-- local, unmanaged\n")
        with mock.patch.object(theme.subprocess, "run") as run:
            self.assertEqual(self.run_cli("set", "nord")[0], 0)
            run.assert_not_called()
        link.unlink()
        link.symlink_to(ROOT.parent / "rex/init.lua")
        for principals, message in (((), "no local app"), (("peer", "peer"), "multiple local apps")):
            with self.subTest(principals=principals), \
                 mock.patch.object(theme.subprocess, "run", return_value=self.rex_client_list(*principals)) as run:
                status, out, err = self.run_cli("set", "nord")
                self.assertEqual((status, err), (0, ""))
                self.assertIn(message, out)
                self.assertEqual(run.call_count, 1)

    def test_rex_import_refusal_keeps_saved_selection_and_other_adapters(self):
        self.configure_rex()
        wezterm, ghostty = self.configure_adapters()
        os.utime(wezterm, ns=(1_000_000, 1_000_000))
        with mock.patch.object(theme, "rex_palette", return_value=Path("/palettes/Dracula")), \
             mock.patch.object(theme.subprocess, "run", side_effect=[
                 self.rex_client_list("peer"), subprocess.CompletedProcess([], 1, stderr="Remote Control is off"),
             ]):
            status, out, err = self.run_cli("set", "dracula")
        self.assertEqual(status, 1)
        self.assertIn("Rex: selection saved", err)
        self.assertIn("Remote Control is off", err)
        self.assertIn("WezTerm: configuration reload requested", out)
        self.assertGreater(wezterm.stat().st_mtime_ns, 1_000_000)
        self.assertEqual(theme.state_path().read_text(), "dracula\n")
        self.assertIn("theme = Dracula\n", (ghostty.parent / "current-theme.conf").read_text())

    def test_rex_appearance_follows_selected_theme_mode(self):
        app = {"client_id": "client:1"}
        palette = Path("/palettes/Light")
        for name, mode in (("ayu-light", "light"), ("ayu-dark", "dark")):
            with self.subTest(theme=name), \
                 mock.patch.object(theme, "rex_palette", return_value=palette), \
                 mock.patch.object(theme, "run_local_rex", return_value=subprocess.CompletedProcess([], 0)) as rex:
                theme.apply_rex_palette(self.lookup[name], app, announce=False)
            self.assertEqual(rex.call_args_list, [
                mock.call("-C", "client:1", "do", "client.theme.import", f"path={palette}"),
                mock.call("-C", "client:1", "do", "client.setting.interface.appearance.scheme", f"value={mode}"),
            ])

    def test_rex_appearance_refusal_is_reported_after_import(self):
        app = {"client_id": "client:1"}
        with mock.patch.object(theme, "rex_palette", return_value=Path("/palettes/Light")), \
             mock.patch.object(theme, "run_local_rex", side_effect=[
                 subprocess.CompletedProcess([], 0),
                 subprocess.CompletedProcess([], 1, stderr="unknown action"),
             ]):
            with self.assertRaisesRegex(theme.ThemeError, "imported Ayu Light, but could not switch Rex to light appearance: unknown action"):
                theme.apply_rex_palette(self.lookup["ayu-light"], app)

    def test_unix_forwarder_is_not_the_local_rex_app(self):
        peer = {"kind": "peer", "transport": "unix", "uid": os.getuid(), "pid": 1234}
        with mock.patch.object(theme.subprocess, "run", side_effect=[
            subprocess.CompletedProcess([], 0, stdout="/usr/libexec/sshd-session: user@notty\n"),
            subprocess.CompletedProcess([], 0, stdout="/Applications/Rex.app/Contents/MacOS/Rex\n"),
        ]) as run:
            self.assertFalse(theme.local_rex_process({**peer, "pid": "1234"}))
            run.assert_not_called()
            self.assertFalse(theme.local_rex_process(peer))
            self.assertTrue(theme.local_rex_process(peer))

    def test_rex_receiver_applies_palette_only_and_requires_canonical_id(self):
        app = {"client_id": "client:local"}
        with mock.patch.object(theme, "local_rex", return_value=app) as discover, \
             mock.patch.object(theme, "apply_rex_palette") as apply, \
             mock.patch.object(theme.theme_transport, "relay") as relay:
            self.assertEqual(self.run_cli("_apply-rex", "catppuccin")[0], 1)
            self.assertEqual(self.run_cli("_apply-rex", "--status")[0], 1)
            self.assertEqual(self.run_cli("_apply-rex", "nord")[0], 0)
            discover.assert_called_once_with(require_managed=False)
            apply.assert_called_once_with(self.lookup["nord"], app)
            relay.assert_not_called()
        self.assertFalse(self.state.exists())
        self.assertFalse(self.config.exists())

    def test_hosts_lists_exact_available_labels_without_probing_or_writing_state(self):
        records = [{"host": {"label": label}} for label in ("Macbook Personal", "personal-mac", "Macbook Personal")]
        records.append({"host": {"label": "pending"}, "held": True})
        with mock.patch.object(theme.theme_transport, "rex_json", return_value={"hosts": records}) as rex, \
             mock.patch.object(theme, "load_catalog") as catalog:
            self.assertEqual(self.run_cli("hosts"), (0, "Macbook Personal\npersonal-mac\n", ""))
            rex.assert_called_once_with("hosts")
            catalog.assert_not_called()
        self.assertFalse(self.state.exists())

    def test_hosts_reports_rex_error(self):
        with mock.patch.object(theme.theme_transport, "rex_json", side_effect=OSError("rex unavailable")):
            self.assertEqual(self.run_cli("hosts"), (1, "", "theme: Cannot list Rex hosts: rex unavailable\n"))

    def test_exclusions_resolve_labels_and_remain_editable_offline(self):
        host_id = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
        with mock.patch.object(theme.theme_transport, "rex_hosts", return_value=["Personal"]), \
             mock.patch.object(theme.theme_transport, "rex_host_id", return_value=host_id) as identify:
            self.assertEqual(self.run_cli("exclude", "wrong")[0], 1)
            identify.assert_not_called()
            self.assertEqual(self.run_cli("exclude", "Personal")[0], 0)
            identify.assert_called_once_with("Personal")
        path = theme.state_path().with_name("rex-exclusions.json")
        self.assertEqual(json.loads(path.read_text()), {host_id: "Personal"})
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertIn(f"{host_id}  Personal", self.run_cli("exclusions")[1])
        with mock.patch.object(theme.theme_transport, "rex_json") as rex:
            self.assertEqual(self.run_cli("include", "Personal")[0], 0)
            self.assertEqual(self.run_cli("exclude", host_id)[0], 0)
            self.assertEqual(self.run_cli("include", host_id)[0], 0)
            rex.assert_not_called()
        self.assertIn("No Rex hosts excluded", self.run_cli("exclusions")[1])
        self.assertFalse(theme.state_path().exists())

    def test_rex_everforest_has_verified_medium_fallback(self):
        palette = ROOT / "rex-palettes/Everforest Dark Medium"
        with mock.patch.object(theme, "ghostty_theme_roots", return_value=iter(())), \
             mock.patch.object(Path, "is_file", return_value=False):
            self.assertEqual(theme.rex_palette(self.lookup["everforest"]), palette)
            with self.assertRaisesRegex(theme.ThemeError, "no Ghostty theme file found"):
                theme.rex_palette(self.lookup["everforest-light"])
        self.assertIn("background = #2d353b\n", palette.read_text())
        self.assertEqual(sum(line.startswith("palette = ") for line in palette.read_text().splitlines()), 16)

    def test_catalog_has_72_choices_and_all_foxes(self):
        self.assertEqual(len(self.themes), 72)
        for name in ("nightfox", "dayfox", "dawnfox", "duskfox", "nordfox", "terafox", "carbonfox"):
            self.assertEqual(self.lookup[name]["id"], name)
        self.assertEqual(self.lookup["catppuccin"]["id"], "catppuccin-mocha")
        self.assertEqual(self.lookup["custom"]["id"], "custom-dark")

    def test_all_bundled_variants_have_complete_terminal_palettes(self):
        bundled = [e for e in self.themes if e.get('bundled')]
        self.assertEqual(len(bundled), 49)
        self.assertEqual({e['sonokai_style'] for e in bundled if e['nvim'] == 'sonokai'},
                         {'default', 'atlantis', 'andromeda', 'shusia', 'maia', 'espresso'})
        for entry in bundled:
            with self.subTest(theme=entry['id']):
                palette = theme.rex_palette(entry)
                self.assertEqual(palette.name, entry['ghostty'])
                lines = [line for line in palette.read_text().splitlines() if line and not line.startswith('#')]
                fields = {}
                for line in lines:
                    key, value = line.rsplit('=', 1)
                    fields[key.strip()] = value.strip()
                    self.assertRegex(value.strip(), '^#[0-9a-fA-F]{6}$')
                self.assertEqual(set(fields), {f'palette = {i}' for i in range(16)} | {
                    'foreground', 'background', 'cursor-color', 'cursor-text',
                    'selection-foreground', 'selection-background'})

    def test_github_variants_use_bundled_palettes_and_native_schemes(self):
        names = {f"github-{mode}{suffix}" for mode in ("dark", "light")
                 for suffix in ("", "-default", "-colorblind", "-high-contrast", "-tritanopia")}
        names.add("github-dark-dimmed")
        self.assertEqual(names, {entry["id"] for entry in self.themes if entry["id"].startswith("github-")})
        for name in names:
            entry = self.lookup[name]
            self.assertEqual(entry["nvim"], name.replace("-", "_"))
            self.assertEqual(entry["mode"], name.split("-")[1])
            self.assertFalse(entry.get("custom"))
            self.assertEqual(theme.rex_palette(entry), ROOT.parent / "ghostty/themes" / entry["ghostty"])
            self.assertIn(name + ":", self.run_cli("_complete")[1])

    def test_list_and_completion_do_not_write(self):
        status, out, err = self.run_cli("list")
        self.assertEqual((status, err), (0, ""))
        self.assertIn("carbonfox", out)
        self.assertIn("alias: custom", out)
        status, out, _ = self.run_cli("_complete")
        self.assertEqual(status, 0)
        self.assertIn("dayfox:Dayfox (light)", out)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.config.exists())

    def test_no_selection_preserves_defaults(self):
        for args in ([], ["current"]):
            status, out, err = self.run_cli(*args)
            self.assertEqual((status, err), (0, ""))
            self.assertIn("No saved selection", out)
        self.assertFalse(self.state.exists())

    def test_unknown_and_path_traversal_ids_do_not_write(self):
        for bad in ("missing", "../nord", "nord\ntheme = bad", "/tmp/nord"):
            status, _, err = self.run_cli("set", bad)
            self.assertEqual(status, 1)
            self.assertIn("Unknown theme", err)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.config.exists())

    def test_alias_saved_canonically_without_creating_adapters(self):
        status, out, err = self.run_cli("set", "catppuccin")
        self.assertEqual((status, err), (0, ""))
        self.assertEqual(theme.state_path().read_text(), "catppuccin-mocha\n")
        self.assertIn("No local terminal palette was changed", out)
        self.assertFalse(self.config.exists())
        self.assertEqual(self.run_cli("current")[0], 0)

    def test_managed_adapters_update_only_include_state_and_timestamp(self):
        wezterm, ghostty = self.configure_adapters()
        before = (wezterm.read_bytes(), ghostty.read_bytes())
        os.utime(wezterm, ns=(1_000_000, 1_000_000))
        status, out, err = self.run_cli("set", "carbonfox")
        self.assertEqual((status, err), (0, ""))
        self.assertEqual((wezterm.read_bytes(), ghostty.read_bytes()), before)
        self.assertGreater(wezterm.stat().st_mtime_ns, 1_000_000)
        self.assertIn("theme = Carbonfox\n", (ghostty.parent / "current-theme.conf").read_text())
        self.assertIn("reload requested", out)
        self.assertIn("Reload Config", out)

    def test_all_catalog_choices_write_expected_ghostty_names(self):
        _, config = self.configure_adapters()
        custom = config.parent / "themes"
        custom.mkdir()
        for entry in self.themes:
            if entry.get("custom") or entry.get("bundled"):
                palette = ROOT.parent / "ghostty/themes" / entry["ghostty"]
                (custom / entry["ghostty"]).write_bytes(palette.read_bytes())
            with self.subTest(entry=entry["id"]):
                status, _, err = self.run_cli("set", entry["id"])
                self.assertEqual((status, err), (0, ""))
                self.assertEqual(theme.state_path().read_text(), entry["id"] + "\n")
                self.assertIn(f"theme = {entry['ghostty']}\n", (config.parent / "current-theme.conf").read_text())

    def test_repeated_selection_keeps_state_and_include_inodes(self):
        _, ghostty = self.configure_adapters()
        self.assertEqual(self.run_cli("set", "nord")[0], 0)
        include = ghostty.parent / "current-theme.conf"
        before = (theme.state_path().stat().st_ino, include.stat().st_ino)
        self.assertEqual(self.run_cli("set", "nord")[0], 0)
        self.assertEqual((theme.state_path().stat().st_ino, include.stat().st_ino), before)

    def test_atomic_state_replacement_notifies_existing_wezterm_config(self):
        wezterm, _ = self.configure_adapters()
        self.assertEqual(self.run_cli("set", "nord")[0], 0)
        inode = theme.state_path().stat().st_ino
        os.utime(wezterm, ns=(1_000_000, 1_000_000))
        self.assertEqual(self.run_cli("set", "carbonfox")[0], 0)
        self.assertNotEqual(theme.state_path().stat().st_ino, inode)
        self.assertGreater(wezterm.stat().st_mtime_ns, 1_000_000)
        self.assertEqual(theme.state_path().read_text(), "carbonfox\n")

    def test_unmanaged_ghostty_config_is_not_changed(self):
        config = self.config / "ghostty/config"
        config.parent.mkdir(parents=True)
        config.write_text("theme = Dracula\n")
        self.assertEqual(self.run_cli("set", "nord")[0], 0)
        self.assertEqual(config.read_text(), "theme = Dracula\n")
        self.assertFalse((config.parent / "current-theme.conf").exists())

    def test_missing_custom_file_fails_before_state_changes(self):
        self.configure_adapters()
        status, _, err = self.run_cli("set", "custom-dark")
        self.assertEqual(status, 1)
        self.assertIn("Custom Ghostty palette is missing", err)
        self.assertFalse(self.state.exists())

    def write_editor(self, *args):
        return subprocess.run(["bash", str(ROOT / "write-nvim-theme.sh"), *args],
                              text=True, capture_output=True, timeout=5)

    def test_editor_helper_does_not_change_terminal_or_relay(self):
        _, ghostty = self.configure_adapters()
        with mock.patch.object(theme.theme_transport, "relay") as relay, \
             mock.patch.object(theme, "local_rex", return_value=False) as rex:
            self.assertEqual(self.run_cli("set", "catppuccin")[0], 0)
            current = theme.state_path()
            relay.assert_called_once_with("catppuccin-mocha", current.parent, False)
            include = ghostty.parent / "current-theme.conf"
            before = include.read_bytes()
            state = current.with_name("nvim")
            self.assertEqual(state.read_text(), "catppuccin-mocha\n")
            inode = state.stat().st_ino
            self.assertEqual(self.write_editor("dawnfox").returncode, 0)
            self.assertNotEqual(inode, state.stat().st_ino)
            self.assertEqual(state.stat().st_mode & 0o777, 0o600)
            self.assertEqual(current.read_text(), "catppuccin-mocha\n")
            self.assertEqual(include.read_bytes(), before)
            for args in [[], ["nord", "extra"], ["catppuccin"], ["nord; echo bad"], ["../nord"], ["unknown"]]:
                self.assertNotEqual(self.write_editor(*args).returncode, 0)
            self.assertEqual(current.with_name("nvim").read_text(), "dawnfox\n")
            self.assertEqual(relay.call_count, 1)
            self.assertEqual(rex.call_count, 1)

    def test_sync_relays_without_reimporting_local_rex_and_doctor_cannot_write(self):
        self.assertEqual(self.run_cli("sync")[0], 1)
        self.assertFalse(theme.state_path().exists())
        self.assertEqual(self.run_cli("set", "nord")[0], 0)
        current = theme.state_path()
        self.write_editor("carbonfox")
        editor = current.with_name("nvim")
        before = current.stat().st_mtime_ns
        app = {"info": {"label": "mac"}}
        with mock.patch.object(theme, "local_rex", return_value=app) as rex, \
             mock.patch.object(theme.theme_transport, "relay", return_value=True) as relay:
            status, out, _ = self.run_cli("doctor")
            self.assertEqual(status, 1)
            self.assertIn("WARN Local Neovim state: carbonfox", out)
            relay.assert_called_once_with("nord", current.parent, "mac", diagnose=True)
            self.assertEqual(editor.read_text(), "carbonfox\n")
            self.assertEqual(self.run_cli("sync")[0], 0)
            relay.assert_called_with("nord", current.parent, "mac")
            self.assertEqual(self.run_cli("doctor")[0], 0)
            self.assertTrue(all(not call.args for call in rex.call_args_list))
        self.assertEqual(current.stat().st_mtime_ns, before)
        with mock.patch.dict(os.environ, {"SSH_TTY": "tty"}):
            self.assertEqual(self.run_cli("sync")[0], 1)

    def test_interactive_graph_integrates_local_and_remote_status_without_legacy_lines(self):
        self.configure_adapters()
        app = {"info": {"label": "Work Mac"}}

        def broadcast(entry, found, *, report):
            self.assertIs(found, app)
            report.local.sessions = [{"label": "local", "editors": []}]
            node = report.host("Personal VM")
            node.status("Neovim", "saved", "selection saved")
            node.sessions = [{"label": "code", "editors": [{"window": "main", "pane": 2}]}]
            return True

        with mock.patch.object(theme.theme_output, "enabled", return_value=True), \
             mock.patch.object(theme, "local_rex", return_value=app), \
             mock.patch.object(theme, "apply_rex_palette") as palette, \
             mock.patch.object(theme, "relay_selection", side_effect=broadcast):
            status, out, err = self.run_cli("set", "nord")
        self.assertEqual((status, err), (0, ""))
        palette.assert_called_once_with(self.lookup["nord"], app, announce=False)
        self.assertIn("THEME DELIVERY", out)
        self.assertIn("Work Mac", out)
        self.assertIn("session: code", out)
        self.assertIn("[nvim] main / pane 2 (detected)", out)
        self.assertIn("2 editor selections saved / 1 Rex palettes applied", out)
        self.assertIn("Reload Config", out)
        self.assertNotIn("Neovim: saved", out)
        self.assertNotIn("Saved:", out)
        self.assertEqual(theme.state_path().read_text(), "nord\n")

    def test_interactive_graph_keeps_partial_failures_and_exit_status(self):
        app = {"info": {"label": "Work Mac"}}
        with mock.patch.object(theme.theme_output, "enabled", return_value=True), \
             mock.patch.object(theme, "local_rex", return_value=app), \
             mock.patch.object(theme, "apply_rex_palette", side_effect=theme.ThemeError("Remote Control is off")), \
             mock.patch.object(theme, "relay_selection", return_value=True):
            status, out, err = self.run_cli("set", "nord")
        self.assertEqual((status, err), (1, ""))
        self.assertIn("[!!] Remote Control is off", out)
        self.assertIn("1 editor selections saved / 0 Rex palettes applied", out)
        self.assertEqual(theme.state_path().read_text(), "nord\n")

    def test_interactive_sync_graph_does_not_reimport_local_palette(self):
        self.assertEqual(self.run_cli("set", "nord")[0], 0)
        app = {"info": {"label": "Work Mac"}}
        with mock.patch.object(theme.theme_output, "enabled", return_value=True), \
             mock.patch.object(theme, "local_rex", return_value=app), \
             mock.patch.object(theme, "apply_rex_palette") as palette, \
             mock.patch.object(theme, "relay_selection", return_value=True) as relay:
            status, out, err = self.run_cli("sync")
        self.assertEqual((status, err), (0, ""))
        self.assertIn("THEME SYNC", out)
        self.assertIn("not reimported", out)
        self.assertIn("1 editor selections saved / 0 Rex palettes applied", out)
        palette.assert_not_called()
        self.assertIsInstance(relay.call_args.kwargs["report"], theme.theme_output.Report)

    def test_interactive_sync_reports_saved_editor_when_rex_discovery_fails(self):
        self.assertEqual(self.run_cli("set", "nord")[0], 0)
        with mock.patch.object(theme.theme_output, "enabled", return_value=True), \
             mock.patch.object(theme, "local_rex", side_effect=theme.ThemeError("Rex CLI timed out")), \
             mock.patch.object(theme, "relay_selection") as relay:
            status, out, err = self.run_cli("sync")
        self.assertEqual((status, err), (1, ""))
        self.assertIn("THEME SYNC", out)
        self.assertIn("Rex CLI timed out", out)
        self.assertIn("1 editor selections saved / 0 Rex palettes applied", out)
        relay.assert_not_called()

    def test_remote_status_does_not_create_state(self):
        self.assertEqual(self.write_editor("--status").stdout, "Neovim: unset\n")
        self.assertFalse(self.state.exists())
        self.write_editor("ayu-mirage")
        self.assertEqual(self.write_editor("--status").stdout, "Neovim: ayu-mirage\n")

    def test_editor_state_symlink_refused(self):
        path = theme.state_path().with_name("nvim")
        path.parent.mkdir(parents=True)
        target = self.home / "untouched"
        target.write_text("original")
        path.symlink_to(target)
        self.assertEqual(self.write_editor("nord").returncode, 1)
        self.assertEqual(target.read_text(), "original")

    def test_ssh_is_explicitly_local(self):
        with mock.patch.dict(os.environ, {"SSH_CONNECTION": "host 1000 node 22", "TERM_PROGRAM": "WezTerm"}), \
             mock.patch.object(theme.theme_transport, "relay") as relay:
            status, out, _ = self.run_cli("set", "nord")
            relay.assert_not_called()
        self.assertEqual(status, 0)
        self.assertIn("not the host terminal", out)
        self.assertFalse(self.config.exists())

    def test_corrupt_state_has_clear_error_and_can_be_repaired(self):
        theme.state_path().parent.mkdir(parents=True)
        theme.state_path().write_text("not-a-palette\n")
        status, _, err = self.run_cli("current")
        self.assertEqual(status, 1)
        self.assertIn("Invalid saved selection", err)
        self.assertEqual(self.run_cli("set", "nord")[0], 0)
        self.assertEqual(theme.state_path().read_text(), "nord\n")

    def test_state_write_failure_restores_existing_ghostty_include(self):
        _, ghostty = self.configure_adapters()
        self.run_cli("set", "nord")
        include = ghostty.parent / "current-theme.conf"
        before = include.read_bytes()
        real_write = theme.atomic_write
        def fail_state(path, content):
            if path == theme.state_path():
                raise PermissionError("state is read-only")
            real_write(path, content)
        with mock.patch.object(theme, "atomic_write", side_effect=fail_state):
            status, _, err = self.run_cli("set", "dracula")
        self.assertEqual(status, 1)
        self.assertIn("state is read-only", err)
        self.assertEqual(include.read_bytes(), before)
        self.assertEqual(theme.state_path().read_text(), "nord\n")

    def test_initial_state_failure_removes_new_ghostty_include(self):
        _, ghostty = self.configure_adapters()
        real_write = theme.atomic_write
        def fail_state(path, content):
            if path == theme.state_path():
                raise PermissionError("no state writes")
            real_write(path, content)
        with mock.patch.object(theme, "atomic_write", side_effect=fail_state):
            self.assertEqual(self.run_cli("set", "nord")[0], 1)
        self.assertFalse((ghostty.parent / "current-theme.conf").exists())
        self.assertFalse(theme.state_path().exists())

    def test_ghostty_write_failure_leaves_previous_state(self):
        self.configure_adapters()
        self.run_cli("set", "nord")
        with mock.patch.object(theme, "atomic_write", side_effect=PermissionError("read-only include")):
            status, _, err = self.run_cli("set", "dracula")
        self.assertEqual(status, 1)
        self.assertIn("read-only include", err)
        self.assertEqual(theme.state_path().read_text(), "nord\n")

    def test_reload_failure_reports_saved_but_not_reloaded(self):
        self.configure_adapters()
        with mock.patch.object(theme.os, "utime", side_effect=PermissionError("cannot touch")):
            status, out, err = self.run_cli("set", "nord")
        self.assertEqual(status, 1)
        self.assertIn("Saved: nord", out)
        self.assertIn("reload could not be requested", err)
        self.assertEqual(theme.state_path().read_text(), "nord\n")

    def test_managed_include_symlink_is_refused(self):
        _, ghostty = self.configure_adapters()
        target = self.home / "untouched"
        target.write_text("unchanged")
        (ghostty.parent / "current-theme.conf").symlink_to(target)
        self.assertEqual(self.run_cli("set", "nord")[0], 1)
        self.assertEqual(target.read_text(), "unchanged")
        self.assertFalse(theme.state_path().exists())

    def test_duplicate_alias_and_unsafe_theme_names_are_rejected(self):
        for changes in ({"aliases": ["nord"]}, {"ghostty": "../Nord"}, {"ghostty": "Nord\nfont-size = 72"},
                        {"nvim": "nord | quit"}):
            data = json.loads((ROOT / "catalog.json").read_text())
            data["themes"][0].update(changes)
            bad = self.home / "bad.json"
            bad.write_text(json.dumps(data))
            with self.assertRaises(theme.ThemeError):
                theme.load_catalog(bad)

    def test_xdg_fallbacks_use_home_without_writes(self):
        with mock.patch.dict(os.environ, {"XDG_STATE_HOME": "", "XDG_CONFIG_HOME": ""}):
            self.assertEqual(theme.config_home(), self.home / ".config")
            self.assertEqual(theme.state_path(), self.home / ".local/state/terminal-themes/current")


if __name__ == "__main__":
    unittest.main()
