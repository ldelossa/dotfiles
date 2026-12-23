"""Headless integration checks. Never load a real-HOME selection or launch a GUI."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
WEZTERM_DIR = REPO / "config/wezterm"
THEME_DIR = REPO / "config/terminal-themes"
BINARY = shutil.which("wezterm")


@unittest.skipUnless(BINARY, "WezTerm CLI is not installed")
class WezTermTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.config = self.home / "config"
        self.state = self.home / "state"
        self.current = self.state / "terminal-themes/current"
        self.current.parent.mkdir(parents=True)
        (self.config / "terminal-themes").mkdir(parents=True)
        shutil.copytree(REPO / "config/ghostty/themes", self.config / "ghostty/themes")
        self.catalog = json.loads((THEME_DIR / "catalog.json").read_text())
        (self.config / "terminal-themes/catalog.json").write_text(json.dumps(self.catalog))
        self.env = {**os.environ, "HOME": str(self.home), "XDG_CONFIG_HOME": str(self.config),
                    "XDG_STATE_HOME": str(self.state), "WEZTERM_LOG": "warn"}

    def check_config(self, expected=None, assertions=""):
        expected_lua = json.dumps(expected) if expected is not None else "fallback"
        # show-keys can fall back to defaults after a Lua error and still exit 0.
        # Require an explicit marker after protected assertions, not just exit 0.
        probe = self.home / "probe.lua"
        probe.write_text(f"""local w = require 'wezterm'
package.path = {json.dumps(str(WEZTERM_DIR / '?.lua'))} .. ';' .. package.path
local ok, config = pcall(function()
 local c = dofile({json.dumps(str(WEZTERM_DIR / 'wezterm.lua'))})
 local appearance = w.gui and w.gui.get_appearance() or 'Dark'
 local fallback = appearance:find('Dark') and 'kitty-dark' or 'kitty-light'
 assert(c.color_scheme == {expected_lua}, 'unexpected scheme: ' .. tostring(c.color_scheme))
 assert(c.font_size == 12.0 and c.enable_kitty_keyboard == true, 'unrelated behavior changed')
 assert(c.ssh_domains[1].name == 'linux', 'SSH domain changed')
 local config = c
 {assertions}
 return c
end)
if not ok then w.log_error('THEME_TEST_FAIL ' .. tostring(config)); return {{}} end
w.log_error('THEME_TEST_PASS')
return config
""")
        result = subprocess.run([BINARY, "--config-file", str(probe), "show-keys"],
                                env=self.env, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("THEME_TEST_PASS", result.stderr, result.stderr)
        self.assertNotIn("THEME_TEST_FAIL", result.stderr)
        return result

    def test_no_selection_preserves_existing_appearance(self):
        self.check_config(assertions="assert(config.colors.tab_bar.active_tab.bg_color == (fallback == 'kitty-dark' and '#5eaddf' or '#437790'))")
        self.assertFalse(self.current.exists())

    def test_every_catalog_scheme_loads_with_palette_chrome(self):
        for entry in self.catalog["themes"]:
            with self.subTest(theme=entry["id"]):
                self.current.write_text(entry["id"] + "\n")
                expected = entry["wezterm"]
                self.check_config(expected, f"""
 local scheme = config.color_schemes[{json.dumps(expected)}] or w.color.get_builtin_schemes()[{json.dumps(expected)}]
 assert(config.colors.tab_bar.background == scheme.background, 'tab background not palette-relative')
 assert(config.window_frame.active_titlebar_bg == scheme.background, 'titlebar not palette-relative')
 assert(config.colors.tab_bar.active_tab.bg_color == scheme.ansi[5], 'active tab accent not palette-relative')
 assert(config.colors.quick_select_match_bg.Color == scheme.ansi[5], 'Quick Select accent not palette-relative')
 local tab = config.colors.tab_bar.active_tab
 assert(w.color.parse(tab.bg_color):contrast_ratio(w.color.parse(tab.fg_color)) >= 4.5, 'active tab text is unreadable')
""")

    def test_normal_config_entrypoint_can_find_its_helper(self):
        local_config = self.config / "wezterm"
        shutil.copytree(WEZTERM_DIR, local_config)
        self.current.write_text("nightfox\n")
        result = subprocess.run([BINARY, "--config-file", str(local_config / "wezterm.lua"), "show-keys"],
                                env=self.env, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        # A Lua/config error can silently return default bindings; this custom
        # split command proves the real configuration, not defaults, loaded.
        self.assertIn("exec pi", result.stdout, result.stderr)

    def test_cli_selection_is_consumed_by_wezterm(self):
        local_config = self.config / "wezterm"
        local_config.mkdir()
        shutil.copyfile(WEZTERM_DIR / "wezterm.lua", local_config / "wezterm.lua")
        shutil.copyfile(WEZTERM_DIR / "terminal_theme.lua", local_config / "terminal_theme.lua")
        for palette in ("nord", "carbonfox"):
            os.utime(local_config / "wezterm.lua", ns=(1_000_000, 1_000_000))
            result = subprocess.run([sys.executable, str(THEME_DIR / "theme.py"), "set", palette],
                                    env=self.env, text=True, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("reload requested", result.stdout)
            self.assertGreater((local_config / "wezterm.lua").stat().st_mtime_ns, 1_000_000)
            self.assertEqual(self.current.read_text(), palette + "\n")
            self.check_config(palette)

    def test_invalid_state_falls_back_with_warning(self):
        for value in ("../nord", "not-a-theme", "", "nord\ncarbonfox"):
            with self.subTest(value=value):
                self.current.write_text(value)
                result = self.check_config()
                self.assertIn("keeping the existing appearance fallback", result.stderr)

    def test_missing_or_malformed_catalog_falls_back(self):
        self.current.write_text("nord\n")
        path = self.config / "terminal-themes/catalog.json"
        for data in ("not json", '{"version":99,"themes":[]}'):
            path.write_text(data)
            self.assertIn("appearance fallback", self.check_config().stderr)
        path.unlink()
        self.assertIn("catalog missing", self.check_config().stderr)

    def test_unavailable_scheme_does_not_break_startup(self):
        self.current.write_text("nord\n")
        for entry in self.catalog["themes"]:
            if entry["id"] == "nord":
                entry["wezterm"] = "not-an-installed-scheme"
        (self.config / "terminal-themes/catalog.json").write_text(json.dumps(self.catalog))
        self.assertIn("scheme unavailable", self.check_config().stderr)


if __name__ == "__main__":
    unittest.main()
