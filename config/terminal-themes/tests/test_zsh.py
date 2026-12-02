import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
ZSH = shutil.which("zsh")
SLIM = Path.home() / ".slimzsh"


@unittest.skipUnless(ZSH, "Zsh is not installed")
class ZshTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.env = {**os.environ, "HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / "config"),
                    "XDG_STATE_HOME": str(self.home / "state"), "XDG_CACHE_HOME": str(self.home / "cache"),
                    "TERM": "xterm-256color", "ZDOTDIR": str(self.home)}

    def shell(self, code, *args):
        result = subprocess.run([ZSH, "-f", "-c", code, "test", *map(str, args)],
                                env=self.env, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_wrapper_resolves_symlinks_and_lists_foxes(self):
        linked = self.home / "linked-theme.sh"
        linked.symlink_to(REPO / "zsh.d/theme.sh")
        result = self.shell('source "$1"; theme list', linked)
        self.assertIn("carbonfox", result.stdout)
        self.assertIn("dayfox", result.stdout)
        self.assertFalse((self.home / "state").exists())

    def test_wrapper_preserves_error_status(self):
        self.shell('source "$1"; theme set ../nord >/dev/null 2>&1; [[ $? == 1 ]]', REPO / "zsh.d/theme.sh")

    def test_completion_registers_and_uses_catalog(self):
        result = self.shell('''
compdef() { print -r -- "registered:$*" }
source "$1"
CURRENT=3
words=(theme set '')
_describe() { print -rl -- "${choices[@]}" }
_dotfiles_theme
''', REPO / "zsh.d/theme.sh")
        self.assertIn("registered:_dotfiles_theme theme", result.stdout)
        self.assertIn("carbonfox:Carbonfox (dark)", result.stdout)
        self.assertIn("custom:Your custom dark (dark)", result.stdout)

    def test_palette_policy_is_safe_without_plugins(self):
        result = self.shell('''
PROMPT=unchanged
PURE_PROMPT_SYMBOL='[time] ▶'
source "$1"
[[ $PROMPT == unchanged && $PURE_PROMPT_SYMBOL == '[time] ▶' ]] || exit 1
zstyle -s :prompt:pure:prompt:error color color
[[ $color == red ]] || exit 2
zstyle -s :prompt:pure:host color color
[[ $color == default ]] || exit 3
(( ! ${+parameters[FAST_HIGHLIGHT_STYLES]} )) || exit 4
print OK
''', REPO / "zsh.d/palette.sh")
        self.assertIn("OK", result.stdout)

    def test_primary_and_secondary_policy_avoid_fixed_colors(self):
        result = self.shell('''
typeset -gA FAST_HIGHLIGHT_STYLES=(variable fg=113 here-string-text bg=18)
source "$1"
[[ $FAST_THEME_NAME == dotfiles ]] || exit 1
[[ $FAST_HIGHLIGHT_STYLES[dotfilessecondary] == dotfiles ]] || exit 2
for key in ${(k)FAST_HIGHLIGHT_STYLES}; do
 [[ $key == dotfiles* ]] && print -r -- "$key=$FAST_HIGHLIGHT_STYLES[$key]"
done
''', REPO / "zsh.d/palette.sh")
        self.assertIn("dotfilescomment=fg=default,italic", result.stdout)
        self.assertNotRegex(result.stdout, r"(?:fg|bg)=(?:\d|#)")
        self.assertNotRegex(result.stdout, r"(?:=|,)bg=")

    @unittest.skipUnless((SLIM / "pure/pure.zsh").is_file() and (SLIM / "fast-syntax-highlighting/fast-syntax-highlighting.plugin.zsh").is_file(), "Installed Slimzsh plugins are unavailable")
    def test_actual_pure_and_highlighter_keep_layout_and_palette_roles(self):
        work = self.home / "fsh-cache"
        work.mkdir()
        secondary = work / "secondary_theme.zsh"
        secondary.write_text("# Test fixture: do not download secondary themes.\n")
        result = self.shell('''
fpath=( "$1" "$1/pure" $fpath )
PURE_PROMPT_SYMBOL='[2][09:41:10AM] ▶'
source "$1/pure/pure.zsh"
before_prompt=$PROMPT
before_symbol=$PURE_PROMPT_SYMBOL
bindkey -v
before_keymap=$(bindkey -lL main)
FAST_WORK_DIR=$2
source "$1/fast-syntax-highlighting/fast-syntax-highlighting.plugin.zsh"
source "$3"
[[ $PROMPT == $before_prompt && $PURE_PROMPT_SYMBOL == $before_symbol ]] || exit 11
[[ $(bindkey -lL main) == $before_keymap ]] || exit 12
[[ $prompt_pure_colors[prompt:error] == red ]] || exit 13
for value in "${(@v)prompt_pure_colors}"; do print -r -- "PURE:$value"; done
-fast-highlight-init
-fast-highlight-process '' 'echo "$(echo "$HOME")" $VAR # comment' 0
for value in "${reply[@]}"; do print -r -- "REGION:$value"; done
[[ $FAST_THEME_NAME == dotfiles ]] || exit 14
print REAL_PLUGIN_PASS
''', SLIM, work, REPO / "zsh.d/palette.sh")
        self.assertIn("REAL_PLUGIN_PASS", result.stdout)
        self.assertNotRegex(result.stdout, r"PURE:(?:\d|#)")
        regions = "\n".join(line for line in result.stdout.splitlines() if line.startswith("REGION:"))
        self.assertTrue(regions)
        self.assertNotRegex(regions, r"(?:fg|bg)=(?:\d|#)")
        self.assertEqual(secondary.read_text(), "# Test fixture: do not download secondary themes.\n")

    def test_startup_wires_palette_after_slim_and_command_after_zsh(self):
        startup = (REPO / "zsh.d/zsh.sh").read_text()
        self.assertLess(startup.index('source "$HOME/.slimzsh/slim.zsh"'), startup.index('/palette.sh"'))
        self.assertNotIn("prompt:failure", startup)
        rc = (REPO / "zshrc").read_text()
        self.assertLess(rc.index("source ~/zsh.d/zsh.sh"), rc.index("source ~/zsh.d/theme.sh"))


if __name__ == "__main__":
    unittest.main()
