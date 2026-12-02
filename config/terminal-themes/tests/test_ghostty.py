import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
APP_BINARY = Path("/Applications/Ghostty.app/Contents/MacOS/ghostty")
BINARY = shutil.which("ghostty") or (str(APP_BINARY) if APP_BINARY.is_file() else None)


class CustomPaletteTests(unittest.TestCase):
    def test_fallback_palettes_preserve_all_current_colors(self):
        for mode in ("dark", "light"):
            with self.subTest(mode=mode):
                kitty = {}
                for line in (REPO / f"config/kitty/themes/{mode}-theme.conf").read_text().splitlines():
                    parts = line.split()
                    if len(parts) == 2 and not line.startswith("#"):
                        kitty[parts[0]] = parts[1].lower()
                ghostty, palette = {}, {}
                for line in (REPO / f"config/ghostty/themes/Dotfiles Custom {mode.title()}").read_text().splitlines():
                    if "=" not in line or line.startswith("#"):
                        continue
                    key, value = map(str.strip, line.split("=", 1))
                    if key == "palette":
                        index, color = value.split("=", 1)
                        palette[int(index)] = color.lower()
                    else:
                        ghostty[key] = value.lower()
                self.assertEqual(ghostty["background"], kitty["background"])
                self.assertEqual(ghostty["foreground"], kitty["foreground"])
                self.assertEqual(ghostty["cursor-color"], kitty["cursor"])
                self.assertEqual(ghostty["cursor-text"], kitty["cursor_text_color"])
                self.assertEqual(palette, {i: kitty[f"color{i}"] for i in range(16)})
                self.assertNotIn("font-size", ghostty)


@unittest.skipUnless(BINARY, "Ghostty CLI is not installed")
class GhosttyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.config = self.home / "config/ghostty/config"
        self.config.parent.mkdir(parents=True)
        shutil.copytree(REPO / "config/ghostty/themes", self.config.parent / "themes")
        self.env = {**os.environ, "HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / "config")}
        resource = Path("/Applications/Ghostty.app/Contents/Resources/ghostty")
        if resource.is_dir():
            self.env["GHOSTTY_RESOURCES_DIR"] = str(resource)
        self.config.write_text("config-file = ?current-theme.conf\n")

    def validate(self):
        return subprocess.run([BINARY, "+validate-config", f"--config-file={self.config}"],
                              text=True, capture_output=True, env=self.env, timeout=15)

    def test_optional_include_accepts_no_selection(self):
        result = self.validate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_every_catalog_theme_and_relative_include_validate(self):
        catalog = json.loads((REPO / "config/terminal-themes/catalog.json").read_text())
        for entry in catalog["themes"]:
            with self.subTest(theme=entry["id"]):
                (self.config.parent / "current-theme.conf").write_text(f"theme = {entry['ghostty']}\n")
                result = self.validate()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_validator_rejects_invalid_configuration(self):
        self.config.write_text("definitely-not-a-valid-config-option = 1\n")
        self.assertNotEqual(self.validate().returncode, 0)


if __name__ == "__main__":
    unittest.main()
